"""Metadata entity for Excel import operations."""

from app import db
from app.models.base import Base


class ImportRecord(Base):
    """Stored summary of an import action and its result counts."""

    __tablename__ = "import_records"

    import_record_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    import_type = db.Column(db.String(80), nullable=False, index=True)
    source_name = db.Column(db.String(255), nullable=True)
    summary_text = db.Column(db.Text, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)

    created_by = db.relationship("User")
