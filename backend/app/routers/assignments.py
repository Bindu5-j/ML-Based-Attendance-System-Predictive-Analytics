"""Teacher assignments: the admin decides which teacher teaches which subject to which section."""
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Student, Subject, TeacherAssignment, User
from ..security import STAFF, require_roles

router = APIRouter(prefix="/assignments", tags=["teacher assignments"])


class AssignmentIn(BaseModel):
    teacher_id: int = Field(gt=0)
    subject_id: int = Field(gt=0)
    section: str = Field(min_length=1, max_length=5)

    @field_validator("section")
    @classmethod
    def _section(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^[A-Z0-9]{1,5}$", v):
            raise ValueError("may contain only letters and numbers, e.g. A")
        return v


def _out(db: Session, a: TeacherAssignment) -> dict:
    students = db.scalar(select(func.count(Student.id)).where(
        Student.department == a.subject.department, Student.semester == a.subject.semester,
        Student.section == a.section, Student.status == "active")) or 0
    return {
        "id": a.id, "teacher_id": a.teacher_id, "teacher_name": a.teacher.full_name,
        "teacher_username": a.teacher.username, "subject_id": a.subject_id, "subject_code": a.subject.code,
        "subject_name": a.subject.name, "department": a.subject.department, "semester": a.subject.semester,
        "section": a.section, "students": students, "created_at": a.created_at,
    }


def _sorted(rows):
    return sorted(rows, key=lambda a: (a.teacher.full_name, a.subject.code, a.section))


@router.get("")
def list_assignments(teacher_id: int | None = Query(None, gt=0), subject_id: int | None = Query(None, gt=0),
                     _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    q = db.query(TeacherAssignment)
    if teacher_id:
        q = q.filter(TeacherAssignment.teacher_id == teacher_id)
    if subject_id:
        q = q.filter(TeacherAssignment.subject_id == subject_id)
    return [_out(db, a) for a in _sorted(q.all())]


@router.get("/mine")
def my_assignments(user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """The logged-in teacher's own classes. (An admin has none - admins can work with every class.)"""
    rows = db.query(TeacherAssignment).filter(TeacherAssignment.teacher_id == user.id).all()
    return [_out(db, a) for a in _sorted(rows)]


@router.post("", status_code=201)
def create_assignment(body: AssignmentIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    teacher = db.get(User, body.teacher_id)
    if teacher is None:
        raise HTTPException(404, "Teacher not found")
    if teacher.role != "faculty":
        raise HTTPException(422, f"{teacher.username} is not a faculty account. Only faculty can be assigned to classes.")
    if not teacher.is_active:
        raise HTTPException(422, f"{teacher.username}'s account is disabled")
    subject = db.get(Subject, body.subject_id)
    if subject is None:
        raise HTTPException(404, "Subject not found")
    exists = db.query(TeacherAssignment).filter_by(teacher_id=teacher.id, subject_id=subject.id,
                                                   section=body.section).first()
    if exists:
        raise HTTPException(409, f"{teacher.full_name} already teaches {subject.code} to section {body.section}")
    a = TeacherAssignment(teacher_id=teacher.id, subject_id=subject.id, section=body.section)
    db.add(a)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"{teacher.full_name} already teaches {subject.code} to section {body.section}")
    db.refresh(a)
    return _out(db, a)


@router.delete("/{assignment_id}")
def delete_assignment(assignment_id: int, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    a = db.get(TeacherAssignment, assignment_id)
    if a is None:
        raise HTTPException(404, "Assignment not found")
    text = f"{a.teacher.full_name} no longer teaches {a.subject.code} to section {a.section}"
    db.delete(a)
    db.commit()
    return {"message": text + ". Attendance already recorded is kept."}
