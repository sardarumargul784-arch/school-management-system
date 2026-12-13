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

IF OBJECT_ID(N'[school].[APS_MIGRATION_LOG]',N'U') IS NULL THROW 50000,'Run APS_Transformation_20261124.sql first.',1;
IF EXISTS(SELECT 1 FROM [school].[APS_MIGRATION_LOG] WHERE Migration_Name='APS_Integrity_20261124_v1')
BEGIN PRINT 'APS_Integrity_20261124_v1 already applied.'; RETURN; END;
BEGIN TRANSACTION;

ALTER TABLE [school].[CLASS] ADD CONSTRAINT CK_CLASS_APS_Name_Order CHECK(
 Is_Active=0 OR
 (Class_Order=1 AND Grade_Level='Playgroup' AND Short_Name='PG') OR
 (Class_Order=2 AND Grade_Level='Nursery' AND Short_Name='Nursery') OR
 (Class_Order=3 AND Grade_Level='Prep' AND Short_Name='Prep') OR
 (Class_Order=4 AND Grade_Level='Class 1' AND Short_Name='1') OR
 (Class_Order=5 AND Grade_Level='Class 2' AND Short_Name='2') OR
 (Class_Order=6 AND Grade_Level='Class 3' AND Short_Name='3') OR
 (Class_Order=7 AND Grade_Level='Class 4' AND Short_Name='4') OR
 (Class_Order=8 AND Grade_Level='Class 5' AND Short_Name='5') OR
 (Class_Order=9 AND Grade_Level='Class 6' AND Short_Name='6') OR
 (Class_Order=10 AND Grade_Level='Class 7' AND Short_Name='7') OR
 (Class_Order=11 AND Grade_Level='Class 8' AND Short_Name='8') OR
 (Class_Order=12 AND Grade_Level='Class 9' AND Short_Name='9') OR
 (Class_Order=13 AND Grade_Level='Class 10' AND Short_Name='10'));
ALTER TABLE [school].[SECTION] ADD CONSTRAINT CK_SECTION_Capacity CHECK(Capacity>0);
ALTER TABLE [school].[ENROLLMENT] ADD CONSTRAINT CK_ENROLLMENT_Status CHECK(Status IN ('Active','Completed','Transferred','Withdrawn'));
CREATE UNIQUE INDEX UX_ENROLLMENT_Student_Session ON [school].[ENROLLMENT](Student_ID,Academic_Year_ID);
CREATE UNIQUE INDEX UX_SUBJECTS_Code ON [school].[SUBJECTS](Subject_Code);
CREATE UNIQUE INDEX UX_DEPARTMENT_Name ON [school].[DEPARTMENT](Department_Name);
CREATE UNIQUE INDEX UX_CLASS_SUBJECT_Assignment ON [school].[CLASS_SUBJECT](Class_ID,Subject_ID,Teacher_ID);
CREATE UNIQUE INDEX UX_RESULT_Student_Exam_Subject ON [school].[RESULT](Student_ID,Exam_ID,Subject_ID);
CREATE UNIQUE INDEX UX_STUDENT_Email ON [school].[STUDENT](Email) WHERE Email IS NOT NULL;
CREATE UNIQUE INDEX UX_TEACHER_Email ON [school].[TEACHER](Email) WHERE Email IS NOT NULL;
CREATE UNIQUE INDEX UX_GUARDIAN_Email ON [school].[GUARDIAN](Email) WHERE Email IS NOT NULL;
ALTER TABLE [school].[FEE] ADD CONSTRAINT CK_FEE_Amount_Positive CHECK(Amount>0);
ALTER TABLE [school].[PAYMENT] ADD CONSTRAINT CK_PAYMENT_Amount_Positive CHECK(Amount_Paid>0);
ALTER TABLE [school].[PAYMENT] ADD CONSTRAINT CK_PAYMENT_Status CHECK(Payment_Status IN ('Paid','Partial'));
ALTER TABLE [school].[STUDENT] ADD CONSTRAINT CK_STUDENT_Date_Order CHECK(Date_of_Birth IS NULL OR Admission_Date IS NULL OR Date_of_Birth<Admission_Date);

CREATE INDEX IX_ENROLLMENT_Session_Section ON [school].[ENROLLMENT](Academic_Year_ID,Section_ID);
CREATE INDEX IX_ATTENDANCE_Date_Status ON [school].[ATTENDANCE](Attendance_Date,Attendance_Status);
CREATE INDEX IX_FEE_Student_Year ON [school].[FEE](Student_ID,Academic_Year_ID);
CREATE INDEX IX_PAYMENT_Fee_Date ON [school].[PAYMENT](Fee_ID,Payment_Date);
CREATE INDEX IX_RESULT_Exam_Subject ON [school].[RESULT](Exam_ID,Subject_ID);
CREATE INDEX IX_CLASS_SUBJECT_Subject_Teacher ON [school].[CLASS_SUBJECT](Subject_ID,Teacher_ID);

/* Block overpayments even when two payment requests arrive concurrently. */
EXEC(N'CREATE OR ALTER TRIGGER [school].[TR_PAYMENT_AmountWithinFee] ON [school].[PAYMENT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(
   SELECT 1 FROM [school].[FEE] f
   CROSS APPLY(SELECT SUM(p.Amount_Paid) Paid FROM [school].[PAYMENT] p WITH (UPDLOCK,HOLDLOCK) WHERE p.Fee_ID=f.Fee_ID) x
   WHERE f.Fee_ID IN (SELECT Fee_ID FROM inserted UNION SELECT Fee_ID FROM deleted)
     AND COALESCE(x.Paid,0)>f.Amount-f.Discount_Amount)
 BEGIN
   THROW 50001,''Payments exceed the fee balance after discount.'',1;
 END
END');

INSERT [school].[APS_MIGRATION_LOG](Migration_Name) VALUES('APS_Integrity_20261124_v1');
COMMIT TRANSACTION;
PRINT 'APS_Integrity_20261124_v1 applied.';
