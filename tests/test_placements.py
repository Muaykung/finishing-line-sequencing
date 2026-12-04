import json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from sqlserver_store import initialize_database,connect,drop_test_database
from parking_store import ParkingStore
from scan_queue import ScanQueue
from placements import PlacementStore
from record_validation import Conflict
from tests.test_scan_queue import record,snapshot,IDENTITY

class PlacementTests(unittest.TestCase):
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
  self.parking=ParkingStore(self.database);self.queue=ScanQueue(self.database);self.store=PlacementStore(self.database)
  with connect(self.database) as db:
   db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
   for table in ['ExcelPositionWrites','PlacementClaims','ParkingAudit','ParkingAssignments','ParkingLoads','ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute('DELETE FROM dbo.'+table)
   db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
  for place in ['A1','B1']:self.parking.confirm_initial(place,{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Physically checked empty','load':None})
  self.queue.apply(snapshot([]),IDENTITY);self.queue.apply(snapshot([record(2)]),IDENTITY)
  self.event=self.queue.snapshot()['items'][0]['id']
 def reserve(self,**changes):
  value={'eventId':self.event,'positionId':'A1','expectedVersion':1,'quantity':'60','reportedBy':'Test worker','reason':'Checked actual cart contents','requestId':str(uuid.uuid4()),'physicalChecked':True};value.update(changes);return value
 def action(self,version=2,**changes):
  value={'expectedVersion':version,'reportedBy':'Test worker','reason':'Physically checked the cart and position','requestId':str(uuid.uuid4()),'physicalChecked':True};value.update(changes);return value
 def place(self,id):return next(p for p in self.parking.snapshot()['positions'] if p['id']==id)
 def test_suggests_only_confirmed_free_places_in_number_then_lane_order(self):
  self.assertEqual([p['id'] for p in self.store.snapshot()['availablePositions']],['A1','B1'])
 def test_reserve_is_distinct_from_placement_and_consumes_incoming_row_once(self):
  result=self.store.reserve(self.reserve());place=self.place('A1')
  self.assertEqual(result['status'],'reserved');self.assertEqual(place['status'],'reserved');self.assertIsNone(place['assignment']['placedAt'])
  self.assertEqual(place['assignment']['quantity'],'60');self.assertEqual(self.queue.snapshot()['counts']['pending'],0)
  self.assertEqual(self.store.snapshot()['reservations'][0]['assignmentId'],result['assignmentId'])
  self.assertEqual(self.parking.history('A1')['items'][0]['action'],'reserved')
 def test_confirm_sets_real_placement_time_and_cannot_be_cancelled_as_empty(self):
  saved=self.store.reserve(self.reserve());result=self.store.finish(saved['assignmentId'],'confirm',self.action())
  self.assertEqual(result['status'],'occupied');self.assertTrue(self.place('A1')['assignment']['placedAt'])
  with self.assertRaises(Conflict):self.store.finish(saved['assignmentId'],'cancel',self.action(3))
  self.assertEqual(self.queue.snapshot()['counts']['pending'],0)
 def test_cancellation_releases_only_the_reservation_and_can_be_retried(self):
  saved=self.store.reserve(self.reserve());value=self.action();result=self.store.finish(saved['assignmentId'],'cancel',value)
  self.assertEqual(result,self.store.finish(saved['assignmentId'],'cancel',value))
  self.assertEqual(self.place('A1')['status'],'available');self.assertEqual(self.queue.snapshot()['counts']['pending'],1)
  self.store.reserve(self.reserve(expectedVersion=3));self.assertEqual(self.place('A1')['status'],'reserved')
 def test_request_retry_survives_source_failure_without_duplicate_loads(self):
  value=self.reserve();result=self.store.reserve(value);self.queue.failure()
  self.assertEqual(result,self.store.reserve(value))
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ParkingLoads').fetchone()[0],1)
  with self.assertRaises(ValueError):self.store.reserve(dict(value,quantity='12'))
 def test_two_workers_cannot_claim_the_same_incoming_row(self):
  def save(place):
   try:self.store.reserve(self.reserve(positionId=place));return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,['A1','B1']))
  self.assertCountEqual(results,['saved','conflict'])
 def test_two_workers_cannot_reserve_the_same_position(self):
  self.queue.apply(snapshot([record(2),record(3)]),IDENTITY);events=[r['id'] for r in self.queue.snapshot()['items']]
  def save(event):
   try:self.store.reserve(self.reserve(eventId=event));return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,events))
  self.assertCountEqual(results,['saved','conflict'])
 def test_unknown_and_stale_positions_are_never_reserved(self):
  for changes in [{'positionId':'A2','expectedVersion':0},{'expectedVersion':0}]:
   with self.subTest(changes=changes),self.assertRaises(Conflict):self.store.reserve(self.reserve(**changes))
 def test_source_failure_and_review_block_new_reservations(self):
  self.queue.failure()
  with self.assertRaises(Conflict):self.store.reserve(self.reserve())
  self.queue.apply(snapshot([dict(record(2),quantity='12')]),IDENTITY)
  with self.assertRaises(Conflict):self.store.reserve(self.reserve())
 def test_source_edit_blocks_confirmation_but_allows_physically_empty_cancellation(self):
  saved=self.store.reserve(self.reserve());self.queue.apply(snapshot([dict(record(2),quantity='12')]),IDENTITY)
  self.assertFalse(self.store.snapshot()['reservations'][0]['canConfirm'])
  with self.assertRaises(Conflict):self.store.finish(saved['assignmentId'],'confirm',self.action())
  self.store.finish(saved['assignmentId'],'cancel',self.action());self.assertEqual(self.place('A1')['status'],'available')
 def test_validation_requires_actual_check_and_rejects_excess_quantity(self):
  for changes in [{'physicalChecked':False},{'quantity':'0'},{'quantity':'1.0001'},{'unexpected':1},{'eventId':True}]:
   with self.subTest(changes=changes),self.assertRaises(ValueError):self.store.reserve(self.reserve(**changes))
  with self.assertRaises(Conflict):self.store.reserve(self.reserve(quantity='61'))
 def test_partial_cart_quantity_is_rejected_without_consuming_source_or_space(self):
  for quantity in ['30','59.999']:
   with self.subTest(quantity=quantity),self.assertRaisesRegex(Conflict,'whole Excel row quantity'):
    self.store.reserve(self.reserve(quantity=quantity))
   self.assertEqual(self.place('A1')['status'],'available')
   self.assertEqual(self.queue.snapshot()['counts']['pending'],1)
   with connect(self.database) as db:
    for table in ['PlacementClaims','ParkingAssignments','ParkingLoads','ExcelPositionWrites']:
     self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0],0)
  result=self.store.reserve(self.reserve(quantity='60.000'))
  self.assertEqual(result['status'],'reserved')

 def test_audit_failure_rolls_back_claim_load_and_position(self):
  import pyodbc
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectPlacementTest ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated audit failure',1; END")
  try:
   with self.assertRaises(pyodbc.Error):self.store.reserve(self.reserve())
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectPlacementTest')
  self.assertEqual(self.place('A1')['status'],'available');self.assertEqual(self.queue.snapshot()['counts']['pending'],1)
  with connect(self.database) as db:
   for table in ['PlacementClaims','ParkingAssignments','ParkingLoads']:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0],0)


 def test_confirm_cancel_race_has_exactly_one_winner(self):
  saved=self.store.reserve(self.reserve())
  def finish(action):
   try:self.store.finish(saved['assignmentId'],action,self.action());return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(finish,['confirm','cancel']))
  self.assertCountEqual(results,['saved','conflict'])
 def test_stale_source_cannot_reserve_even_without_an_error_flag(self):
  with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET LastReadAt=DATEADD(second,-60,SYSUTCDATETIME())')
  self.assertFalse(self.store.snapshot()['sourceReady'])
  with self.assertRaises(Conflict):self.store.reserve(self.reserve())
 def test_confirmation_and_cancellation_roll_back_if_audit_fails(self):
  import pyodbc
  saved=self.store.reserve(self.reserve())
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectFinishTest ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated audit failure',1; END")
  try:
   for action in ['confirm','cancel']:
    with self.assertRaises(pyodbc.Error):self.store.finish(saved['assignmentId'],action,self.action())
    self.assertEqual(self.place('A1')['status'],'reserved');self.assertIsNone(self.place('A1')['assignment']['placedAt'])
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectFinishTest')
 def test_http_placement_routes_check_origin_json_fields_and_conflicts(self):
  import threading,urllib.request,urllib.error
  from http.server import ThreadingHTTPServer
  from record_service import RecordHandler
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.placements=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/placements'
   for suffix,method,origin,content,payload,expected in [('', 'GET','https://outside.example','application/json',None,403),('/reserve','POST','http://127.0.0.1:4180','text/plain',{},415),('/reserve','POST','http://127.0.0.1:4180','application/json',{},400),('?file=private.xlsx','GET','http://127.0.0.1:4180','application/json',None,400)]:
    req=urllib.request.Request(base+suffix,method=method,headers={'Origin':origin,'Content-Type':content},data=json.dumps(payload).encode() if payload is not None else None)
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
    self.assertEqual(error.exception.code,expected)
   value=self.reserve();req=urllib.request.Request(base+'/reserve',data=json.dumps(value).encode(),headers={'Origin':'http://127.0.0.1:4180','Content-Type':'application/json'})
   with urllib.request.urlopen(req) as response:saved=json.load(response)
   req=urllib.request.Request(base+'/'+saved['assignmentId']+'/confirm',data=json.dumps(self.action()).encode(),headers={'Content-Type':'application/json'})
   with urllib.request.urlopen(req) as response:self.assertEqual(json.load(response)['status'],'occupied')
  finally:server.shutdown();server.server_close();thread.join(timeout=2)

if __name__=='__main__':unittest.main()
