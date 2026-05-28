"""Sanity tests for core entity relationships and role assignments."""

import unittest

from flask import Flask

from app import db
from app.models import (
    Department,
    Faculty,
    FacultyConsultant,
    FacultyMember,
    MCPCoordinator,
    MCPGroup,
    Major,
    Mentor,
    Student,
    User,
)


class Stage3SanityTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        self.app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
        db.init_app(self.app)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_core_entity_relationships_and_reassignment_history(self):
        faculty = Faculty(faculty_code="FST", name="Faculty of Science and Technology")
        department = Department(name="Computer Science", faculty=faculty)
        major = Major(name="Computer Science", department=department)
        faculty.add_department(department)
        department.add_major(major)

        mentor_user = User(
            account="mentor1",
            password="secret",
            name="Mentor One",
            email="mentor1@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        new_mentor_user = User(
            account="mentor2",
            password="secret",
            name="Mentor Two",
            email="mentor2@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        coordinator_user = User(
            account="coord1",
            password="secret",
            name="Coordinator One",
            email="coord1@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        consultant_user = User(
            account="consultant1",
            password="secret",
            name="Consultant One",
            email="consultant1@example.edu",
            user_type=User.TYPE_FACULTY_MEMBER,
        )
        student_user = User(
            account="9000000091",
            password="secret",
            name="Student One",
            email=Student.generate_email_from_student_id("9000000091"),
            user_type=User.TYPE_STUDENT,
        )

        mentor_member = FacultyMember(user=mentor_user, name="Mentor One", email="mentor1@example.edu")
        new_mentor_member = FacultyMember(user=new_mentor_user, name="Mentor Two", email="mentor2@example.edu")
        coordinator_member = FacultyMember(user=coordinator_user, name="Coordinator One", email="coord1@example.edu")
        consultant_member = FacultyMember(user=consultant_user, name="Consultant One", email="consultant1@example.edu")

        mentor = Mentor(faculty_member=mentor_member, office="A-101")
        new_mentor = Mentor(faculty_member=new_mentor_member, office="A-102")
        coordinator = MCPCoordinator(faculty_member=coordinator_member)
        coordinator.assign_department(department)
        consultant = FacultyConsultant(faculty_member=consultant_member)
        consultant.assign_faculty(faculty)

        student = Student(
            student_id="9000000091",
            user=student_user,
            name="Student One",
            email=Student.generate_email_from_student_id("9000000091"),
            major=major,
        )

        group = MCPGroup(
            group_code="2024-2025-Y2",
            academic_year="2024-2025",
            year_label="Y2",
            major=major,
        )
        group.change_mentor(mentor)
        group.add_student(student)
        group.remove_student(student)
        group.add_student(student)
        group.change_mentor(new_mentor)

        db.session.add(faculty)
        db.session.commit()

        self.assertTrue(faculty.has_department_name("computer science"))
        self.assertTrue(department.has_major_name("computer science"))
        self.assertEqual(len(student.group_memberships), 2)
        self.assertEqual(len(group.get_active_students()), 1)
        self.assertIs(group.current_mentor, new_mentor)
        self.assertEqual(len(group.mentor_assignments), 2)
        self.assertEqual(len([item for item in group.mentor_assignments if item.status == "inactive"]), 1)
        self.assertEqual(len([item for item in group.mentor_assignments if item.status == "active"]), 1)
        self.assertIs(consultant.faculty, faculty)
        self.assertIs(coordinator.department, department)


if __name__ == "__main__":
    unittest.main()
