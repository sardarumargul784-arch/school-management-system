# School Management System

A Windows desktop school-management application built with Python and Tkinter. It connects to SQL Server through `pyodbc`, discovers the configured schema at runtime, and provides database-backed management screens and reports.

## Features

- Schema-driven forms for the configured school database, including lookup fields, validation, search, sorting, and pagination.
- Dashboard, student roster, and result-report views.
- CSV result export and text payment-receipt export.
- Academic-group-aware class, section, curriculum, and enrollment choices.

## Technology

- Python 3.11 or newer
- Tkinter (included with standard Windows Python installations)
- `pyodbc` (see `requirements.txt`)
- Microsoft SQL Server 2019 or newer
- Microsoft ODBC Driver 18 for SQL Server

## Project layout

```text
app.py                         Application entry point
config.ini                     SQL Server connection settings (Windows authentication)
requirements.txt               Python dependencies
Database/
  01_Database_Schema.sql       Schema-only export of the actual SQL Server database
  README.md                    Database restore and export notes
Documentation/
  APS_*.sql                    Historical database migrations/reference scripts
  APS_AcademicGroups_*.py      Historical, guarded database migration
  DatabaseAnalysis.txt         Privacy-safe schema inventory (no row counts)
  DatabaseAudit.sql            Optional audit for a populated APS database
  Refresh_DatabaseAnalysis.py  Refreshes the metadata-only inventory
  Seed_Dummy_Data.py            Optional demo seeder for a pre-populated APS database
```

## Install and run

1. Install Python 3.11+, SQL Server 2019+ (or connect to an existing instance), and Microsoft ODBC Driver 18 for SQL Server.
2. Create and restore the database schema as described in [`Database/README.md`](Database/README.md). The exported script is for a **new, empty** database only.
3. Edit `config.ini`:

   ```ini
   [database]
   server = localhost\SQLEXPRESS
   database = SchoolManagementSystem
   schema = school
   driver = ODBC Driver 18 for SQL Server
   ```

   The application uses Windows integrated authentication. The Windows account running the app needs permission to connect to the database. Do not add passwords or credentials to this file.

4. From PowerShell in the project directory, create an environment and install dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

5. Start the application:

   ```powershell
   python app.py
   ```

The app reads `config.ini`; `SCHOOL_DB_SERVER`, `SCHOOL_DB_NAME`, `SCHOOL_DB_SCHEMA`, and `SCHOOL_DB_DRIVER` environment variables override the corresponding settings. Set at least `SCHOOL_DB_SERVER` and `SCHOOL_DB_NAME` to run without `config.ini`. `.env.example` documents these names but is not loaded automatically. For example, in PowerShell:

```powershell
$env:SCHOOL_DB_SERVER = 'localhost\SQLEXPRESS'
$env:SCHOOL_DB_NAME = 'SchoolManagementSystem'
$env:SCHOOL_DB_SCHEMA = 'school'
$env:SCHOOL_DB_DRIVER = 'ODBC Driver 18 for SQL Server'
python app.py
```

## Database and data privacy

`Database/01_Database_Schema.sql` was generated from the existing `SchoolManagementSystem` SQL Server catalog. It contains database structure only: tables, columns, keys, constraints, indexes, views, and triggers. The live database's records, database backups, server credentials, SQL logins, and database users are **not** included.

Consequently, a fresh restore starts with empty tables. The app can connect to that schema, but dashboards, lookups, and reports will not contain school data until the owner adds authorized records. The schema export contains no live rows, production/student records, credentials, or backups. Historical utilities in `Documentation/` do contain code and explicitly fictional values for demo records; they are not part of the schema export.

The scripts under `Documentation/APS_*.sql` and `APS_AcademicGroups_*.py` are historical migrations, not fresh-install scripts. `APS_AcademicGroups_20261126.py` changes the database schema and creates fictional student/demo records; `Seed_Dummy_Data.py` also inserts fictional records into selected empty tables. Do not run either utility against the original or production database, or against the exported schema. Review and test them only on a disposable database copy.

## Environment and configuration

The checked-in `config.ini` contains generic local connection settings and uses Windows authentication. Use the environment variables above to override the server, database, schema, and installed ODBC driver without editing the file. The application does not load `.env` files; configure process variables through your shell or operating system. Keep real credentials in secure local configuration; never commit `.env`, passwords, tokens, private keys, live database exports, receipts, or `.bak` files. Save generated receipts outside the repository. `.gitignore` excludes common local secrets, generated files, caches, exports, and SQL Server backups.

The connection currently enables encryption and sets `TrustServerCertificate=yes`, which skips SQL Server certificate validation. Use this only where the server/network is trusted; production deployments should require a valid server certificate and review the connection settings.

## Testing

No automated test suite is included. Check Python source syntax with:

```powershell
python -m compileall app.py Documentation
```

## Troubleshooting

- **`pyodbc is not installed`** — activate the virtual environment and run `python -m pip install -r requirements.txt`.
- **ODBC driver not found** — install Microsoft ODBC Driver 18 and ensure the `driver` value in `config.ini` matches its installed name.
- **Connection or login failure** — confirm the SQL Server service is running, `server` and `database` are correct, and your Windows account has database access.
- **Empty grids or lookup lists after schema restore** — expected for a schema-only database. Add authorized setup records or connect to a separately provisioned database.
- **`Seed_Dummy_Data.py` fails on a fresh restore** — it assumes the APS reference data and related records already exist; it does not initialize a blank database.

## Upload this project to your own GitHub account

After extracting the project, review `git status` and confirm no local data, backups, or secrets are present. Create an empty repository on your own GitHub account, then run:

```powershell
git init -b main
git add .
git commit -m "Add school management system"
git remote add origin https://github.com/<your-account>/<your-repository>.git
git push -u origin main
```

Do not upload real database backups or records to a public repository.
