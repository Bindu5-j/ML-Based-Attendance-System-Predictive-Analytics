"""Pattern-based SYNTHETIC attendance data for testing the predictions (suggested by the project guide).

Nothing here is ever written to the database: the data lives in memory (or in a CSV you export with
ml/train_model.py --export), every student id starts with "SYN-", and every record carries synthetic=True.
Real attendance is never read or changed.

A simulated semester: 16 weeks, Monday-Saturday, a fixed timetable of 5 subjects. Each simulated student
follows one profile; the profile is the "planted" pattern the analysis should find:

  regular            attends ~92% of classes
  monday_absentee    usually attends, but misses most Monday classes          (guide's "Student A")
  weekend_absentee   usually attends, but misses most Saturday classes        (guide's "Student B")
  subject_avoider    usually attends, but misses most classes of one subject  (guide's "Student C")
  declining          starts well and attends less and less
  improving          starts poorly and attends more and more
  irregular          attends ~62% of classes at random
  sick_spell         attends well apart from a 1-2 week block of absence
"""
import random
from datetime import date, timedelta

SUBJECTS = [("SYN01", "Synthetic Subject 1"), ("SYN02", "Synthetic Subject 2"), ("SYN03", "Synthetic Subject 3"),
            ("SYN04", "Synthetic Subject 4"), ("SYN05", "Synthetic Subject 5")]
# weekday -> subjects taught that day (Mon=0 .. Sat=5); 4 classes a week per subject, 20 a week in total
TIMETABLE = {0: ["SYN01", "SYN02", "SYN03", "SYN04"], 1: ["SYN05", "SYN01", "SYN02", "SYN03"],
             2: ["SYN04", "SYN05", "SYN01"], 3: ["SYN02", "SYN03", "SYN04", "SYN05"],
             4: ["SYN01", "SYN02", "SYN05"], 5: ["SYN03", "SYN04"]}
WEEKS = 16
PROFILES = ["regular", "monday_absentee", "weekend_absentee", "subject_avoider", "declining", "improving",
            "irregular", "sick_spell"]
PROFILE_TEXT = {
    "regular": "Attends about 92% of classes",
    "monday_absentee": "Misses most Monday classes",
    "weekend_absentee": "Misses most Saturday classes",
    "subject_avoider": "Misses most classes of one subject",
    "declining": "Attendance falls through the semester",
    "improving": "Attendance rises through the semester",
    "irregular": "Attends about 62% of classes at random",
    "sick_spell": "One 1-2 week block of absence",
}
WEIGHTS = [5, 2, 2, 2, 2, 2, 2, 2]  # mostly regular students, like a real class


def calendar(start: date = date(2026, 1, 5)) -> list[tuple[date, str]]:
    """Every class of the simulated semester as (date, subject_code); start is a Monday."""
    out = []
    for w in range(WEEKS):
        for wd, codes in TIMETABLE.items():
            d = start + timedelta(days=7 * w + wd)
            out.extend((d, c) for c in codes)
    return out


def _clip(p: float) -> float:
    return min(0.99, max(0.02, p))


def simulate_student(rng: random.Random, profile: str, classes: list[tuple[date, str]]) -> dict:
    base = _clip(rng.gauss(0.9, 0.04))
    avoided = rng.choice(SUBJECTS)[0]
    first = classes[0][0]
    sick_start = first + timedelta(days=7 * rng.randint(3, WEEKS - 4))
    sick_len = rng.choice([7, 10, 14])
    n = len(classes)
    statuses = []
    for i, (d, code) in enumerate(classes):
        t = i / n
        p = base
        if profile == "monday_absentee" and d.weekday() == 0:
            p = rng.uniform(0.15, 0.35)
        elif profile == "weekend_absentee" and d.weekday() == 5:
            p = rng.uniform(0.1, 0.3)
        elif profile == "subject_avoider" and code == avoided:
            p = rng.uniform(0.2, 0.4)
        elif profile == "declining":
            p = base - 0.55 * t
        elif profile == "improving":
            p = 0.5 + 0.45 * t
        elif profile == "irregular":
            p = 0.62
        elif profile == "sick_spell" and sick_start <= d < sick_start + timedelta(days=sick_len):
            p = 0.03
        statuses.append("present" if rng.random() < _clip(p) else "absent")
    return {"profile": profile, "avoided_subject": avoided if profile == "subject_avoider" else None,
            "statuses": statuses}


def generate(n_students: int = 300, seed: int = 7) -> dict:
    """Returns {"classes": [(date, code)], "students": [{"id", "profile", "statuses", ...}], "synthetic": True}."""
    rng = random.Random(seed)
    classes = calendar()
    students = []
    for i in range(n_students):
        profile = PROFILES[i % len(PROFILES)] if i < len(PROFILES) else rng.choices(PROFILES, WEIGHTS)[0]
        s = simulate_student(rng, profile, classes)
        s["id"] = f"SYN-{i + 1:04d}"
        students.append(s)
    return {"classes": classes, "students": students, "subjects": SUBJECTS, "synthetic": True,
            "description": f"{n_students} simulated students, {WEEKS} weeks, Mon-Sat, 5 subjects (seed {seed})"}


def records(data: dict, student: dict) -> list[tuple]:
    """One simulated student's records in the shape used by services.patterns.analyse."""
    names = dict(data["subjects"])
    return [(d, code, names[code], st) for (d, code), st in zip(data["classes"], student["statuses"])]


def rows(data: dict):
    """Flat rows for a CSV export - every row is marked synthetic."""
    for s in data["students"]:
        for (d, code), st in zip(data["classes"], s["statuses"]):
            yield {"synthetic": True, "student": s["id"], "profile": s["profile"], "date": d.isoformat(),
                   "weekday": d.strftime("%A"), "subject": code, "status": st}
