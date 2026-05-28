"""Organization entities for faculties, departments, and majors."""

from app import db
from app.models.base import Base


class Faculty(Base):
    """Top-level faculty that contains departments and consultants."""

    __tablename__ = "faculties"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    faculty_code = db.Column(db.String(30), unique=True, nullable=True, index=True)
    name = db.Column(db.String(120), unique=True, nullable=False, index=True)

    departments = db.relationship(
        "Department",
        back_populates="faculty",
        cascade="save-update, merge",
    )
    faculty_consultants = db.relationship(
        "FacultyConsultant",
        back_populates="faculty",
        cascade="save-update, merge",
    )

    def add_department(self, department):
        if department is None:
            raise ValueError("department is required")
        if department not in self.departments:
            self.departments.append(department)
        department.status = "active"
        return department

    def remove_department(self, department):
        if department is None or department not in self.departments:
            raise ValueError("department does not belong to this faculty")
        department.status = "inactive"
        return department

    def has_department_name(self, name):
        normalized_name = self._normalize_name(name)
        return any(
            department.is_active
            and self._normalize_name(department.name) == normalized_name
            for department in self.departments
        )

    @staticmethod
    def _normalize_name(name):
        return (name or "").strip().casefold()


class Department(Base):
    """Department under a faculty with majors and an active coordinator."""

    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    faculty_id = db.Column(db.Integer, db.ForeignKey("faculties.id"), nullable=False, index=True)

    faculty = db.relationship("Faculty", back_populates="departments")
    majors = db.relationship(
        "Major",
        back_populates="department",
        cascade="save-update, merge",
    )
    coordinators = db.relationship(
        "MCPCoordinator",
        back_populates="department",
        cascade="save-update, merge",
    )

    __table_args__ = (
        db.UniqueConstraint("faculty_id", "name", name="uq_department_faculty_name"),
    )

    def add_major(self, major):
        if major is None:
            raise ValueError("major is required")
        if major not in self.majors:
            self.majors.append(major)
        major.status = "active"
        return major

    def remove_major(self, major):
        if major is None or major not in self.majors:
            raise ValueError("major does not belong to this department")
        major.status = "inactive"
        return major

    def has_major_name(self, name):
        normalized_name = self._normalize_name(name)
        return any(
            major.is_active
            and self._normalize_name(major.name) == normalized_name
            for major in self.majors
        )

    def get_active_coordinator(self):
        for coordinator in self.coordinators:
            if coordinator.is_active:
                return coordinator
        return None

    @staticmethod
    def _normalize_name(name):
        return (name or "").strip().casefold()


class Major(Base):
    """Programme/major under a department for students and groups."""

    __tablename__ = "majors"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    department_id = db.Column(
        db.Integer,
        db.ForeignKey("departments.id"),
        nullable=False,
        index=True,
    )

    department = db.relationship("Department", back_populates="majors")
    students = db.relationship(
        "Student",
        back_populates="major",
        cascade="save-update, merge",
    )
    mcp_groups = db.relationship(
        "MCPGroup",
        back_populates="major",
        cascade="save-update, merge",
    )

    __table_args__ = (
        db.UniqueConstraint("department_id", "name", name="uq_major_department_name"),
    )

    def add_student(self, student):
        if student is None:
            raise ValueError("student is required")
        if student not in self.students:
            self.students.append(student)
        return student

    def remove_student(self, student):
        if student is None or student not in self.students:
            raise ValueError("student does not belong to this major")
        student.major = None
        return student
