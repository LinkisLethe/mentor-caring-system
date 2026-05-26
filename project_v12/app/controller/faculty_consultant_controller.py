from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app import db
from app.models import Appointment, Department, FacultyConsultant, FacultyMember, InterviewRecord, LogActivity, MCPGroup, MCPCoordinator, Mentor, Message, Student, TimeSlot, User
from app.controller.ui_helpers import created_html_or_json, updated_html_or_json, wants_json_response
from app.models.mappers.query_mapper import (
    search_mentors_for_faculty_consultant,
    search_students_for_faculty_consultant,
)
from app.models.mappers.serialization_mapper import (
    appointment_summary,
    log_summary,
    mentor_summary,
    record_summary,
    slot_summary,
    student_history_sections,
    student_summary,
)
from app.controller.workflow_controller import cancel_available_time_slot, create_faculty_member_time_slot, create_message, inform_appointment_venue, request_data, update_available_time_slot
from app.utils.access_control import (
    ROLE_FACULTY_CONSULTANT,
    can_faculty_consultant_access_group,
    can_faculty_consultant_access_mentor,
    can_faculty_consultant_access_student,
    current_user,
    faculty_consultant_profile,
    role_required,
)
from app.utils.form_validation import clean_text, get_or_400, get_string_pk_or_400, parse_int


faculty_consultant_bp = Blueprint(
    "faculty_consultant",
    __name__,
    url_prefix="/faculty-consultant",
)


@faculty_consultant_bp.route("")
@role_required(ROLE_FACULTY_CONSULTANT)
def faculty_consultant_home():
    consultant = faculty_consultant_profile(current_user())
    payload = {
        "role": "faculty_consultant",
        "faculty_id": consultant.faculty_id,
        "workflows": [
            "/faculty-consultant/import/allocation",
            "/faculty-consultant/groups/manage",
            "/faculty-consultant/coordinators/manage",
            "/faculty-consultant/students/search",
            "/faculty-consultant/mentors/search",
            "/faculty-consultant/logs",
            "/faculty-consultant/communicate",
            "/faculty-consultant/time-slots",
            "/faculty-consultant/appointments/invite",
            "/faculty-consultant/appointments/requests",
            "/faculty-consultant/export/records",
        ],
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_home.html",
        title="Faculty Consultant Home",
        subtitle="Manage students, mentors, groups, cases, and records in your faculty.",
        actions=[
            {"label": "Import Students and Mentor Allocation", "description": "Bulk import student-group-mentor allocation.", "url": url_for("import_export.allocation_import"), "button": "Import"},
            {"label": "Change Mentor / Update Group Members", "description": "Change mentor or group members.", "url": url_for("faculty_consultant.group_management")},
            {"label": "Designate Coordinators", "description": "Assign coordinators to departments.", "url": url_for("faculty_consultant.coordinator_management")},
            {"label": "Search Student Information", "description": "Find student records.", "url": url_for("faculty_consultant.search_students")},
            {"label": "Search Mentor Information", "description": "Find mentor records.", "url": url_for("faculty_consultant.search_mentors")},
            {"label": "View Log Information", "description": "View student activity logs.", "url": url_for("faculty_consultant.view_faculty_logs")},
            {"label": "Communicate", "description": "Send and receive messages.", "url": url_for("faculty_consultant.communicate")},
            {"label": "Export Records", "description": "Export interview records.", "url": url_for("import_export.faculty_consultant_export"), "button": "Export"},
        ],
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/students/search")
@role_required(ROLE_FACULTY_CONSULTANT)
def search_students():
    user = current_user()
    try:
        students = search_students_for_faculty_consultant(
            user,
            student_id=request.args.get("student_id"),
            academic_year=request.args.get("academic_year"),
            mentor_name=request.args.get("mentor_name"),
        )
    except ValueError:
        students = []
    rows = [student_summary(student) for student in students]
    if wants_json_response():
        return jsonify({"students": rows})
    has_filter = any(request.args.get(name) for name in ("student_id", "academic_year", "mentor_name"))
    if has_filter and len(rows) == 1:
        return redirect(url_for("faculty_consultant.student_detail", student_id=rows[0]["student_id"]))
    return render_template(
        "search_page.html",
        title="Search student information",
        subtitle="Faculty-scoped student search.",
        fields=[
            {"name": "student_id", "label": "Student ID", "placeholder": "Example: 9000000091"},
        ],
        secondary_fields=[
            {"name": "academic_year", "label": "Academic year"},
            {"name": "mentor_name", "label": "Mentor name"},
        ],
        columns=_student_columns(),
        rows=rows,
        searched=bool(request.args),
        reference_rows=_student_reference_rows(user),
        reference_title="Faculty student reference",
        detail_endpoint="faculty_consultant.student_detail",
        detail_label="View Student Info",
        detail_column_label="Student Info",
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/mentors/search")
@role_required(ROLE_FACULTY_CONSULTANT)
def search_mentors():
    keyword = (request.args.get("keyword") or "").strip()
    if keyword:
        return redirect(url_for("faculty_consultant.search_mentor_results", keyword=keyword))
    user = current_user()
    if wants_json_response():
        return jsonify({"mentors": []})
    return render_template(
        "search_mentor_page.html",
        title="Search mentor information",
        subtitle="Faculty-scoped mentor search.",
        rows=[],
        searched=False,
        reference_rows=_mentor_reference_rows(user),
        reference_title="Faculty mentor reference",
        form_action=url_for("faculty_consultant.search_mentor_results"),
        show_reference_rows=True,
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/mentors/results")
@role_required(ROLE_FACULTY_CONSULTANT)
def search_mentor_results():
    user = current_user()
    keyword = (request.args.get("keyword") or "").strip()
    has_search = bool(keyword)
    mentors = search_mentors_for_faculty_consultant(
        user,
        keyword=keyword,
    )
    if not has_search:
        flash("Please enter a mentor name, email account, or group ID before searching.", "warning")
        return redirect(url_for("faculty_consultant.search_mentors"))
    rows = [_mentor_search_row(mentor, "faculty_consultant.group_members") for mentor in mentors]
    if wants_json_response():
        return jsonify({"mentors": rows})
    return render_template(
        "search_mentor_page.html",
        title="Mentor Search Results",
        subtitle=f"Results for: {keyword}",
        rows=rows,
        searched=True,
        reference_rows=[],
        reference_title="Faculty mentor reference",
        form_action=url_for("faculty_consultant.search_mentor_results"),
        show_reference_rows=False,
        back_url=url_for("faculty_consultant.search_mentors"),
        back_label="Back to Mentor Search",
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )



@faculty_consultant_bp.route("/students/<student_id>")
@role_required(ROLE_FACULTY_CONSULTANT)
def student_detail(student_id):
    user = current_user()
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_faculty_consultant_access_student(user, student):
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
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/students/<student_id>/records")
@role_required(ROLE_FACULTY_CONSULTANT)
def student_records_readonly(student_id):
    user = current_user()
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_faculty_consultant_access_student(user, student):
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
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
        back_url=url_for("faculty_consultant.student_detail", student_id=student.student_id),
    )


@faculty_consultant_bp.route("/groups/<int:group_id>/members")
@role_required(ROLE_FACULTY_CONSULTANT)
def group_members(group_id):
    user = current_user()
    group = get_or_400(MCPGroup, group_id, "Group ID")
    if not can_faculty_consultant_access_group(user, group):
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
        student_endpoint="faculty_consultant.student_detail",
        action_label="View Student Info",
        keyword=keyword,
        back_url=_mentor_search_back_url(keyword),
        back_label="Back to Mentor Search Results" if keyword else "Back to Mentor Search",
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/groups/manage")
@role_required(ROLE_FACULTY_CONSULTANT)
def group_management():
    user = current_user()
    groups = [
        group
        for group in MCPGroup.query.order_by(MCPGroup.academic_year.desc(), MCPGroup.group_code).all()
        if can_faculty_consultant_access_group(user, group)
    ]
    available_mentors = [
        mentor
        for mentor in Mentor.query.order_by(Mentor.faculty_member_id).all()
        if can_faculty_consultant_access_mentor(user, mentor)
        and _mentor_is_available_for_assignment(mentor)
    ]
    faculty_students = [
        student
        for student in Student.query.filter_by(status="active").order_by(Student.student_id).all()
        if can_faculty_consultant_access_student(user, student)
    ]
    return render_template(
        "group_management.html",
        groups=groups,
        available_mentors=available_mentors,
        faculty_students=faculty_students,
        group_rows=_group_context_rows(groups),
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/groups/mentor-change", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def change_group_mentor_form():
    return _change_group_mentor(parse_int(request.form.get("group_id"), "Group ID"))


@faculty_consultant_bp.route("/groups/<int:group_id>/mentor", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def change_group_mentor(group_id):
    return _change_group_mentor(group_id)


def _change_group_mentor(group_id):
    user = current_user()
    data = request_data(request)
    group = get_or_400(MCPGroup, group_id, "Group ID")
    if not can_faculty_consultant_access_group(user, group):
        abort(403)
    mentor = get_or_400(Mentor, data.get("mentor_id"), "Mentor ID")
    if group.current_mentor_id == mentor.faculty_member_id:
        abort(400, f"Mentor {mentor.faculty_member_id} is already the active mentor of group {group.group_code}.")
    if not _mentor_is_available_for_assignment(mentor):
        abort(400, "This mentor already has an active MCP group.")
    if not _mentor_matches_group(mentor, group):
        abort(400, f"Mentor {mentor.faculty_member.name} does not belong to major {group.major.name}.")
    group.change_mentor(mentor)
    mentor.assign_major(group.major)
    db.session.commit()
    return updated_html_or_json(
        {"group_id": group.id, "mentor_id": group.current_mentor_id},
        "faculty_consultant.group_management",
        success_message="Group mentor changed successfully.",
    )


def _mentor_is_available_for_assignment(mentor):
    return mentor is not None and mentor.is_active and not mentor.get_active_groups()


def _mentor_matches_group(mentor, group):
    return (
        mentor is not None
        and group is not None
        and mentor.major_id is not None
        and group.major_id is not None
        and mentor.major_id == group.major_id
    )


@faculty_consultant_bp.route("/groups/students/add", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def add_student_to_group_form():
    return _add_student_to_group(parse_int(request.form.get("group_id"), "Group ID"))


@faculty_consultant_bp.route("/groups/<int:group_id>/students", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def add_student_to_group(group_id):
    return _add_student_to_group(group_id)


def _add_student_to_group(group_id):
    user = current_user()
    data = request_data(request)
    group = get_or_400(MCPGroup, group_id, "Group ID")
    student = get_string_pk_or_400(Student, data.get("student_id"), "Student ID")
    if not can_faculty_consultant_access_group(user, group) or not can_faculty_consultant_access_student(user, student):
        abort(403)
    if group.has_student(student):
        abort(400, f"Student {student.student_id} is already an active member of group {group.group_code}.")
    _close_other_current_memberships(student, group)
    group.add_student(student)
    db.session.commit()
    return updated_html_or_json(
        {"group_id": group.id, "student_id": student.student_id, "status": "active"},
        "faculty_consultant.group_management",
        success_message="Student added to group successfully.",
    )


def _close_other_current_memberships(student, target_group):
    for membership in list(student.group_memberships):
        if not (membership.is_current and membership.status == "active"):
            continue
        if membership.group_id == target_group.id:
            continue
        if membership.academic_year == target_group.academic_year:
            membership.close(status="reassigned")


@faculty_consultant_bp.route("/groups/students/remove", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def remove_student_from_group_form():
    return _remove_student_from_group(parse_int(request.form.get("group_id"), "Group ID"), request.form.get("student_id"))


@faculty_consultant_bp.route("/groups/<int:group_id>/students/<student_id>", methods=["DELETE", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def remove_student_from_group(group_id, student_id):
    return _remove_student_from_group(group_id, student_id)


def _remove_student_from_group(group_id, student_id):
    user = current_user()
    group = get_or_400(MCPGroup, group_id, "Group ID")
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_faculty_consultant_access_group(user, group) or not can_faculty_consultant_access_student(user, student):
        abort(403)
    if not group.has_student(student):
        abort(400, f"Student {student.student_id} is not an active member of group {group.group_code}.")
    group.remove_student(student)
    db.session.commit()
    return updated_html_or_json(
        {"group_id": group.id, "student_id": student.student_id, "status": "removed"},
        "faculty_consultant.group_management",
        success_message="Student removed from group successfully.",
    )


@faculty_consultant_bp.route("/coordinators/manage")
@role_required(ROLE_FACULTY_CONSULTANT)
def coordinator_management():
    consultant = faculty_consultant_profile(current_user())
    departments = []
    coordinators = []
    if consultant and consultant.faculty:
        departments = sorted(consultant.faculty.departments, key=lambda item: item.name)
        coordinators = MCPCoordinator.query.order_by(MCPCoordinator.department_id).all()
    coordinator_candidates = _coordinator_candidates()
    return render_template(
        "coordinator_setup.html",
        departments=departments,
        coordinators=coordinators,
        faculty_members=coordinator_candidates[:50],
        faculty_member_count=len(coordinator_candidates),
        department_rows=_department_coordinator_rows(departments),
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/coordinators/assign", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def designate_coordinator_form():
    return _designate_coordinator(parse_int(request.form.get("department_id"), "Department ID"))


@faculty_consultant_bp.route("/departments/<int:department_id>/coordinator", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def designate_coordinator(department_id):
    return _designate_coordinator(department_id)


def _designate_coordinator(department_id):
    user = current_user()
    consultant = faculty_consultant_profile(user)
    data = request_data(request)
    faculty_member = get_or_400(FacultyMember, data.get("faculty_member_id"), "Faculty member ID")
    _ensure_valid_faculty_member(faculty_member)
    if faculty_member.faculty_consultant_profile is not None:
        abort(400, "Faculty Consultant accounts cannot be designated as MCP Coordinator.")
    departments = consultant.faculty.departments if consultant and consultant.faculty else []
    target_department = next((item for item in departments if item.id == department_id), None)
    if target_department is None:
        abort(403)
    for existing in MCPCoordinator.query.filter_by(department_id=target_department.id, status="active").all():
        if existing.faculty_member_id != faculty_member.faculty_member_id:
            existing.status = "inactive"
    coordinator = faculty_member.coordinator_profile or MCPCoordinator(faculty_member=faculty_member)
    coordinator.assign_department(target_department)
    db.session.add(coordinator)
    db.session.commit()
    return updated_html_or_json(
        {"faculty_member_id": coordinator.faculty_member_id, "department_id": coordinator.department_id},
        "faculty_consultant.coordinator_management",
        success_message="MCP Coordinator saved successfully.",
    )


@faculty_consultant_bp.route("/coordinators/<int:faculty_member_id>/deactivate", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def deactivate_coordinator(faculty_member_id):
    user = current_user()
    consultant = faculty_consultant_profile(user)
    coordinator = get_or_400(MCPCoordinator, faculty_member_id, "Coordinator ID")
    department = coordinator.department
    if (
        consultant is None
        or consultant.faculty_id is None
        or department is None
        or department.faculty_id != consultant.faculty_id
    ):
        abort(403)
    coordinator.status = "inactive"
    db.session.commit()
    return updated_html_or_json(
        {"faculty_member_id": coordinator.faculty_member_id, "status": coordinator.status},
        "faculty_consultant.coordinator_management",
        success_message="MCP Coordinator deactivated successfully.",
    )


@faculty_consultant_bp.route("/time-slots", methods=["GET", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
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
            update_endpoint="faculty_consultant.update_time_slot",
            cancel_endpoint="faculty_consultant.cancel_time_slot",
            home_url=url_for("faculty_consultant.faculty_consultant_home"),
        )
    slot = create_faculty_member_time_slot(member, request_data(request))
    db.session.commit()
    return created_html_or_json(slot_summary(slot), "faculty_consultant.time_slots", success_message="Time slot created successfully.")


@faculty_consultant_bp.route("/time-slots/<int:slot_id>/update", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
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
    return updated_html_or_json(slot_summary(slot), "faculty_consultant.time_slots", success_message="Time slot updated successfully.")


@faculty_consultant_bp.route("/time-slots/<int:slot_id>/cancel", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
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
    return updated_html_or_json({"slot_id": slot_id, "status": "deleted"}, "faculty_consultant.time_slots", success_message="Time slot deleted successfully.")


@faculty_consultant_bp.route("/appointments/requests")
@role_required(ROLE_FACULTY_CONSULTANT)
def appointment_requests():
    member = current_user().faculty_member_profile
    appointments = Appointment.query.filter_by(faculty_member_id=member.faculty_member_id).order_by(Appointment.requested_at.desc()).all()
    rows = [appointment_summary(item) for item in appointments]
    if wants_json_response():
        return jsonify({"appointments": rows})
    return render_template(
        "mentor_appointments.html",
        appointments=rows,
        venue_endpoint="faculty_consultant.set_appointment_venue",
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/appointments/<int:appointment_id>/venue", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def set_appointment_venue(appointment_id):
    member = current_user().faculty_member_profile
    appointment = get_or_400(Appointment, appointment_id, "Appointment ID")
    if appointment.faculty_member_id != member.faculty_member_id:
        abort(403)
    inform_appointment_venue(appointment, request_data(request).get("venue"), current_user())
    db.session.commit()
    return updated_html_or_json(appointment_summary(appointment), "faculty_consultant.appointment_requests", success_message="Appointment venue saved successfully.")


@faculty_consultant_bp.route("/appointments/invite", methods=["GET", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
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
            subtitle=f"Invite one or more faculty students to choose an available 30-minute time slot. Available slots: {available_count}.",
            action_url=url_for("faculty_consultant.invite_appointment"),
            target_label="Student ID(s)",
            target_name="student_ids",
            target_placeholder="9000000091 or 9000000091,9000000092",
            default_content="Please log in to the Mentor Caring System and choose one of my available appointment time slots.",
            button_label="Send Invitation",
            target_reference_rows=_student_reference_rows(user),
            target_reference_title="Faculty student reference",
            home_url=url_for("faculty_consultant.faculty_consultant_home"),
        )
    data = request_data(request)
    student_ids = _split_values(data.get("student_ids") or data.get("student_id"))
    if not student_ids:
        abort(400, "At least one Student ID is required.")
    messages = []
    for student_id in student_ids:
        student = get_string_pk_or_400(Student, student_id, "Student ID")
        if not can_faculty_consultant_access_student(user, student):
            abort(403)
        messages.append(create_message(user, student.user, data.get("content"), message_type=Message.TYPE_APPOINTMENT_INVITATION))
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "faculty_consultant.invite_appointment",
        success_message="Appointment invitation sent successfully.",
    )


@faculty_consultant_bp.route("/logs")
@role_required(ROLE_FACULTY_CONSULTANT)
def view_faculty_logs():
    user = current_user()
    raw_student_id = (request.args.get("student_id") or "").strip()
    searched = bool(raw_student_id)
    logs = []
    student_id = None
    warning_message = None
    if searched:
        try:
            students = search_students_for_faculty_consultant(user, student_id=raw_student_id)
        except ValueError:
            students = []
            student = None
        else:
            student = Student.query.get(raw_student_id)
            if student is not None and not can_faculty_consultant_access_student(user, student):
                warning_message = f"Student {raw_student_id} is not in your faculty."
        if students:
            student_id = students[0].student_id
            logs = [
                log_summary(log)
                for log in LogActivity.query
                .filter_by(student_id=student_id)
                .order_by(LogActivity.login_time.desc())
                .all()
            ]
    show_reference_rows = (not searched) or warning_message is not None or not logs
    if wants_json_response():
        return jsonify({"logs": logs, "student_id": student_id, "searched": searched, "warning": warning_message})
    return render_template(
        "logs.html",
        title="View log information",
        subtitle="Student log information in your faculty. Search by Student ID to view one student.",
        logs=logs,
        log_search_enabled=True,
        show_all_when_not_searched=False,
        searched=searched,
        student_id=raw_student_id,
        warning_message=warning_message,
        show_reference_rows=show_reference_rows,
        reference_rows=_student_log_reference_rows(user),
        reference_title="Faculty student reference",
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/communicate")
@role_required(ROLE_FACULTY_CONSULTANT)
def communicate():
    user = current_user()
    return render_template(
        "message_form.html",
        subtitle="Send a message to faculty students or MCP Coordinators.",
        action_url=url_for("faculty_consultant.message_scoped_user"),
        recipient_options=[
            {"value": "student", "label": "Student(s) in my faculty"},
            {"value": "coordinator", "label": "MCP Coordinator in my faculty"},
        ],
        recipient_placeholder="Student IDs, or coordinator faculty-member ID/account/email",
        recipient_examples="Student examples: 9000000091,9000000092. Coordinator examples: 5, coord1, coord1@example.edu.",
        appointment_links=[
            {"label": "Time Slots", "url": url_for("faculty_consultant.time_slots")},
            {"label": "Appointment Invitation", "url": url_for("faculty_consultant.invite_appointment")},
            {"label": "Appointment Requests", "url": url_for("faculty_consultant.appointment_requests")},
        ],
        recipient_reference_sections=[
            {"title": "Faculty students", "rows": _student_reference_rows(user)},
            {"title": "Faculty coordinators", "rows": _coordinator_reference_rows(user)},
        ],
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@faculty_consultant_bp.route("/messages", methods=["POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def message_scoped_user():
    user = current_user()
    data = request_data(request)
    recipient_type = clean_text(data.get("recipient_type"), required=False, field_name="Recipient type") or "student"
    raw_recipient = data.get("recipient") or data.get("student_id")
    messages = []

    if recipient_type == "student":
        for student_id in _split_values(raw_recipient):
            receiver = get_string_pk_or_400(Student, student_id, "Student ID")
            if not can_faculty_consultant_access_student(user, receiver):
                abort(403)
            messages.append(create_message(user, receiver.user, data.get("content")))
    elif recipient_type == "coordinator":
        coordinator = _find_coordinator_for_faculty_consultant(user, raw_recipient)
        messages.append(create_message(user, coordinator.faculty_member.user, data.get("content")))
    else:
        abort(400, "Recipient type must be student or coordinator.")

    if not messages:
        abort(400, "At least one valid recipient is required.")
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "faculty_consultant.communicate",
        success_message="Message sent successfully.",
    )


def _split_values(raw_value):
    if raw_value is None:
        return []
    return [item.strip() for item in str(raw_value).replace("\n", ",").split(",") if item.strip()]


def _find_faculty_member_by_text(raw_value):
    text = clean_text(raw_value, required=True, field_name="Recipient")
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


def _find_coordinator_for_faculty_consultant(user, raw_value):
    member = _find_faculty_member_by_text(raw_value)
    coordinator = getattr(member, "coordinator_profile", None) if member is not None else None
    consultant = faculty_consultant_profile(user)
    department = getattr(coordinator, "department", None)
    if (
        coordinator is None
        or not coordinator.is_active
        or consultant is None
        or consultant.faculty_id is None
        or department is None
        or department.faculty_id != consultant.faculty_id
    ):
        abort(400, "Recipient is not an active MCP Coordinator in your faculty.")
    return coordinator


def _student_columns():
    return [
        {"key": "student_id", "label": "Student ID"},
        {"key": "name", "label": "Name"},
        {"key": "academic_status", "label": "Status"},
        {"key": "group_code", "label": "Group"},
        {"key": "academic_year", "label": "Academic Year"},
        {"key": "mentor_name", "label": "Mentor"},
        {"key": "major", "label": "Major"},
        {"key": "department", "label": "Department"},
    ]


def _mentor_columns():
    return [
        {"key": "faculty_member_id", "label": "Mentor ID"},
        {"key": "name", "label": "Name"},
        {"key": "email", "label": "Email"},
        {"key": "office", "label": "Office"},
        {"key": "group_display", "label": "Group ID / Academic Year"},
        {"key": "group_links", "label": "Members", "type": "links"},
    ]


def _mentor_search_row(mentor, group_endpoint):
    row = mentor_summary(mentor)
    accessible_groups = [
        group for group in mentor.get_active_groups()
        if can_faculty_consultant_access_group(current_user(), group)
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


def _ensure_valid_faculty_member(faculty_member):
    if faculty_member is None or faculty_member.user is None:
        abort(400, "Faculty member account does not exist.")
    if faculty_member.user.user_type != User.TYPE_FACULTY_MEMBER:
        abort(400, "Coordinator must be an existing faculty-member/staff account, not a student account.")


def _coordinator_candidates():
    return [
        member
        for member in FacultyMember.query.order_by(FacultyMember.name).all()
        if member.faculty_consultant_profile is None
    ]


def _student_reference_rows(user):
    rows = []
    for student in Student.query.filter_by(status="active").order_by(Student.student_id).all():
        if not can_faculty_consultant_access_student(user, student):
            continue
        row = student_summary(student)
        row["reference_url"] = url_for("faculty_consultant.search_students", student_id=row["student_id"])
        rows.append(row)
    return rows


def _student_log_reference_rows(user):
    rows = []
    for student in Student.query.filter_by(status="active").order_by(Student.student_id).all():
        if not can_faculty_consultant_access_student(user, student):
            continue
        row = student_summary(student)
        row["reference_url"] = url_for(
            "faculty_consultant.view_faculty_logs",
            student_id=row["student_id"],
        )
        rows.append(row)
    return rows


def _mentor_reference_rows(user):
    rows = []
    for mentor in Mentor.query.order_by(Mentor.faculty_member_id).all():
        if not can_faculty_consultant_access_mentor(user, mentor):
            continue
        row = mentor_summary(mentor)
        row["reference_url"] = url_for(
            "faculty_consultant.search_mentors",
            keyword=row["name"] or row["faculty_member_id"],
        )
        rows.append(row)
    return rows


def _group_members_url(group_id, keyword):
    if group_id is None:
        return url_for("faculty_consultant.search_mentors")
    if keyword:
        return url_for("faculty_consultant.group_members", group_id=group_id, keyword=keyword)
    return url_for("faculty_consultant.group_members", group_id=group_id)


def _mentor_search_back_url(keyword):
    if keyword:
        return url_for("faculty_consultant.search_mentor_results", keyword=keyword)
    return url_for("faculty_consultant.search_mentors")


def _student_detail_back_context():
    origin = (request.args.get("origin") or "").strip()
    group_id = request.args.get("group_id")
    keyword = (request.args.get("keyword") or "").strip()
    query_student_id = (request.args.get("student_id") or "").strip()
    detail_student_id = str((request.view_args or {}).get("student_id") or "").strip()
    back_query = {}
    if origin == "mentor_group" and group_id:
        return (
            _group_members_url(group_id, keyword),
            "Back to Group Members",
            {"origin": origin, "group_id": group_id, **({"keyword": keyword} if keyword else {})},
        )
    if origin == "logs":
        target_student_id = query_student_id or detail_student_id
        back_query = {
            "origin": origin,
            **({"student_id": target_student_id} if target_student_id else {}),
        }
        return (
            url_for("faculty_consultant.view_faculty_logs", **({"student_id": target_student_id} if target_student_id else {})),
            "Back to View Log Information",
            back_query,
        )
    if request.args.get("academic_year"):
        back_query = {}
    return (
        url_for("faculty_consultant.search_students"),
        "Back to Search Page",
        back_query,
    )


def _coordinator_reference_rows(user):
    consultant = faculty_consultant_profile(user)
    rows = []
    for coordinator in MCPCoordinator.query.order_by(MCPCoordinator.department_id).all():
        department = getattr(coordinator, "department", None)
        if (
            consultant is not None
            and consultant.faculty_id is not None
            and coordinator.is_active
            and department is not None
            and department.faculty_id == consultant.faculty_id
        ):
            rows.append(
                {
                    "student_id": coordinator.faculty_member_id,
                    "name": coordinator.faculty_member.name,
                    "group_code": department.name,
                    "major": "-",
                    "department": department.name,
                    "email": coordinator.faculty_member.email,
                }
            )
    return rows


def _group_context_rows(groups):
    rows = []
    for group in groups:
        rows.append(
            {
                "id": group.id,
                "group_code": group.group_code,
                "academic_year": group.academic_year,
                "major": getattr(getattr(group, "major", None), "name", None),
                "major_id": group.major_id,
                "current_mentor_id": group.current_mentor_id,
                "current_mentor_name": getattr(getattr(group.current_mentor, "faculty_member", None), "name", None),
                "active_students": [f"{student.student_id} {student.name}" for student in group.get_active_students()],
            }
        )
    return rows


def _department_coordinator_rows(departments):
    rows = []
    for department in departments:
        coordinator = department.get_active_coordinator()
        rows.append(
            {
                "department_id": department.id,
                "department_name": department.name,
                "coordinator_name": getattr(getattr(coordinator, "faculty_member", None), "name", None),
                "coordinator_email": getattr(getattr(coordinator, "faculty_member", None), "email", None),
                "coordinator_status": getattr(coordinator, "status", None),
            }
        )
    return rows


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
