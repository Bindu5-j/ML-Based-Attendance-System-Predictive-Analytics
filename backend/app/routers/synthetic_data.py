"""Admin & Validation API for Historical SYNTHETIC_TEST_DATA Attendance Records.

Keeps generated synthetic records in `synthetic_attendance` completely separated from
verified `attendance` records while allowing ML & analytics validation with clear labeling.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Attendance, ClassSession, Student, Subject, SyntheticAttendance, User
from ..scope import Scope
from ..security import STAFF, require_roles
from ..services import analytics, patterns, synthetic_history as sh

router = APIRouter(prefix="/synthetic-attendance", tags=["synthetic-attendance"])


class GenerateIn(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    days: int = Field(default=30, ge=1, le=90)
    include_sundays: bool = False
    department: str | None = Field(default=None, max_length=20)
    semester: int | None = Field(default=None, ge=1, le=8)
    section: str | None = Field(default=None, max_length=5)
    target_dates: list[str] | None = None
    seed: int = Field(default=42, ge=0, le=999_999)

    @field_validator("department", "section")
    @classmethod
    def _upper_opt(cls, v: str | None) -> str | None:
        return v.strip().upper() if v and v.strip() else None


@router.get("/status")
def synthetic_status(
    start_date: date | None = None,
    end_date: date | None = None,
    days: int = Query(30, ge=1, le=90),
    include_sundays: bool = False,
    department: str | None = None,
    semester: int | None = Query(None, ge=1, le=8),
    section: str | None = None,
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Overview of missing synthetic dates, analyzed patterns, and batch history."""
    try:
        missing = sh.find_missing_days(
            db, start_date=start_date, end_date=end_date, days=days, include_sundays=include_sundays,
            department=department, semester=semester, section=section,
        )
    except ValueError as e:
        raise HTTPException(422, str(e))
    analysis = sh.analyze_synthetic_patterns(db, department=department, semester=semester, section=section)

    verified_count = db.scalar(
        select(func.count(Attendance.id))
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .where(ClassSession.status == "closed")
    ) or 0
    syn_count = db.scalar(select(func.count(SyntheticAttendance.id))) or 0

    batches = db.execute(
        select(
            SyntheticAttendance.generation_batch,
            func.count(SyntheticAttendance.id),
            func.min(SyntheticAttendance.session_date),
            func.max(SyntheticAttendance.session_date),
            func.max(SyntheticAttendance.created_at),
        )
        .group_by(SyntheticAttendance.generation_batch)
        .order_by(func.max(SyntheticAttendance.created_at).desc())
        .limit(20)
    ).all()

    return {
        "data_label": sh.SYNTHETIC_LABEL,
        "isolation": {
            "verified_attendance_count": verified_count,
            "synthetic_attendance_count": syn_count,
            "separate_table": "synthetic_attendance",
        },
        "missing": missing,
        "pattern_analysis": analysis,
        "batches": [
            {
                "batch_id": b or "UNBATCHED",
                "records": cnt,
                "date_from": dmin,
                "date_to": dmax,
                "created_at": created,
                "data_label": sh.SYNTHETIC_LABEL,
            }
            for b, cnt, dmin, dmax, created in batches
        ],
    }


@router.get("/records")
def list_synthetic_records(
    student_id: int | None = None,
    subject_id: int | None = None,
    batch_id: str | None = None,
    status: str | None = Query(None, pattern="^(present|absent)$"),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = select(SyntheticAttendance)
    if student_id:
        q = q.where(SyntheticAttendance.student_id == student_id)
    if subject_id:
        q = q.where(SyntheticAttendance.subject_id == subject_id)
    if batch_id:
        q = q.where(SyntheticAttendance.generation_batch == batch_id)
    if status:
        q = q.where(SyntheticAttendance.status == status)
    if date_from:
        q = q.where(SyntheticAttendance.session_date >= date_from)
    if date_to:
        q = q.where(SyntheticAttendance.session_date <= date_to)

    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(
        q.order_by(SyntheticAttendance.session_date.desc(), SyntheticAttendance.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "data_label": sh.SYNTHETIC_LABEL,
        "synthetic": True,
        "notice": sh.SYNTHETIC_NOTICE,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": r.id,
                "student_id": r.student_id,
                "usn": r.student.usn,
                "student_name": r.student.full_name,
                "department": r.student.department,
                "semester": r.student.semester,
                "section": r.student.section,
                "subject_id": r.subject_id,
                "subject_code": r.subject.code,
                "subject_name": r.subject.name,
                "session_date": r.session_date,
                "session_slot": r.session_slot,
                "weekday": r.weekday,
                "day_name": patterns.DAY_NAMES[r.weekday],
                "status": r.status,
                "data_label": r.data_label,
                "synthetic": True,
                "pattern_source": r.pattern_source,
                "generation_batch": r.generation_batch,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


@router.post("/preview")
def preview_synthetic_records(body: GenerateIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Analyse missing days and patterns, returning preview rows without saving to the database."""
    try:
        return sh.preview_generation(
            db,
            start_date=body.start_date,
            end_date=body.end_date,
            days=body.days,
            include_sundays=body.include_sundays,
            department=body.department,
            semester=body.semester,
            section=body.section,
            target_dates=body.target_dates,
            seed=body.seed,
        )
    except ValueError as e:
        raise HTTPException(422, f"Invalid date filter: {e}")


@router.post("/generate")
def generate_synthetic_records(body: GenerateIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Generate and persist SYNTHETIC_TEST_DATA records strictly in `synthetic_attendance` (duplicate-safe)."""
    try:
        return sh.generate_and_save(
            db,
            start_date=body.start_date,
            end_date=body.end_date,
            days=body.days,
            include_sundays=body.include_sundays,
            department=body.department,
            semester=body.semester,
            section=body.section,
            target_dates=body.target_dates,
            seed=body.seed,
        )
    except ValueError as e:
        raise HTTPException(422, f"Invalid date filter: {e}")


@router.delete("/batches/{batch_id}")
def delete_synthetic_batch(batch_id: str, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    n = db.query(SyntheticAttendance).filter(SyntheticAttendance.generation_batch == batch_id).delete()
    db.commit()
    if not n:
        raise HTTPException(404, "Synthetic batch not found")
    return {"deleted": n, "data_label": sh.SYNTHETIC_LABEL, "message": f"Deleted {n} synthetic record(s) from batch {batch_id}. Real attendance records were not affected."}


@router.delete("/records")
def clear_synthetic_records(
    student_id: int | None = None,
    subject_id: int | None = None,
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Remove SYNTHETIC_TEST_DATA rows only. Never modifies verified `attendance`."""
    q = db.query(SyntheticAttendance)
    if student_id:
        q = q.filter(SyntheticAttendance.student_id == student_id)
    if subject_id:
        q = q.filter(SyntheticAttendance.subject_id == subject_id)
    n = q.delete()
    db.commit()
    return {"deleted": n, "data_label": sh.SYNTHETIC_LABEL, "message": f"Removed {n} synthetic test record(s). Verified attendance records remain untouched."}


@router.get("/validate/analytics")
def validate_analytics_with_synthetic(
    department: str | None = None,
    semester: int | None = Query(None, ge=1, le=8),
    section: str | None = None,
    user: User = Depends(require_roles(*STAFF)),
    db: Session = Depends(get_db),
):
    """Compare verified-only vs combined (verified + SYNTHETIC_TEST_DATA) risk predictions & attendance validation."""
    scope = Scope(db, user)
    q = db.query(Student).filter(Student.status == "active").filter(scope.student_filter())
    if department:
        q = q.filter(Student.department == department.upper())
    if semester:
        q = q.filter(Student.semester == semester)
    if section:
        q = q.filter(Student.section == section.upper())
    students = q.order_by(Student.usn).all()

    verified_reports = analytics.student_reports(db, students, subject_scope=scope.subjects_for)
    combined = sh.overlay_student_reports(db, students, subject_scope=scope.subjects_for, mode_source="combined")
    syn_only = sh.overlay_student_reports(db, students, subject_scope=scope.subjects_for, mode_source="synthetic_only")

    def _summarize(reps):
        pcts = [r["overall"]["percent"] for r in reps if r["overall"]["percent"] is not None]
        shortage = sum(1 for r in reps if r["overall"]["risk_level"] in ("critical", "high"))
        return {
            "students_with_data": len(pcts),
            "avg_attendance_percent": round(sum(pcts) / len(pcts), 1) if pcts else None,
            "high_or_critical_risk": shortage,
        }

    return {
        "data_label": sh.SYNTHETIC_LABEL,
        "includes_synthetic": combined["includes_synthetic"],
        "notice": sh.SYNTHETIC_NOTICE,
        "verified_records": combined["verified_records"],
        "synthetic_records": combined["synthetic_records"],
        "verified_only": _summarize(verified_reports),
        "combined_validation": _summarize(combined["reports"]),
        "synthetic_only": _summarize(syn_only["reports"]),
    }
