"""Metadata entity for generated Word export files."""

from app import db
from app.models.base import Base


class WordFile(Base):
    """Stored metadata for an exported record document."""

    __tablename__ = "word_files"

    word_file_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    file_name = db.Column(db.String(255), nullable=False)
    file_format = db.Column(db.String(20), default="docx", nullable=False)
    export_scope = db.Column(db.String(255), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)

    created_by = db.relationship("User", back_populates="created_word_files")

    def update_metadata(self, file_name=None, file_format=None, export_scope=None):
        if file_name is not None:
            if not str(file_name).strip():
                raise ValueError("file_name is required")
            self.file_name = str(file_name).strip()
        if file_format is not None:
            if not str(file_format).strip():
                raise ValueError("file_format is required")
            self.file_format = str(file_format).strip()
        if export_scope is not None:
            self.export_scope = str(export_scope).strip()
        return self
