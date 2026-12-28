"""Turn database rows into API response dictionaries."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import AbsenceRequest, Attendance, ClassSession, FaceEmbedding, Student, User


def student_out(db: Session, s: Student, face_count: int | None = None) -> dict:
    if face_count is None:
        face_count = db.scalar(select(func.count(FaceEmbedding.id)).where(FaceEmbedding.student_id == s.id)) or 0
    return {
        "id": s.id, "usn": s.usn, "full_name": s.full_name, "department": s.department, "semester": s.semester,
        "section": s.section, "email": s.email, "parent_name": s.parent_name, "parent_phone": s.parent_phone,
        "status": s.status, "face_consent": s.face_consent, "face_samples": face_count, "created_at": s.created_at,
    }


def class_strength(db: Session, cs: ClassSession) -> int:
    return db.scalar(select(func.count(Student.id)).where(
        Student.department == cs.subject.department, Student.semester == cs.subject.semester,
        Student.section == cs.section, Student.status == "active")) or 0


def session_out(db: Session, cs: ClassSession) -> dict:
    counts = dict(db.execute(select(Attendance.status, func.count(Attendance.id))
                             .where(Attendance.session_id == cs.id).group_by(Attendance.status)).all())
    return {
        "id": cs.id, "subject_id": cs.subject_id, "subject_code": cs.subject.code, "subject_name": cs.subject.name,
        "department": cs.subject.department, "semester": cs.subject.semester, "section": cs.section,
        "session_date": cs.session_date, "start_time": cs.start_time, "topic": cs.topic,
        "faculty_id": cs.faculty_id, "faculty_name": cs.faculty.full_name if cs.faculty else "",
        "status": cs.status, "created_at": cs.created_at, "closed_at": cs.closed_at,
        "class_strength": class_strength(db, cs),
        "present_count": counts.get("present", 0), "absent_count": counts.get("absent", 0),
        "excused_count": counts.get("excused", 0),
    }


def attendance_out(a: Attendance, request_status: str | None = None) -> dict:
    cs, st = a.session, a.student
    return {
        "id": a.id, "session_id": cs.id, "session_date": cs.session_date, "start_time": cs.start_time,
        "session_status": cs.status, "subject_code": cs.subject.code, "subject_name": cs.subject.name,
        "faculty_name": cs.faculty.full_name if cs.faculty else None,
        "topic": cs.topic,
        "student_id": st.id, "usn": st.usn, "student_name": st.full_name, "department": st.department,
        "semester": st.semester, "section": st.section, "status": a.status, "method": a.method,
        "confidence": None if a.confidence is None else round(a.confidence, 3), "marked_at": a.marked_at,
        "absence_request_status": request_status,
    }


def absence_out(db: Session, r: AbsenceRequest) -> dict:
    a = r.attendance
    reviewer = db.get(User, r.reviewer_id) if r.reviewer_id else None
    return {
        "id": r.id, "attendance_id": r.attendance_id, "student_id": r.student_id, "usn": r.student.usn,
        "student_name": r.student.full_name, "subject_code": a.session.subject.code,
        "subject_name": a.session.subject.name, "session_date": a.session.session_date, "reason": r.reason,
        "has_attachment": bool(r.attachment_path), "attachment_name": r.attachment_name, "status": r.status,
        "review_note": r.review_note, "reviewer_name": reviewer.full_name if reviewer else None,
        "created_at": r.created_at, "reviewed_at": r.reviewed_at,
    }


def latest_request_status(db: Session, attendance_ids: list[int]) -> dict[int, str]:
    """attendance_id -> status of its most recent absence request."""
    if not attendance_ids:
        return {}
    rows = db.execute(select(AbsenceRequest.attendance_id, AbsenceRequest.status, AbsenceRequest.id)
                      .where(AbsenceRequest.attendance_id.in_(attendance_ids))
                      .order_by(AbsenceRequest.id)).all()
    return {att_id: status for att_id, status, _ in rows}
