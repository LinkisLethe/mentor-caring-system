"""Faculty Consultant role entity for faculty-scoped permissions."""

from app import db
from app.models.base import Base


class FacultyConsultant(Base):
    """Faculty member role that manages one faculty's MCS operations."""

    __tablename__ = "faculty_consultants"

    faculty_member_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_members.faculty_member_id"),
        primary_key=True,
    )
    faculty_id = db.Column(
        db.Integer,
        db.ForeignKey("faculties.id"),
        nullable=True,
        index=True,
    )

    faculty_member = db.relationship(
        "FacultyMember",
        back_populates="faculty_consultant_profile",
    )
    faculty = db.relationship("Faculty", back_populates="faculty_consultants")
    special_cases = db.relationship(
        "SpecialCase",
        back_populates="faculty_consultant",
        cascade="save-update, merge",
    )

    def assign_faculty(self, faculty):
        if faculty is None:
            raise ValueError("faculty is required")
        self.faculty = faculty
        self.status = "active"
        return self
