import json
import os
import tempfile
import unittest
from pathlib import Path

from excel_records import ExcelRecords
from excel_writeback import ExcelWriteback
from live_start_files import locked_sources
from sharepoint_graph import SharePointGraphClient, encode_share_url, graph_file_identity


def _sample_source_cells(wo='601512022', mat='220056797', desc='1859', qty='40'):
    cells = {c: {'type': 'blank', 'value': '', 'formula': None} for c in 'ABCDEFGHIJKL'}
    cells['C'] = {'type': 'text', 'value': mat, 'formula': None}
    cells['D'] = {'type': 'number', 'value': qty, 'formula': None}
    cells['E'] = {'type': 'text', 'value': wo, 'formula': None}
    cells['F'] = {'type': 'text', 'value': desc, 'formula': None}
    return cells


class SharePointGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = self.root / 'sharepoint-graph.json'
        self.secret_env = 'TROLLEY_TEST_GRAPH_SECRET'
        os.environ[self.secret_env] = 'unit-test-secret'
        self.addCleanup(lambda: os.environ.pop(self.secret_env, None))
        self.cfg = {
            'mode': 'sharepoint-graph',
            'tenantId': 'tenant-123',
            'clientId': 'client-456',
            'clientSecretEnv': self.secret_env,
            'driveId': 'drive-abc',
            'files': {
                'station1': {'itemId': 'item-02', 'sheet': 'Scan Mould', 'name': '02.Scan_WO_Moulding_2026.xlsx'},
                'paint': {'itemId': 'item-04', 'sheet': 'PAINT IAM', 'name': '04.Scan_WO_PAINT_2026.xlsx'},
            },
        }
        self.settings.write_text(json.dumps(self.cfg), encoding='utf-8')

    def test_disabled_when_missing_or_local_mode(self):
        missing = SharePointGraphClient(self.root / 'missing.json')
        self.assertFalse(missing.enabled())
        local_cfg = self.root / 'local.json'
        local_cfg.write_text(json.dumps({'mode': 'local'}), encoding='utf-8')
        self.assertFalse(SharePointGraphClient(local_cfg).enabled())

    def test_read_observations_parses_and_caches_by_etag(self):
        calls = []
        etag_state = {'etag': '"v1"'}

        def fake_http(method, url, headers=None, body=None, timeout=30):
            calls.append((method, url))
            if 'oauth2/v2.0/token' in url:
                return 200, {'access_token': 'tok-1', 'expires_in': 3600}
            if '$select=eTag' in url:
                return 200, {'eTag': etag_state['etag'], 'lastModifiedDateTime': '2026-12-08T07:00:00Z', 'name': '02.Scan_WO_Moulding_2026.xlsx'}
            if 'usedRange' in url:
                return 200, {
                    'rowIndex': 0,
                    'values': [
                        ['A', 'B', 'Mat', 'Qty', 'WO', 'Desc', '', '', '', '', '', '', 'ช่องจอด'],
                        ['', '', '220056797', 40, '601512022', '1859', '', '', '', '', '', '', 'A17'],
                    ],
                    'formulas': [
                        ['A', 'B', 'Mat', 'Qty', 'WO', 'Desc', '', '', '', '', '', '', 'ช่องจอด'],
                        ['', '', '220056797', 40, '601512022', '1859', '', '', '', '', '', '', 'A17'],
                    ],
                    'valueTypes': [
                        ['String'] * 13,
                        ['Empty', 'Empty', 'String', 'Integer', 'String', 'String', 'Empty', 'Empty', 'Empty', 'Empty', 'Empty', 'Empty', 'String'],
                    ],
                }
            raise AssertionError(f'Unexpected call: {method} {url}')

        client = SharePointGraphClient(self.settings, http_caller=fake_http, clock=lambda: 1000.0)
        first = client.read_observations('station1', 'Scan Mould', observations=True)
        self.assertEqual(len(first['records']), 1)
        rec = first['records'][0]
        self.assertEqual((rec['row'], rec['workOrder'], rec['materialCode'], rec['quantity']), (2, '601512022', '220056797', '40'))
        self.assertEqual(rec['positionCell']['value'], 'A17')
        self.assertEqual(first['fileIdentity'], graph_file_identity('drive-abc', 'item-02'))

        # Second call with same ETag must NOT re-fetch usedRange or token
        second = client.read_observations('station1', 'Scan Mould', observations=True)
        self.assertEqual(len(second['records']), 1)
        self.assertEqual(sum('usedRange' in u for _, u in calls), 1)
        self.assertEqual(sum('oauth2/v2.0/token' in u for _, u in calls), 1)

        # Changing ETag triggers fresh usedRange fetch
        etag_state['etag'] = '"v2"'
        client.read_observations('station1', 'Scan Mould', observations=True)
        self.assertEqual(sum('usedRange' in u for _, u in calls), 2)

    def test_write_column_m_happy_path_and_session_close(self):
        calls = []
        state = {'m1': '', 'm2': ''}

        def fake_http(method, url, headers=None, body=None, timeout=30):
            calls.append((method, url))
            if 'oauth2/v2.0/token' in url:
                return 200, {'access_token': 'tok-1', 'expires_in': 3600}
            if url.endswith('/createSession'):
                return 201, {'id': 'sess-99'}
            if url.endswith('/closeSession'):
                return 204, {}
            if "address='A2:M2'" in url:
                return 200, {
                    'values': [['', '', '220056797', 40, '601512022', '1859', '', '', '', '', '', '', state['m2']]],
                    'formulas': [['', '', '220056797', 40, '601512022', '1859', '', '', '', '', '', '', state['m2']]],
                }
            if "address='M1'" in url and method == 'GET':
                return 200, {'values': [[state['m1']]], 'formulas': [[state['m1']]]}
            if "address='M1'" in url and method == 'PATCH':
                state['m1'] = json.loads(body.decode('utf-8'))['values'][0][0]
                return 200, {'values': [[state['m1']]]}
            if "address='M2'" in url and method == 'PATCH':
                state['m2'] = json.loads(body.decode('utf-8'))['values'][0][0]
                return 200, {'values': [[state['m2']]]}
            if "address='M2'" in url and method == 'GET':
                return 200, {'values': [[state['m2']]]}
            raise AssertionError(f'Unexpected call: {method} {url}')

        client = SharePointGraphClient(self.settings, http_caller=fake_http, clock=lambda: 1000.0)
        job = {
            'row': 2,
            'position': 'A16',
            'sheet': 'Scan Mould',
            'record': {
                'workOrder': '601512022',
                'materialCode': '220056797',
                'description': '1859',
                'quantity': '40',
                'sourceCells': _sample_source_cells(),
            },
        }
        outcome = client.write_column_m(job)
        self.assertEqual(outcome, {'status': 'saved', 'cell': 'M2', 'position': 'A16'})
        self.assertEqual(state, {'m1': 'ช่องจอด', 'm2': 'A16'})
        self.assertTrue(any(u.endswith('/closeSession') for _, u in calls))

    def test_write_column_m_rejects_conflict_and_row_changed_without_patching(self):
        patched = []

        def make_http(m_val='', m_form='', qty=40):
            def fake_http(method, url, headers=None, body=None, timeout=30):
                if method == 'PATCH':
                    patched.append(url)
                if 'oauth2/v2.0/token' in url:
                    return 200, {'access_token': 'tok-1', 'expires_in': 3600}
                if url.endswith('/createSession'):
                    return 201, {'id': 'sess-1'}
                if url.endswith('/closeSession'):
                    return 204, {}
                if "address='A2:M2'" in url:
                    return 200, {
                        'values': [['', '', '220056797', qty, '601512022', '1859', '', '', '', '', '', '', m_val]],
                        'formulas': [['', '', '220056797', qty, '601512022', '1859', '', '', '', '', '', '', m_form or m_val]],
                    }
                if "address='M1'" in url:
                    return 200, {'values': [['ช่องจอด']], 'formulas': [['ช่องจอด']]}
                raise AssertionError(f'Unexpected call: {method} {url}')
            return fake_http

        job = {
            'row': 2,
            'position': 'A16',
            'sheet': 'Scan Mould',
            'record': {
                'workOrder': '601512022',
                'materialCode': '220056797',
                'description': '1859',
                'quantity': '40',
                'sourceCells': _sample_source_cells(),
            },
        }
        c1 = SharePointGraphClient(self.settings, http_caller=make_http(m_val='B25'), clock=lambda: 1000.0)
        self.assertEqual(c1.write_column_m(job), {'status': 'review', 'reason': 'position-conflict'})

        c2 = SharePointGraphClient(self.settings, http_caller=make_http(m_val='A16', m_form='=B2'), clock=lambda: 1000.0)
        self.assertEqual(c2.write_column_m(job), {'status': 'review', 'reason': 'destination-in-use'})

        c3 = SharePointGraphClient(self.settings, http_caller=make_http(qty=99), clock=lambda: 1000.0)
        self.assertEqual(c3.write_column_m(job), {'status': 'review', 'reason': 'row-changed'})
        self.assertEqual(patched, [])

    def test_excel_records_and_locked_sources_use_active_graph_client(self):
        def fake_http(method, url, headers=None, body=None, timeout=30):
            if 'oauth2/v2.0/token' in url:
                return 200, {'access_token': 'tok-1', 'expires_in': 3600}
            if '$select=eTag' in url:
                return 200, {'eTag': '"v1"', 'lastModifiedDateTime': '2026-12-08T07:00:00Z', 'name': 'book.xlsx'}
            if 'usedRange' in url:
                return 200, {'rowIndex': 0, 'values': [['Header']], 'formulas': [['Header']], 'valueTypes': [['String']]}
            raise AssertionError(f'Unexpected call: {method} {url}')

        graph = SharePointGraphClient(self.settings, http_caller=fake_http, clock=lambda: 1000.0)
        reader = ExcelRecords(config_path=self.root / 'unused.json', graph_client=graph)
        with locked_sources(reader) as snaps:
            self.assertEqual(set(snaps.keys()), {'station1', 'paint'})
            self.assertEqual(snaps['station1']['fileIdentity'], graph_file_identity('drive-abc', 'item-02'))

    def test_auto_retry_cleared_m_flag_defaults_false(self):
        wb_cfg = self.root / 'wb.json'
        wb_cfg.write_text(json.dumps({'enabled': True, 'station1': str(self.root / 'a.xlsx')}), encoding='utf-8')
        worker = ExcelWriteback(settings=wb_cfg)
        self.assertFalse(worker.auto_retry_cleared_m())
        wb_cfg.write_text(json.dumps({'enabled': True, 'station1': str(self.root / 'a.xlsx'), 'autoRetryClearedM': True}), encoding='utf-8')
        self.assertTrue(worker.auto_retry_cleared_m())

    def test_delegated_device_code_login_refresh_and_resolve_share(self):
        token_cache = self.root / 'token.json'
        del_cfg = self.root / 'delegated.json'
        del_cfg.write_text(json.dumps({
            'mode': 'sharepoint-graph',
            'authFlow': 'delegated',
            'tenantId': 'consumers',
            'clientId': 'public-client-123',
            'tokenCachePath': str(token_cache),
            'files': {},
        }), encoding='utf-8')

        poll_count = {'n': 0}
        now = {'t': 2000.0}

        def fake_http(method, url, headers=None, body=None, timeout=30):
            if url.endswith('/devicecode'):
                return 200, {'device_code': 'dc-1', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin', 'interval': 2, 'expires_in': 600, 'message': 'Sign in'}
            if url.endswith('/token'):
                text = body.decode('utf-8')
                if 'grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Adevice_code' in text:
                    poll_count['n'] += 1
                    if poll_count['n'] == 1:
                        return 400, {'error': 'authorization_pending'}
                    return 200, {'access_token': 'del-tok-1', 'refresh_token': 'ref-1', 'expires_in': 3600}
                if 'grant_type=refresh_token' in text:
                    return 200, {'access_token': 'del-tok-2', 'refresh_token': 'ref-2', 'expires_in': 3600}
            if '/shares/u!' in url and url.endswith('file,folder'):
                self.assertEqual(headers.get('Authorization'), 'Bearer del-tok-2')
                return 200, {
                    'value': [
                        {'id': 'id-02', 'name': '02.Scan_WO_Moulding_2026.xlsx', 'parentReference': {'driveId': 'drv-1'}},
                        {'id': 'id-txt', 'name': 'readme.txt', 'parentReference': {'driveId': 'drv-1'}},
                    ]
                }
            raise AssertionError(f'Unexpected call: {method} {url}')

        client = SharePointGraphClient(del_cfg, http_caller=fake_http, clock=lambda: now['t'])
        printed = []
        res = client.device_code_login(printer=printed.append, sleeper=lambda _: None)
        self.assertTrue(res['signedIn'])
        self.assertTrue(token_cache.exists())
        self.assertEqual(printed, ['Sign in'])

        # Advance clock past expiry so next call refreshes via refresh_token
        now['t'] = 9000.0
        share_url = 'https://1drv.ms/f/c/e9d89b958566a130/test'
        self.assertTrue(encode_share_url(share_url).startswith('u!'))
        items = client.resolve_shared_folder(share_url)
        self.assertEqual(items, [{'name': '02.Scan_WO_Moulding_2026.xlsx', 'driveId': 'drv-1', 'itemId': 'id-02'}])
        saved = json.loads(token_cache.read_text(encoding='utf-8'))
        self.assertEqual(saved['refresh_token'], 'ref-2')


if __name__ == '__main__':
    unittest.main()
