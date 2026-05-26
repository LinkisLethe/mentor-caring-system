from datetime import datetime

from dotenv import load_dotenv
from sqlalchemy import or_

load_dotenv()

from app import create_app, db
from app.models import (
    Appointment,
    Department,
    Faculty,
    FacultyConsultant,
    FacultyMember,
    ImportRecord,
    InterviewRecord,
    LogActivity,
    Major,
    MCPCoordinator,
    MCPGroup,
    MCPGroupMembership,
    MCPGroupMentorAssignment,
    Mentor,
    Message,
    SpecialCase,
    Student,
    TimeSlot,
    User,
    WordFile,
)


DEMO_PASSWORD = "pwd"
DEMO_STUDENT_EMAIL_OVERRIDES = {
    "9000000091": "9000000091@student.example.edu",
    "9000000092": "9000000092@example.edu",
    "9000000094": "9000000094@example.edu",
    "9000000096": "9000000096@example.edu",
    "9000000098": "9000000098@example.edu",
}

BASE_FACULTIES = (
    ("FST", "FST", ("Faculty of Science and Technology",)),
    ("FHSS", "FHSS", ("Faculty of Humanities and Social Sciences",)),
    ("FSM", "FSM", ("FBM", "Faculty of Science and Management")),
    ("DCC", "DCC", ("SCC", "School of Culture and Creativity", "Division of Culture and Creativity")),
)

FREE_FACULTY_MEMBER_FIXTURES = (
    ("fm_free1", "fm_free1@example.edu", "Free Faculty Member One"),
    ("fm_free2", "fm_free2@example.edu", "Free Faculty Member Two"),
    ("fm_free3", "fm_free3@example.edu", "Free Faculty Member Three"),
    ("fm_free4", "fm_free4@example.edu", "Free Faculty Member Four"),
)

BASE_BOOTSTRAP_ACADEMIC_STRUCTURE = {
    "FST": {
        "DCS": ("CST", "AI"),
    },
    "FHSS": {
        "DCOM": ("MCOM",),
    },
}

BASE_BOOTSTRAP_STUDENTS = (
    ("9000000091", "Demo Student", "FST", "CST"),
    ("9000000092", "Ungrouped Demo Student", "FST", "AI"),
    ("9000000098", "Ungrouped Demo Student Two", "FST", "AI"),
    ("9000000094", "Export Demo Student", "FST", "CST"),
    ("9000000096", "External Faculty Student", "FHSS", "MCOM"),
)

BASE_BOOTSTRAP_MENTORS = (
    ("mentor1", "mentor1@example.edu", "Demo Mentor", "A-101", "FST", "CST"),
    ("mentor5", "mentor5@example.edu", "Available CST Mentor", "A-103", "FST", "CST"),
)

BASE_BOOTSTRAP_COORDINATORS = (
    ("coord1", "coord1@example.edu", "Demo Coordinator", "FST", "DCS"),
)

BASE_BOOTSTRAP_GROUPS = (
    ("2025-2026-Y1", "2026", "Y1", "FST", "CST", "mentor1", ("9000000091", "9000000094")),
)

BASE_BOOTSTRAP_LOGS = (
    (
        "9000000091",
        datetime(2026, 5, 10, 9, 0),
        datetime(2026, 5, 10, 9, 20),
        ("login", "check_mentor_basic_information", "message_mentor"),
    ),
    (
        "9000000091",
        datetime(2026, 5, 12, 14, 0),
        datetime(2026, 5, 12, 14, 25),
        ("login", "view_appointments", "reply_message", "logout"),
    ),
)

BASE_BOOTSTRAP_RECORDS = (
    (
        "9000000091",
        "mentor1",
        "2025-2026-Y1",
        datetime(2026, 5, 13, 10, 0),
        "Demo academic planning discussion.",
        "Student reviewed mentor advice and confirmed current study adjustments.",
        "Mentor will check progress again in the next interview.",
    ),
    (
        "9000000094",
        "mentor1",
        "2025-2026-Y1",
        datetime(2026, 5, 14, 11, 0),
        "Student needed help balancing coursework deadlines.",
        "Reviewed current deadlines and reorganized weekly study tasks.",
        "Student will follow the updated plan and report progress next week.",
    ),
    (
        "9000000094",
        "mentor1",
        "2025-2026-Y1",
        datetime(2026, 5, 20, 15, 30),
        "Student asked for follow-up advice on the revised study plan.",
        "Checked progress after the first adjustment and refined the study timetable.",
        "Mentor will review the next assessment period in another interview.",
    ),
)

REMOVABLE_STUDENT_IDS = (
    "9000000091",
    "9000000073",
    "9000000092",
    "9000000093",
    "9000000094",
    "9000000095",
    "9000000096",
    "9000000098",
    "9000000097",
    "9000000100",
    "9000000101",
    "9000000102",
    "9000000103",
    "9000000104",
    "9000000105",
    "9000000106",
    "9000000107",
    "9000000108",
    "9000000109",
)

REMOVABLE_FACULTY_MEMBER_ACCOUNTS = (
    "mentor1",
    "mentor2",
    "mentor3",
    "mentor4",
    "mentor5",
    "mentor6",
    "mentor7",
    "mentor8",
    "mentor9",
    "mentor10",
    "mentor11",
    "coord1",
    "coord2",
    "coord3",
    "coord4",
)

REMOVABLE_DEPARTMENT_NAMES = (
    "DCS",
    "DMS",
    "DSDS",
    "DCOM",
    "DFE",
    "DCCD",
)

REMOVABLE_MAJOR_NAMES = (
    "CST",
    "AI",
    "AM",
    "FM",
    "STAT",
    "DS",
    "MCOM",
    "BUSA",
    "CCM",
)

REMOVABLE_GROUP_CODES = (
    "2025-2026-Y1",
    "2025-2026-Y2",
    "2025-2026-Y3",
    "2025-2026-Y4",
    "2025-2026-Y5",
    "2025-2026-Y6",
    "2025-2026-Y7",
    "2026-2027-Y1",
    "2026-2027-Y2",
)

REMOVABLE_DEMO_ACCOUNTS = REMOVABLE_FACULTY_MEMBER_ACCOUNTS + REMOVABLE_STUDENT_IDS
ACTIVE_FACULTY_CODES = {faculty_code for faculty_code, _name, _aliases in BASE_FACULTIES}
OBSOLETE_FACULTY_NAMES = {
    "FBM",
    "SCC",
    "Faculty of Science and Management",
    "School of Culture and Creativity",
    "Division of Culture and Creativity",
}


def main():
    app = create_app()
    with app.app_context():
        seed_bootstrap_demo_data()


def seed_bootstrap_demo_data():
    db.create_all()
    ensure_sqlite_demo_schema()
    reset_demo_bootstrap_state()

    faculties = get_or_create_base_faculties()
    fst = faculties["FST"]
    departments, majors = get_or_create_base_academic_structure(faculties)

    admin = get_or_create_user(
        account="admin",
        email="admin@example.edu",
        name="Admin info",
        user_type=User.TYPE_ADMIN,
    )
    supporting_staff = get_or_create_user(
        account="support1",
        email="support1@example.edu",
        name="Demo Supporting Staff",
        user_type=User.TYPE_SUPPORTING_STAFF,
    )
    deactivate_extra_supporting_staff(supporting_staff)

    consultant_member = get_or_create_faculty_member(
        account="consultant1",
        email="consultant1@example.edu",
        name="Demo Faculty Consultant",
    )
    consultant = consultant_member.faculty_consultant_profile or FacultyConsultant(
        faculty_member=consultant_member
    )
    consultant.assign_faculty(fst)
    db.session.add(consultant)

    for account, email, name in FREE_FACULTY_MEMBER_FIXTURES:
        get_or_create_faculty_member(account=account, email=email, name=name)

    mentors = {}
    for account, email, name, office, faculty_code, major_code in BASE_BOOTSTRAP_MENTORS:
        mentor_member = get_or_create_faculty_member(account=account, email=email, name=name)
        mentors[account] = get_or_create_mentor(
            faculty_member=mentor_member,
            office=office,
            major=majors[faculty_code][major_code],
        )

    students = {}
    for student_id, name, faculty_code, major_code in BASE_BOOTSTRAP_STUDENTS:
        students[student_id] = get_or_create_student(
            student_id=student_id,
            name=name,
            major=majors[faculty_code][major_code],
        )

    for account, email, name, faculty_code, department_name in BASE_BOOTSTRAP_COORDINATORS:
        coordinator_member = get_or_create_faculty_member(account=account, email=email, name=name)
        get_or_create_coordinator(
            faculty_member=coordinator_member,
            department=departments[faculty_code][department_name],
        )

    groups = {}
    for group_code, academic_year, year_label, faculty_code, major_code, mentor_account, student_ids in BASE_BOOTSTRAP_GROUPS:
        group = get_or_create_group(
            major=majors[faculty_code][major_code],
            group_code=group_code,
            academic_year=academic_year,
            year_label=year_label,
        )
        group.change_mentor(mentors[mentor_account])
        for student_id in student_ids:
            ensure_student_in_group(students[student_id], group)
        groups[group_code] = group

    for student_id, login_time, logout_time, functions in BASE_BOOTSTRAP_LOGS:
        ensure_log_activity(
            student=students[student_id],
            login_time=login_time,
            logout_time=logout_time,
            functions=functions,
        )

    for student_id, mentor_account, group_code, interview_datetime, problem_statement, interview_summary, followup_actions in BASE_BOOTSTRAP_RECORDS:
        ensure_interview_record(
            student=students[student_id],
            mentor=mentors[mentor_account],
            group=groups[group_code],
            created_by=mentors[mentor_account].faculty_member.user,
            interview_datetime=interview_datetime,
            problem_statement=problem_statement,
            interview_summary=interview_summary,
            followup_actions=followup_actions,
        )

    db.session.add_all([admin, supporting_staff, fst])
    db.session.commit()
    print_accounts()


def ensure_sqlite_demo_schema():
    if db.engine.dialect.name != "sqlite":
        return
    columns = {
        row[1]
        for row in db.session.execute(db.text("PRAGMA table_info(students)")).fetchall()
    }
    if "major_id" not in columns:
        db.session.execute(db.text("ALTER TABLE students ADD COLUMN major_id INTEGER"))
        db.session.commit()


def reset_demo_bootstrap_state():
    removable_users = User.query.filter(User.account.in_(REMOVABLE_DEMO_ACCOUNTS)).all()
    user_ids = [user.id for user in removable_users]

    removable_students = Student.query.filter(Student.student_id.in_(REMOVABLE_STUDENT_IDS)).all()
    student_ids = [student.student_id for student in removable_students]

    removable_members = FacultyMember.query.filter(FacultyMember.user_id.in_(user_ids)).all()
    faculty_member_ids = [member.faculty_member_id for member in removable_members]

    removable_mentor_ids = [
        mentor_id
        for (mentor_id,) in db.session.query(Mentor.faculty_member_id)
        .filter(Mentor.faculty_member_id.in_(faculty_member_ids))
        .all()
    ]
    removable_coordinator_ids = [
        coordinator_id
        for (coordinator_id,) in db.session.query(MCPCoordinator.faculty_member_id)
        .filter(MCPCoordinator.faculty_member_id.in_(faculty_member_ids))
        .all()
    ]
    removable_group_ids = [
        group_id
        for (group_id,) in db.session.query(MCPGroup.id)
        .filter(MCPGroup.group_code.in_(REMOVABLE_GROUP_CODES))
        .all()
    ]

    if user_ids:
        Message.query.filter(
            or_(Message.sender_id.in_(user_ids), Message.receiver_id.in_(user_ids))
        ).delete(synchronize_session=False)
        WordFile.query.filter(WordFile.created_by_id.in_(user_ids)).delete(synchronize_session=False)
        ImportRecord.query.filter(ImportRecord.created_by_id.in_(user_ids)).delete(
            synchronize_session=False
        )

    if student_ids or faculty_member_ids or removable_mentor_ids:
        Appointment.query.filter(
            or_(
                Appointment.student_id.in_(student_ids),
                Appointment.faculty_member_id.in_(faculty_member_ids),
                Appointment.mentor_id.in_(removable_mentor_ids),
            )
        ).delete(synchronize_session=False)
        TimeSlot.query.filter(
            or_(
                TimeSlot.faculty_member_id.in_(faculty_member_ids),
                TimeSlot.mentor_id.in_(removable_mentor_ids),
            )
        ).delete(synchronize_session=False)
        LogActivity.query.filter(LogActivity.student_id.in_(student_ids)).delete(
            synchronize_session=False
        )
        SpecialCase.query.filter(
            or_(
                SpecialCase.student_id.in_(student_ids),
                SpecialCase.mentor_id.in_(removable_mentor_ids),
                SpecialCase.coordinator_id.in_(removable_coordinator_ids),
            )
        ).delete(synchronize_session=False)
        InterviewRecord.query.filter(
            or_(
                InterviewRecord.student_id.in_(student_ids),
                InterviewRecord.mentor_id.in_(removable_mentor_ids),
                InterviewRecord.group_id.in_(removable_group_ids),
            )
        ).delete(synchronize_session=False)
        MCPGroupMembership.query.filter(
            or_(
                MCPGroupMembership.student_id.in_(student_ids),
                MCPGroupMembership.group_id.in_(removable_group_ids),
            )
        ).delete(synchronize_session=False)
        MCPGroupMentorAssignment.query.filter(
            or_(
                MCPGroupMentorAssignment.group_id.in_(removable_group_ids),
                MCPGroupMentorAssignment.mentor_id.in_(removable_mentor_ids),
            )
        ).delete(synchronize_session=False)
        MCPGroup.query.filter(MCPGroup.id.in_(removable_group_ids)).delete(synchronize_session=False)
        MCPCoordinator.query.filter(
            MCPCoordinator.faculty_member_id.in_(removable_coordinator_ids)
        ).delete(synchronize_session=False)
        Mentor.query.filter(Mentor.faculty_member_id.in_(removable_mentor_ids)).delete(
            synchronize_session=False
        )
        Student.query.filter(Student.student_id.in_(student_ids)).delete(synchronize_session=False)

    if faculty_member_ids:
        FacultyMember.query.filter(FacultyMember.faculty_member_id.in_(faculty_member_ids)).delete(
            synchronize_session=False
        )
    if user_ids:
        User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)

    delete_known_demo_organization()
    deactivate_non_bootstrap_faculties()
    db.session.flush()


def delete_known_demo_organization():
    removable_departments = Department.query.filter(
        Department.name.in_(REMOVABLE_DEPARTMENT_NAMES)
    ).all()
    removable_department_ids = [department.id for department in removable_departments]

    if removable_department_ids:
        Major.query.filter(
            or_(
                Major.name.in_(REMOVABLE_MAJOR_NAMES),
                Major.department_id.in_(removable_department_ids),
            )
        ).delete(synchronize_session=False)
    else:
        Major.query.filter(Major.name.in_(REMOVABLE_MAJOR_NAMES)).delete(
            synchronize_session=False
        )
    db.session.flush()

    if removable_department_ids:
        Department.query.filter(Department.id.in_(removable_department_ids)).delete(
            synchronize_session=False
        )
    db.session.flush()


def deactivate_non_bootstrap_faculties():
    for faculty in Faculty.query.all():
        if faculty.faculty_code in ACTIVE_FACULTY_CODES or faculty.name in ACTIVE_FACULTY_CODES:
            faculty.status = "active"
            continue
        if faculty.name in OBSOLETE_FACULTY_NAMES:
            faculty.status = "deleted"
            continue
        if faculty.faculty_code:
            faculty.status = "deleted"


def get_or_create_base_academic_structure(faculties):
    departments = {}
    majors = {}
    for faculty_code, department_map in BASE_BOOTSTRAP_ACADEMIC_STRUCTURE.items():
        departments[faculty_code] = {}
        majors[faculty_code] = {}
        for department_name, major_codes in department_map.items():
            department = get_or_create_department(faculties[faculty_code], department_name)
            departments[faculty_code][department_name] = department
            for major_code in major_codes:
                majors[faculty_code][major_code] = get_or_create_major(department, major_code)
    return departments, majors


def get_or_create_department(faculty, name):
    department = Department.query.filter_by(
        faculty=faculty,
        name=name,
    ).first()
    if department is None:
        department = Department(name=name)
        faculty.add_department(department)
    department.status = "active"
    db.session.add(department)
    return department


def get_or_create_major(department, name):
    major = Major.query.filter_by(
        department=department,
        name=name,
    ).first()
    if major is None:
        major = Major.query.filter_by(name=name).first()
    if major is None:
        major = Major(name=name)
        department.add_major(major)
    else:
        major.department = department
        merge_duplicate_majors(major)
    major.status = "active"
    db.session.add(major)
    return major


def merge_duplicate_majors(canonical):
    duplicates = [
        major
        for major in Major.query.filter_by(name=canonical.name).all()
        if major.id != canonical.id
    ]
    for duplicate in duplicates:
        for student in list(duplicate.students):
            student.major = canonical
        for group in list(duplicate.mcp_groups):
            group.major = canonical
        db.session.delete(duplicate)
    if duplicates:
        db.session.flush()


def get_or_create_base_faculties():
    return {
        code: get_or_create_faculty(code, name, aliases)
        for code, name, aliases in BASE_FACULTIES
    }


def get_or_create_faculty(faculty_code, name, aliases=()):
    faculty = merge_duplicate_faculties(faculty_code, name, aliases)
    if faculty is None:
        faculty = Faculty(
            faculty_code=faculty_code,
            name=name,
        )
        db.session.add(faculty)
    else:
        faculty.faculty_code = faculty_code
        faculty.name = name
    faculty.status = "active"
    return faculty


def merge_duplicate_faculties(faculty_code, name, aliases=()):
    keys = {faculty_code, name, *aliases}
    with db.session.no_autoflush:
        candidates = [
            faculty
            for faculty in Faculty.query.all()
            if faculty.faculty_code in keys or faculty.name in keys
        ]
    if not candidates:
        return None

    canonical = next((faculty for faculty in candidates if faculty.faculty_code == faculty_code), None)
    if canonical is None:
        canonical = next((faculty for faculty in candidates if faculty.name == name), candidates[0])

    duplicates = [faculty for faculty in candidates if faculty.id != canonical.id]
    for duplicate in duplicates:
        for department in list(duplicate.departments):
            department.faculty = canonical
        for consultant in list(duplicate.faculty_consultants):
            consultant.faculty = canonical
        db.session.delete(duplicate)
    if duplicates:
        db.session.flush()
    return canonical


def get_or_create_user(account, email, name, user_type):
    user = User.query.filter_by(account=account).first()
    if user is None:
        user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(
            account=account,
            password=DEMO_PASSWORD,
            name=name,
            email=email,
            user_type=user_type,
        )
    else:
        user.account = account
        user.email = email
        user.name = name
        user.user_type = user_type
        user.set_password(DEMO_PASSWORD)
    user.status = "active"
    db.session.add(user)
    return user


def deactivate_extra_supporting_staff(primary_user):
    for user in User.query.filter_by(user_type=User.TYPE_SUPPORTING_STAFF).all():
        if primary_user is not None and user.id == primary_user.id:
            continue
        user.status = "deleted"


def get_or_create_faculty_member(account, email, name):
    user = get_or_create_user(
        account=account,
        email=email,
        name=name,
        user_type=User.TYPE_FACULTY_MEMBER,
    )
    member = user.faculty_member_profile
    if member is None:
        with db.session.no_autoflush:
            member = FacultyMember.query.filter_by(email=email).first()
    if member is None:
        member = FacultyMember(user=user, name=name, email=email)
    else:
        member.user = user
        member.name = name
        member.email = email
    member.status = "active"
    db.session.add(member)
    return member


def get_or_create_student(student_id, name, major):
    student_email = DEMO_STUDENT_EMAIL_OVERRIDES.get(
        student_id,
        Student.generate_email_from_student_id(student_id),
    )
    user = get_or_create_user(
        account=student_id,
        email=student_email,
        name=name,
        user_type=User.TYPE_STUDENT,
    )
    student = db.session.get(Student, student_id)
    if student is None:
        student = Student(
            student_id=student_id,
            user=user,
            name=name,
            email=student_email,
            major=major,
            academic_status=Student.ACADEMIC_STATUS_NORMAL,
        )
    else:
        student.user = user
        student.name = name
        student.email = student_email
        student.major = major
        student.academic_status = Student.ACADEMIC_STATUS_NORMAL
    student.status = "active"
    db.session.add(student)
    return student


def get_or_create_mentor(faculty_member, office, major=None):
    mentor = faculty_member.mentor_profile or Mentor(
        faculty_member=faculty_member,
        office=office,
    )
    mentor.office = office
    if major is not None:
        mentor.assign_major(major)
    mentor.status = "active"
    db.session.add(mentor)
    return mentor


def get_or_create_coordinator(faculty_member, department):
    coordinator = faculty_member.coordinator_profile or MCPCoordinator(
        faculty_member=faculty_member,
    )
    coordinator.assign_department(department)
    coordinator.status = "active"
    db.session.add(coordinator)
    return coordinator


def get_or_create_group(major, group_code, academic_year, year_label):
    group = MCPGroup.query.filter_by(
        academic_year=academic_year,
        group_code=group_code,
    ).first()
    if group is None:
        group = MCPGroup(
            group_code=group_code,
            academic_year=academic_year,
            year_label=year_label,
            major=major,
        )
    else:
        group.major = major
        group.year_label = year_label
    group.status = "active"
    db.session.add(group)
    return group


def ensure_student_in_group(student, group):
    current_membership = student.get_current_group_membership(academic_year=group.academic_year)
    if current_membership is not None and current_membership.group_id != group.id:
        current_membership.close(status="reassigned")
    group.add_student(student)


def ensure_log_activity(student, login_time, logout_time, functions):
    log = LogActivity.query.filter_by(
        student_id=student.student_id,
        login_time=login_time,
    ).first()
    if log is None:
        log = LogActivity(
            student=student,
            login_time=login_time,
        )
        db.session.add(log)
    log.logout_time = logout_time
    log.function_access = ""
    for function_name in functions:
        log.record_function(function_name)
    log.status = "active"
    return log


def ensure_interview_record(
    student,
    mentor,
    group,
    created_by,
    interview_datetime,
    problem_statement,
    interview_summary,
    followup_actions,
):
    existing = InterviewRecord.query.filter_by(
        student_id=student.student_id,
        mentor_id=mentor.faculty_member_id,
        group_id=group.id,
        problem_statement=problem_statement,
    ).first()
    if existing is None:
        existing = InterviewRecord(
            student=student,
            mentor=mentor,
            mcp_group=group,
            created_by=created_by,
            interview_datetime=interview_datetime,
            problem_statement=problem_statement,
            interview_summary=interview_summary,
            followup_actions=followup_actions,
        )
        db.session.add(existing)
        return existing
    existing.created_by = created_by
    existing.interview_datetime = interview_datetime
    existing.interview_summary = interview_summary
    existing.followup_actions = followup_actions
    existing.status = "active"
    return existing


def print_accounts():
    print("Bootstrap demo accounts created or refreshed:")
    print("admin / pwd")
    print("consultant1 / pwd")
    print("9000000091 / pwd")
    print("9000000092 / pwd")
    print("9000000098 / pwd")
    print("9000000094 / pwd")
    print("mentor1 / pwd")
    print("mentor5 / pwd")
    print("coord1 / pwd")
    print("fm_free1 / pwd")
    print("fm_free2 / pwd")
    print("fm_free3 / pwd")
    print("fm_free4 / pwd")
    print("support1 / pwd")
    print("Import Appendix A/B/C to create more organization data, mentors, groups, and coordinators.")


if __name__ == "__main__":
    main()
