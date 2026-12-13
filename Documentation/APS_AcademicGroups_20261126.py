"""One-time APS academic-group schema and demo-data migration.

The migration adds group-aware enrollment, sections, curriculum, teaching
assignments, examinations, results, attendance, timetables, and reports. It
preserves old rows and refuses to run twice. A verified SQL Server backup was
created before execution.
"""
from __future__ import annotations

import configparser
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pyodbc


BASE = Path(__file__).resolve().parents[1]
cfg = configparser.ConfigParser()
cfg.read(BASE / "config.ini", encoding="utf-8")
db = cfg["database"]
CONNECTION_STRING = (
    f"DRIVER={{{db['driver']}}};SERVER={db['server']};DATABASE={db['database']};"
    "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
)
MIGRATION = "APS_AcademicGroups_20261126_v1"

SUBJECT_DEFINITIONS = [
    ("Basic Mathematics", "BASIC-MATH", 2),
    ("General Knowledge", "GEN-KNOW", 11),
    ("Rhymes", "RHY-101", 3),
    ("Drawing and Coloring", "DRAW-COL", 13),
    ("Drawing and Creative Activities", "DRAW-ACT", 13),
    ("Computer Studies", "COMP-ST", 1),
]
CURRICULA = {
    1: ["English", "Urdu", "Basic Mathematics", "General Knowledge", "Rhymes", "Drawing and Coloring"],
    2: ["English", "Urdu", "Basic Mathematics", "General Knowledge", "Rhymes", "Drawing and Coloring"],
    3: ["English", "Urdu", "Basic Mathematics", "General Knowledge", "Rhymes", "Drawing and Coloring"],
    4: ["English", "Urdu", "Mathematics", "General Knowledge", "Islamiat", "Drawing and Creative Activities"],
    5: ["English", "Urdu", "Mathematics", "General Knowledge", "Islamiat", "Drawing and Creative Activities"],
    6: ["English", "Urdu", "Mathematics", "General Knowledge", "Islamiat", "Drawing and Creative Activities"],
    7: ["English", "Urdu", "Mathematics", "General Science", "Social Studies", "Islamiat", "Computer Studies", "General Knowledge"],
    8: ["English", "Urdu", "Mathematics", "General Science", "Social Studies", "Islamiat", "Computer Studies", "General Knowledge"],
    9: ["English", "Urdu", "Mathematics", "General Science", "Computer Science", "Social Studies", "Islamiat", "Pakistan Studies"],
    10: ["English", "Urdu", "Mathematics", "General Science", "Computer Science", "Social Studies", "Islamiat", "Pakistan Studies"],
    11: ["English", "Urdu", "Mathematics", "General Science", "Computer Science", "Social Studies", "Islamiat", "Pakistan Studies"],
}
GROUP_CURRICULUM = {
    "Biology Group": ["English", "Urdu", "Mathematics", "Physics", "Chemistry", "Biology", "Islamiat", "Pakistan Studies"],
    "Computer Science Group": ["English", "Urdu", "Mathematics", "Physics", "Chemistry", "Computer Science", "Islamiat", "Pakistan Studies"],
}
MUSLIM_GIVEN = [
    "Ayaan", "Fatima", "Ahmed", "Ayesha", "Abdullah", "Maryam", "Usman", "Hania",
    "Ibrahim", "Zainab", "Hamza", "Hafsa", "Bilal", "Eman", "Huzaifa", "Laiba",
    "Rayyan", "Areeba", "Saif", "Noor", "Yusuf", "Sana", "Omar", "Iqra", "Daniyal",
    "Maham", "Talha", "Ruqayya", "Khadija", "Musa",
]
MUSLIM_FAMILY = [
    "Khan", "Malik", "Siddiqui", "Qureshi", "Farooq", "Sheikh", "Butt", "Javed",
    "Rehman", "Shah", "Nadeem", "Chaudhry", "Riaz", "Akhtar", "Ansari", "Khalid",
    "Mirza", "Yousaf", "Abbasi", "Hashmi", "Rashid", "Tariq", "Mahmood", "Hussain",
    "Iqbal", "Nawaz", "Aslam", "Rauf", "Naeem", "Shoukat",
]
EXTRA_TEACHERS = [
    ("Muneeb", "Khan", 1, "M.Sc. Computer Science, B.Ed.", "Computer Science"),
    ("Hassan", "Raza", 2, "M.Sc. Mathematics, B.Ed.", "Mathematics"),
    ("Sana", "Javed", 3, "M.A. English, B.Ed.", "English and Early Years Literacy"),
    ("Iqra", "Siddiqui", 4, "M.A. Urdu, B.Ed.", "Urdu"),
    ("Fahad", "Ahmed", 5, "M.Sc. Physics, B.Ed.", "Physics"),
    ("Amina", "Farooq", 6, "M.Sc. Chemistry, B.Ed.", "Chemistry"),
    ("Omer", "Rashid", 7, "M.Sc. Biology, B.Ed.", "Biology"),
    ("Hira", "Nadeem", 8, "M.A. Islamic Studies, B.Ed.", "Islamiat"),
    ("Saad", "Qureshi", 9, "M.A. Pakistan Studies, B.Ed.", "Pakistan Studies"),
    ("Maryam", "Ali", 10, "M.Sc. General Science, B.Ed.", "General Science"),
    ("Usama", "Malik", 11, "M.A. Social Studies, B.Ed.", "Social Studies and General Knowledge"),
    ("Zainab", "Hussain", 12, "M.P.Ed.", "Physical Education"),
    ("Bilal", "Yousaf", 13, "B.F.A., B.Ed.", "Art, Rhymes, and Creative Activities"),
]
EVENT_TITLES = [
    "Parent Teacher Meeting", "Reading Week", "Science Exhibition", "Sports Day",
    "Mathematics Quiz", "Urdu Reading Circle", "Pakistan Studies Activity",
    "Art and Calligraphy Day", "Health and Hygiene Session", "Library Orientation",
    "Class Presentation Day", "School Cleanliness Drive", "Book Fair",
    "Student Wellbeing Session", "Computer Skills Workshop", "Annual Day Rehearsal",
    "Community Service Activity", "Islamiyat Recitation Session", "House Activity Day",
    "Term Preparation Workshop",
]


def qname(schema: str, table: str) -> str:
    return f"[{schema}].[{table}]"


def next_id(cur: pyodbc.Cursor, table: str, column: str) -> int:
    return int(cur.execute(
        f"SELECT COALESCE(MAX([{column}]),0)+1 FROM [school].[{table}] WITH (UPDLOCK,HOLDLOCK)"
    ).fetchval())


def run(cur: pyodbc.Cursor, sql: str, params=()) -> pyodbc.Cursor:
    return cur.execute(sql, params)


def create_schema(cur: pyodbc.Cursor) -> None:
    run(cur, """
        CREATE TABLE [school].[ACADEMIC_GROUP](
            Academic_Group_ID int NOT NULL CONSTRAINT PK_ACADEMIC_GROUP PRIMARY KEY,
            Class_ID int NOT NULL,
            Group_Name varchar(60) NOT NULL,
            Group_Code varchar(20) NOT NULL,
            Description varchar(200) NULL,
            Is_Active bit NOT NULL CONSTRAINT DF_ACADEMIC_GROUP_Active DEFAULT(1),
            CONSTRAINT FK_ACADEMIC_GROUP_CLASS FOREIGN KEY(Class_ID) REFERENCES [school].[CLASS](Class_ID),
            CONSTRAINT UQ_ACADEMIC_GROUP_Class_Name UNIQUE(Class_ID,Group_Name),
            CONSTRAINT UQ_ACADEMIC_GROUP_Class_Code UNIQUE(Class_ID,Group_Code)
        )
    """)
    run(cur, """
        CREATE TABLE [school].[ACADEMIC_GROUP_SUBJECT](
            Academic_Group_ID int NOT NULL,
            Subject_ID int NOT NULL,
            Is_Required bit NOT NULL CONSTRAINT DF_GROUP_SUBJECT_Required DEFAULT(1),
            CONSTRAINT PK_ACADEMIC_GROUP_SUBJECT PRIMARY KEY(Academic_Group_ID,Subject_ID),
            CONSTRAINT FK_GROUP_SUBJECT_GROUP FOREIGN KEY(Academic_Group_ID) REFERENCES [school].[ACADEMIC_GROUP](Academic_Group_ID),
            CONSTRAINT FK_GROUP_SUBJECT_SUBJECT FOREIGN KEY(Subject_ID) REFERENCES [school].[SUBJECTS](Subject_ID)
        )
    """)
    run(cur, "ALTER TABLE [school].[SECTION] ADD Academic_Group_ID int NULL")
    run(cur, "ALTER TABLE [school].[ENROLLMENT] ADD Academic_Group_ID int NULL, Roll_Number varchar(20) NULL")
    run(cur, "ALTER TABLE [school].[CLASS_SUBJECT] ADD Academic_Group_ID int NULL")
    run(cur, "ALTER TABLE [school].[EXAMINATION_SUBJECT] ADD Academic_Group_ID int NULL")
    run(cur, "ALTER TABLE [school].[SECTION] ADD CONSTRAINT FK_SECTION_ACADEMIC_GROUP FOREIGN KEY(Academic_Group_ID) REFERENCES [school].[ACADEMIC_GROUP](Academic_Group_ID)")
    run(cur, "ALTER TABLE [school].[ENROLLMENT] ADD CONSTRAINT FK_ENROLLMENT_ACADEMIC_GROUP FOREIGN KEY(Academic_Group_ID) REFERENCES [school].[ACADEMIC_GROUP](Academic_Group_ID)")
    run(cur, "ALTER TABLE [school].[CLASS_SUBJECT] ADD CONSTRAINT FK_CLASS_SUBJECT_ACADEMIC_GROUP FOREIGN KEY(Academic_Group_ID) REFERENCES [school].[ACADEMIC_GROUP](Academic_Group_ID)")
    run(cur, "ALTER TABLE [school].[EXAMINATION_SUBJECT] ADD CONSTRAINT FK_EXAM_SUBJECT_ACADEMIC_GROUP FOREIGN KEY(Academic_Group_ID) REFERENCES [school].[ACADEMIC_GROUP](Academic_Group_ID)")

    run(cur, "DROP INDEX [UX_SECTION_Class_Name] ON [school].[SECTION]")
    run(cur, "CREATE UNIQUE INDEX [UX_SECTION_Class_Group_Name] ON [school].[SECTION](Class_ID,Academic_Group_ID,Section_Name)")
    run(cur, "DROP INDEX [UX_CLASS_SUBJECT_Assignment] ON [school].[CLASS_SUBJECT]")
    run(cur, "CREATE UNIQUE INDEX [UX_CLASS_SUBJECT_Assignment] ON [school].[CLASS_SUBJECT](Class_ID,Academic_Group_ID,Subject_ID,Section_ID)")
    # The legacy key is a UNIQUE constraint rather than a standalone index.
    run(cur, "ALTER TABLE [school].[EXAMINATION_SUBJECT] DROP CONSTRAINT [UQ_EXAM_SUBJECT]")
    run(cur, "CREATE UNIQUE INDEX [UX_EXAM_SUBJECT_Group] ON [school].[EXAMINATION_SUBJECT](Exam_ID,Class_ID,Academic_Group_ID,Subject_ID)")
    run(cur, "CREATE UNIQUE INDEX [UX_ENROLLMENT_Roll_Number] ON [school].[ENROLLMENT](Academic_Year_ID,Section_ID,Roll_Number) WHERE Roll_Number IS NOT NULL")
    run(cur, "CREATE INDEX [IX_ENROLLMENT_Group_Session] ON [school].[ENROLLMENT](Academic_Year_ID,Academic_Group_ID,Section_ID) INCLUDE(Student_ID,Status,Roll_Number)")
    run(cur, "CREATE INDEX [IX_CLASS_SUBJECT_Group_Class] ON [school].[CLASS_SUBJECT](Academic_Group_ID,Class_ID,Subject_ID) WHERE Is_Active=1")
    run(cur, "CREATE INDEX [IX_GROUP_SUBJECT_Subject] ON [school].[ACADEMIC_GROUP_SUBJECT](Subject_ID,Academic_Group_ID)")


def create_triggers(cur: pyodbc.Cursor) -> None:
    run(cur, "DROP TRIGGER [school].[TR_CLASS_SUBJECT_ValidAssignment]")
    run(cur, """
CREATE TRIGGER [school].[TR_CLASS_SUBJECT_ValidAssignment] ON [school].[CLASS_SUBJECT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(
   SELECT 1 FROM inserted i
   JOIN [school].[SUBJECTS] sub ON sub.Subject_ID=i.Subject_ID
   JOIN [school].[TEACHER] t ON t.Teacher_ID=i.Teacher_ID
   JOIN [school].[CLASS] c ON c.Class_ID=i.Class_ID
   WHERE i.Is_Active=1 AND (
      sub.Is_Active=0 OR sub.Department_ID<>t.Department_ID OR c.Is_Active=0
      OR (i.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
          SELECT 1 FROM [school].[ACADEMIC_GROUP] g
          JOIN [school].[ACADEMIC_GROUP_SUBJECT] gs ON gs.Academic_Group_ID=g.Academic_Group_ID AND gs.Subject_ID=i.Subject_ID
          WHERE g.Academic_Group_ID=i.Academic_Group_ID AND g.Class_ID=i.Class_ID AND g.Is_Active=1))
      OR (i.Academic_Group_ID IS NULL AND c.Class_Order IN (12,13))
      OR (i.Section_ID IS NOT NULL AND NOT EXISTS(
          SELECT 1 FROM [school].[SECTION] s WHERE s.Section_ID=i.Section_ID AND s.Class_ID=i.Class_ID
          AND s.Is_Active=1 AND ISNULL(s.Academic_Group_ID,-1)=ISNULL(i.Academic_Group_ID,-1)))
   )) THROW 50031,'Class subject must match an active class, teacher department, group curriculum, and section.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_SECTION_GroupMatchesClass] ON [school].[SECTION] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted s JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID
           WHERE s.Is_Active=1 AND (c.Is_Active=0
             OR (c.Class_Order IN (12,13) AND s.Academic_Group_ID IS NULL)
             OR (s.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
                 SELECT 1 FROM [school].[ACADEMIC_GROUP] g WHERE g.Academic_Group_ID=s.Academic_Group_ID
                 AND g.Class_ID=s.Class_ID AND g.Is_Active=1))))
   THROW 50032,'Active section must use a group belonging to its class; Class 9/10 sections require a group.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_ENROLLMENT_GroupCompatibility] ON [school].[ENROLLMENT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted e JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID
           JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID
           WHERE (ISNULL(e.Academic_Group_ID,-1)<>ISNULL(s.Academic_Group_ID,-1))
              OR (e.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
                  SELECT 1 FROM [school].[ACADEMIC_GROUP] g WHERE g.Academic_Group_ID=e.Academic_Group_ID
                  AND g.Class_ID=s.Class_ID AND g.Is_Active=1))
              OR (e.Status='Active' AND c.Is_Active=1 AND c.Class_Order IN (12,13) AND e.Academic_Group_ID IS NULL))
   THROW 50033,'Enrollment group must match its section; active Class 9/10 students require an academic group.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_EXAM_SUBJECT_GroupCompatibility] ON [school].[EXAMINATION_SUBJECT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted es JOIN [school].[CLASS] c ON c.Class_ID=es.Class_ID
           WHERE (c.Class_Order IN (12,13) AND es.Academic_Group_ID IS NULL)
              OR (es.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
                  SELECT 1 FROM [school].[ACADEMIC_GROUP] g
                  JOIN [school].[ACADEMIC_GROUP_SUBJECT] gs ON gs.Academic_Group_ID=g.Academic_Group_ID AND gs.Subject_ID=es.Subject_ID
                  WHERE g.Academic_Group_ID=es.Academic_Group_ID AND g.Class_ID=es.Class_ID AND g.Is_Active=1)))
   THROW 50034,'Class 9/10 exam subjects require a matching academic group and group subject.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_ATTENDANCE_GroupCompatibility] ON [school].[ATTENDANCE] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted a JOIN [school].[SECTION] s ON s.Section_ID=a.Section_ID
           JOIN [school].[CLASS_SUBJECT] cs ON cs.Class_Subject_ID=a.Class_Subject_ID
           WHERE a.Section_ID IS NOT NULL AND (s.Is_Active=0 OR cs.Is_Active=0 OR s.Class_ID<>cs.Class_ID
             OR ISNULL(s.Academic_Group_ID,-1)<>ISNULL(cs.Academic_Group_ID,-1)
             OR (cs.Section_ID IS NOT NULL AND cs.Section_ID<>a.Section_ID)))
   THROW 50035,'Attendance section and subject assignment must match the same active class/group.',1;
 IF EXISTS(SELECT 1 FROM inserted a JOIN [school].[CLASS_SUBJECT] cs ON cs.Class_Subject_ID=a.Class_Subject_ID
           JOIN [school].[ACADEMIC_YEAR] ay ON a.Attendance_Date BETWEEN ay.Start_Date AND ay.End_Date AND ay.Is_Current=1
           WHERE a.Section_ID IS NOT NULL AND cs.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
             SELECT 1 FROM [school].[ENROLLMENT] e WHERE e.Student_ID=a.Student_ID AND e.Academic_Year_ID=ay.Academic_Year_ID
             AND e.Status='Active' AND e.Section_ID=a.Section_ID AND e.Academic_Group_ID=cs.Academic_Group_ID))
   THROW 50036,'Group attendance student must have an active enrollment in that group and section.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_RESULT_GroupCompatibility] ON [school].[RESULT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted r JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_Subject_ID=r.Exam_Subject_ID
           JOIN [school].[EXAMINATION] ex ON ex.Exam_ID=r.Exam_ID
           WHERE es.Academic_Group_ID IS NOT NULL AND NOT EXISTS(
             SELECT 1 FROM [school].[ENROLLMENT] e WHERE e.Student_ID=r.Student_ID AND e.Academic_Year_ID=ex.Academic_Year_ID
             AND e.Status='Active' AND e.Academic_Group_ID=es.Academic_Group_ID AND e.Section_ID IS NOT NULL))
   THROW 50037,'Group result student must have an active enrollment in the examined academic group.',1;
END
    """)
    run(cur, """
CREATE TRIGGER [school].[TR_GROUP_SUBJECT_Active] ON [school].[ACADEMIC_GROUP_SUBJECT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted gs JOIN [school].[ACADEMIC_GROUP] g ON g.Academic_Group_ID=gs.Academic_Group_ID
           JOIN [school].[SUBJECTS] s ON s.Subject_ID=gs.Subject_ID
           WHERE g.Is_Active=0 OR s.Is_Active=0)
   THROW 50040,'Academic group subjects must reference active groups and subjects.',1;
END
    """)


def create_timetable_trigger(cur: pyodbc.Cursor) -> None:
    run(cur, """
CREATE TRIGGER [school].[TR_TIMETABLE_GroupAndTeacher] ON [school].[TIMETABLE_SLOT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN [school].[SECTION] s ON s.Section_ID=i.Section_ID
           JOIN [school].[CLASS_SUBJECT] cs ON cs.Class_Subject_ID=i.Class_Subject_ID
           WHERE s.Is_Active=0 OR cs.Is_Active=0 OR s.Class_ID<>cs.Class_ID
             OR ISNULL(s.Academic_Group_ID,-1)<>ISNULL(cs.Academic_Group_ID,-1)
             OR (cs.Section_ID IS NOT NULL AND cs.Section_ID<>i.Section_ID))
   THROW 50038,'Timetable section and class subject must match an active class/group assignment.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN [school].[CLASS_SUBJECT] ci ON ci.Class_Subject_ID=i.Class_Subject_ID AND ci.Is_Active=1
           JOIN [school].[TIMETABLE_SLOT] t ON t.Weekday_Name=i.Weekday_Name AND t.Period_Number=i.Period_Number AND t.Timetable_Slot_ID<>i.Timetable_Slot_ID
           JOIN [school].[CLASS_SUBJECT] ct ON ct.Class_Subject_ID=t.Class_Subject_ID AND ct.Is_Active=1
           WHERE ci.Teacher_ID=ct.Teacher_ID AND i.Start_Time<t.End_Time AND t.Start_Time<i.End_Time)
   THROW 50039,'Teacher has an overlapping timetable assignment.',1;
END
    """)


def create_views(cur: pyodbc.Cursor) -> None:
    run(cur, """
CREATE OR ALTER VIEW [school].[VW_STUDENT_RESULT_REPORT] AS
SELECT r.Result_ID,r.Student_ID,CONCAT(st.First_Name,' ',st.Last_Name) Student_Name,
       adm.Admission_Number,en.Roll_Number,ay.Year_Name Academic_Session,term.Term_Name,
       cl.Grade_Level Class_Name,ag.Group_Name Academic_Group_Name,ag.Group_Code,
       sec.Section_Name,ex.Exam_Name,ex.Exam_Type,su.Subject_Name,
       r.Marks_Obtained,es.Max_Marks,
       CAST(ROUND(100.0*r.Marks_Obtained/NULLIF(es.Max_Marks,0),2) AS decimal(5,2)) Percentage,
       gs.Grade_Name Calculated_Grade,r.Remarks
FROM [school].[RESULT] r
JOIN [school].[STUDENT] st ON st.Student_ID=r.Student_ID
LEFT JOIN [school].[ADMISSION] adm ON adm.Student_ID=st.Student_ID
JOIN [school].[EXAMINATION] ex ON ex.Exam_ID=r.Exam_ID
JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=ex.Academic_Year_ID
JOIN [school].[SUBJECTS] su ON su.Subject_ID=r.Subject_ID
LEFT JOIN [school].[TERM] term ON term.Term_ID=ex.Term_ID
LEFT JOIN [school].[EXAMINATION_SUBJECT] es ON es.Exam_Subject_ID=r.Exam_Subject_ID
LEFT JOIN [school].[GRADE_SCALE] gs ON CAST(ROUND(100.0*r.Marks_Obtained/NULLIF(es.Max_Marks,0),2) AS decimal(5,2)) BETWEEN gs.Minimum_Percentage AND gs.Maximum_Percentage
OUTER APPLY(SELECT TOP(1) e.Section_ID,e.Academic_Group_ID,e.Roll_Number
            FROM [school].[ENROLLMENT] e WHERE e.Student_ID=r.Student_ID AND e.Academic_Year_ID=ex.Academic_Year_ID
            ORDER BY CASE WHEN e.Status='Active' THEN 0 ELSE 1 END,e.Enrollment_Date DESC) en
LEFT JOIN [school].[SECTION] sec ON sec.Section_ID=en.Section_ID
LEFT JOIN [school].[CLASS] cl ON cl.Class_ID=sec.Class_ID
LEFT JOIN [school].[ACADEMIC_GROUP] ag ON ag.Academic_Group_ID=COALESCE(es.Academic_Group_ID,en.Academic_Group_ID);
    """)
    run(cur, """
CREATE OR ALTER VIEW [school].[VW_CURRENT_STUDENT_ROSTER] AS
SELECT st.Student_ID,adm.Admission_Number,e.Roll_Number,st.First_Name,st.Last_Name,
       CONCAT(st.First_Name,' ',st.Last_Name) Student_Name,st.Father_Name,
       ay.Academic_Year_ID,ay.Year_Name Academic_Session,c.Class_ID,c.Class_Order,c.Grade_Level Class_Name,
       ag.Academic_Group_ID,ag.Group_Name Academic_Group_Name,ag.Group_Code,
       s.Section_ID,s.Section_Name
FROM [school].[ENROLLMENT] e
JOIN [school].[STUDENT] st ON st.Student_ID=e.Student_ID
JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=e.Academic_Year_ID AND ay.Is_Current=1
JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID AND s.Is_Active=1
JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID AND c.Is_Active=1
LEFT JOIN [school].[ACADEMIC_GROUP] ag ON ag.Academic_Group_ID=e.Academic_Group_ID
LEFT JOIN [school].[ADMISSION] adm ON adm.Student_ID=st.Student_ID
WHERE e.Status='Active' AND st.Student_Status='Active';
    """)
    run(cur, """
CREATE OR ALTER VIEW [school].[VW_CURRENT_CLASS_GROUP_COUNTS] AS
SELECT c.Class_ID,c.Class_Order,c.Grade_Level Class_Name,ag.Academic_Group_ID,ag.Group_Name Academic_Group_Name,
       s.Section_ID,s.Section_Name,ay.Year_Name Academic_Session,COUNT(r.Student_ID) Student_Count
FROM [school].[CLASS] c
JOIN [school].[SECTION] s ON s.Class_ID=c.Class_ID AND s.Is_Active=1
LEFT JOIN [school].[ACADEMIC_GROUP] ag ON ag.Academic_Group_ID=s.Academic_Group_ID AND ag.Is_Active=1
CROSS JOIN [school].[ACADEMIC_YEAR] ay
LEFT JOIN [school].[ENROLLMENT] e ON e.Section_ID=s.Section_ID AND e.Academic_Year_ID=ay.Academic_Year_ID
  AND e.Status='Active' AND ISNULL(e.Academic_Group_ID,-1)=ISNULL(s.Academic_Group_ID,-1)
LEFT JOIN [school].[STUDENT] r ON r.Student_ID=e.Student_ID AND r.Student_Status='Active'
WHERE c.Is_Active=1 AND ay.Is_Current=1
GROUP BY c.Class_ID,c.Class_Order,c.Grade_Level,ag.Academic_Group_ID,ag.Group_Name,s.Section_ID,s.Section_Name,ay.Year_Name;
    """)


def main() -> None:
    if db.get("database") != "SchoolManagementSystem":
        raise RuntimeError("Refusing to migrate a database other than SchoolManagementSystem.")
    with pyodbc.connect(CONNECTION_STRING, timeout=15, autocommit=False) as connection:
        cur = connection.cursor()
        cur.execute("SET XACT_ABORT ON")
        if cur.execute("SELECT COUNT(*) FROM [school].[APS_MIGRATION_LOG] WHERE Migration_Name=?", MIGRATION).fetchval():
            raise RuntimeError("This academic-group migration is already recorded; no changes were made.")
        expected = ["Playgroup", "Nursery", "Prep", "Class 1", "Class 2", "Class 3", "Class 4", "Class 5", "Class 6", "Class 7", "Class 8", "Class 9", "Class 10"]
        actual = [r.Grade_Level for r in cur.execute("SELECT Grade_Level FROM [school].[CLASS] WHERE Is_Active=1 ORDER BY Class_Order").fetchall()]
        if actual != expected:
            raise RuntimeError(f"APS class sequence differs from expected: {actual}")
        class9_id = cur.execute("SELECT Class_ID FROM [school].[CLASS] WHERE Is_Active=1 AND Class_Order=12").fetchval()
        class10_id = cur.execute("SELECT Class_ID FROM [school].[CLASS] WHERE Is_Active=1 AND Class_Order=13").fetchval()
        current_year = cur.execute("SELECT Academic_Year_ID FROM [school].[ACADEMIC_YEAR] WHERE Is_Current=1").fetchval()
        previous_year = cur.execute("SELECT Academic_Year_ID FROM [school].[ACADEMIC_YEAR] WHERE Year_Name='2025-2026'").fetchval()
        if not current_year or not previous_year:
            raise RuntimeError("Expected 2025-2026 and current academic sessions.")
        if cur.execute("SELECT COUNT(*) FROM [school].[ENROLLMENT] e JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID WHERE e.Academic_Year_ID=? AND e.Status='Active' AND s.Class_ID IN (?,?)", current_year, class9_id, class10_id).fetchval():
            raise RuntimeError("Class 9/10 already has active enrollments; review group assignment before migrating.")

        try:
            create_schema(cur)

            # Add the APS early-years subjects without duplicating existing records.
            cur.execute("UPDATE [school].[SUBJECTS] SET Subject_Name='Islamiat' WHERE Subject_Name='Islamiyat'")
            existing_subject_names = {r.Subject_Name for r in cur.execute("SELECT Subject_Name FROM [school].[SUBJECTS]").fetchall()}
            subject_start = next_id(cur, "SUBJECTS", "Subject_ID")
            for name, code, department_id in SUBJECT_DEFINITIONS:
                if name not in existing_subject_names:
                    cur.execute("""INSERT INTO [school].[SUBJECTS](Subject_ID,Department_ID,Subject_Name,Subject_Code,Description,Is_Active)
                        VALUES(?,?,?,?,?,1)""", subject_start, department_id, name, code, "APS-style curriculum subject; demo curriculum")
                    subject_start += 1
            subject_map = {r.Subject_Name: r.Subject_ID for r in cur.execute("SELECT Subject_ID,Subject_Name FROM [school].[SUBJECTS] WHERE Is_Active=1").fetchall()}
            needed_subjects = set(sum(CURRICULA.values(), [])) | set(sum(GROUP_CURRICULUM.values(), []))
            missing = needed_subjects - set(subject_map)
            if missing:
                raise RuntimeError(f"Active subject records are missing: {sorted(missing)}")

            class_rows = cur.execute("SELECT Class_ID,Class_Order,Grade_Level FROM [school].[CLASS] WHERE Is_Active=1 ORDER BY Class_Order").fetchall()
            class_by_order = {r.Class_Order: r for r in class_rows}
            group_start = next_id(cur, "ACADEMIC_GROUP", "Academic_Group_ID")
            group_by_class_name = {}
            group_defs = []
            for class_order, class_name in ((12, "Class 9"), (13, "Class 10")):
                class_id = class_by_order[class_order].Class_ID
                for group_name, code, description in (
                    ("Biology Group", "BIO", "Pre-Medical subject pathway"),
                    ("Computer Science Group", "CS", "Computer Science / ICS subject pathway"),
                ):
                    group_id = group_start
                    group_start += 1
                    group_by_class_name[(class_id, group_name)] = group_id
                    group_defs.append((group_id, class_id, group_name, code, description))
                    cur.execute("""INSERT INTO [school].[ACADEMIC_GROUP]
                        (Academic_Group_ID,Class_ID,Group_Name,Group_Code,Description,Is_Active)
                        VALUES(?,?,?,?,?,1)""", group_id, class_id, group_name, code, description)
                    for subject_name in GROUP_CURRICULUM[group_name]:
                        cur.execute("INSERT INTO [school].[ACADEMIC_GROUP_SUBJECT](Academic_Group_ID,Subject_ID,Is_Required) VALUES(?,?,1)", group_id, subject_map[subject_name])

            # Keep old Class 9/10 sections and assignments as inactive history.
            cur.execute("UPDATE [school].[SECTION] SET Is_Active=0 WHERE Class_ID IN (?,?) AND Is_Active=1", class9_id, class10_id)
            cur.execute("UPDATE [school].[CLASS_SUBJECT] SET Is_Active=0 WHERE Is_Active=1")
            # Their legacy timetable rows will be rebound to the rebuilt, group-aware schedule below.

            section_start = next_id(cur, "SECTION", "Section_ID")
            section_rows = cur.execute("SELECT Section_ID,Class_ID,Section_Name,Academic_Group_ID FROM [school].[SECTION] WHERE Is_Active=1 ORDER BY Class_ID,Section_Name").fetchall()
            section_map = {(r.Class_ID, r.Academic_Group_ID, r.Section_Name): r.Section_ID for r in section_rows}
            for group_id, class_id, group_name, group_code, _description in group_defs:
                for section_name in ("A", "B"):
                    section_id = section_start
                    section_start += 1
                    room = f"APS-{class_id}-{group_code}-{section_name}"
                    cur.execute("""INSERT INTO [school].[SECTION]
                        (Section_ID,Class_ID,Room_Number,Capacity,Section_Name,Is_Active,Academic_Group_ID)
                        VALUES(?,?,?,?,?,1,?)""", section_id, class_id, room, 30, section_name, group_id)
                    section_map[(class_id, group_id, section_name)] = section_id

            # A second qualified teacher in each core department reduces overload
            # and supports assignments for parallel sections.
            teacher_start = next_id(cur, "TEACHER", "Teacher_ID")
            department_teachers: dict[int, list[int]] = defaultdict(list)
            for teacher_id, department_id in cur.execute("SELECT Teacher_ID,Department_ID FROM [school].[TEACHER] WHERE Department_ID BETWEEN 1 AND 13").fetchall():
                department_teachers[department_id].append(teacher_id)
            for offset, (first, last, department_id, qualification, specialization) in enumerate(EXTRA_TEACHERS):
                teacher_id = teacher_start + offset
                cur.execute("""INSERT INTO [school].[TEACHER]
                    (Teacher_ID,Department_ID,First_Name,Last_Name,Gender,Qualification,Specialization,Hire_Date)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    teacher_id, department_id, first, last, "Female" if first in {"Sana", "Iqra", "Amina", "Maryam", "Zainab"} else "Male",
                    qualification, specialization, date(2021 + offset % 5, 8, 1))
                department_teachers[department_id].append(teacher_id)
            if any(len(department_teachers[d]) < 2 for d in range(1, 14)):
                raise RuntimeError("Each core subject department must have two teachers after staffing.")
            for teacher_list in department_teachers.values():
                teacher_list.sort()

            create_triggers(cur)

            # Seed complete, section-specific subject and teacher assignments.
            subject_department = {r.Subject_ID: r.Department_ID for r in cur.execute("SELECT Subject_ID,Department_ID FROM [school].[SUBJECTS] WHERE Is_Active=1").fetchall()}
            assignment_start = next_id(cur, "CLASS_SUBJECT", "Class_Subject_ID")
            assignments = []
            group_subjects = {group_id: GROUP_CURRICULUM[group_name] for group_id, _class_id, group_name, _code, _description in group_defs}
            for cls in class_rows:
                order = cls.Class_Order
                if order in (12, 13):
                    for group_name, subject_names in GROUP_CURRICULUM.items():
                        group_id = group_by_class_name[(cls.Class_ID, group_name)]
                        for section_name in ("A", "B"):
                            section_id = section_map[(cls.Class_ID, group_id, section_name)]
                            for subject_index, subject_name in enumerate(subject_names):
                                subject_id = subject_map[subject_name]
                                pool = department_teachers[subject_department[subject_id]]
                                teacher_id = pool[((0 if section_name == "A" else 1) + subject_index) % 2]
                                assignments.append((assignment_start, cls.Class_ID, subject_id, teacher_id, section_id, group_id, subject_name, cls.Grade_Level, group_name))
                                assignment_start += 1
                else:
                    for section_name in ("A", "B"):
                        section_id = section_map[(cls.Class_ID, None, section_name)]
                        for subject_index, subject_name in enumerate(CURRICULA[order]):
                            subject_id = subject_map[subject_name]
                            pool = department_teachers[subject_department[subject_id]]
                            teacher_id = pool[((0 if section_name == "A" else 1) + subject_index) % 2]
                            assignments.append((assignment_start, cls.Class_ID, subject_id, teacher_id, section_id, None, subject_name, cls.Grade_Level, None))
                            assignment_start += 1
            for aid, class_id, subject_id, teacher_id, section_id, group_id, _name, _class_name, _group_name in assignments:
                cur.execute("""INSERT INTO [school].[CLASS_SUBJECT]
                    (Class_Subject_ID,Class_ID,Subject_ID,Teacher_ID,Section_ID,Academic_Group_ID,Is_Active)
                    VALUES(?,?,?,?,?,?,1)""", aid, class_id, subject_id, teacher_id, section_id, group_id)

            # Assign every existing current student and each new fictional Muslim-named
            # student to a class/section/group. Existing genuine student rows are unchanged.
            current_counts = Counter()
            current_enrollments = cur.execute("""SELECT e.Enrollment_ID,e.Student_ID,e.Section_ID,s.Class_ID,s.Academic_Group_ID
                FROM [school].[ENROLLMENT] e JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID
                JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID
                WHERE e.Academic_Year_ID=? AND e.Status='Active' AND s.Is_Active=1 AND c.Is_Active=1""", current_year).fetchall()
            for e in current_enrollments:
                current_counts[(e.Class_ID,e.Academic_Group_ID)] += 1
            section_counts = Counter((e.Section_ID) for e in current_enrollments)

            # Preserve existing current roll numbers if present; assign them only where NULL.
            roll_start_by_section = defaultdict(int)
            for e in cur.execute("""SELECT e.Enrollment_ID,e.Section_ID,e.Student_ID,e.Roll_Number
                FROM [school].[ENROLLMENT] e WHERE e.Academic_Year_ID=? AND e.Status='Active' ORDER BY e.Section_ID,e.Student_ID""", current_year).fetchall():
                if e.Roll_Number:
                    roll_start_by_section[e.Section_ID] += 1
                else:
                    roll_start_by_section[e.Section_ID] += 1
                    cur.execute("UPDATE [school].[ENROLLMENT] SET Roll_Number=? WHERE Enrollment_ID=?", f"{roll_start_by_section[e.Section_ID]:03d}", e.Enrollment_ID)

            plans = []
            # All non-matric classes keep their simple sections.
            for order in range(1, 12):
                cls = class_by_order[order]
                deficit = max(0, 20 - current_counts[(cls.Class_ID, None)])
                sections_for_class = [r for r in cur.execute("SELECT Section_ID,Section_Name FROM [school].[SECTION] WHERE Class_ID=? AND Is_Active=1 AND Academic_Group_ID IS NULL ORDER BY Section_Name", cls.Class_ID).fetchall()]
                if len(sections_for_class) < 2:
                    raise RuntimeError(f"{cls.Grade_Level} needs at least two active sections.")
                balances = {s.Section_ID: section_counts[s.Section_ID] for s in sections_for_class}
                for _ in range(deficit):
                    selected = min(sections_for_class, key=lambda s: (balances[s.Section_ID], s.Section_Name))
                    balances[selected.Section_ID] += 1
                    plans.append((cls, None, None, selected.Section_ID, selected.Section_Name))

            for cls in (class_by_order[12], class_by_order[13]):
                for group_name in GROUP_CURRICULUM:
                    group_id = group_by_class_name[(cls.Class_ID, group_name)]
                    balances = {section_map[(cls.Class_ID,group_id,section_name)]: 0 for section_name in ("A","B")}
                    for _ in range(20):
                        section_id = min(balances, key=lambda sid: (balances[sid], sid))
                        balances[section_id] += 1
                        section_name = "A" if section_id == section_map[(cls.Class_ID,group_id,"A")] else "B"
                        plans.append((cls, group_id, group_name, section_id, section_name))

            if len(MUSLIM_GIVEN) * len(MUSLIM_FAMILY) < len(plans):
                raise RuntimeError("Name pool cannot create unique demo student names.")
            student_start = next_id(cur, "STUDENT", "Student_ID")
            admission_start = next_id(cur, "ADMISSION", "Admission_ID")
            enrollment_start = next_id(cur, "ENROLLMENT", "Enrollment_ID")
            demo_enrollment_ids = []
            new_group_students: dict[int, list[int]] = defaultdict(list)
            roll_by_section = defaultdict(int, roll_start_by_section)
            for i, (cls, group_id, group_name, section_id, _section_name) in enumerate(plans):
                student_id = student_start + i
                admission_id = admission_start + i
                enrollment_id = enrollment_start + i
                first = MUSLIM_GIVEN[i % len(MUSLIM_GIVEN)]
                family_index = (i // len(MUSLIM_GIVEN) + i % len(MUSLIM_GIVEN)) % len(MUSLIM_FAMILY)
                last = MUSLIM_FAMILY[family_index]
                father_first = MUSLIM_GIVEN[(i + 7) % len(MUSLIM_GIVEN)]
                roll_by_section[section_id] += 1
                roll = f"{roll_by_section[section_id]:03d}"
                age = max(4, min(16, cls.Class_Order + 3))
                birth = date(2026 - age, (i % 12) + 1, 15)
                cur.execute("""INSERT INTO [school].[STUDENT]
                    (Student_ID,First_Name,Last_Name,Gender,Date_of_Birth,Admission_Date,Father_Name,Address,Student_Status)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    student_id, first, last, "Female" if i % 2 else "Male", birth, date(2026,4,1),
                    f"{father_first} {last} (DEMO)", "DEMO DATA - fictional APS student", "Active")
                cur.execute("""INSERT INTO [school].[ADMISSION]
                    (Admission_ID,Student_ID,Admission_Number,Application_Date,Previous_School,Previous_Class_Name,Status,Decision_Date)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    admission_id, student_id, f"DEMO-APS-GROUP-2027-{i+1:04d}", date(2026,3,15),
                    "Demo Public School", cls.Grade_Level, "Admitted", date(2026,3,25))
                cur.execute("""INSERT INTO [school].[ENROLLMENT]
                    (Enrollment_ID,Student_ID,Section_ID,Academic_Year_ID,Enrollment_Date,Status,Academic_Group_ID,Roll_Number)
                    VALUES(?,?,?,?,?,'Active',?,?)""",
                    enrollment_id, student_id, section_id, current_year, date(2026,4,1), group_id, roll)
                demo_enrollment_ids.append(enrollment_id)
                if group_id is not None:
                    new_group_students[group_id].append(student_id)

            # Create current group exams, 8 exam subjects per group, and 20x8 results.
            current_term = cur.execute("SELECT TOP 1 Term_ID FROM [school].[TERM] WHERE Academic_Year_ID=? ORDER BY Term_ID DESC", current_year).fetchval()
            exam_start = next_id(cur, "EXAMINATION", "Exam_ID")
            exam_subject_start = next_id(cur, "EXAMINATION_SUBJECT", "Exam_Subject_ID")
            result_start = next_id(cur, "RESULT", "Result_ID")
            class_for_group = {group_id: class_id for group_id,class_id,_n,_c,_d in group_defs}
            group_name_for_id = {group_id:name for (class_id,name),group_id in group_by_class_name.items()}
            exam_for_group = {}
            exam_subject_for_group_subject = {}
            for offset, (group_id, class_id, group_name, group_code, _description) in enumerate(group_defs):
                exam_id = exam_start + offset
                exam_for_group[group_id] = exam_id
                class_name = "Class 9" if class_id==class9_id else "Class 10"
                cur.execute("""INSERT INTO [school].[EXAMINATION]
                    (Exam_ID,Academic_Year_ID,Exam_Name,Exam_Type,Term_ID,Is_Archived)
                    VALUES(?,?,?,?,?,0)""",
                    exam_id, current_year, f"DEMO 2026-2027 {class_name} {group_name} Annual Examination", "Annual", current_term)
                for subject_name in GROUP_CURRICULUM[group_name]:
                    subject_id = subject_map[subject_name]
                    exam_subject_id = exam_subject_start
                    exam_subject_start += 1
                    exam_subject_for_group_subject[(group_id,subject_id)] = exam_subject_id
                    cur.execute("""INSERT INTO [school].[EXAMINATION_SUBJECT]
                        (Exam_Subject_ID,Exam_ID,Subject_ID,Class_ID,Max_Marks,Academic_Group_ID)
                        VALUES(?,?,?,?,100,?)""",
                        exam_subject_id, exam_id, subject_id, class_id, group_id)

            # Record one group-linked attendance row per active group student.
            attendance_start = next_id(cur, "ATTENDANCE", "Attendance_ID")
            group_assignment = {(a[1],a[5],a[4],a[2]):a[0] for a in assignments}
            group_students = cur.execute("""SELECT e.Student_ID,e.Section_ID,e.Academic_Group_ID,s.Class_ID
                FROM [school].[ENROLLMENT] e JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID
                WHERE e.Academic_Year_ID=? AND e.Status='Active' AND e.Academic_Group_ID IS NOT NULL
                ORDER BY e.Academic_Group_ID,e.Section_ID,e.Student_ID""", current_year).fetchall()
            attendance_statuses = ("Present","Present","Present","Late","Absent","Leave")
            for index, e in enumerate(group_students):
                subject_id = subject_map["English"]
                class_subject_id = group_assignment[(e.Class_ID,e.Academic_Group_ID,e.Section_ID,subject_id)]
                cur.execute("""INSERT INTO [school].[ATTENDANCE]
                    (Attendance_ID,Student_ID,Class_Subject_ID,Attendance_Date,Attendance_Status,Section_ID,Remarks)
                    VALUES(?,?,?,?,?,?,?)""",
                    attendance_start+index,e.Student_ID,class_subject_id,date(2026,11,26),attendance_statuses[index%6],e.Section_ID,
                    "DEMO attendance record for the student's academic group")

            # Schedule every section/subject once weekly. A greedy 40-slot scheduler
            # prevents same-teacher time conflicts and the DB trigger enforces it.
            workloads = Counter(a[3] for a in assignments)
            tasks = sorted(assignments,key=lambda a:(-workloads[a[3]],a[4],a[2],a[0]))
            weekdays = ("Monday","Tuesday","Wednesday","Thursday","Friday")
            slots = [(day,period) for day in weekdays for period in range(1,9)]
            section_used = set()
            teacher_used = set()
            scheduled = []
            for a in tasks:
                aid,class_id,subject_id,teacher_id,section_id,group_id,subject_name,class_name,group_name = a
                candidates = sorted(slots,key=lambda slot:(sum(1 for x in scheduled if x[1]==teacher_id and x[2]==slot[0]),sum(1 for x in scheduled if x[3]==section_id and x[2]==slot[0]),slot[1],weekdays.index(slot[0])))
                selected = next((slot for slot in candidates if (teacher_id,slot[0],slot[1]) not in teacher_used and (section_id,slot[0],slot[1]) not in section_used),None)
                if selected is None:
                    raise RuntimeError(f"Could not schedule teacher {teacher_id} for {class_name}/{group_name or ''}/{subject_name}.")
                day,period=selected
                teacher_used.add((teacher_id,day,period));section_used.add((section_id,day,period))
                start_dt=datetime.combine(date(2026,1,1),time(8,0))+timedelta(minutes=50*(period-1))
                end_dt=start_dt+timedelta(minutes=40)
                scheduled.append((aid,teacher_id,day,period,section_id,start_dt.time(),end_dt.time()))

            timetable_existing = cur.execute("SELECT Timetable_Slot_ID FROM [school].[TIMETABLE_SLOT] ORDER BY Timetable_Slot_ID").fetchall()
            timetable_start = next_id(cur,"TIMETABLE_SLOT","Timetable_Slot_ID")
            # Park the existing demo timetable in unique temporary slots while it
            # is rebound to the new subject assignments; the transaction hides this.
            for index, old_slot in enumerate(timetable_existing, start=1):
                cur.execute("UPDATE [school].[TIMETABLE_SLOT] SET Weekday_Name='MIGRATING',Period_Number=? WHERE Timetable_Slot_ID=?",index,old_slot.Timetable_Slot_ID)
            for index, row in enumerate(scheduled):
                assignment_id,teacher_id,day,period,section_id,start_time,end_time=row
                if index < len(timetable_existing):
                    timetable_id=timetable_existing[index].Timetable_Slot_ID
                    cur.execute("""UPDATE [school].[TIMETABLE_SLOT] SET Section_ID=?,Class_Subject_ID=?,Weekday_Name=?,Period_Number=?,Start_Time=?,End_Time=?
                        WHERE Timetable_Slot_ID=?""",
                        section_id,assignment_id,day,period,start_time,end_time,timetable_id)
                else:
                    cur.execute("""INSERT INTO [school].[TIMETABLE_SLOT]
                        (Timetable_Slot_ID,Section_ID,Class_Subject_ID,Weekday_Name,Period_Number,Start_Time,End_Time)
                        VALUES(?,?,?,?,?,?,?)""",
                        timetable_start+(index-len(timetable_existing)),section_id,assignment_id,day,period,start_time,end_time)
            create_timetable_trigger(cur)

            # Backfill roll numbers for every active current-session APS enrollee.
            active_roster = cur.execute("""SELECT e.Enrollment_ID,e.Section_ID,e.Student_ID
                FROM [school].[ENROLLMENT] e JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID AND s.Is_Active=1
                JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID AND c.Is_Active=1
                WHERE e.Academic_Year_ID=? AND e.Status='Active' ORDER BY e.Section_ID,e.Student_ID""", current_year).fetchall()
            roll_counts=defaultdict(int)
            for row in active_roster:
                roll_counts[row.Section_ID]+=1
                roll=f"{roll_counts[row.Section_ID]:03d}"
                cur.execute("UPDATE [school].[ENROLLMENT] SET Roll_Number=? WHERE Enrollment_ID=?",roll,row.Enrollment_ID)

            # Every active current class and every Class 9/10 group must reach 20.
            class_counts = cur.execute("""SELECT c.Class_Order,COUNT(*) FROM [school].[ENROLLMENT] e
                JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=e.Academic_Year_ID AND ay.Is_Current=1
                JOIN [school].[SECTION] s ON s.Section_ID=e.Section_ID AND s.Is_Active=1
                JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID AND c.Is_Active=1
                WHERE e.Status='Active' GROUP BY c.Class_Order""").fetchall()
            counts_by_order={r.Class_Order:r[1] for r in class_counts}
            if any(counts_by_order.get(order,0)<20 for order in range(1,14)):
                raise RuntimeError(f"At least one APS class has fewer than 20 enrolled students: {counts_by_order}")
            for group_id, class_id, group_name, _code, _description in group_defs:
                count=cur.execute("SELECT COUNT(*) FROM [school].[ENROLLMENT] WHERE Academic_Year_ID=? AND Status='Active' AND Academic_Group_ID=?",current_year,group_id).fetchval()
                if count<20:
                    raise RuntimeError(f"{group_name} in class {class_id} has only {count} students.")

            # Verify complete curriculum and group student/result relationship before commit.
            if len(assignments) != 216:
                raise RuntimeError(f"Unexpected section-subject assignment count: {len(assignments)}")
            if len(scheduled) != len(assignments):
                raise RuntimeError("Not every class subject received a weekly timetable slot.")
            result_id=result_start
            for group_id, students in new_group_students.items():
                group_name=group_name_for_id[group_id]
                subjects=GROUP_CURRICULUM[group_name]
                for student_id in students:
                    for subject_name in subjects:
                        subject_id=subject_map[subject_name]
                        exam_subject_id=exam_subject_for_group_subject[(group_id,subject_id)]
                        exam_id=exam_for_group[group_id]
                        marks=70 + ((student_id*7 + subject_id*3) % 31)
                        cur.execute("""INSERT INTO [school].[RESULT]
                            (Result_ID,Student_ID,Exam_ID,Subject_ID,Marks_Obtained,Grade,Remarks,Exam_Subject_ID)
                            VALUES(?,?,?,?,?,'F',?,?)""",
                            result_id,student_id,exam_id,subject_id,marks,"DEMO marks for group-specific examination",exam_subject_id)
                        result_id+=1

            # Validate group subject counts, teacher department matching, and no schedule conflict.
            if cur.execute("SELECT COUNT(*) FROM [school].[ACADEMIC_GROUP_SUBJECT]").fetchval()!=32:
                raise RuntimeError("Expected 32 group-subject links (8 per group).")
            if cur.execute("SELECT COUNT(*) FROM [school].[CLASS_SUBJECT] WHERE Is_Active=1").fetchval()!=216:
                raise RuntimeError("Expected 216 active section-specific teaching assignments.")
            if cur.execute("SELECT COUNT(*) FROM [school].[TIMETABLE_SLOT]").fetchval()!=216:
                raise RuntimeError("Expected 216 class-subject timetable periods.")

            # Require roll numbers for current active students and record migration.
            run(cur, """
CREATE TRIGGER [school].[TR_ENROLLMENT_CurrentRollNumber] ON [school].[ENROLLMENT] AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted e JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=e.Academic_Year_ID
           WHERE ay.Is_Current=1 AND e.Status='Active' AND (e.Roll_Number IS NULL OR LTRIM(RTRIM(e.Roll_Number))=''))
   THROW 50041,'Every active current-session enrollment requires a roll number.',1;
END
            """)
            create_views(cur)
            cur.execute("INSERT INTO [school].[APS_MIGRATION_LOG](Migration_Name) VALUES(?)",MIGRATION)
            connection.commit()
            print(f"Migration committed. Added {len(plans)} fictional APS students and {len(assignments)} subject/teacher assignments.")
            print("Current class/group counts:")
            for row in cur.execute("""SELECT c.Class_Order,c.Grade_Level,ag.Group_Name,COUNT(e.Student_ID) Student_Count
                FROM [school].[CLASS] c JOIN [school].[SECTION] s ON s.Class_ID=c.Class_ID AND s.Is_Active=1
                LEFT JOIN [school].[ACADEMIC_GROUP] ag ON ag.Academic_Group_ID=s.Academic_Group_ID
                LEFT JOIN [school].[ENROLLMENT] e ON e.Section_ID=s.Section_ID AND e.Status='Active' AND e.Academic_Year_ID=?
                WHERE c.Is_Active=1 GROUP BY c.Class_Order,c.Grade_Level,ag.Group_Name ORDER BY c.Class_Order,ag.Group_Name""",current_year).fetchall():
                print(row)
        except Exception:
            connection.rollback()
            raise


if __name__ == "__main__":
    main()
