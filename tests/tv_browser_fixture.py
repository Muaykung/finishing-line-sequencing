"""Synthetic loopback fixture for browser tests. No SQL, Excel or live API access."""
import json,sys
from urllib.parse import urlsplit
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tv_server import create_server,TvHandler
positions=[{'id':lane+str(n),'lane':lane,'number':n,'status':'needs-check','version':0,'lastConfirmedAt':None,'assignment':None} for n in range(1,26) for lane in 'AB']
positions[0].update(status='occupied',version=1,assignment={'id':'11111111-1111-4111-8111-111111111111','loadId':'22222222-2222-4222-8222-222222222222','status':'occupied','workOrder':'TV-TEST-001','materialCode':'TEST-MATERIAL','description':'SET DB1728 GCT','quantity':'60','unit':'sets','placedAt':'2026-11-16T01:00:00Z'})
state={'offline':False}
stamp='2026-11-16T01:00:00Z'
record={'row':2,'workOrder':'601234567','materialCode':'TEST-MATERIAL','description':'SET DB1728 GCT','quantity':'60','unit':'sets'}
def upstream(path):
    if state['offline']:raise OSError('Synthetic outage')
    data={
      '/api/health':{'database':'available'},
      '/api/parking':{'storage':'sqlserver','positions':positions,'capabilities':{'initialCheck':True},'warning':'Synthetic TV test only — no live factory data'},
      '/api/excel-writeback':{'enabled':False,'pending':0,'review':0,'saved':0},
      '/api/placements':{'storage':'sqlserver','sourceReady':False,'availablePositions':[],'reservations':[]},
      '/api/incoming':{'storage':'sqlserver','source':'station1','sheet':'Scan Mould','status':'monitoring','counts':{'pending':1,'review':0},'items':[{'id':1,'kind':'pending','reason':'Synthetic incoming row','observedAt':stamp,'record':record}],'placementEnabled':True},
      '/api/releases':{'storage':'sqlserver','source':'paint','sheet':'PAINT IAM','status':'monitoring','releaseEnabled':True,'items':[{'id':1,'observedAt':stamp,'record':record,'match':{'status':'matched','reason':'Synthetic match','assignmentId':positions[0]['assignment']['id'],'positionId':'A1','version':1}}]},
      '/api/excel/sources':{'sources':[{'id':'station1','label':'Station 1','sheets':['Scan Mould']}]},
      '/api/excel/records':{'readOnly':True,'historicalOnly':True,'sourceId':'station1','sheet':'Scan Mould','filename':'synthetic.xlsx','records':[record],'readAt':stamp,'fileModifiedAt':stamp,'totalValidRows':1,'invalidRows':0},
    }.get(urlsplit(path).path,{})
    return 200,json.dumps(data).encode()
class FixtureHandler(TvHandler):
    def do_GET(self):
        if self.path in ['/fixture/offline','/fixture/online']:
            state['offline']=self.path.endswith('offline');return self.send(200,{'ok':True})
        return super().do_GET()
server=create_server('127.0.0.1',0,ROOT/'demo-3d/dist',{'127.0.0.1'},upstream)
server.RequestHandlerClass=FixtureHandler
print(json.dumps({'url':f'http://127.0.0.1:{server.server_port}'}),flush=True)
server.serve_forever()
