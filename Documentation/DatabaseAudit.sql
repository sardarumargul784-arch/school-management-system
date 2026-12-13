/* Read-only APS school database audit. Run in SSMS against the existing database. */
USE [SchoolManagementSystem];
GO
SET NOCOUNT ON;
PRINT CONCAT('Server: ', CONVERT(nvarchar(128),SERVERPROPERTY('ServerName')));
PRINT CONCAT('Database: ', DB_NAME());
GO

/* Expected APS class names and order. */
DECLARE @ExpectedClasses TABLE (Class_Order int PRIMARY KEY, Grade_Level varchar(30), Short_Name varchar(20));
INSERT INTO @ExpectedClasses VALUES
(1,'Playgroup','PG'),(2,'Nursery','Nursery'),(3,'Prep','Prep'),
(4,'Class 1','1'),(5,'Class 2','2'),(6,'Class 3','3'),(7,'Class 4','4'),
(8,'Class 5','5'),(9,'Class 6','6'),(10,'Class 7','7'),(11,'Class 8','8'),(12,'Class 9','9'),(13,'Class 10','10');
IF (SELECT COUNT(*) FROM school.CLASS WHERE Is_Active=1) <> 13
    THROW 51000, 'Expected exactly 13 active APS classes.', 1;
IF EXISTS (SELECT Class_Order,Grade_Level,Short_Name FROM @ExpectedClasses EXCEPT SELECT Class_Order,Grade_Level,Short_Name FROM school.CLASS WHERE Is_Active=1)
 OR EXISTS (SELECT Class_Order,Grade_Level,Short_Name FROM school.CLASS WHERE Is_Active=1 EXCEPT SELECT Class_Order,Grade_Level,Short_Name FROM @ExpectedClasses)
    THROW 51001, 'Active class list or ordering differs from expected APS structure.', 1;
IF EXISTS (SELECT 1 FROM school.CLASS WHERE Is_Active=1 AND (Grade_Level LIKE '%KG%' OR Grade_Level LIKE '%Kindergarten%'))
    THROW 51002, 'Obsolete KG/Kindergarten class label found in active classes.', 1;
IF EXISTS (SELECT 1 FROM sys.columns c JOIN sys.tables t ON t.object_id=c.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
           WHERE c.name LIKE '%Credit%Hour%' OR c.name='cr_hours')
    THROW 51003, 'Credit-hour column remains in the database.', 1;
IF EXISTS (SELECT 1 FROM school.CLASS c WHERE c.Is_Active=1 AND
           (SELECT COUNT(*) FROM school.SECTION s WHERE s.Class_ID=c.Class_ID AND s.Is_Active=1)<2)
    THROW 51004, 'An active class has fewer than two active sections.', 1;
IF EXISTS (SELECT Class_ID,Academic_Group_ID,Section_Name FROM school.SECTION WHERE Is_Active=1 GROUP BY Class_ID,Academic_Group_ID,Section_Name HAVING COUNT(*)>1)
    THROW 51005, 'Duplicate active section exists within a class/group.', 1;
IF (SELECT COUNT(*) FROM school.ACADEMIC_GROUP WHERE Is_Active=1) <> 4
    THROW 51009, 'Expected Biology and Computer Science groups for Classes 9 and 10.', 1;
IF (SELECT COUNT(*) FROM school.ACADEMIC_GROUP_SUBJECT) <> 32
    THROW 51010, 'Expected eight required subjects in each of four academic groups.', 1;
IF EXISTS (SELECT 1 FROM school.SECTION s JOIN school.CLASS c ON c.Class_ID=s.Class_ID
           WHERE s.Is_Active=1 AND c.Class_Order IN (12,13) AND s.Academic_Group_ID IS NULL)
    THROW 51011, 'Active Class 9/10 section is missing its academic group.', 1;
IF EXISTS (SELECT 1 FROM school.SECTION s JOIN school.ACADEMIC_GROUP g ON g.Academic_Group_ID=s.Academic_Group_ID
           WHERE s.Is_Active=1 AND s.Academic_Group_ID IS NOT NULL AND s.Class_ID<>g.Class_ID)
    THROW 51012, 'Section academic group belongs to a different class.', 1;
IF EXISTS (SELECT 1 FROM school.ACADEMIC_GROUP g JOIN school.CLASS c ON c.Class_ID=g.Class_ID
           WHERE g.Is_Active=1 AND c.Class_Order IN (12,13) AND
           (SELECT COUNT(*) FROM school.ACADEMIC_GROUP_SUBJECT gs WHERE gs.Academic_Group_ID=g.Academic_Group_ID)<>8)
    THROW 51013, 'A Class 9/10 group does not have exactly eight subjects.', 1;
IF EXISTS (SELECT 1 FROM school.CLASS_SUBJECT cs JOIN school.TEACHER t ON t.Teacher_ID=cs.Teacher_ID
           JOIN school.SUBJECTS sub ON sub.Subject_ID=cs.Subject_ID
           WHERE cs.Is_Active=1 AND t.Department_ID<>sub.Department_ID)
    THROW 51014, 'A class subject has a teacher from the wrong department.', 1;
IF EXISTS (SELECT 1 FROM school.CLASS c WHERE c.Is_Active=1 AND
           (SELECT COUNT(DISTINCT e.Student_ID) FROM school.ENROLLMENT e
            JOIN school.SECTION s ON s.Section_ID=e.Section_ID AND s.Class_ID=c.Class_ID AND s.Is_Active=1
            WHERE e.Status='Active' AND e.Academic_Year_ID=(SELECT Academic_Year_ID FROM school.ACADEMIC_YEAR WHERE Is_Current=1))<20)
    THROW 51015, 'An active class has fewer than 20 current students.', 1;
IF EXISTS (SELECT 1 FROM school.ACADEMIC_GROUP g JOIN school.CLASS c ON c.Class_ID=g.Class_ID
           WHERE g.Is_Active=1 AND c.Class_Order IN (12,13) AND
           (SELECT COUNT(DISTINCT e.Student_ID) FROM school.ENROLLMENT e
            WHERE e.Academic_Group_ID=g.Academic_Group_ID AND e.Status='Active'
              AND e.Academic_Year_ID=(SELECT Academic_Year_ID FROM school.ACADEMIC_YEAR WHERE Is_Current=1))<20)
    THROW 51016, 'A Class 9/10 academic group has fewer than 20 current students.', 1;
IF EXISTS (SELECT Student_ID,Attendance_Date FROM school.ATTENDANCE GROUP BY Student_ID,Attendance_Date HAVING COUNT(*)>1)
    THROW 51006, 'Duplicate student attendance date found.', 1;
IF EXISTS (SELECT Student_ID,Academic_Year_ID FROM school.ENROLLMENT WHERE Status='Active' GROUP BY Student_ID,Academic_Year_ID HAVING COUNT(*)>1)
    THROW 51007, 'Duplicate active enrollment found for a student/session.', 1;
IF EXISTS (SELECT 1 FROM school.FEE f CROSS APPLY (SELECT COALESCE(SUM(p.Amount_Paid),0) Paid FROM school.PAYMENT p WHERE p.Fee_ID=f.Fee_ID) p WHERE p.Paid>f.Amount-f.Discount_Amount)
    THROW 51008, 'A fee has payments exceeding its discounted amount.', 1;
PRINT 'APS classes, groups, curriculum, rosters, teaching coverage, credit hours, sections, attendance, enrollment, and fees passed.';
GO

/* Schema overview and active classes */
SELECT s.name AS SchemaName,t.name AS TableName,COALESCE(SUM(p.rows),0) AS RecordCount
FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id
LEFT JOIN sys.partitions p ON p.object_id=t.object_id AND p.index_id IN (0,1)
GROUP BY s.name,t.name ORDER BY s.name,t.name;
SELECT Class_Order,Grade_Level,Short_Name FROM school.CLASS WHERE Is_Active=1 ORDER BY Class_Order;
SELECT c.Grade_Level,COALESCE(g.Group_Name,'(no group)') Academic_Group,s.Section_Name
FROM school.CLASS c JOIN school.SECTION s ON s.Class_ID=c.Class_ID
LEFT JOIN school.ACADEMIC_GROUP g ON g.Academic_Group_ID=s.Academic_Group_ID
WHERE c.Is_Active=1 AND s.Is_Active=1 ORDER BY c.Class_Order,g.Group_Name,s.Section_Name;
SELECT c.Grade_Level,g.Group_Name,g.Group_Code,sub.Subject_Name
FROM school.ACADEMIC_GROUP g JOIN school.CLASS c ON c.Class_ID=g.Class_ID
JOIN school.ACADEMIC_GROUP_SUBJECT gs ON gs.Academic_Group_ID=g.Academic_Group_ID
JOIN school.SUBJECTS sub ON sub.Subject_ID=gs.Subject_ID
WHERE g.Is_Active=1 ORDER BY c.Class_Order,g.Group_Name,sub.Subject_Name;
SELECT c.Grade_Level,COALESCE(g.Group_Name,'(no group)') Academic_Group,
       COUNT(DISTINCT e.Student_ID) CurrentStudents
FROM school.CLASS c JOIN school.SECTION s ON s.Class_ID=c.Class_ID AND s.Is_Active=1
LEFT JOIN school.ACADEMIC_GROUP g ON g.Academic_Group_ID=s.Academic_Group_ID
LEFT JOIN school.ENROLLMENT e ON e.Section_ID=s.Section_ID AND e.Status='Active'
 AND e.Academic_Year_ID=(SELECT Academic_Year_ID FROM school.ACADEMIC_YEAR WHERE Is_Current=1)
WHERE c.Is_Active=1 GROUP BY c.Class_Order,c.Grade_Level,g.Group_Name ORDER BY c.Class_Order,g.Group_Name;

/* Keys, constraints, and live result-report availability */
SELECT COUNT(*) AS PrimaryKeyCount FROM sys.key_constraints WHERE type='PK';
SELECT COUNT(*) AS ForeignKeyCount FROM sys.foreign_keys;
SELECT COUNT(*) AS CheckConstraintCount FROM sys.check_constraints;
SELECT COUNT(*) AS UniqueIndexCount FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id WHERE i.is_unique=1 AND i.is_primary_key=0;
SELECT COUNT(*) AS ResultReportRows FROM school.VW_STUDENT_RESULT_REPORT;
DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS;
DBCC CHECKDB ([SchoolManagementSystem]) WITH NO_INFOMSGS;
GO

