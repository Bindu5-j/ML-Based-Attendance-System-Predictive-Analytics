"""Absence pattern analysis: weekdays, subjects and repeated absences.

Works on a list of (date, subject_code, subject_name, status) for one student's CLOSED classes. Excused
absences are not counted as absences (they were approved), and not counted as classes either.

RULES (shown on the website):
  weekday pattern  a weekday with at least 3 classes where the student missed >= 40% of them, at least
                   25 percentage points more than on the other days, and so many more that chance is an
                   unlikely explanation (binomial test against the other days' rate, p < 0.01).
                   Strong: >= 60% and >= 40 points.
  subject pattern  the same test for one subject against the student's other subjects.
  weekday or subject?  when both are flagged, each is tested again without the other; the one that no
                   longer stands out is dropped (a subject taught only on Mondays is not a "Monday" pattern).
  repeated absence absent from every class on 3 or more days that had 2+ classes, or absent for the last 3+
                   classes in a row.
These are descriptive findings from the student's own records, not predictions; they need enough classes.
"""
import math
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Attendance, ClassSession, Student, Subject

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_PLURAL = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
MIN_CLASSES = 3
MIN_RATE = 0.40
MIN_GAP = 0.25
STRONG_RATE = 0.60
STRONG_GAP = 0.40
MIN_ABSENT_DAYS = 3
MIN_STREAK = 3
ALPHA = 0.01          # a pattern must be unlikely to be chance: binomial test, p < 1%

RULES = {
    "weekday": f"A weekday with at least {MIN_CLASSES} classes where the student missed at least "
               f"{MIN_RATE:.0%} of classes, at least {MIN_GAP * 100:.0f} percentage points more than on other days, "
               "and more than chance would explain (binomial test, p < 0.01).",
    "subject": f"The same test for one subject compared with the student's other subjects.",
    "repeated": f"Absent from every class on {MIN_ABSENT_DAYS}+ days that had two or more classes, or absent for "
                f"the last {MIN_STREAK}+ classes in a row.",
    "overlap": "When a weekday and a subject are both flagged, each is tested again without the other and the "
               "one that no longer stands out is dropped.",
    "strength": f"Strong when the rate is at least {STRONG_RATE:.0%} and the gap at least {STRONG_GAP * 100:.0f} points.",
    "note": "Findings describe the student's own records. Excused absences are not counted.",
}


def _rate(absent: int, classes: int) -> float:
    return absent / classes if classes else 0.0


def _pct(x: float) -> int:
    return round(x * 100)


def chance(absent: int, classes: int, other_rate: float) -> float:
    """Probability of missing at least `absent` of `classes` if the student missed at their usual rate."""
    p = min(max(other_rate, 0.02), 0.98)
    return sum(math.comb(classes, k) * p ** k * (1 - p) ** (classes - k) for k in range(absent, classes + 1))


def _stands_out(a: int, c: int, rest_a: int, rest_c: int) -> bool:
    rate, other = _rate(a, c), _rate(rest_a, rest_c)
    return rate >= MIN_RATE and rate - other >= MIN_GAP and chance(a, c, other) < ALPHA


def _compare(groups: dict, label_of) -> list[dict]:
    """groups: key -> [classes, absent]. Returns findings for keys that stand out from the rest."""
    total_c = sum(c for c, _ in groups.values())
    total_a = sum(a for _, a in groups.values())
    found = []
    for key, (c, a) in groups.items():
        if c < MIN_CLASSES:
            continue
        rest_c, rest_a = total_c - c, total_a - a
        if rest_c < MIN_CLASSES:
            continue  # nothing to compare with
        rate, other = _rate(a, c), _rate(rest_a, rest_c)
        gap = rate - other
        if _stands_out(a, c, rest_a, rest_c):
            found.append({"key": key, "rate": rate, "other_rate": other, "classes": c, "absent": a,
                          "strength": "strong" if rate >= STRONG_RATE and gap >= STRONG_GAP else "moderate",
                          "label": label_of(key)})
    return sorted(found, key=lambda f: -(f["rate"] - f["other_rate"]))


def _retest(groups: dict, key) -> str:
    """'pass' / 'fail' / 'na' (not enough classes) for one key against the rest."""
    c, a = groups.get(key, (0, 0))
    rest_c = sum(x for x, _ in groups.values()) - c
    rest_a = sum(y for _, y in groups.values()) - a
    if c < MIN_CLASSES or rest_c < MIN_CLASSES:
        return "na"
    return "pass" if _stands_out(a, c, rest_a, rest_c) else "fail"


def _group(counted, key_fn, keep=lambda r: True) -> dict:
    g: dict = defaultdict(lambda: [0, 0])
    for r in counted:
        if keep(r):
            g[key_fn(r)][0] += 1
            g[key_fn(r)][1] += int(r[3] == "absent")
    return g


def _explain_away(counted, day_found: list, subj_found: list) -> tuple[list, list]:
    """A subject taught on certain days makes its absences look like a weekday pattern, and the other way
    round. For each weekday/subject pair both flagged, test each again without the other:
      * one still stands out and the other does not -> keep the first, drop the second;
      * neither stands out, but one fails with enough classes left and the other cannot be tested -> drop the
        one that failed;
      * otherwise (both stand out, or they cannot be separated) -> keep both."""
    drop_days, drop_subjects = set(), set()
    for d in day_found:
        for s in subj_found:
            day_alone = _retest(_group(counted, lambda r: r[0].weekday(), lambda r: r[1] != s["key"]), d["key"])
            subj_alone = _retest(_group(counted, lambda r: r[1], lambda r: r[0].weekday() != d["key"]), s["key"])
            if subj_alone == "pass" and day_alone != "pass":
                drop_days.add(d["key"])
            elif day_alone == "pass" and subj_alone != "pass":
                drop_subjects.add(s["key"])
            elif day_alone == "fail" and subj_alone == "na":
                drop_days.add(d["key"])
            elif subj_alone == "fail" and day_alone == "na":
                drop_subjects.add(s["key"])
    return ([d for d in day_found if d["key"] not in drop_days],
            [s for s in subj_found if s["key"] not in drop_subjects])


def analyse(records: list[tuple]) -> dict:
    """records: (date, subject_code, subject_name, status), in chronological order."""
    counted = [r for r in records if r[3] in ("present", "absent")]
    by_day: dict[int, list] = defaultdict(lambda: [0, 0])
    by_subject: dict[str, list] = defaultdict(lambda: [0, 0])
    names = {}
    per_date: dict[date, list] = defaultdict(lambda: [0, 0])
    for d, code, name, status in counted:
        absent = int(status == "absent")
        for bucket in (by_day[d.weekday()], by_subject[code], per_date[d]):
            bucket[0] += 1
            bucket[1] += absent
        names[code] = name

    findings = []
    day_found, subj_found = _explain_away(counted, _compare(by_day, lambda k: DAY_PLURAL[k]),
                                          _compare(by_subject, lambda k: k))
    for f in day_found:
        findings.append({
            "type": "weekday", "strength": f["strength"], "weekday": f["key"],
            "title": f"Often absent on {f['label']}",
            "detail": f"Missed {f['absent']} of {f['classes']} {DAY_NAMES[f['key']]} classes ({_pct(f['rate'])}%) "
                      f"compared with {_pct(f['other_rate'])}% on other days.",
        })
    for f in subj_found:
        findings.append({
            "type": "subject", "strength": f["strength"], "subject_code": f["key"],
            "title": f"Often misses {f['key']} ({names[f['key']]})",
            "detail": f"Missed {f['absent']} of {f['classes']} classes ({_pct(f['rate'])}%) "
                      f"compared with {_pct(f['other_rate'])}% in other subjects.",
        })

    absent_days = sorted(d for d, (c, a) in per_date.items() if c >= 2 and a == c)
    streak = 0
    for r in reversed(counted):
        if r[3] != "absent":
            break
        streak += 1
    if len(absent_days) >= MIN_ABSENT_DAYS:
        findings.append({"type": "repeated", "strength": "strong" if len(absent_days) >= 2 * MIN_ABSENT_DAYS else "moderate",
                         "title": f"Missed {len(absent_days)} whole days",
                         "detail": "Absent from every class on " + ", ".join(f"{d:%d %b}" for d in absent_days[-6:])
                                   + (" and more." if len(absent_days) > 6 else ".")})
    if streak >= MIN_STREAK:
        findings.append({"type": "streak", "strength": "strong" if streak >= 2 * MIN_STREAK else "moderate",
                         "title": f"Absent for the last {streak} classes in a row",
                         "detail": "The most recent classes were all missed."})

    total_c = sum(c for c, _ in by_day.values())
    total_a = sum(a for _, a in by_day.values())
    return {
        "classes": total_c, "absences": total_a, "absence_rate": round(_rate(total_a, total_c), 3),
        "weekdays": [{"weekday": k, "day": DAY_NAMES[k], "classes": c, "absent": a, "absence_rate": round(_rate(a, c), 3)}
                     for k, (c, a) in sorted(by_day.items())],
        "subjects": [{"code": k, "name": names[k], "classes": c, "absent": a, "absence_rate": round(_rate(a, c), 3)}
                     for k, (c, a) in sorted(by_subject.items())],
        "absent_days": len(absent_days), "current_streak": streak,
        "findings": findings,
    }


def weekday_gap(items: list[tuple[int, str]]) -> float:
    """ML feature: how much the worst weekday's absence rate exceeds the overall rate (0..1).
    items: (weekday, status). Weekdays with fewer than 2 classes are ignored."""
    counted = [(w, s) for w, s in items if s in ("present", "absent")]
    if not counted:
        return 0.0
    overall = sum(1 for _, s in counted if s == "absent") / len(counted)
    days: dict[int, list] = defaultdict(lambda: [0, 0])
    for w, s in counted:
        days[w][0] += 1
        days[w][1] += int(s == "absent")
    worst = max((a / c for c, a in days.values() if c >= 2), default=overall)
    return max(0.0, min(1.0, worst - overall))


def student_records(db: Session, students: list[Student], subject_scope=None) -> dict[int, list[tuple]]:
    """student_id -> chronological (date, subject_code, subject_name, status) for closed classes."""
    ids = [s.id for s in students]
    out: dict[int, list] = {i: [] for i in ids}
    if not ids:
        return out
    allowed = {s.id: (subject_scope(s) if subject_scope else None) for s in students}
    rows = db.execute(
        select(Attendance.student_id, ClassSession.session_date, Subject.id, Subject.code, Subject.name,
               Attendance.status)
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .join(Subject, Subject.id == ClassSession.subject_id)
        .where(ClassSession.status == "closed", Attendance.student_id.in_(ids))
        .order_by(ClassSession.session_date, ClassSession.start_time, ClassSession.id)).all()
    for sid, d, subject_id, code, name, status in rows:
        if allowed[sid] is not None and subject_id not in allowed[sid]:
            continue
        out[sid].append((d, code, name, status))
    return out


def student_patterns(db: Session, students: list[Student], subject_scope=None) -> dict[int, dict]:
    return {sid: analyse(recs) for sid, recs in student_records(db, students, subject_scope).items()}
