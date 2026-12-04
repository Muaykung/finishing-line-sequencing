import json,os,shutil,subprocess,tempfile,unittest
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import patch
from excel_writeback import ExcelWriteback
from excel_records import ExcelRecords
from tests.test_excel_records import fixture

class NativeAdapterTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'test.xlsx';fixture(self.path)
  self.job={'path':str(self.path),'record':{'sourceCells':{}},'row':2,'position':'A1'};self.writer=ExcelWriteback()
 def test_saved_readback_failure_becomes_retryable_runtime_error(self):
  result=subprocess.CompletedProcess([],0,json.dumps({'status':'saved','cell':'M2','position':'A1'}),'')
  with patch('excel_writeback.subprocess.run',return_value=result),patch.object(self.writer,'verify_saved',side_effect=KeyError('sheet replaced')):
   with self.assertRaisesRegex(RuntimeError,'verification unavailable'):self.writer.native_write(self.job)
 def test_timeout_invokes_only_owned_process_cleanup(self):
  with patch('excel_writeback.subprocess.run',side_effect=[subprocess.TimeoutExpired('writer',90),subprocess.CompletedProcess([],0,'','')]) as calls:
   with self.assertRaisesRegex(RuntimeError,'timed out'):self.writer.native_write(self.job)
   self.assertEqual(calls.call_count,2)
   cleanup=calls.call_args_list[1].args[0]
   self.assertTrue(any(str(a).endswith('stop_excel_writer.ps1') for a in cleanup));self.assertIn('-Receipt',cleanup)
 def test_normal_completion_reaps_owned_excel_before_saved_readback(self):
  events=[]
  def execute(args,**kwargs):
   if any(str(a).endswith('stop_excel_writer.ps1') for a in args):
    events.append('cleanup');return subprocess.CompletedProcess([],0,'','')
   job=json.loads(kwargs['input'])
   Path(job['processReceipt']).write_text('{"id":1234,"startTicks":"5678"}')
   events.append('native');return subprocess.CompletedProcess([],0,'{"status":"saved","cell":"M2","position":"A1"}','')
  with patch('excel_writeback.subprocess.run',side_effect=execute),patch.object(self.writer,'verify_saved',side_effect=lambda job:events.append('readback')):
   self.assertEqual(self.writer.native_write(self.job),{'status':'saved','cell':'M2','position':'A1'})
  self.assertEqual(events,['native','cleanup','readback'])
 def test_normal_completion_does_not_claim_saved_when_owned_cleanup_fails(self):
  replies=[subprocess.CompletedProcess([],0,'{"status":"saved","cell":"M2","position":"A1"}',''),subprocess.CompletedProcess([],1,'','owned process did not exit')]
  with patch('excel_writeback.subprocess.run',side_effect=replies),patch.object(self.writer,'verify_saved') as verify:
   with self.assertRaisesRegex(RuntimeError,'cleanup'):self.writer.native_write(self.job)
   verify.assert_not_called()
 @unittest.skipUnless(shutil.which('powershell.exe'),'Windows cleanup helper')
 def test_cleanup_pins_identity_and_terminates_the_same_process_object(self):
  root=Path(__file__).resolve().parents[1]
  wrapper=Path(self.temp.name)/'cleanup-fixture.ps1'
  wrapper.write_text('''param($Helper,$Receipt,$Report,$Case)
$ErrorActionPreference='Stop'
$global:cleanupEvents=[System.Collections.Generic.List[string]]::new()
$global:cleanupCase=$Case
$stamp=[datetime]::SpecifyKind([datetime]'2026-01-01T00:00:00',[DateTimeKind]::Utc)
$global:cleanupFake=[pscustomobject]@{Id=1234;ProcessName='EXCEL';StartTime=$stamp}
$global:cleanupFake|Add-Member ScriptProperty Handle {$global:cleanupEvents.Add('pin');return [IntPtr]42}
$global:cleanupFake|Add-Member ScriptMethod Kill {if(-not $global:cleanupEvents.Contains('pin')){throw 'handle not pinned'};$global:cleanupEvents.Add('kill')}
$global:cleanupFake|Add-Member ScriptMethod WaitForExit {param($Timeout);$global:cleanupEvents.Add('wait');return $true}
$global:cleanupFake|Add-Member ScriptMethod Dispose {$global:cleanupEvents.Add('dispose')}
function Get-Process {param($Id,$ErrorAction);return $global:cleanupFake}
function Stop-Process {param($Id,$ErrorAction);throw 'unsafe second PID lookup'}
$ticks=$stamp.Ticks;if($Case -eq 'mismatch'){$ticks+=1}
@{id=1234;startTicks=$ticks.ToString()}|ConvertTo-Json|Set-Content -LiteralPath $Receipt
$code=[IO.File]::ReadAllText($Helper)
$factory='[Diagnostics.Process]::GetProcessById([int]$parkingReceipt.id)'
if(-not $code.Contains($factory)){throw 'process factory missing'}
$code=$code.Replace($factory,'$global:cleanupFake')
try{& ([scriptblock]::Create($code)) -Receipt $Receipt}finally{ConvertTo-Json -InputObject @($global:cleanupEvents)|Set-Content -LiteralPath $Report}
''',encoding='utf-8-sig')
  for case,expected in [('match',['pin','kill','wait','dispose']),('mismatch',['pin','dispose'])]:
   with self.subTest(case=case):
    report=Path(self.temp.name)/(case+'.json');receipt=Path(self.temp.name)/(case+'-receipt.json')
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(wrapper),'-Helper',str(root/'stop_excel_writer.ps1'),'-Receipt',str(receipt),'-Report',str(report),'-Case',case],capture_output=True,encoding='utf-8',timeout=15)
    self.assertEqual(result.returncode,0,result.stderr)
    self.assertEqual(json.loads(report.read_text(encoding='utf-8-sig')),expected)
 @unittest.skipUnless(os.name=='nt' and shutil.which('powershell.exe'),'Windows native process cleanup')
 def test_real_cleanup_kills_only_the_recorded_process_with_matching_creation_time(self):
  root=Path(__file__).resolve().parents[1];executable=Path(self.temp.name)/'EXCEL.exe'
  # An owned loopback ping fixture exercises real Windows handles, not Office.
  shutil.copyfile(Path(os.environ['SystemRoot'])/'System32'/'PING.EXE',executable)
  child=subprocess.Popen([str(executable),'-t','127.0.0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
  self.addCleanup(lambda:child.poll() is None and child.kill())
  probe=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',f"$p=[Diagnostics.Process]::GetProcessById({child.pid});@{{id=$p.Id;startTicks=$p.StartTime.ToUniversalTime().Ticks.ToString()}}|ConvertTo-Json -Compress"],capture_output=True,encoding='utf-8',timeout=10)
  self.assertEqual(probe.returncode,0,probe.stderr);identity=json.loads(probe.stdout)
  receipt=Path(self.temp.name)/'actual-process.json'
  for match in (False,True):
   value={**identity,'startTicks':identity['startTicks'] if match else str(int(identity['startTicks'])+1)}
   receipt.write_text(json.dumps(value))
   result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(root/'stop_excel_writer.ps1'),'-Receipt',str(receipt)],capture_output=True,encoding='utf-8',timeout=15)
   self.assertEqual(result.returncode,0,result.stderr)
   if not match:self.assertIsNone(child.poll(),'Mismatched creation time must preserve the process')
   else:self.assertIsNotNone(child.poll(),'Matching owned process must be exited before helper returns')
 def test_legacy_record_without_full_row_identity_is_not_written(self):
  with patch('excel_writeback.subprocess.run') as native:
   result=self.writer.native_write({**self.job,'record':{}})
   self.assertEqual(result,{'status':'review','reason':'row-identity-missing'});native.assert_not_called()
 def rewrite_part(self,name,transform):
  with ZipFile(self.path) as z:parts={n:z.read(n) for n in z.namelist()}
  parts[name]=transform(parts[name])
  with ZipFile(self.path,'w') as z:
   for n,value in parts.items():z.writestr(n,value)
 def test_volatile_defined_name_is_refused_without_opening_excel(self):
  self.rewrite_part('xl/workbook.xml',lambda s:s.replace(b'</workbook>',b'<definedNames><definedName name="SnapshotTime">NOW()</definedName></definedNames></workbook>'))
  with patch('excel_writeback.subprocess.run') as native:
   self.assertEqual(self.writer.native_write(self.job),{'status':'review','reason':'volatile-formulas'});native.assert_not_called()
 def test_randarray_formula_is_refused_without_opening_excel(self):
  self.rewrite_part('xl/worksheets/sheet1.xml',lambda s:s.replace(b'</sheetData>',b'<row r="9"><c r="G9"><f>_xlfn.RANDARRAY(1,1)</f><v>1</v></c></row></sheetData>'))
  with patch('excel_writeback.subprocess.run') as native:
   self.assertEqual(self.writer.native_write(self.job),{'status':'review','reason':'volatile-formulas'});native.assert_not_called()
 def test_reader_captures_shared_formula_base_for_later_scan_rows(self):
  self.rewrite_part('xl/worksheets/sheet1.xml',lambda s:s.replace(b'</row>',b'<c r="K2"><f t="shared" si="0" ref="K2:K3">D2</f><v>60</v></c></row>',1).replace(b'<row r="3">',b'<row r="3"><c r="K3"><f t="shared" si="0"/><v>12</v></c>'))
  config=self.path.parent/'sources.json';config.write_text(json.dumps({'station1':str(self.path)}))
  rows={r['row']:r for r in ExcelRecords(config).read_observations()['records']}
  self.assertEqual(rows[3]['sourceCells']['K']['shared'],{'base':'K2','formula':'D2'})
  self.assertIsNone(rows[3]['sourceCells']['K']['formula'])

 def test_non_object_json_response_is_retryable_and_next_call_can_succeed(self):
  for response in ['null','[]','true','42','"text"']:
   with self.subTest(response=response):
    replies=[subprocess.CompletedProcess([],0,response,''),subprocess.CompletedProcess([],0,'',''),subprocess.CompletedProcess([],0,'{"status":"pending","reason":"locked"}',''),subprocess.CompletedProcess([],0,'','')]
    with patch('excel_writeback.subprocess.run',side_effect=replies):
     with self.assertRaisesRegex(RuntimeError,'response unavailable'):self.writer.native_write(self.job)
     self.assertEqual(self.writer.native_write(self.job),{'status':'pending','reason':'locked'})
