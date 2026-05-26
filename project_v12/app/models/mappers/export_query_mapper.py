from app.models import Student
from app.utils.access_control import (
    can_faculty_consultant_access_student,
    can_mentor_access_student,
    faculty_consultant_profile,
)


def students_for_faculty_consultant_export(
    user,
    academic_years=None,
    department_name=None,
    major_name=None,
    mentor_name=None,
    student_name=None,
    department_id=None,
    major_id=None,
    mentor_id=None,
    require_records=False,
):
    consultant = faculty_consultant_profile(user)
    if consultant is None or consultant.faculty_id is None:
        return []

    students = []
    for student in Student.query.filter_by(status="active").all():
        if not can_faculty_consultant_access_student(user, student):
            continue
        if not _student_matches_filters(
            student,
            academic_years=academic_years,
            department_name=department_name,
            major_name=major_name,
            mentor_name=mentor_name,
            student_name=student_name,
            department_id=department_id,
            major_id=major_id,
            mentor_id=mentor_id,
            require_records=require_records,
        ):
            continue
        students.append(student)
    return students


def students_for_mentor_export(user, student_ids=None):
    requested_ids = {item for item in (student_ids or []) if item}
    students = []
    for student in Student.query.filter_by(status="active").all():
        if not can_mentor_access_student(user, student):
            continue
        if requested_ids and student.student_id not in requested_ids:
            continue
        students.append(student)
    return students


def records_for_student_export(student, academic_year=None, academic_years=None, mentor_id=None):
    year_set = _year_set(academic_years or ([academic_year] if academic_year else None))
    records = []
    for record in student.interview_records:
        if not record.is_active:
            continue
        if mentor_id is not None and record.mentor_id != mentor_id:
            continue
        if year_set:
            group = record.mcp_group
            if group is None or group.academic_year not in year_set:
                continue
        records.append(record)
    return sorted(records, key=lambda item: item.interview_datetime)


def _student_matches_filters(
    student,
    academic_years=None,
    department_name=None,
    major_name=None,
    mentor_name=None,
    student_name=None,
    department_id=None,
    major_id=None,
    mentor_id=None,
    require_records=False,
):
    if student_name and not _student_matches_name_or_id(student, student_name):
        return False

    year_set = _year_set(academic_years)
    groups = _groups_for_student(student, year_set)
    if year_set and not groups:
        return False

    majors = [group.major for group in groups if group.major is not None] or [student.major]
    if major_id and not any(_matches_id(getattr(major, "id", None), major_id) for major in majors):
        return False
    if major_name and not any(_major_matches_name_or_id(major, major_name) for major in majors):
        return False
    departments = [getattr(major, "department", None) for major in majors]
    if department_id and not any(
        _matches_id(getattr(department, "id", None), department_id) for department in departments
    ):
        return False
    if department_name and not any(_department_matches_name_or_id(department, department_name) for department in departments):
        return False

    records = records_for_student_export(
        student,
        academic_years=academic_years,
        mentor_id=mentor_id,
    )
    if mentor_id and not records:
        return False
    if mentor_name:
        if not any(_group_matches_mentor_name_or_id(group, mentor_name) for group in groups):
            return False
        records = records or records_for_student_export(
            student,
            academic_years=academic_years,
        )
        if require_records and not any(_record_matches_mentor_name_or_id(record, mentor_name) for record in records):
            return False
    if require_records and not records:
        return False
    return True


def _year_set(academic_years):
    if not academic_years:
        return set()
    return {str(year).strip() for year in academic_years if str(year).strip()}


def _groups_for_student(student, year_set):
    groups = []
    for membership in student.group_memberships:
        group = membership.mcp_group
        if group is not None and (not year_set or group.academic_year in year_set):
            groups.append(group)
    for record in student.interview_records:
        group = record.mcp_group
        if group is not None and (not year_set or group.academic_year in year_set):
            groups.append(group)
    if not groups and not year_set:
        group = student.get_current_group()
        if group is not None:
            groups.append(group)
    seen = set()
    unique_groups = []
    for group in groups:
        if group.id in seen:
            continue
        seen.add(group.id)
        unique_groups.append(group)
    return unique_groups


def _exact(value, keyword):
    return (value or "").strip().casefold() == str(keyword or "").strip().casefold()


def _matches_id(value, keyword):
    return str(value) == str(keyword or "").strip()


def _student_matches_name_or_id(student, keyword):
    return student is not None and (
        _exact(student.name, keyword)
        or _matches_id(student.student_id, keyword)
    )


def _major_matches_name_or_id(major, keyword):
    return major is not None and (
        _exact(major.name, keyword)
        or _matches_id(major.id, keyword)
    )


def _department_matches_name_or_id(department, keyword):
    return department is not None and (
        _exact(department.name, keyword)
        or _matches_id(department.id, keyword)
    )


def _group_matches_mentor_name_or_id(group, mentor_name):
    mentor = getattr(group, "current_mentor", None)
    faculty_member = getattr(mentor, "faculty_member", None)
    return faculty_member is not None and (
        _exact(faculty_member.name, mentor_name)
        or _matches_id(faculty_member.faculty_member_id, mentor_name)
    )


def _record_matches_mentor_name_or_id(record, mentor_name):
    mentor = getattr(record, "mentor", None)
    faculty_member = getattr(mentor, "faculty_member", None)
    return faculty_member is not None and (
        _exact(faculty_member.name, mentor_name)
        or _matches_id(faculty_member.faculty_member_id, mentor_name)
    )
