"""Worker-confirmed whole-load Station 2 departures. Never edits a workbook."""
import json,uuid
from datetime import datetime
from decimal import Decimal,InvalidOperation
from sqlserver_store import connect,DEFAULT_DATABASE
from scan_queue import ScanQueue
from placements import command,locks,replay,audit
from record_validation import Conflict

PAINT_SOURCE='paint:PAINT IAM'
RELEASE_SCHEMA="""
IF OBJECT_ID(N'dbo.ReleaseUses',N'U') IS NULL
CREATE TABLE dbo.ReleaseUses (
 SourceKey varchar(60) NOT NULL, RowNumber int NOT NULL,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 AssignmentId uniqueidentifier NOT NULL UNIQUE REFERENCES dbo.ParkingAssignments(AssignmentId),
 RequestId uniqueidentifier NOT NULL UNIQUE,
 ReleasedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT PK_ReleaseUses PRIMARY KEY(SourceKey,RowNumber),
 CONSTRAINT FK_ReleaseSourceRow FOREIGN KEY(SourceKey,RowNumber) REFERENCES dbo.ScanSourceRows(SourceKey,RowNumber));
"""
def initialize_releases(db):db.execute(RELEASE_SCHEMA)
def paint_ready(db):
 return db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE SourceKey=? AND BaselineAt IS NOT NULL AND ReviewRequired=0 AND LastError IS NULL AND LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME())',PAINT_SOURCE).fetchone()[0]==1
def loads(db):
 rows=db.execute('''SELECT CONVERT(varchar(36),a.AssignmentId),a.PositionId,p.Version,a.State,p.State,
 l.WorkOrder,l.MaterialCode,l.Quantity,l.Unit,
 CONVERT(nvarchar(40),COALESCE(a.PlacedAt,p.LastConfirmedAt),127),CONVERT(varchar(36),a.LoadId),
 CASE WHEN c.AssignmentId IS NULL THEN 1 WHEN c.State='placed' AND c.ClosedAt IS NULL
 AND c.EventId=r.CurrentEventId AND c.EventId>s.EventBoundary AND r.Present=1 AND r.IsComplete=1 AND e.Kind='pending' AND s.ReviewRequired=0 THEN 1 ELSE 0 END
 FROM dbo.ParkingAssignments a JOIN dbo.ParkingPositions p ON p.PositionId=a.PositionId
 JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId
 LEFT JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId
 LEFT JOIN dbo.ScanSources s ON s.SourceKey=c.SourceKey
 LEFT JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber
 LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId
 WHERE a.EndedAt IS NULL''').fetchall()
 return [{'assignmentId':r[0].lower(),'positionId':r[1],'version':r[2],'assignmentState':r[3],'positionState':r[4],'workOrder':r[5],'materialCode':r[6],'quantity':format(r[7].normalize(),'f'),'unit':r[8],'confirmedAt':r[9],'loadId':r[10].lower(),'incomingCurrent':bool(r[11])} for r in rows]
def candidate_problem(record,observed_at,candidate):
 if candidate['assignmentState']!='occupied' or candidate['positionState']!='occupied':return 'The load is not a confirmed occupied placement. A reservation cannot be released as a departure.'
 if not candidate['incomingCurrent']:return 'The incoming source for this load changed or requires review.'
 if not candidate['materialCode'] or candidate['materialCode']!=record.get('materialCode'):return 'Material codes do not match. Confirm the correct physical load.'
 if candidate['unit']!=record.get('unit'):return 'Quantity units do not match. No automatic set/piece conversion is applied.'
 try:same_quantity=Decimal(candidate['quantity'])==Decimal(record['quantity'])
 except (InvalidOperation,KeyError,TypeError):same_quantity=False
 if not same_quantity:return 'Partial or different quantity. The whole load must match before the space can be released.'
 if not candidate['confirmedAt'] or datetime.fromisoformat(observed_at)<datetime.fromisoformat(candidate['confirmedAt']):return 'This Paint observation predates the physical placement/check and cannot release a later arrival.'
 return None

def public_candidate(candidate):
 return {k:candidate[k] for k in ['assignmentId','positionId','version','workOrder','materialCode','quantity','unit','confirmedAt']}

def match(record,observed_at,candidates,ready,kind):
 def review(reason):return {'status':'review','reason':reason}
 if not ready or kind!='pending' or not record.get('complete'):return review('The Paint source or saved row needs a fresh check or review.')
 options=[c for c in candidates if c['workOrder']==record.get('workOrder')]
 if not options:return {'status':'unmatched','reason':'No active load has this work order. Nothing can be released.'}
 if len(options)==1:
  problem=candidate_problem(record,observed_at,options[0])
  if problem:return review(problem)
  return {'status':'matched','reason':'One occupied load matches order, material, quantity and unit. A worker must confirm departure.',**public_candidate(options[0])}
 eligible=[public_candidate(c) for c in options if candidate_problem(record,observed_at,c) is None]
 eligible.sort(key=lambda c:(c['positionId'][0],int(c['positionId'][1:])))
 if not eligible:return review('Repeated work order, but no eligible whole-load match. Partial, changed or unconfirmed loads cannot be released.')
 return {'status':'selection-required','reason':'Several active loads share this work order. Select the position the work came from; only exact eligible whole loads are listed.','candidates':eligible,'excludedLoads':len(options)-len(eligible)}


class ReleaseStore:
 def __init__(self,database=DEFAULT_DATABASE,automatic=None):self.database=database;self.queue=ScanQueue(database,profile='paint',sheet='PAINT IAM');self.automatic=automatic
 def snapshot(self,before=None):
  data=self.queue.snapshot(before)
  with connect(self.database) as db:
   if self.automatic:
    from automatic_release import automatic_candidates,automatic_match
    candidates=automatic_candidates(db);ready=self.automatic.ready(db)
   else:candidates=loads(db);ready=data['status']=='monitoring'
  for item in data['items']:
   item['match']=automatic_match(item['record'],item['observedAt'],candidates,ready and item['kind']=='pending') if self.automatic else match(item['record'],item['observedAt'],candidates,ready,item['kind'])
   if self.automatic and item['kind']!='pending':item['match']={'status':'review','reason':'The Paint source or saved row needs a fresh check or review.'}
  if self.automatic:data|={'releaseMode':'automatic','automaticReady':ready}
  data['releaseEnabled']=True
  return data
 def confirm(self,event_id,payload):
  selection_supplied=isinstance(payload,dict) and 'positionSelected' in payload
  value=command(payload,{'assignmentId'}|({'positionSelected'} if selection_supplied else set()))
  if selection_supplied:
   if payload['positionSelected'] is not True:raise ValueError('Explicit position selection must be true')
   value['positionSelected']=True
  if type(event_id) is not int or not 0<event_id<=9223372036854775807 or not isinstance(payload['assignmentId'],str):raise ValueError('Invalid release target')
  assignment=str(uuid.UUID(payload['assignmentId']))
  if assignment!=payload['assignmentId'].lower():raise ValueError('Invalid assignment')
  value|={'action':'release','eventId':event_id,'assignmentId':assignment}
  with connect(self.database) as db:
   locks(db);saved=replay(db,value)
   if saved:return saved
   if not paint_ready(db):raise Conflict('Station 2 Paint source is unavailable, stale or needs review. No space was released.')
   event=db.execute('''SELECT e.Payload,e.Kind,r.CurrentEventId,r.Present,r.IsComplete,r.Origin,
      e.SourceKey,e.RowNumber,CONVERT(nvarchar(40),e.RecordedAt,127),s.EventBoundary
      FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey WHERE e.EventId=?''',event_id).fetchone()
   if not event or event[6]!=PAINT_SOURCE or event[1]!='pending' or event[2]!=event_id or not event[3] or not event[4] or event[5]!='new' or event_id<=event[9]:raise Conflict('The Paint row changed, is historical or requires review. Refresh outgoing records.')
   if db.execute('SELECT 1 FROM dbo.ReleaseUses WHERE SourceKey=? AND RowNumber=?',PAINT_SOURCE,event[7]).fetchone():raise Conflict('This Paint row has already been used for a departure.')
   candidates=loads(db);record=json.loads(event[0]);proposed=match(record,event[8],candidates,True,event[1])
   if proposed['status'] not in ('matched','selection-required'):raise Conflict(proposed['reason'])
   if proposed['status']=='selection-required' and not selection_supplied:raise Conflict('Select the physical source position explicitly before confirming this repeated work order.')
   eligible=[proposed] if proposed['status']=='matched' else proposed['candidates']
   selected=next((c for c in eligible if c['assignmentId']==assignment),None)
   if not selected or selected['version']!=value['expectedVersion']:raise Conflict('The selected load or position changed or is no longer an eligible whole-load match. Refresh outgoing records.')
   candidate=next(c for c in candidates if c['assignmentId']==assignment);position=candidate['positionId'];version=candidate['version']+1
   db.execute("UPDATE dbo.ParkingAssignments SET State='released',EndedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
   db.execute("UPDATE dbo.PlacementClaims SET State='released',ClosedAt=SYSUTCDATETIME() WHERE AssignmentId=? AND ClosedAt IS NULL",assignment)
   db.execute("UPDATE dbo.ParkingPositions SET State='available',Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?",version,position)
   db.execute('INSERT INTO dbo.ReleaseUses (SourceKey,RowNumber,EventId,AssignmentId,RequestId) VALUES (?,?,?,?,?)',PAINT_SOURCE,event[7],event_id,assignment,value['requestId'])
   receipt={'storage':'sqlserver','assignmentId':assignment,'positionId':position,'version':version,'status':'available'}
   audit(db,position,candidate['loadId'],'released',value,{'status':'occupied','version':candidate['version'],'assignmentId':assignment,'workOrder':candidate['workOrder'],'quantity':candidate['quantity'],'unit':candidate['unit']},receipt,{'paintEventId':event_id,'paintRow':event[7],'departedLoadId':candidate['loadId'],'selectionMethod':'worker-selected' if selection_supplied else 'unique-match','eligiblePositions':[c['positionId'] for c in eligible]})
  return receipt
