"""Absence reasons: students submit (Android app), faculty review (website)."""
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AbsenceRequest, Attendance, ClassSession, User, now
from ..schemas import ReviewIn
from ..scope import Scope
from ..security import STAFF, get_current_user, require_roles
from ..serializers import absence_out
from ..services.leave import audit

router = APIRouter(prefix="/absence-requests", tags=["absence requests"])

ALLOWED = {  # magic bytes -> (extension, content type)
    b"\xff\xd8\xff": (".jpg", "image/jpeg"),
    b"\x89PNG\r\n\x1a\n": (".png", "image/png"),
    b"%PDF-": (".pdf", "application/pdf"),
}


def _detect_type(head: bytes):
    for magic, info in ALLOWED.items():
        if head.startswith(magic):
            return info
    return None


@router.post("", status_code=201)
async def submit_request(attendance_id: int = Form(..., gt=0), reason: str = Form(..., min_length=10, max_length=1000),
                         attachment: UploadFile | None = File(None), user: User = Depends(require_roles("student")),
                         db: Session = Depends(get_db)):
    record = db.get(Attendance, attendance_id)
    if record is None or record.student_id != user.student_id:
        raise HTTPException(404, "Attendance record not found")
    if record.status != "absent":
        raise HTTPException(409, f"You were marked {record.status} for this class - no reason needed")
    if record.session.status != "closed":
        raise HTTPException(409, "You can submit a reason after the session has been closed")
    open_req = db.query(AbsenceRequest).filter(AbsenceRequest.attendance_id == record.id,
                                               AbsenceRequest.status.in_(("pending", "approved"))).first()
    if open_req:
        raise HTTPException(409, f"A reason for this class is already {open_req.status}")

    path = name = ctype = None
    if attachment is not None and attachment.filename:
        data = await attachment.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
        if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"Attachment is larger than {settings.MAX_UPLOAD_MB} MB")
        if not data:
            raise HTTPException(422, "Attachment is empty")
        info = _detect_type(data[:8])
        if info is None:
            raise HTTPException(415, "Only JPG, PNG or PDF files are allowed")
        ext, ctype = info
        folder = settings.UPLOAD_DIR / "absence"
        folder.mkdir(parents=True, exist_ok=True)
        stored = folder / f"{uuid.uuid4().hex}{ext}"  # never use the user's file name on disk
        stored.write_bytes(data)
        path = str(stored.relative_to(settings.UPLOAD_DIR))
        name = (attachment.filename or "attachment")[-100:]

    req = AbsenceRequest(attendance_id=record.id, student_id=record.student_id, reason=reason.strip(),
                         attachment_path=path, attachment_name=name, attachment_type=ctype)
    db.add(req)
    db.commit()
    db.refresh(req)
    return absence_out(db, req)


@router.get("")
def list_requests(status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
                  page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(AbsenceRequest)
    if user.role == "student":
        q = q.where(AbsenceRequest.student_id == user.student_id)
    elif user.role == "faculty":  # teachers: only reasons for classes they teach
        q = (q.join(Attendance, Attendance.id == AbsenceRequest.attendance_id)
             .join(ClassSession, ClassSession.id == Attendance.session_id)
             .where(Scope(db, user).session_filter()))
    if status:
        q = q.where(AbsenceRequest.status == status)
    rows = db.scalars(q.order_by(AbsenceRequest.created_at.desc(), AbsenceRequest.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [absence_out(db, r) for r in rows], "page": page, "page_size": page_size}


@router.get("/{request_id}/attachment")
def get_attachment(request_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.get(AbsenceRequest, request_id)
    if req is None or (user.role == "student" and req.student_id != user.student_id) or \
            (user.role == "faculty" and not Scope(db, user).session_ok(req.attendance.session)):
        raise HTTPException(404, "Request not found")
    if not req.attachment_path:
        raise HTTPException(404, "No attachment")
    full = (settings.UPLOAD_DIR / req.attachment_path).resolve()
    if settings.UPLOAD_DIR.resolve() not in full.parents or not full.exists():
        raise HTTPException(404, "Attachment file missing")
    return FileResponse(full, media_type=req.attachment_type, filename=req.attachment_name)


@router.post("/{request_id}/review")
def review_request(request_id: int, body: ReviewIn, user: User = Depends(require_roles(*STAFF)),
                   db: Session = Depends(get_db)):
    req = db.get(AbsenceRequest, request_id)
    if req is None or not Scope(db, user).session_ok(req.attendance.session):
        raise HTTPException(404, "Request not found")
    if req.status != "pending":
        raise HTTPException(409, f"Request was already {req.status}")
    if body.decision == "rejected" and not (body.note and body.note.strip()):
        raise HTTPException(422, "Give a short note explaining the rejection")
    req.status, req.review_note, req.reviewer_id, req.reviewed_at = body.decision, body.note, user.id, now()
    if body.decision == "approved":
        if req.attendance.status != "excused":
            audit(db, req.attendance, req.attendance.status, "excused", "absence_request", user.id,
                  f"Absence reason #{req.id}", body.note)
        req.attendance.status = "excused"
        req.attendance.method = "excused"
    db.commit()
    return absence_out(db, req)
