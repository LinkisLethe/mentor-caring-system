from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app import db
from app.models import Appointment, InterviewRecord, Message, SpecialCase, Student, TimeSlot
from app.controller.ui_helpers import created_html_or_json, updated_html_or_json, wants_json_response
from app.models.mappers.query_mapper import search_students_for_mentor
from app.models.mappers.serialization_mapper import (
    appointment_summary,
    case_summary,
    mentor_summary,
    record_summary,
    slot_summary,
    student_history_sections,
    student_summary,
)
from app.controller.workflow_controller import (
    cancel_available_time_slot,
    create_interview_record,
    create_message,
    create_time_slot,
    inform_appointment_venue,
    request_data,
    submit_special_case,
    update_available_time_slot,
    update_interview_record,
)
from app.utils.access_control import (
    ROLE_MENTOR,
    can_mentor_access_student,
    current_user,
    mentor_profile,
    role_required,
)
from app.utils.form_validation import get_or_400, get_string_pk_or_400


mentor_bp = Blueprint("mentor", __name__, url_prefix="/mentor")


@mentor_bp.route("")
@role_required(ROLE_MENTOR)
def mentor_home():
    mentor = mentor_profile(current_user())
    payload = {
        "role": "mentor",
        "faculty_member_id": mentor.faculty_member_id,
        "workflows": [
            "/mentor/students/search",
            "/mentor/time-slots",
            "/mentor/appointments/invite",
            "/mentor/appointments/requests",
            "/mentor/special-cases",
            "/mentor/communicate",
            "/mentor/export/records",
        ],
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_home.html",
        title="Mentor Home",
        subtitle="Manage your students, records, appointments, and messages.",
        actions=[
            {"label": "Search Students in Own Group", "description": "Find students in your groups.", "url": url_for("mentor.search_students")},
            {"label": "Communicate", "description": "Send and receive messages.", "url": url_for("mentor.communicate")},
            {"label": "Forward Special Cases", "description": "Submit special cases.", "url": url_for("mentor.special_cases")},
            {"label": "Export Records", "description": "Export interview records for all or selected group students.", "url": url_for("import_export.mentor_export"), "button": "Export"},
        ],
        home_url=url_for("mentor.mentor_home"),
    )


@mentor_bp.route("/students/search")
@role_required(ROLE_MENTOR)
def search_students():
    user = current_user()
    mentor = mentor_profile(user)
    student_id = (request.args.get("student_id") or "").strip()
    if not request.args or not student_id:
        students = []
    else:
        try:
            students = search_students_for_mentor(user, student_id=student_id or None)
        except ValueError:
            students = []

    searched = bool(request.args)
    rows = [student_summary(student) for student in students]
    if wants_json_response():
        return jsonify({"students": rows})
    if searched and student_id and len(rows) == 1:
        return redirect(url_for("mentor.student_detail", student_id=rows[0]["student_id"]))
    return render_template(
        "search_page.html",
        title="Search students in own group",
        subtitle="Mentor access is limited to active students in your own group.",
        fields=[{"name": "student_id", "label": "Student ID", "placeholder": "Example: 9000000091"}],
        columns=[
            {"key": "student_id", "label": "Student ID"},
            {"key": "name", "label": "Name"},
            {"key": "academic_status", "label": "Status"},
            {"key": "group_code", "label": "Group"},
            {"key": "major", "label": "Major"},
        ],
        rows=rows,
        searched=searched,
        reference_rows=_mentor_student_reference_rows(mentor),
        reference_title="Current group student reference",
        detail_endpoint="mentor.student_detail",
        detail_label="View / Edit Records",
        detail_column_label="Student Info",
        home_url=url_for("mentor.mentor_home"),
    )


@mentor_bp.route("/students/<student_id>")
@role_required(ROLE_MENTOR)
def student_detail(student_id):
    user = current_user()
    mentor = mentor_profile(user)
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_mentor_access_student(user, student):
        abort(403)
    selected_year = (request.args.get("academic_year") or "").strip() or None
    all_sections = student_history_sections(
        student,
        mentor_id=mentor.faculty_member_id,
    )
    history_sections = student_history_sections(
        student,
        selected_year=selected_year,
        mentor_id=mentor.faculty_member_id,
    )
    year_options = [item["academic_year"] for item in all_sections]
    if wants_json_response():
        return jsonify({"student": student_summary(student), "history": history_sections})
    return render_template(
        "student_detail.html",
        student=student_summary(student),
        labels=_student_detail_labels(),
        history_sections=history_sections,
        academic_year_options=year_options,
        selected_academic_year=selected_year or (year_options[0] if year_options else "all"),
        records_url=url_for("mentor.student_records", student_id=student.student_id),
        records_label="Edit Interview Records",
        back_url=url_for("mentor.search_students"),
        home_url=url_for("mentor.mentor_home"),
    )


@mentor_bp.route("/students/<student_id>/records", methods=["GET", "POST"])
@role_required(ROLE_MENTOR)
def student_records(student_id):
    user = current_user()
    mentor = mentor_profile(user)
    student = get_string_pk_or_400(Student, student_id, "Student ID")
    if not can_mentor_access_student(user, student):
        abort(403)

    if request.method == "GET":
        records = [
            record
            for record in student.interview_records
            if record.mentor_id == mentor.faculty_member_id and record.is_active
        ]
        rows = [record_summary(record) for record in records]
        if wants_json_response():
            return jsonify({"records": rows})
        return render_template(
            "interview_records.html",
            title="Edit interview records",
            subtitle=f"Student ID: {student.student_id} - {student.name}",
            student_id=student_id,
            records=rows,
            modify_record_id=request.args.get("modify_record_id"),
            back_url=url_for("mentor.student_detail", student_id=student.student_id),
            home_url=url_for("mentor.mentor_home"),
        )

    record = create_interview_record(mentor, student, user, request_data(request))
    db.session.commit()
    return created_html_or_json(
        record_summary(record),
        "mentor.student_records",
        success_message="Interview record created successfully.",
        student_id=student_id,
    )


@mentor_bp.route("/students/<student_id>/records/modify", methods=["POST"])
@role_required(ROLE_MENTOR)
def select_record_to_modify(student_id):
    record_ids = request.form.getlist("record_id")
    if len(record_ids) != 1:
        flash("Please select exactly one interview record before clicking Modify.", "warning")
        return redirect(url_for("mentor.student_records", student_id=student_id))
    record = _selected_record_or_403(record_ids[0], student_id)
    return redirect(url_for("mentor.student_records", student_id=student_id, modify_record_id=record.record_id))


@mentor_bp.route("/students/<student_id>/records/delete-selected", methods=["POST"])
@role_required(ROLE_MENTOR)
def delete_selected_records(student_id):
    record_ids = request.form.getlist("record_id")
    if not record_ids:
        flash("Please select at least one interview record before clicking Delete.", "warning")
        return redirect(url_for("mentor.student_records", student_id=student_id))
    for record_id in record_ids:
        _selected_record_or_403(record_id, student_id).delete()
    db.session.commit()
    flash("Selected interview records deleted successfully.", "success")
    return redirect(url_for("mentor.student_records", student_id=student_id))


@mentor_bp.route("/records/<int:record_id>", methods=["PATCH", "POST"])
@role_required(ROLE_MENTOR)
def update_record(record_id):
    user = current_user()
    record = get_or_400(InterviewRecord, record_id, "Record ID")
    if record.mentor_id != mentor_profile(user).faculty_member_id or not can_mentor_access_student(user, record.student):
        abort(403)
    update_interview_record(record, request_data(request))
    db.session.commit()
    return updated_html_or_json(
        record_summary(record),
        "mentor.student_records",
        success_message="Interview record updated successfully.",
        student_id=record.student_id,
    )


@mentor_bp.route("/records/<int:record_id>/delete", methods=["POST", "DELETE"])
@role_required(ROLE_MENTOR)
def delete_record(record_id):
    user = current_user()
    record = get_or_400(InterviewRecord, record_id, "Record ID")
    if record.mentor_id != mentor_profile(user).faculty_member_id or not can_mentor_access_student(user, record.student):
        abort(403)
    student_id = record.student_id
    record.delete()
    db.session.commit()
    return updated_html_or_json(
        {"record_id": record.record_id, "status": record.status},
        "mentor.student_records",
        success_message="Interview record deleted successfully.",
        student_id=student_id,
    )


def _selected_record_or_403(record_id, student_id):
    user = current_user()
    record = get_or_400(InterviewRecord, record_id, "Record ID")
    if (
        record.student_id != student_id
        or record.mentor_id != mentor_profile(user).faculty_member_id
        or not can_mentor_access_student(user, record.student)
        or not record.is_active
    ):
        abort(403)
    return record


@mentor_bp.route("/time-slots", methods=["GET", "POST"])
@role_required(ROLE_MENTOR)
def time_slots():
    mentor = mentor_profile(current_user())
    if request.method == "GET":
        slots = TimeSlot.query.filter(
            TimeSlot.faculty_member_id == mentor.faculty_member_id,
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
            update_endpoint="mentor.update_time_slot",
            cancel_endpoint="mentor.cancel_time_slot",
            back_url=url_for("mentor.communicate"),
            back_label="Back to Communication",
            home_url=url_for("mentor.mentor_home"),
        )

    slot = create_time_slot(mentor, request_data(request))
    db.session.commit()
    return created_html_or_json(slot_summary(slot), "mentor.time_slots", success_message="Time slot created successfully.")


@mentor_bp.route("/time-slots/<int:slot_id>/update", methods=["POST"])
@role_required(ROLE_MENTOR)
def update_time_slot(slot_id):
    member = mentor_profile(current_user()).faculty_member
    slot = get_or_400(TimeSlot, slot_id, "Time slot ID")
    try:
        update_available_time_slot(slot, member, request_data(request))
    except PermissionError:
        abort(403)
    except ValueError as exc:
        abort(400, str(exc))
    db.session.commit()
    return updated_html_or_json(slot_summary(slot), "mentor.time_slots", success_message="Time slot updated successfully.")


@mentor_bp.route("/time-slots/<int:slot_id>/cancel", methods=["POST"])
@role_required(ROLE_MENTOR)
def cancel_time_slot(slot_id):
    member = mentor_profile(current_user()).faculty_member
    slot = get_or_400(TimeSlot, slot_id, "Time slot ID")
    try:
        cancel_available_time_slot(slot, member)
    except PermissionError:
        abort(403)
    except ValueError as exc:
        abort(400, str(exc))
    db.session.commit()
    return updated_html_or_json({"slot_id": slot_id, "status": "deleted"}, "mentor.time_slots", success_message="Time slot deleted successfully.")


@mentor_bp.route("/appointments/requests")
@role_required(ROLE_MENTOR)
def appointment_requests():
    mentor = mentor_profile(current_user())
    appointments = Appointment.query.filter_by(
        faculty_member_id=mentor.faculty_member_id,
    ).order_by(Appointment.requested_at.desc()).all()
    rows = [appointment_summary(item) for item in appointments]
    if wants_json_response():
        return jsonify({"appointments": rows})
    return render_template(
        "mentor_appointments.html",
        appointments=rows,
        back_url=url_for("mentor.communicate"),
        back_label="Back to Communication",
        home_url=url_for("mentor.mentor_home"),
    )


@mentor_bp.route("/appointments/<int:appointment_id>/venue", methods=["POST"])
@role_required(ROLE_MENTOR)
def set_appointment_venue(appointment_id):
    user = current_user()
    appointment = get_or_400(Appointment, appointment_id, "Appointment ID")
    if appointment.faculty_member_id != mentor_profile(user).faculty_member_id:
        abort(403)
    inform_appointment_venue(appointment, request_data(request).get("venue"), user)
    db.session.commit()
    return updated_html_or_json(appointment_summary(appointment), "mentor.appointment_requests", success_message="Appointment venue saved successfully.")


@mentor_bp.route("/appointments/invite", methods=["GET", "POST"])
@role_required(ROLE_MENTOR)
def invite_appointment():
    user = current_user()
    mentor = mentor_profile(user)
    if request.method == "GET":
        available_count = TimeSlot.query.filter_by(
            faculty_member_id=mentor.faculty_member_id,
            slot_status=TimeSlot.STATUS_AVAILABLE,
        ).count()
        return render_template(
            "message_form.html",
            page_title="Send Appointment Invitation",
            subtitle=f"Invite one or more own-group students to choose an available 30-minute time slot. Available slots: {available_count}.",
            action_url=url_for("mentor.invite_appointment"),
            target_label="Student ID(s)",
            target_name="student_ids",
            target_placeholder="9000000091 or 9000000091,9000000092",
            default_content="Please log in to the Mentor Caring System and choose one of my available appointment time slots.",
            button_label="Send Invitation",
            target_reference_rows=_mentor_student_reference_rows(mentor),
            target_reference_title="Current group student reference",
            back_url=url_for("mentor.communicate"),
            back_label="Back to Communication",
            home_url=url_for("mentor.mentor_home"),
        )

    data = request_data(request)
    student_ids = _split_ids(data.get("student_ids") or data.get("student_id"))
    if not student_ids:
        abort(400, "At least one Student ID is required.")

    content = data.get("content")
    messages = []
    for student_id in student_ids:
        student = get_string_pk_or_400(Student, student_id, "Student ID")
        if not can_mentor_access_student(user, student):
            abort(403)
        messages.append(
            create_message(
                user,
                student.user,
                content,
                message_type=Message.TYPE_APPOINTMENT_INVITATION,
            )
        )
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "mentor.time_slots",
        success_message="Appointment invitation sent successfully.",
    )


@mentor_bp.route("/special-cases", methods=["GET", "POST"])
@role_required(ROLE_MENTOR)
def special_cases():
    user = current_user()
    mentor = mentor_profile(user)
    if request.method == "GET":
        cases = SpecialCase.query.filter_by(mentor_id=mentor.faculty_member_id).order_by(SpecialCase.submitted_at.desc()).all()
        rows = [case_summary(case) for case in cases]
        if wants_json_response():
            return jsonify({"special_cases": rows})
        return render_template(
            "special_cases.html",
            title="Forward special cases",
            subtitle="Forward special cases from your own students to the MCP Coordinator.",
            cases=rows,
            allow_create=True,
            student_reference_rows=_mentor_student_reference_rows(mentor),
            forward_endpoint=None,
            home_url=url_for("mentor.mentor_home"),
        )

    data = request_data(request)
    student = get_string_pk_or_400(Student, data.get("student_id"), "Student ID")
    if not can_mentor_access_student(user, student):
        abort(403)
    group = student.get_current_group()
    coordinator = group.major.department.get_active_coordinator() if group and group.major else None
    if coordinator is None:
        abort(400, "No active MCP Coordinator found for this student's department")
    case = submit_special_case(mentor, student, coordinator, user, data.get("description"))
    db.session.commit()
    return created_html_or_json(case_summary(case), "mentor.special_cases", success_message="Special case forwarded successfully.")


@mentor_bp.route("/communicate")
@role_required(ROLE_MENTOR)
def communicate():
    mentor = mentor_profile(current_user())
    return render_template(
        "message_form.html",
        subtitle="Send a message to one or more students in your current group.",
        action_url=url_for("mentor.message_student"),
        target_label="Student ID(s)",
        target_name="student_ids",
        target_placeholder="9000000091 or 9000000091,9000000092",
        target_reference_rows=_mentor_student_reference_rows(mentor),
        target_reference_title="Current group student reference",
        appointment_links=[
            {"label": "Set Available Time Slots", "url": url_for("mentor.time_slots")},
            {"label": "Appointment Invitation", "url": url_for("mentor.invite_appointment")},
            {"label": "Appointment Requests", "url": url_for("mentor.appointment_requests")},
        ],
        home_url=url_for("mentor.mentor_home"),
    )


@mentor_bp.route("/messages", methods=["POST"])
@role_required(ROLE_MENTOR)
def message_student():
    user = current_user()
    data = request_data(request)
    raw_student_ids = data.get("student_ids") or data.get("student_id")
    student_ids = _split_ids(raw_student_ids)
    if not student_ids:
        abort(400, "At least one Student ID is required.")

    messages = []
    for student_id in student_ids:
        student = get_string_pk_or_400(Student, student_id, "Student ID")
        if not can_mentor_access_student(user, student):
            abort(403)
        messages.append(create_message(user, student.user, data.get("content")))
    db.session.commit()
    return created_html_or_json(
        {"message_ids": [message.message_id for message in messages], "sent_count": len(messages)},
        "mentor.communicate",
        success_message="Message sent successfully.",
    )


def _split_ids(raw_value):
    if raw_value is None:
        return []
    return [item.strip() for item in str(raw_value).replace("\n", ",").split(",") if item.strip()]


def _mentor_student_reference_rows(mentor):
    rows = []
    if mentor is None:
        return rows
    seen = set()
    for group in mentor.get_active_groups():
        for student in group.get_active_students():
            if student.student_id in seen:
                continue
            seen.add(student.student_id)
            row = student_summary(student)
            row["reference_url"] = url_for("mentor.search_students", student_id=row["student_id"])
            rows.append(row)
    return sorted(rows, key=lambda item: item["student_id"])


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
