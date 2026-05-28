"""Available time slot entity for appointment booking workflows."""

from datetime import timedelta

from app import db
from app.models.base import Base


class TimeSlot(Base):
    """Thirty-minute availability slot owned by a faculty member host."""

    __tablename__ = "time_slots"

    STATUS_AVAILABLE = "available"
    STATUS_RESERVED = "reserved"
    STATUS_BOOKED = "booked"
    VALID_SLOT_STATUSES = {
        STATUS_AVAILABLE,
        STATUS_RESERVED,
        STATUS_BOOKED,
    }
    SLOT_DURATION = timedelta(minutes=30)

    slot_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    mentor_id = db.Column(
        db.Integer,
        db.ForeignKey("mentors.faculty_member_id"),
        nullable=True,
        index=True,
    )
    faculty_member_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_members.faculty_member_id"),
        nullable=True,
        index=True,
    )
    start_time = db.Column(db.DateTime, nullable=False, index=True)
    end_time = db.Column(db.DateTime, nullable=False, index=True)
    slot_status = db.Column(
        db.String(30),
        default=STATUS_AVAILABLE,
        nullable=False,
        index=True,
    )

    mentor = db.relationship("Mentor", back_populates="time_slots")
    faculty_member = db.relationship("FacultyMember", back_populates="time_slots")
    appointment = db.relationship(
        "Appointment",
        back_populates="time_slot",
        uselist=False,
        cascade="save-update, merge",
    )

    def __init__(self, start_time=None, end_time=None, **kwargs):
        super().__init__()
        self.set_attrs(kwargs)
        if self.slot_status is None:
            self.slot_status = self.STATUS_AVAILABLE
        if start_time is not None:
            self.start_time = start_time
        if end_time is not None:
            self.end_time = end_time
        if self.start_time is not None and self.end_time is not None:
            self.validate_30_minutes()

    def validate_30_minutes(self):
        if self.start_time is None or self.end_time is None:
            raise ValueError("start_time and end_time are required")
        if self.end_time - self.start_time != self.SLOT_DURATION:
            raise ValueError("time slot must be exactly 30 minutes")
        return True

    def reserve_for_student(self, student):
        if student is None:
            raise ValueError("student is required")
        self.validate_30_minutes()
        if self.slot_status != self.STATUS_AVAILABLE:
            raise ValueError("time slot is not available")
        self.slot_status = self.STATUS_RESERVED
        return self

    def release(self):
        self.slot_status = self.STATUS_AVAILABLE
        return self

    def mark_booked(self):
        self.validate_30_minutes()
        if self.slot_status not in {self.STATUS_AVAILABLE, self.STATUS_RESERVED}:
            raise ValueError("time slot cannot be booked from current status")
        self.slot_status = self.STATUS_BOOKED
        return self
