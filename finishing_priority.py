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
        self._grind_sig=None;self._grind_drawn={};self._er=None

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
        if not isinstance(rows,list) or len(rows)>3 or raw.get('strategy') not in ('oldest','group_model','balanced','finish','smallest'):raise ValueError('Invalid ranking')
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
            if not isinstance(config,dict):raise ValueError('Invalid source configuration')
            if config.get('mode')=='local':
                allowed={'mode','strategy','routingWorkbook','chainOeToIam','defaultStartLine','commonPolicy','overdueHours'}
                if set(config)-allowed:raise ValueError('Invalid local configuration')
                strategy=config.get('strategy','oldest')
                if strategy not in ('oldest','group_model','balanced','finish','smallest'):raise ValueError('Invalid strategy')
                rw=config.get('routingWorkbook')
                if rw is not None and (not isinstance(rw,str) or not Path(rw).is_absolute()):raise ValueError('Invalid routing workbook')
                chain=config.get('chainOeToIam',False)
                if type(chain) is not bool:raise ValueError('Invalid chainOeToIam')
                default_line=config.get('defaultStartLine')
                if default_line is not None and default_line not in ('OE','IAM'):raise ValueError('Invalid defaultStartLine')
                common_policy=config.get('commonPolicy','balance')
                if common_policy not in ('balance','OE','IAM'):raise ValueError('Invalid commonPolicy')
                overdue_hours=config.get('overdueHours',4)
                if type(overdue_hours) is not int or not 1<=overdue_hours<=168:raise ValueError('Invalid overdueHours')
                return {'mode':'local','strategy':strategy,'chainOeToIam':chain,'commonPolicy':common_policy,'overdueHours':overdue_hours,**({'defaultStartLine':default_line} if default_line else {}),**({'routingWorkbook':rw} if rw else {})}
            if not {'projectRoot','phpExe'}<=set(config) or set(config)-{'projectRoot','phpExe','routingWorkbook'} or any(not isinstance(v,str) or not Path(v).is_absolute() for v in config.values()):raise ValueError('Invalid source configuration')
        except (OSError,ValueError,TypeError):return None
        return config

    def get_settings(self):
        cfg=self._config()
        if not cfg or cfg.get('mode')!='local':
            return {'mode':(cfg or {}).get('mode','unconfigured'),'editable':False}
        rw=cfg.get('routingWorkbook') or ''
        return {
            'mode':'local',
            'editable':True,
            'strategy':cfg.get('strategy','oldest'),
            'commonPolicy':cfg.get('commonPolicy','balance'),
            'defaultStartLine':cfg.get('defaultStartLine','OE'),
            'chainOeToIam':bool(cfg.get('chainOeToIam',False)),
            'overdueHours':int(cfg.get('overdueHours',4)),
            'routingFile':Path(rw).name if rw else None,
        }

    def update_settings(self,payload):
        if not isinstance(payload,dict):raise ValueError('Invalid settings payload')
        cfg=self._config()
        if not cfg or cfg.get('mode')!='local':raise ValueError('Local finishing mode is not active')
        allowed={'strategy','commonPolicy','defaultStartLine','chainOeToIam','overdueHours'}
        if set(payload)-allowed:raise ValueError('Unknown setting key')
        updated=dict(cfg)
        if 'strategy' in payload:
            if payload['strategy'] not in ('oldest','group_model','balanced','finish','smallest'):raise ValueError('Invalid strategy')
            updated['strategy']=payload['strategy']
        if 'commonPolicy' in payload:
            if payload['commonPolicy'] not in ('balance','OE','IAM'):raise ValueError('Invalid commonPolicy')
            updated['commonPolicy']=payload['commonPolicy']
        if 'defaultStartLine' in payload:
            if payload['defaultStartLine'] not in ('OE','IAM'):raise ValueError('Invalid defaultStartLine')
            updated['defaultStartLine']=payload['defaultStartLine']
        if 'chainOeToIam' in payload:
            if type(payload['chainOeToIam']) is not bool:raise ValueError('Invalid chainOeToIam')
            updated['chainOeToIam']=payload['chainOeToIam']
        if 'overdueHours' in payload:
            oh=payload['overdueHours']
            if type(oh) is not int or not 1<=oh<=168:raise ValueError('Invalid overdueHours')
            updated['overdueHours']=oh
        tmp=self.settings.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(updated,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        tmp.replace(self.settings)
        with self.lock:self.fetched=-1000
        threading.Thread(target=self.refresh,daemon=True).start()
        return self.get_settings()

    def _grind_recorded(self):
        if not self.sources:return {}
        try:
            grind_path=self.sources().get('grind')
            if not grind_path:return {}
            if isinstance(grind_path,str) and grind_path.startswith('https://'):
                from excel_records import ExcelRecords
                meta=ExcelRecords().sharepoint().item_metadata('grind')
                sig=('sp',grind_path,meta.get('etag'),meta.get('modified'))
            else:
                p=Path(grind_path);st=p.stat();sig=(str(p),st.st_size,st.st_mtime_ns)
                try:
                    import live_excel_bridge
                    if live_excel_bridge.active_coauthor_workbook(p):
                        sig=('coauthor',str(p),int(self.clock()//3))
                except Exception:pass
        except (OSError,ValueError,TypeError,AttributeError):return {}
        if sig==self._grind_sig:return self._grind_drawn
        drawn={};ok_sheets=0
        try:
            if self._er is None:
                from excel_records import ExcelRecords
                self._er=ExcelRecords()
            er=self._er
            for sheet,line in (('COMEC OE','OE'),('COMEC IAM','IAM')):
                try:
                    obs=er.read_observations('grind',sheet)
                    ok_sheets+=1
                    for rec in obs.get('records',[]):
                        wo=rec.get('workOrder')
                        if isinstance(wo,str) and re.fullmatch('60[0-9]{7}',wo):
                            lines=drawn.setdefault(wo,[])
                            if line not in lines:lines.append(line)
                except (OSError,ValueError,KeyError):pass
            if ok_sheets>0:
                self._grind_sig=sig;self._grind_drawn=drawn
        except Exception:return self._grind_drawn
        return self._grind_drawn

    def _run_local(self,config,positions):
        now_iso=datetime.fromtimestamp(self.clock(),timezone.utc).isoformat()
        drawn_map=self._grind_recorded()
        chain_oe_to_iam=bool(config.get('chainOeToIam',False))
        default_start_line=config.get('defaultStartLine')
        eligible=[]
        for p in positions or []:
            a=p.get('assignment')
            if not a or p.get('status') not in ('occupied','reserved'):continue
            if p.get('status')=='reserved' and (a.get('automatic') is not True or a.get('instruction',{}).get('status')!='saved'):continue
            wo=a.get('workOrder','');mat=a.get('materialCode','')
            if not re.fullmatch('60[0-9]{7}',wo) or not re.fullmatch('220[0-9]{6}',mat):continue
            stamp=a.get('startedAt') or a.get('placedAt') or '9999'
            eligible.append((stamp,int(p.get('number',99)),p.get('lane','Z'),p,a))
        strategy=config.get('strategy','oldest')
        overdue_sec=int(config.get('overdueHours',4))*3600
        now_ts=self.clock()
        def _age_sec(stamp_str):
            try:return max(0.0,now_ts-datetime.fromisoformat(stamp_str.replace('Z','+00:00')).timestamp())
            except Exception:return 0.0
        if strategy=='finish':
            eligible.sort(key=lambda item:(-float(item[4].get('quantity') or 0),item[0],item[1],item[2]))
        elif strategy=='smallest':
            eligible.sort(key=lambda item:(float(item[4].get('quantity') or 0),item[0],item[1],item[2]))
        elif strategy=='group_model':
            eligible.sort(key=lambda item:(item[0],item[1],item[2]))
            group_order={};grouped=[]
            for item in eligible:
                key=(item[4].get('description') or '').strip().lower() or item[4].get('materialCode','')
                if key not in group_order:group_order[key]=len(group_order)
                grouped.append((group_order[key],item))
            grouped.sort(key=lambda pair:(pair[0],pair[1][0],pair[1][1],pair[1][2]))
            eligible=[pair[1] for pair in grouped]
        elif strategy=='balanced':
            def _bal_key(item):
                age=_age_sec(item[0])
                is_overdue=0 if age>=overdue_sec else 1
                age_band=-int(age//7200)
                qty=-float(item[4].get('quantity') or 0)
                return (is_overdue,age_band,qty,item[0],item[1],item[2])
            eligible.sort(key=_bal_key)
        else:
            eligible.sort(key=lambda item:(item[0],item[1],item[2]))
        seen_wo=set();priorities=[];jobs=[]
        for _,_,_,p,a in eligible:
            wo=a['workOrder']
            if wo in seen_wo:continue
            seen_wo.add(wo)
            desc=str(a.get('description') or '')[:200]
            recorded=drawn_map.get(wo,[])
            if recorded:
                if chain_oe_to_iam and recorded==['OE']:
                    rank=len(jobs)+1
                    jobs.append({'workOrder':wo,'materialCode':a['materialCode'],'description':desc,'state':'waiting','planRank':rank,'recordedLines':recorded,'forceLine':'IAM'})
                    if len(priorities)<3:
                        priorities.append({'rank':len(priorities)+1,'workOrder':wo,'materialCode':a['materialCode'],'description':desc,'urgent':len(priorities)==0})
                    continue
                jobs.append({'workOrder':wo,'materialCode':a['materialCode'],'description':desc,'state':'drawn','planRank':len(jobs)+1,'recordedLines':recorded})
                continue
            rank=len(jobs)+1
            job={'workOrder':wo,'materialCode':a['materialCode'],'description':desc,'state':'waiting','planRank':rank,'recordedLines':[]}
            jobs.append(job)
            if len(priorities)<3:
                priorities.append({'rank':len(priorities)+1,'workOrder':wo,'materialCode':a['materialCode'],'description':desc,'urgent':len(priorities)==0})
        return {'available':True,'complete':True,'health':'idle','strategy':strategy,'checkedAt':now_iso,'generatedAt':now_iso,'localMode':True,'priorities':priorities,'collectionJobs':jobs}

    def refresh(self):
        config=self._config()
        with self.lock:
            if config==self.cached_config and self.clock()-self.fetched<1.0:return
        context=None
        try:
            positions=self.parking()['positions'] if self.parking is not None else None
            observed=self.clock()
            if config is None:
                raw=None
            elif config.get('mode')=='local':
                raw=self._run_local(config,positions)
            else:
                orders=sorted({p['assignment']['workOrder'] for p in positions or [] if p.get('assignment') and re.fullmatch('60[0-9]{7}',p['assignment'].get('workOrder',''))})
                raw=json.loads(json.dumps(self.runner(config|{'workOrders':orders})))
            if self.parking is not None:
                from collection_queues import read_routing
                try:routes=read_routing(config['routingWorkbook']) if config and config.get('routingWorkbook') else {'status':'not-configured','materials':{},'orders':{}}
                except (OSError,ValueError,TypeError,KeyError):routes={'status':'unavailable','materials':{},'orders':{}}
                context=(positions,routes,observed)
        except Exception:raw=None
        with self.lock:self.cached_config=config;self.cached=raw;self.collection_context=context;self.fetched=self.clock()

    def _sources_match(self,raw):
        if raw.get('localMode') is True:return True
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
                    result['collection']={'status':'available'}|build_collection(
                        context[0],
                        raw.get('collectionJobs',[]),
                        context[1],
                        default_line=config.get('defaultStartLine'),
                        common_policy=config.get('commonPolicy','balance'),
                    )
                    result['expiresAt']=min(result['expiresAt'],datetime.fromtimestamp(context[2]+90,timezone.utc).isoformat())
            return result
        except (OSError,ValueError,TypeError,KeyError,RuntimeError):return base|{'status':'unavailable','priorities':[]}
