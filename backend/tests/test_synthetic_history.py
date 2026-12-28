"""Tests for Historical SYNTHETIC_TEST_DATA Generation, Isolation & Analytics Validation.

Run from backend folder:
    python -m unittest tests.test_synthetic_history -v
"""
import socket
import sys
import threading
import time as pytime
import unittest
from datetime import date, time, timedelta
from pathlib import Path

import requests
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests  # noqa: E402,F401  (sets temp SQLite DB before importing app)

from app import main  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Attendance,
    ClassSession,
    Student,
    Subject,
    SyntheticAttendance,
    User,
    now,
)
from app.security import hash_password  # noqa: E402
from app.services import synthetic_history as sh  # noqa: E402

main.start_model_load = lambda: None
main.start_rf_load = lambda: None


def _snapshot_verified_tables(db) -> tuple[list, list]:
    """Capture an exact fingerprint of every row in `attendance` and `class_sessions`."""
    att = [
        (a.id, a.session_id, a.student_id, a.status, a.method, a.marked_by)
        for a in db.query(Attendance).order_by(Attendance.id).all()
    ]
    sess = [
        (s.id, s.subject_id, s.section, s.session_date, s.start_time, s.status, s.faculty_id)
        for s in db.query(ClassSession).order_by(ClassSession.id).all()
    ]
    return att, sess


class SyntheticHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main.Base.metadata.create_all(main.engine)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        sock.close()
        cls.base = f"http://127.0.0.1:{cls.port}/api"
        cls.server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=cls.port, log_level="warning"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(50):
            try:
                if requests.get(f"{cls.base}/health", timeout=0.5).status_code == 200:
                    break
            except requests.RequestException:
                pytime.sleep(0.1)

        db = SessionLocal()
        try:
            if not db.query(User).filter_by(username="syn_admin").first():
                db.add(User(username="syn_admin", full_name="Synthetic Admin", password_hash=hash_password("Pass@123"),
                            role="admin", must_change_password=False))
            fac = db.query(User).filter_by(username="syn_fac").first()
            if not fac:
                fac = User(username="syn_fac", full_name="Syn Faculty", password_hash=hash_password("Pass@123"),
                           role="faculty", must_change_password=False)
                db.add(fac)
                db.flush()

            sub1 = db.query(Subject).filter_by(code="21SYN51").first()
            if not sub1:
                sub1 = Subject(code="21SYN51", name="Machine Learning", department="CSE", semester=5, planned_sessions=40)
                db.add(sub1)
            sub2 = db.query(Subject).filter_by(code="21SYN52").first()
            if not sub2:
                sub2 = Subject(code="21SYN52", name="Operating Systems", department="CSE", semester=5, planned_sessions=40)
                db.add(sub2)
            db.flush()

            st1 = db.query(Student).filter_by(usn="4SYN23CS001").first()
            if not st1:
                st1 = Student(usn="4SYN23CS001", full_name="Arjun Syn", department="CSE", semester=5, section="S",
                              parent_name="Parent One", parent_phone="9000000001")
                db.add(st1)
            st2 = db.query(Student).filter_by(usn="4SYN23CS002").first()
            if not st2:
                st2 = Student(usn="4SYN23CS002", full_name="Bhavna Syn", department="CSE", semester=5, section="S",
                              parent_name="Parent Two", parent_phone="9000000002")
                db.add(st2)
            db.flush()

            # Create ONE real verified closed session so we can assert it stays 100% immutable and separate
            real_day = now().date() - timedelta(days=2)
            existing_sess = db.query(ClassSession).filter_by(subject_id=sub1.id, section="S", session_date=real_day).first()
            if not existing_sess:
                cs = ClassSession(subject_id=sub1.id, section="S", session_date=real_day,
                                  start_time=time(9, 0), faculty_id=fac.id, status="closed")
                db.add(cs)
                db.flush()
                db.add(Attendance(session_id=cs.id, student_id=st1.id, status="present", method="face"))
                db.add(Attendance(session_id=cs.id, student_id=st2.id, status="absent", method="auto_absent"))
            db.commit()
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=3)

    def _req(self, method: str, path: str, **kw):
        return requests.request(method, f"{self.base}{path}", timeout=10, **kw)

    def _admin_headers(self) -> dict:
        r = self._req("POST", "/auth/login", json={"username": "syn_admin", "password": "Pass@123"})
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_01_missing_30_days_pattern_analysis_generate_dedup_and_immutability(self):
        adm = self._admin_headers()

        # Snapshot real verified DB rows BEFORE any synthetic operation
        db = SessionLocal()
        try:
            att_before, sess_before = _snapshot_verified_tables(db)
            self.assertGreaterEqual(len(att_before), 2)
        finally:
            db.close()

        # 1. Check status -> identifies missing days in the last 30 days
        r_status = self._req("GET", "/synthetic-attendance/status", headers=adm,
                             params={"days": 30, "department": "CSE", "semester": 5, "section": "S"})
        self.assertEqual(r_status.status_code, 200, r_status.text)
        st_data = r_status.json()
        self.assertEqual(st_data["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertGreater(st_data["missing"]["missing_count"], 20)
        self.assertEqual(st_data["isolation"]["synthetic_attendance_count"], 0)
        self.assertIn("weekday_variations", st_data["pattern_analysis"])
        self.assertIn("student_patterns", st_data["pattern_analysis"])
        self.assertIn("subject_patterns", st_data["pattern_analysis"])
        self.assertIn("present_absent_distribution", st_data["pattern_analysis"])

        # 2. Preview does not write any DB rows
        r_prev = self._req("POST", "/synthetic-attendance/preview", headers=adm,
                           json={"days": 30, "department": "CSE", "semester": 5, "section": "S", "seed": 7})
        self.assertEqual(r_prev.status_code, 200, r_prev.text)
        prev = r_prev.json()
        self.assertEqual(prev["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertGreater(prev["estimated_new_records"], 0)
        self.assertTrue(all(x["data_label"] == "SYNTHETIC_TEST_DATA" for x in prev["sample_records"]))

        db = SessionLocal()
        try:
            self.assertEqual(db.query(SyntheticAttendance).count(), 0, "Preview must not write rows")
        finally:
            db.close()

        # 3. Generate synthetic records -> persisted strictly in synthetic_attendance labeled SYNTHETIC_TEST_DATA
        r_gen = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                          json={"days": 30, "department": "CSE", "semester": 5, "section": "S", "seed": 7})
        self.assertEqual(r_gen.status_code, 200, r_gen.text)
        gen = r_gen.json()
        self.assertEqual(gen["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertGreater(gen["created_count"], 0)
        batch_id = gen["batch_id"]

        # 4. Duplicate prevention: running generate on the same target date again inserts 0 & skips duplicates
        sample_date = prev["sample_records"][0]["session_date"]
        r_dup = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                          json={"days": 30, "department": "CSE", "semester": 5, "section": "S",
                                "target_dates": [sample_date], "seed": 7})
        self.assertEqual(r_dup.status_code, 200, r_dup.text)
        self.assertEqual(r_dup.json()["created_count"], 0)
        self.assertGreater(r_dup.json()["duplicates_skipped"], 0)

        # 5. Pattern analysis now reads directly from stored synthetic records
        r_status2 = self._req("GET", "/synthetic-attendance/status", headers=adm,
                              params={"days": 30, "department": "CSE", "semester": 5, "section": "S"})
        self.assertEqual(r_status2.status_code, 200)
        st2 = r_status2.json()
        self.assertEqual(st2["missing"]["missing_count"], 0)
        self.assertEqual(st2["pattern_analysis"]["analysis_source"], "existing_synthetic_records")

        # 6. Verify records API labels everything SYNTHETIC_TEST_DATA
        r_list = self._req("GET", "/synthetic-attendance/records", headers=adm, params={"batch_id": batch_id})
        self.assertEqual(r_list.status_code, 200)
        self.assertTrue(r_list.json()["items"])
        self.assertTrue(all(it["data_label"] == "SYNTHETIC_TEST_DATA" and it["synthetic"] for it in r_list.json()["items"]))

        # 7. Default analytics/predictions/reports remain 100% pure VERIFIED_ONLY, opt-in overlays SYNTHETIC_TEST_DATA
        r_charts_def = self._req("GET", "/analytics/charts", headers=adm, params={"section": "S"})
        self.assertEqual(r_charts_def.status_code, 200)
        cd = r_charts_def.json()
        self.assertFalse(cd["includes_synthetic"])
        self.assertEqual(cd["data_label"], "VERIFIED_ONLY")
        self.assertEqual(cd["present_absent"]["present"] + cd["present_absent"]["absent"], 2)  # only the 2 real rows!

        r_charts_syn = self._req("GET", "/analytics/charts", headers=adm,
                                 params={"section": "S", "include_synthetic": True})
        self.assertEqual(r_charts_syn.status_code, 200)
        cs = r_charts_syn.json()
        self.assertTrue(cs["includes_synthetic"])
        self.assertEqual(cs["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertIn("SYNTHETIC_TEST_DATA", cs["synthetic_notice"])
        self.assertGreater(cs["present_absent"]["present"] + cs["present_absent"]["absent"], 10)

        r_pred_syn = self._req("GET", "/predictions", headers=adm,
                               params={"section": "S", "include_synthetic": True})
        self.assertEqual(r_pred_syn.status_code, 200)
        self.assertTrue(r_pred_syn.json()["includes_synthetic"])
        self.assertEqual(r_pred_syn.json()["data_label"], "SYNTHETIC_TEST_DATA")

        r_rep_def = self._req("GET", "/reports/student/4SYN23CS001", headers=adm)
        self.assertEqual(r_rep_def.status_code, 200)
        self.assertEqual(r_rep_def.json()["data_label"], "VERIFIED_ONLY")
        self.assertEqual(r_rep_def.json()["analytics"]["total_classes_conducted"], 1)  # real only!

        r_rep_syn = self._req("GET", "/reports/student/4SYN23CS001", headers=adm,
                              params={"include_synthetic": True})
        self.assertEqual(r_rep_syn.status_code, 200)
        self.assertEqual(r_rep_syn.json()["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertGreater(r_rep_syn.json()["analytics"]["total_classes_conducted"], 5)

        r_val = self._req("GET", "/synthetic-attendance/validate/analytics", headers=adm,
                          params={"department": "CSE", "semester": 5, "section": "S"})
        self.assertEqual(r_val.status_code, 200)
        self.assertEqual(r_val.json()["data_label"], "SYNTHETIC_TEST_DATA")
        self.assertEqual(r_val.json()["verified_records"], 2)
        self.assertGreater(r_val.json()["synthetic_records"], 0)

        # 8. Delete synthetic batch -> verify synthetic rows removed while real verified attendance is IDENTICAL
        r_del = self._req("DELETE", f"/synthetic-attendance/batches/{batch_id}", headers=adm)
        self.assertEqual(r_del.status_code, 200)

        db = SessionLocal()
        try:
            att_after, sess_after = _snapshot_verified_tables(db)
            self.assertEqual(att_before, att_after, "Verified attendance records MUST remain completely unchanged!")
            self.assertEqual(sess_before, sess_after, "Class sessions MUST remain completely unchanged!")
        finally:
            db.close()

    def test_02_december_1_to_22_timetable_aligned_idempotent_generation(self):
        from app.models import TimetableSlot
        adm = self._admin_headers()

        db = SessionLocal()
        try:
            att_before, sess_before = _snapshot_verified_tables(db)
            sub1 = db.query(Subject).filter_by(code="21SYN51").first()
            sub2 = db.query(Subject).filter_by(code="21SYN52").first()
            fac = db.query(User).filter_by(username="syn_fac").first()
            db.query(TimetableSlot).filter_by(department="CSE", semester=5, section="S").delete()
            db.add(TimetableSlot(department="CSE", semester=5, section="S", weekday=0,
                                 start_time=time(8, 30), end_time=time(9, 30), subject_id=sub1.id, teacher_id=fac.id))
            db.add(TimetableSlot(department="CSE", semester=5, section="S", weekday=2,
                                 start_time=time(11, 0), end_time=time(12, 0), subject_id=sub2.id, teacher_id=fac.id))
            db.commit()
        finally:
            db.close()

        # Future start_date must be refused cleanly
        fut = (now().date() + timedelta(days=5)).isoformat()
        r_fut = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                          json={"start_date": fut, "end_date": fut, "department": "CSE", "semester": 5, "section": "S"})
        self.assertEqual(r_fut.status_code, 422)

        # Generate for 1 Dec 2026 .. 22 Dec 2026 strictly matching Mon/Wed timetable slots
        r_dec = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                          json={"start_date": "2026-12-01", "end_date": "2026-12-22",
                                "department": "CSE", "semester": 5, "section": "S", "seed": 11})
        self.assertEqual(r_dec.status_code, 200, r_dec.text)
        gen = r_dec.json()
        self.assertGreater(gen["created_count"], 0)

        r_recs = self._req("GET", "/synthetic-attendance/records", headers=adm,
                           params={"batch_id": gen["batch_id"], "page_size": 100})
        items = r_recs.json()["items"]
        self.assertTrue(all(it["weekday"] in (0, 2) for it in items), "Generated records outside scheduled timetable days!")
        self.assertTrue(all("2026-12-01" <= it["session_date"] <= "2026-12-22" for it in items))
        self.assertTrue(all(it["data_label"] == "SYNTHETIC_TEST_DATA" for it in items))

        # Idempotency check 1: re-running same Dec 1-22 range adds 0 records (no missing dates left)
        r_again = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                            json={"start_date": "2026-12-01", "end_date": "2026-12-22",
                                  "department": "CSE", "semester": 5, "section": "S", "seed": 11})
        self.assertEqual(r_again.status_code, 200, r_again.text)
        self.assertEqual(r_again.json()["created_count"], 0)

        # Idempotency check 2: forcing already-populated target_dates skips all duplicates
        r_again_dup = self._req("POST", "/synthetic-attendance/generate", headers=adm,
                                json={"target_dates": [items[0]["session_date"]],
                                      "department": "CSE", "semester": 5, "section": "S", "seed": 11})
        self.assertEqual(r_again_dup.status_code, 200, r_again_dup.text)
        self.assertEqual(r_again_dup.json()["created_count"], 0)
        self.assertGreater(r_again_dup.json()["duplicates_skipped"], 0)

        self.client_del = self._req("DELETE", f"/synthetic-attendance/batches/{gen['batch_id']}", headers=adm)
        self.assertEqual(self.client_del.status_code, 200)

        db = SessionLocal()
        try:
            att_after, sess_after = _snapshot_verified_tables(db)
            self.assertEqual(att_before, att_after)
            self.assertEqual(sess_before, sess_after)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
