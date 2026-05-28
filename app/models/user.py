"""Login account entity for admin, students, faculty members, and staff."""

from werkzeug.security import check_password_hash, generate_password_hash

from app import db
from app.models.base import Base


class User(Base):
    """Authenticatable system user linked to role-specific profiles."""

    __tablename__ = "users"

    TYPE_STUDENT = "student"
    TYPE_FACULTY_MEMBER = "faculty_member"
    TYPE_ADMIN = "admin"
    TYPE_SUPPORTING_STAFF = "supporting_staff"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    account = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    user_type = db.Column(db.String(30), nullable=False, index=True)

    student_profile = db.relationship(
        "Student",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    faculty_member_profile = db.relationship(
        "FacultyMember",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    sent_messages = db.relationship(
        "Message",
        back_populates="sender",
        foreign_keys="Message.sender_id",
        cascade="save-update, merge",
    )
    received_messages = db.relationship(
        "Message",
        back_populates="receiver",
        foreign_keys="Message.receiver_id",
        cascade="save-update, merge",
    )
    created_interview_records = db.relationship(
        "InterviewRecord",
        back_populates="created_by",
        cascade="save-update, merge",
    )
    created_word_files = db.relationship(
        "WordFile",
        back_populates="created_by",
        cascade="save-update, merge",
    )

    def __init__(self, account=None, password=None, **kwargs):
        super().__init__()
        if account is not None:
            self.account = account
        if password is not None:
            self.set_password(password)
        self.set_attrs(kwargs)

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)

    def is_student(self):
        return self.user_type == self.TYPE_STUDENT

    def is_faculty_member(self):
        return self.user_type == self.TYPE_FACULTY_MEMBER

    def is_admin(self):
        return self.user_type == self.TYPE_ADMIN

    def is_supporting_staff(self):
        return self.user_type == self.TYPE_SUPPORTING_STAFF
