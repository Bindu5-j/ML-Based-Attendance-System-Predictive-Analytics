"""Leave certificates: students upload (Android app), the system analyses, the admin/HOD reviews,
approved leave excuses every covered class. Also the attendance change log (audit)."""
import hashlib
import json
import logging
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal, get_db
from ..models import AttendanceAudit, ClassSession, LeaveRequest, Student, User, now, today
from ..scope import Scope
from ..security import STAFF, get_current_user, require_roles
from ..services import app_settings
from ..services import certificate as cert
from ..services import leave as leave_service

router = APIRouter(tags=["leave certificates"])
log = logging.getLogger("leave")

TYPES = {b"%PDF-": ("pdf", ".pdf", "application/pdf"), b"\xff\xd8\xff": ("jpg", ".jpg", "image/jpeg"),
         b"\x89PNG\r\n\x1a\n": ("png", ".png", "image/png")}
PROCESSING_TEXT = {"pending": "Being checked", "done": "Checked", "failed": "Check failed"}


def _kind(head: bytes):
    return next((v for magic, v in TYPES.items() if head.startswith(magic)), None)


# ---------------------------------------------------------------- analysis (runs after the upload request returns)
def run_analysis(leave_id: int) -> None:
    db = SessionLocal()
    try:
        lv = db.get(LeaveRequest, leave_id)
        if lv is None:
            return
        data = (settings.UPLOAD_DIR / lv.file_path).read_bytes()
        kind = _kind(data[:8])[0]
        dups = db.query(LeaveRequest).filter(LeaveRequest.file_sha256 == lv.file_sha256, LeaveRequest.id != lv.id).all()
        result = cert.analyse(data, kind, lv.student.usn, lv.student.full_name, lv.start_date, lv.end_date, today(),
                              [{"id": d.id, "usn": d.student.usn, "same_student": d.student_id == lv.student_id}
                               for d in dups])
        lv.verdict = result["verdict"]
        lv.extracted_json = json.dumps({**result["details"], "missing": result["missing"]}, default=str)
        lv.indicators_json = json.dumps(result["indicators"])
        lv.ocr_text = result["text"]
        if kind == "jpg":
            ela = cert.error_level_image(data)
            if ela:
                path = settings.UPLOAD_DIR / "leave" / f"{uuid.uuid4().hex}_ela.png"
                path.write_bytes(ela)
                lv.ela_path = str(path.relative_to(settings.UPLOAD_DIR))
        lv.analysis_status = "done"
        db.commit()
    except Exception:  # never lose the request because the analysis broke
        log.exception("Certificate analysis failed for leave %s", leave_id)
        db.rollback()
        lv = db.get(LeaveRequest, leave_id)
        if lv:
            lv.analysis_status, lv.verdict = "failed", "inconclusive"
            lv.extracted_json = json.dumps({"missing": ["The automatic check failed; verify the certificate manually."]})
            lv.indicators_json = "[]"
            db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------- output shapes
def _student_view(db: Session, lv: LeaveRequest) -> dict:
    """What the student sees: status and correction - not the warning signs (they would help forgers)."""
    covered = leave_service.covered_classes(db, lv.student, lv.start_date, lv.end_date, today())
    if lv.status == "pending":
        stage = "Being checked" if lv.analysis_status == "pending" else "Waiting for review"
    else:
        stage = "Approved" if lv.status == "approved" else "Rejected"
    return {"id": lv.id, "start_date": lv.start_date, "end_date": lv.end_date, "days": covered["days"],
            "reason": lv.reason, "file_name": lv.file_name, "status": lv.status, "stage": stage,
            "classes_covered": covered["summary"]["total"],
            "classes_to_excuse": covered["summary"]["to_excuse"] if lv.status == "pending" else None,
            "corrected_count": lv.corrected_count, "review_note": lv.review_note,
            "created_at": lv.created_at, "reviewed_at": lv.reviewed_at}


def _staff_row(lv: LeaveRequest, reviewer: User | None = None) -> dict:
    return {"id": lv.id, "student_id": lv.student_id, "usn": lv.student.usn, "student_name": lv.student.full_name,
            "class": f"{lv.student.department} {lv.student.semester}{lv.student.section}",
            "start_date": lv.start_date, "end_date": lv.end_date, "days": (lv.end_date - lv.start_date).days + 1,
            "status": lv.status, "analysis_status": lv.analysis_status, "verdict": lv.verdict,
            "verdict_text": cert.VERDICT_TEXT.get(lv.verdict) if lv.verdict else PROCESSING_TEXT[lv.analysis_status],
            "indicator_count": len(json.loads(lv.indicators_json or "[]")),
            "corrected_count": lv.corrected_count, "created_at": lv.created_at, "reviewed_at": lv.reviewed_at,
            "reviewer_name": reviewer.full_name if reviewer else None}


def _audit_out(a: AttendanceAudit) -> dict:
    return {"id": a.id, "attendance_id": a.attendance_id, "session_id": a.session_id,
            "session_date": a.session.session_date, "start_time": a.session.start_time,
            "subject_code": a.session.subject.code, "student_id": a.student_id, "usn": a.student.usn,
            "student_name": a.student.full_name, "old_status": a.old_status, "new_status": a.new_status,
            "source": a.source, "reference": a.reference, "note": a.note,
            "changed_by": a.user.full_name if a.user else "System", "created_at": a.created_at}


def _get_for(db: Session, leave_id: int, user: User) -> LeaveRequest:
    lv = db.get(LeaveRequest, leave_id)
    if lv is None:
        raise HTTPException(404, "Leave request not found")
    if user.role == "student":
        if lv.student_id != user.student_id:
            raise HTTPException(404, "Leave request not found")
    elif not Scope(db, user).student_ok(lv.student):
        raise HTTPException(404, "Leave request not found")
    return lv


# ---------------------------------------------------------------- student: submit and follow up
@router.post("/leaves", status_code=201)
async def submit_leave(background: BackgroundTasks, start_date: date = Form(...), end_date: date = Form(...),
                       reason: str = Form(..., min_length=10, max_length=1000), certificate: UploadFile = File(...),
                       user: User = Depends(require_roles("student")), db: Session = Depends(get_db)):
    student = db.get(Student, user.student_id)
    cfg = app_settings.typed(db)
    day = today()
    if end_date < start_date:
        raise HTTPException(422, "The leave cannot end before it starts")
    if (end_date - start_date).days + 1 > cfg["leave_max_days"]:
        raise HTTPException(422, f"One certificate can cover at most {cfg['leave_max_days']} days")
    if start_date > day + timedelta(days=30):
        raise HTTPException(422, "The leave cannot start more than 30 days from today")
    if end_date < day - timedelta(days=cfg["leave_deadline_days"]):
        raise HTTPException(422, f"Certificates must be submitted within {cfg['leave_deadline_days']} days after the "
                                 "leave ends. Contact your class advisor.")
    overlap = db.query(LeaveRequest).filter(
        LeaveRequest.student_id == student.id, LeaveRequest.status.in_(("pending", "approved")),
        LeaveRequest.start_date <= end_date, LeaveRequest.end_date >= start_date).first()
    if overlap:
        raise HTTPException(409, f"Your leave #{overlap.id} ({overlap.start_date:%d %b} – {overlap.end_date:%d %b}) "
                                 f"already covers some of these dates and is {overlap.status}")
    data = await certificate.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"The certificate is larger than {settings.MAX_UPLOAD_MB} MB")
    info = _kind(data[:8])
    if info is None:
        raise HTTPException(415, "Upload the certificate as a photo (JPG/PNG) or a PDF")
    _, ext, ctype = info
    folder = settings.UPLOAD_DIR / "leave"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)
    lv = LeaveRequest(student_id=student.id, start_date=start_date, end_date=end_date, reason=reason.strip(),
                      file_path=str(path.relative_to(settings.UPLOAD_DIR)),
                      file_name=(certificate.filename or "certificate" + ext)[-200:], file_type=ctype,
                      file_sha256=hashlib.sha256(data).hexdigest(), analysis_status="pending", status="pending")
    db.add(lv)
    db.commit()
    db.refresh(lv)
    background.add_task(run_analysis, lv.id)  # OCR can take a few seconds - do it after replying
    return _student_view(db, lv)


@router.get("/leaves")
def list_leaves(status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
                verdict: str | None = Query(None, pattern="^(indicators_found|none_found|inconclusive)$"),
                page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(LeaveRequest).join(Student, Student.id == LeaveRequest.student_id)
    if user.role == "student":
        q = q.where(LeaveRequest.student_id == user.student_id)
    else:
        q = q.where(Scope(db, user).student_filter())
    if status:
        q = q.where(LeaveRequest.status == status)
    if verdict and user.role != "student":
        q = q.where(LeaveRequest.verdict == verdict)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    if user.role == "student":
        items = [_student_view(db, lv) for lv in rows]
    else:
        reviewers = {u.id: u for u in db.query(User).filter(User.id.in_([lv.reviewer_id for lv in rows if lv.reviewer_id] or [-1]))}
        items = [_staff_row(lv, reviewers.get(lv.reviewer_id)) for lv in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/leaves/{leave_id}")
def leave_detail(leave_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lv = _get_for(db, leave_id, user)
    if user.role == "student":
        return _student_view(db, lv)
    extracted = json.loads(lv.extracted_json or "{}")
    covered = leave_service.covered_classes(db, lv.student, lv.start_date, lv.end_date, today())
    history = db.scalars(select(AttendanceAudit).where(AttendanceAudit.reference == f"Leave #{lv.id}")
                         .order_by(AttendanceAudit.created_at, AttendanceAudit.id)).all()
    reviewer = db.get(User, lv.reviewer_id) if lv.reviewer_id else None
    return {
        **_staff_row(lv, reviewer), "reason": lv.reason, "file_name": lv.file_name, "file_type": lv.file_type,
        "review_note": lv.review_note, "verified_manually": lv.verified_manually,
        "extracted": extracted, "indicators": json.loads(lv.indicators_json or "[]"),
        "missing": extracted.get("missing", []), "has_error_level_view": bool(lv.ela_path),
        "ocr_text": lv.ocr_text, "ocr_status": cert.ocr_status(), "covered": covered,
        "history": [_audit_out(a) for a in history],
        "can_review": user.role == "admin" and lv.status == "pending" and lv.analysis_status != "pending",
        "disclaimer": "Automated checks can miss skilled forgeries and can raise false alarms. 'No indicators "
                      "detected' does not prove that a certificate is genuine. Verify with the issuer when in doubt.",
    }


@router.get("/leaves/{leave_id}/certificate")
def leave_certificate(leave_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lv = _get_for(db, leave_id, user)
    full = (settings.UPLOAD_DIR / lv.file_path).resolve()
    if settings.UPLOAD_DIR.resolve() not in full.parents or not full.exists():
        raise HTTPException(404, "Certificate file missing")
    return FileResponse(full, media_type=lv.file_type, filename=lv.file_name)


@router.get("/leaves/{leave_id}/error-level")
def leave_error_level(leave_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    lv = _get_for(db, leave_id, user)
    if not lv.ela_path:
        raise HTTPException(404, "No error-level view for this file (only made for JPEG photos)")
    full = (settings.UPLOAD_DIR / lv.ela_path).resolve()
    if settings.UPLOAD_DIR.resolve() not in full.parents or not full.exists():
        raise HTTPException(404, "Error-level view missing")
    return Response(full.read_bytes(), media_type="image/png")


@router.post("/leaves/{leave_id}/reanalyse")
def reanalyse(leave_id: int, background: BackgroundTasks, _: User = Depends(require_roles("admin")),
              db: Session = Depends(get_db)):
    lv = db.get(LeaveRequest, leave_id)
    if lv is None:
        raise HTTPException(404, "Leave request not found")
    if lv.status != "pending":
        raise HTTPException(409, f"Leave is already {lv.status}")
    lv.analysis_status = "pending"
    db.commit()
    background.add_task(run_analysis, lv.id)
    return {"message": "The certificate is being checked again."}


class ReviewIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str | None = Field(default=None, max_length=500)
    verified: bool = False


@router.post("/leaves/{leave_id}/review")
def review_leave(leave_id: int, body: ReviewIn, user: User = Depends(require_roles("admin")),
                 db: Session = Depends(get_db)):
    lv = db.get(LeaveRequest, leave_id)
    if lv is None:
        raise HTTPException(404, "Leave request not found")
    if lv.status != "pending":
        raise HTTPException(409, f"Leave is already {lv.status}")
    if lv.analysis_status == "pending":
        raise HTTPException(409, "The certificate is still being checked. Try again in a moment.")
    note = (body.note or "").strip()
    if body.decision == "rejected" and len(note) < 5:
        raise HTTPException(422, "Give a short reason for the rejection")
    if body.decision == "approved" and lv.verdict != "none_found":
        # suspicious or inconclusive certificates are never accepted silently
        if not body.verified or len(note) < 5:
            raise HTTPException(422, "This certificate was flagged or could not be checked fully. Tick 'I have "
                                     "verified this certificate' and note how you verified it (e.g. called the hospital).")
    lv.status, lv.review_note, lv.reviewer_id, lv.reviewed_at = body.decision, note or None, user.id, now()
    lv.verified_manually = body.decision == "approved" and body.verified
    if body.decision == "approved":
        lv.corrected_count = leave_service.apply_leave(db, lv, user.id)
    db.commit()
    return {"id": lv.id, "status": lv.status, "corrected_count": lv.corrected_count,
            "message": (f"Approved. {lv.corrected_count} absence(s) changed to excused."
                        if body.decision == "approved" else "Rejected. The student sees your note in the app.")}


# ---------------------------------------------------------------- attendance change log
@router.get("/attendance-audit")
def attendance_audit(student_id: int | None = Query(None, gt=0), session_id: int | None = Query(None, gt=0),
                     source: str | None = Query(None, pattern="^(manual_correction|absence_request|leave)$"),
                     page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                     user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(AttendanceAudit).join(ClassSession, ClassSession.id == AttendanceAudit.session_id) \
        .where(Scope(db, user).session_filter())
    if student_id:
        q = q.where(AttendanceAudit.student_id == student_id)
    if session_id:
        q = q.where(AttendanceAudit.session_id == session_id)
    if source:
        q = q.where(AttendanceAudit.source == source)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(AttendanceAudit.created_at.desc(), AttendanceAudit.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_audit_out(a) for a in rows], "total": total, "page": page, "page_size": page_size}
