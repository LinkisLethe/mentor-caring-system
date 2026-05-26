from flask import Blueprint, abort, jsonify, render_template, request, url_for

from app import db
from app.models import Message, TimeSlot
from app.controller.ui_helpers import created_html_or_json, wants_json_response
from app.models.mappers.serialization_mapper import appointment_summary, mentor_summary, slot_summary, student_summary
from app.controller.workflow_controller import (
    create_message,
    log_student_function,
    request_appointment,
    request_data,
)
from app.utils.access_control import (
    ROLE_STUDENT,
    assigned_student_required,
    can_student_access_mentor,
    current_user,
    role_required,
    student_from_user_or_404,
)
from app.utils.form_validation import get_or_400


student_bp = Blueprint("student", __name__, url_prefix="/student")


@student_bp.route("")
@role_required(ROLE_STUDENT)
@assigned_student_required
def student_home():
    user = current_user()
    student = student_from_user_or_404(user)
    group = student.get_current_group()
    if group is None:
        return render_template(
            "warning.html",
            message="You are not assigned to an MCP group. Please contact staff.",
        ), 403
    data = student_summary(student)
    payload = {"role": "student", "student": data}
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "student_home.html",
        title="Student Home",
        subtitle="View your MCP information, messages, and appointments.",
        student=data,
        labels=_student_home_labels(),
        actions=[
            {"label": "Check Mentor Info", "description": "View your mentor details.", "url": url_for("student.my_mentor")},
            {"label": "Communication", "description": "Send messages, view available slots, and make appointments.", "url": url_for("student.communicate")},
        ],
        home_url=url_for("student.student_home"),
    )


@student_bp.route("/me")
@role_required(ROLE_STUDENT)
@assigned_student_required
def my_information():
    user = current_user()
    student = student_from_user_or_404(user)
    log_student_function(user, "view_own_information")
    db.session.commit()
    data = student_summary(student)
    if wants_json_response():
        return jsonify({"student": data})
    return render_template(
        "student_info.html",
        student=data,
        labels=_student_labels(),
        home_url=url_for("student.student_home"),
    )


@student_bp.route("/mentor")
@role_required(ROLE_STUDENT)
@assigned_student_required
def my_mentor():
    user = current_user()
    student = student_from_user_or_404(user)
    group = student.get_current_group()
    mentor = getattr(group, "current_mentor", None)
    if mentor is None or not can_student_access_mentor(user, mentor):
        abort(403)
    log_student_function(user, "check_mentor_basic_information")
    db.session.commit()
    data = mentor_summary(mentor)
    if wants_json_response():
        return jsonify({"mentor": data})
    return render_template("mentor_info.html", mentor=data, home_url=url_for("student.student_home"))


@student_bp.route("/time-slots")
@role_required(ROLE_STUDENT)
@assigned_student_required
def mentor_time_slots():
    user = current_user()
    student = student_from_user_or_404(user)
    slots = _available_slots_for_student(user, student)
    log_student_function(user, "view_mentor_available_time_slots")
    db.session.commit()
    rows = [slot_summary(slot) for slot in slots]
    if wants_json_response():
        return jsonify({"time_slots": rows, "invitations": _appointment_invitation_rows(user, student)})
    return render_template(
        "time_slots.html",
        title="View available invited time slots",
        subtitle="Only time slots from hosts who have already sent you an appointment invitation are shown here.",
        slots=rows,
        allow_create=False,
        invitation_rows=_appointment_invitation_rows(user, student),
        home_url=url_for("student.student_home"),
    )


@student_bp.route("/appointments", methods=["GET", "POST"])
@role_required(ROLE_STUDENT)
@assigned_student_required
def appointments():
    user = current_user()
    student = student_from_user_or_404(user)
    if request.method == "GET":
        log_student_function(user, "view_appointments")
        db.session.commit()
        rows = [appointment_summary(item) for item in student.appointments]
        invitations = _appointment_invitation_rows(user, student)
        slots = [slot_summary(slot) for slot in _available_slots_for_student(user, student)]
        if wants_json_response():
            return jsonify({"appointments": rows, "available_slots": slots, "invitations": invitations})
        return render_template(
            "student_appointments.html",
            appointments=rows,
            slots=slots,
            invitations=invitations,
            home_url=url_for("student.student_home"),
        )

    data = request_data(request)
    slot = get_or_400(TimeSlot, data.get("slot_id"), "Slot ID")
    if slot.slot_status != TimeSlot.STATUS_AVAILABLE:
        abort(400, "This slot is no longer available.")
    if not _can_student_access_slot(user, student, slot):
        abort(403, "You can only book slots from hosts who invited you.")
    appointment = request_appointment(student, slot)
    log_student_function(user, "request_appointment")
    db.session.commit()
    return created_html_or_json(appointment_summary(appointment), "student.appointments", success_message="Appointment request submitted successfully.")


@student_bp.route("/communicate")
@role_required(ROLE_STUDENT)
@assigned_student_required
def communicate():
    user = current_user()
    student = student_from_user_or_404(user)
    group = student.get_current_group()
    mentor = getattr(group, "current_mentor", None)
    mentor_data = mentor_summary(mentor) if mentor is not None else {}
    return render_template(
        "message_form.html",
        page_title="Communication",
        subtitle="Send a message to your mentor.",
        action_url=url_for("student.message_mentor"),
        target_label=None,
        target_name=None,
        current_mentor=mentor_data,
        appointment_links=[
            {"label": "Make Appointment", "url": url_for("student.appointments")},
        ],
        home_url=url_for("student.student_home"),
    )


@student_bp.route("/messages", methods=["POST"])
@role_required(ROLE_STUDENT)
@assigned_student_required
def message_mentor():
    user = current_user()
    student = student_from_user_or_404(user)
    group = student.get_current_group()
    mentor = getattr(group, "current_mentor", None)
    if mentor is None or not can_student_access_mentor(user, mentor):
        abort(403)
    message = create_message(user, mentor.faculty_member.user, request_data(request).get("content"))
    log_student_function(user, "message_mentor")
    db.session.commit()
    return created_html_or_json({"message_id": message.message_id}, "student.communicate", success_message="Message sent successfully.")


def _student_labels():
    return [
        ("student_id", "Student ID"),
        ("name", "Name"),
        ("email", "Email"),
        ("academic_status", "Status"),
        ("group_code", "Group"),
        ("academic_year", "Academic Year"),
        ("mentor_name", "Mentor"),
        ("major", "Major"),
        ("department", "Department"),
        ("faculty", "Faculty"),
    ]


def _student_home_labels():
    return [
        ("student_id", "Student ID"),
        ("name", "Name"),
        ("email", "Email"),
        ("academic_status", "Status"),
        ("group_display", "Group ID"),
        ("mentor_name", "Mentor"),
        ("major", "Major"),
        ("department", "Department"),
        ("faculty", "Faculty"),
    ]


def _available_slots_for_student(user, student):
    invited_member_ids = _invited_host_member_ids(user, student)
    return [
        slot
        for slot in TimeSlot.query.filter_by(slot_status=TimeSlot.STATUS_AVAILABLE).order_by(TimeSlot.start_time).all()
        if _can_student_access_slot(user, student, slot, invited_member_ids=invited_member_ids)
    ]


def _can_student_access_slot(user, student, slot, invited_member_ids=None):
    member = getattr(slot, "faculty_member", None)
    if member is None and slot.mentor is not None:
        member = slot.mentor.faculty_member
    if member is None:
        return False
    if invited_member_ids is None:
        invited_member_ids = _invited_host_member_ids(user, student)
    if member.faculty_member_id not in invited_member_ids:
        return False
    mentor = getattr(member, "mentor_profile", None)
    if mentor is not None and mentor.is_active and can_student_access_mentor(user, mentor):
        return True
    group = student.get_current_group()
    major = getattr(group, "major", None)
    department = getattr(major, "department", None)
    faculty = getattr(department, "faculty", None)
    consultant = getattr(member, "faculty_consultant_profile", None)
    if consultant is not None and consultant.is_active and faculty is not None:
        return consultant.faculty_id == faculty.id
    coordinator = getattr(member, "coordinator_profile", None)
    if coordinator is not None and coordinator.is_active and department is not None:
        return coordinator.department_id == department.id
    return False


def _invited_host_member_ids(user, student):
    host_ids = set()
    for message in Message.query.filter_by(
        receiver_id=user.id,
        message_type=Message.TYPE_APPOINTMENT_INVITATION,
    ).order_by(Message.sent_at.desc()).all():
        sender_member = getattr(message.sender, "faculty_member_profile", None)
        if sender_member is None:
            continue
        host_ids.add(sender_member.faculty_member_id)
    return host_ids


def _appointment_invitation_rows(user, student):
    rows = []
    seen = set()
    for message in Message.query.filter_by(
        receiver_id=user.id,
        message_type=Message.TYPE_APPOINTMENT_INVITATION,
    ).order_by(Message.sent_at.desc()).all():
        sender_member = getattr(message.sender, "faculty_member_profile", None)
        if sender_member is None or sender_member.faculty_member_id in seen:
            continue
        seen.add(sender_member.faculty_member_id)
        role = "Faculty member"
        if getattr(sender_member, "mentor_profile", None) is not None and sender_member.mentor_profile.is_active:
            role = "Mentor"
        elif getattr(sender_member, "faculty_consultant_profile", None) is not None and sender_member.faculty_consultant_profile.is_active:
            role = "Faculty Consultant"
        elif getattr(sender_member, "coordinator_profile", None) is not None and sender_member.coordinator_profile.is_active:
            role = "MCP Coordinator"
        rows.append(
            {
                "host_name": sender_member.name,
                "host_role": role,
                "host_email": sender_member.email,
                "sent_at": message.sent_at.strftime("%Y-%m-%d %H:%M:%S") if message.sent_at else "-",
                "content": message.content,
            }
        )
    return rows
