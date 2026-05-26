from flask import Blueprint, jsonify, render_template, request, url_for

from app.models import LogActivity, Student
from app.controller.ui_helpers import wants_json_response
from app.models.mappers.import_validation import validate_student_id
from app.models.mappers.serialization_mapper import log_summary
from app.utils.access_control import ROLE_SUPPORTING_STAFF, role_required


supporting_staff_bp = Blueprint(
    "supporting_staff",
    __name__,
    url_prefix="/supporting-staff",
)


@supporting_staff_bp.route("")
@role_required(ROLE_SUPPORTING_STAFF)
def supporting_staff_home():
    payload = {
        "role": "supporting_staff",
        "workflows": ["/supporting-staff/logs"],
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_home.html",
        title="Supporting Staff Home",
        subtitle="View a student's log information by student ID.",
        actions=[
            {"label": "View Log Information", "description": "Search a student's log records by student ID.", "url": url_for("supporting_staff.view_all_logs")},
        ],
        home_url=url_for("supporting_staff.supporting_staff_home"),
    )


@supporting_staff_bp.route("/logs")
@role_required(ROLE_SUPPORTING_STAFF)
def view_all_logs():
    raw_student_id = (request.args.get("student_id") or "").strip()
    searched = bool(raw_student_id)
    student_id = None
    logs = []
    warning_message = None
    if searched:
        try:
            student_id = validate_student_id(raw_student_id, "Student ID")
        except ValueError as exc:
            logs = []
            warning_message = str(exc)
        else:
            if Student.query.get(student_id) is None:
                warning_message = "Student ID does not exist."
            else:
                logs = (
                    LogActivity.query
                    .filter_by(student_id=student_id)
                    .order_by(LogActivity.login_time.desc())
                    .all()
                )
    rows = [log_summary(log) for log in logs]
    show_reference_rows = (not searched) or warning_message is not None or not rows
    if wants_json_response():
        return jsonify({"logs": rows, "student_id": student_id, "searched": searched, "warning": warning_message})
    return render_template(
        "logs.html",
        title="View a student's log information",
        subtitle="Supporting Staff can search student logs by student ID.",
        logs=rows,
        log_search_enabled=True,
        searched=searched,
        student_id=raw_student_id,
        warning_message=warning_message,
        show_reference_rows=show_reference_rows,
        reference_rows=_student_reference_rows(),
        reference_title="Student reference",
        home_url=url_for("supporting_staff.supporting_staff_home"),
    )


def _student_reference_rows():
    rows = []
    for student in Student.query.filter_by(status="active").order_by(Student.student_id).all():
        rows.append(
            {
                "student_id": student.student_id,
                "name": student.name,
                "major": getattr(getattr(student, "major", None), "name", None),
                "group_code": getattr(getattr(student, "get_current_group", lambda: None)(), "group_code", None),
                "reference_url": url_for("supporting_staff.view_all_logs", student_id=student.student_id),
            }
        )
    return rows
