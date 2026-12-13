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
GO
CREATE OR ALTER VIEW [school].[VW_STUDENT_RESULT_REPORT]
AS
SELECT r.Result_ID,r.Student_ID,CONCAT(st.First_Name,' ',st.Last_Name) Student_Name,
       ay.Year_Name Academic_Session,term.Term_Name,cl.Grade_Level Class_Name,
       sec.Section_Name,ex.Exam_Name,ex.Exam_Type,su.Subject_Name,
       r.Marks_Obtained,es.Max_Marks,
       CAST(ROUND(100.0*r.Marks_Obtained/NULLIF(es.Max_Marks,0),2) AS decimal(5,2)) Percentage,
       gs.Grade_Name Calculated_Grade,r.Remarks
FROM [school].[RESULT] r
JOIN [school].[STUDENT] st ON st.Student_ID=r.Student_ID
JOIN [school].[EXAMINATION] ex ON ex.Exam_ID=r.Exam_ID
JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=ex.Academic_Year_ID
JOIN [school].[SUBJECTS] su ON su.Subject_ID=r.Subject_ID
LEFT JOIN [school].[TERM] term ON term.Term_ID=ex.Term_ID
LEFT JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_Subject_ID=r.Exam_Subject_ID
LEFT JOIN [school].[GRADE_SCALE] gs ON CAST(ROUND(100.0*r.Marks_Obtained/NULLIF(es.Max_Marks,0),2) AS decimal(5,2)) BETWEEN gs.Minimum_Percentage AND gs.Maximum_Percentage
OUTER APPLY(SELECT TOP(1) e.Section_ID FROM [school].[ENROLLMENT] e WHERE e.Student_ID=r.Student_ID AND e.Academic_Year_ID=ex.Academic_Year_ID ORDER BY e.Enrollment_Date DESC) enrollment
LEFT JOIN [school].[SECTION] sec ON sec.Section_ID=enrollment.Section_ID
LEFT JOIN [school].[CLASS] cl ON cl.Class_ID=sec.Class_ID;
GO
CREATE OR ALTER TRIGGER [school].[TR_RESULT_CalculateGrade]
ON [school].[RESULT]
AFTER INSERT,UPDATE
AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(
   SELECT 1 FROM inserted i JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_Subject_ID=i.Exam_Subject_ID
   WHERE i.Exam_ID<>es.Exam_ID OR i.Subject_ID<>es.Subject_ID OR i.Marks_Obtained>es.Max_Marks OR i.Marks_Obtained<0)
   THROW 50002,'Result examination/subject does not match, or marks are outside the maximum.',1;

 UPDATE r SET Grade=COALESCE(gs.Grade_Name,'F')
 FROM [school].[RESULT] r JOIN inserted i ON i.Result_ID=r.Result_ID
 LEFT JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_Subject_ID=i.Exam_Subject_ID
 OUTER APPLY(SELECT TOP(1) g.Grade_Name FROM [school].[GRADE_SCALE] g
   WHERE CAST(ROUND(100.0*i.Marks_Obtained/NULLIF(es.Max_Marks,0),2) AS decimal(5,2)) BETWEEN g.Minimum_Percentage AND g.Maximum_Percentage
   ORDER BY g.Minimum_Percentage DESC) gs
 WHERE i.Exam_Subject_ID IS NOT NULL;
END;
GO
SELECT TOP (10) * FROM [school].[VW_STUDENT_RESULT_REPORT] ORDER BY Result_ID;
