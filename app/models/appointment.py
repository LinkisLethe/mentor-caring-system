"""Appointment entity and state transitions for booked mentor meetings."""

from datetime import datetime

from app import db
from app.models.base import Base


class Appointment(Base):
    """Booking made by a student from an invited faculty member time slot."""

    __tablename__ = "appointments"

    STATUS_REQUESTED = "requested"
    STATUS_CONFIRMED = "confirmed"
    STATUS_VENUE_INFORMED = "venue_informed"
    STATUS_CANCELLED = "cancelled"
    STATUS_COMPLETED = "completed"
    VALID_APPOINTMENT_STATUSES = {
        STATUS_REQUESTED,
        STATUS_CONFIRMED,
        STATUS_VENUE_INFORMED,
        STATUS_CANCELLED,
        STATUS_COMPLETED,
    }

    appointment_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    slot_id = db.Column(
        db.Integer,
        db.ForeignKey("time_slots.slot_id"),
        unique=True,
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("students.student_id"),
        nullable=False,
        index=True,
    )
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
    venue = db.Column(db.String(255), nullable=True)
    appointment_status = db.Column(
        db.String(30),
        default=STATUS_REQUESTED,
        nullable=False,
        index=True,
    )
    notification_status = db.Column(
        db.String(30),
        default="in_system_only",
        nullable=False,
    )
    requested_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    venue_informed_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)

    time_slot = db.relationship("TimeSlot", back_populates="appointment")
    student = db.relationship("Student", back_populates="appointments")
    mentor = db.relationship("Mentor", back_populates="appointments")
    faculty_member = db.relationship("FacultyMember", back_populates="appointments")

    @property
    def appointment_time(self):
        if self.time_slot is None:
            return None
        return self.time_slot.start_time

    @classmethod
    def request(cls, student, slot):
        if student is None:
            raise ValueError("student is required")
        if slot is None:
            raise ValueError("slot is required")
        slot.reserve_for_student(student)
        appointment = cls(student=student, time_slot=slot)
        if slot.mentor is not None:
            appointment.mentor = slot.mentor
        elif slot.mentor_id is not None:
            appointment.mentor_id = slot.mentor_id
        appointment.faculty_member = slot.faculty_member
        if appointment.faculty_member is None and slot.mentor is not None:
            appointment.faculty_member = slot.mentor.faculty_member
        elif appointment.faculty_member_id is None:
            appointment.faculty_member_id = slot.faculty_member_id
        appointment.appointment_status = cls.STATUS_REQUESTED
        return appointment

    def inform_venue(self, venue):
        if venue is None or not str(venue).strip():
            raise ValueError("venue is required")
        self.venue = str(venue).strip()
        self.appointment_status = self.STATUS_VENUE_INFORMED
        self.venue_informed_at = datetime.utcnow()
        self.notification_status = "pending"
        if self.time_slot is not None:
            self.time_slot.mark_booked()
        return self

    def cancel(self):
        self.appointment_status = self.STATUS_CANCELLED
        self.cancelled_at = datetime.utcnow()
        if self.time_slot is not None:
            self.time_slot.release()
        return self

    def complete(self):
        self.appointment_status = self.STATUS_COMPLETED
        self.completed_at = datetime.utcnow()
        return self
