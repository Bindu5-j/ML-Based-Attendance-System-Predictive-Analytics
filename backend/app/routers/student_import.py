"""Bulk student import (admin): preview a CSV/Excel/PDF list, then save the checked rows with app logins."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Student, User, today
from ..security import hash_password, require_roles
from ..services import student_import as si

router = APIRouter(prefix="/students/import", tags=["student import"])

_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz"  # no I, l, O, o: easy to read on paper
_DIGITS = "23456789"


def temp_password() -> str:
    """e.g. 'Kpwtr4827' - random, readable, meets the letters + digits rule. Must be changed at first login."""
    return "".join(secrets.choice(_LETTERS) for _ in range(5)) + "".join(secrets.choice(_DIGITS) for _ in range(4))


def _defaults(department: str | None, semester: int | None, section: str | None) -> dict:
    return {"department": (department or "").strip().upper() or None,
            "semester": semester if semester and 1 <= semester <= 8 else None,
            "section": si.parse_section(section) or None}


def _check_rows(db: Session, raws: list[dict], defaults: dict, update_existing: bool) -> list[dict]:
    on = today()
    cleaned = [si.clean_row(r, defaults, on) for r in raws]
    usns = [d["usn"] for d, _, _ in cleaned if d["usn"]]
    existing = {s.usn: s for s in db.query(Student).filter(Student.usn.in_(usns)).all()} if usns else {}
    staff_names = {u.username for u in db.query(User).filter(User.username.in_(usns), User.role != "student").all()} \
        if usns else set()
    first_row: dict[str, int] = {}
    out = []
    for n, (data, errors, warnings) in enumerate(cleaned, start=1):
        usn = data["usn"]
        if usn and usn in first_row:
            errors.append(f"Duplicate USN - same as row {first_row[usn]} in this file")
        elif usn:
            first_row[usn] = n
        if usn in staff_names:
            errors.append(f"'{usn}' is already used as a staff username")
        if errors:
            status = "error"
        elif usn in existing:
            status = "update" if update_existing else "exists"
            old = existing[usn]
            if update_existing:
                changes = [f"{label}: {getattr(old, f)} → {data[f]}" for f, label in
                           (("semester", "semester"), ("section", "section"), ("department", "department"))
                           if getattr(old, f) != data[f]]
                warnings.append("Already registered; will update" + (" (" + ", ".join(changes) + ")" if changes else ""))
            else:
                warnings.append("Already registered; will be skipped")
        else:
            status = "new"
        out.append({"row": n, "data": data, "status": status, "errors": errors, "warnings": warnings})
    return out


def _summary(rows: list[dict]) -> dict:
    return {k: sum(1 for r in rows if r["status"] == k) for k in ("new", "update", "exists", "error")} | \
        {"total": len(rows), "with_warnings": sum(1 for r in rows if r["warnings"] and r["status"] != "error")}


@router.post("/preview")
async def preview_import(file: UploadFile = File(...), default_department: str | None = Form(None),
                         default_semester: int | None = Form(None), default_section: str | None = Form(None),
                         update_existing: bool = Form(False),
                         _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    data = await file.read(si.MAX_BYTES + 1)
    try:
        kind, header, body = si.read_rows(file.filename or "", data)
    except si.ImportError_ as e:
        raise HTTPException(422, str(e))
    raws, columns = si.rows_to_raw(header, body)
    mapped = {c["field"] for c in columns if c["field"]}
    missing_columns = [si.FIELD_LABELS[f] for f in ("usn", "full_name", "semester", "section", "department",
                                                    "parent_phone") if f not in mapped]
    rows = _check_rows(db, raws, _defaults(default_department, default_semester, default_section), update_existing)
    return {"file_name": file.filename, "file_type": kind, "columns": columns, "missing_columns": missing_columns,
            "rows": rows, "summary": _summary(rows)}


class ImportRow(BaseModel):
    usn: str = Field(max_length=40)
    full_name: str = Field(max_length=200)
    department: str = Field(max_length=40)
    semester: int | str | None = None
    section: str = Field(max_length=20)
    parent_name: str | None = Field(default=None, max_length=200)
    parent_phone: str = Field(max_length=40)
    email: str | None = Field(default=None, max_length=200)


class CommitIn(BaseModel):
    rows: list[ImportRow] = Field(min_length=1, max_length=si.MAX_ROWS)
    update_existing: bool = False


@router.post("/commit")
def commit_import(body: CommitIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    # never trust the browser: every row is checked again here
    rows = _check_rows(db, [r.model_dump() for r in body.rows], {}, body.update_existing)
    to_create = [r for r in rows if r["status"] == "new"]
    to_update = [r for r in rows if r["status"] == "update"]

    passwords = [temp_password() for _ in to_create]
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:  # hashing is slow on purpose
        hashes = list(pool.map(hash_password, passwords))

    credentials = []
    try:
        for r, pw, hashed in zip(to_create, passwords, hashes):
            d = r["data"]
            s = Student(usn=d["usn"], full_name=d["full_name"], department=d["department"], semester=d["semester"],
                        section=d["section"], email=d["email"], parent_name=d["parent_name"],
                        parent_phone=d["parent_phone"], face_consent=False)
            db.add(s)
            db.flush()
            db.add(User(username=d["usn"], full_name=d["full_name"], role="student", student_id=s.id,
                        password_hash=hashed, must_change_password=True))
            credentials.append({"usn": d["usn"], "full_name": d["full_name"], "department": d["department"],
                                "semester": d["semester"], "section": d["section"], "temporary_password": pw})
        for r in to_update:
            d = r["data"]
            s = db.query(Student).filter(Student.usn == d["usn"]).one()
            s.full_name, s.department, s.semester, s.section = d["full_name"], d["department"], d["semester"], d["section"]
            s.parent_phone = d["parent_phone"]
            if d["parent_name"] != "Not provided":
                s.parent_name = d["parent_name"]
            if d["email"]:
                s.email = d["email"]
            if s.user:
                s.user.full_name = d["full_name"]
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Some of these students were registered by someone else at the same moment. "
                                 "Preview the file again and retry.")
    return {
        "created": len(to_create), "updated": len(to_update),
        "skipped": sum(1 for r in rows if r["status"] == "exists"),
        "failed": [{"row": r["row"], "usn": r["data"]["usn"], "errors": r["errors"]} for r in rows if r["status"] == "error"],
        # shown once: only the hashes are stored, so these passwords cannot be looked up again later
        "credentials": credentials,
    }
