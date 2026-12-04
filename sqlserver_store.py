"""Microsoft SQL Server connection and active parking schema; Windows authentication."""
import re
from contextlib import contextmanager
import pyodbc
from deployment import load_deployment
_DEPLOYMENT=load_deployment()
DEFAULT_DATABASE=_DEPLOYMENT['database']
SERVER=_DEPLOYMENT['server']
TABLES=('ParkingPositions', 'ParkingLoads', 'ParkingAssignments', 'ParkingAudit', 'ScanSources', 'ScanSourceRows', 'IncomingScanEvents', 'PlacementClaims', 'ReleaseUses', 'ScanReviewNotes', 'ExcelPositionWrites', 'LiveTrackingStarts', 'LiveTrackingStartRows')

def identifier(value):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,127}',value):
        raise ValueError('Invalid database name')
    return '['+value+']'


def odbc_value(value):
    return '{'+value.replace('}','}}')+'}'


@contextmanager
def connect(database=DEFAULT_DATABASE,autocommit=False):
    identifier(database)
    connection=pyodbc.connect('DRIVER={ODBC Driver 18 for SQL Server};SERVER='+odbc_value(SERVER)+';DATABASE='+odbc_value(database)+';Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;',autocommit=autocommit,timeout=5)
    connection.timeout=15
    try:
        yield connection
        if not autocommit:connection.commit()
    except Exception:
        if not autocommit:connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(database=DEFAULT_DATABASE):
    name=identifier(database)
    with connect('master',autocommit=True) as db:
        if db.execute('SELECT DB_ID(?)',database).fetchone()[0] is None:
            db.execute('CREATE DATABASE '+name)
    with connect(database) as db:
        from parking_store import initialize_parking
        initialize_parking(db)
        from scan_queue import initialize_scan_queue
        initialize_scan_queue(db)
        from placements import initialize_placements
        initialize_placements(db)
        from releases import initialize_releases
        initialize_releases(db)
        from scan_reviews import initialize_reviews
        initialize_reviews(db)


def drop_test_database(database):
    if not re.fullmatch(r'TrolleyTrackingPilot_Test_[a-f0-9]{12}',database):
        raise ValueError('Only an isolated generated test database can be removed')
    name=identifier(database)
    with connect('master',autocommit=True) as db:
        db.execute('ALTER DATABASE '+name+' SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
        db.execute('DROP DATABASE '+name)


def ping_database(database=DEFAULT_DATABASE):
    with connect(database) as db:
        for table in TABLES:db.execute('SELECT TOP (1) 1 FROM dbo.'+table).fetchone()
    return True
