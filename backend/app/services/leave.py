"""Leave correction: which classes a leave covers, applying approved leave, and the attendance change log.

Rules
  * Only the student who owns the leave is ever changed - never another student.
  * Only classes whose date is inside the leave period are considered.
  * For every class of the student's class (department + semester + section) on those dates - every timetable
    period and every session actually held, including extra classes:
        absent   -> excused (counted according to the 'excused absences' setting)
        present  -> unchanged (the student attended)
        excused  -> unchanged
        session still open -> excused automatically when the session is closed
        period with no session (class not held / attendance not taken) -> nothing to change
  * Every change is written to attendance_audit with who, when, old and new status and the leave number.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (AbsenceRequest, Attendance, AttendanceAudit, ClassSession, LeaveRequest, Student, Subject,
                      TimetableSlot, now)

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def audit(db: Session, record: Attendance, old: str | None, new: str, source: str, user_id: int | None,
          reference: str | None = None, note: str | None = None) -> None:
    db.add(AttendanceAudit(attendance_id=record.id, session_id=record.session_id, student_id=record.student_id,
                           old_status=old, new_status=new, source=source, reference=reference,
                           changed_by=user_id, note=(note or None) and note[:300]))


def covered_classes(db: Session, student: Student, start: date, end: date, today: date) -> dict:
    """Everything the leave touches, with what will happen (or happened) to each class."""
    sessions = db.scalars(
        select(ClassSession).join(Subject, Subject.id == ClassSession.subject_id)
        .where(Subject.department == student.department, Subject.semester == student.semester,
               ClassSession.section == student.section, ClassSession.session_date >= start,
               ClassSession.session_date <= end, ClassSession.status != "cancelled")
        .order_by(ClassSession.session_date, ClassSession.start_time)).all()
    records = {a.session_id: a for a in db.scalars(select(Attendance).where(
        Attendance.student_id == student.id, Attendance.session_id.in_([s.id for s in sessions] or [-1])))}
    slots = db.query(TimetableSlot).filter_by(department=student.department, semester=student.semester,
                                             section=student.section).all()
    items = []
    seen = set()
    for s in sessions:
        rec = records.get(s.id)
        seen.add((s.session_date, s.subject_id, s.start_time))
        if rec is None:
            outcome = "excused when the session is closed" if s.status == "active" else "no record"
            change = s.status == "active"
        elif rec.status == "absent":
            outcome, change = "absent → excused", True
        elif rec.status == "present":
            outcome, change = "attended – no change", False
        else:
            outcome, change = "already excused", False
        items.append({"date": s.session_date, "day": DAY_NAMES[s.session_date.weekday()], "start_time": s.start_time,
                      "subject_code": s.subject.code, "subject_name": s.subject.name, "session_id": s.id,
                      "session_status": s.status, "attendance_id": rec.id if rec else None,
                      "current_status": rec.status if rec else None, "outcome": outcome, "will_change": change})
    d = start
    while d <= end:  # timetable periods for which no session exists
        for slot in slots:
            if slot.weekday == d.weekday() and (d, slot.subject_id, slot.start_time) not in seen:
                items.append({"date": d, "day": DAY_NAMES[d.weekday()], "start_time": slot.start_time,
                              "subject_code": slot.subject.code, "subject_name": slot.subject.name,
                              "session_id": None, "session_status": None, "attendance_id": None, "current_status": None,
                              "outcome": "scheduled – not held yet" if d >= today else "attendance not taken",
                              "will_change": False})
        d += timedelta(days=1)
    items.sort(key=lambda i: (i["date"], i["start_time"]))
    days = (end - start).days + 1
    return {
        "days": days,
        "dates": [(start + timedelta(days=i)).isoformat() for i in range(days)],
        "classes": items,
        "summary": {
            "total": len(items),
            "to_excuse": sum(1 for i in items if i["will_change"]),
            "attended": sum(1 for i in items if i["current_status"] == "present"),
            "already_excused": sum(1 for i in items if i["current_status"] == "excused"),
            "not_held": sum(1 for i in items if i["session_id"] is None),
        },
    }


def apply_leave(db: Session, leave: LeaveRequest, user_id: int) -> int:
    """Approve: every 'absent' record of THIS student inside the leave dates becomes 'excused'. Returns the count."""
    ref = f"Leave #{leave.id}"
    rows = db.scalars(select(Attendance).join(ClassSession, ClassSession.id == Attendance.session_id).where(
        Attendance.student_id == leave.student_id, Attendance.status == "absent",
        ClassSession.session_date >= leave.start_date, ClassSession.session_date <= leave.end_date,
        ClassSession.status != "cancelled")).all()
    for rec in rows:
        audit(db, rec, rec.status, "excused", "leave", user_id, ref, "Leave certificate approved")
        rec.status, rec.method, rec.marked_by, rec.marked_at = "excused", "leave", user_id, now()
        # a per-class absence reason waiting for the same class is settled by the certificate
        for req in db.query(AbsenceRequest).filter_by(attendance_id=rec.id, status="pending").all():
            req.status, req.reviewer_id, req.reviewed_at = "approved", user_id, now()
            req.review_note = f"Covered by approved {ref}"
    return len(rows)


def approved_leave_for(db: Session, student_ids: list[int], day: date) -> dict[int, LeaveRequest]:
    """student_id -> approved leave covering this date (used when a session is closed)."""
    if not student_ids:
        return {}
    rows = db.query(LeaveRequest).filter(LeaveRequest.student_id.in_(student_ids), LeaveRequest.status == "approved",
                                         LeaveRequest.start_date <= day, LeaveRequest.end_date >= day).all()
    return {r.student_id: r for r in rows}
