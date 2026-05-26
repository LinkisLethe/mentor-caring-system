from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from werkzeug.utils import secure_filename

from app import db
from app.models import WordFile
from app.models.mappers.export_query_mapper import records_for_student_export


def export_students_by_major(
    students,
    export_folder=None,
    created_by=None,
    academic_year=None,
    academic_years=None,
    mentor_id=None,
):
    years = academic_years or ([academic_year] if academic_year else None)
    grouped = _group_students_by_major(students, academic_years=years)
    files = []
    for major, major_students in grouped.items():
        content = _build_word_file(
            major=major,
            students=major_students,
            academic_years=years,
            mentor_id=mentor_id,
        )
        metadata = WordFile(
            file_name=content["file_name"],
            file_format="docx",
            export_scope=_scope_text(major, years),
            created_by=created_by,
        )
        db.session.add(metadata)
        files.append(content)
    db.session.commit()
    return files


def preview_export_by_major(students, academic_years=None, mentor_id=None):
    grouped = _group_students_by_major(students, academic_years=academic_years)
    preview = []
    for major, major_students in grouped.items():
        department = getattr(major, "department", None)
        faculty = getattr(department, "faculty", None)
        record_count = sum(
            len(
                records_for_student_export(
                    student,
                    academic_years=academic_years,
                    mentor_id=mentor_id,
                )
            )
            for student in major_students
        )
        preview.append(
            {
                "faculty": getattr(faculty, "name", ""),
                "department": getattr(department, "name", ""),
                "major": getattr(major, "name", ""),
                "student_count": len(major_students),
                "record_count": record_count,
                "file_name": _preview_filename(getattr(major, "name", "")),
            }
        )
    return sorted(
        preview,
        key=lambda item: (item["department"], item["major"], item["file_name"]),
    )


def _group_students_by_major(students, academic_years=None):
    year_set = {str(year).strip() for year in (academic_years or []) if str(year).strip()}
    grouped = {}
    for student in students:
        group = _first_group_for_years(student, year_set) if year_set else student.get_current_group()
        major = group.major if group is not None else student.major
        if major is None:
            continue
        grouped.setdefault(major, []).append(student)
    return grouped


def _build_word_file(major, students, academic_years=None, mentor_id=None):
    document = Document()
    department = major.department
    faculty = department.faculty if department else None

    outer_table = document.add_table(rows=1, cols=1)
    _set_table_borders(
        outer_table,
        top={"val": "single", "sz": "12", "color": "000000"},
        bottom={"val": "single", "sz": "12", "color": "000000"},
        left={"val": "single", "sz": "12", "color": "000000"},
        right={"val": "single", "sz": "12", "color": "000000"},
        inside_h={"val": "nil"},
        inside_v={"val": "nil"},
    )
    content_cell = outer_table.cell(0, 0)
    _set_cell_margins(content_cell, top=180, bottom=180, left=180, right=180)

    _add_header(content_cell, faculty, department, major)

    for index, student in enumerate(
        sorted(
            students,
            key=lambda item: (
                getattr(item, "name", "") or "",
                getattr(item, "student_id", ""),
            ),
        )
    ):
        _add_student_block(
            content_cell,
            student=student,
            academic_years=academic_years,
            mentor_id=mentor_id,
        )
        if index != len(students) - 1:
            content_cell.add_paragraph()

    filename = _export_filename(major.name)
    output = BytesIO()
    document.save(output)
    output.seek(0)
    return {
        "file_name": filename,
        "content": output.getvalue(),
    }


def _add_header(document, faculty, department, major):
    faculty_name = getattr(faculty, "faculty_code", None) or getattr(faculty, "name", "")
    department_name = getattr(department, "name", "")

    faculty_line = document.paragraphs[0]
    faculty_line.add_run(f"Faculty: {faculty_name}")

    overview_line = document.add_paragraph()
    overview_line.add_run(f"Department: {department_name}    Major: {major.name}")
    document.add_paragraph()


def _add_student_block(document, student, academic_years=None, mentor_id=None):
    records = records_for_student_export(
        student,
        academic_years=academic_years,
        mentor_id=mentor_id,
    )
    if not records:
        student_line = document.add_paragraph()
        title_run = student_line.add_run("Student Name: ")
        title_run.bold = True
        student_line.add_run(student.name or student.student_id)
        _keep_paragraph_with_next(student_line)
        record_line = document.add_paragraph("Interview record: None.")
        _keep_paragraph_together(record_line)
        return

    for index, record in enumerate(records):
        record_container = document.add_table(rows=1, cols=1)
        _set_table_borders(
            record_container,
            top={"val": "nil"},
            bottom={"val": "nil"},
            left={"val": "nil"},
            right={"val": "nil"},
            inside_h={"val": "nil"},
            inside_v={"val": "nil"},
        )
        _prevent_row_split(record_container.rows[0])
        container_cell = record_container.cell(0, 0)
        _set_cell_margins(container_cell, top=0, bottom=0, left=0, right=0)

        student_line = container_cell.paragraphs[0]
        title_run = student_line.add_run("Student Name: ")
        title_run.bold = True
        student_line.add_run(student.name or student.student_id)
        _keep_paragraph_with_next(student_line)

        record_line = _add_record_line(
            container_cell,
            "Interview record",
            _record_date_text(record.interview_datetime),
        )
        _keep_paragraph_with_next(record_line)
        record_table = _add_record_box(
            container_cell,
            problem_statement=record.problem_statement,
            interview_summary=record.interview_summary,
            followup_actions=record.followup_actions,
        )
        _prevent_row_split(record_table.rows[0])
        if index != len(records) - 1:
            document.add_paragraph()


def _add_record_line(document, label, value):
    paragraph = document.add_paragraph()
    label_run = paragraph.add_run(f"{label}:")
    label_run.bold = True
    text_value = str(value or "").strip()
    if not text_value:
        paragraph.add_run(" None.")
        _keep_paragraph_together(paragraph)
        return paragraph

    paragraph.add_run(f" {text_value}")
    _keep_paragraph_together(paragraph)
    return paragraph


def _add_record_box(document, problem_statement, interview_summary, followup_actions):
    record_table = document.add_table(rows=1, cols=1)
    _set_table_borders(
        record_table,
        top={"val": "single", "sz": "8", "color": "000000"},
        bottom={"val": "single", "sz": "8", "color": "000000"},
        left={"val": "single", "sz": "8", "color": "000000"},
        right={"val": "single", "sz": "8", "color": "000000"},
        inside_h={"val": "nil"},
        inside_v={"val": "nil"},
    )
    cell = record_table.cell(0, 0)
    _set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
    _write_labeled_block(cell.paragraphs[0], "Problem statements", keep_with_next=True)
    _write_value_block(cell, problem_statement)
    _write_labeled_block(cell.add_paragraph(), "Interview summary", keep_with_next=True)
    _write_value_block(cell, interview_summary)
    _write_labeled_block(cell.add_paragraph(), "Follow-up actions", keep_with_next=True)
    _write_value_block(cell, followup_actions)
    return record_table


def _write_labeled_block(paragraph, label, keep_with_next=False):
    label_run = paragraph.add_run(f"{label}:")
    label_run.bold = True
    if keep_with_next:
        _keep_paragraph_with_next(paragraph)
    else:
        _keep_paragraph_together(paragraph)


def _write_value_block(cell, value):
    text_value = str(value or "").strip()
    if not text_value:
        value_paragraph = cell.add_paragraph("None.")
        value_paragraph.paragraph_format.left_indent = Inches(0.28)
        _keep_paragraph_together(value_paragraph)
        return

    lines = [line.rstrip() for line in text_value.splitlines() if line.strip()]
    if not lines:
        lines = [text_value]
    for index, line in enumerate(lines):
        value_paragraph = cell.add_paragraph(line)
        value_paragraph.paragraph_format.left_indent = Inches(0.28)
        if index != len(lines) - 1:
            _keep_paragraph_with_next(value_paragraph)
        else:
            _keep_paragraph_together(value_paragraph)


def _set_table_borders(table, **borders):
    table_properties = table._tbl.tblPr
    border_element = table_properties.first_child_found_in("w:tblBorders")
    if border_element is None:
        border_element = OxmlElement("w:tblBorders")
        table_properties.append(border_element)
    for border_name, attributes in borders.items():
        tag = qn(f"w:{border_name}")
        element = border_element.find(tag)
        if element is None:
            element = OxmlElement(f"w:{border_name}")
            border_element.append(element)
        for key, value in attributes.items():
            element.set(qn(f"w:{key}"), str(value))


def _set_cell_margins(cell, top=None, bottom=None, left=None, right=None):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)

    for margin_name, value in (
        ("top", top),
        ("bottom", bottom),
        ("left", left),
        ("right", right),
    ):
        if value is None:
            continue
        element = tc_mar.find(qn(f"w:{margin_name}"))
        if element is None:
            element = OxmlElement(f"w:{margin_name}")
            tc_mar.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def _keep_paragraph_with_next(paragraph):
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.keep_together = True


def _keep_paragraph_together(paragraph):
    paragraph.paragraph_format.keep_together = True


def _prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = tr_pr.find(qn("w:cantSplit"))
    if cant_split is None:
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)


def _record_date_text(value):
    if value is None:
        return "Unknown date"
    return f"{value.month}/{value.day}/{value.year}"


def _export_filename(major_name):
    base = secure_filename(major_name) or "major"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{base}-{timestamp}-{uuid4().hex[:8]}.docx"


def _preview_filename(major_name):
    base = secure_filename(major_name) or "major"
    return f"{base}.docx"


def _scope_text(major, academic_years):
    department = major.department
    faculty = department.faculty if department else None
    parts = [
        f"faculty={getattr(faculty, 'name', '')}",
        f"department={getattr(department, 'name', '')}",
        f"major={major.name}",
    ]
    if academic_years:
        parts.append(f"academic_years={','.join(academic_years)}")
    return "; ".join(parts)


def _first_group_for_years(student, year_set):
    for membership in student.group_memberships:
        group = membership.mcp_group
        if group is not None and group.academic_year in year_set:
            return group
    for record in student.interview_records:
        group = record.mcp_group
        if group is not None and group.academic_year in year_set:
            return group
    return None
