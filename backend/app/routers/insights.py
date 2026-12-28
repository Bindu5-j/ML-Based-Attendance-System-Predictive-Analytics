"""Dashboard statistics, per-student percentages, predictions, notifications, settings, student self-service."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (AbsenceRequest, Attendance, LeaveRequest, ClassSession, FaceEmbedding, Notification, Student,
                      TeacherAssignment, TimetableSlot, User, today)
from ..schemas import SettingsUpdate
from ..scope import Scope
from ..security import STAFF, require_roles
from ..serializers import attendance_out, session_out
from ..services import analytics, app_settings, patterns, sms, synthetic_history as sh

router = APIRouter(tags=["analytics"])


def _students(db: Session, department=None, semester=None, section=None, search=None,
              scope: Scope | None = None) -> list[Student]:
    q = db.query(Student).filter(Student.status == "active")
    if scope is not None:
        q = q.filter(scope.student_filter())
    if department:
        q = q.filter(Student.department == department.upper())
    if semester:
        q = q.filter(Student.semester == semester)
    if section:
        q = q.filter(Student.section == section.upper())
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Student.usn.ilike(like)) | (Student.full_name.ilike(like)))
    return q.order_by(Student.usn).all()


@router.get("/analytics/summary")
def dashboard_summary(_: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Institution-wide dashboard (admin/HOD). Teachers use /teacher/overview instead."""
    cfg = app_settings.typed(db)
    threshold = cfg["attendance_threshold"]
    counts = dict(db.execute(select(Attendance.status, func.count(Attendance.id))
                             .join(ClassSession, ClassSession.id == Attendance.session_id)
                             .where(ClassSession.status == "closed").group_by(Attendance.status)).all())
    present, absent, excused = counts.get("present", 0), counts.get("absent", 0), counts.get("excused", 0)
    if cfg["excused_counts_as"] == "present":
        num, den = present + excused, present + absent + excused
    else:
        num, den = present, present + absent

    reports = analytics.student_reports(db, _students(db))
    below = [r for r in reports if r["overall"]["percent"] is not None and r["overall"]["percent"] < threshold]
    at_risk = [r for r in reports if r["overall"]["risk_level"] in ("high", "critical")]

    since = today() - timedelta(days=13)
    trend_rows = db.execute(select(ClassSession.session_date, Attendance.status, func.count(Attendance.id))
                            .join(Attendance, Attendance.session_id == ClassSession.id)
                            .where(ClassSession.status == "closed", ClassSession.session_date >= since)
                            .group_by(ClassSession.session_date, Attendance.status)).all()
    by_day: dict = {}
    for d, status, n in trend_rows:
        by_day.setdefault(d, {"present": 0, "absent": 0, "excused": 0})[status] = n
    trend = []
    for i in range(14):
        d = since + timedelta(days=i)
        c = by_day.get(d)
        pct = None
        if c and (c["present"] + c["absent"]):
            pct = round(c["present"] / (c["present"] + c["absent"]) * 100, 1)
        trend.append({"date": d, "percent": pct, **(c or {"present": 0, "absent": 0, "excused": 0})})

    recent = db.scalars(select(Attendance).join(ClassSession, ClassSession.id == Attendance.session_id)
                        .where(ClassSession.status != "cancelled")
                        .order_by(Attendance.marked_at.desc(), Attendance.id.desc()).limit(10)).all()
    active = db.scalars(select(ClassSession).where(ClassSession.status == "active")
                        .order_by(ClassSession.created_at.desc())).all()
    notif = dict(db.execute(select(Notification.status, func.count(Notification.id))
                            .group_by(Notification.status)).all())
    today_counts = dict(db.execute(select(Attendance.status, func.count(Attendance.id))
                            .join(ClassSession, ClassSession.id == Attendance.session_id)
                            .where(ClassSession.session_date == today(), ClassSession.status != "cancelled")
                            .group_by(Attendance.status)).all())
    class_rows = db.execute(select(Student.department, Student.semester, Student.section, func.count(Student.id))
                            .where(Student.status == "active")
                            .group_by(Student.department, Student.semester, Student.section)
                            .order_by(Student.department, Student.semester, Student.section)).all()
    return {
        "total_teachers": db.scalar(select(func.count(User.id)).where(User.role == "faculty", User.is_active)) or 0,
        "classes": [{"department": d, "semester": sem, "section": sec, "students": n} for d, sem, sec, n in class_rows],
        "today": {"present": today_counts.get("present", 0), "absent": today_counts.get("absent", 0),
                  "excused": today_counts.get("excused", 0)},
        "threshold": threshold,
        "total_students": len(reports),
        "students_with_face": db.scalar(select(func.count(func.distinct(FaceEmbedding.student_id)))) or 0,
        "total_sessions": db.scalar(select(func.count(ClassSession.id)).where(ClassSession.status == "closed")) or 0,
        "active_sessions": [session_out(db, cs) for cs in active],
        "today_sessions": db.scalar(select(func.count(ClassSession.id)).where(
            ClassSession.session_date == today(), ClassSession.status != "cancelled")) or 0,
        "present_count": present, "absent_count": absent, "excused_count": excused,
        "overall_percent": round(num / den * 100, 1) if den else None,
        "below_threshold_count": len(below),
        "at_risk_count": len(at_risk),
        "below_threshold": sorted(({"student_id": r["student_id"], "usn": r["usn"], "full_name": r["full_name"],
                                    "percent": r["overall"]["percent"], "risk_level": r["overall"]["risk_level"]}
                                   for r in below), key=lambda x: x["percent"])[:10],
        "pending_absence_requests": db.scalar(select(func.count(AbsenceRequest.id))
                                              .where(AbsenceRequest.status == "pending")) or 0,
        "pending_leave_requests": db.scalar(select(func.count(LeaveRequest.id))
                                            .where(LeaveRequest.status == "pending")) or 0,
        "recent_attendance": [attendance_out(a) for a in recent],
        "trend": trend,
        "notifications": {k: notif.get(k, 0) for k in ("sent", "mock", "failed", "pending")},
        "synthetic_records_count": sh.synthetic_count_for_scope(db),
        "data_label": "VERIFIED_ONLY",
    }


@router.get("/analytics/students")
def student_percentages(department: str | None = None, semester: int | None = Query(None, ge=1, le=8),
                        section: str | None = None, search: str | None = Query(None, max_length=60),
                        user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    scope = Scope(db, user)
    reports = analytics.student_reports(db, _students(db, department, semester, section, search, scope),
                                        subject_scope=scope.subjects_for)
    return {"threshold": app_settings.get_float(db, "attendance_threshold"), "items": reports}


@router.get("/predictions")
def predictions(department: str | None = None, semester: int | None = Query(None, ge=1, le=8),
                section: str | None = None,
                risk: str | None = Query(None, pattern="^(critical|high|medium|low|unknown)$"),
                include_synthetic: bool = Query(False),
                user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    scope = Scope(db, user)
    students = _students(db, department, semester, section, scope=scope)
    syn_avail = sh.synthetic_count_for_scope(db, students)
    v_cnt = s_cnt = 0
    if include_synthetic and syn_avail > 0:
        ov = sh.overlay_student_reports(db, students, subject_scope=scope.subjects_for)
        reports = ov["reports"]
        v_cnt, s_cnt = ov["verified_records"], ov["synthetic_records"]
    else:
        reports = analytics.student_reports(db, students, subject_scope=scope.subjects_for)
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}
    if risk:
        reports = [r for r in reports if r["overall"]["risk_level"] == risk]
    by_id = {s.id: s for s in db.query(Student).filter(Student.id.in_([r["student_id"] for r in reports] or [-1]))}
    if include_synthetic and syn_avail > 0:
        found, _, _ = sh.overlay_student_patterns(db, list(by_id.values()), scope.subjects_for)
    else:
        found = patterns.student_patterns(db, list(by_id.values()), scope.subjects_for)
    for r in reports:
        r["patterns"] = found[r["student_id"]]["findings"]
    reports.sort(key=lambda r: (order[r["overall"]["risk_level"]], r["overall"]["percent"] or 0))
    return {
        "rules": analytics.explain_rules(db), "items": reports,
        "scope": "all subjects" if scope.is_admin else "your subjects only",
        "synthetic_available": syn_avail,
        "includes_synthetic": bool(include_synthetic and s_cnt > 0),
        "data_label": sh.SYNTHETIC_LABEL if (include_synthetic and s_cnt > 0) else "VERIFIED_ONLY",
        "synthetic_notice": sh.SYNTHETIC_NOTICE if (include_synthetic and s_cnt > 0) else None,
        "verified_records": v_cnt,
        "synthetic_records": s_cnt,
    }


@router.get("/predictions/students/{student_id}")
def student_prediction(student_id: int, include_synthetic: bool = Query(False),
                       user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    s = db.get(Student, student_id)
    if s is None:
        raise HTTPException(404, "Student not found")
    scope = Scope(db, user)
    scope.require_student(s)
    syn_avail = sh.synthetic_count_for_scope(db, [s])
    if include_synthetic and syn_avail > 0:
        ov = sh.overlay_student_reports(db, [s], subject_scope=scope.subjects_for)
        pats, _, _ = sh.overlay_student_patterns(db, [s], scope.subjects_for)
        return {
            "rules": analytics.explain_rules(db), "pattern_rules": patterns.RULES,
            "patterns": pats[s.id], "synthetic_available": syn_avail,
            "includes_synthetic": True, "data_label": sh.SYNTHETIC_LABEL,
            "synthetic_notice": sh.SYNTHETIC_NOTICE, **ov["reports"][0],
        }
    return {
        "rules": analytics.explain_rules(db), "pattern_rules": patterns.RULES,
        "patterns": patterns.student_patterns(db, [s], scope.subjects_for)[s.id],
        "synthetic_available": syn_avail, "includes_synthetic": False, "data_label": "VERIFIED_ONLY",
        **analytics.student_reports(db, [s], subject_scope=scope.subjects_for)[0],
    }


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
def list_notifications(status: str | None = Query(None, pattern="^(pending|sent|failed|mock)$"),
                       student_id: int | None = None, page: int = Query(1, ge=1),
                       page_size: int = Query(50, ge=1, le=200),
                       user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(Notification).join(Student, Student.id == Notification.student_id) \
        .where(Scope(db, user).student_filter())  # teachers: alerts for their own students only
    if status:
        q = q.where(Notification.status == status)
    if student_id:
        q = q.where(Notification.student_id == student_id)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Notification.created_at.desc(), Notification.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"provider": sms.provider_status(), "total": total, "page": page, "page_size": page_size,
            "items": [{"id": n.id, "student_id": n.student_id, "usn": n.student.usn,
                       "student_name": n.student.full_name, "phone": n.phone_masked, "message": n.message,
                       "attendance_percent": n.attendance_percent, "status": n.status, "provider": n.provider,
                       "error": n.error, "triggered_by": n.triggered_by, "created_at": n.created_at,
                       "sent_at": n.sent_at} for n in rows]}


@router.post("/notifications/run-check")
def run_alert_check(_: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Check every active student now and alert parents of those below the threshold (respects cooldown)."""
    return {"provider": sms.provider_status(), **sms.check_and_alert(db)}


@router.post("/notifications/students/{student_id}")
def alert_one(student_id: int, force: bool = False, user: User = Depends(require_roles(*STAFF)),
              db: Session = Depends(get_db)):
    s = db.get(Student, student_id)
    if s is None:
        raise HTTPException(404, "Student not found")
    Scope(db, user).require_student(s)
    # the parent SMS always uses the student's overall attendance across all subjects
    overall = analytics.student_reports(db, [s])[0]["overall"]
    if overall["percent"] is None:
        raise HTTPException(409, "No closed classes yet for this student")
    threshold = app_settings.get_float(db, "attendance_threshold")
    if overall["percent"] >= threshold:
        raise HTTPException(409, f"Attendance is {overall['percent']}%, not below the {threshold:.0f}% threshold")
    if force and user.role != "admin":
        raise HTTPException(403, "Only an admin can bypass the alert cooldown")
    note = sms.alert_student(db, s, overall["percent"], triggered_by="manual", ignore_cooldown=force)
    if note is None:
        raise HTTPException(409, "An alert was already sent recently (cooldown). An admin can force a resend.")
    return {"id": note.id, "status": note.status, "provider": note.provider, "error": note.error,
            "message": note.message}


# ---------------------------------------------------------------- settings
@router.get("/settings")
def get_settings(_: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    return {**app_settings.typed(db), "sms": sms.provider_status()}


@router.put("/settings")
def put_settings(body: SettingsUpdate, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    return {**app_settings.update(db, body.model_dump(exclude_none=True)), "sms": sms.provider_status()}


# ---------------------------------------------------------------- student self-service (Android app)
@router.get("/me/summary")
def my_summary(user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    s = db.get(Student, user.student_id)
    if s is None:
        raise HTTPException(404, "Student record not found")
    report = analytics.student_reports(db, [s])[0]
    faculty_map: dict[int, list[str]] = {}
    for ta in db.query(TeacherAssignment).filter(TeacherAssignment.section == s.section).all():
        name = ta.teacher.full_name if ta.teacher else None
        if name and name not in faculty_map.setdefault(ta.subject_id, []):
            faculty_map[ta.subject_id].append(name)
    if any(sub["subject_id"] not in faculty_map for sub in report["subjects"]):
        slots = db.query(TimetableSlot).filter(
            TimetableSlot.department == s.department,
            TimetableSlot.semester == s.semester,
            TimetableSlot.section == s.section,
        ).all()
        for slot in slots:
            if slot.subject_id in faculty_map:
                continue
            name = slot.teacher.full_name if slot.teacher else slot.teacher_label
            if name and name not in faculty_map.setdefault(slot.subject_id, []):
                faculty_map[slot.subject_id].append(name)
    for sub in report["subjects"]:
        names = faculty_map.get(sub["subject_id"], [])
        sub["faculty_name"] = ", ".join(names) if names else None
    pending = db.scalar(select(func.count(AbsenceRequest.id)).where(
        AbsenceRequest.student_id == s.id, AbsenceRequest.status == "pending")) or 0
    pat = patterns.student_patterns(db, [s])[s.id]
    info = analytics.model_info()
    return {**report, "pending_requests": pending, "email": s.email,
            "patterns": {"findings": pat["findings"], "weekdays": pat["weekdays"]},
            "model": {"available": info["available"], "chosen_name": info.get("chosen_name"),
                      "synthetic": bool(info.get("synthetic")) or str(info.get("data_source", "")).startswith("synthetic")}}
