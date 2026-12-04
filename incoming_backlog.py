"""Explicitly queue existing saved whole loads; never resets inventory or edits Excel.

Host-only administrative command. Normal background allocation and native Excel
writeback consume the resulting events, using all their usual availability guards.
"""
import argparse
from collections import Counter
import getpass
import json
import re
import uuid

from automation_guard import guarded_transaction,source_state,snapshots_current
from excel_records import ExcelRecords
from parking_store import validate_initial
from placements import locks
from record_validation import Conflict
from scan_queue import SOURCE,normalize
from sqlserver_store import DEFAULT_DATABASE,connect


SCHEMA="""
IF OBJECT_ID(N'dbo.IncomingBacklogImports',N'U') IS NULL
CREATE TABLE dbo.IncomingBacklogImports (
 RequestId uniqueidentifier NOT NULL PRIMARY KEY,
 StartId uniqueidentifier NOT NULL, SourceSha char(64) NOT NULL,
 RequestData nvarchar(max) NOT NULL, Receipt nvarchar(max) NOT NULL,
 ServiceAccount nvarchar(256) NOT NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT(CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT CK_BacklogImportJson CHECK(ISJSON(RequestData)=1 AND ISJSON(Receipt)=1));
"""


def row_range(first,last):
    if type(first) is not int or type(last) is not int or not 2<=first<=last<=1048576 or last-first>=500:
        raise ValueError('Select between 1 and 500 Excel rows, starting at row 2 or later')


class IncomingBacklog:
    def __init__(self,database=DEFAULT_DATABASE,reader=None,file_locker=None):
        self.database=database
        self.reader=reader or ExcelRecords()
        self.file_locker=file_locker

    def _ready(self,db,snapshots):
        state=source_state(db)
        if snapshots is None or not snapshots_current(state,snapshots):
            raise Conflict('Both current sources must be observed, healthy and in the same live start. Wait for the readers, then preview again.')
        return state['station1']['start'].lower()

    def _candidates(self,db,snapshots,first,last):
        normalized=normalize(snapshots['station1']['records'])
        raw={r['row']:r for r in snapshots['station1']['records']}
        orders=Counter(v['workOrder'] for v,_ in normalized.values())
        painted={v['workOrder'] for v,_ in normalize(snapshots['paint']['records']).values() if v['complete']}
        active={r[0] for r in db.execute('SELECT l.WorkOrder FROM dbo.ParkingLoads l JOIN dbo.ParkingAssignments a ON a.LoadId=l.LoadId WHERE a.EndedAt IS NULL')}
        claimed={r[0] for r in db.execute('SELECT RowNumber FROM dbo.PlacementClaims WHERE SourceKey=?',SOURCE)}
        current={r[0]:r for r in db.execute('''SELECT r.RowNumber,r.Fingerprint,r.Origin,r.IsComplete,r.Present,r.CurrentEventId,s.EventBoundary
            FROM dbo.ScanSourceRows r JOIN dbo.ScanSources s ON s.SourceKey=r.SourceKey
            WHERE r.SourceKey=? AND r.RowNumber BETWEEN ? AND ?''',SOURCE,first,last)}
        candidates=[];skipped=[]
        for number in range(first,last+1):
            pair=normalized.get(number);old=current.get(number);reason=None
            if pair is None:reason='missing-row'
            elif not pair[0]['complete']:reason='incomplete'
            elif old is None or not old[4] or not old[3] or old[1]!=pair[1]:reason='row-not-current'
            elif old[2]!='baseline':reason='already-live'
            elif old[5] is not None and old[5]>old[6]:reason='row-needs-review'
            elif orders[pair[0]['workOrder']]!=1:reason='duplicate-work-order'
            elif number in claimed:reason='already-claimed'
            elif pair[0]['workOrder'] in active:reason='active-work-order'
            elif pair[0]['workOrder'] in painted:reason='already-in-paint'
            else:
                cell=raw[number].get('positionCell')
                if not isinstance(cell,dict) or cell.get('value') not in ('',None) or cell.get('formula') is not None:
                    reason='position-already-entered'
                elif not isinstance(pair[0].get('sourceCells'),dict):reason='missing-row-identity'
            if reason:skipped.append({'row':number,'reason':reason})
            else:candidates.append((number,pair[0],old))
        return candidates,skipped

    def preview(self,first,last):
        row_range(first,last)
        with guarded_transaction(self.database,self.reader,self.file_locker) as (db,snapshots):
            start=self._ready(db,snapshots)
            candidates,skipped=self._candidates(db,snapshots,first,last)
            return {'firstRow':first,'lastRow':last,'expectedStartId':start,
                'expectedSourceSha':snapshots['station1']['sha256'],
                'eligible':[{'row':n,'workOrder':v['workOrder']} for n,v,_ in candidates],
                'skipped':skipped,'workbookChanged':False,'parkingChanged':False}

    def _request(self,value):
        fields={'firstRow','lastRow','expectedStartId','expectedSourceSha','requestId','reportedBy','reason'}
        if not isinstance(value,dict) or set(value)!=fields:raise ValueError('Invalid backlog request fields')
        row_range(value['firstRow'],value['lastRow'])
        try:start=str(uuid.UUID(value['expectedStartId']))
        except (ValueError,TypeError,AttributeError) as error:raise ValueError('Invalid live start') from error
        if not isinstance(value['expectedSourceSha'],str) or not re.fullmatch('[0-9a-f]{64}',value['expectedSourceSha']):raise ValueError('Invalid source SHA')
        meta=validate_initial('A1',{'expectedVersion':0,'requestId':value['requestId'],'reportedBy':value['reportedBy'],
            'reason':value['reason'],'status':'available','load':None})
        return value|{'expectedStartId':start,'requestId':meta['requestId'],'reportedBy':meta['reportedBy'],'reason':meta['reason']}

    def _replay(self,db,value):
        old=db.execute('SELECT RequestData,Receipt FROM dbo.IncomingBacklogImports WHERE RequestId=?',value['requestId']).fetchone()
        if old:
            if json.loads(old[0])!=value:raise ValueError('Request ID reused with different details')
            return json.loads(old[1])

    def apply(self,value):
        value=self._request(value)
        # Durable replay does not depend on a workbook still being accessible.
        with connect(self.database) as db:
            locks(db);db.execute(SCHEMA)
            previous=self._replay(db,value)
            if previous is not None:return previous
        with guarded_transaction(self.database,self.reader,self.file_locker) as (db,snapshots):
            previous=self._replay(db,value)
            if previous is not None:return previous
            start=self._ready(db,snapshots)
            if start!=value['expectedStartId'] or snapshots['station1']['sha256']!=value['expectedSourceSha']:
                raise Conflict('The live start or saved workbook changed. Preview the range again; nothing was imported.')
            candidates,skipped=self._candidates(db,snapshots,value['firstRow'],value['lastRow'])
            revision=db.execute('SELECT Revision FROM dbo.ScanSources WHERE SourceKey=?',SOURCE).fetchone()[0]+1
            adopted=[]
            for number,record,old in candidates:
                payload=record|{'sourceSavedAt':snapshots['station1']['fileModifiedAt'],
                    'adoptedFromHistory':True,'backlogRequestId':value['requestId'],'adoptionStartId':start}
                event=db.execute('''INSERT INTO dbo.IncomingScanEvents
                    (SourceKey,RowNumber,Revision,Kind,Reason,Payload,BeforeFingerprint)
                    OUTPUT INSERTED.EventId VALUES (?,?,?,'pending',?,?,?)''',SOURCE,number,revision,
                    'Explicitly queued existing saved load; this is not a new scan.',json.dumps(payload,ensure_ascii=False),old[1]).fetchone()[0]
                db.execute("UPDATE dbo.ScanSourceRows SET Origin='new',CurrentEventId=? WHERE SourceKey=? AND RowNumber=?",event,SOURCE,number)
                adopted.append({'row':number,'eventId':event,'workOrder':record['workOrder'],
                    'previous':{'origin':old[2],'eventId':old[5],'fingerprint':old[1]}})
            if candidates:db.execute('UPDATE dbo.ScanSources SET Revision=? WHERE SourceKey=?',revision,SOURCE)
            receipt={'requestId':value['requestId'],'liveStartId':start,'adopted':adopted,'skipped':skipped,
                'workbookChanged':False,'parkingChanged':False,'allocation':'Normal automatic allocator; waits for recorded available capacity.'}
            db.execute('''INSERT INTO dbo.IncomingBacklogImports
                (RequestId,StartId,SourceSha,RequestData,Receipt,ServiceAccount) VALUES (?,?,?,?,?,?)''',
                value['requestId'],start,value['expectedSourceSha'],json.dumps(value,ensure_ascii=False),
                json.dumps(receipt,ensure_ascii=False),getpass.getuser())
            return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    preview=sub.add_parser('preview');preview.add_argument('first',type=int);preview.add_argument('last',type=int)
    apply=sub.add_parser('apply');apply.add_argument('request_file',help='Reviewed JSON request with range, SHA, start, UUID, actor and reason')
    args=parser.parse_args();store=IncomingBacklog()
    if args.action=='preview':result=store.preview(args.first,args.last)
    else:
        from pathlib import Path
        result=store.apply(json.loads(Path(args.request_file).read_text(encoding='utf-8-sig')))
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':main()
