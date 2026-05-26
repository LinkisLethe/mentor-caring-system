"""Notification helpers for MCS messages."""

import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime

from flask import current_app

from app.models import Message
from app.utils.timezone import BEIJING_TZ, format_beijing_datetime

LOGGER = logging.getLogger(__name__)


def notify_message_receiver(message):
    """Send an email notice for an in-system message."""
    if message is None or message.receiver is None:
        return message

    receiver_email = _receiver_email(message.receiver)
    if not receiver_email or not _should_send_external_email(receiver_email):
        message.notification_status = Message.NOTIFICATION_NOT_CONFIGURED
        return message
    if not _smtp_configured():
        LOGGER.error("SMTP is not configured for MCS email notification to %s", receiver_email)
        message.notification_status = Message.NOTIFICATION_FAILED
        return message

    try:
        _send_smtp_notification(message, receiver_email)
    except Exception:
        LOGGER.exception("Failed to send MCS email notification to %s", receiver_email)
        message.notification_status = Message.NOTIFICATION_FAILED
        return message

    message.notification_status = Message.NOTIFICATION_SENT
    return message


def _receiver_email(user):
    if getattr(user, "email", None):
        return user.email
    student = getattr(user, "student_profile", None)
    if student is not None and getattr(student, "email", None):
        return student.email
    member = getattr(user, "faculty_member_profile", None)
    if member is not None and getattr(member, "email", None):
        return member.email
    return None


def _smtp_configured():
    config = current_app.config
    return all(config.get(name) for name in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"))


def _should_send_external_email(receiver_email):
    delivery_domain = str(current_app.config.get("SMTP_DELIVERY_DOMAIN", "student.example.edu")).strip().lower()
    if not delivery_domain:
        return False
    return str(receiver_email or "").strip().lower().endswith(f"@{delivery_domain}")


def _send_smtp_notification(message, receiver_email):
    msg = EmailMessage()
    msg["Subject"] = "New Mentor Caring System Message"
    msg["From"] = current_app.config["MAIL_FROM"]
    msg["To"] = receiver_email
    msg["Date"] = format_datetime(datetime.now(BEIJING_TZ))
    msg.set_content(_notification_body(message))

    host = current_app.config["SMTP_HOST"]
    port = int(current_app.config["SMTP_PORT"])
    use_tls = bool(current_app.config["SMTP_USE_TLS"])
    use_ssl = bool(current_app.config.get("SMTP_USE_SSL", False))
    smtp_class = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP

    with smtp_class(host, port, timeout=15) as smtp:
        if use_tls and not use_ssl:
            smtp.starttls()
        smtp.login(current_app.config["SMTP_USER"], current_app.config["SMTP_PASSWORD"])
        smtp.send_message(msg)


def _notification_body(message):
    sender = message.sender
    sender_name = getattr(sender, "name", None) or getattr(sender, "account", None) or "MCS user"
    sent_at = format_beijing_datetime(message.sent_at) or "just now"
    message_type = message.message_type or Message.TYPE_NORMAL
    if message_type == Message.TYPE_APPOINTMENT_NOTICE:
        return _appointment_notice_body(message, sender_name, sent_at, message_type)
    return (
        "You have received a new message in the Mentor Caring System.\n\n"
        f"Sender: {sender_name}\n"
        f"Message type: {message_type}\n"
        f"Sent at: {sent_at}\n"
        "\n"
        "Please log in to the Mentor Caring System to read and respond to the message."
    )


def _appointment_notice_body(message, sender_name, sent_at, message_type):
    appointment_time, venue = _extract_appointment_details(message.content)
    lines = [
        "You have received an appointment update in the Mentor Caring System.",
        "",
        f"Sender: {sender_name}",
        f"Message type: {message_type}",
        f"Sent at: {sent_at}",
    ]
    if appointment_time:
        lines.append(f"Appointment time: {appointment_time}")
    if venue:
        lines.append(f"Venue: {venue}")
    if message.content:
        lines.extend(
            [
                "",
                "Message details:",
                message.content,
            ]
        )
    lines.extend(
        [
            "",
            "Please log in to the Mentor Caring System to view the appointment details.",
        ]
    )
    return "\n".join(lines)


def _extract_appointment_details(content):
    text = str(content or "").strip()
    if not text:
        return None, None
    _prefix, has_time, after_time = text.partition(", time ")
    if not has_time:
        return None, None
    appointment_time, has_venue, venue_text = after_time.partition(", venue: ")
    appointment_time = appointment_time.strip().rstrip(".") or None
    venue = venue_text.strip().rstrip(".") if has_venue else None
    return appointment_time, venue
