import json,tempfile,unittest,subprocess
from unittest.mock import patch
from pathlib import Path
from datetime import datetime,timezone

try:
    from runtime_monitor import RuntimeMonitor,overnight_window,observation_report,probe_runtime
except ModuleNotFoundError as error:
    if error.name!='runtime_monitor':raise
    RuntimeMonitor=overnight_window=observation_report=probe_runtime=None


def good():
    return {'services':{'web':True,'api':True,'database':True,'tv':True},'parking':{'total':50,'available':38,'reserved':12,'occupied':0,'needsCheck':0},
        'writer':{'enabled':True,'access':'available','pending':0,'saved':12,'review':0,'lastWrittenAt':None},
        'incoming':{'status':'monitoring','ageSeconds':5,'pending':0,'review':7},'paint':{'status':'monitoring','ageSeconds':5,'pending':1,'review':0},
        'finishing':{'status':'available','waiting':12,'unassigned':12},'backup':{'status':'verified','restore':'passed'}}


class RuntimeMonitorTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(RuntimeMonitor,'Durable overnight observation and guarded recovery not implemented')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.now=datetime(2026,11,20,6,tzinfo=timezone.utc).timestamp();self.data=good();self.recoveries=[]
        self.monitor=RuntimeMonitor(self.root,probe=lambda:self.data,recover=lambda:self.recoveries.append('normal-launcher'),clock=lambda:self.now,tv=True)

    def test_healthy_sample_preserves_counts_and_never_recovers_for_missing_routes_or_reviews(self):
        value=self.monitor.sample(recover=True)
        self.assertEqual(self.recoveries,[]);self.assertFalse(value['outageObserved'])
        self.assertEqual(value['parking']['reserved'],12);self.assertIn('routing-unassigned',value['warnings'])

    def test_only_two_consecutive_service_failures_trigger_normal_launcher_and_recheck(self):
        self.data['services']['api']=False
        self.monitor.sample(recover=True);self.assertEqual(self.recoveries,[])
        def recovery():self.recoveries.append('normal-launcher');self.data=good()
        self.monitor.recover=recovery;self.now+=60;value=self.monitor.sample(recover=True)
        self.assertEqual(self.recoveries,['normal-launcher']);self.assertEqual(value['recovery'],'ready');self.assertTrue(value['outageObserved']);self.assertTrue(value['services']['api'])

    def test_failure_streak_survives_monitor_restart_and_recovery_cooldown_prevents_thrashing(self):
        self.data['services']['tv']=False;self.monitor.sample(recover=True);self.now+=60
        restarted=RuntimeMonitor(self.root,probe=lambda:self.data,recover=self.monitor.recover,clock=lambda:self.now,tv=True)
        self.assertEqual(restarted.sample(recover=True)['recovery'],'failed');self.assertEqual(len(self.recoveries),1)
        self.now+=60;self.assertEqual(restarted.sample(recover=True)['recovery'],'cooldown');self.assertEqual(len(self.recoveries),1)

    def test_read_only_sampling_never_starts_services(self):
        self.data['services']['api']=False
        for _ in range(3):self.monitor.sample();self.now+=60
        self.assertEqual(self.recoveries,[])

    def test_writer_stall_is_warning_and_does_not_restart_services_or_touch_excel(self):
        self.data['writer']['pending']=1;self.monitor.sample(recover=True);self.now+=660
        value=self.monitor.sample(recover=True);self.assertIn('writer-no-progress',value['warnings']);self.assertEqual(self.recoveries,[])

    def test_logs_and_reports_exclude_raw_records_and_private_error_text(self):
        self.data['workOrder']='PRIVATE-WO';self.data['writer']['path']='SECRET-PATH';self.data['incoming']['items']=[{'password':'SECRET'}]
        self.monitor.sample()
        text=''.join(p.read_text(encoding='utf-8') for p in self.monitor.folder.rglob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.md'))
        self.assertNotIn('PRIVATE-WO',text);self.assertNotIn('SECRET',text)

    def test_updating_or_locked_excel_is_not_a_service_restart_condition(self):
        self.data['writer']['access']='blocked';self.data['finishing']['status']='stale';self.data['incoming']['ageSeconds']=120
        for _ in range(3):value=self.monitor.sample(recover=True);self.now+=60
        self.assertEqual(self.recoveries,[]);self.assertIn('moulding-not-current',value['warnings']);self.assertIn('collection-not-current',value['warnings'])

    def test_next_overnight_window_is_explicit_bangkok_eighteen_to_six(self):
        start,end=overnight_window(self.now)
        self.assertEqual(datetime.fromtimestamp(start,timezone.utc).hour,11)
        self.assertEqual(end-start,12*3600)
        self.assertEqual(datetime.fromtimestamp(end,timezone.utc).date().isoformat(),'2026-11-20')

    def test_report_never_calls_future_or_sparse_observation_complete(self):
        start,end=overnight_window(self.now)
        self.assertEqual(observation_report([],start,end,self.now)['status'],'waiting-for-window')
        sparse=[{'at':datetime.fromtimestamp(t,timezone.utc).isoformat(),'services':good()['services'],'outageObserved':False,'warnings':[],'recovery':'not-needed'} for t in (start,end-1)]
        self.assertEqual(observation_report(sparse,start,end,end+1)['status'],'completed-with-gaps')
        complete=[dict(sparse[0],at=datetime.fromtimestamp(t,timezone.utc).isoformat()) for t in range(int(start),int(end),60)]
        value=observation_report(complete,start,end,end+1);self.assertEqual(value['status'],'observation-complete');self.assertEqual(value['coveragePercent'],100)

    def test_probe_rejects_wrong_services_and_keeps_unavailable_counts_unknown(self):
        def read(url):return {'database':'available'} if url.endswith('/api/health') else {}
        value=probe_runtime(self.root,tv=False,read_json=read,read_web=lambda _: 'Other website',now=self.now)
        self.assertFalse(value['services']['web']);self.assertFalse(value['services']['api']);self.assertIsNone(value['finishing']['waiting'])

    def test_renamed_web_is_healthy_while_old_name_remains_supported_during_rollout(self):
        def read(url):return {'database':'available'} if url.endswith('/api/health') else {'storage':'sqlserver','counts':{'total':50}} if url.endswith('/api/parking') else {}
        for name in ('Finishing line Sequencing','Trolley Studio'):
            value=probe_runtime(self.root,read_json=read,read_web=lambda _:name+' parking-positions',now=self.now)
            self.assertTrue(value['services']['web'],name)

    def test_a_second_sampler_cannot_modify_the_active_monitor(self):
        from runtime_monitor import sample_lock
        with sample_lock(self.monitor.folder) as acquired:
            self.assertTrue(acquired);self.assertEqual(self.monitor.sample(recover=True)['status'],'monitor-already-running')
        self.assertFalse((self.monitor.folder/'latest.json').exists())

    def test_corrupt_or_shortened_observation_state_cannot_create_an_overnight_pass(self):
        self.monitor.sample();path=self.monitor.folder/'state.json';state=json.loads(path.read_text())
        state['windowEnd']=state['windowStart'];path.write_text(json.dumps(state))
        with self.assertRaises(ValueError):self.monitor.sample(recover=True)
        self.assertEqual(self.recoveries,[])

    def test_repeated_samples_in_one_minute_do_not_inflate_overnight_coverage(self):
        start,end=overnight_window(self.now);sample={'at':datetime.fromtimestamp(start,timezone.utc).isoformat(),'warnings':[],'outageObserved':False,'recovery':'not-needed'}
        value=observation_report([sample]*1000,start,end,end+1)
        self.assertEqual(value['status'],'completed-with-gaps');self.assertLess(value['coveragePercent'],1)

    def test_missing_writer_status_is_unknown_and_warns_without_restarting_services(self):
        self.data['writer']={};value=self.monitor.sample(recover=True)
        self.assertIsNone(value['writer']['enabled']);self.assertIn('writer-status-unavailable',value['warnings']);self.assertEqual(self.recoveries,[])

    def test_new_pending_arrivals_cannot_hide_a_writer_with_no_completed_saves(self):
        self.data['writer']['pending']=1;self.monitor.sample(recover=True)
        for _ in range(15):
            self.now+=60;self.data['writer']['pending']+=1;value=self.monitor.sample(recover=True)
        self.assertIn('writer-no-progress',value['warnings']);self.assertEqual(self.recoveries,[])

    def test_tv_scope_cannot_be_claimed_from_samples_that_did_not_check_tv(self):
        start,end=overnight_window(self.now)
        samples=[{'at':datetime.fromtimestamp(t,timezone.utc).isoformat(),'services':good()['services'],'tvMonitored':False,'outageObserved':False,'warnings':[],'recovery':'not-needed'} for t in range(int(start),int(end),60)]
        report=observation_report(samples,start,end,end+1,expected_tv=True)
        self.assertEqual(report['status'],'completed-with-gaps');self.assertEqual(report['coverageByService']['tv'],0)

    def test_default_manual_check_inherits_previously_enabled_tv_scope(self):
        self.monitor.sample()
        reader=RuntimeMonitor(self.root,probe=lambda:self.data,clock=lambda:self.now)
        self.assertTrue(reader.sample()['tvMonitored'])

    def test_background_service_launcher_cannot_hold_the_monitor_output_pipes_open(self):
        (self.root/'start-tv-host.ps1').write_text('# owned launcher')
        def launch(arguments,**options):
            # A launched service outlives PowerShell. A captured pipe stays open
            # in its descendants even after the launcher has exited.
            if options.get('capture_output') or options.get('stdout')==subprocess.PIPE or options.get('stderr')==subprocess.PIPE:
                raise RuntimeError('Background service retains the monitor pipe')
            self.assertEqual(options.get('stdout'),subprocess.DEVNULL)
            self.assertEqual(options.get('stderr'),subprocess.DEVNULL)
            self.assertEqual(options.get('stdin'),subprocess.DEVNULL)
            self.data=good()
            return subprocess.CompletedProcess(arguments,0)
        self.data['services']['api']=False;self.monitor.recover=self.monitor.launch
        self.monitor.sample(recover=True);self.now+=60
        with patch('runtime_monitor.subprocess.run',side_effect=launch):
            value=self.monitor.sample(recover=True)
        self.assertEqual(value['recovery'],'ready')
        self.assertTrue(value['services']['api'])
