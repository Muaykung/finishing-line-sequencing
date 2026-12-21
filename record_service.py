"""Loopback API for saved Excel observations and SQL-backed parking workflow."""
import json, threading
import pyodbc
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
from record_validation import Conflict


class RecordHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def allowed(self):
        return self.headers.get('Origin') in (None, 'http://127.0.0.1:4180', 'http://localhost:4180', 'http://127.0.0.1:4190', 'http://localhost:4190') and self.headers.get('Sec-Fetch-Site') != 'cross-site'
    def reply(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if self.allowed() and self.headers.get('Origin'):
            self.send_header('Access-Control-Allow-Origin', self.headers['Origin'])
            self.send_header('Vary', 'Origin')
        self.end_headers()
        self.wfile.write(data)
    def do_OPTIONS(self):
        if not self.allowed():
            return self.reply(403, {'error': 'Origin not allowed'})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', self.headers.get('Origin', 'http://127.0.0.1:4180'))
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Vary', 'Origin')
        self.end_headers()
    def handle_parking(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url=urlsplit(self.path);parts=url.path.split('/')
            query=parse_qs(url.query,keep_blank_values=True)
            if self.command=='POST':
                if url.path=='/api/parking/open-all-available':
                    if query:raise ValueError('Invalid query')
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=4096:raise ValueError('Invalid size')
                    return self.reply(200,self.server.parking.open_all_available(json.loads(self.rfile.read(size))))
                if len(parts)!=5 or parts[1:3]!=['api','parking'] or parts[4] not in ('initial-check','retry-write-m','supervisor-release'):return self.reply(405,{'error':'Only initial checks or supervisor actions can be saved in this phase.'})
                if query:raise ValueError('Invalid query')
                if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=16384:raise ValueError('Invalid size')
                payload=json.loads(self.rfile.read(size))
                if parts[4]=='retry-write-m':return self.reply(200,self.server.parking.retry_write_m(parts[3],payload))
                if parts[4]=='supervisor-release':return self.reply(200,self.server.parking.supervisor_release(parts[3],payload))
                return self.reply(200,self.server.parking.confirm_initial(parts[3],payload))
            if self.command!='GET':return self.reply(405,{'error':'Method not allowed'})
            if url.path=='/api/parking':
                if query:raise ValueError('Invalid parking query')
                return self.reply(200,self.server.parking.snapshot())
            if len(parts)!=5 or parts[1:3]!=['api','parking'] or parts[4]!='history':return self.reply(404,{'error':'Not found'})
            if set(query)-{'before'} or any(len(values)!=1 for values in query.values()):raise ValueError('Invalid audit query')
            before=int(query['before'][0]) if 'before' in query else None
            return self.reply(200,self.server.parking.history(parts[3],before))
        except Conflict as error:return self.reply(409,{'error':str(error)})
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Check the position, version, staff name (2-80), reason (5-1000) and load details. Quantity must be positive, with up to 3 decimal places.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Parking service unavailable. Keep your details and retry the same check, or refresh to verify whether it was saved.'})

    def handle_excel(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        if self.command!='GET':return self.reply(405,{'error':'Excel sources are read-only.'})
        try:
            url=urlsplit(self.path);query=parse_qs(url.query,keep_blank_values=True)
            if url.path=='/api/excel/sources':
                if query:raise ValueError('Invalid query')
                return self.reply(200,self.server.excel.sources())
            if url.path!='/api/excel/records':return self.reply(404,{'error':'Not found'})
            if set(query)!={'source','sheet'} or any(len(v)!=1 for v in query.values()):raise ValueError('Choose a source and sheet')
            return self.reply(200,self.server.excel.read(query['source'][0],query['sheet'][0]))
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'The selected saved workbook or sheet could not be read. Check the configured source and retry.'})
        except (OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Excel source unavailable or changing. No parking records were changed. Retry after the workbook is saved and synced locally.'})

    def handle_incoming(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        if self.command!='GET':return self.reply(405,{'error':'Incoming observations are read-only in this phase.'})
        try:
            url=urlsplit(self.path);query=parse_qs(url.query,keep_blank_values=True)
            if url.path!='/api/incoming':return self.reply(404,{'error':'Not found'})
            if set(query)-{'before'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid query')
            before=int(query['before'][0]) if 'before' in query else None
            return self.reply(200,self.server.incoming.snapshot(before))
        except (ValueError,TypeError):return self.reply(400,{'error':'Invalid incoming-record query.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Incoming records unavailable. No placement is confirmed; retry.'})

    def handle_placements(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url=urlsplit(self.path);parts=url.path.split('/')
            if url.query:raise ValueError('Invalid placement query')
            if self.command=='GET':
                if url.path!='/api/placements':return self.reply(404,{'error':'Not found'})
                return self.reply(200,self.server.placements.snapshot())
            if self.command!='POST':return self.reply(405,{'error':'Method not allowed'})
            reserve=url.path=='/api/placements/reserve'
            finish=len(parts)==5 and parts[1:3]==['api','placements'] and parts[4] in ('confirm','cancel')
            if not reserve and not finish:return self.reply(404,{'error':'Not found'})
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=16384:raise ValueError('Invalid request size')
            payload=json.loads(self.rfile.read(size))
            result=self.server.placements.reserve(payload) if reserve else self.server.placements.finish(parts[3],parts[4],payload)
            return self.reply(200,result)
        except Conflict as error:return self.reply(409,{'error':str(error)})
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Check the incoming record, selected space, quantity, physical acknowledgment, staff name, reason and version.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Placement service unavailable. Keep your details and retry the same request, or refresh to verify whether it saved.'})

    def handle_releases(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url=urlsplit(self.path);parts=url.path.split('/');query=parse_qs(url.query,keep_blank_values=True)
            if self.command=='GET' and url.path=='/api/releases':
                if set(query)-{'before'} or any(len(v)!=1 for v in query.values()):raise ValueError('Invalid query')
                before=int(query['before'][0]) if 'before' in query else None
                return self.reply(200,self.server.releases.snapshot(before))
            if self.command!='POST':return self.reply(405,{'error':'Method not allowed'})
            if len(parts)!=5 or parts[1:3]!=['api','releases'] or parts[4]!='confirm':return self.reply(404,{'error':'Not found'})
            if query:raise ValueError('Invalid query')
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=16384:raise ValueError('Invalid size')
            return self.reply(200,self.server.releases.confirm(int(parts[3]),json.loads(self.rfile.read(size))))
        except Conflict as error:return self.reply(409,{'error':str(error)})
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Check the outgoing row, assignment, version, physical acknowledgment, staff name and reason.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Release service unavailable. Keep details and retry the same request, or refresh to verify whether it saved.'})


    def handle_reviews(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url=urlsplit(self.path);parts=url.path.split('/');query=parse_qs(url.query,keep_blank_values=True)
            if any(len(v)!=1 for v in query.values()):raise ValueError('Repeated query')
            if self.command=='GET':
                if set(query)-({'source','before','scope'} if url.path=='/api/reviews' else {'before'}):raise ValueError('Invalid query')
                before=int(query['before'][0]) if 'before' in query else None
                if url.path=='/api/reviews':return self.reply(200,self.server.reviews.snapshot(query.get('source',['station1'])[0],before,query.get('scope',['live'])[0]))
                if len(parts)==4 and parts[1:3]==['api','reviews']:return self.reply(200,self.server.reviews.detail(int(parts[3]),before))
                return self.reply(404,{'error':'Not found'})
            if self.command!='POST':return self.reply(405,{'error':'Method not allowed'})
            is_resume=(url.path=='/api/reviews/resume')
            if not is_resume and (len(parts)!=5 or parts[1:3]!=['api','reviews'] or parts[4] not in ('notes','approve')):return self.reply(404,{'error':'Not found'})
            if query:raise ValueError('Invalid query')
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=16384:raise ValueError('Invalid request size')
            payload=json.loads(self.rfile.read(size))
            if is_resume:return self.reply(200,self.server.reviews.resume_source(payload.get('source'),payload,reader=self.server.excel))
            if parts[4]=='approve':return self.reply(200,self.server.reviews.approve(int(parts[3]),payload))
            return self.reply(200,self.server.reviews.save(int(parts[3]),payload))
        except Conflict as error:return self.reply(409,{'error':str(error)})
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Check the saved observation, reviewer name, decision, reason and review version.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError):return self.reply(503,{'error':'Review service unavailable. Keep details and retry the same decision, or reopen to check whether it saved.'})


    def do_GET(self):
        if urlsplit(self.path).path=='/api/finishing/settings':
            if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
            if urlsplit(self.path).query:return self.reply(400,{'error':'Invalid query'})
            return self.reply(200,self.server.finishing.get_settings())
        if urlsplit(self.path).path=='/api/finishing':
            if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
            if urlsplit(self.path).query:return self.reply(400,{'error':'Invalid query'})
            return self.reply(200,self.server.finishing.snapshot())
        if urlsplit(self.path).path=='/api/live-start' or urlsplit(self.path).path.startswith('/api/live-start/'):return self.handle_live_start()
        if self.path=='/api/excel-writeback':
            if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
            try:return self.reply(200,self.server.excel_writeback.status())
            except (pyodbc.Error,OSError,ValueError,AttributeError):return self.reply(503,{'error':'Excel write status unavailable.'})
        if urlsplit(self.path).path=='/api/reviews' or urlsplit(self.path).path.startswith('/api/reviews/'):return self.handle_reviews()
        if urlsplit(self.path).path=='/api/releases' or urlsplit(self.path).path.startswith('/api/releases/'):return self.handle_releases()
        if urlsplit(self.path).path=='/api/placements' or urlsplit(self.path).path.startswith('/api/placements/'):return self.handle_placements()
        if urlsplit(self.path).path=='/api/incoming':return self.handle_incoming()
        if urlsplit(self.path).path.startswith('/api/excel/'):return self.handle_excel()
        if urlsplit(self.path).path=='/api/parking' or self.path.startswith('/api/parking/'):return self.handle_parking()
        if self.path=='/api/health':
            if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
            try:return self.reply(200,self.server.status_provider())
            except Exception:return self.reply(503,{'error':'Operating status unavailable.'})
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        return self.reply(404,{'error':'Not found'})
    def do_POST(self):
        if urlsplit(self.path).path=='/api/finishing/settings':
            if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
            if urlsplit(self.path).query:return self.reply(400,{'error':'Invalid query'})
            try:
                if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=4096:raise ValueError('Invalid request size')
                return self.reply(200,self.server.finishing.update_settings(json.loads(self.rfile.read(size))))
            except (ValueError,TypeError,UnicodeError) as error:return self.reply(400,{'error':str(error)})
            except OSError:return self.reply(503,{'error':'Could not save finishing settings.'})
        if urlsplit(self.path).path=='/api/finishing':return self.reply(405,{'error':'Finishing priorities are read-only'})
        if urlsplit(self.path).path=='/api/live-start' or urlsplit(self.path).path.startswith('/api/live-start/'):return self.handle_live_start()
        if urlsplit(self.path).path=='/api/reviews' or urlsplit(self.path).path.startswith('/api/reviews/'):return self.handle_reviews()
        if urlsplit(self.path).path=='/api/releases' or urlsplit(self.path).path.startswith('/api/releases/'):return self.handle_releases()
        if urlsplit(self.path).path=='/api/placements' or urlsplit(self.path).path.startswith('/api/placements/'):return self.handle_placements()
        if urlsplit(self.path).path=='/api/incoming':return self.handle_incoming()
        if urlsplit(self.path).path.startswith('/api/excel/'):return self.handle_excel()
        if urlsplit(self.path).path=='/api/parking' or self.path.startswith('/api/parking/'):return self.handle_parking()
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        return self.reply(404,{'error':'Not found'})

    def handle_live_start(self):
        if not self.allowed():return self.reply(403,{'error':'Origin not allowed'})
        try:
            url=urlsplit(self.path)
            if url.path not in ('/api/live-start','/api/live-start/history'):return self.reply(404,{'error':'Not found'})
            if url.query:raise ValueError('Invalid query')
            if self.command=='GET':
                return self.reply(200,self.server.live_start.history() if url.path.endswith('/history') else self.server.live_start.preview())
            if self.command!='POST' or url.path!='/api/live-start':return self.reply(405,{'error':'Method not allowed'})
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'JSON required'})
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=16384:raise ValueError('Invalid request size')
            return self.reply(200,self.server.live_start.apply(json.loads(self.rfile.read(size))))
        except Conflict as error:return self.reply(409,{'error':str(error)})
        except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Check the preview, supervisor name, reason and all start acknowledgments.'})
        except (pyodbc.Error,OSError,RuntimeError,AttributeError,KeyError):return self.reply(503,{'error':'Start outcome could not be confirmed. It may have applied. Keep the same details and retry, or check start history. Save and close both workbooks if they are busy.'})

def run():
    server = ThreadingHTTPServer(('127.0.0.1',4182),RecordHandler)
    server.daemon_threads = True
    from sqlserver_store import initialize_database,ping_database
    initialize_database()
    from parking_store import ParkingStore
    server.parking = ParkingStore()
    from excel_records import ExcelRecords
    server.excel = ExcelRecords()
    from finishing_priority import FinishingPriority
    server.finishing = FinishingPriority(parking=server.parking.snapshot,sources=server.excel.configuration)
    from scan_queue import ScanQueue
    server.incoming = ScanQueue()
    from placements import PlacementStore
    server.placements = PlacementStore()
    from excel_writeback import ExcelWriteback
    server.excel_writeback = ExcelWriteback(reader=server.excel)
    from automatic_allocation import AutomaticAllocation
    server.automatic_allocation = AutomaticAllocation(writer=server.excel_writeback)
    from live_start import LiveStartStore
    server.live_start = LiveStartStore(reader=server.excel,writer=server.excel_writeback)
    from releases import ReleaseStore
    from automatic_release import AutomaticRelease
    server.automatic_release = AutomaticRelease(writer=server.excel_writeback)
    server.releases = ReleaseStore(automatic=server.automatic_release)
    from scan_reviews import ReviewStore
    server.reviews = ReviewStore()
    from operations_status import status_snapshot
    from backup_probe import CachedBackupProbe
    backup_probe=CachedBackupProbe()
    server.status_provider = lambda:status_snapshot(ping_database,backup_probe=backup_probe)
    stopping=threading.Event()
    finishing_wake=threading.Event()
    excel_wake=threading.Event()
    def observe_finishing_priorities():
        while not stopping.is_set():
            server.finishing.refresh()
            finishing_wake.wait(1.0)
            finishing_wake.clear()
    finishing_worker=threading.Thread(target=observe_finishing_priorities,daemon=True)
    finishing_worker.start()
    def observe_saved_scans():
        while not stopping.is_set():
            try:
                if server.incoming.poll(server.excel):
                    excel_wake.set()
            except (pyodbc.Error,OSError,ValueError,RuntimeError,TypeError):pass
            stopping.wait(0.4)
    scan_worker=threading.Thread(target=observe_saved_scans,daemon=True)
    scan_worker.start()
    def observe_paint_scans():
        while not stopping.is_set():
            try:
                if server.releases.queue.poll(server.excel):
                    excel_wake.set()
            except (pyodbc.Error,OSError,ValueError,RuntimeError,TypeError):pass
            stopping.wait(0.8)
    paint_worker=threading.Thread(target=observe_paint_scans,daemon=True)
    paint_worker.start()
    def write_position_instructions():
        while not stopping.is_set():
            did_work=False
            try:
                # Reconcile scan-derived availability before offering it again.
                for _ in range(50):
                    if server.automatic_release.tick() is None:break
                    did_work=True
                if server.automatic_release.last_check_ready:
                    for _ in range(50):
                        if server.automatic_allocation.tick() is None:break
                        did_work=True
            except (pyodbc.Error,OSError,ValueError,RuntimeError,TypeError):pass
            try:
                if server.excel_writeback.tick():
                    did_work=True
            except (pyodbc.Error,OSError,ValueError,RuntimeError,TypeError):pass
            if did_work:
                with server.finishing.lock:server.finishing.fetched=-1000
                finishing_wake.set()
            excel_wake.wait(0.6)
            excel_wake.clear()
    excel_worker=threading.Thread(target=write_position_instructions,daemon=True)
    excel_worker.start()
    try:
        server.serve_forever()
    finally:
        stopping.set()
        scan_worker.join(timeout=6)
        paint_worker.join(timeout=6)
        server.server_close()
if __name__ == '__main__':
    run()
