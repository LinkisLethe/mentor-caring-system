"""Main entry routes that redirect users to the correct role home."""

from flask import Blueprint, redirect, url_for

from app.utils.access_control import current_user, user_roles


main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    user = current_user()
    if user is None:
        return redirect(url_for("auth.login"))
    roles = user_roles(user)
    preferred = [
        ("admin", "admin.admin_home"),
        ("faculty_consultant", "faculty_consultant.faculty_consultant_home"),
        ("mentor", "mentor.mentor_home"),
        ("student", "student.student_home"),
        ("coordinator", "coordinator.coordinator_home"),
        ("supporting_staff", "supporting_staff.supporting_staff_home"),
    ]
    for role, endpoint in preferred:
        if role in roles:
            return redirect(url_for(endpoint))
    return redirect(url_for("auth.login"))
