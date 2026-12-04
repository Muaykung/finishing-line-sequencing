"""Keep both saved-file generations and the SQL decision stable through commit."""
from contextlib import contextmanager
from live_start import rollback_while_guarded
from live_start_files import locked_sources
from placements import locks
from sqlserver_store import connect


@contextmanager
def guarded_transaction(database,reader,file_locker=None):
    with connect(database) as db:
        locks(db)
        state=source_state(db)
        if not any(value['start'] for value in state.values()):
            yield db,None
            db.commit()
            return
        with (file_locker or locked_sources)(reader) as snapshots,rollback_while_guarded(db):
            yield db,snapshots
            db.commit()


def source_state(db):
    return {r[0].split(':',1)[0]:{'identity':r[1],'sha':r[2],'start':r[3],'fresh':bool(r[4])}
        for r in db.execute("""SELECT SourceKey,FileIdentity,LatestSha,CONVERT(varchar(36),ActiveStartId),
        CASE WHEN BaselineAt IS NOT NULL AND ActiveStartId IS NOT NULL AND LiveStartedAt IS NOT NULL
         AND ReviewRequired=0 AND LastError IS NULL AND LastReadAt>=DATEADD(second,-45,SYSUTCDATETIME()) THEN 1 ELSE 0 END
        FROM dbo.ScanSources WHERE SourceKey IN ('station1:Scan Mould','paint:PAINT IAM')""")}


def identities_match(state,snapshots):
    return set(state)=={'station1','paint'} and all(state[k]['identity']==snapshots[k]['fileIdentity'] for k in state)


def snapshots_current(state,snapshots):
    return identities_match(state,snapshots) and state['station1']['start']==state['paint']['start'] and all(
        state[k]['fresh'] and state[k]['sha']==snapshots[k]['sha256'] for k in state)
