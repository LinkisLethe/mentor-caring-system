from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from urllib.parse import urlsplit

from app import db
from app.models import LogActivity, User
from app.utils.access_control import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_FACULTY_CONSULTANT,
    ROLE_MENTOR,
    ROLE_STUDENT,
    ROLE_SUPPORTING_STAFF,
    current_user,
    login_required,
    user_roles,
)
from app.controller.ui_helpers import wants_json_response


auth_bp = Blueprint("auth", __name__)

ROLE_HOME_ENDPOINTS = {
    ROLE_ADMIN: "admin.admin_home",
    ROLE_FACULTY_CONSULTANT: "faculty_consultant.faculty_consultant_home",
    ROLE_MENTOR: "mentor.mentor_home",
    ROLE_STUDENT: "student.student_home",
    ROLE_COORDINATOR: "coordinator.coordinator_home",
    ROLE_SUPPORTING_STAFF: "supporting_staff.supporting_staff_home",
}


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    # Clear any previous role session before validating the new credentials.
    # Otherwise a failed login attempt from an already logged-in browser may leave
    # stale privileges available through the Notice/Home links.
    session.clear()
    account = request.form.get("account")
    password = request.form.get("password")
    user = User.query.filter_by(account=account).first()
    if user is None or not user.check_password(password or "") or not user.is_active:
        return render_template("login.html", error="Invalid account or password."), 401

    roles = sorted(user_roles(user))
    if not roles:
        session.clear()
        return render_template(
            "login.html",
            error="This account has no active role. Please contact the administrator.",
        ), 403

    session["user_id"] = user.id
    session["roles"] = roles
    if user.is_student() and user.student_profile is not None:
        log = LogActivity(student=user.student_profile)
        log.record_function("login")
        db.session.add(log)
        db.session.commit()
        session["active_log_id"] = log.log_id
        if user.student_profile.get_current_group() is None:
            log.mark_logout()
            db.session.commit()
            session.clear()
            return render_template(
                "warning.html",
                message="You are not assigned to an MCP group. Please contact staff and quit the system.",
            ), 403

    next_url = _safe_next_url(request.args.get("next"))
    if next_url:
        return redirect(next_url)
    return redirect(_default_home_for_roles(roles))


@auth_bp.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    log_id = session.get("active_log_id")
    if log_id is not None:
        log = LogActivity.query.get(log_id)
        if log is not None and log.logout_time is None:
            log.record_function("logout")
            log.mark_logout()
            db.session.commit()
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.route("/roles")
@login_required
def role_selector():
    user = current_user()
    roles = sorted(user_roles(user))
    payload = {
        "user": {"id": user.id, "account": user.account, "name": user.name},
        "roles": roles,
        "home_links": {
            role: url_for(endpoint)
            for role, endpoint in ROLE_HOME_ENDPOINTS.items()
            if role in roles
        },
    }
    if wants_json_response():
        return jsonify(payload)
    return render_template(
        "role_selector.html",
        role_links=[
            {
                "label": _role_label(role),
                "description": "Open this MCS role workspace.",
                "url": url_for(ROLE_HOME_ENDPOINTS[role]),
            }
            for role in roles
            if role in ROLE_HOME_ENDPOINTS
        ],
    )


def _default_home_for_roles(roles):
    if len(roles) > 1:
        return url_for("auth.role_selector")
    for role in (
        ROLE_ADMIN,
        ROLE_FACULTY_CONSULTANT,
        ROLE_MENTOR,
        ROLE_COORDINATOR,
        ROLE_STUDENT,
        ROLE_SUPPORTING_STAFF,
    ):
        if role in roles:
            return url_for(ROLE_HOME_ENDPOINTS[role])
    return url_for("main.index")


def _safe_next_url(value):
    if not value:
        return None
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or not value.startswith("/"):
        return None
    return value


def _role_label(role):
    labels = {
        ROLE_ADMIN: "Admin homepage",
        ROLE_FACULTY_CONSULTANT: "Faculty Consultant",
        ROLE_MENTOR: "Mentor",
        ROLE_STUDENT: "Student",
        ROLE_COORDINATOR: "MCP Coordinator",
        ROLE_SUPPORTING_STAFF: "Supporting Staff",
    }
    return labels.get(role, role)
