"""Optional Microsoft Graph API adapter for direct SharePoint Excel Co-Authoring.

Inactive by default: returns None unless output/sharepoint-graph.json sets
"mode": "sharepoint-graph". Keeps all SQL guardrails, A..L row-identity checks,
and column-M conflict checks identical to the local Excel COM adapter while
eliminating OneDrive Desktop sync lag and file-lock conflicts.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import threading
import time
from collections import Counter, deque
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from excel_records import PROFILES

ROOT = Path(__file__).resolve().parent
DEFAULT_GRAPH_SETTINGS = ROOT / 'output' / 'sharepoint-graph.json'
DEFAULT_TOKEN_CACHE = ROOT / 'output' / 'sharepoint-graph-token.json'
GRAPH_BASE = 'https://graph.microsoft.com/v1.0'
DELEGATED_SCOPE = 'Files.ReadWrite offline_access'
ALLOWED_M_HEADERS = ('ช่องจอด', 'Parking position', 'ตำแหน่งจอด')


def graph_file_identity(drive_id, item_id):
    return hashlib.sha256(f'graph:{drive_id}:{item_id}'.encode('utf-8')).hexdigest()


def encode_share_url(share_url):
    encoded = base64.urlsafe_b64encode(str(share_url).strip().encode('utf-8')).decode('ascii').rstrip('=')
    return 'u!' + encoded


def load_graph_config(settings_path=None):
    path = Path(settings_path or DEFAULT_GRAPH_SETTINGS)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get('mode') != 'sharepoint-graph':
        return None
    flow = data.get('authFlow') or 'client_credentials'
    if flow not in ('client_credentials', 'delegated'):
        raise ValueError('Invalid SharePoint Graph authFlow')
    if flow == 'delegated':
        if not data.get('clientId'):
            raise ValueError('Invalid SharePoint Graph configuration: clientId required')
        data = {**data, 'authFlow': 'delegated', 'tenantId': data.get('tenantId') or 'common', 'files': data.get('files') if isinstance(data.get('files'), dict) else {}}
        return data
    required = ('tenantId', 'clientId', 'driveId', 'files')
    if any(not data.get(k) for k in required) or not isinstance(data.get('files'), dict):
        raise ValueError('Invalid SharePoint Graph configuration')
    return {**data, 'authFlow': 'client_credentials'}


def _default_http(method, url, headers=None, body=None, timeout=30):
    req = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw.decode('utf-8')) if raw else {}
    except HTTPError as err:
        raw = err.read()
        try:
            payload = json.loads(raw.decode('utf-8')) if raw else {}
        except ValueError:
            payload = {'error': raw.decode('utf-8', errors='replace')}
        return err.code, payload
    except URLError as err:
        raise OSError(f'Graph network error: {err.reason}') from err


def _cell_text(val):
    if val is None or val == '':
        return ''
    if isinstance(val, bool):
        return 'TRUE' if val else 'FALSE'
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val.is_integer():
            return str(int(val))
        return format(Decimal(str(val)).normalize(), 'f')
    return str(val).strip()


def _cell_type(val, vtype=None):
    if val is None or val == '':
        return 'blank'
    if vtype in ('Double', 'Integer') or isinstance(val, (int, float)) and not isinstance(val, bool):
        return 'number'
    return 'text'


def _formula_body(formula_val):
    if isinstance(formula_val, str) and formula_val.startswith('='):
        return formula_val[1:]
    return None


class SharePointGraphClient:
    def __init__(self, settings_path=None, http_caller=None, clock=None):
        self.settings_path = Path(settings_path or DEFAULT_GRAPH_SETTINGS)
        self._http = http_caller or _default_http
        self._clock = clock or time.time
        self._token_lock = threading.Lock()
        self._token = None
        self._token_expires = 0.0
        self._cache_lock = threading.Lock()
        self._cache = {}

    def config(self):
        return load_graph_config(self.settings_path)

    def enabled(self):
        return self.config() is not None

    def file_spec(self, source):
        cfg = self.config()
        if not cfg:
            return None
        spec = cfg['files'].get(source)
        if not isinstance(spec, dict) or not spec.get('itemId'):
            return None
        drive_id = spec.get('driveId') or cfg.get('driveId')
        if not drive_id:
            return None
        return {
            'driveId': drive_id,
            'itemId': spec['itemId'],
            'sheet': spec.get('sheet'),
            'name': spec.get('name') or f'{source}.xlsx',
        }

    def file_identity(self, source):
        spec = self.file_spec(source)
        if not spec:
            return None
        return graph_file_identity(spec['driveId'], spec['itemId'])

    def _token_cache_path(self, cfg):
        return Path(cfg.get('tokenCachePath') or DEFAULT_TOKEN_CACHE)

    def _save_delegated_token(self, cfg, access_token, refresh_token, expires_at):
        cache_path = self._token_cache_path(cfg)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({'access_token': access_token, 'refresh_token': refresh_token, 'expires_at': expires_at}, indent=2) + '\n',
            encoding='utf-8',
        )

    def _delegated_access_token(self, cfg, now):
        cache_path = self._token_cache_path(cfg)
        cached = {}
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError, TypeError):
                cached = {}
        if cached.get('access_token') and now < float(cached.get('expires_at', 0)) - 60:
            self._token = cached['access_token']
            self._token_expires = float(cached['expires_at'])
            return self._token
        refresh_token = cached.get('refresh_token')
        if not refresh_token:
            raise RuntimeError('Delegated Graph sign-in required; run: python sharepoint_graph.py --login')
        token_url = f"https://login.microsoftonline.com/{quote(cfg['tenantId'])}/oauth2/v2.0/token"
        form = urlencode({
            'client_id': cfg['clientId'],
            'grant_type': 'refresh_token',
            'refresh_token': refresh_token,
            'scope': cfg.get('scope') or DELEGATED_SCOPE,
        }).encode('utf-8')
        status, payload = self._http(
            'POST',
            token_url,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            body=form,
            timeout=15,
        )
        if status != 200 or not payload.get('access_token'):
            raise RuntimeError('Delegated Graph token refresh failed; run: python sharepoint_graph.py --login')
        expires_at = now + int(payload.get('expires_in', 3600))
        new_refresh = payload.get('refresh_token') or refresh_token
        self._token = payload['access_token']
        self._token_expires = expires_at
        self._save_delegated_token(cfg, self._token, new_refresh, expires_at)
        return self._token

    def _access_token(self, cfg):
        now = self._clock()
        with self._token_lock:
            if self._token and now < self._token_expires - 60:
                return self._token
            if cfg.get('authFlow') == 'delegated':
                return self._delegated_access_token(cfg, now)
            secret_env = cfg.get('clientSecretEnv') or 'TROLLEY_GRAPH_CLIENT_SECRET'
            secret = os.environ.get(secret_env)
            if not secret:
                raise RuntimeError(f'Missing Graph client secret in env {secret_env}')
            token_url = f"https://login.microsoftonline.com/{quote(cfg['tenantId'])}/oauth2/v2.0/token"
            form = urlencode({
                'client_id': cfg['clientId'],
                'client_secret': secret,
                'scope': 'https://graph.microsoft.com/.default',
                'grant_type': 'client_credentials',
            }).encode('utf-8')
            status, payload = self._http(
                'POST',
                token_url,
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                body=form,
                timeout=15,
            )
            if status != 200 or not payload.get('access_token'):
                raise RuntimeError('Graph authentication failed')
            self._token = payload['access_token']
            self._token_expires = now + int(payload.get('expires_in', 3600))
            return self._token

    def device_code_login(self, printer=print, sleeper=time.sleep):
        cfg = self.config()
        if not cfg or cfg.get('authFlow') != 'delegated':
            raise RuntimeError('Set "authFlow": "delegated" in output/sharepoint-graph.json before --login')
        dc_url = f"https://login.microsoftonline.com/{quote(cfg['tenantId'])}/oauth2/v2.0/devicecode"
        form = urlencode({'client_id': cfg['clientId'], 'scope': cfg.get('scope') or DELEGATED_SCOPE}).encode('utf-8')
        status, dc = self._http('POST', dc_url, headers={'Content-Type': 'application/x-www-form-urlencoded'}, body=form, timeout=15)
        if status != 200 or not dc.get('device_code'):
            raise RuntimeError(f"Device code request failed: {dc.get('error_description') or dc}")
        printer(dc.get('message') or f"Open {dc.get('verification_uri')} and enter code: {dc.get('user_code')}")
        interval = max(2, int(dc.get('interval', 5)))
        deadline = self._clock() + int(dc.get('expires_in', 900))
        token_url = f"https://login.microsoftonline.com/{quote(cfg['tenantId'])}/oauth2/v2.0/token"
        while self._clock() < deadline:
            sleeper(interval)
            poll = urlencode({
                'grant_type': 'urn:ietf:params:oauth:grant-type:device_code',
                'client_id': cfg['clientId'],
                'device_code': dc['device_code'],
            }).encode('utf-8')
            st, tok = self._http('POST', token_url, headers={'Content-Type': 'application/x-www-form-urlencoded'}, body=poll, timeout=15)
            if st == 200 and tok.get('access_token'):
                expires_at = self._clock() + int(tok.get('expires_in', 3600))
                self._token = tok['access_token']
                self._token_expires = expires_at
                self._save_delegated_token(cfg, self._token, tok.get('refresh_token', ''), expires_at)
                return {'signedIn': True, 'tokenCache': str(self._token_cache_path(cfg))}
            err = tok.get('error')
            if err == 'authorization_pending':
                continue
            if err == 'slow_down':
                interval += 5
                continue
            raise RuntimeError(f"Device code sign-in failed: {tok.get('error_description') or err}")
        raise RuntimeError('Device code sign-in timed out')

    def resolve_shared_folder(self, share_url):
        token_id = encode_share_url(share_url)
        st, payload = self._graph_json(
            'GET',
            f'/shares/{quote(token_id, safe="!")}/driveItem/children?$select=id,name,parentReference,file,folder',
            timeout=20,
        )
        if st != 200:
            raise OSError(f'Could not list shared folder ({st}): {payload}')
        results = []
        for item in payload.get('value', []):
            name = str(item.get('name') or '')
            if not name.lower().endswith('.xlsx'):
                continue
            drive_id = (item.get('parentReference') or {}).get('driveId') or ''
            results.append({'name': name, 'driveId': drive_id, 'itemId': item.get('id', '')})
        return results

    def _graph_json(self, method, path, body=None, session_id=None, timeout=30):
        cfg = self.config()
        if not cfg:
            raise RuntimeError('SharePoint Graph mode is not configured')
        token = self._access_token(cfg)
        headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
        if session_id:
            headers['workbook-session-id'] = session_id
        encoded = None
        if body is not None:
            headers['Content-Type'] = 'application/json'
            encoded = json.dumps(body, ensure_ascii=False).encode('utf-8')
        return self._http(method, GRAPH_BASE + path, headers=headers, body=encoded, timeout=timeout)

    def item_metadata(self, source):
        spec = self.file_spec(source)
        if not spec:
            raise ValueError(f'Graph source not configured: {source}')
        path = f"/drives/{quote(spec['driveId'])}/items/{quote(spec['itemId'])}?$select=eTag,lastModifiedDateTime,size,name"
        status, payload = self._graph_json('GET', path, timeout=15)
        if status != 200:
            raise OSError(f'Graph metadata unavailable ({status})')
        return spec, payload

    def read_observations(self, source, sheet, observations=True):
        if source not in PROFILES or sheet not in PROFILES[source]['sheets']:
            raise ValueError('Choose a configured source and sheet')
        snapshot_started = datetime.now(timezone.utc).isoformat()
        spec, meta = self.item_metadata(source)
        etag = str(meta.get('eTag') or '')
        modified = str(meta.get('lastModifiedDateTime') or datetime.now(timezone.utc).isoformat())
        cache_key = (source, sheet, bool(observations))
        fingerprint = (spec['driveId'], spec['itemId'], etag, modified)
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached is not None and cached[0] == fingerprint:
                return {**cached[1], 'snapshotStartedAt': snapshot_started, 'readAt': datetime.now(timezone.utc).isoformat()}

        ws = quote(sheet, safe='')
        range_path = f"/drives/{quote(spec['driveId'])}/items/{quote(spec['itemId'])}/workbook/worksheets('{ws}')/usedRange?$select=values,formulas,valueTypes,rowIndex"
        status, rng = self._graph_json('GET', range_path, timeout=45)
        if status != 200 or not isinstance(rng.get('values'), list):
            raise OSError(f'Graph worksheet read failed ({status})')

        parsed = self._parse_grid(rng, source, sheet, observations=observations)
        digest = hashlib.sha256(json.dumps(rng.get('values', []), ensure_ascii=False).encode('utf-8')).hexdigest()
        payload = {
            **parsed,
            'sourceId': source,
            'sheet': sheet,
            'filename': meta.get('name') or spec['name'],
            'fileIdentity': graph_file_identity(spec['driveId'], spec['itemId']),
            'sha256': digest,
            'snapshotStartedAt': snapshot_started,
            'readAt': datetime.now(timezone.utc).isoformat(),
            'fileModifiedAt': modified,
            'readOnly': True,
            'historicalOnly': True,
        }
        with self._cache_lock:
            self._cache[cache_key] = (fingerprint, payload)
        return payload

    def _parse_grid(self, rng, source, sheet, observations=True):
        values_grid = rng.get('values') or []
        formulas_grid = rng.get('formulas') or []
        types_grid = rng.get('valueTypes') or []
        start_row = int(rng.get('rowIndex', 0)) + 1
        order_col, material_col, description_col, quantity_col = PROFILES[source]['sheets'][sheet]
        cols = 'ABCDEFGHIJKLM'
        recent = [] if observations else deque(maxlen=100)
        counts = Counter()
        invalid = 0
        total = 0

        for idx, row_vals in enumerate(values_grid):
            number = start_row + idx
            if number <= 1:
                continue
            row_forms = formulas_grid[idx] if idx < len(formulas_grid) else []
            row_types = types_grid[idx] if idx < len(types_grid) else []
            values = {}
            source_cells = {c: {'type': 'blank', 'value': '', 'formula': None} for c in 'ABCDEFGHIJKL'}
            position_cell = {'value': '', 'formula': None}
            for col_idx, col_name in enumerate(cols):
                raw_v = row_vals[col_idx] if col_idx < len(row_vals) else None
                raw_f = row_forms[col_idx] if col_idx < len(row_forms) else None
                raw_t = row_types[col_idx] if col_idx < len(row_types) else None
                text = _cell_text(raw_v)
                formula = _formula_body(raw_f)
                if observations and col_name == 'M':
                    position_cell = {'value': text, 'formula': formula}
                elif observations and col_name in source_cells:
                    source_cells[col_name] = {'type': _cell_type(raw_v, raw_t), 'value': text, 'formula': formula}
                if text != '':
                    values[col_name] = text

            order = values.get(order_col, '')
            if re.fullmatch(r'60[0-9]{7}', order):
                raw_qty = values.get(quantity_col, '')
                try:
                    qty = Decimal(raw_qty)
                    valid = qty.is_finite() and 0 < qty < Decimal('1000000000000000') and qty == qty.quantize(Decimal('.001'))
                except InvalidOperation:
                    valid = False
                if valid:
                    rec = {
                        'row': number,
                        'workOrder': order,
                        'materialCode': values.get(material_col) if material_col else None,
                        'description': values.get(description_col) or None,
                        'quantity': format(qty.normalize(), 'f'),
                        'unit': 'sets',
                    }
                    if observations:
                        rec['sourceCells'] = source_cells
                        rec['positionCell'] = position_cell
                    recent.append(rec)
                    counts[order] += 1
                    total += 1
                else:
                    invalid += 1
                    if observations:
                        recent.append({
                            'row': number,
                            'workOrder': order,
                            'materialCode': values.get(material_col) if material_col else None,
                            'description': values.get(description_col) or None,
                            'quantity': raw_qty,
                            'unit': 'sets',
                        })
            elif observations and any(values.get(c, '') not in ('', '0', '0.0') for c in (order_col, material_col, description_col, quantity_col) if c):
                recent.append({
                    'row': number,
                    'workOrder': order,
                    'materialCode': values.get(material_col) if material_col else None,
                    'description': values.get(description_col) or None,
                    'quantity': values.get(quantity_col, ''),
                    'unit': 'sets',
                })

        records = [{**r, 'occurrences': counts[r['workOrder']]} for r in reversed(recent)]
        return {
            'records': records,
            'totalValidRows': total,
            'invalidRows': invalid,
            'duplicateWorkOrders': sum(n > 1 for n in counts.values()),
            'limit': None if observations else 100,
        }

    def write_column_m(self, job):
        row = int(job.get('row', 0))
        position = str(job.get('position', ''))
        sheet = str(job.get('sheet', ''))
        expected = job.get('record') or {}
        if row < 2 or row > 1048576 or not re.fullmatch(r'(?:A(?:[1-9]|1[0-9]|20)|[BC](?:[1-9]|1[0-6]))', position) or sheet != 'Scan Mould':
            return {'status': 'review', 'reason': 'invalid-job'}
        source_cells = expected.get('sourceCells')
        if not isinstance(source_cells, dict) or len(source_cells) != 12:
            return {'status': 'review', 'reason': 'row-identity-missing'}

        spec = self.file_spec('station1')
        if not spec:
            return {'status': 'pending', 'reason': 'excel-unavailable'}
        base = f"/drives/{quote(spec['driveId'])}/items/{quote(spec['itemId'])}/workbook"
        ws = quote(sheet, safe='')

        st, sess = self._graph_json('POST', f'{base}/createSession', body={'persistChanges': True}, timeout=20)
        if st not in (200, 201) or not sess.get('id'):
            return {'status': 'pending', 'reason': 'workbook-locked' if st in (409, 423) else 'excel-unavailable'}
        session_id = sess['id']

        try:
            st, row_rng = self._graph_json(
                'GET',
                f"{base}/worksheets('{ws}')/range(address='A{row}:M{row}')?$select=values,formulas,valueTypes",
                session_id=session_id,
                timeout=20,
            )
            if st != 200 or not row_rng.get('values'):
                return {'status': 'pending', 'reason': 'excel-unavailable'}
            st, hdr_rng = self._graph_json(
                'GET',
                f"{base}/worksheets('{ws}')/range(address='M1')?$select=values,formulas",
                session_id=session_id,
                timeout=20,
            )
            if st != 200 or not hdr_rng.get('values'):
                return {'status': 'pending', 'reason': 'excel-unavailable'}

            vals = row_rng['values'][0]
            forms = (row_rng.get('formulas') or [[]])[0]
            for idx, col in enumerate('ABCDEFGHIJKL'):
                orig = source_cells.get(col)
                if not isinstance(orig, dict):
                    return {'status': 'review', 'reason': 'row-identity-missing'}
                actual_val = _cell_text(vals[idx] if idx < len(vals) else None)
                actual_form = _formula_body(forms[idx] if idx < len(forms) else None)
                if orig.get('formula'):
                    if actual_form != str(orig['formula']):
                        return {'status': 'review', 'reason': 'row-changed'}
                elif actual_form is not None:
                    return {'status': 'review', 'reason': 'row-changed'}
                if orig.get('type') == 'number':
                    try:
                        if abs(Decimal(str(orig.get('value', ''))) - Decimal(actual_val)) > Decimal('0.000000001'):
                            return {'status': 'review', 'reason': 'row-changed'}
                    except InvalidOperation:
                        return {'status': 'review', 'reason': 'row-changed'}
                elif actual_val != str(orig.get('value', '')).strip():
                    return {'status': 'review', 'reason': 'row-changed'}

            if (
                _cell_text(vals[4]) != str(expected.get('workOrder', ''))
                or _cell_text(vals[2]) != str(expected.get('materialCode', ''))
                or _cell_text(vals[5]) != str(expected.get('description', '')).strip()
            ):
                return {'status': 'review', 'reason': 'row-changed'}
            try:
                if Decimal(_cell_text(vals[3])) != Decimal(str(expected.get('quantity', ''))):
                    return {'status': 'review', 'reason': 'row-changed'}
            except InvalidOperation:
                return {'status': 'review', 'reason': 'row-changed'}

            m_val = _cell_text(vals[12] if len(vals) > 12 else None)
            m_form = _formula_body(forms[12] if len(forms) > 12 else None)
            h_val = _cell_text(hdr_rng['values'][0][0])
            h_form = _formula_body((hdr_rng.get('formulas') or [[None]])[0][0])
            if m_form is not None or h_form is not None:
                return {'status': 'review', 'reason': 'destination-in-use'}
            if h_val and h_val not in ALLOWED_M_HEADERS:
                return {'status': 'review', 'reason': 'column-m-in-use'}
            if m_val and m_val != position:
                return {'status': 'review', 'reason': 'position-conflict'}

            if not h_val:
                st, _ = self._graph_json(
                    'PATCH',
                    f"{base}/worksheets('{ws}')/range(address='M1')",
                    body={'values': [['ช่องจอด']]},
                    session_id=session_id,
                    timeout=20,
                )
                if st != 200:
                    return {'status': 'pending', 'reason': 'excel-unavailable'}

            if m_val != position:
                st, _ = self._graph_json(
                    'PATCH',
                    f"{base}/worksheets('{ws}')/range(address='M{row}')",
                    body={'values': [[position]]},
                    session_id=session_id,
                    timeout=20,
                )
                if st != 200:
                    return {'status': 'pending', 'reason': 'workbook-locked' if st in (409, 423) else 'excel-unavailable'}

            st, verify = self._graph_json(
                'GET',
                f"{base}/worksheets('{ws}')/range(address='M{row}')?$select=values",
                session_id=session_id,
                timeout=20,
            )
            if st != 200 or _cell_text((verify.get('values') or [[None]])[0][0]) != position:
                return {'status': 'pending', 'reason': 'save-not-verified'}

            with self._cache_lock:
                self._cache.pop(('station1', sheet, True), None)
                self._cache.pop(('station1', sheet, False), None)
            return {'status': 'saved', 'cell': f'M{row}', 'position': position}
        finally:
            try:
                self._graph_json('POST', f'{base}/closeSession', body={}, session_id=session_id, timeout=10)
            except Exception:
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description='SharePoint / OneDrive Microsoft Graph Excel helper')
    parser.add_argument('--login', action='store_true', help='Sign in via Microsoft Device Code Flow (delegated mode)')
    parser.add_argument('--resolve-share', metavar='URL', help='List .xlsx driveId/itemId inside a 1drv.ms or SharePoint shared folder URL')
    parser.add_argument('--check', action='store_true', help='Verify Graph token and metadata for configured files')
    args = parser.parse_args(argv)
    client = SharePointGraphClient()
    if args.login:
        result = client.device_code_login()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.resolve_share:
        items = client.resolve_shared_folder(args.resolve_share)
        print(json.dumps({'workbooks': items}, ensure_ascii=False, indent=2))
        return 0
    if args.check:
        cfg = client.config()
        if not cfg:
            print('SharePoint Graph mode is not enabled in output/sharepoint-graph.json')
            return 1
        out = {}
        for key in cfg.get('files', {}):
            _, meta = client.item_metadata(key)
            out[key] = {'name': meta.get('name'), 'lastModifiedDateTime': meta.get('lastModifiedDateTime'), 'size': meta.get('size')}
        print(json.dumps({'status': 'ok', 'authFlow': cfg.get('authFlow'), 'files': out}, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
