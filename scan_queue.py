"""Persistent observations of saved Station 1 and enabled Paint rows. Never places or releases loads."""
import hashlib,json,os,re
import pyodbc
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from sqlserver_store import connect,DEFAULT_DATABASE

SOURCE='station1:Scan Mould'
UNFENCED=object()
SCAN_SCHEMA="""
IF OBJECT_ID(N'dbo.ScanSources',N'U') IS NULL
CREATE TABLE dbo.ScanSources (
 SourceKey varchar(60) NOT NULL PRIMARY KEY, FileIdentity char(64) NULL,
 BaselineAt datetimeoffset(6) NULL, LastReadAt datetimeoffset(6) NULL,
 LastAttemptAt datetimeoffset(6) NULL, SourceSavedAt datetimeoffset(6) NULL,
 LatestSha char(64) NULL, Revision int NOT NULL DEFAULT 0,
 HighRow int NOT NULL DEFAULT 0, ReviewRequired bit NOT NULL DEFAULT 0,
 LastError nvarchar(300) NULL,
 CONSTRAINT CK_ScanRevision CHECK(Revision>=0 AND HighRow>=0));
IF OBJECT_ID(N'dbo.IncomingScanEvents',N'U') IS NULL
CREATE TABLE dbo.IncomingScanEvents (
 EventId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 SourceKey varchar(60) NOT NULL REFERENCES dbo.ScanSources(SourceKey),
 RowNumber int NOT NULL, Revision int NOT NULL,
 Kind varchar(8) NOT NULL, Reason nvarchar(200) NOT NULL,
 Payload nvarchar(max) NOT NULL, BeforeFingerprint char(64) NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_IncomingRowRevision UNIQUE(SourceKey,RowNumber,Revision),
 CONSTRAINT CK_IncomingKind CHECK(Kind IN ('pending','review')),
 CONSTRAINT CK_IncomingJson CHECK(ISJSON(Payload)=1));
IF OBJECT_ID(N'dbo.ScanSourceRows',N'U') IS NULL
CREATE TABLE dbo.ScanSourceRows (
 SourceKey varchar(60) NOT NULL REFERENCES dbo.ScanSources(SourceKey),
 RowNumber int NOT NULL, Fingerprint char(64) NOT NULL,
 Origin varchar(8) NOT NULL, IsComplete bit NOT NULL,
 WorkOrder varchar(40) NOT NULL, Present bit NOT NULL DEFAULT 1,
 CurrentEventId bigint NULL REFERENCES dbo.IncomingScanEvents(EventId),
 CONSTRAINT PK_ScanSourceRows PRIMARY KEY(SourceKey,RowNumber),
 CONSTRAINT CK_ScanOrigin CHECK(Origin IN ('baseline','new')));
"""

def initialize_scan_queue(db):
 db.execute(SCAN_SCHEMA)
 db.execute("IF COL_LENGTH(N'dbo.ScanSources',N'SnapshotStartedAt') IS NULL ALTER TABLE dbo.ScanSources ADD SnapshotStartedAt datetimeoffset(6) NULL;")
 from live_start_schema import initialize_live_start
 initialize_live_start(db)
def lock(db,source=None):
 resource='TrolleySavedScans:'+source if source else 'TrolleySavedScans'
 result=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource=?,@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=10000; SELECT @r;",resource).fetchone()[0]
 if result<0:raise RuntimeError('Saved scan observer is busy')
_NORM_ROW_CACHE = {}
_PREV_ROWS_CACHE = {}  # (database, source) -> (revision, dict_of_rows)

def _canon_val(v):
 if isinstance(v,str) and (re.fullmatch(r'-?\d+(?:\.\d+)?[eE][+-]?\d+',v) or re.fullmatch(r'-?\d+\.\d{10,}',v)):
  try:return f'{float(v):.12g}'
  except ValueError:return v
 return v
def fingerprint(value):return hashlib.sha256(json.dumps({k:_canon_val(v) for k,v in value.items() if k!='sourceCells'},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def normalize(records):
 if not isinstance(records,list) or len(records)>300000:raise ValueError('Invalid source records')
 result={}
 for raw in records:
  number=raw.get('row')
  if type(number) is not int or not 2<=number<=1048576 or number in result:raise ValueError('Invalid source row')
  order=raw.get('workOrder')
  if not isinstance(order,str) or len(order)>1000:raise ValueError('Invalid source order')
  material=raw.get('materialCode');description=raw.get('description');quantity=raw.get('quantity','')
  if not isinstance(quantity,str) or any(v is not None and not isinstance(v,str) for v in [material,description]):raise ValueError('Invalid source values')
  if number<18080 and 'sourceCells' in raw:
   ck=(number,order,material,description,quantity)
   hit=_NORM_ROW_CACHE.get(ck)
   if hit is not None:
    base_val,sha=hit
    val={**base_val,'sourceCells':raw['sourceCells']}
    result[number]=(val,sha)
    continue
  complete=False
  try:
   amount=Decimal(quantity)
   valid=amount.is_finite() and 0<amount<Decimal('1000000000000000') and amount==amount.quantize(Decimal('.001'))
   if valid:quantity=format(amount.normalize(),'f')
   complete=bool(valid and re.fullmatch(r'60[0-9]{7}',order) and isinstance(material,str) and re.fullmatch(r'220[0-9]{6}',material) and (description is None or len(description.encode('utf-16-le'))//2<=200))
  except InvalidOperation:pass
  value={'row':number,'workOrder':order,'materialCode':material,'description':description,'quantity':quantity,'unit':'sets','complete':complete}
  sha=fingerprint(value)
  if number<18080 and len(_NORM_ROW_CACHE)<40000:
   _NORM_ROW_CACHE[(number,order,material,description,raw.get('quantity',''))]=(dict(value),sha)
  if 'sourceCells' in raw:
   cells=raw['sourceCells']
   if not isinstance(cells,dict) or set(cells)!=set('ABCDEFGHIJKL'):raise ValueError('Invalid source row identity')
   for cell in cells.values():
    if not isinstance(cell,dict) or set(cell)-{'shared'}!={'type','value','formula'} or cell['type'] not in ('blank','number','text') or not isinstance(cell['value'],str) or len(cell['value'])>32767 or (cell['formula'] is not None and (not isinstance(cell['formula'],str) or len(cell['formula'])>8192)):raise ValueError('Invalid source cell identity')
    if 'shared' in cell and (not isinstance(cell['shared'],dict) or set(cell['shared'])!={'base','formula'} or not isinstance(cell['shared']['base'],str) or re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]{0,6}',cell['shared']['base']) is None or not isinstance(cell['shared']['formula'],str) or not 1<=len(cell['shared']['formula'])<=8192):raise ValueError('Invalid shared formula identity')
   value['sourceCells']=cells
  result[number]=(value,sha)
 return result

def stored_order(value):
 order=value['workOrder']
 return order if re.fullmatch(r'60[0-9]{7}',order) else ''

def review_current(db,event_id,reason):
 # Caller holds the saved-scan lock. Preserve the original event and append a
 # visible review instead of repeatedly blocking later valid incoming rows.
 row=db.execute('SELECT e.SourceKey,e.RowNumber,e.Payload,r.Fingerprint,s.Revision FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey WHERE e.EventId=? AND r.CurrentEventId=e.EventId AND e.Kind=\'pending\'',event_id).fetchone()
 if row is None:return
 revision=row[4]+1
 current=db.execute("INSERT INTO dbo.IncomingScanEvents (SourceKey,RowNumber,Revision,Kind,Reason,Payload,BeforeFingerprint) OUTPUT INSERTED.EventId VALUES (?,?,?,'review',?,?,?)",row[0],row[1],revision,reason,row[2],row[3]).fetchone()[0]
 db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=? WHERE SourceKey=? AND RowNumber=?',current,row[0],row[1])
 db.execute('UPDATE dbo.ScanSources SET Revision=? WHERE SourceKey=?',revision,row[0])
def can_complete(old,value):
 return old[2]=='new' and not old[3] and old[6] is None and (not old[4] or value['workOrder']==old[4])

class ScanQueue:
 def __init__(self,database=DEFAULT_DATABASE,profile='station1',sheet='Scan Mould'):
  if (profile,sheet) not in [('station1','Scan Mould'),('paint','PAINT IAM')]:raise ValueError('Observer sheet is not enabled')
  self.database=database;self.profile=profile;self.sheet=sheet;self.source=profile+':'+sheet
 def apply(self,data,identity,expected_start=UNFENCED):
  if data.get('sourceId')!=self.profile or data.get('sheet')!=self.sheet or not re.fullmatch('[0-9a-f]{64}',identity) or not re.fullmatch('[0-9a-f]{64}',data.get('sha256','')):raise ValueError('Invalid source identity')
  datetime.fromisoformat(data['fileModifiedAt'])
  snapshot_started=data.get('snapshotStartedAt')
  if snapshot_started is not None and datetime.fromisoformat(snapshot_started).utcoffset() is None:raise ValueError('Snapshot time requires an explicit time zone')
  with connect(self.database) as db:
   lock(db,self.source)
   state=db.execute('SELECT FileIdentity,CONVERT(nvarchar(40),BaselineAt,127),Revision,HighRow,ReviewRequired,LatestSha,EventBoundary,CONVERT(varchar(36),ActiveStartId),CONVERT(nvarchar(40),SnapshotStartedAt,127) FROM dbo.ScanSources WITH (UPDLOCK,HOLDLOCK) WHERE SourceKey=?',self.source).fetchone()
   if expected_start is not UNFENCED and expected_start!=(state[7] if state else None):return False
   if state and state[1] is not None and state[0]==identity and state[5]==data['sha256']:
    db.execute('UPDATE dbo.ScanSources SET LastReadAt=SYSUTCDATETIME(),LastAttemptAt=SYSUTCDATETIME(),SourceSavedAt=?,LastError=NULL,SnapshotStartedAt=? WHERE SourceKey=?',data['fileModifiedAt'],snapshot_started,self.source);return False
   rows=normalize(data['records'])
   if not state or state[1] is None:
    if not state:db.execute('INSERT INTO dbo.ScanSources (SourceKey) VALUES (?)',self.source)
    db.execute('UPDATE dbo.ScanSources SET FileIdentity=?,BaselineAt=SYSUTCDATETIME(),LastReadAt=SYSUTCDATETIME(),LastAttemptAt=SYSUTCDATETIME(),SourceSavedAt=?,LatestSha=?,Revision=1,HighRow=?,LastError=NULL,SnapshotStartedAt=? WHERE SourceKey=?',identity,data['fileModifiedAt'],data['sha256'],max(rows,default=0),snapshot_started,self.source)
    if rows:
     cursor=db.cursor();cursor.fast_executemany=True
     cursor.executemany("INSERT INTO dbo.ScanSourceRows (SourceKey,RowNumber,Fingerprint,Origin,IsComplete,WorkOrder) VALUES (?,?,?,'baseline',?,?)",[(self.source,n,sha,value['complete'],stored_order(value)) for n,(value,sha) in rows.items()])
    _PREV_ROWS_CACHE.pop((self.database,self.source),None)
    return True
   if state[0]!=identity:
    db.execute("UPDATE dbo.ScanSources SET ReviewRequired=1,LastError='Configured saved source file changed. The historical baseline was retained; source review is required.',LastAttemptAt=SYSUTCDATETIME() WHERE SourceKey=?",self.source)
    return False
   prev_key=(self.database,self.source)
   cached_prev=_PREV_ROWS_CACHE.get(prev_key)
   if cached_prev is not None and cached_prev[0]==state[2]:
    previous=dict(cached_prev[1])
   else:
    previous={r[0]:tuple(r) for r in db.execute('SELECT r.RowNumber,r.Fingerprint,r.Origin,r.IsComplete,r.WorkOrder,r.Present,r.CurrentEventId,e.Kind FROM dbo.ScanSourceRows r LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE r.SourceKey=?',self.source).fetchall()}
   revision=state[2]+1;source_review=bool(state[4])
   orders={}
   for value,_ in rows.values():orders[value['workOrder']]=orders.get(value['workOrder'],0)+1
   def event(number,value,kind,reason,before):
    old_row=previous.get(number)
    witness=state[8] if old_row is None or not old_row[3] else None
    payload={**value,'sourceSavedAt':data['fileModifiedAt'],'absenceWitnessAt':witness,'absenceStartId':state[7]}
    return db.execute('INSERT INTO dbo.IncomingScanEvents (SourceKey,RowNumber,Revision,Kind,Reason,Payload,BeforeFingerprint) OUTPUT INSERTED.EventId VALUES (?,?,?,?,?,?,?)',self.source,number,revision,kind,reason,json.dumps(payload,ensure_ascii=False),before).fetchone()[0]
   new_prev=dict(previous)
   for number,(value,sha) in sorted(rows.items()):
    old=previous.get(number);event_id=old[6] if old else None;ev_kind=old[7] if old else None
    changed=old is not None and (old[1]!=sha or not old[5])
    completion=bool(changed and can_complete(old,value))
    gap_insert=bool(old is None and number<=state[3])
    review_existing=bool(old and old[2]=='new' and old[6] and old[6]>state[6] and old[7]=='pending' and (source_review or orders[value['workOrder']]>1))
    if not old or changed or review_existing:
     if review_existing:
      reason='Repeated work order. Confirm whether this is a separate physical load.' if orders[value['workOrder']]>1 else 'Source edits or missing rows require review.'
      ev_kind='review';event_id=event(number,value,ev_kind,reason,old[1])
     elif changed and not completion:
      ev_kind='review';event_id=event(number,value,ev_kind,'Existing saved row changed. Check its history before using it.',old[1])
     elif value['complete']:
      duplicate=orders[value['workOrder']]>1
      ev_kind='review' if source_review or duplicate or gap_insert else 'pending'
      reason='Repeated work order. Confirm whether this is a separate physical load.' if duplicate else ('Source edits, missing rows or replacement require review.' if (source_review or gap_insert) else 'New completed saved row. Awaiting worker review and placement.')
      event_id=event(number,value,ev_kind,reason,old[1] if old else None)
     wo_stored=stored_order(value)
     if old:
      db.execute('UPDATE dbo.ScanSourceRows SET Fingerprint=?,IsComplete=?,WorkOrder=?,Present=1,CurrentEventId=? WHERE SourceKey=? AND RowNumber=?',sha,value['complete'],wo_stored,event_id,self.source,number)
      new_prev[number]=(number,sha,old[2],value['complete'],wo_stored,True,event_id,ev_kind)
     else:
      db.execute("INSERT INTO dbo.ScanSourceRows (SourceKey,RowNumber,Fingerprint,Origin,IsComplete,WorkOrder,CurrentEventId) VALUES (?,?,?,'new',?,?,?)",self.source,number,sha,value['complete'],wo_stored,event_id)
      new_prev[number]=(number,sha,'new',value['complete'],wo_stored,True,event_id,ev_kind)
   for number,old in previous.items():
    if old[5] and number not in rows:
     event_id=event(number,{'row':number,'workOrder':old[4],'complete':False},'review','Previously observed row is missing. The source requires review.',old[1])
     db.execute('UPDATE dbo.ScanSourceRows SET Present=0,CurrentEventId=? WHERE SourceKey=? AND RowNumber=?',event_id,self.source,number)
     new_prev[number]=(number,old[1],old[2],old[3],old[4],False,event_id,'review')
   db.execute('UPDATE dbo.ScanSources SET LastReadAt=SYSUTCDATETIME(),LastAttemptAt=SYSUTCDATETIME(),SourceSavedAt=?,LatestSha=?,Revision=?,HighRow=?,ReviewRequired=?,LastError=NULL,SnapshotStartedAt=? WHERE SourceKey=?',data['fileModifiedAt'],data['sha256'],revision,max(state[3],max(rows,default=0)),source_review,snapshot_started,self.source)
   _PREV_ROWS_CACHE[prev_key]=(revision,new_prev)
   return True
 def failure(self,expected_start=UNFENCED):
  with connect(self.database) as db:
   lock(db,self.source)
   generation=db.execute('SELECT CONVERT(varchar(36),ActiveStartId) FROM dbo.ScanSources WHERE SourceKey=?',self.source).fetchone()
   if expected_start is not UNFENCED and expected_start!=(generation[0] if generation else None):return
   db.execute('IF NOT EXISTS(SELECT 1 FROM dbo.ScanSources WHERE SourceKey=?) INSERT INTO dbo.ScanSources (SourceKey) VALUES (?)',self.source,self.source)
   db.execute("UPDATE dbo.ScanSources SET LastError='Saved source workbook could not be read. Previous observations were retained; retrying.',LastAttemptAt=SYSUTCDATETIME() WHERE SourceKey=?",self.source)
 def poll(self,reader):
  # A read (or its failure) belongs to the generation before it started. A
  # concurrent supervised start must not accept that older observation afterward.
  with connect(self.database) as db:
   state=db.execute('SELECT CONVERT(varchar(36),ActiveStartId) FROM dbo.ScanSources WHERE SourceKey=?',self.source).fetchone()
   generation=state[0] if state else None
  try:
   path=reader.configuration().get(self.profile)
   if not path:raise ValueError('The saved source is not configured')
   identity=hashlib.sha256(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()
   return bool(self.apply(reader.read_observations(self.profile,self.sheet),identity,expected_start=generation))
  except (pyodbc.Error,OSError,ValueError,RuntimeError,TypeError):
   try:self.failure(expected_start=generation)
   except (pyodbc.Error,OSError,RuntimeError):pass
   raise
 def snapshot(self,before=None):
  claim_filter="AND NOT EXISTS(SELECT 1 FROM dbo.PlacementClaims c WHERE c.SourceKey=r.SourceKey AND c.RowNumber=r.RowNumber AND (c.ClosedAt IS NULL OR c.State='released'))" if self.profile=='station1' else "AND NOT EXISTS(SELECT 1 FROM dbo.ReleaseUses u WHERE u.SourceKey=r.SourceKey AND u.RowNumber=r.RowNumber)"
  if before is not None and (type(before) is not int or not 0<before<=9223372036854775807):raise ValueError('Invalid event cursor')
  with connect(self.database) as db:
   state=db.execute('SELECT CONVERT(nvarchar(40),BaselineAt,127),CONVERT(nvarchar(40),LastReadAt,127),CONVERT(nvarchar(40),SourceSavedAt,127),ReviewRequired,LastError,CASE WHEN LastReadAt IS NULL OR LastReadAt<DATEADD(second,-45,SYSUTCDATETIME()) THEN 1 ELSE 0 END,CONVERT(nvarchar(40),LiveStartedAt,127),EventBoundary FROM dbo.ScanSources WHERE SourceKey=?',self.source).fetchone()
   boundary=state[7] if state else 0
   counts={'pending':0,'review':0}
   for kind,count in db.execute(f'SELECT e.Kind,COUNT(*) FROM dbo.ScanSourceRows r JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE r.SourceKey=? AND e.EventId>? {claim_filter} GROUP BY e.Kind',self.source,boundary):counts[kind]=count
   items=db.execute(f'SELECT TOP (51) e.EventId,e.Kind,e.Reason,e.Payload,CONVERT(nvarchar(40),e.RecordedAt,127) FROM dbo.ScanSourceRows r JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE r.SourceKey=? AND e.EventId>? {claim_filter} AND (? IS NULL OR e.EventId<?) ORDER BY e.EventId DESC',self.source,boundary,before,before).fetchall()
  status='not-started' if not state else ('review' if state[3] else ('unavailable' if state[4] or state[5] else 'monitoring'))
  entries=[{'id':r[0],'kind':r[1],'reason':r[2],'record':json.loads(r[3]),'observedAt':r[4]} for r in items[:50]]
  return {'storage':'sqlserver','source':self.profile,'sheet':self.sheet,'status':status,'baselineAt':state[0] if state else None,'liveStartedAt':state[6] if state else None,'lastReadAt':state[1] if state else None,'sourceSavedAt':state[2] if state else None,'error':state[4] if state else None,'counts':counts,'items':entries,'nextBefore':entries[-1]['id'] if len(items)>50 else None,'placementEnabled':self.profile=='station1','allocationMode':'automatic' if self.profile=='station1' else None}
