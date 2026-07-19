"""Regression tests for the minimal Long Description and checklist rules."""

import os
import sys
import unittest
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask
from docx import Document
from openpyxl import Workbook
from werkzeug.exceptions import HTTPException

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app.models  # noqa: F401
from app import db
from app.controller.admin_controller import (
    _eligible_faculty_members_for_consultant_setup,
    _ensure_faculty_member_eligible_for_consultant_role,
)
from app.controller import (
    communication_controller,
    coordinator_controller,
    faculty_consultant_controller,
    mentor_controller,
    student_controller,
    supporting_staff_controller,
    word_export_controller,
)
from app.controller.auth_controller import _safe_next_url
from app.controller.excel_import_controller import (
    _generated_account,
    _get_or_create_user,
    _unique_account,
    import_allocation,
    import_coordinators,
    import_organization_structure,
    preview_organization_structure,
)
from app.controller.import_export_controller import import_export_bp
from app.controller.import_export_controller import _excel_from_request
from app.controller.auth_controller import auth_bp
from app.controller.main_controller import main_bp
from app.controller.notification_controller import notify_message_receiver
from app.controller.workflow_controller import (
    create_message,
    inform_appointment_venue,
    request_appointment,
    submit_special_case,
)
from app.models import (
    Appointment,
    Department,
    Faculty,
    FacultyConsultant,
    FacultyMember,
    InterviewRecord,
    LogActivity,
    Major,
    MCPCoordinator,
    MCPGroup,
    Mentor,
    Message,
    Student,
    TimeSlot,
    User,
)
from app.models.mappers.import_validation import validate_group_id
from seed_demo_users import seed_bootstrap_demo_data


VALID_EXCEL_ROOT = Path(ROOT) / "import_files"
EXCEL_FIXTURES_AVAILABLE = all(
    (VALID_EXCEL_ROOT / name).is_file()
    for name in (
        "organization_appendix_a_seed_valid.xlsx",
        "allocation_appendix_b_fst_valid_2026.xlsx",
        "coordinators_appendix_c_fst_valid.xlsx",
    )
)


def _table_text_lines(table):
    lines = []
    for row in table.rows:
        for cell in row.cells:
            lines.extend(_cell_text_lines(cell))
    return lines


def _cell_text_lines(cell):
    lines = [paragraph.text for paragraph in cell.paragraphs if paragraph.text.strip()]
    for table in cell.tables:
        lines.extend(_table_text_lines(table))
    return lines


def _document_text_lines(document):
    lines = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        lines.extend(_table_text_lines(table))
    return lines


def _all_tables(document):
    tables = []
    for table in document.tables:
        tables.extend(_nested_tables(table))
    return tables


def _all_paragraphs(document):
    paragraphs = list(document.paragraphs)
    for table in document.tables:
        paragraphs.extend(_paragraphs_in_table(table))
    return paragraphs


def _paragraphs_in_table(table):
    paragraphs = []
    for row in table.rows:
        for cell in row.cells:
            paragraphs.extend(cell.paragraphs)
            for nested in cell.tables:
                paragraphs.extend(_paragraphs_in_table(nested))
    return paragraphs


def _nested_tables(table):
    tables = [table]
    for row in table.rows:
        for cell in row.cells:
            for nested in cell.tables:
                tables.extend(_nested_tables(nested))
    return tables


def _has_table_borders(table):
    return table._tbl.tblPr.first_child_found_in("w:tblBorders") is not None


def _paragraph_has_property(paragraph, property_name):
    p_pr = paragraph._p.pPr
    return p_pr is not None and p_pr.first_child_found_in(f"w:{property_name}") is not None


def _row_cannot_split(row):
    return "w:cantSplit" in row._tr.xml


class LoginSecurityRuleTest(unittest.TestCase):
    def test_safe_next_allows_internal_path(self):
        self.assertEqual(_safe_next_url("/mentor/students/search"), "/mentor/students/search")

    def test_safe_next_rejects_external_url(self):
        self.assertIsNone(_safe_next_url("https://example.com/phish"))
        self.assertIsNone(_safe_next_url("//example.com/phish"))
        self.assertIsNone(_safe_next_url("mentor/students/search"))


class ImportExportRuleTest(unittest.TestCase):
    def test_group_id_accepts_appendix_b_academic_year_range(self):
        self.assertEqual(
            validate_group_id("2025-2026- Y2", "2026"),
            "2025-2026-Y2",
        )

    def test_group_id_rejects_old_single_year_format(self):
        with self.assertRaisesRegex(ValueError, "AcademicYear-Year"):
            validate_group_id("2026-T1", "2026")

    def test_group_id_rejects_mismatched_academic_year(self):
        with self.assertRaisesRegex(ValueError, "conflicts"):
            validate_group_id("2024-2025-Y2", "2026")

    def test_excel_request_returns_stream_without_saving_source_file(self):
        app = Flask(__name__)
        app.config["ALLOWED_EXCEL_EXTENSIONS"] = {"xlsx"}
        payload = {
            "file": (
                BytesIO(b"not parsed here"),
                "allocation_valid_2026.xlsx",
            )
        }

        with app.test_request_context(
            "/faculty-consultant/import/allocation",
            method="POST",
            data=payload,
            content_type="multipart/form-data",
        ):
            stream, filename = _excel_from_request()

        self.assertEqual(filename, "allocation_valid_2026.xlsx")
        self.assertTrue(hasattr(stream, "read"))

    def test_organization_preview_skips_blank_rows(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Faculty", "Department", "Major"])
        sheet.append(["FST", "DCS", "CST"])
        sheet.append([None, None, None])
        sheet.append(["FHSS", "DCOM", "MCOM"])
        stream = BytesIO()
        workbook.save(stream)
        stream.seek(0)

        _columns, rows, result = preview_organization_structure(stream)

        self.assertFalse(result.has_errors)
        self.assertEqual([row["row_number"] for row in rows], [2, 4])

    @patch("app.controller.word_export_controller.records_for_student_export")
    def test_word_export_builds_download_content_without_temp_file_path(self, records_for_student_export):
        faculty = SimpleNamespace(name="FST")
        department = SimpleNamespace(name="DCS", faculty=faculty)
        major = SimpleNamespace(name="CST", department=department)
        student = SimpleNamespace(name="Demo Student")
        record = SimpleNamespace(
            interview_datetime=datetime(2026, 5, 1, 9, 0),
            problem_statement="Study difficulty.",
            interview_summary="Discussed study plan.",
            followup_actions="Review next week.",
        )
        records_for_student_export.return_value = [record]

        result = word_export_controller._build_word_file(
            major=major,
            students=[student],
            academic_years=["2026"],
        )

        self.assertTrue(result["file_name"].endswith(".docx"))
        self.assertGreater(len(result["content"]), 0)
        self.assertNotIn("content_text", result)
        self.assertNotIn("path", result)
        exported = Document(BytesIO(result["content"]))
        lines = _document_text_lines(exported)
        self.assertIn("Faculty: FST", lines)
        self.assertIn("Department: DCS    Major: CST", lines)
        self.assertIn("Student Name: Demo Student", lines)
        self.assertIn("Interview record: 5/1/2026", lines)
        self.assertIn("Problem statements:", lines)
        self.assertIn("Study difficulty.", lines)
        self.assertIn("Interview summary:", lines)
        self.assertIn("Discussed study plan.", lines)
        self.assertIn("Follow-up actions:", lines)
        self.assertIn("Review next week.", lines)
        tables = _all_tables(exported)
        self.assertGreaterEqual(len(tables), 2)
        self.assertTrue(_has_table_borders(tables[0]))
        self.assertTrue(
            any(
                len(table.rows) == 1
                and len(table.rows[0].cells) == 1
                and "Problem statements:" in _table_text_lines(table)
                and _has_table_borders(table)
                for table in tables
            )
        )
        paragraphs = _all_paragraphs(exported)
        student_line = next(p for p in paragraphs if p.text == "Student Name: Demo Student")
        record_line = next(p for p in paragraphs if p.text == "Interview record: 5/1/2026")
        self.assertTrue(_paragraph_has_property(student_line, "keepNext"))
        self.assertTrue(_paragraph_has_property(record_line, "keepNext"))
        record_container = next(
            table
            for table in tables
            if len(table.rows) == 1
            and len(table.rows[0].cells) == 1
            and "Student Name: Demo Student" in _table_text_lines(table)
            and "Interview record: 5/1/2026" in _table_text_lines(table)
        )
        self.assertTrue(_row_cannot_split(record_container.rows[0]))
        problem_table = next(
            table
            for table in tables
            if len(table.rows) == 1
            and len(table.rows[0].cells) == 1
            and "Problem statements:" in _table_text_lines(table)
        )
        self.assertTrue(_row_cannot_split(problem_table.rows[0]))

    @patch("app.controller.word_export_controller.records_for_student_export")
    def test_word_export_repeats_student_name_for_each_record(self, records_for_student_export):
        faculty = SimpleNamespace(name="FST")
        department = SimpleNamespace(name="DCS", faculty=faculty)
        major = SimpleNamespace(name="CST", department=department)
        student = SimpleNamespace(name="Demo Student")
        records_for_student_export.return_value = [
            SimpleNamespace(
                interview_datetime=datetime(2026, 5, 14, 9, 0),
                problem_statement="First issue.",
                interview_summary="First summary.",
                followup_actions="First follow-up.",
            ),
            SimpleNamespace(
                interview_datetime=datetime(2026, 5, 20, 10, 0),
                problem_statement="Second issue.",
                interview_summary="Second summary.",
                followup_actions="Second follow-up.",
            ),
        ]

        result = word_export_controller._build_word_file(
            major=major,
            students=[student],
            academic_years=["2026"],
        )

        exported = Document(BytesIO(result["content"]))
        lines = _document_text_lines(exported)
        self.assertEqual(lines.count("Student Name: Demo Student"), 2)
        self.assertIn("Interview record: 5/14/2026", lines)
        self.assertIn("Interview record: 5/20/2026", lines)
        paragraphs = _all_paragraphs(exported)
        student_lines = [p for p in paragraphs if p.text == "Student Name: Demo Student"]
        record_lines = [
            p
            for p in paragraphs
            if p.text in {"Interview record: 5/14/2026", "Interview record: 5/20/2026"}
        ]
        self.assertEqual(len(student_lines), 2)
        self.assertEqual(len(record_lines), 2)
        self.assertTrue(all(_paragraph_has_property(p, "keepNext") for p in student_lines))
        self.assertTrue(all(_paragraph_has_property(p, "keepNext") for p in record_lines))


class BootstrapDemoSeedRuleTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            SECRET_KEY="test-secret",
            STUDENT_EMAIL_DOMAIN="student.example.edu",
            STUDENT_ID_LENGTH=10,
        )
        self.app.register_blueprint(main_bp)
        self.app.register_blueprint(auth_bp)
        self.app.register_blueprint(communication_controller.communication_bp)
        self.app.register_blueprint(faculty_consultant_controller.faculty_consultant_bp)
        self.app.register_blueprint(mentor_controller.mentor_bp)
        self.app.register_blueprint(student_controller.student_bp)
        self.app.register_blueprint(coordinator_controller.coordinator_bp)
        self.app.register_blueprint(supporting_staff_controller.supporting_staff_bp)
        self.app.register_blueprint(import_export_bp)
        db.init_app(self.app)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _consultant(self):
        return (
            FacultyConsultant.query.join(FacultyMember)
            .join(User)
            .filter(User.account == "consultant1")
            .first()
        )

    def _login_faculty_consultant(self, client):
        consultant_user = User.query.filter_by(account="consultant1").first()
        with client.session_transaction() as session:
            session["user_id"] = consultant_user.id
            session["roles"] = ["faculty_consultant"]

    def _login_mentor(self, client):
        mentor_user = User.query.filter_by(account="mentor1").first()
        with client.session_transaction() as session:
            session["user_id"] = mentor_user.id
            session["roles"] = ["mentor"]

    def _login_coordinator(self, client):
        coordinator_user = User.query.filter_by(account="coord1").first()
        with client.session_transaction() as session:
            session["user_id"] = coordinator_user.id
            session["roles"] = ["coordinator"]

    def _login_student(self, client, account="9000000091"):
        student_user = User.query.filter_by(account=account).first()
        with client.session_transaction() as session:
            session["user_id"] = student_user.id
            session["roles"] = ["student"]

    def _create_invited_mentor_slot(
        self,
        student_account="9000000091",
        content="Please choose one of my available appointment slots.",
        start_time=datetime(2026, 6, 1, 9, 0),
    ):
        mentor_user = User.query.filter_by(account="mentor1").first()
        mentor = mentor_user.faculty_member_profile.mentor_profile
        student_user = User.query.filter_by(account=student_account).first()
        create_message(
            mentor_user,
            student_user,
            content,
            message_type=Message.TYPE_APPOINTMENT_INVITATION,
        )
        slot = TimeSlot(
            mentor=mentor,
            faculty_member=mentor.faculty_member,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=30),
        )
        db.session.add(slot)
        db.session.commit()
        return mentor_user, student_user, slot

    def test_seed_bootstrap_contains_only_minimal_demo_data(self):
        seed_bootstrap_demo_data()

        self.assertEqual(
            {faculty.faculty_code for faculty in Faculty.query.filter_by(status="active").all()},
            {"FST", "FHSS", "FSM", "DCC"},
        )
        self.assertEqual(self._consultant().faculty.faculty_code, "FST")
        self.assertEqual(
            {
                member.user.account
                for member in FacultyMember.query.filter_by(status="active").all()
            },
            {"consultant1", "fm_free1", "fm_free2", "fm_free3", "fm_free4", "mentor1", "mentor5", "coord1"},
        )
        self.assertEqual(
            {department.name for department in Department.query.filter_by(status="active").all()},
            {"DCS", "DCOM"},
        )
        self.assertEqual(
            {major.name for major in Major.query.filter_by(status="active").all()},
            {"CST", "AI", "MCOM"},
        )
        self.assertEqual(
            {
                mentor.faculty_member.user.account
                for mentor in Mentor.query.filter_by(status="active").all()
            },
            {"mentor1", "mentor5"},
        )
        self.assertEqual(
            {student.student_id for student in Student.query.filter_by(status="active").all()},
            {"9000000091", "9000000092", "9000000094", "9000000096", "9000000098"},
        )
        self.assertEqual(
            {group.group_code for group in MCPGroup.query.filter_by(status="active").all()},
            {"2025-2026-Y1"},
        )
        self.assertEqual(MCPCoordinator.query.filter_by(status="active").count(), 1)
        self.assertEqual(InterviewRecord.query.filter_by(status="active").count(), 3)
        self.assertEqual(LogActivity.query.filter_by(status="active").count(), 2)
        self.assertEqual(
            Student.query.get("9000000091").get_current_group(academic_year="2026").group_code,
            "2025-2026-Y1",
        )
        self.assertEqual(Student.query.get("9000000091").email, "9000000091@student.example.edu")
        self.assertEqual(Student.query.get("9000000092").email, "9000000092@example.edu")
        self.assertEqual(Student.query.get("9000000094").email, "9000000094@example.edu")
        self.assertEqual(Student.query.get("9000000096").email, "9000000096@example.edu")
        self.assertEqual(Student.query.get("9000000098").email, "9000000098@example.edu")
        self.assertIsNone(Student.query.get("9000000098").get_current_group(academic_year="2026"))
        self.assertIsNotNone(User.query.filter_by(account="mentor1").first())
        self.assertIsNotNone(User.query.filter_by(account="coord1").first())
        self.assertEqual(
            MCPCoordinator.query.filter_by(status="active").first().faculty_member.user.account,
            "coord1",
        )

    def test_seed_bootstrap_restores_student_reference_lists(self):
        seed_bootstrap_demo_data()

        consultant_user = User.query.filter_by(account="consultant1").first()
        with self.app.test_request_context("/"):
            supporting_rows = supporting_staff_controller._student_reference_rows()
            consultant_rows = faculty_consultant_controller._student_reference_rows(consultant_user)

        self.assertEqual(len(supporting_rows), 5)
        self.assertEqual(
            {row["student_id"] for row in supporting_rows},
            {"9000000091", "9000000092", "9000000094", "9000000096", "9000000098"},
        )
        self.assertEqual(len(consultant_rows), 4)
        self.assertEqual(
            {row["student_id"] for row in consultant_rows},
            {"9000000091", "9000000092", "9000000094", "9000000098"},
        )

    def test_mentor_search_page_keeps_reference_list_without_group_members_entry(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/students/search")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Current group student reference", html)
        self.assertNotIn("View all group members", html)
        self.assertNotIn("Group #", html)

    def test_mentor_search_redirects_single_match_to_student_detail(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/students/search?student_id=9000000091")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/mentor/students/9000000091"))

    def test_mentor_student_detail_keeps_edit_records_link(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/students/9000000091")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Edit Interview Records", html)
        self.assertIn("/mentor/students/9000000091/records", html)

    def test_mentor_student_detail_shows_previous_mentor_records_without_edit_access(self):
        seed_bootstrap_demo_data()
        student = Student.query.get("9000000091")
        previous_mentor = (
            User.query.filter_by(account="mentor5")
            .first()
            .faculty_member_profile
            .mentor_profile
        )
        record = InterviewRecord(
            student=student,
            mentor=previous_mentor,
            mcp_group=student.get_current_group(),
            interview_datetime=datetime(2026, 5, 30, 9, 0),
            problem_statement="Previous mentor problem.",
            interview_summary="Previous mentor summary.",
            followup_actions="Previous mentor follow-up.",
        )
        db.session.add(record)
        db.session.commit()

        client = self.app.test_client()
        self._login_mentor(client)

        detail_response = client.get("/mentor/students/9000000091")
        self.assertEqual(detail_response.status_code, 200)
        detail_html = detail_response.get_data(as_text=True)
        self.assertIn("Previous mentor problem.", detail_html)

        records_response = client.get("/mentor/students/9000000091/records")
        self.assertEqual(records_response.status_code, 200)
        records_html = records_response.get_data(as_text=True)
        self.assertNotIn("Previous mentor problem.", records_html)

    def test_mentor_search_empty_student_id_shows_warning_without_group_member_list(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/students/search?student_id=")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("No records found. Please change the search keywords and try again.", html)
        self.assertNotIn("View all group members", html)
        self.assertNotIn("Group #", html)

    def test_mentor_group_member_routes_are_removed(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        list_response = client.get("/mentor/groups/members")
        detail_response = client.get("/mentor/groups/1/members")

        self.assertEqual(list_response.status_code, 404)
        self.assertEqual(detail_response.status_code, 404)

    def test_faculty_consultant_group_members_page_still_works(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_faculty_consultant(client)
        group = MCPGroup.query.filter_by(group_code="2025-2026-Y1").first()

        response = client.get(f"/faculty-consultant/groups/{group.id}/members")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("View Student Info", html)
        self.assertIn("Back to Mentor Search", html)

    def test_faculty_consultant_readonly_records_use_card_layout(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_faculty_consultant(client)

        response = client.get("/faculty-consultant/students/9000000091/records")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Record ID #1", html)
        self.assertIn("Problem", html)
        self.assertNotIn("<th>ID</th>", html)
        self.assertNotIn("Add Record", html)
        self.assertNotIn("Modify", html)
        self.assertNotIn("Delete", html)

    def test_faculty_log_reference_rows_link_to_logs_page(self):
        seed_bootstrap_demo_data()

        consultant_user = User.query.filter_by(account="consultant1").first()
        with self.app.test_request_context("/faculty-consultant/logs"):
            rows = faculty_consultant_controller._student_log_reference_rows(consultant_user)

        row = next(item for item in rows if item["student_id"] == "9000000091")
        self.assertEqual(
            row["reference_url"],
            "/faculty-consultant/logs?student_id=9000000091",
        )

    def test_seed_bootstrap_keeps_one_available_mentor_without_group(self):
        seed_bootstrap_demo_data()

        mentor = Mentor.query.join(FacultyMember).join(User).filter(User.account == "mentor5").first()

        self.assertIsNotNone(mentor)
        self.assertEqual(mentor.faculty_member.user.account, "mentor5")
        self.assertEqual(mentor.major.name, "CST")
        self.assertEqual(mentor.get_active_groups(), [])

    def test_seed_bootstrap_adds_demo_records_and_logs(self):
        seed_bootstrap_demo_data()

        student_9000000091 = Student.query.get("9000000091")
        student_9000000094 = Student.query.get("9000000094")

        self.assertEqual(
            len([record for record in student_9000000091.interview_records if record.is_active]),
            1,
        )
        self.assertEqual(
            len([log for log in student_9000000091.log_activities if log.is_active]),
            2,
        )
        self.assertEqual(
            len([record for record in student_9000000094.interview_records if record.is_active]),
            2,
        )
        self.assertEqual(
            student_9000000094.get_current_group(academic_year="2026").group_code,
            "2025-2026-Y1",
        )

    def test_coordinator_import_page_contains_back_link_to_setup(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_faculty_consultant(client)

        response = client.get("/faculty-consultant/import/coordinators")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Coordinator Setup", html)
        self.assertIn("/faculty-consultant/coordinators/manage", html)

    @patch("app.controller.import_export_controller._record_import_result")
    @patch("app.controller.import_export_controller.import_coordinators")
    @patch("app.controller.import_export_controller._excel_from_confirmed_preview")
    def test_coordinator_import_confirm_result_returns_to_setup(
        self,
        mocked_excel_from_preview,
        mocked_import_coordinators,
        mocked_record_import_result,
    ):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_faculty_consultant(client)
        mocked_excel_from_preview.return_value = (BytesIO(b"demo"), "coordinators.xlsx")
        mocked_import_coordinators.return_value = SimpleNamespace(
            title="Coordinator Import Result",
            created=1,
            updated=0,
            reused=0,
            skipped=0,
            errors=[],
            warnings=[],
            has_errors=False,
        )

        response = client.post(
            "/faculty-consultant/import/coordinators",
            data={"action": "confirm", "source_name": "coordinators.xlsx", "file_data": "ZGVtbw=="},
        )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Coordinator Setup", html)
        self.assertIn("/faculty-consultant/coordinators/manage", html)
        self.assertNotIn("Back to Import Page", html)
        mocked_record_import_result.assert_called_once()

    def test_import_result_default_back_label_stays_unchanged(self):
        with self.app.test_request_context("/"):
            html = self.app.jinja_env.get_template("import_result.html").render(
                result=SimpleNamespace(
                    title="Import Result",
                    created=0,
                    updated=0,
                    reused=0,
                    skipped=0,
                    errors=[],
                    warnings=[],
                ),
                back_url="/admin/import/organization",
            )

        self.assertIn("Back to Import Page", html)

    def test_student_detail_back_context_returns_group_members_when_opened_from_mentor_group(self):
        with self.app.test_request_context(
            "/faculty-consultant/students/9000000091?origin=mentor_group&group_id=7&keyword=Demo%20Mentor"
        ):
            back_url, back_label, back_query = faculty_consultant_controller._student_detail_back_context()

        self.assertEqual(
            back_url,
            "/faculty-consultant/groups/7/members?keyword=Demo+Mentor",
        )
        self.assertEqual(back_label, "Back to Group Members")
        self.assertEqual(
            back_query,
            {"origin": "mentor_group", "group_id": "7", "keyword": "Demo Mentor"},
        )

    def test_student_detail_back_context_returns_logs_page_when_opened_from_logs(self):
        with self.app.test_request_context("/faculty-consultant/students/9000000091?origin=logs"):
            from flask import request

            request.view_args = {"student_id": "9000000091"}
            back_url, back_label, back_query = faculty_consultant_controller._student_detail_back_context()

        self.assertEqual(back_url, "/faculty-consultant/logs?student_id=9000000091")
        self.assertEqual(back_label, "Back to View Log Information")
        self.assertEqual(
            back_query,
            {"origin": "logs", "student_id": "9000000091"},
        )

    @unittest.skipUnless(EXCEL_FIXTURES_AVAILABLE, "private spreadsheet fixtures are not included")
    def test_import_flow_builds_demo_data_from_bootstrap_seed(self):
        seed_bootstrap_demo_data()

        organization_result = import_organization_structure(
            VALID_EXCEL_ROOT / "organization_appendix_a_seed_valid.xlsx"
        )
        self.assertFalse(organization_result.has_errors)
        self.assertGreater(organization_result.created, 0)
        self.assertEqual(
            {department.name for department in Department.query.filter_by(status="active").all()},
            {"DCS", "DMS", "DSDS", "DCOM"},
        )
        self.assertEqual(
            {major.name for major in Major.query.filter_by(status="active").all()},
            {"CST", "AI", "AM", "FM", "STAT", "DS", "MCOM"},
        )

        allocation_result = import_allocation(
            VALID_EXCEL_ROOT / "allocation_appendix_b_fst_valid_2026.xlsx",
            self._consultant(),
            "2026",
        )
        self.assertFalse(allocation_result.has_errors)
        self.assertEqual(
            {
                mentor.faculty_member.user.account
                for mentor in Mentor.query.filter_by(status="active").all()
            },
            {"mentor1", "mentor2", "mentor5", "mentor7", "mentor8", "mentor9", "mentor10", "mentor11"},
        )
        self.assertEqual(
            {student.student_id for student in Student.query.filter_by(status="active").all()},
            {
                "9000000091",
                "9000000092",
                "9000000094",
                "9000000096",
                "9000000098",
                "9000000100",
                "9000000101",
                "9000000102",
                "9000000103",
                "9000000104",
                "9000000105",
                "9000000106",
                "9000000107",
                "9000000108",
                "9000000109",
            },
        )
        self.assertEqual(
            {group.group_code for group in MCPGroup.query.filter_by(status="active").all()},
            {"2025-2026-Y1", "2025-2026-Y2", "2025-2026-Y3", "2025-2026-Y4", "2025-2026-Y5", "2025-2026-Y6", "2025-2026-Y7"},
        )
        self.assertEqual(
            Student.query.get("9000000091").get_current_group(academic_year="2026").group_code,
            "2025-2026-Y1",
        )
        self.assertEqual(
            Student.query.get("9000000092").get_current_group(academic_year="2026").group_code,
            "2025-2026-Y1",
        )
        self.assertEqual(Student.query.get("9000000092").email, "9000000092@example.edu")

        coordinator_result = import_coordinators(
            VALID_EXCEL_ROOT / "coordinators_appendix_c_fst_valid.xlsx",
            self._consultant(),
        )
        self.assertFalse(coordinator_result.has_errors)
        self.assertEqual(
            {
                coordinator.faculty_member.user.account
                for coordinator in MCPCoordinator.query.filter_by(status="active").all()
            },
            {"coord1", "coord3", "coord4"},
        )
        self.assertEqual(
            {
                coordinator.department.name
                for coordinator in MCPCoordinator.query.filter_by(status="active").all()
            },
            {"DCS", "DMS", "DSDS"},
        )

    def test_faculty_consultant_export_preview_matches_bootstrap_dcs_records(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_faculty_consultant(client)
        department = Department.query.filter_by(name="DCS").first()

        response = client.post(
            "/faculty-consultant/export/records",
            data={"action": "preview", "academic_years": ["2026"], "department_id": str(department.id)},
        )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Preview Export Scope", html)
        self.assertIn("Matched students", html)
        self.assertIn("CST.docx", html)

    def test_mentor_special_cases_page_hides_action_column(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/special-cases")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("<th>Action</th>", html)
        self.assertNotIn("No action", html)

    def test_coordinator_special_cases_page_keeps_forward_action(self):
        seed_bootstrap_demo_data()
        mentor_user = User.query.filter_by(account="mentor1").first()
        mentor = mentor_user.faculty_member_profile.mentor_profile
        student = Student.query.get("9000000091")
        coordinator = User.query.filter_by(account="coord1").first().faculty_member_profile.coordinator_profile
        submit_special_case(mentor, student, coordinator, mentor_user, "Needs more attention.")
        db.session.commit()

        client = self.app.test_client()
        self._login_coordinator(client)
        response = client.get("/coordinator/special-cases")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Forward cases", html)
        self.assertIn("<th>Action</th>", html)
        self.assertIn("Forward", html)

    def test_coordinator_home_uses_forward_cases_label(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)

        response = client.get("/coordinator")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Forward Cases", html)
        self.assertNotIn("Received Cases", html)

    def test_coordinator_special_cases_student_link_is_plain_link(self):
        seed_bootstrap_demo_data()
        mentor_user = User.query.filter_by(account="mentor1").first()
        mentor = mentor_user.faculty_member_profile.mentor_profile
        student = Student.query.get("9000000091")
        coordinator = User.query.filter_by(account="coord1").first().faculty_member_profile.coordinator_profile
        submit_special_case(mentor, student, coordinator, mentor_user, "Needs more attention.")
        db.session.commit()

        client = self.app.test_client()
        self._login_coordinator(client)
        response = client.get("/coordinator/special-cases")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('href="/coordinator/students/9000000091/records"', html)
        self.assertNotIn('class="button secondary" href="/coordinator/students/9000000091/records"', html)

    def test_coordinator_readonly_records_back_to_forward_cases(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)

        response = client.get("/coordinator/students/9000000091/records")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Forward Cases", html)
        self.assertIn("/coordinator/special-cases", html)
        self.assertNotIn("Back to Student Detail", html)
        self.assertIn("Record ID #1", html)
        self.assertNotIn("<th>ID</th>", html)
        self.assertNotIn("Add Record", html)
        self.assertNotIn("Modify", html)
        self.assertNotIn("Delete", html)

    def test_coordinator_search_mentors_page_shows_reference_only(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)

        response = client.get("/coordinator/mentors/search")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Department mentor reference", html)
        self.assertIn("/coordinator/mentors/results", html)
        self.assertNotIn("Results for:", html)

    def test_coordinator_search_mentors_redirects_keyword_to_results(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)

        response = client.get("/coordinator/mentors/search?keyword=Demo%20Mentor")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/coordinator/mentors/results?keyword=Demo+Mentor", response.headers["Location"])

    def test_coordinator_search_mentor_results_page_matches_fc_flow(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)
        group = MCPGroup.query.filter_by(group_code="2025-2026-Y1").first()

        response = client.get("/coordinator/mentors/results?keyword=Demo%20Mentor")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Mentor Search Results", html)
        self.assertIn("Back to Mentor Search", html)
        self.assertIn(f"/coordinator/groups/{group.id}/members?keyword=Demo+Mentor", html)

    def test_coordinator_group_members_returns_to_results_when_keyword_present(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_coordinator(client)
        group = MCPGroup.query.filter_by(group_code="2025-2026-Y1").first()

        response = client.get(f"/coordinator/groups/{group.id}/members?keyword=Demo%20Mentor")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Mentor Search Results", html)
        self.assertIn("/coordinator/mentors/results?keyword=Demo+Mentor", html)

    def test_coordinator_student_detail_back_context_returns_group_members_when_opened_from_mentor_group(self):
        with self.app.test_request_context(
            "/coordinator/students/9000000091?origin=mentor_group&group_id=7&keyword=Demo%20Mentor"
        ):
            back_url, back_label, back_query = coordinator_controller._student_detail_back_context()

        self.assertEqual(
            back_url,
            "/coordinator/groups/7/members?keyword=Demo+Mentor",
        )
        self.assertEqual(back_label, "Back to Group Members")
        self.assertEqual(
            back_query,
            {"origin": "mentor_group", "group_id": "7", "keyword": "Demo Mentor"},
        )

    def test_student_can_reply_to_faculty_consultant_message(self):
        seed_bootstrap_demo_data()
        consultant_user = User.query.filter_by(account="consultant1").first()
        student_user = User.query.filter_by(account="9000000091").first()
        message = create_message(consultant_user, student_user, "Please follow up with me.")
        db.session.flush()

        self.assertTrue(communication_controller._can_reply_to(student_user, message))
        summary = communication_controller._message_summary(message, viewer=student_user)
        self.assertTrue(summary["can_reply"])

    def test_mentor_invitation_page_contains_back_to_communication(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/appointments/invite")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Communication", html)
        self.assertIn("/mentor/communicate", html)

    def test_mentor_time_slots_page_contains_back_to_communication(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/time-slots")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Back to Communication", html)
        self.assertIn("/mentor/communicate", html)

    def test_mentor_communication_uses_set_available_time_slots_label(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.get("/mentor/communicate")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Set Available Time Slots", html)
        self.assertNotIn(">Time Slots<", html)

    def test_mentor_invitation_post_redirects_to_time_slots(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_mentor(client)

        response = client.post(
            "/mentor/appointments/invite",
            data={
                "student_ids": "9000000091",
                "content": "Please log in to the Mentor Caring System and choose one of my available appointment time slots.",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/mentor/time-slots"))

    def test_student_communication_page_hides_duplicate_time_slot_link(self):
        seed_bootstrap_demo_data()
        client = self.app.test_client()
        self._login_student(client)

        response = client.get("/student/communicate")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Make Appointment", html)
        self.assertNotIn("View Available Time Slots", html)

    def test_student_inbox_shows_appointment_invitation_and_normal_message(self):
        seed_bootstrap_demo_data()
        mentor_user = User.query.filter_by(account="mentor1").first()
        student_user = User.query.filter_by(account="9000000091").first()
        create_message(
            mentor_user,
            student_user,
            "Please choose one of my available appointment slots.",
            message_type=Message.TYPE_APPOINTMENT_INVITATION,
        )
        create_message(mentor_user, student_user, "Normal follow-up message.")
        db.session.commit()

        client = self.app.test_client()
        self._login_student(client)
        response = client.get("/messages/inbox")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Normal follow-up message.", html)
        self.assertIn("Please choose one of my available appointment slots.", html)
        self.assertIn("appointment_invitation", html)
        self.assertIn("Make Appointment", html)
        self.assertIn("/student/appointments", html)

        self._login_mentor(client)
        response = client.get("/messages/outbox")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Normal follow-up message.", html)
        self.assertNotIn("Please choose one of my available appointment slots.", html)
        self.assertNotIn("Make Appointment", html)
        self.assertNotIn("appointment_invitation", html)

    def test_mailbox_hides_appointment_notice_messages(self):
        seed_bootstrap_demo_data()
        mentor_user, _student_user, slot = self._create_invited_mentor_slot()
        student = Student.query.get("9000000091")
        appointment = request_appointment(student, slot)
        db.session.add(appointment)
        db.session.commit()
        inform_appointment_venue(appointment, "A-101", mentor_user)
        db.session.commit()

        client = self.app.test_client()
        self._login_student(client)
        response = client.get("/messages/inbox")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("Appointment confirmed:", html)
        self.assertNotIn("appointment_notice", html)

        self._login_mentor(client)
        response = client.get("/messages/inbox")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("Appointment confirmed:", html)
        self.assertNotIn("appointment_notice", html)

        response = client.get("/messages/outbox")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("Appointment confirmed:", html)
        self.assertNotIn("appointment_notice", html)

    def test_student_appointments_page_still_shows_invitation_and_current_appointment(self):
        seed_bootstrap_demo_data()
        mentor_user, _student_user, slot = self._create_invited_mentor_slot(
            content="Invitation for the June appointment slot.",
        )
        client = self.app.test_client()
        self._login_student(client)

        response = client.get("/student/appointments")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Received Appointment Invitations", html)
        self.assertIn("Invitation for the June appointment slot.", html)

        response = client.post(
            "/student/appointments",
            data={"slot_id": str(slot.slot_id)},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)

        appointment = Appointment.query.one()
        inform_appointment_venue(appointment, "A-101", mentor_user)
        db.session.commit()

        response = client.get("/student/appointments")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Received Appointment Invitations", html)
        self.assertIn("Current Appointments", html)
        self.assertIn("Invitation for the June appointment slot.", html)
        self.assertIn("2026-06-01 09:00:00", html)
        self.assertIn("A-101", html)
        self.assertIn("venue_informed", html)

    def test_mentor_appointment_requests_page_still_shows_requested_and_venue_informed_appointments(self):
        seed_bootstrap_demo_data()
        mentor_user, _student_user, slot = self._create_invited_mentor_slot()
        student = Student.query.get("9000000091")
        appointment = request_appointment(student, slot)
        db.session.add(appointment)
        db.session.commit()

        client = self.app.test_client()
        self._login_mentor(client)
        response = client.get("/mentor/appointments/requests")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("9000000091", html)
        self.assertIn("requested", html)

        inform_appointment_venue(appointment, "A-101", mentor_user)
        db.session.commit()

        response = client.get("/mentor/appointments/requests")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("9000000091", html)
        self.assertIn("2026-06-01 09:00:00", html)
        self.assertIn("A-101", html)
        self.assertIn("venue_informed", html)

    def test_appointment_notice_message_content_uses_slot_range(self):
        seed_bootstrap_demo_data()
        mentor_user, _student_user, slot = self._create_invited_mentor_slot(
            start_time=datetime(2026, 6, 1, 21, 0),
        )
        student = Student.query.get("9000000091")
        appointment = request_appointment(student, slot)
        db.session.add(appointment)
        db.session.commit()

        inform_appointment_venue(appointment, "A-101", mentor_user)
        db.session.commit()

        notice = (
            Message.query.filter_by(message_type=Message.TYPE_APPOINTMENT_NOTICE, receiver_id=student.user_id)
            .order_by(Message.message_id.desc())
            .first()
        )
        self.assertIsNotNone(notice)
        self.assertIn("time 2026-06-01 21:00-21:30", notice.content)
        self.assertIn("venue: A-101", notice.content)

    @unittest.skipUnless(EXCEL_FIXTURES_AVAILABLE, "private spreadsheet fixtures are not included")
    def test_reseed_returns_database_to_bootstrap_state(self):
        seed_bootstrap_demo_data()
        import_organization_structure(VALID_EXCEL_ROOT / "organization_appendix_a_seed_valid.xlsx")
        import_allocation(
            VALID_EXCEL_ROOT / "allocation_appendix_b_fst_valid_2026.xlsx",
            self._consultant(),
            "2026",
        )
        import_coordinators(
            VALID_EXCEL_ROOT / "coordinators_appendix_c_fst_valid.xlsx",
            self._consultant(),
        )

        seed_bootstrap_demo_data()

        self.assertIsNone(User.query.filter_by(account="coord2").first())
        self.assertIsNone(User.query.filter_by(account="9000000100").first())
        self.assertIsNotNone(User.query.filter_by(account="mentor1").first())
        self.assertIsNotNone(User.query.filter_by(account="coord1").first())
        self.assertEqual(
            {department.name for department in Department.query.filter_by(status="active").all()},
            {"DCS", "DCOM"},
        )
        self.assertEqual(
            {major.name for major in Major.query.filter_by(status="active").all()},
            {"CST", "AI", "MCOM"},
        )
        self.assertEqual(
            {
                mentor.faculty_member.user.account
                for mentor in Mentor.query.filter_by(status="active").all()
            },
            {"mentor1", "mentor5"},
        )
        self.assertEqual(
            {student.student_id for student in Student.query.filter_by(status="active").all()},
            {"9000000091", "9000000092", "9000000094", "9000000096", "9000000098"},
        )
        self.assertEqual(
            {group.group_code for group in MCPGroup.query.filter_by(status="active").all()},
            {"2025-2026-Y1"},
        )
        self.assertEqual(MCPCoordinator.query.filter_by(status="active").count(), 1)
        self.assertEqual(InterviewRecord.query.filter_by(status="active").count(), 3)
        self.assertEqual(LogActivity.query.filter_by(status="active").count(), 2)

        organization_result = import_organization_structure(
            VALID_EXCEL_ROOT / "organization_appendix_a_seed_valid.xlsx"
        )
        self.assertFalse(organization_result.has_errors)
        self.assertGreater(organization_result.created, 0)


class StudentEmailRuleTest(unittest.TestCase):
    def test_generate_email_from_configured_domain(self):
        app = Flask(__name__)
        app.config["STUDENT_EMAIL_DOMAIN"] = "xxmail.com"

        with app.app_context():
            self.assertEqual(
                Student.generate_email_from_student_id("9000000091"),
                "9000000091@xxmail.com",
            )

    def test_generate_email_uses_configured_school_domain(self):
        app = Flask(__name__)
        app.config["STUDENT_EMAIL_DOMAIN"] = "student.example.edu"

        with app.app_context():
            self.assertEqual(
                Student.generate_email_from_student_id("9000000091"),
                "9000000091@student.example.edu",
            )

    def test_extract_student_id_from_valid_email(self):
        app = Flask(__name__)
        app.config["STUDENT_EMAIL_DOMAIN"] = "xxmail.com"
        app.config["STUDENT_ID_LENGTH"] = 10

        with app.app_context():
            self.assertEqual(
                Student.extract_student_id_from_email("9000000091@xxmail.com"),
                "9000000091",
            )
            self.assertEqual(
                Student.extract_student_id_from_email("9000000091@student.example.edu"),
                "9000000091",
            )
    def test_extract_student_id_rejects_invalid_email(self):
        app = Flask(__name__)
        app.config["STUDENT_EMAIL_DOMAIN"] = "xxmail.com"
        app.config["STUDENT_ID_LENGTH"] = 10

        with app.app_context():
            self.assertIsNone(Student.extract_student_id_from_email("abc@xxmail.com"))
            self.assertIsNone(Student.extract_student_id_from_email("invalid-id@other.com"))
            self.assertIsNone(Student.extract_student_id_from_email("9000000091@other.com", domain="xxmail.com"))
            self.assertIsNone(Student.extract_student_id_from_email(""))


class SMTPNotificationRuleTest(unittest.TestCase):
    def _message(self):
        sender = User(
            account="mentor1",
            password="pwd",
            name="Demo Mentor",
            email="mentor1@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        receiver = User(
            account="9000000091",
            password="pwd",
            name="Demo Student",
            email="9000000091@xxmail.com",
            user_type=User.TYPE_STUDENT,
        )
        message = Message(sender=sender, receiver=receiver, content="Please book a time slot.")
        message.sent_at = datetime(2026, 1, 1, 9, 0, 0)
        return message

    def _delivery_domain_message(self):
        message = self._message()
        message.receiver.email = "9000000091@student.example.edu"
        return message

    def _app(self):
        app = Flask(__name__)
        app.config.update(
            SMTP_HOST="smtp.example.com",
            SMTP_PORT=587,
            SMTP_USER="sender@example.com",
            SMTP_PASSWORD="authorization-code",
            SMTP_USE_TLS=True,
            SMTP_USE_SSL=False,
            MAIL_FROM="sender@example.com",
            SMTP_DELIVERY_DOMAIN="student.example.edu",
        )
        return app

    @patch("app.controller.notification_controller.smtplib.SMTP")
    def test_smtp_configured_sends_message(self, smtp_class):
        app = self._app()
        smtp = smtp_class.return_value.__enter__.return_value

        with app.app_context():
            message = notify_message_receiver(self._delivery_domain_message())

        self.assertEqual(message.notification_status, Message.NOTIFICATION_SENT)
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with("sender@example.com", "authorization-code")
        smtp.send_message.assert_called_once()
        sent_message = smtp.send_message.call_args.args[0]
        self.assertEqual(sent_message["To"], "9000000091@student.example.edu")

    @patch("app.controller.notification_controller.smtplib.SMTP")
    def test_appointment_notice_email_body_includes_time_and_venue(self, smtp_class):
        app = self._app()
        smtp = smtp_class.return_value.__enter__.return_value
        message = self._delivery_domain_message()
        message.message_type = Message.TYPE_APPOINTMENT_NOTICE
        message.content = (
            "Appointment confirmed: student Demo Student (9000000091), "
            "host Demo Mentor, time 2026-06-01 09:30-10:00, venue: A-101."
        )

        with app.app_context():
            notify_message_receiver(message)

        sent_message = smtp.send_message.call_args.args[0]
        body = sent_message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Sender: Demo Mentor", body)
        self.assertIn("Appointment time: 2026-06-01 09:30-10:00", body)
        self.assertIn("Venue: A-101", body)

    @patch("app.controller.notification_controller.smtplib.SMTP")
    def test_non_delivery_domain_receiver_is_not_sent(self, smtp_class):
        app = self._app()

        with app.app_context():
            message = notify_message_receiver(self._message())

        self.assertEqual(message.notification_status, Message.NOTIFICATION_NOT_CONFIGURED)
        smtp_class.assert_not_called()

    @patch("app.controller.notification_controller.LOGGER.exception")
    @patch("app.controller.notification_controller.smtplib.SMTP")
    def test_smtp_failure_sets_failed(self, smtp_class, log_exception):
        app = self._app()
        smtp_class.side_effect = OSError("network unavailable")

        with app.app_context():
            message = notify_message_receiver(self._delivery_domain_message())

        self.assertEqual(message.notification_status, Message.NOTIFICATION_FAILED)
        log_exception.assert_called_once()


class FacultyConsultantEligibilityRuleTest(unittest.TestCase):
    def _faculty_member(self, suffix):
        user = User(
            account=f"fm_{suffix}",
            password="pwd",
            name=f"Faculty Member {suffix}",
            email=f"fm_{suffix}@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        user.status = "active"
        member = FacultyMember(
            user=user,
            name=f"Faculty Member {suffix}",
            email=f"fm_{suffix}@example.edu",
        )
        member.status = "active"
        return member

    def test_only_faculty_members_without_active_roles_are_eligible(self):
        clean_member = self._faculty_member("clean")

        mentor_member = self._faculty_member("mentor")
        mentor = Mentor(faculty_member=mentor_member)
        mentor.status = "active"

        coordinator_member = self._faculty_member("coord")
        coordinator = MCPCoordinator(faculty_member=coordinator_member)
        coordinator.status = "active"

        consultant_member = self._faculty_member("consultant")
        consultant = FacultyConsultant(faculty_member=consultant_member)
        consultant.status = "active"

        eligible = _eligible_faculty_members_for_consultant_setup(
            [clean_member, mentor_member, coordinator_member, consultant_member]
        )

        self.assertEqual(eligible, [clean_member])

    def test_removed_consultant_role_returns_member_to_candidate_pool(self):
        member = self._faculty_member("return")
        consultant = FacultyConsultant(faculty_member=member)
        consultant.status = "active"

        self.assertEqual(_eligible_faculty_members_for_consultant_setup([member]), [])

        consultant.delete()

        self.assertEqual(_eligible_faculty_members_for_consultant_setup([member]), [member])

    def test_backend_validation_rejects_active_role_holder(self):
        member = self._faculty_member("blocked")
        mentor = Mentor(faculty_member=member)
        mentor.status = "active"

        with self.assertRaises(HTTPException) as ctx:
            _ensure_faculty_member_eligible_for_consultant_role(member)

        self.assertEqual(ctx.exception.code, 400)
        self.assertIn("without any active role", str(ctx.exception))


class CoordinatorImportAccountRuleTest(unittest.TestCase):
    class _QueryResult:
        def __init__(self, item):
            self._item = item

        def first(self):
            return self._item

    class _FakeUserQuery:
        def __init__(self, users):
            self._users = users

        def filter_by(self, **kwargs):
            for user in self._users:
                if all(getattr(user, key) == value for key, value in kwargs.items()):
                    return CoordinatorImportAccountRuleTest._QueryResult(user)
            return CoordinatorImportAccountRuleTest._QueryResult(None)

    class _FakeUserModel:
        TYPE_FACULTY_MEMBER = User.TYPE_FACULTY_MEMBER

        def __init__(self, users):
            self.query = CoordinatorImportAccountRuleTest._FakeUserQuery(users)

    def test_generated_account_prefers_same_numeric_suffix_from_email(self):
        self.assertEqual(_generated_account("coord", "coord2@example.edu"), "coord2")
        self.assertEqual(_generated_account("coord", "demo.coordinator@example.edu"), "coord1")

    def test_unique_account_skips_existing_account_with_other_email(self):
        existing = User(
            account="coord2",
            password="pwd",
            name="Existing Coordinator",
            email="other@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        fake_user_model = self._FakeUserModel([existing])

        with patch("app.controller.excel_import_controller.User", fake_user_model):
            candidate = _unique_account(
                "coord2",
                email="coord2@example.edu",
                user_type=User.TYPE_FACULTY_MEMBER,
            )

        self.assertEqual(candidate, "coord3")

    def test_get_or_create_user_reuses_same_email_and_type(self):
        existing = User(
            account="coord7",
            password="pwd",
            name="Existing Coordinator",
            email="coord2@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        fake_user_model = self._FakeUserModel([existing])

        with patch("app.controller.excel_import_controller.User", fake_user_model):
            user, created = _get_or_create_user(
                account="coord2",
                name="Demo MCP Coordinator1",
                email="coord2@example.edu",
                user_type=User.TYPE_FACULTY_MEMBER,
            )

        self.assertIs(user, existing)
        self.assertFalse(created)


if __name__ == "__main__":
    unittest.main()
