"""Teacher dashboard: figures for the logged-in teacher's assigned classes only."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AbsenceRequest, Attendance, ClassSession, Student, Subject, User, today
from ..scope import Scope
from ..security import STAFF, require_roles
from ..serializers import session_out
from ..services import analytics, app_settings

router = APIRouter(prefix="/teacher", tags=["teacher"])


@router.get("/overview")
def teacher_overview(teacher_id: int | None = Query(None, gt=0, description="Admin only: preview a teacher's view"),
                     user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    teacher = user
    if teacher_id is not None and teacher_id != user.id:
        if user.role != "admin":
            raise HTTPException(403, "You can only view your own dashboard")
        teacher = db.get(User, teacher_id)
        if teacher is None or teacher.role != "faculty":
            raise HTTPException(404, "Teacher not found")
    if teacher.role != "faculty":
        raise HTTPException(409, "Administrators have no assigned classes. Use the main dashboard, or pass teacher_id.")

    scope = Scope(db, teacher)
    threshold = app_settings.get_float(db, "attendance_threshold")
    students = db.query(Student).filter(Student.status == "active", scope.student_filter()).order_by(Student.usn).all()
    reports = analytics.student_reports(db, students, subject_scope=scope.subjects_for)
    subjects = {s.id: s for s in db.query(Subject).filter(Subject.id.in_(scope.subject_ids or [-1])).all()}

    held_rows = dict(((sid, sec), n) for sid, sec, n in db.execute(
        select(ClassSession.subject_id, ClassSession.section, func.count(ClassSession.id))
        .where(ClassSession.status == "closed", scope.session_filter())
        .group_by(ClassSession.subject_id, ClassSession.section)).all())

    classes, below = [], []
    for subject_id, section, dept, sem in sorted(scope.assignments, key=lambda a: (subjects[a[0]].code, a[1])):
        sub = subjects[subject_id]
        att = held = n_students = n_below = n_risk = 0
        for r in reports:
            if (r["department"], r["semester"], r["section"]) != (dept, sem, section):
                continue
            n_students += 1
            for sr in r["subjects"]:
                if sr["subject_id"] != subject_id:
                    continue
                att += sr["attended"]
                held += sr["held"]
                if sr["percent"] is not None and sr["percent"] < threshold:
                    n_below += 1
                    below.append({"student_id": r["student_id"], "usn": r["usn"], "full_name": r["full_name"],
                                  "subject_code": sub.code, "section": section, "percent": sr["percent"],
                                  "risk_level": sr["risk_level"], "classes_needed": sr["classes_needed"]})
                if sr["risk_level"] in ("high", "critical"):
                    n_risk += 1
        classes.append({
            "subject_id": subject_id, "subject_code": sub.code, "subject_name": sub.name, "department": dept,
            "semester": sem, "section": section, "students": n_students,
            "sessions_held": held_rows.get((subject_id, section), 0), "planned_sessions": sub.planned_sessions,
            "class_percent": round(att / held * 100, 1) if held else None,
            "below_threshold": n_below, "at_risk": n_risk,
        })

    today_counts = dict(db.execute(select(Attendance.status, func.count(Attendance.id))
                            .join(ClassSession, ClassSession.id == Attendance.session_id)
                            .where(ClassSession.session_date == today(), ClassSession.status != "cancelled",
                                   scope.session_filter())
                            .group_by(Attendance.status)).all())
    active = db.scalars(select(ClassSession).where(ClassSession.status == "active", scope.session_filter())
                        .order_by(ClassSession.created_at.desc())).all()
    recent = db.scalars(select(ClassSession).where(ClassSession.status == "closed", scope.session_filter())
                        .order_by(ClassSession.session_date.desc(), ClassSession.start_time.desc()).limit(6)).all()
    pending = db.scalar(select(func.count(AbsenceRequest.id))
                        .join(Attendance, Attendance.id == AbsenceRequest.attendance_id)
                        .join(ClassSession, ClassSession.id == Attendance.session_id)
                        .where(AbsenceRequest.status == "pending", scope.session_filter())) or 0
    return {
        "teacher": {"id": teacher.id, "full_name": teacher.full_name, "username": teacher.username},
        "threshold": threshold,
        "classes": classes,
        "total_students": len(students),
        "today": {"sessions": db.scalar(select(func.count(ClassSession.id)).where(
                      ClassSession.session_date == today(), ClassSession.status != "cancelled",
                      scope.session_filter())) or 0,
                  "present": today_counts.get("present", 0), "absent": today_counts.get("absent", 0)},
        "active_sessions": [session_out(db, cs) for cs in active],
        "recent_sessions": [session_out(db, cs) for cs in recent],
        "below_threshold": sorted(below, key=lambda x: x["percent"])[:15],
        "below_threshold_count": len(below),
        "pending_absence_requests": pending,
    }
