import os,tempfile,unittest
from pathlib import Path
from excel_records import ExcelRecords
from record_validation import Conflict
from tests.live_start_fixtures import sources,workbook,row
try:
    from live_start_files import locked_sources
except ModuleNotFoundError as error:
    if error.name!='live_start_files':raise
    locked_sources=None

@unittest.skipUnless(os.name=='nt','Native Windows file sharing contract')
class LiveStartFileTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(locked_sources,'Guarded Windows source handles are not implemented')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.paths,self.config=sources(self.root);self.reader=ExcelRecords(self.config)
        for profile,path in self.paths.items():workbook(path,profile,[row(2)])
    def test_both_snapshot_handles_deny_writing_and_renaming_until_scope_ends(self):
        before={key:path.read_bytes() for key,path in self.paths.items()}
        with locked_sources(self.reader) as data:
            self.assertEqual(set(data),{'station1','paint'})
            self.assertEqual(data['station1']['records'][0]['workOrder'],'601200002')
            for path in self.paths.values():
                with self.assertRaises(PermissionError):path.open('r+b')
                with self.assertRaises(PermissionError):path.rename(path.with_suffix('.moved'))
        self.assertEqual(before,{key:path.read_bytes() for key,path in self.paths.items()})
        for path in self.paths.values():
            with path.open('r+b'):pass
    def test_existing_write_handle_refuses_start_instead_of_forcing_open(self):
        with self.paths['station1'].open('r+b'):
            with self.assertRaises(Conflict):
                with locked_sources(self.reader):pass
    def test_parser_failure_releases_both_handles(self):
        self.paths['paint'].write_bytes(b'not an XLSX')
        with self.assertRaises((ValueError,OSError)):
            with locked_sources(self.reader):pass
        for path in self.paths.values():
            with path.open('r+b'):pass
    def test_consumer_error_releases_handles_without_modifying_sources(self):
        before={key:path.read_bytes() for key,path in self.paths.items()}
        with self.assertRaisesRegex(RuntimeError,'synthetic SQL rollback'):
            with locked_sources(self.reader):raise RuntimeError('synthetic SQL rollback')
        self.assertEqual(before,{key:path.read_bytes() for key,path in self.paths.items()})
        for path in self.paths.values():
            with path.open('r+b'):pass

if __name__=='__main__':unittest.main()
