"""Entity model exports for the MCS data layer."""

from app.models.base import Base
from app.models.organization import Department, Faculty, Major
from app.models.allocation import MCPGroup, MCPGroupMembership, MCPGroupMentorAssignment
from app.models.appointment import Appointment
from app.models.faculty_consultant import FacultyConsultant
from app.models.faculty_member import FacultyMember
from app.models.import_record import ImportRecord
from app.models.log_activity import LogActivity
from app.models.mcp_coordinator import MCPCoordinator
from app.models.mentor import Mentor
from app.models.message import Message
from app.models.record import InterviewRecord
from app.models.special_case import SpecialCase
from app.models.student import Student
from app.models.time_slot import TimeSlot
from app.models.user import User
from app.models.word_file import WordFile

__all__ = [
    "Appointment",
    "Base",
    "Department",
    "Faculty",
    "FacultyConsultant",
    "FacultyMember",
    "ImportRecord",
    "InterviewRecord",
    "LogActivity",
    "Major",
    "MCPCoordinator",
    "Message",
    "MCPGroup",
    "MCPGroupMembership",
    "MCPGroupMentorAssignment",
    "Mentor",
    "SpecialCase",
    "Student",
    "TimeSlot",
    "User",
    "WordFile",
]
