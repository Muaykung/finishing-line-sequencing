import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from maintenance import run_backup,restore_plan
class BackupTests(unittest.TestCase):
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup);self.receipt=Path(self.folder.name)/'backup-status.json'
 def test_failure_preserves_last_success_and_reports_failure(self):
  success={'database':'TrolleyTrackingPilot','backupFile':'first.bak','verified':True,'completedAt':'2026-10-15T00:00:00+00:00'}
  with patch('maintenance.perform_backup',return_value=success):run_backup(receipt=self.receipt)
  with patch('maintenance.perform_backup',side_effect=RuntimeError('engine unavailable')):
   with self.assertRaises(RuntimeError):run_backup(receipt=self.receipt)
  status=json.loads(self.receipt.read_text());self.assertEqual(status['lastSuccess'],success);self.assertEqual(status['lastAttempt']['status'],'failed');self.assertTrue(status['lastAttempt']['error'])
 def test_regular_backup_keeps_the_previous_restore_verification(self):
  recovered={'verified':True,'backupFile':'checked.bak','restoreCheck':{'integrity':'passed'}}
  with patch('maintenance.perform_backup',return_value=recovered):run_backup(receipt=self.receipt)
  with patch('maintenance.perform_backup',return_value={'verified':True,'backupFile':'new.bak'}):run_backup(receipt=self.receipt)
  status=json.loads(self.receipt.read_text());self.assertEqual(status['lastSuccess']['backupFile'],'new.bak');self.assertEqual(status['lastRestoreCheck']['backupFile'],'checked.bak')
 def test_restore_plan_uses_only_a_new_test_database_and_separate_files(self):
  plan=restore_plan('source.bak',[('Primary',r'C:\data\live.mdf','D'),('Log',r'C:\data\live.ldf','L')],r'C:\data',r'C:\logs')
  self.assertRegex(plan['database'],r'^TrolleyTrackingPilot_Test_[a-f0-9]{12}$');self.assertNotIn('REPLACE',plan['sql']);self.assertNotIn('live.mdf',plan['sql']);self.assertNotIn('live.ldf',plan['sql']);self.assertIn('MOVE',plan['sql'])
 def test_incomplete_backup_never_becomes_last_success(self):
  with patch('maintenance.perform_backup',return_value={'verified':False}):
   with self.assertRaises(RuntimeError):run_backup(receipt=self.receipt)
  status=json.loads(self.receipt.read_text());self.assertNotIn('lastSuccess',status);self.assertEqual(status['lastAttempt']['status'],'failed')
if __name__=='__main__':unittest.main()
