from functools import wraps

from flask import abort, redirect, render_template, request, session, url_for

from app.models import Student, User


ROLE_ADMIN = "admin"
ROLE_FACULTY_CONSULTANT = "faculty_consultant"
ROLE_MENTOR = "mentor"
ROLE_STUDENT = "student"
ROLE_COORDINATOR = "coordinator"
ROLE_SUPPORTING_STAFF = "supporting_staff"


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return User.query.get(user_id)


def current_student():
    user = current_user()
    if user is None or not user.is_student():
        return None
    return user.student_profile


def current_faculty_member():
    user = current_user()
    if user is None or not user.is_faculty_member():
        return None
    return user.faculty_member_profile


def user_roles(user):
    if user is None:
        return set()

    roles = set()
    if user.is_admin():
        roles.add(ROLE_ADMIN)
    if user.is_supporting_staff():
        roles.add(ROLE_SUPPORTING_STAFF)
    if user.is_student() and user.student_profile is not None and user.student_profile.is_active:
        roles.add(ROLE_STUDENT)
    if user.is_faculty_member() and user.faculty_member_profile is not None:
        faculty_member = user.faculty_member_profile
        if faculty_member.is_faculty_consultant:
            roles.add(ROLE_FACULTY_CONSULTANT)
        if faculty_member.is_mentor:
            roles.add(ROLE_MENTOR)
        if faculty_member.is_mcp_coordinator:
            roles.add(ROLE_COORDINATOR)
    return roles


def has_role(user, role):
    return role in user_roles(user)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped_view(*args, **kwargs):
            user = current_user()
            if user_roles(user).isdisjoint(set(roles)):
                abort(403)
            return view(*args, **kwargs)

        return wrapped_view

    return decorator



def assigned_student_required(view):
    """Require a logged-in student to have an active MCP group before using student functions."""

    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        student = student_from_user_or_404(current_user())
        if student.get_current_group() is None:
            session.clear()
            return render_template(
                "warning.html",
                message="You are not assigned to an MCP group. Please contact staff and quit the system.",
            ), 403
        return view(*args, **kwargs)

    return wrapped_view


def faculty_consultant_profile(user):
    faculty_member = getattr(user, "faculty_member_profile", None)
    return getattr(faculty_member, "faculty_consultant_profile", None)


def mentor_profile(user):
    faculty_member = getattr(user, "faculty_member_profile", None)
    return getattr(faculty_member, "mentor_profile", None)


def coordinator_profile(user):
    faculty_member = getattr(user, "faculty_member_profile", None)
    return getattr(faculty_member, "coordinator_profile", None)


def same_faculty(faculty_id, student):
    if faculty_id is None or student is None or student.major is None:
        return False
    department = student.major.department
    return department is not None and department.faculty_id == faculty_id


def can_faculty_consultant_access_student(user, student):
    consultant = faculty_consultant_profile(user)
    return (
        consultant is not None
        and consultant.is_active
        and same_faculty(consultant.faculty_id, student)
    )


def can_faculty_consultant_access_group(user, group):
    consultant = faculty_consultant_profile(user)
    if consultant is None or not consultant.is_active or group is None or group.major is None:
        return False
    department = group.major.department
    return department is not None and department.faculty_id == consultant.faculty_id


def can_faculty_consultant_access_mentor(user, mentor):
    consultant = faculty_consultant_profile(user)
    if consultant is None or not consultant.is_active or mentor is None:
        return False
    major = getattr(mentor, "major", None)
    department = getattr(major, "department", None)
    if department is not None and department.faculty_id == consultant.faculty_id:
        return True
    return any(
        can_faculty_consultant_access_group(user, group)
        for group in mentor.get_active_groups()
    )


def can_mentor_access_student(user, student):
    mentor = mentor_profile(user)
    if mentor is None or not mentor.is_active or student is None:
        return False
    return any(group.has_student(student) for group in mentor.get_active_groups())


def can_mentor_access_group(user, group):
    mentor = mentor_profile(user)
    return (
        mentor is not None
        and mentor.is_active
        and group is not None
        and group.current_mentor_id == mentor.faculty_member_id
        and group.is_active
    )


def can_coordinator_access_student(user, student):
    coordinator = coordinator_profile(user)
    if coordinator is None or not coordinator.is_active or student is None or student.major is None:
        return False
    department = student.major.department
    return department is not None and department.id == coordinator.department_id


def can_coordinator_access_mentor(user, mentor):
    coordinator = coordinator_profile(user)
    if coordinator is None or not coordinator.is_active or mentor is None:
        return False
    major = getattr(mentor, "major", None)
    if major is not None and major.department_id == coordinator.department_id:
        return True
    return any(
        group.major is not None
        and group.major.department_id == coordinator.department_id
        and group.is_active
        for group in mentor.get_active_groups()
    )



def can_coordinator_access_group(user, group):
    coordinator = coordinator_profile(user)
    if coordinator is None or not coordinator.is_active or group is None or group.major is None:
        return False
    return group.is_active and group.major.department_id == coordinator.department_id


def can_student_access_mentor(user, mentor):
    student = getattr(user, "student_profile", None)
    if student is None or mentor is None:
        return False
    group = student.get_current_group()
    return (
        group is not None
        and group.current_mentor_id == mentor.faculty_member_id
        and group.is_active
    )


def can_view_log(user, student):
    if has_role(user, ROLE_SUPPORTING_STAFF):
        return True
    return can_faculty_consultant_access_student(user, student)


def can_student_access_self(user, student):
    return (
        user is not None
        and user.is_student()
        and student is not None
        and user.student_profile is not None
        and user.student_profile.student_id == student.student_id
    )


def student_from_user_or_404(user):
    if user is None or not user.is_student() or user.student_profile is None:
        abort(403)
    student = Student.query.get(user.student_profile.student_id)
    if student is None:
        abort(400, "The student profile linked to this account no longer exists.")
    return student
