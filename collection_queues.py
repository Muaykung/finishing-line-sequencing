"""Read explicit Excel routing and join ranked work to recorded cart assignments."""
import hashlib,io,json,re,threading,zipfile
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as E
from excel_records import TAG,NS,part_name

_ROUTING_LOCK=threading.Lock()
_ROUTING_CACHE={}
_STICKY_LOCK=threading.Lock()
_STICKY_PATH=Path(__file__).resolve().parent/'output/sticky-common-lines.json'
_STICKY_LINES=None


def _load_sticky():
    global _STICKY_LINES
    if _STICKY_LINES is not None:return _STICKY_LINES
    try:
        data=json.loads(_STICKY_PATH.read_text(encoding='utf-8'))
        _STICKY_LINES={str(k):v for k,v in data.items() if v in ('OE','IAM')} if isinstance(data,dict) else {}
    except (OSError,ValueError,TypeError):
        _STICKY_LINES={}
    return _STICKY_LINES


def _save_sticky(mapping):
    try:
        _STICKY_PATH.parent.mkdir(parents=True,exist_ok=True)
        tmp=_STICKY_PATH.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(mapping,indent=2),encoding='utf-8')
        tmp.replace(_STICKY_PATH)
    except OSError:
        pass


def _identifier(cell,pattern):
    kind,value=cell
    if kind=='number':
        try:
            number=Decimal(value)
            if not number.is_finite() or number!=number.to_integral_value():return None
            value=format(number,'f').split('.')[0]
        except InvalidOperation:return None
    value=value.strip()
    return value if re.fullmatch(pattern,value) else None


def read_routing(path):
    try:
        resolved=Path(path);st=resolved.stat()
        cache_key=(str(resolved),st.st_size,st.st_mtime_ns)
        with _ROUTING_LOCK:
            cached=_ROUTING_CACHE.get(cache_key)
            if cached is not None:return cached
        result=_read_routing(resolved)
        with _ROUTING_LOCK:
            _ROUTING_CACHE.clear()
            _ROUTING_CACHE[cache_key]=result
        return result
    except (zipfile.BadZipFile,E.ParseError,KeyError,IndexError,UnicodeError) as error:raise ValueError('Invalid routing workbook') from error


def _read_routing(path):
    path=Path(path);before=path.stat()
    if before.st_size>100*1024*1024:raise ValueError('Routing workbook too large')
    data=path.read_bytes();after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise OSError('Routing source changed')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if any(info.file_size>120*1024*1024 for info in archive.infolist()):raise ValueError('Routing worksheet too large')
        strings=[]
        if 'xl/sharedStrings.xml' in archive.namelist():strings=[''.join(t.text or '' for t in s.iter(TAG+'t')) for s in E.fromstring(archive.read('xl/sharedStrings.xml'))]
        relationships={r.get('Id'):r.get('Target') for r in E.fromstring(archive.read('xl/_rels/workbook.xml.rels')) if r.get('TargetMode')!='External'}
        sheets={s.get('name'):part_name(relationships[s.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')]) for s in E.fromstring(archive.read('xl/workbook.xml')).findall('s:sheets/s:sheet',NS)}
        def rows(name,columns):
            if name not in sheets:return
            for _,node in E.iterparse(io.BytesIO(archive.read(sheets[name])),events=('end',)):
                if node.tag!=TAG+'row':continue
                number=int(node.get('r','0'))
                if number>100000:raise ValueError('Routing row limit exceeded')
                values={}
                for cell in node:
                    ref=cell.get('r','');column=re.sub('[0-9]','',ref)
                    if column not in columns:continue
                    value_node=cell.find(TAG+'v');value=(value_node.text or '') if value_node is not None else ''
                    kind=cell.get('t','n')
                    if kind=='s':value=strings[int(value)] if value else '';kind='text'
                    elif kind=='inlineStr':value=''.join(t.text or '' for t in cell.iter(TAG+'t'));kind='text'
                    else:kind='number' if kind=='n' else 'text'
                    values[column]=(kind,value)
                yield number,values
                node.clear()
        material_sheet='process' if 'process' in sheets else (next(iter(sheets)) if sheets else None)
        material_cols={'A','D'} if material_sheet=='process' else {'A','B','C','D'}
        material_rows=list(rows(material_sheet,material_cols)) if material_sheet else []
        order_rows=list(rows('CalSheet',{'A','I','AA'}))
    norm=lambda v:re.sub('[^a-z0-9]','',v.lower())
    if not material_rows or norm(material_rows[0][1].get('A',('',''))[1])!='materialnumber':raise ValueError('Routing headers do not match')
    header_row=material_rows[0][1]
    line_col=None
    for candidate in ('D','C','B'):
        if norm(header_row.get(candidate,('',''))[1]) in ('grindingline','line'):
            line_col=candidate;break
    if not line_col:raise ValueError('Routing headers do not match')
    grouped=defaultdict(list)
    for row,values in material_rows[1:]:
        material=_identifier(values.get('A',('text','')),'220[0-9]{6}')
        if material:grouped[material].append((values.get(line_col,('',''))[1].strip().upper(),row))
    materials={}
    for material,entries in grouped.items():
        options={v for v,_ in entries};line=next(iter(options)) if len(options)==1 and options<={'OE','IAM'} else None
        route_group=line if line else ('COMMON' if options=={'COMMON'} else 'UNKNOWN')
        materials[material]={'line':line,'routeGroup':route_group,'reason':'material-route' if line else 'common-route' if options=={'COMMON'} else 'line-not-specified' if options=={''} else 'conflicting-route','source':f'{material_sheet}!{line_col}{entries[0][1]}'}
    orders={};grouped=defaultdict(list)
    if order_rows and all(norm(order_rows[0][1].get(col,('',''))[1])==header for col,header in [('A','wo'),('I','sap'),('AA','helper')]):
        for row,values in order_rows[1:]:
            wo=_identifier(values.get('A',('text','')),'60[0-9]{7}');material=_identifier(values.get('I',('text','')),'220[0-9]{6}')
            line=values.get('AA',('',''))[1].strip().upper()
            if wo and material:grouped[wo].append((material,line,row))
        for wo,entries in grouped.items():
            options={(m,line) for m,line,_ in entries};material,line=next(iter(options))
            accepted=len(options)==1 and line in ('OE','IAM')
            reason='order-route' if accepted else 'conflicting-route' if len(options)>1 else 'common-route' if line=='COMMON' else 'line-not-specified'
            orders[wo]={'materialCode':material,'line':line if accepted else None,'reason':reason,'source':'CalSheet!AA'+str(entries[0][2])}
    return {'status':'available','materials':materials,'orders':orders,'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'savedAt':datetime.fromtimestamp(before.st_mtime,timezone.utc).isoformat()}


def _route(routes,wo,material):
    base=routes.get('materials',{}).get(material,{})
    base_group=base.get('routeGroup') or (base.get('line') if base.get('line') in ('OE','IAM') else ('COMMON' if base.get('reason')=='common-route' else 'UNKNOWN'))
    order=routes.get('orders',{}).get(wo)
    if order:
        if order.get('materialCode')!=material:return None,'order-material-conflict',None,'UNKNOWN'
        if order.get('line') not in ('OE','IAM'):return None,order.get('reason','conflicting-route'),order.get('source'),base_group
        if base.get('line') in ('OE','IAM') and base['line']!=order['line']:return None,'conflicting-route',None,'UNKNOWN'
        return order['line'],order.get('reason','order-route'),order.get('source'),order['line']
    if not base:
        return None,'unknown-material',None,'UNKNOWN'
    return base.get('line') if base.get('line') in ('OE','IAM') else None,base.get('reason','line-not-specified'),base.get('source'),base_group


def build_collection(positions,jobs,routes,default_line=None,common_policy='balance'):
    if not isinstance(jobs,list) or len(jobs)>60 or not isinstance(positions,list) or len(positions)>60:raise ValueError('Collection limit exceeded')
    indexed={};duplicates=set()
    for job in jobs:
        if not isinstance(job,dict):raise ValueError('Invalid source job')
        wo=job.get('workOrder')
        if wo in indexed:duplicates.add(wo)
        indexed[wo]=job
    items=[];blocked=[];seen=set()
    for position in positions:
        assignment=position.get('assignment')
        if not assignment or position.get('status') not in ('occupied','reserved'):continue
        if position.get('status')=='reserved' and (assignment.get('automatic') is not True or assignment.get('instruction',{}).get('status')!='saved'):continue
        if not re.fullmatch(r'(?:A(?:[1-9]|1[0-9]|20)|[BC](?:[1-9]|1[0-6]))',position.get('id','')):raise ValueError('Invalid position')
        identity=assignment.get('id')
        if not isinstance(identity,str) or identity in seen:raise ValueError('Duplicate assignment')
        seen.add(identity);wo=assignment.get('workOrder');material=assignment.get('materialCode')
        if not isinstance(wo,str) or not re.fullmatch('60[0-9]{7}',wo) or not isinstance(material,str) or not re.fullmatch('220[0-9]{6}',material):continue
        quantity=assignment.get('quantity');unit=assignment.get('unit')
        try:
            amount=Decimal(quantity)
            if not amount.is_finite() or amount<=0 or unit not in ('sets','pcs'):raise ValueError('Invalid load')
        except (InvalidOperation,TypeError):raise ValueError('Invalid quantity')
        base={'assignmentId':identity,'positionId':position['id'],'workOrder':wo,'materialCode':material,
            'description':str(assignment.get('description') or '')[:200],'quantity':quantity,'unit':unit,
            'locationBasis':'confirmed' if position['status']=='occupied' else 'assigned'}
        job=indexed.get(wo);reason=None
        if wo in duplicates:reason='review'
        elif not job:reason='missing'
        elif job.get('state')!='waiting':reason=job.get('state') if job.get('state') in ('drawn','finished','held','review','missing') else 'review'
        elif job.get('materialCode')!=material:reason='material-mismatch'
        elif type(job.get('planRank')) is not int or job['planRank']<1:reason='review'
        if reason:
            lines=[v for v in (job or {}).get('recordedLines',[]) if v in ('OE','IAM')]
            blocked.append(base|{'reason':reason,'recordedLines':lines});continue
        if job.get('forceLine') in ('OE','IAM'):
            line=job['forceLine'];route_group=line
            if job.get('recordedLines')==['OE'] and line=='IAM':
                route_reason='oe-to-iam';route_source='03!COMEC OE'
            else:
                route_reason='default-line';route_source='flow'
        else:
            line,route_reason,route_source,route_group=_route(routes,wo,material)
            if assignment.get('targetLine') in ('OE','IAM'):
                line=assignment['targetLine'];route_reason='manual-line';route_source='floor'
            elif line not in ('OE','IAM') and route_group not in ('COMMON','UNKNOWN') and default_line in ('OE','IAM'):
                line=default_line
                if route_reason not in ('unknown-material','conflicting-route'):
                    route_reason='default-line'
                route_source=route_source or 'default'
        extra={'recordedLines':[v for v in job.get('recordedLines',[]) if v in ('OE','IAM')]} if job.get('recordedLines') else {}
        items.append(base|{'line':line,'routeGroup':route_group,'routingReason':route_reason,'routingSource':route_source,'planRank':job['planRank']}|extra)
    items.sort(key=lambda item:(item['planRank'],int(item['positionId'][1:]),item['positionId'][0]))
    if common_policy in ('OE','IAM'):
        for item in items:
            if item.get('line') not in ('OE','IAM') and item.get('routeGroup') in ('COMMON','UNKNOWN'):
                item['line']=common_policy
    else:
        with _STICKY_LOCK:
            sticky=_load_sticky()
            changed=False
            # Pass 1: preserve existing sticky line for already-queued Common/UNKNOWN carts so they never jump lines
            for item in items:
                if item.get('line') in ('OE','IAM'):continue
                if item.get('routeGroup') in ('COMMON','UNKNOWN'):
                    prev_line=sticky.get(item['assignmentId'])
                    if prev_line in ('OE','IAM'):
                        item['line']=prev_line
            oe_count=sum(1 for item in items if item.get('line')=='OE')
            iam_count=sum(1 for item in items if item.get('line')=='IAM')
            # Pass 2: assign brand-new Common/UNKNOWN carts to match their physical zone (A->OE, B/C->IAM)
            for item in items:
                if item.get('line') in ('OE','IAM'):continue
                if item.get('routeGroup') in ('COMMON','UNKNOWN'):
                    lane_ch=(item.get('positionId') or '')[:1]
                    if lane_ch=='A':chosen='OE'
                    elif lane_ch in ('B','C'):chosen='IAM'
                    else:chosen='OE' if oe_count<=iam_count else 'IAM'
                    item['line']=chosen
                    sticky[item['assignmentId']]=chosen
                    changed=True
                    if chosen=='OE':oe_count+=1
                    else:iam_count+=1
            # Prune sticky entries for assignments no longer active in this collection
            active_ids={item['assignmentId'] for item in items}
            for stale_id in [k for k in sticky if k not in active_ids]:
                del sticky[stale_id]
                changed=True
            if changed:
                _save_sticky(sticky)
    for number,item in enumerate(items,1):item['collectionRank']=number
    return {'schema':1,'items':items,'blocked':blocked,'routingStatus':routes.get('status','unavailable'),
        'routingFile':routes.get('file'),'routingSavedAt':routes.get('savedAt')}
