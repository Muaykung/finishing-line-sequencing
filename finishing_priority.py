"""Read the existing Scheduling controller; never changes its settings or data."""
import json,re,subprocess,threading,time
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent


class FinishingPriority:
    def __init__(self,settings=None,runner=None,clock=None,parking=None,sources=None):
        self.settings=Path(settings or ROOT/'output/finishing-source.json')
        self.runner=runner or self._run
        self.clock=clock or time.time
        self.parking=parking;self.sources=sources;self.collection_context=None
        self.lock=threading.Lock();self.cached=None;self.cached_config=None;self.fetched=-1000

    def _run(self,config):
        result=subprocess.run([config['phpExe'],str(ROOT/'finishing_priority.php'),config['projectRoot'],'--collection'],
            input=json.dumps(config.get('workOrders',[])).encode('utf-8'),capture_output=True,timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode or len(result.stdout)>65536:raise RuntimeError('Scheduling feed unavailable')
        return json.loads(result.stdout.decode('utf-8-sig'))

    def _time(self,value):
        if not isinstance(value,str):raise ValueError('Missing source time')
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        if parsed.utcoffset() is None:raise ValueError('Source time needs timezone')
        return parsed.timestamp()

    def _validate(self,raw):
        if not isinstance(raw,dict):raise ValueError('Invalid source')
        now=self.clock();generated=self._time(raw.get('generatedAt'));checked=self._time(raw.get('checkedAt'))
        if generated>now+60 or checked>now+60:raise ValueError('Future source time')
        if raw.get('available') is not True or raw.get('complete') is not True or raw.get('health')!='idle' or now-generated>90 or now-checked>90:
            return {'status':'stale','priorities':[],'checkedAt':raw.get('checkedAt')}
        rows=raw.get('priorities');seen=set()
        if not isinstance(rows,list) or len(rows)>3 or raw.get('strategy') not in ('oldest','finish','balanced'):raise ValueError('Invalid ranking')
        priorities=[]
        for rank,row in enumerate(rows,1):
            if not isinstance(row,dict) or type(row.get('rank')) is not int or row['rank']!=rank:raise ValueError('Invalid rank')
            wo=row.get('workOrder');material=row.get('materialCode');description=row.get('description')
            if not isinstance(wo,str) or not re.fullmatch('60[0-9]{7}',wo) or wo in seen:raise ValueError('Invalid order')
            if not isinstance(material,str) or not re.fullmatch('220[0-9]{6}',material):raise ValueError('Invalid material')
            if not isinstance(description,str) or len(description)>200 or type(row.get('urgent')) is not bool:raise ValueError('Invalid load')
            seen.add(wo);priorities.append({k:row[k] for k in ('rank','workOrder','materialCode','description','urgent')})
        return {'status':'available','priorities':priorities,'strategy':raw['strategy'],'checkedAt':raw['checkedAt'],'generatedAt':raw['generatedAt'],
            'expiresAt':datetime.fromtimestamp(min(generated,checked)+90,timezone.utc).isoformat()}

    def _config(self):
        try:
            config=json.loads(self.settings.read_text(encoding='utf-8-sig'))
            if not isinstance(config,dict) or not {'projectRoot','phpExe'}<=set(config) or set(config)-{'projectRoot','phpExe','routingWorkbook'} or any(not isinstance(v,str) or not Path(v).is_absolute() for v in config.values()):raise ValueError('Invalid source configuration')
        except (OSError,ValueError,TypeError):return None
        return config

    def refresh(self):
        config=self._config()
        with self.lock:
            if config==self.cached_config and self.clock()-self.fetched<20:return
        context=None
        try:
            positions=self.parking()['positions'] if self.parking is not None else None
            observed=self.clock()
            orders=sorted({p['assignment']['workOrder'] for p in positions or [] if p.get('assignment') and re.fullmatch('60[0-9]{7}',p['assignment'].get('workOrder',''))})
            raw=json.loads(json.dumps(self.runner(config|{'workOrders':orders}))) if config is not None else None
            if self.parking is not None:
                from collection_queues import read_routing
                try:routes=read_routing(config['routingWorkbook']) if config and config.get('routingWorkbook') else {'status':'not-configured','materials':{},'orders':{}}
                except (OSError,ValueError,TypeError,KeyError):routes={'status':'unavailable','materials':{},'orders':{}}
                context=(positions,routes,observed)
        except Exception:raw=None
        with self.lock:self.cached_config=config;self.cached=raw;self.collection_context=context;self.fetched=self.clock()

    def _sources_match(self,raw):
        if self.sources is None:return True
        configuration=self.sources();profiles={'station1':'02.Scan_WO_Moulding_2026.xlsx','grind':'03.Scan_WO_GRIND_2026.xlsx','packing':'05.Scan_WO_Pack_Online_2026.xlsx'}
        rows={r['file']:r for r in raw.get('sourceFiles',[]) if isinstance(r,dict) and isinstance(r.get('file'),str)}
        for profile,name in profiles.items():
            if name not in rows:return False
            stat=Path(configuration[profile]).stat()
            if stat.st_size!=int(rows[name]['size']) or stat.st_mtime_ns!=int(rows[name]['modified_ns']):return False
        return True

    def snapshot(self):
        base={'source':'finishing-scheduling','readOnly':True};config=self._config()
        if config is None:return base|{'status':'not-connected','priorities':[]}
        with self.lock:raw=self.cached;matching=config==self.cached_config;loading=self.fetched<0;context=self.collection_context
        if not matching or loading:return base|{'status':'loading','priorities':[]}
        try:
            result=base|self._validate(raw)
            if result['status']=='available' and not self._sources_match(raw):return base|{'status':'stale','priorities':[]}
            if self.parking is not None:
                if result['status']!='available' or context is None or self.clock()-context[2]>90:
                    result['collection']={'status':'unavailable','schema':1,'items':[],'blocked':[]}
                else:
                    from collection_queues import build_collection
                    result['collection']={'status':'available'}|build_collection(context[0],raw.get('collectionJobs',[]),context[1])
                    result['expiresAt']=min(result['expiresAt'],datetime.fromtimestamp(context[2]+90,timezone.utc).isoformat())
            return result
        except (OSError,ValueError,TypeError,KeyError,RuntimeError):return base|{'status':'unavailable','priorities':[]}
