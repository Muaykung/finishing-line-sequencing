"""Inter-poll, chronology, file-lock and provenance regressions from fresh review."""
import json,unittest,uuid
from contextlib import contextmanager
from unittest.mock import patch
from sqlserver_store import connect
from tests.test_automatic_release import AutomaticReleaseFixture
from tests.live_start_fixtures import row,workbook

class ReadThenChange:
    """Real SQL reads with a competing transaction immediately after first fetch."""
    def __init__(self,db,change):self.db=db;self.change=change;self.changed=False
    def execute(self,*args):
        cursor=self.db.execute(*args);owner=self
        class Cursor:
            def __iter__(self):return iter(cursor)
            def fetchall(self):
                rows=cursor.fetchall()
                if not owner.changed:owner.changed=True;owner.change()
                return rows
            def __getattr__(self,name):return getattr(cursor,name)
        return Cursor()
    def __getattr__(self,name):return getattr(self.db,name)

class ReleaseReviewTests(AutomaticReleaseFixture):
    def test_unreadable_original_incoming_file_never_releases_from_cached_sql(self):
        self.paint();self.paths['station1'].unlink()
        self.assertIsNone(self.release().tick())
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_duplicate_paint_appended_between_poll_and_release_blocks_release(self):
        self.paint();self.rows['paint'].append(row(6,order='601200005'))
        workbook(self.paths['paint'],'paint',self.rows['paint'])
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_duplicate_incoming_appended_between_poll_and_release_blocks_release(self):
        self.paint();self.rows['station1'].append(row(6,order='601200005'))
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.set_m('A1')
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_old_paint_row_and_unrelated_later_save_cannot_release_a_later_ready_load(self):
        self.rows['paint'].append(row(5,order='601200005'))
        workbook(self.paths['paint'],'paint',self.rows['paint'])
        with connect(self.database) as db:db.execute('UPDATE dbo.ExcelPositionWrites SET WrittenAt=SYSUTCDATETIME()')
        self.rows['paint'].append(row(6,order='601299999'))
        workbook(self.paths['paint'],'paint',self.rows['paint']);self.queues['paint'].poll(self.reader)
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_delayed_sql_apply_cannot_upgrade_an_older_image_to_post_ready_evidence(self):
        from excel_writeback import file_identity
        image=self.reader.read_observations('paint','PAINT IAM')
        with connect(self.database) as db:db.execute('UPDATE dbo.ExcelPositionWrites SET WrittenAt=SYSUTCDATETIME()')
        self.queues['paint'].apply(image,file_identity(self.paths['paint']))
        self.paint()
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_absence_witness_from_another_start_cannot_release(self):
        self.paint()
        with connect(self.database) as db:
            event=db.execute("SELECT e.EventId,e.Payload FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r ON r.CurrentEventId=e.EventId WHERE e.SourceKey='paint:PAINT IAM' AND e.RowNumber=5").fetchone()
            payload=json.loads(event[1]);payload['absenceStartId']=str(uuid.uuid4())
            db.execute('UPDATE dbo.IncomingScanEvents SET Payload=? WHERE EventId=?',json.dumps(payload),event[0])
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'reserved')

    def test_changed_paint_evidence_is_checked_in_each_reservation_transaction(self):
        self.paint();self.release().tick();self.append(row(6,materialCode='220999999'))
        self.rows['paint'][-1]['quantity']='12'
        workbook(self.paths['paint'],'paint',self.rows['paint']);self.queues['paint'].poll(self.reader)
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.place('A1')['status'],'needs-check')

    def test_unavailable_paint_never_reuses_scan_derived_space(self):
        self.paint();self.release().tick();self.append(row(6,materialCode='220999999'))
        self.paths['paint'].unlink()
        self.assertIsNone(self.allocator().tick());self.assertEqual(self.place('A1')['status'],'available')

    def test_scan_derived_availability_does_not_count_as_physically_checked_for_new_start(self):
        self.paint();self.release().tick()
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL WHERE PositionId='B1'")
        preview=self.store.preview()
        self.assertEqual(preview['inventory']['checked'],0)
        self.assertTrue(any('Confirm at least one' in reason for reason in preview['blockers']))

    def test_supervisor_can_physically_recheck_a_scan_derived_free_space(self):
        self.paint();self.release().tick();position=self.place('A1')
        self.parking.confirm_initial('A1',{'expectedVersion':position['version'],'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test supervisor','reason':'Synthetic fresh physical empty-space check','load':None})
        self.assertEqual(self.place('A1')['availabilityBasis'],'physical-check')

    def test_file_handles_protect_release_evidence_until_sql_commit(self):
        from automatic_release import AutomaticRelease
        from live_start_files import locked_sources
        self.paint();observed=[]
        @contextmanager
        def inspect(reader):
            with locked_sources(reader) as snapshots:
                for path in self.paths.values():
                    with self.assertRaises(PermissionError):path.open('r+b')
                yield snapshots
                with connect(self.database) as check:
                    check.execute('SET LOCK_TIMEOUT 500')
                    observed.append(check.execute('SELECT COUNT(*) FROM dbo.ReleaseUses').fetchone()[0])
        self.assertIsNotNone(AutomaticRelease(self.database,self.writer,file_locker=inspect).tick())
        self.assertEqual(observed,[1])

    def test_legacy_placed_claim_still_requires_exact_incoming_cell_evidence(self):
        self.paint()
        with connect(self.database) as db:
            db.execute("UPDATE dbo.ParkingAssignments SET State='occupied',PlacedAt=DATEADD(minute,-1,SYSUTCDATETIME()) WHERE AssignmentId=?",self.assignment)
            db.execute("UPDATE dbo.ParkingPositions SET State='occupied' WHERE PositionId='A1'")
            db.execute("UPDATE dbo.PlacementClaims SET State='placed' WHERE AssignmentId=?",self.assignment)
        # Change an ancillary cell; the normalized business fingerprint stays the same.
        self.rows['station1'][-1]['ancillary']='Changed date or operator'
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.set_m('A1');self.queues['station1'].poll(self.reader)
        self.assertIsNone(self.release().tick());self.assertEqual(self.place('A1')['status'],'occupied')

    def test_candidate_snapshot_survives_a_release_after_its_first_read(self):
        from automatic_release import automatic_candidates
        self.paint()
        with connect(self.database) as db:
            candidates=automatic_candidates(ReadThenChange(db,lambda:self.release().tick()))
        self.assertEqual(len(candidates),1)

    def test_free_position_provenance_stays_linked_to_its_returned_version(self):
        self.paint();self.release().tick();self.append(row(6,materialCode='220999999'))
        @contextmanager
        def changed_connect(database):
            with connect(database) as db:yield ReadThenChange(db,lambda:self.allocator().tick())
        with patch('parking_store.connect',changed_connect):
            snapshot=self.parking.snapshot()
        original=next(p for p in snapshot['positions'] if p['id']=='A1')
        self.assertEqual(original['status'],'available')
        self.assertEqual(original['availabilityBasis'],'paint-scan')


if __name__=='__main__':unittest.main()
