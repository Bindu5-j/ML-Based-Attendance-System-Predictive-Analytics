"""Attendance records: manual marking, face-recognition marking, search and CSV export."""
import csv
import io
from datetime import date

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Attendance, ClassSession, FaceEmbedding, Student, Subject, User, now
from ..schemas import AttendanceCreate, AttendanceUpdate, RecognizeIn
from ..scope import Scope
from ..security import STAFF, get_current_user, require_roles
from ..serializers import attendance_out, latest_request_status
from ..services import app_settings
from ..services.leave import audit
from ..services.face_engine import FaceEngineError, decode_image, from_bytes, get_engine, match
from ..services.passive_liveness import LivenessUnavailable, get_engine as get_liveness_engine

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _in_class(student: Student, cs: ClassSession) -> bool:
    return (student.department == cs.subject.department and student.semester == cs.subject.semester
            and student.section == cs.section)


def _active_session(db: Session, session_id: int, user: User) -> ClassSession:
    cs = db.get(ClassSession, session_id)
    if cs is None:
        raise HTTPException(404, "Session not found")
    Scope(db, user).require_session(cs)  # teachers: only sessions of their assigned classes
    if cs.status != "active":
        raise HTTPException(409, f"Session is {cs.status}; attendance can only be marked while it is active")
    return cs


def _mark(db: Session, cs: ClassSession, student: Student, status: str, method: str, user: User,
          confidence: float | None = None) -> Attendance:
    record = Attendance(session_id=cs.id, student_id=student.id, status=status, method=method,
                        confidence=confidence, marked_by=user.id, marked_at=now())
    db.add(record)
    try:
        db.commit()  # the UNIQUE(session_id, student_id) constraint is the final guard against duplicates
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"Attendance for {student.usn} is already recorded in this session")
    db.refresh(record)
    return record


def _liveness_for_box(box: list[int], checks: list[dict]) -> dict | None:
    exact = [check for check in checks if check["box"] == box]
    return exact[0] if len(exact) == 1 else None


# ---------------------------------------------------------------- POST /attendance (manual)
@router.post("", status_code=201)
def mark_attendance(body: AttendanceCreate, user: User = Depends(require_roles(*STAFF)),
                    db: Session = Depends(get_db)):
    if body.student_id is None and not body.usn:
        raise HTTPException(422, "Give either student_id or usn")
    cs = _active_session(db, body.session_id, user)
    student = db.get(Student, body.student_id) if body.student_id else \
        db.query(Student).filter(Student.usn == body.usn.strip().upper()).first()
    if student is None:
        raise HTTPException(404, "Student not found - unknown students cannot be marked")
    if student.status != "active":
        raise HTTPException(422, f"{student.usn} is inactive")
    if not _in_class(student, cs):
        raise HTTPException(422, f"{student.usn} is not in {cs.subject.department} semester {cs.subject.semester} "
                                 f"section {cs.section}")
    existing = db.query(Attendance).filter_by(session_id=cs.id, student_id=student.id).first()
    if existing:
        raise HTTPException(409, f"Attendance for {student.usn} is already recorded ({existing.status})")
    return attendance_out(_mark(db, cs, student, body.status, "manual", user))


@router.patch("/{attendance_id}")
def correct_attendance(attendance_id: int, body: AttendanceUpdate, user: User = Depends(require_roles(*STAFF)),
                       db: Session = Depends(get_db)):
    record = db.get(Attendance, attendance_id)
    if record is None:
        raise HTTPException(404, "Attendance record not found")
    if not Scope(db, user).session_ok(record.session):
        raise HTTPException(403, "Only the class's teacher or an admin can correct this record")
    if record.session.status == "cancelled":
        raise HTTPException(409, "Session was cancelled")
    if record.status != body.status:
        audit(db, record, record.status, body.status, "manual_correction", user.id, f"Session #{record.session_id}")
    record.status, record.method, record.marked_by, record.marked_at = body.status, "manual", user.id, now()
    db.commit()
    return attendance_out(record)


# ---------------------------------------------------------------- POST /attendance/recognize (webcam)
@router.post("/recognize")
def recognize(body: RecognizeIn, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    cs = _active_session(db, body.session_id, user)
    engine = get_engine()
    liveness = get_liveness_engine()
    cfg = app_settings.typed(db)
    try:
        engine.require()
        liveness.require()
        frames = [decode_image(frame) for frame in body.frames]
        checks = liveness.verify(frames, engine, min_face_size=cfg["min_face_size"])
    except FaceEngineError as e:
        code = 503 if "not available" in str(e) else 422
        raise HTTPException(code, str(e))
    except LivenessUnavailable as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    live_boxes = {
        tuple(check["box"]) for check in checks if check["verdict"] == "live"
    }
    img = frames[-1]
    faces = engine.analyze(img, min_face_size=cfg["min_face_size"], allowed_boxes=live_boxes)

    roster = db.scalars(select(Student).where(
        Student.department == cs.subject.department, Student.semester == cs.subject.semester,
        Student.section == cs.section, Student.status == "active")).all()
    by_id = {s.id: s for s in roster}
    gallery: dict[int, list] = {}
    if by_id:
        for sid, blob in db.execute(select(FaceEmbedding.student_id, FaceEmbedding.embedding)
                                    .where(FaceEmbedding.student_id.in_(list(by_id)))).all():
            gallery.setdefault(sid, []).append(from_bytes(blob))
    gallery_np = {sid: np.vstack(v) for sid, v in gallery.items()}

    results, matched_this_frame = [], set()
    for face in faces:
        out = {"box": face["box"], "status": None, "message": None, "student": None, "score": None}
        check = _liveness_for_box(face["box"], checks)
        if check is None or check["verdict"] == "uncertain":
            out.update(status="liveness_uncertain", message="Liveness could not be verified - not marked")
        elif check["verdict"] == "spoof":
            out.update(status="spoof", message="Presentation attack suspected - not marked")
        elif check["verdict"] == "low_quality":
            out.update(status="low_quality", message=check["reason"])
        elif face["problem"]:
            out.update(status="low_quality", message=face["problem"])
        else:
            m = match(face["embedding"], gallery_np, cfg["recognition_threshold"], cfg["recognition_margin"])
            out["score"] = None if m["score"] is None else round(m["score"], 3)
            sid = m["student_id"]
            if sid is None:
                out.update(status="ambiguous" if m["reason"].startswith("Ambiguous") else "unknown",
                           message=m["reason"])
            elif sid in matched_this_frame:
                out.update(status="unknown", message="Same student matched twice in one frame - ignored")
            else:
                matched_this_frame.add(sid)
                s = by_id[sid]
                out["student"] = {"id": s.id, "usn": s.usn, "full_name": s.full_name}
                existing = db.query(Attendance).filter_by(session_id=cs.id, student_id=sid).first()
                if existing:
                    out.update(status="already_marked", message=f"{s.full_name} already marked {existing.status}")
                else:
                    try:
                        _mark(db, cs, s, "present", "face", user, confidence=m["score"])
                        out.update(status="marked", message=f"{s.full_name} marked present")
                    except HTTPException:
                        out.update(status="already_marked", message=f"{s.full_name} already marked")
        results.append(out)

    h, w = img.shape[:2]
    message = None
    if not faces:
        message = "No face detected - face the camera with good lighting"
    elif any(r["status"] in ("spoof", "liveness_uncertain") for r in results):
        message = "Liveness was not verified for every face"
    elif not gallery_np:
        message = "No students in this class have enrolled faces yet"
    return {"session_id": cs.id, "frame": {"width": w, "height": h}, "faces": results, "message": message,
            "marked_count": sum(1 for r in results if r["status"] == "marked")}


# ---------------------------------------------------------------- GET /attendance
def _filtered(db: Session, user: User, session_id, student_id, usn, date_, date_from, date_to, department, semester, section,
              subject_id, status):
    q = (select(Attendance).join(ClassSession, ClassSession.id == Attendance.session_id)
         .join(Student, Student.id == Attendance.student_id).join(Subject, Subject.id == ClassSession.subject_id))
    if user.role == "student":  # students only ever see their own records
        q = q.where(Attendance.student_id == user.student_id)
    else:
        q = q.where(Scope(db, user).session_filter())  # teachers: only their classes (admin: everything)
        if student_id:
            q = q.where(Attendance.student_id == student_id)
        if usn:
            q = q.where(Student.usn == usn.strip().upper())
        if department:
            q = q.where(Student.department == department.upper())
        if semester:
            q = q.where(Student.semester == semester)
        if section:
            q = q.where(Student.section == section.upper())
    if session_id:
        q = q.where(Attendance.session_id == session_id)
    if date_:
        q = q.where(ClassSession.session_date == date_)
    if date_from:
        q = q.where(ClassSession.session_date >= date_from)
    if date_to:
        q = q.where(ClassSession.session_date <= date_to)
    if subject_id:
        q = q.where(ClassSession.subject_id == subject_id)
    if status:
        q = q.where(Attendance.status == status)
    return q.where(ClassSession.status != "cancelled")


def _filter_params(session_id: int | None = Query(None, gt=0), student_id: int | None = Query(None, gt=0),
                   usn: str | None = Query(None, max_length=20), date: date | None = None,
                   date_from: date | None = None, date_to: date | None = None,
                   department: str | None = Query(None, max_length=20), semester: int | None = Query(None, ge=1, le=8),
                   section: str | None = Query(None, max_length=5), subject_id: int | None = Query(None, gt=0),
                   status: str | None = Query(None, pattern="^(present|absent|excused)$")):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    return dict(session_id=session_id, student_id=student_id, usn=usn, date_=date, date_from=date_from,
                date_to=date_to, department=department, semester=semester, section=section,
                subject_id=subject_id, status=status)


@router.get("")
def list_attendance(filters: dict = Depends(_filter_params), page: int = Query(1, ge=1),
                    page_size: int = Query(50, ge=1, le=500), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    q = _filtered(db, user, **filters)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(ClassSession.session_date.desc(), ClassSession.start_time.desc(), Student.usn)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    req = latest_request_status(db, [r.id for r in rows])
    return {"items": [attendance_out(r, req.get(r.id)) for r in rows], "total": total, "page": page,
            "page_size": page_size}


def _csv_safe(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@router.get("/export.csv")
def export_csv(filters: dict = Depends(_filter_params), user: User = Depends(require_roles(*STAFF)),
               db: Session = Depends(get_db)):
    rows = db.scalars(_filtered(db, user, **filters).order_by(ClassSession.session_date, ClassSession.start_time,
                                                          Student.usn).limit(50000)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "time", "subject_code", "subject", "usn", "name", "department", "semester", "section",
                "status", "method", "confidence", "marked_at"])
    for a in rows:
        o = attendance_out(a)
        w.writerow([_csv_safe(o[k]) for k in ("session_date", "start_time", "subject_code", "subject_name", "usn",
                                              "student_name", "department", "semester", "section", "status",
                                              "method", "confidence", "marked_at")])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=attendance_report.csv"})
