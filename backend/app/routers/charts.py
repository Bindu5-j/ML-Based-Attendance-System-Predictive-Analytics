"""Predictive analytics for the website: the six dashboard graphs, absence patterns, model comparison and the
synthetic test dataset. Teachers see only their own classes and subjects; the admin sees everything."""
import threading
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Student, Subject, User
from ..scope import Scope
from ..security import STAFF, require_roles
from ..services import analytics, app_settings, model_lab, patterns, synthetic, synthetic_history as sh
from .insights import _students

router = APIRouter(prefix="/analytics", tags=["analytics"])
RISKS = ["critical", "high", "medium", "low", "unknown"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_training = threading.Lock()


def _pct(present: int, absent: int, excused: int, mode: str):
    num, den = (present + excused, present + absent + excused) if mode == "present" else (present, present + absent)
    return round(num / den * 100, 1) if den else None


def _scoped(db, user, department, semester, section):
    scope = Scope(db, user)
    return scope, _students(db, department, semester, section, scope=scope)


@router.get("/charts")
def charts(department: str | None = None, semester: int | None = Query(None, ge=1, le=8),
           section: str | None = None, subject_id: int | None = Query(None, gt=0),
           include_synthetic: bool = Query(False),
           user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Data for the six graphs. Reads verified attendance by default; when include_synthetic=true,
    overlays SYNTHETIC_TEST_DATA in memory strictly for analytics validation and tags the response clearly."""
    cfg = app_settings.typed(db)
    mode, threshold = cfg["excused_counts_as"], cfg["attendance_threshold"]
    scope, students = _scoped(db, user, department, semester, section)
    code = None
    if subject_id:
        sub = db.get(Subject, subject_id)
        if sub is None or (not scope.is_admin and sub.id not in scope.subject_ids):
            raise HTTPException(404, "Subject not found")
        code = sub.code

    syn_avail = sh.synthetic_count_for_scope(db, students)
    v_cnt = s_cnt = 0
    if include_synthetic and syn_avail > 0:
        combined_rows, v_cnt, s_cnt = sh.combined_attendance_rows(db, students, subject_scope=scope.subjects_for)
        subjects_map = {s.id: s for s in db.query(Subject).all()}
        recs = {st.id: [] for st in students}
        for sid, status, sub_id, s_date in combined_rows:
            sub = subjects_map.get(sub_id)
            if sub:
                recs[sid].append((s_date, sub.code, sub.name, status))
        ov = sh.overlay_student_reports(db, students, subject_scope=scope.subjects_for)
        reports = ov["reports"]
    else:
        recs = patterns.student_records(db, students, scope.subjects_for)
        reports = analytics.student_reports(db, students, subject_scope=scope.subjects_for)

    month = defaultdict(lambda: [0, 0, 0])
    subj = defaultdict(lambda: [0, 0, 0])
    names = {}
    day = defaultdict(lambda: [0, 0])
    tot = [0, 0, 0]
    idx = {"present": 0, "absent": 1, "excused": 2}
    for items in recs.values():
        for d, c, name, status in items:
            if code and c != code:
                continue
            i = idx[status]
            month[(d.year, d.month)][i] += 1
            subj[c][i] += 1
            names[c] = name
            tot[i] += 1
            if status != "excused":
                day[d.weekday()][0] += 1
                day[d.weekday()][1] += int(status == "absent")

    monthly = []
    if month:
        (y, m), last = min(month), max(month)
        while (y, m) <= last:
            p, a, e = month.get((y, m), [0, 0, 0])
            monthly.append({"month": f"{y}-{m:02d}", "label": f"{MONTHS[m - 1]} {y}", "present": p, "absent": a,
                            "excused": e, "percent": _pct(p, a, e, mode)})
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        monthly = monthly[-12:]

    risk = {r: 0 for r in RISKS}
    pva = defaultdict(lambda: {"actual": [], "projected": [], "ml": []})
    for r in reports:
        entries = [s for s in r["subjects"] if s["code"] == code] if code else None
        level = (entries[0]["risk_level"] if entries else "unknown") if code else r["overall"]["risk_level"]
        risk[level] += 1
        for s in r["subjects"]:
            if (code and s["code"] != code) or s["percent"] is None:
                continue
            pva[s["code"]]["actual"].append(s["percent"])
            pva[s["code"]]["projected"].append(s["projected_percent"])
            if s.get("ml_predicted_percent") is not None:
                pva[s["code"]]["ml"].append(s["ml_predicted_percent"])
            names[s["code"]] = s["name"]
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    info = analytics.model_info()
    return {
        "threshold": threshold, "excused_counts_as": mode, "students": len(students),
        "scope": "all classes" if scope.is_admin else "your classes and subjects",
        "monthly": monthly,
        "subjects": [{"code": c, "name": names[c], "present": v[0], "absent": v[1], "excused": v[2],
                      "percent": _pct(*v, mode)} for c, v in sorted(subj.items())],
        "present_absent": {"present": tot[0], "absent": tot[1], "excused": tot[2], "percent": _pct(*tot, mode)},
        "weekday": [{"weekday": k, "day": patterns.DAY_NAMES[k], "classes": c, "absent": a,
                     "absence_rate": round(a / c * 100, 1) if c else None} for k, (c, a) in sorted(day.items())],
        "risk_distribution": [{"level": k, "students": v} for k, v in risk.items()],
        "predicted_vs_actual": [{"code": c, "name": names[c], "students": len(v["actual"]),
                                 "actual": mean(v["actual"]), "projected": mean(v["projected"]),
                                 "ml_predicted": mean(v["ml"])} for c, v in sorted(pva.items())],
        "model": {"available": info["available"], "synthetic": bool(info.get("synthetic")) or
                  str(info.get("data_source", "")).startswith("synthetic"), "data_source": info.get("data_source")},
        "synthetic_available": syn_avail,
        "includes_synthetic": bool(include_synthetic and s_cnt > 0),
        "data_label": sh.SYNTHETIC_LABEL if (include_synthetic and s_cnt > 0) else "VERIFIED_ONLY",
        "synthetic_notice": sh.SYNTHETIC_NOTICE if (include_synthetic and s_cnt > 0) else None,
        "verified_records": v_cnt,
        "synthetic_records": s_cnt,
    }


@router.get("/patterns")
def absence_patterns(department: str | None = None, semester: int | None = Query(None, ge=1, le=8),
                     section: str | None = None, type: str | None = Query(None, pattern="^(weekday|subject|repeated|streak)$"),
                     include_synthetic: bool = Query(False),
                     user: User = Depends(require_roles(*STAFF)), db: Session = Depends(get_db)):
    """Students whose own records show a weekday, subject or repeated-absence pattern."""
    scope, students = _scoped(db, user, department, semester, section)
    syn_avail = sh.synthetic_count_for_scope(db, students)
    v_cnt = s_cnt = 0
    if include_synthetic and syn_avail > 0:
        found, v_cnt, s_cnt = sh.overlay_student_patterns(db, students, scope.subjects_for)
    else:
        found = patterns.student_patterns(db, students, scope.subjects_for)
    by_id = {s.id: s for s in students}
    items = []
    for sid, res in found.items():
        fs = [f for f in res["findings"] if not type or f["type"] == type]
        if not fs:
            continue
        s = by_id[sid]
        items.append({"student_id": sid, "usn": s.usn, "full_name": s.full_name,
                      "class": f"{s.department} {s.semester}{s.section}", "classes": res["classes"],
                      "absence_rate": res["absence_rate"], "findings": fs, "weekdays": res["weekdays"]})
    items.sort(key=lambda i: (-sum(f["strength"] == "strong" for f in i["findings"]), -i["absence_rate"]))
    counts = defaultdict(int)
    for i in items:
        for f in i["findings"]:
            counts[f["type"]] += 1
    return {
        "rules": patterns.RULES, "students_checked": len(students), "items": items, "counts": dict(counts),
        "synthetic_available": syn_avail,
        "includes_synthetic": bool(include_synthetic and s_cnt > 0),
        "data_label": sh.SYNTHETIC_LABEL if (include_synthetic and s_cnt > 0) else "VERIFIED_ONLY",
        "synthetic_notice": sh.SYNTHETIC_NOTICE if (include_synthetic and s_cnt > 0) else None,
        "verified_records": v_cnt,
        "synthetic_records": s_cnt,
    }


# ---------------------------------------------------------------- model comparison
@router.get("/models")
def model_comparison(_: User = Depends(require_roles(*STAFF))):
    return analytics.model_info()


class TrainIn(BaseModel):
    source: str = Field(pattern="^(synthetic|real)$")
    students: int = Field(default=300, ge=40, le=2000)
    seed: int = Field(default=7, ge=0, le=10_000)


@router.post("/models/train")
def train_models(body: TrainIn, _: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Compare Linear Regression, Logistic Regression, Decision Tree and Random Forest; save the chosen model.
    Synthetic data is generated in memory and never stored in the database."""
    if not _training.acquire(blocking=False):
        raise HTTPException(409, "Models are already being trained. Wait a moment.")
    try:
        cfg = app_settings.typed(db)
        meta = model_lab.train(body.source, cfg["attendance_threshold"], settings.RISK_MODEL_PATH, db=db,
                               n_students=body.students, seed=body.seed, mode=cfg["excused_counts_as"])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    finally:
        _training.release()
    return {"available": True, **meta}


@router.delete("/models")
def remove_model(_: User = Depends(require_roles("admin"))):
    """Go back to the baseline only (for example after a synthetic demo)."""
    path = settings.RISK_MODEL_PATH
    if path.exists():
        path.unlink()
    analytics.load_bundle()
    return {"available": False, "message": "Model removed. Predictions use the baseline rule only."}


@router.get("/synthetic-demo")
def synthetic_demo(students: int = Query(48, ge=8, le=400), seed: int = Query(7, ge=0, le=10_000),
                   _: User = Depends(require_roles(*STAFF))):
    """Pattern-based test: simulated students with planted patterns, and what the analysis found.
    Generated in memory for this request; nothing is saved and real records are not touched."""
    data = synthetic.generate(students, seed)
    rows = []
    recovery = defaultdict(lambda: {"students": 0, "found": 0})
    day = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for s in data["students"]:
        recs = synthetic.records(data, s)
        res = patterns.analyse(recs)
        pres = sum(1 for x in s["statuses"] if x == "present")
        f = res["findings"]
        if s["profile"] == "monday_absentee":
            found = any(x["type"] == "weekday" and x["weekday"] == 0 for x in f)
        elif s["profile"] == "weekend_absentee":
            found = any(x["type"] == "weekday" and x["weekday"] == 5 for x in f)
        elif s["profile"] == "subject_avoider":
            found = any(x["type"] == "subject" and x["subject_code"] == s["avoided_subject"] for x in f)
        elif s["profile"] == "regular":
            found = not f  # nothing should be flagged
        else:
            found = bool(f)
        recovery[s["profile"]]["students"] += 1
        recovery[s["profile"]]["found"] += int(found)
        for w in res["weekdays"]:
            day[s["profile"]][w["weekday"]][0] += w["classes"]
            day[s["profile"]][w["weekday"]][1] += w["absent"]
        rows.append({"id": s["id"], "profile": s["profile"], "planted": synthetic.PROFILE_TEXT[s["profile"]],
                     "avoided_subject": s["avoided_subject"], "percent": round(pres / len(s["statuses"]) * 100, 1),
                     "findings": f, "as_expected": found, "synthetic": True})
    expect = {"regular": "no pattern flagged", "monday_absentee": "Monday pattern found",
              "weekend_absentee": "Saturday pattern found", "subject_avoider": "the avoided subject found"}
    return {
        "synthetic": True, "description": data["description"],
        "notice": "SYNTHETIC TEST DATA - simulated students only. Not stored in the database; real attendance "
                  "is never read or changed.",
        "students": rows,
        "recovery": [{"profile": p, "planted": synthetic.PROFILE_TEXT[p], "expected": expect.get(p, "a pattern found"),
                      **recovery[p]} for p in synthetic.PROFILES if recovery[p]["students"]],
        "weekday_by_profile": {p: [{"day": patterns.DAY_NAMES[k], "absence_rate": round(a / c * 100, 1)}
                                   for k, (c, a) in sorted(v.items())] for p, v in day.items()},
        "rules": patterns.RULES,
    }
