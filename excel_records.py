"""Read saved XLSX values only. Never invokes Excel, recalculates, or writes a workbook.

This is a historical record reader, not a scan-event importer. Reading a row has
no effect on SQL positions, assignments or availability.
"""
import ctypes,hashlib,json,os,posixpath,re,threading
from collections import Counter,deque
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile,BadZipFile
from xml.etree import ElementTree as E

NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
TAG='{'+NS['s']+'}'
PROFILES={
 'station1':{'label':'Station 1 · Moulding','sheets':{'Scan Mould':('E','C','F','D')}},
 'grind':{'label':'Grind · Reference only','sheets':{'COMEC IAM':('E',None,'D','F'),'COMEC OE':('E',None,'D','F')}},
 'paint':{'label':'Station 2 · Paint','sheets':{'PAINT IAM':('D','E','F','G'),'PAINT OE':('D','E','F','G')}},
 'packing':{'label':'Packing · Reference only','sheets':{'2026':('D','E','F','G')}}
}
def _read_bytes_shared(path,limit):
 try:
  with path.open('rb') as handle:return handle.read(limit+1)
 except PermissionError:
  if os.name!='nt':raise
  import msvcrt
  from ctypes import wintypes
  kernel=ctypes.WinDLL('kernel32',use_last_error=True)
  kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
  kernel.CreateFileW.restype=wintypes.HANDLE
  handle=kernel.CreateFileW(str(path),0x80000000,7,None,3,0x80,None)
  if handle==ctypes.c_void_p(-1).value:raise PermissionError(f'Cannot read {path.name}')
  fd=msvcrt.open_osfhandle(handle,os.O_RDONLY)
  with os.fdopen(fd,'rb') as stream:return stream.read(limit+1)
def stamp(value):return datetime.fromtimestamp(value,timezone.utc).isoformat()
def part_name(target):
 part=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
 if not part.startswith('xl/') or '..' in part.split('/'):raise ValueError('Invalid workbook relationship')
 return part

class ExcelRecords:
 def __init__(self,config_path=None,graph_client=None):
  self.config_path=Path(config_path or Path(__file__).resolve().parent/'output'/'excel-sources.json')
  self._cache={};self._cache_lock=threading.Lock()
  self._graph_client=graph_client
 def active_graph_client(self):
  if self._graph_client is not None:return self._graph_client if self._graph_client.enabled() else None
  if self.config_path!=Path(__file__).resolve().parent/'output'/'excel-sources.json':return None
  try:
   from sharepoint_graph import SharePointGraphClient
   client=SharePointGraphClient()
   if client.enabled():
    self._graph_client=client
    return client
  except Exception:pass
  return None
 def configuration(self):
  if not self.config_path.exists():return {}
  value=json.loads(self.config_path.read_text(encoding='utf-8-sig'))
  if not isinstance(value,dict) or set(value)-set(PROFILES):raise ValueError('Invalid source configuration')
  if any(not isinstance(p,str) or not Path(p).is_absolute() or Path(p).suffix.lower()!='.xlsx' for p in value.values()):raise ValueError('Invalid workbook configuration')
  return value
 def sources(self):
  sources=[]
  for key,name in self.configuration().items():
   p=Path(name)
   try:modified=stamp(p.stat().st_mtime);available=True
   except OSError:modified=None;available=False
   sources.append({'id':key,'label':PROFILES[key]['label'],'filename':p.name,'sheets':list(PROFILES[key]['sheets']),'available':available,'fileModifiedAt':modified})
  return {'sources':sources,'readOnly':True,'historicalOnly':True}
 def read(self,source,sheet):return self._read(source,sheet)
 def read_observations(self,source='station1',sheet='Scan Mould'):return self._read(source,sheet,observations=True)
 def _read(self,source,sheet,observations=False):
  snapshot_started=datetime.now(timezone.utc).isoformat()
  graph=self.active_graph_client()
  if graph is not None and graph.file_spec(source) is not None:
   return graph.read_observations(source,sheet,observations=observations)
  config=self.configuration()
  if source not in config or sheet not in PROFILES[source]['sheets']:raise ValueError('Choose a configured source and sheet')
  path=Path(config[source])
  cache_slot=(source,sheet,bool(observations))
  with self._cache_lock:
   cached=self._cache.get(cache_slot)
  if cached is not None:
   try:
    import live_excel_bridge
    if live_excel_bridge.active_coauthor_workbook(path) is not None:
     base={**cached[1],'snapshotStartedAt':snapshot_started,'readAt':datetime.now(timezone.utc).isoformat()}
     return live_excel_bridge.overlay_live_tail(base,source,sheet,path,observations=observations)
   except Exception:pass
  before=path.stat()
  if before.st_size>100*1024*1024:raise ValueError('Workbook exceeds the read limit')
  fingerprint=(str(path),before.st_size,before.st_mtime_ns)
  if cached is not None and cached[0]==fingerprint:
   base={**cached[1],'snapshotStartedAt':snapshot_started,'readAt':datetime.now(timezone.utc).isoformat()}
   try:
    import live_excel_bridge
    return live_excel_bridge.overlay_live_tail(base,source,sheet,path,observations=observations)
   except Exception:return base
  data=_read_bytes_shared(path,100*1024*1024)
  if len(data)!=before.st_size:raise OSError('Workbook changed while reading')
  try:result=self.parse(data,source,sheet,observations=observations)
  except (BadZipFile,E.ParseError,KeyError,IndexError) as error:raise ValueError('Saved workbook could not be read') from error
  after=path.stat()
  if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise OSError('Workbook changed while reading; retry')
  payload={**result,'sourceId':source,'sheet':sheet,'filename':path.name,'sha256':hashlib.sha256(data).hexdigest(),'snapshotStartedAt':snapshot_started,'readAt':datetime.now(timezone.utc).isoformat(),'fileModifiedAt':stamp(after.st_mtime),'readOnly':True,'historicalOnly':True}
  with self._cache_lock:
   self._cache[cache_slot]=(fingerprint,payload)
  try:
   import live_excel_bridge
   return live_excel_bridge.overlay_live_tail(payload,source,sheet,path,observations=observations)
  except Exception:return payload
 def parse(self,data,source,sheet,observations=False):
  recent=[] if observations else deque(maxlen=100);counts=Counter();invalid=0;total=0
  order_col,material_col,description_col,quantity_col=PROFILES[source]['sheets'][sheet]
  with ZipFile(BytesIO(data)) as z:
   if len(z.infolist())>4000 or sum(p.file_size for p in z.infolist())>1024*1024*1024:raise ValueError('Workbook is too large')
   def xml(part,limit):
    if z.getinfo(part).file_size>limit:raise ValueError('Workbook component is too large')
    return E.fromstring(z.read(part))
   strings=[]
   if 'xl/sharedStrings.xml' in z.namelist():strings=[''.join(t.text or '' for t in item.iter(TAG+'t')) for item in xml('xl/sharedStrings.xml',64*1024*1024)]
   rels={r.get('Id'):r.get('Target') for r in xml('xl/_rels/workbook.xml.rels',1024*1024) if r.get('TargetMode')!='External'}
   book=xml('xl/workbook.xml',1024*1024)
   chosen=next((s for s in book.findall('s:sheets/s:sheet',NS) if s.get('name')==sheet),None)
   if chosen is None:raise ValueError('Expected sheet is missing')
   part=part_name(rels[chosen.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')])
   if z.getinfo(part).file_size>256*1024*1024:raise ValueError('Worksheet exceeds the read limit')
   shared_formulas={}
   with z.open(part) as handle:
    parser=E.iterparse(handle,events=('start','end'));_,root=next(parser)
    for event,row in parser:
     if event!='end' or row.tag!=TAG+'row':continue
     number=int(row.get('r','0'));values={};source_cells={c:{'type':'blank','value':'','formula':None} for c in 'ABCDEFGHIJKL'};position_cell={'value':'','formula':None}
     for cell in row:
      column=re.sub('[0-9]','',cell.get('r',''));kind=cell.get('t');v=cell.find('s:v',NS);value=v.text if v is not None else None
      if kind=='s' and value is not None:value=strings[int(value)]
      elif kind=='inlineStr':value=''.join(t.text or '' for t in cell.findall('.//s:t',NS))
      elif kind=='e':value=None
      if observations and column=='M':
       formula=cell.find('s:f',NS)
       position_cell={'value':value or '', 'formula':(formula.text or '') if formula is not None else None}
      if observations and column in source_cells:
       formula=cell.find('s:f',NS)
       source_cells[column]={'type':'number' if kind in (None,'n') and value is not None else 'blank' if value is None else 'text','value':value or '', 'formula':formula.text if formula is not None else None}
       if formula is not None and formula.get('t')=='shared':
        shared_id=formula.get('si')
        if formula.text:shared_formulas[shared_id]={'base':cell.get('r'),'formula':formula.text}
        source_cells[column]['shared']=shared_formulas.get(shared_id,{'base':'','formula':''})
      if value is not None:values[column]=value.strip()
     order=values.get(order_col,'')
     if number>1 and re.fullmatch(r'60[0-9]{7}',order):
      raw_quantity=values.get(quantity_col,'')
      try:
       quantity=Decimal(raw_quantity)
       valid=quantity.is_finite() and 0<quantity<Decimal('1000000000000000') and quantity==quantity.quantize(Decimal('.001'))
      except InvalidOperation:valid=False
      if valid:
       record={'row':number,'workOrder':order,'materialCode':values.get(material_col) if material_col else None,'description':values.get(description_col) or None,'quantity':format(quantity.normalize(),'f'),'unit':'sets'}
       if observations:record['sourceCells']=source_cells;record['positionCell']=position_cell
       recent.append(record);counts[order]+=1;total+=1
      else:
       invalid+=1
       if observations:recent.append({'row':number,'workOrder':order,'materialCode':values.get(material_col) if material_col else None,'description':values.get(description_col) or None,'quantity':raw_quantity,'unit':'sets'})
     elif number>1 and observations and any(values.get(c,'') not in ('','0','0.0') for c in (order_col,material_col,description_col,quantity_col) if c):
      # Preserve historical partial rows even before their order is entered.
      recent.append({'row':number,'workOrder':order,'materialCode':values.get(material_col) if material_col else None,'description':values.get(description_col) or None,'quantity':values.get(quantity_col,''),'unit':'sets'})
     row.clear();root.clear()
  records=[{**r,'occurrences':counts[r['workOrder']]} for r in reversed(recent)]
  return {'records':records,'totalValidRows':total,'invalidRows':invalid,'duplicateWorkOrders':sum(n>1 for n in counts.values()),'limit':None if observations else 100}
