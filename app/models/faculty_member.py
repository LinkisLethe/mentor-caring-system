"""Faculty member entity shared by mentors, consultants, and coordinators."""

from app import db
from app.models.base import Base


class FacultyMember(Base):
    """Teacher/staff account profile that can hold MCS faculty roles."""

    __tablename__ = "faculty_members"

    faculty_member_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)

    user = db.relationship("User", back_populates="faculty_member_profile")
    mentor_profile = db.relationship(
        "Mentor",
        back_populates="faculty_member",
        uselist=False,
        cascade="all, delete-orphan",
    )
    coordinator_profile = db.relationship(
        "MCPCoordinator",
        back_populates="faculty_member",
        uselist=False,
        cascade="all, delete-orphan",
    )
    faculty_consultant_profile = db.relationship(
        "FacultyConsultant",
        back_populates="faculty_member",
        uselist=False,
        cascade="all, delete-orphan",
    )
    time_slots = db.relationship(
        "TimeSlot",
        back_populates="faculty_member",
        cascade="save-update, merge",
    )
    appointments = db.relationship(
        "Appointment",
        back_populates="faculty_member",
        cascade="save-update, merge",
    )

    @property
    def is_mentor(self):
        return self.mentor_profile is not None and self.mentor_profile.is_active

    @property
    def is_mcp_coordinator(self):
        return self.coordinator_profile is not None and self.coordinator_profile.is_active

    @property
    def is_faculty_consultant(self):
        profile = self.faculty_consultant_profile
        return profile is not None and profile.is_active
