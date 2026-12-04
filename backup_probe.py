"""Read backup headers through SQL Server without granting directory access."""
import re
import threading
import time
from pathlib import PureWindowsPath


def sql_backup_present(saved, *, connector=None, server=None, database=None):
    if connector is None or server is None or database is None:
        from sqlserver_store import connect, SERVER, DEFAULT_DATABASE
        connector = connector or connect
        server = SERVER if server is None else server
        database = DEFAULT_DATABASE if database is None else database
    if not isinstance(saved, dict) or saved.get('verified') is not True:
        return None
    if saved.get('server') != server or saved.get('database') != database:
        return None
    path = saved.get('backupFile')
    if not isinstance(path, str) or not path or len(path) > 4000 or '\x00' in path:
        return None
    backup = PureWindowsPath(path)
    # Never let a receipt direct the SQL service to a UNC share or arbitrary file.
    if not backup.is_absolute() or not re.fullmatch(r'[A-Za-z]:', backup.drive):
        return None
    if not re.fullmatch(re.escape(database) + r'-\d{8}T\d{12}Z-[a-f0-9]{8}\.bak', backup.name):
        return None
    try:
        with connector('master', autocommit=True) as db:
            db.timeout = 3
            folder = db.execute("SELECT CONVERT(nvarchar(4000),SERVERPROPERTY('InstanceDefaultBackupPath'))").fetchone()[0]
            if not folder:
                return None
            root = PureWindowsPath(folder)
            if not root.is_absolute() or not re.fullmatch(r'[A-Za-z]:', root.drive) or backup.parent != root:
                return None
            literal = "N'" + str(backup).replace("'", "''") + "'"
            cursor = db.execute('RESTORE HEADERONLY FROM DISK=' + literal)
            columns = [column[0] for column in cursor.description]
            headers = [dict(zip(columns, row)) for row in cursor.fetchall()]
        if len(headers) != 1:
            return None
        header = headers[0]
        if (header.get('DatabaseName') != database or header.get('BackupType') != 1
                or header.get('IsCopyOnly') is not True or header.get('HasBackupChecksums') is not True
                or header.get('IsDamaged') is not False):
            return None
        return True
    except Exception:
        # Missing, unreadable and failed SQL checks remain unconfirmed, never green.
        return None


class CachedBackupProbe:
    def __init__(self, probe=sql_backup_present, *, clock=time.monotonic, ttl=30):
        self.probe = probe
        self.clock = clock
        self.ttl = ttl
        self.lock = threading.Lock()
        self.key = None
        self.checked = None
        self.result = None

    def __call__(self, saved):
        key = tuple(saved.get(k) for k in ('server', 'database', 'backupFile', 'completedAt', 'verified'))
        with self.lock:
            if self.checked is None or key != self.key or self.clock() - self.checked >= self.ttl:
                try:
                    value = self.probe(saved)
                except Exception:
                    value = None
                self.result = value if type(value) is bool else None
                self.key = key
                self.checked = self.clock()
            return self.result
