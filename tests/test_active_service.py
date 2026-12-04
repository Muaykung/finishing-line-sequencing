import json,threading,unittest,uuid
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from record_service import RecordHandler

class ActiveServiceTests(unittest.TestCase):
 def test_retired_routes_are_not_exposed(self):
  class Legacy:
   def list(self,*args):return {'records':{},'storage':'sqlserver'}
   def latest(self,*args):return {'items':[]}
   def sync(self):pass
   def page(self,*args):return {'events':[]}
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler)
  server.store=server.inventory=server.archive=Legacy()
  worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  try:
   for route in ['/api/records/live','/api/inventory/live','/api/history/live']:
    with self.subTest(route=route),self.assertRaises(HTTPError) as caught:
     urlopen(f'http://127.0.0.1:{server.server_port}'+route)
    self.assertEqual(caught.exception.code,404)
   with self.assertRaises(HTTPError) as caught:
    urlopen(Request(f'http://127.0.0.1:{server.server_port}/api/records/live',headers={'Origin':'https://outside.example'}))
   self.assertEqual(caught.exception.code,403)
  finally:server.shutdown();server.server_close();worker.join(timeout=2)

 def test_new_database_initializes_only_active_schema_and_pings(self):
  from sqlserver_store import initialize_database,connect,drop_test_database,ping_database,TABLES
  database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12]
  try:
   initialize_database(database);self.assertTrue(ping_database(database))
   with connect(database) as db:
    tables={r[0] for r in db.execute('SELECT name FROM sys.tables WHERE is_ms_shipped=0')}
   self.assertEqual(tables,set(TABLES))
   self.assertFalse(tables & {'TrolleyRecords','MovementEvents','MovementImports','InventoryCorrections'})
  finally:drop_test_database(database)

if __name__=='__main__':unittest.main()
