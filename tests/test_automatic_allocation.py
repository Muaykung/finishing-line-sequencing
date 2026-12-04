import hashlib,json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from record_validation import Conflict
from sqlserver_store import connect
from tests.test_live_start import LiveStartFixture
from tests.live_start_fixtures import workbook,row

try:
    from automatic_allocation import AutomaticAllocation
except ModuleNotFoundError:
    AutomaticAllocation=None


class AutomaticAllocationFixture(LiveStartFixture):
    def setUp(self):
        super().setUp()
        self.store.apply(self.payload())
        self.parking.confirm_initial('B1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Synthetic confirmed empty space','load':None})
        self.jobs=[]
        def saved(job):
            self.jobs.append(job)
            self.set_m(job['position'])
            return {'status':'saved','cell':'M'+str(job['row']),'position':job['position']}
        self.writer.runner=saved
        self.append(row(5,description='SET DB1728 GCT'))

    def set_m(self,value,formula=False):
        import re,zipfile
        with zipfile.ZipFile(self.paths['station1']) as z:parts={n:z.read(n) for n in z.namelist()}
        xml=re.sub(r'<c r="M5".*?</c>','',parts['xl/worksheets/sheet1.xml'].decode())
        if value is not None:
            cell=f'<c r="M5" t="str">'+('<f>"A1"</f>' if formula else '')+f'<v>{value}</v></c>'
            xml=xml.replace('<row r="5">','<row r="5">'+cell)
        parts['xl/worksheets/sheet1.xml']=xml.encode()
        with zipfile.ZipFile(self.paths['station1'],'w') as z:
            for name,data in parts.items():z.writestr(name,data)

    def allocator(self):
        self.assertIsNotNone(AutomaticAllocation,'Automatic incoming allocation has not been implemented')
        return AutomaticAllocation(self.database,self.writer)

    def append(self,*records):
        self.rows['station1'].extend(records)
        workbook(self.paths['station1'],'station1',self.rows['station1'])
        self.queues['station1'].poll(self.reader)

    def place(self,id):
        return next(p for p in self.parking.snapshot()['positions'] if p['id']==id)


class AutomaticAllocationTests(AutomaticAllocationFixture):
    def test_new_row_reserves_and_queues_exact_instruction_without_physical_confirmation(self):
        result=self.allocator().tick()
        self.assertEqual((result['positionId'],result['status']),('A1','reserved'))
        self.assertIsNone(self.place('A1')['assignment']['placedAt'])
        self.assertEqual(self.writer.status()['pending'],1)
        self.writer.tick()
        self.assertEqual((self.jobs[0]['row'],self.jobs[0]['position'],self.jobs[0]['record']['workOrder']),(5,'A1','601200005'))
        self.assertEqual(self.writer.status()['saved'],1)
        self.assertEqual(self.place('A1')['status'],'reserved')
        audit=self.parking.history('A1')['items'][0]
        self.assertTrue(audit['after']['automatic'])
        self.assertNotIn('physicalChecked',audit['after']['placementRequest'])

    def test_dashboard_distinguishes_instruction_pending_saved_and_review_from_physical_arrival(self):
        from placements import PlacementStore
        self.allocator().tick()
        assignment=self.place('A1')['assignment']
        self.assertEqual(assignment['instruction']['status'],'pending')
        self.assertTrue(assignment['automatic'])
        reservation=PlacementStore(self.database).snapshot()['reservations'][0]
        self.assertTrue(reservation['automatic']);self.assertFalse(reservation['canConfirm'])
        self.assertEqual(self.queues['station1'].snapshot()['allocationMode'],'automatic')
        self.writer.tick()
        self.assertEqual(self.place('A1')['assignment']['instruction']['status'],'saved')
        self.assertIsNone(self.place('A1')['assignment']['placedAt'])
        with connect(self.database) as db:db.execute("UPDATE dbo.ExcelPositionWrites SET State='review',LastError='row-changed',WrittenAt=NULL")
        self.assertEqual(self.place('A1')['assignment']['instruction']['status'],'review')

    def test_material_ranking_precedes_model_and_ambiguous_models_do_not_match(self):
        from automatic_allocation import choose_position,model_key
        free=[('A1','A',1,1),('A11','A',11,1)]
        anchors=[('A2','A',2,1,'220999999','DB1728'),('A10','A',10,1,'220123456','DB2000')]
        self.assertEqual(choose_position(free,anchors,{'materialCode':'220123456','description':'DB1728'})[0],'A11')
        self.assertEqual(choose_position(free,anchors,{'materialCode':'other','description':'DB1728'})[0],'A1')
        self.assertIsNone(model_key('DB1728 / DB2000'))
        self.assertNotEqual(model_key('1728'),model_key('DB1728'))
        self.assertEqual(choose_position(free,[],{})[0],'A1')

    def test_duplicate_discovered_after_assignment_blocks_queued_instruction(self):
        self.allocator().tick();self.append(row(6,order='601200005'))
        self.writer.tick()
        self.assertEqual(self.writer.status()['review'],1)
        self.assertEqual(self.jobs,[])
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_saved_instruction_is_invalidated_after_row_edit_or_removal(self):
        self.allocator().tick();self.writer.tick()
        self.rows['station1'][-1]['quantity']='12'
        workbook(self.paths['station1'],'station1',self.rows['station1']);self.queues['station1'].poll(self.reader)
        self.writer.tick()
        self.assertEqual(self.place('A1')['assignment']['instruction']['status'],'review')
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_saved_instruction_is_invalidated_after_m_is_cleared_changed_or_replaced_with_formula(self):
        self.allocator().tick();self.writer.tick()
        for value,formula in [(None,False),('B25',False),('A1',True)]:
            with self.subTest(value=value,formula=formula):
                with connect(self.database) as db:db.execute("UPDATE dbo.ExcelPositionWrites SET State='saved',LastError=NULL")
                self.set_m(value,formula)
                self.queues['station1'].poll(self.reader);self.writer.tick()
                instruction=self.place('A1')['assignment']['instruction']
                self.assertEqual(instruction['status'],'review')
                self.assertEqual(instruction['reason'],'position-cell-changed')
                self.assertIsNotNone(instruction['savedAt'])

    def test_unprocessable_first_row_is_reviewed_without_starving_next_valid_row(self):
        with connect(self.database) as db:
            source=json.loads(db.execute('SELECT TOP(1) Payload FROM dbo.IncomingScanEvents ORDER BY EventId DESC').fetchone()[0]);source.pop('sourceCells')
            db.execute('UPDATE dbo.IncomingScanEvents SET Payload=? WHERE EventId=(SELECT MAX(EventId) FROM dbo.IncomingScanEvents)',json.dumps(source))
        self.append(row(6))
        result=self.allocator().tick()
        self.assertIsNotNone(result)
        self.assertEqual(self.place('A1')['assignment']['workOrder'],'601200006')
        self.assertEqual(self.queues['station1'].snapshot()['counts']['review'],1)

    def test_multiline_description_is_reviewed_without_starving_next_valid_row(self):
        # Re-establish a fresh append window for this synthetic invalid new row.
        self.store.apply(self.payload())
        self.append(row(6,description='DB1728\nGCT'),row(7,description='DB2000'))
        result=self.allocator().tick()
        self.assertIsNotNone(result)
        self.assertEqual(self.place('A1')['assignment']['workOrder'],'601200007')
        self.assertEqual(self.queues['station1'].snapshot()['counts']['review'],1)

    def test_stale_manual_reserve_cannot_claim_a_post_start_automatic_row(self):
        from placements import PlacementStore
        event=self.queues['station1'].snapshot()['items'][0]['id']
        value={'eventId':event,'positionId':'A1','quantity':'60','expectedVersion':1,'reportedBy':'Old browser','reason':'Legacy stale reserve request','requestId':str(uuid.uuid4()),'physicalChecked':True}
        with self.assertRaises(Conflict):PlacementStore(self.database).reserve(value)
        result=self.allocator().tick();self.assertIsNotNone(result)
        with self.assertRaises(Conflict):PlacementStore(self.database).reserve(value)
        self.assertEqual(self.writer.status()['pending'],1)

    def test_restart_and_concurrent_ticks_allocate_each_row_once(self):
        self.append(row(6,materialCode='220654321'))
        def allocate(_):return self.allocator().tick()
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(allocate,range(4)))
        self.assertEqual(len([r for r in results if r]),2)
        self.assertIsNone(self.allocator().tick())
        with connect(self.database) as db:
            for table in ('ParkingLoads','PlacementClaims','ParkingAssignments','ExcelPositionWrites'):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM dbo.'+table).fetchone()[0],2)

    def test_no_allocation_before_live_start_or_when_source_stale(self):
        with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET ActiveStartId=NULL,LiveStartedAt=NULL')
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.writer.status()['pending'],0)

    def test_stale_and_restricted_source_do_not_allocate(self):
        with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET LastReadAt=DATEADD(second,-60,SYSUTCDATETIME())')
        self.assertIsNone(self.allocator().tick())
        self.queues['station1'].poll(self.reader)
        with connect(self.database) as db:db.execute('UPDATE dbo.ScanSources SET ReviewRequired=1')
        self.assertIsNone(self.allocator().tick())

    def test_history_and_incomplete_rows_never_generate_instructions(self):
        self.allocator().tick()
        self.append(row(6,quantity=''))
        self.assertIsNone(self.allocator().tick())
        with connect(self.database) as db:
            self.assertEqual([r[0] for r in db.execute('SELECT RowNumber FROM dbo.ExcelPositionWrites')],[5])

    def test_unknown_or_full_inventory_waits_without_consuming_incoming_row(self):
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL")
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.queues['station1'].snapshot()['counts']['pending'],1)
        self.assertEqual(self.writer.status()['pending'],0)

    def test_duplicate_work_order_goes_to_review_without_another_assignment(self):
        self.append(row(6,order='601200005'))
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.queues['station1'].snapshot()['counts']['review'],2)

    def test_disabled_writer_and_different_source_path_do_not_claim_a_space(self):
        self.writer_settings.write_text('{"enabled":false}')
        self.assertIsNone(self.allocator().tick())
        self.writer_settings.write_text(json.dumps({'enabled':True,'station1':str(self.root/'different.xlsx')}))
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.place('A1')['status'],'available')

    def test_missing_exact_row_identity_is_never_queued(self):
        with connect(self.database) as db:
            source=json.loads(db.execute('SELECT TOP(1) Payload FROM dbo.IncomingScanEvents ORDER BY EventId DESC').fetchone()[0])
            source.pop('sourceCells')
            db.execute('UPDATE dbo.IncomingScanEvents SET Payload=? WHERE EventId=(SELECT MAX(EventId) FROM dbo.IncomingScanEvents)',json.dumps(source))
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.writer.status()['pending'],0)

    def test_locked_write_keeps_same_assignment_until_retry_and_conflict_keeps_space_held(self):
        result=self.allocator().tick()
        self.writer.runner=lambda job:{'status':'pending','reason':'workbook-locked'}
        self.writer.tick()
        self.assertIsNone(self.allocator().tick())
        self.assertEqual(self.place('A1')['assignment']['id'],result['assignmentId'])
        self.writer.runner=lambda job:{'status':'review','reason':'position-conflict'}
        self.writer.tick()
        self.assertEqual(self.writer.status()['review'],1)
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_automatic_instruction_cannot_be_cancelled_or_marked_physically_placed_by_manual_path(self):
        from placements import PlacementStore
        result=self.allocator().tick()
        payload={'expectedVersion':result['version'],'reportedBy':'Test worker','reason':'Synthetic manual action','requestId':str(uuid.uuid4()),'physicalChecked':True}
        for action in ('cancel','confirm'):
            with self.subTest(action=action),self.assertRaises(Conflict):
                PlacementStore(self.database).finish(result['assignmentId'],action,payload)
        self.assertEqual(self.place('A1')['status'],'reserved')

    def test_audit_failure_rolls_back_assignment_and_outbox_together(self):
        import pyodbc
        with connect(self.database) as db:db.execute("CREATE TRIGGER RejectAutoAudit ON dbo.ParkingAudit AFTER INSERT AS BEGIN THROW 51000,'Isolated automatic audit failure',1; END")
        try:
            with self.assertRaises(pyodbc.Error):self.allocator().tick()
        finally:
            with connect(self.database) as db:db.execute('DROP TRIGGER RejectAutoAudit')
        self.assertEqual(self.place('A1')['status'],'available')
        self.assertEqual(self.writer.status()['pending'],0)
        self.assertEqual(self.queues['station1'].snapshot()['counts']['pending'],1)

    def test_same_material_prefers_nearby_space_but_never_merges_loads(self):
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL WHERE PositionId IN ('A1','B1')")
        for id in ('A10','A11','A1'):
            self.parking.confirm_initial(id,{'expectedVersion':1 if id=='A1' else 0,'requestId':str(uuid.uuid4()),'status':'available','reportedBy':'Test worker','reason':'Synthetic empty position','load':None})
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='needs-check',LastConfirmedAt=NULL WHERE PositionId IN ('A1','A11')")
        self.assertEqual(self.allocator().tick()['positionId'],'A10')
        with connect(self.database) as db:db.execute("UPDATE dbo.ParkingPositions SET State='available',LastConfirmedAt=SYSUTCDATETIME() WHERE PositionId IN ('A1','A11')")
        self.append(row(6,description='SET DB1728 GCT'))
        self.assertEqual(self.allocator().tick()['positionId'],'A11')
        self.assertNotEqual(self.place('A10')['assignment']['loadId'],self.place('A11')['assignment']['loadId'])


if __name__=='__main__':unittest.main()
