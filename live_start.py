"""Explicit host-only start boundaries. Never writes a workbook or moves a load."""
import base64
import getpass
import hashlib
import hmac
import json
import secrets
import time
from contextlib import contextmanager
from pathlib import Path

import pyodbc
from excel_records import ExcelRecords
from excel_writeback import ExcelWriteback, file_identity
from live_start_files import PROFILES, locked_sources
from parking_store import validate_initial
from placements import locks
from record_validation import Conflict
from scan_queue import normalize, stored_order
from sqlserver_store import connect, DEFAULT_DATABASE

ROOT = Path(__file__).resolve().parent
ACKNOWLEDGMENTS = {'historicalOnly', 'wholeLoad', 'authoritativeSources', 'inventoryAcknowledged'}

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()

@contextmanager
def rollback_while_guarded(db):
    try:
        yield
    except BaseException:
        db.rollback()
        raise

class LiveStartStore:
    def __init__(self, database=DEFAULT_DATABASE, reader=None, settings=None, writer=None,
                 secret=None, clock=None, file_locker=None):
        self.database = database
        self.reader = reader or ExcelRecords()
        self.settings = Path(settings or ROOT / 'output/supervisor-start.json')
        self.writer = writer or ExcelWriteback(database, self.reader)
        self.secret = secrets.token_bytes(32) if secret is None else secret
        self.clock = clock or time.time
        self.file_locker = file_locker or locked_sources

    def enabled(self):
        try:
            value = json.loads(self.settings.read_text(encoding='utf-8-sig'))
            return isinstance(value, dict) and set(value) == {'enabled'} and value['enabled'] is True
        except (OSError, ValueError, TypeError):
            return False

    def _token(self, manifest):
        encoded = base64.urlsafe_b64encode(canonical({'state': manifest, 'expires': self.clock() + 300}).encode()).decode()
        return encoded + '.' + hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()

    def _expected(self, token):
        try:
            encoded, signature = token.split('.')
            actual = hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, actual):
                raise ValueError('Invalid preview')
            decoded = json.loads(base64.b64decode(encoded, altchars=b'-_', validate=True))
            if self.clock() > decoded['expires']:
                raise Conflict('The preview expired. Read both sources again before confirming.')
            if not isinstance(decoded['state'], dict):
                raise ValueError('Invalid preview')
            return decoded['state']
        except (ValueError, KeyError, TypeError, UnicodeError) as error:
            raise ValueError('Invalid preview. Read both sources again.') from error

    def _state(self, db):
        sources = {}
        for source, revision, sha, identity, high, review, boundary, baseline in db.execute('SELECT SourceKey,Revision,LatestSha,FileIdentity,HighRow,ReviewRequired,EventBoundary,CONVERT(nvarchar(40),BaselineAt,127) FROM dbo.ScanSources ORDER BY SourceKey'):
            if source in ('station1:Scan Mould', 'paint:PAINT IAM'):
                sources[source.split(':', 1)[0]] = {'revision': revision, 'sha': sha, 'identity': identity,
                    'highRow': high, 'review': bool(review), 'boundary': boundary, 'baselineAt': baseline}
        positions = [list(row) for row in db.execute("""SELECT p.PositionId,p.State,p.Version,
          CASE WHEN p.LastConfirmedAt IS NOT NULL AND a.Action IN ('initial-confirmed','placement-confirmed','released','cancelled')
           AND ISNULL(JSON_VALUE(a.AfterState,'$.automatic'),'false')<>'true' THEN 1 ELSE 0 END
          FROM dbo.ParkingPositions p LEFT JOIN dbo.ParkingAudit a ON a.PositionId=p.PositionId AND a.PositionVersion=p.Version
          ORDER BY p.PositionId""")]
        assignments = [list(row) for row in db.execute('SELECT CONVERT(varchar(36),a.AssignmentId),a.State,a.PositionId,CASE WHEN c.AssignmentId IS NULL THEN 0 ELSE 1 END FROM dbo.ParkingAssignments a LEFT JOIN dbo.PlacementClaims c ON c.AssignmentId=a.AssignmentId WHERE a.EndedAt IS NULL ORDER BY a.AssignmentId')]
        outbox = [list(row) for row in db.execute("SELECT CONVERT(varchar(36),AssignmentId),State FROM dbo.ExcelPositionWrites WHERE State IN ('pending','review') ORDER BY AssignmentId")]
        event_max = db.execute('SELECT COALESCE(MAX(EventId),0) FROM dbo.IncomingScanEvents').fetchone()[0]
        return {'sources': sources, 'eventMax': event_max, 'inventory': digest(positions), 'assignments': digest(assignments),
            'outbox': digest(outbox)}, positions, assignments, outbox

    def _files(self):
        files, public, blockers = {}, [], []
        try:
            configuration = self.reader.configuration()
        except (OSError, ValueError, TypeError):
            configuration = {}
        for profile, sheet in PROFILES:
            try:
                path = configuration[profile]
                data = self.reader.read_observations(profile, sheet)
                rows = normalize(data['records'])
                files[profile] = {'identity': file_identity(path), 'sha': data['sha256']}
                public.append({'source': profile, 'sheet': sheet, 'filename': Path(path).name, 'available': True, 'historicalRows': len(rows),
                    'completeRows': sum(value['complete'] for value, _ in rows.values()),
                    'fileModifiedAt': data['fileModifiedAt'], 'readAt': data['readAt'], 'sha256': data['sha256'], 'snapshotHighRow': max(rows, default=0)})
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                blockers.append('The Moulding source is unavailable or invalid.' if profile == 'station1' else 'The PAINT IAM source is unavailable or invalid.')
                public.append({'source': profile, 'sheet': sheet, 'available': False, 'historicalRows': None,
                    'filename': Path(configuration[profile]).name if profile in configuration else None,
                    'completeRows': None, 'snapshotHighRow': 0, 'fileModifiedAt': None, 'readAt': None, 'sha256': None})
        if len(files) == 2 and files['station1']['identity'] == files['paint']['identity']:
            blockers.append('Moulding and Paint must use different source files.')
        return files, public, blockers

    def _writer_status(self):
        try:
            value=self.writer.status()
            return {'enabled':value.get('enabled') is True,'access':value.get('access') if value.get('access') in ('available','blocked','disabled') else 'unavailable','column':'M'}
        except (OSError, ValueError, RuntimeError, pyodbc.Error):
            return {'enabled':False,'access':'unavailable','column':'M'}

    def _blockers(self, state, positions, assignments, outbox, writer=None):
        blockers = []
        if not self.enabled():
            blockers.append('Supervisor start is disabled on this PC.')
        if not any(row[3] and row[1] in ('available', 'occupied') for row in positions):
            blockers.append('Confirm at least one parking space on the floor.')
        if any(row[1] == 'reserved' or row[3] for row in assignments):
            blockers.append('Complete active reservations and scan-linked placements before starting.')
        if outbox:
            blockers.append('Resolve pending or reviewed Excel writes before starting.')
        if set(state['sources']) != {'station1', 'paint'} or any(not value['baselineAt'] for value in state['sources'].values()):
            blockers.append('Both source observers must have a saved historical baseline.')
        writer=self._writer_status() if writer is None else writer
        if writer['access']=='unavailable':
            blockers.append('Excel column M saving could not be checked.')
        elif not writer['enabled'] or writer['access']!='available':
            blockers.append('Excel column M saving is blocked or disabled.')
        return blockers

    def preview(self):
        files, sources, blockers = self._files()
        with connect(self.database) as db:
            locks(db)
            state, positions, assignments, outbox = self._state(db)
            writer=self._writer_status()
            blockers += self._blockers(state, positions, assignments, outbox, writer)
        for source in sources:
            source['reviewRequired'] = state['sources'].get(source['source'], {}).get('review', True)
            source['highRow'] = max(source['snapshotHighRow'], state['sources'].get(source['source'], {}).get('highRow', 0))
        manifest = {**state, 'files': files}
        counts = {'checked': sum(bool(row[3]) and row[1] in ('available', 'occupied') for row in positions),
            'needsCheck': sum(not row[3] or row[1] not in ('available','occupied') for row in positions), 'total': len(positions)}
        return {'storage': 'sqlserver', 'enabled': self.enabled(), 'sources': sources, 'writer':writer, 'inventory': counts, 'eventBoundary': state['eventMax'],
            'blockers': blockers, 'token': self._token(manifest), 'expiresAt': self.clock() + 300}

    def _payload(self, payload):
        fields = {'token', 'requestId', 'reportedBy', 'reason'} | ACKNOWLEDGMENTS
        if not isinstance(payload, dict) or set(payload) != fields or any(payload[key] is not True for key in ACKNOWLEDGMENTS):
            raise ValueError('All start acknowledgments are required')
        token = payload['token']
        if not isinstance(token, str) or not 1 <= len(token) <= 12000:
            raise ValueError('Invalid preview')
        validated = validate_initial('A1', {'expectedVersion': 0, 'status': 'available', 'load': None,
            **{key: payload[key] for key in ('requestId', 'reportedBy', 'reason')}})
        return {**payload, **{key: validated[key] for key in ('requestId', 'reportedBy', 'reason')}}

    def apply(self, payload):
        value = self._payload(payload)
        with connect(self.database) as db:
            locks(db)
            previous = db.execute('SELECT RequestData,Receipt FROM dbo.LiveTrackingStarts WHERE StartId=?', value['requestId']).fetchone()
            if previous:
                if json.loads(previous[0]) != value:
                    raise ValueError('Request ID reused with different start details')
                return json.loads(previous[1])
            held = db.execute("DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='TrolleyExcelColumnM',@LockMode='Exclusive',@LockOwner='Transaction',@LockTimeout=0; SELECT @r;").fetchone()[0]
            if held < 0:
                raise Conflict('The Excel writer is busy. Wait and refresh the preview.')
            expected = self._expected(value['token'])
            state, positions, assignments, outbox = self._state(db)
            if state != {key: expected.get(key) for key in state}:
                raise Conflict('Sources or parking changed. Read a new preview before confirming.')
            blockers = self._blockers(state, positions, assignments, outbox)
            if blockers:
                raise Conflict(' '.join(blockers))
            current_configuration = self.reader.configuration()
            if any(profile not in current_configuration or file_identity(current_configuration[profile]) != expected.get('files', {}).get(profile, {}).get('identity') for profile, _ in PROFILES):
                raise Conflict('The configured source changed. Read a new preview.')
            if expected['files']['station1']['identity']==expected['files']['paint']['identity']:
                raise Conflict('Moulding and Paint must use different source files.')
            # Hold the files through the transaction's explicit commit, not only through parsing.
            with self.file_locker(self.reader) as snapshots, rollback_while_guarded(db):
                if any(snapshots[profile]['sha256'] != expected['files'][profile]['sha'] or snapshots[profile]['fileIdentity'] != expected['files'][profile]['identity'] for profile, _ in PROFILES):
                    raise Conflict('A saved workbook changed. Read a new preview before confirming.')
                accepted = {profile: normalize(snapshots[profile]['records']) for profile, _ in PROFILES}
                before_sources=self._source_states(db)
                boundary = db.execute('SELECT COALESCE(MAX(EventId),0) FROM dbo.IncomingScanEvents').fetchone()[0]
                started = db.execute('SELECT CONVERT(nvarchar(40),CONVERT(datetimeoffset(6),SYSUTCDATETIME()),127)').fetchone()[0]
                receipt = {'storage': 'sqlserver', 'startId': value['requestId'], 'startedAt': started,
                    'reportedBy': value['reportedBy'], 'reason': value['reason'],
                    'parkingChanged': False, 'workbookChanged': False, 'sources': []}
                for profile, sheet in PROFILES:
                    receipt['sources'].append({'source': profile, 'sheet': sheet, 'eventBoundary': boundary,
                        'sha256': snapshots[profile]['sha256'], 'historicalRows': len(accepted[profile]),
                        'highRow': max(state['sources'][profile]['highRow'], max(accepted[profile], default=0))})
                db.execute('INSERT INTO dbo.LiveTrackingStarts (StartId,ReportedBy,Reason,ServiceAccount,StartedAt,RequestData,Receipt) VALUES (?,?,?,?,?,?,?)',
                    value['requestId'], value['reportedBy'], value['reason'], getpass.getuser(), started, canonical(value), canonical(receipt))
                for profile, sheet in PROFILES:
                    self._baseline(db, value['requestId'], profile, sheet, accepted[profile])
                    source = profile + ':' + sheet
                    metadata = next(item for item in receipt['sources'] if item['source'] == profile)
                    db.execute('UPDATE dbo.ScanSources SET FileIdentity=?,LatestSha=?,Revision=Revision+1,HighRow=?,ReviewRequired=0,LastError=NULL,LastReadAt=SYSUTCDATETIME(),LastAttemptAt=SYSUTCDATETIME(),SourceSavedAt=?,EventBoundary=?,ActiveStartId=?,LiveStartedAt=?,SnapshotStartedAt=? WHERE SourceKey=?',
                        expected['files'][profile]['identity'], snapshots[profile]['sha256'], metadata['highRow'], snapshots[profile]['fileModifiedAt'], boundary, value['requestId'], started, snapshots[profile].get('snapshotStartedAt'), source)
                after_sources=self._source_states(db)
                source_states={profile:{'before':before_sources[profile],'after':after_sources[profile]} for profile,_ in PROFILES}
                db.execute('UPDATE dbo.LiveTrackingStarts SET SourceStates=? WHERE StartId=?',canonical(source_states),value['requestId'])
                db.commit()
        return receipt

    def _source_states(self,db):
        cursor=db.execute('''SELECT SourceKey,FileIdentity,
            CONVERT(nvarchar(40),BaselineAt,127) AS BaselineAt,
            CONVERT(nvarchar(40),LastReadAt,127) AS LastReadAt,
            CONVERT(nvarchar(40),LastAttemptAt,127) AS LastAttemptAt,
            CONVERT(nvarchar(40),SourceSavedAt,127) AS SourceSavedAt,
            LatestSha,Revision,HighRow,ReviewRequired,LastError,EventBoundary,
            CONVERT(varchar(36),ActiveStartId) AS ActiveStartId,
            CONVERT(nvarchar(40),LiveStartedAt,127) AS LiveStartedAt
            ,CONVERT(nvarchar(40),SnapshotStartedAt,127) AS SnapshotStartedAt
            FROM dbo.ScanSources WHERE SourceKey IN (?,?) ORDER BY SourceKey''',
            'station1:Scan Mould','paint:PAINT IAM')
        columns=[item[0] for item in cursor.description]
        return {row[0].split(':',1)[0]:dict(zip(columns,row)) for row in cursor.fetchall()}

    def _baseline(self, db, start_id, profile, sheet, accepted):
        source = profile + ':' + sheet
        previous = {row[0]: {'fingerprint': row[1], 'origin': row[2], 'complete': bool(row[3]),
            'workOrder': row[4], 'present': bool(row[5]), 'currentEventId': row[6]}
            for row in db.execute('SELECT RowNumber,Fingerprint,Origin,IsComplete,WorkOrder,Present,CurrentEventId FROM dbo.ScanSourceRows WHERE SourceKey=?', source)}
        audits, updates, inserts = [], [], []
        for number in sorted(set(previous) | set(accepted)):
            old = previous.get(number)
            if number in accepted:
                record, fingerprint = accepted[number]
                baseline = {'fingerprint': fingerprint, 'origin': 'baseline', 'complete': record['complete'],
                    'workOrder': stored_order(record), 'present': True, 'currentEventId': old['currentEventId'] if old else None}
            else:
                baseline = {**old, 'origin': 'baseline', 'present': False}
            audits.append((start_id, source, number, canonical(old) if old else None, canonical(baseline)))
            if old:
                updates.append((baseline['fingerprint'], baseline['complete'], baseline['workOrder'], baseline['present'], source, number))
            else:
                inserts.append((source, number, baseline['fingerprint'], baseline['complete'], baseline['workOrder']))
        if audits:
            cursor = db.cursor(); cursor.fast_executemany = True
            cursor.setinputsizes([(pyodbc.SQL_WVARCHAR,36,0),(pyodbc.SQL_VARCHAR,60,0),(pyodbc.SQL_INTEGER,0,0),(pyodbc.SQL_WVARCHAR,2000,0),(pyodbc.SQL_WVARCHAR,2000,0)])
            for offset in range(0, len(audits), 1000):
                cursor.executemany('INSERT INTO dbo.LiveTrackingStartRows (StartId,SourceKey,RowNumber,PreviousRow,BaselineRow) VALUES (?,?,?,?,?)', audits[offset:offset+1000])
        if updates:
            cursor = db.cursor(); cursor.fast_executemany = True
            for offset in range(0, len(updates), 1000):
                cursor.executemany("UPDATE dbo.ScanSourceRows SET Fingerprint=?,Origin='baseline',IsComplete=?,WorkOrder=?,Present=? WHERE SourceKey=? AND RowNumber=?", updates[offset:offset+1000])
        if inserts:
            cursor = db.cursor(); cursor.fast_executemany = True
            for offset in range(0, len(inserts), 1000):
                cursor.executemany("INSERT INTO dbo.ScanSourceRows (SourceKey,RowNumber,Fingerprint,Origin,IsComplete,WorkOrder) VALUES (?,?,?,'baseline',?,?)", inserts[offset:offset+1000])

    def history(self):
        with connect(self.database) as db:
            return {'storage': 'sqlserver', 'items': [json.loads(row[0]) for row in db.execute('SELECT TOP(20) Receipt FROM dbo.LiveTrackingStarts ORDER BY StartedAt DESC,StartId DESC')]}
