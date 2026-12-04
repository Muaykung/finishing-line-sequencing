import json,subprocess,unittest,tempfile,os,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class TvLauncherTests(unittest.TestCase):
 def install_fixture(self,existing='main',arguments=''):
  with tempfile.TemporaryDirectory() as folder:
   base=Path(folder);shutil.copy2(ROOT/'install-automation.ps1',base/'install-automation.ps1')
   for name in ['start-main.ps1','start-tv-host.ps1','backup-database.ps1','check-runtime.ps1']:(base/name).write_text('# never executed')
   fixture=base/'exercise.ps1'
   fixture.write_text(r'''
$ErrorActionPreference='Stop'
$global:records=@{};$global:removed=@();$global:existing=EXISTING
$root=$PSScriptRoot;$ps=Join-Path $PSHOME 'powershell.exe'
function Get-ScheduledTask { param($TaskName,$ErrorAction)
 $script=if($TaskName -like '*Runtime'){'check-runtime.ps1'}elseif($TaskName -like '*Backup'){'backup-database.ps1'}elseif($global:existing -eq 'tv'){'start-tv-host.ps1'}else{'start-main.ps1'}
 $arg='-NoProfile -NonInteractive -WindowStyle Hidden -File "'+(Join-Path $root $script)+'"'+$(if($TaskName -like '*Start'){' -NoBrowser'}else{''})
 if($TaskName -like '*Runtime'){$arg+=' -Recover';if($global:existing -eq 'tv'){$arg+=' -TvHost'}}
 if($global:existing -eq 'foreign-runtime' -and $TaskName -like '*Runtime'){$arg='-File "C:\OtherProject\job.ps1"'}
 if(($global:existing -eq 'foreign-start' -and $TaskName -like '*Start') -or ($global:existing -eq 'foreign-backup' -and $TaskName -like '*Backup')){$arg='-File "C:\OtherProject\job.ps1"'}
 if($global:existing -eq 'extra-start' -and $TaskName -like '*Start'){$arg+=' -UnexpectedFlag'}
 $exe=if($global:existing -eq 'wrong-executable' -and $TaskName -like '*Start'){'C:\OtherProject\powershell.exe'}else{$ps}
 $actions=@([pscustomobject]@{Execute=$exe;Arguments=$arg})
 if($global:existing -eq 'multiple-actions' -and $TaskName -like '*Start'){$actions+=,[pscustomobject]@{Execute=$ps;Arguments=$arg}}
 [pscustomobject]@{Actions=$actions}
}
function New-ScheduledTaskAction { param($Execute,$Argument,$WorkingDirectory);[pscustomobject]@{Execute=$Execute;Arguments=$Argument;WorkingDirectory=$WorkingDirectory} }
function New-ScheduledTaskTrigger { param([switch]$AtLogOn,$User,[switch]$Daily,[switch]$Once,$At,$RepetitionInterval);[pscustomobject]@{Delay=$null;AtLogOn=[bool]$AtLogOn;User=$User;Daily=[bool]$Daily;At=$At;RepeatSeconds=$(if($RepetitionInterval){$RepetitionInterval.TotalSeconds}else{0})} }
function New-ScheduledTaskSettingsSet { [pscustomobject]@{TestOnly=$true} }
function New-ScheduledTaskPrincipal { param($UserId,$LogonType,$RunLevel);[pscustomobject]@{UserId=$UserId;LogonType=$LogonType;RunLevel=$RunLevel} }
function New-ScheduledTask { param($Action,$Trigger,$Settings,$Principal,$Description);[pscustomobject]@{Actions=$Action;Triggers=$Trigger;Principal=$Principal} }
function Register-ScheduledTask { param($TaskName,$InputObject,[switch]$Force);$global:records[$TaskName]=$InputObject;[pscustomobject]@{TaskName=$TaskName;State='Ready'} }
function Unregister-ScheduledTask { param($TaskName,[switch]$Confirm);$global:removed+=,$TaskName }
$failure=$null
try{& (Join-Path $root 'install-automation.ps1') ARGS | Out-Null}catch{$failure=$_.Exception.Message}
$status=$null;$statusPath=Join-Path $root 'output\operations\automation-status.json'
if(Test-Path -LiteralPath $statusPath){$status=Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json}
@{failure=$failure;registered=$global:records;removed=@($global:removed);status=$status} | ConvertTo-Json -Depth 8 -Compress
'''.replace('EXISTING',"'"+existing+"'").replace('ARGS',arguments),encoding='utf-8')
   result=subprocess.run(['powershell.exe','-NoProfile','-File',str(fixture)],text=True,capture_output=True,timeout=15)
   self.assertEqual(result.returncode,0,result.stdout+result.stderr)
   return json.loads(result.stdout.strip().lstrip('\ufeff'))

 def test_tv_startup_upgrade_selects_tv_host_and_keeps_backup_definition(self):
  result=self.install_fixture(arguments='-TvHost')
  self.assertIsNone(result['failure'],result['failure']);tasks=result['registered']
  self.assertEqual(set(tasks),{'TrolleyTrackingPilot-Start','TrolleyTrackingPilot-Backup','TrolleyTrackingPilot-Runtime'})
  start=tasks['TrolleyTrackingPilot-Start'];backup=tasks['TrolleyTrackingPilot-Backup']
  self.assertIn('start-tv-host.ps1" -NoBrowser',start['Actions']['Arguments'])
  self.assertIn('backup-database.ps1"',backup['Actions']['Arguments']);self.assertEqual(len(backup['Triggers']),2)
  self.assertEqual(start['Principal']['LogonType'],'Interactive');self.assertEqual(start['Principal']['RunLevel'],'Limited')
  self.assertTrue(result['status']['tvHostEnabled'])
  runtime=tasks['TrolleyTrackingPilot-Runtime'];self.assertIn('check-runtime.ps1" -Recover -TvHost',runtime['Actions']['Arguments'])
  self.assertEqual(runtime['Principal']['LogonType'],'Interactive');self.assertEqual(runtime['Principal']['RunLevel'],'Limited')
  self.assertTrue(any(t['RepeatSeconds']==60 for t in runtime['Triggers']))

 def test_tv_startup_choice_survives_reinstall_and_owned_tasks_can_be_removed(self):
  main=self.install_fixture()
  self.assertIsNone(main['failure'],main['failure'])
  self.assertIn('start-main.ps1" -NoBrowser',main['registered']['TrolleyTrackingPilot-Start']['Actions']['Arguments'])
  installed=self.install_fixture(existing='tv')
  self.assertIsNone(installed['failure'],installed['failure'])
  self.assertIn('start-tv-host.ps1" -NoBrowser',installed['registered']['TrolleyTrackingPilot-Start']['Actions']['Arguments'])
  removed=self.install_fixture(existing='tv',arguments='-Remove')
  self.assertIsNone(removed['failure'],removed['failure']);self.assertEqual(removed['registered'],{})
  self.assertEqual(set(removed['removed']),{'TrolleyTrackingPilot-Start','TrolleyTrackingPilot-Backup','TrolleyTrackingPilot-Runtime'})

 def test_foreign_startup_or_backup_action_blocks_all_changes(self):
  for existing in ['foreign-start','foreign-backup','foreign-runtime','extra-start','wrong-executable','multiple-actions']:
   with self.subTest(existing=existing):
    result=self.install_fixture(existing=existing,arguments='-TvHost')
    self.assertIsNotNone(result['failure'],'An unrelated task must block installation');self.assertIn('another action',result['failure']);self.assertEqual(result['registered'],{});self.assertEqual(result['removed'],[])

 def test_cmd_launches_its_bundled_script_under_process_restriction_without_changing_parent_policy(self):
  launcher=ROOT/'mini-pc/Open-Trolley-TV.cmd'
  env=os.environ.copy();env['PSExecutionPolicyPreference']='Restricted'
  command='cmd.exe /d /s /c ""'+str(launcher)+'" -ServerUrl http://192.168.1.10:4185/ -ValidateOnly"'
  result=subprocess.run(command,env=env,input='\n',text=True,capture_output=True,timeout=15)
  self.assertEqual(result.returncode,0,result.stdout+result.stderr)
  self.assertTrue(result.stdout.strip().lstrip('\ufeff').startswith('{'),result.stdout+result.stderr)
  self.assertEqual(json.loads(result.stdout.strip().lstrip('\ufeff')),{'serverUrl':'http://192.168.1.10:4185/','readOnly':True})
  # A later fresh shell must still inherit Restricted, rather than a saved relaxation.
  policy=subprocess.run(['powershell.exe','-NoProfile','-Command','Get-ExecutionPolicy -Scope Process'],env=env,text=True,capture_output=True,timeout=10)
  self.assertEqual(policy.returncode,0,policy.stderr);self.assertEqual(policy.stdout.strip(),'Restricted')

 def test_edge_can_launch_without_x86_program_files_and_guides_reopen(self):
  with tempfile.TemporaryDirectory() as folder:
   base=Path(folder);edge=base/'Microsoft/Edge/Application/msedge.exe';edge.parent.mkdir(parents=True);edge.write_text('test placeholder; never executed')
   script=base/'exercise.ps1'
   launcher=str(ROOT/'mini-pc/Open-Trolley-TV.ps1').replace("'","''")
   for existing in [False,True]:
    script.write_text("Remove-Item -LiteralPath 'Env:ProgramFiles(x86)' -ErrorAction SilentlyContinue\n"
     +"$env:ProgramFiles='"+folder.replace("'","''")+"'\n"
     +"$env:LOCALAPPDATA='"+str(base/'local').replace("'","''")+"'\n"
     +"function Invoke-RestMethod { @{service='trolley-tv';readOnly=$true;backendAvailable=$true} }\n"
     +("function Get-CimInstance { [pscustomobject]@{CommandLine=(Join-Path $env:LOCALAPPDATA 'TrolleyStudioTV\\EdgeProfile')} }\n" if existing else "function Get-CimInstance { @() }\n")
     +"function Start-Process { param($FilePath,$ArgumentList); Write-Output ('OPENED '+$FilePath+' '+($ArgumentList -join ' ')) }\n"
     +f"& '{launcher}' -ServerUrl http://192.168.1.10:4185/\nexit $LASTEXITCODE\n",encoding='utf-8')
    result=subprocess.run(['powershell.exe','-NoProfile','-File',str(script)],text=True,capture_output=True,timeout=10)
    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    if existing:
     self.assertNotIn('OPENED ',result.stdout);self.assertIn('close',result.stdout.lower());self.assertIn('again',result.stdout.lower())
    else:self.assertIn('OPENED ',result.stdout);self.assertIn('--kiosk http://192.168.1.10:4185/?lang=th',result.stdout)

 def validate(self,url):
  script=ROOT/'mini-pc/Open-Trolley-TV.ps1'
  self.assertTrue(script.is_file(),'Mini-PC launcher is missing')
  return subprocess.run(['powershell.exe','-NoProfile','-File',str(script),'-ServerUrl',url,'-ValidateOnly'],text=True,capture_output=True,timeout=10)
 def test_accepts_private_host_and_port_without_launching_or_modifying_settings(self):
  result=self.validate('http://192.168.1.10:4185')
  self.assertEqual(result.returncode,0,result.stderr)
  self.assertEqual(json.loads(result.stdout)['serverUrl'],'http://192.168.1.10:4185/')
 def test_rejects_external_urls_credentials_queries_and_command_text(self):
  for url in ['https://example.com','http://8.8.8.8:4185/','http://user:password@192.168.1.10:4185/','http://192.168.1.10:4185/?run=x','http://192.168.1.10:4185/api/parking','http://192.168.1.10:4185/;calc']:
   with self.subTest(url=url):self.assertNotEqual(self.validate(url).returncode,0)
