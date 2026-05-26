from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
import re

from app import db
from app.models import Department, Faculty, FacultyConsultant, FacultyMember, Major, User
from app.controller.ui_helpers import created_html_or_json, updated_html_or_json, wants_json_response
from app.controller.workflow_controller import request_data
from app.utils.access_control import ROLE_ADMIN, role_required
from app.utils.form_validation import clean_text, get_or_400


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("")
@role_required(ROLE_ADMIN)
def admin_home():
    payload = {
        "role": "administrator",
        "workflows": [
            "/admin/faculty-consultants/setup",
            "/admin/organization/setup",
            "/admin/supporting-staff/setup",
        ],
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_home.html",
        title="Administrator Homepage",
        subtitle="Choose one setup area. Return here before switching to another admin function.",
        actions=[
            {
                "label": "Faculty Consultants",
                "description": "Assign a consultant to a faculty.",
                "url": url_for("admin.consultant_setup"),
                "button": "Manage",
            },
            {
                "label": "Faculties, Departments, Majors",
                "description": "Add, update, delete, or import organization data.",
                "url": url_for("admin.organization_setup"),
                "button": "Manage",
            },
            {
                "label": "Supporting Staff",
                "description": "Create or update the single support account.",
                "url": url_for("admin.supporting_staff_setup"),
                "button": "Manage",
            },
        ],
        home_url=url_for("admin.admin_home"),
    )


@admin_bp.route("/setup")
@role_required(ROLE_ADMIN)
def admin_setup():
    return redirect(url_for("admin.organization_setup"))


@admin_bp.route("/faculty-consultants/setup")
@role_required(ROLE_ADMIN)
def consultant_setup():
    faculties = Faculty.query.order_by(Faculty.name).all()
    consultants = FacultyConsultant.query.order_by(FacultyConsultant.faculty_member_id).all()
    faculty_members = _eligible_faculty_members_for_consultant_setup(
        FacultyMember.query.order_by(FacultyMember.name).all()
    )
    return render_template(
        "admin_consultants.html",
        faculties=faculties,
        consultants=consultants,
        faculty_members=faculty_members,
        home_url=url_for("admin.admin_home"),
    )


@admin_bp.route("/organization/setup")
@role_required(ROLE_ADMIN)
def organization_setup():
    faculties = Faculty.query.filter_by(status="active").order_by(Faculty.name).all()
    departments = Department.query.filter_by(status="active").order_by(Department.name).all()
    majors = Major.query.filter_by(status="active").order_by(Major.name).all()
    return render_template(
        "admin_organization.html",
        faculties=faculties,
        departments=departments,
        majors=majors,
        manual_mode=False,
        home_url=url_for("admin.admin_home"),
    )


@admin_bp.route("/organization/manual")
@role_required(ROLE_ADMIN)
def organization_manual():
    faculties = Faculty.query.filter_by(status="active").order_by(Faculty.name).all()
    departments = Department.query.filter_by(status="active").order_by(Department.name).all()
    majors = Major.query.filter_by(status="active").order_by(Major.name).all()
    return render_template(
        "admin_organization.html",
        faculties=faculties,
        departments=departments,
        majors=majors,
        manual_mode=True,
        home_url=url_for("admin.admin_home"),
    )


@admin_bp.route("/supporting-staff/setup")
@role_required(ROLE_ADMIN)
def supporting_staff_setup():
    supporting_staff = _supporting_staff_display_rows()
    return render_template(
        "admin_supporting_staff.html",
        supporting_staff=supporting_staff,
        home_url=url_for("admin.admin_home"),
    )


@admin_bp.route("/faculty-consultants", methods=["POST"])
@role_required(ROLE_ADMIN)
def setup_faculty_consultant():
    data = request_data(request)
    faculty_member = _faculty_member_from_consultant_request(data)
    faculty = get_or_400(Faculty, data.get("faculty_id"), "Faculty")
    _ensure_active_parent(faculty, "Faculty")
    consultant = faculty_member.faculty_consultant_profile or FacultyConsultant(
        faculty_member=faculty_member
    )
    consultant.assign_faculty(faculty)
    db.session.add(consultant)
    db.session.commit()
    return updated_html_or_json(
        {"faculty_member_id": consultant.faculty_member_id, "faculty_id": consultant.faculty_id},
        "admin.consultant_setup",
        success_message="Faculty consultant saved successfully.",
    )


@admin_bp.route("/faculty-consultants/<int:faculty_member_id>/delete", methods=["POST"])
@role_required(ROLE_ADMIN)
def delete_faculty_consultant(faculty_member_id):
    consultant = _get_consultant_or_400(faculty_member_id)
    consultant.delete()
    db.session.commit()
    return updated_html_or_json(
        {"faculty_member_id": faculty_member_id, "status": "deleted"},
        "admin.consultant_setup",
        success_message="Faculty consultant role removed successfully.",
    )


@admin_bp.route("/supporting-staff", methods=["POST"])
@role_required(ROLE_ADMIN)
def setup_supporting_staff():
    data = request_data(request)
    account = _clean_limited(data.get("account"), required=True, field_name="Account", max_length=80)
    name = _clean_limited(data.get("name"), required=True, field_name="Name", max_length=100)
    email = _clean_limited(data.get("email"), required=False, field_name="Email", max_length=120)

    _validate_email(email)
    current_staff = _primary_supporting_staff(include_deleted=False)
    account_owner = User.query.filter_by(account=account).first()
    email_owner = User.query.filter_by(email=email).first() if email else None

    if current_staff is not None and account != current_staff.account:
        abort(400, "A Supporting Staff account already exists. Delete the current Supporting Staff before setting a new account.")

    if current_staff is not None:
        user = current_staff
        if email_owner is not None and email_owner.id != user.id:
            abort(400, f"Email {email} is already used by another account.")
    else:
        user = account_owner or email_owner
        if user is not None and user.user_type != User.TYPE_SUPPORTING_STAFF:
            abort(400, "Existing student or faculty-member accounts cannot be converted into Supporting Staff.")
        if user is None:
            user = User(account=account, password=data.get("password") or "pwd")
        elif account_owner is None and user.status != "deleted":
            abort(400, "A different active Supporting Staff account already uses this email.")

    if data.get("password"):
        user.set_password(data.get("password"))

    user.account = account
    user.name = name
    user.email = email
    user.user_type = User.TYPE_SUPPORTING_STAFF
    user.status = "active"
    db.session.add(user)
    db.session.flush()
    _delete_extra_supporting_staff(user.id)
    db.session.commit()
    return created_html_or_json(
        {"id": user.id, "account": user.account, "role": "supporting_staff"},
        "admin.supporting_staff_setup",
        success_message="Supporting staff account saved successfully.",
    )


@admin_bp.route("/supporting-staff/<int:user_id>/status", methods=["POST"])
@role_required(ROLE_ADMIN)
def set_supporting_staff_status(user_id):
    user = User.query.get(user_id)
    if user is None or user.user_type != User.TYPE_SUPPORTING_STAFF:
        abort(400, f"Supporting Staff account {user_id} does not exist.")
    status = clean_text(request_data(request).get("status"), required=True, field_name="Status")
    if status not in {"active", "inactive", "deleted"}:
        abort(400, "Status must be active, inactive, or deleted.")
    user.status = status
    db.session.commit()
    return updated_html_or_json({"id": user.id, "status": status}, "admin.supporting_staff_setup", success_message=f"Supporting staff account {status} successfully.")


def _supporting_staff_display_rows():
    user = _primary_supporting_staff(include_deleted=False)
    return [user] if user is not None else []


def _primary_supporting_staff(include_deleted=True):
    query = User.query.filter_by(user_type=User.TYPE_SUPPORTING_STAFF)
    if not include_deleted:
        query = query.filter(User.status != "deleted")
    users = query.order_by(User.id).all()
    for user in users:
        if user.status == "active":
            return user
    return users[0] if users else None


def _delete_extra_supporting_staff(primary_user_id):
    extras = User.query.filter(
        User.user_type == User.TYPE_SUPPORTING_STAFF,
        User.id != primary_user_id,
    ).all()
    for extra in extras:
        extra.status = "deleted"


@admin_bp.route("/faculties", methods=["POST"])
@role_required(ROLE_ADMIN)
def create_faculty():
    data = request_data(request)
    name, faculty_code = _faculty_name_and_code(data)
    faculty = _reusable_deleted_faculty(name, faculty_code)
    if faculty is not None:
        faculty.name = name
        faculty.faculty_code = faculty_code
        faculty.status = "active"
        db.session.commit()
        return created_html_or_json(
            {"id": faculty.id, "name": faculty.name, "faculty_code": faculty.faculty_code},
            "admin.organization_manual",
            success_message="Faculty restored successfully.",
        )
    _ensure_unique_faculty(name, faculty_code)
    faculty = Faculty(name=name, faculty_code=faculty_code)
    db.session.add(faculty)
    db.session.commit()
    return created_html_or_json(
        {"id": faculty.id, "name": faculty.name, "faculty_code": faculty.faculty_code},
        "admin.organization_manual",
        success_message="Faculty created successfully.",
    )


@admin_bp.route("/faculties/<int:faculty_id>/update", methods=["POST"])
@role_required(ROLE_ADMIN)
def update_faculty(faculty_id):
    faculty = get_or_400(Faculty, faculty_id, "Faculty")
    data = request_data(request)
    name, faculty_code = _faculty_name_and_code(data)
    _ensure_unique_faculty(name, faculty_code, exclude_id=faculty.id)
    faculty.name = name
    faculty.faculty_code = faculty_code
    new_status = _safe_status(data.get("status"), faculty.status or "active")
    _ensure_faculty_status_change_allowed(faculty, new_status)
    faculty.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": faculty.id, "name": faculty.name}, "admin.organization_manual", success_message="Faculty updated successfully.")


@admin_bp.route("/faculties/<int:faculty_id>/status", methods=["POST"])
@role_required(ROLE_ADMIN)
def set_faculty_status(faculty_id):
    faculty = get_or_400(Faculty, faculty_id, "Faculty")
    new_status = _status_from_form()
    _ensure_faculty_status_change_allowed(faculty, new_status)
    faculty.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": faculty.id, "status": faculty.status}, "admin.organization_manual", success_message=f"Faculty {faculty.status} successfully.")


@admin_bp.route("/departments", methods=["POST"])
@role_required(ROLE_ADMIN)
def create_department():
    data = request_data(request)
    faculty = get_or_400(Faculty, data.get("faculty_id"), "Faculty")
    _ensure_active_parent(faculty, "Faculty")
    name = _clean_limited(data.get("name"), required=True, field_name="Department name", max_length=120)
    department = _reusable_deleted_department(name)
    if department is not None:
        department.name = name
        department.faculty = faculty
        department.status = "active"
        db.session.commit()
        return created_html_or_json(
            {"id": department.id, "name": department.name, "faculty_id": department.faculty_id},
            "admin.organization_manual",
            success_message="Department restored successfully.",
        )
    _ensure_unique_department(name)
    department = Department(name=name)
    faculty.add_department(department)
    db.session.add(department)
    db.session.commit()
    return created_html_or_json(
        {"id": department.id, "name": department.name, "faculty_id": department.faculty_id},
        "admin.organization_manual",
        success_message="Department created successfully.",
    )


@admin_bp.route("/departments/<int:department_id>/update", methods=["POST"])
@role_required(ROLE_ADMIN)
def update_department(department_id):
    department = get_or_400(Department, department_id, "Department")
    data = request_data(request)
    faculty = get_or_400(Faculty, data.get("faculty_id"), "Faculty")
    _ensure_active_parent(faculty, "Faculty")
    name = _clean_limited(data.get("name"), required=True, field_name="Department name", max_length=120)
    _ensure_unique_department(name, exclude_id=department.id)
    department.name = name
    department.faculty = faculty
    new_status = _safe_status(data.get("status"), department.status or "active")
    _ensure_department_status_change_allowed(department, new_status)
    department.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": department.id, "name": department.name}, "admin.organization_manual", success_message="Department updated successfully.")


@admin_bp.route("/departments/<int:department_id>/status", methods=["POST"])
@role_required(ROLE_ADMIN)
def set_department_status(department_id):
    department = get_or_400(Department, department_id, "Department")
    new_status = _status_from_form()
    _ensure_department_status_change_allowed(department, new_status)
    department.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": department.id, "status": department.status}, "admin.organization_manual", success_message=f"Department {department.status} successfully.")


@admin_bp.route("/majors", methods=["POST"])
@role_required(ROLE_ADMIN)
def create_major():
    data = request_data(request)
    department = get_or_400(Department, data.get("department_id"), "Department")
    _ensure_active_parent(department, "Department")
    name = _clean_limited(data.get("name"), required=True, field_name="Major name", max_length=120)
    major = _reusable_deleted_major(name)
    if major is not None:
        major.name = name
        major.department = department
        major.status = "active"
        db.session.commit()
        return created_html_or_json(
            {"id": major.id, "name": major.name, "department_id": major.department_id},
            "admin.organization_manual",
            success_message="Major restored successfully.",
        )
    _ensure_unique_major(name)
    major = Major(name=name)
    department.add_major(major)
    db.session.add(major)
    db.session.commit()
    return created_html_or_json(
        {"id": major.id, "name": major.name, "department_id": major.department_id},
        "admin.organization_manual",
        success_message="Major created successfully.",
    )


@admin_bp.route("/majors/<int:major_id>/update", methods=["POST"])
@role_required(ROLE_ADMIN)
def update_major(major_id):
    major = get_or_400(Major, major_id, "Major")
    data = request_data(request)
    department = get_or_400(Department, data.get("department_id"), "Department")
    _ensure_active_parent(department, "Department")
    name = _clean_limited(data.get("name"), required=True, field_name="Major name", max_length=120)
    _ensure_unique_major(name, exclude_id=major.id)
    major.name = name
    major.department = department
    new_status = _safe_status(data.get("status"), major.status or "active")
    _ensure_major_status_change_allowed(major, new_status)
    major.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": major.id, "name": major.name}, "admin.organization_manual", success_message="Major updated successfully.")


@admin_bp.route("/majors/<int:major_id>/status", methods=["POST"])
@role_required(ROLE_ADMIN)
def set_major_status(major_id):
    major = get_or_400(Major, major_id, "Major")
    new_status = _status_from_form()
    _ensure_major_status_change_allowed(major, new_status)
    major.status = new_status
    db.session.commit()
    return updated_html_or_json({"id": major.id, "status": major.status}, "admin.organization_manual", success_message=f"Major {major.status} successfully.")



def _clean_limited(value, required=False, field_name="value", max_length=120):
    text = clean_text(value, required=required, field_name=field_name)
    if text and len(text) > max_length:
        abort(400, f"{field_name} must be at most {max_length} characters.")
    return text


def _clean_code(value, required=False, field_name="Code", max_length=30):
    text = _clean_limited(value, required=required, field_name=field_name, max_length=max_length)
    return text.upper() if text else None


def _faculty_name_and_code(data):
    value = _clean_code(
        data.get("faculty_code_name") or data.get("name") or data.get("faculty_code"),
        required=True,
        field_name="Faculty code/name",
        max_length=30,
    )
    return value, value


def _normalize(value):
    return (value or "").strip().casefold()


def _reusable_deleted_faculty(name, faculty_code=None):
    target_name = _normalize(name)
    target_code = _normalize(faculty_code)
    for faculty in Faculty.query.filter_by(status="deleted").all():
        if _normalize(faculty.name) == target_name:
            return faculty
        if target_code and _normalize(faculty.faculty_code) == target_code:
            return faculty
    return None


def _reusable_deleted_department(name):
    target_name = _normalize(name)
    for department in Department.query.filter_by(status="deleted").all():
        if _normalize(department.name) == target_name:
            return department
    return None


def _reusable_deleted_major(name):
    target_name = _normalize(name)
    for major in Major.query.filter_by(status="deleted").all():
        if _normalize(major.name) == target_name:
            return major
    return None


def _ensure_active_parent(obj, label):
    if obj is None or not obj.is_active:
        abort(400, f"The selected {label} is not active. Activate it before adding or moving child data.")


def _ensure_faculty_status_change_allowed(faculty, new_status):
    if new_status == "active":
        return
    if any(department.is_active for department in faculty.departments):
        abort(400, "Delete active departments before deleting this faculty.")
    if any(consultant.is_active for consultant in faculty.faculty_consultants):
        abort(400, "Delete or deactivate active faculty consultants before deleting this faculty.")


def _ensure_department_status_change_allowed(department, new_status):
    if new_status == "active":
        _ensure_active_parent(department.faculty, "Faculty")
        return
    if any(major.is_active for major in department.majors):
        abort(400, "Delete active majors before deleting this department.")
    if any(coordinator.is_active for coordinator in department.coordinators):
        abort(400, "Deactivate active MCP Coordinators before deleting this department.")


def _ensure_major_status_change_allowed(major, new_status):
    if new_status == "active":
        _ensure_active_parent(major.department, "Department")
        return
    if any(student.is_active for student in major.students):
        abort(400, "Move or deactivate active students before deactivating or deleting this major.")
    if any(group.is_active for group in major.mcp_groups):
        abort(400, "Deactivate active MCP groups before deleting this major.")


def _faculty_member_from_consultant_request(data):
    faculty_member_id = _clean_limited(data.get("faculty_member_id"), field_name="Faculty member", max_length=30)
    if faculty_member_id:
        faculty_member = get_or_400(FacultyMember, faculty_member_id, "Faculty member")
    else:
        account = _clean_limited(data.get("account"), required=True, field_name="Account", max_length=80)
        user = User.query.filter_by(account=account).first()
        faculty_member = user.faculty_member_profile if user is not None else None
        if faculty_member is None:
            abort(400, "Select an existing faculty-member account before designating a Faculty Consultant.")
    if not faculty_member.is_active or faculty_member.user is None or faculty_member.user.status != "active":
        abort(400, "The selected faculty member account is not active.")
    _ensure_faculty_member_eligible_for_consultant_role(faculty_member)
    return faculty_member


def _deactivate_other_consultants_for_faculty(faculty_id, selected_faculty_member_id):
    consultants = FacultyConsultant.query.filter_by(faculty_id=faculty_id, status="active").all()
    for consultant in consultants:
        if consultant.faculty_member_id != selected_faculty_member_id:
            consultant.status = "inactive"


def _get_consultant_or_400(faculty_member_id):
    consultant = FacultyConsultant.query.get(faculty_member_id)
    if consultant is None:
        abort(400, f"Faculty Consultant {faculty_member_id} does not exist.")
    return consultant


def _eligible_faculty_members_for_consultant_setup(faculty_members):
    return [
        faculty_member
        for faculty_member in faculty_members
        if _faculty_member_is_eligible_for_consultant_role(faculty_member)
    ]


def _faculty_member_is_eligible_for_consultant_role(faculty_member):
    return (
        faculty_member is not None
        and faculty_member.is_active
        and faculty_member.user is not None
        and faculty_member.user.status == "active"
        and faculty_member.user.user_type == User.TYPE_FACULTY_MEMBER
        and not faculty_member.is_mentor
        and not faculty_member.is_mcp_coordinator
        and not faculty_member.is_faculty_consultant
    )


def _ensure_faculty_member_eligible_for_consultant_role(faculty_member):
    if _faculty_member_is_eligible_for_consultant_role(faculty_member):
        return
    abort(
        400,
        "Only faculty members without any active role can be designated as Faculty Consultant.",
    )


def _validate_email(email):
    if not email:
        return
    if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) is None:
        abort(400, "Email must use a valid address format, for example support@example.edu.")


def _ensure_unique_faculty(name, faculty_code=None, exclude_id=None):
    target_name = _normalize(name)
    for faculty in Faculty.query.all():
        if exclude_id is not None and faculty.id == exclude_id:
            continue
        if _normalize(faculty.name) == target_name:
            abort(400, f"Faculty name '{name}' already exists. Please update the existing row or use a different name.")
        if faculty_code and faculty.faculty_code and _normalize(faculty.faculty_code) == _normalize(faculty_code):
            abort(400, f"Faculty code '{faculty_code}' already exists. Please use a different code.")


def _ensure_unique_department(name, exclude_id=None):
    target_name = _normalize(name)
    for department in Department.query.all():
        if exclude_id is not None and department.id == exclude_id:
            continue
        if _normalize(department.name) == target_name:
            abort(400, f"Department '{name}' already exists as Department #{department.id} '{department.name}' under {_faculty_label(department.faculty)}. Department names must be unique across all faculties.")


def _ensure_unique_major(name, exclude_id=None):
    target_name = _normalize(name)
    for major in Major.query.all():
        if exclude_id is not None and major.id == exclude_id:
            continue
        if _normalize(major.name) == target_name:
            abort(400, f"Major '{name}' already exists as Major #{major.id} '{major.name}' under {_department_label(major.department)}. Major names must be unique across all departments.")


def _faculty_label(faculty):
    if faculty is None:
        return "unknown Faculty"
    code = f" '{faculty.faculty_code}'" if faculty.faculty_code else ""
    return f"Faculty #{faculty.id}{code} '{faculty.name}'"


def _department_label(department):
    if department is None:
        return "unknown Department"
    return f"Department #{department.id} '{department.name}' under {_faculty_label(department.faculty)}"


def _status_from_form():
    return _safe_status(clean_text(request_data(request).get("status"), required=True, field_name="Status"))


def _safe_status(status, default=None):
    status = status or default
    if status not in {"active", "inactive", "deleted"}:
        abort(400, "Status must be active, inactive, or deleted.")
    return status
