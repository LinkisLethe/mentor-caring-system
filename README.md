# Mentor Caring System of C08: V12

Mentor Caring System (MCS) is a Flask web application for the SE/SDW course project. It supports student caring records, mentor allocation, appointments, messages, special cases, data import, and record export.

The implementation follows `SE_SDW_Project Long Description 2025-2026-2 V.1.2.docx`.

[View changelog](./CHANGELOG.md)

## Structure

The project keeps the required MVC and three-tier style inside the main folders:

- Boundary objects: `app/templates`
- Control objects: `app/controller`
- Entity objects: `app/models`
- Mappers: `app/models/mappers`
- Persistence: SQLAlchemy ORM through `db`

`workflow_controller.py` works as a workflow control object for actions that coordinate entities, records, messages, appointments, and database writes.

## Requirements

Recommended environment:

- Python 3.12
- Flask
- Flask-SQLAlchemy
- PyMySQL
- openpyxl
- python-docx
- python-dotenv

Install dependencies in `project_v12/`:

```bash
pip install -r requirements.txt
```

Optional virtual environment on Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Optional virtual environment on macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

Run these commands in `project_v12/`.

Windows:

```powershell
python seed_demo_users.py
python run.py
```

macOS/Linux:

```bash
python3 seed_demo_users.py
python3 run.py
```

Default URL:

```text
http://127.0.0.1:5001
```

Use another port if needed.

Windows:

```powershell
$env:PORT="5002"
python run.py
```

macOS/Linux:

```bash
PORT=5002 python3 run.py
```

## Demo Accounts

All default passwords are:

```text
pwd
```

| Role | Account |
| --- | --- |
| Administrator | `admin` |
| Faculty Consultant | `consultant1` |
| Mentor | `mentor1` |
| Mentor | `mentor5` |
| MCP Coordinator | `coord1` |
| Student | `9000000091` |
| Student | `9000000092` |
| Student | `9000000094` |
| Student | `9000000096` |
| Student | `9000000098` |
| Supporting Staff | `support1` |

Extra faculty member accounts for manual role assignment:

```text
fm_free1
fm_free2
fm_free3
fm_free4
```

## Import Files

Sample Excel files are stored in:

```text
import_files/
```

Recommended import order after seeding demo users:

1. Administrator imports `import_files/organization_appendix_a_seed_valid.xlsx`
2. Faculty Consultant imports `import_files/allocation_appendix_b_fst_valid_2026.xlsx`
3. Faculty Consultant imports `import_files/coordinators_appendix_c_fst_valid.xlsx`

## Environment

The app reads `.env` from `project_v12/.env`. SMTP settings are optional. If SMTP is not configured, the internal message inbox still works normally.

Common settings:

```dotenv
DB_MODE=sqlite
SMTP_HOST=smtp.example.com
SMTP_PORT=465
SMTP_USER=your_sender@qq.com
SMTP_PASSWORD=your_smtp_password
MAIL_FROM=your_sender@qq.com
SMTP_USE_TLS=false
SMTP_USE_SSL=true
SMTP_DELIVERY_DOMAIN=student.example.edu
MCS_STUDENT_EMAIL_DOMAIN=student.example.edu
```

SQLite demo database location:

```text
instance/mcs_demo.db
```

To reset demo data:

Windows:

```powershell
Remove-Item .\instance\mcs_demo.db
python seed_demo_users.py
```

macOS/Linux:

```bash
rm instance/mcs_demo.db
python3 seed_demo_users.py
```

## Tests

Compile check:

```bash
python -m compileall app run.py seed_demo_users.py
```

Unit tests:

```bash
python -m unittest discover -s tests
```

App factory check:

```bash
python -c "from app import create_app; app = create_app(); print('create_app ok')"
```

## Notes

- The system can run with SQLite demo mode for local testing.
- `.venv/`, `__pycache__/`, and generated database files should not be submitted.
- Uploaded Excel files and exported Word files are not kept as long-term business records.
