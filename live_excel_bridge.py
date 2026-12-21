"""Ultra-fast Live Microsoft 365 Excel Co-Authoring bridge.

Reads live SharePoint Co-Authoring tail snapshots written every ~2s by open-sharepoint-live.ps1
(1ms read, zero PowerShell spawns, zero SQL lock contention!) and writes Column M via
POST http://127.0.0.1:4189/write-m (~80ms direct into the open Excel Co-Authoring workbook).
"""
import hashlib
import json
import re
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE_FILE = ROOT / 'output' / 'live-coauthor-cache.json'
BRIDGE_URL = 'http://127.0.0.1:4189'
PROFILES_COLS = {
    ('station1', 'Scan Mould'): ('E', 'C', 'F', 'D'),
    ('grind', 'COMEC IAM'): ('E', None, 'D', 'F'),
    ('grind', 'COMEC OE'): ('E', None, 'D', 'F'),
    ('paint', 'PAINT IAM'): ('D', 'E', 'F', 'G'),
    ('paint', 'PAINT OE'): ('D', 'E', 'F', 'G'),
}

_CACHE_LOCK = threading.Lock()
_LAST_SNAPSHOT = None
_LAST_MTIME = 0
_STICKY_LIVE_ROWS = {}
_ROW_SETTLE = {}  # (source, sheet, row_num) -> (fingerprint, first_seen_ts)
_SETTLE_SECONDS = 0.6


def coauthor_mode_enabled():
    try:
        cfg = json.loads((ROOT / 'output' / 'excel-writeback.json').read_text(encoding='utf-8-sig'))
        return isinstance(cfg, dict) and cfg.get('liveCoAuthorOnly') is True
    except (OSError, ValueError, TypeError):
        return False


def _load_snapshot(max_age=30.0):
    global _LAST_SNAPSHOT, _LAST_MTIME
    try:
        st = CACHE_FILE.stat()
    except OSError:
        return None
    with _CACHE_LOCK:
        if _LAST_SNAPSHOT is not None and st.st_mtime_ns == _LAST_MTIME:
            snap = _LAST_SNAPSHOT
        else:
            try:
                snap = json.loads(CACHE_FILE.read_text(encoding='utf-8-sig'))
                _LAST_SNAPSHOT = snap
                _LAST_MTIME = st.st_mtime_ns
            except (OSError, ValueError, TypeError):
                snap = _LAST_SNAPSHOT
    if not isinstance(snap, dict):
        return None
    updated = float(snap.get('updatedAt') or 0)
    if time.time() - updated > max_age:
        return None
    return snap


def open_workbooks(ttl=2.0):
    snap = _load_snapshot()
    if not snap:
        return {}
    wbs = snap.get('workbooks')
    return dict(wbs) if isinstance(wbs, dict) else {}


def active_coauthor_workbook(path_or_name):
    if not path_or_name:
        return None
    name = Path(str(path_or_name)).name.lower()
    wb = open_workbooks().get(name)
    if not wb:
        return None
    if wb.get('autoSaveOn') or str(wb.get('fullName', '')).lower().startswith('https://'):
        return wb
    return None


def _norm_identifier(cell):
    if not cell:
        return ''
    val = (cell.get('value') or '').strip()
    if not val:
        return ''
    if cell.get('type') == 'number':
        try:
            d = Decimal(val)
            if d.is_finite() and d == d.to_integral_value():
                val = format(d, 'f').split('.')[0]
        except InvalidOperation:
            pass
    return val


def _norm_quantity(cell):
    if not cell:
        return ''
    val = (cell.get('value') or '').strip()
    if not val:
        return ''
    try:
        d = Decimal(val)
        if d.is_finite():
            return format(d.normalize(), 'f')
    except InvalidOperation:
        pass
    return val


def _source_cells_from_live(raw_cells):
    out = {}
    for col in 'ABCDEFGHIJKL':
        c = raw_cells.get(col) or {'type': 'blank', 'value': '', 'formula': None}
        out[col] = {
            'type': c.get('type') if c.get('type') in ('blank', 'number', 'text') else 'text',
            'value': str(c.get('value') or ''),
            'formula': c.get('formula') if isinstance(c.get('formula'), str) else None,
        }
    return out


def _build_record(row_num, cells, source, sheet, observations):
    cols = PROFILES_COLS.get((source, sheet))
    if not cols:
        return None
    order_col, material_col, description_col, quantity_col = cols
    wo = _norm_identifier(cells.get(order_col))
    mat = _norm_identifier(cells.get(material_col)) if material_col else None
    desc_raw = _norm_identifier(cells.get(description_col)) if description_col else ''
    desc = desc_raw if desc_raw != '' else None
    qty = _norm_quantity(cells.get(quantity_col)) if quantity_col else ''

    valid_wo = bool(re.fullmatch(r'60[0-9]{7}', wo))
    valid_mat = (material_col is None) or bool(re.fullmatch(r'220[0-9]{6}', mat or ''))
    valid_qty = False
    try:
        amt = Decimal(qty)
        valid_qty = amt.is_finite() and 0 < amt < Decimal('1000000000000000') and amt == amt.quantize(Decimal('.001'))
    except InvalidOperation:
        pass

    if not observations:
        if not (valid_wo and valid_mat and valid_qty):
            return None
        if source == 'station1' and row_num >= 18095 and not desc:
            return None
        return {
            'row': row_num,
            'workOrder': wo,
            'materialCode': mat,
            'description': desc,
            'quantity': qty,
            'unit': 'sets',
            'occurrences': 1,
        }

    # For grind (03), Qty is a VLOOKUP against 'Database WO' which may be #N/A for newly tested WOs;
    # finishing_priority._grind_recorded() only needs valid_wo!
    if source == 'grind':
        if not valid_wo:
            return None
    elif not (valid_wo and valid_mat and valid_qty):
        return None
    elif source == 'station1' and row_num >= 18095 and not desc:
        return None
    if source == 'station1' and row_num >= 18095 and not (cells.get('M') or {}).get('value'):
        fp = tuple((col, str((cells.get(col) or {}).get('value') or '')) for col in 'CDEFGHI')
        key = (source, sheet, row_num)
        now = time.time()
        prev = _ROW_SETTLE.get(key)
        if prev is None or prev[0] != fp:
            _ROW_SETTLE[key] = (fp, now)
            return None
        if now - prev[1] < _SETTLE_SECONDS:
            return None
    if source == 'paint' and row_num >= 24:
        fp = tuple((col, str((cells.get(col) or {}).get('value') or '')) for col in 'DEFG')
        key = (source, sheet, row_num)
        now = time.time()
        prev = _ROW_SETTLE.get(key)
        if prev is None or prev[0] != fp:
            _ROW_SETTLE[key] = (fp, now)
            return None
        if now - prev[1] < _SETTLE_SECONDS:
            return None
    rec = {
        'row': row_num,
        'workOrder': wo,
        'materialCode': mat,
        'description': desc,
        'quantity': qty,
        'unit': 'sets',
    }
    if source in ('station1', 'paint'):
        rec['sourceCells'] = _source_cells_from_live(cells)
    if source == 'station1' and sheet == 'Scan Mould':
        m_cell = cells.get('M') or {'type': 'blank', 'value': '', 'formula': None}
        rec['positionCell'] = {
            'type': m_cell.get('type') if m_cell.get('type') in ('blank', 'number', 'text') else 'blank',
            'value': str(m_cell.get('value') or ''),
            'formula': m_cell.get('formula') if isinstance(m_cell.get('formula'), str) else None,
        }
    return rec


def _same_core(a, b):
    if not a or not b:
        return False
    if (a.get('workOrder') or '') != (b.get('workOrder') or ''):
        return False
    if (a.get('materialCode') or '') != (b.get('materialCode') or ''):
        return False
    if (a.get('description') or '') != (b.get('description') or ''):
        return False
    try:
        return Decimal(str(a.get('quantity') or '0')) == Decimal(str(b.get('quantity') or '0'))
    except InvalidOperation:
        return str(a.get('quantity') or '') == str(b.get('quantity') or '')


def overlay_live_tail(base_payload, source, sheet, file_path, observations=False):
    """Overlay live Co-Authoring rows from output/live-coauthor-cache.json in ~1 millisecond."""
    snap = _load_snapshot()
    fname = Path(str(file_path)).name.lower()
    sticky_key = (fname, sheet, bool(observations))
    sheet_key = f'{fname}|{sheet}'
    live = (snap.get('sheets') or {}).get(sheet_key) if snap else None

    if not isinstance(live, dict):
        with _CACHE_LOCK:
            sticky = dict(_STICKY_LIVE_ROWS.get(sticky_key) or {})
        if not sticky:
            return base_payload
        by_row = {r['row']: r for r in (base_payload.get('records') or [])}
        for rnum, rec in sticky.items():
            if rnum not in by_row:
                by_row[rnum] = rec
        merged = [by_row[k] for k in sorted(by_row.keys(), reverse=True)]
        if not observations:
            merged = merged[:100]
        return {**base_payload, 'records': merged, 'coAuthorSticky': True}

    live_rows = live.get('rows') or []
    by_row = {r['row']: r for r in (base_payload.get('records') or [])}
    new_sticky = {}
    for item in live_rows:
        rnum = int(item['row'])
        rec = _build_record(rnum, item.get('cells') or {}, source, sheet, observations)
        if rec is None:
            continue
        existing = by_row.get(rnum)
        if existing and _same_core(existing, rec):
            merged_rec = dict(existing)
            if 'positionCell' in rec:
                merged_rec['positionCell'] = rec['positionCell']
            by_row[rnum] = merged_rec
            new_sticky[rnum] = merged_rec
        else:
            by_row[rnum] = rec
            new_sticky[rnum] = rec

    with _CACHE_LOCK:
        prev = _STICKY_LIVE_ROWS.setdefault(sticky_key, {})
        prev.update(new_sticky)

    merged = [by_row[k] for k in sorted(by_row.keys(), reverse=True)]
    if not observations:
        counts = Counter(r['workOrder'] for r in merged if r.get('workOrder'))
        for r in merged:
            r['occurrences'] = counts.get(r['workOrder'], 1)
        merged = merged[:100]

    tail_digest = hashlib.sha256(
        json.dumps(
            [new_sticky[k] for k in sorted(new_sticky.keys())],
            sort_keys=True,
            ensure_ascii=False,
        ).encode('utf-8')
    ).hexdigest()
    combined_sha = hashlib.sha256(f"{base_payload.get('sha256', '')}:{tail_digest}".encode('utf-8')).hexdigest()
    updated_iso = snap.get('updatedIso') or datetime.now(timezone.utc).isoformat()
    return {
        **base_payload,
        'records': merged,
        'sha256': combined_sha,
        'readAt': datetime.now(timezone.utc).isoformat(),
        'fileModifiedAt': updated_iso,
        'coAuthorLive': True,
    }


def write_column_m(job):
    """Write Column M via local HTTP bridge http://127.0.0.1:4189/write-m (~80ms)."""
    wb = active_coauthor_workbook(job.get('path'))
    if not wb:
        return None
    body = json.dumps(job, ensure_ascii=False).encode('utf-8')
    req = Request(
        f'{BRIDGE_URL}/write-m',
        data=body,
        headers={'Content-Type': 'application/json; charset=utf-8'},
        method='POST',
    )
    try:
        with urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, dict) and data.get('ok'):
                return {k: v for k, v in data.items() if k != 'ok'}
    except (OSError, ValueError, HTTPError, URLError):
        return None
    return None
