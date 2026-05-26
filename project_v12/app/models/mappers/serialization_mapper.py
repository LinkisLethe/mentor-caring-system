def _format_datetime(value):
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else None


def _format_datetime_local(value):
    return value.strftime("%Y-%m-%dT%H:%M") if value else None


def _user_name(user):
    return getattr(user, "name", None) or getattr(user, "account", None)


def _student_group_display(group):
    if group is None:
        return None
    return getattr(group, "group_code", None)


def _academic_year_display(value):
    text = str(value or "").strip()
    if text.isdigit() and len(text) == 4:
        return f"{int(text) - 1}-{text}"
    return text


def student_summary(student):
    group = student.get_current_group()
    mentor = getattr(group, "current_mentor", None)
    mentor_member = getattr(mentor, "faculty_member", None)
    major = student.major
    department = getattr(major, "department", None)
    faculty = getattr(department, "faculty", None)
    return {
        "student_id": student.student_id,
        "name": student.name,
        "email": student.email,
        "academic_status": student.academic_status,
        "group_id": getattr(group, "id", None),
        "group_code": getattr(group, "group_code", None),
        "group_display": _student_group_display(group),
        "academic_year": _academic_year_display(getattr(group, "academic_year", None)),
        "mentor_name": getattr(mentor_member, "name", None),
        "major": getattr(major, "name", None),
        "department": getattr(department, "name", None),
        "faculty": getattr(faculty, "name", None),
    }


def mentor_summary(mentor):
    faculty_member = mentor.faculty_member
    groups = [
        {
            "id": group.id,
            "group_code": group.group_code,
            "academic_year": _academic_year_display(group.academic_year),
        }
        for group in mentor.get_active_groups()
    ]
    return {
        "faculty_member_id": mentor.faculty_member_id,
        "name": getattr(faculty_member, "name", None),
        "email": getattr(faculty_member, "email", None),
        "office": mentor.office,
        "groups": groups,
        "group_display": ", ".join(
            f"{item['group_code']} ({item['academic_year']})" for item in groups
        ),
    }


def record_summary(record):
    mentor_member = getattr(getattr(record, "mentor", None), "faculty_member", None)
    group = getattr(record, "mcp_group", None)
    return {
        "record_id": record.record_id,
        "student_id": record.student_id,
        "student_name": getattr(getattr(record, "student", None), "name", None),
        "mentor_id": record.mentor_id,
        "mentor_name": getattr(mentor_member, "name", None),
        "group_id": record.group_id,
        "group_code": getattr(group, "group_code", None),
        "academic_year": _academic_year_display(getattr(group, "academic_year", None)),
        "interview_datetime": _format_datetime(record.interview_datetime),
        "interview_datetime_local": _format_datetime_local(record.interview_datetime),
        "problem_statement": record.problem_statement,
        "interview_summary": record.interview_summary,
        "followup_actions": record.followup_actions,
        "status": record.status,
    }


def slot_summary(slot):
    member = getattr(slot, "faculty_member", None)
    if member is None and getattr(slot, "mentor", None) is not None:
        member = slot.mentor.faculty_member
    return {
        "slot_id": slot.slot_id,
        "mentor_id": slot.mentor_id,
        "faculty_member_id": getattr(member, "faculty_member_id", slot.faculty_member_id),
        "host_name": getattr(member, "name", None),
        "start_time": _format_datetime(slot.start_time),
        "end_time": _format_datetime(slot.end_time),
        "slot_status": slot.slot_status,
        "can_modify": slot.slot_status == "available" and slot.appointment is None,
    }


def appointment_summary(appointment):
    student = getattr(appointment, "student", None)
    mentor_member = getattr(getattr(appointment, "mentor", None), "faculty_member", None)
    host_member = getattr(appointment, "faculty_member", None) or mentor_member
    slot = getattr(appointment, "time_slot", None)
    return {
        "appointment_id": appointment.appointment_id,
        "student_id": appointment.student_id,
        "student_name": getattr(student, "name", None),
        "mentor_id": appointment.mentor_id,
        "mentor_name": getattr(mentor_member, "name", None),
        "faculty_member_id": getattr(host_member, "faculty_member_id", appointment.faculty_member_id),
        "host_name": getattr(host_member, "name", None),
        "slot_id": appointment.slot_id,
        "appointment_time": _format_datetime(appointment.appointment_time),
        "start_time": _format_datetime(getattr(slot, "start_time", None)),
        "end_time": _format_datetime(getattr(slot, "end_time", None)),
        "venue": appointment.venue,
        "appointment_status": appointment.appointment_status,
        "notification_status": appointment.notification_status,
    }


def case_summary(case):
    student = getattr(case, "student", None)
    mentor = getattr(case, "mentor", None)
    mentor_member = getattr(mentor, "faculty_member", None)
    coordinator = getattr(case, "coordinator", None)
    coordinator_member = getattr(coordinator, "faculty_member", None)
    major = getattr(student, "major", None)
    department = getattr(major, "department", None)
    faculty = getattr(department, "faculty", None)
    current_group = student.get_current_group() if student is not None else None
    return {
        "case_id": case.case_id,
        "student_id": case.student_id,
        "student_name": getattr(student, "name", None),
        "mentor_id": case.mentor_id,
        "mentor_name": getattr(mentor_member, "name", None),
        "coordinator_id": case.coordinator_id,
        "coordinator_name": getattr(coordinator_member, "name", None),
        "coordinator_email": getattr(coordinator_member, "email", None),
        "coordinator_status": getattr(coordinator, "status", None),
        "faculty_consultant_id": case.faculty_consultant_id,
        "description": case.description,
        "case_status": case.case_status,
        "major": getattr(major, "name", None),
        "department": getattr(department, "name", None),
        "faculty": getattr(faculty, "name", None),
        "group_code": getattr(current_group, "group_code", None),
    }


def log_summary(log):
    function_entries = []
    if getattr(log, "function_access", None):
        label_for = getattr(log, "_main_function_label", lambda value: value)
        function_entries = [
            label_for(entry.strip())
            for entry in log.function_access.splitlines()
            if entry.strip()
        ]
    return {
        "log_id": log.log_id,
        "student_id": log.student_id,
        "login_time": _format_datetime(log.login_time),
        "logout_time": _format_datetime(log.logout_time),
        "function_access": log.function_access,
        "function_entries": function_entries,
    }


def student_history_sections(student, selected_year=None, mentor_id=None):
    year_map = {}
    for membership in getattr(student, "group_memberships", []):
        group = membership.mcp_group
        if group is None or not getattr(group, "academic_year", None):
            continue
        section = year_map.setdefault(group.academic_year, {"group": group, "records": []})
        if section["group"] is None:
            section["group"] = group

    for record in getattr(student, "interview_records", []):
        if not getattr(record, "is_active", False):
            continue
        if mentor_id is not None and record.mentor_id != mentor_id:
            continue
        group = getattr(record, "mcp_group", None)
        academic_year = getattr(group, "academic_year", None)
        if not academic_year:
            continue
        section = year_map.setdefault(academic_year, {"group": group, "records": []})
        if section["group"] is None:
            section["group"] = group
        section["records"].append(record_summary(record))

    sections = []
    for academic_year in sorted(year_map.keys(), reverse=True):
        if selected_year and selected_year != "all" and academic_year != selected_year:
            continue
        group = year_map[academic_year]["group"]
        mentor_member = getattr(getattr(group, "current_mentor", None), "faculty_member", None)
        sections.append(
            {
                "academic_year": academic_year,
                "academic_year_display": _academic_year_display(academic_year),
                "group_code": getattr(group, "group_code", None),
                "mentor_name": getattr(mentor_member, "name", None),
                "major": getattr(getattr(group, "major", None), "name", None),
                "records": sorted(
                    year_map[academic_year]["records"],
                    key=lambda item: item.get("interview_datetime") or "",
                    reverse=True,
                ),
            }
        )
    return sections
