"""Advisor setup: saved-file validation, private config and read-only connection checks."""
import argparse,json,os,socket,tempfile
from contextlib import closing
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import urlopen
from deployment import load_deployment,validate_deployment
from excel_records import ExcelRecords

ROOT=Path(__file__).resolve().parent

def api_running():
 try:
  with socket.create_connection(('127.0.0.1',4182),timeout=1):return True
 except OSError:return False

def installed_excel():
 try:
  import winreg
  with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'Excel.Application\CLSID'):return True
 except (ImportError,OSError):return False

def validate_workbook(path,sheet):
 p=Path(path).expanduser()
 if not p.is_absolute() or p.suffix.lower()!='.xlsx' or not p.is_file():raise ValueError('Choose an existing absolute local .xlsx file path')
 p=p.resolve()
 # Use the application's actual parser; no Excel process or source file writes.
 source='station1' if sheet=='Scan Mould' else 'paint'
 try:
  with p.open('rb') as handle:data=handle.read(100*1024*1024+1)
  if len(data)>100*1024*1024:raise ValueError('Workbook exceeds the read limit')
  result=ExcelRecords().parse(data,source,sheet)
 except Exception as error:raise ValueError('Workbook cannot be read with expected sheet '+sheet) from error
 return str(p),result['totalValidRows']

def check_sql(server,database):
 try:
  import pyodbc
  if 'ODBC Driver 18 for SQL Server' not in pyodbc.drivers():return {'status':'fail','message':'Install ODBC Driver 18 for SQL Server first'}
  quoted=lambda value:'{'+value.replace('}','}}')+'}'
  base='DRIVER={ODBC Driver 18 for SQL Server};SERVER='+quoted(server)+';Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;'
  with closing(pyodbc.connect(base+'DATABASE={master};',timeout=5,autocommit=True)) as db:
   db.timeout=10
   exists=db.execute('SELECT DB_ID(?)',database).fetchone()[0] is not None
   can_create=bool(db.execute("SELECT HAS_PERMS_BY_NAME(NULL,NULL,'CREATE ANY DATABASE')").fetchone()[0])
  ready=False
  if exists:
   with closing(pyodbc.connect(base+'DATABASE='+quoted(database)+';',timeout=5,autocommit=True)) as db:
    db.timeout=10
    user_tables=db.execute('SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0').fetchone()[0]
    pilot=db.execute("SELECT OBJECT_ID('dbo.ParkingPositions','U')").fetchone()[0]
    if user_tables and pilot is None:return {'status':'fail','message':'This database contains unrelated tables. Choose a separate dedicated pilot database'}
    ready=all(db.execute('SELECT OBJECT_ID(?,\'U\')','dbo.'+table).fetchone()[0] is not None for table in ['ParkingPositions','ScanSources','ExcelPositionWrites','ParkingAssignments'])
  if not exists and not can_create:return {'status':'fail','message':'The dedicated database is missing; ask IT to create it or grant first-setup rights'}
  return {'status':'pass','databaseExists':exists,'schemaReady':ready,'canCreateDatabase':can_create,'message':'SQL connected; normal launch will initialize the dedicated schema if needed'}
 except Exception:return {'status':'fail','message':'SQL connection failed. Check instance, Windows account rights and ODBC installation'}

def save_bundle(root,values):
 folder=Path(root)/'output';folder.mkdir(parents=True,exist_ok=True)
 before={name:(folder/name).read_bytes() if (folder/name).exists() else None for name in values}
 # No API may run during setup. If a write fails, restore the previous bundle.
 with tempfile.TemporaryDirectory(prefix='connection-settings-',dir=folder) as tmp:
  try:
   for name,value in values.items():
    staged=Path(tmp)/name;staged.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');staged.replace(folder/name)
  except OSError:
   for name,value in before.items():
    if value is None:(folder/name).unlink(missing_ok=True)
    else:(folder/name).write_bytes(value)
   raise

def configure(root,station1,paint,server,database,enable_writeback=False,whole_load_confirmed=False):
 if api_running():raise ValueError('The API is running on port 4182. Stop the application before changing connections; setup will not stop it for you')
 settings=validate_deployment(server,database)
 if enable_writeback and not whole_load_confirmed:raise ValueError('Confirm one completed Excel row represents one whole cart load before enabling writes')
 mould,_=validate_workbook(station1,'Scan Mould');paint_path,_=validate_workbook(paint,'PAINT IAM')
 if os.path.samefile(mould,paint_path):raise ValueError('Choose separate Moulding and Paint workbooks')
 sql=check_sql(**settings)
 if sql['status']!='pass':raise ValueError(sql['message'])
 # Preserve optional read-only Grind/Packing source paths on a configured PC.
 config_path=Path(root)/'output/excel-sources.json'
 old=ExcelRecords(config_path).configuration()
 sources=old|{'station1':mould,'paint':paint_path}
 if api_running():raise ValueError('The API started running during setup; settings were not changed')
 save_bundle(root,{'deployment.json':settings,'excel-sources.json':sources,'excel-writeback.json':{'enabled':bool(enable_writeback),'station1':mould},'connection-decisions.json':{'wholeLoadConfirmed':bool(whole_load_confirmed),'recordedAt':datetime.now(timezone(timedelta(hours=7))).isoformat()}})
 return {'configured':True,'writebackEnabled':bool(enable_writeback),'sql':sql,'message':'Connections saved locally. Real-floor acceptance is still required'}

def check_connections(root=ROOT):
 root=Path(root);checks=[]
 def add(name,status,message):checks.append({'check':name,'status':status,'message':message})
 try:settings=load_deployment(root)
 except ValueError:
  add('SQL settings','fail','Repair the private SQL configuration');settings=None
 if settings:
  sql=check_sql(**settings);add('SQL connection',sql['status'],sql['message'])
  if sql['status']=='pass':add('SQL schema','pass' if sql['schemaReady'] else 'pending','Present' if sql['schemaReady'] else 'Normal app launch must initialize the dedicated schema')
 try:sources=ExcelRecords(root/'output/excel-sources.json').configuration()
 except (OSError,ValueError):sources={};add('Excel settings','fail','Repair the private Excel source configuration')
 for source,sheet in [('station1','Scan Mould'),('paint','PAINT IAM')]:
  try:
   path,_=validate_workbook(sources.get(source,''),sheet);add(source+' workbook','pass','Saved file and expected sheet can be read')
  except ValueError:add(source+' workbook','fail','Select a readable saved workbook containing '+sheet)
 excel=installed_excel();add('Desktop Excel','pass' if excel else 'fail','Installed' if excel else 'Install desktop Microsoft Excel for column M writing')
 try:
  writer=json.loads((root/'output/excel-writeback.json').read_text(encoding='utf-8-sig'))
  matched=isinstance(writer,dict) and writer.get('enabled') is True and os.path.samefile(writer.get('station1',''),sources.get('station1',''))
  if matched:
   target_path=Path(writer['station1'])
   if not target_path.is_file() or not os.access(target_path,os.W_OK):raise PermissionError('Write permission missing')
   add('Column M access','pass','App account has write access without holding a sync lock; native save still requires the trial')
  else:add('Column M access','pending','Writer disabled or source path does not match; use setup to configure deliberately')
 except (OSError,ValueError,TypeError):add('Column M access','fail','App write access blocked or writer configuration invalid; ask workbook owner/IT')
 if os.name=='nt' and sources:
  try:
   import ctypes
   unpinned=[]
   for key,p in sources.items():
    attrs=ctypes.windll.kernel32.GetFileAttributesW(str(p))
    if attrs!=-1 and (attrs & 0x0400) and not (attrs & 0x00080000):unpinned.append(key)
   if unpinned:add('SharePoint/OneDrive pin','pending','Unpinned cloud files ('+','.join(unpinned)+'); run check-sharepoint-sync.ps1 -FixPin so files stay Always keep on this device')
   else:add('SharePoint/OneDrive pin','pass','Configured workbooks are locally pinned or local files')
  except Exception:pass
 try:
  decision=json.loads((root/'output/connection-decisions.json').read_text(encoding='utf-8-sig'))
  accepted=isinstance(decision,dict) and decision.get('wholeLoadConfirmed') is True
 except (OSError,ValueError):accepted=False
 add('Whole-load decision','pass' if accepted else 'pending','Recorded during setup' if accepted else 'Advisor must confirm one row = one whole cart load = one position')
 if api_running():
  for route,label in [('/api/incoming','Station 1 observer'),('/api/releases','Station 2 observer')]:
   try:
    with urlopen('http://127.0.0.1:4182'+route,timeout=5) as response:data=json.load(response)
    status=data.get('status');add(label,'pass' if status=='monitoring' else 'pending','Live status: '+str(status)+'; source restrictions require investigation' if status!='monitoring' else 'Watching saved rows')
   except Exception:add(label,'fail','API status unavailable')
  try:
   with urlopen('http://127.0.0.1:4182/api/parking',timeout=5) as response:data=json.load(response)
   unknown=sum(p.get('status')=='needs-check' for p in data.get('positions',[]))
   add('Physical inventory','pending',str(unknown)+' unchecked positions; verify actual floor inventory on the website')
  except Exception:add('Physical inventory','pending','Use the website to verify real starting inventory')
 else:add('Application','pending','Start the main app after saving settings, then run this check again')
 return {'checkedAt':datetime.now(timezone(timedelta(hours=7))).isoformat(),'connectionsReady':all(c['status']=='pass' for c in checks if c['check'] in ['SQL connection','SQL schema','station1 workbook','paint workbook','Desktop Excel','Column M access','Whole-load decision']) and settings is not None,'readyForFactoryUse':False,'checks':checks,'acceptance':'Real placement -> original column M save -> Paint departure must be witnessed and signed off. Checks never reset source flags or invent availability'}

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.add_argument('--interactive',action='store_true')
 args=parser.parse_args(argv)
 try:
  if args.check:
   result=check_connections();print(json.dumps(result,ensure_ascii=True,indent=2));return 0 if result['connectionsReady'] else 2
  if not args.interactive:parser.error('Choose --interactive to configure or --check for read-only checks')
  print('Trolley advisor connection setup - Windows authentication, one application PC.\nUse authoritative saved local/synced .xlsx paths, not SharePoint URLs.\nNo workbook or parking data is edited by setup. Stop the app before continuing.')
  current=load_deployment(ROOT,environ={})
  server=input('SQL Server ['+current['server']+']: ').strip() or current['server']
  database=input('Dedicated pilot database ['+current['database']+']: ').strip() or current['database']
  mould=input('Moulding workbook path (02): ').strip().strip('"');paint=input('Paint workbook path (04): ').strip().strip('"')
  whole=input('Does one completed row represent one whole cart load and one space? Type YES to confirm, otherwise leave blank: ').strip()=='YES'
  enable=input('Enable automatic column M writes after worker confirmation? Type ENABLE, otherwise leave blank for read-only: ').strip()=='ENABLE'
  # An existing explicit environment override could otherwise select a different target at launch.
  for key,value in [('TROLLEY_SQL_SERVER',server),('TROLLEY_SQL_DATABASE',database)]:
   if key in os.environ and os.environ[key]!=value:raise ValueError('Remove the conflicting '+key+' environment override before setup')
  result=configure(ROOT,mould,paint,server,database,enable,whole);print(json.dumps(result,ensure_ascii=True,indent=2));return 0
 except (ValueError,OSError) as error:print('Setup stopped: '+str(error));return 1

if __name__=='__main__':raise SystemExit(main())
