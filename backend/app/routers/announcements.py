"""Announcements shown in the students' app. The admin can address everyone, a department, a semester or one
class; a teacher only the classes assigned to them."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Announcement, Student, User
from ..scope import Scope
from ..security import STAFF, require_roles

router = APIRouter(prefix="/announcements", tags=["announcements"])


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=3, max_length=1000)
    department: str | None = Field(default=None, max_length=20)
    semester: int | None = Field(default=None, ge=1, le=8)
    section: str | None = Field(default=None, max_length=5)
    important: bool = False


def _audience(a) -> str:
    if not a.department and not a.semester and not a.section:
        return "All students"
    parts = [a.department or "All departments"]
    if a.semester:
        parts.append(f"semester {a.semester}")
    if a.section:
        parts.append(f"section {a.section}")
    return " · ".join(parts)


def _reach(db: Session, a) -> int:
    q = select(func.count(Student.id)).where(Student.status == "active")
    if a.department:
        q = q.where(Student.department == a.department)
    if a.semester:
        q = q.where(Student.semester == a.semester)
    if a.section:
        q = q.where(Student.section == a.section)
    return db.scalar(q) or 0


def _out(db: Session, a: Announcement) -> dict:
    return {"id": a.id, "title": a.title, "body": a.body, "department": a.department, "semester": a.semester,
            "section": a.section, "important": a.important, "audience": _audience(a), "students": _reach(db, a),
            "created_by": a.author.full_name if a.author else None, "created_by_id": a.created_by,
            "created_at": a.created_at}


@router.post("", status_code=201)
def create(body: AnnouncementIn, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    dept = (body.department or "").strip().upper() or None
    sec = (body.section or "").strip().upper() or None
    if user.role != "admin":
        scope = Scope(db, user)
        if not (dept and body.semester and sec):
            raise HTTPException(403, "Teachers can only send announcements to one of their own classes")
        if (dept, body.semester, sec) not in scope.classes:
            raise HTTPException(403, "This class is not assigned to you")
    a = Announcement(title=body.title.strip(), body=body.body.strip(), department=dept, semester=body.semester,
                     section=sec, important=body.important, created_by=user.id)
    db.add(a)
    db.commit()
    db.refresh(a)
    return _out(db, a)


@router.get("")
def list_announcements(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                       user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(Announcement)
    if user.role != "admin":  # own announcements and college-wide ones
        q = q.where(or_(Announcement.created_by == user.id, Announcement.department.is_(None)))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Announcement.created_at.desc(), Announcement.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_out(db, a) for a in rows], "total": total, "page": page, "page_size": page_size}


@router.delete("/{announcement_id}")
def delete(announcement_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    a = db.get(Announcement, announcement_id)
    if a is None or (user.role != "admin" and a.created_by != user.id):
        raise HTTPException(404, "Announcement not found")
    db.delete(a)
    db.commit()
    return {"deleted": announcement_id}
