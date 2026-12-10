"""Infer whole-load departures from later, uniquely matched PAINT IAM scans."""
import json,uuid
from datetime import datetime
from decimal import Decimal,InvalidOperation
from excel_writeback import ExcelWriteback,file_identity
from placements import locks,audit
from releases import PAINT_SOURCE,public_candidate
from scan_queue import SOURCE,review_current
from sqlserver_store import DEFAULT_DATABASE
from automation_guard import guarded_transaction,source_state,identities_match,snapshots_current
from record_validation import Conflict


def later_or_equal(value,reference):
    try:
        observed=datetime.fromisoformat(value);start=datetime.fromisoformat(reference)
        return observed.utcoffset() is not None and start.utcoffset() is not None and observed>=start
    except (TypeError,ValueError,OverflowError):return False


def automatic_candidates(db):
    cursor=db.execute("""SELECT CONVERT(varchar(36),a.AssignmentId) AS assignmentId,a.PositionId AS positionId,p.Version AS version,
      a.State AS assignmentState,p.State AS positionState,l.WorkOrder AS workOrder,l.MaterialCode AS materialCode,
      l.Quantity AS quantity,l.Unit AS unit,CONVERT(nvarchar(40),COALESCE(a.PlacedAt,p.LastConfirmedAt),127) AS confirmedAt,
      CONVERT(varchar(36),a.LoadId) AS loadId,c.State AS claimState,c.EventId AS claimEvent,r.CurrentEventId AS currentEvent,
      r.Present AS present,r.IsComplete AS complete,e.Kind AS eventKind,s.ReviewRequired AS sourceReview,s.EventBoundary AS boundary,
      s.LastError AS sourceError,CASE WHEN s.LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME()) THEN 1 ELSE 0 END AS sourceFresh,
      w.State AS instructionState,CONVERT(nvarchar(40),w.WrittenAt,127) AS instructionSavedAt,
      c.RowNumber AS incomingRow,original.Payload AS incomingPayload,CONVERT(varchar(36),paint.ActiveStartId) AS liveStartId,
      CASE WHEN c.ClosedAt IS NULL THEN 1 ELSE 0 END AS claimOpen
      FROM dbo.ParkingAssignments a JOIN dbo.ParkingPositions p ON p.PositionId=a.PositionId
      JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId
      LEFT JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId
      LEFT JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber
      LEFT JOIN dbo.ScanSources s ON s.SourceKey=c.SourceKey
      LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId
      LEFT JOIN dbo.IncomingScanEvents original ON original.EventId=c.EventId
      LEFT JOIN dbo.ExcelPositionWrites w ON w.AssignmentId=a.AssignmentId
      LEFT JOIN dbo.ScanSources paint ON paint.SourceKey='paint:PAINT IAM'
      WHERE a.EndedAt IS NULL""")
    fields=[column[0] for column in cursor.description];result=[]
    for row in cursor.fetchall():
        c=dict(zip(fields,row));c['assignmentId']=c['assignmentId'].lower();c['loadId']=c['loadId'].lower()
        c['quantity']=format(c['quantity'].normalize(),'f')
        if c['claimState'] is None:c['incomingCurrent']=True
        else:
            expected='reserved' if c['assignmentState']=='reserved' else 'placed'
            c['incomingCurrent']=bool(c['claimState']==expected and c['claimOpen'] and c['claimEvent']==c['currentEvent']
              and c['claimEvent']>c['boundary'] and c['present'] and c['complete'] and c['eventKind']=='pending'
              and not c['sourceReview'] and c['sourceError'] is None and c['sourceFresh'])
        c['incomingRecord']=json.loads(c.pop('incomingPayload')) if c['incomingPayload'] else None
        result.append(c)
    return result


def automatic_match(record,observed_at,candidates,ready):
    def review(reason):return {'status':'review','reason':reason}
    if not ready:return review('Automatic release awaits a shared live start and fresh source reads.')
    if not record.get('complete'):return review('The saved Paint row is incomplete or needs review.')
    options=[c for c in candidates if c['workOrder']==record.get('workOrder')]
    if not options:return {'status':'unmatched','reason':'No active load has this work order. Nothing can be released.'}
    if len(options)!=1:return review('More than one active load has this work order. Automatic release will not choose a space.')
    c=options[0];state=c['assignmentState']
    if state!=c['positionState'] or state not in ('reserved','occupied'):return review('The assigned space changed or needs review.')
    if not c['incomingCurrent']:return review('The incoming source for this load changed or requires review.')
    if state=='reserved' and c['instructionState']!='saved':return review('The assigned Excel instruction is not saved or needs review. The space stays held.')
    if not c['materialCode'] or c['materialCode']!=record.get('materialCode'):return review('Material codes do not match. No space was released.')
    try:quantity=Decimal(c['quantity'])==Decimal(record.get('quantity',''))
    except (InvalidOperation,TypeError):quantity=False
    if not quantity or c['unit']!=record.get('unit'):return review('The whole-load quantity and unit must match. Partial loads stay held.')
    reference=c['instructionSavedAt'] if state=='reserved' else c['confirmedAt']
    if not later_or_equal(observed_at,reference) or not later_or_equal(record.get('sourceSavedAt'),reference):
        return review('This Paint scan was saved or observed before the assignment was ready, or its save time is missing. The space stays held.')
    if not c.get('liveStartId') or record.get('absenceStartId')!=c['liveStartId'] or not later_or_equal(record.get('absenceWitnessAt'),reference) or not later_or_equal(observed_at,record.get('absenceWitnessAt')):
        return review('No post-ready snapshot proves this Paint row was new or completed later. The space stays held for review.')
    return {'status':'matched','reason':'One whole load matches a later PAINT IAM scan. Automatic release is awaiting processing.',**public_candidate(c)}



def reconcile_scan_availability(db,observations):
    rows=db.execute("""SELECT CONVERT(varchar(36),a.AssignmentId),CONVERT(varchar(36),a.LoadId),p.PositionId,p.Version,
      u.EventId,u.RowNumber,e.Payload,r.CurrentEventId,r.Present,r.IsComplete,s.ReviewRequired
      FROM dbo.ReleaseUses u JOIN dbo.ParkingAssignments a ON a.AssignmentId=u.AssignmentId
      JOIN dbo.ParkingPositions p ON p.PositionId=a.PositionId
      JOIN dbo.ParkingAudit audit ON audit.RequestId=u.RequestId AND audit.PositionVersion=p.Version
      JOIN dbo.IncomingScanEvents e ON e.EventId=u.EventId
      JOIN dbo.ScanSourceRows r ON r.SourceKey=u.SourceKey AND r.RowNumber=u.RowNumber
      JOIN dbo.ScanSources s ON s.SourceKey=u.SourceKey
      WHERE u.SourceKey=? AND a.State='released' AND p.State='available'
      AND JSON_VALUE(audit.AfterState,'$.automatic')='true'
      AND NOT EXISTS(SELECT 1 FROM dbo.ParkingAssignments currentLoad WHERE currentLoad.PositionId=p.PositionId AND currentLoad.EndedAt IS NULL)""",PAINT_SOURCE).fetchall()
    for r in rows:
        record=json.loads(r[6]);current=observations.get(r[5])
        valid=r[4]==r[7] and r[8] and r[9] and not r[10] and current and current.get('sourceCells')==record.get('sourceCells')
        if valid:continue
        review_current(db,r[4],'Paint release evidence changed. The derived free space needs a physical check.')
        version=r[3]+1
        db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=?,LastConfirmedAt=NULL,UpdatedAt=SYSUTCDATETIME() WHERE PositionId=?",version,r[2])
        value={'expectedVersion':r[3],'requestId':str(uuid.uuid4()),'reportedBy':'Automatic PAINT IAM release',
               'reason':'Paint release evidence changed; scan-derived availability is unconfirmed','action':'invalidate-scan-availability'}
        receipt={'storage':'sqlserver','assignmentId':r[0].lower(),'positionId':r[2],'version':version,'status':'needs-check'}
        audit(db,r[2],r[1].lower(),'marked-unconfirmed',value,{'status':'available','version':r[3]},receipt,
              {'automatic':True,'physicalEmptyCheck':False,'invalidatedPaintEventId':r[4]})

class AutomaticRelease:
    def __init__(self,database=DEFAULT_DATABASE,writer=None,file_locker=None):
        self.database=database;self.writer=writer or ExcelWriteback(database);self.last_check_ready=False;self.file_locker=file_locker

    def ready(self,db):
        rows=db.execute("""SELECT SourceKey,CONVERT(varchar(36),ActiveStartId),CONVERT(nvarchar(40),LiveStartedAt,127),FileIdentity
          FROM dbo.ScanSources WHERE SourceKey IN (?,?) AND ActiveStartId IS NOT NULL AND LiveStartedAt IS NOT NULL
          AND ReviewRequired=0 AND LastError IS NULL AND LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME())""",SOURCE,PAINT_SOURCE).fetchall()
        if len(rows)!=2 or rows[0][1]!=rows[1][1]:return False
        config=self.writer.reader.configuration()
        return all(config.get(r[0].split(':',1)[0]) and file_identity(config[r[0].split(':',1)[0]])==r[3] for r in rows)

    def tick(self):
        try:return self._tick()
        except (OSError,ValueError,RuntimeError,Conflict):
            self.last_check_ready=False
            return None

    def _tick(self):
        self.last_check_ready=False
        with guarded_transaction(self.database,self.writer.reader,self.file_locker) as (db,snapshots):
            if snapshots is None:return None
            state=source_state(db)
            if not identities_match(state,snapshots):return None
            observations={r['row']:r for r in snapshots['paint']['records']}
            reconcile_scan_availability(db,observations)
            target=self.writer.reader.configuration().get('station1')
            if not target:return None
            checked=self.writer.reconcile_automatic(db,target)
            def _same_row(actual, exp_rec):
                if not actual or not exp_rec:
                    return False
                if actual.get('sourceCells') == exp_rec.get('sourceCells') and isinstance(exp_rec.get('sourceCells'), dict):
                    return True
                return (
                    (actual.get('workOrder') or '') == (exp_rec.get('workOrder') or '')
                    and (actual.get('materialCode') or '') == (exp_rec.get('materialCode') or '')
                    and (actual.get('description') or '') == (exp_rec.get('description') or '')
                    and str(actual.get('quantity') or '') == str(exp_rec.get('quantity') or '')
                )
            for pending in db.execute("""SELECT e.EventId,e.RowNumber,e.Payload FROM dbo.IncomingScanEvents e
              JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber AND r.CurrentEventId=e.EventId
              JOIN dbo.ScanSources s ON s.SourceKey=e.SourceKey WHERE e.SourceKey=? AND e.Kind='pending'
              AND e.EventId>s.EventBoundary AND NOT EXISTS(SELECT 1 FROM dbo.ReleaseUses u WHERE u.SourceKey=e.SourceKey AND u.RowNumber=e.RowNumber)""",PAINT_SOURCE).fetchall():
                exp_rec=json.loads(pending[2]);current=observations.get(pending[1])
                if not isinstance(exp_rec.get('sourceCells'),dict) or not _same_row(current,exp_rec):
                    review_current(db,pending[0],'Paint row identity changed or is missing. Automatic release is held for review.')
            if not snapshots_current(source_state(db),snapshots) or not self.ready(db):return None
            incoming={r['row']:r for r in snapshots['station1']['records']}
            candidates=automatic_candidates(db)
            for c in candidates:
                if c['incomingRow'] is not None:
                    actual=incoming.get(c['incomingRow']);expected=c['incomingRecord']
                    if not _same_row(actual,expected):c['incomingCurrent']=False
                if c['assignmentState']=='reserved' and not checked.get(c['assignmentId'],False):c['incomingCurrent']=False
            self.last_check_ready=True
            events=db.execute("""SELECT TOP(50) e.EventId,e.RowNumber,e.Payload,CONVERT(nvarchar(40),e.RecordedAt,127)
              FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber AND r.CurrentEventId=e.EventId
              JOIN dbo.ScanSources s ON s.SourceKey=e.SourceKey
              WHERE e.SourceKey=? AND e.Kind='pending' AND r.Present=1 AND r.IsComplete=1 AND r.Origin='new' AND e.EventId>s.EventBoundary
              AND NOT EXISTS(SELECT 1 FROM dbo.ReleaseUses u WHERE u.SourceKey=r.SourceKey AND u.RowNumber=r.RowNumber)
              AND EXISTS(SELECT 1 FROM dbo.ParkingAssignments a JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId WHERE a.EndedAt IS NULL AND l.WorkOrder=r.WorkOrder)
              ORDER BY e.RowNumber,e.EventId""",PAINT_SOURCE).fetchall()
            if not events:return None
            for event in events:
                record=json.loads(event[2]);current=observations.get(event[1])
                if not isinstance(record.get('sourceCells'),dict) or not _same_row(current,record):
                    review_current(db,event[0],'Paint row identity changed or is missing. Automatic release is held for review.')
                    continue
                proposed=automatic_match(record,event[3],candidates,True)
                if proposed['status']!='matched':continue
                c=next(c for c in candidates if c['assignmentId']==proposed['assignmentId'])
                position=c['positionId'];assignment=c['assignmentId'];version=c['version']+1
                value={'expectedVersion':c['version'],'requestId':str(uuid.uuid4()),'reportedBy':'Automatic PAINT IAM release',
                       'reason':'Later PAINT IAM scan uniquely matches the complete assigned load','action':'automatic-release',
                       'eventId':event[0],'assignmentId':assignment}
                db.execute("UPDATE dbo.ParkingAssignments SET State='released',EndedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
                db.execute("UPDATE dbo.PlacementClaims SET State='released',ClosedAt=SYSUTCDATETIME() WHERE AssignmentId=? AND ClosedAt IS NULL",assignment)
                db.execute("UPDATE dbo.ParkingPositions SET State='available',Version=?,UpdatedAt=SYSUTCDATETIME(),LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?",version,position)
                db.execute('INSERT INTO dbo.ReleaseUses (SourceKey,RowNumber,EventId,AssignmentId,RequestId) VALUES (?,?,?,?,?)',PAINT_SOURCE,event[1],event[0],assignment,value['requestId'])
                receipt={'storage':'sqlserver','assignmentId':assignment,'positionId':position,'version':version,'status':'available'}
                audit(db,position,c['loadId'],'released',value,{'status':c['positionState'],'version':c['version'],'assignmentId':assignment},receipt,
                      {'automatic':True,'physicalEmptyCheck':False,'availabilityBasis':'paint-scan','paintEventId':event[0],
                       'paintRow':event[1],'paintSourceSavedAt':record['sourceSavedAt'],'departedLoadId':c['loadId']})
                return receipt

    reconcile_available=staticmethod(reconcile_scan_availability)
