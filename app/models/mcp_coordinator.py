"""MCP Coordinator role entity for department-scoped operations."""

from app import db
from app.models.base import Base


class MCPCoordinator(Base):
    """Faculty member role assigned to coordinate one department."""

    __tablename__ = "mcp_coordinators"

    faculty_member_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_members.faculty_member_id"),
        primary_key=True,
    )
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id"),
        nullable=True,
        index=True,
    )

    faculty_member = db.relationship(
        "FacultyMember",
        back_populates="coordinator_profile",
    )
    department = db.relationship("Department", back_populates="coordinators")
    special_cases = db.relationship(
        "SpecialCase",
        back_populates="coordinator",
        cascade="save-update, merge",
    )

    def assign_department(self, department):
        if department is None:
            raise ValueError("department is required")
        self.department = department
        self.status = "active"
        return self
