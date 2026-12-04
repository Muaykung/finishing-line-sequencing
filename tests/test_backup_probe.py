import unittest
from contextlib import contextmanager

from backup_probe import CachedBackupProbe, sql_backup_present


class BackupProbeTests(unittest.TestCase):
    def setUp(self):
        self.folder=r'C:\SQL\Backup'
        self.saved={'server':r'.\SQLEXPRESS','database':'TrolleyTrackingPilot','verified':True,
                    'backupFile':self.folder+r'\TrolleyTrackingPilot-20261119T011349977151Z-099b4e10.bak',
                    'completedAt':'2026-11-19T01:13:50+00:00'}
        self.header={'DatabaseName':'TrolleyTrackingPilot','BackupType':1,
                     'IsCopyOnly':True,'HasBackupChecksums':True,'IsDamaged':False}
        self.calls=[]

    def connector(self,headers=None,error=None):
        outer=self
        class Cursor:
            def execute(self,sql):
                outer.calls.append(sql)
                if error:raise error
                self.folder_query='InstanceDefaultBackupPath' in sql
                return self
            def fetchone(self):return (outer.folder,)
            @property
            def description(self):return [(k,) for k in outer.header]
            def fetchall(self):
                return [tuple(h[k] for k in outer.header) for h in (headers if headers is not None else [outer.header])]
        @contextmanager
        def connect(database,autocommit=False):
            self.assertEqual(database,'master');self.assertTrue(autocommit)
            yield Cursor()
        return connect

    def check(self,saved=None,**kwargs):
        return sql_backup_present(saved or self.saved,server=r'.\SQLEXPRESS',database='TrolleyTrackingPilot',**kwargs)

    def test_reads_only_matching_header_in_sql_default_local_backup_folder(self):
        self.assertIs(self.check(connector=self.connector()),True)
        self.assertEqual(len(self.calls),2)
        self.assertIn('RESTORE HEADERONLY',self.calls[1])
        self.assertNotIn('RESTORE DATABASE',self.calls[1])

    def test_receipt_cannot_redirect_sql_to_network_or_unrelated_files(self):
        paths=[r'\\attacker\share\TrolleyTrackingPilot-20261119T011349977151Z-099b4e10.bak',
               r'C:\Other\TrolleyTrackingPilot-20261119T011349977151Z-099b4e10.bak',
               self.folder+r'\other.bak',self.folder+r'\..\secret.bak',r'C:relative.bak',
               self.folder+r"\bad'; SELECT 1;--.bak"]
        for path in paths:
            with self.subTest(path=path):
                self.calls.clear()
                self.assertIsNone(self.check({**self.saved,'backupFile':path},connector=self.connector()))
                self.assertFalse(any('RESTORE HEADERONLY' in q for q in self.calls))

    def test_wrong_instance_database_or_unverified_receipt_is_not_probed(self):
        for change in [{'server':'another-host'},{'database':'master'},{'verified':False}]:
            self.calls.clear()
            self.assertIsNone(self.check({**self.saved,**change},connector=self.connector()))
            self.assertEqual(self.calls,[])

    def test_invalid_or_damaged_header_cannot_establish_presence(self):
        for change in [{'DatabaseName':'another-db'},{'BackupType':2},{'IsCopyOnly':False},
                       {'HasBackupChecksums':False},{'IsDamaged':True}]:
            self.assertIsNone(self.check(connector=self.connector(headers=[{**self.header,**change}])))
        self.assertIsNone(self.check(connector=self.connector(headers=[])))
        self.assertIsNone(self.check(connector=self.connector(headers=[self.header,self.header])))

    def test_sql_errors_remain_unavailable(self):
        self.assertIsNone(self.check(connector=self.connector(error=RuntimeError('missing or inaccessible backup'))))

    def test_cache_rechecks_after_expiry_and_when_receipt_changes(self):
        clock=[10.0];calls=[];answer=[True]
        def probe(saved):calls.append(dict(saved));return answer[0]
        cached=CachedBackupProbe(probe,clock=lambda:clock[0],ttl=30)
        self.assertIs(cached(self.saved),True)
        answer[0]=None;clock[0]=39.9
        self.assertIs(cached(dict(self.saved)),True)
        self.assertEqual(len(calls),1)
        clock[0]=40
        self.assertIsNone(cached(self.saved))
        self.assertEqual(len(calls),2)
        changed={**self.saved,'completedAt':'2026-11-19T02:00:00+00:00'}
        self.assertIsNone(cached(changed))
        self.assertEqual(len(calls),3)


if __name__=='__main__':unittest.main()
