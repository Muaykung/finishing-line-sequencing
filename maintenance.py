"""Verified SQL Server backups and isolated recovery checks; never restore over live data."""
import argparse,json,os,sys,uuid
from datetime import datetime,timezone
from pathlib import Path,PureWindowsPath
from sqlserver_store import connect,identifier,drop_test_database,DEFAULT_DATABASE,SERVER,TABLES
ROOT=Path(__file__).resolve().parent
RECEIPT=ROOT/'output'/'operations'/'backup-status.json'
def now():return datetime.now(timezone.utc).isoformat()
def literal(value):return "N'"+str(value).replace("'","''")+"'"
def finish(cursor):
    while cursor.nextset():pass

def restore_plan(backup_file,files,data_folder,log_folder):
    database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12]
    moves=[]
    for index,(logical,original,kind) in enumerate(files):
        if kind not in ('D','L'):raise ValueError('Restore check supports standard SQL data/log files only.')
        folder=log_folder if kind=='L' else data_folder
        destination=str(PureWindowsPath(folder)/(database+'_'+str(index)+('.ldf' if kind=='L' else '.mdf')))
        if destination.casefold()==str(original).casefold():raise ValueError('Restore must use separate files.')
        moves.append('MOVE '+literal(logical)+' TO '+literal(destination))
    if not moves:raise ValueError('No database files found in backup.')
    return {'database':database,'sql':'RESTORE DATABASE '+identifier(database)+' FROM DISK='+literal(backup_file)+' WITH '+', '.join(moves)+', RECOVERY, CHECKSUM'}

def test_recovery(backup_file):
    with connect('master',autocommit=True) as db:
        db.timeout=600
        cursor=db.execute('RESTORE FILELISTONLY FROM DISK='+literal(backup_file))
        fields=[column[0] for column in cursor.description];files=[]
        for row in cursor.fetchall():
            value=dict(zip(fields,row));files.append((value['LogicalName'],value['PhysicalName'],value['Type']))
        cursor.close()
        paths=db.execute("SELECT CONVERT(nvarchar(4000),SERVERPROPERTY('InstanceDefaultDataPath')),CONVERT(nvarchar(4000),SERVERPROPERTY('InstanceDefaultLogPath'))").fetchone()
        if not all(paths):raise RuntimeError('SQL Server data/log folders unavailable.')
        plan=restore_plan(backup_file,files,paths[0],paths[1]);database=plan['database']
        if db.execute('SELECT DB_ID(?)',database).fetchone()[0] is not None:raise RuntimeError('Restore test name is already in use.')
        try:
            finish(db.execute(plan['sql']))
            finish(db.execute('DBCC CHECKDB ('+identifier(database)+') WITH NO_INFOMSGS'))
            with connect(database) as restored:
                counts={table:restored.execute('SELECT COUNT_BIG(*) FROM dbo.'+table).fetchone()[0] for table in TABLES}
        finally:
            if db.execute('SELECT DB_ID(?)',database).fetchone()[0] is not None:drop_test_database(database)
    return {'integrity':'passed','tables':counts,'temporaryDatabase':database,'temporaryDatabaseRemoved':True}

def perform_backup(database=DEFAULT_DATABASE,test_restore=False):
    identifier(database)
    if database.casefold() in ('master','model','msdb','tempdb'):raise ValueError('This backup tool is for the pilot database.')
    with connect('master',autocommit=True) as db:
        db.timeout=600
        folder=db.execute("SELECT CONVERT(nvarchar(4000),SERVERPROPERTY('InstanceDefaultBackupPath'))").fetchone()[0]
        if not folder:raise RuntimeError('SQL Server default backup folder unavailable.')
        filename=database+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+uuid.uuid4().hex[:8]+'.bak'
        target=str(PureWindowsPath(folder)/filename)
        if Path(target).exists():raise RuntimeError('Backup destination already exists; no overwrite allowed.')
        finish(db.execute('BACKUP DATABASE '+identifier(database)+' TO DISK='+literal(target)+' WITH COPY_ONLY, CHECKSUM'))
        finish(db.execute('RESTORE VERIFYONLY FROM DISK='+literal(target)+' WITH CHECKSUM'))
    result={'database':database,'server':SERVER,'backupFile':target,'verified':True,'completedAt':now(),'backupKind':'COPY_ONLY with CHECKSUM'}
    if test_restore:result['restoreCheck']=test_recovery(target)
    return result

def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temporary.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8');os.replace(temporary,path)
    finally:
        if temporary.exists():temporary.unlink()

def run_backup(database=DEFAULT_DATABASE,test_restore=False,receipt=RECEIPT):
    receipt=Path(receipt)
    try:status=json.loads(receipt.read_text(encoding='utf-8'))
    except (OSError,ValueError):status={}
    previous=status.get('lastSuccess',{})
    if previous.get('restoreCheck') and 'lastRestoreCheck' not in status:
        status['lastRestoreCheck']={'backupFile':previous.get('backupFile'),'checkedAt':previous.get('completedAt'),'result':previous['restoreCheck']}
    started=now()
    try:
        result=perform_backup(database,test_restore)
        if not result.get('verified'):raise RuntimeError('Backup verification did not succeed.')
        if result.get('restoreCheck'):status['lastRestoreCheck']={'backupFile':result.get('backupFile'),'checkedAt':now(),'result':result['restoreCheck']}
        status.update(lastAttempt={'startedAt':started,'completedAt':now(),'status':'verified'},lastSuccess=result)
        atomic_json(receipt,status);return result
    except Exception as error:
        status['lastAttempt']={'startedAt':started,'completedAt':now(),'status':'failed','error':str(error)[:1500]}
        atomic_json(receipt,status);raise

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['backup','status']);parser.add_argument('--test-restore',action='store_true');args=parser.parse_args()
    if args.command=='status':
        print(RECEIPT.read_text(encoding='utf-8') if RECEIPT.exists() else 'No backup attempt recorded yet.');return
    try:print(json.dumps(run_backup(test_restore=args.test_restore),indent=2))
    except Exception as error:print('Backup failed: '+str(error),file=sys.stderr);raise SystemExit(1)
if __name__=='__main__':main()
