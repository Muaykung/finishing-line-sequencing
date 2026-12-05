"""Opt-in read-only TV gateway. SQL and the worker API remain loopback-only."""
import argparse,ipaddress,json,mimetypes,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,urlencode,unquote
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parent
LIMIT=4*1024*1024
def private_ipv4(value):
    try:ip=ipaddress.IPv4Address(value)
    except (ValueError,TypeError):raise ValueError('Use an explicit private IPv4 address')
    if not any(ip in ipaddress.IPv4Network(net) for net in ['127.0.0.0/8','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):raise ValueError('Use a loopback or company private IPv4 address')
    return str(ip)
def validate_config(value):
    if not isinstance(value,dict) or set(value)!={'bind','port','clients'}:raise ValueError('Expected bind, port and clients')
    bind=private_ipv4(value['bind']);port=value['port'];clients=value['clients']
    if type(port) is not int or not 1024<=port<=65535 or port in (4180,4182):raise ValueError('Choose a separate TV port, normally 4185')
    if not isinstance(clients,list) or len(clients)>10:raise ValueError('Specify up to ten TV client IPv4 addresses')
    clients=list(dict.fromkeys(private_ipv4(ip) for ip in clients))
    if not ipaddress.ip_address(bind).is_loopback and not clients:raise ValueError('LAN binding requires an explicit mini-PC address')
    return {'bind':bind,'port':port,'clients':clients}
def load_config(path):
    if not path.exists():return {'bind':'127.0.0.1','port':4185,'clients':[]}
    return validate_config(json.loads(path.read_text(encoding='utf-8-sig')))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def read_worker_api(path):
    request=Request('http://127.0.0.1:4182'+path,headers={'Accept':'application/json'})
    opener=build_opener(ProxyHandler({}),NoRedirect)
    try:
        with opener.open(request,timeout=8) as response:return response.status,response.read(LIMIT+1)
    except HTTPError as error:return error.code,error.read(LIMIT+1)

def api_route(path,query):
    keys={
        '/api/health':set(),'/api/parking':set(),'/api/excel-writeback':set(),'/api/finishing':set(),
        '/api/placements':set(),'/api/incoming':{'before'},'/api/releases':{'before'},
        '/api/excel/sources':set(),'/api/excel/records':{'source','sheet'},'/api/reviews':{'source','before','scope'},
    }.get(path)
    if keys is None and (re.fullmatch(r'/api/parking/[AB](?:[1-9]|1\d|2[0-5])/history',path) or re.fullmatch(r'/api/reviews/[1-9]\d{0,17}',path)):keys={'before'}
    if keys is None:raise ValueError('Route not available on TV')
    values=parse_qs(query,keep_blank_values=True)
    if set(values)-keys or any(len(v)!=1 for v in values.values()):raise ValueError('Invalid query')
    if 'before' in values and (not re.fullmatch(r'[1-9]\d{0,17}',values['before'][0])):raise ValueError('Invalid cursor')
    if 'source' in values and values['source'][0] not in ('station1','paint','grind','packing'):raise ValueError('Invalid source')
    if 'scope' in values and values['scope'][0] not in ('live','history','all'):raise ValueError('Invalid review scope')
    if 'sheet' in values and (not 0<len(values['sheet'][0])<=80 or any(ord(c)<32 for c in values['sheet'][0])):raise ValueError('Invalid sheet')
    if path=='/api/excel/records' and set(values)!={'source','sheet'}:raise ValueError('Choose source and sheet')
    return path+('?' + urlencode({k:v[0] for k,v in values.items()}) if values else '')

class TvHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data,mime='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(data)
    def deny_write(self):self.send(405,{'error':'TV display is read-only. Use the worker PC for changes.'})
    do_POST=do_PUT=do_DELETE=do_PATCH=do_OPTIONS=do_HEAD=deny_write
    def do_GET(self):
        if not self.server.client_allowed(self.client_address[0]) or self.headers.get('Sec-Fetch-Site')=='cross-site':return self.send(403,{'error':'This PC is not an allowed TV client'})
        try:
            host=urlsplit('//'+self.headers.get('Host','')).hostname
            if host not in self.server.hosts:return self.send(403,{'error':'Invalid TV host'})
            url=urlsplit(self.path);path=unquote(url.path)
            if path.startswith('/api/') or path=='/tv/health':
                route=api_route('/api/health' if path=='/tv/health' else path,url.query)
                status,data=self.server.upstream(route)
                if len(data)>LIMIT:raise RuntimeError('Response too large')
                try:value=json.loads(data)
                except (ValueError,UnicodeError):raise RuntimeError('Invalid worker response')
                if not isinstance(value,(dict,list)):raise RuntimeError('Invalid API response')
                if path=='/tv/health':
                    available=status==200 and isinstance(value,dict) and value.get('database')=='available'
                    return self.send(200 if available else 503,{'service':'trolley-tv','readOnly':True,'backendAvailable':available})
                if status!=200:return self.send(503,{'error':'Worker data is unavailable. Refresh will retry.'})
                return self.send(200,data)
            if url.query and set(parse_qs(url.query))-{'lang'}:return self.send(400,{'error':'Invalid page query'})
            if path=='/tv/client.js':return self.send(200,(ROOT/'tv-client.js').read_bytes(),'application/javascript; charset=utf-8')
            relative='index.html' if path=='/' else path.lstrip('/')
            if relative!='index.html' and not (relative.startswith('assets/') or relative=='favicon.svg'):return self.send(404,{'error':'Not found'})
            target=(self.server.dist/relative).resolve()
            if not target.is_relative_to(self.server.dist) or not target.is_file() or target.suffix.lower() not in ('.html','.js','.css','.svg','.ttf','.png','.ico','.woff2'):return self.send(404,{'error':'Not found'})
            data=target.read_bytes()
            if relative=='index.html':data=data.replace(b'<head>',b'<head><script src="/tv/client.js"></script>',1)
            return self.send(200,data,mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
        except (ValueError,TypeError):return self.send(400,{'error':'Invalid TV request'})
        except (OSError,RuntimeError,TimeoutError):return self.send(503,{'error':'TV data is unavailable; the worker PC may still be starting.'})

def create_server(bind,port,dist,clients,upstream=read_worker_api):
    server=ThreadingHTTPServer((bind,port),TvHandler);server.daemon_threads=True
    server.dist=Path(dist).resolve();server.upstream=upstream
    allowed=set(clients)|{'127.0.0.1',bind};server.client_allowed=lambda ip:ip in allowed
    server.hosts={bind,'127.0.0.1','localhost'}
    return server

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--configure',action='store_true');parser.add_argument('--bind',default='127.0.0.1');parser.add_argument('--client',action='append',default=[]);parser.add_argument('--port',type=int,default=4185);parser.add_argument('--dist',default='demo-3d/dist')
    args=parser.parse_args();path=ROOT/'output/tv-host.json'
    if args.configure:
        value=validate_config({'bind':args.bind,'port':args.port,'clients':args.client});path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(value,indent=2),encoding='utf-8');print('Saved private TV settings. No listener or firewall change was made.');return
    config=load_config(path);dist=(ROOT/args.dist).resolve()
    if not (dist/'index.html').is_file():raise RuntimeError(f'Build the website first: {dist}')
    server=create_server(config['bind'],config['port'],dist,config['clients'])
    print(f"TV display: http://{config['bind']}:{config['port']}/?lang=th (read-only)",flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
