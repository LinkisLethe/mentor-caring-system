"""Student activity log entity used by FC and supporting staff views."""

from datetime import datetime

from app import db
from app.models.base import Base


class LogActivity(Base):
    """Tracks login/logout times and student function usage."""

    __tablename__ = "log_activities"

    FUNCTION_LABELS = {
        "login": "Login",
        "logout": "Logout",
        "view_own_information": "View own information",
        "check_mentor_basic_information": "Check mentor information",
        "view_mentor_available_time_slots": "View available time slots",
        "view_appointments": "View appointment details",
        "request_appointment": "Make appointment request",
        "message_mentor": "Communicate with mentor",
        "reply_message": "Reply message",
    }

    log_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
    login_time = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    logout_time = db.Column(db.DateTime, nullable=True, index=True)
    function_access = db.Column(db.Text, nullable=True)

    student = db.relationship("Student", back_populates="log_activities")

    def mark_logout(self, logout_time=None):
        self.logout_time = logout_time or datetime.utcnow()
        return self

    def add_function_access(self, function_name):
        return self.record_function(function_name)

    def record_function(self, function_name):
        cleaned_name = self._main_function_label(
            self._require_text(function_name, "function_name")
        )
        entries = self._function_entries()
        entries.append(cleaned_name)
        self.function_access = "\n".join(entries)
        return self

    def _function_entries(self):
        if not self.function_access:
            return []
        return [entry for entry in self.function_access.splitlines() if entry.strip()]

    @staticmethod
    def _require_text(value, field_name):
        if value is None or not str(value).strip():
            raise ValueError(f"{field_name} is required")
        return str(value).strip()

    @classmethod
    def _main_function_label(cls, value):
        return cls.FUNCTION_LABELS.get(value, value)
