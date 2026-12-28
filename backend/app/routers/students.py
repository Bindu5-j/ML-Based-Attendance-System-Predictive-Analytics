"""Student registration, management and face enrolment."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Attendance, FaceEmbedding, Student, User
from ..schemas import FaceEnrollIn, ResetPasswordIn, StudentCreate, StudentUpdate
from ..scope import Scope
from ..security import STAFF, hash_password, require_roles, validate_new_password
from ..serializers import student_out
from ..services import app_settings
from ..services.face_engine import FaceEngineError, decode_image, get_engine, to_bytes

router = APIRouter(prefix="/students", tags=["students"])


def _get(db: Session, student_id: int, user: User | None = None) -> Student:
    s = db.get(Student, student_id)
    if s is None:
        raise HTTPException(404, "Student not found")
    if user is not None:
        Scope(db, user).require_student(s)  # teachers: only students of their assigned classes
    return s


@router.get("")
def list_students(search: str | None = Query(None, max_length=60), department: str | None = None,
                  semester: int | None = Query(None, ge=1, le=8), section: str | None = None,
                  status: str | None = Query(None, pattern="^(active|inactive)$"),
                  page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                  user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(Student).where(Scope(db, user).student_filter())
    if search:
        like = f"%{search.strip()}%"
        q = q.where(or_(Student.usn.ilike(like), Student.full_name.ilike(like)))
    if department:
        q = q.where(Student.department == department.upper())
    if semester:
        q = q.where(Student.semester == semester)
    if section:
        q = q.where(Student.section == section.upper())
    if status:
        q = q.where(Student.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    students = db.scalars(q.order_by(Student.usn).offset((page - 1) * page_size).limit(page_size)).all()
    counts = dict(db.execute(select(FaceEmbedding.student_id, func.count(FaceEmbedding.id))
                             .where(FaceEmbedding.student_id.in_([s.id for s in students]))
                             .group_by(FaceEmbedding.student_id)).all()) if students else {}
    return {"items": [student_out(db, s, counts.get(s.id, 0)) for s in students],
            "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=201)
def create_student(body: StudentCreate, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    validate_new_password(body.initial_password)
    if db.query(Student).filter(Student.usn == body.usn).first() or \
            db.query(User).filter(User.username == body.usn).first():
        raise HTTPException(409, f"A student with USN {body.usn} is already registered")
    data = body.model_dump(exclude={"initial_password", "usn"})
    student = Student(usn=body.usn, **data)
    db.add(student)
    try:
        db.flush()
        db.add(User(username=body.usn, full_name=body.full_name, role="student", student_id=student.id,
                    password_hash=hash_password(body.initial_password), must_change_password=True))
        db.commit()
    except IntegrityError:  # two people registering the same USN at the same moment
        db.rollback()
        raise HTTPException(409, f"A student with USN {body.usn} is already registered")
    db.refresh(student)
    return student_out(db, student, 0)


@router.get("/{student_id}")
def get_student(student_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    return student_out(db, _get(db, student_id, user))


@router.put("/{student_id}")
def update_student(student_id: int, body: StudentUpdate, _: User = Depends(require_roles("admin")),
                   db: Session = Depends(get_db)):
    s = _get(db, student_id)
    for key, value in body.model_dump().items():
        setattr(s, key, value)
    if s.user:
        s.user.full_name = s.full_name
        s.user.is_active = s.status == "active"
    if not body.face_consent:  # consent withdrawn -> face data must go
        db.query(FaceEmbedding).filter(FaceEmbedding.student_id == s.id).delete()
    db.commit()
    return student_out(db, s)


@router.delete("/{student_id}")
def delete_student(student_id: int, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    s = _get(db, student_id)
    if db.query(Attendance.id).filter(Attendance.student_id == s.id).first():
        raise HTTPException(409, "This student has attendance records. Set the status to 'inactive' instead "
                                 "of deleting, so the history is kept.")
    db.delete(s)
    db.commit()
    return {"message": f"Student {s.usn} deleted"}


@router.post("/{student_id}/reset-password")
def reset_student_password(student_id: int, body: ResetPasswordIn, _: User = Depends(require_roles("admin")),
                           db: Session = Depends(get_db)):
    s = _get(db, student_id)
    new_password = body.new_password
    validate_new_password(new_password)
    if s.user is None:
        raise HTTPException(404, "Student has no app account")
    s.user.password_hash = hash_password(new_password)
    s.user.must_change_password = True
    db.commit()
    return {"message": "Password reset. The student must change it at next login."}


# ---------------------------------------------------------------- face enrolment
@router.get("/{student_id}/face")
def face_status(student_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    s = _get(db, student_id, user)
    count = db.query(FaceEmbedding).filter(FaceEmbedding.student_id == s.id).count()
    return {"student_id": s.id, "face_samples": count, "face_consent": s.face_consent}


@router.post("/{student_id}/face")
def enroll_face(student_id: int, body: FaceEnrollIn, user: User = Depends(require_roles(*STAFF)),
                db: Session = Depends(get_db)):
    s = _get(db, student_id, user)
    if not s.face_consent:
        raise HTTPException(400, "Record the student's consent for face data before enrolling (edit the student "
                                 "and tick 'face consent').")
    if s.status != "active":
        raise HTTPException(400, "Student is inactive")
    engine = get_engine()
    try:
        engine.require()
    except FaceEngineError as e:
        raise HTTPException(503, str(e))
    min_face = app_settings.get_int(db, "min_face_size")

    accepted, rejected = [], []
    for i, image in enumerate(body.images, start=1):
        try:
            faces = engine.analyze(decode_image(image), min_face_size=min_face, check_blur=True)
        except FaceEngineError as e:
            rejected.append({"image": i, "reason": str(e)})
            continue
        if len(faces) == 0:
            rejected.append({"image": i, "reason": "No face detected"})
        elif len(faces) > 1:
            rejected.append({"image": i, "reason": "More than one face - only the student should be in frame"})
        elif faces[0]["problem"]:
            rejected.append({"image": i, "reason": faces[0]["problem"]})
        else:
            accepted.append(faces[0]["embedding"])

    if len(accepted) < 3:
        raise HTTPException(422, {"message": f"Only {len(accepted)} usable image(s); at least 3 are needed.",
                                  "rejected": rejected})
    # replace any previous enrolment
    db.query(FaceEmbedding).filter(FaceEmbedding.student_id == s.id).delete()
    for emb in accepted:
        db.add(FaceEmbedding(student_id=s.id, embedding=to_bytes(emb), model_name=engine.model_name))
    db.commit()
    return {"student_id": s.id, "face_samples": len(accepted), "rejected": rejected,
            "message": f"Enrolled {len(accepted)} face sample(s) for {s.usn}"}


@router.delete("/{student_id}/face")
def delete_face(student_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    s = _get(db, student_id, user)
    deleted = db.query(FaceEmbedding).filter(FaceEmbedding.student_id == s.id).delete()
    db.commit()
    return {"message": f"Removed {deleted} face sample(s) for {s.usn}"}
