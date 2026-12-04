import hashlib,json,unittest,uuid
from sqlserver_store import initialize_database,connect,drop_test_database
from scan_queue import ScanQueue

IDENTITY='a'*64
def record(number,order=None,quantity='60',complete=True):
 return {'row':number,'workOrder':order or f'601{number:06d}','materialCode':'220123456','description':'Test model','quantity':quantity,'unit':'sets','complete':complete}
def snapshot(rows):
 return {'sourceId':'station1','sheet':'Scan Mould','filename':'test.xlsx','fileModifiedAt':'2026-10-19T03:00:00+00:00','sha256':hashlib.sha256(json.dumps(rows).encode()).hexdigest(),'records':rows}

class ScanQueueTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12]
  try:initialize_database(cls.database)
  except Exception:
   try:drop_test_database(cls.database)
   except Exception:pass
   raise
 @classmethod
 def tearDownClass(cls):drop_test_database(cls.database)
 def setUp(self):
  self.store=ScanQueue(self.database)
  with connect(self.database) as db:
   db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
   for table in ['ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute('DELETE FROM dbo.'+table)
 def test_first_snapshot_is_history_and_restart_cannot_replay_it(self):
  data=snapshot([record(2),record(3)])
  self.store.apply(data,IDENTITY);initialize_database(self.database);ScanQueue(self.database).apply(data,IDENTITY)
  result=self.store.snapshot();self.assertEqual(result['counts'],{'pending':0,'review':0});self.assertTrue(result['baselineAt'])
  with connect(self.database) as db:
   self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSourceRows').fetchone()[0],2)
   self.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.ParkingPositions WHERE State<>'needs-check'").fetchone()[0],0)
 def test_append_creates_one_pending_observation_and_repoll_does_not_duplicate(self):
  old=record(2);self.store.apply(snapshot([old]),IDENTITY)
  new=snapshot([old,record(3)]);self.store.apply(new,IDENTITY);self.store.apply(new,IDENTITY)
  result=self.store.snapshot();self.assertEqual(result['counts']['pending'],1);self.assertEqual(result['items'][0]['record']['row'],3)
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.IncomingScanEvents').fetchone()[0],1)
 def test_large_saved_batch_does_not_lose_rows_after_latest_hundred(self):
  self.store.apply(snapshot([record(2)]),IDENTITY);self.store.apply(snapshot([record(n) for n in range(2,155)]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts']['pending'],152)
 def test_repeated_order_is_review_instead_of_an_unambiguous_new_load(self):
  old=record(2);self.store.apply(snapshot([old]),IDENTITY)
  self.store.apply(snapshot([old,record(3,order=old['workOrder'])]),IDENTITY)
  result=self.store.snapshot();self.assertEqual(result['counts'],{'pending':0,'review':1});self.assertIn('Repeated',result['items'][0]['reason'])
 def test_historical_edits_and_deletions_block_automatic_interpretation(self):
  old=record(2);self.store.apply(snapshot([old]),IDENTITY)
  self.store.apply(snapshot([dict(old,quantity='12'),record(3)]),IDENTITY)
  result=self.store.snapshot();self.assertEqual(result['status'],'review');self.assertEqual(result['counts']['pending'],0)
  self.store.apply(snapshot([record(3)]),IDENTITY);self.store.apply(snapshot([record(3)]),IDENTITY)
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.IncomingScanEvents WHERE RowNumber=2').fetchone()[0],2)
 def test_new_incomplete_row_waits_and_then_becomes_pending_when_completed(self):
  old=record(2);self.store.apply(snapshot([old]),IDENTITY)
  incomplete=record(3,quantity='',complete=False);self.store.apply(snapshot([old,incomplete]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts']['pending'],0)
  self.store.apply(snapshot([old,record(3)]),IDENTITY);self.assertEqual(self.store.snapshot()['counts']['pending'],1)
 def test_changed_pending_row_is_review_and_previous_event_remains(self):
  self.store.apply(snapshot([]),IDENTITY);self.store.apply(snapshot([record(2)]),IDENTITY)
  self.store.apply(snapshot([record(2,quantity='12')]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts'],{'pending':0,'review':1})
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.IncomingScanEvents').fetchone()[0],2)
 def test_source_replacement_never_silently_resets_the_baseline(self):
  self.store.apply(snapshot([record(2)]),IDENTITY)
  self.store.apply(snapshot([record(3)]),'b'*64)
  result=self.store.snapshot();self.assertEqual(result['status'],'review');self.assertEqual(result['counts']['pending'],0)
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSourceRows').fetchone()[0],1)
 def test_failed_poll_keeps_history_and_marks_source_unavailable(self):
  self.store.apply(snapshot([record(2)]),IDENTITY);self.store.failure()
  self.assertEqual(self.store.snapshot()['status'],'unavailable')
  self.store.apply(snapshot([record(2)]),IDENTITY);self.assertEqual(self.store.snapshot()['status'],'monitoring')
 def test_event_failure_rolls_back_row_and_source_watermark(self):
  import pyodbc
  self.store.apply(snapshot([record(2)]),IDENTITY)
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectScanTest ON dbo.IncomingScanEvents AFTER INSERT AS BEGIN THROW 51000,'Isolated event failure',1; END")
  try:
   with self.assertRaises(pyodbc.Error):self.store.apply(snapshot([record(2),record(3)]),IDENTITY)
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectScanTest')
  self.store.apply(snapshot([record(2),record(3)]),IDENTITY);self.assertEqual(self.store.snapshot()['counts']['pending'],1)


 def test_later_duplicate_also_flags_the_previously_pending_row(self):
  self.store.apply(snapshot([]),IDENTITY);first=record(2)
  self.store.apply(snapshot([first]),IDENTITY)
  self.store.apply(snapshot([first,record(3,order=first['workOrder'])]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts'],{'pending':0,'review':2})
 def test_baseline_incomplete_completion_is_review_not_new_work(self):
  self.store.apply(snapshot([record(2,quantity='',complete=False)]),IDENTITY)
  self.store.apply(snapshot([record(2)]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts'],{'pending':0,'review':1})


 def test_pagination_counts_cover_the_whole_queue_and_http_is_readonly(self):
  import threading,urllib.request,urllib.error
  from http.server import ThreadingHTTPServer
  from record_service import RecordHandler
  self.store.apply(snapshot([]),IDENTITY);self.store.apply(snapshot([record(n) for n in range(2,61)]),IDENTITY)
  first=self.store.snapshot();second=self.store.snapshot(first['nextBefore'])
  self.assertEqual(len(first['items']),50);self.assertEqual(len(second['items']),9);self.assertEqual(first['counts']['pending'],59)
  self.assertFalse(set(r['id'] for r in first['items'])&set(r['id'] for r in second['items']))
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.incoming=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/incoming'
   for suffix,method,origin,expected in [('', 'POST','http://127.0.0.1:4180',405),('', 'GET','https://outside.example',403),('?file=private.xlsx','GET','http://127.0.0.1:4180',400),('?before=0','GET','http://127.0.0.1:4180',400)]:
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(urllib.request.Request(base+suffix,method=method,headers={'Origin':origin}))
    self.assertEqual(error.exception.code,expected)
   with urllib.request.urlopen(base) as response:self.assertEqual(json.load(response)['counts']['pending'],59)
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


 def test_historical_missing_order_completion_is_review_not_pending(self):
  partial=dict(record(3),workOrder='')
  self.store.apply(snapshot([record(2),partial]),IDENTITY)
  self.store.apply(snapshot([record(2),record(3)]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts'],{'pending':0,'review':1})
 def test_new_missing_order_row_can_complete_without_becoming_historical(self):
  self.store.apply(snapshot([record(2)]),IDENTITY)
  self.store.apply(snapshot([record(2),dict(record(3),workOrder='')]),IDENTITY)
  self.store.apply(snapshot([record(2),record(3)]),IDENTITY)
  self.assertEqual(self.store.snapshot()['counts'],{'pending':1,'review':0})

if __name__=='__main__':unittest.main()
