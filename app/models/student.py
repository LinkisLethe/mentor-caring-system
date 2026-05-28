"""Student entity with academic status, group history, and school email helpers."""

import os

from flask import current_app

from app import db
from app.models.base import Base


class Student(Base):
    """Undergraduate student profile managed by the Mentor Caring System."""

    __tablename__ = "students"

    ACADEMIC_STATUS_NORMAL = "normal"
    ACADEMIC_STATUS_SUSPENDED = "suspended"
    ACADEMIC_STATUS_PROBATION = "probation"
    VALID_ACADEMIC_STATUSES = {
        ACADEMIC_STATUS_NORMAL,
        ACADEMIC_STATUS_SUSPENDED,
        ACADEMIC_STATUS_PROBATION,
    }

    student_id = db.Column(db.String(30), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    major_id = db.Column(db.Integer, db.ForeignKey("majors.id"), nullable=True, index=True)
    academic_status = db.Column(
        db.String(30),
        default=ACADEMIC_STATUS_NORMAL,
        nullable=False,
        index=True,
    )

    user = db.relationship("User", back_populates="student_profile")
    major = db.relationship("Major", back_populates="students")
    group_memberships = db.relationship(
        "MCPGroupMembership",
        back_populates="student",
        cascade="save-update, merge",
    )
    interview_records = db.relationship(
        "InterviewRecord",
        back_populates="student",
        cascade="save-update, merge",
    )
    log_activities = db.relationship(
        "LogActivity",
        back_populates="student",
        cascade="save-update, merge",
    )
    appointments = db.relationship(
        "Appointment",
        back_populates="student",
        cascade="save-update, merge",
    )
    special_cases = db.relationship(
        "SpecialCase",
        back_populates="student",
        cascade="save-update, merge",
    )

    @staticmethod
    def generate_email_from_student_id(student_id, domain=None):
        domain = Student._student_email_domain(domain)
        normalized_id = str(student_id).strip()
        if (
            domain == "student.example.edu"
            and normalized_id.isdigit()
            and normalized_id.startswith("2")
            and len(normalized_id) > 1
        ):
            return f"t{normalized_id[1:]}@{domain}"
        return f"{normalized_id}@{domain}"

    @staticmethod
    def extract_student_id_from_email(email, domain=None):
        text = str(email or "").strip().lower()
        if "@" not in text:
            return None
        local_part, email_domain = text.rsplit("@", 1)
        if domain is not None and email_domain != Student._student_email_domain(domain).lower():
            return None

        expected_length = Student._configured_student_id_length()
        if local_part.isdigit():
            if expected_length and len(local_part) != expected_length:
                return None
            return local_part

        if (
            email_domain == "student.example.edu"
            and local_part.startswith("t")
            and local_part[1:].isdigit()
        ):
            student_id = f"2{local_part[1:]}"
            if expected_length and len(student_id) != expected_length:
                return None
            return student_id

        return None

    @staticmethod
    def _student_email_domain(domain=None):
        if domain:
            return str(domain).strip().lower()
        try:
            configured = current_app.config.get("STUDENT_EMAIL_DOMAIN")
            if configured:
                return str(configured).strip().lower()
        except RuntimeError:
            pass
        return (os.getenv("MCS_STUDENT_EMAIL_DOMAIN") or "student.example.edu").strip().lower()

    @staticmethod
    def _configured_student_id_length():
        try:
            raw_value = current_app.config.get("STUDENT_ID_LENGTH")
        except RuntimeError:
            raw_value = os.getenv("MCS_STUDENT_ID_LENGTH", "10")
        try:
            value = int(raw_value)
        except (TypeError, ValueError):
            return 10
        if value == 0:
            return 0
        return max(value, 1)

    @classmethod
    def is_valid_status(cls, value):
        return value in cls.VALID_ACADEMIC_STATUSES

    def update_academic_status(self, new_status):
        if not self.is_valid_status(new_status):
            raise ValueError(f"Invalid academic status: {new_status}")
        self.academic_status = new_status

    def get_current_group_membership(self, academic_year=None):
        for membership in self.group_memberships:
            if not (membership.is_current and membership.status == "active"):
                continue
            if academic_year is not None and membership.academic_year != academic_year:
                continue
            return membership
        return None

    def get_current_group(self, academic_year=None):
        membership = self.get_current_group_membership(academic_year=academic_year)
        if membership is None:
            return None
        return membership.mcp_group
