"""What a logged-in staff member is allowed to see.

  * admin   -> everything
  * faculty -> only the (subject, section) pairs assigned to them in teacher_assignments, and the
               students of those classes. Sessions they created themselves stay visible even if the
               assignment is later removed, so their own history never disappears.

Every staff endpoint builds a Scope and uses it, so the rule lives in one place and is enforced on the
server - hiding a menu item in the website is not security.
"""
from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select, true
from sqlalchemy.orm import Session

from .models import ClassSession, Student, Subject, TeacherAssignment, User


class Scope:
    def __init__(self, db: Session, user: User):
        self.user = user
        self.is_admin = user.role == "admin"
        self.assignments: list[tuple[int, str, str, int]] = []  # (subject_id, section, department, semester)
        if not self.is_admin:
            self.assignments = [tuple(r) for r in db.execute(
                select(TeacherAssignment.subject_id, TeacherAssignment.section, Subject.department, Subject.semester)
                .join(Subject, Subject.id == TeacherAssignment.subject_id)
                .where(TeacherAssignment.teacher_id == user.id)).all()]
        self.pairs = {(sid, sec) for sid, sec, _, _ in self.assignments}
        self.classes = {(dept, sem, sec) for _, sec, dept, sem in self.assignments}
        self.subject_ids = {sid for sid, _, _, _ in self.assignments}

    # ---------------------------------------------------------------- checks on single objects
    def subject_section_ok(self, subject_id: int, section: str) -> bool:
        return self.is_admin or (subject_id, section) in self.pairs

    def student_ok(self, s: Student) -> bool:
        return self.is_admin or (s.department, s.semester, s.section) in self.classes

    def session_ok(self, cs: ClassSession) -> bool:
        return self.is_admin or cs.faculty_id == self.user.id or (cs.subject_id, cs.section) in self.pairs

    def require_student(self, s: Student) -> None:
        if not self.student_ok(s):
            # 404, not 403: a teacher should not even learn that a student outside their classes exists
            raise HTTPException(404, "Student not found")

    def require_session(self, cs: ClassSession) -> None:
        if not self.session_ok(cs):
            raise HTTPException(403, "This class is not assigned to you")

    def subjects_for(self, s: Student) -> set[int] | None:
        """Subject ids this teacher may see for one student (None = all subjects)."""
        if self.is_admin:
            return None
        return {sid for sid, sec, dept, sem in self.assignments
                if sec == s.section and dept == s.department and sem == s.semester}

    # ---------------------------------------------------------------- SQL filters for list queries
    def student_filter(self):
        if self.is_admin:
            return true()
        if not self.classes:
            return false()
        return or_(*[and_(Student.department == d, Student.semester == sem, Student.section == sec)
                     for d, sem, sec in self.classes])

    def session_filter(self):
        if self.is_admin:
            return true()
        conds = [and_(ClassSession.subject_id == sid, ClassSession.section == sec) for sid, sec in self.pairs]
        conds.append(ClassSession.faculty_id == self.user.id)
        return or_(*conds)
