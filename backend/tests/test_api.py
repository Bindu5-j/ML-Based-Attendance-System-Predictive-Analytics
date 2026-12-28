"""End-to-end API tests.

They start the real FastAPI server on a free port with a throw-away SQLite database, then call it over
HTTP exactly like the website and the Android app do. Your real database is never touched.

Run from the backend folder:
    python -m unittest tests.test_api -v

Face recognition is tested with a small FAKE engine (each "face" is a coloured block whose colour is its
identity) so the whole marking pipeline - enrolment, matching, duplicates, unknown faces, low quality -
can be checked without real student photos. Real-model accuracy is checked separately with
tests/check_face_models.py on your own machine.
"""
import base64
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

import cv2
import numpy as np
import requests

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from tests import TEST_DIR as _TMP  # noqa: E402  (sets the temporary database etc. - see tests/__init__.py)



import uvicorn  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import today as college_today  # noqa: E402
from app.config import settings as _settings  # noqa: E402

assert "attendance_test_" in _settings.DATABASE_URL, "tests must never run against the real database"
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services import face_engine, passive_liveness  # noqa: E402
from tests.pdfgen import certificate as cert_pdf  # noqa: E402


# ---------------------------------------------------------------- fake face engine
class FakeEngine(face_engine.FaceEngine):
    """Black pixels = background. Each non-black half of the image is one 'face'; its colour is its identity."""

    def __init__(self):  # noqa: D401 - no model files needed
        self._lock = threading.Lock()
        self._error = None
        self._detector = self._recognizer = object()

    def _detect(self, img):
        h, w = img.shape[:2]
        halves = [(0, img[:, : w // 2]), (w // 2, img[:, w // 2:])]
        means = [part.reshape(-1, 3).mean(axis=0) for _, part in halves]
        rows = []
        if all(m.sum() > 30 for m in means) and np.abs(means[0] - means[1]).sum() > 60:
            for (x0, part), _m in zip(halves, means):
                rows.append([x0, 0, part.shape[1], h] + [0] * 10 + [0.99])
        elif img.reshape(-1, 3).mean(axis=0).sum() > 30:
            rows.append([0, 0, w, h] + [0] * 10 + [0.99])
        return np.array(rows, dtype=np.float32).reshape(-1, 15)

    def _is_blurry(self, gray):
        return False  # flat test colours have no texture

    def _align(self, img, row):
        x, y, w, h = [int(v) for v in row[:4]]
        return img[y:y + h, x:x + w]

    def _embed_aligned(self, crop):
        # same colour -> same random vector; different colours -> (nearly) unrelated vectors
        key = tuple(int(round(c / 40)) for c in crop.reshape(-1, 3).mean(axis=0))
        seed = key[0] * 10000 + key[1] * 100 + key[2]
        return np.random.default_rng(seed).normal(size=128).astype(np.float32)


class FakeLiveness:
    available = True
    status = "available"
    verdict = "live"
    unavailable = False

    def require(self):
        if self.unavailable:
            raise passive_liveness.LivenessUnavailable("test model unavailable")

    def verify(self, frames, engine, min_face_size=60):
        detections = [engine.detect_faces(frame, min_face_size) for frame in frames]
        final = detections[-1]
        if not final:
            return []
        if any(len(frame) != len(final) for frame in detections):
            return [{"box": face["box"], "verdict": "uncertain", "reason": "Unstable tracking"}
                    for face in final]
        results = []
        for face in final:
            verdict = "low_quality" if any(item["problem"] for frame in detections for item in frame) \
                else self.verdict
            results.append({"box": face["box"], "verdict": verdict, "reason": "test decision"})
        return results


def img_b64(colors, size=200):
    """colors: one BGR tuple (one face) or two (two faces side by side)."""
    if isinstance(colors[0], int):
        colors = [colors]
    width = size * len(colors)
    img = np.zeros((size, width, 3), dtype=np.uint8)
    for i, c in enumerate(colors):
        img[:, i * size:(i + 1) * size] = c
    ok, buf = cv2.imencode(".png", img)
    return "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()


RED, GREEN, BLUE, YELLOW = (60, 60, 230), (60, 220, 60), (230, 90, 60), (40, 220, 220)
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class ApiTests(unittest.TestCase):
    base = ""
    state: dict = {}

    @classmethod
    def setUpClass(cls):
        face_engine.set_engine(FakeEngine())
        passive_liveness.set_engine(FakeLiveness())
        port = _free_port()
        cls.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{port}/api"
        for _ in range(100):
            try:
                if requests.get(cls.base + "/health", timeout=1).ok:
                    break
            except requests.ConnectionError:
                time.sleep(0.1)
        # seed one admin and one faculty directly in the database
        Base.metadata.create_all(engine)
        db = SessionLocal()
        db.add(User(username="admin", full_name="Admin", role="admin", password_hash=hash_password("Admin@1234")))
        db.add(User(username="faculty1", full_name="Prof One", role="faculty",
                    password_hash=hash_password("Faculty@1234")))
        db.add(User(username="faculty2", full_name="Prof Two", role="faculty",
                    password_hash=hash_password("Faculty@1234")))
        db.commit()
        db.close()

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)

    # ---------------------------------------------------------------- helpers
    def call(self, method, path, token=None, **kw):
        headers = kw.pop("headers", {})
        if token:
            headers["Authorization"] = "Bearer " + token
        return requests.request(method, self.base + path, headers=headers, timeout=30, **kw)

    def login(self, username, password):
        r = self.call("POST", "/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    @property
    def admin(self):
        if "admin" not in self.state:
            self.state["admin"] = self.login("admin", "Admin@1234")
        return self.state["admin"]

    @property
    def fac(self):
        if "fac" not in self.state:
            self.state["fac"] = self.login("faculty1", "Faculty@1234")
        return self.state["fac"]

    def student_payload(self, usn, name, section="A", **extra):
        p = {"usn": usn, "full_name": name, "department": "CSE", "semester": 5, "section": section,
             "email": f"{usn.lower()}@example.com", "parent_name": "Parent " + name, "parent_phone": "9876500001",
             "face_consent": True, "initial_password": "Student@123"}
        p.update(extra)
        return p

    # ---------------------------------------------------------------- tests (run in order)
    def test_01_health_and_database(self):
        r = requests.get(self.base + "/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["database"], "connected")
        self.assertEqual(r.json()["face_engine"], "available")

    def test_02_login_success_and_failure(self):
        r = self.call("POST", "/auth/login", json={"username": "admin", "password": "wrong-pass1"})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"], "Invalid username or password")
        r = self.call("POST", "/auth/login", json={"username": "nobody", "password": "whatever1"})
        self.assertEqual(r.status_code, 401)
        r = self.call("GET", "/auth/me", self.admin)
        self.assertEqual(r.json()["role"], "admin")
        self.assertNotIn("password_hash", r.json())

    def test_03_lockout_after_repeated_failures(self):
        for _ in range(5):
            self.call("POST", "/auth/login", json={"username": "faculty2", "password": "bad-guess1"})
        r = self.call("POST", "/auth/login", json={"username": "faculty2", "password": "Faculty@1234"})
        self.assertEqual(r.status_code, 429)

    def test_04_unauthorized_requests(self):
        self.assertEqual(self.call("GET", "/students").status_code, 401)
        self.assertEqual(self.call("GET", "/students", "not-a-token").status_code, 401)
        self.assertEqual(self.call("GET", "/attendance").status_code, 401)
        self.assertEqual(self.call("POST", "/sessions", json={}).status_code, 401)
        # faculty cannot use admin-only endpoints
        self.assertEqual(self.call("POST", "/subjects", self.fac, json={"code": "X1", "name": "Xx", "department": "CSE",
                                                                       "semester": 5}).status_code, 403)
        self.assertEqual(self.call("GET", "/users", self.fac).status_code, 403)

    def test_05_subjects(self):
        r = self.call("POST", "/subjects", self.admin, json={"code": "21cs51", "name": "Software Engineering",
                                                             "department": "cse", "semester": 5,
                                                             "planned_sessions": 10})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["code"], "21CS51")
        self.state["subject"] = r.json()["id"]
        r = self.call("POST", "/subjects", self.admin, json={"code": "21CS51", "name": "Dup", "department": "CSE",
                                                             "semester": 5})
        self.assertEqual(r.status_code, 409)
        # the admin assigns faculty1 to teach 21CS51 to section A
        fac_id = self.call("GET", "/auth/me", self.fac).json()["id"]
        r = self.call("POST", "/assignments", self.admin, json={"teacher_id": fac_id, "subject_id": self.state["subject"],
                                                                "section": "a"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual((r.json()["section"], r.json()["subject_code"]), ("A", "21CS51"))

    def test_06_register_student_and_read_back(self):
        # teachers cannot register students (admin manages student records)
        self.assertEqual(self.call("POST", "/students", self.fac,
                                   json=self.student_payload("4MN23CS777", "Not Allowed")).status_code, 403)
        r = self.call("POST", "/students", self.admin, json=self.student_payload("4mn23cs016", "Bindu J",
                                                                                 parent_phone="+91 98765 43210"))
        self.assertEqual(r.status_code, 201, r.text)
        sid = r.json()["id"]
        self.state["s1"] = sid
        # read back from the database through the API - form submission alone proves nothing
        r = self.call("GET", f"/students/{sid}", self.fac)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["usn"], "4MN23CS016")
        self.assertEqual(r.json()["parent_phone"], "9876543210")
        for usn, name in (("4MN23CS026", "Gagan K G"), ("4MN23CS033", "Geethanjali"), ("4MN23CS068", "Poorvika B S")):
            r = self.call("POST", "/students", self.admin, json=self.student_payload(usn, name))
            self.assertEqual(r.status_code, 201, r.text)
            self.state[usn] = r.json()["id"]
        r = self.call("POST", "/students", self.admin, json=self.student_payload("4MN23CS099", "Other Section",
                                                                                 section="B"))
        self.state["other_section"] = r.json()["id"]
        r = self.call("GET", "/students?search=gagan", self.fac)
        self.assertEqual(r.json()["total"], 1)
        # faculty1 teaches section A only: the section B student is invisible to them
        self.assertEqual(self.call("GET", "/students", self.fac).json()["total"], 4)
        self.assertEqual(self.call("GET", "/students", self.admin).json()["total"], 5)
        self.assertEqual(self.call("GET", f"/students/{self.state['other_section']}", self.fac).status_code, 404)

    def test_07_duplicate_and_invalid_registration(self):
        r = self.call("POST", "/students", self.admin, json=self.student_payload("4MN23CS016", "Someone Else"))
        self.assertEqual(r.status_code, 409)
        bad = self.student_payload("4MN23CS100", "Bad Phone", parent_phone="12345")
        r = self.call("POST", "/students", self.admin, json=bad)
        self.assertEqual(r.status_code, 422)
        bad = self.student_payload("4MN23CS101", "Bad Sem", semester=9)
        self.assertEqual(self.call("POST", "/students", self.admin, json=bad).status_code, 422)
        bad = self.student_payload("4MN23CS102", "Weak Pass", initial_password="password")
        self.assertEqual(self.call("POST", "/students", self.admin, json=bad).status_code, 422)
        self.assertEqual(self.call("POST", "/students", self.admin, json={}).status_code, 422)
        self.assertEqual(self.call("POST", "/students", self.admin, data="not json",
                                   headers={"Content-Type": "application/json"}).status_code, 422)

    def test_08_create_session_valid_and_invalid(self):
        today = college_today().isoformat()
        body = {"subject_id": self.state["subject"], "section": "a", "session_date": today, "start_time": "09:00"}
        r = self.call("POST", "/sessions", self.fac, json=body)
        self.assertEqual(r.status_code, 201, r.text)
        js = r.json()
        self.assertEqual(js["status"], "active")
        self.assertEqual(js["section"], "A")
        self.assertEqual(js["class_strength"], 4)
        self.state["session1"] = js["id"]
        self.assertEqual(self.call("POST", "/sessions", self.fac, json=body).status_code, 409)  # same slot
        self.assertEqual(self.call("POST", "/sessions", self.fac, json={**body, "subject_id": 999}).status_code, 404)
        future = (college_today() + timedelta(days=2)).isoformat()
        self.assertEqual(self.call("POST", "/sessions", self.fac,
                                   json={**body, "session_date": future}).status_code, 422)
        # section Z: not assigned to faculty1 (403); an admin gets the "no students" check instead (422)
        self.assertEqual(self.call("POST", "/sessions", self.fac,
                                   json={**body, "section": "Z", "start_time": "10:00"}).status_code, 403)
        self.assertEqual(self.call("POST", "/sessions", self.admin,
                                   json={**body, "section": "Z", "start_time": "10:00"}).status_code, 422)
        # section B has students but is not faculty1's class
        self.assertEqual(self.call("POST", "/sessions", self.fac,
                                   json={**body, "section": "B", "start_time": "10:00"}).status_code, 403)
        self.assertEqual(self.call("POST", "/sessions", self.fac, json={"section": "A"}).status_code, 422)

    def test_09_manual_attendance_and_duplicates(self):
        s1 = self.state["session1"]
        r = self.call("POST", "/attendance", self.fac, json={"session_id": s1, "usn": "4mn23cs016"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["status"], "present")
        self.assertEqual(r.json()["method"], "manual")
        r = self.call("POST", "/attendance", self.fac, json={"session_id": s1, "student_id": self.state["s1"]})
        self.assertEqual(r.status_code, 409)  # duplicate
        r = self.call("POST", "/attendance", self.fac, json={"session_id": s1, "usn": "9XX99XX999"})
        self.assertEqual(r.status_code, 404)  # unknown student
        r = self.call("POST", "/attendance", self.fac, json={"session_id": s1,
                                                             "student_id": self.state["other_section"]})
        self.assertEqual(r.status_code, 422)  # not in this class
        self.assertEqual(self.call("POST", "/attendance", self.fac, json={"session_id": 9999,
                                                                          "usn": "4MN23CS016"}).status_code, 404)
        self.assertEqual(self.call("POST", "/attendance", self.fac, json={"session_id": s1}).status_code, 422)
        self.assertEqual(self.call("POST", "/attendance", self.fac,
                                   json={"session_id": s1, "usn": "4MN23CS026", "status": "maybe"}).status_code, 422)

    def test_10_face_enrolment(self):
        sid = self.state["4MN23CS026"]
        r = self.call("POST", f"/students/{sid}/face", self.fac, json={"images": [img_b64(GREEN)] * 3})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["face_samples"], 3)
        r = self.call("POST", f"/students/{self.state['4MN23CS033']}/face", self.fac,
                      json={"images": [img_b64(BLUE)] * 4 + [img_b64((0, 0, 0))]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["face_samples"], 4)
        self.assertEqual(r.json()["rejected"][0]["reason"], "No face detected")
        # two faces in every enrolment image -> rejected
        r = self.call("POST", f"/students/{self.state['4MN23CS068']}/face", self.fac,
                      json={"images": [img_b64([RED, GREEN])] * 3})
        self.assertEqual(r.status_code, 422)
        # too few images
        r = self.call("POST", f"/students/{self.state['4MN23CS068']}/face", self.fac,
                      json={"images": [img_b64(RED)] * 2})
        self.assertEqual(r.status_code, 422)
        # no consent -> refused
        self.call("PUT", f"/students/{self.state['4MN23CS068']}", self.admin,
                  json={**{k: v for k, v in self.student_payload("4MN23CS068", "Poorvika B S").items()
                           if k not in ("usn", "initial_password")}, "face_consent": False})
        r = self.call("POST", f"/students/{self.state['4MN23CS068']}/face", self.fac,
                      json={"images": [img_b64(RED)] * 3})
        self.assertEqual(r.status_code, 400)

    def test_11_face_recognition_marks_attendance(self):
        s1 = self.state["session1"]
        live = passive_liveness.get_engine()
        body = lambda colors, size=200: {
            "session_id": s1, "frames": [img_b64(colors, size=size) for _ in range(5)],
        }

        live.unavailable = True
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(GREEN))
        self.assertEqual(r.status_code, 503)
        live.unavailable = False
        live.verdict = "spoof"
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(GREEN))
        self.assertEqual(r.json()["faces"][0]["status"], "spoof")
        self.assertEqual(r.json()["marked_count"], 0)
        live.verdict = "uncertain"
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(GREEN))
        self.assertEqual(r.json()["faces"][0]["status"], "liveness_uncertain")
        self.assertEqual(r.json()["marked_count"], 0)

        live.verdict = "live"
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(GREEN))
        self.assertEqual(r.status_code, 200, r.text)
        face = r.json()["faces"][0]
        self.assertEqual(face["status"], "marked")
        self.assertEqual(face["student"]["usn"], "4MN23CS026")
        # same face again -> already marked, no duplicate row
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(GREEN))
        self.assertEqual(r.json()["faces"][0]["status"], "already_marked")
        # unknown face is never marked
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(YELLOW))
        self.assertEqual(r.json()["faces"][0]["status"], "unknown")
        self.assertEqual(r.json()["marked_count"], 0)
        # no face
        r = self.call("POST", "/attendance/recognize", self.fac, json=body((0, 0, 0)))
        self.assertEqual(r.json()["faces"], [])
        self.assertIn("No face", r.json()["message"])
        # too dark / too small
        r = self.call("POST", "/attendance/recognize", self.fac, json=body((20, 20, 20)))
        self.assertEqual(r.json()["faces"][0]["status"], "low_quality")
        r = self.call("POST", "/attendance/recognize", self.fac, json=body(BLUE, size=40))
        self.assertEqual(r.json()["faces"][0]["status"], "low_quality")
        # garbage image
        r = self.call("POST", "/attendance/recognize", self.fac, json={
            "session_id": s1, "frames": ["A" * 200 for _ in range(5)],
        })
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.call("POST", "/attendance/recognize", self.fac,
                                   json={"session_id": s1, "frames": [img_b64(GREEN)]}).status_code, 422)
        # multiple faces: one known (blue) + one unknown (yellow)
        r = self.call("POST", "/attendance/recognize", self.fac, json=body([BLUE, YELLOW]))
        statuses = sorted(f["status"] for f in r.json()["faces"])
        self.assertEqual(statuses, ["marked", "unknown"])

    def test_12_get_attendance_and_filters(self):
        s1 = self.state["session1"]
        r = self.call("GET", f"/attendance?session_id={s1}", self.fac)
        self.assertEqual(r.status_code, 200)
        js = r.json()
        self.assertEqual(js["total"], 3)
        self.assertEqual({i["usn"] for i in js["items"]}, {"4MN23CS016", "4MN23CS026", "4MN23CS033"})
        self.assertEqual(self.call("GET", "/attendance?usn=4MN23CS026", self.fac).json()["total"], 1)
        self.assertEqual(self.call("GET", "/attendance?status=absent", self.fac).json()["total"], 0)
        self.assertEqual(self.call("GET", f"/attendance?date={college_today()}&department=cse&section=a",
                                   self.fac).json()["total"], 3)
        empty = self.call("GET", "/attendance?date=2020-01-01", self.fac).json()
        self.assertEqual((empty["total"], empty["items"]), (0, []))
        self.assertEqual(self.call("GET", "/attendance?status=late", self.fac).status_code, 422)
        self.assertEqual(self.call("GET", "/attendance?date=yesterday", self.fac).status_code, 422)
        self.assertEqual(self.call("GET", "/attendance?date_from=2026-02-01&date_to=2026-01-01",
                                   self.fac).status_code, 422)
        self.assertEqual(self.call("GET", "/attendance?page=0", self.fac).status_code, 422)
        csv_text = self.call("GET", f"/attendance/export.csv?session_id={s1}", self.fac).text
        self.assertTrue(csv_text.startswith("date,time,subject_code"))
        self.assertEqual(len(csv_text.strip().splitlines()), 4)

    def test_13_close_permissions_and_auto_absent(self):
        s1 = self.state["session1"]
        r = self.call("POST", f"/sessions/{s1}/close", self.fac)
        self.assertEqual(r.status_code, 200, r.text)
        js = r.json()
        self.assertEqual(js["status"], "closed")
        self.assertEqual((js["present_count"], js["absent_count"]), (3, 1))  # Poorvika auto-marked absent
        self.assertEqual(self.call("POST", f"/sessions/{s1}/close", self.fac).status_code, 409)
        r = self.call("POST", "/attendance", self.fac, json={"session_id": s1, "usn": "4MN23CS068"})
        self.assertEqual(r.status_code, 409)  # session no longer active
        r = self.call("POST", "/attendance/recognize", self.fac,
                      json={"session_id": s1, "frames": [img_b64(BLUE) for _ in range(5)]})
        self.assertEqual(r.status_code, 409)

    def _run_session(self, day_offset, present_usns, start="09:00", close=True):
        d = (college_today() - timedelta(days=day_offset)).isoformat()
        r = self.call("POST", "/sessions", self.fac, json={"subject_id": self.state["subject"], "section": "A",
                                                           "session_date": d, "start_time": start})
        self.assertEqual(r.status_code, 201, r.text)
        sid = r.json()["id"]
        for usn in present_usns:
            self.assertEqual(self.call("POST", "/attendance", self.fac,
                                       json={"session_id": sid, "usn": usn}).status_code, 201)
        if close:
            self.assertEqual(self.call("POST", f"/sessions/{sid}/close", self.fac).status_code, 200)
        return sid

    def test_14_percentages_predictions_and_alerts(self):
        everyone = ["4MN23CS016", "4MN23CS026", "4MN23CS033"]
        # sessions 2..4: Poorvika (068) absent every time, Geethanjali (033) misses one
        self._run_session(3, everyone)
        self._run_session(2, ["4MN23CS016", "4MN23CS026"])
        self._run_session(1, everyone)
        # a cancelled session must not count
        cancelled = self._run_session(5, [], close=False)
        self.assertEqual(self.call("POST", f"/sessions/{cancelled}/cancel", self.fac).json()["status"], "cancelled")

        items = {i["usn"]: i for i in self.call("GET", "/analytics/students", self.fac).json()["items"]}
        self.assertEqual(items["4MN23CS016"]["overall"]["percent"], 100.0)
        self.assertEqual(items["4MN23CS033"]["overall"]["percent"], 75.0)    # 3 of 4
        self.assertEqual(items["4MN23CS068"]["overall"]["percent"], 0.0)     # 0 of 4
        self.assertEqual(items["4MN23CS068"]["overall"]["held"], 4)          # cancelled one ignored
        self.assertNotIn("4MN23CS099", items)  # section B is not faculty1's class
        admin_items = {i["usn"]: i for i in self.call("GET", "/analytics/students", self.admin).json()["items"]}
        self.assertEqual(admin_items["4MN23CS099"]["overall"]["percent"], None)  # no classes for section B

        pred = self.call("GET", "/predictions", self.fac).json()
        risk = {i["usn"]: i["overall"]["risk_level"] for i in pred["items"]}
        # planned 10 sessions, 4 held: 0/4 -> max possible 6/10 = 60% < 75% -> critical
        self.assertEqual(risk["4MN23CS068"], "critical")
        self.assertEqual(risk["4MN23CS016"], "low")
        self.assertIn(risk["4MN23CS033"], ("medium", "high"))
        self.assertFalse(pred["rules"]["model"]["available"])
        crit = self.call("GET", "/predictions?risk=critical", self.fac).json()["items"]
        self.assertEqual([i["usn"] for i in crit], ["4MN23CS068"])

        # parent alert: Poorvika is below 75% with >= 3 classes -> mock SMS created in the background
        notes = []
        for _ in range(50):
            notes = self.call("GET", "/notifications", self.fac).json()["items"]
            if notes:
                break
            time.sleep(0.1)
        for _ in range(50):  # both background checks finish
            notes = self.call("GET", "/notifications", self.fac).json()["items"]
            if len(notes) >= 2:
                break
            time.sleep(0.1)
        # Poorvika: 0 of 3 after the third class. Geethanjali: 2 of 3 = 66.7% after the third class
        # (she recovers to 75% later, but at that moment she really was below the threshold).
        by_usn = {n["usn"]: n for n in notes}
        self.assertEqual(set(by_usn), {"4MN23CS068", "4MN23CS033"})
        self.assertTrue(all(n["status"] == "mock" for n in notes))
        self.assertEqual(by_usn["4MN23CS068"]["phone"], "XXXXXX0001")  # phone is masked in history
        self.assertIn("0.0%", by_usn["4MN23CS068"]["message"])
        self.assertIn("66.7%", by_usn["4MN23CS033"]["message"])
        # cooldown: running the check again does not send another alert (only Poorvika is still below)
        self.assertEqual(self.call("POST", "/notifications/run-check", self.fac).status_code, 403)  # admin only
        r = self.call("POST", "/notifications/run-check", self.admin).json()
        self.assertEqual((r["below_threshold"], r["alerted"], r["skipped_cooldown"]), (1, 0, 1))
        r = self.call("POST", f"/notifications/students/{self.state['4MN23CS068']}", self.fac)
        self.assertEqual(r.status_code, 409)
        r = self.call("POST", f"/notifications/students/{self.state['4MN23CS068']}?force=true", self.fac)
        self.assertEqual(r.status_code, 403)  # only admin may force
        r = self.call("POST", f"/notifications/students/{self.state['4MN23CS068']}?force=true", self.admin)
        self.assertEqual(r.json()["status"], "mock")
        r = self.call("POST", f"/notifications/students/{self.state['s1']}", self.fac)
        self.assertEqual(r.status_code, 409)  # 100% -> no alert

        self.assertEqual(self.call("GET", "/analytics/summary", self.fac).status_code, 403)  # admin dashboard
        summary = self.call("GET", "/analytics/summary", self.admin).json()
        self.assertEqual(summary["total_students"], 5)
        self.assertEqual(summary["total_teachers"], 2)
        self.assertEqual({(c["section"], c["students"]) for c in summary["classes"]}, {("A", 4), ("B", 1)})
        self.assertEqual(summary["total_sessions"], 4)
        self.assertEqual(summary["below_threshold_count"], 1)
        self.assertEqual(summary["notifications"]["mock"], 3)

    def test_15_threshold_is_configurable(self):
        self.assertEqual(self.call("PUT", "/settings", self.fac, json={"attendance_threshold": 80}).status_code, 403)
        self.assertEqual(self.call("PUT", "/settings", self.admin, json={"attendance_threshold": 150}).status_code, 422)
        r = self.call("PUT", "/settings", self.admin, json={"attendance_threshold": 80})
        self.assertEqual(r.json()["attendance_threshold"], 80.0)
        self.assertEqual(self.call("GET", "/analytics/summary", self.admin).json()["below_threshold_count"], 2)
        self.call("PUT", "/settings", self.admin, json={"attendance_threshold": 75})

    def test_16_student_app_flow(self):
        tok = self.login("4mn23cs068", "Student@123")
        me = self.call("GET", "/auth/me", tok).json()
        self.assertTrue(me["must_change_password"])
        self.assertEqual(self.call("POST", "/auth/change-password", tok,
                                   json={"current_password": "wrong-one1", "new_password": "NewPass@123"}
                                   ).status_code, 400)
        r = self.call("POST", "/auth/change-password", tok,
                      json={"current_password": "Student@123", "new_password": "NewPass@123"})
        self.assertEqual(r.status_code, 200)
        tok = self.login("4MN23CS068", "NewPass@123")
        self.assertFalse(self.call("GET", "/auth/me", tok).json()["must_change_password"])

        # students only see their own data and cannot use staff endpoints
        mine = self.call("GET", "/attendance?usn=4MN23CS016", tok).json()
        self.assertEqual({i["usn"] for i in mine["items"]}, {"4MN23CS068"})
        self.assertEqual(mine["total"], 4)
        self.assertEqual(self.call("GET", "/students", tok).status_code, 403)
        self.assertEqual(self.call("POST", "/attendance", tok, json={"session_id": 1, "usn": "4MN23CS068"}
                                   ).status_code, 403)
        summary = self.call("GET", "/me/summary", tok).json()
        self.assertEqual(summary["overall"]["percent"], 0.0)
        self.assertEqual(summary["subjects"][0]["code"], "21CS51")
        self.state["student_tok"] = tok
        self.state["absent_record"] = mine["items"][0]["id"]

    def test_17_absence_reason_upload_and_review(self):
        tok, rec = self.state["student_tok"], self.state["absent_record"]
        r = self.call("POST", "/absence-requests", tok, data={"attendance_id": rec, "reason": "short"})
        self.assertEqual(r.status_code, 422)  # reason too short
        r = self.call("POST", "/absence-requests", tok, data={"attendance_id": rec, "reason": "I was ill with fever."},
                      files={"attachment": ("note.exe", b"MZ\x90\x00binary", "application/octet-stream")})
        self.assertEqual(r.status_code, 415)  # wrong file type
        r = self.call("POST", "/absence-requests", tok, data={"attendance_id": rec, "reason": "I was ill with fever."},
                      files={"attachment": ("medical.pdf", PDF, "application/pdf")})
        self.assertEqual(r.status_code, 201, r.text)
        req = r.json()
        self.assertEqual((req["status"], req["has_attachment"]), ("pending", True))
        r = self.call("POST", "/absence-requests", tok, data={"attendance_id": rec, "reason": "Trying again twice."})
        self.assertEqual(r.status_code, 409)  # one open request per absence
        # another student's record is invisible
        other = self.call("GET", f"/attendance?usn=4MN23CS016", self.fac).json()["items"][0]["id"]
        r = self.call("POST", "/absence-requests", tok, data={"attendance_id": other, "reason": "Not my record at all"})
        self.assertEqual(r.status_code, 404)
        # attachment download: owner and staff yes
        self.assertEqual(self.call("GET", f"/absence-requests/{req['id']}/attachment", tok).content, PDF)
        self.assertEqual(self.call("GET", f"/absence-requests/{req['id']}/attachment", self.fac).status_code, 200)
        # review
        self.assertEqual(self.call("POST", f"/absence-requests/{req['id']}/review", tok,
                                   json={"decision": "approved"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/absence-requests/{req['id']}/review", self.fac,
                                   json={"decision": "rejected"}).status_code, 422)  # note required
        r = self.call("POST", f"/absence-requests/{req['id']}/review", self.fac,
                      json={"decision": "approved", "note": "Medical certificate seen"})
        self.assertEqual(r.json()["status"], "approved")
        # approved -> record becomes excused -> removed from classes held: 0 of 3 now
        summary = self.call("GET", "/me/summary", tok).json()
        self.assertEqual((summary["overall"]["held"], summary["overall"]["excused"]), (3, 1))
        lst = self.call("GET", "/absence-requests", tok).json()["items"]
        self.assertEqual(lst[0]["reviewer_name"], "Prof One")

    def test_18_staff_management_and_delete_rules(self):
        r = self.call("POST", "/users", self.admin, json={"username": "faculty3", "full_name": "Prof Three",
                                                          "role": "faculty", "password": "Faculty@999"})
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["must_change_password"])
        self.assertEqual(self.call("POST", "/users", self.admin, json={"username": "faculty3", "full_name": "X Y",
                                                                       "role": "faculty", "password": "Faculty@999"}
                                   ).status_code, 409)
        self.assertEqual(self.call("DELETE", f"/students/{self.state['s1']}", self.fac).status_code, 403)
        self.assertEqual(self.call("DELETE", f"/students/{self.state['s1']}", self.admin).status_code, 409)
        r = self.call("DELETE", f"/students/{self.state['other_section']}", self.admin)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.call("GET", f"/students/{self.state['other_section']}", self.admin).status_code, 404)
        # the deleted student's app login must be gone too
        r = self.call("POST", "/auth/login", json={"username": "4MN23CS099", "password": "Student@123"})
        self.assertEqual(r.status_code, 401)

    def test_19_faculty_cannot_close_someone_elses_session(self):
        tok3 = self.login("faculty3", "Faculty@999")
        sid = self._run_session(0, [], start="11:00", close=False)
        self.assertEqual(self.call("POST", f"/sessions/{sid}/close", tok3).status_code, 403)
        self.assertEqual(self.call("POST", f"/sessions/{sid}/close", self.admin).status_code, 200)

    def test_20_disabled_account_and_expired_token(self):
        import jwt as pyjwt
        expired = pyjwt.encode({"sub": "1", "role": "admin", "exp": 1}, os.environ["SECRET_KEY"], algorithm="HS256")
        r = self.call("GET", "/auth/me", expired)
        self.assertEqual(r.status_code, 401)
        self.assertIn("expired", r.json()["detail"])
        users = self.call("GET", "/users", self.admin).json()
        f3 = next(u for u in users if u["username"] == "faculty3")
        self.call("PATCH", f"/users/{f3['id']}", self.admin, json={"is_active": False})
        r = self.call("POST", "/auth/login", json={"username": "faculty3", "password": "Faculty@999"})
        self.assertEqual(r.status_code, 403)


    # ---------------------------------------------------------------- teacher assignments and scoping
    def test_21_teacher_without_assignment_sees_nothing(self):
        r = self.call("POST", "/users", self.admin, json={"username": "faculty4", "full_name": "Prof Four",
                                                          "role": "faculty", "password": "Faculty@444"})
        self.assertEqual(r.status_code, 201)
        self.state["f4_id"] = r.json()["id"]
        f4 = self.state["f4"] = self.login("faculty4", "Faculty@444")
        # an active class of faculty1 that faculty4 must not touch
        sid = self._run_session(0, ["4MN23CS016"], start="12:00", close=False)
        self.state["shared_session"] = sid
        record = self.call("GET", f"/attendance?session_id={sid}", self.fac).json()["items"][0]["id"]

        self.assertEqual(self.call("GET", "/students", f4).json()["total"], 0)
        self.assertEqual(self.call("GET", "/attendance", f4).json()["total"], 0)
        self.assertEqual(self.call("GET", "/sessions", f4).json()["total"], 0)
        self.assertEqual(self.call("GET", "/subjects", f4).json(), [])
        self.assertEqual(self.call("GET", "/classes", f4).json(), [])
        self.assertEqual(self.call("GET", "/assignments/mine", f4).json(), [])
        self.assertEqual(self.call("GET", "/absence-requests", f4).json()["items"], [])
        self.assertEqual(self.call("GET", "/notifications", f4).json()["total"], 0)
        self.assertEqual(self.call("GET", "/predictions", f4).json()["items"], [])
        self.assertEqual(self.call("GET", "/teacher/overview", f4).json()["classes"], [])
        self.assertEqual(self.call("GET", f"/students/{self.state['s1']}", f4).status_code, 404)
        self.assertEqual(self.call("GET", f"/predictions/students/{self.state['s1']}", f4).status_code, 404)
        self.assertEqual(self.call("GET", f"/sessions/{sid}", f4).status_code, 403)
        self.assertEqual(self.call("POST", "/attendance", f4, json={"session_id": sid, "usn": "4MN23CS026"}
                                   ).status_code, 403)
        self.assertEqual(self.call("POST", "/attendance/recognize", f4, json={"session_id": sid,
                                                                              "frames": [img_b64(GREEN) for _ in range(5)]}
                                   ).status_code, 403)
        self.assertEqual(self.call("PATCH", f"/attendance/{record}", f4, json={"status": "absent"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/sessions/{sid}/close", f4).status_code, 403)
        req = self.call("GET", "/absence-requests", self.admin).json()["items"][0]["id"]
        self.assertEqual(self.call("GET", f"/absence-requests/{req}/attachment", f4).status_code, 404)
        self.assertEqual(self.call("POST", f"/absence-requests/{req}/review", f4,
                                   json={"decision": "approved"}).status_code, 404)
        self.assertEqual(self.call("POST", f"/notifications/students/{self.state['4MN23CS068']}", f4).status_code, 404)
        self.assertEqual(self.call("POST", f"/students/{self.state['s1']}/face", f4,
                                   json={"images": [img_b64(GREEN)] * 3}).status_code, 404)

    def test_22_assignment_rules_and_access_after_assigning(self):
        f4, f4_id = self.state["f4"], self.state["f4_id"]
        admin_id = self.call("GET", "/auth/me", self.admin).json()["id"]
        subj = self.state["subject"]
        # only admins manage assignments
        self.assertEqual(self.call("GET", "/assignments", self.fac).status_code, 403)
        self.assertEqual(self.call("POST", "/assignments", self.fac,
                                   json={"teacher_id": f4_id, "subject_id": subj, "section": "A"}).status_code, 403)
        # validation
        self.assertEqual(self.call("POST", "/assignments", self.admin,
                                   json={"teacher_id": admin_id, "subject_id": subj, "section": "A"}).status_code, 422)
        self.assertEqual(self.call("POST", "/assignments", self.admin,
                                   json={"teacher_id": f4_id, "subject_id": 999, "section": "A"}).status_code, 404)
        self.assertEqual(self.call("POST", "/assignments", self.admin,
                                   json={"teacher_id": f4_id, "subject_id": subj, "section": "A-1"}).status_code, 422)
        r = self.call("POST", "/assignments", self.admin, json={"teacher_id": f4_id, "subject_id": subj, "section": "A"})
        self.assertEqual(r.status_code, 201, r.text)
        assignment = r.json()
        self.assertEqual(assignment["students"], 4)
        self.assertEqual(self.call("POST", "/assignments", self.admin,
                                   json={"teacher_id": f4_id, "subject_id": subj, "section": "a"}).status_code, 409)
        # now faculty4 shares section A with faculty1
        self.assertEqual(self.call("GET", "/students", f4).json()["total"], 4)
        self.assertEqual(len(self.call("GET", "/assignments/mine", f4).json()), 1)
        self.assertEqual([s["code"] for s in self.call("GET", "/subjects", f4).json()], ["21CS51"])
        sid = self.state["shared_session"]
        self.assertEqual(self.call("GET", f"/sessions/{sid}", f4).status_code, 200)
        self.assertEqual(self.call("POST", f"/sessions/{sid}/close", f4).status_code, 200)

        # a second subject taught only by faculty4: faculty1 must not see its percentages
        r = self.call("POST", "/subjects", self.admin, json={"code": "21CS52", "name": "Computer Networks",
                                                             "department": "CSE", "semester": 5, "planned_sessions": 10})
        subj2 = r.json()["id"]
        self.call("POST", "/assignments", self.admin, json={"teacher_id": f4_id, "subject_id": subj2, "section": "A"})
        s2 = self.call("POST", "/sessions", f4, json={"subject_id": subj2, "section": "A",
                                                      "session_date": college_today().isoformat(), "start_time": "14:00"})
        self.assertEqual(s2.status_code, 201, s2.text)
        self.assertEqual(self.call("POST", f"/sessions/{s2.json()['id']}/close", f4).status_code, 200)
        self.assertEqual(self.call("POST", "/sessions", self.fac, json={
            "subject_id": subj2, "section": "A", "session_date": college_today().isoformat(),
            "start_time": "15:00"}).status_code, 403)
        fac_view = {i["usn"]: i for i in self.call("GET", "/analytics/students", self.fac).json()["items"]}
        self.assertEqual([x["code"] for x in fac_view["4MN23CS016"]["subjects"]], ["21CS51"])
        adm_view = {i["usn"]: i for i in self.call("GET", "/analytics/students", self.admin).json()["items"]}
        self.assertEqual([x["code"] for x in adm_view["4MN23CS016"]["subjects"]], ["21CS51", "21CS52"])
        self.assertEqual(self.call("GET", f"/attendance?subject_id={subj2}", self.fac).json()["total"], 0)
        self.assertEqual(self.call("GET", f"/attendance?subject_id={subj2}", f4).json()["total"], 4)

        # teacher dashboard
        ov = self.call("GET", "/teacher/overview", self.fac).json()
        self.assertEqual([(c["subject_code"], c["section"], c["students"]) for c in ov["classes"]], [("21CS51", "A", 4)])
        self.assertGreaterEqual(ov["classes"][0]["sessions_held"], 5)
        self.assertIsNotNone(ov["classes"][0]["class_percent"])
        self.assertIn("4MN23CS068", [b["usn"] for b in ov["below_threshold"]])
        fac_id = self.call("GET", "/auth/me", self.fac).json()["id"]
        self.assertEqual(self.call("GET", f"/teacher/overview?teacher_id={fac_id}", self.admin).status_code, 200)
        self.assertEqual(self.call("GET", f"/teacher/overview?teacher_id={fac_id}", f4).status_code, 403)
        self.assertEqual(self.call("GET", "/teacher/overview", self.admin).status_code, 409)
        self.assertEqual(len(self.call("GET", "/teacher/overview", f4).json()["classes"]), 2)

        # removing the assignment takes the class away again; recorded attendance stays
        self.assertEqual(self.call("DELETE", f"/assignments/{assignment['id']}", self.fac).status_code, 403)
        self.assertEqual(self.call("DELETE", f"/assignments/{assignment['id']}", self.admin).status_code, 200)
        self.assertEqual(self.call("GET", f"/sessions/{sid}", f4).status_code, 403)
        self.assertEqual(self.call("GET", f"/attendance?session_id={sid}", self.fac).json()["total"], 4)
        # faculty4 still teaches 21CS52 to section A, so the students stay visible
        self.assertEqual(self.call("GET", "/students", f4).json()["total"], 4)

    # ---------------------------------------------------------------- bulk student import
    def _preview(self, token, content, name="list.csv", **form):
        return self.call("POST", "/students/import/preview", token, files={"file": (name, content)},
                         data={k: str(v) for k, v in form.items()})

    def test_23_import_preview(self):
        csv_text = ("Sl No,USN,Name of the Student,Sem,Sec,Father Mobile\n"
                    "1,4MN23CS201,Import One,5,C,9876511111\n"
                    "2,4mn23cs202,Import Two,V,,98765 22222\n"          # section from the default
                    "3,4MN23CS016,Bindu J,5,A,9876543210\n"             # already registered
                    "4,4MN23CS201,Import One Again,5,C,9876511111\n"    # duplicate inside the file
                    "5,4MN23CS203,No Phone,5,C,\n")                     # missing parent mobile
        self.assertEqual(self._preview(self.fac, csv_text.encode()).status_code, 403)
        r = self._preview(self.admin, csv_text.encode(), default_section="C")
        self.assertEqual(r.status_code, 200, r.text)
        js = r.json()
        self.assertEqual([row["status"] for row in js["rows"]], ["new", "new", "exists", "error", "error"])
        self.assertEqual(js["summary"]["new"], 2)
        self.assertEqual(js["rows"][1]["data"]["section"], "C")
        self.assertEqual(js["rows"][1]["data"]["usn"], "4MN23CS202")
        self.assertIn("Duplicate USN", js["rows"][3]["errors"][0])
        self.assertIn("Parent mobile number missing", js["rows"][4]["errors"])
        self.assertTrue(any("taken from the USN" in w for w in js["rows"][0]["warnings"]))  # no Branch column
        self.assertIn("Department", js["missing_columns"])
        r = self._preview(self.admin, csv_text.encode(), default_section="C", update_existing="true")
        self.assertEqual(r.json()["rows"][2]["status"], "update")
        self.assertEqual(self._preview(self.admin, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64,
                                       name="old.xls").status_code, 422)
        self.state["import_rows"] = [row["data"] for row in js["rows"]]

    def test_24_import_commit_creates_logins(self):
        rows = self.state["import_rows"]
        self.assertEqual(self.call("POST", "/students/import/commit", self.fac, json={"rows": rows}).status_code, 403)
        # a row edited in the browser to an invalid phone is caught again on the server
        tampered = dict(rows[0], usn="4MN23CS299", parent_phone="12")
        r = self.call("POST", "/students/import/commit", self.admin, json={"rows": rows + [tampered]})
        self.assertEqual(r.status_code, 200, r.text)
        js = r.json()
        self.assertEqual((js["created"], js["updated"], js["skipped"]), (2, 0, 1))
        self.assertEqual(len(js["failed"]), 3)  # duplicate, missing phone, tampered phone
        creds = {c["usn"]: c["temporary_password"] for c in js["credentials"]}
        self.assertEqual(set(creds), {"4MN23CS201", "4MN23CS202"})
        # the generated login works and must be changed at first login
        tok = self.login("4MN23CS202", creds["4MN23CS202"])
        self.assertTrue(self.call("GET", "/auth/me", tok).json()["must_change_password"])
        st = self.call("GET", "/students?search=4MN23CS202", self.admin).json()["items"][0]
        self.assertEqual((st["semester"], st["section"], st["department"], st["parent_phone"]), (5, "C", "CSE", "9876522222"))
        # importing the same file again creates nothing
        js = self.call("POST", "/students/import/commit", self.admin, json={"rows": rows[:2]}).json()
        self.assertEqual((js["created"], js["skipped"], js["credentials"]), (0, 2, []))
        # next semester: re-upload with update_existing moves the students to semester 6 section D
        moved = [dict(r, semester=6, section="D") for r in rows[:2]]
        js = self.call("POST", "/students/import/commit", self.admin, json={"rows": moved, "update_existing": True}).json()
        self.assertEqual((js["created"], js["updated"]), (0, 2))
        st = self.call("GET", "/students?search=4MN23CS201", self.admin).json()["items"][0]
        self.assertEqual((st["semester"], st["section"]), (6, "D"))
        # an Excel file goes through the same checks
        from openpyxl import Workbook
        import io as _io
        wb = Workbook()
        wb.active.append(["USN", "Student Name", "Semester", "Section", "Department", "Parent Mobile"])
        wb.active.append(["4MN23ME001", "Excel Student", 3, "A", "ME", 9876533333])
        buf = _io.BytesIO()
        wb.save(buf)
        r = self._preview(self.admin, buf.getvalue(), name="list.xlsx")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["file_type"], r.json()["rows"][0]["status"]), ("xlsx", "new"))

    # ---------------------------------------------------------------- timetable
    def test_25_timetable_upload(self):
        for code, name in (("21CS53", "Database Management Systems"), ("21CS54", "Artificial Intelligence"),
                           ("21CSL57", "Computer Networks Lab")):
            self.call("POST", "/subjects", self.admin, json={"code": code, "name": name, "department": "CSE",
                                                             "semester": 5, "planned_sessions": 20})
        ids = {}
        for username, name in (("ravi", "Ravi Kumar"), ("meena", "Meena S"), ("anil", "Anil Rao")):
            r = self.call("POST", "/users", self.admin, json={"username": username, "full_name": name,
                                                              "role": "faculty", "password": "Teacher@123"})
            ids[username] = r.json()["id"]
            self.state[username] = self.login(username, "Teacher@123")
        self.state["tt_ids"] = ids
        grid = (Path(__file__).parent / "fixtures" / "timetable_grid.xlsx").read_bytes()
        files = {"file": ("timetable.xlsx", grid)}
        self.assertEqual(self.call("POST", "/timetable/import/preview", self.fac, files=files).status_code, 403)
        r = self.call("POST", "/timetable/import/preview", self.admin, files=files)
        self.assertEqual(r.status_code, 200, r.text)
        js = r.json()
        self.assertEqual({(c["semester"], c["section"]) for c in js["classes"]}, {(5, "A"), (5, "B")})
        self.assertEqual(js["summary"]["errors"], 2)  # teacher double-booked + unknown subject on sheet 5B
        good_a = [p for p in js["periods"] if p["section"] == "A" and not p["errors"]]
        self.assertEqual(len(good_a), 26)
        body = {"periods": [{k: p[k] for k in ("department", "semester", "section", "weekday", "start_time",
                                               "end_time", "subject_id", "teacher_id", "room")} for p in good_a]}
        self.assertEqual(self.call("POST", "/timetable/import/commit", self.fac, json=body).status_code, 403)
        r = self.call("POST", "/timetable/import/commit", self.admin, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["classes"], r.json()["periods"]), (1, 26))
        self.assertEqual(r.json()["assignments_added"], 5)  # ravi x2, meena x2, anil x1 for section A
        # saving a period that double-books Ravi against the saved 5A timetable is refused as a whole
        clash = dict(body["periods"][0], section="B")
        r = self.call("POST", "/timetable/import/commit", self.admin, json={"periods": [clash]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("already teaches", str(r.json()["detail"]))
        # viewing: admin by class, a teacher sees their own periods
        a = self.call("GET", "/timetable?department=CSE&semester=5&section=A", self.admin).json()["items"]
        self.assertEqual(len(a), 26)
        mine = self.call("GET", "/timetable?mine=true", self.state["anil"]).json()["items"]
        self.assertTrue(mine and all(x["teacher_name"] == "Anil Rao" for x in mine))
        # without mine=true a teacher still sees only their own subjects, not the whole class timetable
        seen = self.call("GET", "/timetable", self.state["anil"]).json()["items"]
        self.assertEqual({x["subject_code"] for x in seen}, {"21CS54"})
        self.assertEqual(self.call("GET", "/timetable/classes", self.admin).json(),
                         [{"department": "CSE", "semester": 5, "section": "A", "periods": 26}])
        # a corrupted/invalid image is refused with a clear 422 message; uploading again replaces the class timetable
        r = self.call("POST", "/timetable/import/preview", self.admin, files={"file": ("tt.jpg", b"\xff\xd8\xff\xe0" + b"0" * 64)})
        self.assertEqual(r.status_code, 422)
        self.assertIn("image", r.json()["detail"].lower())
        r = self.call("POST", "/timetable/import/commit", self.admin, json={"periods": body["periods"][:3]})
        self.assertEqual(r.json()["periods"], 3)
        self.assertEqual(len(self.call("GET", "/timetable?section=A", self.admin).json()["items"]), 3)
        self.assertEqual(self.call("DELETE", "/timetable/class?department=CSE&semester=5&section=A",
                                   self.state["ravi"]).status_code, 403)

    def test_26_start_attendance_from_today_timetable(self):
        ids, subj = self.state["tt_ids"], self.state["subject"]  # 21CS51
        wd = college_today().weekday()
        other_day = (wd + 1) % 7
        period = lambda wday, start, end, teacher: {"department": "CSE", "semester": 5, "section": "A",  # noqa: E731
                                                    "weekday": wday, "start_time": start, "end_time": end,
                                                    "subject_id": subj, "teacher_id": teacher, "room": "LH-1"}
        r = self.call("POST", "/timetable/import/commit", self.admin, json={"create_assignments": False, "periods": [
            period(wd, "07:00", "07:55", ids["ravi"]), period(wd, "08:00", "08:55", ids["meena"]),
            period(other_day, "07:00", "07:55", ids["ravi"])]})
        self.assertEqual(r.status_code, 200, r.text)
        ravi, meena, anil = self.state["ravi"], self.state["meena"], self.state["anil"]
        today_items = self.call("GET", "/timetable/today", ravi).json()["items"]
        self.assertTrue(all(x["teacher_name"] == "Ravi Kumar" or x["subject_code"] in ("21CS51", "21CS53")
                            for x in today_items))  # only Ravi's own periods / assigned subjects
        mine = [x for x in today_items if x["start_time"] == "07:00"]
        self.assertEqual(len(mine), 1)
        self.assertIsNone(mine[0]["session"])
        r = self.call("POST", f"/timetable/slots/{mine[0]['id']}/start", ravi)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["created"])
        sess = r.json()["session"]
        self.assertEqual((sess["status"], sess["subject_code"], sess["start_time"]), ("active", "21CS51", "07:00:00"))
        again = self.call("POST", f"/timetable/slots/{mine[0]['id']}/start", ravi).json()
        self.assertEqual((again["created"], again["session"]["id"]), (False, sess["id"]))
        self.assertEqual(self.call("GET", "/timetable/today", ravi).json()["items"][0]["session"]["status"], "active")
        # Anil does not teach this period
        self.assertEqual(self.call("POST", f"/timetable/slots/{mine[0]['id']}/start", anil).status_code, 403)
        # a period on another weekday cannot be started today
        other = [x for x in self.call("GET", "/timetable?section=A", self.admin).json()["items"] if x["weekday"] == other_day]
        self.assertEqual(self.call("POST", f"/timetable/slots/{other[0]['id']}/start", ravi).status_code, 409)
        # Meena is named in the timetable but has no assignment yet: starting it adds the assignment
        m = [x for x in self.call("GET", "/timetable/today", meena).json()["items"] if x["start_time"] == "08:00"][0]
        r = self.call("POST", f"/timetable/slots/{m['id']}/start", meena)
        self.assertEqual((r.status_code, r.json()["created"]), (200, True))
        self.assertIn("21CS51", [a["subject_code"] for a in self.call("GET", "/assignments/mine", meena).json()])

    # ---------------------------------------------------------------- leave certificates (Update 4)
    def _day(self, offset):
        return college_today() - timedelta(days=offset)

    def _records(self, usn):
        items = self.call("GET", f"/attendance?usn={usn}&page_size=200", self.admin).json()["items"]
        return {i["session_id"]: i for i in items}

    def _wait_checked(self, leave_id):
        for _ in range(150):
            d = self.call("GET", f"/leaves/{leave_id}", self.admin).json()
            if d["analysis_status"] != "pending":
                return d
            time.sleep(0.2)
        self.fail("certificate analysis did not finish")

    def _leave(self, tok, start, end, data, name="certificate.pdf", reason="Viral fever, doctor advised rest."):
        return self.call("POST", "/leaves", tok, data={"start_date": start.isoformat(), "end_date": end.isoformat(),
                                                       "reason": reason}, files={"certificate": (name, data)})

    def test_27_leave_certificate_upload_analysis_and_approval(self):
        everyone_else = ["4MN23CS026", "4MN23CS033", "4MN23CS068"]
        outside = self._run_session(12, everyone_else)                      # Bindu absent, outside the leave
        missed = self._run_session(9, ["4MN23CS033", "4MN23CS068"])         # Bindu + Gagan absent
        attended = self._run_session(8, ["4MN23CS016"] + everyone_else)     # Bindu present
        still_open = self._run_session(7, ["4MN23CS033"], start="10:00", close=False)
        self.state.update(leave_sessions=(outside, missed, attended, still_open))
        start, end = self._day(9), self._day(7)
        good = cert_pdf(start=f"{start:%d/%m/%Y}", end=f"{end:%d/%m/%Y}", issued=f"{self._day(6):%d/%m/%Y}")
        self.state["good_cert"] = good
        tok = self.login("4MN23CS016", "Student@123")

        # validation
        self.assertEqual(self._leave(self.fac, start, end, good).status_code, 403)          # students only
        self.assertEqual(self._leave(tok, end, start, good).status_code, 422)               # ends before it starts
        self.assertEqual(self._leave(tok, self._day(40), self._day(5), good).status_code, 422)  # > 30 days
        self.assertEqual(self._leave(tok, self._day(45), self._day(44), good).status_code, 422)  # deadline passed
        self.assertEqual(self._leave(tok, self._day(-40), self._day(-41), good).status_code, 422)
        self.assertEqual(self._leave(tok, self._day(-40), self._day(-40), good).status_code, 422)  # too far ahead
        self.assertEqual(self._leave(tok, start, end, good, reason="ill").status_code, 422)
        self.assertEqual(self._leave(tok, start, end, b"MZ\x90\x00exe", "c.exe").status_code, 415)

        r = self._leave(tok, start, end, good)
        self.assertEqual(r.status_code, 201, r.text)
        mine = r.json()
        self.assertEqual((mine["status"], mine["days"]), ("pending", 3))
        for hidden in ("verdict", "indicators", "extracted", "ocr_text"):
            self.assertNotIn(hidden, mine)  # students never see the warning signs
        lid = mine["id"]
        self.state["leave1"] = lid
        self.assertEqual(self._leave(tok, self._day(8), self._day(8), good).status_code, 409)  # overlaps

        d = self._wait_checked(lid)
        self.assertEqual(d["verdict"], "none_found", d["indicators"])
        self.assertIn("does not prove", d["verdict_text"])
        self.assertEqual((d["extracted"]["leave_from"], d["extracted"]["leave_to"]), (start.isoformat(), end.isoformat()))
        self.assertTrue(d["extracted"]["usn_matches"])
        cov = d["covered"]["summary"]
        self.assertEqual((cov["to_excuse"], cov["attended"]), (2, 1))  # the missed class + the open session
        self.assertTrue(d["can_review"])
        self.assertNotIn(outside, [c["session_id"] for c in d["covered"]["classes"]])

        # who can see what
        listed = self.call("GET", "/leaves", tok).json()["items"]
        self.assertEqual(([x["id"] for x in listed], listed[0]["stage"]), ([lid], "Waiting for review"))
        self.assertNotIn("verdict", listed[0])
        self.assertEqual(self.call("GET", f"/leaves/{lid}/certificate", tok).content, good)
        self.assertEqual(self.call("GET", f"/leaves/{lid}/error-level", tok).status_code, 403)
        other = self.login("4MN23CS068", "NewPass@123")
        self.assertEqual(self.call("GET", f"/leaves/{lid}", other).status_code, 404)
        self.assertEqual(self.call("GET", f"/leaves/{lid}/certificate", other).status_code, 404)
        self.assertEqual(self.call("GET", "/leaves", other).json()["items"], [])
        self.assertIn(lid, [x["id"] for x in self.call("GET", "/leaves", self.fac).json()["items"]])
        self.assertFalse(self.call("GET", f"/leaves/{lid}", self.fac).json()["can_review"])
        self.call("POST", "/users", self.admin, json={"username": "faculty5", "full_name": "Prof Five",
                                                      "role": "faculty", "password": "Teacher@123"})
        fac2 = self.login("faculty5", "Teacher@123")  # teaches nobody in this class
        self.assertEqual(self.call("GET", f"/leaves/{lid}", fac2).status_code, 404)
        self.assertEqual(self.call("GET", "/leaves", fac2).json()["items"], [])

        # only the admin decides; approving changes only Bindu's absences inside the dates
        self.assertEqual(self.call("POST", f"/leaves/{lid}/review", self.fac,
                                   json={"decision": "approved"}).status_code, 403)
        r = self.call("POST", f"/leaves/{lid}/review", self.admin, json={"decision": "approved"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["corrected_count"], 1)
        self.assertEqual(self.call("POST", f"/leaves/{lid}/review", self.admin,
                                   json={"decision": "rejected", "note": "changed mind"}).status_code, 409)
        bindu, gagan = self._records("4MN23CS016"), self._records("4MN23CS026")
        self.assertEqual((bindu[missed]["status"], bindu[missed]["method"]), ("excused", "leave"))
        self.assertEqual(bindu[attended]["status"], "present")
        self.assertEqual(bindu[outside]["status"], "absent")    # outside the leave dates: unchanged
        self.assertEqual(gagan[missed]["status"], "absent")     # another student: unchanged
        self.assertNotIn(still_open, bindu)

        # a class inside the leave closed later is excused automatically
        self.assertEqual(self.call("POST", f"/sessions/{still_open}/close", self.fac).status_code, 200)
        bindu, gagan = self._records("4MN23CS016"), self._records("4MN23CS026")
        self.assertEqual((bindu[still_open]["status"], bindu[still_open]["method"]), ("excused", "leave"))
        self.assertEqual(gagan[still_open]["status"], "absent")

        # every change is in the audit log
        log = self.call("GET", f"/attendance-audit?student_id={self.state['s1']}", self.admin).json()["items"]
        leave_log = [a for a in log if a["reference"] == f"Leave #{lid}"]
        self.assertEqual(sorted((a["session_id"], a["old_status"], a["new_status"]) for a in leave_log),
                         sorted([(missed, "absent", "excused"), (still_open, None, "excused")]))
        self.assertEqual({a["changed_by"] for a in leave_log}, {"Admin", "Prof One"})
        self.assertEqual(len(self.call("GET", f"/leaves/{lid}", self.admin).json()["history"]), 2)
        self.assertEqual(self.call("GET", "/attendance-audit", tok).status_code, 403)
        mine = self.call("GET", "/leaves", tok).json()["items"][0]
        self.assertEqual((mine["stage"], mine["corrected_count"]), ("Approved", 1))

    def test_28_flagged_certificate_needs_verification(self):
        outside, missed, attended, _ = self.state["leave_sessions"]
        tok = self.login("4MN23CS026", "Student@123")
        day = self._day(9)
        # Gagan uploads Bindu's certificate: wrong USN + same file as another student's leave
        r = self._leave(tok, day, day, self.state["good_cert"])
        self.assertEqual(r.status_code, 201, r.text)
        lid = r.json()["id"]
        d = self._wait_checked(lid)
        self.assertEqual(d["verdict"], "indicators_found")
        found = {i["code"]: i["severity"] for i in d["indicators"]}
        self.assertEqual((found.get("usn_mismatch"), found.get("duplicate_file")), ("strong", "strong"))
        self.assertEqual(self.call("GET", "/leaves?verdict=indicators_found", self.admin).json()["items"][0]["id"], lid)

        review = lambda body: self.call("POST", f"/leaves/{lid}/review", self.admin, json=body)  # noqa: E731
        self.assertEqual(review({"decision": "approved"}).status_code, 422)
        self.assertEqual(review({"decision": "approved", "verified": True}).status_code, 422)      # note needed
        self.assertEqual(review({"decision": "rejected"}).status_code, 422)
        r = review({"decision": "rejected", "note": "Certificate belongs to another student"})
        self.assertEqual(r.json()["status"], "rejected")
        self.assertEqual(self._records("4MN23CS026")[missed]["status"], "absent")
        mine = self.call("GET", "/leaves", tok).json()["items"][0]
        self.assertEqual((mine["stage"], mine["review_note"]), ("Rejected", "Certificate belongs to another student"))
        self.assertEqual(self.call("POST", f"/leaves/{lid}/reanalyse", self.admin).status_code, 409)

        # a rejected leave does not block a new upload; a flagged one can be approved after manual verification
        ai = (Path(__file__).parent / "fixtures" / "cert_ai.png").read_bytes()
        r = self._leave(tok, day, day, ai, "cert.png")
        self.assertEqual(r.status_code, 201, r.text)
        lid2 = r.json()["id"]
        self.assertEqual(self._wait_checked(lid2)["verdict"], "indicators_found")
        r = self.call("POST", f"/leaves/{lid2}/review", self.admin,
                      json={"decision": "approved", "verified": True, "note": "Called the clinic, confirmed visit"})
        self.assertEqual((r.status_code, r.json()["corrected_count"]), (200, 1))
        d = self.call("GET", f"/leaves/{lid2}", self.admin).json()
        self.assertTrue(d["verified_manually"])
        self.assertEqual(d["reviewer_name"], "Admin")
        self.assertEqual(self._records("4MN23CS026")[missed]["status"], "excused")

    def test_29_manual_correction_audit_and_leave_settings(self):
        _, missed, _, _ = self.state["leave_sessions"]
        rec = self._records("4MN23CS033")[missed]
        r = self.call("PATCH", f"/attendance/{rec['id']}", self.fac, json={"status": "absent"})
        self.assertEqual(r.status_code, 200, r.text)
        log = self.call("GET", "/attendance-audit?source=manual_correction", self.fac).json()["items"]
        self.assertEqual((log[0]["attendance_id"], log[0]["old_status"], log[0]["new_status"], log[0]["changed_by"]),
                         (rec["id"], "present", "absent", "Prof One"))
        fac2 = self.login("faculty5", "Teacher@123")
        self.assertEqual(self.call("GET", "/attendance-audit", fac2).json()["items"], [])
        # the limits are admin settings
        self.assertEqual(self.call("PUT", "/settings", self.admin, json={"leave_max_days": 2}).status_code, 200)
        tok = self.login("4MN23CS033", "Student@123")
        r = self._leave(tok, self._day(3), self._day(1), self.state["good_cert"])
        self.assertEqual(r.status_code, 422)
        self.assertIn("at most 2 days", r.json()["detail"])
        self.assertEqual(self.call("PUT", "/settings", self.admin, json={"leave_max_days": 0}).status_code, 422)
        self.call("PUT", "/settings", self.admin, json={"leave_max_days": 30})


    # ---------------------------------------------------------------- predictive analytics (Update 5)
    def _ece_class(self):
        """An isolated class (ECE 3A) with known records: E1 attends everything, E2 misses every EC32 class,
        E3 misses every Monday."""
        if "ece" in self.state:
            return self.state["ece"]
        a = self.admin
        subs = {}
        for code, name in (("EC31", "Signals"), ("EC32", "Circuits")):
            r = self.call("POST", "/subjects", a, json={"code": code, "name": name, "department": "ECE", "semester": 3,
                                                       "planned_sessions": 10})
            self.assertEqual(r.status_code, 201, r.text)
            subs[code] = r.json()["id"]
        for usn, name in (("4MN23EC001", "Esha One"), ("4MN23EC002", "Eshan Two"), ("4MN23EC003", "Ekta Three")):
            r = self.call("POST", "/students", a, json=self.student_payload(usn, name, department="ECE", semester=3))
            self.assertEqual(r.status_code, 201, r.text)
        t = college_today()
        days = [t - timedelta(days=o) for o in range(1, 29)]
        mondays = sorted(d for d in days if d.weekday() == 0)[-3:]
        wednesdays = sorted(d for d in days if d.weekday() == 2)[-3:]

        def run(code, d, start, present):
            r = self.call("POST", "/sessions", a, json={"subject_id": subs[code], "section": "A",
                                                        "session_date": d.isoformat(), "start_time": start})
            self.assertEqual(r.status_code, 201, r.text)
            sid = r.json()["id"]
            for usn in present:
                self.assertEqual(self.call("POST", "/attendance", a, json={"session_id": sid, "usn": usn}).status_code, 201)
            self.assertEqual(self.call("POST", f"/sessions/{sid}/close", a).status_code, 200)

        for d in mondays:
            run("EC31", d, "09:00", ["4MN23EC001", "4MN23EC002"])
        for d in wednesdays:
            run("EC31", d, "09:00", ["4MN23EC001", "4MN23EC002", "4MN23EC003"])
            run("EC32", d, "11:00", ["4MN23EC001", "4MN23EC003"])
        self.state["ece"] = subs
        return subs

    def test_30_six_graphs_from_real_records(self):
        subs = self._ece_class()
        r = self.call("GET", "/analytics/charts?department=ECE&semester=3", self.admin)
        self.assertEqual(r.status_code, 200, r.text)
        c = r.json()
        self.assertEqual(c["students"], 3)
        self.assertEqual(c["present_absent"], {"present": 21, "absent": 6, "excused": 0, "percent": 77.8})
        self.assertEqual((sum(m["present"] for m in c["monthly"]), sum(m["absent"] for m in c["monthly"])), (21, 6))
        self.assertTrue(all(m["percent"] is None or 0 <= m["percent"] <= 100 for m in c["monthly"]))
        self.assertEqual({s["code"]: (s["present"], s["absent"], s["percent"]) for s in c["subjects"]},
                         {"EC31": (15, 3, 83.3), "EC32": (6, 3, 66.7)})
        self.assertEqual({w["day"]: (w["classes"], w["absent"], w["absence_rate"]) for w in c["weekday"]},
                         {"Monday": (9, 3, 33.3), "Wednesday": (18, 3, 16.7)})
        self.assertEqual(sum(x["students"] for x in c["risk_distribution"]), 3)
        pva = {p["code"]: p for p in c["predicted_vs_actual"]}
        self.assertEqual((pva["EC31"]["actual"], pva["EC32"]["actual"]), (83.3, 66.7))
        self.assertTrue(all(p["projected"] is not None and p["ml_predicted"] is None for p in pva.values()))
        # one subject only
        one = self.call("GET", f"/analytics/charts?department=ECE&subject_id={subs['EC32']}", self.admin).json()
        self.assertEqual([s["code"] for s in one["subjects"]], ["EC32"])
        self.assertEqual(one["present_absent"]["absent"], 3)
        self.assertEqual([w["day"] for w in one["weekday"]], ["Wednesday"])
        # teachers see only their own classes; students cannot use staff analytics
        mine = self.call("GET", "/analytics/charts?department=ECE", self.fac).json()
        self.assertEqual((mine["students"], mine["subjects"], mine["monthly"]), (0, [], []))
        self.assertEqual(self.call("GET", f"/analytics/charts?subject_id={subs['EC31']}", self.fac).status_code, 404)
        self.assertEqual(self.call("GET", "/analytics/charts", self.login("4MN23CS068", "NewPass@123")).status_code, 403)
        fac_all = self.call("GET", "/analytics/charts", self.fac).json()
        self.assertEqual({s["code"] for s in fac_all["subjects"]}, {"21CS51"})

    def test_31_absence_patterns(self):
        self._ece_class()
        r = self.call("GET", "/analytics/patterns?department=ECE", self.admin)
        self.assertEqual(r.status_code, 200, r.text)
        js = r.json()
        self.assertEqual(js["students_checked"], 3)
        found = {i["usn"]: {(f["type"], f.get("weekday"), f.get("subject_code")) for f in i["findings"]} for i in js["items"]}
        self.assertNotIn("4MN23EC001", found)                       # attends everything
        self.assertIn(("subject", None, "EC32"), found["4MN23EC002"])  # misses one subject
        self.assertIn(("weekday", 0, None), found["4MN23EC003"])       # misses Mondays
        self.assertNotIn("subject", {t for t, _, _ in found["4MN23EC003"]})  # EC31 is on Mondays: not a subject pattern
        self.assertNotIn("weekday", {t for t, _, _ in found["4MN23EC002"]})
        monday = next(f for i in js["items"] if i["usn"] == "4MN23EC003" for f in i["findings"] if f["type"] == "weekday")
        self.assertEqual((monday["title"], monday["strength"]), ("Often absent on Mondays", "strong"))
        self.assertIn("3 of 3 Monday classes (100%)", monday["detail"])
        only = self.call("GET", "/analytics/patterns?department=ECE&type=subject", self.admin).json()["items"]
        self.assertEqual([i["usn"] for i in only], ["4MN23EC002"])
        self.assertEqual(self.call("GET", "/analytics/patterns?department=ECE", self.fac).json()["items"], [])
        # the same findings appear with the predictions
        preds = {p["usn"]: p for p in self.call("GET", "/predictions?department=ECE", self.admin).json()["items"]}
        self.assertTrue(any(f["type"] == "weekday" for f in preds["4MN23EC003"]["patterns"]))
        det = self.call("GET", f"/predictions/students/{preds['4MN23EC003']['student_id']}", self.admin).json()
        self.assertEqual([w["day"] for w in det["patterns"]["weekdays"]], ["Monday", "Wednesday"])
        # and in the student's own summary (Android app)
        me = self.call("GET", "/me/summary", self.login("4MN23EC003", "Student@123"))
        self.assertTrue(any(f["type"] == "weekday" for f in me.json()["patterns"]["findings"]))

    def test_32_model_comparison_and_synthetic_data(self):
        self._ece_class()
        students_before = self.call("GET", "/students?page_size=200", self.admin).json()["total"]
        demo = self.call("GET", "/analytics/synthetic-demo?students=16", self.fac)
        self.assertEqual(demo.status_code, 200, demo.text)
        d = demo.json()
        self.assertTrue(d["synthetic"] and all(s["id"].startswith("SYN-") and s["synthetic"] for s in d["students"]))
        rec = {x["profile"]: x for x in d["recovery"]}
        for profile in ("monday_absentee", "weekend_absentee", "subject_avoider", "regular"):
            self.assertEqual(rec[profile]["found"], rec[profile]["students"], profile)
        self.assertEqual(self.call("GET", "/analytics/models", self.fac).json()["available"], False)
        # training: admin only; real records are not enough yet; synthetic works and is labelled
        body = {"source": "synthetic", "students": 60}
        self.assertEqual(self.call("POST", "/analytics/models/train", self.fac, json=body).status_code, 403)
        r = self.call("POST", "/analytics/models/train", self.admin, json={"source": "real"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Not enough data", r.json()["detail"])
        self.assertEqual(self.call("POST", "/analytics/models/train", self.admin,
                                   json={"source": "synthetic", "students": 5}).status_code, 422)
        r = self.call("POST", "/analytics/models/train", self.admin, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        m = r.json()
        self.assertTrue(m["synthetic"] and m["data_source"].startswith("synthetic"))
        self.assertEqual({x["key"] for x in m["results"]},
                         {"baseline", "linear_regression", "logistic_regression", "decision_tree", "random_forest"})
        self.assertIn(m["chosen"], ("logistic_regression", "decision_tree", "random_forest"))
        self.assertEqual(sum(x["chosen"] for x in m["results"]), 1)
        self.assertGreater(len(m["predicted_vs_actual"]), 20)
        self.assertTrue(m["by_profile"])
        self.assertEqual(m["train_students"] + m["test_students"], 60)
        # synthetic training never touches real records
        self.assertEqual(self.call("GET", "/students?page_size=200", self.admin).json()["total"], students_before)
        # predictions now carry the model outputs next to the baseline, labelled synthetic
        p = self.call("GET", "/predictions?department=ECE", self.admin).json()
        self.assertTrue(p["rules"]["model"]["synthetic"])
        self.assertNotIn("predicted_vs_actual", p["rules"]["model"])
        e3 = next(x for x in p["items"] if x["usn"] == "4MN23EC003")
        self.assertTrue(0 <= e3["overall"]["shortage_probability"] <= 1)
        self.assertTrue(0 <= e3["overall"]["ml_predicted_percent"] <= 100)
        self.assertIsNotNone(e3["overall"]["projected_percent"])  # baseline still there
        self.assertTrue(all(s["shortage_probability"] is not None for s in e3["subjects"]))
        c = self.call("GET", "/analytics/charts?department=ECE", self.admin).json()
        self.assertTrue(c["model"]["synthetic"])
        self.assertTrue(all(x["ml_predicted"] is not None for x in c["predicted_vs_actual"]))
        # removing the model returns to the baseline
        self.assertEqual(self.call("DELETE", "/analytics/models", self.fac).status_code, 403)
        self.assertEqual(self.call("DELETE", "/analytics/models", self.admin).json()["available"], False)
        e3 = next(x for x in self.call("GET", "/predictions?department=ECE", self.admin).json()["items"]
                  if x["usn"] == "4MN23EC003")
        self.assertIsNone(e3["overall"]["shortage_probability"])

    # ---------------------------------------------------------------- student app: history, notifications (Update 6)
    def test_33_student_history(self):
        self._ece_class()
        tok = self.login("4MN23EC003", "Student@123")  # misses every Monday
        r = self.call("GET", "/me/history", tok)
        self.assertEqual(r.status_code, 200, r.text)
        h = r.json()
        self.assertEqual((sum(m["present"] for m in h["months"]), sum(m["absent"] for m in h["months"])), (6, 3))
        self.assertEqual(h["month"], h["months"][-1]["month"])
        for m in h["months"]:
            self.assertEqual(m["percent"], round(m["present"] / (m["present"] + m["absent"]) * 100, 1))
        total_days = 0
        for m in h["months"]:
            mh = self.call("GET", f"/me/history?month={m['month']}", tok).json()
            self.assertTrue(all(d["date"].startswith(m["month"]) for d in mh["days"]))
            self.assertEqual(sum(d["present"] for d in mh["days"]), m["present"])
            total_days += len(mh["days"])
            for d in mh["days"]:
                if d["weekday"] == "Monday":
                    self.assertEqual([c["status"] for c in d["classes"]], ["absent"])
                else:
                    self.assertEqual([c["code"] for c in d["classes"]], ["EC31", "EC32"])  # in time order
        self.assertEqual(total_days, 6)
        self.assertEqual(self.call("GET", "/me/history?month=2026-1", tok).status_code, 422)
        self.assertEqual(self.call("GET", "/me/history", self.fac).status_code, 403)

    def test_34_notifications_and_announcements(self):
        self._ece_class()
        tok = self.login("4MN23EC003", "Student@123")
        f = self.call("GET", "/me/notifications", tok).json()
        kinds = [i["kind"] for i in f["items"]]
        self.assertEqual(sum(1 for i in f["items"] if i["title"] == "Marked absent"), 3)
        self.assertEqual(sum(1 for i in f["items"] if i["title"] == "Marked present"), 6)
        warning = next(i for i in f["items"] if i["kind"] == "shortage")  # 66.7% < 75%
        self.assertIn("66.7%", warning["body"])
        self.assertEqual(f["unread"], len(f["items"]))
        self.assertEqual(len(set(i["id"] for i in f["items"])), len(kinds))
        seen = self.call("POST", "/me/notifications/seen", tok).json()["seen_at"]
        self.assertEqual(self.call("GET", "/me/notifications", tok).json()["unread"], 0)
        time.sleep(1.1)  # times are stored to the second

        # announcements: admin to one class; teachers only to their own classes
        ece = {"title": "Lab exam moved", "body": "The circuits lab exam is on Friday at 10:00.", "department": "ece",
               "semester": 3, "section": "a", "important": True}
        r = self.call("POST", "/announcements", self.admin, json=ece)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual((r.json()["audience"], r.json()["students"]), ("ECE · semester 3 · section A", 3))
        ece_id = r.json()["id"]
        self.assertEqual(self.call("POST", "/announcements", self.fac, json=ece).status_code, 403)
        self.assertEqual(self.call("POST", "/announcements", self.fac,
                                   json={"title": "Holiday", "body": "College closed tomorrow."}).status_code, 403)
        r = self.call("POST", "/announcements", self.fac, json={"title": "Extra class", "body": "Extra class on Saturday.",
                                                                "department": "CSE", "semester": 5, "section": "A"})
        self.assertEqual(r.status_code, 201, r.text)
        fac_id = r.json()["id"]
        everyone = self.call("POST", "/announcements", self.admin, json={"title": "Holiday", "body": "College closed tomorrow."})
        self.assertEqual(everyone.json()["audience"], "All students")
        self.assertEqual(self.call("POST", "/announcements", tok, json={"title": "Hi", "body": "Hello all"}).status_code, 403)

        f = self.call("GET", "/me/notifications", tok).json()
        titles = [i["title"] for i in f["items"] if i["kind"] == "announcement"]
        self.assertEqual(sorted(titles), ["Holiday", "Lab exam moved"])  # not the CSE extra class
        self.assertEqual(f["unread"], 2)
        newer = self.call("GET", "/me/notifications", tok, params={"since": seen}).json()["items"]
        self.assertEqual(sorted(i["title"] for i in newer), ["Holiday", "Lab exam moved"])
        self.assertEqual(self.call("GET", "/me/notifications?since=yesterday", tok).status_code, 422)
        cse = self.call("GET", "/me/notifications", self.login("4MN23CS068", "NewPass@123")).json()["items"]
        self.assertIn("Extra class", [i["title"] for i in cse])
        self.assertNotIn("Lab exam moved", [i["title"] for i in cse])

        listed = {a["id"] for a in self.call("GET", "/announcements", self.fac).json()["items"]}
        self.assertEqual(listed, {fac_id, everyone.json()["id"]})  # own + college-wide
        self.assertEqual(self.call("DELETE", f"/announcements/{ece_id}", self.fac).status_code, 404)
        self.assertEqual(self.call("DELETE", f"/announcements/{ece_id}", self.admin).status_code, 200)
        self.assertNotIn("Lab exam moved", [i["title"] for i in self.call("GET", "/me/notifications", tok).json()["items"]])

        # leave decisions reach the student too
        bindu = self.call("GET", "/me/notifications", self.login("4MN23CS016", "Student@123")).json()["items"]
        approved = next(i for i in bindu if i["title"] == "Leave approved")
        self.assertIn("1 absence changed to excused", approved["body"])
        self.assertTrue(any(i["title"] == "Absence excused (leave certificate)" for i in bindu))

if __name__ == "__main__":
    unittest.main(verbosity=2)
