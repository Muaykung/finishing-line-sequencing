import importlib.util,json,tempfile,threading,unittest,os
from unittest.mock import patch
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
class TvGatewayTests(unittest.TestCase):
 def test_local_worker_reads_bypass_company_proxy(self):
  import tv_server
  url=self.gateway(upstream=lambda path:(200,b'{"positions":[]}'))
  real_request=tv_server.Request
  # Redirect only the fixed API address to this test's ephemeral loopback server.
  def local_request(address,**kwargs):
   self.assertEqual(address,'http://127.0.0.1:4182/api/parking')
   return real_request(url+'/api/parking',**kwargs)
  with patch.dict(os.environ,{'HTTP_PROXY':'http://127.0.0.1:1','http_proxy':'http://127.0.0.1:1','NO_PROXY':'','no_proxy':''}),patch.object(tv_server,'Request',local_request):
   status,data=tv_server.read_worker_api('/api/parking')
  self.assertEqual(status,200);self.assertEqual(json.loads(data),{'positions':[]})

 def test_health_identifies_read_only_service_and_backend_state(self):
  self.assertTrue((ROOT/'tv_server.py').is_file(),'Read-only TV gateway is missing')
  url=self.gateway()
  with urlopen(url+'/tv/health') as r:self.assertEqual(json.load(r),{'service':'trolley-tv','readOnly':True,'backendAvailable':True})

 def gateway(self,client='127.0.0.1',upstream=None):
  import tv_server
  folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);dist=Path(folder.name)
  (dist/'index.html').write_text('<html><head></head><body>Trolley Studio</body></html>')
  (dist/'assets').mkdir();(dist/'assets/app.js').write_text('console.log("ok")')
  server=tv_server.create_server('127.0.0.1',0,dist,{'127.0.0.1'},upstream or (lambda path:(200,b'{"database":"available"}')))
  server.client_allowed=lambda ip:ip==client
  worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  self.addCleanup(lambda:(server.shutdown(),server.server_close(),worker.join(timeout=2)))
  return f'http://127.0.0.1:{server.server_port}'

 def test_methods_and_unapproved_clients_are_denied(self):
  if not (ROOT/'tv_server.py').exists():self.skipTest('Feature not implemented')
  url=self.gateway()
  for method in ['POST','PUT','DELETE','PATCH','OPTIONS','HEAD']:
   with self.subTest(method=method),self.assertRaises(HTTPError) as e:urlopen(Request(url+'/api/placements/reserve',method=method))
   self.assertEqual(e.exception.code,405)
  denied=self.gateway(client='192.168.1.99')
  with self.assertRaises(HTTPError) as e:urlopen(denied+'/api/parking')
  self.assertEqual(e.exception.code,403)

 def test_assets_bootstrap_and_narrow_get_proxy(self):
  if not (ROOT/'tv_server.py').exists():self.skipTest('Feature not implemented')
  seen=[];url=self.gateway(upstream=lambda path:(seen.append(path) or (200,b'{"positions":[]}')))
  with urlopen(url+'/') as r:self.assertIn(b'/tv/client.js',r.read())
  with urlopen(url+'/assets/app.js') as r:self.assertIn(b'console.log',r.read())
  with urlopen(url+'/api/parking') as r:self.assertEqual(r.status,200)
  self.assertEqual(seen,['/api/parking'])
  for path in ['/../requirements.txt','/%2e%2e/requirements.txt','/api/placements/reserve','/api/parking?target=http://example.com','/api/unknown','/output/excel-sources.json','//example.com/']:
   with self.subTest(path=path),self.assertRaises(HTTPError):urlopen(url+path)

 def test_upstream_outage_and_non_json_do_not_expose_details(self):
  if not (ROOT/'tv_server.py').exists():self.skipTest('Feature not implemented')
  def offline(path):raise OSError('private-path-do-not-disclose')
  for upstream in [offline,lambda path:(200,b'<html>private-path-do-not-disclose</html>')]:
   url=self.gateway(upstream=upstream)
   with self.assertRaises(HTTPError) as e:urlopen(url+'/api/parking')
   self.assertEqual(e.exception.code,503);self.assertNotIn(b'private-path',e.exception.read())

 def test_private_network_configuration_is_explicit(self):
  if not (ROOT/'tv_server.py').exists():self.skipTest('Feature not implemented')
  from tv_server import validate_config
  self.assertEqual(validate_config({'bind':'127.0.0.1','port':4185,'clients':[]})['bind'],'127.0.0.1')
  for config in [{'bind':'0.0.0.0','port':4185,'clients':[]},{'bind':'192.168.1.3','port':4185,'clients':[]},{'bind':'192.168.1.3','port':4182,'clients':['192.168.1.4']},{'bind':'192.168.1.3','port':4185,'clients':['8.8.8.8']}]:
   with self.subTest(config=config),self.assertRaises(ValueError):validate_config(config)

 def test_browser_cross_site_and_unknown_host_requests_are_rejected(self):
  url=self.gateway()
  for headers in [{'Host':'outside.example'},{'Sec-Fetch-Site':'cross-site'}]:
   with self.subTest(headers=headers),self.assertRaises(HTTPError) as e:urlopen(Request(url+'/api/parking',headers=headers))
   self.assertEqual(e.exception.code,403)

if __name__=='__main__':unittest.main()
