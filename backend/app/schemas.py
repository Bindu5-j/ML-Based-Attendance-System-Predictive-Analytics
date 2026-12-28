"""Request / response shapes and input validation (Pydantic v2)."""
import re
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_phone(value: str) -> str:
    digits = re.sub(r"[\s\-()]", "", value or "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not PHONE_RE.match(digits):
        raise ValueError("must be a valid 10-digit Indian mobile number")
    return digits


def mask_phone(phone: str) -> str:
    return "XXXXXX" + phone[-4:] if len(phone) >= 4 else "XXXX"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    must_change_password: bool
    student_id: int | None = None


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["admin", "faculty"]
    password: str = Field(min_length=8, max_length=128)


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


# ---------------------------------------------------------------- students
class StudentBase(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=20)
    semester: int = Field(ge=1, le=8)
    section: str = Field(min_length=1, max_length=5)
    email: str | None = Field(default=None, max_length=120)
    parent_name: str = Field(min_length=2, max_length=120)
    parent_phone: str
    face_consent: bool = False

    @field_validator("full_name", "parent_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("is too short")
        return v

    @field_validator("department", "section")
    @classmethod
    def _upper(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^[A-Z0-9]+$", v):
            raise ValueError("may contain only letters and numbers")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", v):
            raise ValueError("is not a valid email address")
        return v

    @field_validator("parent_phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)


class StudentCreate(StudentBase):
    usn: str = Field(min_length=6, max_length=20)
    initial_password: str = Field(min_length=8, max_length=128,
                                  description="Password the student uses for the Android app (must be changed on first login)")

    @field_validator("usn")
    @classmethod
    def _usn(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^[A-Z0-9]{6,20}$", v):
            raise ValueError("must contain only letters and numbers, e.g. 4MN23CS016")
        return v


class StudentUpdate(StudentBase):
    status: Literal["active", "inactive"] = "active"


class StudentOut(ORM):
    id: int
    usn: str
    full_name: str
    department: str
    semester: int
    section: str
    email: str | None
    parent_name: str
    parent_phone: str
    status: str
    face_consent: bool
    face_samples: int = 0
    created_at: datetime


class FaceEnrollIn(BaseModel):
    images: list[str] = Field(min_length=3, max_length=10, description="Base64 JPEG/PNG images (data URLs allowed)")


# ---------------------------------------------------------------- subjects / sessions
class SubjectIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=20)
    semester: int = Field(ge=1, le=8)
    planned_sessions: int = Field(default=40, ge=1, le=200)

    @field_validator("code", "department")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.strip().upper()


class SubjectOut(ORM):
    id: int
    code: str
    name: str
    department: str
    semester: int
    planned_sessions: int


class SessionCreate(BaseModel):
    subject_id: int = Field(gt=0)
    section: str = Field(min_length=1, max_length=5)
    session_date: date
    start_time: time
    topic: str | None = Field(default=None, max_length=200)

    @field_validator("section")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.strip().upper()


class SessionOut(BaseModel):
    id: int
    subject_id: int
    subject_code: str
    subject_name: str
    department: str
    semester: int
    section: str
    session_date: date
    start_time: time
    topic: str | None
    faculty_id: int
    faculty_name: str
    status: str
    created_at: datetime
    closed_at: datetime | None
    class_strength: int = 0
    present_count: int = 0
    absent_count: int = 0
    excused_count: int = 0


# ---------------------------------------------------------------- attendance
class AttendanceCreate(BaseModel):
    session_id: int = Field(gt=0)
    student_id: int | None = Field(default=None, gt=0)
    usn: str | None = Field(default=None, max_length=20)
    status: Literal["present", "absent"] = "present"


class AttendanceUpdate(BaseModel):
    status: Literal["present", "absent", "excused"]


class AttendanceOut(BaseModel):
    id: int
    session_id: int
    session_date: date
    start_time: time
    session_status: str
    subject_code: str
    subject_name: str
    student_id: int
    usn: str
    student_name: str
    department: str
    semester: int
    section: str
    status: str
    method: str
    confidence: float | None
    marked_at: datetime
    absence_request_status: str | None = None


class RecognizeIn(BaseModel):
    session_id: int = Field(gt=0)
    frames: list[str] = Field(
        min_length=5,
        max_length=5,
        description="Five consecutive base64 JPEG/PNG webcam frames for passive liveness verification",
    )

    @field_validator("frames")
    @classmethod
    def _limit_frame_payload(cls, frames: list[str]) -> list[str]:
        if any(len(frame) < 100 for frame in frames):
            raise ValueError("Each webcam frame must be a base64-encoded image")
        if sum(len(frame) for frame in frames) > 11_200_000:
            raise ValueError("The combined webcam frames exceed the 8 MB limit")
        return frames


# ---------------------------------------------------------------- absence requests
class ReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class AbsenceRequestOut(BaseModel):
    id: int
    attendance_id: int
    student_id: int
    usn: str
    student_name: str
    subject_code: str
    subject_name: str
    session_date: date
    reason: str
    has_attachment: bool
    attachment_name: str | None
    status: str
    review_note: str | None
    reviewer_name: str | None
    created_at: datetime
    reviewed_at: datetime | None


# ---------------------------------------------------------------- settings
class SettingsUpdate(BaseModel):
    attendance_threshold: float | None = Field(default=None, ge=1, le=100)
    risk_margin: float | None = Field(default=None, ge=0, le=50)
    min_sessions_before_alert: int | None = Field(default=None, ge=1, le=100)
    alert_cooldown_days: int | None = Field(default=None, ge=0, le=60)
    recognition_threshold: float | None = Field(default=None, ge=0.2, le=0.9)
    recognition_margin: float | None = Field(default=None, ge=0, le=0.5)
    min_face_size: int | None = Field(default=None, ge=20, le=400)
    excused_counts_as: Literal["excluded", "present"] | None = None
    leave_max_days: int | None = Field(default=None, ge=1, le=180)
    leave_deadline_days: int | None = Field(default=None, ge=1, le=365)
