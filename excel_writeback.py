"""Durable exact-row column M instructions. The saved Excel reader stays read-only."""
import hashlib,json,os,re,subprocess,tempfile
from pathlib import Path
from sqlserver_store import connect,DEFAULT_DATABASE
from excel_records import ExcelRecords

ROOT=Path(__file__).resolve().parent
SCHEMA="""
IF OBJECT_ID(N'dbo.ExcelPositionWrites',N'U') IS NULL
CREATE TABLE dbo.ExcelPositionWrites (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY,
 PositionId varchar(3) NOT NULL, RowNumber int NOT NULL,
 FileIdentity char(64) NOT NULL, SourceRecord nvarchar(max) NOT NULL,
 State varchar(8) NOT NULL DEFAULT 'pending', Attempts int NOT NULL DEFAULT 0,
 LastError varchar(40) NULL, CreatedAt datetimeoffset(6) NOT NULL DEFAULT SYSUTCDATETIME(),
 LastAttemptAt datetimeoffset(6) NULL, WrittenAt datetimeoffset(6) NULL,
 CONSTRAINT CK_ExcelPositionWriteState CHECK(State IN ('pending','saved','review')),
 CONSTRAINT CK_ExcelPositionWriteRecord CHECK(ISJSON(SourceRecord)=1));
"""
def initialize_writeback(db):db.execute(SCHEMA)

def enqueue_confirmation(db,assignment):
 _enqueue(db,assignment,'occupied')

def enqueue_instruction(db,assignment):
 # Runs in the SAME transaction as automatic reservation, before physical arrival.
 if _enqueue(db,assignment,'reserved')!=1:raise RuntimeError('Automatic Excel instruction was not queued')

def _enqueue(db,assignment,state):
 return db.execute("""INSERT INTO dbo.ExcelPositionWrites (AssignmentId,PositionId,RowNumber,FileIdentity,SourceRecord)
 SELECT a.AssignmentId,a.PositionId,c.RowNumber,s.FileIdentity,e.Payload
 FROM dbo.ParkingAssignments a JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId
 JOIN dbo.IncomingScanEvents e ON e.EventId=c.EventId JOIN dbo.ScanSources s ON s.SourceKey=c.SourceKey
 WHERE a.AssignmentId=? AND a.State=? AND a.EndedAt IS NULL AND s.FileIdentity IS NOT NULL
 AND NOT EXISTS(SELECT 1 FROM dbo.ExcelPositionWrites w WHERE w.AssignmentId=a.AssignmentId)""",assignment,state).rowcount

def file_identity(path):return hashlib.sha256(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()

class ExcelWriteback:
 def __init__(self,database=DEFAULT_DATABASE,reader=None,settings=None,runner=None):
  self.database=database;self.reader=reader or ExcelRecords()
  self.settings=Path(settings or ROOT/'output'/'excel-writeback.json')
  self.runner=runner or self.native_write
 def configuration(self):
  try:
   value=json.loads(self.settings.read_text(encoding='utf-8-sig'))
   if not isinstance(value,dict) or value.get('enabled') is not True:return None
   path=value.get('station1')
   if not isinstance(path,str) or not Path(path).is_absolute() or Path(path).suffix.lower()!='.xlsx':return None
   return path
  except (OSError,ValueError,TypeError):return None
 def auto_retry_cleared_m(self):
  try:
   value=json.loads(self.settings.read_text(encoding='utf-8-sig'))
   return isinstance(value,dict) and value.get('autoRetryClearedM') is True
  except (OSError,ValueError,TypeError):return False
 def skip_local_excel_write(self):
  try:
   value=json.loads(self.settings.read_text(encoding='utf-8-sig'))
   return isinstance(value,dict) and value.get('skipLocalExcelWrite') is True
  except (OSError,ValueError,TypeError):return False
 def _active_graph(self):
  getter=getattr(self.reader,'active_graph_client',None)
  if callable(getter):
   graph=getter()
   if graph is not None and graph.file_spec('station1') is not None:return graph
  return None
 def _target_identity(self,target):
  graph=self._active_graph()
  if graph is not None:return graph.file_identity('station1')
  return file_identity(target)
 def status(self):
  target=self.configuration();access='disabled' if target is None else 'blocked'
  if target is not None:
   try:
    graph=self._active_graph()
    if graph is not None:
     access='available'
    else:
     target_path=Path(target)
     if file_identity(self.reader.configuration().get('station1',''))==file_identity(target) and target_path.is_file() and os.access(target,os.W_OK):
      access='available'
   except (OSError,ValueError,TypeError):pass
  with connect(self.database) as db:
   counts={r[0]:r[1] for r in db.execute('SELECT State,COUNT(*) FROM dbo.ExcelPositionWrites GROUP BY State')}
   latest=db.execute('SELECT TOP(1) CONVERT(nvarchar(40),WrittenAt,127) FROM dbo.ExcelPositionWrites WHERE WrittenAt IS NOT NULL ORDER BY WrittenAt DESC').fetchone()
  return {'enabled':target is not None,'access':access,'column':'M','pending':counts.get('pending',0),'review':counts.get('review',0),'saved':counts.get('saved',0),'lastWrittenAt':latest[0] if latest else None}
 def tick(self):
  target=self.configuration()
  if target is None:return
  with connect(self.database) as db:
   # Serialize separate service instances. Crash after native save is replayed idempotently.
   held=db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyExcelColumnM',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=0; SELECT @r;").fetchone()[0]
   if held<0:return
   automatic_ready=self.reconcile_automatic(db,target)
   row=db.execute("SELECT TOP(1) CONVERT(varchar(36),AssignmentId),PositionId,RowNumber,FileIdentity,SourceRecord FROM dbo.ExcelPositionWrites WHERE State='pending' ORDER BY CASE WHEN LastAttemptAt IS NULL THEN 0 ELSE 1 END,LastAttemptAt,CreatedAt,AssignmentId").fetchone()
   if not row:return
   outcome={'status':'pending','reason':'excel-unavailable'}
   try:
    configured=self.reader.configuration().get('station1')
    target_id=self._target_identity(target)
    configured_id=target_id if self._active_graph() is not None else (file_identity(configured) if configured else None)
    if row[0].lower() in automatic_ready and not automatic_ready[row[0].lower()]:
     outcome={'status':'pending','reason':'source-unavailable'}
    elif not configured_id or configured_id!=row[3] or target_id!=row[3]:
     outcome={'status':'review','reason':'source-path-changed'}
    else:
     job={'assignmentId':row[0],'path':target,'sheet':'Scan Mould','row':row[2],'position':row[1],'record':json.loads(row[4]),'backupDirectory':str(ROOT/'output'/'excel-backups')}
     outcome=self.runner(job)
     if not isinstance(outcome,dict):outcome={}
     if outcome.get('status')=='saved' and (outcome.get('cell')!='M'+str(row[2]) or outcome.get('position')!=row[1]):outcome={}
   except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):pass
   state=outcome.get('status') if outcome.get('status') in ('saved','review') else 'pending'
   reason=outcome.get('reason','excel-unavailable')
   if not isinstance(reason,str) or re.fullmatch(r'[a-z-]{1,40}',reason) is None:reason='excel-unavailable'
   db.execute("UPDATE dbo.ExcelPositionWrites SET State=?,Attempts=Attempts+1,LastError=?,LastAttemptAt=SYSUTCDATETIME(),WrittenAt=CASE WHEN ?='saved' THEN SYSUTCDATETIME() ELSE NULL END WHERE AssignmentId=?",state,None if state=='saved' else reason,state,row[0])
   if state=='saved' and row[0].lower() in automatic_ready:self.reconcile_automatic(db,target)
  if state=='saved' and row[0].lower() in automatic_ready:
   # Establish an actual post-ready Paint image. A row already complete in it
   # retains its older absence witness and cannot masquerade as a later scan.
   from scan_queue import ScanQueue
   for profile,sheet in (('station1','Scan Mould'),('paint','PAINT IAM')):
    try:ScanQueue(self.database,profile,sheet).poll(self.reader)
    except (OSError,ValueError,RuntimeError,TypeError):pass
  return state=='saved'
 def reconcile_automatic(self,db,target):
  # Last verified save is retained as history, but a later observed discrepancy
  # revokes the actionable instruction. Never release or reassign its space.
  rows=db.execute("""SELECT CONVERT(varchar(36),w.AssignmentId),w.State,w.PositionId,w.RowNumber,w.FileIdentity,w.SourceRecord,
   c.EventId,r.CurrentEventId,r.Present,r.IsComplete,e.Kind,s.ReviewRequired,s.EventBoundary,s.FileIdentity,s.LastError,
   CASE WHEN s.LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME()) THEN 1 ELSE 0 END,c.State
   FROM dbo.ExcelPositionWrites w JOIN dbo.ParkingAssignments a ON a.AssignmentId=w.AssignmentId
   JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId
   JOIN dbo.ScanSources s ON s.SourceKey=c.SourceKey
   JOIN dbo.ScanSourceRows r ON r.SourceKey=c.SourceKey AND r.RowNumber=c.RowNumber
   LEFT JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId
   WHERE a.State='reserved' AND a.EndedAt IS NULL AND w.State IN ('pending','saved')""").fetchall()
  ready={r[0].lower():False for r in rows}
  if not rows:return ready
  try:
   observed={r['row']:r for r in self.reader.read_observations('station1','Scan Mould')['records']}
  except (OSError,ValueError,RuntimeError,TypeError):observed=None
  target_id=self._target_identity(target)
  auto_retry_cleared=self.auto_retry_cleared_m()
  skip_local=self.skip_local_excel_write()
  for r in rows:
   reason=None;record=json.loads(r[5])
   if r[4]!=target_id or r[13]!=r[4]:reason='source-path-changed'
   elif r[6]!=r[7] or not r[8] or not r[9] or r[10]!='pending' or r[6]<=r[12] or r[16]!='reserved':reason='source-row-changed'
   elif observed is not None:
    current=observed.get(r[3])
    same_row=bool(current and (
     current.get('sourceCells')==record.get('sourceCells') or (
      (current.get('workOrder') or '')==(record.get('workOrder') or '') and
      (current.get('materialCode') or '')==(record.get('materialCode') or '') and
      (current.get('description') or '')==(record.get('description') or '') and
      str(current.get('quantity') or '')==str(record.get('quantity') or '')
     )
    ))
    if not same_row:reason='source-row-changed'
    elif r[1]=='saved':
     if skip_local:
      ready[r[0].lower()]=bool(r[15] and r[14] is None)
     else:
      pos_cell=current.get('positionCell',{})
      pos_val=(pos_cell.get('value') or '').strip()
      pos_formula=pos_cell.get('formula')
      if pos_val==r[2] and pos_formula is None:
       ready[r[0].lower()]=bool(r[15] and r[14] is None)
      elif auto_retry_cleared and pos_val=='' and pos_formula is None:
       # SharePoint/OneDrive co-save wiped column M back to blank while A..L are unchanged; re-queue safely.
       db.execute("UPDATE dbo.ExcelPositionWrites SET State='pending',LastError='position-cell-cleared-retry',WrittenAt=NULL WHERE AssignmentId=?",r[0])
       ready[r[0].lower()]=bool(r[15] and r[14] is None)
      else:
       reason='position-cell-changed'
    else:ready[r[0].lower()]=bool(r[15] and r[14] is None)
   if reason:db.execute("UPDATE dbo.ExcelPositionWrites SET State='review',LastError=? WHERE AssignmentId=?",reason,r[0])
  return ready
 def native_write(self,job):
  graph=self._active_graph()
  if graph is not None:return graph.write_column_m(job)
  if self.skip_local_excel_write():return {'status':'saved','cell':'M'+str(job['row']),'position':job['position']}
  try:
   import live_excel_bridge
   live_out=live_excel_bridge.write_column_m(job)
   if isinstance(live_out,dict):return live_out
   if live_excel_bridge.coauthor_mode_enabled():
    return {'status':'pending','reason':'coauthor-waiting'}
  except Exception:
   try:
    import live_excel_bridge
    if live_excel_bridge.coauthor_mode_enabled():
     return {'status':'pending','reason':'coauthor-waiting'}
   except Exception:pass
  # Installed Excel preserves the original workbook's formulas, links and other sheets.
  from zipfile import ZipFile
  from xml.etree import ElementTree as E
  from excel_records import TAG
  if not isinstance(job['record'].get('sourceCells'),dict):return {'status':'review','reason':'row-identity-missing'}
  try:
   with ZipFile(job['path']) as z:
    if any(n=='xl/connections.xml' or n.startswith('xl/queryTables/') for n in z.namelist()):return {'status':'review','reason':'refresh-connections'}
    # Do not silently recalculate a workbook with volatile functions through native Excel.
    volatile=re.compile(r'\b(?:NOW|TODAY|RAND|RANDARRAY|RANDBETWEEN|OFFSET|INDIRECT|CELL|INFO|RTD)\s*\(',re.I)
    book=E.fromstring(z.read('xl/workbook.xml'))
    if any(volatile.search(n.text or '') for n in book.iter(TAG+'definedName')):return {'status':'review','reason':'volatile-formulas'}
    for name in z.namelist():
     if name.startswith('xl/worksheets/') and name.endswith('.xml'):
      with z.open(name) as stream:
       for _,node in E.iterparse(stream,events=('end',)):
        if node.tag==TAG+'f' and volatile.search(node.text or ''):return {'status':'review','reason':'volatile-formulas'}
        if node.tag==TAG+'row':node.clear()
  except OSError:return {'status':'pending','reason':'workbook-locked'}
  except Exception as error:raise RuntimeError('Workbook preflight unavailable') from error
  with tempfile.TemporaryDirectory(prefix='trolley-excel-writer-') as temporary:
   receipt=Path(temporary)/'owned-process.json'
   try:
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-STA','-ExecutionPolicy','Bypass','-File',str(ROOT/'write_excel_position.ps1')],input=json.dumps({**job,'processReceipt':str(receipt)},ensure_ascii=True),encoding='utf-8',capture_output=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   except subprocess.TimeoutExpired as error:
    raise RuntimeError('Native Excel writer timed out') from error
   finally:
    # Quit can return while an Office/COM reference still holds this owned
    # instance and its workbook lock. Reap it on normal completion as well
    # as timeout, and finish cleanup before independent saved-file readback.
    cleanup=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(ROOT/'stop_excel_writer.ps1'),'-Receipt',str(receipt)],capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if cleanup.returncode:raise RuntimeError('Owned Excel cleanup unavailable; retry safely')
  if result.returncode:raise RuntimeError('Native Excel writer unavailable')
  try:outcome=json.loads(result.stdout.strip().lstrip('\ufeff'))
  except (ValueError,AttributeError) as error:raise RuntimeError('Native Excel response unavailable') from error
  if not isinstance(outcome,dict):raise RuntimeError('Native Excel response unavailable')
  if outcome.get('status')=='saved':
   try:self.verify_saved(job)
   except Exception as error:raise RuntimeError('Saved workbook verification unavailable; retry safely') from error
  return outcome
 def verify_saved(self,job):
   # Independent saved-file readback; a successful COM Save alone is insufficient.
   from zipfile import ZipFile
   from xml.etree import ElementTree as E
   from excel_records import TAG,NS,part_name
   with ZipFile(job['path']) as z:
    book=E.fromstring(z.read('xl/workbook.xml'));rels={r.get('Id'):r.get('Target') for r in E.fromstring(z.read('xl/_rels/workbook.xml.rels')) if r.get('TargetMode')!='External'}
    sheet=next(s for s in book.findall('s:sheets/s:sheet',NS) if s.get('name')=='Scan Mould')
    strings=[]
    if 'xl/sharedStrings.xml' in z.namelist():strings=[''.join(t.text or '' for t in s.iter(TAG+'t')) for s in E.fromstring(z.read('xl/sharedStrings.xml'))]
    cell=None
    with z.open(part_name(rels[sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')])) as stream:
     for _,element in E.iterparse(stream,events=('end',)):
      if element.tag==TAG+'row':
       if element.get('r')==str(job['row']):cell=next((c for c in element if c.get('r')=='M'+str(job['row'])),None);break
       element.clear()
    if cell is None:raise RuntimeError('Saved cell missing')
    v=cell.find(TAG+'v');value=v.text if v is not None else ''
    if cell.get('t')=='s':value=strings[int(value)]
    elif cell.get('t')=='inlineStr':value=''.join(t.text or '' for t in cell.iter(TAG+'t'))
    if value!=job['position']:raise RuntimeError('Saved cell readback mismatch')
