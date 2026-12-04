"""Read-only, sanitized health information for the local operator screen."""
import json
import time
from datetime import datetime
from pathlib import Path

RECEIPT=Path(__file__).resolve().parent/'output'/'operations'/'backup-status.json'


def status_snapshot(database_probe,receipt=RECEIPT,now=None,backup_probe=None):
    now=time.time() if now is None else now
    try:database='available' if database_probe() is True else 'unavailable'
    except Exception:database='unavailable'
    def obj(value):return value if isinstance(value,dict) else {}
    def stamp(value):
        try:
            date=datetime.fromisoformat(value)
            if date.tzinfo is None:return None
            epoch=date.timestamp()
            return epoch if 0<=epoch<=now+300 else None
        except (TypeError,ValueError,OverflowError):return None
    try:data=obj(json.loads(Path(receipt).read_text(encoding='utf-8-sig')))
    except (OSError,ValueError):data={}
    saved=obj(data.get('lastSuccess'));attempt=obj(data.get('lastAttempt'))
    verified=stamp(saved.get('completedAt'));present=None
    status='unavailable'
    if saved.get('verified') is True and verified is not None:
        try:
            if backup_probe is None:present=Path(saved.get('backupFile','')).is_file()
            elif database=='available':present=backup_probe(saved)
            else:present=None
            if type(present) is not bool:present=None
        except Exception:present=None
        if present is False:status='missing'
        elif present is True:
            status='stale' if now-verified>36*3600 else 'warning' if attempt.get('status')=='failed' else 'verified'
    recovery=obj(data.get('lastRestoreCheck'));result=obj(recovery.get('result'));checked=stamp(recovery.get('checkedAt'))
    restored=checked is not None and result.get('integrity')=='passed' and result.get('temporaryDatabaseRemoved') is True
    return {'checkedAt':now,'database':database,
            'backup':{'status':status,'verifiedAt':verified,'filePresent':present,'freshnessHours':36,'latestAttempt':'failed' if attempt.get('status')=='failed' else 'verified' if attempt.get('status')=='verified' else 'unknown'},
            'restore':{'status':'passed' if restored else 'unavailable','checkedAt':checked if restored else None}}
