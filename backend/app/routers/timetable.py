"""AI Smart Timetable & Attendance Schedule API.

Supports:
- Smart upload preview & transactional commit (.xlsx, .xls, .csv, digital/scanned .pdf, .jpg/.png)
- Slot-level management (list filters by semester/section/faculty/subject/day, create, edit, delete)
- Upload audit history & duplicate-file detection
- Attendance integration (/today and /now active-period awareness + starting verification-based sessions)
"""
import json
import re
from datetime import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    ClassSession, Student, Subject, TeacherAssignment,
    TimetableSlot, TimetableUpload, TimetableVersion, User, now, today,
)
from ..scope import Scope
from ..security import STAFF, require_roles
from ..serializers import session_out
from ..services import timetable_import as tt
from .sessions import create_class_session

router = APIRouter(prefix="/timetable", tags=["timetable"])


def _catalog(db: Session) -> tt.Catalog:
    return tt.Catalog(
        subjects=db.query(Subject).order_by(Subject.semester, Subject.code).all(),
        teachers=db.query(User).filter(User.role == "faculty", User.is_active).order_by(User.full_name).all(),
        assignments=[(a.teacher_id, a.subject_id, a.section) for a in db.query(TeacherAssignment).all()],
    )


def slot_out(s: TimetableSlot) -> dict:
    ctype = getattr(s, "class_type", None) or tt._class_type_for("", s.subject, s.room, s.start_time, s.end_time)
    return {
        "id": s.id,
        "department": s.department,
        "semester": s.semester,
        "section": s.section,
        "weekday": s.weekday,
        "day_name": tt.DAY_NAMES[s.weekday],
        "start_time": s.start_time.strftime("%H:%M"),
        "end_time": s.end_time.strftime("%H:%M"),
        "subject_id": s.subject_id,
        "subject_code": s.subject.code,
        "subject_name": s.subject.name,
        "teacher_id": s.teacher_id,
        "teacher_name": s.teacher.full_name if s.teacher else getattr(s, "teacher_label", None),
        "teacher_label": getattr(s, "teacher_label", None),
        "topic_label": getattr(s, "topic_label", None),
        "room": s.room,
        "class_type": ctype,
        "session_type": ctype,
        "version_id": getattr(s, "version_id", None),
    }


def _other_slots(db: Session, replaced: set, exclude_slot_id: int | None = None) -> list[dict]:
    rows = db.query(TimetableSlot).all()
    out = []
    for s in rows:
        if exclude_slot_id is not None and s.id == exclude_slot_id:
            continue
        if (s.department, s.semester, s.section) in replaced:
            continue
        out.append({
            "id": s.id,
            "department": s.department,
            "teacher_id": s.teacher_id,
            "teacher_name": s.teacher.full_name if s.teacher else None,
            "room": s.room,
            "weekday": s.weekday,
            "start_time": s.start_time.strftime("%H:%M"),
            "end_time": s.end_time.strftime("%H:%M"),
            "subject_code": s.subject.code,
            "semester": s.semester,
            "section": s.section,
        })
    return out


def _classes_summary(db: Session, periods: list) -> list[dict]:
    out = {}
    for p in periods:
        if not (p["department"] and p["semester"] and p["section"]):
            continue
        k = (p["department"], p["semester"], p["section"])
        c = out.setdefault(k, {
            "department": k[0], "semester": k[1], "section": k[2],
            "periods": 0, "errors": 0, "uncertain": 0, "existing_periods": 0,
        })
        c["periods"] += 1
        c["errors"] += 1 if p["errors"] else 0
        c["uncertain"] += 1 if p.get("uncertain") else 0
    for k, c in out.items():
        c["existing_periods"] = db.query(TimetableSlot).filter_by(department=k[0], semester=k[1], section=k[2]).count()
    return sorted(out.values(), key=lambda c: (c["department"], c["semester"], c["section"]))


# ---------------------------------------------------------------- upload (smart preview + atomic commit)
@router.post("/import/preview")
async def preview_timetable(
    file: UploadFile = File(...),
    default_semester: int | None = Form(None),
    default_section: str | None = Form(None),
    merge_mode: str = Form("replace"),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    data = await file.read(tt.MAX_BYTES + 1)
    sha = tt.file_sha256(data) if data else ""
    section = re.sub(r"[^A-Z0-9]", "", (default_section or "").upper()) or None
    semester = default_semester if default_semester and 1 <= default_semester <= 8 else None
    mode = "merge" if merge_mode == "merge" else "replace"
    try:
        kind, blocks = tt.read_blocks(file.filename or "", data)
    except tt.TimetableError as e:
        raise HTTPException(422, str(e))

    catalog = _catalog(db)
    res = tt.extract_smart(blocks, catalog, semester, section, filename=file.filename or "")
    periods = res["periods"]
    notes = res["notes"]
    if not periods:
        raise HTTPException(422, "No periods were found. " + (
            " ".join(notes[:3]) if notes else
            "Check that the timetable has a row of period times (e.g. 9:00-9:55) and day rows (MON, TUE ...)."
        ))

    replaced = set() if mode == "merge" else {
        (p["department"], p["semester"], p["section"]) for p in periods if not p["errors"]
    }
    conflicts = tt.check_periods(periods, catalog, _other_slots(db, replaced))
    periods.sort(key=lambda p: (
        p["department"] or "", p["semester"] or 0, p["section"] or "", p["weekday"], p["start_time"]
    ))

    # Deduplicated candidate subjects discovered in the timetable legend that do not yet exist in Subjects DB
    missing_candidates = {}
    for p in periods:
        lcode = (p.get("legend_subject_code") or "").strip().upper()
        lname = (p.get("legend_subject_name") or "").strip()
        if not p.get("subject_id") and lcode and lname and lcode not in missing_candidates:
            missing_candidates[lcode] = {
                "code": lcode,
                "name": lname,
                "department": p.get("department") or res["metadata"].get("department") or "CSE",
                "semester": p.get("semester") or 7,
                "faculty_name": p.get("legend_faculty_name") or p.get("teacher_name"),
            }

    prev_upload = db.query(TimetableUpload).filter(TimetableUpload.file_sha256 == sha).order_by(
        TimetableUpload.created_at.desc()
    ).first()
    duplicate_upload = None if prev_upload is None else {
        "id": prev_upload.id,
        "file_name": prev_upload.file_name,
        "created_at": prev_upload.created_at,
        "classes_summary": prev_upload.classes_summary,
        "periods_count": prev_upload.periods_count,
    }

    return {
        "file_name": file.filename,
        "file_type": kind,
        "file_sha256": sha,
        "duplicate_upload": duplicate_upload,
        "merge_mode": mode,
        "notes": notes,
        "metadata": res["metadata"],
        "breaks_skipped": res["breaks_skipped"],
        "periods": periods,
        "conflicts": conflicts,
        "new_subject_candidates": sorted(missing_candidates.values(), key=lambda x: x["code"]),
        "classes": _classes_summary(db, periods),
        "summary": {
            "total": len(periods),
            "ok": sum(1 for p in periods if not p["errors"]),
            "errors": sum(1 for p in periods if p["errors"]),
            "without_teacher": sum(1 for p in periods if not p["errors"] and not p["teacher_id"]),
            "uncertain": sum(1 for p in periods if p.get("uncertain")),
            "duplicates": sum(1 for p in periods if p.get("duplicate")),
            "conflicts": sum(1 for p in periods if p.get("conflict")),
            "conflict_items": len(conflicts),
            "labs": sum(1 for p in periods if p.get("class_type") == "lab" or p.get("session_type") == "lab"),
            "projects": sum(1 for p in periods if p.get("class_type") == "project"),
            "breaks_skipped": len(res["breaks_skipped"]),
        },
        "catalog": {
            "subjects": [
                {"id": s.id, "code": s.code, "name": s.name, "department": s.department, "semester": s.semester}
                for s in catalog.subjects
            ],
            "teachers": [
                {"id": u.id, "username": u.username, "full_name": u.full_name}
                for u in catalog.teachers
            ],
        },
    }


class NewSubjectIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=1, max_length=20)
    semester: int = Field(ge=1, le=8)
    planned_sessions: int = Field(default=40, ge=1, le=200)

    @field_validator("code", "department")
    @classmethod
    def _upper_sub(cls, v: str) -> str:
        return v.strip().upper()


class PeriodIn(BaseModel):
    department: str = Field(min_length=1, max_length=20)
    semester: int = Field(ge=1, le=8)
    section: str = Field(min_length=1, max_length=5)
    weekday: int = Field(ge=0, le=6)
    start_time: str
    end_time: str
    subject_id: int | None = Field(default=None, gt=0)
    new_subject_code: str | None = Field(default=None, max_length=20)
    teacher_id: int | None = Field(default=None, gt=0)
    teacher_label: str | None = Field(default=None, max_length=120)
    topic_label: str | None = Field(default=None, max_length=160)
    room: str | None = Field(default=None, max_length=30)
    class_type: str | None = Field(default=None, max_length=20)
    uncertain: bool = False

    @field_validator("start_time", "end_time")
    @classmethod
    def _hhmm(cls, v: str) -> str:
        s = (v or "").strip()
        m = re.match(r"^(\d{1,2}):([0-5]\d)(?::\d{2})?$", s)
        if m:
            hh, mm = int(m.group(1)), m.group(2)
            if 0 <= hh <= 23:
                return f"{hh:02d}:{mm}"
        raise ValueError("must be HH:MM (24-hour)")

    @field_validator("section", "department")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.strip().upper()


class CommitIn(BaseModel):
    periods: list[PeriodIn] = Field(min_length=1, max_length=2000)
    create_assignments: bool = True
    merge_mode: str = "replace"  # replace | merge
    confirmed_uncertain: bool = True
    save_as_draft: bool = False
    breaks: list[dict] = Field(default_factory=list)
    time_slots: list[dict] = Field(default_factory=list)
    default_room: str | None = Field(default=None, max_length=30)
    class_teacher: str | None = Field(default=None, max_length=120)
    create_missing_subjects: list[NewSubjectIn] = Field(default_factory=list)
    file_sha256: str | None = Field(default=None, max_length=64)
    file_name: str | None = Field(default=None, max_length=200)
    file_type: str | None = Field(default=None, max_length=20)
    college: str | None = Field(default=None, max_length=150)
    department: str | None = Field(default=None, max_length=60)
    academic_year: str | None = Field(default=None, max_length=30)


def _version_out(v: TimetableVersion) -> dict:
    try:
        slots = json.loads(v.slots_json or "[]")
    except Exception:
        slots = []
    try:
        breaks = json.loads(v.breaks_json or "[]")
    except Exception:
        breaks = []
    try:
        conflicts = json.loads(v.conflicts_json or "[]")
    except Exception:
        conflicts = []
    return {
        "id": v.id,
        "version_number": v.version_number,
        "department": v.department,
        "semester": v.semester,
        "section": v.section,
        "academic_year": v.academic_year,
        "default_room": v.default_room,
        "class_teacher": v.class_teacher,
        "status": v.status,
        "periods_count": len(slots),
        "breaks": breaks,
        "conflicts": conflicts,
        "conflicts_count": v.conflicts_count,
        "file_name": v.file_name,
        "created_by": v.creator.full_name if v.creator else None,
        "activated_by": v.activator.full_name if v.activator else None,
        "activated_at": v.activated_at,
        "created_at": v.created_at,
    }


def _next_version_no(db: Session, dept: str, sem: int, sec: str) -> int:
    cur = db.execute(
        select(func.max(TimetableVersion.version_number)).where(
            TimetableVersion.department == dept,
            TimetableVersion.semester == sem,
            TimetableVersion.section == sec,
        )
    ).scalar()
    return (cur or 0) + 1


@router.post("/import/commit")
def commit_timetable(body: CommitIn, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if not body.save_as_draft and not body.confirmed_uncertain and any(p.uncertain for p in body.periods):
        raise HTTPException(409, {
            "message": "Uncertain or conflicting matches require explicit administrator confirmation before activating.",
            "problems": ["Review flagged uncertain entries and confirm before activating."],
        })

    mode = "merge" if body.merge_mode == "merge" else "replace"
    created_subjects = 0

    try:
        subject_by_code = {s.code.upper(): s for s in db.query(Subject).all()}
        planned_subjects = {ns.code: ns for ns in body.create_missing_subjects}
        if not body.save_as_draft:
            for ns in body.create_missing_subjects:
                if ns.code not in subject_by_code:
                    sub = Subject(
                        code=ns.code,
                        name=ns.name.strip(),
                        department=ns.department,
                        semester=ns.semester,
                        planned_sessions=ns.planned_sessions,
                    )
                    db.add(sub)
                    db.flush()
                    subject_by_code[ns.code] = sub
                    created_subjects += 1

        catalog = _catalog(db)
        subjects = {s.id: s for s in catalog.subjects}
        teachers = {u.id: u for u in catalog.teachers}
        periods = []
        for p in body.periods:
            sid = p.subject_id
            if sid is None and p.new_subject_code:
                matched = subject_by_code.get(p.new_subject_code.strip().upper())
                sid = matched.id if matched else None
            s = subjects.get(sid) if sid else None
            t = teachers.get(p.teacher_id) if p.teacher_id else None
            d = p.model_dump(exclude={"new_subject_code", "uncertain"})
            d["subject_id"] = sid
            st_t = time.fromisoformat(p.start_time)
            et_t = time.fromisoformat(p.end_time)
            ctype = p.class_type or (tt._class_type_for("", s, p.room, st_t, et_t) if s else "theory")
            d["class_type"] = ctype
            pending_ns = planned_subjects.get((p.new_subject_code or "").strip().upper()) if body.save_as_draft and not s else None
            periods.append({
                **d,
                "new_subject_code": p.new_subject_code,
                "subject_code": s.code if s else (pending_ns.code if pending_ns else (p.new_subject_code or "?")),
                "subject_name": s.name if s else (pending_ns.name if pending_ns else None),
                "teacher_name": t.full_name if t else None,
                "source": f"{p.semester}{p.section} {tt.DAY_NAMES[p.weekday]} {p.start_time}",
                "errors": [] if (s or pending_ns) else ["Subject does not exist"],
                "warnings": [],
            })
            if p.teacher_id and not t:
                periods[-1]["errors"].append("Teacher account not found or not active")

        replaced = set() if mode == "merge" else {(p["department"], p["semester"], p["section"]) for p in periods}
        conflicts = tt.check_periods(periods, catalog, _other_slots(db, replaced))
        bad = [p for p in periods if p["errors"]]
        classes_touched = {(p["department"], p["semester"], p["section"]) for p in periods}

        if body.save_as_draft:
            versions_created = []
            for dept, sem, sec in sorted(classes_touched):
                cls_periods = [
                    {
                        "department": p["department"],
                        "semester": p["semester"],
                        "section": p["section"],
                        "weekday": p["weekday"],
                        "start_time": p["start_time"],
                        "end_time": p["end_time"],
                        "subject_id": p["subject_id"],
                        "new_subject_code": p.get("new_subject_code"),
                        "subject_code": p["subject_code"],
                        "subject_name": p.get("subject_name"),
                        "teacher_id": p["teacher_id"],
                        "teacher_label": p.get("teacher_label"),
                        "topic_label": p.get("topic_label"),
                        "room": p["room"],
                        "class_type": p["class_type"],
                    }
                    for p in periods if (p["department"], p["semester"], p["section"]) == (dept, sem, sec)
                ]
                cls_conflicts = [c for c in conflicts if (c.get("semester") == sem and c.get("section") == sec) or c.get("semester") is None]
                ver = TimetableVersion(
                    version_number=_next_version_no(db, dept, sem, sec),
                    department=dept,
                    semester=sem,
                    section=sec,
                    academic_year=body.academic_year,
                    default_room=body.default_room,
                    class_teacher=body.class_teacher,
                    status="draft",
                    slots_json=json.dumps(cls_periods),
                    breaks_json=json.dumps(body.breaks or []),
                    time_slots_json=json.dumps(body.time_slots or []),
                    conflicts_json=json.dumps(cls_conflicts),
                    conflicts_count=len(cls_conflicts),
                    file_name=body.file_name or "draft_import",
                    file_sha256=body.file_sha256 or "",
                    created_by=user.id,
                )
                db.add(ver)
                db.flush()
                versions_created.append(_version_out(ver))
            db.commit()
            return {
                "draft": True,
                "classes": len(classes_touched),
                "periods": len(periods),
                "assignments_added": 0,
                "subjects_created": created_subjects,
                "conflicts": conflicts,
                "versions": versions_created,
                "message": (
                    f"Saved {len(versions_created)} draft timetable version(s) ({len(periods)} periods, "
                    f"{len(conflicts)} conflict(s) recorded). Live attendance schedule unchanged until activated."
                ),
            }

        if bad or conflicts:
            db.rollback()
            raise HTTPException(409, {
                "message": f"{len(bad)} period(s) and {len(conflicts)} clash(es) must be resolved before activating.",
                "problems": [f"{p['source']}: {'; '.join(p['errors'])}" for p in bad[:20]],
                "conflicts": conflicts[:30],
            })

        versions_created = []
        version_id_by_class = {}
        for dept, sem, sec in sorted(classes_touched):
            db.query(TimetableVersion).filter_by(
                department=dept, semester=sem, section=sec, status="active"
            ).update({"status": "inactive"})
            cls_periods = [
                {
                    "department": p["department"],
                    "semester": p["semester"],
                    "section": p["section"],
                    "weekday": p["weekday"],
                    "start_time": p["start_time"],
                    "end_time": p["end_time"],
                    "subject_id": p["subject_id"],
                    "subject_code": p["subject_code"],
                    "teacher_id": p["teacher_id"],
                    "teacher_label": p.get("teacher_label"),
                    "topic_label": p.get("topic_label"),
                    "room": p["room"],
                    "class_type": p["class_type"],
                }
                for p in periods if (p["department"], p["semester"], p["section"]) == (dept, sem, sec)
            ]
            ver = TimetableVersion(
                version_number=_next_version_no(db, dept, sem, sec),
                department=dept,
                semester=sem,
                section=sec,
                academic_year=body.academic_year,
                default_room=body.default_room,
                class_teacher=body.class_teacher,
                status="active",
                slots_json=json.dumps(cls_periods),
                breaks_json=json.dumps(body.breaks or []),
                time_slots_json=json.dumps(body.time_slots or []),
                conflicts_json="[]",
                conflicts_count=0,
                file_name=body.file_name or "manual_import",
                file_sha256=body.file_sha256 or "",
                created_by=user.id,
                activated_by=user.id,
                activated_at=now(),
            )
            db.add(ver)
            db.flush()
            version_id_by_class[(dept, sem, sec)] = ver.id
            versions_created.append(_version_out(ver))

        if mode == "replace":
            for dept, sem, sec in classes_touched:
                db.query(TimetableSlot).filter_by(department=dept, semester=sem, section=sec).delete()
            db.flush()  # Ensure DELETE completes before INSERT against MySQL unique index

        saved_objs = []
        for p in periods:
            sl = TimetableSlot(
                department=p["department"],
                semester=p["semester"],
                section=p["section"],
                weekday=p["weekday"],
                start_time=time.fromisoformat(p["start_time"]),
                end_time=time.fromisoformat(p["end_time"]),
                subject_id=p["subject_id"],
                teacher_id=p["teacher_id"],
                teacher_label=p.get("teacher_label"),
                topic_label=p.get("topic_label"),
                room=p["room"],
                class_type=p["class_type"],
                version_id=version_id_by_class.get((p["department"], p["semester"], p["section"])),
            )
            db.add(sl)
            saved_objs.append(sl)

        added = 0
        if body.create_assignments:
            pairs = {(p["teacher_id"], p["subject_id"], p["section"]) for p in periods if p["teacher_id"]}
            existing = {(a.teacher_id, a.subject_id, a.section) for a in db.query(TeacherAssignment).all()}
            for teacher_id, subject_id, section in pairs - existing:
                db.add(TeacherAssignment(teacher_id=teacher_id, subject_id=subject_id, section=section))
                added += 1

        if body.file_sha256 or body.file_name:
            cls_txt = ", ".join(f"{d} {sem}{sec}" for d, sem, sec in sorted(classes_touched))[:300]
            db.add(TimetableUpload(
                file_sha256=body.file_sha256 or "",
                file_name=body.file_name or "manual_import",
                file_type=body.file_type or "unknown",
                college=body.college,
                department=body.department,
                academic_year=body.academic_year,
                classes_summary=cls_txt,
                periods_count=len(periods),
                uploaded_by=user.id,
            ))

        db.commit()
        for sl in saved_objs:
            db.refresh(sl)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, f"Timetable import rolled back due to database error: {exc}")

    return {
        "draft": False,
        "classes": len(classes_touched),
        "periods": len(periods),
        "assignments_added": added,
        "subjects_created": created_subjects,
        "versions": versions_created,
        "items": [slot_out(sl) for sl in saved_objs],
        "message": (
            f"Timetable activated for {len(classes_touched)} class(es): {len(periods)} periods"
            + (f", {added} teacher assignment(s) added" if added else "")
            + (f", {created_subjects} subject(s) created" if created_subjects else "")
            + "."
        ),
    }


@router.get("/versions")
def list_versions(
    department: str | None = None,
    semester: int | None = Query(None, ge=1, le=8),
    section: str | None = None,
    user: User = Depends(require_roles(*STAFF)),
    db: Session = Depends(get_db),
):
    q = db.query(TimetableVersion)
    if department:
        q = q.filter(TimetableVersion.department == department.upper())
    if semester:
        q = q.filter(TimetableVersion.semester == semester)
    if section:
        q = q.filter(TimetableVersion.section == section.upper())
    rows = q.order_by(TimetableVersion.created_at.desc(), TimetableVersion.id.desc()).limit(50).all()
    return {"items": [_version_out(v) for v in rows]}


@router.get("/conflicts")
def institutional_conflicts(
    version_id: int | None = Query(None, gt=0),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Run institutional 5-way clash detection across all active timetable slots (or preview a draft version against live slots)."""
    catalog = _catalog(db)
    subjects = {s.id: s for s in catalog.subjects}
    teachers = {u.id: u for u in catalog.teachers}
    if version_id is not None:
        ver = db.get(TimetableVersion, version_id)
        if not ver:
            raise HTTPException(404, "Timetable version not found")
        raw = json.loads(ver.slots_json or "[]")
        periods = []
        for r in raw:
            s = subjects.get(r.get("subject_id"))
            t = teachers.get(r.get("teacher_id"))
            periods.append({
                **r,
                "subject_code": s.code if s else r.get("subject_code") or "?",
                "subject_name": s.name if s else r.get("subject_name"),
                "teacher_name": t.full_name if t else None,
                "source": f"{r['semester']}{r['section']} {tt.DAY_NAMES[r['weekday']]} {r['start_time']}",
                "errors": [] if s else ["Subject does not exist"],
                "warnings": [],
            })
        replaced = {(ver.department, ver.semester, ver.section)}
        conflicts = tt.check_periods(periods, catalog, _other_slots(db, replaced))
        return {"version_id": ver.id, "conflicts": conflicts, "count": len(conflicts)}

    slots = db.query(TimetableSlot).order_by(TimetableSlot.weekday, TimetableSlot.start_time).all()
    periods = []
    for sl in slots:
        periods.append({
            "department": sl.department,
            "semester": sl.semester,
            "section": sl.section,
            "weekday": sl.weekday,
            "start_time": sl.start_time.strftime("%H:%M"),
            "end_time": sl.end_time.strftime("%H:%M"),
            "subject_id": sl.subject_id,
            "subject_code": sl.subject.code,
            "subject_name": sl.subject.name,
            "teacher_id": sl.teacher_id,
            "teacher_name": sl.teacher.full_name if sl.teacher else None,
            "room": sl.room,
            "source": f"{sl.semester}{sl.section} {tt.DAY_NAMES[sl.weekday]} {sl.start_time.strftime('%H:%M')}",
            "errors": [],
            "warnings": [],
        })
    conflicts = tt.check_periods(periods, catalog, [])
    return {"conflicts": conflicts, "count": len(conflicts)}


@router.post("/versions/{version_id}/activate")
def activate_version(version_id: int, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    ver = db.get(TimetableVersion, version_id)
    if not ver:
        raise HTTPException(404, "Timetable version not found")
    raw = json.loads(ver.slots_json or "[]")
    if not raw:
        raise HTTPException(409, "Cannot activate an empty timetable version")

    catalog = _catalog(db)
    subject_by_code = {s.code.upper(): s for s in catalog.subjects}
    subjects = {s.id: s for s in catalog.subjects}
    teachers = {u.id: u for u in catalog.teachers}
    periods = []
    for r in raw:
        sid = r.get("subject_id")
        if not sid and r.get("new_subject_code"):
            ncode = str(r["new_subject_code"]).strip().upper()
            matched = subject_by_code.get(ncode)
            if not matched and r.get("subject_name"):
                matched = Subject(
                    code=ncode,
                    name=str(r["subject_name"]).strip(),
                    department=r["department"],
                    semester=r["semester"],
                    planned_sessions=40,
                )
                db.add(matched)
                db.flush()
                subject_by_code[ncode] = matched
                subjects[matched.id] = matched
            sid = matched.id if matched else None
        s = subjects.get(sid) if sid else None
        t = teachers.get(r.get("teacher_id"))
        periods.append({
            **r,
            "subject_id": sid,
            "subject_code": s.code if s else r.get("subject_code") or "?",
            "subject_name": s.name if s else r.get("subject_name"),
            "teacher_name": t.full_name if t else None,
            "source": f"{r['semester']}{r['section']} {tt.DAY_NAMES[r['weekday']]} {r['start_time']}",
            "errors": [] if s else ["Subject does not exist"],
            "warnings": [],
        })
        if r.get("teacher_id") and not t:
            periods[-1]["errors"].append("Teacher account not found or inactive")

    replaced = {(ver.department, ver.semester, ver.section)}
    conflicts = tt.check_periods(periods, catalog, _other_slots(db, replaced))
    ver.conflicts_json = json.dumps(conflicts)
    ver.conflicts_count = len(conflicts)
    bad = [p for p in periods if p["errors"]]
    if bad or conflicts:
        db.commit()
        raise HTTPException(409, {
            "message": f"Cannot activate: {len(bad)} period error(s) and {len(conflicts)} scheduling clash(es) detected.",
            "problems": [f"{p['source']}: {'; '.join(p['errors'])}" for p in bad[:20]],
            "conflicts": conflicts[:30],
        })

    db.query(TimetableVersion).filter(
        TimetableVersion.department == ver.department,
        TimetableVersion.semester == ver.semester,
        TimetableVersion.section == ver.section,
        TimetableVersion.status == "active",
        TimetableVersion.id != ver.id,
    ).update({"status": "inactive"})

    db.query(TimetableSlot).filter_by(
        department=ver.department, semester=ver.semester, section=ver.section
    ).delete()
    db.flush()

    for p in periods:
        st_t = time.fromisoformat(p["start_time"])
        et_t = time.fromisoformat(p["end_time"])
        s = subjects[p["subject_id"]]
        db.add(TimetableSlot(
            department=p["department"],
            semester=p["semester"],
            section=p["section"],
            weekday=p["weekday"],
            start_time=st_t,
            end_time=et_t,
            subject_id=p["subject_id"],
            teacher_id=p["teacher_id"],
            teacher_label=p.get("teacher_label"),
            topic_label=p.get("topic_label"),
            room=p.get("room"),
            class_type=p.get("class_type") or tt._class_type_for("", s, p.get("room"), st_t, et_t),
            version_id=ver.id,
        ))

    existing_assign = {(a.teacher_id, a.subject_id, a.section) for a in db.query(TeacherAssignment).all()}
    for p in periods:
        if p.get("teacher_id") and (p["teacher_id"], p["subject_id"], p["section"]) not in existing_assign:
            db.add(TeacherAssignment(teacher_id=p["teacher_id"], subject_id=p["subject_id"], section=p["section"]))
            existing_assign.add((p["teacher_id"], p["subject_id"], p["section"]))

    ver.status = "active"
    ver.activated_by = user.id
    ver.activated_at = now()
    ver.conflicts_json = "[]"
    ver.conflicts_count = 0
    db.commit()
    db.refresh(ver)
    return {
        "version": _version_out(ver),
        "message": f"Activated v{ver.version_number} for {ver.department} Sem {ver.semester} {ver.section} ({len(periods)} periods).",
    }


@router.post("/versions/{version_id}/deactivate")
def deactivate_version(version_id: int, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    ver = db.get(TimetableVersion, version_id)
    if not ver:
        raise HTTPException(404, "Timetable version not found")
    was_active = ver.status == "active"
    ver.status = "inactive"
    removed = 0
    if was_active:
        removed = db.query(TimetableSlot).filter_by(
            department=ver.department, semester=ver.semester, section=ver.section
        ).delete()
    db.commit()
    return {
        "version": _version_out(ver),
        "slots_removed": removed,
        "message": f"Deactivated v{ver.version_number} ({removed} scheduled slots cleared; historical attendance preserved).",
    }


@router.delete("/versions/{version_id}")
def delete_version(version_id: int, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    ver = db.get(TimetableVersion, version_id)
    if not ver:
        raise HTTPException(404, "Timetable version not found")
    if ver.status == "active":
        raise HTTPException(409, "Deactivate the active timetable version before deleting it.")
    db.delete(ver)
    db.commit()
    return {"message": "Timetable draft/archived version deleted."}


@router.get("/uploads")
def list_uploads(_: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    rows = db.query(TimetableUpload).order_by(TimetableUpload.created_at.desc()).limit(25).all()
    return {
        "items": [
            {
                "id": u.id,
                "file_name": u.file_name,
                "file_type": u.file_type,
                "file_sha256": u.file_sha256,
                "college": u.college,
                "department": u.department,
                "academic_year": u.academic_year,
                "classes_summary": u.classes_summary,
                "periods_count": u.periods_count,
                "uploaded_by": u.uploader.full_name if u.uploader else None,
                "created_at": u.created_at,
            }
            for u in rows
        ]
    }


# ---------------------------------------------------------------- viewing & CRUD management
def _visible(db: Session, user: User):
    """SQL condition for the timetable periods a user may see."""
    scope = Scope(db, user)
    if scope.is_admin:
        return None
    conds = [TimetableSlot.teacher_id == user.id]
    conds += [and_(TimetableSlot.subject_id == sid, TimetableSlot.section == sec) for sid, sec in scope.pairs]
    return or_(*conds)


@router.get("/classes")
def timetable_classes(user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    q = select(TimetableSlot.department, TimetableSlot.semester, TimetableSlot.section, func.count(TimetableSlot.id))
    cond = _visible(db, user)
    if cond is not None:
        q = q.where(cond)
    rows = db.execute(
        q.group_by(TimetableSlot.department, TimetableSlot.semester, TimetableSlot.section)
        .order_by(TimetableSlot.department, TimetableSlot.semester, TimetableSlot.section)
    ).all()
    return [{"department": d, "semester": s, "section": sec, "periods": n} for d, s, sec, n in rows]


@router.get("")
def get_timetable(
    department: str | None = None,
    semester: int | None = Query(None, ge=1, le=8),
    section: str | None = None,
    teacher_id: int | None = Query(None, gt=0),
    subject_id: int | None = Query(None, gt=0),
    weekday: int | None = Query(None, ge=0, le=6),
    mine: bool = False,
    user: User = Depends(require_roles(*STAFF)),
    db: Session = Depends(get_db),
):
    q = db.query(TimetableSlot)
    cond = _visible(db, user)
    if cond is not None:
        q = q.filter(cond)
    if mine:
        q = q.filter(TimetableSlot.teacher_id == user.id)
    if department:
        q = q.filter(TimetableSlot.department == department.upper())
    if semester:
        q = q.filter(TimetableSlot.semester == semester)
    if section:
        q = q.filter(TimetableSlot.section == section.upper())
    if teacher_id:
        q = q.filter(TimetableSlot.teacher_id == teacher_id)
    if subject_id:
        q = q.filter(TimetableSlot.subject_id == subject_id)
    if weekday is not None:
        q = q.filter(TimetableSlot.weekday == weekday)
    slots = q.order_by(TimetableSlot.weekday, TimetableSlot.start_time, TimetableSlot.section).all()
    vq = db.query(TimetableVersion).filter(TimetableVersion.status == "active")
    if department:
        vq = vq.filter(TimetableVersion.department == department.upper())
    if semester:
        vq = vq.filter(TimetableVersion.semester == semester)
    if section:
        vq = vq.filter(TimetableVersion.section == section.upper())
    active_versions = vq.all()
    breaks_by_key = {}
    time_slots_by_key = {}
    for v in active_versions:
        try:
            for br in json.loads(v.breaks_json or "[]"):
                bk = (br.get("start_time"), br.get("end_time"), br.get("label"))
                if bk[0] and bk[1] and bk not in breaks_by_key:
                    breaks_by_key[bk] = br
        except Exception:
            pass
        try:
            for ts in json.loads(getattr(v, "time_slots_json", None) or "[]"):
                tk = (ts.get("start_time"), ts.get("end_time"))
                if tk[0] and tk[1] and tk not in time_slots_by_key:
                    time_slots_by_key[tk] = ts
        except Exception:
            pass
    return {
        "items": [slot_out(s) for s in slots],
        "breaks": sorted(breaks_by_key.values(), key=lambda b: b["start_time"]),
        "time_slots": sorted(time_slots_by_key.values(), key=lambda t: (t["start_time"], t["end_time"])),
        "active_versions": [_version_out(v) for v in active_versions],
    }


@router.post("/slots", status_code=201)
def create_slot(body: PeriodIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    catalog = _catalog(db)
    subjects = {s.id: s for s in catalog.subjects}
    teachers = {u.id: u for u in catalog.teachers}
    s = subjects.get(body.subject_id) if body.subject_id else None
    t = teachers.get(body.teacher_id) if body.teacher_id else None
    if not s:
        raise HTTPException(404, "Subject not found")
    if body.teacher_id and not t:
        raise HTTPException(404, "Faculty account not found or inactive")
    p = {
        **body.model_dump(exclude={"new_subject_code", "uncertain"}),
        "subject_code": s.code,
        "teacher_name": t.full_name if t else None,
        "errors": [],
        "warnings": [],
    }
    tt.check_periods([p], catalog, _other_slots(db, set()))
    if p["errors"]:
        raise HTTPException(409, "; ".join(p["errors"]))
    st_t = time.fromisoformat(p["start_time"])
    et_t = time.fromisoformat(p["end_time"])
    ctype = p.get("class_type") or tt._class_type_for("", s, p.get("room"), st_t, et_t)
    slot = TimetableSlot(
        department=p["department"], semester=p["semester"], section=p["section"],
        weekday=p["weekday"], start_time=st_t,
        end_time=et_t, subject_id=p["subject_id"],
        teacher_id=p["teacher_id"], room=p["room"],
        class_type=ctype,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot_out(slot)


@router.put("/slots/{slot_id}")
def update_slot(slot_id: int, body: PeriodIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    slot = db.get(TimetableSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Timetable slot not found")
    catalog = _catalog(db)
    subjects = {s.id: s for s in catalog.subjects}
    teachers = {u.id: u for u in catalog.teachers}
    s = subjects.get(body.subject_id) if body.subject_id else None
    t = teachers.get(body.teacher_id) if body.teacher_id else None
    if not s:
        raise HTTPException(404, "Subject not found")
    if body.teacher_id and not t:
        raise HTTPException(404, "Faculty account not found or inactive")
    p = {
        **body.model_dump(exclude={"new_subject_code", "uncertain"}),
        "subject_code": s.code,
        "teacher_name": t.full_name if t else None,
        "errors": [],
        "warnings": [],
    }
    tt.check_periods([p], catalog, _other_slots(db, set(), exclude_slot_id=slot_id))
    if p["errors"]:
        raise HTTPException(409, "; ".join(p["errors"]))
    slot.department = p["department"]
    slot.semester = p["semester"]
    slot.section = p["section"]
    st_t = time.fromisoformat(p["start_time"])
    et_t = time.fromisoformat(p["end_time"])
    slot.weekday = p["weekday"]
    slot.start_time = st_t
    slot.end_time = et_t
    slot.subject_id = p["subject_id"]
    slot.teacher_id = p["teacher_id"]
    slot.room = p["room"]
    slot.class_type = p.get("class_type") or tt._class_type_for("", s, p.get("room"), st_t, et_t)
    db.commit()
    db.refresh(slot)
    return slot_out(slot)


@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: int, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    slot = db.get(TimetableSlot, slot_id)
    if not slot:
        raise HTTPException(404, "Timetable slot not found")
    db.delete(slot)
    db.commit()
    return {"message": "Timetable period deleted. Any past attendance sessions remain intact."}


@router.delete("/class")
def delete_class_timetable(
    department: str,
    semester: int = Query(ge=1, le=8),
    section: str = Query(min_length=1),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    n = db.query(TimetableSlot).filter_by(
        department=department.upper(), semester=semester, section=section.upper()
    ).delete()
    db.commit()
    if not n:
        raise HTTPException(404, "This class has no timetable")
    return {"message": f"Removed {n} periods. Sessions already held are kept."}


# ---------------------------------------------------------------- today, live schedule & start attendance
def _session_for(db: Session, s: TimetableSlot, day):
    return db.query(ClassSession).filter_by(
        subject_id=s.subject_id, section=s.section, session_date=day, start_time=s.start_time
    ).first()


def _minutes_diff(a: time, b: time) -> int:
    return (b.hour * 60 + b.minute) - (a.hour * 60 + a.minute)


@router.get("/today")
def today_periods(user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    current_dt = now()
    day = current_dt.date()
    cur_t = current_dt.time()
    q = db.query(TimetableSlot).filter(TimetableSlot.weekday == day.weekday())
    scope = Scope(db, user)
    cond = _visible(db, user)
    if cond is not None:
        q = q.filter(cond)
    slots = q.order_by(TimetableSlot.start_time, TimetableSlot.section).all()
    student_counts = {
        (d, sem, sec): cnt
        for d, sem, sec, cnt in db.execute(
            select(Student.department, Student.semester, Student.section, func.count(Student.id))
            .where(Student.status == "active")
            .group_by(Student.department, Student.semester, Student.section)
        ).all()
    }
    out = []
    for s in slots:
        cs = _session_for(db, s, day)
        item = slot_out(s)
        item["is_now"] = s.start_time <= cur_t <= s.end_time
        item["minutes_until"] = _minutes_diff(cur_t, s.start_time) if cur_t < s.start_time else None
        item["eligible_students"] = student_counts.get((s.department, s.semester, s.section), 0)
        item["duplicate_session_exists"] = cs is not None
        item["can_start"] = bool(scope.is_admin or s.teacher_id == user.id or scope.subject_section_ok(s.subject_id, s.section))
        item["session"] = None if cs is None else {"id": cs.id, "status": cs.status}
        out.append(item)
    return {
        "date": day,
        "day_name": tt.DAY_NAMES[day.weekday()],
        "current_time": cur_t.strftime("%H:%M"),
        "items": out,
    }


@router.get("/now")
def current_schedule(user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Identify which subject/faculty/class is scheduled right now or upcoming today."""
    data = today_periods(user=user, db=db)
    active_now = [it for it in data["items"] if it["is_now"]]
    upcoming = [it for it in data["items"] if it["minutes_until"] is not None]
    return {
        "date": data["date"],
        "day_name": data["day_name"],
        "current_time": data["current_time"],
        "active_now": active_now,
        "upcoming": upcoming,
    }


@router.post("/slots/{slot_id}/start")
def start_from_slot(slot_id: int, user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Open today's attendance session for this timetable period (creates it the first time)."""
    s = db.get(TimetableSlot, slot_id)
    if s is None:
        raise HTTPException(404, "Timetable period not found")
    scope = Scope(db, user)
    if not (scope.is_admin or s.teacher_id == user.id or scope.subject_section_ok(s.subject_id, s.section)):
        raise HTTPException(403, "This period is not assigned to you")
    day = today()
    if s.weekday != day.weekday():
        raise HTTPException(409, f"This period is on {tt.DAY_NAMES[s.weekday]}, not today")
    cs = _session_for(db, s, day)
    if cs is not None:
        if cs.status == "cancelled":
            raise HTTPException(409, "Today's session for this period was cancelled")
        return {"created": False, "session": session_out(db, cs)}
    if s.teacher_id == user.id and not scope.subject_section_ok(s.subject_id, s.section):
        db.add(TeacherAssignment(teacher_id=user.id, subject_id=s.subject_id, section=s.section))
        db.commit()
    cs = create_class_session(db, user, s.subject, s.section, day, s.start_time, None)
    return {"created": True, "session": session_out(db, cs)}
