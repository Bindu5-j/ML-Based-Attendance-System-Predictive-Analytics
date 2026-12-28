"""Tests for Student-wise Subject Attendance Report Generation endpoints."""
import os
import socket
import sys
import threading
import time
import unittest
from datetime import date, time as dtime
from pathlib import Path
import requests
import uvicorn

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import tests  # noqa: F401 - sets temporary test environment
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Attendance, ClassSession, Student, Subject, User
from app.security import hash_password


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class TestStudentReports(unittest.TestCase):
    base = ""
    admin_token = ""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(engine)
        port = _free_port()
        cls.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{port}/api"

        for _ in range(50):
            try:
                if requests.get(cls.base + "/health", timeout=1).ok:
                    break
            except requests.ConnectionError:
                time.sleep(0.1)

        db = SessionLocal()

        # Seed admin and teacher users
        cls.admin_user = User(username="admin_rep", full_name="Admin Reports", role="admin",
                              password_hash=hash_password("Admin@1234"))
        cls.teacher_user = User(username="teacher_rep", full_name="Teacher Reports", role="faculty",
                                password_hash=hash_password("Teacher@1234"))
        db.add_all([cls.admin_user, cls.teacher_user])
        db.flush()

        # Seed a student
        cls.student = Student(
            usn="4MT22CS001",
            full_name="Darshan Gowda",
            department="CSE",
            semester=5,
            section="A",
            email="darshan@example.com",
            parent_name="Gowda Sr",
            parent_phone="9876543210",
            status="active"
        )
        db.add(cls.student)
        db.flush()

        # Seed subjects
        cls.sub1 = Subject(code="CS501", name="Software Engineering", department="CSE", semester=5, planned_sessions=50)
        cls.sub2 = Subject(code="CS502", name="Computer Networks", department="CSE", semester=5, planned_sessions=50)
        db.add_all([cls.sub1, cls.sub2])
        db.flush()

        # Seed closed sessions and attendance
        sess1 = ClassSession(subject_id=cls.sub1.id, section="A", session_date=date(2026, 10, 1),
                             start_time=dtime(9, 0), faculty_id=cls.teacher_user.id, status="closed")
        sess2 = ClassSession(subject_id=cls.sub1.id, section="A", session_date=date(2026, 10, 2),
                             start_time=dtime(9, 0), faculty_id=cls.teacher_user.id, status="closed")
        sess3 = ClassSession(subject_id=cls.sub2.id, section="A", session_date=date(2026, 10, 1),
                             start_time=dtime(10, 0), faculty_id=cls.teacher_user.id, status="closed")

        db.add_all([sess1, sess2, sess3])
        db.flush()

        att1 = Attendance(session_id=sess1.id, student_id=cls.student.id, status="present", method="manual")
        att2 = Attendance(session_id=sess2.id, student_id=cls.student.id, status="absent", method="manual")
        att3 = Attendance(session_id=sess3.id, student_id=cls.student.id, status="present", method="manual")
        db.add_all([att1, att2, att3])

        db.commit()
        db.close()

        # Login admin
        lr = requests.post(f"{cls.base}/auth/login", json={"username": "admin_rep", "password": "Admin@1234"})
        cls.admin_token = lr.json()["access_token"]
        cls.auth_headers = {"Authorization": f"Bearer {cls.admin_token}"}

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)

    def test_search_by_usn(self):
        res = requests.get(f"{self.base}/reports/students/search?q=4MT22CS001", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertGreaterEqual(data["total"], 1)
        found = any(s["usn"] == "4MT22CS001" for s in data["items"])
        self.assertTrue(found)

    def test_search_by_name(self):
        res = requests.get(f"{self.base}/reports/students/search?q=Darshan", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertGreaterEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["full_name"], "Darshan Gowda")

    def test_search_empty(self):
        res = requests.get(f"{self.base}/reports/students/search?q=", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["total"], 0)
        self.assertEqual(data["items"], [])

    def test_get_report_by_usn(self):
        res = requests.get(f"{self.base}/reports/student/4MT22CS001", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["usn"], "4MT22CS001")
        self.assertEqual(data["full_name"], "Darshan Gowda")
        self.assertEqual(data["department"], "CSE")
        self.assertEqual(data["semester"], 5)
        self.assertEqual(data["section"], "A")
        self.assertIn("academic_year", data)

        # Subject wise table checks
        self.assertIn("subjects", data)
        self.assertGreaterEqual(len(data["subjects"]), 2)

        cs501 = next(s for s in data["subjects"] if s["subject_code"] == "CS501")
        self.assertEqual(cs501["total_classes"], 2)
        self.assertEqual(cs501["classes_attended"], 1)
        self.assertEqual(cs501["classes_absent"], 1)
        self.assertEqual(cs501["attendance_percentage"], 50.0)
        self.assertEqual(cs501["status"], "Shortage")

        cs502 = next(s for s in data["subjects"] if s["subject_code"] == "CS502")
        self.assertEqual(cs502["total_classes"], 1)
        self.assertEqual(cs502["classes_attended"], 1)
        self.assertEqual(cs502["classes_absent"], 0)
        self.assertEqual(cs502["attendance_percentage"], 100.0)
        self.assertEqual(cs502["status"], "Eligible")

        # Analytics summary
        analytics = data["analytics"]
        self.assertEqual(analytics["total_classes_conducted"], 3)
        self.assertEqual(analytics["total_classes_attended"], 2)
        self.assertEqual(analytics["total_classes_absent"], 1)
        self.assertEqual(analytics["number_of_subjects"], len(data["subjects"]))
        self.assertEqual(analytics["subjects_below_required"], 1)
        self.assertEqual(analytics["subjects_above_required"], 1)

    def test_pdf_download(self):
        res = requests.get(f"{self.base}/reports/student/4MT22CS001/pdf", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["Content-Type"], "application/pdf")
        self.assertTrue(res.content.startswith(b"%PDF-1.4"))
        self.assertIn("attachment; filename=", res.headers.get("Content-Disposition", ""))

    def test_excel_download(self):
        res = requests.get(f"{self.base}/reports/student/4MT22CS001/excel", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        self.assertIn("application/vnd.openxmlformats", res.headers["Content-Type"])
        self.assertTrue(res.content.startswith(b"PK\x03\x04"))
        self.assertIn(".xlsx", res.headers.get("Content-Disposition", ""))

    def test_csv_download(self):
        res = requests.get(f"{self.base}/reports/student/4MT22CS001/csv", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/csv", res.headers["Content-Type"])
        text = res.text
        self.assertIn("Darshan Gowda", text)
        self.assertIn("4MT22CS001", text)
        self.assertIn("CS501", text)

    def test_not_found(self):
        res = requests.get(f"{self.base}/reports/student/NONEXISTENT99", headers=self.auth_headers)
        self.assertEqual(res.status_code, 404)

    def test_unauthorized(self):
        res = requests.get(f"{self.base}/reports/student/4MT22CS001")
        self.assertEqual(res.status_code, 401)


if __name__ == "__main__":
    unittest.main()
