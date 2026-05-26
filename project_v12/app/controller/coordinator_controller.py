from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app import db
from app.models import Appointment, FacultyConsultant, FacultyMember, MCPGroup, Mentor, Message, SpecialCase, Student, TimeSlot, User
from app.controller.ui_helpers import created_html_or_json, updated_html_or_json, wants_json_response
from app.models.mappers.query_mapper import search_mentors_for_coordinator, search_students_for_coordinator
from app.models.mappers.serialization_mapper import (
    appointment_summary,
    case_summary,
    mentor_summary,
    record_summary,
    slot_summary,
    student_history_sections,
    student_summary,
)
from app.controller.workflow_controller import cancel_available_time_slot, create_faculty_member_time_slot, create_message, forward_special_case_to_consultant, inform_appointment_venue, request_data, update_available_time_slot
from app.utils.access_control import (
    ROLE_COORDINATOR,
    can_coordinator_access_group,
    can_coordinator_access_mentor,
    can_coordinator_access_student,
    coordinator_profile,
    current_user,
    role_required,
)
from app.utils.form_validation import get_or_400, get_string_pk_or_400


coordinator_bp = Blueprint("coordinator", __name__, url_prefix="/coordinator")


@coordinator_bp.route("")
@role_required(ROLE_COORDINATOR)
def coordinator_home():
    coordinator = coordinator_profile(current_user())
    payload = {
        "role": "mcp_coordinator",
        "department_id": coordinator.department_id,
        "workflows": [
            "/coordinator/students/search",
            "/coordinator/mentors/search",
            "/coordinator/special-cases",
            "/coordinator/communicate",
            "/coordinator/time-slots",
            "/coordinator/appointments/invite",
            "/coordinator/appointments/requests",
        ],
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_home.html",
        title="MCP Coordinator Home",
        subtitle="Manage department searches, messages, and special cases.",
        actions=[
            {"label": "Search Students in Department", "description": "Find department students.", "url": url_for("coordinator.search_students")},
            {"label": "Search Mentors in Department", "description": "Find department mentors.", "url": url_for("coordinator.search_mentors")},
            {"label": "Communicate", "description": "Send and receive messages.", "url": url_for("coordinator.communicate")},
            {"label": "Forward Cases", "description": "Forward special cases.", "url": url_for("coordinator.received_special_cases")},
        ],
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/students/search")
@role_required(ROLE_COORDINATOR)
def search_students():
    user = current_user()
    try:
        students = search_students_for_coordinator(user, student_id=request.args.get("student_id"))
    except ValueError:
        students = []
    rows = [student_summary(student) for student in students]
    if wants_json_response():
        return jsonify({"students": rows})
    if request.args.get("student_id") and len(rows) == 1:
        return redirect(url_for("coordinator.student_detail", student_id=rows[0]["student_id"]))
    return render_template(
        "search_page.html",
        title="Search students in department",
        subtitle="Coordinator access is limited to your department.",
        fields=[{"name": "student_id", "label": "Student ID", "placeholder": "Example: 9000000091"}],
        columns=[
            {"key": "student_id", "label": "Student ID"},
            {"key": "name", "label": "Name"},
            {"key": "academic_status", "label": "Status"},
            {"key": "group_code", "label": "Group"},
            {"key": "mentor_name", "label": "Mentor"},
            {"key": "major", "label": "Major"},
        ],
        rows=rows,
        searched=bool(request.args),
        reference_rows=_coordinator_student_reference_rows(user),
        reference_title="Department student reference",
        detail_endpoint="coordinator.student_detail",
        detail_label="View Student Info",
        detail_column_label="Student Info",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/mentors/search")
@role_required(ROLE_COORDINATOR)
def search_mentors():
    keyword = (request.args.get("keyword") or "").strip()
    if keyword:
        return redirect(url_for("coordinator.search_mentor_results", keyword=keyword))
    user = current_user()
    if wants_json_response():
        return jsonify({"mentors": []})
    return render_template(
        "search_mentor_page.html",
        title="Search mentor information",
        subtitle="Department-scoped mentor search.",
        rows=[],
        searched=False,
        reference_rows=_coordinator_mentor_reference_rows(user),
        reference_title="Department mentor reference",
        form_action=url_for("coordinator.search_mentor_results"),
        show_reference_rows=True,
        group_endpoint="coordinator.group_members",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/mentors/results")
@role_required(ROLE_COORDINATOR)
def search_mentor_results():
    user = current_user()
    keyword = (request.args.get("keyword") or "").strip()
    has_search = bool(keyword)
    mentors = search_mentors_for_coordinator(user, keyword=keyword)
    if not has_search:
        flash("Please enter a mentor name, email account, or group ID before searching.", "warning")
        return redirect(url_for("coordinator.search_mentors"))
    rows = [_mentor_search_row(mentor, "coordinator.group_members") for mentor in mentors]
    if wants_json_response():
        return jsonify({"mentors": rows})
    return render_template(
        "search_mentor_page.html",
        title="Mentor Search Results",
        subtitle=f"Results for: {keyword}",
        rows=rows,
        searched=True,
        reference_rows=[],
        reference_title="Department mentor reference",
        form_action=url_for("coordinator.search_mentor_results"),
        show_reference_rows=False,
        back_url=url_for("coordinator.search_mentors"),
        back_label="Back to Mentor Search",
        group_endpoint="coordinator.group_members",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/time-slots", methods=["GET", "POST"])
@role_required(ROLE_COORDINATOR)
def time_slots():
    member = current_user().faculty_member_profile
    if request.method == "GET":
        slots = TimeSlot.query.filter(
            TimeSlot.faculty_member_id == member.faculty_member_id,
        ).order_by(TimeSlot.start_time).all()
        rows = [slot_summary(slot) for slot in slots]
        if wants_json_response():
            return jsonify({"time_slots": rows})
        return render_template(
            "time_slots.html",
            title="Select available time slots",
            subtitle="Each time slot must be exactly 30 minutes.",
            slots=rows,
            allow_create=True,
            update_endpoint="coordinator.update_time_slot",
            cancel_endpoint="coordinator.cancel_time_slot",
            home_url=url_for("coordinator.coordinator_home"),
        )
    slot = create_faculty_member_time_slot(member, request_data(request))
    db.session.commit()
    return created_html_or_json(slot_summary(slot), "coordinator.time_slots", success_message="Time slot created successfully.")


@coordinator_bp.route("/time-slots/<int:slot_id>/update", methods=["POST"])
@role_required(ROLE_COORDINATOR)
def update_time_slot(slot_id):
    member = current_user().faculty_member_profile
    slot = get_or_400(TimeSlot, slot_id, "Time slot ID")
    try:
        update_available_time_slot(slot, member, request_data(request))
    except PermissionError:
        abort(403)
    except ValueError as exc:
        abort(400, str(exc))
    db.session.commit()
    return updated_html_or_json(slot_summary(slot), "coordinator.time_slots", success_message="Time slot updated successfully.")


@coordinator_bp.route("/time-slots/<int:slot_id>/cancel", methods=["POST"])
@role_required(ROLE_COORDINATOR)
def cancel_time_slot(slot_id):
    member = current_user().faculty_member_profile
    slot = get_or_400(TimeSlot, slot_id, "Time slot ID")
    try:
        cancel_available_time_slot(slot, member)
    except PermissionError:
        abort(403)
    except ValueError as exc:
        abort(400, str(exc))
    db.session.commit()
    return updated_html_or_json({"slot_id": slot_id, "status": "deleted"}, "coordinator.time_slots", success_message="Time slot deleted successfully.")


@coordinator_bp.route("/appointments/requests")
@role_required(ROLE_COORDINATOR)
def appointment_requests():
    member = current_user().faculty_member_profile
    appointments = Appointment.query.filter_by(faculty_member_id=member.faculty_member_id).order_by(Appointment.requested_at.desc()).all()
    rows = [appointment_summary(item) for item in appointments]
    if wants_json_response():
        return jsonify({"appointments": rows})
    return render_template(
        "mentor_appointments.html",
        appointments=rows,
        venue_endpoint="coordinator.set_appointment_venue",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/appointments/<int:appointment_id>/venue", methods=["POST"])
@role_required(ROLE_COORDINATOR)
def set_appointment_venue(appointment_id):
    member = current_user().faculty_member_profile
    appointment = get_or_400(Appointment, appointment_id, "Appointment ID")
    if appointment.faculty_member_id != member.faculty_member_id:
        abort(403)
    inform_appointment_venue(appointment, request_data(request).get("venue"), current_user())
    db.session.commit()
    return updated_html_or_json(appointment_summary(appointment), "coordinator.appointment_requests", success_message="Appointment venue saved successfully.")


@coordinator_bp.route("/appointments/invite", methods=["GET", "POST"])
@role_required(ROLE_COORDINATOR)
def invite_appointment():
    user = current_user()
    member = user.faculty_member_profile
    if request.method == "GET":
        available_count = TimeSlot.query.filter_by(
            faculty_member_id=member.faculty_member_id,
            slot_status=TimeSlot.STATUS_AVAILABLE,
        ).count()
        return render_template(
            "message_form.html",
            page_title="Send Appointment Invitation",
            subtitle=f"Invite one or more department students to choose an available 30-minute time slot. Available slots: {available_count}.",
            action_url=url_for("coordinator.invite_appointment"),
            target_label="Student ID(s)",
            target_name="student_ids",
            target_placeholder="9000000091 or 9000000091,9000000092",
            default_content="Please log in to the Mentor Caring System and choose one of my available appointment time slots.",
            button_label="Send Invitation",
            target_reference_rows=_coordinator_student_reference_rows(user),
            target_reference_title="Department student reference",
            home_url=url_for("coordinator.coordinator_home"),
        )
    data = request_data(request)
    student_ids = _split_values(data.get("student_ids") or data.get("student_id"))
    if not student_ids:
        abort(400, "At least one Student ID is required.")
    messages = []
    for student_id in student_ids:
        student = get_string_pk_or_400(Student, student_id, "Student ID")
        if not can_coordinator_access_student(user, student):
            abort(403)
        messages.append(create_message(user, student.user, data.get("content"), message_type=Message.TYPE_APPOINTMENT_INVITATION))
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "coordinator.invite_appointment",
        success_message="Appointment invitation sent successfully.",
    )



@coordinator_bp.route("/students/<student_id>")
@role_required(ROLE_COORDINATOR)
def student_detail(student_id):
    user = current_user()
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_coordinator_access_student(user, student):
        abort(403)
    selected_year = (request.args.get("academic_year") or "").strip() or None
    all_sections = student_history_sections(student)
    history_sections = student_history_sections(student, selected_year=selected_year)
    year_options = [item["academic_year"] for item in all_sections]
    back_url, back_label, back_query = _student_detail_back_context()
    if wants_json_response():
        return jsonify({"student": student_summary(student), "history": history_sections})
    return render_template(
        "student_detail.html",
        student=student_summary(student),
        labels=_student_detail_labels(),
        history_sections=history_sections,
        academic_year_options=year_options,
        selected_academic_year=selected_year or (year_options[0] if year_options else "all"),
        records_url=None,
        records_label=None,
        back_url=back_url,
        back_label=back_label,
        back_query=back_query,
        back_query_items=list(back_query.items()),
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/students/<student_id>/records")
@role_required(ROLE_COORDINATOR)
def student_records_readonly(student_id):
    user = current_user()
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_coordinator_access_student(user, student):
        abort(403)
    records = [record for record in student.interview_records if record.is_active]
    rows = [record_summary(record) for record in records]
    if wants_json_response():
        return jsonify({"records": rows})
    return render_template(
        "interview_records.html",
        title="View interview records",
        subtitle=f"Student ID: {student.student_id} — {student.name}",
        student_id=student.student_id,
        records=rows,
        allow_edit=False,
        home_url=url_for("coordinator.coordinator_home"),
        back_url=url_for("coordinator.received_special_cases"),
        back_label="Back to Forward Cases",
    )


@coordinator_bp.route("/groups/<int:group_id>/members")
@role_required(ROLE_COORDINATOR)
def group_members(group_id):
    user = current_user()
    group = get_or_400(MCPGroup, group_id, "Group ID")
    if not can_coordinator_access_group(user, group):
        abort(403)
    keyword = (request.args.get("keyword") or "").strip()
    rows = [student_summary(student) for student in group.get_active_students()]
    if wants_json_response():
        return jsonify({"group_id": group.id, "students": rows})
    return render_template(
        "group_members.html",
        title="Group members",
        group=group,
        rows=rows,
        student_endpoint="coordinator.student_detail",
        action_label="View Student Info",
        keyword=keyword,
        back_url=_mentor_search_back_url(keyword),
        back_label="Back to Mentor Search Results" if keyword else "Back to Mentor Search",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/special-cases")
@role_required(ROLE_COORDINATOR)
def received_special_cases():
    coordinator = coordinator_profile(current_user())
    cases = SpecialCase.query.filter_by(coordinator_id=coordinator.faculty_member_id).order_by(SpecialCase.submitted_at.desc()).all()
    rows = [case_summary(case) for case in cases]
    if wants_json_response():
        return jsonify({"special_cases": rows})
    return render_template(
        "special_cases.html",
        title="Forward cases",
        subtitle="Review and forward special cases to the Faculty Consultant.",
        cases=rows,
        allow_create=False,
        forward_endpoint="coordinator.forward_special_case",
        student_records_endpoint="coordinator.student_records_readonly",
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/special-cases/<int:case_id>/forward", methods=["POST"])
@role_required(ROLE_COORDINATOR)
def forward_special_case(case_id):
    user = current_user()
    coordinator = coordinator_profile(user)
    case = get_or_400(SpecialCase, case_id, "Case ID")
    if case.coordinator_id != coordinator.faculty_member_id or not can_coordinator_access_student(user, case.student):
        abort(403)
    faculty = case.student.major.department.faculty if case.student.major else None
    consultant = next(
        (item for item in faculty.faculty_consultants if item.is_active),
        None,
    ) if faculty else None
    if consultant is None:
        abort(400, "No Faculty Consultant found for this student's faculty")
    forward_special_case_to_consultant(case, consultant, user)
    db.session.commit()
    return updated_html_or_json(case_summary(case), "coordinator.received_special_cases", success_message="Special case forwarded successfully.")


@coordinator_bp.route("/communicate")
@role_required(ROLE_COORDINATOR)
def communicate():
    user = current_user()
    return render_template(
        "message_form.html",
        subtitle="Send a message to department students, mentors, or Faculty Consultants.",
        action_url=url_for("coordinator.message_student"),
        recipient_options=[
            {"value": "student", "label": "Student(s) in my department"},
            {"value": "mentor", "label": "Mentor connected to my department"},
            {"value": "faculty_consultant", "label": "Faculty Consultant for my faculty"},
        ],
        recipient_placeholder="Student IDs, or faculty-member ID/account/email",
        recipient_examples="Student examples: 9000000091,9000000092. Staff examples: 2, mentor1, consultant1@example.edu.",
        appointment_links=[
            {"label": "Time Slots", "url": url_for("coordinator.time_slots")},
            {"label": "Appointment Invitation", "url": url_for("coordinator.invite_appointment")},
            {"label": "Appointment Requests", "url": url_for("coordinator.appointment_requests")},
        ],
        recipient_reference_sections=[
            {"title": "Department students", "rows": _coordinator_student_reference_rows(user)},
            {"title": "Department mentors", "rows": _coordinator_mentor_reference_rows(user)},
            {"title": "Faculty consultants", "rows": _coordinator_consultant_reference_rows(user)},
        ],
        home_url=url_for("coordinator.coordinator_home"),
    )


@coordinator_bp.route("/messages", methods=["POST"])
@role_required(ROLE_COORDINATOR)
def message_student():
    user = current_user()
    data = request_data(request)
    recipient_type = (data.get("recipient_type") or "student").strip()
    raw_recipient = data.get("recipient") or data.get("student_id")
    messages = []

    if recipient_type == "student":
        for student_id in _split_values(raw_recipient):
            student = get_string_pk_or_400(Student, student_id, "Student ID")
            if not can_coordinator_access_student(user, student):
                abort(403)
            messages.append(create_message(user, student.user, data.get("content")))
    elif recipient_type == "mentor":
        mentor = _find_mentor_for_coordinator(user, raw_recipient)
        messages.append(create_message(user, mentor.faculty_member.user, data.get("content")))
    elif recipient_type == "faculty_consultant":
        consultant = _find_consultant_for_coordinator(user, raw_recipient)
        messages.append(create_message(user, consultant.faculty_member.user, data.get("content")))
    else:
        abort(400, "Recipient type must be student, mentor, or faculty_consultant.")

    if not messages:
        abort(400, "At least one valid recipient is required.")
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "coordinator.communicate",
        success_message="Message sent successfully.",
    )


def _split_values(raw_value):
    if raw_value is None:
        return []
    return [item.strip() for item in str(raw_value).replace("\n", ",").split(",") if item.strip()]


def _find_faculty_member_by_text(raw_value):
    text = str(raw_value or "").strip()
    if not text:
        abort(400, "Recipient is required.")
    if text.isdigit():
        member = FacultyMember.query.get(int(text))
        if member is not None:
            return member
    lowered = text.casefold()
    return next(
        (
            member
            for member in FacultyMember.query.join(User).all()
            if (member.email and member.email.casefold() == lowered)
            or (member.user and member.user.account and member.user.account.casefold() == lowered)
            or member.name.casefold() == lowered
        ),
        None,
    )


def _find_mentor_for_coordinator(user, raw_value):
    member = _find_faculty_member_by_text(raw_value)
    mentor = getattr(member, "mentor_profile", None) if member is not None else None
    if mentor is None or not mentor.is_active or not can_coordinator_access_mentor(user, mentor):
        abort(400, "Recipient is not an active Mentor connected to your department.")
    return mentor


def _find_consultant_for_coordinator(user, raw_value):
    member = _find_faculty_member_by_text(raw_value)
    consultant = getattr(member, "faculty_consultant_profile", None) if member is not None else None
    coordinator = coordinator_profile(user)
    department = getattr(coordinator, "department", None)
    if (
        consultant is None
        or not consultant.is_active
        or department is None
        or consultant.faculty_id != department.faculty_id
    ):
        abort(400, "Recipient is not an active Faculty Consultant for your faculty.")
    return consultant



def _mentor_search_row(mentor, group_endpoint):
    row = mentor_summary(mentor)
    accessible_groups = [
        group for group in mentor.get_active_groups()
        if can_coordinator_access_group(current_user(), group)
    ]
    row["groups"] = [
        {"id": group.id, "group_code": group.group_code, "academic_year": group.academic_year}
        for group in accessible_groups
    ]
    row["group_display"] = ", ".join(
        f"{group.group_code} ({group.academic_year})" for group in accessible_groups
    )
    row["group_links"] = [
        {"label": f"Show Group Members ({group.group_code})", "url": url_for(group_endpoint, group_id=group.id)}
        for group in accessible_groups
    ]
    row["group_choices"] = [
        {
            "id": group.id,
            "group_code": group.group_code,
            "academic_year": group.academic_year,
            "label": f"Group ID {group.group_code}",
        }
        for group in accessible_groups
    ]
    return row


def _student_detail_labels():
    return [
        ("name", "Name"),
        ("student_id", "Student ID"),
        ("faculty", "Faculty"),
        ("department", "Department"),
        ("major", "Major"),
        ("group_code", "Group"),
        ("academic_year", "Academic Year"),
        ("mentor_name", "Mentor"),
        ("academic_status", "Status"),
    ]


def _coordinator_student_reference_rows(user):
    rows = []
    for student in Student.query.filter_by(status="active").order_by(Student.student_id).all():
        if not can_coordinator_access_student(user, student):
            continue
        row = student_summary(student)
        row["reference_url"] = url_for("coordinator.search_students", student_id=row["student_id"])
        rows.append(row)
    return rows


def _coordinator_mentor_reference_rows(user):
    rows = []
    for mentor in Mentor.query.order_by(Mentor.faculty_member_id).all():
        if not can_coordinator_access_mentor(user, mentor):
            continue
        row = mentor_summary(mentor)
        row["reference_url"] = url_for("coordinator.search_mentors", keyword=row["name"] or row["faculty_member_id"])
        rows.append(row)
    return rows


def _group_members_url(group_id, keyword):
    if group_id is None:
        return url_for("coordinator.search_mentors")
    if keyword:
        return url_for("coordinator.group_members", group_id=group_id, keyword=keyword)
    return url_for("coordinator.group_members", group_id=group_id)


def _mentor_search_back_url(keyword):
    if keyword:
        return url_for("coordinator.search_mentor_results", keyword=keyword)
    return url_for("coordinator.search_mentors")


def _student_detail_back_context():
    origin = (request.args.get("origin") or "").strip()
    group_id = request.args.get("group_id")
    keyword = (request.args.get("keyword") or "").strip()
    back_query = {}
    if origin == "mentor_group" and group_id:
        return (
            _group_members_url(group_id, keyword),
            "Back to Group Members",
            {"origin": origin, "group_id": group_id, **({"keyword": keyword} if keyword else {})},
        )
    if request.args.get("academic_year"):
        back_query = {}
    return (
        url_for("coordinator.search_students"),
        "Back to Search Page",
        back_query,
    )


def _coordinator_consultant_reference_rows(user):
    coordinator = coordinator_profile(user)
    department = getattr(coordinator, "department", None)
    faculty_id = getattr(department, "faculty_id", None)
    rows = []
    for consultant in FacultyConsultant.query.order_by(FacultyConsultant.faculty_id, FacultyConsultant.faculty_member_id).all():
        if not consultant.is_active or consultant.faculty_id != faculty_id:
            continue
        rows.append(
            {
                "student_id": consultant.faculty_member_id,
                "name": consultant.faculty_member.name,
                "group_code": consultant.faculty.name if consultant.faculty else "-",
                "major": "-",
                "department": getattr(department, "name", None),
                "email": consultant.faculty_member.email,
            }
        )
    return rows
