from app.models import MCPGroup, Mentor, Student
from app.models.mappers.import_validation import validate_student_id
from app.utils.access_control import (
    can_coordinator_access_mentor,
    can_coordinator_access_student,
    can_faculty_consultant_access_mentor,
    can_faculty_consultant_access_student,
    can_mentor_access_student,
)


def _exact(value, keyword):
    if not keyword:
        return True
    return (value or "").strip().casefold() == str(keyword).strip().casefold()


def _student_groups_for_filter(student, academic_year=None):
    groups = []
    for membership in student.group_memberships:
        if not (membership.is_current and membership.status == "active"):
            continue
        group = membership.mcp_group
        if group is None or not group.is_active:
            continue
        if academic_year and group.academic_year != academic_year:
            continue
        groups.append(group)
    if not groups and not academic_year:
        current_group = student.get_current_group()
        if current_group is not None:
            groups.append(current_group)
    return groups


def _student_matches_mentor_name(student, academic_year, mentor_name):
    if not mentor_name:
        return True
    for group in _student_groups_for_filter(student, academic_year=academic_year):
        mentor = getattr(group, "current_mentor", None)
        faculty_member = getattr(mentor, "faculty_member", None)
        if faculty_member is not None and _exact(faculty_member.name, mentor_name):
            return True
    return False


def search_students_for_faculty_consultant(user, student_id=None, academic_year=None, mentor_name=None):
    if student_id:
        student_id = validate_student_id(student_id)
    students = Student.query.filter_by(status="active").all()
    results = []
    for student in students:
        if not can_faculty_consultant_access_student(user, student):
            continue
        if student_id and student.student_id != student_id:
            continue
        if academic_year and not _student_groups_for_filter(student, academic_year=academic_year):
            continue
        if not _student_matches_mentor_name(student, academic_year, mentor_name):
            continue
        results.append(student)
    return results


def search_students_for_mentor(user, student_id=None):
    if student_id:
        student_id = validate_student_id(student_id)
    students = Student.query.filter_by(status="active").all()
    return [
        student
        for student in students
        if can_mentor_access_student(user, student)
        and (not student_id or student.student_id == student_id)
    ]


def search_students_for_coordinator(user, student_id=None):
    if student_id:
        student_id = validate_student_id(student_id)
    students = Student.query.filter_by(status="active").all()
    return [
        student
        for student in students
        if can_coordinator_access_student(user, student)
        and (not student_id or student.student_id == student_id)
    ]


def search_mentors_for_faculty_consultant(user, name=None, email=None, group_code=None, group_id=None, keyword=None):
    mentors = Mentor.query.filter_by(status="active").all()
    return [
        mentor
        for mentor in mentors
        if can_faculty_consultant_access_mentor(user, mentor)
        and _mentor_matches(mentor, name=name, email=email, group_code=group_code, group_id=group_id, keyword=keyword)
    ]


def search_mentors_for_coordinator(user, name=None, email=None, group_code=None, group_id=None, keyword=None):
    mentors = Mentor.query.filter_by(status="active").all()
    return [
        mentor
        for mentor in mentors
        if can_coordinator_access_mentor(user, mentor)
        and _mentor_matches(mentor, name=name, email=email, group_code=group_code, group_id=group_id, keyword=keyword)
    ]


def _mentor_matches(mentor, name=None, email=None, group_code=None, group_id=None, keyword=None):
    faculty_member = mentor.faculty_member
    if keyword:
        token = str(keyword).strip()
        lowered = token.casefold()
        return (
            faculty_member is not None
            and (
                (faculty_member.name or "").casefold() == lowered
                or (faculty_member.email or "").casefold() == lowered
                or (
                    getattr(faculty_member, "user", None) is not None
                    and (faculty_member.user.account or "").casefold() == lowered
                )
            )
        ) or any(
            (group.group_code or "").casefold() == lowered
            or str(group.id) == token
            for group in mentor.get_active_groups()
        )
    if name and (faculty_member is None or not _exact(faculty_member.name, name)):
        return False
    if email and (faculty_member is None or not _exact(faculty_member.email, email)):
        return False
    if group_code:
        group_token = str(group_code).strip()
        return any(
            _exact(group.group_code, group_token)
            or str(group.id) == group_token
            for group in mentor.get_active_groups()
        )
    if group_id:
        group_token = str(group_id).strip()
        return any(str(group.id) == group_token for group in mentor.get_active_groups())
    return True


def find_group_in_faculty(user, group_id):
    group = MCPGroup.query.get(group_id)
    if group is None:
        return None
    from app.utils.access_control import can_faculty_consultant_access_group

    return group if can_faculty_consultant_access_group(user, group) else None
