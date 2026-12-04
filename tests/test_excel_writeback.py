import hashlib,json,os,tempfile,unittest,uuid
from pathlib import Path
from sqlserver_store import initialize_database,connect,drop_test_database
from scan_queue import ScanQueue
from parking_store import ParkingStore
from placements import PlacementStore
from excel_records import ExcelRecords
from excel_writeback import ExcelWriteback
from tests.test_scan_queue import record,snapshot

class ExcelWritebackTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12];initialize_database(cls.database)
 @classmethod
 def tearDownClass(cls):drop_test_database(cls.database)
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  self.path=self.root/'02.Scan_WO_Moulding_2026.xlsx';self.path.write_bytes(b'native adapter is replaced in unit tests')
  self.config=self.root/'sources.json';self.config.write_text(json.dumps({'station1':str(self.path)}))
  self.settings=self.root/'writeback.json';self.settings.write_text(json.dumps({'enabled':True,'station1':str(self.path)}))
  self.identity=hashlib.sha256(os.path.normcase(os.path.abspath(self.path)).encode()).hexdigest()
  with connect(self.database) as db:
   db.execute('DELETE FROM dbo.ExcelPositionWrites');db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
   for t in ['PlacementClaims','ParkingAudit','ParkingAssignments','ParkingLoads','ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute('DELETE FROM dbo.'+t)
   db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
  p=ParkingStore(self.database);p.confirm_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Test simulated empty','load':None})
  q=ScanQueue(self.database);q.apply(snapshot([]),self.identity);q.apply(snapshot([record(2)]),self.identity)
  self.placements=PlacementStore(self.database)
  self.receipt=self.placements.reserve({'eventId':q.snapshot()['items'][0]['id'],'positionId':'A1','quantity':'60','expectedVersion':1,'reportedBy':'Test worker','reason':'Simulated physical check','requestId':str(uuid.uuid4()),'physicalChecked':True})
  self.value={'expectedVersion':2,'reportedBy':'Test worker','reason':'Simulated parked cart','requestId':str(uuid.uuid4()),'physicalChecked':True}
  self.calls=[]
  def native(job):self.calls.append(job);return {'status':'saved','cell':'M2','position':'A1'}
  self.worker=ExcelWriteback(self.database,ExcelRecords(self.config),self.settings,runner=native)
 def confirm(self):return self.placements.finish(self.receipt['assignmentId'],'confirm',self.value)
 def test_reservation_never_queues_a_write(self):self.assertEqual(self.worker.status()['pending'],0)
 def test_confirmation_queues_exact_row_once_and_replay_does_not_duplicate(self):
  self.confirm();self.confirm();self.assertEqual(self.worker.status()['pending'],1)
  self.worker.tick();self.assertEqual(len(self.calls),1);job=self.calls[0]
  self.assertEqual((job['row'],job['position'],job['record']['workOrder']),(2,'A1','601000002'))
  self.assertEqual(self.worker.status()['pending'],0);self.assertEqual(self.worker.status()['saved'],1)
  self.worker.tick();self.assertEqual(len(self.calls),1)
 def test_locked_workbook_stays_pending_then_retries(self):
  self.confirm();self.worker.runner=lambda _: {'status':'pending','reason':'locked'}
  self.worker.tick();self.assertEqual(self.worker.status()['pending'],1)
  self.worker.runner=lambda _: {'status':'saved','cell':'M2','position':'A1'}
  self.worker.tick();self.assertEqual(self.worker.status()['saved'],1)
 def test_changed_row_or_conflicting_cell_is_review_and_not_overwritten(self):
  self.confirm();self.worker.runner=lambda _: {'status':'review','reason':'row-changed'}
  self.worker.tick();self.assertEqual(self.worker.status()['review'],1)
  self.worker.tick();self.assertEqual(self.worker.status()['review'],1)
 def test_changed_path_is_never_written(self):
  self.confirm();self.config.write_text(json.dumps({'station1':str(self.root/'other.xlsx')}))
  self.worker.tick();self.assertFalse(self.calls);self.assertEqual(self.worker.status()['review'],1)
 def test_disabled_writer_never_opens_excel(self):
  self.confirm();self.settings.write_text(json.dumps({'enabled':False}))
  self.worker.tick();self.assertFalse(self.calls);self.assertFalse(self.worker.status()['enabled'])
 def test_missing_or_malformed_configuration_is_disabled(self):
  self.settings.write_text('{broken');self.confirm();self.worker.tick();self.assertFalse(self.calls)
 def test_false_save_receipt_is_not_acknowledged(self):
  self.confirm();self.worker.runner=lambda _: {'status':'saved','cell':'M9','position':'B9'}
  self.worker.tick();self.assertEqual(self.worker.status()['pending'],1);self.assertEqual(self.worker.status()['saved'],0)
 def test_status_never_exposes_private_paths_or_work_orders(self):
  self.confirm();text=json.dumps(self.worker.status());self.assertNotIn(str(self.path),text);self.assertNotIn('601000002',text)

 def test_native_response_error_stays_pending_and_recovers_on_next_tick(self):
  self.confirm()
  def unavailable(_):raise RuntimeError('Native Excel response unavailable')
  self.worker.runner=unavailable
  self.worker.tick()
  self.assertEqual(self.worker.status()['pending'],1)
  self.assertEqual(self.worker.status()['saved'],0)
  self.worker.runner=lambda _: {'status':'saved','cell':'M2','position':'A1'}
  self.worker.tick()
  self.assertEqual(self.worker.status()['saved'],1)
  with connect(self.database) as db:
   self.assertEqual(db.execute('SELECT Attempts FROM dbo.ExcelPositionWrites').fetchone()[0],2)

if __name__=='__main__':unittest.main()
