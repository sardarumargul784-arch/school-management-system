"""Refresh DatabaseAnalysis.txt using SQL Server catalog metadata only."""
from __future__ import annotations

import configparser
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
cfg = configparser.ConfigParser()
cfg.read(ROOT / "config.ini", encoding="utf-8")
database = cfg.get("database", "database")
connection_string = (
    f"DRIVER={{{cfg.get('database', 'driver')}}};"
    f"SERVER={cfg.get('database', 'server')};"
    f"DATABASE={database};"
    "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
)


def main() -> None:
    with pyodbc.connect(connection_string, timeout=20) as connection:
        counts = connection.cursor().execute(
            """
            SELECT
                (SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0),
                (SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped=0),
                (SELECT COUNT(*) FROM sys.triggers WHERE is_ms_shipped=0),
                (SELECT COUNT(*) FROM sys.key_constraints WHERE type='PK'),
                (SELECT COUNT(*) FROM sys.foreign_keys),
                (SELECT COUNT(*) FROM sys.check_constraints),
                (SELECT COUNT(*) FROM sys.default_constraints),
                (SELECT COUNT(*) FROM sys.key_constraints WHERE type='UQ'),
                (SELECT COUNT(*) FROM sys.indexes i
                 JOIN sys.tables t ON t.object_id=i.object_id
                 WHERE i.is_unique=1 AND i.is_primary_key=0 AND i.is_unique_constraint=0),
                (SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped=0),
                (SELECT COUNT(*) FROM sys.objects
                 WHERE type IN ('FN','IF','TF','FS','FT') AND is_ms_shipped=0)
            """
        ).fetchone()
        tables = connection.cursor().execute(
            """
            SELECT s.name,t.name
            FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id
            WHERE t.is_ms_shipped=0
            ORDER BY s.name,t.name
            """
        ).fetchall()
        views = connection.cursor().execute(
            """
            SELECT s.name,v.name
            FROM sys.views v JOIN sys.schemas s ON s.schema_id=v.schema_id
            WHERE v.is_ms_shipped=0
            ORDER BY s.name,v.name
            """
        ).fetchall()

    labels = (
        "Tables",
        "Views",
        "Table triggers",
        "Primary keys",
        "Foreign keys",
        "Check constraints",
        "Default constraints",
        "Unique constraints",
        "Additional unique indexes",
        "User-defined stored procedures",
        "User-defined functions",
    )
    lines = [
        "DATABASE SCHEMA INVENTORY",
        "Generated from the configured SQL Server catalog.",
        "",
        "This inventory reports schema metadata only. It intentionally omits server names,",
        "record counts, student or customer details, backup locations, and database contents.",
        "",
        f"Database: {database}",
        "",
        "USER OBJECT COUNTS",
    ]
    lines.extend(f"  {label}: {count}" for label, count in zip(labels, counts))
    lines += ["", "TABLES"]
    for schema, table in tables:
        lines.append(f"  [{schema}].[{table}]")
    lines += ["", "VIEWS"]
    for schema, view in views:
        lines.append(f"  [{schema}].[{view}]")
    lines += [
        "",
        "See Database/01_Database_Schema.sql for the complete schema-only DDL.",
        "No live table data was queried or exported.",
        "",
    ]
    target = ROOT / "Documentation" / "DatabaseAnalysis.txt"
    target.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote schema metadata to {target}.")


if __name__ == "__main__":
    main()
