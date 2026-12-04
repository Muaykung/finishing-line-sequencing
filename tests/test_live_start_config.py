import json,subprocess,tempfile,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class LiveStartConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)/'Project with spaces';self.root.mkdir()
        (self.root/'record_service.py').write_text('# synthetic project marker')
        (self.root/'output').mkdir();self.private=self.root/'output/excel-sources.json';self.private.write_text('{"station1":"untouched"}')
    def run_config(self,*args,root=None):
        return subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(ROOT/'configure-live-start.ps1'),'-ProjectRoot',str(root or self.root),*args],capture_output=True,text=True,timeout=15)
    def test_enable_and_disable_only_change_the_private_feature_setting(self):
        before=self.private.read_bytes();result=self.run_config();self.assertEqual(result.returncode,0,result.stderr)
        target=self.root/'output/supervisor-start.json';self.assertEqual(json.loads(target.read_text(encoding='utf-8-sig')),{'enabled':True})
        result=self.run_config('-Disable');self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(target.read_text(encoding='utf-8-sig')),{'enabled':False})
        self.assertEqual(before,self.private.read_bytes());self.assertEqual({p.name for p in (self.root/'output').iterdir()},{'excel-sources.json','supervisor-start.json'})
    def test_invalid_project_is_refused_without_creating_a_setting(self):
        target=self.root/'not a project';target.mkdir();result=self.run_config(root=target)
        self.assertNotEqual(result.returncode,0);self.assertFalse((target/'output').exists())

if __name__=='__main__':unittest.main()
