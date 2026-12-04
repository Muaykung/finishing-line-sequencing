import hashlib,json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from sqlserver_store import connect
from tests.test_automatic_allocation import AutomaticAllocationFixture
from tests.live_start_fixtures import row,workbook

try:
    from automatic_release import AutomaticRelease
except ModuleNotFoundError:
    AutomaticRelease=None


class AutomaticReleaseFixture(AutomaticAllocationFixture):
    def setUp(self):
        super().setUp()
        self.assignment=self.allocator().tick()['assignmentId'];self.writer.tick()

    def release(self):
        self.assertIsNotNone(AutomaticRelease,'Automatic PAINT IAM release has not been implemented')
        return AutomaticRelease(self.database,self.writer)

    def paint(self,*records):
        self.rows['paint'].extend(records or [row(5,order='601200005')])
        workbook(self.paths['paint'],'paint',self.rows['paint']);self.queues['paint'].poll(self.reader)


class AutomaticReleaseTests(AutomaticReleaseFixture):
    def test_exact_later_iam_scan_releases_one_assignment_without_writing_or_clearing_m(self):
        self.paint();before=self.paths['station1'].read_bytes()
        result=self.release().tick()
        self.assertEqual((result['positionId'],result['status']),('A1','available'))
        self.assertIsNone(self.place('A1')['assignment'])
        self.assertEqual(self.paths['station1'].read_bytes(),before)
        self.assertEqual(self.place('A1')['availabilityBasis'],'paint-scan')
        with connect(self.database) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ReleaseUses').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT State FROM dbo.PlacementClaims').fetchone()[0],'released')
        audit=self.parking.history('A1')['items'][0]
        self.assertTrue(audit['after']['automatic']);self.assertFalse(audit['after']['physicalEmptyCheck'])
        self.assertNotIn('physicalChecked',audit['after']['placementRequest'])

    def test_automatic_snapshot_is_display_only_and_exposes_pending_processing(self):
        from releases import ReleaseStore
        self.paint()
        snapshot=ReleaseStore(self.database,automatic=self.release()).snapshot()
        self.assertEqual(snapshot['releaseMode'],'automatic');self.assertTrue(snapshot['automaticReady'])
        self.assertEqual(snapshot['items'][0]['match']['status'],'matched')
        self.assertEqual(self.place('A1')['status'],'reserved')
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ReleaseUses').fetchone()[0],0)

    def test_repeated_and_concurrent_ticks_release_the_load_once(self):
        self.paint()
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:self.release().tick(),range(4)))
        self.assertEqual(len([r for r in results if r]),1)
        self.assertIsNone(self.release().tick())

    def test_old_paint_row_cannot_release_a_new_load_in_reused_position(self):
        self.paint();self.release().tick()
        self.append(row(6,materialCode='220999999'))
        new=self.allocator().tick()
        self.assertEqual(new['positionId'],'A1')
        self.assertIsNone(self.release().tick())
        self.assertEqual(self.place('A1')['assignment']['id'],new['assignmentId'])

    def test_partial_quantity_does_not_release(self):
        self.paint(row(5,order='601200005',quantity='30'))
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_wrong_material_does_not_release(self):
        self.paint(row(5,order='601200005',materialCode='220654321'))
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_duplicate_paint_order_is_reviewed_not_guessed(self):
        self.paint(row(5,order='601200005'),row(6,order='601200005'))
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_repeated_active_order_is_ambiguous_even_if_only_one_material_matches(self):
        self.parking.confirm_initial('B2',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Synthetic known starting load','load':{'workOrder':'601200005','materialCode':'220999999','quantity':'60','unit':'sets'}})
        self.paint();self.assertIsNone(self.release().tick())
        self.assertEqual(self.place('A1')['status'],'reserved');self.assertEqual(self.place('B2')['status'],'occupied')

    def test_pending_or_review_instruction_cannot_release(self):
        self.paint()
        for state in ('pending','review'):
            with self.subTest(state=state):
                with connect(self.database) as db:db.execute('UPDATE dbo.ExcelPositionWrites SET State=?',state)
                self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_changed_m_instruction_cannot_release_even_before_incoming_poll(self):
        self.paint();self.set_m('B25')
        self.assertIsNone(self.release().tick())
        self.assertEqual(self.place('A1')['assignment']['instruction']['status'],'review')

    def test_changed_paint_row_cannot_release_before_next_observer_poll(self):
        self.paint();self.rows['paint'][-1]['quantity']='12';workbook(self.paths['paint'],'paint',self.rows['paint'])
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')
        self.assertEqual(self.queues['paint'].snapshot()['counts']['review'],1)

    def test_changed_incoming_row_cannot_release_before_next_observer_poll(self):
        self.paint();self.rows['station1'][-1]['quantity']='12';workbook(self.paths['station1'],'station1',self.rows['station1'])
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_stale_paint_source_does_not_release(self):
        self.paint()
        with connect(self.database) as db:db.execute("UPDATE dbo.ScanSources SET LastReadAt=DATEADD(second,-60,SYSUTCDATETIME()) WHERE SourceKey='paint:PAINT IAM'")
        self.assertIsNone(self.release().tick())

    def test_earlier_or_missing_paint_file_save_timestamp_cannot_release_later_instruction(self):
        self.paint()
        for stamp in ('2000-01-01T00:00:00+00:00',None):
            with self.subTest(stamp=stamp):
                with connect(self.database) as db:
                    event=db.execute("SELECT r.CurrentEventId,e.Payload FROM dbo.ScanSourceRows r JOIN dbo.IncomingScanEvents e ON e.EventId=r.CurrentEventId WHERE r.SourceKey='paint:PAINT IAM' AND r.RowNumber=5").fetchone()
                    payload=json.loads(event[1]);payload['sourceSavedAt']=stamp
                    db.execute('UPDATE dbo.IncomingScanEvents SET Payload=? WHERE EventId=?',json.dumps(payload),event[0])
                self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_earlier_paint_observation_cannot_release_a_later_instruction(self):
        self.paint()
        with connect(self.database) as db:db.execute("UPDATE dbo.IncomingScanEvents SET RecordedAt=DATEADD(hour,-1,SYSUTCDATETIME()) WHERE SourceKey='paint:PAINT IAM'")
        self.assertIsNone(self.release().tick())

    def test_both_sources_require_the_same_active_live_start(self):
        self.paint()
        for start in (None,str(uuid.uuid4())):
            with self.subTest(start=start):
                with connect(self.database) as db:db.execute("UPDATE dbo.ScanSources SET ActiveStartId=? WHERE SourceKey='paint:PAINT IAM'",start)
                self.assertIsNone(self.release().tick())

    def test_unknown_order_does_not_block_a_later_matching_scan(self):
        self.paint(row(5,order='601299999'),row(6,order='601200005'))
        self.assertEqual(self.release().tick()['positionId'],'A1')

    def test_later_scan_can_release_physically_checked_initial_inventory(self):
        self.parking.confirm_initial('B2',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Synthetic known starting load','load':{'workOrder':'601299999','materialCode':'220123456','quantity':'60','unit':'sets'}})
        # A fresh image after this late inventory check proves the later row
        # was not already complete when the initial load became eligible.
        self.queues['paint'].poll(self.reader)
        self.paint(row(5,order='601299999'))
        self.assertEqual(self.release().tick()['positionId'],'B2')
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_failed_audit_rolls_back_release_use_position_and_claim(self):
        import pyodbc
        self.paint()
        with connect(self.database) as db:db.execute("CREATE TRIGGER RejectAutomaticReleaseAudit ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated automatic release audit failure',1; END")
        try:
            with self.assertRaises(pyodbc.Error):self.release().tick()
        finally:
            with connect(self.database) as db:db.execute('DROP TRIGGER RejectAutomaticReleaseAudit')
        self.assertEqual(self.place('A1')['status'],'reserved')
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ReleaseUses').fetchone()[0],0)

    def test_later_correction_revokes_scan_derived_availability_before_it_is_reused(self):
        self.paint();self.release().tick()
        self.rows['paint'][-1]['quantity']='12';workbook(self.paths['paint'],'paint',self.rows['paint'])
        self.assertIsNone(self.release().tick())
        self.assertEqual(self.place('A1')['status'],'needs-check')
        self.assertIsNone(self.place('A1')['lastConfirmedAt'])
        self.assertEqual(self.parking.history('A1')['items'][0]['action'],'marked-unconfirmed')

    def test_later_correction_does_not_overwrite_a_new_assignment(self):
        self.paint();self.release().tick()
        self.append(row(6,materialCode='220999999'))
        new=self.allocator().tick()
        self.rows['paint'][-1]['quantity']='12';workbook(self.paths['paint'],'paint',self.rows['paint'])
        self.release().tick()
        self.assertEqual(self.place('A1')['status'],'reserved')
        self.assertEqual(self.place('A1')['assignment']['id'],new['assignmentId'])


if __name__=='__main__':unittest.main()
