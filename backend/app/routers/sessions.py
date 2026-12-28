"""Subjects and attendance sessions (one session = one class period)."""
from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import SessionLocal, get_db
from ..models import Attendance, ClassSession, Student, Subject, User, now, today
from ..schemas import SessionCreate, SessionOut, SubjectIn, SubjectOut
from ..scope import Scope
from ..security import STAFF, get_current_user, require_roles
from ..serializers import session_out
from ..services import leave as leave_service
from ..services import sms

router = APIRouter(tags=["sessions"])
MAX_BACKDATE_DAYS = 30


# ---------------------------------------------------------------- subjects
@router.get("/subjects", response_model=list[SubjectOut])
def list_subjects(department: str | None = None, semester: int | None = None,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Subject)
    if user.role == "faculty":  # teachers see only the subjects assigned to them
        ids = Scope(db, user).subject_ids
        q = q.filter(Subject.id.in_(ids)) if ids else q.filter(Subject.id == -1)
    if department:
        q = q.filter(Subject.department == department.upper())
    if semester:
        q = q.filter(Subject.semester == semester)
    return q.order_by(Subject.department, Subject.semester, Subject.code).all()


@router.post("/subjects", response_model=SubjectOut, status_code=201)
def create_subject(body: SubjectIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if db.query(Subject).filter(Subject.code == body.code).first():
        raise HTTPException(409, f"Subject code {body.code} already exists")
    subject = Subject(**body.model_dump())
    db.add(subject)
    db.commit()
    return subject


@router.put("/subjects/{subject_id}", response_model=SubjectOut)
def update_subject(subject_id: int, body: SubjectIn, _: User = Depends(require_roles("admin")),
                   db: Session = Depends(get_db)):
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(404, "Subject not found")
    clash = db.query(Subject).filter(Subject.code == body.code, Subject.id != subject_id).first()
    if clash:
        raise HTTPException(409, f"Subject code {body.code} already exists")
    for k, v in body.model_dump().items():
        setattr(subject, k, v)
    db.commit()
    return subject


@router.get("/classes")
def list_classes(user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Distinct department/semester/section combinations that have active students
    (for a teacher: only the classes assigned to them)."""
    rows = db.execute(select(Student.department, Student.semester, Student.section, func.count(Student.id))
                      .where(Student.status == "active", Scope(db, user).student_filter())
                      .group_by(Student.department, Student.semester, Student.section)
                      .order_by(Student.department, Student.semester, Student.section)).all()
    return [{"department": d, "semester": s, "section": sec, "students": n} for d, s, sec, n in rows]


# ---------------------------------------------------------------- sessions
def _get_session(db: Session, session_id: int) -> ClassSession:
    cs = db.get(ClassSession, session_id)
    if cs is None:
        raise HTTPException(404, "Session not found")
    return cs


def _check_owner(db: Session, cs: ClassSession, user: User):
    if not Scope(db, user).session_ok(cs):
        raise HTTPException(403, "Only a teacher of this class (or an admin) can change this session")


def create_class_session(db: Session, user: User, subject: Subject, section: str, session_date: date,
                         start_time, topic: str | None) -> ClassSession:
    """Shared by 'New session' and 'Start attendance' from the timetable, so both apply the same rules."""
    if not Scope(db, user).subject_section_ok(subject.id, section):
        raise HTTPException(403, f"{subject.code} section {section} is not assigned to you. "
                                 "Ask an administrator to assign it under Teacher assignments.")
    college_today = today()
    if session_date > college_today:
        raise HTTPException(422, "Session date cannot be in the future")
    if session_date < college_today - timedelta(days=MAX_BACKDATE_DAYS):
        raise HTTPException(422, f"Session date cannot be more than {MAX_BACKDATE_DAYS} days in the past")
    strength = db.scalar(select(func.count(Student.id)).where(
        Student.department == subject.department, Student.semester == subject.semester,
        Student.section == section, Student.status == "active")) or 0
    if strength == 0:
        raise HTTPException(422, f"No active students in {subject.department} semester {subject.semester} "
                                 f"section {section}. Check the section or register students first.")
    duplicate = db.query(ClassSession).filter_by(subject_id=subject.id, section=section,
                                                 session_date=session_date, start_time=start_time).first()
    if duplicate:
        raise HTTPException(409, f"A session for {subject.code} section {section} at this date and time "
                                 f"already exists (id {duplicate.id})")
    cs = ClassSession(subject_id=subject.id, section=section, session_date=session_date,
                      start_time=start_time, topic=topic, faculty_id=user.id, status="active")
    db.add(cs)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A session for this subject, section, date and time already exists")
    db.refresh(cs)
    return cs


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(body: SessionCreate, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    subject = db.get(Subject, body.subject_id)
    if subject is None:
        raise HTTPException(404, "Subject not found")
    cs = create_class_session(db, user, subject, body.section, body.session_date, body.start_time, body.topic)
    return session_out(db, cs)


@router.get("/sessions")
def list_sessions(status: str | None = Query(None, pattern="^(active|closed|cancelled)$"),
                  session_date: date | None = None, subject_id: int | None = None, section: str | None = None,
                  mine: bool = False, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                  user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(ClassSession).where(Scope(db, user).session_filter())
    if status:
        q = q.where(ClassSession.status == status)
    if session_date:
        q = q.where(ClassSession.session_date == session_date)
    if subject_id:
        q = q.where(ClassSession.subject_id == subject_id)
    if section:
        q = q.where(ClassSession.section == section.upper())
    if mine:
        q = q.where(ClassSession.faculty_id == user.id)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(ClassSession.session_date.desc(), ClassSession.start_time.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [session_out(db, cs) for cs in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    cs = _get_session(db, session_id)
    Scope(db, user).require_session(cs)
    return session_out(db, cs)


def _alert_in_background(student_ids: list[int]):
    db = SessionLocal()
    try:
        sms.check_and_alert(db, student_ids)
    finally:
        db.close()


@router.post("/sessions/{session_id}/close", response_model=SessionOut)
def close_session(session_id: int, background: BackgroundTasks, user: User = Depends(require_roles(*STAFF)),
                  db: Session = Depends(get_db)):
    """Finish attendance: every class student without a record is marked absent, then parents of students
    who are now below the threshold are alerted (in the background)."""
    cs = _get_session(db, session_id)
    _check_owner(db, cs, user)
    if cs.status != "active":
        raise HTTPException(409, f"Session is already {cs.status}")
    roster = db.scalars(select(Student.id).where(
        Student.department == cs.subject.department, Student.semester == cs.subject.semester,
        Student.section == cs.section, Student.status == "active")).all()
    marked = set(db.scalars(select(Attendance.student_id).where(Attendance.session_id == cs.id)).all())
    on_leave = leave_service.approved_leave_for(db, [sid for sid in roster if sid not in marked], cs.session_date)
    for student_id in roster:
        if student_id in marked:
            continue
        if student_id in on_leave:  # approved leave certificate covers this date
            rec = Attendance(session_id=cs.id, student_id=student_id, status="excused", method="leave",
                             marked_by=user.id)
            db.add(rec)
            db.flush()
            leave_service.audit(db, rec, None, "excused", "leave", user.id, f"Leave #{on_leave[student_id].id}",
                                "Not present; covered by an approved leave certificate")
        else:
            db.add(Attendance(session_id=cs.id, student_id=student_id, status="absent", method="auto_absent",
                              marked_by=user.id))
    cs.status = "closed"
    cs.closed_at = now()
    db.commit()
    background.add_task(_alert_in_background, list(set(roster) | marked))
    return session_out(db, cs)


@router.post("/sessions/{session_id}/cancel", response_model=SessionOut)
def cancel_session(session_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Cancelled sessions (class did not happen) are ignored in all percentages."""
    cs = _get_session(db, session_id)
    _check_owner(db, cs, user)
    if cs.status != "active":
        raise HTTPException(409, f"Only active sessions can be cancelled (this one is {cs.status})")
    cs.status = "cancelled"
    cs.closed_at = now()
    db.commit()
    return session_out(db, cs)
