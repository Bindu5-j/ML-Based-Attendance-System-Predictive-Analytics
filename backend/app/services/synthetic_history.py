"""Historical SYNTHETIC_TEST_DATA Attendance Generator & Analytics Overlay.

Strictly isolated from verified attendance (`attendance` and `class_sessions` tables):
- Only reads/writes `synthetic_attendance` (every row tagged `SYNTHETIC_TEST_DATA`).
- Never modifies, overwrites, or deletes real attendance records or sessions.
- Never modifies existing ML prediction algorithms (`analytics.py`, `patterns.py`, `model_lab.py`).
- Identifies previous 30 days missing synthetic data, analyses existing synthetic distributions
  (student-wise, subject-wise, weekday-wise, present/absent balance), generates matching
  historical test rows without duplicates, and provides read-only validation overlays.
"""
from collections import defaultdict
from datetime import date, timedelta
import random
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import (
    Attendance,
    ClassSession,
    Student,
    Subject,
    SyntheticAttendance,
    TimetableSlot,
    today,
)
from . import analytics, app_settings, patterns, synthetic
from .model_lab import features as model_features

SYNTHETIC_LABEL = "SYNTHETIC_TEST_DATA"
SYNTHETIC_NOTICE = (
    "INCLUDES SYNTHETIC_TEST_DATA — GENERATED FOR ML TESTING AND ANALYTICS VALIDATION ONLY. "
    "NOT VERIFIED STUDENT ATTENDANCE."
)
DEFAULT_SLOTS = ("09:00", "10:00", "11:05", "13:45")


def _clip(p: float) -> float:
    return min(0.98, max(0.05, p))


def _scoped_students(db: Session, department: str | None = None, semester: int | None = None,
                     section: str | None = None, scope=None) -> list[Student]:
    q = db.query(Student).filter(Student.status == "active")
    if scope is not None:
        q = q.filter(scope.student_filter())
    if department:
        q = q.filter(Student.department == department.upper())
    if semester:
        q = q.filter(Student.semester == semester)
    if section:
        q = q.filter(Student.section == section.upper())
    return q.order_by(Student.usn).all()


# ---------------------------------------------------------------- 1. Missing 30-day window detection
def find_missing_days(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    days: int = 30,
    include_sundays: bool = False,
    department: str | None = None,
    semester: int | None = None,
    section: str | None = None,
) -> dict:
    """Identify which historical dates up to `today()` have no synthetic test records."""
    cur_today = today()
    if start_date and start_date > cur_today:
        raise ValueError("Start date cannot be in the future.")
    end = min(end_date, cur_today) if end_date else cur_today
    if start_date is not None:
        if start_date > end:
            raise ValueError("Start date must be on or before end date.")
        total_days = (end - start_date).days + 1
        if total_days > 90:
            raise ValueError("Date range cannot exceed 90 days.")
        start = start_date
        days = total_days
    else:
        days = max(1, min(days, 90))
        start = end - timedelta(days=days - 1)
    students = _scoped_students(db, department, semester, section)
    student_ids = [s.id for s in students]

    syn_q = select(SyntheticAttendance.session_date, func.count(SyntheticAttendance.id)).where(
        SyntheticAttendance.session_date >= start,
        SyntheticAttendance.session_date <= end,
    )
    if student_ids:
        syn_q = syn_q.where(SyntheticAttendance.student_id.in_(student_ids))
    else:
        syn_q = syn_q.where(SyntheticAttendance.id == -1)
    syn_by_date = dict(db.execute(syn_q.group_by(SyntheticAttendance.session_date)).all())

    real_by_date = dict(
        db.execute(
            select(ClassSession.session_date, func.count(ClassSession.id))
            .where(
                ClassSession.status == "closed",
                ClassSession.session_date >= start,
                ClassSession.session_date <= end,
            )
            .group_by(ClassSession.session_date)
        ).all()
    )

    window_dates = []
    missing_dates = []
    existing_synthetic_dates = []
    for offset in range(days):
        d = start + timedelta(days=offset)
        if not include_sundays and d.weekday() == 6:
            continue
        window_dates.append(d)
        syn_count = syn_by_date.get(d, 0)
        entry = {
            "date": d.isoformat(),
            "weekday": d.weekday(),
            "day_name": patterns.DAY_NAMES[d.weekday()],
            "synthetic_count": syn_count,
            "verified_closed_sessions": real_by_date.get(d, 0),
        }
        if syn_count == 0:
            missing_dates.append(entry)
        else:
            existing_synthetic_dates.append(entry)

    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "window_days": days,
        "include_sundays": include_sundays,
        "active_students": len(students),
        "teaching_days_checked": len(window_dates),
        "missing_count": len(missing_dates),
        "existing_synthetic_days": len(existing_synthetic_dates),
        "missing_dates": missing_dates,
        "existing_synthetic_dates": existing_synthetic_dates,
    }


# ---------------------------------------------------------------- 2. Pattern analysis on existing synthetic data
def analyze_synthetic_patterns(
    db: Session,
    department: str | None = None,
    semester: int | None = None,
    section: str | None = None,
) -> dict:
    """Analyse student-wise, subject-wise, weekday variations & present/absent ratios from existing synthetic rows.
    If no synthetic DB rows exist yet, inspects read-only synthetic.py priors as the statistical baseline.
    """
    students = _scoped_students(db, department, semester, section)
    s_map = {s.id: s for s in students}
    subjects = {sub.id: sub for sub in db.query(Subject).order_by(Subject.code).all()}

    q = select(
        SyntheticAttendance.student_id,
        SyntheticAttendance.subject_id,
        SyntheticAttendance.weekday,
        SyntheticAttendance.status,
    )
    if s_map:
        q = q.where(SyntheticAttendance.student_id.in_(list(s_map.keys())))
    elif department or semester or section:
        q = q.where(SyntheticAttendance.id == -1)

    rows = db.execute(q).all()

    tot_present = 0
    tot_absent = 0
    by_student = defaultdict(lambda: [0, 0])  # [present, total]
    by_subject = defaultdict(lambda: [0, 0])
    by_weekday = defaultdict(lambda: [0, 0])

    for sid, sub_id, wd, st in rows:
        is_p = 1 if st == "present" else 0
        tot_present += is_p
        tot_absent += 1 - is_p
        by_student[sid][0] += is_p
        by_student[sid][1] += 1
        by_subject[sub_id][0] += is_p
        by_subject[sub_id][1] += 1
        by_weekday[wd][0] += is_p
        by_weekday[wd][1] += 1

    total = tot_present + tot_absent
    source = "existing_synthetic_records" if total > 0 else "synthetic_profile_priors"

    # When DB synthetic rows are absent, summarize baseline statistical priors from synthetic.py
    prior = synthetic.generate(n_students=max(40, len(students) or 40), seed=7) if total == 0 else None
    overall_rate = round(tot_present / total, 4) if total > 0 else 0.80

    weekday_rates = []
    if total > 0:
        for wd in range(7):
            p_cnt, t_cnt = by_weekday.get(wd, [0, 0])
            if t_cnt > 0:
                rate = round(p_cnt / t_cnt, 4)
                weekday_rates.append({
                    "weekday": wd,
                    "day": patterns.DAY_NAMES[wd],
                    "classes": t_cnt,
                    "present": p_cnt,
                    "absent": t_cnt - p_cnt,
                    "attendance_percent": round(rate * 100, 1),
                    "rate": rate,
                })
    else:
        # Derive weekday variation from in-memory synthetic.py priors
        wd_counts = defaultdict(lambda: [0, 0])
        for st in prior["students"]:
            for (d, _), status in zip(prior["classes"], st["statuses"]):
                wd_counts[d.weekday()][0] += 1 if status == "present" else 0
                wd_counts[d.weekday()][1] += 1
        for wd in sorted(wd_counts):
            p_cnt, t_cnt = wd_counts[wd]
            rate = round(p_cnt / t_cnt, 4)
            weekday_rates.append({
                "weekday": wd,
                "day": patterns.DAY_NAMES[wd],
                "classes": t_cnt,
                "present": p_cnt,
                "absent": t_cnt - p_cnt,
                "attendance_percent": round(rate * 100, 1),
                "rate": rate,
            })

    subject_rates = []
    if total > 0:
        for sub_id, (p_cnt, t_cnt) in sorted(by_subject.items(), key=lambda kv: subjects[kv[0]].code if kv[0] in subjects else ""):
            sub = subjects.get(sub_id)
            if not sub:
                continue
            rate = round(p_cnt / t_cnt, 4)
            subject_rates.append({
                "subject_id": sub.id,
                "code": sub.code,
                "name": sub.name,
                "records": t_cnt,
                "present": p_cnt,
                "absent": t_cnt - p_cnt,
                "attendance_percent": round(rate * 100, 1),
                "rate": rate,
            })
    else:
        for sub in subjects.values():
            if department and sub.department != department.upper():
                continue
            if semester and sub.semester != semester:
                continue
            subject_rates.append({
                "subject_id": sub.id,
                "code": sub.code,
                "name": sub.name,
                "records": 0,
                "present": 0,
                "absent": 0,
                "attendance_percent": round(overall_rate * 100, 1),
                "rate": overall_rate,
            })

    student_rates = []
    for idx, st in enumerate(students):
        if st.id in by_student and by_student[st.id][1] > 0:
            p_cnt, t_cnt = by_student[st.id]
            rate = round(p_cnt / t_cnt, 4)
            profile = "observed_synthetic"
        else:
            profile = synthetic.PROFILES[idx % len(synthetic.PROFILES)]
            rate = {
                "regular": 0.91,
                "monday_absentee": 0.78,
                "weekend_absentee": 0.80,
                "subject_avoider": 0.77,
                "declining": 0.70,
                "improving": 0.76,
                "irregular": 0.63,
                "sick_spell": 0.82,
            }.get(profile, 0.80)
            p_cnt = t_cnt = 0
        student_rates.append({
            "student_id": st.id,
            "usn": st.usn,
            "full_name": st.full_name,
            "department": st.department,
            "semester": st.semester,
            "section": st.section,
            "records": t_cnt,
            "present": p_cnt,
            "absent": t_cnt - p_cnt,
            "attendance_percent": round(rate * 100, 1),
            "rate": rate,
            "profile": profile,
        })

    return {
        "data_label": SYNTHETIC_LABEL,
        "analysis_source": source,
        "total_synthetic_records": total,
        "present_absent_distribution": {
            "present": tot_present if total > 0 else round(overall_rate * 100),
            "absent": tot_absent if total > 0 else round((1 - overall_rate) * 100),
            "overall_attendance_percent": round(overall_rate * 100, 1),
            "overall_rate": overall_rate,
        },
        "weekday_variations": weekday_rates,
        "subject_patterns": subject_rates,
        "student_patterns": student_rates,
    }


# ---------------------------------------------------------------- 3. Generate missing 30-day synthetic history
def _slots_for_student(
    st: Student,
    wd: int,
    timetable_map: dict,
    classes_with_timetable: set,
    dept_sem_subjects: dict,
) -> list[tuple[int, str]]:
    """Return (subject_id, session_slot) scheduled on weekday `wd` for student `st`.
    Strictly respects the uploaded timetable whenever the student's class has timetable entries.
    """
    cls_key = (st.department, st.semester, st.section)
    if cls_key in classes_with_timetable:
        return timetable_map.get((*cls_key, wd), [])
    subs = dept_sem_subjects.get((st.department, st.semester), [])
    if not subs:
        return []
    count = min(len(subs), 3 if wd == 5 else 4)
    start_idx = wd % len(subs)
    chosen = [subs[(start_idx + i) % len(subs)] for i in range(count)]
    return [(s.id, DEFAULT_SLOTS[i % len(DEFAULT_SLOTS)]) for i, s in enumerate(chosen)]


def build_candidate_records(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    days: int = 30,
    target_dates: list[str] | None = None,
    include_sundays: bool = False,
    department: str | None = None,
    semester: int | None = None,
    section: str | None = None,
    seed: int | None = 42,
) -> dict:
    """Build candidate SYNTHETIC_TEST_DATA entries matching statistical patterns without modifying DB."""
    cur_today = today()
    missing_info = find_missing_days(
        db, start_date=start_date, end_date=end_date, days=days, include_sundays=include_sundays,
        department=department, semester=semester, section=section,
    )
    analysis = analyze_synthetic_patterns(db, department=department, semester=semester, section=section)

    students = _scoped_students(db, department, semester, section)
    if target_dates:
        wanted_dates = sorted({date.fromisoformat(d) for d in target_dates if date.fromisoformat(d) <= cur_today})
        if any(date.fromisoformat(d) > cur_today for d in target_dates):
            raise ValueError("Cannot generate synthetic records for future dates.")
    else:
        wanted_dates = [date.fromisoformat(m["date"]) for m in missing_info["missing_dates"]]

    if not students or not wanted_dates:
        return {
            "data_label": SYNTHETIC_LABEL,
            "missing_info": missing_info,
            "pattern_analysis": analysis,
            "candidates": [],
            "duplicates_skipped": 0,
            "target_dates_count": len(wanted_dates),
        }

    # Build lookup tables (Timetable + Subjects + Existing synthetic keys to prevent duplicates)
    tt_rows = db.query(TimetableSlot).order_by(TimetableSlot.start_time).all()
    timetable_map: dict[tuple, list[tuple[int, str]]] = defaultdict(list)
    classes_with_timetable: set[tuple] = set()
    for slot in tt_rows:
        classes_with_timetable.add((slot.department, slot.semester, slot.section))
        timetable_map[(slot.department, slot.semester, slot.section, slot.weekday)].append(
            (slot.subject_id, slot.start_time.strftime("%H:%M"))
        )

    subjects = {s.id: s for s in db.query(Subject).order_by(Subject.code).all()}
    dept_sem_subjects: dict[tuple, list[Subject]] = defaultdict(list)
    for s in subjects.values():
        dept_sem_subjects[(s.department, s.semester)].append(s)

    existing_keys = set(
        db.execute(
            select(
                SyntheticAttendance.student_id,
                SyntheticAttendance.subject_id,
                SyntheticAttendance.session_date,
                SyntheticAttendance.session_slot,
            ).where(
                SyntheticAttendance.student_id.in_([s.id for s in students]),
                SyntheticAttendance.session_date.in_(wanted_dates),
            )
        ).all()
    )

    overall_rate = analysis["present_absent_distribution"]["overall_rate"] or 0.80
    wd_rate_map = {w["weekday"]: w["rate"] for w in analysis["weekday_variations"]}
    subj_rate_map = {s["subject_id"]: s["rate"] for s in analysis["subject_patterns"]}
    stud_meta_map = {s["student_id"]: s for s in analysis["student_patterns"]}

    rng = random.Random(seed)
    candidates = []
    duplicates_skipped = 0
    seen_batch_keys = set()

    for idx_d, d in enumerate(wanted_dates):
        wd = d.weekday()
        wd_rate = wd_rate_map.get(wd, overall_rate)
        wd_delta = wd_rate - overall_rate

        for st in students:
            s_meta = stud_meta_map.get(st.id, {})
            base_rate = s_meta.get("rate", 0.82)
            profile = s_meta.get("profile", "regular")
            slots = _slots_for_student(st, wd, timetable_map, classes_with_timetable, dept_sem_subjects)

            for sub_id, slot_str in slots:
                dup_key = (st.id, sub_id, d, slot_str)
                if dup_key in existing_keys or dup_key in seen_batch_keys:
                    duplicates_skipped += 1
                    continue
                seen_batch_keys.add(dup_key)

                sub_rate = subj_rate_map.get(sub_id, overall_rate)
                sub_delta = sub_rate - overall_rate

                p = base_rate + 0.65 * wd_delta + 0.65 * sub_delta
                if profile == "monday_absentee" and wd == 0:
                    p = min(p, 0.30)
                elif profile == "weekend_absentee" and wd == 5:
                    p = min(p, 0.25)
                elif profile == "declining":
                    p = base_rate - 0.25 * (idx_d / max(1, len(wanted_dates)))
                elif profile == "improving":
                    p = max(0.50, base_rate - 0.15) + 0.25 * (idx_d / max(1, len(wanted_dates)))

                prob_present = _clip(p)
                status = "present" if rng.random() < prob_present else "absent"
                sub = subjects.get(sub_id)

                candidates.append({
                    "student_id": st.id,
                    "usn": st.usn,
                    "student_name": st.full_name,
                    "subject_id": sub_id,
                    "subject_code": sub.code if sub else "?",
                    "subject_name": sub.name if sub else "Unknown",
                    "session_date": d,
                    "session_slot": slot_str,
                    "weekday": wd,
                    "day_name": patterns.DAY_NAMES[wd],
                    "status": status,
                    "data_label": SYNTHETIC_LABEL,
                    "synthetic": True,
                    "pattern_source": f"{analysis['analysis_source']}:{profile}",
                    "expected_prob": round(prob_present, 3),
                })

    return {
        "data_label": SYNTHETIC_LABEL,
        "missing_info": missing_info,
        "pattern_analysis": analysis,
        "candidates": candidates,
        "duplicates_skipped": duplicates_skipped,
        "target_dates_count": len(wanted_dates),
    }


def preview_generation(db: Session, **kw) -> dict:
    res = build_candidate_records(db, **kw)
    cands = res["candidates"]
    present = sum(1 for c in cands if c["status"] == "present")
    absent = len(cands) - present
    by_date = defaultdict(lambda: {"present": 0, "absent": 0})
    for c in cands:
        by_date[c["session_date"].isoformat()][c["status"]] += 1

    return {
        "data_label": SYNTHETIC_LABEL,
        "notice": "PREVIEW ONLY — no database rows written; verified attendance records remain untouched.",
        "missing_info": res["missing_info"],
        "pattern_analysis": res["pattern_analysis"],
        "estimated_new_records": len(cands),
        "estimated_present": present,
        "estimated_absent": absent,
        "duplicates_skipped": res["duplicates_skipped"],
        "by_date": [{"date": d, **cnt} for d, cnt in sorted(by_date.items())],
        "sample_records": [
            {**c, "session_date": c["session_date"].isoformat()} for c in cands[:60]
        ],
    }


def generate_and_save(db: Session, **kw) -> dict:
    """Persist new SYNTHETIC_TEST_DATA records strictly into `synthetic_attendance` without duplicates."""
    res = build_candidate_records(db, **kw)
    cands = res["candidates"]
    batch_id = f"SYN-{today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"

    inserted = 0
    skipped = res["duplicates_skipped"]
    try:
        for c in cands:
            db.add(
                SyntheticAttendance(
                    student_id=c["student_id"],
                    subject_id=c["subject_id"],
                    session_date=c["session_date"],
                    session_slot=c["session_slot"],
                    weekday=c["weekday"],
                    status=c["status"],
                    data_label=SYNTHETIC_LABEL,
                    pattern_source=c["pattern_source"][:60],
                    generation_batch=batch_id,
                )
            )
            inserted += 1
        db.commit()
    except IntegrityError:
        db.rollback()
        # Concurrency/duplicate safety: insert row-by-row with savepoints skipping any duplicate key
        inserted = 0
        for c in cands:
            sp = db.begin_nested()
            try:
                db.add(
                    SyntheticAttendance(
                        student_id=c["student_id"],
                        subject_id=c["subject_id"],
                        session_date=c["session_date"],
                        session_slot=c["session_slot"],
                        weekday=c["weekday"],
                        status=c["status"],
                        data_label=SYNTHETIC_LABEL,
                        pattern_source=c["pattern_source"][:60],
                        generation_batch=batch_id,
                    )
                )
                sp.commit()
                inserted += 1
            except IntegrityError:
                sp.rollback()
                skipped += 1
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "batch_id": batch_id,
        "data_label": SYNTHETIC_LABEL,
        "created_count": inserted,
        "duplicates_skipped": skipped,
        "present_count": sum(1 for c in cands if c["status"] == "present"),
        "absent_count": sum(1 for c in cands if c["status"] == "absent"),
        "dates_covered": res["target_dates_count"],
        "message": (
            f"Generated {inserted} {SYNTHETIC_LABEL} record(s) across {res['target_dates_count']} date(s)"
            + (f" ({skipped} duplicate(s) skipped)" if skipped else "")
            + ". Verified attendance records were not modified."
        ),
    }


# ---------------------------------------------------------------- 4. Read-only Validation Overlays (Verified + Synthetic)
def synthetic_count_for_scope(db: Session, students: list[Student] | None = None) -> int:
    q = select(func.count(SyntheticAttendance.id))
    if students is not None:
        ids = [s.id for s in students]
        if not ids:
            return 0
        q = q.where(SyntheticAttendance.student_id.in_(ids))
    return db.scalar(q) or 0


def combined_attendance_rows(
    db: Session,
    students: list[Student],
    subject_scope=None,
    mode: str = "combined",  # combined | synthetic_only
) -> tuple[list[tuple], int, int]:
    """Read-only union of verified closed Attendance + SyntheticAttendance ordered chronologically."""
    ids = [s.id for s in students]
    if not ids:
        return [], 0, 0

    real_rows = []
    if mode != "synthetic_only":
        real_rows = db.execute(
            select(
                Attendance.student_id,
                Attendance.status,
                ClassSession.subject_id,
                ClassSession.session_date,
                ClassSession.start_time,
            )
            .join(ClassSession, ClassSession.id == Attendance.session_id)
            .where(ClassSession.status == "closed", Attendance.student_id.in_(ids))
        ).all()

    syn_rows = db.execute(
        select(
            SyntheticAttendance.student_id,
            SyntheticAttendance.status,
            SyntheticAttendance.subject_id,
            SyntheticAttendance.session_date,
            SyntheticAttendance.session_slot,
        ).where(SyntheticAttendance.student_id.in_(ids))
    ).all()

    allowed = {st.id: (subject_scope(st) if subject_scope else None) for st in students}
    merged = []
    v_cnt = s_cnt = 0

    for sid, st_val, sub_id, s_date, stime in real_rows:
        if allowed[sid] is not None and sub_id not in allowed[sid]:
            continue
        v_cnt += 1
        merged.append((s_date, stime.strftime("%H:%M") if hasattr(stime, "strftime") else str(stime), 0, sid, st_val, sub_id))

    for sid, st_val, sub_id, s_date, slot_str in syn_rows:
        if allowed[sid] is not None and sub_id not in allowed[sid]:
            continue
        s_cnt += 1
        merged.append((s_date, str(slot_str), 1, sid, st_val, sub_id))

    merged.sort(key=lambda r: (r[0], r[1], r[2]))
    return [(r[3], r[4], r[5], r[0]) for r in merged], v_cnt, s_cnt


def overlay_student_reports(
    db: Session,
    students: list[Student],
    subject_scope=None,
    mode_source: str = "combined",  # combined | synthetic_only
) -> dict:
    """Run existing `analytics.evaluate` + ML bundle on read-only combined/synthetic rows without changing algorithms."""
    cfg = app_settings.typed(db)
    threshold, margin, excused_mode = cfg["attendance_threshold"], cfg["risk_margin"], cfg["excused_counts_as"]
    rows, v_cnt, s_cnt = combined_attendance_rows(db, students, subject_scope=subject_scope, mode=mode_source)

    subjects = {s.id: s for s in db.query(Subject).all()}
    allowed = {st.id: (subject_scope(st) if subject_scope else None) for st in students}
    per: dict[int, dict[int, analytics.Counter]] = {st.id: {} for st in students}
    overall_hist: dict[int, list] = {st.id: [] for st in students}
    overall_days: dict[int, list] = {st.id: [] for st in students}

    for student_id, status, subject_id, session_date in rows:
        per[student_id].setdefault(subject_id, analytics.Counter()).add(status, session_date.weekday())
        overall_hist[student_id].append(status)
        overall_days[student_id].append(session_date.weekday())

    bundle = analytics.load_bundle()
    reports = []
    for st in students:
        counters = per[st.id]
        for sub in subjects.values():
            if sub.department == st.department and sub.semester == st.semester and (
                allowed[st.id] is None or sub.id in allowed[st.id]
            ):
                counters.setdefault(sub.id, analytics.Counter())

        subject_reports = []
        tot_att = tot_held = tot_remaining = 0
        tot_present = tot_absent = tot_excused = 0
        for subject_id, c in sorted(counters.items(), key=lambda kv: subjects[kv[0]].code):
            sub = subjects[subject_id]
            attended, held = c.counted(excused_mode)
            remaining = max(sub.planned_sessions - c.held, 0)
            recent_s = analytics._recent_rate(c.history, excused_mode)
            ev = analytics.evaluate(attended, held, remaining, recent_s, threshold, margin)
            prob = pred = None
            if bundle is not None and ev["percent"] is not None and held >= 3:
                prob, pred = analytics._predict(
                    bundle,
                    model_features(
                        ev["percent"],
                        recent_s,
                        analytics._consecutive_absences(c.history),
                        c.held / max(sub.planned_sessions, c.held),
                        patterns.weekday_gap(list(zip(c.weekdays, c.history))),
                    ),
                )
            ev.update(shortage_probability=prob, ml_predicted_percent=pred)
            subject_reports.append({
                "subject_id": sub.id, "code": sub.code, "name": sub.name,
                "planned_sessions": sub.planned_sessions,
                "present": c.present, "absent": c.absent, "excused": c.excused,
                "consecutive_absences": analytics._consecutive_absences(c.history), **ev,
            })
            tot_att += attended
            tot_held += held
            tot_remaining += remaining
            tot_present += c.present
            tot_absent += c.absent
            tot_excused += c.excused

        recent = analytics._recent_rate(overall_hist[st.id], excused_mode, window=10)
        overall = analytics.evaluate(tot_att, tot_held, tot_remaining, recent, threshold, margin)
        consec = analytics._consecutive_absences(overall_hist[st.id])
        overall.update(
            present=tot_present, absent=tot_absent, excused=tot_excused,
            consecutive_absences=consec, recent_rate=None if recent is None else round(recent, 2),
            shortage_probability=None, ml_predicted_percent=None,
        )
        if bundle is not None and overall["percent"] is not None:
            elapsed = tot_held / (tot_held + tot_remaining) if (tot_held + tot_remaining) else 1.0
            overall["shortage_probability"], overall["ml_predicted_percent"] = analytics._predict(
                bundle,
                model_features(
                    overall["percent"],
                    recent,
                    consec,
                    elapsed,
                    patterns.weekday_gap(list(zip(overall_days[st.id], overall_hist[st.id]))),
                ),
            )

        reports.append({
            "student_id": st.id, "usn": st.usn, "full_name": st.full_name,
            "department": st.department, "semester": st.semester, "section": st.section,
            "threshold": threshold, "overall": overall, "subjects": subject_reports,
            "includes_synthetic": s_cnt > 0, "data_label": SYNTHETIC_LABEL if s_cnt > 0 else "VERIFIED_ONLY",
        })

    return {
        "reports": reports,
        "verified_records": v_cnt,
        "synthetic_records": s_cnt,
        "includes_synthetic": s_cnt > 0,
        "data_label": SYNTHETIC_LABEL if s_cnt > 0 else "VERIFIED_ONLY",
        "synthetic_notice": SYNTHETIC_NOTICE if s_cnt > 0 else None,
    }


def overlay_student_patterns(db: Session, students: list[Student], subject_scope=None) -> tuple[dict[int, dict], int, int]:
    """Run existing `patterns.analyse` over combined verified + SYNTHETIC_TEST_DATA rows."""
    rows, v_cnt, s_cnt = combined_attendance_rows(db, students, subject_scope=subject_scope, mode="combined")
    subjects = {s.id: s for s in db.query(Subject).all()}
    per: dict[int, list[tuple]] = {st.id: [] for st in students}
    for sid, status, sub_id, s_date in rows:
        sub = subjects.get(sub_id)
        if sub:
            per[sid].append((s_date, sub.code, sub.name, status))
    return {sid: patterns.analyse(recs) for sid, recs in per.items()}, v_cnt, s_cnt
