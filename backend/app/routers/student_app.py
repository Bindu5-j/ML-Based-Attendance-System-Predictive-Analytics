"""Student self-service extras for the Android app: attendance history and notifications."""
import json
import re
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Attendance, ClassSession, Student, Subject, TimetableSlot, TimetableVersion, User
from ..security import require_roles
from ..services import app_settings, notices
from ..services import timetable_import as tt

router = APIRouter(prefix="/me", tags=["student app"])
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _pct(p, a, e, mode):
    num, den = (p + e, p + a + e) if mode == "present" else (p, p + a)
    return round(num / den * 100, 1) if den else None


@router.get("/history")
def my_history(month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
               user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    """Monthly totals for every month, and the day-by-day classes of one month (default: the latest)."""
    s = db.get(Student, user.student_id)
    mode = app_settings.typed(db)["excused_counts_as"]
    rows = db.execute(
        select(Attendance, ClassSession, Subject)
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .join(Subject, Subject.id == ClassSession.subject_id)
        .where(Attendance.student_id == s.id, ClassSession.status == "closed")
        .order_by(ClassSession.session_date.desc(), ClassSession.start_time.desc())).all()
    per_month = defaultdict(lambda: [0, 0, 0])
    idx = {"present": 0, "absent": 1, "excused": 2}
    for rec, cs, _ in rows:
        per_month[cs.session_date.strftime("%Y-%m")][idx[rec.status]] += 1
    months = [{"month": m, "label": f"{MONTHS[int(m[5:]) - 1]} {m[:4]}", "present": v[0], "absent": v[1],
               "excused": v[2], "classes": sum(v), "percent": _pct(*v, mode)} for m, v in sorted(per_month.items())]
    chosen = month or (months[-1]["month"] if months else None)
    days = defaultdict(list)
    for rec, cs, sub in rows:
        if chosen and cs.session_date.strftime("%Y-%m") == chosen:
            days[cs.session_date].append({
                "attendance_id": rec.id, "session_id": cs.id, "code": sub.code, "name": sub.name,
                "faculty_name": cs.faculty.full_name if cs.faculty else None, "topic": cs.topic,
                "start_time": cs.start_time.strftime("%H:%M"), "status": rec.status, "method": rec.method})
    day_list = []
    for d in sorted(days, reverse=True):
        classes = sorted(days[d], key=lambda c: c["start_time"])
        c = [sum(1 for x in classes if x["status"] == k) for k in ("present", "absent", "excused")]
        day_list.append({"date": d, "weekday": DAYS[d.weekday()], "present": c[0], "absent": c[1], "excused": c[2],
                         "classes": classes})
    return {"months": months, "month": chosen, "days": day_list, "excused_counts_as": mode}


@router.get("/notifications")
def my_notifications(since: str | None = Query(None, max_length=40), limit: int = Query(60, ge=1, le=200),
                     user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    """Newest first. `since` (ISO date-time) returns only newer items - the app's background check uses it."""
    after = None
    if since:
        try:
            after = datetime.fromisoformat(re.sub(r"(\.\d+)?(Z|[+-]\d\d:\d\d)?$", "", since))
        except ValueError as e:
            raise HTTPException(422, "since must be an ISO date-time like 2026-11-10T09:00:00") from e
    out = notices.feed(db, user, since=after, limit=limit)
    if after:
        # times are stored to the second: return items from that same second too (the app skips ids it has shown)
        out["items"] = [i for i in out["items"] if i["created_at"] >= after]
    return out


@router.post("/notifications/seen")
def notifications_seen(user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    return {"seen_at": notices.mark_seen(db, user), "unread": 0}


@router.get("/timetable")
def my_timetable(user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    """Read-only weekly class timetable and active breaks for the logged-in student's department/semester/section."""
    s = db.get(Student, user.student_id)
    if not s:
        raise HTTPException(404, "Student profile not found")
    slots = (
        db.query(TimetableSlot)
        .filter_by(department=s.department, semester=s.semester, section=s.section)
        .order_by(TimetableSlot.weekday, TimetableSlot.start_time)
        .all()
    )
    ver = (
        db.query(TimetableVersion)
        .filter_by(department=s.department, semester=s.semester, section=s.section, status="active")
        .order_by(TimetableVersion.id.desc())
        .first()
    )
    breaks = []
    time_slots = []
    if ver and ver.breaks_json:
        try:
            breaks = json.loads(ver.breaks_json)
        except Exception:
            breaks = []
    if ver and getattr(ver, "time_slots_json", None):
        try:
            time_slots = json.loads(ver.time_slots_json)
        except Exception:
            time_slots = []
    return {
        "department": s.department,
        "semester": s.semester,
        "section": s.section,
        "default_room": ver.default_room if ver else None,
        "class_teacher": ver.class_teacher if ver else None,
        "academic_year": ver.academic_year if ver else None,
        "breaks": breaks,
        "time_slots": time_slots,
        "items": [
            {
                "id": sl.id,
                "department": sl.department,
                "semester": sl.semester,
                "section": sl.section,
                "weekday": sl.weekday,
                "day_name": tt.DAY_NAMES[sl.weekday],
                "start_time": sl.start_time.strftime("%H:%M"),
                "end_time": sl.end_time.strftime("%H:%M"),
                "subject_id": sl.subject_id,
                "subject_code": sl.subject.code,
                "subject_name": sl.subject.name,
                "topic_label": getattr(sl, "topic_label", None),
                "teacher_id": sl.teacher_id,
                "teacher_name": sl.teacher.full_name if sl.teacher else getattr(sl, "teacher_label", None),
                "room": sl.room,
                "class_type": getattr(sl, "class_type", None) or tt._class_type_for("", sl.subject, sl.room, sl.start_time, sl.end_time),
            }
            for sl in slots
        ],
    }
