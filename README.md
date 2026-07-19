# Mentor Caring System

[![Flask](https://img.shields.io/badge/Flask-Python%203.12-000000?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Validation](https://img.shields.io/github/actions/workflow/status/LinkisLethe/BNBU_MCS/validate.yml?branch=main&style=flat-square&label=validation)](https://github.com/LinkisLethe/BNBU_MCS/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-MIT-2ea44f?style=flat-square)](LICENSE)

[中文说明](README.zh-CN.md) · [Detailed changelog](CHANGELOG.md)

Mentor Caring System (MCS) is a Flask web application for structured student-support work. It brings organization setup, role assignment, mentor allocation, student records, appointments, communication, special cases, data import, and record export into one role-based system. This public version keeps the V12 application structure and operating instructions while replacing private accounts, school identifiers, credentials, databases, and submission-only files with safe examples.

## System scope and structure

### Main workflows

- Six role views cover administrators, faculty consultants, mentors, MCP coordinators, students, and supporting staff.
- Organization records model faculties, departments, majors, faculty members, consultants, coordinators, mentors, MCP groups, and student allocation.
- Student detail pages keep current and historical group, mentor, interview, and academic-year records.
- Mentors can search students, manage interview records, view group members, invite students to appointments, publish time slots, and follow confirmed appointments.
- Students can view mentor information, read and reply to permitted messages, accept appointment invitations, and book an available slot.
- Faculty consultants and coordinators can inspect scoped records, review special cases, communicate with permitted users, and export filtered data.
- Excel import validates organization and allocation data before database writes. Word and Excel exports are generated for download instead of being kept as long-term business files.
- Activity logs, permission checks, same-major rules, active-role checks, and query scoping are enforced in the application layer.

The full V2–V12 development record, including appointment, import, messaging, role, seed-data, navigation, and export changes, is preserved in [CHANGELOG.md](CHANGELOG.md).

### Application structure

The code follows MVC and three-tier conventions inside the main folders:

- Boundary objects and page rendering: `app/templates`
- Control objects and route coordination: `app/controller`
- Entity objects and database models: `app/models`
- Query, validation, serialization, and export mapping: `app/models/mappers`
- Access control, form validation, and timezone helpers: `app/utils`
- Persistence: Flask-SQLAlchemy through the shared `db` object
- Regression and rule coverage: `tests`

`app/controller/workflow_controller.py` coordinates operations that touch several entities, such as assignments, records, messages, appointments, and database writes. Import validation and query mapping remain outside templates so that role checks and data filtering can be tested directly.

## Installation and configuration

### Requirements

The recommended runtime is Python 3.12. Main dependencies include Flask, Flask-SQLAlchemy, PyMySQL, openpyxl, python-docx, and python-dotenv.

Install directly:

```bash
python -m pip install -r requirements.txt
```

Optional virtual environment on Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Optional virtual environment on macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

### Environment

The default configuration uses SQLite and does not require SMTP. Copy the example only when you need to change database or mail settings:

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

Common settings are shown below. Every value is a placeholder and must be replaced before non-local use.

```dotenv
DB_MODE=sqlite
SECRET_KEY=replace-with-a-random-secret
DATABASE_URL=mysql+pymysql://user:password@localhost:3306/mcs_demo?charset=utf8mb4
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
MAIL_FROM=
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_DELIVERY_DOMAIN=student.example.edu
MCS_STUDENT_EMAIL_DOMAIN=student.example.edu
MCS_STUDENT_ID_LENGTH=10
```

When SMTP is not configured, the internal message inbox still works. SQLite demo data is stored in `instance/mcs_demo.db`; the `instance/` directory and generated databases are ignored by Git.

### Run

Initialize demo data and start the application from the repository root.

Windows:

```powershell
python seed_demo_users.py
python run.py
```

macOS or Linux:

```bash
python3 seed_demo_users.py
python3 run.py
```

Open `http://127.0.0.1:5001`. To use another port:

```powershell
$env:PORT="5002"
python run.py
```

```bash
PORT=5002 python3 run.py
```

To rebuild the SQLite demo database, remove it and seed again:

```powershell
Remove-Item .\instance\mcs_demo.db
python seed_demo_users.py
```

```bash
rm instance/mcs_demo.db
python3 seed_demo_users.py
```

## Demo data and verification

### Demo accounts

All published accounts and student IDs are synthetic. The local demo password is `pwd` for every seeded account.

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

`fm_free1` through `fm_free4` are additional faculty-member accounts used for manual role-assignment checks. The seed keeps `mentor1` with an active group and historical record data, while `mentor5` remains available for mentor-change and allocation scenarios.

### Import and export checks

The private source workbooks are not published because they contain course and organization data. To exercise the same workflow with your own safe files, follow the original order:

1. An administrator imports organization data corresponding to Appendix A.
2. A faculty consultant imports mentor and student allocation data corresponding to Appendix B.
3. A faculty consultant imports coordinator assignments corresponding to Appendix C.

The import preview reports format, scope, major, group, and allocation conflicts before writing data. Export pages generate filtered Excel or Word downloads immediately; uploaded and exported files are not retained as long-term records.

### Tests

Run the same checks used by CI:

```bash
python -m compileall -q app run.py seed_demo_users.py
python -m unittest discover -s tests -q
python -c "from app import create_app; app = create_app(); print('create_app ok')"
```

The public suite contains 66 tests. Two private spreadsheet-fixture tests are explicitly skipped because their source workbooks are not published. Model, role, route, export, notification, seed, and workflow checks still run.

### Data handling and license

`.env`, SQLite databases, uploaded files, generated exports, private spreadsheets, `.venv/`, `__pycache__/`, and other caches are excluded from version control. The repository contains synthetic demonstration data and is not configured as a production deployment. Source code is available under the [MIT License](LICENSE).
