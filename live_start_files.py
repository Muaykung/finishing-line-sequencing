"""Read stable saved snapshots while owned Windows handles deny writes/deletes."""
import ctypes
import hashlib
import os
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile
from xml.etree import ElementTree
from excel_writeback import file_identity
from record_validation import Conflict

PROFILES = (('station1', 'Scan Mould'), ('paint', 'PAINT IAM'))
LIMIT = 100 * 1024 * 1024

@contextmanager
def locked_sources(reader):
    graph = getattr(reader, 'active_graph_client', lambda: None)()
    if graph is not None and all(graph.file_spec(p) is not None for p, _ in PROFILES):
        snapshots = {}
        for profile, sheet in PROFILES:
            snapshots[profile] = graph.read_observations(profile, sheet, observations=True)
        yield snapshots
        return
    use_coauthor = False
    cfg = None
    try:
        import live_excel_bridge
        cfg = reader.configuration()
        if live_excel_bridge.coauthor_mode_enabled() or any(
            live_excel_bridge.active_coauthor_workbook(cfg.get(p)) is not None for p, _ in PROFILES
        ):
            use_coauthor = True
    except Exception:
        use_coauthor = False
    if use_coauthor and cfg:
        snapshots = {}
        for profile, sheet in PROFILES:
            snap = reader.read_observations(profile, sheet)
            snapshots[profile] = {**snap, 'fileIdentity': file_identity(cfg[profile])}
        yield snapshots
        return
    if os.name != 'nt':
        raise RuntimeError('Guarded source snapshots require Windows')
    import msvcrt
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    config = reader.configuration()
    with ExitStack() as owned:
        streams = {}
        for profile, _ in PROFILES:
            path = Path(config[profile])
            handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
            if handle == ctypes.c_void_p(-1).value:
                error=ctypes.get_last_error()
                if error in (32,33):
                    raise Conflict('Close both Excel workbooks, wait for saving and sync, then read a new preview.')
                raise ctypes.WinError(error)
            try:
                fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            except Exception:
                kernel.CloseHandle(handle)
                raise
            try:
                stream = os.fdopen(fd, 'rb')
            except Exception:
                os.close(fd)
                raise
            streams[profile] = owned.enter_context(stream)
        identities=[(os.fstat(stream.fileno()).st_dev,os.fstat(stream.fileno()).st_ino) for stream in streams.values()]
        if len(set(identities))!=len(PROFILES):
            raise Conflict('Moulding and Paint must use different source files.')
        snapshots = {}
        cache = getattr(reader, '_cache', None)
        cache_lock = getattr(reader, '_cache_lock', None)
        for profile, sheet in PROFILES:
            snapshot_started=datetime.now(timezone.utc).isoformat()
            stream = streams[profile]
            stat = os.fstat(stream.fileno())
            if stat.st_size > LIMIT:
                raise ValueError('Workbook exceeds the read limit')
            path = Path(config[profile])
            cache_slot = (profile, sheet, True)
            fingerprint = (str(path), stat.st_size, stat.st_mtime_ns)
            cached_payload = None
            if cache is not None and cache_lock is not None:
                with cache_lock:
                    entry = cache.get(cache_slot)
                    if entry is not None and entry[0] == fingerprint:
                        cached_payload = entry[1]
            if cached_payload is not None:
                snapshots[profile] = {**cached_payload, 'snapshotStartedAt': snapshot_started, 'fileIdentity': file_identity(config[profile])}
                continue
            data = stream.read(LIMIT + 1)
            if len(data) != stat.st_size or len(data) > LIMIT:
                raise OSError('Workbook changed while reading')
            try:
                parsed = reader.parse(data, profile, sheet, observations=True)
            except (BadZipFile, ElementTree.ParseError, KeyError, IndexError) as error:
                raise ValueError('Saved source workbook is invalid') from error
            sha256 = hashlib.sha256(data).hexdigest()
            modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
            payload = {**parsed, 'sourceId': profile, 'sheet': sheet, 'filename': path.name, 'sha256': sha256,
                'snapshotStartedAt': snapshot_started, 'readAt': datetime.now(timezone.utc).isoformat(),
                'fileModifiedAt': modified, 'readOnly': True, 'historicalOnly': True}
            if cache is not None and cache_lock is not None:
                with cache_lock:
                    cache[cache_slot] = (fingerprint, payload)
            snapshots[profile] = {**payload, 'fileIdentity': file_identity(config[profile])}
        yield snapshots
