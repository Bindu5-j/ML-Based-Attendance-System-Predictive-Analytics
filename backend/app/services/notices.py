"""The student's notification feed (Android app), built from what already happened in the database:

  attendance     each class mark: present, absent, excused (by leave / approved reason)
  shortage       a warning while overall attendance is below the threshold or at high/critical risk
  leave          certificate received, approved (with how many absences were excused) or rejected
  absence_reason a submitted reason approved or rejected
  announcement   notices from the HOD/admin or a teacher of the student's class

Nothing is stored per message, so the feed can never disagree with the records. Each item has a stable id
(e.g. "att-123", "leave-7-approved") and a time; the app remembers what it has already shown.
"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import (AbsenceRequest, Announcement, Attendance, ClassSession, LeaveRequest, NoticeRead, Student,
                      Subject, User, now, today)
from . import analytics

DAYS = 45            # how far back the feed goes
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _when(d: date, t: time | None) -> str:
    return f"{DAY_NAMES[d.weekday()]} {d.day} {d:%b}" + (f", {t:%H:%M}" if t else "")


def announcements_for(db: Session, s: Student, since: datetime):
    return db.scalars(select(Announcement).where(
        Announcement.created_at >= since,
        or_(Announcement.department.is_(None), Announcement.department == s.department),
        or_(Announcement.semester.is_(None), Announcement.semester == s.semester),
        or_(Announcement.section.is_(None), Announcement.section == s.section),
    ).order_by(Announcement.created_at.desc())).all()


def feed(db: Session, user: User, since: datetime | None = None, limit: int = 60) -> dict:
    s = db.get(Student, user.student_id)
    start = now() - timedelta(days=DAYS)
    if since and since > start:
        start = since
    items = []

    rows = db.execute(
        select(Attendance, ClassSession, Subject)
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .join(Subject, Subject.id == ClassSession.subject_id)
        .where(Attendance.student_id == s.id, ClassSession.status != "cancelled",
               ClassSession.session_date >= today() - timedelta(days=DAYS))).all()
    for rec, cs, sub in rows:
        at = rec.marked_at or datetime.combine(cs.session_date, cs.start_time)
        if at < start:
            continue
        where = f"{sub.code} {sub.name} · {_when(cs.session_date, cs.start_time)}"
        if rec.status == "present":
            title, important = "Marked present", False
        elif rec.status == "absent":
            title, important = "Marked absent", True
            where += ". If you had a reason, you can submit it from your records."
        else:
            how = {"leave": " (leave certificate)", "excused": " (reason approved)"}.get(rec.method, "")
            title, important = "Absence excused" + how, False
        items.append({"id": f"att-{rec.id}-{rec.status}", "kind": "attendance", "title": title, "body": where,
                      "created_at": at, "important": important})

    for lv in db.scalars(select(LeaveRequest).where(LeaveRequest.student_id == s.id)).all():
        rng = f"{lv.start_date:%d %b}" + ("" if lv.start_date == lv.end_date else f" – {lv.end_date:%d %b}")
        if lv.created_at >= start:
            items.append({"id": f"leave-{lv.id}-sent", "kind": "leave", "title": "Leave certificate received",
                          "body": f"Leave {rng}: your certificate is being checked and will be reviewed.",
                          "created_at": lv.created_at, "important": False})
        if lv.reviewed_at and lv.reviewed_at >= start:
            if lv.status == "approved":
                body = (f"Leave {rng} approved. {lv.corrected_count} absence"
                        f"{'' if lv.corrected_count == 1 else 's'} changed to excused.")
            else:
                body = f"Leave {rng} was not approved." + (f" Note: {lv.review_note}" if lv.review_note else "")
            items.append({"id": f"leave-{lv.id}-{lv.status}", "kind": "leave",
                          "title": "Leave approved" if lv.status == "approved" else "Leave not approved",
                          "body": body, "created_at": lv.reviewed_at, "important": True})

    for req in db.scalars(select(AbsenceRequest).where(AbsenceRequest.student_id == s.id,
                                                       AbsenceRequest.reviewed_at.is_not(None))).all():
        if req.reviewed_at < start:
            continue
        cs = req.attendance.session
        what = f"{cs.subject.code} on {_when(cs.session_date, None)}"
        ok = req.status == "approved"
        items.append({"id": f"reason-{req.id}-{req.status}", "kind": "absence_reason",
                      "title": "Absence reason approved" if ok else "Absence reason not approved",
                      "body": what + ("" if ok else (f". Note: {req.review_note}" if req.review_note else "")),
                      "created_at": req.reviewed_at, "important": not ok})

    for a in announcements_for(db, s, start):
        items.append({"id": f"notice-{a.id}", "kind": "announcement", "title": a.title, "body": a.body,
                      "created_at": a.created_at, "important": a.important,
                      "from": a.author.full_name if a.author else "College"})

    # shortage warning: one per day of classes while the student is at risk
    report = analytics.student_reports(db, [s])[0]
    o = report["overall"]
    low = [x for x in report["subjects"] if x["percent"] is not None and x["percent"] < report["threshold"]]
    if o["percent"] is not None and (o["percent"] < report["threshold"] or o["risk_level"] in ("high", "critical") or low):
        last = max((r[0].marked_at for r in rows if r[1].status == "closed" and r[0].marked_at), default=None)
        if last and last >= start:
            parts = [f"Your attendance is {o['percent']:.1f}% (required {report['threshold']:.0f}%)."]
            if o.get("classes_needed"):
                parts.append(f"Attend the next {o['classes_needed']} classes to get back above the limit.")
            if low:
                parts.append("Below the limit in: " + ", ".join(f"{x['code']} ({x['percent']:.0f}%)" for x in low[:4]) + ".")
            items.append({"id": f"shortage-{last.date().isoformat()}", "kind": "shortage",
                          "title": "Attendance shortage warning", "body": " ".join(parts),
                          "created_at": last, "important": True})

    items.sort(key=lambda i: (i["created_at"], i["id"]), reverse=True)
    seen = db.get(NoticeRead, user.id)
    seen_at = seen.seen_at if seen else None
    unread = sum(1 for i in items if seen_at is None or i["created_at"] > seen_at)
    return {"items": items[:limit], "unread": unread, "seen_at": seen_at, "server_time": now()}


def mark_seen(db: Session, user: User) -> datetime:
    row = db.get(NoticeRead, user.id)
    t = now()
    if row is None:
        db.add(NoticeRead(user_id=user.id, seen_at=t))
    else:
        row.seen_at = t
    db.commit()
    return t
