import json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from sqlserver_store import initialize_database,connect,drop_test_database
from scan_queue import ScanQueue
from scan_reviews import ReviewStore
from parking_store import ParkingStore
from record_validation import Conflict
from tests.test_scan_queue import record,snapshot,IDENTITY

class ReviewTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12];initialize_database(cls.database)
 @classmethod
 def tearDownClass(cls):drop_test_database(cls.database)
 def setUp(self):
  self.queue=ScanQueue(self.database);self.store=ReviewStore(self.database)
  with connect(self.database) as db:
   db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
   for t in ['ScanReviewNotes','ReleaseUses','PlacementClaims','ParkingAudit','ParkingAssignments','ParkingLoads','ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute('DELETE FROM dbo.'+t)
   db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
  self.queue.apply(snapshot([]),IDENTITY);self.queue.apply(snapshot([record(2)]),IDENTITY)
  self.first=self.queue.snapshot()['items'][0]['id']
  self.queue.apply(snapshot([dict(record(2),quantity='30')]),IDENTITY)
  self.event=self.queue.snapshot()['items'][0]['id']
 def payload(self,**updates):
  return {'expectedEventId':self.event,'expectedReviewVersion':0,'decision':'escalate','reportedBy':'Test reviewer','reason':'Confirm actual cart quantity with supervisor','requestId':str(uuid.uuid4()),**updates}
 def test_detail_includes_history_and_explains_missing_baseline_values(self):
  data=self.store.detail(self.event)
  self.assertEqual(data['currentEventId'],self.event);self.assertEqual(data['reviewVersion'],0)
  self.assertEqual([x['record']['quantity'] for x in data['history']],['30','60'])
  self.assertIn('fingerprints',data['historyBoundary']);self.assertEqual(data['notes'],[])
 def test_note_records_decision_without_unblocking_or_changing_parking(self):
  before=self.queue.snapshot();result=self.store.save(self.event,self.payload())
  self.assertEqual(result['reviewVersion'],1);self.assertEqual(self.queue.snapshot()['counts'],before['counts'])
  self.assertEqual(self.queue.snapshot()['status'],'review')
  detail=self.store.detail(self.event);self.assertEqual(detail['notes'][0]['decision'],'escalate');self.assertEqual(detail['notes'][0]['reportedBy'],'Test reviewer')
  with connect(self.database) as db:
   self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ParkingAudit').fetchone()[0],0)
   self.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.ParkingPositions WHERE State<>'needs-check'").fetchone()[0],0)
 def test_retry_returns_original_receipt_even_after_source_changes(self):
  value=self.payload();receipt=self.store.save(self.event,value)
  self.queue.apply(snapshot([dict(record(2),quantity='12')]),IDENTITY)
  self.assertEqual(self.store.save(self.event,value),receipt)
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanReviewNotes').fetchone()[0],1)
  with self.assertRaises(ValueError):self.store.save(self.event,dict(value,reason='Different request content'))
 def test_stale_row_and_stale_review_version_are_rejected(self):
  with self.assertRaises(Conflict):self.store.save(self.first,self.payload(expectedEventId=self.first))
  self.store.save(self.event,self.payload())
  with self.assertRaises(Conflict):self.store.save(self.event,self.payload())
 def test_simultaneous_reviewers_have_one_winner(self):
  def save(_):
   try:self.store.save(self.event,self.payload());return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:self.assertCountEqual(list(pool.map(save,range(2))),['saved','conflict'])
 def test_invalid_decisions_unknown_fields_names_and_lengths_are_rejected(self):
  for changes in [{'decision':'approve'},{'reportedBy':'x'},{'reason':'x'},{'expectedEventId':True},{'expectedReviewVersion':True},{'extra':1},{'reason':'🛒'*600}]:
   with self.subTest(changes=changes),self.assertRaises(ValueError):self.store.save(self.event,self.payload(**changes))
 def test_same_order_position_is_not_presented_as_a_confirmed_link(self):
  ParkingStore(self.database).confirm_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Physical initial inventory checked','load':{'workOrder':record(2)['workOrder'],'materialCode':'220123456','quantity':'30','unit':'sets'}})
  data=self.store.detail(self.event);self.assertEqual(data['assignments'][0]['positionId'],'A1');self.assertEqual(data['assignments'][0]['relationship'],'same-order-only')
 def test_history_paging_and_missing_event_validation(self):
  for n in range(1,23):self.queue.apply(snapshot([dict(record(2),quantity=str(n))]),IDENTITY)
  event=self.queue.snapshot()['items'][0]['id'];data=self.store.detail(event)
  self.assertEqual(len(data['history']),20);older=self.store.detail(event,before=data['nextBefore'])
  self.assertGreater(len(older['history']),0);self.assertFalse({x['id'] for x in data['history']}&{x['id'] for x in older['history']})
  with self.assertRaises(ValueError):self.store.detail(0)
  with self.assertRaises(ValueError):self.store.detail(event,before=0)
  with self.assertRaises(Conflict):self.store.detail(9223372036854775807)
 def test_database_failure_cannot_partially_save_review(self):
  import pyodbc
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectReviewTest ON dbo.ScanReviewNotes AFTER INSERT AS BEGIN THROW 51000,'Test failure',1; END")
  try:
   with self.assertRaises(pyodbc.Error):self.store.save(self.event,self.payload())
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectReviewTest')
  self.assertEqual(self.store.detail(self.event)['reviewVersion'],0)

 def test_flagged_claimed_rows_remain_visible_for_review(self):
  ParkingStore(self.database).confirm_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Initial physical load checked','load':{'workOrder':record(2)['workOrder'],'materialCode':'220123456','quantity':'60','unit':'sets'}})
  with connect(self.database) as db:
   assignment=db.execute('SELECT AssignmentId FROM dbo.ParkingAssignments').fetchone()[0]
   db.execute("INSERT INTO dbo.PlacementClaims (AssignmentId,SourceKey,RowNumber,EventId,State) VALUES (?,'station1:Scan Mould',2,?,'placed')",assignment,self.first)
  self.assertEqual(self.queue.snapshot()['items'],[])
  self.assertEqual(self.store.snapshot('station1')['items'][0]['id'],self.event)
  self.assertEqual(self.store.detail(self.event)['assignments'][0]['relationship'],'source-row-link')
 def test_paint_review_source_is_separate_and_cannot_enable_other_sheets(self):
  paint=ScanQueue(self.database,profile='paint',sheet='PAINT IAM')
  paint.apply(dict(snapshot([]),sourceId='paint',sheet='PAINT IAM'),IDENTITY)
  paint.apply(dict(snapshot([record(2)]),sourceId='paint',sheet='PAINT IAM'),IDENTITY)
  item=self.store.snapshot('paint')['items'][0]
  self.assertEqual(self.store.detail(item['id'])['source'],'paint')
  with self.assertRaises(ValueError):self.store.snapshot('packing')
 def test_http_review_routes_are_restricted_and_save_notes_only(self):
  import threading,urllib.request,urllib.error
  from http.server import ThreadingHTTPServer
  from record_service import RecordHandler
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.reviews=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/reviews'
   cases=[('', 'GET','https://outside.example','application/json',None,403),('?source=packing','GET',None,'application/json',None,400),('?source=station1&source=paint','GET',None,'application/json',None,400),('?before=0','GET',None,'application/json',None,400),('/'+str(self.event)+'/notes','POST',None,'text/plain',{},415),('/'+str(self.event)+'/notes','POST',None,'application/json',{},400),('/'+str(self.event)+'/notes?source=paint','POST',None,'application/json',{},400)]
   for suffix,method,origin,content,payload,expected in cases:
    headers={'Content-Type':content}
    if origin:headers['Origin']=origin
    req=urllib.request.Request(base+suffix,method=method,headers=headers,data=json.dumps(payload).encode() if payload is not None else None)
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
    self.assertEqual(error.exception.code,expected)
   with urllib.request.urlopen(base+'/'+str(self.event)) as response:self.assertEqual(json.load(response)['eventId'],self.event)
   req=urllib.request.Request(base+'/'+str(self.event)+'/notes',data=json.dumps(self.payload()).encode(),headers={'Content-Type':'application/json'})
   with urllib.request.urlopen(req) as response:self.assertFalse(json.load(response)['parkingChanged'])
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


if __name__=='__main__':unittest.main()
