import re

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy.exc import SQLAlchemyError
from zipfile import BadZipFile

from app import db
from app.models import (
    Department,
    Faculty,
    FacultyMember,
    Major,
    MCPCoordinator,
    MCPGroup,
    Mentor,
    Student,
    User,
)
from app.models.mappers.import_validation import (
    REQUIRED_ALLOCATION_COLUMNS,
    REQUIRED_COORDINATOR_COLUMNS,
    REQUIRED_ORGANIZATION_COLUMNS,
    ImportResult,
    clean_text,
    ensure_required_values,
    map_headers,
    normalize_email,
    normalize_key,
    normalize_student_status,
    group_year_label,
    row_dict,
    validate_academic_year,
    validate_group_id,
    validate_student_id,
)


DEMO_STUDENT_EMAIL_OVERRIDES = {
    "9000000092": "9000000092@example.edu",
    "9000000094": "9000000094@example.edu",
}


def import_organization_structure(path):
    result = ImportResult("Organization Structure Import")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_ORGANIZATION_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        return result

    try:
        for row_number, row in enumerate(rows, start=2):
            data = row_dict(row or (), header_map)
            if _is_blank_row(data, REQUIRED_ORGANIZATION_COLUMNS):
                continue
            try:
                ensure_required_values(data, REQUIRED_ORGANIZATION_COLUMNS)
            except ValueError as exc:
                result.add_error(row_number, str(exc))
                continue

            try:
                faculty = _get_or_create_faculty(data["Faculty"], result, row_number)
                department = _get_or_create_department(faculty, data["Department"], result, row_number)
                _get_or_create_major(department, data["Major"], result, row_number)
            except ValueError as exc:
                result.add_error(row_number, str(exc))
                continue

        db.session.commit()
    except (SQLAlchemyError, ValueError):
        db.session.rollback()
        raise
    finally:
        workbook.close()

    return result


def import_allocation(path, consultant, academic_year):
    academic_year = validate_academic_year(academic_year)
    result = ImportResult("Students and Mentors Allocation Import")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_ALLOCATION_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        return result

    try:
        for row_number, row in enumerate(rows, start=2):
            data = row_dict(row or (), header_map)
            if _is_blank_row(data, REQUIRED_ALLOCATION_COLUMNS):
                continue
            try:
                _import_allocation_row(data, consultant, academic_year, result, row_number)
            except ValueError as exc:
                result.add_error(row_number, str(exc))
                continue
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    finally:
        workbook.close()

    return result


def import_coordinators(path, consultant, actor_user=None):
    result = ImportResult("MCP Coordinator Import")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_COORDINATOR_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        return result

    try:
        for row_number, row in enumerate(rows, start=2):
            data = row_dict(row or (), header_map)
            if _is_blank_row(data, REQUIRED_COORDINATOR_COLUMNS):
                continue
            try:
                _import_coordinator_row(data, consultant, result, row_number, actor_user=actor_user)
            except ValueError as exc:
                result.add_error(row_number, str(exc))
                continue
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    finally:
        workbook.close()

    return result


def _open_workbook(path, result):
    try:
        return load_workbook(path, read_only=True, data_only=True)
    except (InvalidFileException, BadZipFile, OSError, ValueError) as exc:
        result.add_error("file", f"Invalid Excel file. Please upload a valid .xlsx workbook. Detail: {exc}")
        return None


def preview_organization_structure(path):
    result = ImportResult("Organization Structure Preview")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return REQUIRED_ORGANIZATION_COLUMNS, [], result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    preview_rows = []

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_ORGANIZATION_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        workbook.close()
        return REQUIRED_ORGANIZATION_COLUMNS, preview_rows, result

    for row_number, row in enumerate(rows, start=2):
        data = row_dict(row or (), header_map)
        if _is_blank_row(data, REQUIRED_ORGANIZATION_COLUMNS):
            continue
        row_errors = []
        try:
            ensure_required_values(data, REQUIRED_ORGANIZATION_COLUMNS)
        except ValueError as exc:
            message = str(exc)
            row_errors.append(message)
            result.add_error(row_number, message)
        preview_rows.append(
            {
                "row_number": row_number,
                "cells": [data[column] for column in REQUIRED_ORGANIZATION_COLUMNS],
                "errors": row_errors,
            }
        )

    workbook.close()
    return REQUIRED_ORGANIZATION_COLUMNS, preview_rows, result


def preview_allocation(path, consultant, academic_year):
    academic_year = validate_academic_year(academic_year)
    result = ImportResult("Students and Mentors Allocation Preview")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return REQUIRED_ALLOCATION_COLUMNS, [], result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    preview_rows = []

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_ALLOCATION_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        workbook.close()
        return REQUIRED_ALLOCATION_COLUMNS, preview_rows, result

    for row_number, row in enumerate(rows, start=2):
        data = row_dict(row or (), header_map)
        if _is_blank_row(data, REQUIRED_ALLOCATION_COLUMNS):
            continue
        row_errors = []
        try:
            ensure_required_values(data, REQUIRED_ALLOCATION_COLUMNS)
            validate_student_id(data["Student ID"])
            normalize_student_status(data["Status"])
            validate_group_id(data["Group ID"], academic_year)
            if _find_major_in_faculty(data["Major"], consultant.faculty_id) is None:
                raise ValueError("Major does not exist in this faculty scope")
            if not normalize_email(data["Mentor Email"]):
                raise ValueError("Mentor Email is required")
        except ValueError as exc:
            message = str(exc)
            row_errors.append(message)
            result.add_error(row_number, message)
        preview_rows.append(
            {
                "row_number": row_number,
                "cells": [data[column] for column in REQUIRED_ALLOCATION_COLUMNS],
                "errors": row_errors,
            }
        )

    workbook.close()
    return REQUIRED_ALLOCATION_COLUMNS, preview_rows, result


def preview_coordinators(path, consultant, actor_user=None):
    result = ImportResult("MCP Coordinator Preview")
    workbook = _open_workbook(path, result)
    if workbook is None:
        return REQUIRED_COORDINATOR_COLUMNS, [], result
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    preview_rows = []

    try:
        header_map = map_headers(next(rows, None) or (), REQUIRED_COORDINATOR_COLUMNS)
    except ValueError as exc:
        result.add_error("header", str(exc))
        workbook.close()
        return REQUIRED_COORDINATOR_COLUMNS, preview_rows, result

    actor_member = getattr(actor_user, "faculty_member_profile", None)
    for row_number, row in enumerate(rows, start=2):
        data = row_dict(row or (), header_map)
        if _is_blank_row(data, REQUIRED_COORDINATOR_COLUMNS):
            continue
        row_errors = []
        try:
            ensure_required_values(data, REQUIRED_COORDINATOR_COLUMNS)
            email = normalize_email(data["Email"])
            if not email:
                raise ValueError("Email is required")
            _validate_faculty_member_import_identity(email, User.TYPE_FACULTY_MEMBER)
            department = _find_department_in_faculty(data["Department"], consultant.faculty_id)
            if department is None:
                raise ValueError("Department does not exist in this faculty scope")
            faculty_member = _find_faculty_member_by_email(email)
            if (
                actor_member is not None
                and faculty_member is not None
                and faculty_member.faculty_member_id == actor_member.faculty_member_id
            ):
                raise ValueError("Faculty Consultant cannot designate themselves as MCP Coordinator.")
        except ValueError as exc:
            message = str(exc)
            row_errors.append(message)
            result.add_error(row_number, message)
        preview_rows.append(
            {
                "row_number": row_number,
                "cells": [data[column] for column in REQUIRED_COORDINATOR_COLUMNS],
                "errors": row_errors,
            }
        )

    workbook.close()
    return REQUIRED_COORDINATOR_COLUMNS, preview_rows, result


def _is_blank_row(data, columns):
    return all(not clean_text(data.get(column)) for column in columns)


def _import_allocation_row(data, consultant, academic_year, result, row_number):
    ensure_required_values(data, REQUIRED_ALLOCATION_COLUMNS)
    group_code = validate_group_id(data["Group ID"], academic_year)

    major = _find_major_in_faculty(data["Major"], consultant.faculty_id)
    if major is None:
        faculty_name = getattr(getattr(consultant, "faculty", None), "name", consultant.faculty_id)
        raise ValueError(
            f"Row {row_number}: The major {clean_text(data['Major'])} does not belong to the current faculty {faculty_name}."
        )
    existing_group = _find_group(group_code, academic_year)
    if existing_group is not None and existing_group.major_id != major.id:
        existing_major = getattr(getattr(existing_group, "major", None), "name", "unknown")
        raise ValueError(
            f"Row {row_number}: Existing group {group_code} belongs to major {existing_major}, but the imported row uses major {major.name}."
        )

    status = normalize_student_status(data["Status"])
    student = _get_or_create_student(data, major, status, academic_year, result, row_number)
    mentor = _get_or_create_mentor(
        data["Mentor"],
        data["Mentor Email"],
        data["Office"],
        major,
        result,
        row_number,
    )
    group = _get_or_create_group(group_code, academic_year, major, result)

    if group.current_mentor_id != mentor.faculty_member_id:
        _validate_group_mentor_major_match(group, mentor, row_number)
        group.change_mentor(mentor)
        result.updated += 1

    _assign_student_to_group(student, group, academic_year, result)


def _import_coordinator_row(data, consultant, result, row_number, actor_user=None):
    ensure_required_values(data, REQUIRED_COORDINATOR_COLUMNS)
    department = _find_department_in_faculty(data["Department"], consultant.faculty_id)
    if department is None:
        raise ValueError("Department does not exist in this faculty scope")

    faculty_member = _get_or_create_faculty_member(
        name=data["Coordinator Name"],
        email=data["Email"],
        result=result,
        row_number=row_number,
        account_prefix="coord",
        role_label="coordinator",
    )
    actor_member = getattr(actor_user, "faculty_member_profile", None)
    if actor_member is not None and faculty_member.faculty_member_id == actor_member.faculty_member_id:
        raise ValueError("Faculty Consultant cannot designate themselves as MCP Coordinator.")
    coordinator = faculty_member.coordinator_profile
    if coordinator is None:
        coordinator = MCPCoordinator(faculty_member=faculty_member)
        db.session.add(coordinator)
        result.created += 1
    elif not coordinator.is_active:
        coordinator.status = "active"
        result.updated += 1
    else:
        result.reused += 1

    current = department.get_active_coordinator()
    if current is not None and current.faculty_member_id != coordinator.faculty_member_id:
        # Stage 6 intentionally keeps the coordinator replacement model minimal:
        # current assignment history is not persisted until a dedicated history table is added.
        current.status = "inactive"
        result.updated += 1

    if coordinator.department_id != department.id:
        coordinator.assign_department(department)
        result.updated += 1


def _get_or_create_faculty(name, result, row_number=None):
    name = clean_text(name)
    matches = _find_faculties_by_name(name)
    if len(matches) > 1:
        raise ValueError(_ambiguous_faculty_message(name, matches))
    faculty = matches[0] if matches else None
    if faculty is not None:
        if not faculty.faculty_code and _looks_like_code(name):
            faculty.faculty_code = name.upper()
        if faculty.name != name:
            old_name = faculty.name
            faculty.name = name
            result.updated += 1
            _add_import_warning(
                result,
                row_number,
                f"Updated Faculty #{faculty.id} display name from '{old_name}' to '{name}' by case-insensitive match.",
            )
            return faculty
        result.reused += 1
        return faculty
    faculty = Faculty(name=name, faculty_code=name.upper() if _looks_like_code(name) else None)
    db.session.add(faculty)
    result.created += 1
    return faculty


def _get_or_create_department(faculty, name, result, row_number=None):
    name = clean_text(name)
    matches = _find_departments_by_name(name)
    if len(matches) > 1:
        raise ValueError(_ambiguous_department_message(name, matches))
    department = matches[0] if matches else None
    if department is not None:
        changed = False
        if department.name != name:
            old_name = department.name
            department.name = name
            changed = True
            result.updated += 1
            _add_import_warning(
                result,
                row_number,
                f"Updated Department #{department.id} display name from '{old_name}' to '{name}' by case-insensitive match.",
            )
        if department.faculty_id != faculty.id:
            old_parent = _faculty_label(department.faculty)
            new_parent = _faculty_label(faculty)
            department.faculty = faculty
            changed = True
            result.updated += 1
            _add_import_warning(
                result,
                row_number,
                f"Moved Department #{department.id} '{department.name}' from {old_parent} to {new_parent}.",
            )
        if not changed:
            result.reused += 1
        return department
    department = Department(name=name)
    faculty.add_department(department)
    db.session.add(department)
    result.created += 1
    return department


def _get_or_create_major(department, name, result, row_number=None):
    name = clean_text(name)
    matches = _find_majors_by_name(name)
    if len(matches) > 1:
        raise ValueError(_ambiguous_major_message(name, matches))
    major = matches[0] if matches else None
    if major is not None:
        changed = False
        if major.name != name:
            old_name = major.name
            major.name = name
            changed = True
            result.updated += 1
            _add_import_warning(
                result,
                row_number,
                f"Updated Major #{major.id} display name from '{old_name}' to '{name}' by case-insensitive match.",
            )
        if major.department_id != department.id:
            old_parent = _department_label(major.department)
            new_parent = _department_label(department)
            major.department = department
            changed = True
            result.updated += 1
            _add_import_warning(
                result,
                row_number,
                f"Moved Major #{major.id} '{major.name}' from {old_parent} to {new_parent}.",
            )
        if not changed:
            result.reused += 1
        return major
    major = Major(name=name)
    department.add_major(major)
    db.session.add(major)
    result.created += 1
    return major


def _get_or_create_student(data, major, academic_status, academic_year, result, row_number):
    student_id = validate_student_id(data["Student ID"])
    email = _student_email(student_id)
    student = Student.query.get(student_id)
    if student is None:
        user, _created_user = _get_or_create_user(
            account=student_id,
            name=data["Student Name"],
            email=email,
            user_type=User.TYPE_STUDENT,
        )
        user.email = email
        student = Student(
            student_id=student_id,
            user=user,
            name=clean_text(data["Student Name"]),
            email=email,
            major=major,
            academic_status=academic_status,
        )
        db.session.add(student)
        result.created += 1
        return student

    if student.user is not None and student.user.email != email:
        student.user.email = email
        result.updated += 1
    if student.email != email:
        student.email = email
        result.updated += 1

    imported_name = clean_text(data["Student Name"])
    if not clean_text(student.name):
        student.name = imported_name
        result.updated += 1
    elif normalize_key(student.name) != normalize_key(imported_name):
        result.add_warning(row_number, "Student name differs from existing value; kept existing name")

    if student.academic_status != academic_status:
        student.update_academic_status(academic_status)
        result.updated += 1
    if student.major_id != major.id:
        current_membership = student.get_current_group_membership(academic_year=academic_year)
        current_group = current_membership.mcp_group if current_membership is not None else None
        if current_group is not None and current_group.major_id != major.id:
            raise ValueError(
                f"Row {row_number}: Student {student.student_id} is already linked to group {current_group.group_code} with major {current_group.major.name}, which does not match imported major {major.name}."
            )
        student.major = major
        result.updated += 1
    result.reused += 1
    return student


def _get_or_create_mentor(name, email, office, major, result, row_number):
    faculty_member = _get_or_create_faculty_member(
        name,
        email,
        result,
        row_number,
        account_prefix="mentor",
        role_label="mentor",
    )
    mentor = faculty_member.mentor_profile
    if mentor is None:
        mentor = Mentor(
            faculty_member=faculty_member,
            office=clean_text(office) or None,
            major=major,
        )
        db.session.add(mentor)
        result.created += 1
        return mentor

    imported_office = clean_text(office)
    if imported_office and not clean_text(mentor.office):
        mentor.update_office(imported_office)
        result.updated += 1
    elif imported_office and normalize_key(mentor.office) != normalize_key(imported_office):
        result.add_warning(row_number, "Mentor office differs from existing value; kept existing office")
    if mentor.major_id is None:
        mentor.major = major
        result.updated += 1
    elif mentor.major_id != major.id:
        raise ValueError(
            f"Row {row_number}: Mentor {faculty_member.name} belongs to major {mentor.major.name}, but the imported row uses major {major.name}."
        )
    result.reused += 1
    return mentor


def _get_or_create_faculty_member(name, email, result, row_number, account_prefix="fm", role_label="faculty member"):
    email = normalize_email(email)
    if not email:
        raise ValueError("Email is required")
    faculty_member = _find_faculty_member_by_email(email)
    if faculty_member is not None:
        imported_name = clean_text(name)
        if imported_name and normalize_key(faculty_member.name) != normalize_key(imported_name):
            result.add_warning(row_number, "Faculty member name differs from existing value; kept existing name")
        if faculty_member.email != email:
            faculty_member.email = email
            result.updated += 1
        if faculty_member.user is not None and faculty_member.user.email != email:
            faculty_member.user.email = email
            result.updated += 1
        result.reused += 1
        return faculty_member

    account = _generated_account(account_prefix, email)
    user, created_user = _get_or_create_user(
        account=account,
        name=name,
        email=email,
        user_type=User.TYPE_FACULTY_MEMBER,
    )
    if getattr(user, "faculty_member_profile", None) is not None:
        faculty_member = user.faculty_member_profile
        imported_name = clean_text(name)
        if imported_name and normalize_key(faculty_member.name) != normalize_key(imported_name):
            result.add_warning(row_number, "Faculty member name differs from existing value; kept existing name")
        if faculty_member.email != email:
            faculty_member.email = email
            result.updated += 1
        result.reused += 1
        return faculty_member
    if created_user:
        result.add_warning(
            row_number,
            f"Created {role_label} login account '{user.account}' for {clean_text(name)} ({email}). Default password is pwd.",
        )
    faculty_member = FacultyMember(
        user=user,
        name=clean_text(name),
        email=email,
    )
    db.session.add(faculty_member)
    result.created += 1
    return faculty_member


def _get_or_create_user(account, name, email, user_type):
    email = normalize_email(email)
    if email:
        user = User.query.filter_by(email=email).first()
        if user is not None:
            if user.user_type != user_type:
                raise ValueError(f"Email {email} is already used by a different user type")
            return user, False
    candidate = _unique_account(account, email=email, user_type=user_type)
    user = User.query.filter_by(account=candidate).first()
    if user is not None:
        if user.user_type != user_type:
            raise ValueError(f"Generated account '{candidate}' is already used by a different user type")
        if normalize_email(user.email) != email:
            raise ValueError(
                f"Generated account '{candidate}' is already linked to {clean_text(user.email) or 'another user'}."
            )
        return user, False
    user = User(
        account=candidate,
        password="pwd",
        name=clean_text(name),
        email=email,
        user_type=user_type,
    )
    db.session.add(user)
    return user, True


def _generated_account(prefix, email):
    prefix = clean_text(prefix)
    local_part = normalize_email(email).split("@", 1)[0] if normalize_email(email) else ""
    if re.fullmatch(rf"{re.escape(prefix)}\d+", local_part, flags=re.IGNORECASE):
        return local_part.lower()
    return f"{prefix}1"


def _unique_account(base, email=None, user_type=None):
    candidate = clean_text(base)
    match = re.fullmatch(r"([A-Za-z_]+)(\d+)", candidate or "")
    prefix = match.group(1) if match else candidate
    suffix = int(match.group(2)) + 1 if match else 2
    normalized_email = normalize_email(email)
    while True:
        user = User.query.filter_by(account=candidate).first()
        if user is None:
            return candidate
        if user_type is not None and user.user_type == user_type and normalize_email(user.email) == normalized_email:
            return candidate
        candidate = f"{prefix}{suffix}"
        suffix += 1


def _find_faculty_member_by_email(email):
    email = normalize_email(email)
    faculty_member = FacultyMember.query.filter_by(email=email).first()
    if faculty_member is not None:
        return faculty_member
    user = User.query.filter_by(email=email).first()
    return getattr(user, "faculty_member_profile", None) if user is not None else None


def _validate_faculty_member_import_identity(email, user_type):
    email = normalize_email(email)
    if not email:
        raise ValueError("Email is required")
    user = User.query.filter_by(email=email).first()
    if user is not None and user.user_type != user_type:
        raise ValueError(f"Email {email} is already used by a different user type")
    _unique_account(_generated_account("coord", email), email=email, user_type=user_type)


def _get_or_create_group(group_code, academic_year, major, result):
    group_code = clean_text(group_code)
    group = _find_group(group_code, academic_year)
    if group is not None:
        result.reused += 1
        return group
    group = MCPGroup(
        academic_year=academic_year,
        year_label=group_year_label(group_code),
        group_code=group_code,
        major=major,
    )
    db.session.add(group)
    result.created += 1
    return group


def _find_group(group_code, academic_year):
    return MCPGroup.query.filter_by(
        academic_year=academic_year,
        group_code=clean_text(group_code),
    ).first()


def _assign_student_to_group(student, group, academic_year, result):
    current_membership = student.get_current_group_membership(academic_year=academic_year)
    if current_membership is not None:
        if current_membership.group_id == group.id or current_membership.mcp_group is group:
            result.reused += 1
            return current_membership
        current_membership.close(status="reassigned")
        result.updated += 1

    group.add_student(student)
    result.created += 1
    return student.get_current_group_membership(academic_year=academic_year)


def _validate_group_mentor_major_match(group, mentor, row_number):
    if group is None or mentor is None or group.major is None or mentor.major is None:
        return
    if group.major is mentor.major:
        return
    if mentor.major_id != group.major_id:
        raise ValueError(
            f"Row {row_number}: Mentor {mentor.faculty_member.name} belongs to major {mentor.major.name}, but group {group.group_code} belongs to major {group.major.name}."
        )


def _find_major_in_faculty(name, faculty_id):
    target = normalize_key(name)
    for major in Major.query.filter_by(status="active").all():
        department = major.department
        if (
            department is not None
            and department.faculty_id == faculty_id
            and normalize_key(major.name) == target
        ):
            return major
    return None


def _find_department_in_faculty(name, faculty_id):
    target = normalize_key(name)
    for department in Department.query.filter_by(faculty_id=faculty_id, status="active").all():
        if normalize_key(department.name) == target:
            return department
    return None


def _find_departments_by_name(name):
    target = normalize_key(name)
    return [
        department
        for department in Department.query.all()
        if normalize_key(department.name) == target
    ]


def _find_faculties_by_name(name):
    target = normalize_key(name)
    target_code = target.upper()
    return [
        faculty
        for faculty in Faculty.query.all()
        if normalize_key(faculty.name) == target
        or normalize_key(faculty.faculty_code) == target
        or (faculty.faculty_code and faculty.faculty_code.upper() == target_code)
    ]


def _looks_like_code(value):
    text = clean_text(value)
    return bool(text) and text.upper() == text and " " not in text and len(text) <= 30


def _find_majors_by_name(name):
    target = normalize_key(name)
    return [
        major
        for major in Major.query.all()
        if normalize_key(major.name) == target
    ]


def _ambiguous_faculty_message(name, faculties):
    details = ", ".join(_faculty_label(faculty) for faculty in faculties)
    return (
        f"Ambiguous faculty name '{name}'. Found multiple existing faculties with "
        f"the same normalized name: {details}. Please merge or rename duplicates before importing."
    )


def _ambiguous_department_message(name, departments):
    details = ", ".join(_department_label(department) for department in departments)
    return (
        f"Ambiguous department name '{name}'. Found multiple existing departments "
        f"with the same normalized name: {details}. Please merge or rename duplicates before importing."
    )


def _ambiguous_major_message(name, majors):
    details = ", ".join(_major_label(major) for major in majors)
    return (
        f"Ambiguous major name '{name}'. Found multiple existing majors with the "
        f"same normalized name: {details}. Please merge or rename duplicates before importing."
    )


def _faculty_label(faculty):
    if faculty is None:
        return "unknown Faculty"
    code = f" '{faculty.faculty_code}'" if faculty.faculty_code else ""
    return f"Faculty #{faculty.id}{code} '{faculty.name}'"


def _department_label(department):
    if department is None:
        return "unknown Department"
    return f"Department #{department.id} '{department.name}' under {_faculty_label(department.faculty)}"


def _major_label(major):
    if major is None:
        return "unknown Major"
    return f"Major #{major.id} '{major.name}' under {_department_label(major.department)}"


def _add_import_warning(result, row_number, message):
    result.add_warning(row_number or "n/a", message)


def _student_email(student_id):
    student_id = clean_text(student_id)
    return DEMO_STUDENT_EMAIL_OVERRIDES.get(
        student_id,
        Student.generate_email_from_student_id(student_id),
    )
