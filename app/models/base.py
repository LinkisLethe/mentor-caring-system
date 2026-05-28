"""Base SQLAlchemy model with common status and soft-delete behavior."""

from datetime import datetime

from app import db


class Base(db.Model):
    """Shared entity base class for active/inactive lifecycle state."""

    __abstract__ = True

    create_time = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    status = db.Column(db.String(20), default="active", nullable=False, index=True)

    def set_attrs(self, attrs):
        for key, value in attrs.items():
            if hasattr(self, key) and key not in self._primary_key_names():
                setattr(self, key, value)

    def delete(self):
        self.status = "deleted"

    def restore(self):
        self.status = "active"

    @property
    def is_active(self):
        return self.status == "active"

    @classmethod
    def _primary_key_names(cls):
        return {column.name for column in cls.__mapper__.primary_key}
