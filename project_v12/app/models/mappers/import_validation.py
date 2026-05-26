import os
import re
from dataclasses import dataclass, field
from datetime import datetime


REQUIRED_ORGANIZATION_COLUMNS = ("Faculty", "Department", "Major")
REQUIRED_ALLOCATION_COLUMNS = (
    "Student ID",
    "Student Name",
    "Major",
    "Status",
    "Group ID",
    "Mentor",
    "Office",
    "Mentor Email",
)
REQUIRED_COORDINATOR_COLUMNS = ("Coordinator Name", "Email", "Department")

VALID_STUDENT_STATUSES = {"normal", "suspended", "probation"}


@dataclass
class ImportResult:
    title: str
    created: int = 0
    updated: int = 0
    reused: int = 0
    skipped: int = 0
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def has_errors(self):
        return bool(self.errors)

    def add_error(self, row_number, message):
        self.errors.append({"row": row_number, "message": message})
        self.skipped += 1

    def add_warning(self, row_number, message):
        self.warnings.append({"row": row_number, "message": message})


def clean_text(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_key(value):
    return clean_text(value).casefold()


def normalize_email(value):
    return clean_text(value).lower()


def expected_student_id_length():
    """Return the configured student ID length.

    The local demo uses 10-digit real student IDs. Instructors/classes can
    override this with MCS_STUDENT_ID_LENGTH when their real demo IDs use a
    different length. Set it to 0 to disable length checks while keeping the
    digits-only rule.
    """
    raw_value = os.getenv("MCS_STUDENT_ID_LENGTH", "10")
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return 10
    if value == 0:
        return 0
    return max(value, 1)


def validate_student_id(value, field_name="Student ID"):
    text = clean_text(value)
    if not text:
        raise ValueError(f"{field_name} is required")
    if not re.fullmatch(r"\d+", text):
        raise ValueError(f"{field_name} must consist entirely of digits and must not start with a letter")

    expected_length = expected_student_id_length()
    if expected_length and len(text) != expected_length:
        raise ValueError(f"{field_name} must be exactly {expected_length} digits long")
    return text


def validate_digit_id(value, field_name="ID"):
    text = clean_text(value)
    if not text:
        raise ValueError(f"{field_name} is required")
    if not re.fullmatch(r"\d+", text):
        raise ValueError(f"{field_name} must consist entirely of digits")
    return text


def normalize_student_status(value):
    status = normalize_key(value)
    if status not in VALID_STUDENT_STATUSES:
        raise ValueError("Status must be normal, suspended, or probation")
    return status


def allowed_excel_file(filename, allowed_extensions):
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return extension in allowed_extensions


def map_headers(header_row, required_columns):
    headers = {}
    for index, value in enumerate(header_row):
        label = clean_text(value)
        if label:
            headers[normalize_key(label)] = index

    missing = [
        column
        for column in required_columns
        if normalize_key(column) not in headers
    ]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    return {column: headers[normalize_key(column)] for column in required_columns}


def row_dict(row, header_map):
    data = {}
    for column, index in header_map.items():
        data[column] = clean_text(row[index]) if index < len(row) else ""
    return data


def default_academic_year():
    return str(datetime.now().year)


def validate_academic_year(value):
    year = clean_text(value)
    if not re.fullmatch(r"\d{4}", year):
        raise ValueError("academic_year must be a four-digit year")
    return year


def academic_year_range(academic_year):
    end_year = int(validate_academic_year(academic_year))
    return f"{end_year - 1}-{end_year}"


def validate_group_id(value, academic_year):
    text = clean_text(value)
    expected_range = academic_year_range(academic_year)
    match = re.fullmatch(r"(\d{4})-(\d{4})-\s*(Y\d+)", text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(
            f"Group ID must use AcademicYear-Year format, for example {expected_range}-Y2"
        )

    start_year, end_year, year_label = match.groups()
    imported_range = f"{start_year}-{end_year}"
    if imported_range != expected_range:
        raise ValueError(
            f"Group ID academic year {imported_range} conflicts with import academic year {expected_range}"
        )
    return f"{expected_range}-{year_label.upper()}"


def group_year_label(group_code):
    text = clean_text(group_code)
    match = re.fullmatch(r"\d{4}-\d{4}-\s*(Y\d+)", text, flags=re.IGNORECASE)
    return match.group(1).upper() if match else None


def ensure_required_values(data, columns):
    missing = [column for column in columns if not clean_text(data.get(column))]
    if missing:
        raise ValueError(f"Missing required values: {', '.join(missing)}")
