import json,tempfile,unittest,zipfile
from pathlib import Path
from datetime import datetime,timezone
from tests.live_start_fixtures import workbook

try:
    from collection_queues import build_collection,read_routing
except ModuleNotFoundError as error:
    if error.name!='collection_queues':raise
    build_collection=read_routing=None


def load(position='A1',wo='601200001',material='220123456',state='occupied',saved=True):
    return {'id':position,'status':state,'assignment':{'id':'11111111-1111-4111-8111-111111111111',
        'status':state,'workOrder':wo,'materialCode':material,'description':'DB1234','quantity':'60','unit':'sets',
        'automatic':state=='reserved','instruction':{'status':'saved' if saved else 'pending'}}}


class CollectionQueueTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(build_collection,'Excel-driven collection queues missing')
        self.jobs=[{'workOrder':'601200001','materialCode':'220123456','description':'DB1234','state':'waiting','planRank':45,'recordedLines':[]}]
        self.routes={'materials':{'220123456':{'line':'OE','reason':'material-route'}},'orders':{}}

    def test_exact_waiting_parked_cart_gets_correct_line_location_and_quantity(self):
        result=build_collection([load()],self.jobs,self.routes)
        pick=result['items'][0]
        self.assertEqual((pick['line'],pick['positionId'],pick['workOrder'],pick['quantity'],pick['unit'],pick['planRank']),('OE','A1','601200001','60','sets',45))
        self.assertEqual(pick['assignmentId'],load()['assignment']['id'])
        self.assertEqual(pick['locationBasis'],'confirmed')

    def test_already_drawn_finished_held_missing_and_material_mismatch_are_not_pickups(self):
        for state in ['drawn','finished','held','review','missing']:
            with self.subTest(state=state):
                result=build_collection([load()],[dict(self.jobs[0],state=state,recordedLines=['OE'])],self.routes)
                self.assertEqual(result['items'],[]);self.assertEqual(result['blocked'][0]['reason'],state)
        result=build_collection([load()],[dict(self.jobs[0],materialCode='220999999')],self.routes)
        self.assertEqual(result['items'],[]);self.assertEqual(result['blocked'][0]['reason'],'material-mismatch')

    def test_pending_unsaved_instruction_is_not_a_collection_and_saved_assignment_is_labelled(self):
        self.assertEqual(build_collection([load(state='reserved',saved=False)],self.jobs,self.routes)['items'],[])
        picked=build_collection([load(state='reserved')],self.jobs,self.routes)['items'][0]
        self.assertEqual(picked['locationBasis'],'assigned')

    def test_missing_common_and_conflicting_routes_stay_in_one_shared_queue(self):
        for route in [{},{'line':None,'reason':'common-route'},{'line':None,'reason':'conflicting-route'}]:
            result=build_collection([load()],self.jobs,{'materials':{'220123456':route},'orders':{}})
            self.assertEqual(len(result['items']),1);self.assertIsNone(result['items'][0]['line'])

    def test_saved_plan_order_is_retained_for_available_carts_not_just_global_top_three(self):
        second=load('B2','601200002','220999999');second['assignment']['id']='22222222-2222-4222-8222-222222222222'
        jobs=self.jobs+[dict(self.jobs[0],workOrder='601200002',materialCode='220999999',planRank=12)]
        result=build_collection([load(),second],jobs,self.routes)
        self.assertEqual([i['positionId'] for i in result['items']],['B2','A1'])
        self.assertEqual([i['collectionRank'] for i in result['items']],[1,2])

    def test_conflicting_order_and_material_routes_do_not_choose_a_machine(self):
        routes={**self.routes,'orders':{'601200001':{'materialCode':'220123456','line':'IAM','reason':'order-route'}}}
        self.assertIsNone(build_collection([load()],self.jobs,routes)['items'][0]['line'])


class RoutingWorkbookTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(read_routing,'Read-only routing workbook reader missing')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'routing.xlsx'

    def create(self,rows):
        def cell(ref,value):return f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
        data=''.join(f'<row r="{n}">'+cell('A'+str(n),m)+cell('D'+str(n),line)+'</row>' for n,(m,line) in enumerate([('Material Number','Grinding line'),*rows],1))
        ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="process" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><sheetData>{data}</sheetData></worksheet>')

    def test_only_explicit_routes_are_accepted_and_original_bytes_do_not_change(self):
        self.create([('220123456','OE'),('220999999','Common'),('220555555','IAM')]);before=self.path.read_bytes()
        result=read_routing(self.path)
        self.assertEqual(result['materials']['220123456']['line'],'OE');self.assertIsNone(result['materials']['220999999']['line'])
        self.assertEqual(self.path.read_bytes(),before)

    def test_duplicate_conflicting_material_route_is_not_guessed(self):
        self.create([('220123456','OE'),('220123456','IAM')]);self.assertIsNone(read_routing(self.path)['materials']['220123456']['line'])

    def add_orders(self,rows):
        ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        with zipfile.ZipFile(self.path) as z:parts={name:z.read(name) for name in z.namelist()}
        parts['xl/workbook.xml']=parts['xl/workbook.xml'].replace(b'</sheets>',b'<sheet name="CalSheet" sheetId="2" r:id="rId2"/></sheets>')
        parts['xl/_rels/workbook.xml.rels']=parts['xl/_rels/workbook.xml.rels'].replace(b'</Relationships>',b'<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        cells=lambda ref,value:f'<c r="{ref}"><v>{value}</v></c>'
        header='<row r="1">'+''.join(f'<c r="{col}1" t="inlineStr"><is><t>{value}</t></is></c>' for col,value in [('A','WO'),('I','SAP'),('AA','Helper')])+'</row>'
        data=''.join(f'<row r="{n}">'+cells('A'+str(n),wo)+cells('I'+str(n),material)+f'<c r="AA{n}" t="inlineStr"><is><t>{line}</t></is></c></row>' for n,(wo,material,line) in enumerate(rows,2))
        parts['xl/worksheets/sheet2.xml']=f'<worksheet xmlns="{ns}"><sheetData>{header}{data}</sheetData></worksheet>'.encode()
        with zipfile.ZipFile(self.path,'w') as z:
            for name,value in parts.items():z.writestr(name,value)

    def test_exact_order_route_accepts_numeric_excel_ids_but_not_material_mismatch(self):
        self.create([('220123456','')]);self.add_orders([('6.01200001E+8','2.20123456E+8','IAM')])
        routes=read_routing(self.path);jobs=[{'workOrder':'601200001','materialCode':'220123456','state':'waiting','planRank':10}]
        self.assertEqual(build_collection([load()],jobs,routes)['items'][0]['line'],'IAM')
        mismatched=load(material='220999999');jobs[0]['materialCode']='220999999'
        self.assertIsNone(build_collection([mismatched],jobs,routes)['items'][0]['line'])

    def test_conflicting_order_routes_are_unassigned(self):
        self.create([('220123456','')]);self.add_orders([('601200001','220123456','IAM'),('601200001','220123456','OE')])
        self.assertIsNone(read_routing(self.path)['orders']['601200001']['line'])

    def test_common_blank_and_unknown_duplicate_order_routes_cannot_be_discarded(self):
        for uncertain in ['Common','','UNKNOWN']:
            with self.subTest(helper=uncertain):
                self.create([('220123456','IAM')]);self.add_orders([('601200001','220123456','IAM'),('601200001','220123456',uncertain)])
                routes=read_routing(self.path)
                jobs=[{'workOrder':'601200001','materialCode':'220123456','state':'waiting','planRank':1}]
                self.assertIsNone(build_collection([load()],jobs,routes)['items'][0]['line'])
