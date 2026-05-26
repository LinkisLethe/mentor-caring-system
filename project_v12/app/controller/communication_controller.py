from flask import Blueprint, abort, jsonify, render_template, request, url_for

from app import db
from app.models import Message, User
from app.controller.ui_helpers import created_html_or_json, wants_json_response
from app.controller.workflow_controller import create_message, log_student_function, request_data
from app.utils.access_control import (
    can_coordinator_access_mentor,
    can_coordinator_access_student,
    can_faculty_consultant_access_mentor,
    can_faculty_consultant_access_student,
    can_mentor_access_student,
    can_student_access_mentor,
    coordinator_profile,
    current_user,
    faculty_consultant_profile,
    login_required,
    mentor_profile,
)
from app.utils.form_validation import get_or_400
from app.utils.timezone import format_beijing_datetime


communication_bp = Blueprint("communication", __name__, url_prefix="/messages")
HIDDEN_INBOX_MESSAGE_TYPES = (
    Message.TYPE_APPOINTMENT_NOTICE,
)
HIDDEN_OUTBOX_MESSAGE_TYPES = (
    Message.TYPE_APPOINTMENT_INVITATION,
    Message.TYPE_APPOINTMENT_NOTICE,
)


@communication_bp.route("/inbox")
@login_required
def inbox():
    user = current_user()
    messages = _mailbox_messages(Message.receiver_id, user.id, HIDDEN_INBOX_MESSAGE_TYPES)
    for message in messages:
        _normalize_message_status(message)
    db.session.commit()
    rows = [_message_summary(message, viewer=user) for message in messages]
    if wants_json_response():
        return jsonify({"messages": rows})
    return render_template(
        "messages.html",
        title="Inbox",
        messages=rows,
        allow_reply=True,
        home_url=_home_url_for_user(),
    )


@communication_bp.route("/outbox")
@login_required
def outbox():
    user = current_user()
    messages = _mailbox_messages(Message.sender_id, user.id, HIDDEN_OUTBOX_MESSAGE_TYPES)
    for message in messages:
        _normalize_message_status(message)
    db.session.commit()
    rows = [_message_summary(message, viewer=user) for message in messages]
    if wants_json_response():
        return jsonify({"messages": rows})
    return render_template(
        "messages.html",
        title="Outbox",
        messages=rows,
        allow_reply=False,
        home_url=_home_url_for_user(),
    )


@communication_bp.route("/send", methods=["POST"])
@login_required
def send_message():
    user = current_user()
    data = request_data(request)
    receiver = get_or_400(User, data.get("receiver_id"), "Receiver ID")
    if not _can_send_to(user, receiver):
        abort(403)
    message = create_message(user, receiver, data.get("content"))
    db.session.commit()
    return created_html_or_json({"message_id": message.message_id}, success_message="Message sent successfully.")


@communication_bp.route("/<int:message_id>/reply", methods=["GET", "POST"])
@login_required
def reply_message(message_id):
    user = current_user()
    original = get_or_400(Message, message_id, "Message ID")
    if not _can_reply_to(user, original):
        abort(403)
    if request.method == "GET":
        return render_template(
            "reply_message.html",
            original=_message_summary(original, viewer=user),
            action_url=url_for("communication.reply_message", message_id=message_id),
            home_url=_home_url_for_user(),
        )
    content = request_data(request).get("content")
    reply = create_message(
        user,
        original.sender,
        content,
        message_type=original.message_type,
        parent_message=original,
    )
    log_student_function(user, "reply_message")
    original.mark_responded()
    db.session.commit()
    return created_html_or_json({"message_id": reply.message_id}, "communication.inbox", success_message="Reply sent successfully.")


def _can_send_to(sender, receiver):
    if receiver is None:
        return False
    if receiver.is_student() and receiver.student_profile is not None:
        student = receiver.student_profile
        return (
            can_mentor_access_student(sender, student)
            or can_faculty_consultant_access_student(sender, student)
            or can_coordinator_access_student(sender, student)
        )
    if sender.is_student() and sender.student_profile is not None:
        faculty_member = receiver.faculty_member_profile
        mentor = getattr(faculty_member, "mentor_profile", None)
        return can_student_access_mentor(sender, mentor)
    if receiver.is_faculty_member() and receiver.faculty_member_profile is not None:
        return _can_send_to_faculty_member(sender, receiver.faculty_member_profile)
    return False


def _normalize_message_status(message):
    if message.message_status not in Message.VALID_MESSAGE_STATUSES:
        message.message_status = Message.STATUS_UNRESPONDED
    if message.notification_status == Message.NOTIFICATION_MOCK_SENT:
        message.notification_status = Message.NOTIFICATION_NOT_CONFIGURED
    elif message.notification_status not in Message.VALID_NOTIFICATION_STATUSES:
        message.notification_status = Message.NOTIFICATION_NOT_CONFIGURED
    return message


def _mailbox_messages(owner_column, user_id, hidden_types):
    query = Message.query.filter(owner_column == user_id)
    if hidden_types:
        query = query.filter(~Message.message_type.in_(hidden_types))
    return (
        query
        .order_by(Message.sent_at.desc())
        .all()
    )


def _can_reply_to(user, original):
    if original is None or user is None:
        return False
    if original.receiver_id != user.id or original.sender_id == user.id:
        return False
    if user.is_student() and user.student_profile is not None:
        return _can_student_reply_to_sender(user, original.sender)
    return _can_send_to(user, original.sender)


def _can_send_to_faculty_member(sender, receiver_member):
    receiver_mentor = receiver_member.mentor_profile
    receiver_coordinator = receiver_member.coordinator_profile
    receiver_consultant = receiver_member.faculty_consultant_profile

    if receiver_mentor is not None and receiver_mentor.is_active:
        return (
            can_faculty_consultant_access_mentor(sender, receiver_mentor)
            or can_coordinator_access_mentor(sender, receiver_mentor)
        )

    sender_consultant = faculty_consultant_profile(sender)
    if receiver_coordinator is not None and receiver_coordinator.is_active:
        if sender_consultant is not None and sender_consultant.faculty_id is not None:
            department = receiver_coordinator.department
            return department is not None and department.faculty_id == sender_consultant.faculty_id
        sender_mentor = mentor_profile(sender)
        return sender_mentor is not None and any(
            group.major is not None
            and group.major.department_id == receiver_coordinator.department_id
            for group in sender_mentor.get_active_groups()
        )

    sender_coordinator = coordinator_profile(sender)
    if receiver_consultant is not None and receiver_consultant.is_active:
        department = getattr(sender_coordinator, "department", None)
        return department is not None and department.faculty_id == receiver_consultant.faculty_id

    return False


def _can_student_reply_to_sender(student_user, sender_user):
    if sender_user is None or not sender_user.is_faculty_member():
        return False

    sender_member = sender_user.faculty_member_profile
    student = student_user.student_profile
    if sender_member is None or student is None or student.major is None:
        return False

    sender_mentor = getattr(sender_member, "mentor_profile", None)
    if sender_mentor is not None and sender_mentor.is_active:
        return can_student_access_mentor(student_user, sender_mentor)

    sender_consultant = getattr(sender_member, "faculty_consultant_profile", None)
    department = getattr(student.major, "department", None)
    if sender_consultant is not None and sender_consultant.is_active:
        return department is not None and department.faculty_id == sender_consultant.faculty_id

    sender_coordinator = getattr(sender_member, "coordinator_profile", None)
    if sender_coordinator is not None and sender_coordinator.is_active:
        return department is not None and department.id == sender_coordinator.department_id

    return False


def _message_summary(message, viewer=None):
    sender = message.sender
    receiver = message.receiver
    appointment_action_url = None
    if (
        viewer is not None
        and viewer.is_student()
        and message.receiver_id == viewer.id
        and message.message_type == Message.TYPE_APPOINTMENT_INVITATION
    ):
        appointment_action_url = url_for("student.appointments")
    return {
        "message_id": message.message_id,
        "sender_id": message.sender_id,
        "receiver_id": message.receiver_id,
        "sender_display": _user_display(sender),
        "receiver_display": _user_display(receiver),
        "message_type": message.message_type,
        "message_status": message.message_status,
        "notification_status": message.notification_status,
        "sent_at": format_beijing_datetime(message.sent_at),
        "content": message.content,
        "parent_message_id": message.parent_message_id,
        "appointment_action_url": appointment_action_url,
        "can_reply": bool(
            viewer is not None
            and _can_reply_to(viewer, message)
        ),
    }


def _user_display(user):
    if user is None:
        return "Unknown user"
    role = user.user_type.replace("_", " ").title() if user.user_type else "User"
    label = user.name or user.account or f"User #{user.id}"
    account = f" ({user.account})" if user.account else ""
    return f"{label}{account} · {role}"


def _home_url_for_user():
    from app.controller.auth_controller import ROLE_HOME_ENDPOINTS
    from app.utils.access_control import user_roles

    roles = user_roles(current_user())
    for role, endpoint in ROLE_HOME_ENDPOINTS.items():
        if role in roles:
            return url_for(endpoint)
    return url_for("main.index")
