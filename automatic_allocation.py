"""Assign new whole loads and queue Excel instructions, without claiming physical arrival."""
import json,re,uuid
from decimal import Decimal
from pathlib import Path
from excel_writeback import enqueue_instruction,file_identity
from parking_store import validate_initial
from placements import locks,source_ready,audit
from scan_queue import SOURCE,review_current,normalize
from sqlserver_store import DEFAULT_DATABASE
from automation_guard import guarded_transaction,source_state,identities_match,snapshots_current
from record_validation import Conflict


def model_key(description):
    text=(description or '').strip().upper()
    if re.fullmatch(r'[0-9]{2,5}',text):return 'SAP:'+text
    matches=re.findall(r'\b(TDB|DB)\s*([0-9]{2,5})(?=\b|[-/])',text,re.ASCII)
    return ':'.join(matches[0]) if len(matches)==1 else None


def _preferred_zone_line(load, anchors):
    """Determine preferred finishing line ('OE' -> Lane A, 'IAM' -> Lane B then C) from Master routing."""
    try:
        cfg_path = Path(__file__).resolve().parent / 'output' / 'finishing-source.json'
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding='utf-8-sig'))
            rw = cfg.get('routingWorkbook')
            if rw and Path(rw).is_file():
                from collection_queues import read_routing
                routes = read_routing(rw)
                mat = (load.get('materialCode') or '').strip()
                info = routes.get('materials', {}).get(mat, {})
                if info.get('line') in ('OE', 'IAM'):
                    return info['line']
                policy = cfg.get('commonPolicy', 'balance')
                if policy in ('OE', 'IAM'):
                    return policy
    except Exception:
        pass
    # Balance Common / Unknown between OE (Lane A) and IAM (Lane B/C)
    oe_cnt = sum(1 for a in anchors if (a[1] or '').strip() == 'A')
    iam_cnt = sum(1 for a in anchors if (a[1] or '').strip() in ('B', 'C'))
    return 'OE' if oe_cnt <= iam_cnt else 'IAM'


def choose_position(available,anchors,load,target_line=None):
    """Zone-aware (OE->A, IAM->B1..B16 then C1..C16), then same product, then model, then first free."""
    if not available:return None
    if target_line is None:
        target_line=_preferred_zone_line(load,anchors)
    zone_avail=[p for p in available if ((p[1] or '').strip()=='A')==(target_line=='OE')]
    pool=zone_avail if zone_avail else available
    target=model_key(load.get('description'));material=(load.get('materialCode') or '').strip()
    ranked=[]
    for index,p in enumerate(pool):
        scores=[]
        for a in anchors:
            priority=0 if material and (a[4] or '').strip()==material else 1 if target and model_key(a[5])==target else 2
            if priority<2:scores.append((priority,abs(p[2]-a[2])+(p[1]!=a[1])))
        ranked.append((min(scores,default=(2,0)),index,p))
    return min(ranked,key=lambda entry:(entry[0],entry[1]))[2] if ranked else None


class AutomaticAllocation:
    def __init__(self,database=DEFAULT_DATABASE,writer=None,file_locker=None):
        self.database=database;self.writer=writer;self.file_locker=file_locker

    def tick(self):
        try:return self._tick()
        except (OSError,ValueError,RuntimeError,Conflict):return None

    def _tick(self):
        if self.writer is None:return None
        target=self.writer.configuration()
        source=self.writer.reader.configuration().get('station1')
        if not target or not source or file_identity(target)!=file_identity(source) or not Path(target).is_file():return None
        identity=file_identity(target)
        with guarded_transaction(self.database,self.writer.reader,self.file_locker) as (db,snapshots):
            if snapshots is None:return None
            state=source_state(db)
            if identities_match(state,snapshots):
                from automatic_release import reconcile_scan_availability
                reconcile_scan_availability(db,{r['row']:r for r in snapshots['paint']['records']})
            if not snapshots_current(source_state(db),snapshots):return None
            observed={r['row']:r for r in snapshots['station1']['records']}
            if not source_ready(db):return None
            active=db.execute('SELECT 1 FROM dbo.ScanSources WHERE SourceKey=? AND FileIdentity=? AND ActiveStartId IS NOT NULL AND LiveStartedAt IS NOT NULL',SOURCE,identity).fetchone()
            if not active:return None
            events=db.execute("""SELECT TOP(50) e.EventId,e.RowNumber,e.Payload
              FROM dbo.IncomingScanEvents e JOIN dbo.ScanSourceRows r
                ON r.SourceKey=e.SourceKey AND r.RowNumber=e.RowNumber AND r.CurrentEventId=e.EventId
              JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey
              WHERE e.SourceKey=? AND e.Kind='pending' AND r.Origin='new'
                AND r.Present=1 AND r.IsComplete=1 AND e.EventId>s.EventBoundary
                AND NOT EXISTS(SELECT 1 FROM dbo.PlacementClaims c WHERE c.SourceKey=r.SourceKey
                  AND c.RowNumber=r.RowNumber AND (c.ClosedAt IS NULL OR c.State='released'))
              ORDER BY e.RowNumber,e.EventId""",SOURCE).fetchall()
            event=None
            painted={v['workOrder'] for v,_ in normalize(snapshots['paint']['records']).values() if v['complete']}
            for candidate in events:
                record=json.loads(candidate[2])
                if record.get('adoptedFromHistory') is True:
                    active=db.execute('SELECT 1 FROM dbo.ParkingLoads l JOIN dbo.ParkingAssignments a ON a.LoadId=l.LoadId WHERE a.EndedAt IS NULL AND l.WorkOrder=?',record.get('workOrder')).fetchone()
                    if active or record.get('workOrder') in painted:
                        review_current(db,candidate[0],'Existing queued load needs review: its work order is already parked or complete in PAINT IAM.')
                        continue
                try:
                    cur=observed.get(candidate[1],{})
                    same_core=bool(cur and (
                        cur.get('sourceCells')==record.get('sourceCells') or (
                            (cur.get('workOrder') or '')==(record.get('workOrder') or '') and
                            (cur.get('materialCode') or '')==(record.get('materialCode') or '') and
                            (cur.get('description') or '')==(record.get('description') or '') and
                            str(cur.get('quantity') or '')==str(record.get('quantity') or '')
                        )
                    ))
                    if not isinstance(record.get('sourceCells'),dict) or set(record['sourceCells'])!=set('ABCDEFGHIJKL') or not same_core:raise ValueError('Missing or changed row identity')
                    load=validate_initial('A1',{'expectedVersion':0,'requestId':str(uuid.uuid4()),'reportedBy':'Automatic allocation',
                        'reason':'Validate complete saved load before automatic allocation','status':'occupied',
                        'load':{k:record.get(k) for k in ('workOrder','materialCode','description','quantity','unit')}})['load']
                except (ValueError,TypeError):
                    review_current(db,candidate[0],'Automatic allocation needs review: missing row identity or unsupported load details.')
                    continue
                event=candidate;break
            if event is None:return None
            available=db.execute("""SELECT p.PositionId,p.Lane,p.PositionNumber,p.Version
              FROM dbo.ParkingPositions p WITH (UPDLOCK,HOLDLOCK)
              WHERE p.State='available' AND p.LastConfirmedAt IS NOT NULL
                AND ((p.Lane='A' AND p.PositionNumber BETWEEN 1 AND 20) OR (p.Lane IN ('B','C') AND p.PositionNumber BETWEEN 1 AND 16))
                AND NOT EXISTS(SELECT 1 FROM dbo.ParkingAssignments a WHERE a.PositionId=p.PositionId AND a.EndedAt IS NULL)
              ORDER BY p.Lane,p.PositionNumber""").fetchall()
            anchors=db.execute("""SELECT p.PositionId,p.Lane,p.PositionNumber,p.Version,l.MaterialCode,l.Description
              FROM dbo.ParkingPositions p JOIN dbo.ParkingAssignments a ON a.PositionId=p.PositionId
              JOIN dbo.ParkingLoads l ON l.LoadId=a.LoadId
              WHERE p.State IN ('reserved','occupied') AND a.State=p.State AND a.EndedAt IS NULL""").fetchall()
            chosen=choose_position(available,anchors,record)
            if chosen is None:return None
            position=chosen[0];version=chosen[3]+1
            request={'expectedVersion':chosen[3],'requestId':str(uuid.uuid4()),'reportedBy':'Automatic allocation',
                     'reason':'Automatic space instruction from a new completed saved Moulding row',
                     'action':'automatic-reserve','eventId':event[0],'positionId':position}
            load_id=str(uuid.uuid4());assignment=str(uuid.uuid4())
            db.execute('INSERT INTO dbo.ParkingLoads (LoadId,WorkOrder,MaterialCode,Description,Quantity,Unit) VALUES (?,?,?,?,?,?)',load_id,load['workOrder'],load['materialCode'],load['description'],Decimal(load['quantity']),load['unit'])
            db.execute("INSERT INTO dbo.ParkingAssignments (AssignmentId,LoadId,PositionId,State) VALUES (?,?,?,'reserved')",assignment,load_id,position)
            db.execute("INSERT INTO dbo.PlacementClaims (AssignmentId,SourceKey,RowNumber,EventId,State) VALUES (?,?,?,?,'reserved')",assignment,SOURCE,event[1],event[0])
            db.execute("UPDATE dbo.ParkingPositions SET State='reserved',Version=?,UpdatedAt=SYSUTCDATETIME() WHERE PositionId=?",version,position)
            enqueue_instruction(db,assignment)
            receipt={'storage':'sqlserver','assignmentId':assignment,'positionId':position,'version':version,'status':'reserved'}
            audit(db,position,load_id,'reserved',request,{'status':'available','version':chosen[3]},receipt,
                  {'load':load,'sourceEventId':event[0],'automatic':True,'physicalPlacementConfirmed':False})
            return receipt
