"""Interview record entity created and maintained by mentors."""

from datetime import datetime

from app import db
from app.models.base import Base


class InterviewRecord(Base):
    """Student interview note with problem, summary, follow-up, mentor, and group."""

    __tablename__ = "interview_records"

    record_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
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
    group_id = db.Column(db.Integer, db.ForeignKey("mcp_groups.id"), nullable=True, index=True)
    interview_datetime = db.Column(db.DateTime, nullable=False, index=True)
    problem_statement = db.Column(db.Text, nullable=False)
    interview_summary = db.Column(db.Text, nullable=False)
    followup_actions = db.Column(db.Text, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    student = db.relationship("Student", back_populates="interview_records")
    mentor = db.relationship("Mentor", back_populates="interview_records")
    mcp_group = db.relationship("MCPGroup", back_populates="interview_records")
    created_by = db.relationship("User", back_populates="created_interview_records")

    def __init__(
        self,
        student=None,
        mentor=None,
        interview_datetime=None,
        problem_statement=None,
        interview_summary=None,
        followup_actions=None,
        **kwargs,
    ):
        super().__init__()
        self.set_attrs(kwargs)
        if student is not None:
            self.student = student
        if mentor is not None:
            self.mentor = mentor
        self.update_record(
            problem_statement=problem_statement,
            interview_summary=interview_summary,
            followup_actions=followup_actions,
            interview_datetime=interview_datetime,
        )

    def update_record(
        self,
        problem_statement,
        interview_summary,
        followup_actions,
        interview_datetime=None,
    ):
        self.problem_statement = self._require_text(problem_statement, "problem_statement")
        self.interview_summary = self._require_text(interview_summary, "interview_summary")
        self.followup_actions = self._require_text(followup_actions, "followup_actions")
        if interview_datetime is not None:
            self.interview_datetime = interview_datetime
        elif self.interview_datetime is None:
            self.interview_datetime = datetime.utcnow()
        self.updated_at = datetime.utcnow()
        return self

    @staticmethod
    def _require_text(value, field_name):
        if value is None or not str(value).strip():
            raise ValueError(f"{field_name} is required")
        return str(value).strip()
