"""Mentor role entity with office, major, groups, records, and slots."""

from app import db
from app.models.base import Base


class Mentor(Base):
    """Faculty member role responsible for mentoring assigned student groups."""

    __tablename__ = "mentors"

    faculty_member_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_members.faculty_member_id"),
        primary_key=True,
    )
    office = db.Column(db.String(120), nullable=True)
    major_id = db.Column(
        db.Integer,
        db.ForeignKey("majors.id"),
        nullable=True,
        index=True,
    )

    faculty_member = db.relationship("FacultyMember", back_populates="mentor_profile")
    major = db.relationship("Major")
    current_groups = db.relationship(
        "MCPGroup",
        back_populates="current_mentor",
        foreign_keys="MCPGroup.current_mentor_id",
    )
    group_assignment_history = db.relationship(
        "MCPGroupMentorAssignment",
        back_populates="mentor",
        foreign_keys="MCPGroupMentorAssignment.mentor_id",
        cascade="save-update, merge",
    )
    interview_records = db.relationship(
        "InterviewRecord",
        back_populates="mentor",
        cascade="save-update, merge",
    )
    time_slots = db.relationship(
        "TimeSlot",
        back_populates="mentor",
        cascade="save-update, merge",
    )
    appointments = db.relationship(
        "Appointment",
        back_populates="mentor",
        cascade="save-update, merge",
    )
    special_cases = db.relationship(
        "SpecialCase",
        back_populates="mentor",
        cascade="save-update, merge",
    )

    def get_office(self):
        return self.office

    def update_office(self, office):
        self.office = office

    def assign_major(self, major):
        self.major = major
        return self

    def get_active_groups(self):
        return [group for group in self.current_groups if group.is_active]
