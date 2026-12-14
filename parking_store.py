"""Parking queries and audited initial checks. No workbook access."""
import getpass
import uuid
from decimal import Decimal, InvalidOperation
from record_validation import Conflict
import json
import re
from datetime import datetime, timezone
from sqlserver_store import connect, DEFAULT_DATABASE

PARKING_SCHEMA = """
IF OBJECT_ID(N'dbo.ParkingPositions',N'U') IS NULL
CREATE TABLE dbo.ParkingPositions (
 PositionId varchar(3) NOT NULL PRIMARY KEY,
 Lane char(1) NOT NULL, PositionNumber tinyint NOT NULL,
 State varchar(12) NOT NULL DEFAULT 'needs-check', Version int NOT NULL DEFAULT 0,
 UpdatedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 LastConfirmedAt datetimeoffset(6) NULL,
 CONSTRAINT UQ_ParkingLaneNumber UNIQUE(Lane,PositionNumber),
 CONSTRAINT CK_ParkingIdentity CHECK(Lane COLLATE Latin1_General_100_BIN2 IN ('A','B','C') AND PositionNumber BETWEEN 1 AND 25 AND PositionId COLLATE Latin1_General_100_BIN2=Lane+CONVERT(varchar(2),PositionNumber)),
 CONSTRAINT CK_ParkingState CHECK(State IN ('needs-check','available','reserved','occupied')),
 CONSTRAINT CK_ParkingVersion CHECK(Version>=0),
 CONSTRAINT CK_ParkingAvailable CHECK(State<>'available' OR LastConfirmedAt IS NOT NULL));

IF OBJECT_ID(N'dbo.ParkingLoads',N'U') IS NULL
CREATE TABLE dbo.ParkingLoads (
 LoadId uniqueidentifier NOT NULL PRIMARY KEY, WorkOrder nvarchar(40) NOT NULL,
 MaterialCode nvarchar(40) NULL, Description nvarchar(200) NULL,
 Quantity decimal(18,3) NOT NULL, Unit varchar(4) NOT NULL,
 CreatedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT CK_ParkingLoadQuantity CHECK(Quantity>0),
 CONSTRAINT CK_ParkingLoadUnit CHECK(Unit IN ('sets','pcs')),
 CONSTRAINT CK_ParkingLoadOrder CHECK(LEN(LTRIM(RTRIM(WorkOrder)))>0));

IF OBJECT_ID(N'dbo.ParkingAssignments',N'U') IS NULL
CREATE TABLE dbo.ParkingAssignments (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY,
 LoadId uniqueidentifier NOT NULL REFERENCES dbo.ParkingLoads(LoadId),
 PositionId varchar(3) NOT NULL REFERENCES dbo.ParkingPositions(PositionId),
 State varchar(12) NOT NULL,
 StartedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 PlacedAt datetimeoffset(6) NULL, EndedAt datetimeoffset(6) NULL,
 CONSTRAINT CK_ParkingAssignmentState CHECK((State IN ('reserved','occupied') AND EndedAt IS NULL) OR (State IN ('released','cancelled') AND EndedAt IS NOT NULL)),
 CONSTRAINT CK_ParkingAssignmentTime CHECK(EndedAt IS NULL OR EndedAt>=StartedAt));
IF COL_LENGTH(N'dbo.ParkingAssignments',N'PlacedAt') IS NULL
ALTER TABLE dbo.ParkingAssignments ADD PlacedAt datetimeoffset(6) NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_ParkingActivePosition' AND object_id=OBJECT_ID(N'dbo.ParkingAssignments'))
CREATE UNIQUE INDEX UX_ParkingActivePosition ON dbo.ParkingAssignments(PositionId) WHERE EndedAt IS NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_ParkingActiveLoad' AND object_id=OBJECT_ID(N'dbo.ParkingAssignments'))
CREATE UNIQUE INDEX UX_ParkingActiveLoad ON dbo.ParkingAssignments(LoadId) WHERE EndedAt IS NULL;

IF OBJECT_ID(N'dbo.ParkingAudit',N'U') IS NULL
CREATE TABLE dbo.ParkingAudit (
 AuditId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 PositionId varchar(3) NOT NULL REFERENCES dbo.ParkingPositions(PositionId),
 LoadId uniqueidentifier NULL REFERENCES dbo.ParkingLoads(LoadId),
 Action varchar(24) NOT NULL, PositionVersion int NOT NULL,
 Reason nvarchar(1000) NOT NULL, ReportedBy nvarchar(80) NOT NULL,
 ServiceAccount nvarchar(256) NOT NULL, RequestId uniqueidentifier NOT NULL UNIQUE,
 BeforeState nvarchar(max) NOT NULL, AfterState nvarchar(max) NOT NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_ParkingAuditVersion UNIQUE(PositionId,PositionVersion),
 CONSTRAINT CK_ParkingAuditVersion CHECK(PositionVersion>0),
 CONSTRAINT CK_ParkingAuditAction CHECK(Action IN ('initial-confirmed','reserved','placement-confirmed','released','cancelled','marked-unconfirmed')),
 CONSTRAINT CK_ParkingAuditReason CHECK(LEN(LTRIM(RTRIM(Reason)))>=5),
 CONSTRAINT CK_ParkingAuditStaff CHECK(LEN(LTRIM(RTRIM(ReportedBy)))>=2),
 CONSTRAINT CK_ParkingAuditJson CHECK(ISJSON(BeforeState)=1 AND ISJSON(AfterState)=1));
"""

ACTIVE_LANE_SQL = "((p.Lane='A' AND p.PositionNumber BETWEEN 1 AND 20) OR (p.Lane IN ('B','C') AND p.PositionNumber BETWEEN 1 AND 16))"
POSITION_IDS = (
    tuple('A' + str(n) for n in range(1, 21))
    + tuple('B' + str(n) for n in range(1, 17))
    + tuple('C' + str(n) for n in range(1, 17))
)

def valid_position(value):
    return isinstance(value,str) and re.fullmatch(r'(?:A(?:[1-9]|1[0-9]|20)|[BC](?:[1-9]|1[0-6]))',value) is not None

def initialize_parking(db):
    # Serialize additive setup across processes without resetting any record.
    result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingSchema',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=15000; SELECT @r;").fetchone()[0]
    if result<0:raise RuntimeError('Parking schema is busy')
    db.execute(PARKING_SCHEMA)
    # Upgrade existing CK_ParkingIdentity constraint to allow Lane C (52-bay factory floor layout).
    db.execute("""IF EXISTS(
        SELECT 1 FROM sys.check_constraints
        WHERE name=N'CK_ParkingIdentity' AND parent_object_id=OBJECT_ID(N'dbo.ParkingPositions')
          AND definition NOT LIKE N'%' + CHAR(39) + N'C' + CHAR(39) + N'%'
    )
    BEGIN
        ALTER TABLE dbo.ParkingPositions DROP CONSTRAINT CK_ParkingIdentity;
        ALTER TABLE dbo.ParkingPositions ADD CONSTRAINT CK_ParkingIdentity
          CHECK(Lane COLLATE Latin1_General_100_BIN2 IN ('A','B','C') AND PositionNumber BETWEEN 1 AND 25 AND PositionId COLLATE Latin1_General_100_BIN2=Lane+CONVERT(varchar(2),PositionNumber));
    END""")
    for position in POSITION_IDS:
        db.execute('IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=?) INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES (?,?,?)',position,position,position[0],int(position[1:]))

def counts_for(positions):
    counts={'total':len(positions),'available':0,'reserved':0,'occupied':0,'needsCheck':0}
    for position in positions:counts[position['status'] if position['status']!='needs-check' else 'needsCheck']+=1
    return counts

class ParkingStore:
    def __init__(self,database=DEFAULT_DATABASE):self.database=database

    def snapshot(self):
        with connect(self.database) as db:
            rows=db.execute('''SELECT p.PositionId,p.Lane,p.PositionNumber,p.State,p.Version,
              CONVERT(nvarchar(40),p.UpdatedAt,127),CONVERT(nvarchar(40),p.LastConfirmedAt,127),
              a.AssignmentId,a.LoadId,a.State,CONVERT(nvarchar(40),a.StartedAt,127),
              l.WorkOrder,l.MaterialCode,l.Description,l.Quantity,l.Unit,CONVERT(nvarchar(40),a.PlacedAt,127),
              w.State,w.RowNumber,CONVERT(nvarchar(40),w.WrittenAt,127),w.LastError,
              CASE WHEN evidence.Action='released' AND JSON_VALUE(evidence.AfterState,'$.automatic')='true' THEN 'paint-scan'
                   WHEN evidence.Action IN ('initial-confirmed','released','cancelled','placement-confirmed') AND ISNULL(JSON_VALUE(evidence.AfterState,'$.automatic'),'false')<>'true' THEN 'physical-check' ELSE NULL END
              FROM dbo.ParkingPositions AS p
              LEFT JOIN dbo.ParkingAssignments AS a ON a.PositionId=p.PositionId AND a.EndedAt IS NULL
              LEFT JOIN dbo.ParkingLoads AS l ON l.LoadId=a.LoadId
              LEFT JOIN dbo.ExcelPositionWrites AS w ON w.AssignmentId=a.AssignmentId
              LEFT JOIN dbo.ParkingAudit evidence ON evidence.PositionId=p.PositionId AND evidence.PositionVersion=p.Version
              WHERE ((p.Lane='A' AND p.PositionNumber BETWEEN 1 AND 20) OR (p.Lane IN ('B','C') AND p.PositionNumber BETWEEN 1 AND 16))
              ORDER BY p.Lane,p.PositionNumber''').fetchall()
        if len(rows)!=len(POSITION_IDS) or {r[0] for r in rows}!=set(POSITION_IDS):
            raise RuntimeError('Parking inventory is incomplete')
        positions=[];uncertain=False
        for r in rows:
            assignment=None
            if r[7] is not None:
                assignment={'id':str(r[7]).lower(),'loadId':str(r[8]).lower(),'status':r[9],
                            'startedAt':r[10],'workOrder':r[11],'materialCode':r[12],
                            'description':r[13],'quantity':format(r[14].normalize(),'f'),'unit':r[15],'placedAt':r[16],
                            'automatic':r[9]=='reserved' and r[17] is not None,
                            'instruction':{'status':r[17],'row':r[18],'savedAt':r[19],'reason':r[20]} if r[17] else None}
            state=r[3]
            consistent=(state=='needs-check' and assignment is None) or (state=='available' and assignment is None and r[6] is not None) or (state in ('reserved','occupied') and assignment is not None and assignment['status']==state)
            if not consistent:state='needs-check';assignment=None;uncertain=True
            positions.append({'id':r[0],'lane':r[1].strip(),'number':r[2],'status':state,
                              'version':r[4],'updatedAt':r[5],'lastConfirmedAt':r[6],
                              'assignment':assignment,'availabilityBasis':r[21] if state=='available' else None})
        return {'storage':'sqlserver','positions':positions,'counts':counts_for(positions),
                'checkedAt':datetime.now(timezone.utc).isoformat(),
                'warning':'Some parking records need review; affected positions remain unconfirmed.' if uncertain else None,
                'capabilities':{'initialCheck':True,'sourceImport':True,'placement':True,'release':False}}

    def history(self,position,before=None):
        if not valid_position(position):raise ValueError('Invalid position')
        if before is not None and (type(before) is not int or not 0<before<=9223372036854775807):raise ValueError('Invalid audit cursor')
        with connect(self.database) as db:
            rows=db.execute('''SELECT TOP (21) AuditId,PositionId,LoadId,Action,PositionVersion,
              Reason,ReportedBy,ServiceAccount,CONVERT(varchar(36),RequestId),BeforeState,
              AfterState,CONVERT(nvarchar(40),RecordedAt,127)
              FROM dbo.ParkingAudit WHERE PositionId=? AND (? IS NULL OR AuditId<?)
              ORDER BY AuditId DESC''',position,before,before).fetchall()
        items=[{'auditId':r[0],'positionId':r[1],'loadId':str(r[2]).lower() if r[2] else None,
                'action':r[3],'version':r[4],'reason':r[5],'reportedBy':r[6],
                'serviceAccount':r[7],'requestId':r[8].lower(),'before':json.loads(r[9]),
                'after':json.loads(r[10]),'recordedAt':r[11]} for r in rows[:20]]
        return {'items':items,'nextBefore':items[-1]['auditId'] if len(rows)>20 else None,'storage':'sqlserver'}

    def confirm_initial(self,position,payload):
        value=validate_initial(position,payload)
        with connect(self.database) as db:
            # Serialize initial checks, including retries sharing a request ID.
            result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingInitialCheck',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;").fetchone()[0]
            if result<0:raise RuntimeError('Initial check is busy')
            old=db.execute('SELECT PositionId,AfterState,AuditId,PositionVersion FROM dbo.ParkingAudit WHERE RequestId=?',value['requestId']).fetchone()
            if old:
                if old[0]!=position or json.loads(old[1]).get('initialRequest')!=value:raise ValueError('Request ID reused with different details')
                return {'positionId':position,'version':old[3],'auditId':old[2],'storage':'sqlserver'}
            row=db.execute('SELECT State,Version FROM dbo.ParkingPositions WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=?',position).fetchone()
            active=db.execute('SELECT AssignmentId FROM dbo.ParkingAssignments WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=? AND EndedAt IS NULL',position).fetchone()
            derived=bool(row and row[0]=='available' and db.execute("SELECT 1 FROM dbo.ParkingAudit WHERE PositionId=? AND PositionVersion=? AND Action='released' AND JSON_VALUE(AfterState,'$.automatic')='true'",position,row[1]).fetchone())
            if not row or row[1]!=value['expectedVersion'] or (row[0]!='needs-check' and not derived) or active:
                raise Conflict('This space changed or is already confirmed. Refresh and check its current details.')
            load_id=None
            if value['status']=='occupied':
                load_id=str(uuid.uuid4());load=value['load']
                db.execute('INSERT INTO dbo.ParkingLoads (LoadId,WorkOrder,MaterialCode,Description,Quantity,Unit) VALUES (?,?,?,?,?,?)',load_id,load['workOrder'],load['materialCode'],load['description'],Decimal(load['quantity']),load['unit'])
                # The check time is not a known historical arrival time.
                db.execute("INSERT INTO dbo.ParkingAssignments (AssignmentId,LoadId,PositionId,State,PlacedAt) VALUES (?,?,?,'occupied',NULL)",str(uuid.uuid4()),load_id,position)
            version=row[1]+1
            db.execute('UPDATE dbo.ParkingPositions SET State=?,Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?',value['status'],version,position)
            before={'status':row[0],'version':row[1]}
            after={'status':value['status'],'version':version,'loadId':load_id,'load':value['load'],'initialRequest':value}
            audit=db.execute("INSERT INTO dbo.ParkingAudit (PositionId,LoadId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) OUTPUT INSERTED.AuditId VALUES (?,?,'initial-confirmed',?,?,?,?,?,?,?)",position,load_id,version,value['reason'],value['reportedBy'],getpass.getuser(),value['requestId'],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)).fetchone()[0]
        return {'positionId':position,'version':version,'auditId':audit,'storage':'sqlserver'}

    def open_all_available(self,payload):
        if not isinstance(payload,dict):payload={}
        reported_by=str(payload.get('reportedBy') or 'Supervisor').strip()[:80] or 'Supervisor'
        reason=str(payload.get('reason') or 'Bulk open all unchecked bays as available').strip()[:240] or 'Bulk open all unchecked bays as available'
        with connect(self.database) as db:
            result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingInitialCheck',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;").fetchone()[0]
            if result<0:raise RuntimeError('Parking service is busy')
            rows=db.execute("SELECT p.PositionId,p.State,p.Version FROM dbo.ParkingPositions p WITH (UPDLOCK,HOLDLOCK) WHERE p.State='needs-check' AND ((p.Lane='A' AND p.PositionNumber BETWEEN 1 AND 20) OR (p.Lane IN ('B','C') AND p.PositionNumber BETWEEN 1 AND 16)) AND NOT EXISTS (SELECT 1 FROM dbo.ParkingAssignments a WHERE a.PositionId=p.PositionId AND a.EndedAt IS NULL) ORDER BY p.Lane,p.PositionNumber").fetchall()
            opened=[]
            svc=getpass.getuser()
            for pos,state,ver in rows:
                new_ver=ver+1
                req_id=str(uuid.uuid4())
                db.execute("UPDATE dbo.ParkingPositions SET State='available',Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?",new_ver,pos)
                before={'status':state,'version':ver}
                after={'status':'available','version':new_ver,'loadId':None,'load':None,'bulkOpen':True}
                db.execute("INSERT INTO dbo.ParkingAudit (PositionId,LoadId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) VALUES (?,NULL,'initial-confirmed',?,?,?,?,?,?,?)",pos,new_ver,reason,reported_by,svc,req_id,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False))
                opened.append(pos)
        return {'openedCount':len(opened),'positions':opened,'storage':'sqlserver'}

    def retry_write_m(self,position,payload):
        value=validate_supervisor_action(position,payload)
        with connect(self.database) as db:
            result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingInitialCheck',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;").fetchone()[0]
            if result<0:raise RuntimeError('Parking service is busy')
            old=db.execute('SELECT PositionId,AfterState,AuditId,PositionVersion FROM dbo.ParkingAudit WHERE RequestId=?',value['requestId']).fetchone()
            if old:
                saved=json.loads(old[1])
                if old[0]!=position or saved.get('supervisorRequest')!=value:raise ValueError('Request ID reused with different details')
                return {'positionId':position,'version':old[3],'auditId':old[2],'row':saved.get('row'),'excelWriteState':'pending','storage':'sqlserver'}
            row=db.execute('SELECT State,Version FROM dbo.ParkingPositions WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=?',position).fetchone()
            active=db.execute("SELECT CONVERT(varchar(36),a.AssignmentId),CONVERT(varchar(36),a.LoadId),a.State,w.State,w.RowNumber,w.LastError,l.WorkOrder,l.MaterialCode FROM dbo.ParkingAssignments a WITH (UPDLOCK,HOLDLOCK) JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId JOIN dbo.ExcelPositionWrites w WITH (UPDLOCK,HOLDLOCK) ON w.AssignmentId=a.AssignmentId WHERE a.PositionId=? AND a.EndedAt IS NULL",position).fetchone()
            if not row or row[1]!=value['expectedVersion'] or row[0]!='reserved' or not active or active[3]!='review':
                raise Conflict('This space is not currently in Column M review state, or its version changed. Refresh and check again.')
            assignment_id,load_id,assign_state,write_state,excel_row,last_err,load_wo,load_mat=active
            claim=db.execute("SELECT c.SourceKey,c.RowNumber,r.CurrentEventId,r.Present,r.IsComplete,e.Payload FROM dbo.PlacementClaims c WITH (UPDLOCK,HOLDLOCK) JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE c.AssignmentId=? AND c.ClosedAt IS NULL",assignment_id).fetchone()
            if claim and claim[2] and claim[3] and claim[4] and claim[5]:
                cur_rec=json.loads(claim[5])
                if cur_rec.get('workOrder')==load_wo and (cur_rec.get('materialCode') or None)==(load_mat or None):
                    db.execute("UPDATE dbo.ScanSources SET ReviewRequired=0,LastError=NULL WHERE SourceKey=?",claim[0])
                    db.execute("UPDATE dbo.IncomingScanEvents SET Kind='pending' WHERE EventId=? AND Kind='review'",claim[2])
                    db.execute("UPDATE dbo.PlacementClaims SET EventId=? WHERE AssignmentId=? AND ClosedAt IS NULL",claim[2],assignment_id)
                    db.execute("UPDATE dbo.ExcelPositionWrites SET State='pending',SourceRecord=?,LastError=NULL,Attempts=0 WHERE AssignmentId=?",claim[5],assignment_id)
                else:
                    raise Conflict('The current Excel row no longer matches this bay Work Order / Material. Release this bay instead.')
            else:
                db.execute("UPDATE dbo.ExcelPositionWrites SET State='pending',LastError=NULL,Attempts=0 WHERE AssignmentId=?",assignment_id)
            version=row[1]+1
            db.execute('UPDATE dbo.ParkingPositions SET Version=?,UpdatedAt=SYSUTCDATETIME() WHERE PositionId=?',version,position)
            before={'status':row[0],'version':row[1],'assignmentId':assignment_id.lower(),'excelWriteState':write_state,'lastError':last_err}
            after={'status':row[0],'version':version,'assignmentId':assignment_id.lower(),'excelWriteState':'pending','row':excel_row,'retryWriteM':True,'supervisorRequest':value}
            audit=db.execute("INSERT INTO dbo.ParkingAudit (PositionId,LoadId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) OUTPUT INSERTED.AuditId VALUES (?,?,'reserved',?,?,?,?,?,?,?)",position,load_id,version,value['reason'],value['reportedBy'],getpass.getuser(),value['requestId'],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)).fetchone()[0]
        return {'positionId':position,'version':version,'auditId':audit,'row':excel_row,'excelWriteState':'pending','storage':'sqlserver'}

    def supervisor_release(self,position,payload):
        value=validate_supervisor_action(position,payload)
        with connect(self.database) as db:
            result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyParkingInitialCheck',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;").fetchone()[0]
            if result<0:raise RuntimeError('Parking service is busy')
            old=db.execute('SELECT PositionId,AfterState,AuditId,PositionVersion FROM dbo.ParkingAudit WHERE RequestId=?',value['requestId']).fetchone()
            if old:
                saved=json.loads(old[1])
                if old[0]!=position or saved.get('supervisorRequest')!=value:raise ValueError('Request ID reused with different details')
                return {'positionId':position,'version':old[3],'auditId':old[2],'status':'available','storage':'sqlserver'}
            row=db.execute('SELECT State,Version FROM dbo.ParkingPositions WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=?',position).fetchone()
            active=db.execute("SELECT CONVERT(varchar(36),AssignmentId),CONVERT(varchar(36),LoadId),State FROM dbo.ParkingAssignments WITH (UPDLOCK,HOLDLOCK) WHERE PositionId=? AND EndedAt IS NULL",position).fetchone()
            if not row or row[1]!=value['expectedVersion'] or row[0] not in ('reserved','occupied') or not active:
                raise Conflict('This space has no active assignment or its version changed. Refresh and check again.')
            assignment_id,load_id,assign_state=active
            db.execute("UPDATE dbo.ParkingAssignments SET State='released',EndedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment_id)
            db.execute("UPDATE dbo.PlacementClaims SET State='released',ClosedAt=SYSUTCDATETIME() WHERE AssignmentId=? AND ClosedAt IS NULL",assignment_id)
            version=row[1]+1
            db.execute("UPDATE dbo.ParkingPositions SET State='available',Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?",version,position)
            before={'status':row[0],'version':row[1],'assignmentId':assignment_id.lower(),'assignmentState':assign_state}
            after={'status':'available','version':version,'assignmentId':assignment_id.lower(),'automatic':False,'supervisorRelease':True,'supervisorRequest':value}
            audit=db.execute("INSERT INTO dbo.ParkingAudit (PositionId,LoadId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) OUTPUT INSERTED.AuditId VALUES (?,?,'released',?,?,?,?,?,?,?)",position,load_id,version,value['reason'],value['reportedBy'],getpass.getuser(),value['requestId'],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)).fetchone()[0]
        return {'positionId':position,'version':version,'auditId':audit,'status':'available','storage':'sqlserver'}

def validate_supervisor_action(position,payload):
    if not valid_position(position) or not isinstance(payload,dict) or set(payload)!={'expectedVersion','requestId','reportedBy','reason'}:raise ValueError('Invalid supervisor action')
    meta=validate_initial(position,{**payload,'status':'available','load':None})
    return {k:meta[k] for k in ('expectedVersion','requestId','reportedBy','reason')}

def validate_initial(position,payload):
    if not valid_position(position) or not isinstance(payload,dict) or set(payload)!={'expectedVersion','requestId','status','reportedBy','reason','load'}:raise ValueError('Invalid initial check')
    version=payload['expectedVersion']
    if type(version) is not int or not 0<=version<2147483647:raise ValueError('Invalid version')
    def text(value,minimum,maximum):
        if not isinstance(value,str):raise ValueError('Invalid text')
        result=value.strip()
        if not minimum<=len(result)<=maximum or len(result.encode('utf-16-le'))//2>maximum or any(ord(c)<32 for c in result):raise ValueError('Invalid text length')
        return result
    request=text(payload['requestId'],36,36)
    if str(uuid.UUID(request))!=request.lower():raise ValueError('Invalid request ID')
    status=payload['status']
    if status not in ('available','occupied'):raise ValueError('Choose empty or occupied')
    load=payload['load']
    if status=='available':
        if load is not None:raise ValueError('Empty space cannot have a load')
    else:
        if not isinstance(load,dict) or set(load)-{'workOrder','materialCode','description','quantity','unit'} or not {'workOrder','quantity','unit'}<=set(load):raise ValueError('Invalid load')
        quantity=load['quantity']
        if not isinstance(quantity,str) or re.fullmatch(r'[0-9]{1,15}(?:\.[0-9]{1,3})?',quantity) is None:raise ValueError('Quantity must be positive with up to three decimal places')
        try:amount=Decimal(quantity)
        except InvalidOperation:raise ValueError('Invalid quantity')
        if amount<=0 or amount>=Decimal('1000000000000000'):raise ValueError('Invalid quantity')
        if load['unit'] not in ('sets','pcs'):raise ValueError('Invalid unit')
        load={'workOrder':text(load['workOrder'],1,40),'materialCode':text('' if load.get('materialCode') is None else load['materialCode'],0,40) or None,'description':text('' if load.get('description') is None else load['description'],0,200) or None,'quantity':format(amount.normalize(),'f'),'unit':load['unit']}
    return {'expectedVersion':version,'requestId':request.lower(),'status':status,'reportedBy':text(payload['reportedBy'],2,80),'reason':text(payload['reason'],5,1000),'load':load}
