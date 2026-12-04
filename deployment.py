"""Private, per-checkout SQL settings. Explicit environment values take precedence."""
import json,os,re
from pathlib import Path

def validate_deployment(server,database):
 if not isinstance(server,str) or not server.strip() or len(server)>256 or any(ord(c)<32 for c in server):raise ValueError('Invalid SQL Server name')
 if not isinstance(database,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,127}',database):raise ValueError('Invalid dedicated pilot database name')
 if database.lower() in ('master','model','msdb','tempdb'):raise ValueError('Choose a dedicated pilot database, not a system database')
 return {'server':server.strip(),'database':database}

def load_deployment(root=None,environ=None):
 root=Path(root or Path(__file__).resolve().parent);env=os.environ if environ is None else environ
 settings={'server':r'.\SQLEXPRESS','database':'TrolleyTrackingPilot'}
 path=root/'output/deployment.json'
 if path.exists():
  try:value=json.loads(path.read_text(encoding='utf-8-sig'))
  except (OSError,ValueError) as error:raise ValueError('Cannot read output/deployment.json; repair local SQL settings before starting') from error
  if not isinstance(value,dict) or set(value)!={'server','database'}:raise ValueError('Invalid output/deployment.json')
  settings=validate_deployment(value['server'],value['database'])
 return validate_deployment(env.get('TROLLEY_SQL_SERVER',settings['server']),env.get('TROLLEY_SQL_DATABASE',settings['database']))
