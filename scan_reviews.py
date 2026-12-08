"""Append-only review decisions. Never edits sources, resolves flags or moves loads."""
import getpass,json
from sqlserver_store import connect,DEFAULT_DATABASE
from placements import locks
from parking_store import validate_initial
from scan_queue import ScanQueue
from releases import loads,match
from record_validation import Conflict

REVIEW_SCHEMA="""
IF OBJECT_ID(N'dbo.ScanReviewNotes',N'U') IS NULL
CREATE TABLE dbo.ScanReviewNotes (
 NoteId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 ReviewVersion int NOT NULL,
 Decision varchar(16) NOT NULL, ReportedBy nvarchar(80) NOT NULL,
 Reason nvarchar(1000) NOT NULL, ServiceAccount nvarchar(256) NOT NULL,
 RequestId uniqueidentifier NOT NULL UNIQUE, RequestData nvarchar(max) NOT NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT(CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_ScanReviewVersion UNIQUE(EventId,ReviewVersion),
 CONSTRAINT CK_ScanReviewVersion CHECK(ReviewVersion>0),
 CONSTRAINT CK_ScanReviewDecision CHECK(Decision IN ('investigate','escalate','checked')),
 CONSTRAINT CK_ScanReviewJson CHECK(ISJSON(RequestData)=1));
"""
def initialize_reviews(db):db.execute(REVIEW_SCHEMA)
def positive(value):
 if type(value) is not int or not 0<value<=9223372036854775807:raise ValueError('Invalid event or cursor')
 return value

class ReviewStore:
 def __init__(self,database=DEFAULT_DATABASE):self.database=database
 def snapshot(self,source,before=None,scope='live'):
  if source not in ('station1','paint') or scope not in ('live','history','all'):raise ValueError('Source or review scope is not enabled')
  queue=ScanQueue(self.database) if source=='station1' else ScanQueue(self.database,profile='paint',sheet='PAINT IAM')
  with connect(self.database) as db:
   locks(db);data=queue.snapshot(before)
   state=db.execute('SELECT EventBoundary FROM dbo.ScanSources WHERE SourceKey=?',queue.source).fetchone();boundary=state[0] if state else 0
   relation='dbo.ScanSourceRows r JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId' if scope=='live' else 'dbo.IncomingScanEvents e'
   condition='e.SourceKey=?'+(' AND e.EventId>?' if scope=='live' else ' AND e.EventId<=?' if scope=='history' else '')
   params=[queue.source,boundary] if scope!='all' else [queue.source]
   rows=db.execute(f'SELECT TOP(51) e.EventId,e.Kind,e.Reason,e.Payload,CONVERT(nvarchar(40),e.RecordedAt,127) FROM {relation} WHERE {condition} AND (? IS NULL OR e.EventId<?) ORDER BY e.EventId DESC',*params,before,before).fetchall()
   data['counts']={'pending':0,'review':0}
   for kind,count in db.execute(f'SELECT e.Kind,COUNT(*) FROM {relation} WHERE {condition} GROUP BY e.Kind',*params):data['counts'][kind]=count
   candidates=loads(db) if source=='paint' else []
  data['scope']=scope
  data['items']=[{'id':r[0],'kind':r[1],'reason':r[2],'record':json.loads(r[3]),'observedAt':r[4],'historical':r[0]<=boundary} for r in rows[:50]]
  data['nextBefore']=rows[49][0] if len(rows)>50 else None
  if source=='paint':
   for item in data['items']:item['match']={'status':'review','reason':'This observation is before the live start and is historical only.'} if item['historical'] else match(item['record'],item['observedAt'],candidates,data['status']=='monitoring',item['kind'])
  return data
 def detail(self,event_id,before=None):
  positive(event_id)
  if before is not None:positive(before)
  with connect(self.database) as db:
   locks(db)
   row=db.execute('''SELECT e.SourceKey,e.RowNumber,e.Kind,e.Reason,e.Payload,
    CONVERT(nvarchar(40),e.RecordedAt,127),r.CurrentEventId,r.Present,r.Origin,s.ReviewRequired,
    CONVERT(nvarchar(40),s.LastReadAt,127),s.LastError,s.EventBoundary,CONVERT(nvarchar(40),s.LiveStartedAt,127)
    FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber
    JOIN dbo.ScanSources s ON s.SourceKey=e.SourceKey WHERE e.EventId=?''',event_id).fetchone()
   if not row or row[0] not in ('station1:Scan Mould','paint:PAINT IAM'):raise Conflict('The selected saved observation was not found. Refresh the list.')
   history=db.execute('''SELECT TOP(21) EventId,Kind,Reason,Payload,CONVERT(nvarchar(40),RecordedAt,127)
    FROM dbo.IncomingScanEvents WHERE SourceKey=? AND RowNumber=? AND (? IS NULL OR EventId<?) ORDER BY EventId DESC''',row[0],row[1],before,before).fetchall()
   version=db.execute('SELECT COUNT(*) FROM dbo.ScanReviewNotes WHERE EventId=?',event_id).fetchone()[0]
   notes=db.execute('''SELECT TOP(20) n.NoteId,n.EventId,n.ReviewVersion,n.Decision,n.ReportedBy,n.Reason,n.ServiceAccount,CONVERT(nvarchar(40),n.RecordedAt,127)
    FROM dbo.ScanReviewNotes n JOIN dbo.IncomingScanEvents e ON e.EventId=n.EventId WHERE e.SourceKey=? AND e.RowNumber=? ORDER BY n.NoteId DESC''',row[0],row[1]).fetchall()
   record=json.loads(row[4]);assignments=db.execute('''SELECT CONVERT(varchar(36),a.AssignmentId),a.PositionId,a.State,l.WorkOrder,l.MaterialCode,l.Quantity,l.Unit,
    CASE WHEN (c.SourceKey=? AND c.RowNumber=?) OR (u.SourceKey=? AND u.RowNumber=?) THEN 'source-row-link' ELSE 'same-order-only' END
    FROM dbo.ParkingAssignments a JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId
    LEFT JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId
    LEFT JOIN dbo.ReleaseUses u ON u.AssignmentId=a.AssignmentId
    WHERE (c.SourceKey=? AND c.RowNumber=?) OR (u.SourceKey=? AND u.RowNumber=?) OR (a.EndedAt IS NULL AND l.WorkOrder=?)
    ORDER BY a.StartedAt DESC''',row[0],row[1],row[0],row[1],row[0],row[1],row[0],row[1],record.get('workOrder','')).fetchall()
  return {'storage':'sqlserver','eventId':event_id,'source':row[0].split(':',1)[0],'sheet':row[0].split(':',1)[1],'row':row[1],
   'kind':row[2],'reason':row[3],'record':record,'observedAt':row[5],'currentEventId':row[6],'present':bool(row[7]),'origin':row[8],
   'sourceReviewRequired':bool(row[9]),'lastReadAt':row[10],'sourceError':row[11],'reviewVersion':version,'canSaveNote':row[6]==event_id,'historical':event_id<=row[12],'liveStartedAt':row[13],
   'history':[{'id':r[0],'kind':r[1],'reason':r[2],'record':json.loads(r[3]),'observedAt':r[4]} for r in history[:20]],
   'nextBefore':history[19][0] if len(history)>20 else None,
   'historyBoundary':'Historical baseline stores fingerprints only; values before the first saved change may be unavailable. Observation times are not physical movement times.',
   'notes':[{'id':r[0],'eventId':r[1],'version':r[2],'decision':r[3],'reportedBy':r[4],'reason':r[5],'serviceAccount':r[6],'recordedAt':r[7]} for r in notes],
   'notesBoundary':'Latest 20 decisions for this source row. Earlier decisions remain in SQL Server.',
   'assignments':[{'assignmentId':r[0].lower(),'positionId':r[1],'status':r[2],'workOrder':r[3],'materialCode':r[4],'quantity':format(r[5].normalize(),'f'),'unit':r[6],'relationship':r[7]} for r in assignments]}
 def save(self,event_id,payload):
  positive(event_id)
  fields={'expectedEventId','expectedReviewVersion','decision','reportedBy','reason','requestId'}
  if not isinstance(payload,dict) or set(payload)!=fields:raise ValueError('Invalid review fields')
  if type(payload['expectedEventId']) is not int or payload['expectedEventId']!=event_id:raise ValueError('Invalid expected event')
  version=payload['expectedReviewVersion']
  if type(version) is not int or not 0<=version<2147483647 or payload['decision'] not in ('investigate','escalate','checked'):raise ValueError('Invalid review decision or version')
  meta=validate_initial('A1',{'expectedVersion':version,'requestId':payload['requestId'],'reportedBy':payload['reportedBy'],'reason':payload['reason'],'status':'available','load':None})
  value={**payload,'requestId':meta['requestId'],'reportedBy':meta['reportedBy'],'reason':meta['reason']}
  with connect(self.database) as db:
   locks(db)
   old=db.execute('SELECT EventId,ReviewVersion,RequestData FROM dbo.ScanReviewNotes WHERE RequestId=?',value['requestId']).fetchone()
   if old:
    if json.loads(old[2])!=value:raise ValueError('Request ID reused with different review details')
    return {'storage':'sqlserver','eventId':old[0],'reviewVersion':old[1],'parkingChanged':False}
   row=db.execute('''SELECT r.CurrentEventId,e.SourceKey FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber WHERE e.EventId=?''',event_id).fetchone()
   if not row or row[0]!=event_id or row[1] not in ('station1:Scan Mould','paint:PAINT IAM'):raise Conflict('The source row changed. Close and refresh before recording a decision.')
   actual=db.execute('SELECT COUNT(*) FROM dbo.ScanReviewNotes WHERE EventId=?',event_id).fetchone()[0]
   if actual!=version:raise Conflict('Another reviewer added a decision. Close and reopen to read it first.')
   db.execute('INSERT INTO dbo.ScanReviewNotes (EventId,ReviewVersion,Decision,ReportedBy,Reason,ServiceAccount,RequestId,RequestData) VALUES (?,?,?,?,?,?,?,?)',event_id,version+1,value['decision'],value['reportedBy'],value['reason'],getpass.getuser(),value['requestId'],json.dumps(value,ensure_ascii=False))
  return {'storage':'sqlserver','eventId':event_id,'reviewVersion':version+1,'parkingChanged':False}

 def approve(self,event_id,payload):
  positive(event_id)
  fields={'expectedEventId','expectedReviewVersion','reportedBy','reason','requestId'}
  if not isinstance(payload,dict) or set(payload)!=fields:raise ValueError('Invalid approval fields')
  if type(payload['expectedEventId']) is not int or payload['expectedEventId']!=event_id:raise ValueError('Invalid expected event')
  version=payload['expectedReviewVersion']
  if type(version) is not int or not 0<=version<2147483647:raise ValueError('Invalid review version')
  meta=validate_initial('A1',{'expectedVersion':version,'requestId':payload['requestId'],'reportedBy':payload['reportedBy'],'reason':payload['reason'],'status':'available','load':None})
  value={**payload,'action':'approve-queue','requestId':meta['requestId'],'reportedBy':meta['reportedBy'],'reason':meta['reason']}
  with connect(self.database) as db:
   locks(db)
   old=db.execute('SELECT EventId,ReviewVersion,RequestData FROM dbo.ScanReviewNotes WHERE RequestId=?',value['requestId']).fetchone()
   if old:
    if json.loads(old[2])!=value:raise ValueError('Request ID reused with different approval details')
    return {'storage':'sqlserver','eventId':old[0],'reviewVersion':old[1],'kind':'pending'}
   row=db.execute('''SELECT r.CurrentEventId,e.SourceKey,e.RowNumber,e.Kind,r.Present,r.IsComplete,s.EventBoundary
    FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber
    JOIN dbo.ScanSources s ON s.SourceKey=e.SourceKey WHERE e.EventId=?''',event_id).fetchone()
   if not row or row[0]!=event_id or row[1] not in ('station1:Scan Mould','paint:PAINT IAM'):
    raise Conflict('The source row changed. Close and refresh before approving.')
   if not row[4] or not row[5] or event_id<=row[6] or row[3]!='review':
    raise Conflict('Only current complete live review rows can be approved into the automatic queue.')
   actual=db.execute('SELECT COUNT(*) FROM dbo.ScanReviewNotes WHERE EventId=?',event_id).fetchone()[0]
   if actual!=version:raise Conflict('Another reviewer updated this item. Refresh and review first.')
   db.execute('INSERT INTO dbo.ScanReviewNotes (EventId,ReviewVersion,Decision,ReportedBy,Reason,ServiceAccount,RequestId,RequestData) VALUES (?,?,?,?,?,?,?,?)',event_id,version+1,'checked',value['reportedBy'],value['reason'],getpass.getuser(),value['requestId'],json.dumps(value,ensure_ascii=False))
   db.execute('UPDATE dbo.ScanSources SET ReviewRequired=0,LastError=NULL WHERE SourceKey=?',row[1])
   db.execute("UPDATE dbo.IncomingScanEvents SET Kind='pending' WHERE EventId=?",event_id)
  return {'storage':'sqlserver','eventId':event_id,'reviewVersion':version+1,'kind':'pending'}
