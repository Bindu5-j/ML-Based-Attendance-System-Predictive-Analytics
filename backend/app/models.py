"""Database tables.

Relationships:
  users (admin/faculty/student) --0..1--> students
  students 1--* face_embeddings
  subjects 1--* class_sessions 1--* attendance *--1 students
  users (faculty) 1--* teacher_assignments *--1 subjects   (teacher teaches subject to a section)
  attendance 1--* absence_requests
  students 1--* notifications
"""
from datetime import date, datetime, time

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String,
                        Text, Time, UniqueConstraint)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import settings
from .database import Base

ROLES = ("admin", "faculty", "student")
SESSION_STATUSES = ("active", "closed", "cancelled")
ATTENDANCE_STATUSES = ("present", "absent", "excused")
REQUEST_STATUSES = ("pending", "approved", "rejected")
NOTIFICATION_STATUSES = ("pending", "sent", "failed", "mock")


def _college_tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(settings.TIMEZONE)
    except Exception:  # time zone database missing (pip install tzdata) -> fall back to the server's clock
        return None


_TZ = _college_tz()


def now() -> datetime:
    """Current time in the college's time zone (naive, as stored in the database)."""
    return datetime.now(_TZ).replace(tzinfo=None, microsecond=0)


def today() -> date:
    """Today's date at the college - not the server's date, which may be UTC on a cloud host."""
    return now().date()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    student: Mapped["Student | None"] = relationship(back_populates="user")


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usn: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    department: Mapped[str] = mapped_column(String(20), index=True)
    semester: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(5))
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    parent_name: Mapped[str] = mapped_column(String(120))
    parent_phone: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | inactive
    face_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    # deleting a student also deletes their app login (never leave an orphan account that can still log in)
    user: Mapped["User | None"] = relationship(back_populates="student", cascade="all, delete-orphan")
    faces: Mapped[list["FaceEmbedding"]] = relationship(back_populates="student", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_students_class", "department", "semester", "section"),)


class FaceEmbedding(Base):
    """128-number SFace feature vector. The face photo itself is NOT stored."""
    __tablename__ = "face_embeddings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    model_name: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    student: Mapped[Student] = relationship(back_populates="faces")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    department: Mapped[str] = mapped_column(String(20))
    semester: Mapped[int] = mapped_column(Integer)
    planned_sessions: Mapped[int] = mapped_column(Integer, default=40)  # used for forecasting


class TeacherAssignment(Base):
    """Which teacher (faculty user) teaches which subject to which section.
    A teacher can only see and take attendance for the classes assigned here."""
    __tablename__ = "teacher_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(5))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    teacher: Mapped[User] = relationship()
    subject: Mapped[Subject] = relationship()

    __table_args__ = (UniqueConstraint("teacher_id", "subject_id", "section", name="uq_teacher_subject_section"),)


class TimetableSlot(Base):
    """One period in the weekly timetable of a class (department + semester + section).
    Uploading a new timetable for a class replaces its slots; sessions already held are not affected."""
    __tablename__ = "timetable_slots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department: Mapped[str] = mapped_column(String(20))
    semester: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(5))
    weekday: Mapped[int] = mapped_column(Integer)  # 0 = Monday ... 6 = Sunday
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    room: Mapped[str | None] = mapped_column(String(30), nullable=True)
    teacher_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    topic_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    class_type: Mapped[str] = mapped_column(String(20), default="theory")  # theory | lab | project
    version_id: Mapped[int | None] = mapped_column(ForeignKey("timetable_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    subject: Mapped[Subject] = relationship()
    teacher: Mapped["User | None"] = relationship()

    __table_args__ = (
        Index("ix_timetable_class_day", "department", "semester", "section", "weekday"),
        UniqueConstraint("department", "semester", "section", "weekday", "start_time", name="uq_timetable_class_period"),
    )


class ClassSession(Base):
    __tablename__ = "class_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    section: Mapped[str] = mapped_column(String(5))
    session_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time] = mapped_column(Time)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(10), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    subject: Mapped[Subject] = relationship()
    faculty: Mapped[User] = relationship()

    __table_args__ = (UniqueConstraint("subject_id", "section", "session_date", "start_time", name="uq_session_slot"),)


class Attendance(Base):
    __tablename__ = "attendance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    method: Mapped[str] = mapped_column(String(15))  # face | manual | auto_absent | excused
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    marked_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    marked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    session: Mapped[ClassSession] = relationship()
    student: Mapped[Student] = relationship()

    # One record per student per session - the database itself rejects duplicates.
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_attendance_student_session"),)


class AbsenceRequest(Base):
    __tablename__ = "absence_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attendance_id: Mapped[int] = mapped_column(ForeignKey("attendance.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    attachment_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    attachment_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    attendance: Mapped[Attendance] = relationship()
    student: Mapped[Student] = relationship()


# MySQL TEXT holds only 64 KB; OCR text and analysis results can be longer.
LongText = Text().with_variant(MEDIUMTEXT(), "mysql")


class LeaveRequest(Base):
    """A medical/official leave certificate covering one day or a date range (uploaded from the Android app)."""
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(String(255))
    file_name: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(50))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    # automatic analysis (JSON text): what was read from the certificate and the warning signs found
    analysis_status: Mapped[str] = mapped_column(String(15), default="pending")  # pending | done | failed
    verdict: Mapped[str | None] = mapped_column(String(25), nullable=True)  # indicators_found | none_found | inconclusive
    extracted_json: Mapped[str | None] = mapped_column(LongText, nullable=True)
    indicators_json: Mapped[str | None] = mapped_column(LongText, nullable=True)
    ocr_text: Mapped[str | None] = mapped_column(LongText, nullable=True)
    ela_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # review and correction
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | approved | rejected
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verified_manually: Mapped[bool] = mapped_column(Boolean, default=False)
    corrected_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    student: Mapped["Student"] = relationship()


class AttendanceAudit(Base):
    """History of every change to an attendance record: who, when, from what, to what, and why."""
    __tablename__ = "attendance_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attendance_id: Mapped[int | None] = mapped_column(ForeignKey("attendance.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    new_status: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(30))  # manual_correction | absence_request | leave | session_close
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)  # e.g. "Leave #12"
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    session: Mapped["ClassSession"] = relationship()
    student: Mapped["Student"] = relationship()
    user: Mapped["User | None"] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(10), default="sms")
    phone_masked: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(String(500))
    attendance_percent: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    provider: Mapped[str] = mapped_column(String(20))
    provider_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    triggered_by: Mapped[str] = mapped_column(String(20), default="auto")  # auto | manual
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    student: Mapped[Student] = relationship()


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class Announcement(Base):
    """An important notice shown in the students' app. Empty department/semester/section = everyone."""
    __tablename__ = "announcements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(1000))
    department: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(5), nullable=True)
    important: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    author: Mapped[User | None] = relationship()


class NoticeRead(Base):
    """When a student last opened their notifications (for the unread count)."""
    __tablename__ = "notice_reads"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class TimetableUpload(Base):
    """Audit log of smart timetable imports for duplicate-file detection and metadata history."""
    __tablename__ = "timetable_uploads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    file_name: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(20))
    college: Mapped[str | None] = mapped_column(String(150), nullable=True)
    department: Mapped[str | None] = mapped_column(String(60), nullable=True)
    academic_year: Mapped[str | None] = mapped_column(String(30), nullable=True)
    classes_summary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    periods_count: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    uploader: Mapped["User | None"] = relationship()


class TimetableVersion(Base):
    """Draft, active, and archived versions of a class timetable (department + semester + section)."""
    __tablename__ = "timetable_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1)
    department: Mapped[str] = mapped_column(String(20), index=True)
    semester: Mapped[int] = mapped_column(Integer, index=True)
    section: Mapped[str] = mapped_column(String(10), index=True)
    academic_year: Mapped[str | None] = mapped_column(String(30), nullable=True)
    default_room: Mapped[str | None] = mapped_column(String(30), nullable=True)
    class_teacher: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="draft", index=True)  # draft | active | inactive
    slots_json: Mapped[str] = mapped_column(LongText)
    breaks_json: Mapped[str | None] = mapped_column(LongText, nullable=True)
    time_slots_json: Mapped[str | None] = mapped_column(LongText, nullable=True)
    conflicts_json: Mapped[str | None] = mapped_column(LongText, nullable=True)
    conflicts_count: Mapped[int] = mapped_column(Integer, default=0)
    file_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    activated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])
    activator: Mapped["User | None"] = relationship(foreign_keys=[activated_by])


class SyntheticAttendance(Base):
    """Historical SYNTHETIC_TEST_DATA attendance records stored separately from verified attendance.
    Strictly for ML testing and analytics validation; never modifies `attendance` or `class_sessions`."""
    __tablename__ = "synthetic_attendance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    session_date: Mapped[date] = mapped_column(Date, index=True)
    session_slot: Mapped[str] = mapped_column(String(20), default="09:00")
    weekday: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10))  # present | absent
    data_label: Mapped[str] = mapped_column(String(30), default="SYNTHETIC_TEST_DATA", index=True)
    pattern_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    generation_batch: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    student: Mapped["Student"] = relationship()
    subject: Mapped["Subject"] = relationship()

    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "session_date", "session_slot",
                         name="uq_synthetic_student_subject_date_session"),
    )
