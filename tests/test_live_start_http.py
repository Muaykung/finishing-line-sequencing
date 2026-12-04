import json,threading,unittest,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from tests import test_live_start as fixtures
from record_service import RecordHandler
from scan_reviews import ReviewStore
from sqlserver_store import connect

class LiveStartHttpTests(fixtures.LiveStartFixture):
    def setUp(self):
        super().setUp()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler)
        self.server.live_start=self.store;self.server.reviews=ReviewStore(self.database)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop_server)
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def stop_server(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)
    def request(self,path='/api/live-start',method='GET',payload=None,headers=None):
        actual={'Origin':'http://127.0.0.1:4180',**(headers or {})}
        if payload is not None:
            actual.setdefault('Content-Type','application/json');data=json.dumps(payload).encode()
        else:data=None
        request=urllib.request.Request(self.base+path,data=data,method=method,headers=actual)
        try:
            with urllib.request.urlopen(request,timeout=15) as response:return response.status,json.load(response)
        except urllib.error.HTTPError as error:return error.code,json.loads(error.read())
    def test_preview_apply_history_and_exact_retry_use_the_host_api(self):
        status,preview=self.request();self.assertEqual(status,200);self.assertEqual(preview['blockers'],[])
        value=self.payload(preview['token']);status,receipt=self.request(method='POST',payload=value)
        self.assertEqual(status,200);self.assertEqual(receipt['startId'],value['requestId'])
        self.assertEqual(self.request(method='POST',payload=value),(200,receipt))
        self.assertEqual(self.request('/api/live-start/history'),(200,{'storage':'sqlserver','items':[receipt]}))
    def test_origin_query_body_and_method_validation_is_fail_closed(self):
        cases=[('/api/live-start','GET',None,{'Origin':'https://outside.example'},403),
            ('/api/live-start?unknown=1','GET',None,None,400),
            ('/api/live-start/history?before=1','GET',None,None,400),
            ('/api/live-start/history','POST',{},None,405),
            ('/api/live-start/other','GET',None,None,404),
            ('/api/live-start','POST',{},None,400),
            ('/api/live-start','POST',{}, {'Content-Type':'text/plain'},415),
            ('/api/live-start','GET',None,{'Sec-Fetch-Site':'cross-site'},403)]
        for path,method,payload,headers,status in cases:
            with self.subTest(path=path,method=method):
                actual,body=self.request(path,method,payload,headers)
                self.assertEqual(actual,status);self.assertNotIn(str(self.root),json.dumps(body))
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],0)
    def test_disabled_and_stale_conflicts_are_distinct_from_uncertain_server_failure(self):
        value=self.payload();self.settings.write_text('{"enabled":false}')
        self.assertEqual(self.request(method='POST',payload=value)[0],409)
        self.store.preview=lambda:(_ for _ in ()).throw(OSError(str(self.root)))
        status,body=self.request();self.assertEqual(status,503);self.assertNotIn(str(self.root),json.dumps(body))
    def test_write_open_paint_is_a_definitive_actionable_conflict_not_an_uncertain_commit(self):
        value=self.payload()
        with self.paths['paint'].open('r+b'):
            status,body=self.request(method='POST',payload=value)
        self.assertEqual(status,409);self.assertIn('Close both Excel workbooks',body['error'])
        self.assertEqual(self.store.history()['items'],[])
        self.assertNotIn(str(self.root),json.dumps(body))
    def test_review_scope_is_validated_and_old_events_are_readable_after_start(self):
        self.store.apply(self.payload())
        status,data=self.request('/api/reviews?source=station1&scope=history')
        self.assertEqual(status,200);self.assertEqual(data['scope'],'history');self.assertTrue(data['items'])
        self.assertEqual(self.request('/api/reviews?source=station1&scope=live')[1]['items'],[])
        for path in ('/api/reviews?source=station1&scope=invalid','/api/reviews?scope=live&scope=history','/api/reviews?source=station1&scope=history&before=bad'):
            self.assertEqual(self.request(path)[0],400)

if __name__=='__main__':unittest.main()
