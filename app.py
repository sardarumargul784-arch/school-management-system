from __future__ import annotations

import configparser
import csv
import os
import re
import tkinter as tk
from datetime import date, datetime, time as time_value
from tkinter import filedialog, messagebox, ttk
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import pyodbc
except ImportError:  # Friendly setup message is shown at startup.
    pyodbc = None


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.ini"
PAGE_SIZE = 35


@dataclass
class Column:
    name: str
    sql_type: str
    length: int
    precision: int
    scale: int
    nullable: bool
    identity: bool
    computed: bool
    primary: bool = False
    default_sql: str | None = None
    fk_schema: str | None = None
    fk_table: str | None = None
    fk_column: str | None = None


@dataclass
class Table:
    schema: str
    name: str
    columns: list[Column] = field(default_factory=list)

    @property
    def qname(self) -> str:
        return f"{quote(self.schema)}.{quote(self.name)}"

    @property
    def keys(self) -> list[Column]:
        return [c for c in self.columns if c.primary]

    @property
    def generated_key(self) -> Column | None:
        if len(self.keys) == 1:
            key = self.keys[0]
            if not key.identity and not key.fk_table and key.sql_type in ("int", "smallint", "tinyint"):
                return key
        return None


def quote(name: str) -> str:
    return "[" + name.replace("]", "]]" ) + "]"


class Database:
    def __init__(self) -> None:
        if pyodbc is None:
            raise RuntimeError("pyodbc is not installed. In PyCharm, open Terminal and run: pip install -r requirements.txt")
        cfg = configparser.ConfigParser()
        env_server = os.environ.get("SCHOOL_DB_SERVER")
        env_database = os.environ.get("SCHOOL_DB_NAME")
        if not CONFIG_PATH.exists() and not (env_server and env_database):
            raise FileNotFoundError(f"Missing {CONFIG_PATH}")
        cfg.read(CONFIG_PATH, encoding="utf-8")
        self.server = env_server or cfg.get("database", "server", fallback="")
        self.database = env_database or cfg.get("database", "database", fallback="")
        if not self.server or not self.database:
            raise ValueError("Set SCHOOL_DB_SERVER and SCHOOL_DB_NAME or provide them in config.ini.")
        self.schema = os.environ.get("SCHOOL_DB_SCHEMA") or cfg.get("database", "schema", fallback="school")
        self.driver = os.environ.get("SCHOOL_DB_DRIVER") or cfg.get("database", "driver", fallback="ODBC Driver 18 for SQL Server")
        self._lookup_tables: dict[str, dict[Any, str]] = {}
        self.connection_string = (
            f"DRIVER={{{self.driver}}};SERVER={self.server};DATABASE={self.database};"
            "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
        )

    def connect(self):
        return pyodbc.connect(self.connection_string, timeout=8, autocommit=False)

    def inspect(self) -> tuple[list[Table], dict[str, Table]]:
        with self.connect() as connection:
            cursor = connection.cursor()
            rows = cursor.execute("""
                SELECT s.name, t.name, c.name, ty.name, c.max_length, c.precision, c.scale,
                       c.is_nullable, c.is_identity, c.is_computed,
                       CASE WHEN pkcol.column_id IS NULL THEN 0 ELSE 1 END,
                       rs.name, rt.name, rc.name, dc.definition
                FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id
                JOIN sys.columns c ON c.object_id=t.object_id
                JOIN sys.types ty ON ty.user_type_id=c.user_type_id
                LEFT JOIN sys.indexes pk ON pk.object_id=t.object_id AND pk.is_primary_key=1
                LEFT JOIN sys.index_columns pkcol ON pkcol.object_id=pk.object_id AND pkcol.index_id=pk.index_id
                    AND pkcol.column_id=c.column_id AND pkcol.key_ordinal>0
                LEFT JOIN sys.foreign_key_columns fkc ON fkc.parent_object_id=t.object_id AND fkc.parent_column_id=c.column_id
                LEFT JOIN sys.tables rt ON rt.object_id=fkc.referenced_object_id
                LEFT JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
                LEFT JOIN sys.columns rc ON rc.object_id=rt.object_id AND rc.column_id=fkc.referenced_column_id
                LEFT JOIN sys.default_constraints dc ON dc.object_id=c.default_object_id
                WHERE s.name=? AND t.name NOT IN ('APS_MIGRATION_LOG','CLASS_LEGACY_ARCHIVE','EXAMINATION_LEGACY_ARCHIVE','SUBJECT_LEGACY_ARCHIVE')
                ORDER BY t.name,c.column_id
            """, self.schema).fetchall()
        tables: dict[str, Table] = {}
        for r in rows:
            table = tables.setdefault(r[1], Table(r[0], r[1]))
            table.columns.append(Column(name=r[2],sql_type=r[3].lower(),length=r[4],precision=r[5],scale=r[6],nullable=bool(r[7]),identity=bool(r[8]),computed=bool(r[9]),primary=bool(r[10]),default_sql=r[14],fk_schema=r[11],fk_table=r[12],fk_column=r[13]))
        if "CLASS" in tables:
            cls=tables["CLASS"]
            names,rows,_=self.read(cls)
            id_i=names.index("Class_ID"); name_i=names.index("Grade_Level")
            self._lookup_tables["CLASS"]={r[id_i]:r[name_i] for r in rows}
        return sorted(tables.values(), key=lambda t: t.name.casefold()), tables

    def test(self) -> str:
        with self.connect() as c:
            return c.cursor().execute("SELECT CONVERT(nvarchar(128),@@SERVERNAME)+N' / '+DB_NAME()").fetchval()

    def dashboard(self) -> dict[str, Any]:
        with self.connect() as c:
            cur=c.cursor()
            row=cur.execute("""
                SELECT (SELECT COUNT(*) FROM [school].[STUDENT] WHERE Student_Status='Active') Students,
                       (SELECT COUNT(*) FROM [school].[TEACHER]) Teachers,
                       (SELECT COUNT(*) FROM [school].[STAFF] WHERE Employment_Status='Active') Staff,
                       (SELECT COUNT(*) FROM [school].[CLASS] WHERE Is_Active=1) Classes,
                       (SELECT COUNT(*) FROM [school].[SECTION] WHERE Is_Active=1) Sections,
                       (SELECT COUNT(*) FROM [school].[SUBJECTS] WHERE Is_Active=1) Subjects,
                       (SELECT COUNT(*) FROM [school].[ATTENDANCE] WHERE Attendance_Date=CONVERT(date,GETDATE()) AND Attendance_Status='Present') PresentToday,
                       (SELECT COALESCE(SUM(f.Amount-f.Discount_Amount-COALESCE(p.Paid,0)),0)
                        FROM [school].[FEE] f OUTER APPLY(SELECT SUM(Amount_Paid) Paid FROM [school].[PAYMENT] WHERE Fee_ID=f.Fee_ID) p
                        WHERE f.Amount-f.Discount_Amount-COALESCE(p.Paid,0)>0) PendingFees
            """).fetchone()
            return dict(zip([d[0] for d in cur.description],row))

    def read(self, table: Table, search: str = "", page: int = 1, page_size: int = 35,
             sort_column: str | None = None, descending: bool = False) -> tuple[list[str], list[tuple[Any, ...]], int]:
        cols = ",".join(quote(c.name) for c in table.columns)
        where_parts: list[str] = []
        params: list[Any] = []
        if table.name in ("CLASS", "SECTION", "DEPARTMENT", "SUBJECTS", "CLASS_SUBJECT") and any(c.name == "Is_Active" for c in table.columns):
            where_parts.append("[Is_Active]=1")
        if table.name == "EXAMINATION" and any(c.name == "Is_Archived" for c in table.columns):
            where_parts.append("[Is_Archived]=0")
        if search.strip():
            eligible = [c for c in table.columns if c.sql_type not in ("image", "varbinary", "binary")]
            where_parts.append("(" + " OR ".join(f"CONVERT(nvarchar(4000),{quote(c.name)}) LIKE ?" for c in eligible) + ")")
            params = [f"%{search.strip()}%"] * len(eligible)
        where = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""
        order_column = sort_column if sort_column in {c.name for c in table.columns} else None
        order = f"{quote(order_column)} {'DESC' if descending else 'ASC'}" if order_column else ",".join(quote(c.name) for c in table.keys) or quote(table.columns[0].name)
        offset = max(0, page - 1) * page_size
        with self.connect() as c:
            cur = c.cursor()
            total = cur.execute(f"SELECT COUNT_BIG(*) FROM {table.qname}{where}", params).fetchval()
            cur.execute(f"SELECT {cols} FROM {table.qname}{where} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", params + [offset, page_size])
            return [d[0] for d in cur.description], cur.fetchall(), int(total)

    def lookups(self, target: Table, keyname: str) -> list[tuple[Any, str]]:
        if target.name=="CLASS":
            with self.connect() as c:
                rows=c.cursor().execute("""
                    SELECT Class_ID,CASE WHEN Short_Name='PG' THEN CONCAT(Grade_Level,' (PG)') ELSE Grade_Level END
                    FROM [school].[CLASS] WHERE Is_Active=1 ORDER BY Class_Order
                """).fetchall()
            return [(r[0],str(r[1])) for r in rows]
        if target.name=="ACADEMIC_GROUP":
            with self.connect() as c:
                rows=c.cursor().execute("""
                    SELECT g.Academic_Group_ID,CONCAT(cl.Grade_Level,' — ',g.Group_Name,' (',g.Group_Code,')')
                    FROM [school].[ACADEMIC_GROUP] g JOIN [school].[CLASS] cl ON cl.Class_ID=g.Class_ID
                    WHERE g.Is_Active=1 ORDER BY cl.Class_Order,g.Group_Name
                """).fetchall()
            return [(r[0],str(r[1])) for r in rows]
        labels = [c for c in target.columns if not c.primary and not c.fk_table and c.sql_type in
                  ("varchar", "nvarchar", "char", "nchar") and not any(x in c.name.lower() for x in ("email", "phone", "address", "description", "remarks"))]
        labels = labels[:3]
        order = ",".join(quote(c.name) for c in target.keys) or quote(keyname)
        where = " WHERE [Is_Active]=1" if any(c.name == "Is_Active" for c in target.columns) else ""
        with self.connect() as c:
            rows = c.cursor().execute(f"SELECT * FROM {target.qname}{where} ORDER BY {order}").fetchall()
            names = [col.name for col in target.columns]
            group_names={}
            if target.name=="SECTION" and "Academic_Group_ID" in names:
                group_names={r[0]:r[1] for r in c.cursor().execute("SELECT Academic_Group_ID,Group_Name FROM [school].[ACADEMIC_GROUP]").fetchall()}
        key_i = names.index(keyname)
        values=[]
        for row in rows:
            description=" ".join(str(row[names.index(col.name)]) for col in labels if row[names.index(col.name)] is not None)
            if target.name == "SECTION" and "CLASS" in self._lookup_tables:
                class_id=row[names.index("Class_ID")]
                class_name=self._lookup_tables["CLASS"].get(class_id, "")
                group_id=row[names.index("Academic_Group_ID")] if "Academic_Group_ID" in names else None
                group_name=group_names.get(group_id)
                description=f"{class_name} — {group_name+' — ' if group_name else ''}{description}".strip(" —")
            values.append((row[key_i],f"{row[key_i]} - {description}" if description else str(row[key_i])))
        return values

    def group_choices(self, class_id: Any, include_inactive: bool = False) -> list[tuple[Any, str]]:
        if class_id in (None, ""):
            return []
        active = "" if include_inactive else "AND g.Is_Active=1"
        with self.connect() as c:
            rows=c.cursor().execute(f"""
                SELECT g.Academic_Group_ID,g.Group_Name,g.Group_Code,c.Grade_Level,g.Is_Active
                FROM [school].[ACADEMIC_GROUP] g JOIN [school].[CLASS] c ON c.Class_ID=g.Class_ID
                WHERE g.Class_ID=? {active} ORDER BY g.Group_Name
            """,class_id).fetchall()
        return [(r[0],f"{r[3]} — {r[1]} ({r[2]})" if r[4] else f"{r[3]} — Archived {r[1]}") for r in rows]

    def section_choices(self, include_inactive: bool = False, class_id: Any = None,
                        group_id: Any = "ANY") -> list[tuple[Any, str, Any, Any]]:
        clauses=[]; params=[]
        if not include_inactive: clauses.extend(["s.Is_Active=1","c.Is_Active=1"])
        if class_id not in (None, ""):
            clauses.append("s.Class_ID=?");params.append(class_id)
        if group_id != "ANY":
            if group_id in (None, ""): clauses.append("s.Academic_Group_ID IS NULL")
            else: clauses.append("s.Academic_Group_ID=?");params.append(group_id)
        clause=("WHERE "+" AND ".join(clauses)) if clauses else ""
        with self.connect() as c:
            rows=c.cursor().execute(f"""
                SELECT s.Section_ID,s.Section_Name,s.Class_ID,c.Grade_Level,s.Is_Active,
                       s.Academic_Group_ID,g.Group_Name
                FROM [school].[SECTION] s JOIN [school].[CLASS] c ON c.Class_ID=s.Class_ID
                LEFT JOIN [school].[ACADEMIC_GROUP] g ON g.Academic_Group_ID=s.Academic_Group_ID
                {clause} ORDER BY c.Class_Order,g.Group_Name,s.Section_Name
            """,params).fetchall()
        return [(r[0],f"{r[3]} — {r[6]+' — ' if r[6] else ''}{r[1]}" if r[4] else f"{r[3]} — Archived section {r[0]}",r[2],r[5]) for r in rows]

    def class_for_section(self, section_id: Any) -> Any:
        with self.connect() as c:
            return c.cursor().execute("SELECT Class_ID FROM [school].[SECTION] WHERE Section_ID=?",section_id).fetchval()

    def curriculum_subject_choices(self, class_id: Any, group_id: Any = None) -> list[tuple[Any, str]]:
        if class_id in (None, ""):
            return []
        with self.connect() as c:
            cur=c.cursor()
            if group_id not in (None, ""):
                rows=cur.execute("""
                    SELECT s.Subject_ID,s.Subject_Name FROM [school].[ACADEMIC_GROUP_SUBJECT] gs
                    JOIN [school].[ACADEMIC_GROUP] g ON g.Academic_Group_ID=gs.Academic_Group_ID
                    JOIN [school].[SUBJECTS] s ON s.Subject_ID=gs.Subject_ID
                    WHERE g.Class_ID=? AND g.Academic_Group_ID=? AND g.Is_Active=1 AND s.Is_Active=1
                    ORDER BY s.Subject_Name
                """,class_id,group_id).fetchall()
            else:
                class_order=cur.execute("SELECT Class_Order FROM [school].[CLASS] WHERE Class_ID=?",class_id).fetchval()
                if class_order in (12,13):return []
                rows=cur.execute("""
                    SELECT DISTINCT s.Subject_ID,s.Subject_Name FROM [school].[CLASS_SUBJECT] cs
                    JOIN [school].[SUBJECTS] s ON s.Subject_ID=cs.Subject_ID
                    WHERE cs.Class_ID=? AND cs.Academic_Group_ID IS NULL AND cs.Is_Active=1 AND s.Is_Active=1
                    ORDER BY s.Subject_Name
                """,class_id).fetchall()
        return [(r[0],r[1]) for r in rows]

    def teachers_for_subject(self, subject_id: Any) -> list[tuple[Any, str]]:
        if subject_id in (None, ""):
            return []
        with self.connect() as c:
            rows=c.cursor().execute("""
                SELECT t.Teacher_ID,CONCAT(t.First_Name,' ',t.Last_Name,' — ',d.Department_Name)
                FROM [school].[TEACHER] t JOIN [school].[DEPARTMENT] d ON d.Department_ID=t.Department_ID
                JOIN [school].[SUBJECTS] s ON s.Department_ID=t.Department_ID
                WHERE s.Subject_ID=? ORDER BY t.Last_Name,t.First_Name,t.Teacher_ID
            """,subject_id).fetchall()
        return [(r[0],r[1]) for r in rows]

    def result_report(self, search: str = "", page: int = 1, page_size: int = PAGE_SIZE):
        source="[school].[VW_STUDENT_RESULT_REPORT]"
        searchable=("Student_Name","Academic_Session","Term_Name","Class_Name","Academic_Group_Name","Group_Code","Section_Name","Exam_Name","Subject_Name","Calculated_Grade")
        where="";params=[]
        if search.strip():
            where=" WHERE "+" OR ".join(f"CONVERT(nvarchar(4000),{quote(name)}) LIKE ?" for name in searchable)
            params=[f"%{search.strip()}%"]*len(searchable)
        with self.connect() as c:
            cur=c.cursor();total=cur.execute(f"SELECT COUNT_BIG(*) FROM {source}{where}",params).fetchval()
            cur.execute(f"SELECT * FROM {source}{where} ORDER BY Result_ID OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",params+[max(0,page-1)*page_size,page_size])
            return [d[0] for d in cur.description],cur.fetchall(),int(total)

    def roster_report(self, search: str = "", class_id: Any = None, group_id: Any = None,
                      section_id: Any = None, page: int = 1, page_size: int = PAGE_SIZE):
        where_parts=[];params=[]
        if class_id not in (None, ""):where_parts.append("Class_ID=?");params.append(class_id)
        if group_id not in (None, ""):where_parts.append("Academic_Group_ID=?");params.append(group_id)
        if section_id not in (None, ""):where_parts.append("Section_ID=?");params.append(section_id)
        if search.strip():
            fields=("Admission_Number","Roll_Number","Student_Name","Father_Name","Academic_Session","Class_Name","Academic_Group_Name","Section_Name")
            where_parts.append("("+" OR ".join(f"CONVERT(nvarchar(4000),[{name}]) LIKE ?" for name in fields)+")")
            params.extend([f"%{search.strip()}%"]*len(fields))
        where=(" WHERE "+" AND ".join(where_parts)) if where_parts else ""
        source="[school].[VW_CURRENT_STUDENT_ROSTER]"
        with self.connect() as c:
            cur=c.cursor();total=cur.execute(f"SELECT COUNT_BIG(*) FROM {source}{where}",params).fetchval()
            cur.execute(f"SELECT * FROM {source}{where} ORDER BY Class_Order,Academic_Group_Name,Section_Name,Roll_Number,Student_ID OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",params+[max(0,page-1)*page_size,page_size])
            return [d[0] for d in cur.description],cur.fetchall(),int(total)

    def result_report_all(self, search: str = ""):
        headers,_,total=self.result_report(search,1,1)
        rows=[]
        for page in range(1,max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)+1):
            _headers,page_rows,_total=self.result_report(search,page,PAGE_SIZE)
            rows.extend(page_rows)
        return headers,rows,total

    def fee_receipt(self, payment_id: Any) -> dict[str, Any]:
        with self.connect() as c:
            cur=c.cursor()
            row=cur.execute("""
                SELECT p.Payment_ID,p.Receipt_Number,p.Payment_Date,p.Amount_Paid,p.Payment_Method,
                       f.Fee_ID,f.Voucher_Number,f.Fee_Type,f.Amount,f.Discount_Amount,f.Due_Date,
                       s.Student_ID,CONCAT(s.First_Name,' ',s.Last_Name) Student_Name,s.Father_Name,
                       ay.Year_Name AS Academic_Session
                FROM [school].[PAYMENT] p
                JOIN [school].[FEE] f ON f.Fee_ID=p.Fee_ID
                JOIN [school].[STUDENT] s ON s.Student_ID=f.Student_ID
                JOIN [school].[ACADEMIC_YEAR] ay ON ay.Academic_Year_ID=f.Academic_Year_ID
                WHERE p.Payment_ID=?
            """,payment_id).fetchone()
            if row is None: raise RuntimeError("The selected payment no longer exists.")
            return dict(zip([d[0] for d in cur.description],row))

    def insert(self, table: Table, values: dict[str, Any]) -> Any:
        with self.connect() as c:
            cur = c.cursor()
            key = table.generated_key
            generated = None
            if key:
                # pyodbc already starts a transaction (autocommit=False). Avoid an
                # explicit nested BEGIN, which would leave @@TRANCOUNT above zero.
                cur.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                generated = cur.execute(f"SELECT COALESCE(MAX({quote(key.name)}),0)+1 FROM {table.qname} WITH (UPDLOCK,HOLDLOCK)").fetchval()
                values[key.name] = generated
            if table.name == "FEE" and "Voucher_Number" in values and not values.get("Voucher_Number"):
                from datetime import date
                values["Voucher_Number"] = f"VCH-{date.today():%Y%m}-{generated:06d}"
            if table.name == "PAYMENT" and "Receipt_Number" in values and not values.get("Receipt_Number"):
                from datetime import date
                values["Receipt_Number"] = f"RCP-{date.today():%Y%m%d}-{generated:06d}"
            cols = [col for col in table.columns if not col.identity and not col.computed and not (col.default_sql and values.get(col.name) is None)]
            names = ",".join(quote(col.name) for col in cols)
            marks = ",".join("?" for _ in cols)
            cur.execute(f"INSERT INTO {table.qname} ({names}) VALUES ({marks})", [values.get(col.name) for col in cols])
            c.commit()
            return generated

    def update(self, table: Table, values: dict[str, Any], original: dict[str, Any]) -> None:
        cols = [c for c in table.columns if not c.identity and not c.computed and not c.primary]
        if not cols:
            raise RuntimeError("This record has no editable non-key columns.")
        set_sql = ",".join(f"{quote(c.name)}=?" for c in cols)
        where = " AND ".join(f"{quote(c.name)}=?" for c in table.keys)
        with self.connect() as c:
            cur = c.cursor().execute(f"UPDATE {table.qname} SET {set_sql} WHERE {where}",
                                     [values.get(col.name) for col in cols] + [original[k.name] for k in table.keys])
            if cur.rowcount == 0: raise RuntimeError("Record no longer exists; refresh and try again.")
            c.commit()

    def delete(self, table: Table, original: dict[str, Any]) -> None:
        where = " AND ".join(f"{quote(k.name)}=?" for k in table.keys)
        with self.connect() as c:
            cur = c.cursor().execute(f"DELETE FROM {table.qname} WHERE {where}", [original[k.name] for k in table.keys])
            if cur.rowcount == 0: raise RuntimeError("Record no longer exists; refresh and try again.")
            c.commit()


class Manager(tk.Toplevel):
    def __init__(self, app: "App", table: Table, tables: dict[str, Table]):
        super().__init__(app)
        self.app, self.db, self.table, self.tables = app, app.db, table, tables
        self.title(self.display(table.name) + " Management")
        self.transient(app)
        self.grab_set()
        self.geometry("1240x820")
        self.minsize(1020, 680)
        self.configure(bg="#f5f5f5")
        self.original: dict[str, Any] | None = None
        self.inputs: dict[str, tuple[Column, tk.Widget, list[tuple[Any, str]]]] = {}
        self.page=1; self.total=0; self.search_term=""; self.sort_column=None; self.sort_desc=False
        self.class_filter: ttk.Combobox | None = None
        self.class_options: list[tuple[Any,str]]=[]
        self.section_options: list[tuple[Any,str,Any,Any]]=[]
        self._layout()
        self._load_lookups()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    @staticmethod
    def display(name: str) -> str:
        return {"ACADEMIC_YEAR":"Academic Sessions", "ATTENDANCE":"Student Attendance", "CLASS":"Classes", "CLASS_SUBJECT":"Class Subject Assignments", "DEPARTMENT":"Subject Groups", "ENROLLMENT":"Student Enrollments", "EXAMINATION":"Examinations", "FEE":"Student Fees", "GUARDIAN":"Parents and Guardians", "PAYMENT":"Fee Payments", "RESULT":"Student Results", "SECTION":"Sections", "STUDENT":"Students", "STUDENT_GUARDIAN":"Student Guardian Links", "SUBJECTS":"Subjects", "TEACHER":"Teachers", "ADMISSION":"Admissions", "STUDENT_DOCUMENT":"Student Documents", "PREVIOUS_ACADEMIC_RECORD":"Previous Academic Records", "STUDENT_TRANSFER":"Student Transfers", "TERM":"Terms", "EXAMINATION_SUBJECT":"Exam Subject Marks", "GRADE_SCALE":"Grading Scale", "FEE_CATEGORY":"Fee Categories", "STAFF":"School Staff", "TEACHER_ATTENDANCE":"Teacher Attendance", "STAFF_ATTENDANCE":"Staff Attendance", "TIMETABLE_SLOT":"Timetable", "SCHOOL_NOTICE":"School Notices", "SCHOOL_CALENDAR":"School Calendar"}.get(name, name.replace("_", " ").title())

    def _layout(self):
        self.columnconfigure(0, weight=1); self.rowconfigure(3, weight=1)
        header = ttk.Frame(self, padding=(12, 10)); header.grid(row=0, column=0, sticky="ew")
        ttk.Button(header, text="Back", command=self.destroy).pack(side="left")
        ttk.Label(header, text=self.display(self.table.name)+" Management", font=("Segoe UI", 15, "bold")).pack(side="left", padx=18)
        shell = ttk.Frame(self); shell.grid(row=1, column=0, sticky="ew", padx=12)
        shell.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(shell, height=225, bg="white", highlightthickness=1, highlightbackground="#aaa")
        self.canvas.grid(row=0, column=0, sticky="ew")
        scroll = ttk.Scrollbar(shell, orient="vertical", command=self.canvas.yview); scroll.grid(row=0,column=1,sticky="ns")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.form = ttk.Frame(self.canvas, padding=8); self.canvas_window = self.canvas.create_window((0,0),window=self.form,anchor="nw")
        self.form.bind("<Configure>",lambda _:self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",lambda e:self.canvas.itemconfigure(self.canvas_window,width=e.width))
        self._make_fields()
        actions = ttk.Frame(self, padding=(12,8)); actions.grid(row=2,column=0,sticky="ew")
        self.search = ttk.Entry(actions,width=28); self.search.pack(side="left",padx=(0,6)); self.search.insert(0,"")
        for label, command in [("Search",self.search_records),("View All",self.refresh),("Save New",self.save_new),("Update",self.update_record),("Delete",self.delete_record),("Clear",self.clear)]:
            button=ttk.Button(actions,text=label,command=command);button.pack(side="left",padx=3)
            if self.table.name=="CLASS" and label=="Save New":button.configure(state="disabled")
        if self.table.name=="PAYMENT":
            ttk.Button(actions,text="Save Receipt",command=self.save_receipt).pack(side="left",padx=3)
        self.prev_button=ttk.Button(actions,text="Previous",command=self.previous_page);self.prev_button.pack(side="left",padx=(12,3))
        self.page_label=ttk.Label(actions,text="Page 1 of 1");self.page_label.pack(side="left",padx=5)
        self.next_button=ttk.Button(actions,text="Next",command=self.next_page);self.next_button.pack(side="left",padx=3)
        gridframe=ttk.Frame(self,padding=(12,0,12,12)); gridframe.grid(row=3,column=0,sticky="nsew"); gridframe.rowconfigure(0,weight=1); gridframe.columnconfigure(0,weight=1)
        self.grid=ttk.Treeview(gridframe,show="headings",selectmode="browse"); self.grid.grid(row=0,column=0,sticky="nsew"); self.grid.bind("<<TreeviewSelect>>",self.selected)
        vs=ttk.Scrollbar(gridframe,orient="vertical",command=self.grid.yview); vs.grid(row=0,column=1,sticky="ns"); self.grid.configure(yscrollcommand=vs.set)
        hs=ttk.Scrollbar(gridframe,orient="horizontal",command=self.grid.xview); hs.grid(row=1,column=0,sticky="ew"); self.grid.configure(xscrollcommand=hs.set)
        self.status=ttk.Label(self,text="Ready",anchor="w",relief="sunken"); self.status.grid(row=4,column=0,sticky="ew")

    def _make_fields(self):
        columns=[c for c in self.table.columns if not c.computed]
        offset=0
        if self.table.name=="ENROLLMENT" and any(c.name=="Section_ID" for c in columns):
            self.class_options=self.db.lookups(self.tables["CLASS"],"Class_ID")
            cell=ttk.Frame(self.form,padding=4);cell.grid(row=0,column=0,sticky="ew",padx=4);self.form.columnconfigure(0,weight=1)
            ttk.Label(cell,text="Class Level *",width=23).pack(side="left",anchor="nw")
            self.class_filter=ttk.Combobox(cell,state="readonly",width=38,values=[label for _key,label in self.class_options]);self.class_filter.pack(side="left",fill="x",expand=True)
            self.class_filter.bind("<<ComboboxSelected>>",lambda _e:self._refresh_related_choices())
            offset=1
        for i,col in enumerate(columns):
            r,c=divmod(i,2);r+=offset; cell=ttk.Frame(self.form,padding=4); cell.grid(row=r,column=c,sticky="ew",padx=4); self.form.columnconfigure(c,weight=1)
            required=" *" if not col.nullable and not col.identity and self.table.generated_key!=col and not col.default_sql else ""
            ttk.Label(cell,text=col.name+required,width=23).pack(side="left",anchor="nw")
            options=[]
            if col.sql_type == "bit":
                widget=ttk.Combobox(cell,state="readonly",width=38);options=[(1,"Yes"),(0,"No")]
                if self.table.name in ("CLASS","SECTION") and col.name=="Is_Active":widget.set("Yes")
            elif col.name=="Academic_Group_ID":
                widget=ttk.Combobox(cell,state="readonly",width=38);options=[]
            elif col.name=="Section_ID" and self.table.name in ("ENROLLMENT","CLASS_SUBJECT"):
                widget=ttk.Combobox(cell,state="readonly",width=38);options=[]
            elif col.fk_table:
                widget=ttk.Combobox(cell,state="readonly",width=38); options=self.db.lookups(self.tables[col.fk_table],col.fk_column)
            else:
                widget=ttk.Entry(cell,width=40)
            widget.pack(side="left",fill="x",expand=True)
            self.inputs[col.name]=(col,widget,options)
            if col.name=="Class_ID" and isinstance(widget,ttk.Combobox):widget.bind("<<ComboboxSelected>>",lambda _e:self._refresh_related_choices())
            if col.name in ("Academic_Group_ID","Section_ID","Subject_ID") and isinstance(widget,ttk.Combobox):widget.bind("<<ComboboxSelected>>",lambda _e:self._refresh_related_choices())
        self._refresh_related_choices()
        key=self.table.generated_key
        if key:
            try:
                with self.db.connect() as c: next_key=c.cursor().execute(f"SELECT COALESCE(MAX({quote(key.name)}),0)+1 FROM {self.table.qname}").fetchval()
                w=self.inputs[key.name][1]; w.insert(0,str(next_key)); w.state(["readonly"])
            except Exception: pass

    def _load_lookups(self): pass

    def _selected_class_id(self):
        if self.class_filter is not None:
            label=self.class_filter.get()
            return next((key for key,text in self.class_options if text==label),None)
        field=self.inputs.get("Class_ID")
        if field and isinstance(field[1],ttk.Combobox):
            label=field[1].get()
            return next((key for key,text in field[2] if text==label),None)
        if self.table.name=="ENROLLMENT":
            section=self.inputs.get("Section_ID")
            if section and section[1].get():
                section_id=next((key for key,label in section[2] if label==section[1].get()),None)
                if section_id is not None:return self.db.class_for_section(section_id)
        return None

    def _refresh_related_choices(self,preferred_group: Any=None,preserve_section: Any=None,preferred_subject: Any=None):
        class_id=self._selected_class_id()
        group_field=self.inputs.get("Academic_Group_ID")
        group_id=None
        if group_field:
            col,widget,options=group_field
            old=preferred_group if preferred_group is not None else next((key for key,label in options if label==widget.get()),None)
            if old not in (None,""):
                try:old=int(old)
                except (TypeError,ValueError):pass
            new_options=self.db.group_choices(class_id,include_inactive=old is not None)
            if old is not None and not any(key==old for key,_label in new_options):
                new_options.extend(self.db.group_choices(class_id,include_inactive=True))
            options[:]=new_options;widget["values"]=[label for _key,label in options]
            match=next((label for key,label in options if str(key)==str(old)),None)
            if match is None:widget.set("")
            else:widget.set(match);group_id=old
        elif self.table.name=="ENROLLMENT":
            # Group is derived from the selected section for enrollment records.
            section_id=None
            section_field=self.inputs.get("Section_ID")
            if section_field:
                label=section_field[1].get()
                section_id=preserve_section if preserve_section is not None else next((key for key,text in section_field[2] if text==label),None)
            if section_id is not None:
                group_id=next((r[3] for r in self.db.section_choices(include_inactive=True) if str(r[0])==str(section_id)),None)
        section_field=self.inputs.get("Section_ID")
        if section_field and self.table.name in ("ENROLLMENT","CLASS_SUBJECT"):
            col,widget,options=section_field
            old=preserve_section if preserve_section is not None else next((key for key,label in options if label==widget.get()),None)
            if old not in (None,""):
                try:old=int(old)
                except (TypeError,ValueError):pass
            new_options=self.db.section_choices(class_id=class_id,group_id=group_id) if class_id is not None else []
            if old is not None and not any(item[0]==old for item in new_options):
                new_options.extend(item for item in self.db.section_choices(include_inactive=True) if item[0]==old)
            options[:]=[(key,label) for key,label,_cid,_gid in new_options]
            widget["values"]=[label for _key,label in options]
            match=next((label for key,label in options if str(key)==str(old)),None)
            widget.set(match or "")
        subject_field=self.inputs.get("Subject_ID")
        if subject_field and self.table.name in ("CLASS_SUBJECT","EXAMINATION_SUBJECT"):
            _col,widget,options=subject_field
            old=preferred_subject if preferred_subject is not None else next((key for key,label in options if label==widget.get()),None)
            if old not in (None,""):
                try:old=int(old)
                except (TypeError,ValueError):pass
            new_options=self.db.curriculum_subject_choices(class_id,group_id) if class_id is not None else []
            options[:]=new_options;widget["values"]=[label for _key,label in options]
            selected=next((label for key,label in options if str(key)==str(old)),None)
            widget.set(selected or "")
        teacher_field=self.inputs.get("Teacher_ID")
        if teacher_field and self.table.name=="CLASS_SUBJECT":
            _col,widget,options=teacher_field
            old=next((key for key,label in options if label==widget.get()),None)
            subject=next((key for key,label in subject_field[2] if label==subject_field[1].get()),None) if subject_field else None
            new_options=self.db.teachers_for_subject(subject)
            if old is not None and not any(key==old for key,_label in new_options):new_options.extend(item for item in self.db.lookups(self.tables["TEACHER"],"Teacher_ID") if item[0]==old)
            options[:]=new_options;widget["values"]=[label for _key,label in options]
            widget.set(next((label for key,label in options if key==old),""))

    def refresh(self): self.search.delete(0,"end");self.search_term="";self.page=1;self._query()
    def search_records(self): self.search_term=self.search.get().strip();self.page=1;self._query()
    def previous_page(self):
        if self.page>1:self.page-=1;self._query()
    def next_page(self):
        if self.page<max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE):self.page+=1;self._query()
    def sort_by(self,column):
        if self.sort_column==column:self.sort_desc=not self.sort_desc
        else:self.sort_column=column;self.sort_desc=False
        self.page=1;self._query()
    def _query(self):
        try:
            headers,rows,self.total=self.db.read(self.table,self.search_term,self.page,PAGE_SIZE,self.sort_column,self.sort_desc)
            self.grid.delete(*self.grid.get_children()); self.grid["columns"]=headers
            for name in headers: self.grid.heading(name,text=name,command=lambda col=name:self.sort_by(col)); self.grid.column(name,width=130,stretch=True)
            for row in rows: self.grid.insert("","end",values=["" if v is None else str(v) for v in row])
            pages=max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE)
            if self.page>pages:self.page=pages;return self._query()
            self.page_label.configure(text=f"Page {self.page} of {pages}  |  {self.total} total")
            self.prev_button.configure(state="normal" if self.page>1 else "disabled")
            self.next_button.configure(state="normal" if self.page<pages else "disabled")
            self.original=None; self.status.configure(text=f"Showing {len(rows)} of {self.total} record(s) — {PAGE_SIZE} per page")
        except Exception as e: messagebox.showerror("Database error",str(e),parent=self)

    def selected(self,_event=None):
        item=self.grid.focus()
        if not item:return
        vals=self.grid.item(item,"values"); headers=self.grid["columns"]; row=dict(zip(headers,vals))
        self.original={k.name:row[k.name] for k in self.table.keys}
        selected_class=row.get("Class_ID")
        selected_section=row.get("Section_ID")
        if selected_class in (None,"") and selected_section not in (None,""):
            selected_class=self.db.class_for_section(selected_section)
        if self.class_filter is not None:
            selected=next((item for item in self.class_options if str(item[0])==str(selected_class)),None)
            if selected:
                self.class_filter.set(selected[1])
        elif "Class_ID" in self.inputs and selected_class not in (None,""):
            class_widget=self.inputs["Class_ID"][1]
            class_label=next((label for key,label in self.inputs["Class_ID"][2] if str(key)==str(selected_class)),None)
            if class_label:class_widget.set(class_label)
        selected_group=row.get("Academic_Group_ID")
        self._refresh_related_choices(preferred_group=selected_group,preserve_section=selected_section,preferred_subject=row.get("Subject_ID"))
        for name,(col,w,opts) in self.inputs.items():
            value=row.get(name,"")
            if isinstance(w,ttk.Combobox):
                match=next((label for key,label in opts if (bool(key)==bool(value) if col.sql_type=="bit" else str(key)==str(value))),""); w.set(match)
            else:
                w.state(["!readonly"]); w.delete(0,"end"); w.insert(0,value)
                if self.table.generated_key==col:w.state(["readonly"])

    def values(self)->dict[str,Any]:
        result={}; errors=[]
        for name,(col,w,opts) in self.inputs.items():
            raw=w.get().strip()
            if col is None:
                continue
            if isinstance(w,ttk.Combobox):
                value=next((key for key,label in opts if label==raw),None)
            elif not raw and col.default_sql: value=None
            elif not raw and col.nullable: value=None
            elif col.sql_type in ("int","smallint","tinyint","bigint"): 
                try:value=int(raw)
                except ValueError:value=None;errors.append(f"{name} must be a whole number.")
            elif col.sql_type in ("decimal","numeric","money","smallmoney","float","real"):
                try:value=float(raw)
                except ValueError:value=None;errors.append(f"{name} must be numeric.")
            elif col.sql_type == "date":
                try:value=date.fromisoformat(raw) if raw else None
                except ValueError:value=None;errors.append(f"{name} must use YYYY-MM-DD.")
            elif col.sql_type in ("datetime","datetime2","smalldatetime","datetimeoffset"):
                try:value=datetime.fromisoformat(raw.replace("Z","+00:00")) if raw else None
                except ValueError:value=None;errors.append(f"{name} must use an ISO date and time, such as YYYY-MM-DD HH:MM:SS.")
            elif col.sql_type == "time":
                try:value=time_value.fromisoformat(raw) if raw else None
                except ValueError:value=None;errors.append(f"{name} must use HH:MM or HH:MM:SS.")
            else:value=raw
            if not col.nullable and (value is None or isinstance(value,str) and not value) and self.table.generated_key!=col and not col.default_sql:errors.append(f"{name} is required.")
            if raw and col.sql_type in ("varchar", "nvarchar", "char", "nchar") and col.length > 0:
                max_chars = col.length // 2 if col.sql_type in ("nvarchar", "nchar") else col.length
                if len(raw) > max_chars: errors.append(f"{name} must be {max_chars} characters or fewer.")
            integer_limits = {"tinyint":(0,255), "smallint":(-32768,32767), "int":(-2147483648,2147483647), "bigint":(-9223372036854775808,9223372036854775807)}
            if raw and col.sql_type in integer_limits and value is not None:
                low, high = integer_limits[col.sql_type]
                if not low <= value <= high: errors.append(f"{name} is outside the {col.sql_type} range.")
            if raw and col.sql_type in ("decimal", "numeric") and value is not None:
                whole, dot, fraction = raw.partition(".")
                if len(whole.lstrip("+-")) + len(fraction) > col.precision or (dot and len(fraction) > col.scale):
                    errors.append(f"{name} allows precision {col.precision} and scale {col.scale}.")
            if raw and "email" in name.lower() and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",raw):errors.append(f"{name} must be a valid email address.")
            if raw and "phone" in name.lower() and not re.fullmatch(r"[0-9+()\- ]{7,20}",raw):errors.append(f"{name} must contain 7 to 20 digits, spaces, or + ( ) - characters.")
            result[name]=value
        if errors:raise ValueError("\n".join(errors))
        return result

    def save_new(self):
        try:
            key=self.db.insert(self.table,self.values()); self.refresh(); self.clear()
            messagebox.showinfo("Saved",f"Record saved successfully{f' (ID {key})' if key is not None else ''}.",parent=self)
        except Exception as e: messagebox.showerror("Could not save record",str(e),parent=self)
    def update_record(self):
        if self.table.name=="CLASS":
            messagebox.showinfo("Fixed class list","The 13 APS class names and order are managed as a fixed school structure.",parent=self);return
        if self.original is None:messagebox.showinfo("Select a record","Select a row before updating.",parent=self);return
        try:self.db.update(self.table,self.values(),self.original);self.refresh();self.clear();messagebox.showinfo("Updated","Record updated successfully.",parent=self)
        except Exception as e:messagebox.showerror("Could not update record",str(e),parent=self)
    def delete_record(self):
        if self.table.name=="CLASS":
            messagebox.showinfo("Fixed class list","APS classes cannot be deleted from this screen.",parent=self);return
        if self.original is None:messagebox.showinfo("Select a record","Select a row before deleting.",parent=self);return
        if not messagebox.askyesno("Confirm delete",f"Delete selected record ({self.original})?",icon="warning",parent=self):return
        try:self.db.delete(self.table,self.original);self.refresh();self.clear();messagebox.showinfo("Deleted","Record deleted successfully.",parent=self)
        except Exception as e:messagebox.showerror("Could not delete record",str(e),parent=self)
    def save_receipt(self):
        if self.original is None:
            messagebox.showinfo("Select a payment","Select a payment row before saving its receipt.",parent=self);return
        try:
            data=self.db.fee_receipt(self.original["Payment_ID"])
            path=filedialog.asksaveasfilename(parent=self,defaultextension=".txt",filetypes=[("Text files","*.txt")],initialfile=f"{data.get('Receipt_Number') or 'FeeReceipt'}.txt")
            if not path:return
            lines=["SCHOOL MANAGEMENT SYSTEM — FEE PAYMENT RECEIPT",""]
            for label,key in [("Receipt Number","Receipt_Number"),("Payment ID","Payment_ID"),("Payment Date","Payment_Date"),("Student ID","Student_ID"),("Student Name","Student_Name"),("Father Name","Father_Name"),("Academic Session","Academic_Session"),("Fee Voucher","Voucher_Number"),("Fee Type","Fee_Type"),("Fee Amount","Amount"),("Discount","Discount_Amount"),("Due Date","Due_Date"),("Paid Amount","Amount_Paid"),("Payment Method","Payment_Method")]:
                lines.append(f"{label}: {data.get(key) if data.get(key) is not None else ''}")
            with open(path,"w",encoding="utf-8") as f:f.write("\n".join(lines)+"\n")
            messagebox.showinfo("Receipt saved",f"Receipt saved to {path}",parent=self)
        except Exception as e:messagebox.showerror("Receipt error",str(e),parent=self)
    def clear(self):
        self.original=None
        if self.class_filter is not None:self.class_filter.set("")
        if "Class_ID" in self.inputs and isinstance(self.inputs["Class_ID"][1],ttk.Combobox):self.inputs["Class_ID"][1].set("")
        self._refresh_related_choices()
        for name,(col,w,_opts) in self.inputs.items():
            if isinstance(w,ttk.Combobox):w.set("")
            else:
                readonly=self.table.generated_key==col
                if readonly:w.state(["!readonly"])
                w.delete(0,"end")
                if readonly:
                    try:
                        with self.db.connect() as c:v=c.cursor().execute(f"SELECT COALESCE(MAX({quote(col.name)}),0)+1 FROM {self.table.qname}").fetchval()
                        w.insert(0,str(v))
                    except Exception:pass
                    w.state(["readonly"])


class AcademicRosterReport(tk.Toplevel):
    def __init__(self,app:"App"):
        super().__init__(app);self.app=app;self.page=1;self.total=0;self.search_term=""
        self.title("Current Academic Roster");self.geometry("1280x760");self.minsize(940,580)
        self.rowconfigure(1,weight=1);self.columnconfigure(0,weight=1)
        bar=ttk.Frame(self,padding=12);bar.grid(row=0,column=0,sticky="ew")
        ttk.Label(bar,text="Current Academic Roster",font=("Segoe UI",15,"bold")).grid(row=0,column=0,columnspan=8,sticky="w",pady=(0,8))
        ttk.Label(bar,text="Class").grid(row=1,column=0,sticky="w");self.class_box=ttk.Combobox(bar,state="readonly",width=22);self.class_box.grid(row=1,column=1,padx=4)
        ttk.Label(bar,text="Academic group").grid(row=1,column=2,sticky="w");self.group_box=ttk.Combobox(bar,state="readonly",width=27);self.group_box.grid(row=1,column=3,padx=4)
        ttk.Label(bar,text="Section").grid(row=1,column=4,sticky="w");self.section_box=ttk.Combobox(bar,state="readonly",width=18);self.section_box.grid(row=1,column=5,padx=4)
        ttk.Label(bar,text="Search").grid(row=2,column=0,sticky="w",pady=(8,0));self.search_box=ttk.Entry(bar,width=28);self.search_box.grid(row=2,column=1,padx=4,pady=(8,0),sticky="w")
        ttk.Button(bar,text="Search",command=self.search).grid(row=2,column=2,pady=(8,0),sticky="w")
        ttk.Button(bar,text="Clear filters",command=self.clear_filters).grid(row=2,column=3,pady=(8,0),sticky="w")
        ttk.Button(bar,text="Back",command=self.destroy).grid(row=2,column=7,pady=(8,0),sticky="e")
        frame=ttk.Frame(self,padding=(12,0,12,8));frame.grid(row=1,column=0,sticky="nsew");frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        self.grid=ttk.Treeview(frame,show="headings");self.grid.grid(row=0,column=0,sticky="nsew")
        v=ttk.Scrollbar(frame,orient="vertical",command=self.grid.yview);v.grid(row=0,column=1,sticky="ns");self.grid.configure(yscrollcommand=v.set)
        h=ttk.Scrollbar(frame,orient="horizontal",command=self.grid.xview);h.grid(row=1,column=0,sticky="ew");self.grid.configure(xscrollcommand=h.set)
        foot=ttk.Frame(self,padding=(12,0,12,10));foot.grid(row=2,column=0,sticky="ew")
        self.status=ttk.Label(foot,text="Loading current roster");self.status.pack(side="left")
        self.prev=ttk.Button(foot,text="Previous",command=self.previous);self.prev.pack(side="right",padx=4)
        self.page_label=ttk.Label(foot,text="Page 1 of 1");self.page_label.pack(side="right",padx=8)
        self.next=ttk.Button(foot,text="Next",command=self.next_page);self.next.pack(side="right",padx=4)
        self.classes=self.app.db.lookups(self.app.table_lookup["CLASS"],"Class_ID")
        self.class_box["values"]=[label for _key,label in self.classes]
        self.class_box.bind("<<ComboboxSelected>>",lambda _e:self._class_changed())
        self.group_box.bind("<<ComboboxSelected>>",lambda _e:self._group_changed())
        for box in (self.section_box,):box.bind("<<ComboboxSelected>>",lambda _e:self.load(reset=True))
        self.search_box.bind("<Return>",lambda _e:self.search())
        self.groups=[];self.sections=[];self.transient(app);self.grab_set();self.load()
    def _class_id(self):return next((key for key,label in self.classes if label==self.class_box.get()),None)
    def _group_id(self):return next((key for key,label in self.groups if label==self.group_box.get()),None)
    def _section_id(self):return next((key for key,label in self.sections if label==self.section_box.get()),None)
    def _class_changed(self):
        class_id=self._class_id();self.groups=self.app.db.group_choices(class_id);self.group_box["values"]=[label for _key,label in self.groups];self.group_box.set("")
        self.sections=[];self.section_box["values"]=[];self.section_box.set("");self.load(reset=True)
    def _group_changed(self):
        options=self.app.db.section_choices(class_id=self._class_id(),group_id=self._group_id()) if self._class_id() is not None else []
        self.sections=[(r[0],r[1]) for r in options];self.section_box["values"]=[label for _key,label in self.sections];self.section_box.set("");self.load(reset=True)
    def load(self,reset=False):
        if reset:self.page=1
        try:
            headers,rows,self.total=self.app.db.roster_report(self.search_term,self._class_id(),self._group_id(),self._section_id(),self.page,PAGE_SIZE)
            pages=max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE)
            if self.page>pages:self.page=pages;return self.load()
            self.grid.delete(*self.grid.get_children());self.grid["columns"]=headers
            for name in headers:self.grid.heading(name,text=name);self.grid.column(name,width=135,stretch=True)
            for row in rows:self.grid.insert("","end",values=["" if val is None else str(val) for val in row])
            self.page_label.configure(text=f"Page {self.page} of {pages}  |  {self.total} students")
            self.prev.configure(state="normal" if self.page>1 else "disabled");self.next.configure(state="normal" if self.page<pages else "disabled")
            self.status.configure(text=f"Showing {len(rows)} current-session students; {PAGE_SIZE} per page")
        except Exception as e:messagebox.showerror("Roster report error",str(e),parent=self)
    def search(self):self.search_term=self.search_box.get().strip();self.load(reset=True)
    def clear_filters(self):
        self.class_box.set("");self.group_box.set("");self.section_box.set("");self.search_box.delete(0,"end");self.search_term="";self.groups=[];self.sections=[];self.group_box["values"]=[];self.section_box["values"]=[];self.load(reset=True)
    def previous(self):
        if self.page>1:self.page-=1;self.load()
    def next_page(self):
        if self.page<max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE):self.page+=1;self.load()


class ResultReports(tk.Toplevel):
    def __init__(self,app:"App"):
        super().__init__(app);self.app=app;self.title("Student Result Reports");self.geometry("1240x720");self.minsize(900,560)
        self.page=1;self.total=0;self.search_term=""
        self.rowconfigure(1,weight=1);self.columnconfigure(0,weight=1)
        header=ttk.Frame(self,padding=12);header.grid(row=0,column=0,sticky="ew")
        ttk.Label(header,text="Student Result Reports",font=("Segoe UI",15,"bold")).pack(side="left")
        self.find=ttk.Entry(header,width=32);self.find.pack(side="left",padx=(20,5))
        ttk.Button(header,text="Search",command=self.search).pack(side="left",padx=4)
        ttk.Button(header,text="View All",command=self.view_all).pack(side="left",padx=4)
        ttk.Button(header,text="Export CSV",command=self.export).pack(side="left",padx=(12,4))
        ttk.Button(header,text="Back",command=self.destroy).pack(side="right")
        frame=ttk.Frame(self,padding=(12,0,12,8));frame.grid(row=1,column=0,sticky="nsew");frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        self.grid=ttk.Treeview(frame,show="headings");self.grid.grid(row=0,column=0,sticky="nsew")
        v=ttk.Scrollbar(frame,orient="vertical",command=self.grid.yview);v.grid(row=0,column=1,sticky="ns");self.grid.configure(yscrollcommand=v.set)
        h=ttk.Scrollbar(frame,orient="horizontal",command=self.grid.xview);h.grid(row=1,column=0,sticky="ew");self.grid.configure(xscrollcommand=h.set)
        foot=ttk.Frame(self,padding=(12,0,12,10));foot.grid(row=2,column=0,sticky="ew")
        self.status=ttk.Label(foot,text="Ready");self.status.pack(side="left")
        self.prev=ttk.Button(foot,text="Previous",command=self.previous);self.prev.pack(side="right",padx=4)
        self.page_label=ttk.Label(foot,text="Page 1 of 1");self.page_label.pack(side="right",padx=8)
        self.next=ttk.Button(foot,text="Next",command=self.next_page);self.next.pack(side="right",padx=4)
        self.transient(app);self.grab_set();self.load()
    def load(self):
        try:
            headers,rows,self.total=self.app.db.result_report(self.search_term,self.page,PAGE_SIZE)
            pages=max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE)
            if self.page>pages:self.page=pages;return self.load()
            self.grid.delete(*self.grid.get_children());self.grid["columns"]=headers
            for name in headers:self.grid.heading(name,text=name);self.grid.column(name,width=135,stretch=True)
            for row in rows:self.grid.insert("","end",values=["" if value is None else str(value) for value in row])
            self.page_label.configure(text=f"Page {self.page} of {pages}  |  {self.total} results")
            self.prev.configure(state="normal" if self.page>1 else "disabled");self.next.configure(state="normal" if self.page<pages else "disabled")
            self.status.configure(text=f"Showing {len(rows)} results; {PAGE_SIZE} per page")
        except Exception as e:messagebox.showerror("Report error",str(e),parent=self)
    def search(self):self.search_term=self.find.get().strip();self.page=1;self.load()
    def view_all(self):self.find.delete(0,"end");self.search_term="";self.page=1;self.load()
    def previous(self):
        if self.page>1:self.page-=1;self.load()
    def next_page(self):
        if self.page<max(1,(self.total+PAGE_SIZE-1)//PAGE_SIZE):self.page+=1;self.load()
    def export(self):
        try:
            headers,rows,_=self.app.db.result_report_all(self.search_term)
            path=filedialog.asksaveasfilename(parent=self,defaultextension=".csv",filetypes=[("CSV files","*.csv")],initialfile="StudentResults.csv")
            if not path:return
            with open(path,"w",newline="",encoding="utf-8-sig") as f:
                writer=csv.writer(f);writer.writerow(headers);writer.writerows(rows)
            messagebox.showinfo("Export complete",f"Exported {len(rows)} result records.",parent=self)
        except Exception as e:messagebox.showerror("Export error",str(e),parent=self)


class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title("School Management System");self.geometry("1020x700");self.minsize(840,620);self.configure(bg="#f5f5f5")
        self.db=Database(); self.tables=[]; self.table_lookup={}
        style=ttk.Style(self); style.configure("Title.TLabel",font=("Segoe UI",18,"bold"),foreground="#233849");style.configure("Module.TButton",font=("Segoe UI",10),padding=16)
        root=ttk.Frame(self,padding=18);root.pack(fill="both",expand=True);root.rowconfigure(2,weight=1);root.columnconfigure(0,weight=1)
        head=ttk.Frame(root);head.grid(row=0,column=0,sticky="ew",pady=(0,12));head.columnconfigure(0,weight=1);ttk.Label(head,text="School Management System",style="Title.TLabel").grid(row=0,column=0,sticky="w");ttk.Button(head,text="Academic Roster",command=lambda:AcademicRosterReport(self)).grid(row=0,column=1,sticky="e",padx=4);ttk.Button(head,text="Result Reports",command=lambda:ResultReports(self)).grid(row=0,column=2,sticky="e");ttk.Label(head,text="Choose a module to view and manage existing records.").grid(row=1,column=0,columnspan=3,sticky="w",pady=(4,0))
        self.stats=ttk.Frame(root);self.stats.grid(row=1,column=0,sticky="ew",pady=(0,10))
        module_shell=ttk.Frame(root,relief="solid",borderwidth=1);module_shell.grid(row=2,column=0,sticky="nsew");module_shell.rowconfigure(0,weight=1);module_shell.columnconfigure(0,weight=1)
        self.module_canvas=tk.Canvas(module_shell,highlightthickness=0,bg="#f5f5f5");self.module_canvas.grid(row=0,column=0,sticky="nsew")
        module_scroll=ttk.Scrollbar(module_shell,orient="vertical",command=self.module_canvas.yview);module_scroll.grid(row=0,column=1,sticky="ns");self.module_canvas.configure(yscrollcommand=module_scroll.set)
        self.modules=ttk.Frame(self.module_canvas,padding=12);self.module_canvas_window=self.module_canvas.create_window((0,0),window=self.modules,anchor="nw")
        self.modules.bind("<Configure>",lambda _e:self.module_canvas.configure(scrollregion=self.module_canvas.bbox("all")))
        self.module_canvas.bind("<Configure>",lambda e:self.module_canvas.itemconfigure(self.module_canvas_window,width=e.width))
        self.status=ttk.Label(root,text="Checking database connection...",anchor="w");self.status.grid(row=3,column=0,sticky="ew",pady=(10,0))
        self.after(100, self.load_modules)
    def load_modules(self):
        try:
            info=self.db.test();self.tables,self.table_lookup=self.db.inspect()
            if not self.tables:raise RuntimeError(f"No tables found under [{self.db.schema}].")
            labels={t.name:Manager.display(t.name) for t in self.tables}
            counts=self.db.dashboard()
            for i,(label,key) in enumerate([("Students","Students"),("Teachers","Teachers"),("Staff","Staff"),("Classes","Classes"),("Sections","Sections"),("Subjects","Subjects"),("Present today","PresentToday"),("Fees outstanding","PendingFees")]):
                card=ttk.LabelFrame(self.stats,text=label,padding=(12,6));card.grid(row=i//4,column=i%4,sticky="ew",padx=3,pady=2);self.stats.columnconfigure(i%4,weight=1)
                value=counts[key];display=f"PKR {value:,.2f}" if key=="PendingFees" else f"{value:,}"
                ttk.Label(card,text=display,font=("Segoe UI",12,"bold")).pack(anchor="w")
            self.modules.columnconfigure((0,1,2,3),weight=1)
            for i,t in enumerate(self.tables):
                ttk.Button(self.modules,text=labels[t.name],style="Module.TButton",command=lambda table=t:Manager(self,table,self.table_lookup)).grid(row=i//4,column=i%4,sticky="ew",padx=8,pady=8)
            self.status.configure(text=f"Connected: {info}  |  {len(self.tables)} modules  |  Page size {PAGE_SIZE}",foreground="darkgreen")
        except Exception as e:
            self.status.configure(text="Database connection failed.",foreground="darkred")
            messagebox.showerror("Database connection",f"Check config.ini, SQL Server service, and installed ODBC driver.\n\n{e}",parent=self)


if __name__ == "__main__":
    try: App().mainloop()
    except Exception as exc: messagebox.showerror("Startup error",str(exc))
