from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    render_template,
    request,
    send_file,
    url_for,
)
from base64 import b64decode, b64encode
from binascii import Error as BinasciiError
from io import BytesIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from app import db
from app.controller.excel_import_controller import (
    import_allocation,
    import_coordinators,
    import_organization_structure,
    preview_allocation,
    preview_coordinators,
    preview_organization_structure,
)
from app.models.mappers.export_query_mapper import (
    students_for_faculty_consultant_export,
    students_for_mentor_export,
)
from app.models.mappers.import_validation import (
    allowed_excel_file,
    default_academic_year,
    validate_academic_year,
)
from app.controller.word_export_controller import export_students_by_major, preview_export_by_major
from app.models import ImportRecord, Mentor
from app.utils.access_control import (
    ROLE_ADMIN,
    ROLE_FACULTY_CONSULTANT,
    ROLE_MENTOR,
    current_user,
    faculty_consultant_profile,
    login_required,
    mentor_profile,
    role_required,
)


import_export_bp = Blueprint("import_export", __name__)


@import_export_bp.route("/admin/import/organization", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def organization_import():
    if request.method == "GET":
        return render_template("organization_import.html")
    if request.form.get("action") == "confirm":
        excel_file, source_name = _excel_from_confirmed_preview()
        result = import_organization_structure(excel_file)
        _record_import_result("organization", source_name, result)
        if not result.has_errors:
            flash("Organization Excel imported successfully.", "success")
        return render_template("import_result.html", result=result, back_url=url_for("import_export.organization_import"))

    excel_file, source_name = _excel_from_request()
    raw_content = excel_file.read()
    columns, rows, preview_result = preview_organization_structure(BytesIO(raw_content))
    if not rows and not preview_result.has_errors:
        preview_result.add_error("file", "No organization rows found in the uploaded workbook.")
    return render_template(
        "organization_import.html",
        preview={
            "columns": columns,
            "rows": rows,
            "result": preview_result,
            "source_name": source_name,
            "file_data": b64encode(raw_content).decode("ascii"),
        },
    )

@import_export_bp.route("/faculty-consultant/import/allocation", methods=["GET", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def allocation_import():
    if request.method == "GET":
        return render_template(
            "allocation_import.html",
            default_academic_year=default_academic_year(),
        )
    consultant = faculty_consultant_profile(current_user())
    if consultant is None or consultant.faculty_id is None:
        abort(403)
    academic_year = _academic_year_from_request()
    if request.form.get("action") == "confirm":
        excel_file, source_name = _excel_from_confirmed_preview()
        result = import_allocation(excel_file, consultant, academic_year)
        _record_import_result("allocation", source_name, result)
        return render_template("import_result.html", result=result, back_url=url_for("import_export.allocation_import"))

    excel_file, source_name = _excel_from_request()
    raw_content = excel_file.read()
    columns, rows, preview_result = preview_allocation(BytesIO(raw_content), consultant, academic_year)
    if not rows and not preview_result.has_errors:
        preview_result.add_error("file", "No allocation rows found in the uploaded workbook.")
    return render_template(
        "allocation_import.html",
        default_academic_year=academic_year,
        preview={
            "columns": columns,
            "rows": rows,
            "result": preview_result,
            "source_name": source_name,
            "file_data": b64encode(raw_content).decode("ascii"),
            "academic_year": academic_year,
        },
    )


@import_export_bp.route("/faculty-consultant/import/coordinators", methods=["GET", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def coordinator_import():
    back_url = url_for("faculty_consultant.coordinator_management")
    back_label = "Back to Coordinator Setup"
    if request.method == "GET":
        return render_template(
            "coordinator_import.html",
            back_url=back_url,
            back_label=back_label,
        )
    consultant = faculty_consultant_profile(current_user())
    if consultant is None or consultant.faculty_id is None:
        abort(403)
    if request.form.get("action") == "confirm":
        excel_file, source_name = _excel_from_confirmed_preview()
        result = import_coordinators(excel_file, consultant, current_user())
        _record_import_result("coordinator", source_name, result)
        return render_template(
            "import_result.html",
            result=result,
            back_url=back_url,
            back_label=back_label,
        )

    excel_file, source_name = _excel_from_request()
    raw_content = excel_file.read()
    columns, rows, preview_result = preview_coordinators(BytesIO(raw_content), consultant, current_user())
    if not rows and not preview_result.has_errors:
        preview_result.add_error("file", "No coordinator rows found in the uploaded workbook.")
    return render_template(
        "coordinator_import.html",
        back_url=back_url,
        back_label=back_label,
        preview={
            "columns": columns,
            "rows": rows,
            "result": preview_result,
            "source_name": source_name,
            "file_data": b64encode(raw_content).decode("ascii"),
        },
    )


@import_export_bp.route("/faculty-consultant/export/records", methods=["GET", "POST"])
@role_required(ROLE_FACULTY_CONSULTANT)
def faculty_consultant_export():
    user = current_user()
    if request.method == "GET":
        state = _fc_export_state_from_source(request.args, default_years=[default_academic_year()])
        return render_template(
            "export_records.html",
            **_faculty_consultant_export_page_context(user, state),
        )

    state = _fc_export_state_from_source(request.form, default_years=[default_academic_year()])
    context = _faculty_consultant_export_page_context(user, state, include_preview=True)
    if request.form.get("action") != "confirm":
        return render_template("export_records.html", **context)

    preview = context.get("preview") or {}
    files = export_students_by_major(
        preview.get("students", []),
        created_by=user,
        academic_years=context["selected_filters"]["academic_years"],
        mentor_id=context["selected_filters"]["mentor_id"],
    )
    return _render_export_result(
        files=files,
        students=preview.get("students", []),
        filters=context["filter_summary"],
        back_url=_fc_export_back_url(context["selected_filters"]),
        home_url=url_for("faculty_consultant.faculty_consultant_home"),
    )


@import_export_bp.route("/mentor/export/records", methods=["GET", "POST"])
@role_required(ROLE_MENTOR)
def mentor_export():
    if request.method == "GET":
        return render_template("export_records.html", role="mentor")
    student_ids = _student_ids_from_request()
    mentor = mentor_profile(current_user())
    students = students_for_mentor_export(current_user(), student_ids=student_ids)
    files = export_students_by_major(
        students,
        created_by=current_user(),
        mentor_id=mentor.faculty_member_id,
    )
    return _download_export_response(files, back_url=url_for("import_export.mentor_export"))


@import_export_bp.route("/exports/download", methods=["POST"])
@login_required
def download_export_bundle():
    bundle = _decode_export_bundle(request.form.get("download_bundle"))
    files = bundle["files"]
    if len(files) == 1:
        item = files[0]
        return send_file(
            BytesIO(item["content"]),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=item["file_name"],
        )

    archive = BytesIO()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        for item in files:
            zip_file.writestr(item["file_name"], item["content"])
    archive.seek(0)
    return send_file(
        archive,
        mimetype="application/zip",
        as_attachment=True,
        download_name=bundle["archive_name"],
    )


def _faculty_consultant_export_page_context(user, state, include_preview=False):
    consultant = faculty_consultant_profile(user)
    if consultant is None or consultant.faculty is None:
        abort(403)

    department_options = [
        department
        for department in sorted(consultant.faculty.departments, key=lambda item: item.name)
        if department.is_active
    ]
    department_ids = {department.id for department in department_options}
    major_options = [
        major
        for department in department_options
        for major in sorted(department.majors, key=lambda item: item.name)
        if major.is_active
    ]
    major_ids = {major.id for major in major_options}
    mentor_options = [
        mentor
        for mentor in Mentor.query.filter_by(status="active").all()
        if _mentor_is_export_candidate(mentor, department_ids, major_ids)
    ]
    mentor_options.sort(
        key=lambda item: (
            getattr(getattr(getattr(item, "major", None), "department", None), "name", ""),
            getattr(getattr(item, "major", None), "name", ""),
            getattr(getattr(item, "faculty_member", None), "name", ""),
        )
    )

    selected = _sanitize_fc_export_state(
        state,
        department_options=department_options,
        major_options=major_options,
        mentor_options=mentor_options,
    )
    year_options = _candidate_academic_years(user, selected["academic_years"])
    if not selected["academic_years"]:
        selected["academic_years"] = [year_options[0]] if year_options else [default_academic_year()]

    preview = None
    if include_preview:
        students = students_for_faculty_consultant_export(
            user,
            academic_years=selected["academic_years"],
            department_id=selected["department_id"],
            major_id=selected["major_id"],
            mentor_id=selected["mentor_id"],
            student_name=selected["student_name"],
            require_records=True,
        )
        file_preview = preview_export_by_major(
            students,
            academic_years=selected["academic_years"],
            mentor_id=selected["mentor_id"],
        )
        preview = {
            "students": students,
            "student_count": len(students),
            "file_count": len(file_preview),
            "department_count": len({item["department"] for item in file_preview}),
            "record_count": sum(item["record_count"] for item in file_preview),
            "files": file_preview,
            "has_results": bool(file_preview),
        }

    return {
        "role": "faculty_consultant",
        "home_url": url_for("faculty_consultant.faculty_consultant_home"),
        "department_options": department_options,
        "major_options": major_options,
        "mentor_options": mentor_options,
        "year_options": year_options,
        "selected_filters": selected,
        "filter_summary": _fc_filter_summary(selected, department_options, major_options, mentor_options),
        "preview": preview,
    }


def _mentor_is_export_candidate(mentor, department_ids, major_ids):
    if mentor is None or not mentor.is_active:
        return False
    major = getattr(mentor, "major", None)
    if major is not None and major.id in major_ids:
        return True
    department = getattr(major, "department", None)
    if department is not None and department.id in department_ids:
        return True
    return False


def _candidate_academic_years(user, selected_years):
    years = []
    for student in students_for_faculty_consultant_export(user):
        for membership in student.group_memberships:
            group = membership.mcp_group
            if group is not None and group.is_active and group.academic_year not in years:
                years.append(group.academic_year)
        for record in student.interview_records:
            group = record.mcp_group
            year = getattr(group, "academic_year", None)
            if year and record.is_active and year not in years:
                years.append(year)
    for year in selected_years:
        if year not in years:
            years.append(year)
    current_year = default_academic_year()
    if current_year not in years:
        years.append(current_year)
    return sorted(years, reverse=True)


def _sanitize_fc_export_state(state, department_options, major_options, mentor_options):
    department_ids = {item.id for item in department_options}
    major_ids = {item.id for item in major_options}
    mentor_ids = {item.faculty_member_id for item in mentor_options}

    selected = {
        "academic_years": list(state.get("academic_years") or []),
        "department_id": state.get("department_id"),
        "major_id": state.get("major_id"),
        "mentor_id": state.get("mentor_id"),
        "student_name": (state.get("student_name") or "").strip(),
    }
    if selected["department_id"] not in department_ids:
        selected["department_id"] = None
    if selected["major_id"] not in major_ids:
        selected["major_id"] = None
    if selected["mentor_id"] not in mentor_ids:
        selected["mentor_id"] = None

    if selected["department_id"] is not None:
        visible_major_ids = {
            major.id
            for major in major_options
            if major.department_id == selected["department_id"]
        }
        if selected["major_id"] not in visible_major_ids:
            selected["major_id"] = None

        visible_mentor_ids = {
            mentor.faculty_member_id
            for mentor in mentor_options
            if getattr(getattr(getattr(mentor, "major", None), "department", None), "id", None)
            == selected["department_id"]
        }
        if selected["major_id"] is not None:
            visible_mentor_ids = {
                mentor.faculty_member_id
                for mentor in mentor_options
                if getattr(mentor, "major_id", None) == selected["major_id"]
            }
        if selected["mentor_id"] not in visible_mentor_ids:
            selected["mentor_id"] = None

    return selected


def _fc_filter_summary(selected, department_options, major_options, mentor_options):
    department_map = {item.id: item for item in department_options}
    major_map = {item.id: item for item in major_options}
    mentor_map = {item.faculty_member_id: item for item in mentor_options}
    mentor = mentor_map.get(selected["mentor_id"])
    mentor_name = getattr(getattr(mentor, "faculty_member", None), "name", None)

    return [
        {
            "label": "Academic years",
            "value": ", ".join(selected["academic_years"]) if selected["academic_years"] else "Current academic year",
        },
        {
            "label": "Department",
            "value": getattr(department_map.get(selected["department_id"]), "name", "All accessible departments"),
        },
        {
            "label": "Major",
            "value": getattr(major_map.get(selected["major_id"]), "name", "All accessible majors"),
        },
        {
            "label": "Mentor",
            "value": mentor_name or "All accessible mentors",
        },
        {
            "label": "Student",
            "value": selected["student_name"] or "All matched students",
        },
    ]


def _fc_export_state_from_source(source, default_years=None):
    return {
        "academic_years": _optional_academic_years_from_source(source, default_years=default_years),
        "department_id": _optional_int_from_source(source, "department_id"),
        "major_id": _optional_int_from_source(source, "major_id"),
        "mentor_id": _optional_int_from_source(source, "mentor_id"),
        "student_name": (source.get("student_name") or "").strip(),
    }


def _optional_academic_years_from_source(source, default_years=None):
    raw_values = source.getlist("academic_years") if hasattr(source, "getlist") else []
    raw_values.append(source.get("academic_year", ""))
    years = []
    for raw_value in raw_values:
        for item in str(raw_value or "").replace("\n", ",").split(","):
            item = item.strip()
            if not item:
                continue
            try:
                year = validate_academic_year(item)
            except ValueError as exc:
                abort(400, str(exc))
            if year not in years:
                years.append(year)
    if years:
        return years
    return list(default_years or [])


def _optional_int_from_source(source, field_name):
    value = str(source.get(field_name, "") or "").strip()
    if not value:
        return None
    if not value.isdigit():
        abort(400, f"{field_name} must be an integer")
    return int(value)


def _fc_export_back_url(selected):
    params = {}
    if selected["academic_years"]:
        params["academic_years"] = ",".join(selected["academic_years"])
    if selected["department_id"] is not None:
        params["department_id"] = selected["department_id"]
    if selected["major_id"] is not None:
        params["major_id"] = selected["major_id"]
    if selected["mentor_id"] is not None:
        params["mentor_id"] = selected["mentor_id"]
    if selected["student_name"]:
        params["student_name"] = selected["student_name"]
    return url_for("import_export.faculty_consultant_export", **params)


def _render_export_result(files, students, filters, back_url=None, home_url=None):
    return render_template(
        "export_result.html",
        files=[{"file_name": item["file_name"]} for item in files],
        students=students,
        filters=filters,
        download_bundle=_encode_export_bundle(files) if files else None,
        download_label=_download_button_label(files),
        back_url=back_url,
        home_url=home_url,
    )


def _encode_export_bundle(files):
    payload = {
        "archive_name": "mcs-export-records.zip",
        "files": [
            {
                "file_name": item["file_name"],
                "content": b64encode(item["content"]).decode("ascii"),
            }
            for item in files
        ],
    }
    return b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")


def _decode_export_bundle(payload):
    if not payload:
        abort(400, "download bundle is required")
    try:
        raw = b64decode(payload, validate=True)
        bundle = json.loads(raw.decode("utf-8"))
    except (BinasciiError, ValueError, json.JSONDecodeError):
        abort(400, "download bundle is invalid")

    files = []
    for item in bundle.get("files", []):
        file_name = item.get("file_name")
        content = item.get("content")
        if not file_name or not content:
            continue
        try:
            binary = b64decode(content, validate=True)
        except (BinasciiError, ValueError):
            abort(400, "download bundle is invalid")
        files.append({"file_name": file_name, "content": binary})
    if not files:
        abort(400, "download bundle is empty")
    return {
        "archive_name": bundle.get("archive_name") or "mcs-export-records.zip",
        "files": files,
    }


def _download_button_label(files):
    if not files:
        return None
    if len(files) == 1:
        return "Download Word File"
    return "Download ZIP"


def _excel_from_request():
    file_storage = request.files.get("file")
    if file_storage is None:
        abort(400, "file is required")
    filename = file_storage.filename or ""
    if not allowed_excel_file(filename, current_app.config["ALLOWED_EXCEL_EXTENSIONS"]):
        abort(400, "Only .xlsx files are allowed")
    file_storage.stream.seek(0)
    return file_storage.stream, filename


def _excel_from_confirmed_preview():
    filename = request.form.get("source_name") or "organization.xlsx"
    if not allowed_excel_file(filename, current_app.config["ALLOWED_EXCEL_EXTENSIONS"]):
        abort(400, "Only .xlsx files are allowed")
    try:
        raw_content = b64decode(request.form.get("file_data") or "", validate=True)
    except (BinasciiError, ValueError):
        abort(400, "Confirmed import data is invalid. Please upload the Excel file again.")
    if not raw_content:
        abort(400, "Confirmed import data is empty. Please upload the Excel file again.")
    return BytesIO(raw_content), filename


def _academic_year_from_request():
    try:
        return validate_academic_year(request.form.get("academic_year"))
    except ValueError as exc:
        abort(400, str(exc))


def _optional_academic_year(value):
    if not value:
        return None
    try:
        return validate_academic_year(value)
    except ValueError as exc:
        abort(400, str(exc))


def _optional_academic_years_from_request():
    raw_values = request.form.getlist("academic_years")
    raw_values.append(request.form.get("academic_year", ""))
    years = []
    for raw_value in raw_values:
        for item in str(raw_value or "").replace("\n", ",").split(","):
            item = item.strip()
            if not item:
                continue
            try:
                year = validate_academic_year(item)
            except ValueError as exc:
                abort(400, str(exc))
            if year not in years:
                years.append(year)
    return years or None


def _student_ids_from_request():
    values = request.form.getlist("student_ids")
    combined = []
    for raw_value in values:
        for item in str(raw_value or "").replace("\n", ",").split(","):
            item = item.strip()
            if item:
                combined.append(item)
    if combined:
        return combined
    raw_value = request.form.get("student_ids", "")
    return [item.strip() for item in str(raw_value).replace("\n", ",").split(",") if item.strip()]


def _download_export_response(files, back_url=None):
    if not files:
        return render_template(
            "export_result.html",
            files=[],
            students=[],
            home_url=url_for("main.index"),
            back_url=back_url,
        )
    if len(files) == 1:
        item = files[0]
        return send_file(
            BytesIO(item["content"]),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=item["file_name"],
        )

    archive = BytesIO()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zip_file:
        for item in files:
            zip_file.writestr(item["file_name"], item["content"])
    archive.seek(0)
    return send_file(
        archive,
        mimetype="application/zip",
        as_attachment=True,
        download_name="mcs-export-records.zip",
    )


def _record_import_result(import_type, source_name, result):
    lines = [
        result.title,
        f"source={source_name}",
        f"created={result.created}",
        f"updated={result.updated}",
        f"reused={result.reused}",
        f"skipped={result.skipped}",
    ]
    for error in result.errors:
        lines.append(f"error row {error['row']}: {error['message']}")
    for warning in result.warnings:
        lines.append(f"warning row {warning['row']}: {warning['message']}")
    db_record = ImportRecord(
        import_type=import_type,
        source_name=source_name,
        summary_text="\n".join(lines),
        created_by=current_user(),
    )
    db.session.add(db_record)
    db.session.commit()
