"""Model comparison for attendance prediction (used by ml/train_model.py and the website's Model comparison page).

What is predicted, part-way through a subject (after 5, 10, 15 ... classes):
  * the FINAL attendance % for that student and subject       (regression)
  * whether the student will FINISH below the threshold        (classification = "shortage")

Candidates
  Baseline rule        the transparent projection in services/analytics.py (always available)
  Linear Regression    predicts the final %; "shortage" when the predicted % is below the threshold
  Logistic Regression  shortage probability
  Decision Tree        shortage probability (depth 5)
  Random Forest        shortage probability (150 trees, depth 8)

Honest testing
  * Students are split 75% / 25%. The 25% test students are never seen in training, so snapshots of the same
    student cannot leak between training and testing.
  * 5-fold cross-validation (also grouped by student) on the training students picks the classifier with the
    best F1 score; the test set then reports how all candidates do on unseen students.
  * The source of the data (real records or synthetic) is stored with the model and shown everywhere.
"""
import random
from datetime import datetime
from pathlib import Path

import numpy as np

from . import synthetic
from .patterns import weekday_gap

FEATURES = ["current attendance rate", "rate over the last 5 classes", "consecutive absences (÷10)",
            "share of the semester elapsed", "worst-weekday absence gap"]
CUTS = (5, 10, 15, 20, 25, 30, 40, 50)
MIN_SAMPLES = 40
RECENT_WINDOW = 5
CLASSIFIERS = ("logistic_regression", "decision_tree", "random_forest")
NAMES = {"baseline": "Baseline rule", "linear_regression": "Linear Regression",
         "logistic_regression": "Logistic Regression", "decision_tree": "Decision Tree",
         "random_forest": "Random Forest"}


def features(percent: float, recent_rate: float | None, consecutive: int, elapsed: float, gap: float) -> list[float]:
    """The model's input. services/analytics.py calls this too - training and prediction must match."""
    rate = percent / 100.0
    return [rate, rate if recent_rate is None else recent_rate, min(consecutive, 10) / 10.0,
            max(0.0, min(1.0, elapsed)), max(0.0, min(1.0, gap))]


def _counted(statuses, mode):
    present = sum(1 for x in statuses if x == "present")
    excused = sum(1 for x in statuses if x == "excused")
    absent = sum(1 for x in statuses if x == "absent")
    return (present + excused, present + absent + excused) if mode == "present" else (present, present + absent)


def _recent(statuses, mode):
    h = [x for x in statuses if x != "excused"] if mode == "excluded" else list(statuses)
    h = h[-RECENT_WINDOW:]
    return sum(1 for x in h if x in ("present", "excused")) / len(h) if h else None


def _streak(statuses):
    n = 0
    for x in reversed(statuses):
        if x == "absent":
            n += 1
        elif x == "present":
            break
    return n


def snapshots(items: list[tuple[int, str]], planned: int, threshold: float, mode: str = "excluded"):
    """items: one finished student-subject history as (weekday, status).
    Yields (features, shortage_label, final_percent, baseline_flag, baseline_projected_percent)."""
    from .analytics import evaluate  # local import: analytics imports this module

    statuses = [s for _, s in items]
    f_att, f_held = _counted(statuses, mode)
    if f_held == 0:
        return
    final = f_att / f_held * 100
    total = max(planned, len(items))
    for k in CUTS:
        if k >= len(items):
            break
        part = items[:k]
        st = [s for _, s in part]
        att, held = _counted(st, mode)
        if held == 0:
            continue
        recent = _recent(st, mode)
        ev = evaluate(att, held, max(total - k, 0), recent, threshold, 5.0)
        yield (features(att / held * 100, recent, _streak(st), k / total, weekday_gap(part)),
               int(final < threshold), final, int(ev["risk_level"] in ("high", "critical")), ev["projected_percent"])


# ---------------------------------------------------------------- datasets
def synthetic_series(n_students: int, seed: int = 7):
    """[(group, profile, items, planned)] - one entry per simulated student and subject."""
    data = synthetic.generate(n_students, seed)
    out = []
    for s in data["students"]:
        per: dict[str, list] = {}
        for (d, code), status in zip(data["classes"], s["statuses"]):
            per.setdefault(code, []).append((d.weekday(), status))
        for code, items in per.items():
            out.append((s["id"], s["profile"], items, len(items)))
    return out, data["description"]


def real_series(db, mode: str):
    """Finished subjects only (all planned classes held) - otherwise the final outcome is unknown."""
    from sqlalchemy import select

    from ..models import Attendance, ClassSession, Subject
    rows = db.execute(select(Attendance.student_id, ClassSession.subject_id, ClassSession.session_date, Attendance.status)
                      .join(ClassSession, ClassSession.id == Attendance.session_id)
                      .where(ClassSession.status == "closed")
                      .order_by(ClassSession.session_date, ClassSession.start_time, ClassSession.id)).all()
    planned = {s.id: s.planned_sessions for s in db.query(Subject).all()}
    series: dict = {}
    for student_id, subject_id, d, status in rows:
        series.setdefault((student_id, subject_id), []).append((d.weekday(), status))
    out = [(f"student-{sid}", None, items, planned[sub]) for (sid, sub), items in series.items()
           if len(items) >= planned[sub]]
    return out, f"historical attendance records ({len(out)} finished student-subject histories)"


def build(series, threshold: float, mode: str = "excluded"):
    X, y, final, base_flag, base_proj, groups, profiles = [], [], [], [], [], [], []
    for group, profile, items, planned in series:
        for f, label, fin, bf, bp in snapshots(items, planned, threshold, mode):
            X.append(f), y.append(label), final.append(fin), base_flag.append(bf), base_proj.append(bp)
            groups.append(group), profiles.append(profile)
    return (np.array(X, dtype=float), np.array(y), np.array(final, dtype=float), np.array(base_flag),
            np.array(base_proj, dtype=float), np.array(groups), np.array(profiles, dtype=object))


# ---------------------------------------------------------------- models
def _make(name: str):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier
    if name == "linear_regression":
        return LinearRegression()
    if name == "logistic_regression":
        return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))
    if name == "decision_tree":
        return DecisionTreeClassifier(max_depth=5, min_samples_leaf=10, class_weight="balanced", random_state=0)
    if name == "random_forest":
        return RandomForestClassifier(n_estimators=150, max_depth=8, min_samples_leaf=5, class_weight="balanced",
                                      random_state=0, n_jobs=-1)
    raise ValueError(name)


def _cls_scores(y_true, pred, prob=None) -> dict:
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
    out = {"accuracy": accuracy_score(y_true, pred), "precision": precision_score(y_true, pred, zero_division=0),
           "recall": recall_score(y_true, pred, zero_division=0), "f1": f1_score(y_true, pred, zero_division=0),
           "roc_auc": None}
    if prob is not None and len(set(y_true)) == 2:
        out["roc_auc"] = roc_auc_score(y_true, prob)
    return {k: (None if v is None else round(float(v), 3)) for k, v in out.items()}


def _reg_scores(y_true, pred) -> dict:
    err = np.asarray(pred, dtype=float) - y_true
    ss_tot = float(((y_true - y_true.mean()) ** 2).sum()) or 1.0
    return {"mae": round(float(np.abs(err).mean()), 2), "rmse": round(float(np.sqrt((err ** 2).mean())), 2),
            "r2": round(1 - float((err ** 2).sum()) / ss_tot, 3)}


def compare(X, y, final, base_flag, base_proj, groups, profiles, threshold: float, seed: int = 42) -> dict:
    from sklearn.model_selection import GroupKFold, GroupShuffleSplit

    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed).split(X, y, groups))
    if len(set(y[tr])) < 2 or len(set(y[te])) < 2:
        raise ValueError("Both outcomes (shortage and no shortage) are needed in the training and test students.")
    n_folds = max(2, min(5, len(set(groups[tr]))))
    folds = list(GroupKFold(n_splits=n_folds).split(X[tr], y[tr], groups[tr]))

    # cross-validated F1 on the training students (used to choose)
    cv = {}
    for name in CLASSIFIERS + ("linear_regression",):
        f1s = []
        for a, b in folds:
            Xa, Xb = X[tr][a], X[tr][b]
            if name == "linear_regression":
                m = _make(name).fit(Xa, final[tr][a])
                pred = (m.predict(Xb) < threshold).astype(int)
            else:
                if len(set(y[tr][a])) < 2:
                    continue
                m = _make(name).fit(Xa, y[tr][a])
                pred = m.predict(Xb)
            f1s.append(_cls_scores(y[tr][b], pred)["f1"])
        cv[name] = (round(float(np.mean(f1s)), 3), round(float(np.std(f1s)), 3)) if f1s else (0.0, 0.0)

    # fit on all training students, score on the unseen test students
    fitted, results = {}, []
    base_te = _cls_scores(y[te], base_flag[te])
    results.append({"key": "baseline", "name": NAMES["baseline"], "task": "both", "cv_f1": None, **base_te,
                    **_reg_scores(final[te], base_proj[te])})
    lin = _make("linear_regression").fit(X[tr], final[tr])
    lin_pred = np.clip(lin.predict(X[te]), 0, 100)
    fitted["linear_regression"] = lin
    results.append({"key": "linear_regression", "name": NAMES["linear_regression"], "task": "both",
                    "cv_f1": cv["linear_regression"][0], "cv_f1_std": cv["linear_regression"][1],
                    **_cls_scores(y[te], (lin_pred < threshold).astype(int)), **_reg_scores(final[te], lin_pred)})
    probs = {}
    for name in CLASSIFIERS:
        m = _make(name).fit(X[tr], y[tr])
        fitted[name] = m
        probs[name] = m.predict_proba(X[te])[:, 1]
        results.append({"key": name, "name": NAMES[name], "task": "shortage", "cv_f1": cv[name][0],
                        "cv_f1_std": cv[name][1], **_cls_scores(y[te], m.predict(X[te]), probs[name]),
                        "mae": None, "rmse": None, "r2": None})

    best = max(CLASSIFIERS, key=lambda n: (cv[n][0], -CLASSIFIERS.index(n)))  # ties -> the simpler model
    best_row = next(r for r in results if r["key"] == best)
    reason = (f"{NAMES[best]} had the best cross-validated F1 score ({cv[best][0]:.3f}) on the training students. "
              f"On the unseen test students it scored F1 {best_row['f1']:.3f} against {base_te['f1']:.3f} for the "
              "baseline rule.")
    if base_te["f1"] >= best_row["f1"]:
        reason += " The baseline rule did as well or better on the test students, so the model adds little here."
    for r in results:
        r["chosen"] = r["key"] == best

    rng = random.Random(0)
    idx = list(range(len(te)))
    rng.shuffle(idx)
    points = [{"actual": round(float(final[te][i]), 1), "linear": round(float(lin_pred[i]), 1),
               "baseline": round(float(base_proj[te][i]), 1), "elapsed": round(float(X[te][i][3]), 2)}
              for i in idx[:300]]

    by_profile = []
    if any(p for p in profiles):
        pred_best = fitted[best].predict(X[te])
        for prof in sorted({p for p in profiles[te] if p}):
            mask = profiles[te] == prof
            pos = int(y[te][mask].sum())
            by_profile.append({
                "profile": prof, "description": synthetic.PROFILE_TEXT.get(prof, ""), "snapshots": int(mask.sum()),
                "shortage_rate": round(pos / int(mask.sum()), 3),
                "flagged_by_model": round(float(pred_best[mask].mean()), 3),
                "accuracy": round(float((pred_best[mask] == y[te][mask]).mean()), 3),
            })

    imp = getattr(fitted["random_forest"], "feature_importances_", None)
    return {
        "fitted": fitted, "best": best,
        "report": {
            "results": results, "chosen": best, "chosen_name": NAMES[best], "reason": reason,
            "regressor": "linear_regression",
            "regressor_note": "Linear Regression predicts the end-of-semester %. Mean absolute error on the test "
                              f"students: {results[1]['mae']} percentage points (baseline rule: {results[0]['mae']}).",
            "samples": int(len(y)), "train_samples": int(len(tr)), "test_samples": int(len(te)),
            "train_students": int(len(set(groups[tr]))), "test_students": int(len(set(groups[te]))),
            "shortage_share": round(float(y.mean()), 3), "cv_folds": n_folds,
            "features": FEATURES,
            "feature_importance": None if imp is None else [round(float(v), 3) for v in imp],
            "predicted_vs_actual": points, "by_profile": by_profile,
        },
    }


def train(source: str, threshold: float, out_path: Path, db=None, n_students: int = 300, seed: int = 7,
          mode: str = "excluded") -> dict:
    """Build the dataset, compare all models, save the chosen classifier + the linear regressor. Returns meta."""
    import joblib
    if source == "synthetic":
        series, description = synthetic_series(n_students, seed)
        data_source = f"synthetic - demo only ({description})"
    else:
        series, description = real_series(db, mode)
        data_source = description
    X, y, final, bf, bp, groups, profiles = build(series, threshold, mode)
    if len(y) < MIN_SAMPLES or len(set(y)) < 2 or len(set(groups)) < 8:
        raise ValueError(f"Not enough data to train honestly: {len(y)} samples from {len(set(groups))} histories "
                         f"({int(y.sum()) if len(y) else 0} shortage cases). Need at least {MIN_SAMPLES} samples with "
                         "both outcomes from 8+ finished student-subject histories. Real records only count once "
                         "a subject's planned classes are all held. Use the synthetic dataset to demonstrate.")
    result = compare(X, y, final, bf, bp, groups, profiles, threshold)
    meta = {
        "version": 2, "data_source": data_source, "synthetic": source == "synthetic",
        "trained_at": datetime.now().isoformat(timespec="seconds"), "threshold": threshold,
        "description": f"{result['report']['chosen_name']} (shortage probability) + Linear Regression "
                       "(predicted end-of-semester %), chosen by comparing 4 models",
        **result["report"],
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"version": 2, "classifier": result["fitted"][result["best"]],
                 "regressor": result["fitted"]["linear_regression"], "meta": meta}, out_path)
    return meta
