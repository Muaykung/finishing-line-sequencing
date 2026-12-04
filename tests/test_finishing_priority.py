import json,tempfile,unittest,threading
from datetime import datetime,timezone
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError

try:
    from finishing_priority import FinishingPriority
except ModuleNotFoundError as error:
    if error.name!='finishing_priority':raise
    FinishingPriority=None


class FinishingPriorityTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(FinishingPriority,'Read-only Finishing Scheduling feed is missing')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.settings=self.root/'finishing-source.json'
        self.settings.write_text(json.dumps({'projectRoot':str(self.root),'phpExe':str(self.root/'php.exe')}))
        self.now=datetime(2026,11,20,4,tzinfo=timezone.utc).timestamp();self.calls=0
        self.payload={'available':True,'complete':True,'health':'idle','checkedAt':'2026-11-20T03:59:50Z',
            'generatedAt':'2026-11-20T04:00:00Z','strategy':'oldest','priorities':[
                {'rank':1,'workOrder':'601200001','materialCode':'220123456','description':'DB1234','urgent':False}]}
        def run(config):self.calls+=1;return self.payload
        self.store=FinishingPriority(self.settings,runner=run,clock=lambda:self.now)
        self.store.refresh()

    def test_valid_authoritative_top_three_is_read_only_and_cached(self):
        result=self.store.snapshot();self.assertEqual(result['status'],'available');self.assertTrue(result['readOnly'])
        self.assertEqual(result['priorities'],self.payload['priorities'])
        self.assertEqual(self.store.snapshot(),result);self.assertEqual(self.calls,1)
        self.assertNotIn(str(self.root),json.dumps(result))

    def test_stale_or_failed_source_clears_old_priority_instead_of_reusing_it(self):
        self.assertEqual(len(self.store.snapshot()['priorities']),1)
        self.now+=120
        self.assertEqual(self.store.snapshot()['status'],'stale')
        self.assertEqual(self.store.snapshot()['priorities'],[])
        self.payload['health']='failed';self.now+=21
        self.assertEqual(self.store.snapshot()['priorities'],[])

    def test_unconfigured_source_and_runner_failure_do_not_fabricate_jobs(self):
        self.settings.unlink();result=self.store.snapshot()
        self.assertEqual(result['status'],'not-connected');self.assertEqual(result['priorities'],[])
        self.settings.write_text(json.dumps({'projectRoot':str(self.root),'phpExe':str(self.root/'php.exe')}))
        self.store.runner=lambda _:(_ for _ in ()).throw(RuntimeError('private path/credentials must not leak'))
        self.now+=21
        self.store.refresh()
        result=self.store.snapshot();self.assertEqual(result['status'],'unavailable');self.assertNotIn('private',json.dumps(result))

    def test_duplicate_invalid_or_nonordinal_priority_feed_is_refused(self):
        for rows in [[self.payload['priorities'][0]]*2,[dict(self.payload['priorities'][0],rank=0)],
            [dict(self.payload['priorities'][0],workOrder='<script>')],[dict(self.payload['priorities'][0],materialCode=None)]]:
            with self.subTest(rows=rows):
                store=FinishingPriority(self.settings,runner=lambda _:dict(self.payload,priorities=rows),clock=lambda:self.now)
                store.refresh()
                self.assertEqual(store.snapshot()['status'],'unavailable');self.assertEqual(store.snapshot()['priorities'],[])

    def test_incomplete_import_and_future_or_missing_time_have_no_actionable_priority(self):
        for patch in [{'complete':False},{'generatedAt':'2026-11-21T04:00:00Z'},{'checkedAt':None}]:
            with self.subTest(patch=patch):
                store=FinishingPriority(self.settings,runner=lambda _:self.payload|patch,clock=lambda:self.now)
                store.refresh()
                self.assertNotEqual(store.snapshot()['status'],'available');self.assertEqual(store.snapshot()['priorities'],[])

    def test_request_does_not_launch_or_wait_for_slow_scheduling_query(self):
        store=FinishingPriority(self.settings,runner=lambda _:self.fail('GET must not run Scheduling query'),clock=lambda:self.now)
        self.assertEqual(store.snapshot()['status'],'loading')
        self.assertEqual(store.snapshot()['priorities'],[])

    def test_reader_must_match_current_canonical_excel_files_not_just_report_idle(self):
        configuration={};metadata=[]
        for profile,name in [('station1','02.Scan_WO_Moulding_2026.xlsx'),('grind','03.Scan_WO_GRIND_2026.xlsx'),('packing','05.Scan_WO_Pack_Online_2026.xlsx')]:
            path=self.root/name;path.write_bytes(b'Synthetic source');configuration[profile]=str(path)
            stat=path.stat();metadata.append({'file':name,'size':stat.st_size,'modified_ns':stat.st_mtime_ns})
        store=FinishingPriority(self.settings,runner=lambda _:self.payload|{'sourceFiles':metadata},clock=lambda:self.now,sources=lambda:configuration)
        store.refresh();self.assertEqual(store.snapshot()['status'],'available')
        Path(configuration['grind']).write_bytes(b'Another saved scan now exists')
        self.assertEqual(store.snapshot()['status'],'stale');self.assertEqual(store.snapshot()['priorities'],[])

    def test_parking_database_failure_does_not_kill_background_refresh(self):
        class TransientDatabaseError(Exception):pass
        store=FinishingPriority(self.settings,runner=lambda _:self.payload,clock=lambda:self.now,parking=lambda:(_ for _ in ()).throw(TransientDatabaseError()))
        store.refresh();self.assertEqual(store.snapshot()['status'],'unavailable')

    def test_parked_collection_includes_orders_outside_global_top_three(self):
        from tests.test_collection_queues import load
        jobs=[{'workOrder':'601200001','materialCode':'220123456','description':'DB1234','state':'waiting','planRank':45,'recordedLines':[]}]
        store=FinishingPriority(self.settings,runner=lambda _:self.payload|{'collectionJobs':jobs},clock=lambda:self.now,parking=lambda:{'positions':[load()]})
        store.refresh();result=store.snapshot()
        self.assertEqual(result['collection']['items'][0]['planRank'],45)
        self.assertEqual(result['collection']['items'][0]['positionId'],'A1')

    def test_loopback_feed_and_tv_allowlist_are_read_only(self):
        from record_service import RecordHandler
        from tv_server import api_route
        server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.finishing=self.store
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}/api/finishing'
            with urlopen(url) as response:self.assertTrue(json.load(response)['readOnly'])
            for request,status in [(Request(url,method='POST'),405),(Request(url,headers={'Origin':'https://outside.example'}),403),(Request(url+'?path=anything'),400)]:
                with self.assertRaises(HTTPError) as error:urlopen(request)
                self.assertEqual(error.exception.code,status)
            self.assertEqual(api_route('/api/finishing',''),'/api/finishing')
            with self.assertRaises(ValueError):api_route('/api/finishing','path=anything')
        finally:server.shutdown();server.server_close();worker.join(timeout=2)
