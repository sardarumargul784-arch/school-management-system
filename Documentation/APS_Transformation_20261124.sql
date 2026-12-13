/* APS school migration, version 1. Run against SchoolManagementSystem after taking a verified backup. */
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

IF OBJECT_ID(N'[school].[APS_MIGRATION_LOG]', N'U') IS NULL
    CREATE TABLE [school].[APS_MIGRATION_LOG](Migration_Name varchar(100) NOT NULL PRIMARY KEY, Applied_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
IF EXISTS (SELECT 1 FROM [school].[APS_MIGRATION_LOG] WHERE Migration_Name='APS_20261124_v1')
BEGIN
    PRINT 'APS_20261124_v1 already applied.';
    RETURN;
END;

BEGIN TRANSACTION;

/* Preserve the original class labels before converting them to non-class archive labels. */
CREATE TABLE [school].[CLASS_LEGACY_ARCHIVE](
    Class_ID int NOT NULL PRIMARY KEY,
    Original_Grade_Level varchar(30) NOT NULL,
    Original_Description varchar(200) NULL,
    Archived_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME()
);
INSERT [school].[CLASS_LEGACY_ARCHIVE](Class_ID,Original_Grade_Level,Original_Description)
SELECT Class_ID,Grade_Level,Description FROM [school].[CLASS];

ALTER TABLE [school].[CLASS] ADD Short_Name varchar(20) NULL, Class_Order int NULL,
    Is_Active bit NOT NULL CONSTRAINT DF_CLASS_Is_Active DEFAULT(0);
GO
UPDATE [school].[CLASS] SET Grade_Level=CONCAT('Archived Class ',Class_ID),Description=COALESCE(Description,'')
WHERE Class_ID IS NOT NULL;

/* Create the APS levels in their required order; old IDs and references stay intact. */
DECLARE @classStart int=(SELECT ISNULL(MAX(Class_ID),0)+1 FROM [school].[CLASS]);
DECLARE @APSClasses TABLE(Ord int, ClassName varchar(30), ShortName varchar(20));
INSERT @APSClasses VALUES
 (1,'Playgroup','PG'),(2,'Nursery','Nursery'),(3,'Prep','Prep'),(4,'Class 1','1'),(5,'Class 2','2'),
 (6,'Class 3','3'),(7,'Class 4','4'),(8,'Class 5','5'),(9,'Class 6','6'),(10,'Class 7','7'),
 (11,'Class 8','8'),(12,'Class 9','9'),(13,'Class 10','10');
INSERT [school].[CLASS](Class_ID,Grade_Level,Description,Short_Name,Class_Order,Is_Active)
SELECT @classStart+Ord-1,ClassName,'APS school class level',ShortName,Ord,1 FROM @APSClasses;
CREATE UNIQUE INDEX UX_CLASS_Active_Order ON [school].[CLASS](Class_Order) WHERE Is_Active=1;
CREATE UNIQUE INDEX UX_CLASS_Active_Name ON [school].[CLASS](Grade_Level) WHERE Is_Active=1;

ALTER TABLE [school].[SECTION] ADD Section_Name varchar(10) NULL,
    Is_Active bit NOT NULL CONSTRAINT DF_SECTION_Is_Active DEFAULT(0);
GO
DECLARE @sectionStart int=(SELECT ISNULL(MAX(Section_ID),0)+1 FROM [school].[SECTION]);
;WITH ActiveClasses AS (SELECT Class_ID,Class_Order FROM [school].[CLASS] WHERE Is_Active=1),
Labels AS (SELECT v.Section_Name FROM (VALUES('A'),('B')) v(Section_Name)),
NewSections AS (SELECT ROW_NUMBER() OVER(ORDER BY c.Class_Order,l.Section_Name) rn,c.Class_ID,l.Section_Name
                FROM ActiveClasses c CROSS JOIN Labels l)
INSERT [school].[SECTION](Section_ID,Class_ID,Room_Number,Capacity,Section_Name,Is_Active)
SELECT @sectionStart+rn-1,Class_ID,CONCAT('APS-',RIGHT('00'+CAST(Class_ID AS varchar(2)),2),'-',Section_Name),30,Section_Name,1
FROM NewSections;
CREATE UNIQUE INDEX UX_SECTION_Class_Name ON [school].[SECTION](Class_ID,Section_Name);
CREATE UNIQUE INDEX UX_SECTION_Active_Room ON [school].[SECTION](Room_Number) WHERE Is_Active=1;

/* School profile/admission information; historical academic placement remains in ENROLLMENT. */
ALTER TABLE [school].[STUDENT] ADD Father_Name varchar(100) NULL, B_Form_Number varchar(30) NULL,
    Phone varchar(20) NULL, Student_Status varchar(20) NOT NULL CONSTRAINT DF_STUDENT_Status DEFAULT('Active'),
    Photograph_Path varchar(260) NULL;
GO
CREATE UNIQUE INDEX UX_STUDENT_BForm ON [school].[STUDENT](B_Form_Number) WHERE B_Form_Number IS NOT NULL;

CREATE TABLE [school].[ADMISSION](
 Admission_ID int NOT NULL PRIMARY KEY, Student_ID int NOT NULL UNIQUE,
 Admission_Number varchar(30) NOT NULL UNIQUE, Application_Date date NOT NULL,
 Previous_School varchar(150) NULL, Previous_Class_Name varchar(50) NULL,
 Status varchar(20) NOT NULL DEFAULT('Admitted'), Decision_Date date NULL,
 CONSTRAINT FK_ADMISSION_STUDENT FOREIGN KEY(Student_ID) REFERENCES [school].[STUDENT](Student_ID)
);
INSERT [school].[ADMISSION](Admission_ID,Student_ID,Admission_Number,Application_Date,Status)
SELECT s.Student_ID,s.Student_ID,CONCAT('APS-',RIGHT('000000'+CAST(s.Student_ID AS varchar(6)),6)),
       COALESCE(s.Admission_Date,e.First_Enrollment),'Admitted'
FROM [school].[STUDENT] s
OUTER APPLY(SELECT MIN(Enrollment_Date) First_Enrollment FROM [school].[ENROLLMENT] WHERE Student_ID=s.Student_ID) e;

CREATE TABLE [school].[STUDENT_DOCUMENT](Document_ID int NOT NULL PRIMARY KEY,Student_ID int NOT NULL,
 Document_Type varchar(40) NOT NULL,File_Path varchar(260) NOT NULL,Uploaded_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),
 Remarks varchar(200) NULL,CONSTRAINT FK_STUDENT_DOCUMENT_STUDENT FOREIGN KEY(Student_ID) REFERENCES [school].[STUDENT](Student_ID));
CREATE TABLE [school].[PREVIOUS_ACADEMIC_RECORD](Record_ID int NOT NULL PRIMARY KEY,Student_ID int NOT NULL,
 School_Name varchar(150) NOT NULL,Class_Name varchar(50) NOT NULL,Academic_Year varchar(20) NULL,
 Result_Summary varchar(200) NULL,CONSTRAINT FK_PREVIOUS_RECORD_STUDENT FOREIGN KEY(Student_ID) REFERENCES [school].[STUDENT](Student_ID));
CREATE TABLE [school].[STUDENT_TRANSFER](Transfer_ID int NOT NULL PRIMARY KEY,Student_ID int NOT NULL,
 From_Enrollment_ID int NULL,To_Enrollment_ID int NULL,Transfer_Date date NOT NULL,Reason varchar(200) NULL,
 CONSTRAINT FK_TRANSFER_STUDENT FOREIGN KEY(Student_ID) REFERENCES [school].[STUDENT](Student_ID),
 CONSTRAINT FK_TRANSFER_FROM_ENROLLMENT FOREIGN KEY(From_Enrollment_ID) REFERENCES [school].[ENROLLMENT](Enrollment_ID),
 CONSTRAINT FK_TRANSFER_TO_ENROLLMENT FOREIGN KEY(To_Enrollment_ID) REFERENCES [school].[ENROLLMENT](Enrollment_ID));

/* Academic sessions already exist as ACADEMIC_YEAR; add separately managed terms. */
ALTER TABLE [school].[ACADEMIC_YEAR] ADD Is_Current bit NOT NULL CONSTRAINT DF_ACADEMIC_YEAR_Current DEFAULT(0);
GO
UPDATE [school].[ACADEMIC_YEAR] SET Is_Current=CASE WHEN CAST(GETDATE() AS date) BETWEEN Start_Date AND End_Date THEN 1 ELSE 0 END;
CREATE UNIQUE INDEX UX_ACADEMIC_YEAR_Current ON [school].[ACADEMIC_YEAR](Is_Current) WHERE Is_Current=1;
CREATE TABLE [school].[TERM](Term_ID int NOT NULL PRIMARY KEY,Academic_Year_ID int NOT NULL,
 Term_Name varchar(30) NOT NULL,Start_Date date NULL,End_Date date NULL,
 CONSTRAINT FK_TERM_ACADEMIC_YEAR FOREIGN KEY(Academic_Year_ID) REFERENCES [school].[ACADEMIC_YEAR](Academic_Year_ID),
 CONSTRAINT UQ_TERM_Year_Name UNIQUE(Academic_Year_ID,Term_Name));
;WITH N AS (SELECT 1 n UNION ALL SELECT n+1 FROM N WHERE n<3),
T AS (SELECT ROW_NUMBER() OVER(ORDER BY y.Academic_Year_ID,n.n) rn,y.Academic_Year_ID,n.n FROM [school].[ACADEMIC_YEAR] y CROSS JOIN N)
INSERT [school].[TERM](Term_ID,Academic_Year_ID,Term_Name)
SELECT rn,Academic_Year_ID,CONCAT('Term ',n) FROM T OPTION(MAXRECURSION 3);

/* Attendance keeps historical IDs; section/remarks are nullable for pre-migration history. */
ALTER TABLE [school].[ATTENDANCE] ADD Section_ID int NULL,Remarks varchar(200) NULL;
GO
ALTER TABLE [school].[ATTENDANCE] ADD CONSTRAINT FK_ATTENDANCE_SECTION FOREIGN KEY(Section_ID) REFERENCES [school].[SECTION](Section_ID);
CREATE UNIQUE INDEX UX_ATTENDANCE_Student_Date ON [school].[ATTENDANCE](Student_ID,Attendance_Date);
ALTER TABLE [school].[ATTENDANCE] ADD CONSTRAINT CK_ATTENDANCE_Status CHECK(Attendance_Status IN ('Present','Absent','Late','Leave'));
ALTER TABLE [school].[CLASS_SUBJECT] ADD Section_ID int NULL;
GO
ALTER TABLE [school].[CLASS_SUBJECT] ADD CONSTRAINT FK_CLASS_SUBJECT_SECTION FOREIGN KEY(Section_ID) REFERENCES [school].[SECTION](Section_ID);

/* Examination types/terms/subjects and maximum marks are school-configurable. */
CREATE TABLE [school].[EXAMINATION_LEGACY_ARCHIVE](Exam_ID int NOT NULL PRIMARY KEY,
 Original_Exam_Name varchar(100) NOT NULL,Original_Exam_Type varchar(30) NOT NULL,
 Archived_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
INSERT [school].[EXAMINATION_LEGACY_ARCHIVE](Exam_ID,Original_Exam_Name,Original_Exam_Type)
SELECT Exam_ID,Exam_Name,Exam_Type FROM [school].[EXAMINATION] WHERE Exam_Type='Semester' OR Exam_Name LIKE '%Semester%';
UPDATE [school].[EXAMINATION] SET Exam_Name=CONCAT('Archived Examination ',Exam_ID),Exam_Type='Assessment'
WHERE Exam_Type='Semester' OR Exam_Name LIKE '%Semester%';
ALTER TABLE [school].[EXAMINATION] ADD Term_ID int NULL,Is_Archived bit NOT NULL CONSTRAINT DF_EXAMINATION_Archived DEFAULT(0);
GO
UPDATE [school].[EXAMINATION] SET Is_Archived=1 WHERE Exam_ID IN (SELECT Exam_ID FROM [school].[EXAMINATION_LEGACY_ARCHIVE]);
ALTER TABLE [school].[EXAMINATION] ADD CONSTRAINT FK_EXAMINATION_TERM FOREIGN KEY(Term_ID) REFERENCES [school].[TERM](Term_ID);
CREATE TABLE [school].[EXAMINATION_SUBJECT](Exam_Subject_ID int NOT NULL PRIMARY KEY,Exam_ID int NOT NULL,
 Subject_ID int NOT NULL,Class_ID int NOT NULL,Max_Marks decimal(6,2) NOT NULL,
 CONSTRAINT FK_EXAM_SUBJECT_EXAM FOREIGN KEY(Exam_ID) REFERENCES [school].[EXAMINATION](Exam_ID),
 CONSTRAINT FK_EXAM_SUBJECT_SUBJECT FOREIGN KEY(Subject_ID) REFERENCES [school].[SUBJECTS](Subject_ID),
 CONSTRAINT FK_EXAM_SUBJECT_CLASS FOREIGN KEY(Class_ID) REFERENCES [school].[CLASS](Class_ID),
 CONSTRAINT UQ_EXAM_SUBJECT UNIQUE(Exam_ID,Subject_ID,Class_ID),
 CONSTRAINT CK_EXAM_SUBJECT_Max CHECK(Max_Marks>0));
INSERT [school].[EXAMINATION_SUBJECT](Exam_Subject_ID,Exam_ID,Subject_ID,Class_ID,Max_Marks)
SELECT Class_Subject_ID,3,Subject_ID,Class_ID,100 FROM [school].[CLASS_SUBJECT];
ALTER TABLE [school].[RESULT] ADD Exam_Subject_ID int NULL;
GO
UPDATE r SET Exam_Subject_ID=es.Exam_Subject_ID FROM [school].[RESULT] r
JOIN [school].[ENROLLMENT] e ON e.Student_ID=r.Student_ID
JOIN [school].[SECTION] sec ON sec.Section_ID=e.Section_ID
JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_ID=r.Exam_ID AND es.Subject_ID=r.Subject_ID AND es.Class_ID=sec.Class_ID;
ALTER TABLE [school].[RESULT] ADD CONSTRAINT FK_RESULT_EXAM_SUBJECT FOREIGN KEY(Exam_Subject_ID) REFERENCES [school].[EXAMINATION_SUBJECT](Exam_Subject_ID);
CREATE TABLE [school].[GRADE_SCALE](Grade_ID int NOT NULL PRIMARY KEY,Grade_Name varchar(5) NOT NULL UNIQUE,
 Minimum_Percentage decimal(5,2) NOT NULL,Maximum_Percentage decimal(5,2) NOT NULL,
 CONSTRAINT CK_GRADE_SCALE_Range CHECK(Minimum_Percentage>=0 AND Maximum_Percentage<=100 AND Minimum_Percentage<=Maximum_Percentage));
INSERT [school].[GRADE_SCALE] VALUES(1,'A+',90,100),(2,'A',80,89.99),(3,'B+',70,79.99),(4,'B',60,69.99),(5,'C',50,59.99),(6,'F',0,49.99);

/* Existing fees/payments support partial payments; add categories, concessions and receipts. */
CREATE TABLE [school].[FEE_CATEGORY](Fee_Category_ID int NOT NULL PRIMARY KEY,Category_Name varchar(50) NOT NULL UNIQUE,Is_Active bit NOT NULL DEFAULT(1));
INSERT [school].[FEE_CATEGORY] VALUES(1,'Admission Fee',1),(2,'Monthly Tuition Fee',1),(3,'Annual Charges',1),(4,'Examination Fee',1),(5,'Transport Fee',1),(6,'Other Charges',1);
ALTER TABLE [school].[FEE] ADD Fee_Category_ID int NULL,Discount_Amount decimal(10,2) NOT NULL CONSTRAINT DF_FEE_Discount DEFAULT(0),Voucher_Number varchar(30) NULL;
GO
ALTER TABLE [school].[FEE] ADD CONSTRAINT FK_FEE_CATEGORY FOREIGN KEY(Fee_Category_ID) REFERENCES [school].[FEE_CATEGORY](Fee_Category_ID);
UPDATE [school].[FEE] SET Fee_Category_ID=2 WHERE Fee_Type='Tuition Fee';
CREATE UNIQUE INDEX UX_FEE_Voucher ON [school].[FEE](Voucher_Number) WHERE Voucher_Number IS NOT NULL;
ALTER TABLE [school].[FEE] ADD CONSTRAINT CK_FEE_Discount CHECK(Discount_Amount>=0 AND Discount_Amount<=Amount);
ALTER TABLE [school].[PAYMENT] ADD Receipt_Number varchar(30) NULL;
GO
CREATE UNIQUE INDEX UX_PAYMENT_Receipt ON [school].[PAYMENT](Receipt_Number) WHERE Receipt_Number IS NOT NULL;

/* Staff management and useful school operations. */
CREATE TABLE [school].[STAFF](Staff_ID int NOT NULL PRIMARY KEY,Department_ID int NULL,First_Name varchar(50) NOT NULL,
 Last_Name varchar(50) NOT NULL,Job_Title varchar(80) NOT NULL,Phone varchar(20) NULL,Email varchar(100) NULL,
 Hire_Date date NULL,Employment_Status varchar(20) NOT NULL DEFAULT('Active'),
 CONSTRAINT FK_STAFF_DEPARTMENT FOREIGN KEY(Department_ID) REFERENCES [school].[DEPARTMENT](Department_ID));
CREATE TABLE [school].[TEACHER_ATTENDANCE](Teacher_Attendance_ID int NOT NULL PRIMARY KEY,Teacher_ID int NOT NULL,
 Attendance_Date date NOT NULL,Attendance_Status varchar(20) NOT NULL,Remarks varchar(200) NULL,
 CONSTRAINT FK_TEACHER_ATTENDANCE_TEACHER FOREIGN KEY(Teacher_ID) REFERENCES [school].[TEACHER](Teacher_ID),
 CONSTRAINT UQ_TEACHER_ATTENDANCE UNIQUE(Teacher_ID,Attendance_Date),
 CONSTRAINT CK_TEACHER_ATTENDANCE_Status CHECK(Attendance_Status IN ('Present','Absent','Late','Leave')));
CREATE TABLE [school].[STAFF_ATTENDANCE](Staff_Attendance_ID int NOT NULL PRIMARY KEY,Staff_ID int NOT NULL,
 Attendance_Date date NOT NULL,Attendance_Status varchar(20) NOT NULL,Remarks varchar(200) NULL,
 CONSTRAINT FK_STAFF_ATTENDANCE_STAFF FOREIGN KEY(Staff_ID) REFERENCES [school].[STAFF](Staff_ID),
 CONSTRAINT UQ_STAFF_ATTENDANCE UNIQUE(Staff_ID,Attendance_Date),
 CONSTRAINT CK_STAFF_ATTENDANCE_Status CHECK(Attendance_Status IN ('Present','Absent','Late','Leave')));
CREATE TABLE [school].[TIMETABLE_SLOT](Timetable_Slot_ID int NOT NULL PRIMARY KEY,Section_ID int NOT NULL,Class_Subject_ID int NOT NULL,
 Weekday_Name varchar(10) NOT NULL,Period_Number tinyint NOT NULL,Start_Time time NOT NULL,End_Time time NOT NULL,
 CONSTRAINT FK_TIMETABLE_SECTION FOREIGN KEY(Section_ID) REFERENCES [school].[SECTION](Section_ID),
 CONSTRAINT FK_TIMETABLE_CLASS_SUBJECT FOREIGN KEY(Class_Subject_ID) REFERENCES [school].[CLASS_SUBJECT](Class_Subject_ID),
 CONSTRAINT UQ_TIMETABLE_SECTION_PERIOD UNIQUE(Section_ID,Weekday_Name,Period_Number),
 CONSTRAINT CK_TIMETABLE_Time CHECK(End_Time>Start_Time));
CREATE TABLE [school].[SCHOOL_NOTICE](Notice_ID int NOT NULL PRIMARY KEY,Title varchar(120) NOT NULL,Body varchar(1000) NOT NULL,
 Published_At datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),Expires_At datetime2 NULL,Is_Active bit NOT NULL DEFAULT(1));
CREATE TABLE [school].[SCHOOL_CALENDAR](Calendar_Event_ID int NOT NULL PRIMARY KEY,Event_Name varchar(120) NOT NULL,
 Start_Date date NOT NULL,End_Date date NOT NULL,Event_Type varchar(30) NOT NULL,Remarks varchar(200) NULL,
 CONSTRAINT CK_CALENDAR_Dates CHECK(End_Date>=Start_Date));

/* Remove university-only credit values from both the active and inherited legacy course tables. */
IF COL_LENGTH('school.SUBJECTS','Credit_Hours') IS NOT NULL ALTER TABLE [school].[SUBJECTS] DROP COLUMN Credit_Hours;
IF COL_LENGTH('dbo.course','cr_hours') IS NOT NULL ALTER TABLE [dbo].[course] DROP COLUMN cr_hours;

INSERT [school].[APS_MIGRATION_LOG](Migration_Name) VALUES('APS_20261124_v1');
COMMIT TRANSACTION;
PRINT 'APS_20261124_v1 applied.';
