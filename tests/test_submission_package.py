import tempfile
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from prepare_submission import collect_sources


class SubmissionPackageTests(unittest.TestCase):
    def test_runtime_observation_and_recovery_files_are_in_advisor_package(self):
        root=Path(__file__).resolve().parents[1]
        names={p.relative_to(root).as_posix() for p in collect_sources(root)}
        self.assertTrue({'runtime_monitor.py','check-runtime.ps1','check-runtime.cmd','docs/OVERNIGHT-AND-RECOVERY.md','tests/test_runtime_monitor.py'}<=names)

    def test_collection_runtime_routing_patch_and_regressions_are_in_advisor_package(self):
        root=Path(__file__).resolve().parents[1]
        names={p.relative_to(root).as_posix() for p in collect_sources(root)}
        self.assertTrue({'collection_queues.py','integrations/finishing-live-excel.patch','docs/COLLECTION-QUEUES.md','tests/test_collection_queues.py','demo-3d/tests/collection-view.test.js','demo-3d/tests/collection.spec.js'}<=names)

    def test_automatic_release_runtime_and_regressions_are_in_advisor_package(self):
        names={'automatic_release.py','automation_guard.py','tests/test_automatic_release.py','tests/test_release_review_regressions.py','docs/AUTOMATIC-PARKING.md'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            self.assertEqual({p.relative_to(root).as_posix() for p in collect_sources(root)},names)

    def test_automatic_allocation_runtime_and_regressions_are_in_advisor_package(self):
        names={'automatic_allocation.py','tests/test_automatic_allocation.py'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            self.assertEqual({p.relative_to(root).as_posix() for p in collect_sources(root)},names)

    def test_backup_health_runtime_and_regressions_are_in_advisor_package(self):
        names={'record_service.py','operations_status.py','backup_probe.py','tests/test_backup_probe.py'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            self.assertEqual({p.relative_to(root).as_posix() for p in collect_sources(root)},names)

    def test_supervised_start_runtime_and_manual_are_packaged_without_private_settings(self):
        names={'live_start.py','live_start_files.py','live_start_schema.py','configure-live-start.ps1','configure-live-start.cmd','demo-3d/src/live-start-ui.js','demo-3d/src/live-start-model.js','docs/SUPERVISED-LIVE-START.md','tests/live_start_fixtures.py','tests/test_live_start.py','tests/test_live_boundary.py','tests/test_live_start_http.py','tests/test_live_start_files.py','tests/test_live_start_config.py','demo-3d/tests/live-start.spec.js','demo-3d/tests/live-start.test.js'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in names|{'output/supervisor-start.json','output/live-start/audit.json'}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('synthetic fixture')
            self.assertEqual({p.relative_to(root).as_posix() for p in collect_sources(root)},names)
    def test_allowlist_excludes_live_data_credentials_dependencies_and_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            names=['README.md','record_service.py','demo-3d/src/parking.js','docs/ADVISOR-BRIEF.md',
                   'camera_service.py','demo-3d/src/dashboard.js','Lesson_02.py','demo-3d/legacy-camera.html','demo-3d/simulation.html','output/markers/station-a/T-001-marker-00.png','.env','output/station-a-crossings.csv',
                   'output/operations/backup-status.json','backups/live.bak','demo-3d/node_modules/private.js',
                   '.venv/secret.py','demo-3d/src/__pycache__/secret.py','database/live.sqlite3','database/private-dump.sql','demo-3d/src/private.env','demo-3d/src/private.pem']
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture',encoding='utf-8')
            result={path.relative_to(root).as_posix() for path in collect_sources(root)}
            self.assertEqual(result,{'README.md','record_service.py','demo-3d/src/parking.js','docs/ADVISOR-BRIEF.md'})


    def test_required_file_check_accepts_the_complete_project(self):
        from prepare_submission import verify_required_sources
        self.assertIsNone(verify_required_sources(Path(__file__).resolve().parents[1]))

    def test_required_file_check_refuses_missing_or_empty_native_writer(self):
        from prepare_submission import required_sources,verify_required_sources
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for path in required_sources(root):
                path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            verify_required_sources(root)
            writer=root/'write_excel_position.ps1';writer.unlink()
            with self.assertRaisesRegex(ValueError,'write_excel_position.ps1'):verify_required_sources(root)
            writer.write_bytes(b'')
            with self.assertRaisesRegex(ValueError,'write_excel_position.ps1'):verify_required_sources(root)

    @unittest.skipUnless(shutil.which('git'),'Git is needed to check upload exclusions')
    def test_gitignore_excludes_all_output_and_keeps_public_docs(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=Path(__file__).resolve().parents[1]
            (root/'.gitignore').write_bytes((source/'.gitignore').read_bytes())
            names=['.env','output/station-a-crossings.csv','output/operations/backup-status.json',
                   'backups/live.bak','demo-3d/node_modules/private.js',
                   'output/markers/station-a/T-001-marker-00.png','docs/ADVISOR-BRIEF.pdf','README.md']
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture',encoding='utf-8')
            env=os.environ.copy()
            for key in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE'):env.pop(key,None)
            subprocess.run(['git','init','--quiet',str(root)],check=True,capture_output=True,env=env)
            result=subprocess.run(['git','-C',str(root),'-c','core.excludesFile='+os.devnull,'check-ignore','--']+names,text=True,capture_output=True,env=env)
            self.assertEqual(set(result.stdout.splitlines()),set(names[:6]))


if __name__=='__main__':unittest.main()
