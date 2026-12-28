"""Student-wise Subject Attendance Report Generation.

Provides:
- Autocomplete search by Student USN or Name
- Comprehensive student attendance report with subject-wise breakdown & summary analytics
- PDF report download with official college/project branding
- Excel (.xlsx) and CSV report downloads
"""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Student, User, today
from ..scope import Scope
from ..security import STAFF, get_current_user, require_roles
from ..services import analytics, app_settings, synthetic_history as sh
from ..services.excel_report import generate_student_attendance_csv, generate_student_attendance_excel
from ..services.pdf_report import generate_student_attendance_pdf

router = APIRouter(prefix="/reports", tags=["reports"])


def _academic_year(d=None) -> str:
    current_date = d or today()
    start_year = current_date.year if current_date.month >= 7 else current_date.year - 1
    return f"{start_year} - {start_year + 1}"


def _find_student(db: Session, identifier: str, user: User) -> Student:
    """Find student by ID or USN or Name, validating staff access scope."""
    ident = identifier.strip()
    student = None
    if ident.isdigit():
        student = db.get(Student, int(ident))
    if student is None:
        student = db.query(Student).filter(Student.usn.ilike(ident)).first()
    if student is None:
        student = db.query(Student).filter(Student.full_name.ilike(ident)).first()
    if student is None:
        raise HTTPException(404, f"Student '{identifier}' not found")

    Scope(db, user).require_student(student)
    return student


def _build_student_report(db: Session, student: Student, include_synthetic: bool = False) -> dict:
    """Calculate complete subject-wise attendance and overall metrics for a student."""
    cfg = app_settings.typed(db)
    threshold = cfg.get("attendance_threshold", 75.0)
    syn_avail = sh.synthetic_count_for_scope(db, [student])
    v_cnt = s_cnt = 0

    if include_synthetic and syn_avail > 0:
        ov = sh.overlay_student_reports(db, [student])
        reports = ov["reports"]
        v_cnt, s_cnt = ov["verified_records"], ov["synthetic_records"]
    else:
        reports = analytics.student_reports(db, [student])
    if not reports:
        raise HTTPException(404, "Unable to compute student report")

    raw = reports[0]
    overall = raw.get("overall", {})
    raw_subjects = raw.get("subjects", [])

    # Format subjects to match the requested table schema
    formatted_subjects = []
    shortage_count = 0
    eligible_count = 0

    for sub in raw_subjects:
        held = sub.get("held", 0)
        attended = sub.get("attended", 0)
        absent = sub.get("absent", 0)
        pct = sub.get("percent")

        is_eligible = (pct is not None and pct >= threshold) if held > 0 else True
        status_text = "Eligible" if is_eligible else "Shortage"

        if held > 0 and not is_eligible:
            shortage_count += 1
        elif held > 0:
            eligible_count += 1

        formatted_subjects.append({
            "subject_id": sub.get("subject_id"),
            "subject_code": sub.get("code"),
            "subject_name": sub.get("name"),
            "total_classes": held,
            "classes_attended": attended,
            "classes_absent": absent,
            "classes_excused": sub.get("excused", 0),
            "attendance_percentage": pct,
            "status": status_text,
            "planned_sessions": sub.get("planned_sessions"),
            "remaining_sessions": sub.get("remaining_sessions"),
            "classes_needed": sub.get("classes_needed"),
            "can_miss": sub.get("can_miss"),
            "risk_level": sub.get("risk_level", "unknown"),
            "shortage_probability": sub.get("shortage_probability"),
            "ml_predicted_percent": sub.get("ml_predicted_percent"),
        })

    ov_pct = overall.get("percent")
    ov_held = overall.get("held", 0)
    ov_eligible = (ov_pct is not None and ov_pct >= threshold) if ov_held > 0 else True

    return {
        "student_id": student.id,
        "full_name": student.full_name,
        "student_name": student.full_name,
        "usn": student.usn,
        "department": student.department,
        "semester": student.semester,
        "section": student.section,
        "email": student.email,
        "parent_name": student.parent_name,
        "parent_phone": student.parent_phone,
        "academic_year": _academic_year(),
        "threshold": threshold,
        "generated_at": datetime.now().strftime("%d-%b-%Y %I:%M %p"),
        "overall": overall,
        "analytics": {
            "overall_attendance_percentage": ov_pct,
            "total_classes_conducted": overall.get("held", 0),
            "total_classes_attended": overall.get("attended", 0),
            "total_classes_absent": overall.get("absent", 0),
            "total_classes_excused": overall.get("excused", 0),
            "number_of_subjects": len(formatted_subjects),
            "subjects_below_required": shortage_count,
            "subjects_above_required": eligible_count,
            "overall_status": "Eligible" if ov_eligible else "Shortage",
        },
        "subjects": formatted_subjects,
        "synthetic_available": syn_avail,
        "includes_synthetic": bool(include_synthetic and s_cnt > 0),
        "data_label": sh.SYNTHETIC_LABEL if (include_synthetic and s_cnt > 0) else "VERIFIED_ONLY",
        "synthetic_notice": sh.SYNTHETIC_NOTICE if (include_synthetic and s_cnt > 0) else None,
        "verified_records": v_cnt,
        "synthetic_records": s_cnt,
    }


# ---------------------------------------------------------------- Autocomplete Search
@router.get("/students/search")
def search_students(q: str = Query("", max_length=100), limit: int = Query(20, ge=1, le=50),
                    user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Search students by USN or Name with automatic suggestions."""
    term = q.strip()
    if not term:
        return {"items": [], "total": 0}

    like = f"%{term}%"
    scope = Scope(db, user)

    # Order exact matches first, then prefix matches, then substring
    match_priority = case(
        (Student.usn.ilike(term), 0),
        (Student.full_name.ilike(term), 1),
        (Student.usn.ilike(f"{term}%"), 2),
        (Student.full_name.ilike(f"{term}%"), 3),
        else_=4,
    )

    query = (
        select(Student)
        .where(scope.student_filter())
        .where(or_(Student.usn.ilike(like), Student.full_name.ilike(like)))
        .order_by(match_priority, Student.usn)
        .limit(limit)
    )

    students = db.scalars(query).all()
    items = [
        {
            "id": s.id,
            "student_id": s.id,
            "usn": s.usn,
            "full_name": s.full_name,
            "name": s.full_name,
            "department": s.department,
            "semester": s.semester,
            "section": s.section,
            "status": s.status,
            "display": f"{s.usn} — {s.full_name} ({s.department} S{s.semester}-{s.section})",
        }
        for s in students
    ]
    return {"items": items, "total": len(items)}


# ---------------------------------------------------------------- Student Report Data
@router.get("/student/{identifier}")
@router.get("/students/{identifier}")
def get_student_report(identifier: str, include_synthetic: bool = Query(False),
                       user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Retrieve full subject-wise attendance report and analytics for an individual student."""
    student = _find_student(db, identifier, user)
    return _build_student_report(db, student, include_synthetic=include_synthetic)


# ---------------------------------------------------------------- PDF Report Download
@router.get("/student/{identifier}/pdf")
@router.get("/students/{identifier}/pdf")
def download_student_report_pdf(identifier: str, user: User = Depends(require_roles(*STAFF)),
                                db: Session = Depends(get_db)):
    """Generate and download a professional PDF attendance report."""
    student = _find_student(db, identifier, user)
    report = _build_student_report(db, student)
    pdf_bytes = generate_student_attendance_pdf(report, college_name=settings.COLLEGE_NAME,
                                                app_title=settings.APP_NAME)
    filename = f"Attendance_Report_{student.usn}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------- Excel (.xlsx) Download
@router.get("/student/{identifier}/excel")
@router.get("/students/{identifier}/excel")
def download_student_report_excel(identifier: str, user: User = Depends(require_roles(*STAFF)),
                                  db: Session = Depends(get_db)):
    """Generate and download a formatted Excel spreadsheet."""
    student = _find_student(db, identifier, user)
    report = _build_student_report(db, student)
    excel_bytes = generate_student_attendance_excel(report, college_name=settings.COLLEGE_NAME,
                                                    app_title=settings.APP_NAME)
    filename = f"Attendance_Report_{student.usn}.xlsx"
    return Response(
        content=excel_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------- CSV Download
@router.get("/student/{identifier}/csv")
@router.get("/students/{identifier}/csv")
def download_student_report_csv(identifier: str, user: User = Depends(require_roles(*STAFF)),
                                db: Session = Depends(get_db)):
    """Download attendance report as a CSV file."""
    student = _find_student(db, identifier, user)
    report = _build_student_report(db, student)
    csv_text = generate_student_attendance_csv(report)
    filename = f"Attendance_Report_{student.usn}.csv"
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
