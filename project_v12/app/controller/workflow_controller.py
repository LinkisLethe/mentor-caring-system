from datetime import datetime, timedelta

from app import db
from app.models import Appointment, InterviewRecord, LogActivity, Message, SpecialCase, TimeSlot
from app.controller.notification_controller import notify_message_receiver


def parse_datetime(value, field_name="datetime"):
    if isinstance(value, datetime):
        return value
    if value is None or not str(value).strip():
        raise ValueError(f"{field_name} is required")
    text = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"{field_name} must use YYYY-MM-DD HH:MM or YYYY-MM-DDTHH:MM")


def parse_slot_start(data):
    date_value = str(data.get("date") or "").strip()
    time_value = str(data.get("start_time_only") or "").strip()
    if date_value and time_value:
        try:
            return datetime.strptime(f"{date_value} {time_value}", "%Y-%m-%d %H:%M")
        except ValueError:
            raise ValueError(
                "start_time must use a valid date and 30-minute time such as 2026-05-25 and 09:30"
            )
    return parse_datetime(data.get("start_time"), "start_time")


def request_data(request):
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        data = request.form.to_dict()
    # Normalize plain form data: strip whitespace and keep empty strings as None.
    # This prevents values like " Faculty " and "Faculty" from being treated as
    # different input by validation code.
    normalized = {}
    for key, value in data.items():
        if isinstance(value, str):
            value = value.strip()
            normalized[key] = value if value != "" else None
        else:
            normalized[key] = value
    return normalized


def create_message(sender, receiver, content, message_type=Message.TYPE_NORMAL, parent_message=None):
    message = Message(
        sender=sender,
        receiver=receiver,
        content=content,
        message_type=message_type,
        parent_message=parent_message,
    )
    message.send()
    notify_message_receiver(message)
    db.session.add(message)
    return message


def create_interview_record(mentor, student, user, data):
    group = student.get_current_group()
    record = InterviewRecord(
        student=student,
        mentor=mentor,
        mcp_group=group,
        created_by=user,
        interview_datetime=parse_datetime(data.get("interview_datetime"), "interview_datetime"),
        problem_statement=data.get("problem_statement"),
        interview_summary=data.get("interview_summary"),
        followup_actions=data.get("followup_actions"),
    )
    db.session.add(record)
    return record


def update_interview_record(record, data):
    record.update_record(
        interview_datetime=parse_datetime(data.get("interview_datetime"), "interview_datetime")
        if data.get("interview_datetime")
        else record.interview_datetime,
        problem_statement=data.get("problem_statement", record.problem_statement),
        interview_summary=data.get("interview_summary", record.interview_summary),
        followup_actions=data.get("followup_actions", record.followup_actions),
    )
    return record


def create_time_slot(mentor, data):
    faculty_member = getattr(mentor, "faculty_member", None)
    return create_faculty_member_time_slot(faculty_member, data, mentor=mentor)


def create_faculty_member_time_slot(faculty_member, data, mentor=None):
    if faculty_member is None:
        raise ValueError("faculty_member is required")
    start_time = parse_slot_start(data)
    end_time = start_time + timedelta(minutes=30)
    slot = TimeSlot(
        faculty_member=faculty_member,
        mentor=mentor,
        start_time=start_time,
        end_time=end_time,
    )
    slot.validate_30_minutes()
    db.session.add(slot)
    return slot


def update_available_time_slot(slot, faculty_member, data):
    _ensure_slot_owner(slot, faculty_member)
    _ensure_slot_available(slot)
    start_time = parse_slot_start(data)
    end_time = start_time + timedelta(minutes=30)
    slot.start_time = start_time
    slot.end_time = end_time
    slot.validate_30_minutes()
    return slot


def cancel_available_time_slot(slot, faculty_member):
    _ensure_slot_owner(slot, faculty_member)
    _ensure_slot_available(slot)
    if slot.appointment is not None:
        raise ValueError("Time slots with appointment records cannot be deleted.")
    db.session.delete(slot)
    return slot


def _ensure_slot_owner(slot, faculty_member):
    if faculty_member is None:
        raise ValueError("faculty_member is required")
    if slot.faculty_member_id != faculty_member.faculty_member_id:
        raise PermissionError("time slot does not belong to this faculty member")


def _ensure_slot_available(slot):
    if slot.slot_status != TimeSlot.STATUS_AVAILABLE:
        raise ValueError("Only available time slots can be modified or cancelled.")


def request_appointment(student, slot):
    appointment = Appointment.request(student=student, slot=slot)
    db.session.add(appointment)
    return appointment


def inform_appointment_venue(appointment, venue, sender_user):
    appointment.inform_venue(venue)
    student_user = appointment.student.user
    host_member = appointment.faculty_member
    if host_member is None and appointment.mentor is not None:
        host_member = appointment.mentor.faculty_member
    host_user = host_member.user
    student_name = getattr(appointment.student, "name", appointment.student_id)
    host_name = getattr(host_member, "name", f"Faculty member {appointment.faculty_member_id}")
    appointment_time = _appointment_time_slot_label(appointment)
    content = (
        f"Appointment confirmed: student {student_name} ({appointment.student_id}), "
        f"host {host_name}, time {appointment_time}, "
        f"venue: {appointment.venue}."
    )
    student_notice = create_message(
        sender=sender_user,
        receiver=student_user,
        content=content,
        message_type=Message.TYPE_APPOINTMENT_NOTICE,
    )
    host_notice = create_message(
        sender=sender_user,
        receiver=host_user,
        content=content,
        message_type=Message.TYPE_APPOINTMENT_NOTICE,
    )
    appointment.notification_status = _combined_notification_status(student_notice, host_notice)
    return appointment


def _appointment_time_slot_label(appointment):
    slot = getattr(appointment, "time_slot", None)
    start_time = getattr(slot, "start_time", None)
    end_time = getattr(slot, "end_time", None)
    if start_time is None:
        return ""
    if end_time is None:
        return start_time.strftime("%Y-%m-%d %H:%M")
    if start_time.date() == end_time.date():
        return f"{start_time:%Y-%m-%d %H:%M}-{end_time:%H:%M}"
    return f"{start_time:%Y-%m-%d %H:%M} to {end_time:%Y-%m-%d %H:%M}"


def _combined_notification_status(*messages):
    statuses = {message.notification_status for message in messages if message is not None}
    if Message.NOTIFICATION_FAILED in statuses:
        return Message.NOTIFICATION_FAILED
    if statuses and all(status == Message.NOTIFICATION_SENT for status in statuses):
        return Message.NOTIFICATION_SENT
    if Message.NOTIFICATION_SENT in statuses:
        return Message.NOTIFICATION_SENT
    if Message.NOTIFICATION_PENDING in statuses:
        return Message.NOTIFICATION_PENDING
    return Message.NOTIFICATION_NOT_CONFIGURED


def submit_special_case(mentor, student, coordinator, sender_user, description):
    case = SpecialCase(student=student, mentor=mentor, description=description)
    case.submit_to_coordinator(coordinator)
    db.session.add(case)
    create_message(
        sender=sender_user,
        receiver=coordinator.faculty_member.user,
        content=description,
        message_type=Message.TYPE_CASE_FORWARD,
    )
    return case


def forward_special_case_to_consultant(case, consultant, sender_user):
    case.forward_to_consultant(consultant)
    create_message(
        sender=sender_user,
        receiver=consultant.faculty_member.user,
        content=f"Special case forwarded for student {case.student_id}: {case.description}",
        message_type=Message.TYPE_CASE_FORWARD,
    )
    return case


def log_student_function(user, function_name):
    if user is None or not user.is_student() or user.student_profile is None:
        return None
    log_id = None
    try:
        from flask import session

        log_id = session.get("active_log_id")
    except RuntimeError:
        log_id = None
    log = LogActivity.query.get(log_id) if log_id else None
    if log is None:
        log = LogActivity(student=user.student_profile)
        db.session.add(log)
    log.record_function(function_name)
    return log
