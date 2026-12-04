"""Review regressions use only generated databases and synthetic saved files."""
import json,os,unittest,zipfile
from contextlib import contextmanager
from unittest.mock import patch
from record_validation import Conflict
from sqlserver_store import connect
from tests.test_live_start import LiveStartFixture
from tests.live_start_fixtures import row,workbook

def combined_workbook(paths):
    with zipfile.ZipFile(paths['station1']) as z: mould={n:z.read(n) for n in z.namelist()}
    with zipfile.ZipFile(paths['paint']) as z: paint=z.read('xl/worksheets/sheet1.xml')
    mould['xl/workbook.xml']=mould['xl/workbook.xml'].replace(b'</sheets>',b'<sheet name="PAINT IAM" sheetId="2" r:id="rId2"/></sheets>')
    mould['xl/_rels/workbook.xml.rels']=mould['xl/_rels/workbook.xml.rels'].replace(b'</Relationships>',b'<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
    mould['xl/worksheets/sheet2.xml']=paint
    with zipfile.ZipFile(paths['station1'],'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in mould.items():z.writestr(name,data)

class LiveStartRegressionTests(LiveStartFixture):
    def test_preview_exposes_only_public_writer_preflight_state(self):
        self.assertEqual(self.store.preview()['writer'],{'enabled':True,'access':'available','column':'M'})
    def test_observer_read_crossing_a_start_cannot_publish_old_work_or_restrict_sources(self):
        for profile in ('station1','paint'):
            with self.subTest(profile=profile):
                original=self.paths[profile].read_bytes()
                workbook(self.paths[profile],profile,self.rows[profile]+[row(5,'601900005')])
                stale=self.reader.read_observations(profile,self.queues[profile].sheet)
                self.paths[profile].write_bytes(original)
                old_read=self.reader.read_observations;recorded={}
                def crossed(source,sheet):
                    recorded['receipt']=self.store.apply(self.payload())
                    return stale
                with patch.object(self.reader,'read_observations',side_effect=crossed):
                    # Preview must read normally while the paused observer resumes.
                    def read_then_start(source,sheet):
                        with patch.object(self.reader,'read_observations',side_effect=old_read):
                            return crossed(source,sheet)
                    self.reader.read_observations.side_effect=read_then_start
                    before=self.history_counts();self.queues[profile].poll(self.reader)
                self.assertEqual(before,self.history_counts())
                expected=next(s['sha256'] for s in recorded['receipt']['sources'] if s['source']==profile)
                with connect(self.database) as db:
                    sha,review=db.execute('SELECT LatestSha,ReviewRequired FROM dbo.ScanSources WHERE SourceKey=?',self.queues[profile].source).fetchone()
                self.assertEqual(sha,expected);self.assertFalse(review)
                self.assertEqual(self.queues[profile].snapshot()['items'],[])

    def test_observer_failure_from_before_start_cannot_overwrite_the_accepted_source(self):
        original=self.reader.read_observations
        def failed(source,sheet):
            with patch.object(self.reader,'read_observations',side_effect=original):self.store.apply(self.payload())
            raise OSError('synthetic old read failure')
        with patch.object(self.reader,'read_observations',side_effect=failed),patch.object(self.queues['paint'],'failure',wraps=self.queues['paint'].failure) as failure:
            with self.assertRaises(OSError):self.queues['paint'].poll(self.reader)
        failure.assert_called_once()
        # This models the service's former outer catch: poll must own generation-fenced failures.
        with connect(self.database) as db:
            error=db.execute("SELECT LastError FROM dbo.ScanSources WHERE SourceKey='paint:PAINT IAM'").fetchone()[0]
        self.assertIsNone(error)
        with patch.object(self.reader,'read_observations',side_effect=OSError('synthetic current read failure')):
            with self.assertRaises(OSError):self.queues['paint'].poll(self.reader)
        with connect(self.database) as db:
            self.assertIsNotNone(db.execute("SELECT LastError FROM dbo.ScanSources WHERE SourceKey='paint:PAINT IAM'").fetchone()[0])

    def test_identical_two_sheet_file_is_rejected_by_apply_not_only_the_preview(self):
        combined_workbook(self.paths)
        self.config.write_text(json.dumps({'station1':str(self.paths['station1']),'paint':str(self.paths['station1'])}))
        preview=self.store.preview();self.assertTrue(any('different source files' in b for b in preview['blockers']))
        before=self.history_counts()
        with self.assertRaises(Conflict):self.store.apply(self.payload(preview['token']))
        self.assertEqual(before,self.history_counts())
        self.assertEqual(self.store.history()['items'],[])

    @unittest.skipUnless(os.name=='nt','Native file identities')
    def test_distinct_paths_to_one_physical_workbook_cannot_be_accepted(self):
        combined_workbook(self.paths);alias=self.root/'alias.xlsx';os.link(self.paths['station1'],alias)
        self.config.write_text(json.dumps({'station1':str(self.paths['station1']),'paint':str(alias)}))
        with self.assertRaises(Conflict):self.store.apply(self.payload())
        self.assertEqual(self.store.history()['items'],[])

    def test_two_starts_preserve_explicit_complete_source_metadata_transitions(self):
        first=self.store.apply(self.payload())
        with connect(self.database) as db:
            db.execute("UPDATE dbo.ScanSources SET LastError='Synthetic original source error',LastReadAt='2020-01-01',LastAttemptAt='2020-01-02',SourceSavedAt='2020-01-03',ReviewRequired=1")
        second=self.store.apply(self.payload())
        with connect(self.database) as db:
            self.assertIsNotNone(db.execute("SELECT COL_LENGTH('dbo.LiveTrackingStarts','SourceStates')").fetchone()[0])
            audits={str(a).lower():json.loads(b) for a,b in db.execute('SELECT StartId,SourceStates FROM dbo.LiveTrackingStarts')}
        for profile in ('station1','paint'):
            self.assertIsNone(audits[first['startId']][profile]['before']['ActiveStartId'])
            transition=audits[second['startId']][profile]
            self.assertEqual(transition['before']['LastError'],'Synthetic original source error')
            self.assertTrue(transition['before']['LastReadAt'].startswith('2020-01-01'))
            self.assertTrue(transition['before']['LastAttemptAt'].startswith('2020-01-02'))
            self.assertTrue(transition['before']['SourceSavedAt'].startswith('2020-01-03'))
            self.assertEqual(transition['before']['ActiveStartId'].lower(),first['startId'])
            self.assertEqual(transition['after']['ActiveStartId'].lower(),second['startId'])
            self.assertIsNone(transition['after']['LastError']);self.assertFalse(transition['after']['ReviewRequired'])

    def test_precommit_rollback_happens_while_both_workbooks_still_deny_writes(self):
        rollback_locks=[]
        class Proxy:
            def __init__(proxy,db):proxy.db=db
            def __getattr__(proxy,name):return getattr(proxy.db,name)
            def rollback(proxy):
                locked=[]
                for path in self.paths.values():
                    try:
                        with path.open('r+b'):locked.append(False)
                    except PermissionError:locked.append(True)
                rollback_locks.append(all(locked));return proxy.db.rollback()
        @contextmanager
        def checked(database):
            with connect(database) as db:
                proxy=Proxy(db)
                try:yield proxy
                except Exception:proxy.rollback();raise
        with patch('live_start.connect',checked),patch.object(self.store,'_baseline',side_effect=RuntimeError('synthetic archive failure')):
            with self.assertRaisesRegex(RuntimeError,'synthetic archive failure'):self.store.apply(self.payload())
        self.assertTrue(rollback_locks);self.assertTrue(rollback_locks[0])
        self.assertEqual(self.store.history()['items'],[])

if __name__=='__main__':unittest.main()
