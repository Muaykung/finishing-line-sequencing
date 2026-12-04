import json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from sqlserver_store import initialize_database,connect,drop_test_database
from parking_store import ParkingStore
from scan_queue import ScanQueue
from placements import PlacementStore
from releases import ReleaseStore
from record_validation import Conflict
from tests.test_scan_queue import record,snapshot,IDENTITY

def paint_snapshot(rows):return dict(snapshot(rows),sourceId='paint',sheet='PAINT IAM')

class ReleaseTests(unittest.TestCase):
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
  self.parking=ParkingStore(self.database);self.incoming=ScanQueue(self.database);self.paint=ScanQueue(self.database,profile='paint',sheet='PAINT IAM');self.placements=PlacementStore(self.database);self.store=ReleaseStore(self.database)
  with connect(self.database) as db:
   db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
   for table in ['ReleaseUses','PlacementClaims','ParkingAudit','ParkingAssignments','ParkingLoads','ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute('DELETE FROM dbo.'+table)
   db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
  self.parking.confirm_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Physically checked empty','load':None})
  self.incoming.apply(snapshot([]),IDENTITY);self.incoming.apply(snapshot([record(2)]),IDENTITY)
  self.incoming_event=self.incoming.snapshot()['items'][0]['id']
  saved=self.placements.reserve({'eventId':self.incoming_event,'positionId':'A1','expectedVersion':1,'quantity':'60','reportedBy':'Test worker','reason':'Reviewed cart contents','requestId':str(uuid.uuid4()),'physicalChecked':True})
  self.assignment=saved['assignmentId'];self.placements.finish(self.assignment,'confirm',{'expectedVersion':2,'reportedBy':'Test worker','reason':'Cart is physically parked','requestId':str(uuid.uuid4()),'physicalChecked':True})
 def add_paint(self,rows=None):
  self.paint.apply(paint_snapshot([]),IDENTITY);self.paint.apply(paint_snapshot(rows or [record(2)]),IDENTITY)
  return self.paint.snapshot()['items'][0]['id']
 def payload(self,**changes):
  value={'assignmentId':self.assignment,'expectedVersion':3,'reportedBy':'Test worker','reason':'Cart departed and position is physically empty','requestId':str(uuid.uuid4()),'physicalChecked':True};value.update(changes);return value
 def place(self,id='A1'):return next(p for p in self.parking.snapshot()['positions'] if p['id']==id)
 def test_historical_paint_rows_never_offer_or_create_release(self):
  self.paint.apply(paint_snapshot([record(2)]),IDENTITY);initialize_database(self.database)
  self.paint.apply(paint_snapshot([record(2)]),IDENTITY)
  self.assertEqual(self.store.snapshot()['items'],[]);self.assertEqual(self.place()['status'],'occupied')
 def test_exact_new_paint_match_requires_confirmation_then_frees_space(self):
  event=self.add_paint();item=self.store.snapshot()['items'][0]
  self.assertEqual(item['match']['status'],'matched');self.assertEqual(item['match']['positionId'],'A1')
  receipt=self.store.confirm(event,self.payload());self.assertEqual(receipt['status'],'available')
  self.assertEqual(self.place()['status'],'available');self.assertIsNone(self.place()['assignment'])
  self.assertEqual(self.store.snapshot()['items'],[]);self.assertEqual(self.incoming.snapshot()['counts']['pending'],0)
  with connect(self.database) as db:
   self.assertEqual(db.execute('SELECT State FROM dbo.PlacementClaims').fetchone()[0],'released')
   self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ParkingAssignments').fetchone()[0],1)
  self.assertEqual(self.parking.history('A1')['items'][0]['action'],'released')
 def test_released_incoming_row_cannot_be_reserved_again(self):
  event=self.add_paint();self.store.confirm(event,self.payload())
  with self.assertRaises(Conflict):self.placements.reserve({'eventId':self.incoming_event,'positionId':'A1','expectedVersion':4,'quantity':'60','reportedBy':'Test worker','reason':'Attempt to replay consumed incoming row','requestId':str(uuid.uuid4()),'physicalChecked':True})
 def test_partial_quantity_and_wrong_material_do_not_clear_position(self):
  for change in [{'quantity':'30'},{'materialCode':'220999999'}]:
   with self.subTest(change=change):
    rows=[dict(record(2),**change)];event=self.add_paint(rows)
    self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'review')
    with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
    self.assertEqual(self.place()['status'],'occupied')
    # Reset only this isolated Paint source to exercise the other mismatch.
    with connect(self.database) as db:
     db.execute("UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL WHERE SourceKey='paint:PAINT IAM'")
     for table in ['ScanSourceRows','IncomingScanEvents','ScanSources']:db.execute("DELETE FROM dbo."+table+" WHERE SourceKey='paint:PAINT IAM'")
 def test_repeated_active_orders_are_ambiguous_even_with_an_exact_quantity(self):
  self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Existing physical load checked','load':{'workOrder':record(2)['workOrder'],'materialCode':'220123456','quantity':'60','unit':'sets'}})
  event=self.add_paint();self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'selection-required')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_paint_repeat_or_source_edit_blocks_stale_proposed_release(self):
  event=self.add_paint();self.paint.apply(paint_snapshot([record(2),record(3,order=record(2)['workOrder'])]),IDENTITY)
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
  self.assertEqual(self.place()['status'],'occupied')
 def test_unmatched_order_is_visible_but_cannot_release_other_work(self):
  event=self.add_paint([record(3)])
  self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'unmatched')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_paint_observation_before_placement_is_not_reused_for_a_later_arrival(self):
  event=self.add_paint()
  with connect(self.database) as db:db.execute('UPDATE dbo.IncomingScanEvents SET RecordedAt=DATEADD(minute,-10,SYSUTCDATETIME()) WHERE EventId=?',event)
  self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'review')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_source_unavailability_and_missing_acknowledgment_block_release(self):
  event=self.add_paint()
  with self.assertRaises(ValueError):self.store.confirm(event,self.payload(physicalChecked=False))
  self.paint.failure()
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_two_workers_cannot_release_one_load_twice(self):
  event=self.add_paint()
  def finish(_):
   try:self.store.confirm(event,self.payload());return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(finish,range(2)))
  self.assertCountEqual(results,['saved','conflict'])
 def test_replayed_receipt_never_frees_a_new_cart_in_the_same_position(self):
  event=self.add_paint();value=self.payload();receipt=self.store.confirm(event,value)
  other=dict(record(3));self.incoming.apply(snapshot([record(2),other]),IDENTITY)
  newevent=self.incoming.snapshot()['items'][0]['id']
  saved=self.placements.reserve({'eventId':newevent,'positionId':'A1','expectedVersion':4,'quantity':'60','reportedBy':'Test worker','reason':'New physical cart after previous departure','requestId':str(uuid.uuid4()),'physicalChecked':True})
  self.placements.finish(saved['assignmentId'],'confirm',{'expectedVersion':5,'reportedBy':'Test worker','reason':'New cart physically parked','requestId':str(uuid.uuid4()),'physicalChecked':True})
  self.assertEqual(self.store.confirm(event,value),receipt);self.assertEqual(self.place()['status'],'occupied')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload(assignmentId=saved['assignmentId'],expectedVersion=6))
 def test_failed_release_audit_rolls_every_update_back(self):
  import pyodbc
  event=self.add_paint()
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectReleaseTest ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated audit failure',1; END")
  try:
   with self.assertRaises(pyodbc.Error):self.store.confirm(event,self.payload())
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectReleaseTest')
  self.assertEqual(self.place()['status'],'occupied')
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ReleaseUses').fetchone()[0],0)
  self.store.confirm(event,self.payload());self.assertEqual(self.place()['status'],'available')

 def test_reserved_and_changed_incoming_loads_cannot_be_released(self):
  event=self.add_paint()
  with connect(self.database) as db:
   db.execute("UPDATE dbo.ParkingAssignments SET State='reserved',PlacedAt=NULL WHERE AssignmentId=?",self.assignment)
   db.execute("UPDATE dbo.ParkingPositions SET State='reserved' WHERE PositionId='A1'")
  self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'review')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
  with connect(self.database) as db:
   db.execute("UPDATE dbo.ParkingAssignments SET State='occupied',PlacedAt=DATEADD(second,-1,SYSUTCDATETIME()) WHERE AssignmentId=?",self.assignment)
   db.execute("UPDATE dbo.ParkingPositions SET State='occupied' WHERE PositionId='A1'")
  self.incoming.apply(snapshot([dict(record(2),quantity='30')]),IDENTITY)
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_stale_paint_source_blocks_release(self):
  event=self.add_paint()
  with connect(self.database) as db:db.execute("UPDATE dbo.ScanSources SET LastReadAt=DATEADD(second,-60,SYSUTCDATETIME()) WHERE SourceKey='paint:PAINT IAM'")
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
 def test_initial_inventory_load_uses_check_time_without_inventing_arrival(self):
  load={'workOrder':record(3)['workOrder'],'materialCode':record(3)['materialCode'],'quantity':'60','unit':'sets'}
  self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Actual initial inventory checked','load':load})
  self.assertIsNone(self.place('B1')['assignment']['placedAt'])
  event=self.add_paint([record(3)]);item=self.store.snapshot()['items'][0];self.assertEqual(item['match']['status'],'matched')
  self.store.confirm(event,self.payload(assignmentId=item['match']['assignmentId'],expectedVersion=1))
  self.assertEqual(self.place('B1')['status'],'available')
 def test_http_release_routes_validate_origin_fields_cursor_and_confirmation(self):
  import threading,urllib.request,urllib.error
  from http.server import ThreadingHTTPServer
  from record_service import RecordHandler
  event=self.add_paint();server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.releases=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/releases'
   for suffix,method,origin,content,payload,expected in [('', 'GET','https://outside.example','application/json',None,403),('?before=0','GET',None,'application/json',None,400),('?before=1&before=2','GET',None,'application/json',None,400),('/'+str(event)+'/confirm','POST',None,'text/plain',{},415),('/'+str(event)+'/confirm','POST',None,'application/json',{},400),('/'+str(event)+'/confirm?before=2','POST',None,'application/json',{},400)]:
    headers={'Content-Type':content}
    if origin:headers['Origin']=origin
    req=urllib.request.Request(base+suffix,method=method,headers=headers,data=json.dumps(payload).encode() if payload is not None else None)
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
    self.assertEqual(error.exception.code,expected)
   with urllib.request.urlopen(base) as response:self.assertEqual(json.load(response)['items'][0]['match']['positionId'],'A1')
   req=urllib.request.Request(base+'/'+str(event)+'/confirm',data=json.dumps(self.payload()).encode(),headers={'Content-Type':'application/json'})
   with urllib.request.urlopen(req) as response:self.assertEqual(json.load(response)['status'],'available')
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


 def test_review_retains_paint_departure_link_after_edit_and_new_same_order_load(self):
  from scan_reviews import ReviewStore
  event=self.add_paint();self.store.confirm(event,self.payload())
  self.paint.apply(paint_snapshot([dict(record(2),quantity='12')]),IDENTITY)
  current=ReviewStore(self.database).snapshot('paint')['items'][0]['id']
  self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Different physical cart checked','load':{'workOrder':record(2)['workOrder'],'materialCode':'220123456','quantity':'12','unit':'sets'}})
  review=ReviewStore(self.database);data=review.detail(current)
  linked=[a for a in data['assignments'] if a['relationship']=='source-row-link']
  possible=[a for a in data['assignments'] if a['relationship']=='same-order-only']
  self.assertEqual([(a['positionId'],a['status']) for a in linked],[('A1','released')])
  self.assertEqual([a['positionId'] for a in possible],['B1'])
  self.assertIn(current,[i['id'] for i in review.snapshot('paint')['items']])

 def add_same_order_load(self,position='B1',quantity='60',material='220123456'):
  self.parking.confirm_initial(position,{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Existing physical load checked','load':{'workOrder':record(2)['workOrder'],'materialCode':material,'quantity':quantity,'unit':'sets'}})
  return self.place(position)['assignment']['id']
 def test_worker_selects_one_exact_load_and_other_position_stays_occupied(self):
  other=self.add_same_order_load();event=self.add_paint();proposal=self.store.snapshot()['items'][0]['match']
  self.assertEqual(proposal['status'],'selection-required');self.assertEqual({c['positionId'] for c in proposal['candidates']},{'A1','B1'})
  self.store.confirm(event,self.payload(assignmentId=other,expectedVersion=1,positionSelected=True))
  self.assertEqual(self.place('B1')['status'],'available');self.assertEqual(self.place()['status'],'occupied')
  audit=self.parking.history('B1')['items'][0]
  self.assertEqual(audit['after']['selectionMethod'],'worker-selected')
  self.assertEqual(set(audit['after']['eligiblePositions']),{'A1','B1'})
 def test_partial_or_different_material_positions_cannot_be_selected(self):
  partial=self.add_same_order_load(quantity='30');self.add_same_order_load('B2',material='220999999');event=self.add_paint()
  proposal=self.store.snapshot()['items'][0]['match'];self.assertEqual(proposal['status'],'selection-required');self.assertEqual([c['positionId'] for c in proposal['candidates']],['A1'])
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload(assignmentId=partial,expectedVersion=1,positionSelected=True))
  self.store.confirm(event,self.payload(positionSelected=True));self.assertEqual(self.place('B1')['status'],'occupied');self.assertEqual(self.place('B2')['status'],'occupied')
 def test_selected_load_is_revalidated_for_version_and_source(self):
  other=self.add_same_order_load();event=self.add_paint()
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload(assignmentId=other,expectedVersion=0,positionSelected=True))
  self.incoming.apply(snapshot([dict(record(2),quantity='12')]),IDENTITY)
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload(positionSelected=True))
  self.assertEqual(self.place()['status'],'occupied');self.assertEqual(self.place('B1')['status'],'occupied')
 def test_two_workers_selecting_different_positions_cannot_reuse_one_paint_row(self):
  other=self.add_same_order_load();event=self.add_paint()
  def choose(target):
   assignment,version=target
   try:self.store.confirm(event,self.payload(assignmentId=assignment,expectedVersion=version,positionSelected=True));return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:self.assertCountEqual(list(pool.map(choose,[(self.assignment,3),(other,1)])),['saved','conflict'])
  self.assertEqual(sum(self.place(p)['status']=='available' for p in ['A1','B1']),1)
 def test_selection_requires_true_acknowledgment_and_exact_retry(self):
  self.add_same_order_load();event=self.add_paint()
  for flag in [False,1,'yes']:
   with self.subTest(flag=flag),self.assertRaises(ValueError):self.store.confirm(event,self.payload(positionSelected=flag))
  value=self.payload(positionSelected=True);receipt=self.store.confirm(event,value)
  self.assertEqual(self.store.confirm(event,value),receipt)
  changed=dict(value);changed.pop('positionSelected')
  with self.assertRaises(ValueError):self.store.confirm(event,changed)


 def test_replaced_incoming_source_blocks_unique_and_selected_release(self):
  self.incoming.apply(snapshot([record(2)]),'b'*64)
  event=self.add_paint()
  self.assertEqual(self.store.snapshot()['items'][0]['match']['status'],'review')
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload())
  self.assertEqual(self.place()['status'],'occupied')
 def test_replaced_incoming_source_is_excluded_from_position_choices(self):
  self.add_same_order_load()
  self.incoming.apply(snapshot([record(2)]),'b'*64)
  event=self.add_paint()
  candidates=self.store.snapshot()['items'][0]['match']['candidates']
  self.assertEqual([c['positionId'] for c in candidates],['B1'])
  with self.assertRaises(Conflict):self.store.confirm(event,self.payload(positionSelected=True))
  self.assertEqual(self.place()['status'],'occupied')

if __name__=='__main__':unittest.main()
