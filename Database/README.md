# Database export and restore

## What is included

`01_Database_Schema.sql` is a schema-only export generated from the existing SQL Server database configured for this application. The catalog inspection found 41 user tables, 3 views, 11 triggers, 41 primary keys, 51 foreign keys, 15 check constraints, 21 defaults, 10 unique constraints, and 19 additional unique indexes. There are no user-defined stored procedures or functions in the source database.

The script contains object definitions and dependencies. It does **not** contain table rows, production or student records, database users or logins, credentials, or `.bak` files. This is intentional: it preserves the actual schema without publishing potentially confidential data.

## Restore the schema into a new database

1. In SSMS, connect to your SQL Server instance and create a **new, empty** database named `SchoolManagementSystem` (or edit the `USE [SchoolManagementSystem]` line in the script and `database` setting in `config.ini` to use another new name).
2. Select that empty database in SSMS, open `01_Database_Schema.sql`, and execute the full script.
3. Review any SQL Server errors before continuing. Do not run this schema creation script against a populated database; its objects are not designed to overwrite existing objects.
4. Configure the app's `config.ini` for the same server/database and grant the Windows account running the application appropriate database permissions.

The script creates schemas `school` and `legacy` when absent. SQL Server 2019 or newer is recommended.

## Existing project scripts

`Documentation/APS_*.sql` and `Documentation/APS_AcademicGroups_*.py` document historical migrations applied to the live database. They are not a clean-install path and must not be run on top of this schema export. In particular, `APS_AcademicGroups_20261126.py` changes the schema and inserts explicitly fictional demo students and related records; run it only against a disposable copy after reviewing its effects.

`Documentation/Seed_Dummy_Data.py` is an optional sample-data utility for an already provisioned APS database. It is not a seed for an empty schema and may insert fictional demonstration records. Neither script is a source of actual production data. The public schema export intentionally contains no row data.

`Documentation/DatabaseAudit.sql` checks a populated APS database and is optional. Its roster and integrity expectations are not a clean-schema restore test.

## Object inventory

- 41 tables across `[school]` and `[legacy]`
- 3 views
- 11 table triggers
- 41 primary keys, 51 foreign keys, 15 check constraints, 21 defaults
- 10 unique constraints and 19 additional unique indexes
- 0 user-defined stored procedures and 0 user-defined functions

For the detailed generated DDL, including every column, default, relationship, index, view, and trigger, see `01_Database_Schema.sql`.
