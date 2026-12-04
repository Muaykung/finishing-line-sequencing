"""Verify the local pilot and package an allowlisted advisor handover."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent
CORE=('tv_server.py','tv-client.js','start-tv-host.ps1','start-tv-host.cmd','mini-pc/README.md','mini-pc/Open-Trolley-TV.ps1','mini-pc/Open-Trolley-TV.cmd','mini-pc/Check-TV-PC.ps1','mini-pc/Check-TV-PC.cmd','deployment.py', 'connection_setup.py', 'setup-advisor.ps1', 'setup-advisor.cmd', 'check-connections.cmd', '.gitignore', '.gitattributes', 'README.md', 'requirements.txt', 'record_service.py', 'record_validation.py', 'sqlserver_store.py', 'operations_status.py', 'excel_writeback.py', 'write_excel_position.ps1', 'stop_excel_writer.ps1', 'excel_records.py', 'scan_queue.py', 'placements.py', 'releases.py', 'scan_reviews.py', 'parking_store.py', 'maintenance.py', 'prepare_submission.py', 'start-main.cmd', 'start-main.ps1', 'backup-database.cmd', 'backup-database.ps1', 'check-operations.cmd', 'check-operations.ps1', 'install-automation.ps1', 'database/schema.sql')
FRONT=('package.json', 'package-lock.json', 'playwright.config.js', 'index.html', 'favicon.svg', 'README.md')
FRONT_SOURCE=('parking.js', 'parking-model.js', 'parking-i18n.js', 'parking-th.js', 'parking.css', 'releases-ui.js', 'reviews-ui.js', 'bendix-logo.svg')
ACTIVE_TESTS=('test_tv_server.py','test_tv_launcher.py','tv_browser_fixture.py','test_active_service.py', 'test_connection_setup.py', 'test_excel_records.py', 'test_excel_writeback.py', 'test_maintenance.py', 'test_native_adapter.py', 'test_operations_status.py', 'test_parking_store.py', 'test_placements.py', 'test_releases.py', 'test_scan_queue.py', 'test_scan_reviews.py', 'test_submission_package.py')
FRONT_TESTS=('parking.spec.js', 'parking.test.js', 'parking-i18n.test.js', 'model-workflow.test.js','tv.spec.js')
GUIDES=('TV-DISPLAY.md','superpowers/plans/2026-11-16-tv-display.md','MANUAL-SETUP.md','MODEL-PARKING-AND-FINISHING.md','ADVISOR-QUICKSTART.md','ADVISOR-INTEGRATION-GUIDE.md','examples/excel-sources.example.json','examples/excel-writeback.example.json','ADVISOR-BRIEF.md','ADVISOR-BRIEF.pdf','OPERATOR-GUIDE.md','ACCEPTANCE-CHECKLIST.md','SETUP.md','GITHUB.md','PARKING-WORKFLOW.md','SQL-PARKING-FOUNDATION.md','EXCEL-WRITEBACK.md','EXCEL-RECORDS.md','INCOMING-RECORDS.md','PLACEMENT-WORKFLOW.md','RELEASE-WORKFLOW.md','RECORD-REVIEWS.md','HOW-IT-WORKS.md')


CORE += ('live_start.py','live_start_files.py','live_start_schema.py','configure-live-start.ps1','configure-live-start.cmd')
CORE += ('backup_probe.py',)
CORE += ('handoff.md',)
CORE += ('runtime_monitor.py','check-runtime.ps1','check-runtime.cmd')
CORE += ('automatic_allocation.py',)
CORE += ('automatic_release.py',)
CORE += ('automation_guard.py',)
CORE += ('incoming_backlog.py',)
CORE += ('finishing_priority.py','finishing_priority.php','collection_queues.py','integrations/finishing-live-excel.patch')
FRONT_SOURCE += ('live-start-ui.js','live-start-model.js')
ACTIVE_TESTS += ('live_start_fixtures.py','test_live_start.py','test_live_start_files.py','test_live_boundary.py','test_live_start_http.py','test_live_start_config.py','test_live_start_regressions.py')
ACTIVE_TESTS += ('test_backup_probe.py',)
ACTIVE_TESTS += ('test_runtime_monitor.py',)
ACTIVE_TESTS += ('test_automatic_allocation.py',)
ACTIVE_TESTS += ('test_automatic_release.py',)
ACTIVE_TESTS += ('test_release_review_regressions.py',)
ACTIVE_TESTS += ('test_incoming_backlog.py',)
ACTIVE_TESTS += ('test_finishing_priority.py','test_collection_queues.py')
FRONT_TESTS += ('live-start.spec.js','live-start.test.js')
GUIDES += ('SUPERVISED-LIVE-START.md',)
GUIDES += ('AUTOMATIC-PARKING.md',)
GUIDES += ('EXISTING-INCOMING-LOADS.md',)
GUIDES += ('FINISHING-DISPLAY.md','COLLECTION-QUEUES.md')
GUIDES += ('OVERNIGHT-AND-RECOVERY.md',)
FRONT_SOURCE += ('finishing-priority.js','finishing-dashboard.css')
FRONT_TESTS += ('finishing-priority.test.js','finishing.spec.js','collection-view.test.js','collection.spec.js')

def required_sources(root):
    root=Path(root).resolve()
    selected=[root/name for name in CORE]+[root/'demo-3d'/name for name in FRONT]
    selected += [root/'docs'/name for name in GUIDES]
    selected += [root/'docs/images/trolley-project-flow.png',root/'docs/draw_project_flow.py',root/'demo-3d/src/fonts/OFL-Sarabun.txt']
    selected += [root/'demo-3d/src'/name for name in FRONT_SOURCE]
    selected += [root/'tests'/name for name in ACTIVE_TESTS]
    selected += [root/'demo-3d/tests'/name for name in FRONT_TESTS]
    selected += [root/'demo-3d/src/fonts'/('Sarabun-'+weight+'.ttf') for weight in ('Regular','Medium','SemiBold','Bold')]
    selected += [root/'.github/workflows/checks.yml']
    return selected


def verify_required_sources(root):
    root=Path(root).resolve()
    missing=[p.relative_to(root).as_posix() for p in required_sources(root) if not p.is_file() or p.stat().st_size==0]
    if missing:raise ValueError('Required project files missing or empty: '+', '.join(missing))


def collect_sources(root):
    root=Path(root).resolve()
    selected=required_sources(root)
    selected += list((root/'.github/workflows').glob('*.yml'))
    selected += list((root/'demo-3d/src/fonts').glob('*.ttf'))
    selected += list((root/'demo-3d/dist').rglob('*'))
    files=[]
    for path in selected:
        if not path.is_file():continue
        resolved=path.resolve()
        if not resolved.is_relative_to(root):raise ValueError('Submission source resolves outside the project')
        if any(part in ('node_modules','.venv','__pycache__','.git') for part in path.relative_to(root).parts):continue
        if path.name.startswith('.env') or path.suffix.lower() in ('.bak','.sqlite3','.mp4','.avi','.log'):continue
        files.append(path)
    return sorted(set(files),key=lambda p:p.relative_to(root).as_posix())


def run_check(name,args,cwd,logs,env):
    started=datetime.now(timezone.utc).isoformat()
    path=logs/(name+'.log')
    with path.open('w',encoding='utf-8') as log:
        result=subprocess.run(args,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,env=env)
    if result.returncode:raise RuntimeError(f'{name} failed. See {path}')
    text=path.read_text(encoding='utf-8',errors='replace')
    patterns={'backend':r'Ran (\d+) tests','frontend':r'tests (\d+)','browser':r'(\d+) passed'}
    match=re.search(patterns[name],text) if name in patterns else None
    return {'name':name,'status':'passed','tests':int(match.group(1)) if match else None,
            'startedAt':started,'completedAt':datetime.now(timezone.utc).isoformat(),'log':'verification/logs/'+path.name}


def main():
    verify_required_sources(ROOT)
    run_id=datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]
    output=ROOT/'output'/'submission'/run_id;logs=output/'logs';logs.mkdir(parents=True)
    node=shutil.which('node.exe') or shutil.which('node')
    npm=shutil.which('npm.cmd') or shutil.which('npm')
    if not node or not npm:raise RuntimeError('Node.js and npm are required; see docs/SETUP.md')
    cli=Path(npm).resolve().parent/'node_modules'/'npm'/'bin'/'npm-cli.js'
    if not cli.is_file():raise RuntimeError('npm CLI not found beside npm; check the Node.js installation')
    env=os.environ.copy();env['NO_COLOR']='1';env['TROLLEY_TEST_PYTHON']=sys.executable;env.pop('FORCE_COLOR',None)
    commands=[('backend',[sys.executable,'-m','unittest','discover','-s','tests','-q'],ROOT),
              ('frontend',[node,str(cli),'test'],ROOT/'demo-3d'),
              ('build',[node,str(cli),'run','build'],ROOT/'demo-3d'),
              ('browser',[node,str(cli),'run','test:browser'],ROOT/'demo-3d')]
    results=[]
    for name,args,cwd in commands:
        print('Checking '+name+'...',flush=True)
        result=run_check(name,args,cwd,logs,env);results.append(result)
        print(name+': passed'+(f" ({result['tests']} tests)" if result['tests'] is not None else ''),flush=True)
    stage=output/'TrolleyStudio';stage.mkdir()
    sources=collect_sources(ROOT)
    for path in sources:
        target=stage/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    for name in ('README.md','start-main.cmd','docs/ADVISOR-BRIEF.md','demo-3d/dist/index.html'):
        if not (stage/name).is_file():raise RuntimeError('Required submission file missing: '+name)
    log_target=stage/'verification'/'logs';shutil.copytree(logs,log_target)
    evidence={'verifiedAt':datetime.now(timezone.utc).isoformat(),'displayTimezone':'Asia/Bangkok',
              'checks':results,'scope':'Shared parking software checks; no workplace acceptance trial',
              'remaining':['Physical starting inventory and supervised reserve/park/scan/release cycle','Approve/apply the supervised live start after source/access/inventory checks; individual ambiguous-row corrections need the process owner','App workbook write access, native saved-cell acceptance and authenticated deployment if required'],
              'dataPolicy':'No live database, backup files, credentials or movement journals included.'}
    (stage/'VERIFICATION.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    manifest=[]
    for path in sorted(stage.rglob('*')):
        if path.is_file():manifest.append({'path':path.relative_to(stage).as_posix(),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
    (stage/'MANIFEST.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    archive=output/f'TrolleyStudio-Advisor-{run_id}.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as file:
        for path in sorted(stage.rglob('*')):
            if path.is_file():file.write(path,'TrolleyStudio/'+path.relative_to(stage).as_posix())
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
    receipt={'archive':str(archive),'sha256':digest,'files':len(manifest)+1,'evidence':str(stage/'VERIFICATION.json')}
    (ROOT/'output'/'submission'/'latest.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps(receipt,indent=2),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as error:print(str(error),file=sys.stderr);raise SystemExit(1)
