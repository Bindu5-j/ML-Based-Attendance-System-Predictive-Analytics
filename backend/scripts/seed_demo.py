"""Fill an EMPTY database with clearly-labelled DEMO data so the dashboard has something to show.

  * 2 subjects, 12 fake students named "Demo Student 01..12" (USN DEMO0001...), class CSE sem 5 section A
  * 10 weeks of past closed classes (DEMO21CS51 Mon/Wed/Fri, DEMO21CS52 Tue/Thu/Sat), so the monthly and
    weekday graphs have data. Some students have deliberate patterns for the analytics demo:
      Demo Student 03 misses most Mondays, 05 misses most Saturdays, 07 skips DEMO21CS52,
      09 attends less and less, 11 and 12 attend poorly
  * a demo faculty account (you choose the password), assigned to both demo subjects
No real person's data is created. Parent phone numbers are fake (9000000001...) - keep SMS_LIVE=false.

Run from the backend folder (after create_admin.py):
    python scripts/seed_demo.py
Remove it all later with:
    python scripts/seed_demo.py --remove
"""
import argparse
import getpass
import random
import sys
from datetime import date, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import models  # noqa: E402,F401
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import (AbsenceRequest, Attendance, AttendanceAudit, ClassSession, LeaveRequest,  # noqa: E402
                        Notification, Student, Subject, TeacherAssignment, TimetableSlot, User, today)
from app.security import hash_password  # noqa: E402

DEMO_PREFIX = "DEMO"


def remove(db):
    students = db.query(Student).filter(Student.usn.like(DEMO_PREFIX + "%")).all()
    ids = [s.id for s in students]
    if ids:
        for model in (AttendanceAudit, AbsenceRequest, LeaveRequest, Notification, Attendance):
            db.query(model).filter(model.student_id.in_(ids)).delete(synchronize_session=False)
    for s in students:
        db.delete(s)
    subjects = db.query(Subject).filter(Subject.code.like(DEMO_PREFIX + "%")).all()
    for sub in subjects:
        db.query(TeacherAssignment).filter(TeacherAssignment.subject_id == sub.id).delete(synchronize_session=False)
        db.query(TimetableSlot).filter(TimetableSlot.subject_id == sub.id).delete(synchronize_session=False)
        for cs in db.query(ClassSession).filter(ClassSession.subject_id == sub.id).all():
            db.query(AttendanceAudit).filter(AttendanceAudit.session_id == cs.id).delete()
            db.query(Attendance).filter(Attendance.session_id == cs.id).delete()
            db.delete(cs)
        db.delete(sub)
    db.commit()
    print(f"Removed {len(students)} demo students and {len(subjects)} demo subjects.")


def seed(db):
    if db.query(Student).filter(Student.usn.like(DEMO_PREFIX + "%")).first():
        sys.exit("Demo data already exists. Run with --remove first.")
    faculty = db.query(User).filter(User.username == "demo_faculty").first()
    if faculty is None:
        pw = getpass.getpass("Password for the new 'demo_faculty' account: ")
        if len(pw) < 8:
            sys.exit("Password must be at least 8 characters.")
        faculty = User(username="demo_faculty", full_name="Demo Faculty", role="faculty",
                       password_hash=hash_password(pw))
        db.add(faculty)
        db.flush()

    subjects = [Subject(code="DEMO21CS51", name="Demo: Software Engineering", department="CSE", semester=5,
                        planned_sessions=40),
                Subject(code="DEMO21CS52", name="Demo: Computer Networks", department="CSE", semester=5,
                        planned_sessions=40)]
    db.add_all(subjects)
    student_pw = hash_password("Demo@1234")
    students = []
    for i in range(1, 13):
        s = Student(usn=f"{DEMO_PREFIX}{i:04d}", full_name=f"Demo Student {i:02d}", department="CSE", semester=5,
                    section="A", parent_name=f"Demo Parent {i:02d}", parent_phone=f"90000000{i:02d}",
                    face_consent=False)
        db.add(s)
        db.flush()
        db.add(User(username=s.usn, full_name=s.full_name, role="student", student_id=s.id,
                    password_hash=student_pw, must_change_password=False))
        students.append(s)
    db.flush()

    for sub in subjects:
        db.add(TeacherAssignment(teacher_id=faculty.id, subject_id=sub.id, section="A"))

    rng = random.Random(42)
    base = [0.96, 0.93, 0.92, 0.9, 0.92, 0.88, 0.9, 0.86, 0.9, 0.84, 0.62, 0.45]
    days = {0: 0, 2: 0, 4: 0, 1: 1, 3: 1, 5: 1}  # weekday -> subject index
    end = today() - timedelta(days=1)
    first = end - timedelta(days=7 * 10 - 1)
    held = 0
    d = first
    while d <= end:
        if d.weekday() in days:
            sub_i = days[d.weekday()]
            cs = ClassSession(subject_id=subjects[sub_i].id, section="A", session_date=d,
                              start_time=time(9 + sub_i * 2, 0), faculty_id=faculty.id, status="closed",
                              topic=f"Demo topic {held + 1}")
            db.add(cs)
            db.flush()
            held += 1
            progress = (d - first).days / max((end - first).days, 1)
            for i, s in enumerate(students):
                p = base[i]
                if i == 2 and d.weekday() == 0:      # Demo Student 03: Mondays
                    p = 0.2
                elif i == 4 and d.weekday() == 5:    # Demo Student 05: Saturdays
                    p = 0.15
                elif i == 6 and sub_i == 1:          # Demo Student 07: avoids DEMO21CS52
                    p = 0.35
                elif i == 8:                         # Demo Student 09: declining
                    p = 0.95 - 0.6 * progress
                present = rng.random() < p
                db.add(Attendance(session_id=cs.id, student_id=s.id, status="present" if present else "absent",
                                  method="manual" if present else "auto_absent", marked_by=faculty.id))
        d += timedelta(days=1)
    db.commit()
    print(f"Demo data created: 2 subjects, 12 students (password Demo@1234 for the app), {held} closed sessions "
          "over 10 weeks.")
    print("Log in to the website as 'demo_faculty'. Remove later with --remove.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        remove(session) if args.remove else seed(session)
    finally:
        session.close()
