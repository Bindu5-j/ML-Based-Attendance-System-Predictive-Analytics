"""Attendance percentages and attendance-shortage prediction.

RULES (shown to faculty on the Predictions page too):
  * Only CLOSED sessions count. Active (unfinished) and cancelled sessions are ignored.
  * attendance % = classes attended / classes held x 100
  * Excused absences (approved absence requests) are either removed from "classes held"
    (setting excused_counts_as = "excluded", the default) or counted as attended ("present").

PREDICTION (transparent baseline, always available):
  expected future attendance rate = 0.6 x (rate over the last 5 classes) + 0.4 x (overall rate)
  projected final % = (attended + expected_rate x remaining) / (held + remaining)
  remaining = subject.planned_sessions - classes held so far
  risk: critical = cannot reach threshold even attending every remaining class
        high     = projected final % below threshold
        medium   = currently below threshold, or projected within `risk_margin` of it
        low      = otherwise
If a trained model file exists (ml/train_model.py or the website's Model comparison page), it ADDS a
shortage probability (the best of Logistic Regression / Decision Tree / Random Forest) and a Linear
Regression predicted end-of-semester % next to the baseline - it never silently replaces the baseline,
and its training-data source (real or synthetic) is reported.
"""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Attendance, ClassSession, Student, Subject
from . import app_settings
from .model_lab import features as model_features
from .patterns import weekday_gap

RECENT_WINDOW = 5


@dataclass
class Counter:
    present: int = 0
    absent: int = 0
    excused: int = 0
    history: list = field(default_factory=list)  # chronological statuses
    weekdays: list = field(default_factory=list)  # weekday of each class, same order

    def add(self, status: str, weekday: int = 0) -> None:
        setattr(self, status, getattr(self, status) + 1)
        self.history.append(status)
        self.weekdays.append(weekday)

    @property
    def held(self) -> int:
        return self.present + self.absent + self.excused

    def counted(self, excused_mode: str) -> tuple[int, int]:
        """(attended, held) after applying the excused-absence rule."""
        if excused_mode == "present":
            return self.present + self.excused, self.held
        return self.present, self.present + self.absent


def _recent_rate(history: list, excused_mode: str, window: int = RECENT_WINDOW) -> float | None:
    if excused_mode == "excluded":
        history = [h for h in history if h != "excused"]
    recent = history[-window:]
    if not recent:
        return None
    return sum(1 for h in recent if h in ("present", "excused")) / len(recent)


def _consecutive_absences(history: list) -> int:
    count = 0
    for h in reversed(history):
        if h == "absent":
            count += 1
        elif h == "present":
            break
    return count


def _round(x):
    return None if x is None else round(x, 1)


def evaluate(attended: int, held: int, remaining: int, recent_rate: float | None,
             threshold: float, margin: float) -> dict:
    """Core maths for one subject or for a student's overall attendance."""
    out = {
        "held": held, "attended": attended, "remaining_sessions": remaining,
        "percent": None, "projected_percent": None, "max_possible_percent": None,
        "classes_needed": None, "can_miss": None, "risk_level": "unknown",
    }
    if held == 0:
        return out
    pct = attended / held * 100
    overall_rate = attended / held
    expected = overall_rate if recent_rate is None else 0.6 * recent_rate + 0.4 * overall_rate
    projected = (attended + expected * remaining) / (held + remaining) * 100
    max_possible = (attended + remaining) / (held + remaining) * 100
    out.update(percent=_round(pct), projected_percent=_round(projected), max_possible_percent=_round(max_possible))

    if pct < threshold:
        if threshold >= 100:
            out["classes_needed"] = None
        else:
            out["classes_needed"] = max(0, math.ceil((threshold * held - 100 * attended) / (100 - threshold)))
    else:
        out["can_miss"] = max(0, math.floor(100 * attended / threshold - held))

    if max_possible < threshold:
        risk = "critical"
    elif projected < threshold:
        risk = "high"
    elif pct < threshold or projected < threshold + margin:
        risk = "medium"
    else:
        risk = "low"
    out["risk_level"] = risk
    return out


# ---------------------------------------------------------------- optional trained model
_MODEL_CACHE: dict = {"mtime": None, "model": None, "meta": None}


def load_bundle() -> dict | None:
    """{"classifier", "regressor" (or None), "meta"} from the model file, cached until the file changes."""
    path: Path = settings.RISK_MODEL_PATH
    if not path.exists():
        _MODEL_CACHE.update(mtime=None, model=None, meta=None)
        return None
    mtime = path.stat().st_mtime
    if _MODEL_CACHE["mtime"] != mtime:
        import joblib  # imported lazily so the API starts even without scikit-learn
        try:
            raw = joblib.load(path)
        except Exception:  # noqa: BLE001 - a broken or incompatible file must not break the API
            _MODEL_CACHE.update(mtime=mtime, model=None, meta=None)
            return None
        if raw.get("version") == 2:
            bundle = {"classifier": raw["classifier"], "regressor": raw.get("regressor"), "meta": raw.get("meta", {})}
        else:  # Update 1-4 format: logistic regression only, 4 features
            bundle = {"classifier": raw["model"], "regressor": None, "meta": raw.get("meta", {})}
        _MODEL_CACHE.update(mtime=mtime, model=bundle, meta=bundle["meta"])
    return _MODEL_CACHE["model"]


def load_model():  # kept for older callers: (classifier, meta)
    b = load_bundle()
    return (b["classifier"], b["meta"]) if b else (None, None)


def _predict(bundle, feats: list[float]) -> tuple[float | None, float | None]:
    """(shortage probability, predicted final %) - each model gets as many features as it was trained with."""
    if bundle is None:
        return None, None
    clf, reg = bundle["classifier"], bundle["regressor"]
    n = getattr(clf, "n_features_in_", len(feats))
    prob = float(clf.predict_proba([feats[:n]])[0][1])
    pred = None
    if reg is not None:
        pred = float(min(100.0, max(0.0, reg.predict([feats[:getattr(reg, "n_features_in_", len(feats))]])[0])))
    return round(prob, 3), (round(pred, 1) if pred is not None else None)


def model_info() -> dict:
    b = load_bundle()
    if b is None:
        return {"available": False, "description": "No trained model - transparent baseline only. "
                                                    "Compare and train models on the Model comparison page "
                                                    "or with backend/ml/train_model.py."}
    return {"available": True, **(b["meta"] or {})}


# ---------------------------------------------------------------- batch reports
def student_reports(db: Session, students: list[Student], subject_scope=None) -> list[dict]:
    """subject_scope: optional function(student) -> set of subject ids (or None for all). A teacher's
    reports pass Scope.subjects_for, so their percentages and predictions cover only their own subjects."""
    if not students:
        return []
    cfg = app_settings.typed(db)
    threshold, margin, mode = cfg["attendance_threshold"], cfg["risk_margin"], cfg["excused_counts_as"]
    ids = [s.id for s in students]

    rows = db.execute(
        select(Attendance.student_id, Attendance.status, ClassSession.subject_id, ClassSession.session_date)
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .where(ClassSession.status == "closed", Attendance.student_id.in_(ids))
        .order_by(ClassSession.session_date, ClassSession.start_time, ClassSession.id)
    ).all()

    subjects = {s.id: s for s in db.query(Subject).all()}
    allowed = {st.id: (subject_scope(st) if subject_scope else None) for st in students}
    per: dict[int, dict[int, Counter]] = {sid: {} for sid in ids}
    overall_hist: dict[int, list] = {sid: [] for sid in ids}
    overall_days: dict[int, list] = {sid: [] for sid in ids}
    for student_id, status, subject_id, session_date in rows:
        if allowed[student_id] is not None and subject_id not in allowed[student_id]:
            continue
        per[student_id].setdefault(subject_id, Counter()).add(status, session_date.weekday())
        overall_hist[student_id].append(status)
        overall_days[student_id].append(session_date.weekday())

    bundle = load_bundle()
    reports = []
    for st in students:
        counters = per[st.id]
        # subjects of the student's class are listed even before the first class is held
        for sub in subjects.values():
            if sub.department == st.department and sub.semester == st.semester and \
                    (allowed[st.id] is None or sub.id in allowed[st.id]):
                counters.setdefault(sub.id, Counter())

        subject_reports = []
        tot_att = tot_held = tot_remaining = 0
        tot_present = tot_absent = tot_excused = 0
        for subject_id, c in sorted(counters.items(), key=lambda kv: subjects[kv[0]].code):
            sub = subjects[subject_id]
            attended, held = c.counted(mode)
            remaining = max(sub.planned_sessions - c.held, 0)
            recent_s = _recent_rate(c.history, mode)
            ev = evaluate(attended, held, remaining, recent_s, threshold, margin)
            prob = pred = None
            if bundle is not None and ev["percent"] is not None and held >= 3:
                prob, pred = _predict(bundle, model_features(
                    ev["percent"], recent_s, _consecutive_absences(c.history), c.held / max(sub.planned_sessions, c.held),
                    weekday_gap(list(zip(c.weekdays, c.history)))))
            ev.update(shortage_probability=prob, ml_predicted_percent=pred)
            subject_reports.append({
                "subject_id": sub.id, "code": sub.code, "name": sub.name,
                "planned_sessions": sub.planned_sessions,
                "present": c.present, "absent": c.absent, "excused": c.excused,
                "consecutive_absences": _consecutive_absences(c.history), **ev,
            })
            tot_att += attended
            tot_held += held
            tot_remaining += remaining
            tot_present += c.present
            tot_absent += c.absent
            tot_excused += c.excused

        recent = _recent_rate(overall_hist[st.id], mode, window=10)
        overall = evaluate(tot_att, tot_held, tot_remaining, recent, threshold, margin)
        consec = _consecutive_absences(overall_hist[st.id])
        overall.update(present=tot_present, absent=tot_absent, excused=tot_excused,
                       consecutive_absences=consec, recent_rate=None if recent is None else round(recent, 2),
                       shortage_probability=None, ml_predicted_percent=None)
        if bundle is not None and overall["percent"] is not None:
            elapsed = tot_held / (tot_held + tot_remaining) if (tot_held + tot_remaining) else 1.0
            overall["shortage_probability"], overall["ml_predicted_percent"] = _predict(bundle, model_features(
                overall["percent"], recent, consec, elapsed,
                weekday_gap(list(zip(overall_days[st.id], overall_hist[st.id])))))

        reports.append({
            "student_id": st.id, "usn": st.usn, "full_name": st.full_name,
            "department": st.department, "semester": st.semester, "section": st.section,
            "threshold": threshold, "overall": overall, "subjects": subject_reports,
        })
    return reports


def explain_rules(db: Session) -> dict:
    cfg = app_settings.typed(db)
    return {
        "threshold": cfg["attendance_threshold"],
        "risk_margin": cfg["risk_margin"],
        "excused_counts_as": cfg["excused_counts_as"],
        "formula": "attendance % = classes attended / classes held x 100 (closed sessions only)",
        "baseline": "projected % assumes future attendance = 0.6 x last-5-class rate + 0.4 x overall rate",
        "risk_levels": {
            "critical": "cannot reach the threshold even by attending every remaining planned class",
            "high": "projected end-of-semester attendance is below the threshold",
            "medium": "currently below the threshold, or projected within the risk margin of it",
            "low": "on track",
            "unknown": "no closed classes yet",
        },
        "model": {k: v for k, v in model_info().items() if k not in ("predicted_vs_actual", "by_profile")},
        "limitations": "Projections assume the subject's planned_sessions value is correct and that recent "
                       "behaviour continues. They are estimates, not guarantees.",
    }


def to_json(x) -> str:  # helper for debugging / exports
    return json.dumps(x, default=str)
