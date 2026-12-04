import json,threading,unittest,uuid,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from sqlserver_store import initialize_database,connect,drop_test_database
from parking_store import ParkingStore

class ParkingSqlTests(unittest.TestCase):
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
  self.store=ParkingStore(self.database)
  with connect(self.database) as db:
   for table in ('ParkingAudit','ParkingAssignments','ParkingLoads'):db.execute('DELETE FROM dbo.'+table)
   db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
 def load(self,db,order='601TEST001'):
  load=str(uuid.uuid4())
  db.execute('INSERT INTO dbo.ParkingLoads (LoadId,WorkOrder,MaterialCode,Description,Quantity,Unit) VALUES (?,?,?,?,?,?)',load,order,'TEST-MAT','Isolated test load',60,'sets')
  return load
 def assign(self,db,position='A1',order='601TEST001'):
  load=self.load(db,order);assignment=str(uuid.uuid4())
  db.execute("UPDATE dbo.ParkingPositions SET State='occupied',Version=2,LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId=?",position)
  db.execute("INSERT INTO dbo.ParkingAssignments (AssignmentId,LoadId,PositionId,State) VALUES (?,?,?,'occupied')",assignment,load,position)
  return load,assignment
 def test_initialization_seeds_only_fifty_unconfirmed_places(self):
  snapshot=self.store.snapshot()
  self.assertEqual(snapshot['counts'],{'total':50,'available':0,'reserved':0,'occupied':0,'needsCheck':50})
  self.assertEqual({p['id'] for p in snapshot['positions']},{lane+str(n) for lane in 'AB' for n in range(1,26)})
  self.assertTrue(all(p['assignment'] is None and p['lastConfirmedAt'] is None and p['version']==0 for p in snapshot['positions']))
  with connect(self.database) as db:
   for table in ('ParkingLoads','ParkingAssignments','ParkingAudit'):self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0],0)
 def test_restart_and_repeat_migration_preserve_existing_assignments(self):
  with connect(self.database) as db:self.assign(db)
  initialize_database(self.database);snapshot=ParkingStore(self.database).snapshot()
  place=next(p for p in snapshot['positions'] if p['id']=='A1')
  self.assertEqual(place['status'],'occupied');self.assertEqual(place['assignment']['workOrder'],'601TEST001')
  self.assertEqual(place['assignment']['quantity'],'60');self.assertEqual(snapshot['counts']['occupied'],1)
 def test_repeated_work_orders_are_separate_loads(self):
  with connect(self.database) as db:
   one=self.assign(db,'A1');two=self.assign(db,'B1')
  self.assertNotEqual(one[0],two[0]);self.assertEqual(self.store.snapshot()['counts']['occupied'],2)
 def test_one_active_assignment_per_place_and_per_load(self):
  import pyodbc
  with connect(self.database) as db:load,assignment=self.assign(db)
  for position,reuse_load in [('A1',False),('B1',True)]:
   with self.assertRaises(pyodbc.IntegrityError):
    with connect(self.database) as db:
     candidate=load if reuse_load else self.load(db)
     db.execute("INSERT INTO dbo.ParkingAssignments (AssignmentId,LoadId,PositionId,State) VALUES (?,?,?,'occupied')",str(uuid.uuid4()),candidate,position)
 def test_available_requires_confirmation_and_invalid_positions_are_rejected(self):
  import pyodbc
  for statement,args in [("UPDATE dbo.ParkingPositions SET State='available' WHERE PositionId='A1'",()),("INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES (?,?,?)",('A26','A',26))]:
   with self.assertRaises(pyodbc.IntegrityError):
    with connect(self.database) as db:db.execute(statement,*args)
 def test_inconsistent_state_is_uncertain_not_free(self):
  with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='occupied' WHERE PositionId='A1'")
  snapshot=self.store.snapshot();place=next(p for p in snapshot['positions'] if p['id']=='A1')
  self.assertEqual(place['status'],'needs-check');self.assertEqual(snapshot['counts']['available'],0)
  self.assertTrue(snapshot['warning'])
 def test_released_assignment_stays_in_history_but_does_not_occupy_place(self):
  with connect(self.database) as db:
   load,assignment=self.assign(db)
   db.execute("UPDATE dbo.ParkingAssignments SET State='released',EndedAt=SYSUTCDATETIME() WHERE AssignmentId=?",assignment)
   db.execute("UPDATE dbo.ParkingPositions SET State='available',Version=3 WHERE PositionId='A1'")
  snapshot=self.store.snapshot();place=next(p for p in snapshot['positions'] if p['id']=='A1')
  self.assertEqual(place['status'],'available');self.assertIsNone(place['assignment'])
  with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ParkingAssignments').fetchone()[0],1)
 def test_position_audit_is_paged_and_survives_restart(self):
  with connect(self.database) as db:
   for version in range(1,24):
    db.execute('INSERT INTO dbo.ParkingAudit (PositionId,Action,PositionVersion,Reason,ReportedBy,ServiceAccount,RequestId,BeforeState,AfterState) VALUES (?,?,?,?,?,?,?,?,?)','A1','marked-unconfirmed',version,'Isolated test check','Test worker','Test service',str(uuid.uuid4()),'{}','{}')
  first=ParkingStore(self.database).history('A1');self.assertEqual(len(first['items']),20)
  second=self.store.history('A1',first['nextBefore']);self.assertEqual(len(second['items']),3)
  self.assertIsNone(second['nextBefore']);self.assertGreater(first['items'][-1]['auditId'],second['items'][0]['auditId'])
  for bad in ['A0','B26','a1','A01','A1\n']:
   with self.assertRaises(ValueError):self.store.history(bad)
 def test_http_routes_are_readonly_and_origin_checked(self):
  from record_service import RecordHandler
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.parking=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/parking'
   with urllib.request.urlopen(base) as response:self.assertEqual(json.load(response)['counts']['needsCheck'],50)
   with urllib.request.urlopen(base+'/A1/history') as response:self.assertEqual(json.load(response)['items'],[])
   for suffix,method,origin,expected in [('', 'POST','http://127.0.0.1:4180',405),('', 'GET','https://outside.example',403),('?file=private.xlsx','GET','http://127.0.0.1:4180',400),('/A0/history','GET','http://127.0.0.1:4180',400)]:
    request=urllib.request.Request(base+suffix,method=method,headers={'Origin':origin})
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(request)
    self.assertEqual(error.exception.code,expected)
   class Broken:
    def snapshot(self):raise __import__('pyodbc').OperationalError('private database address')
   server.parking=Broken()
   with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(base)
   self.assertEqual(error.exception.code,503);self.assertNotIn('private database',error.exception.read().decode())
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


 def confirmation(self,**changes):
  value={'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Physically checked empty','load':None}
  value.update(changes);return value
 def test_initial_empty_confirmation_is_audited_and_idempotent(self):
  value=self.confirmation();result=self.store.confirm_initial('A1',value)
  self.assertEqual(result['version'],1)
  self.assertEqual(self.store.confirm_initial('A1',value),result)
  place=next(p for p in self.store.snapshot()['positions'] if p['id']=='A1')
  self.assertEqual(place['status'],'available');self.assertTrue(place['lastConfirmedAt'])
  history=self.store.history('A1')['items'];self.assertEqual(len(history),1)
  self.assertEqual(history[0]['action'],'initial-confirmed');self.assertEqual(history[0]['reportedBy'],'Test worker')
  self.assertEqual(history[0]['before']['status'],'needs-check');self.assertEqual(history[0]['after']['status'],'available')
 def test_initial_occupied_creates_distinct_load_and_assignment(self):
  load={'workOrder':'601TEST001','materialCode':'TEST-MAT','description':'Existing load','quantity':'12.500','unit':'sets'}
  for position in ['A1','B1']:self.store.confirm_initial(position,self.confirmation(status='occupied',load=load))
  places=[p for p in self.store.snapshot()['positions'] if p['id'] in ['A1','B1']]
  self.assertTrue(all(p['assignment']['quantity']=='12.5' and p['assignment']['placedAt'] is None for p in places))
  self.assertNotEqual(places[0]['assignment']['loadId'],places[1]['assignment']['loadId'])
  initialize_database(self.database);self.assertEqual(self.store.snapshot()['counts']['occupied'],2)
 def test_initial_confirmation_never_overwrites_assignment_or_confirmed_space(self):
  from record_validation import Conflict
  with connect(self.database) as db:self.assign(db)
  for position,version in [('A1',2),('B1',1)]:
   if position=='B1':self.store.confirm_initial(position,self.confirmation())
   with self.assertRaises(Conflict):self.store.confirm_initial(position,self.confirmation(expectedVersion=version))
  self.assertEqual(self.store.snapshot()['counts']['occupied'],1)
 def test_initial_confirmation_rejects_bad_input_without_writes(self):
  cases=[{'expectedVersion':True},{'expectedVersion':-1},{'status':'reserved'},{'reportedBy':'x'},{'reason':'no'},{'requestId':'bad'},{'unexpected':1},{'load':{}},
   {'status':'occupied','load':None},{'status':'occupied','load':{'workOrder':'test','quantity':'1','unit':'sets','materialCode':False}}]
  base={'workOrder':'601TEST','quantity':'1','unit':'sets'}
  for quantity in ['NaN','Infinity','0','-1','1.0001','1000000000000000']:
   cases.append({'status':'occupied','load':dict(base,quantity=quantity)})
  for changes in cases:
   with self.subTest(changes=changes),self.assertRaises(ValueError):self.store.confirm_initial('A1',self.confirmation(**changes))
  self.assertEqual(self.store.snapshot()['counts']['needsCheck'],50);self.assertEqual(self.store.history('A1')['items'],[])
 def test_initial_confirmation_request_reuse_and_stale_version_rejected(self):
  from record_validation import Conflict
  value=self.confirmation();self.store.confirm_initial('A1',value)
  with self.assertRaises(Conflict):self.store.confirm_initial('A1',self.confirmation())
  with self.assertRaises(ValueError):self.store.confirm_initial('B1',value)
  with self.assertRaises(ValueError):self.store.confirm_initial('A1',dict(value,reason='Changed request details'))
 def test_initial_confirmation_concurrent_checks_only_one_wins(self):
  from concurrent.futures import ThreadPoolExecutor
  from record_validation import Conflict
  def save(_):
   try:self.store.confirm_initial('A1',self.confirmation());return 'saved'
   except Conflict:return 'conflict'
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,range(2)))
  self.assertCountEqual(results,['saved','conflict']);self.assertEqual(len(self.store.history('A1')['items']),1)
 def test_initial_confirmation_http_validation_and_origin(self):
  from record_service import RecordHandler
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.parking=self.store
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/parking/A1/initial-check'
   for origin,content,value,expected in [('https://outside.example','application/json',self.confirmation(),403),('http://127.0.0.1:4180','text/plain',self.confirmation(),415),('http://127.0.0.1:4180','application/json',{},400)]:
    req=urllib.request.Request(base,data=json.dumps(value).encode(),headers={'Origin':origin,'Content-Type':content})
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
    self.assertEqual(error.exception.code,expected)
   req=urllib.request.Request(base,data=json.dumps(self.confirmation()).encode(),headers={'Origin':'http://127.0.0.1:4180','Content-Type':'application/json'})
   with urllib.request.urlopen(req) as response:self.assertEqual(json.load(response)['version'],1)
   req=urllib.request.Request(base,data=json.dumps(self.confirmation()).encode(),headers={'Content-Type':'application/json'})
   with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
   self.assertEqual(error.exception.code,409)
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


 def test_initial_confirmation_rolls_back_every_write_when_audit_fails(self):
  import pyodbc
  with connect(self.database) as db:db.execute("CREATE TRIGGER RejectTestAudit ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated audit failure',1; END")
  try:
   with self.assertRaises(pyodbc.Error):self.store.confirm_initial('A1',self.confirmation(status='occupied',load={'workOrder':'TEST','quantity':'1','unit':'sets'}))
  finally:
   with connect(self.database) as db:db.execute('DROP TRIGGER RejectTestAudit')
  self.assertEqual(self.store.snapshot()['counts']['needsCheck'],50)
  with connect(self.database) as db:
   for table in ('ParkingLoads','ParkingAssignments','ParkingAudit'):self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0],0)
 def test_concurrent_same_initial_request_commits_once(self):
  from concurrent.futures import ThreadPoolExecutor
  value=self.confirmation()
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:self.store.confirm_initial('A1',value),range(2)))
  self.assertEqual(results[0],results[1]);self.assertEqual(len(self.store.history('A1')['items']),1)

if __name__=='__main__':unittest.main()
