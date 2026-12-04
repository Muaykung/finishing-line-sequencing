import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError

from record_service import RecordHandler


class OperationsStatusTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name);self.receipt=self.root/'backup-status.json'
        self.backup=self.root/'private-backup.bak';self.backup.write_bytes(b'test fixture')
        self.now=1792134000

    def snapshot(self,probe=lambda:True,**kwargs):
        from operations_status import status_snapshot
        return status_snapshot(probe,self.receipt,now=self.now,**kwargs)

    def test_sql_evidence_handles_protected_backup_folder_without_changing_permissions(self):
        self.write()
        calls=[]
        def sql_probe(saved):
            calls.append(saved['backupFile'])
            return True
        with patch.object(Path,'is_file',side_effect=PermissionError('protected SQL folder')):
            value=self.snapshot(backup_probe=sql_probe)
        self.assertEqual(value['backup']['status'],'verified')
        self.assertIs(value['backup']['filePresent'],True)
        self.assertEqual(calls,[str(self.backup)])
        self.assertNotIn(str(self.root),json.dumps(value))

    def test_missing_unavailable_and_invalid_probe_results_do_not_show_green(self):
        self.write()
        for result,status in [(False,'missing'),(None,'unavailable'),('yes','unavailable'),(1,'unavailable')]:
            with self.subTest(result=result):
                value=self.snapshot(backup_probe=lambda saved:result)
                self.assertEqual(value['backup']['status'],status)
        def failure(saved):raise RuntimeError('private SQL error')
        value=self.snapshot(backup_probe=failure)
        self.assertEqual(value['backup']['status'],'unavailable')
        self.assertNotIn('private SQL error',json.dumps(value))

    def test_sql_presence_does_not_override_stale_or_failed_verification(self):
        self.write(age=37*3600)
        self.assertEqual(self.snapshot(backup_probe=lambda saved:True)['backup']['status'],'stale')
        self.write(latest='failed')
        self.assertEqual(self.snapshot(backup_probe=lambda saved:True)['backup']['status'],'warning')
        self.write(age=-3600)
        calls=[]
        self.assertEqual(self.snapshot(backup_probe=lambda saved:calls.append(saved))['backup']['status'],'unavailable')
        self.assertEqual(calls,[])

    def write(self,age=60,latest='verified'):
        stamp=datetime.fromtimestamp(self.now-age,timezone.utc).isoformat()
        self.receipt.write_text(json.dumps({'lastAttempt':{'status':latest},'lastSuccess':{'verified':True,'completedAt':stamp,'backupFile':str(self.backup)},'lastRestoreCheck':{'checkedAt':stamp,'result':{'integrity':'passed','temporaryDatabaseRemoved':True}}}),encoding='utf-8')

    def test_verified_status_is_read_only_and_does_not_expose_paths(self):
        self.write();before=self.receipt.read_bytes();value=self.snapshot()
        self.assertEqual(value['database'],'available');self.assertEqual(value['backup']['status'],'verified')
        self.assertEqual(value['restore']['status'],'passed');self.assertEqual(before,self.receipt.read_bytes())
        self.assertNotIn(str(self.root),json.dumps(value));self.assertNotIn('private-backup',json.dumps(value))

    def test_missing_stale_future_and_failed_attempts_cannot_show_green(self):
        self.assertEqual(self.snapshot()['backup']['status'],'unavailable')
        self.write(age=37*3600);self.assertEqual(self.snapshot()['backup']['status'],'stale')
        self.write(age=-3600);self.assertEqual(self.snapshot()['backup']['status'],'unavailable')
        self.write(latest='failed');self.assertEqual(self.snapshot()['backup']['status'],'warning')
        self.write();self.backup.unlink();self.assertEqual(self.snapshot()['backup']['status'],'missing')

    def test_database_failure_and_malformed_receipt_do_not_expose_errors(self):
        self.receipt.write_text('{bad json',encoding='utf-8')
        def fail():raise RuntimeError('secret connection details')
        value=self.snapshot(fail);self.assertEqual(value['database'],'unavailable')
        self.assertEqual(value['backup']['status'],'unavailable');self.assertNotIn('secret',json.dumps(value))

    def test_health_endpoint_uses_origin_checks(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler)
        server.status_provider=lambda:{'database':'available','backup':{'status':'verified'}}
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        url=f'http://127.0.0.1:{server.server_port}/api/health'
        with urlopen(url) as response:self.assertEqual(json.load(response)['database'],'available')
        with self.assertRaises(HTTPError) as caught:urlopen(Request(url,headers={'Origin':'https://example.com'}))
        self.assertEqual(caught.exception.code,403)


if __name__=='__main__':unittest.main()
