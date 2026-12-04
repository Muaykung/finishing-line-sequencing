"""Audited worker reservations and physical placement. No workbook access."""
import getpass,json,re,uuid
from decimal import Decimal
from sqlserver_store import connect,DEFAULT_DATABASE
from parking_store import valid_position,validate_initial
from scan_queue import SOURCE,lock as scan_lock
from record_validation import Conflict

PLACEMENT_SCHEMA="""
IF OBJECT_ID(N'dbo.PlacementClaims',N'U') IS NULL
CREATE TABLE dbo.PlacementClaims (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY REFERENCES dbo.ParkingAssignments(AssignmentId),
 SourceKey varchar(60) NOT NULL, RowNumber int NOT NULL,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 State varchar(10) NOT NULL, ClosedAt datetimeoffset(6) NULL,
 CONSTRAINT FK_PlacementSourceRow FOREIGN KEY(SourceKey,RowNumber) REFERENCES dbo.ScanSourceRows(SourceKey,RowNumber),
 CONSTRAINT CK_PlacementClaimState CHECK((State IN ('reserved','placed') AND ClosedAt IS NULL) OR (State IN ('cancelled','released') AND ClosedAt IS NOT NULL)));
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_PlacementActiveRow' AND object_id=OBJECT_ID(N'dbo.PlacementClaims'))
CREATE UNIQUE INDEX UX_PlacementActiveRow ON dbo.PlacementClaims(SourceKey,RowNumber) WHERE ClosedAt IS NULL;
"""
def initialize_placements(db):
 db.execute(PLACEMENT_SCHEMA)
 from excel_writeback import initialize_writeback
 initialize_writeback(db)
def command(value,extra):
 keys={'expectedVersion','requestId','reportedBy','reason','physicalChecked'}|set(extra)
 if not isinstance(value,dict) or set(value)!=keys or value.get('physicalChecked') is not True:raise ValueError('A physical check is required')
 meta=validate_initial('A1',{k:value[k] for k in ['expectedVersion','requestId','reportedBy','reason']}|{'status':'available','load':None})
 return {k:meta[k] for k in ['expectedVersion','requestId','reportedBy','reason']}|{'physicalChecked':True}
def locks(db):
 scan_lock(db)
 result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingInitialCheck',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;").fetchone()[0]
 if result<0:raise RuntimeError('Parking is busy')
def source_ready(db):
 return db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE SourceKey=? AND BaselineAt IS NOT NULL AND ReviewRequired=0 AND LastError IS NULL AND LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME())',SOURCE).fetchone()[0]==1
def replay(db,value):
 old=db.execute('SELECT AfterState FROM dbo.ParkingAudit WHERE RequestId=?',value['requestId']).fetchone()
 if old:
  saved=json.loads(old[0])
  if saved.get('placementRequest')!=value:raise ValueError('Request ID reused with different details')
  return saved['receipt']
def audit(db,position,load,action,value,before,receipt,details):
 after={'status':receipt['status'],'version':receipt['version'],'assignmentId':receipt['assignmentId'],'placementRequest':value,'receipt':receipt,**details}
 db.execute('INSERT INTO dbo.ParkingAudit (PositionId,LoadId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) VALUES (?,?,?,?,?,?,?,?,?,?)',position,load,action,receipt['version'],value['reason'],value['reportedBy'],getpass.getuser(),value['requestId'],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False))

class PlacementStore:
 def __init__(self,database=DEFAULT_DATABASE):self.database=database
 def snapshot(self):
  with connect(self.database) as db:
   available=[{'id':r[0],'version':r[1]} for r in db.execute("SELECT p.PositionId,p.Version FROM dbo.ParkingPositions p WHERE p.State='available' AND p.LastConfirmedAt IS NOT NULL AND NOT EXISTS(SELECT 1 FROM dbo.ParkingAssignments a WHERE a.PositionId=p.PositionId AND a.EndedAt IS NULL) ORDER BY p.PositionNumber,p.Lane")]
   ready=source_ready(db)
   rows=db.execute("SELECT CONVERT(varchar(36),a.AssignmentId),a.PositionId,p.Version,c.EventId,l.WorkOrder,l.MaterialCode,l.Description,l.Quantity,l.Unit,CONVERT(nvarchar(40),a.StartedAt,127),r.CurrentEventId,r.Present,r.IsComplete,e.Kind,p.State,s.EventBoundary,w.State,w.RowNumber,CONVERT(nvarchar(40),w.WrittenAt,127),w.LastError FROM dbo.PlacementClaims c JOIN dbo.ParkingAssignments a ON a.AssignmentId=c.AssignmentId JOIN dbo.ParkingPositions p ON p.PositionId=a.PositionId JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId LEFT JOIN dbo.ExcelPositionWrites w ON w.AssignmentId=a.AssignmentId WHERE c.State='reserved' AND c.ClosedAt IS NULL AND a.State='reserved' AND a.EndedAt IS NULL ORDER BY a.StartedAt,a.PositionId").fetchall()
  reservations=[{'assignmentId':r[0].lower(),'positionId':r[1],'version':r[2],'eventId':r[3],'workOrder':r[4],'materialCode':r[5],'description':r[6],'quantity':format(r[7].normalize(),'f'),'unit':r[8],'startedAt':r[9],'automatic':r[16] is not None,'instruction':{'status':r[16],'row':r[17],'savedAt':r[18],'reason':r[19]} if r[16] else None,'canConfirm':bool(r[16] is None and ready and r[3]>r[15] and r[10]==r[3] and r[11] and r[12] and r[13]=='pending' and r[14]=='reserved')} for r in rows]
  return {'storage':'sqlserver','availablePositions':available,'reservations':reservations,'sourceReady':ready,'allocationMode':'automatic'}
 def reserve(self,payload):
  value=command(payload,{'eventId','positionId','quantity'});event_id=payload['eventId'];position=payload['positionId'];quantity=payload['quantity']
  if type(event_id) is not int or not 0<event_id<=9223372036854775807 or not valid_position(position):raise ValueError('Invalid incoming record or position')
  if not isinstance(quantity,str) or re.fullmatch(r'[0-9]{1,15}(?:\.[0-9]{1,3})?',quantity) is None or Decimal(quantity)<=0:raise ValueError('Invalid cart quantity')
  value|={'action':'reserve','eventId':event_id,'positionId':position,'quantity':format(Decimal(quantity).normalize(),'f')}
  with connect(self.database) as db:
   locks(db);saved=replay(db,value)
   if saved:return saved
   if not source_ready(db):raise Conflict('Station 1 source is unavailable, stale or needs review. Refresh before reserving.')
   if db.execute('SELECT 1 FROM dbo.ScanSources WHERE SourceKey=? AND ActiveStartId IS NOT NULL',SOURCE).fetchone():raise Conflict('New incoming rows are assigned automatically. Refresh to see the Excel instruction; do not reserve manually.')
   event=db.execute('SELECT e.Payload,e.Kind,r.CurrentEventId,r.Present,r.IsComplete,e.SourceKey,e.RowNumber,r.Origin,s.EventBoundary FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey WHERE e.EventId=?',event_id).fetchone()
   if not event or event[5]!=SOURCE or event[1]!='pending' or event[2]!=event_id or not event[3] or not event[4] or event[7]!='new' or event_id<=event[8]:raise Conflict('This incoming row changed, is historical or requires review. Refresh incoming records.')
   if db.execute("SELECT 1 FROM dbo.PlacementClaims WHERE SourceKey=? AND RowNumber=? AND (ClosedAt IS NULL OR State='released')",SOURCE,event[6]).fetchone():raise Conflict('This incoming row already has an active reservation or placement.')
   source=json.loads(event[0]);source_quantity=Decimal(source['quantity'])
   if Decimal(value['quantity'])!=source_quantity:raise Conflict('Cart quantity must equal the whole Excel row quantity. Split loads are not supported; review with the supervisor.')
   load={k:source.get(k) for k in ['workOrder','materialCode','description','unit']}|{'quantity':value['quantity']}
   load=validate_initial(position,{k:value[k] for k in ['expectedVersion','requestId','reportedBy','reason']}|{'status':'occupied','load':load})['load']
   before=db.execute('SELECT State,Version,CASE WHEN LastConfirmedAt IS NOT NULL THEN 1 ELSE 0 END FROM dbo.ParkingPositions WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=?',position).fetchone()
   active=db.execute('SELECT 1 FROM dbo.ParkingAssignments WHERE PositionId=? AND EndedAt IS NULL',position).fetchone()
   if not before or before[0]!='available' or before[1]!=value['expectedVersion'] or not before[2] or active:raise Conflict('This space changed or is no longer confirmed free. Refresh available spaces.')
   load_id=str(uuid.uuid4());assignment=str(uuid.uuid4());version=before[1]+1
   db.execute('INSERT INTO dbo.ParkingLoads (LoadId,WorkOrder,MaterialCode,Description,Quantity,Unit) VALUES (?,?,?,?,?,?)',load_id,load['workOrder'],load['materialCode'],load['description'],Decimal(load['quantity']),load['unit'])
   db.execute("INSERT INTO dbo.ParkingAssignments (AssignmentId,LoadId,PositionId,State) VALUES (?,?,?,'reserved')",assignment,load_id,position)
   db.execute("INSERT INTO dbo.PlacementClaims (AssignmentId,SourceKey,RowNumber,EventId,State) VALUES (?,?,?,?,'reserved')",assignment,SOURCE,event[6],event_id)
   db.execute("UPDATE dbo.ParkingPositions SET State='reserved',Version=?,UpdatedAt=SYSUTCDATETIME() WHERE PositionId=?",version,position)
   receipt={'storage':'sqlserver','assignmentId':assignment,'positionId':position,'version':version,'status':'reserved'}
   audit(db,position,load_id,'reserved',value,{'status':'available','version':before[1]},receipt,{'load':load,'sourceEventId':event_id,'sourceQuantity':str(source_quantity)})
  return receipt
 def finish(self,assignment,action,payload):
  value=command(payload,set())
  if action not in ('confirm','cancel') or not isinstance(assignment,str) or str(uuid.UUID(assignment))!=assignment.lower():raise ValueError('Invalid reservation action')
  assignment=assignment.lower();value|={'action':action,'assignmentId':assignment}
  with connect(self.database) as db:
   locks(db);saved=replay(db,value)
   if saved:return saved
   row=db.execute('SELECT a.PositionId,CONVERT(varchar(36),a.LoadId),a.State,p.State,p.Version,c.EventId,r.CurrentEventId,r.Present,r.IsComplete,e.Kind,c.State,CASE WHEN c.ClosedAt IS NULL AND a.EndedAt IS NULL THEN 1 ELSE 0 END,s.EventBoundary FROM dbo.PlacementClaims c JOIN dbo.ParkingAssignments a ON a.AssignmentId=c.AssignmentId JOIN dbo.ParkingPositions p WITH (UPDLOCK,HOLDLOCK) ON p.PositionId=a.PositionId JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE c.AssignmentId=?',assignment).fetchone()
   if not row or row[2]!='reserved' or row[3]!='reserved' or row[4]!=value['expectedVersion'] or row[10]!='reserved' or not row[11]:raise Conflict('The reservation changed or is no longer active. Refresh its current status.')
   if db.execute('SELECT 1 FROM dbo.ExcelPositionWrites WHERE AssignmentId=?',assignment).fetchone():raise Conflict('This space has an automatic Excel instruction. Keep it assigned; manual reservation actions are unavailable.')
   if action=='confirm' and (not source_ready(db) or row[5]!=row[6] or row[5]<=row[12] or not row[7] or not row[8] or row[9]!='pending'):raise Conflict('The saved source changed or requires review. Confirm the correct load before proceeding; an empty reservation may be cancelled.')
   position=row[0];version=row[4]+1;target='occupied' if action=='confirm' else 'available'
   if action=='confirm':
    db.execute("UPDATE dbo.ParkingAssignments SET State='occupied',PlacedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
    db.execute("UPDATE dbo.PlacementClaims SET State='placed' WHERE AssignmentId=?",assignment)
    from excel_writeback import enqueue_confirmation
    enqueue_confirmation(db,assignment)
   else:
    db.execute("UPDATE dbo.ParkingAssignments SET State='cancelled',EndedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
    db.execute("UPDATE dbo.PlacementClaims SET State='cancelled',ClosedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
   db.execute('UPDATE dbo.ParkingPositions SET State=?,Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?',target,version,position)
   receipt={'storage':'sqlserver','assignmentId':assignment,'positionId':position,'version':version,'status':target}
   audit(db,position,row[1],'placement-confirmed' if action=='confirm' else 'cancelled',value,{'status':'reserved','version':row[4],'assignmentId':assignment},receipt,{'sourceEventId':row[5]})
  return receipt
