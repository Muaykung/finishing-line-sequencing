import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deployment import load_deployment
from connection_setup import configure,check_connections
from tests.test_excel_records import fixture

class ConnectionSetupTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.root=Path(self.temp.name);self.mould=self.root/'mould.xlsx';fixture(self.mould)
  self.paint=self.root/'paint.xlsx'
  from zipfile import ZipFile
  with ZipFile(self.mould) as z:parts={n:z.read(n) for n in z.namelist()}
  parts['xl/workbook.xml']=parts['xl/workbook.xml'].replace(b'Scan Mould',b'PAINT IAM')
  with ZipFile(self.paint,'w') as z:
   for n,data in parts.items():z.writestr(n,data)
  self.options=dict(root=self.root,station1=str(self.mould),paint=str(self.paint),server=r'.\SQLEXPRESS',database='TrolleyTrackingPilot',enable_writeback=False,whole_load_confirmed=False)
  self.no_api=patch('connection_setup.api_running',return_value=False);self.no_api.start();self.addCleanup(self.no_api.stop)
  self.sql=patch('connection_setup.check_sql',return_value={'status':'pass','databaseExists':False,'schemaReady':False,'canCreateDatabase':True,'message':'SQL connected'});self.sql.start();self.addCleanup(self.sql.stop)
 def test_default_deployment_and_environment_precedence(self):
  self.assertEqual(load_deployment(self.root,environ={}),{'server':r'.\SQLEXPRESS','database':'TrolleyTrackingPilot'})
  out=self.root/'output';out.mkdir();(out/'deployment.json').write_text(json.dumps({'server':'LOCALHOST','database':'DedicatedPilot'}))
  self.assertEqual(load_deployment(self.root,environ={'TROLLEY_SQL_SERVER':'OVERRIDE'})['server'],'OVERRIDE')
  self.assertEqual(load_deployment(self.root,environ={})['database'],'DedicatedPilot')
 def test_invalid_deployment_fails_instead_of_silently_using_another_database(self):
  out=self.root/'output';out.mkdir();(out/'deployment.json').write_text('{broken')
  with self.assertRaises(ValueError):load_deployment(self.root,environ={})
 def test_invalid_or_system_database_is_rejected(self):
  for database in ['master','MSDB','tempdb','model','bad;DROP DATABASE x']:
   with self.subTest(database=database),self.assertRaises(ValueError):configure(**(self.options|{'database':database}))
  self.assertFalse((self.root/'output').exists())
 def test_saves_private_settings_without_modifying_workbooks(self):
  before=[p.read_bytes() for p in [self.mould,self.paint]]
  configure(**self.options)
  self.assertEqual([p.read_bytes() for p in [self.mould,self.paint]],before)
  out=self.root/'output';sources=json.loads((out/'excel-sources.json').read_text())
  self.assertEqual(sources,{'station1':str(self.mould),'paint':str(self.paint)})
  self.assertFalse(json.loads((out/'excel-writeback.json').read_text())['enabled'])
  self.assertEqual(load_deployment(self.root,environ={})['database'],'TrolleyTrackingPilot')
 def test_same_workbook_wrong_sheet_and_missing_path_do_not_save(self):
  for changes in [{'paint':str(self.mould)},{'station1':str(self.paint)},{'station1':str(self.root/'missing.xlsx')}]:
   with self.subTest(changes=changes),self.assertRaises(ValueError):configure(**(self.options|changes))
  self.assertFalse((self.root/'output'/'excel-sources.json').exists())
 def test_running_api_blocks_reconfiguration(self):
  with patch('connection_setup.api_running',return_value=True):
   with self.assertRaisesRegex(ValueError,'running'):configure(**self.options)
  self.assertFalse((self.root/'output').exists())
 def test_writing_requires_whole_load_acknowledgment(self):
  with self.assertRaisesRegex(ValueError,'whole cart'):configure(**(self.options|{'enable_writeback':True}))
  configure(**(self.options|{'enable_writeback':True,'whole_load_confirmed':True}))
  self.assertTrue(json.loads((self.root/'output/excel-writeback.json').read_text())['enabled'])
 def test_sql_failure_does_not_replace_existing_configuration(self):
  configure(**self.options);before={p.name:p.read_bytes() for p in (self.root/'output').glob('*.json')}
  with patch('connection_setup.check_sql',return_value={'status':'fail','message':'SQL unavailable'}):
   with self.assertRaisesRegex(ValueError,'SQL'):configure(**self.options)
  self.assertEqual({p.name:p.read_bytes() for p in (self.root/'output').glob('*.json')},before)
 def test_optional_reference_paths_survive_reconfiguration(self):
  configure(**self.options);p=self.root/'output/excel-sources.json';value=json.loads(p.read_text());value['grind']=str(self.root/'reference.xlsx');p.write_text(json.dumps(value))
  configure(**self.options)
  self.assertEqual(json.loads(p.read_text())['grind'],value['grind'])
 def test_failed_config_commit_restores_previous_files(self):
  configure(**self.options);out=self.root/'output';before={p.name:p.read_bytes() for p in out.glob('*.json')}
  from pathlib import Path as P
  original=P.replace;calls=[]
  def fail_once(path,target):
   calls.append(str(target))
   if len(calls)==2:raise OSError('simulated config storage error')
   return original(path,target)
  with patch.object(P,'replace',fail_once):
   with self.assertRaises(OSError):configure(**(self.options|{'database':'OtherDedicatedPilot'}))
  self.assertEqual({p.name:p.read_bytes() for p in out.glob('*.json')},before)
 def test_read_only_check_does_not_create_config_or_claim_floor_readiness(self):
  with patch('connection_setup.installed_excel',return_value=False):result=check_connections(self.root)
  self.assertFalse((self.root/'output').exists())
  self.assertFalse(result['readyForFactoryUse']);self.assertFalse(result['connectionsReady'])


class InstallerProcessTests(unittest.TestCase):
 def invoke(self,exit_code,missing=False):
  import os,subprocess,sys
  env=os.environ.copy();env['TROLLEY_TEST_SETUP']=str(Path(__file__).resolve().parents[1]/'setup-advisor.ps1');env['TROLLEY_TEST_PYTHON']=sys.executable+('.missing.exe' if missing else '')
  command="""$ErrorActionPreference='Stop';$global:LASTEXITCODE=0;$tokens=$null;$errors=$null;$tree=[System.Management.Automation.Language.Parser]::ParseFile($env:TROLLEY_TEST_SETUP,[ref]$tokens,[ref]$errors);$fn=$tree.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Invoke-TrolleyInstall'},$true);if(-not $fn){throw 'Installer exit-code handler is missing'};Invoke-Expression $fn.Extent.Text;try {Invoke-TrolleyInstall -Executable $env:TROLLEY_TEST_PYTHON -Arguments @('-c','import sys;sys.stderr.write(sys.argv[1]);print(sys.argv[2]);sys.exit(int(sys.argv[3]))','harmless-warning','installed','EXIT_CODE') -FailureMessage 'Install failed by exit code';Write-Output 'INSTALLER_SUCCESS'}catch {Write-Output $_.Exception.Message;exit 9}""".replace('EXIT_CODE',str(exit_code))
  return subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],capture_output=True,text=True,env=env,timeout=20)
 def test_successful_installer_stderr_is_not_a_failure(self):
  result=self.invoke(0);self.assertEqual(result.returncode,0,result.stdout+result.stderr);self.assertIn('INSTALLER_SUCCESS',result.stdout)
 def test_real_installer_failure_is_not_ignored(self):
  result=self.invoke(7);self.assertEqual(result.returncode,9,result.stdout+result.stderr);self.assertIn('Install failed by exit code',result.stdout);self.assertNotIn('INSTALLER_SUCCESS',result.stdout)

 def test_failed_process_start_cannot_reuse_an_old_success_exit_code(self):
  result=self.invoke(0,missing=True);self.assertEqual(result.returncode,9,result.stdout+result.stderr);self.assertNotIn('INSTALLER_SUCCESS',result.stdout)

if __name__=='__main__':unittest.main()
