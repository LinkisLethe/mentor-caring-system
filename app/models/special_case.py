"""Special case entity forwarded from mentor to coordinator and consultant."""

from datetime import datetime

from app import db
from app.models.base import Base


class SpecialCase(Base):
    """Attention-required student case with forwarding workflow state."""

    __tablename__ = "special_cases"

    STATUS_SUBMITTED_TO_COORDINATOR = "submitted_to_coordinator"
    STATUS_FORWARDED_TO_CONSULTANT = "forwarded_to_consultant"
    STATUS_CLOSED = "closed"

    case_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
    mentor_id = db.Column(
        db.Integer,
        db.ForeignKey("mentors.faculty_member_id"),
        nullable=False,
        index=True,
    )
    coordinator_id = db.Column(
        db.Integer,
        db.ForeignKey("mcp_coordinators.faculty_member_id"),
        nullable=True,
        index=True,
    )
    faculty_consultant_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_consultants.faculty_member_id"),
        nullable=True,
        index=True,
    )
    description = db.Column(db.Text, nullable=False)
    case_status = db.Column(
        db.String(40),
        default=STATUS_SUBMITTED_TO_COORDINATOR,
        nullable=False,
        index=True,
    )
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    forwarded_at = db.Column(db.DateTime, nullable=True)
    closed_at = db.Column(db.DateTime, nullable=True)

    student = db.relationship("Student", back_populates="special_cases")
    mentor = db.relationship("Mentor", back_populates="special_cases")
    coordinator = db.relationship("MCPCoordinator", back_populates="special_cases")
    faculty_consultant = db.relationship(
        "FacultyConsultant",
        back_populates="special_cases",
    )

    def __init__(self, student=None, mentor=None, description=None, **kwargs):
        super().__init__()
        self.set_attrs(kwargs)
        if student is not None:
            self.student = student
        if mentor is not None:
            self.mentor = mentor
        self.description = self._require_text(description, "description")

    def submit_to_coordinator(self, coordinator):
        if coordinator is None:
            raise ValueError("coordinator is required")
        self.coordinator = coordinator
        self.case_status = self.STATUS_SUBMITTED_TO_COORDINATOR
        self.submitted_at = self.submitted_at or datetime.utcnow()
        return self

    def forward_to_consultant(self, faculty_consultant):
        if faculty_consultant is None:
            raise ValueError("faculty_consultant is required")
        if self.coordinator is None and self.coordinator_id is None:
            raise ValueError("case must be submitted to coordinator first")
        self.faculty_consultant = faculty_consultant
        self.case_status = self.STATUS_FORWARDED_TO_CONSULTANT
        self.forwarded_at = datetime.utcnow()
        return self

    def close(self):
        self.case_status = self.STATUS_CLOSED
        self.closed_at = datetime.utcnow()
        return self

    @staticmethod
    def _require_text(value, field_name):
        if value is None or not str(value).strip():
            raise ValueError(f"{field_name} is required")
        return str(value).strip()
