-- Dedicated trolley pilot database; Windows authentication.
IF DB_ID(N'TrolleyTrackingPilot') IS NULL CREATE DATABASE [TrolleyTrackingPilot];
GO
USE [TrolleyTrackingPilot];
GO

IF OBJECT_ID(N'dbo.ParkingPositions',N'U') IS NULL
CREATE TABLE dbo.ParkingPositions (
 PositionId varchar(3) NOT NULL PRIMARY KEY,
 Lane char(1) NOT NULL, PositionNumber tinyint NOT NULL,
 State varchar(12) NOT NULL DEFAULT 'needs-check', Version int NOT NULL DEFAULT 0,
 UpdatedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 LastConfirmedAt datetimeoffset(6) NULL,
 CONSTRAINT UQ_ParkingLaneNumber UNIQUE(Lane,PositionNumber),
 CONSTRAINT CK_ParkingIdentity CHECK(Lane COLLATE Latin1_General_100_BIN2 IN ('A','B') AND PositionNumber BETWEEN 1 AND 25 AND PositionId COLLATE Latin1_General_100_BIN2=Lane+CONVERT(varchar(2),PositionNumber)),
 CONSTRAINT CK_ParkingState CHECK(State IN ('needs-check','available','reserved','occupied')),
 CONSTRAINT CK_ParkingVersion CHECK(Version>=0),
 CONSTRAINT CK_ParkingAvailable CHECK(State<>'available' OR LastConfirmedAt IS NOT NULL));

IF OBJECT_ID(N'dbo.ParkingLoads',N'U') IS NULL
CREATE TABLE dbo.ParkingLoads (
 LoadId uniqueidentifier NOT NULL PRIMARY KEY, WorkOrder nvarchar(40) NOT NULL,
 MaterialCode nvarchar(40) NULL, Description nvarchar(200) NULL,
 Quantity decimal(18,3) NOT NULL, Unit varchar(4) NOT NULL,
 CreatedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT CK_ParkingLoadQuantity CHECK(Quantity>0),
 CONSTRAINT CK_ParkingLoadUnit CHECK(Unit IN ('sets','pcs')),
 CONSTRAINT CK_ParkingLoadOrder CHECK(LEN(LTRIM(RTRIM(WorkOrder)))>0));

IF OBJECT_ID(N'dbo.ParkingAssignments',N'U') IS NULL
CREATE TABLE dbo.ParkingAssignments (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY,
 LoadId uniqueidentifier NOT NULL REFERENCES dbo.ParkingLoads(LoadId),
 PositionId varchar(3) NOT NULL REFERENCES dbo.ParkingPositions(PositionId),
 State varchar(12) NOT NULL,
 StartedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 PlacedAt datetimeoffset(6) NULL, EndedAt datetimeoffset(6) NULL,
 CONSTRAINT CK_ParkingAssignmentState CHECK((State IN ('reserved','occupied') AND EndedAt IS NULL) OR (State IN ('released','cancelled') AND EndedAt IS NOT NULL)),
 CONSTRAINT CK_ParkingAssignmentTime CHECK(EndedAt IS NULL OR EndedAt>=StartedAt));
IF COL_LENGTH(N'dbo.ParkingAssignments',N'PlacedAt') IS NULL
ALTER TABLE dbo.ParkingAssignments ADD PlacedAt datetimeoffset(6) NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_ParkingActivePosition' AND object_id=OBJECT_ID(N'dbo.ParkingAssignments'))
CREATE UNIQUE INDEX UX_ParkingActivePosition ON dbo.ParkingAssignments(PositionId) WHERE EndedAt IS NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_ParkingActiveLoad' AND object_id=OBJECT_ID(N'dbo.ParkingAssignments'))
CREATE UNIQUE INDEX UX_ParkingActiveLoad ON dbo.ParkingAssignments(LoadId) WHERE EndedAt IS NULL;

IF OBJECT_ID(N'dbo.ParkingAudit',N'U') IS NULL
CREATE TABLE dbo.ParkingAudit (
 AuditId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 PositionId varchar(3) NOT NULL REFERENCES dbo.ParkingPositions(PositionId),
 LoadId uniqueidentifier NULL REFERENCES dbo.ParkingLoads(LoadId),
 Action varchar(24) NOT NULL, PositionVersion int NOT NULL,
 Reason nvarchar(1000) NOT NULL, ReportedBy nvarchar(80) NOT NULL,
 ServiceAccount nvarchar(256) NOT NULL, RequestId uniqueidentifier NOT NULL UNIQUE,
 BeforeState nvarchar(max) NOT NULL, AfterState nvarchar(max) NOT NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_ParkingAuditVersion UNIQUE(PositionId,PositionVersion),
 CONSTRAINT CK_ParkingAuditVersion CHECK(PositionVersion>0),
 CONSTRAINT CK_ParkingAuditAction CHECK(Action IN ('initial-confirmed','reserved','placement-confirmed','released','cancelled','marked-unconfirmed')),
 CONSTRAINT CK_ParkingAuditReason CHECK(LEN(LTRIM(RTRIM(Reason)))>=5),
 CONSTRAINT CK_ParkingAuditStaff CHECK(LEN(LTRIM(RTRIM(ReportedBy)))>=2),
 CONSTRAINT CK_ParkingAuditJson CHECK(ISJSON(BeforeState)=1 AND ISJSON(AfterState)=1));

IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A1') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A1','A',1);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B1') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B1','B',1);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A2') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A2','A',2);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B2') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B2','B',2);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A3') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A3','A',3);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B3') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B3','B',3);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A4') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A4','A',4);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B4') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B4','B',4);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A5') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A5','A',5);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B5') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B5','B',5);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A6') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A6','A',6);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B6') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B6','B',6);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A7') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A7','A',7);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B7') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B7','B',7);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A8') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A8','A',8);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B8') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B8','B',8);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A9') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A9','A',9);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B9') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B9','B',9);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A10') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A10','A',10);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B10') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B10','B',10);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A11') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A11','A',11);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B11') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B11','B',11);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A12') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A12','A',12);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B12') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B12','B',12);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A13') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A13','A',13);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B13') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B13','B',13);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A14') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A14','A',14);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B14') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B14','B',14);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A15') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A15','A',15);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B15') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B15','B',15);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A16') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A16','A',16);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B16') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B16','B',16);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A17') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A17','A',17);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B17') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B17','B',17);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A18') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A18','A',18);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B18') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B18','B',18);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A19') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A19','A',19);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B19') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B19','B',19);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A20') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A20','A',20);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B20') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B20','B',20);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A21') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A21','A',21);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B21') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B21','B',21);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A22') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A22','A',22);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B22') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B22','B',22);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A23') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A23','A',23);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B23') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B23','B',23);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A24') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A24','A',24);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B24') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B24','B',24);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='A25') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('A25','A',25);
IF NOT EXISTS(SELECT 1 FROM dbo.ParkingPositions WHERE PositionId='B25') INSERT INTO dbo.ParkingPositions (PositionId,Lane,PositionNumber) VALUES ('B25','B',25);
GO

-- Saved Station 1 observations; no parking movement side effects.

IF OBJECT_ID(N'dbo.ScanSources',N'U') IS NULL
CREATE TABLE dbo.ScanSources (
 SourceKey varchar(60) NOT NULL PRIMARY KEY, FileIdentity char(64) NULL,
 BaselineAt datetimeoffset(6) NULL, LastReadAt datetimeoffset(6) NULL,
 LastAttemptAt datetimeoffset(6) NULL, SourceSavedAt datetimeoffset(6) NULL,
 LatestSha char(64) NULL, Revision int NOT NULL DEFAULT 0,
 HighRow int NOT NULL DEFAULT 0, ReviewRequired bit NOT NULL DEFAULT 0,
 LastError nvarchar(300) NULL,
 CONSTRAINT CK_ScanRevision CHECK(Revision>=0 AND HighRow>=0));
IF OBJECT_ID(N'dbo.IncomingScanEvents',N'U') IS NULL
CREATE TABLE dbo.IncomingScanEvents (
 EventId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 SourceKey varchar(60) NOT NULL REFERENCES dbo.ScanSources(SourceKey),
 RowNumber int NOT NULL, Revision int NOT NULL,
 Kind varchar(8) NOT NULL, Reason nvarchar(200) NOT NULL,
 Payload nvarchar(max) NOT NULL, BeforeFingerprint char(64) NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_IncomingRowRevision UNIQUE(SourceKey,RowNumber,Revision),
 CONSTRAINT CK_IncomingKind CHECK(Kind IN ('pending','review')),
 CONSTRAINT CK_IncomingJson CHECK(ISJSON(Payload)=1));
IF OBJECT_ID(N'dbo.ScanSourceRows',N'U') IS NULL
CREATE TABLE dbo.ScanSourceRows (
 SourceKey varchar(60) NOT NULL REFERENCES dbo.ScanSources(SourceKey),
 RowNumber int NOT NULL, Fingerprint char(64) NOT NULL,
 Origin varchar(8) NOT NULL, IsComplete bit NOT NULL,
 WorkOrder varchar(40) NOT NULL, Present bit NOT NULL DEFAULT 1,
 CurrentEventId bigint NULL REFERENCES dbo.IncomingScanEvents(EventId),
 CONSTRAINT PK_ScanSourceRows PRIMARY KEY(SourceKey,RowNumber),
 CONSTRAINT CK_ScanOrigin CHECK(Origin IN ('baseline','new')));

-- Incoming-row reservations and physical placement.

IF OBJECT_ID(N'dbo.PlacementClaims',N'U') IS NULL
CREATE TABLE dbo.PlacementClaims (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY REFERENCES dbo.ParkingAssignments(AssignmentId),
 SourceKey varchar(60) NOT NULL, RowNumber int NOT NULL,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 State varchar(10) NOT NULL, ClosedAt datetimeoffset(6) NULL,
 CONSTRAINT FK_PlacementSourceRow FOREIGN KEY(SourceKey,RowNumber) REFERENCES dbo.ScanSourceRows(SourceKey,RowNumber),
 CONSTRAINT CK_PlacementClaimState CHECK((State IN ('reserved','placed') AND ClosedAt IS NULL) OR (State IN ('cancelled','released') AND ClosedAt IS NOT NULL)));
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name=N'UX_PlacementActiveRow' AND object_id=OBJECT_ID(N'dbo.PlacementClaims'))
CREATE UNIQUE INDEX UX_PlacementActiveRow ON dbo.PlacementClaims(SourceKey,RowNumber) WHERE ClosedAt IS NULL;

-- Worker-confirmed whole-load Paint departures.

IF OBJECT_ID(N'dbo.ReleaseUses',N'U') IS NULL
CREATE TABLE dbo.ReleaseUses (
 SourceKey varchar(60) NOT NULL, RowNumber int NOT NULL,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 AssignmentId uniqueidentifier NOT NULL UNIQUE REFERENCES dbo.ParkingAssignments(AssignmentId),
 RequestId uniqueidentifier NOT NULL UNIQUE,
 ReleasedAt datetimeoffset(6) NOT NULL DEFAULT (CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT PK_ReleaseUses PRIMARY KEY(SourceKey,RowNumber),
 CONSTRAINT FK_ReleaseSourceRow FOREIGN KEY(SourceKey,RowNumber) REFERENCES dbo.ScanSourceRows(SourceKey,RowNumber));

-- Append-only worker review decisions; no parking mutations.

IF OBJECT_ID(N'dbo.ScanReviewNotes',N'U') IS NULL
CREATE TABLE dbo.ScanReviewNotes (
 NoteId bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
 EventId bigint NOT NULL REFERENCES dbo.IncomingScanEvents(EventId),
 ReviewVersion int NOT NULL,
 Decision varchar(16) NOT NULL, ReportedBy nvarchar(80) NOT NULL,
 Reason nvarchar(1000) NOT NULL, ServiceAccount nvarchar(256) NOT NULL,
 RequestId uniqueidentifier NOT NULL UNIQUE, RequestData nvarchar(max) NOT NULL,
 RecordedAt datetimeoffset(6) NOT NULL DEFAULT(CONVERT(datetimeoffset(6),SYSUTCDATETIME())),
 CONSTRAINT UQ_ScanReviewVersion UNIQUE(EventId,ReviewVersion),
 CONSTRAINT CK_ScanReviewVersion CHECK(ReviewVersion>0),
 CONSTRAINT CK_ScanReviewDecision CHECK(Decision IN ('investigate','escalate','checked')),
 CONSTRAINT CK_ScanReviewJson CHECK(ISJSON(RequestData)=1));


-- Confirmation-only Excel position outbox. Runtime schema: excel_writeback.py.
IF OBJECT_ID(N'dbo.ExcelPositionWrites',N'U') IS NULL
CREATE TABLE dbo.ExcelPositionWrites (
 AssignmentId uniqueidentifier NOT NULL PRIMARY KEY,
 PositionId varchar(3) NOT NULL, RowNumber int NOT NULL,
 FileIdentity char(64) NOT NULL, SourceRecord nvarchar(max) NOT NULL,
 State varchar(8) NOT NULL DEFAULT 'pending', Attempts int NOT NULL DEFAULT 0,
 LastError varchar(40) NULL, CreatedAt datetimeoffset(6) NOT NULL DEFAULT SYSUTCDATETIME(),
 LastAttemptAt datetimeoffset(6) NULL, WrittenAt datetimeoffset(6) NULL,
 CONSTRAINT CK_ExcelPositionWriteState CHECK(State IN ('pending','saved','review')),
 CONSTRAINT CK_ExcelPositionWriteRecord CHECK(ISJSON(SourceRecord)=1));

-- Explicit supervised start; runtime schema: live_start_schema.py.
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
