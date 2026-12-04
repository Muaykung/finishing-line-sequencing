"""Explicit history adoption uses isolated SQL and synthetic workbooks only."""
import hashlib,json,unittest,uuid,zipfile
from concurrent.futures import ThreadPoolExecutor
from tests.test_live_start import LiveStartFixture
from tests.live_start_fixtures import row,workbook
from record_validation import Conflict
from sqlserver_store import connect

try:
    from incoming_backlog import IncomingBacklog
except ModuleNotFoundError as error:
    if error.name!='incoming_backlog':raise
    IncomingBacklog=None


class IncomingBacklogTests(LiveStartFixture):
    def setUp(self):
        super().setUp()
        self.assertIsNotNone(IncomingBacklog,'Explicit existing-load adoption is missing')
        self.store.apply(self.payload())
        self.backlog=IncomingBacklog(self.database,self.reader)

    def request(self,first=2,last=4):
        preview=self.backlog.preview(first,last)
        return {k:preview[k] for k in ('firstRow','lastRow','expectedStartId','expectedSourceSha')}|{
            'requestId':str(uuid.uuid4()),'reportedBy':'Test operator',
            'reason':'Explicitly include these saved whole loads in the incoming queue'}

    def test_import_preserves_books_inventory_start_history_and_identifies_adoption(self):
        request=self.request();books={k:p.read_bytes() for k,p in self.paths.items()}
        parking=self.parking.snapshot()['positions'];history=self.store.history()
        with connect(self.database) as db:
            old_events=[tuple(r) for r in db.execute('SELECT EventId,Payload FROM dbo.IncomingScanEvents ORDER BY EventId')]
        receipt=self.backlog.apply(request)
        self.assertEqual([r['row'] for r in receipt['adopted']],[2,3])
        self.assertEqual(receipt['skipped'],[{'row':4,'reason':'incomplete'}])
        self.assertFalse(receipt['workbookChanged']);self.assertFalse(receipt['parkingChanged'])
        self.assertEqual(books,{k:p.read_bytes() for k,p in self.paths.items()})
        self.assertEqual(parking,self.parking.snapshot()['positions']);self.assertEqual(history,self.store.history())
        incoming=self.queues['station1'].snapshot();self.assertEqual(incoming['counts']['pending'],2)
        for item in incoming['items']:
            self.assertTrue(item['record']['adoptedFromHistory'])
            self.assertEqual(item['record']['backlogRequestId'],request['requestId'])
            self.assertIn('existing',item['reason'].lower())
        with connect(self.database) as db:
            self.assertEqual(old_events,[tuple(r) for r in db.execute('SELECT EventId,Payload FROM dbo.IncomingScanEvents WHERE EventId<=? ORDER BY EventId',old_events[-1][0])])

    def test_import_then_normal_allocator_queues_exact_m_without_physical_arrival(self):
        from automatic_allocation import AutomaticAllocation
        self.backlog.apply(self.request(3,3))
        result=AutomaticAllocation(self.database,self.writer).tick()
        self.assertEqual(result['positionId'],'A1')
        with connect(self.database) as db:
            job=db.execute('SELECT RowNumber,PositionId,State,SourceRecord FROM dbo.ExcelPositionWrites').fetchone()
        self.assertEqual(tuple(job[:3]),(3,'A1','pending'))
        self.assertEqual(json.loads(job[3])['workOrder'],'601200003')
        self.assertIsNone(self.parking.snapshot()['positions'][0]['assignment']['placedAt'])

    def test_no_available_inventory_waits_and_never_frees_or_assigns(self):
        from automatic_allocation import AutomaticAllocation
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL")
        before=self.parking.snapshot()['positions'];self.backlog.apply(self.request(3,3))
        self.assertIsNone(AutomaticAllocation(self.database,self.writer).tick())
        self.assertEqual(before,self.parking.snapshot()['positions'])
        self.assertEqual(self.writer.status()['pending'],0)
        self.assertEqual(self.queues['station1'].snapshot()['counts']['pending'],1)

    def test_waiting_adopted_load_is_not_assigned_again_after_inventory_records_it(self):
        from automatic_allocation import AutomaticAllocation
        self.backlog.apply(self.request(3,3))
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied',
            'reportedBy':'Test worker','reason':'Existing load discovered during inventory check','load':{
                'workOrder':'601200003','materialCode':'220123456','description':'Test model','quantity':'60','unit':'sets'}})
        self.assertIsNone(AutomaticAllocation(self.database,self.writer).tick())
        self.assertEqual(self.writer.status()['pending'],0)
        self.assertEqual(self.queues['station1'].snapshot()['counts'],{'pending':0,'review':1})

    def test_waiting_adopted_load_completed_in_paint_is_not_assigned(self):
        from automatic_allocation import AutomaticAllocation
        self.backlog.apply(self.request(3,3))
        self.rows['paint'].append(row(5,order='601200003'))
        workbook(self.paths['paint'],'paint',self.rows['paint']);self.queues['paint'].poll(self.reader)
        self.assertIsNone(AutomaticAllocation(self.database,self.writer).tick())
        self.assertEqual(self.writer.status()['pending'],0)
        self.assertEqual(self.queues['station1'].snapshot()['counts'],{'pending':0,'review':1})

    def test_idempotent_receipt_survives_changed_sources_and_different_request_cannot_duplicate(self):
        request=self.request(3,3);receipt=self.backlog.apply(request)
        again=self.backlog.apply(self.request(3,3))
        self.assertEqual(again['adopted'],[])
        self.assertEqual(again['skipped'],[{'row':3,'reason':'already-live'}])
        workbook(self.paths['station1'],'station1',[])
        self.assertEqual(self.backlog.apply(request),receipt)
        with self.assertRaises(ValueError):self.backlog.apply(request|{'reason':'Changed request details'})

    def test_stale_file_or_epoch_refuses_whole_request(self):
        request=self.request();self.rows['station1'][0]['ancillary']='Changed after preview'
        workbook(self.paths['station1'],'station1',self.rows['station1'])
        with self.assertRaises(Conflict):self.backlog.apply(request)
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        self.store.apply(self.payload());request=self.request()
        self.store.apply(self.payload())
        with self.assertRaises(Conflict):self.backlog.apply(request)

    def test_duplicate_order_anywhere_and_paint_completion_are_skipped(self):
        self.rows['station1'].append(row(5,order='601200003'))
        self.rows['paint'].append(row(5,order='601200002'))
        for profile,sheet in [('station1','Scan Mould'),('paint','PAINT IAM')]:
            workbook(self.paths[profile],profile,self.rows[profile]);self.queues[profile].poll(self.reader)
        self.store.apply(self.payload())
        result=self.backlog.apply(self.request(2,3))
        self.assertEqual(result['adopted'],[])
        self.assertEqual(result['skipped'],[{'row':2,'reason':'already-in-paint'},{'row':3,'reason':'duplicate-work-order'}])

    def test_active_order_and_nonblank_or_formula_m_are_not_adopted(self):
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied',
            'reportedBy':'Test worker','reason':'Known existing parked whole load','load':{
                'workOrder':'601200002','materialCode':'220123456','description':'Test model','quantity':'24','unit':'sets'}})
        path=self.paths['station1']
        with zipfile.ZipFile(path) as archive:parts={n:archive.read(n) for n in archive.namelist()}
        parts['xl/worksheets/sheet1.xml']=parts['xl/worksheets/sheet1.xml'].replace(b'<row r="3">',b'<row r="3"><c r="M3"><f>""</f><v></v></c>')
        with zipfile.ZipFile(path,'w') as archive:
            for name,data in parts.items():archive.writestr(name,data)
        self.queues['station1'].poll(self.reader)
        result=self.backlog.apply(self.request(2,3))
        self.assertEqual(result['skipped'],[{'row':2,'reason':'active-work-order'},{'row':3,'reason':'position-already-entered'}])

    def test_concurrent_requests_adopt_each_row_once(self):
        requests=[self.request(3,3),self.request(3,3)]
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(self.backlog.apply,requests))
        self.assertEqual(sum(len(r['adopted']) for r in results),1)
        self.assertEqual(self.queues['station1'].snapshot()['counts']['pending'],1)

    def test_unobserved_source_generation_and_review_flags_refuse(self):
        request=self.request()
        self.rows['paint'].append(row(5))
        workbook(self.paths['paint'],'paint',self.rows['paint'])
        with self.assertRaises(Conflict):self.backlog.apply(request)
        self.queues['paint'].poll(self.reader)
        with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET ReviewRequired=1')
        with self.assertRaises(Conflict):self.backlog.preview(2,3)

    def test_strict_range_and_request_fields(self):
        for first,last in [(True,3),(1,3),(3,2),(2,502)]:
            with self.subTest(first=first,last=last),self.assertRaises(ValueError):self.backlog.preview(first,last)
        request=self.request()
        for extra in [{'extra':1},{'expectedSourceSha':'bad'},{'expectedStartId':'bad'},{'reportedBy':'x'}]:
            with self.subTest(extra=extra),self.assertRaises(ValueError):self.backlog.apply(request|extra)


if __name__=='__main__':unittest.main()
