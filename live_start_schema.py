"""Backward-compatible live-start boundaries and append-only audit storage."""
SCHEMA = """
IF OBJECT_ID(N'dbo.LiveTrackingStarts',N'U') IS NULL
CREATE TABLE dbo.LiveTrackingStarts (
 StartId uniqueidentifier NOT NULL PRIMARY KEY,
 ReportedBy nvarchar(80) NOT NULL, Reason nvarchar(1000) NOT NULL,
 ServiceAccount nvarchar(256) NOT NULL,
 StartedAt datetimeoffset(6) NOT NULL DEFAULT(CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 RequestData nvarchar(max) NOT NULL, Receipt nvarchar(max) NOT NULL,
 CONSTRAINT CK_LiveStartJson CHECK(ISJSON(RequestData)=1 AND ISJSON(Receipt)=1));
IF OBJECT_ID(N'dbo.LiveTrackingStartRows',N'U') IS NULL
CREATE TABLE dbo.LiveTrackingStartRows (
 StartId uniqueidentifier NOT NULL REFERENCES dbo.LiveTrackingStarts(StartId),
 SourceKey varchar(60) NOT NULL, RowNumber int NOT NULL,
 PreviousRow nvarchar(max) NULL, BaselineRow nvarchar(max) NOT NULL,
 CONSTRAINT PK_LiveStartRows PRIMARY KEY(StartId,SourceKey,RowNumber),
 CONSTRAINT CK_LiveStartRowJson CHECK((PreviousRow IS NULL OR ISJSON(PreviousRow)=1) AND ISJSON(BaselineRow)=1));
IF COL_LENGTH(N'dbo.ScanSources',N'EventBoundary') IS NULL
ALTER TABLE dbo.ScanSources ADD EventBoundary bigint NOT NULL CONSTRAINT DF_ScanEventBoundary DEFAULT 0;
IF COL_LENGTH(N'dbo.ScanSources',N'ActiveStartId') IS NULL
ALTER TABLE dbo.ScanSources ADD ActiveStartId uniqueidentifier NULL;
IF COL_LENGTH(N'dbo.ScanSources',N'LiveStartedAt') IS NULL
ALTER TABLE dbo.ScanSources ADD LiveStartedAt datetimeoffset(6) NULL;
IF COL_LENGTH(N'dbo.LiveTrackingStarts',N'SourceStates') IS NULL
ALTER TABLE dbo.LiveTrackingStarts ADD SourceStates nvarchar(max) NULL
 CONSTRAINT CK_LiveStartSourceStates CHECK(SourceStates IS NULL OR ISJSON(SourceStates)=1);
"""

def initialize_live_start(db):
    db.execute(SCHEMA)
