import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from excel_records import ExcelRecords

NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
def fixture(path,sheet='Scan Mould',rows=None):
 rows=rows or [(2,'601234567','60'),(3,'601234567','12'),(4,'601111111','0')]
 xml=''.join(f'<row r="{n}"><c r="C{n}" t="inlineStr"><is><t>220TEST</t></is></c><c r="D{n}"><v>{qty}</v></c><c r="E{n}"><v>{order}</v></c><c r="F{n}" t="inlineStr"><is><t>Test model</t></is></c></row>' for n,order,qty in rows)
 with zipfile.ZipFile(path,'w') as z:
  z.writestr('xl/workbook.xml',f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
  z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
  z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{NS}"><sheetData>{xml}</sheetData></worksheet>')

class ExcelReadTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.book=self.root/'source.xlsx';fixture(self.book)
  self.config=self.root/'sources.json';self.config.write_text(json.dumps({'station1':str(self.book)}))
  self.reader=ExcelRecords(self.config)
 def test_reads_saved_records_without_changing_workbook_or_placing_loads(self):
  before=self.book.read_bytes();result=self.reader.read('station1','Scan Mould')
  self.assertEqual(self.book.read_bytes(),before);self.assertEqual(result['sha256'],hashlib.sha256(before).hexdigest())
  self.assertTrue(result['readOnly']);self.assertTrue(result['historicalOnly'])
  self.assertEqual([r['row'] for r in result['records']],[3,2]);self.assertEqual(result['records'][0]['workOrder'],'601234567')
  self.assertEqual(result['records'][0]['quantity'],'12');self.assertEqual(result['records'][0]['occurrences'],2)
  self.assertEqual(result['invalidRows'],1);self.assertEqual(result['totalValidRows'],2)
 def test_source_discovery_does_not_expose_private_paths(self):
  result=self.reader.sources();text=json.dumps(result)
  self.assertNotIn(str(self.root),text);self.assertEqual(result['sources'][0]['id'],'station1')
  self.assertEqual(result['sources'][0]['filename'],'source.xlsx');self.assertEqual(result['sources'][0]['sheets'],['Scan Mould'])
 def test_only_configured_sources_and_allowed_sheets_can_be_read(self):
  for source,sheet in [('unknown','Scan Mould'),('station1','../private'),('paint','PAINT IAM')]:
   with self.subTest(source=source,sheet=sheet),self.assertRaises(ValueError):self.reader.read(source,sheet)
 def test_missing_or_corrupt_files_never_return_cached_success(self):
  self.reader.read('station1','Scan Mould');self.book.write_bytes(b'not a workbook')
  with self.assertRaises((ValueError,OSError)):self.reader.read('station1','Scan Mould')
  self.book.unlink()
  with self.assertRaises(OSError):self.reader.read('station1','Scan Mould')
 def test_formula_without_cached_order_is_not_a_scan(self):
  fixture(self.book,rows=[(2,'601234567','60')])
  with zipfile.ZipFile(self.book) as z:parts={n:z.read(n) for n in z.namelist()}
  parts['xl/worksheets/sheet1.xml']=parts['xl/worksheets/sheet1.xml'].replace(b'<v>601234567</v>',b'<f>VLOOKUP(A1,X!A:B,2,0)</f>')
  with zipfile.ZipFile(self.book,'w') as z:
   for name,value in parts.items():z.writestr(name,value)
  self.assertEqual(self.reader.read('station1','Scan Mould')['records'],[])
 def test_missing_config_is_explicit_not_automatic_file_search(self):
  self.assertEqual(ExcelRecords(self.root/'missing.json').sources()['sources'],[])
 def test_paint_profile_uses_its_own_order_material_and_quantity_columns(self):
  fixture(self.book,sheet='PAINT IAM',rows=[(2,'220123456','601234567')])
  with zipfile.ZipFile(self.book) as z:parts={n:z.read(n) for n in z.namelist()}
  parts['xl/worksheets/sheet1.xml']=parts['xl/worksheets/sheet1.xml'].replace(b'</row>',b'<c r="G2"><v>60</v></c></row>')
  with zipfile.ZipFile(self.book,'w') as z:
   for name,value in parts.items():z.writestr(name,value)
  self.config.write_text(json.dumps({'paint':str(self.book)}))
  result=self.reader.read('paint','PAINT IAM')['records'][0]
  self.assertEqual(result['workOrder'],'601234567');self.assertEqual(result['materialCode'],'220123456');self.assertEqual(result['quantity'],'60')


 def test_http_excel_routes_are_readonly_origin_checked_and_sanitized(self):
  import threading,urllib.request,urllib.error
  from http.server import ThreadingHTTPServer
  from record_service import RecordHandler
  server=ThreadingHTTPServer(('127.0.0.1',0),RecordHandler);server.excel=self.reader
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   base=f'http://127.0.0.1:{server.server_port}/api/excel'
   with urllib.request.urlopen(base+'/records?source=station1&sheet=Scan%20Mould') as response:self.assertEqual(json.load(response)['totalValidRows'],2)
   for path,method,origin,expected in [('/sources','POST','http://127.0.0.1:4180',405),('/sources','GET','https://outside.example',403),('/records?file=private.xlsx','GET','http://127.0.0.1:4180',400),('/records?source=station1&sheet=../private','GET','http://127.0.0.1:4180',400),('/other','GET','http://127.0.0.1:4180',404)]:
    req=urllib.request.Request(base+path,method=method,headers={'Origin':origin})
    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
    self.assertEqual(error.exception.code,expected);self.assertNotIn(str(self.root),error.exception.read().decode())
   self.book.unlink()
   with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(base+'/records?source=station1&sheet=Scan%20Mould')
   self.assertEqual(error.exception.code,503);self.assertNotIn(str(self.root),error.exception.read().decode())
  finally:server.shutdown();server.server_close();thread.join(timeout=2)


 def test_observer_reads_every_candidate_row_including_incomplete_rows(self):
  fixture(self.book,rows=[(n,f'601{n:06d}','60' if n!=151 else '') for n in range(2,153)])
  self.assertEqual(len(self.reader.read('station1','Scan Mould')['records']),100)
  data=self.reader.read_observations()
  self.assertEqual(len(data['records']),151)
  self.assertEqual(next(r['quantity'] for r in data['records'] if r['row']==151),'')


 def test_observer_preserves_partial_rows_with_no_work_order(self):
  fixture(self.book,rows=[(2,'601234567','60'),(3,'','12')])
  data=self.reader.read_observations()
  self.assertEqual({r['row'] for r in data['records']},{2,3})
  self.assertEqual(next(r['workOrder'] for r in data['records'] if r['row']==3),'')

if __name__=='__main__':unittest.main()
