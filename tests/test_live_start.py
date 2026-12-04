import hashlib,json,tempfile,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from excel_records import ExcelRecords
from excel_writeback import ExcelWriteback,file_identity
from parking_store import ParkingStore
from record_validation import Conflict
from scan_queue import ScanQueue
from scan_reviews import ReviewStore
from sqlserver_store import initialize_database,connect,drop_test_database
from tests.live_start_fixtures import sources,workbook,row
try:
    from live_start import LiveStartStore
except ModuleNotFoundError as error:
    if error.name!='live_start':raise
    LiveStartStore=None

class LiveStartFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database='TrolleyTrackingPilot_Test_'+uuid.uuid4().hex[:12]
        initialize_database(cls.database)
    @classmethod
    def tearDownClass(cls):drop_test_database(cls.database)
    def setUp(self):
        self.assertIsNotNone(LiveStartStore,'The approved supervised start service is not implemented')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        with connect(self.database) as db:
            db.execute('UPDATE dbo.ScanSources SET ActiveStartId=NULL')
            db.execute('UPDATE dbo.ScanSourceRows SET CurrentEventId=NULL')
            for table in ('LiveTrackingStartRows','LiveTrackingStarts','ScanReviewNotes','ExcelPositionWrites','ReleaseUses','PlacementClaims','ParkingAudit','ParkingAssignments','ParkingLoads','ScanSourceRows','IncomingScanEvents','ScanSources'):
                db.execute('DELETE FROM dbo.'+table)
            db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',Version=0,LastConfirmedAt=NULL")
        self.paths,self.config=sources(self.root);self.reader=ExcelRecords(self.config)
        self.settings=self.root/'supervisor-start.json';self.settings.write_text('{"enabled":true}')
        self.writer_settings=self.root/'excel-writeback.json';self.writer_settings.write_text(json.dumps({'enabled':True,'station1':str(self.paths['station1'])}))
        self.writer=ExcelWriteback(self.database,self.reader,self.writer_settings)
        self.now=[1000]
        self.store=LiveStartStore(self.database,self.reader,self.settings,self.writer,secret=b'test secret',clock=lambda:self.now[0])
        self.rows={};self.queues={}
        for profile,sheet in (('station1','Scan Mould'),('paint','PAINT IAM')):
            self.queues[profile]=ScanQueue(self.database,profile,sheet)
            workbook(self.paths[profile],profile,[]);self.queues[profile].poll(self.reader)
            prefix='6012' if profile=='station1' else '6013'
            records=[row(2,prefix+'00002'),row(3,prefix+'00003'),row(4,prefix+'00004',quantity='')]
            workbook(self.paths[profile],profile,records);self.queues[profile].poll(self.reader)
            records[0]['quantity']='24';self.rows[profile]=records
            workbook(self.paths[profile],profile,records);self.queues[profile].poll(self.reader)
        self.parking=ParkingStore(self.database)
        self.parking.confirm_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Synthetic empty space for isolated test','load':None})
    def payload(self,token=None,**changes):
        return {'token':token or self.store.preview()['token'],'requestId':str(uuid.uuid4()),'reportedBy':'Test supervisor','reason':'Agreed synthetic start preserving history','historicalOnly':True,'wholeLoad':True,'authoritativeSources':True,'inventoryAcknowledged':True,**changes}
    def history_counts(self):
        with connect(self.database) as db:
            return {table:db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0] for table in ('IncomingScanEvents','ScanReviewNotes','ParkingAudit','ParkingAssignments','ExcelPositionWrites')}

class LiveStartTests(LiveStartFixture):
    def test_preview_exposes_reviewed_boundary_hashes_for_receipt_verification(self):
        preview=self.store.preview();self.assertIsInstance(preview['eventBoundary'],int)
        for source in preview['sources']:
            self.assertEqual(source['sha256'],hashlib.sha256(self.paths[source['source']].read_bytes()).hexdigest())
            self.assertEqual(source['highRow'],4)
    def test_preview_reports_both_sources_and_never_clears_restrictions(self):
        before=self.history_counts();preview=self.store.preview()
        self.assertEqual(preview['storage'],'sqlserver');self.assertTrue(preview['enabled'])
        self.assertEqual({source['source'] for source in preview['sources']},{'station1','paint'})
        self.assertEqual(preview['blockers'],[]);self.assertTrue(preview['token'])
        self.assertNotIn(str(self.root),json.dumps(preview));self.assertEqual(before,self.history_counts())
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE ReviewRequired=1').fetchone()[0],2)
    def test_missing_or_malformed_setting_disables_apply_but_preview_explains_all_blockers(self):
        for value in ('{}','{"enabled":false}','{"enabled":true,"unexpected":1}','{broken'):
            self.settings.write_text(value)
            with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL")
            self.writer_settings.write_text('{"enabled":false}')
            preview=self.store.preview();self.assertFalse(preview['enabled']);self.assertGreaterEqual(len(preview['blockers']),3)
            with self.assertRaises(Conflict):self.store.apply(self.payload(preview['token']))
    def test_apply_preserves_history_parking_and_workbook_bytes_and_records_both_sources(self):
        event=self.queues['station1'].snapshot()['items'][0]['id']
        ReviewStore(self.database).save(event,{'expectedEventId':event,'expectedReviewVersion':0,'decision':'investigate','reportedBy':'Test reviewer','reason':'Historical example retained for review','requestId':str(uuid.uuid4())})
        before=self.history_counts();parking=self.parking.snapshot()['positions'];books={k:p.read_bytes() for k,p in self.paths.items()}
        with connect(self.database) as db:old_fingerprints={tuple(r[:2]):r[2] for r in db.execute('SELECT SourceKey,RowNumber,Fingerprint FROM dbo.ScanSourceRows')}
        receipt=self.store.apply(self.payload())
        self.assertEqual(receipt['storage'],'sqlserver');self.assertFalse(receipt['parkingChanged']);self.assertFalse(receipt['workbookChanged']);self.assertTrue(receipt['startedAt'])
        self.assertEqual({s['source'] for s in receipt['sources']},{'station1','paint'})
        self.assertEqual(before,self.history_counts());self.assertEqual(parking,self.parking.snapshot()['positions'])
        self.assertEqual(books,{k:p.read_bytes() for k,p in self.paths.items()})
        with connect(self.database) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],1)
            snapshots=db.execute('SELECT SourceKey,RowNumber,PreviousRow,BaselineRow FROM dbo.LiveTrackingStartRows').fetchall()
            self.assertEqual(len(snapshots),len(old_fingerprints))
            for source,number,previous,baseline in snapshots:
                self.assertEqual(json.loads(previous)['fingerprint'],old_fingerprints[(source,number)])
                self.assertEqual(json.loads(baseline)['origin'],'baseline')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE ReviewRequired=1').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE ActiveStartId IS NOT NULL AND EventBoundary>0 AND LiveStartedAt IS NOT NULL').fetchone()[0],2)
    def test_retry_returns_same_receipt_even_after_restart_or_expiry_and_does_not_duplicate(self):
        value=self.payload();receipt=self.store.apply(value);self.now[0]+=1000
        restarted=LiveStartStore(self.database,self.reader,self.settings,self.writer,secret=b'another secret',clock=lambda:self.now[0])
        self.assertEqual(restarted.apply(value),receipt);self.assertEqual(self.store.history()['items'][0],receipt)
        with self.assertRaises(ValueError):restarted.apply({**value,'reason':'Different details must not reuse UUID'})
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],1)
    def test_saved_receipt_replay_does_not_depend_on_a_now_busy_excel_writer(self):
        value=self.payload();receipt=self.store.apply(value)
        with connect(self.database) as writer:
            held=writer.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyExcelColumnM',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=0; SELECT @r;").fetchone()[0]
            self.assertGreaterEqual(held,0)
            self.assertEqual(self.store.apply(value),receipt)
    def test_tampered_expired_or_malformed_preview_cannot_apply(self):
        preview=self.store.preview();value=self.payload(preview['token'])
        for token in ('not a token',preview['token']+'x'):
            with self.subTest(token=token),self.assertRaises((ValueError,Conflict)):self.store.apply({**value,'token':token})
        self.now[0]+=301
        with self.assertRaises(Conflict):self.store.apply(value)
    def test_required_true_acknowledgments_and_strict_fields_names_uuid(self):
        value=self.payload()
        for changes in ({'historicalOnly':False},{'wholeLoad':1},{'authoritativeSources':False},{'inventoryAcknowledged':False},{'reportedBy':'x'},{'reason':'x'},{'requestId':'x'},{'extra':True}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.store.apply({**value,**changes})
    def test_ancillary_file_change_is_detected_even_without_business_field_change(self):
        value=self.payload();self.rows['station1'][0]['ancillary']='Changed local date'
        workbook(self.paths['station1'],'station1',self.rows['station1'])
        with self.assertRaises(Conflict):self.store.apply(value)
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],0)
    def test_changed_source_path_revision_or_inventory_requires_new_preview(self):
        value=self.payload()
        with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET Revision=Revision+1')
        with self.assertRaises(Conflict):self.store.apply(value)
        value=self.payload();self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Another synthetic inventory check','load':None})
        with self.assertRaises(Conflict):self.store.apply(value)
        value=self.payload();replacement=self.root/'different.xlsx';replacement.write_bytes(self.paths['station1'].read_bytes())
        self.config.write_text(json.dumps({'station1':str(replacement),'paint':str(self.paths['paint'])}))
        with self.assertRaises(Conflict):self.store.apply(value)
    def test_missing_source_reports_blocker_without_disclosing_path(self):
        self.paths['paint'].unlink();preview=self.store.preview()
        self.assertEqual(len(preview['sources']),2)
        self.assertIs(preview['sources'][1]['available'],False)
        self.assertTrue(preview['blockers']);self.assertNotIn(str(self.root),json.dumps(preview))
        with self.assertRaises(Conflict):self.store.apply(self.payload(preview['token']))
    def test_changed_writer_target_blocks_start(self):
        self.writer_settings.write_text(json.dumps({'enabled':True,'station1':str(self.paths['paint'])}))
        self.assertTrue(self.store.preview()['blockers'])
        with self.assertRaises(Conflict):self.store.apply(self.payload())
    def test_pending_or_reviewed_write_jobs_block_a_start(self):
        assignment=str(uuid.uuid4())
        with connect(self.database) as db:
            db.execute("INSERT INTO dbo.ExcelPositionWrites (AssignmentId,PositionId,RowNumber,FileIdentity,SourceRecord) VALUES (?,'A1',3,?,'{}')",assignment,file_identity(self.paths['station1']))
        for state in ('pending','review'):
            with connect(self.database) as db:db.execute('UPDATE dbo.ExcelPositionWrites SET State=?',state)
            preview=self.store.preview();self.assertTrue(any('writes' in blocker for blocker in preview['blockers']))
            with self.assertRaises(Conflict):self.store.apply(self.payload(preview['token']))
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],0)
    def test_active_scan_linked_initial_load_prevents_restarting_its_sources(self):
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Synthetic occupied inventory','load':{'workOrder':'601200002','materialCode':'220123456','quantity':'24','unit':'sets'}})
        with connect(self.database) as db:
            assignment=db.execute('SELECT AssignmentId FROM dbo.ParkingAssignments').fetchone()[0]
            event=db.execute("SELECT CurrentEventId FROM dbo.ScanSourceRows WHERE SourceKey='station1:Scan Mould' AND RowNumber=2").fetchone()[0]
            db.execute("INSERT INTO dbo.PlacementClaims (AssignmentId,SourceKey,RowNumber,EventId,State) VALUES (?,'station1:Scan Mould',2,?,'placed')",assignment,event)
        preview=self.store.preview();self.assertTrue(any('scan-linked' in blocker for blocker in preview['blockers']))
        with self.assertRaises(Conflict):self.store.apply(self.payload(preview['token']))
    def test_source_configuration_changed_during_lock_acquisition_is_rejected(self):
        from contextlib import contextmanager
        from live_start_files import locked_sources
        value=self.payload();replacement=self.root/'replacement.xlsx'
        replacement.write_bytes(self.paths['station1'].read_bytes())
        @contextmanager
        def switched(reader):
            self.config.write_text(json.dumps({'station1':str(replacement),'paint':str(self.paths['paint'])}))
            with locked_sources(reader) as snapshots:yield snapshots
        self.store.file_locker=switched
        with self.assertRaises(Conflict):self.store.apply(value)
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],0)
    def test_absent_rows_and_historical_fingerprints_are_archived_without_deletion(self):
        self.rows['paint']=[record for record in self.rows['paint'] if record['row']!=3]
        workbook(self.paths['paint'],'paint',self.rows['paint']);self.queues['paint'].poll(self.reader)
        # Replace a value without observing it: the new saved baseline may differ from old SQL.
        self.rows['station1'][0]['quantity']='12';workbook(self.paths['station1'],'station1',self.rows['station1'])
        with connect(self.database) as db:
            old_sha=db.execute("SELECT Fingerprint FROM dbo.ScanSourceRows WHERE SourceKey='station1:Scan Mould' AND RowNumber=2").fetchone()[0]
        self.store.apply(self.payload())
        with connect(self.database) as db:
            previous,baseline=db.execute("SELECT PreviousRow,BaselineRow FROM dbo.LiveTrackingStartRows WHERE SourceKey='station1:Scan Mould' AND RowNumber=2").fetchone()
            self.assertEqual(json.loads(previous)['fingerprint'],old_sha)
            self.assertNotEqual(json.loads(baseline)['fingerprint'],old_sha)
            self.assertEqual(db.execute("SELECT Present FROM dbo.ScanSourceRows WHERE SourceKey='paint:PAINT IAM' AND RowNumber=3").fetchone()[0],False)
            self.assertEqual(db.execute("SELECT HighRow FROM dbo.ScanSources WHERE SourceKey='paint:PAINT IAM'").fetchone()[0],4)
    def test_initial_occupied_inventory_is_preserved_and_allowed(self):
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Synthetic initial parked whole load','load':{'workOrder':'601900001','materialCode':'220123456','quantity':'60','unit':'sets'}})
        before=self.parking.snapshot()['positions'];self.store.apply(self.payload())
        self.assertEqual(before,self.parking.snapshot()['positions'])
    def test_mid_transaction_failure_rolls_back_both_sources_and_audit(self):
        import pyodbc
        before=self.history_counts()
        with connect(self.database) as db:db.execute("CREATE TRIGGER RejectStartSnapshot ON dbo.LiveTrackingStartRows AFTER INSERT AS BEGIN THROW 51000,'Synthetic audit failure',1; END")
        try:
            with self.assertRaises(pyodbc.Error):self.store.apply(self.payload())
        finally:
            with connect(self.database) as db:db.execute('DROP TRIGGER RejectStartSnapshot')
        self.assertEqual(before,self.history_counts())
        with connect(self.database) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ScanSources WHERE ReviewRequired=1 AND EventBoundary=0').fetchone()[0],2)
        for path in self.paths.values():
            with path.open('r+b'):pass
    def test_simultaneous_supervisors_have_one_start_and_one_conflict(self):
        token=self.store.preview()['token'];values=[self.payload(token),self.payload(token)]
        def apply(value):
            try:self.store.apply(value);return 'started'
            except Conflict:return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:self.assertCountEqual(list(pool.map(apply,values)),['started','conflict'])
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.LiveTrackingStarts').fetchone()[0],1)

if __name__=='__main__':unittest.main()
