USE [SchoolManagementSystem];
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
IF EXISTS(SELECT 1 FROM [school].[APS_MIGRATION_LOG] WHERE Migration_Name='APS_Curriculum_20261124_v1')
BEGIN PRINT 'APS_Curriculum_20261124_v1 already applied.'; RETURN; END;
BEGIN TRANSACTION;

CREATE TABLE [school].[SUBJECT_LEGACY_ARCHIVE](Subject_ID int NOT NULL PRIMARY KEY,Original_Subject_Name varchar(100) NOT NULL,Original_Description varchar(200) NULL,Archived_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
INSERT [school].[SUBJECT_LEGACY_ARCHIVE](Subject_ID,Original_Subject_Name,Original_Description)
SELECT Subject_ID,Subject_Name,Description FROM [school].[SUBJECTS] WHERE Subject_ID=17;
ALTER TABLE [school].[SUBJECTS] ADD Is_Active bit NOT NULL CONSTRAINT DF_SUBJECTS_Is_Active DEFAULT(1);
GO
UPDATE [school].[SUBJECTS] SET Subject_Name='Commerce',Description='School-level commerce subject' WHERE Subject_ID=14;
UPDATE [school].[SUBJECTS] SET Subject_Name='Library Studies',Description='Library use and information skills' WHERE Subject_ID=15;
UPDATE [school].[SUBJECTS] SET Subject_Name=CONCAT('Archived Subject ',Subject_ID),Is_Active=0 WHERE Subject_ID=17;

ALTER TABLE [school].[DEPARTMENT] ADD Is_Active bit NOT NULL CONSTRAINT DF_DEPARTMENT_Is_Active DEFAULT(1);
GO
UPDATE [school].[DEPARTMENT] SET Department_Name='Commerce' WHERE Department_ID=14;
UPDATE [school].[DEPARTMENT] SET Department_Name='Library Studies' WHERE Department_ID=15;
UPDATE [school].[DEPARTMENT] SET Department_Name=CONCAT('Archived Subject Group ',Department_ID),Is_Active=0 WHERE Department_ID=17;

ALTER TABLE [school].[CLASS_SUBJECT] ADD Is_Active bit NOT NULL CONSTRAINT DF_CLASS_SUBJECT_Is_Active DEFAULT(0);
GO
DECLARE @newStart int=(SELECT ISNULL(MAX(Class_Subject_ID),0)+1 FROM [school].[CLASS_SUBJECT]);
DECLARE @classes TABLE(Class_Order int,Class_ID int);
INSERT @classes SELECT Class_Order,Class_ID FROM [school].[CLASS] WHERE Is_Active=1;
DECLARE @subjects TABLE(Class_Order int,Subject_ID int);
INSERT @subjects VALUES(1,2),(1,3),(1,4),(2,2),(2,3),(2,4),(3,2),(3,3),(3,4),
 (4,2),(4,3),(4,4),(4,8),(4,10),(5,2),(5,3),(5,4),(5,8),(5,10),
 (6,2),(6,3),(6,4),(6,8),(6,10),(7,2),(7,3),(7,4),(7,8),(7,10),
 (8,2),(8,3),(8,4),(8,8),(8,10),(9,2),(9,3),(9,4),(9,8),(9,10),
 (10,2),(10,3),(10,4),(10,8),(10,10),(11,2),(11,3),(11,4),(11,8),(11,10),
 (12,1),(12,2),(12,3),(12,4),(12,5),(13,6),(13,7),(13,8),(13,9),(13,10);
;WITH Assignments AS (
 SELECT ROW_NUMBER() OVER(ORDER BY s.Class_Order,s.Subject_ID) rn,c.Class_ID,s.Subject_ID,t.Teacher_ID
 FROM @subjects s JOIN @classes c ON c.Class_Order=s.Class_Order
 JOIN [school].[SUBJECTS] su ON su.Subject_ID=s.Subject_ID AND su.Is_Active=1
 JOIN [school].[TEACHER] t ON t.Department_ID=su.Department_ID AND t.Teacher_ID=su.Subject_ID
)
INSERT [school].[CLASS_SUBJECT](Class_Subject_ID,Class_ID,Subject_ID,Teacher_ID,Section_ID,Is_Active)
SELECT @newStart+rn-1,Class_ID,Subject_ID,Teacher_ID,NULL,1 FROM Assignments;
CREATE INDEX IX_CLASS_SUBJECT_Active_Class ON [school].[CLASS_SUBJECT](Class_ID,Subject_ID) WHERE Is_Active=1;

EXEC(N'CREATE OR ALTER TRIGGER [school].[TR_CLASS_SUBJECT_ValidAssignment] ON [school].[CLASS_SUBJECT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN [school].[SUBJECTS] s ON s.Subject_ID=i.Subject_ID JOIN [school].[TEACHER] t ON t.Teacher_ID=i.Teacher_ID
           WHERE i.Is_Active=1 AND (s.Is_Active=0 OR (s.Department_ID<>t.Department_ID) OR (i.Section_ID IS NOT NULL AND NOT EXISTS(SELECT 1 FROM [school].[SECTION] x WHERE x.Section_ID=i.Section_ID AND x.Class_ID=i.Class_ID AND x.Is_Active=1))))
   THROW 50003,''Active class subject assignment has an inactive subject, mismatched teacher group, or section.'',1;
END');

INSERT [school].[APS_MIGRATION_LOG](Migration_Name) VALUES('APS_Curriculum_20261124_v1');
COMMIT TRANSACTION;
PRINT 'APS_Curriculum_20261124_v1 applied.';
