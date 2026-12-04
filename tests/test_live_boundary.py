"""Integration regressions against real isolated SQL and synthetic saved workbooks."""
import unittest,uuid
from tests import test_live_start as fixtures
from tests.live_start_fixtures import workbook,row
from scan_queue import ScanQueue
from scan_reviews import ReviewStore
from placements import PlacementStore
from releases import ReleaseStore
from record_validation import Conflict
from sqlserver_store import connect,initialize_database

class LiveBoundaryTests(fixtures.LiveStartFixture):
    def append(self,profile,record):
        self.rows[profile].append(record);workbook(self.paths[profile],profile,self.rows[profile]);self.queues[profile].poll(self.reader)
    def initial_load(self,order='601900001',quantity='60'):
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'occupied','reportedBy':'Test worker','reason':'Synthetic initial inventory load','load':{'workOrder':order,'materialCode':'220123456','quantity':quantity,'unit':'sets'}})
        return next(p for p in self.parking.snapshot()['positions'] if p['id']=='B1')['assignment']['id']
    def test_queues_hide_old_events_but_the_history_retains_original_ids(self):
        old={profile:{item['id'] for item in queue.snapshot()['items']} for profile,queue in self.queues.items()}
        receipt=self.store.apply(self.payload())
        for profile,queue in self.queues.items():
            snapshot=queue.snapshot();self.assertEqual(snapshot['counts'],{'pending':0,'review':0});self.assertEqual(snapshot['items'],[])
            self.assertEqual(snapshot['liveStartedAt'],receipt['startedAt'])
            historical=ReviewStore(self.database).snapshot(profile,scope='history')
            self.assertTrue(old[profile]<={item['id'] for item in historical['items']})
            self.assertEqual(ReviewStore(self.database).snapshot(profile)['items'],[])
    def test_new_append_becomes_pending_without_replaying_old_rows(self):
        self.store.apply(self.payload());self.append('station1',row(5,order='601900005'))
        snapshot=self.queues['station1'].snapshot()
        self.assertEqual(snapshot['counts'],{'pending':1,'review':0});self.assertEqual(snapshot['items'][0]['record']['row'],5)
        self.assertEqual(snapshot['status'],'monitoring')
    def test_old_incomplete_row_completed_later_requires_review(self):
        self.store.apply(self.payload());self.rows['station1'][2]['quantity']='60'
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        snapshot=self.queues['station1'].snapshot();self.assertEqual(snapshot['status'],'review')
        self.assertEqual(snapshot['counts']['pending'],0)
        self.assertTrue(any(item['record']['row']==4 and item['kind']=='review' for item in snapshot['items']))
    def test_new_partial_row_can_complete_normally_after_the_start(self):
        self.store.apply(self.payload());self.append('station1',row(5,order='601900005',quantity=''))
        self.assertEqual(self.queues['station1'].snapshot()['items'],[])
        self.rows['station1'][-1]['quantity']='60';workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        snapshot=self.queues['station1'].snapshot();self.assertEqual(snapshot['counts'],{'pending':1,'review':0})
    def test_direct_historical_pending_placement_is_rejected_by_event_boundary(self):
        event=self.queues['station1'].snapshot()['items'][0]['id'];record=self.queues['station1'].snapshot()['items'][0]['record']
        self.store.apply(self.payload())
        # Counterfactual old metadata is otherwise eligible: the boundary must stand on its own.
        with connect(self.database) as db:
            db.execute("UPDATE dbo.ScanSources SET ActiveStartId=NULL WHERE SourceKey='station1:Scan Mould'")
            db.execute("UPDATE dbo.IncomingScanEvents SET Kind='pending' WHERE EventId=?",event)
            db.execute("UPDATE dbo.ScanSourceRows SET Origin='new' WHERE CurrentEventId=?",event)
        value={'eventId':event,'positionId':'A1','expectedVersion':1,'quantity':record['quantity'],'reportedBy':'Test worker','reason':'Attempt to replay historical input','requestId':str(uuid.uuid4()),'physicalChecked':True}
        with self.assertRaises(Conflict):PlacementStore(self.database).reserve(value)
        with connect(self.database) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.ParkingAssignments').fetchone()[0],0)
    def test_direct_historical_paint_departure_is_rejected_by_boundary(self):
        item=next(item for item in self.queues['paint'].snapshot()['items'] if item['record']['row']==2)
        assignment=self.initial_load(item['record']['workOrder'],item['record']['quantity'])
        self.store.apply(self.payload())
        with connect(self.database) as db:
            db.execute("UPDATE dbo.IncomingScanEvents SET Kind='pending' WHERE EventId=?",item['id'])
            db.execute("UPDATE dbo.ScanSourceRows SET Origin='new' WHERE CurrentEventId=?",item['id'])
            db.execute("UPDATE dbo.ParkingAssignments SET PlacedAt='2000-01-01' WHERE AssignmentId=?",assignment)
        with self.assertRaises(Conflict):ReleaseStore(self.database).confirm(item['id'],{'assignmentId':assignment,'expectedVersion':1,'reportedBy':'Test worker','reason':'Attempt to replay old Paint event','requestId':str(uuid.uuid4()),'physicalChecked':True})
        self.assertEqual(next(p for p in self.parking.snapshot()['positions'] if p['id']=='B1')['status'],'occupied')
    def test_a_reservation_before_the_boundary_is_not_offered_for_confirmation(self):
        self.store.apply(self.payload());self.append('station1',row(5,order='601900005'))
        # Exercise inherited manual reservations independently of the new
        # automatic-mode guard. Real active starts reject fresh manual claims.
        with connect(self.database) as db:db.execute("UPDATE dbo.ScanSources SET ActiveStartId=NULL WHERE SourceKey='station1:Scan Mould'")
        event=self.queues['station1'].snapshot()['items'][0]['id'];placements=PlacementStore(self.database)
        reserved=placements.reserve({'eventId':event,'positionId':'A1','expectedVersion':1,'quantity':'60','reportedBy':'Test worker','reason':'Synthetic valid reservation','requestId':str(uuid.uuid4()),'physicalChecked':True})
        self.assertTrue(placements.snapshot()['reservations'][0]['canConfirm'])
        with connect(self.database) as db:db.execute("UPDATE dbo.ScanSources SET EventBoundary=? WHERE SourceKey='station1:Scan Mould'",event)
        self.assertFalse(placements.snapshot()['reservations'][0]['canConfirm'])
        with self.assertRaises(Conflict):placements.finish(reserved['assignmentId'],'confirm',{'expectedVersion':2,'reportedBy':'Test worker','reason':'Attempt to confirm historical reservation','requestId':str(uuid.uuid4()),'physicalChecked':True})
    def test_preserved_initial_load_uses_only_a_later_paint_scan_and_worker_confirmation(self):
        assignment=self.initial_load();self.store.apply(self.payload())
        self.append('paint',row(5,order='601900001'))
        store=ReleaseStore(self.database);item=store.snapshot()['items'][0]
        self.assertEqual(item['record']['row'],5);self.assertEqual(item['match']['status'],'matched')
        receipt=store.confirm(item['id'],{'assignmentId':assignment,'expectedVersion':1,'reportedBy':'Test worker','reason':'Synthetic whole cart departed','requestId':str(uuid.uuid4()),'physicalChecked':True})
        self.assertEqual(receipt['status'],'available')
    def test_history_remains_visible_after_the_current_row_changes(self):
        old=self.queues['station1'].snapshot()['items'][0]['id'];self.store.apply(self.payload())
        self.rows['station1'][1]['quantity']='12';workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        store=ReviewStore(self.database);historical=store.snapshot('station1',scope='history')
        self.assertIn(old,{item['id'] for item in historical['items']})
        self.assertTrue(store.detail(old)['historical']);self.assertTrue(store.detail(old)['liveStartedAt'])
    def test_restart_preserves_the_boundary_and_no_historical_events_reappear(self):
        self.store.apply(self.payload());initialize_database(self.database)
        for profile,sheet in (('station1','Scan Mould'),('paint','PAINT IAM')):
            queue=ScanQueue(self.database,profile,sheet);queue.poll(self.reader)
            self.assertEqual(queue.snapshot()['items'],[])
    def test_historical_pending_duplicate_is_not_emitted_again_on_future_append(self):
        with connect(self.database) as db:db.execute("UPDATE dbo.IncomingScanEvents SET Kind='pending'")
        self.rows['station1'][1]['workOrder']=self.rows['station1'][0]['workOrder']
        workbook(self.paths['station1'],'station1',self.rows['station1'])
        self.store.apply(self.payload());self.append('station1',row(5,order='601900005'))
        self.assertEqual(self.queues['station1'].snapshot()['counts'],{'pending':1,'review':0})
    def test_reusing_a_previously_high_row_does_not_create_a_fresh_arrival(self):
        self.store.apply(self.payload());self.rows['station1']=[r for r in self.rows['station1'] if r['row']!=4]
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.store.apply(self.payload())
        self.append('station1',row(4,order='601900004'))
        snapshot=self.queues['station1'].snapshot();self.assertEqual(snapshot['status'],'review');self.assertEqual(snapshot['counts']['pending'],0)
    def test_history_scope_validation_and_pagination_preserve_distinct_event_ids(self):
        for n in range(5,66):self.rows['station1'].append(row(n))
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        self.store.apply(self.payload());store=ReviewStore(self.database)
        first=store.snapshot('station1',scope='history');self.assertEqual(len(first['items']),50);self.assertTrue(first['nextBefore'])
        second=store.snapshot('station1',first['nextBefore'],scope='history')
        self.assertTrue(second['items']);self.assertFalse({i['id'] for i in first['items']}&{i['id'] for i in second['items']})
        with self.assertRaises(ValueError):store.snapshot('station1',scope='invalid')

if __name__=='__main__':unittest.main()
