"""Small validation helpers used by controller forms.

These helpers keep classroom/demo flows from exposing SQLAlchemy stack traces when
users type a duplicate value, an empty required value, or a non-existing hidden ID.
"""
from flask import abort

from app.models.mappers.import_validation import validate_digit_id, validate_student_id


def clean_text(value, required=False, field_name="value"):
    text = "" if value is None else str(value).strip()
    if required and not text:
        abort(400, f"{field_name} is required.")
    return text or None


def parse_int(value, field_name="ID"):
    text = clean_text(value, required=True, field_name=field_name)
    try:
        text = validate_digit_id(text, field_name)
        parsed = int(text)
    except ValueError as exc:
        abort(400, str(exc))
    if parsed <= 0:
        abort(400, f"{field_name} must be a positive number.")
    return parsed


def get_or_400(model, value, field_name="ID"):
    pk = parse_int(value, field_name)
    obj = model.query.get(pk)
    if obj is None:
        abort(400, f"{field_name} {pk} does not exist.")
    return obj


def get_string_pk_or_400(model, value, field_name="ID"):
    key = clean_text(value, required=True, field_name=field_name)
    if field_name.strip().casefold() == "student id":
        try:
            key = validate_student_id(key, field_name)
        except ValueError as exc:
            abort(400, str(exc))
    obj = model.query.get(key)
    if obj is None:
        abort(400, f"{field_name} {key} does not exist.")
    return obj


def ensure_unique(query, message):
    if query.first() is not None:
        abort(400, message)
