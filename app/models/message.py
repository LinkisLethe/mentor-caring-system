"""Message entity for normal, appointment, and case-forward communication."""

from datetime import datetime

from app import db
from app.models.base import Base


class Message(Base):
    """In-system message that also stores external email notification state."""

    __tablename__ = "messages"

    TYPE_NORMAL = "normal"
    TYPE_APPOINTMENT_INVITATION = "appointment_invitation"
    TYPE_APPOINTMENT_NOTICE = "appointment_notice"
    TYPE_CASE_FORWARD = "case_forward"
    VALID_MESSAGE_TYPES = {
        TYPE_NORMAL,
        TYPE_APPOINTMENT_INVITATION,
        TYPE_APPOINTMENT_NOTICE,
        TYPE_CASE_FORWARD,
    }

    STATUS_UNRESPONDED = "unresponded"
    STATUS_RESPONDED = "responded"
    VALID_MESSAGE_STATUSES = {
        STATUS_UNRESPONDED,
        STATUS_RESPONDED,
    }

    NOTIFICATION_PENDING = "pending"
    NOTIFICATION_NOT_CONFIGURED = "not_configured"
    NOTIFICATION_SENT = "sent"
    NOTIFICATION_FAILED = "failed"
    NOTIFICATION_MOCK_SENT = "mock_sent"
    VALID_NOTIFICATION_STATUSES = {
        NOTIFICATION_PENDING,
        NOTIFICATION_NOT_CONFIGURED,
        NOTIFICATION_MOCK_SENT,
        NOTIFICATION_SENT,
        NOTIFICATION_FAILED,
    }

    message_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)
    attachment = db.Column(db.String(255), nullable=True)
    message_type = db.Column(db.String(30), default=TYPE_NORMAL, nullable=False, index=True)
    message_status = db.Column(
        db.String(30),
        default=STATUS_UNRESPONDED,
        nullable=False,
        index=True,
    )
    notification_status = db.Column(
        db.String(30),
        default=NOTIFICATION_PENDING,
        nullable=False,
    )
    sent_at = db.Column(db.DateTime, nullable=True, index=True)
    responded_at = db.Column(db.DateTime, nullable=True)
    parent_message_id = db.Column(
        db.Integer,
        db.ForeignKey("messages.message_id"),
        nullable=True,
        index=True,
    )

    sender = db.relationship(
        "User",
        back_populates="sent_messages",
        foreign_keys=[sender_id],
    )
    receiver = db.relationship(
        "User",
        back_populates="received_messages",
        foreign_keys=[receiver_id],
    )
    parent_message = db.relationship(
        "Message",
        remote_side=[message_id],
        back_populates="replies",
    )
    replies = db.relationship(
        "Message",
        back_populates="parent_message",
        cascade="save-update, merge",
    )

    def __init__(
        self,
        sender=None,
        receiver=None,
        content=None,
        message_type=TYPE_NORMAL,
        attachment=None,
        **kwargs,
    ):
        super().__init__()
        self.set_attrs(kwargs)
        if sender is not None:
            self.sender = sender
        if receiver is not None:
            self.receiver = receiver
        self.set_message_type(message_type)
        self.update_content(content, attachment=attachment)

    def send(self):
        if self.sender is None and self.sender_id is None:
            raise ValueError("sender is required")
        if self.receiver is None and self.receiver_id is None:
            raise ValueError("receiver is required")
        if not self.content or not self.content.strip():
            raise ValueError("content is required")
        self.sent_at = self.sent_at or datetime.utcnow()
        self.message_status = self.STATUS_UNRESPONDED
        self.notification_status = self.NOTIFICATION_PENDING
        return self

    def mark_responded(self):
        self.message_status = self.STATUS_RESPONDED
        self.responded_at = self.responded_at or datetime.utcnow()
        return self

    def reply(self, sender, content):
        if sender is None:
            raise ValueError("sender is required")
        receiver = self.sender
        if receiver is None:
            raise ValueError("original message sender is required")
        reply_message = Message(
            sender=sender,
            receiver=receiver,
            content=content,
            message_type=self.message_type,
            parent_message=self,
        )
        reply_message.send()
        self.mark_responded()
        return reply_message

    def update_content(self, content, attachment=None):
        if content is None or not str(content).strip():
            raise ValueError("content is required")
        self.content = str(content).strip()
        if attachment is not None:
            self.attachment = attachment
        return self

    def set_message_type(self, message_type):
        if message_type not in self.VALID_MESSAGE_TYPES:
            raise ValueError(f"Invalid message_type: {message_type}")
        self.message_type = message_type
        return self
