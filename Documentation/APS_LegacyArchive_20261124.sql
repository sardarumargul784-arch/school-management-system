/* Keep SQL Server model-inherited university tables intact but outside the live school schema. */
USE [SchoolManagementSystem];
SET NOCOUNT ON;
SET XACT_ABORT ON;
IF SCHEMA_ID(N'legacy') IS NULL EXEC(N'CREATE SCHEMA [legacy]');
BEGIN TRANSACTION;
IF OBJECT_ID(N'dbo.teacher',N'U') IS NOT NULL ALTER SCHEMA [legacy] TRANSFER [dbo].[teacher];
IF OBJECT_ID(N'dbo.student',N'U') IS NOT NULL ALTER SCHEMA [legacy] TRANSFER [dbo].[student];
IF OBJECT_ID(N'dbo.course',N'U') IS NOT NULL ALTER SCHEMA [legacy] TRANSFER [dbo].[course];
IF OBJECT_ID(N'dbo.enrollment',N'U') IS NOT NULL ALTER SCHEMA [legacy] TRANSFER [dbo].[enrollment];
IF OBJECT_ID(N'dbo.allocation',N'U') IS NOT NULL ALTER SCHEMA [legacy] TRANSFER [dbo].[allocation];
COMMIT TRANSACTION;
SELECT s.name SchemaName,t.name TableName,SUM(p.rows) RecordCount
FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id
JOIN sys.partitions p ON p.object_id=t.object_id AND p.index_id IN (0,1)
WHERE s.name IN ('school','legacy') GROUP BY s.name,t.name ORDER BY s.name,t.name;
