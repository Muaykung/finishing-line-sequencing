"""Private service observations and normal-launcher recovery; no Excel or SQL mutations."""
import argparse,json,math,os,subprocess,tempfile,time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from tv_server import load_config,NoRedirect

ROOT=Path(__file__).resolve().parent
BANGKOK=timezone(timedelta(hours=7))
SERVICES=('web','api','database','tv')
WARNINGS={'routing-unassigned','collection-not-current','moulding-not-current','paint-not-current','incoming-review','paint-review','writer-review','writer-status-unavailable','writer-disabled','writer-not-currently-writable','writer-no-progress','backup-not-verified'}

def stamp(value):return datetime.fromtimestamp(value,timezone.utc).isoformat()
def epoch(value):
    try:
        date=datetime.fromisoformat(value.replace('Z','+00:00'))
        return date.timestamp() if date.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None

def overnight_window(now):
    local=datetime.fromtimestamp(now,BANGKOK)
    day=local.date()-timedelta(days=1) if local.hour<6 else local.date()
    start=datetime.combine(day,datetime.min.time(),BANGKOK)+timedelta(hours=18)
    return start.timestamp(),(start+timedelta(hours=12)).timestamp()

def _get(url):
    with build_opener(ProxyHandler({}),NoRedirect()).open(url,timeout=3) as response:
        data=response.read(2*1024*1024+1)
        if response.status!=200 or len(data)>2*1024*1024:raise ValueError('Invalid local response')
        return data.decode('utf-8-sig')

def _number(value):return value if type(value) is int and 0<=value<=2147483647 else None
def _object(value):return value if isinstance(value,dict) else {}

def probe_runtime(root=ROOT,tv=False,read_json=None,read_web=None,now=None):
    now=time.time() if now is None else now
    read_json=read_json or (lambda url:json.loads(_get(url)))
    read_web=read_web or _get
    def fetch(url,reader=read_json):
        try:return reader(url)
        except Exception:return None
    base='http://127.0.0.1:4182/api/'
    health=_object(fetch(base+'health'));parking=_object(fetch(base+'parking'));counts=_object(parking.get('counts'))
    web=fetch('http://127.0.0.1:4180/',read_web)
    services={'web':isinstance(web,str) and any(name in web for name in ('Finishing line Sequencing','Trolley Studio')) and 'parking-positions' in web,
        'api':parking.get('storage')=='sqlserver' and counts.get('total')==50 and health.get('database') in ('available','unavailable'),
        'database':health.get('database')=='available','tv':True}
    if tv:
        try:
            config=load_config(Path(root)/'output/tv-host.json')
            value=_object(fetch('http://'+config['bind']+':'+str(config['port'])+'/tv/health'))
            services['tv']=value.get('service')=='trolley-tv' and value.get('readOnly') is True and value.get('backendAvailable') is True
        except (OSError,ValueError,KeyError):services['tv']=False
    def queue(name):
        value=_object(fetch(base+name));when=epoch(value.get('lastReadAt'));age=round(now-when,1) if when is not None and when<=now+5 else None
        return {'status':value.get('status'),'ageSeconds':age,**{k:_number(_object(value.get('counts')).get(k)) for k in ('pending','review')}}
    writer=_object(fetch(base+'excel-writeback'));finishing=_object(fetch(base+'finishing'));collection=_object(finishing.get('collection'))
    items=collection.get('items');ready=finishing.get('status')=='available' and collection.get('status')=='available' and isinstance(items,list) and len(items)<=50
    return {'services':services,'parking':{k:_number(counts.get(k)) for k in ('total','available','reserved','occupied','needsCheck')},
        'incoming':queue('incoming'),'paint':queue('releases'),
        'writer':{**{k:writer.get(k) for k in ('enabled','access','lastWrittenAt')},**{k:_number(writer.get(k)) for k in ('pending','saved','review')}},
        'finishing':{'status':finishing.get('status'),'waiting':len(items) if ready else None,'unassigned':sum(isinstance(i,dict) and i.get('line') is None for i in items) if ready else None},
        'backup':{'status':_object(health.get('backup')).get('status'),'restore':_object(health.get('restore')).get('status')}}

def sanitize(value):
    """Project explicit non-business fields; never retain raw responses or error strings."""
    value=_object(value);result={'services':{k:_object(value.get('services')).get(k) is True for k in SERVICES}}
    numbers={'parking':('total','available','reserved','occupied','needsCheck'),'incoming':('pending','review'),'paint':('pending','review'),'writer':('pending','saved','review'),'finishing':('waiting','unassigned')}
    for section,fields in numbers.items():result[section]={k:_number(_object(value.get(section)).get(k)) for k in fields}
    for section in ('incoming','paint'):
        data=_object(value.get(section));result[section]['status']=data.get('status') if data.get('status') in ('monitoring','review','unavailable','not-started') else 'unavailable'
        age=data.get('ageSeconds');result[section]['ageSeconds']=age if type(age) in (int,float) and math.isfinite(age) and age>=0 else None
    data=_object(value.get('writer'));result['writer'].update(enabled=data.get('enabled') if type(data.get('enabled')) is bool else None,access=data.get('access') if data.get('access') in ('available','blocked','disabled') else 'unavailable',lastWrittenAt=stamp(epoch(data['lastWrittenAt'])) if epoch(data.get('lastWrittenAt')) is not None else None)
    result['finishing']['status']=value.get('finishing',{}).get('status') if _object(value.get('finishing')).get('status') in ('available','stale','loading','not-connected','unavailable') else 'unavailable'
    data=_object(value.get('backup'));result['backup']={'status':data.get('status') if data.get('status') in ('verified','warning','stale','missing') else 'unavailable','restore':'passed' if data.get('restore')=='passed' else 'unavailable'}
    return result

def warnings_for(value):
    found=[]
    if value['finishing']['status']!='available':found.append('collection-not-current')
    if value['finishing']['unassigned']:found.append('routing-unassigned')
    for key,label in [('incoming','moulding'),('paint','paint')]:
        row=value[key]
        if row['status']!='monitoring' or row['ageSeconds'] is None or row['ageSeconds']>90:found.append(label+'-not-current')
        if row['review']:found.append('incoming-review' if key=='incoming' else 'paint-review')
    if value['writer']['review']:found.append('writer-review')
    writer=value['writer']
    if writer['enabled'] is None or writer['access']=='unavailable' or any(writer[k] is None for k in ('pending','saved','review')):found.append('writer-status-unavailable')
    elif not writer['enabled']:found.append('writer-disabled')
    elif writer['access']!='available':found.append('writer-not-currently-writable')
    if value['backup']['status']!='verified':found.append('backup-not-verified')
    return found

def observation_report(samples,start,end,now,expected_tv=False):
    selected=sorted((s for s in samples if epoch(s.get('at')) is not None and start<=epoch(s['at'])<min(end,now+0.001)),key=lambda s:epoch(s['at']))
    services=['web','api','database']+(['tv'] if expected_tv else [])
    def measured(row,name):return type(_object(row.get('services')).get(name)) is bool and (name!='tv' or row.get('tvMonitored') is True)
    measured_rows=[s for s in selected if all(measured(s,name) for name in services)]
    stop=max(start,min(end,now));expected=max(0,math.ceil((stop-start)/60));buckets={int((epoch(s['at'])-start)//60) for s in measured_rows}
    coverage=round(min(100,len(buckets)/expected*100),2) if expected else None
    times=[start]+[epoch(s['at']) for s in measured_rows]+[stop];gap=max((b-a for a,b in zip(times,times[1:])),default=0)
    status='waiting-for-window' if now<start else 'observing' if now<end else 'observation-complete' if coverage is not None and coverage>=95 and gap<=180 else 'completed-with-gaps'
    by_service={name:round(min(100,len({int((epoch(s['at'])-start)//60) for s in selected if measured(s,name)})/expected*100),2) if expected else None for name in services}
    return {'status':status,'windowStart':stamp(start),'windowEnd':stamp(end),'servicesMonitored':services,'coverageByService':by_service,'samples':len(selected),'coveragePercent':coverage,'largestGapSeconds':round(gap,1),
        'outageSamples':sum(s.get('outageObserved') is True for s in selected),'recoveryAttempts':sum(s.get('recovery') in ('ready','failed') for s in selected),
        'warnings':dict(Counter(w for s in selected for w in s.get('warnings',[]) if w in WARNINGS))}

def atomic_json(path,value):
    fd,tmp=tempfile.mkstemp(prefix='monitor-',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

@contextmanager
def sample_lock(folder):
    with (folder/'.sample.lock').open('a+b') as stream:
        stream.seek(0,2)
        if stream.tell()==0:stream.write(b'0');stream.flush()
        stream.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:yield False;return
        try:yield True
        finally:
            stream.seek(0)
            if os.name=='nt':msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream,fcntl.LOCK_UN)

class RuntimeMonitor:
    def __init__(self,root=ROOT,probe=None,recover=None,clock=None,tv=None):
        self.root=Path(root);self.folder=self.root/'output/operations/runtime-monitor';self.folder.mkdir(parents=True,exist_ok=True)
        self.clock=clock or time.time;self.tv=tv;self.active_tv=tv is True;self.probe=probe or (lambda:probe_runtime(self.root,tv=self.active_tv,now=self.clock()));self.recover=recover or self.launch
    def launch(self):
        script=self.root/('start-tv-host.ps1' if self.active_tv else 'start-main.ps1')
        if not script.is_file():raise OSError('Normal launcher missing')
        exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
        # Services outlive this launcher. Inherited PIPE handles can keep Windows
        # communicate() blocked even after PowerShell exits or its timeout fires.
        # The normal launcher retains its own private per-service log files.
        subprocess.run([str(exe),'-NoProfile','-NonInteractive','-WindowStyle','Hidden','-File',str(script),'-NoBrowser'],cwd=self.root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=120,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def state(self):
        path=self.folder/'state.json'
        if not path.exists():
            start,end=overnight_window(self.clock());return {'windowStart':stamp(start),'windowEnd':stamp(end),'failures':0,'lastRecoveryAt':None,'tvExpected':self.tv is True}
        value=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(value,dict) or epoch(value.get('windowStart')) is None or epoch(value.get('windowEnd')) is None or type(value.get('failures')) is not int or not 0<=value['failures']<=100000:raise ValueError('Invalid monitor state; preserve evidence and repair before recovery')
        start=epoch(value['windowStart']);end=epoch(value['windowEnd']);local=datetime.fromtimestamp(start,BANGKOK)
        if end-start!=12*3600 or (local.hour,local.minute,local.second,local.microsecond)!=(18,0,0,0):raise ValueError('Overnight window must remain 18:00 to 06:00 Bangkok')
        return value
    def sample(self,recover=False):
        with sample_lock(self.folder) as acquired:
            if not acquired:return {'status':'monitor-already-running'}
            now=self.clock();state=self.state();self.active_tv=state.get('tvExpected') is True or self.tv is True;state['tvExpected']=self.active_tv
            value=sanitize(self.probe());failed=not all(value['services'].values());state['failures']=min(100000,state['failures']+1) if failed else 0
            value.update(at=stamp(now),tvMonitored=self.active_tv,outageObserved=failed,recovery='not-needed' if not failed else 'disabled' if not recover else 'waiting-second-sample')
            last=epoch(state.get('lastRecoveryAt'))
            if failed and recover and state['failures']>=2:
                if last is not None and now-last<300:value['recovery']='cooldown'
                else:
                    state['lastRecoveryAt']=stamp(now);atomic_json(self.folder/'state.json',state)
                    try:self.recover()
                    except (OSError,subprocess.SubprocessError,RuntimeError):pass
                    after=sanitize(self.probe());value.update(after);value['recovery']='ready' if all(after['services'].values()) else 'failed'
                    if value['recovery']=='ready':state['failures']=0
            value['warnings']=warnings_for(value)
            key=[value['writer'][k] for k in ('saved','review','lastWrittenAt')];pending=value['writer']['pending']
            if pending is not None:
                if not pending or state.get('writerBusy') is not True or state.get('writerKey')!=key:state['writerProgressAt']=stamp(now)
                state['writerBusy']=pending>0;state['writerKey']=key
            progress=epoch(state.get('writerProgressAt'))
            if value['writer']['pending'] and progress is not None and now-progress>=600:value['warnings'].append('writer-no-progress')
            state['lastSampleAt']=stamp(now);atomic_json(self.folder/'state.json',state)
            with (self.folder/(datetime.fromtimestamp(now,BANGKOK).strftime('%Y-%m-%d')+'.jsonl')).open('a',encoding='utf-8') as stream:stream.write(json.dumps(value)+'\n')
            atomic_json(self.folder/'latest.json',value);self.report();return value
    def report(self):
        state=self.state();start=epoch(state['windowStart']);end=epoch(state['windowEnd']);samples=[];corrupt=0
        day=datetime.fromtimestamp(start,BANGKOK).date();last=datetime.fromtimestamp(end,BANGKOK).date()
        while day<=last:
            path=self.folder/(day.isoformat()+'.jsonl')
            if path.exists():
                for line in path.read_text(encoding='utf-8').splitlines():
                    try:
                        row=json.loads(line)
                        if not isinstance(row,dict):raise ValueError()
                        samples.append(row)
                    except ValueError:corrupt+=1
            day+=timedelta(days=1)
        value=observation_report(samples,start,end,self.clock(),expected_tv=state.get('tvExpected') is True);value['unreadableLogRows']=corrupt;value['lastSampleAt']=state.get('lastSampleAt')
        if corrupt and self.clock()>=end:value['status']='completed-with-gaps'
        atomic_json(self.folder/'report.json',value)
        local=lambda t:datetime.fromtimestamp(t,BANGKOK).strftime('%Y-%m-%d %H:%M Bangkok')
        text=f"# Trolley overnight observation\n\nStatus: {value['status']}\n\nWindow: {local(start)} to {local(end)}\n\nServices checked: {', '.join(value['servicesMonitored'])}\n\nCoverage by service: {json.dumps(value['coverageByService'])}\n\nSamples: {value['samples']} | Coverage: {value['coveragePercent']}% | Largest gap: {value['largestGapSeconds']} seconds\n\nOutage samples: {value['outageSamples']} | Recovery attempts: {value['recoveryAttempts']}\n\nOperational warnings: {json.dumps(value['warnings'])}\n\nUnreadable log rows: {corrupt}\n\nThis report observes software services only. Approved OE/IAM routes, factory Excel visibility, physical cart movements, and a PC/TV reboot require separate acceptance evidence. No overnight result is declared before the observation window ends.\n"
        (self.folder/'report.md').write_text(text,encoding='utf-8');return value

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['sample','report']);parser.add_argument('--recover',action='store_true');parser.add_argument('--tv',action='store_true',default=None);args=parser.parse_args()
    monitor=RuntimeMonitor(tv=args.tv)
    print(json.dumps(monitor.sample(recover=args.recover) if args.action=='sample' else monitor.report()))

if __name__=='__main__':main()
