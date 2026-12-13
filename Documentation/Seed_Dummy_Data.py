"""Seed 20 clearly marked demo rows in each school table that was empty.

This script intentionally refuses to run if any target table is no longer empty.
Run once from PyCharm or with Python from the project folder.
"""
from __future__ import annotations

import configparser
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pyodbc


BASE = Path(__file__).resolve().parents[1]
cfg = configparser.ConfigParser()
cfg.read(BASE / "config.ini", encoding="utf-8")
db = cfg["database"]
connection_string = (
    f"DRIVER={{{db['driver']}}};SERVER={db['server']};DATABASE={db['database']};"
    "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
)

EMPTY_TARGETS = (
    "PREVIOUS_ACADEMIC_RECORD",
    "SCHOOL_CALENDAR",
    "SCHOOL_NOTICE",
    "STAFF",
    "STAFF_ATTENDANCE",
    "STUDENT_DOCUMENT",
    "STUDENT_TRANSFER",
    "TEACHER_ATTENDANCE",
    "TIMETABLE_SLOT",
)

STUDENTS = [
    ("Muhammad Ayaan", "Khan", "Muhammad Imran Khan", "Male"),
    ("Fatima Noor", "Malik", "Abdul Rehman Malik", "Female"),
    ("Ahmed Raza", "Siddiqui", "Muhammad Rafiq Siddiqui", "Male"),
    ("Ayesha Zahra", "Qureshi", "Muhammad Aslam Qureshi", "Female"),
    ("Abdullah Hassan", "Farooq", "Muhammad Jamil Farooq", "Male"),
    ("Maryam Iqra", "Sheikh", "Muhammad Akram Sheikh", "Female"),
    ("Usman Tariq", "Butt", "Muhammad Tariq Butt", "Male"),
    ("Hania Sana", "Javed", "Muhammad Javed Iqbal", "Female"),
    ("Ibrahim Ali", "Rehman", "Muhammad Saleem Rehman", "Male"),
    ("Zainab Amina", "Shah", "Muhammad Arif Shah", "Female"),
    ("Hamza Saad", "Nadeem", "Muhammad Nadeem Akhtar", "Male"),
    ("Hafsa Noor", "Chaudhry", "Muhammad Bashir Chaudhry", "Female"),
    ("Bilal Ahmed", "Riaz", "Muhammad Riaz Hussain", "Male"),
    ("Eman Fatima", "Akhtar", "Muhammad Junaid Akhtar", "Female"),
    ("Huzaifa Umar", "Ansari", "Muhammad Umar Ansari", "Male"),
    ("Laiba Maryam", "Khalid", "Muhammad Khalid Mehmood", "Female"),
    ("Rayyan Usman", "Mirza", "Muhammad Usman Mirza", "Male"),
    ("Areeba Hira", "Yousaf", "Muhammad Yousaf Khan", "Female"),
    ("Saif Muhammad", "Abbasi", "Muhammad Akhtar Abbasi", "Male"),
    ("Noor Fatima", "Hashmi", "Muhammad Sajid Hashmi", "Female"),
]

STAFF = [
    ("Muhammad Arslan", "Khan", "School Administrator"),
    ("Sobia", "Tariq", "Accounts Assistant"),
    ("Fahad", "Qureshi", "Library Assistant"),
    ("Amina", "Yousaf", "IT Support Assistant"),
    ("Bilal Ahmed", "Raza", "Office Clerk"),
    ("Maryam", "Siddiqui", "Admissions Assistant"),
    ("Usman", "Farooq", "Laboratory Assistant"),
    ("Hira", "Malik", "Receptionist"),
    ("Saad", "Rehman", "School Nurse"),
    ("Zainab", "Javed", "Librarian"),
    ("Hamza", "Nadeem", "IT Support Assistant"),
    ("Ayesha", "Shah", "Accounts Assistant"),
    ("Ibrahim", "Sheikh", "Transport Coordinator"),
    ("Hafsa", "Rashid", "Admissions Assistant"),
    ("Abdullah", "Hussain", "Office Clerk"),
    ("Eman", "Akhtar", "Receptionist"),
    ("Huzaifa", "Mahmood", "Laboratory Assistant"),
    ("Noor", "Fatima", "Library Assistant"),
    ("Rayyan", "Ahmed", "Transport Coordinator"),
    ("Areeba", "Khalid", "School Nurse"),
]

EVENTS = [
    "Parent Teacher Meeting", "Reading Week", "Science Exhibition", "Sports Day",
    "Mathematics Quiz", "Urdu Reading Circle", "Pakistan Studies Activity",
    "Art and Calligraphy Day", "Health and Hygiene Session", "Library Orientation",
    "Classroom Presentation Day", "School Cleanliness Drive", "Book Fair",
    "Student Wellbeing Session", "Computer Skills Workshop", "Annual Day Rehearsal",
    "Community Service Activity", "Islamiyat Recitation Session", "House Activity Day",
    "Term Preparation Workshop",
]


def next_id(cur: pyodbc.Cursor, table: str, column: str) -> int:
    # Names are fixed constants in this script, never user input.
    return int(cur.execute(
        f"SELECT COALESCE(MAX([{column}]),0)+1 FROM [school].[{table}] WITH (UPDLOCK,HOLDLOCK)"
    ).fetchval())


def main() -> None:
    with pyodbc.connect(connection_string, timeout=10, autocommit=False) as connection:
        cur = connection.cursor()
        cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")

        target_counts = {
            table: int(cur.execute(f"SELECT COUNT_BIG(*) FROM [school].[{table}]").fetchval())
            for table in EMPTY_TARGETS
        }
        not_empty = {table: count for table, count in target_counts.items() if count != 0}
        if not_empty:
            raise RuntimeError(f"Seed stopped; target tables are no longer empty: {not_empty}")

        year_rows = cur.execute(
            "SELECT Academic_Year_ID,Year_Name FROM [school].[ACADEMIC_YEAR] WHERE Year_Name IN ('2025-2026','2026-2027')"
        ).fetchall()
        years = {row.Year_Name: row.Academic_Year_ID for row in year_rows}
        if set(years) != {"2025-2026", "2026-2027"}:
            raise RuntimeError("Expected the 2025-2026 and 2026-2027 academic sessions.")

        classes = cur.execute(
            "SELECT Class_ID,Class_Order,Grade_Level FROM [school].[CLASS] WHERE Is_Active=1 ORDER BY Class_Order"
        ).fetchall()
        class_by_order = {row.Class_Order: (row.Class_ID, row.Grade_Level) for row in classes}
        sections = cur.execute(
            "SELECT Section_ID,Class_ID,Section_Name FROM [school].[SECTION] WHERE Is_Active=1"
        ).fetchall()
        section_by_class_name = {(row.Class_ID, row.Section_Name): row.Section_ID for row in sections}
        teachers = cur.execute("SELECT Teacher_ID FROM [school].[TEACHER] ORDER BY Teacher_ID").fetchall()
        if len(teachers) < 20:
            raise RuntimeError("At least 20 existing teachers are required for the demo attendance rows.")

        # Start with all supporting entities so every inserted FK has a valid target.
        staff_ids = range(next_id(cur, "STAFF", "Staff_ID"), next_id(cur, "STAFF", "Staff_ID") + 20)
        student_start = next_id(cur, "STUDENT", "Student_ID")
        admission_start = next_id(cur, "ADMISSION", "Admission_ID")
        enrollment_start = next_id(cur, "ENROLLMENT", "Enrollment_ID")
        demo_students = list(range(student_start, student_start + 20))

        for i, ((first, last, father, gender), student_id) in enumerate(zip(STUDENTS, demo_students), start=1):
            previous_order = (i - 1) // 2 + 1
            current_order = min(previous_order + 1, 13)
            previous_class_id, previous_class_name = class_by_order[previous_order]
            current_class_id, _ = class_by_order[current_order]
            section_name = "A" if i % 2 else "B"
            previous_section = section_by_class_name[(previous_class_id, section_name)]
            current_section = section_by_class_name[(current_class_id, section_name)]
            birth_year = 2026 - (5 + previous_order)
            dob = date(birth_year, (i % 12) + 1, 15)
            admission_date = date(2026, 4, 1)

            cur.execute("""INSERT INTO [school].[STUDENT]
                (Student_ID,First_Name,Last_Name,Gender,Date_of_Birth,Admission_Date,Father_Name,Address,Student_Status)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                student_id, first, last, gender, dob, admission_date,
                father + " (DEMO)", "DEMO DATA - fictional student record", "Active")
            cur.execute("""INSERT INTO [school].[ADMISSION]
                (Admission_ID,Student_ID,Admission_Number,Application_Date,Previous_School,Previous_Class_Name,Status,Decision_Date)
                VALUES (?,?,?,?,?,?,?,?)""",
                admission_start + i - 1, student_id, f"DEMO-APS-2026-{i:04d}", date(2026, 3, 15),
                "Demo Public School", previous_class_name, "Admitted", date(2026, 3, 25))

            from_enrollment = enrollment_start + (i - 1) * 2
            to_enrollment = from_enrollment + 1
            cur.execute("""INSERT INTO [school].[ENROLLMENT]
                (Enrollment_ID,Student_ID,Section_ID,Academic_Year_ID,Enrollment_Date,Status)
                VALUES (?,?,?,?,?,?)""",
                from_enrollment, student_id, previous_section, years["2025-2026"], date(2025, 4, 1), "Transferred")
            cur.execute("""INSERT INTO [school].[ENROLLMENT]
                (Enrollment_ID,Student_ID,Section_ID,Academic_Year_ID,Enrollment_Date,Status)
                VALUES (?,?,?,?,?,?)""",
                to_enrollment, student_id, current_section, years["2026-2027"], date(2026, 4, 1), "Active")

            cur.execute("""INSERT INTO [school].[STUDENT_DOCUMENT]
                (Document_ID,Student_ID,Document_Type,File_Path,Remarks)
                VALUES (?,?,?,?,?)""",
                next_id(cur, "STUDENT_DOCUMENT", "Document_ID"), student_id, "B-Form",
                f"DEMO_DATA/NO_FILE/Student_{i:04d}_BForm.pdf", "DEMO placeholder only; no file is attached")
            cur.execute("""INSERT INTO [school].[PREVIOUS_ACADEMIC_RECORD]
                (Record_ID,Student_ID,School_Name,Class_Name,Academic_Year,Result_Summary)
                VALUES (?,?,?,?,?,?)""",
                next_id(cur, "PREVIOUS_ACADEMIC_RECORD", "Record_ID"), student_id,
                "Demo Public School", previous_class_name, "2025-2026",
                f"DEMO sample result: {70 + (i % 26)} percent")
            cur.execute("""INSERT INTO [school].[STUDENT_TRANSFER]
                (Transfer_ID,Student_ID,From_Enrollment_ID,To_Enrollment_ID,Transfer_Date,Reason)
                VALUES (?,?,?,?,?,?)""",
                next_id(cur, "STUDENT_TRANSFER", "Transfer_ID"), student_id,
                from_enrollment, to_enrollment, date(2026, 4, 1),
                "DEMO session promotion; fictional transfer record")

        for i, ((first, last, title), staff_id) in enumerate(zip(STAFF, staff_ids), start=1):
            cur.execute("""INSERT INTO [school].[STAFF]
                (Staff_ID,First_Name,Last_Name,Job_Title,Hire_Date,Employment_Status)
                VALUES (?,?,?,?,?,?)""",
                staff_id, first, last, "DEMO - " + title, date(2022 + (i % 4), (i % 12) + 1, 1), "Active")

        attendance_date = date(2026, 11, 25)
        statuses = ("Present", "Present", "Present", "Late", "Absent", "Leave")
        staff_attendance_start = next_id(cur, "STAFF_ATTENDANCE", "Staff_Attendance_ID")
        for i, staff_id in enumerate(staff_ids, start=1):
            cur.execute("""INSERT INTO [school].[STAFF_ATTENDANCE]
                (Staff_Attendance_ID,Staff_ID,Attendance_Date,Attendance_Status,Remarks)
                VALUES (?,?,?,?,?)""",
                staff_attendance_start + i - 1, staff_id, attendance_date, statuses[(i - 1) % len(statuses)],
                "DEMO attendance sample")

        teacher_attendance_start = next_id(cur, "TEACHER_ATTENDANCE", "Teacher_Attendance_ID")
        for i, row in enumerate(teachers[:20], start=1):
            cur.execute("""INSERT INTO [school].[TEACHER_ATTENDANCE]
                (Teacher_Attendance_ID,Teacher_ID,Attendance_Date,Attendance_Status,Remarks)
                VALUES (?,?,?,?,?)""",
                teacher_attendance_start + i - 1, row.Teacher_ID, attendance_date, statuses[(i - 1) % len(statuses)],
                "DEMO attendance sample")

        # Twenty weekly timetable rows: four active sections x five weekdays.
        first_sections = []
        for cls in classes[:4]:
            section_id = section_by_class_name[(cls.Class_ID, "A")]
            assignment = cur.execute("""SELECT TOP 1 Class_Subject_ID FROM [school].[CLASS_SUBJECT]
                WHERE Is_Active=1 AND Class_ID=? ORDER BY Class_Subject_ID""", cls.Class_ID).fetchval()
            if assignment is None:
                raise RuntimeError(f"No active subject assignment for {cls.Grade_Level}.")
            first_sections.append((section_id, assignment))
        timetable_start = next_id(cur, "TIMETABLE_SLOT", "Timetable_Slot_ID")
        weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
        slot_index = 0
        for section_id, class_subject_id in first_sections:
            for weekday in weekdays:
                slot_index += 1
                cur.execute("""INSERT INTO [school].[TIMETABLE_SLOT]
                    (Timetable_Slot_ID,Section_ID,Class_Subject_ID,Weekday_Name,Period_Number,Start_Time,End_Time)
                    VALUES (?,?,?,?,?,?,?)""",
                    timetable_start + slot_index - 1, section_id, class_subject_id, weekday, 1,
                    time(8, 0), time(8, 40))

        calendar_start = next_id(cur, "SCHOOL_CALENDAR", "Calendar_Event_ID")
        for i, title in enumerate(EVENTS, start=1):
            event_date = date(2027, 1, 4) + timedelta(days=14 * (i - 1))
            event_type = "Academic" if i % 3 else "School Activity"
            cur.execute("""INSERT INTO [school].[SCHOOL_CALENDAR]
                (Calendar_Event_ID,Event_Name,Start_Date,End_Date,Event_Type,Remarks)
                VALUES (?,?,?,?,?,?)""",
                calendar_start + i - 1, f"DEMO - {title}", event_date, event_date,
                event_type, "Fictional sample event for application demonstration")

        notice_start = next_id(cur, "SCHOOL_NOTICE", "Notice_ID")
        for i, title in enumerate(EVENTS, start=1):
            cur.execute("""INSERT INTO [school].[SCHOOL_NOTICE]
                (Notice_ID,Title,Body,Is_Active)
                VALUES (?,?,?,?)""",
                notice_start + i - 1, f"DEMO Notice {i:02d} - {title}",
                f"Sample announcement for demonstration only. Parents and students are requested to note the {title.lower()}.\n\nRegards,\nPrincipal Muhammad Usman (DEMO)",
                True)

        final_counts = {
            table: int(cur.execute(f"SELECT COUNT_BIG(*) FROM [school].[{table}]").fetchval())
            for table in EMPTY_TARGETS
        }
        if any(count < 20 for count in final_counts.values()):
            raise RuntimeError(f"Seed validation failed; expected at least 20 per target table: {final_counts}")
        connection.commit()

    print("Inserted demo rows successfully:")
    for table, count in final_counts.items():
        print(f"  school.{table}: {count}")
    print("Supporting records: 20 fictional students, 20 admissions, 40 enrollments, and 20 staff.")
    print("All test content is marked DEMO; placeholder document paths do not refer to real files.")


if __name__ == "__main__":
    main()
