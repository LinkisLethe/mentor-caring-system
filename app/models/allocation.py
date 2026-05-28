"""Entity models for MCP groups, memberships, and mentor assignments."""

from datetime import datetime

from app import db
from app.models.base import Base


class MCPGroup(Base):
    """Mentoring group that keeps current students and mentor assignment history."""

    __tablename__ = "mcp_groups"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_code = db.Column(db.String(80), nullable=False, index=True)
    academic_year = db.Column(db.String(20), nullable=False, index=True)
    year_label = db.Column(db.String(20), nullable=True, index=True)
    major_id = db.Column(db.Integer, db.ForeignKey("majors.id"), nullable=False, index=True)
    current_mentor_id = db.Column(
        db.Integer,
        db.ForeignKey("mentors.faculty_member_id"),
        nullable=True,
        index=True,
    )

    major = db.relationship("Major", back_populates="mcp_groups")
    current_mentor = db.relationship(
        "Mentor",
        back_populates="current_groups",
        foreign_keys=[current_mentor_id],
    )
    memberships = db.relationship(
        "MCPGroupMembership",
        back_populates="mcp_group",
        cascade="save-update, merge",
    )
    mentor_assignments = db.relationship(
        "MCPGroupMentorAssignment",
        back_populates="mcp_group",
        cascade="save-update, merge",
    )
    interview_records = db.relationship(
        "InterviewRecord",
        back_populates="mcp_group",
        cascade="save-update, merge",
    )

    __table_args__ = (
        db.UniqueConstraint("academic_year", "group_code", name="uq_mcp_group_year_code"),
    )

    def add_student(self, student):
        if student is None:
            raise ValueError("student is required")

        existing_membership = self.get_membership(student, active_only=True)
        if existing_membership is not None:
            return existing_membership

        membership = MCPGroupMembership(
            student=student,
            academic_year=self.academic_year,
            is_current=True,
            status="active",
        )
        self.memberships.append(membership)
        return membership

    def remove_student(self, student):
        membership = self.get_membership(student, active_only=True)
        if membership is None:
            raise ValueError("student does not have an active membership in this group")

        membership.close(status="removed")
        return membership

    def change_mentor(self, new_mentor):
        if new_mentor is None:
            raise ValueError("new_mentor is required")

        current_assignment = self.get_current_mentor_assignment()
        if (
            current_assignment is not None
            and (
                current_assignment.mentor is new_mentor
                or (
                    current_assignment.mentor_id is not None
                    and current_assignment.mentor_id == new_mentor.faculty_member_id
                )
            )
        ):
            self.current_mentor = new_mentor
            return current_assignment

        if current_assignment is not None:
            current_assignment.close()

        new_assignment = MCPGroupMentorAssignment(
            mentor=new_mentor,
            is_current=True,
            status="active",
        )
        self.mentor_assignments.append(new_assignment)
        self.current_mentor = new_mentor
        return new_assignment

    def get_active_students(self):
        return [
            membership.student
            for membership in self.memberships
            if membership.is_current and membership.status == "active"
        ]

    def has_student(self, student):
        return self.get_membership(student, active_only=True) is not None

    def get_membership(self, student, active_only=True):
        if student is None:
            return None
        student_id = getattr(student, "student_id", student)
        for membership in self.memberships:
            same_student = membership.student is student or membership.student_id == student_id
            if not same_student:
                continue
            if active_only and not (
                membership.is_current and membership.status == "active"
            ):
                continue
            return membership
        return None

    def get_current_mentor_assignment(self):
        for assignment in self.mentor_assignments:
            if assignment.is_current and assignment.status == "active":
                return assignment
        return None


class MCPGroupMembership(Base):
    """Historical membership link between a student and an MCP group."""

    __tablename__ = "mcp_group_memberships"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
    group_id = db.Column(db.Integer, db.ForeignKey("mcp_groups.id"), nullable=False, index=True)
    academic_year = db.Column(db.String(20), nullable=False, index=True)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    left_at = db.Column(db.DateTime, nullable=True)
    is_current = db.Column(db.Boolean, default=True, nullable=False, index=True)

    student = db.relationship("Student", back_populates="group_memberships")
    mcp_group = db.relationship("MCPGroup", back_populates="memberships")

    def close(self, status="removed"):
        self.is_current = False
        self.left_at = datetime.utcnow()
        self.status = status
        return self


class MCPGroupMentorAssignment(Base):
    """Historical mentor assignment link for an MCP group."""

    __tablename__ = "mcp_group_mentor_assignments"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_id = db.Column(db.Integer, db.ForeignKey("mcp_groups.id"), nullable=False, index=True)
    mentor_id = db.Column(
        db.Integer,
        db.ForeignKey("mentors.faculty_member_id"),
        nullable=False,
        index=True,
    )
    assigned_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    unassigned_at = db.Column(db.DateTime, nullable=True)
    is_current = db.Column(db.Boolean, default=True, nullable=False, index=True)

    mcp_group = db.relationship("MCPGroup", back_populates="mentor_assignments")
    mentor = db.relationship(
        "Mentor",
        back_populates="group_assignment_history",
        foreign_keys=[mentor_id],
    )

    def close(self, status="inactive"):
        self.is_current = False
        self.unassigned_at = datetime.utcnow()
        self.status = status
        return self
