"""Comprehensive automated + real OCR integration tests for AI Smart Timetable.

Run from backend folder:
    python -m unittest tests.test_smart_timetable -v
"""
import io
import socket
import sys
import threading
import time as pytime
import unittest
from datetime import time, timedelta
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch

import requests
import uvicorn
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests  # noqa: E402,F401  (sets temp SQLite DB before importing app)

from app import main  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Attendance, ClassSession, Student, Subject, TimetableSlot, TimetableUpload, TimetableVersion, User, now  # noqa: E402
from app.services import timetable_import as tt  # noqa: E402

main.start_model_load = lambda: None
main.start_rf_load = lambda: None


def _draw_timetable_png(fmt: str = "PNG") -> bytes:
    """Create a sharp synthetic timetable image suitable for real Tesseract OCR testing."""
    img = Image.new("RGB", (1400, 520), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 24)
    except Exception:
        font = ImageFont.load_default()

    draw.text((40, 20), "MITT Department of Computer Science 2025-26", fill="black", font=font)
    draw.text((40, 60), "Semester 5 Section A", fill="black", font=font)

    # Header row
    cols = [(40, "Day"), (260, "09:00-09:55"), (580, "09:55-10:50"), (920, "11:05-12:00")]
    for x, txt in cols:
        draw.text((x, 140), txt, fill="black", font=font)
    # MON row
    draw.text((40, 220), "MON", fill="black", font=font)
    draw.text((260, 220), "21CS51", fill="black", font=font)
    draw.text((580, 220), "21CS52", fill="black", font=font)
    draw.text((920, 220), "BREAK", fill="black", font=font)
    # TUE row
    draw.text((40, 300), "TUE", fill="black", font=font)
    draw.text((260, 300), "21CS53", fill="black", font=font)
    draw.text((580, 300), "21CS54", fill="black", font=font)

    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _scanned_pdf_from_png(png_bytes: bytes) -> bytes:
    """Save a raster image inside a PDF (no embedded text layer -> forces scanned-PDF OCR path)."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()


class SmartMatchingAndExtractionUnitTests(unittest.TestCase):
    def setUp(self):
        self.subjects = [
            N(id=1, code="21CS51", name="Machine Learning", department="CSE", semester=5),
            N(id=2, code="21CS52", name="Artificial Intelligence", department="CSE", semester=5),
            N(id=3, code="21CS53", name="Database Management Systems", department="CSE", semester=5),
            N(id=4, code="21CS54", name="Computer Networks", department="CSE", semester=5),
            N(id=5, code="21CS55", name="Operating Systems", department="CSE", semester=5),
            N(id=6, code="21CSL57", name="Machine Learning Laboratory", department="CSE", semester=5),
            N(id=7, code="21CS61", name="Cloud Computing", department="CSE", semester=6),
        ]
        self.teachers = [
            N(id=10, username="ravi_k", full_name="Ravi Kumar"),
            N(id=11, username="meena_s", full_name="Meena Sharma"),
        ]
        self.catalog = tt.Catalog(self.subjects, self.teachers, [])

    def test_academic_keyword_and_synonym_matching(self):
        cases = [
            ("ML", 5, "21CS51"),
            ("AI", 5, "21CS52"),
            ("DBMS", 5, "21CS53"),
            ("CN", 5, "21CS54"),
            ("OS", 5, "21CS55"),
            ("ML Lab", 5, "21CSL57"),
        ]
        for label, sem, expected_code in cases:
            subj, _, conf, reason, uncertain, _ = tt.match_subject(label, self.catalog, sem)
            self.assertIsNotNone(subj, f"Failed to match '{label}'")
            self.assertEqual(subj.code, expected_code, f"Wrong match for '{label}': got {subj.code}")
            self.assertGreaterEqual(conf, 0.80)
            self.assertFalse(uncertain, f"'{label}' should be high-confidence match, reason={reason}")

    def test_uncertain_fuzzy_match_flagged_for_confirmation(self):
        # Misspelled fuzzy text should return a candidate with uncertain=True so admin confirms
        subj, _, conf, _, uncertain, sugg = tt.match_subject("Machne Lrning", self.catalog, 5)
        self.assertIsNotNone(subj)
        self.assertEqual(subj.code, "21CS51")
        self.assertTrue(uncertain or conf < 0.85)
        self.assertTrue(len(sugg) >= 1)

    def test_multi_semester_multi_section_excel_and_breaks(self):
        wb = Workbook()
        ws = wb.active
        ws.title = "All Classes"
        ws.append(["MITT Institute of Technology - Department of CSE 2025-26"])
        ws.append(["Semester 5 Section A"])
        ws.append(["Day", "09:00-09:55", "09:55-10:50", "10:50-11:05", "11:05-12:50"])
        ws.append(["MON", "ML (Ravi Kumar)", "DBMS (Meena Sharma)", "BREAK", "ML Lab"])
        ws.merge_cells("E4:F4") if False else None
        ws.append([])
        ws.append([])
        ws.append(["Semester 6 Section B"])
        ws.append(["Day", "09:00-09:55", "09:55-10:50"])
        ws.append(["TUE", "Cloud Computing (Ravi Kumar)", "LUNCH"])

        buf = io.BytesIO()
        wb.save(buf)
        ftype, blocks = tt.read_blocks("CSE_2025-26.xlsx", buf.getvalue())
        self.assertEqual(ftype, "xlsx")
        res = tt.extract_smart(blocks, self.catalog, filename="CSE_2025-26.xlsx")

        self.assertEqual(res["metadata"]["academic_year"], "2025-26")
        self.assertIn("MITT", res["metadata"]["college"] or "")
        self.assertEqual(res["metadata"]["semesters"], [5, 6])
        self.assertEqual(res["metadata"]["sections"], ["A", "B"])
        self.assertEqual(len(res["breaks_skipped"]), 2)  # BREAK + LUNCH excluded cleanly

        periods = res["periods"]
        lab_slots = [p for p in periods if p["subject_code"] == "21CSL57"]
        self.assertEqual(len(lab_slots), 1)
        self.assertEqual(lab_slots[0]["session_type"], "lab")
        self.assertTrue(any(p["semester"] == 6 and p["section"] == "B" and p["subject_code"] == "21CS61" for p in periods))

    def test_legacy_xls_html_table_and_spreadsheetml(self):
        html_xls = (
            "<html><body><table>"
            "<tr><td colspan='4'>Semester 5 Section A</td></tr>"
            "<tr><th>Day</th><th>09:00-09:55</th><th>09:55-10:50</th><th>11:05-12:00</th></tr>"
            "<tr><td>MON</td><td>21CS51 ravi_k</td><td>BREAK</td><td>21CS53 meena_s</td></tr>"
            "</table></body></html>"
        ).encode()
        ftype, blocks = tt.read_blocks("erp_export.xls", html_xls)
        self.assertEqual(ftype, "xls")
        res = tt.extract_smart(blocks, self.catalog)
        self.assertEqual(len(res["periods"]), 2)
        self.assertEqual(len(res["breaks_skipped"]), 1)

    def test_duplicate_and_time_overlap_detection(self):
        csv_data = (
            "Day,Start,End,Semester,Section,Subject,Teacher\n"
            "Mon,09:00,09:55,5,A,21CS51,ravi_k\n"
            "Mon,09:00,09:55,5,A,21CS51,ravi_k\n"
            "Mon,09:30,10:25,5,A,21CS52,meena_s\n"
            "Mon,09:00,09:55,5,B,21CS52,ravi_k\n"
        ).encode()
        _, blocks = tt.read_blocks("conflicts.csv", csv_data)
        res = tt.extract_smart(blocks, self.catalog)
        tt.check_periods(res["periods"], self.catalog, [])
        dups = [p for p in res["periods"] if p["duplicate"]]
        conflicts = [p for p in res["periods"] if p["conflict"]]
        self.assertEqual(len(dups), 1)
        self.assertGreaterEqual(len(conflicts), 2)  # same-class overlap + same-teacher across 5A & 5B

    def test_deterministic_mock_ocr_grid_reconstruction(self):
        # Exercises bounding-box OCR row/col reconstruction + spanned lab merge without external Tesseract binary variance
        fake_ocr_data = {
            "text": [
                "Semester", "5", "Section", "A",
                "Day", "09:00-09:55", "09:55-10:50", "11:05-12:00",
                "MON", "21CS51", "21CS52", "BREAK",
                "TUE", "ML", "Lab",
            ],
            "left":   [50, 150, 220, 310,  40, 220, 420, 620,   40, 220, 420, 620,   40, 220, 260],
            "top":    [20,  20,  20,  20,  80,  80,  80,  80,  140, 140, 140, 140,  200, 200, 200],
            "width":  [90,  20,  80,  20,  50, 130, 130, 130,   50,  80,  80,  70,   50,  35,  300],
            "height": [24] * 15,
            "conf":   [95] * 15,
        }
        img_bytes = _draw_timetable_png("JPEG")
        with patch("app.services.timetable_import._tesseract_cmd", return_value="tesseract"), \
             patch("pytesseract.image_to_data", return_value=fake_ocr_data):
            ftype, blocks = tt.read_blocks("phone_photo.jpg", img_bytes)
        self.assertEqual(ftype, "jpg")
        res = tt.extract_smart(blocks, self.catalog)
        self.assertTrue(res["metadata"]["ocr_used"])
        self.assertEqual(len(res["breaks_skipped"]), 1)
        self.assertGreaterEqual(len(res["periods"]), 3)

    @unittest.skipUnless(tt.ocr_available(), "Tesseract OCR not installed")
    def test_real_ocr_png_and_scanned_pdf(self):
        png_bytes = _draw_timetable_png("PNG")
        ftype, blocks = tt.read_blocks("real_tt.png", png_bytes)
        self.assertEqual(ftype, "png")
        res_img = tt.extract_smart(blocks, self.catalog)
        self.assertTrue(res_img["metadata"]["ocr_used"])
        codes_img = {p["subject_code"] for p in res_img["periods"]}
        self.assertTrue(len(codes_img & {"21CS51", "21CS52", "21CS53", "21CS54"}) >= 2, f"OCR codes got: {codes_img}")

        pdf_bytes = _scanned_pdf_from_png(png_bytes)
        ftype2, blocks2 = tt.read_blocks("scanned_tt.pdf", pdf_bytes)
        self.assertEqual(ftype2, "pdf")
        res_pdf = tt.extract_smart(blocks2, self.catalog)
        self.assertTrue(res_pdf["metadata"]["ocr_used"])
        codes_pdf = {p["subject_code"] for p in res_pdf["periods"]}
        self.assertTrue(len(codes_pdf & {"21CS51", "21CS52", "21CS53", "21CS54"}) >= 2, f"Scanned PDF codes got: {codes_pdf}")

    def test_bcs701_bcs703_semester_and_faculty_matching(self):
        subjects7 = [
            N(id=1, code="BCS701", name="IOT", department="CSE", semester=7),
            N(id=2, code="BCS702", name="PARLLEL COMPUTING", department="CSE", semester=7),
            N(id=3, code="BCS703", name="CNS", department="CSE", semester=7),
            N(id=4, code="21CS51", name="Software Engineering", department="CSE", semester=5),
        ]
        teachers7 = [
            N(id=34, username="SWATHI", full_name="SWATHI SURESH"),
            N(id=35, username="MAHADEV", full_name="MAHADEV PRASAD"),
            N(id=36, username="malathi", full_name="Malathi M"),
        ]
        cat7 = tt.Catalog(subjects7, teachers7, [])

        # Noisy title with "Room 1A" and "I S" must NEVER guess Semester 1
        self.assertEqual(tt.find_class("Room 1A Timetable Part I S Section: A"), (None, "A"))
        self.assertEqual(tt.find_class("CSE 7th Semester 'A' Sec"), (7, "A"))

        wb = Workbook()
        ws = wb.active
        ws.title = "Room 1A"  # purposely noisy sheet name without explicit Sem
        ws.append(["MITT Block I - Section A"])
        ws.append(["Day", "08:30-09:30", "09:30-10:30", "11:00-12:00"])
        ws.append(["MON", "BCS701 IOT (Swathi S)", "BCS703 CNS / Malathi M", "BCS702 (Mahadev P)"])
        ws.append(["TUE", "Internet of Things", "Parallel Computing", "Cryptography and Network Security"])
        buf = io.BytesIO()
        wb.save(buf)

        _, blocks = tt.read_blocks("tt_7A.xlsx", buf.getvalue())
        res = tt.extract_smart(blocks, cat7)
        tt.check_periods(res["periods"], cat7, [])
        self.assertTrue(all(p["semester"] == 7 for p in res["periods"]), f"Got wrong semesters: {[p['semester'] for p in res['periods']]}")
        self.assertTrue(all(not p["errors"] for p in res["periods"]), f"Unexpected errors: {[p['errors'] for p in res['periods']]}")

        mon = [p for p in res["periods"] if p["weekday"] == 0]
        self.assertEqual([p["subject_code"] for p in mon], ["BCS701", "BCS703", "BCS702"])
        self.assertEqual([p["teacher_name"] for p in mon], ["SWATHI SURESH", "Malathi M", "MAHADEV PRASAD"])

    def test_multitable_pdf_and_header_vs_db_semester_validation(self):
        # Pure-Python valid 1-page PDF containing TWO bordered tables with DIFFERENT headings:
        # Top heading: "Department of CSE - V Semester - Section I"
        # Bottom heading (between tables): "Department of CSE - VII Semester - Section II"
        def draw_table(top_y: float, rows: list[list[str]], col_w: float = 160.0, row_h: float = 28.0) -> str:
            cmds = []
            for r_i, row in enumerate(rows):
                y = top_y - (r_i + 1) * row_h
                for c_i, val in enumerate(row):
                    x = 50.0 + c_i * col_w
                    cmds.append(f"{x} {y} {col_w} {row_h} re S")
                    esc = val.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                    cmds.append(f"BT /F1 10 Tf {x + 6} {y + 10} Td ({esc}) Tj ET")
            return "\n".join(cmds)

        stream = "\n".join([
            "BT /F1 12 Tf 50 760 Td (Department of CSE - V Semester - Section I) Tj ET",
            draw_table(740, [
                ["Day", "09:00-09:55", "09:55-10:50"],
                ["MON", "21CS51 (rk123)", "21CSL57 (meena12)"],
            ]),
            "BT /F1 12 Tf 50 610 Td (Department of CSE - VII Semester - Section II) Tj ET",
            draw_table(590, [
                ["Day", "09:00-09:55", "09:55-10:50"],
                ["TUE", "BCS702 (mahadev)", "BCS703 (malathi)"],
            ]),
        ])
        objs = [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 800 820] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ]
        out, offs = bytearray(b"%PDF-1.4\n"), []
        for idx, o in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{idx} 0 obj\n{o}\nendobj\n".encode("latin-1")
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        pdf_bytes = bytes(out)

        subjects_mix = [
            N(id=1, code="BCS702", name="PARLLEL COMPUTING", department="CSE", semester=7),
            N(id=2, code="BCS703", name="CNS", department="CSE", semester=7),
            N(id=4, code="21CS51", name="Software Engineering", department="CSE", semester=5),
            N(id=5, code="21CSL57", name="CN Lab", department="CSE", semester=5),
        ]
        teachers_mix = [
            N(id=16, username="rk123", full_name="Ravi Kumar"),
            N(id=17, username="meena12", full_name="Meena S"),
            N(id=35, username="MAHADEV", full_name="MAHADEV PRASAD"),
            N(id=36, username="malathi", full_name="Malathi M"),
        ]
        cat_mix = tt.Catalog(subjects_mix, teachers_mix, [])

        ftype, blocks = tt.read_blocks("multi_sec_sem.pdf", pdf_bytes)
        self.assertEqual(ftype, "pdf")
        res = tt.extract_smart(blocks, cat_mix)
        tt.check_periods(res["periods"], cat_mix, [])

        by_code = {p["subject_code"]: p for p in res["periods"]}
        self.assertEqual((by_code["21CS51"]["semester"], by_code["21CS51"]["section"]), (5, "I"))
        self.assertEqual((by_code["21CSL57"]["semester"], by_code["21CSL57"]["section"]), (5, "I"))
        self.assertEqual((by_code["BCS702"]["semester"], by_code["BCS702"]["section"]), (7, "II"))
        self.assertEqual((by_code["BCS703"]["semester"], by_code["BCS703"]["section"]), (7, "II"))
        self.assertTrue(all(not p["errors"] for p in res["periods"]), f"Unexpected PDF errors: {res['periods']}")

        # Even if a noisy header explicitly claims Semester 1, DB subject mapping fixes it to Sem 7 / Sem 5 and flags Needs Review
        csv_conflict = (
            "Day,Time,Semester,Section,Subject,Faculty\n"
            "Mon,09:00-09:55,1,A,BCS703,malathi\n"
            "Tue,09:00-09:55,1,A,21CS51,rk123\n"
        ).encode()
        _, blocks_c = tt.read_blocks("Sem1_wrong_header.csv", csv_conflict)
        res_c = tt.extract_smart(blocks_c, cat_mix)
        tt.check_periods(res_c["periods"], cat_mix, [])
        self.assertEqual([p["semester"] for p in res_c["periods"]], [7, 5])  # Never left on Sem 1!
        self.assertTrue(all(p["uncertain"] and not p["errors"] for p in res_c["periods"]))
        self.assertTrue(all("Auto-assigned Sem" in p["warnings"][0] for p in res_c["periods"]))


class SmartTimetableAPIIntegrationTests(unittest.TestCase):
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
            from app.security import hash_password
            if not db.query(User).filter_by(username="tt_admin").first():
                db.add(User(username="tt_admin", full_name="TT Admin", password_hash=hash_password("Pass@123"), role="admin", must_change_password=False))
            if not db.query(User).filter_by(username="tt_fac1").first():
                db.add(User(username="tt_fac1", full_name="Prof Kavya Nair", password_hash=hash_password("Pass@123"), role="faculty", must_change_password=False))
            if not db.query(Subject).filter_by(code="21TT51").first():
                db.add(Subject(code="21TT51", name="Machine Learning", department="CSE", semester=5))
            if not db.query(Subject).filter_by(code="21TT52").first():
                db.add(Subject(code="21TT52", name="Operating Systems", department="CSE", semester=5))
            if not db.query(Student).filter_by(usn="4TT23CS999").first():
                db.add(Student(usn="4TT23CS999", full_name="Test Sec Z Student", department="CSE", semester=5, section="Z",
                               parent_name="Guardian Z", parent_phone="9999999999"))
            db.commit()
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=3)

    def _req(self, method: str, path: str, **kw):
        return requests.request(method, f"{self.base}{path}", timeout=10, **kw)

    def _login(self, username: str) -> dict:
        r = self._req("POST", "/auth/login", json={"username": username, "password": "Pass@123"})
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_preview_duplicate_rollback_crud_and_attendance_integration(self):
        adm = self._login("tt_admin")
        fac = self._login("tt_fac1")

        # 1. Preview CSV upload
        cur_dt = now()
        day_name = tt.DAY_NAMES[cur_dt.weekday()]
        s_t = (cur_dt - timedelta(minutes=10)).strftime("%H:%M") if cur_dt.hour >= 1 else "09:00"
        e_t = (cur_dt + timedelta(minutes=45)).strftime("%H:%M") if cur_dt.hour < 23 else "23:55"
        if s_t >= e_t:
            s_t, e_t = "09:00", "09:55"

        csv_body = (
            "Day,Start,End,Semester,Section,Subject,Faculty,Room\n"
            f"{day_name},{s_t},{e_t},5,Z,ML,tt_fac1,LH-301\n"
        ).encode()

        r1 = self._req(
            "POST",
            "/timetable/import/preview",
            headers=adm,
            files={"file": ("CSE_5Z_2025-26.csv", csv_body, "text/csv")},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        prev = r1.json()
        self.assertIsNone(prev["duplicate_upload"])
        self.assertEqual(prev["metadata"]["department"], "CSE")
        self.assertEqual(prev["periods"][0]["subject_code"], "21TT51")

        # 2. Uncertain entries rejected if confirmed_uncertain=False
        p0 = prev["periods"][0]
        bad_commit = {
            "confirmed_uncertain": False,
            "periods": [{
                "department": p0["department"],
                "semester": p0["semester"],
                "section": "Z",
                "weekday": p0["weekday"],
                "start_time": p0["start_time"],
                "end_time": p0["end_time"],
                "subject_id": p0["subject_id"],
                "teacher_id": p0["teacher_id"],
                "room": p0["room"],
                "uncertain": True,
            }],
        }
        r_unconf = self._req("POST", "/timetable/import/commit", headers=adm, json=bad_commit)
        self.assertEqual(r_unconf.status_code, 409)

        # 3. Transaction rollback test: include a new missing subject + one invalid period -> nothing committed!
        rollback_commit = {
            "confirmed_uncertain": True,
            "create_missing_subjects": [{"code": "21ROLL99", "name": "Rollback Test", "department": "CSE", "semester": 5}],
            "periods": [
                {
                    "department": "CSE", "semester": 5, "section": "Z", "weekday": p0["weekday"],
                    "start_time": "08:00", "end_time": "08:55", "new_subject_code": "21ROLL99", "teacher_id": p0["teacher_id"],
                },
                {
                    "department": "CSE", "semester": 5, "section": "Z", "weekday": p0["weekday"],
                    "start_time": "08:00", "end_time": "08:55", "subject_id": 999999, "teacher_id": p0["teacher_id"],
                },
            ],
        }
        r_rb = self._req("POST", "/timetable/import/commit", headers=adm, json=rollback_commit)
        self.assertEqual(r_rb.status_code, 409)
        db = SessionLocal()
        try:
            self.assertIsNone(db.query(Subject).filter_by(code="21ROLL99").first(), "Transaction failed to roll back new subject!")
            self.assertEqual(db.query(TimetableSlot).filter_by(department="CSE", semester=5, section="Z").count(), 0)
        finally:
            db.close()

        # 4. Valid atomic commit + duplicate upload check on second preview
        ok_commit = {
            "confirmed_uncertain": True,
            "file_sha256": prev["file_sha256"],
            "file_name": prev["file_name"],
            "file_type": prev["file_type"],
            "department": "CSE",
            "academic_year": "2025-26",
            "periods": [{
                "department": p0["department"], "semester": p0["semester"], "section": "Z",
                "weekday": p0["weekday"], "start_time": p0["start_time"], "end_time": p0["end_time"],
                "subject_id": p0["subject_id"], "teacher_id": p0["teacher_id"], "room": p0["room"],
            }],
        }
        r_ok = self._req("POST", "/timetable/import/commit", headers=adm, json=ok_commit)
        self.assertEqual(r_ok.status_code, 200, r_ok.text)

        r_dup = self._req(
            "POST",
            "/timetable/import/preview",
            headers=adm,
            files={"file": ("CSE_5Z_2025-26.csv", csv_body, "text/csv")},
        )
        self.assertEqual(r_dup.status_code, 200)
        self.assertIsNotNone(r_dup.json()["duplicate_upload"])

        # 5. Filters + CRUD edit/delete + upload log
        r_list = self._req("GET", "/timetable", headers=adm, params={"semester": 5, "section": "Z", "weekday": p0["weekday"]})
        self.assertEqual(r_list.status_code, 200)
        slots = r_list.json()["items"]
        self.assertEqual(len(slots), 1)
        slot_id = slots[0]["id"]

        r_edit = self._req("PUT", f"/timetable/slots/{slot_id}", headers=adm, json={
            "department": "CSE", "semester": 5, "section": "Z", "weekday": p0["weekday"],
            "start_time": p0["start_time"], "end_time": p0["end_time"],
            "subject_id": p0["subject_id"], "teacher_id": p0["teacher_id"], "room": "LH-999",
        })
        self.assertEqual(r_edit.status_code, 200)
        self.assertEqual(r_edit.json()["room"], "LH-999")

        # 6. Attendance integration: /timetable/now and /slots/{id}/start never auto-mark attendance
        r_now = self._req("GET", "/timetable/now", headers=fac)
        self.assertEqual(r_now.status_code, 200)
        self.assertIn("active_now", r_now.json())

        r_start = self._req("POST", f"/timetable/slots/{slot_id}/start", headers=fac)
        self.assertEqual(r_start.status_code, 200, r_start.text)
        sess_id = r_start.json()["session"]["id"]
        db = SessionLocal()
        try:
            sess = db.get(ClassSession, sess_id)
            self.assertEqual(sess.status, "active")
            # Ensure no student was automatically marked present just from timetable start
            present_count = db.query(Attendance).filter_by(session_id=sess_id, status="present").count()
            self.assertEqual(present_count, 0)
        finally:
            db.close()

        # 7. Single-slot delete
        r_del = self._req("DELETE", f"/timetable/slots/{slot_id}", headers=adm)
        self.assertEqual(r_del.status_code, 200)

    def test_real_mitt_pdf_5way_clashes_versions_and_student_timetable(self):
        adm = self._login("tt_admin")

        # Seed MITT Sem 7 subjects, faculty & a Sem 5 Sec A student account into isolated test SQLite DB
        db = SessionLocal()
        try:
            bcs701 = Subject(code="BCS701", name="Internet of Things", department="CSE", semester=7, planned_sessions=40)
            bcs702 = Subject(code="BCS702", name="Parallel Computing", department="CSE", semester=7, planned_sessions=40)
            bcs703 = Subject(code="BCS703", name="Cryptography & Network", department="CSE", semester=7, planned_sessions=40)
            db.add_all([bcs701, bcs702, bcs703])
            from app.security import hash_password
            sw = User(username="swathi_s", password_hash=hash_password("Pass@123"), role="faculty", full_name="SWATHI SURESH", is_active=True, must_change_password=False)
            mm = User(username="malathi_m", password_hash=hash_password("Pass@123"), role="faculty", full_name="Malathi M", is_active=True, must_change_password=False)
            myn = User(username="mahadev_p", password_hash=hash_password("Pass@123"), role="faculty", full_name="MAHADEV PRASAD", is_active=True, must_change_password=False)
            st5a = Student(usn="4TT23CS501", full_name="Student Five A", department="CSE", semester=5, section="A", parent_name="Guardian A", parent_phone="9999999998")
            db.add_all([sw, mm, myn, st5a])
            db.flush()
            u_st5a = User(username="tt_stu5a", password_hash=hash_password("Pass@123"), role="student", full_name="Student Five A", student_id=st5a.id, is_active=True, must_change_password=False)
            db.add(u_st5a)
            db.commit()
            bcs701_id, bcs702_id, bcs703_id = bcs701.id, bcs702.id, bcs703.id
            sw_id, mm_id, myn_id = sw.id, mm.id, myn.id
            sub5_id = db.query(Subject).filter_by(code="21TT51").first().id
        finally:
            db.close()
        stu_tok = self._login("tt_stu5a")

        # 1. Real MITT 7th Sem A PDF extraction via HTTP preview endpoint
        pdf_path = Path(__file__).resolve().parent / "fixtures" / "mitt_7th_sem_a.pdf"
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
        r_prev = self._req(
            "POST",
            "/timetable/import/preview",
            headers=adm,
            files={"file": ("7th_SEM_A_SEC_TT_2026-27_ODD.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(r_prev.status_code, 200, r_prev.text)
        prev = r_prev.json()
        meta = prev["metadata"]
        self.assertEqual(meta["semesters"], [7])
        self.assertEqual(meta["sections"], ["A"])
        self.assertEqual(meta["default_room"], "CS-305")
        self.assertEqual(meta["academic_year"], "2026-2027")
        self.assertIn("Mahadeva Prasad", meta["class_teacher"] or "")
        self.assertEqual(len(meta["breaks"]), 2)  # Tea break 10:30-11:00 + Lunch break 13:00-13:45
        self.assertEqual(len(meta["time_slots"]), 9)
        self.assertEqual(meta["time_slots"][0]["start_time"], "08:30")
        self.assertEqual(meta["time_slots"][-1]["end_time"], "16:15")
        self.assertEqual({c["code"] for c in prev["new_subject_candidates"]}, {"BCS714D", "BCS786", "BCV755B", "PTT"})

        periods = prev["periods"]
        self.assertEqual(len(periods), 24)
        # Verify ALL afternoon 13:45-16:15 sessions extracted with legend faculty labels & topic labels
        afternoon = [p for p in periods if p["start_time"] >= "13:45"]
        self.assertEqual(len(afternoon), 6)  # Mon/Tue PRJ-PH II, Wed BDA & RESUME, Thu FPL, Fri APL
        res_b = next(p for p in periods if p["weekday"] == 2 and p["start_time"] == "14:35")
        self.assertEqual(res_b["legend_subject_code"], "PTT")
        self.assertEqual(res_b["topic_label"], "Resume Building")
        self.assertIn("Pramod", res_b["teacher_label"] or "")
        # Merged PC Lab Mon 11:00-13:00 -> lab, BCS702, Malathi M, CS-305
        pc_lab = next(p for p in periods if p["weekday"] == 0 and p["start_time"] == "11:00")
        self.assertEqual(pc_lab["end_time"], "13:00")
        self.assertEqual(pc_lab["class_type"], "lab")
        self.assertEqual(pc_lab["subject_code"], "BCS702")
        self.assertEqual(pc_lab["teacher_id"], mm_id)
        self.assertEqual(pc_lab["room"], "CS-305")
        self.assertEqual(pc_lab["semester"], 7)
        self.assertEqual(pc_lab["section"], "A")

        # Merged PRJ-PH II Mon 13:45-16:15 -> project, BCS786 legend candidate
        prj = next(p for p in periods if p["weekday"] == 0 and p["start_time"] == "13:45")
        self.assertEqual(prj["end_time"], "16:15")
        self.assertEqual(prj["class_type"], "project")
        self.assertEqual(prj["legend_subject_code"], "BCS786")

        # Registered core subjects mapped to exact Sem 7 DB IDs & faculty
        iot = next(p for p in periods if p["weekday"] == 0 and p["start_time"] == "08:30")
        self.assertEqual(iot["subject_id"], bcs701_id)
        self.assertEqual(iot["teacher_id"], sw_id)
        cns_wed = next(p for p in periods if p["weekday"] == 2 and p["start_time"] == "08:30")
        self.assertEqual(cns_wed["subject_id"], bcs703_id)
        self.assertEqual(cns_wed["teacher_id"], myn_id)
        self.assertEqual(cns_wed["end_time"], "10:30")
        self.assertEqual(cns_wed["class_type"], "theory")  # CNS is PCC, not wrongly tagged lab!

        # No period wrongly defaulted to Sem 1 or matched 21CS51
        for p in periods:
            self.assertNotEqual(p["semester"], 1)

        # 2. Save MITT 7A valid periods as ACTIVE (Version v1), then upload a conflicting draft for Sem 5 B in CS-305 at Mon 12:00-13:00
        valid_7a = [
            {
                "department": "CSE", "semester": 7, "section": "A",
                "weekday": p["weekday"], "start_time": p["start_time"], "end_time": p["end_time"],
                "subject_id": p["subject_id"], "teacher_id": p["teacher_id"],
                "room": p["room"], "class_type": p["class_type"],
            }
            for p in periods if p["subject_id"] is not None
        ]
        r_act7 = self._req("POST", "/timetable/import/commit", headers=adm, json={
            "periods": valid_7a, "save_as_draft": False, "breaks": meta["breaks"],
            "default_room": "CS-305", "class_teacher": meta["class_teacher"],
            "academic_year": "2026-2027", "file_name": "7th_SEM_A.pdf",
        })
        self.assertEqual(r_act7.status_code, 200, r_act7.text)
        ver7_id = r_act7.json()["versions"][0]["id"]

        # Draft for Sem 5 B using SAME room CS-305 on Monday 12:00-13:00 (clashes with merged PC LAB 11:00-13:00!)
        r_5b_draft = self._req("POST", "/timetable/import/commit", headers=adm, json={
            "save_as_draft": True,
            "file_name": "5th_SEM_B_clash.csv",
            "periods": [{
                "department": "CSE", "semester": 5, "section": "B",
                "weekday": 0, "start_time": "12:00", "end_time": "13:00",
                "subject_id": sub5_id, "teacher_id": mm_id, "room": "CS-305", "class_type": "theory",
            }],
        })
        self.assertEqual(r_5b_draft.status_code, 200, r_5b_draft.text)
        draft_data = r_5b_draft.json()
        self.assertTrue(draft_data["draft"])
        self.assertTrue(any(c["type"] == "ROOM_CLASH" for c in draft_data["conflicts"]))
        draft_id = draft_data["versions"][0]["id"]

        # Activating conflicting draft MUST be blocked with HTTP 409 & structured conflicts
        r_act_fail = self._req("POST", f"/timetable/versions/{draft_id}/activate", headers=adm)
        self.assertEqual(r_act_fail.status_code, 409)
        self.assertTrue(any(c["type"] == "ROOM_CLASH" for c in r_act_fail.json()["detail"]["conflicts"]))

        # Institutional conflicts endpoint sees clean live timetable
        r_inst = self._req("GET", "/timetable/conflicts", headers=adm)
        self.assertEqual(r_inst.status_code, 200)
        self.assertEqual(r_inst.json()["count"], 0)

        # Clean Sem 5 A timetable (separate room LH-101, student 1ms22cs001 is Sem 5 Sec A!)
        # 1ms22cs001 in test_smart_timetable defaults to CSE Sem 5 A -> test /me/timetable
        day_now = now().weekday()
        r_5a = self._req("POST", "/timetable/import/commit", headers=adm, json={
            "save_as_draft": False,
            "breaks": [{"start_time": "10:50", "end_time": "11:05", "label": "Tea Break", "kind": "tea_break"}],
            "default_room": "LH-101",
            "periods": [{
                "department": "CSE", "semester": 5, "section": "A",
                "weekday": day_now, "start_time": "09:00", "end_time": "09:55",
                "subject_id": sub5_id, "teacher_id": None, "room": "LH-101", "class_type": "theory",
            }],
        })
        self.assertEqual(r_5a.status_code, 200, r_5a.text)
        ver5a_id = r_5a.json()["versions"][0]["id"]

        # Neither 7A nor 5A got mixed
        r_7a_list = self._req("GET", "/timetable", headers=adm, params={"semester": 7, "section": "A"})
        self.assertEqual(r_7a_list.status_code, 200)
        self.assertEqual(len(r_7a_list.json()["breaks"]), 2)
        self.assertTrue(all(x["semester"] == 7 and x["section"] == "A" for x in r_7a_list.json()["items"]))

        # Student /me/timetable returns Sem 5 A schedule & breaks cleanly
        r_me = self._req("GET", "/me/timetable", headers=stu_tok)
        self.assertEqual(r_me.status_code, 200, r_me.text)
        me_tt = r_me.json()
        self.assertEqual(me_tt["semester"], 5)
        self.assertEqual(me_tt["section"], "A")
        self.assertEqual(len(me_tt["breaks"]), 1)
        self.assertTrue(all(x["semester"] == 5 and x["section"] == "A" for x in me_tt["items"]))

        # Attendance session scheduling & eligible_students + duplicate prevention
        r_today = self._req("GET", "/timetable/today", headers=adm)
        self.assertEqual(r_today.status_code, 200)
        item5a = next(x for x in r_today.json()["items"] if x["semester"] == 5 and x["section"] == "A")
        self.assertGreaterEqual(item5a["eligible_students"], 1)

        r_s1 = self._req("POST", f"/timetable/slots/{item5a['id']}/start", headers=adm)
        self.assertEqual(r_s1.status_code, 200)
        self.assertTrue(r_s1.json()["created"])
        r_s2 = self._req("POST", f"/timetable/slots/{item5a['id']}/start", headers=adm)
        self.assertEqual(r_s2.status_code, 200)
        self.assertFalse(r_s2.json()["created"])  # duplicate session prevented!

        # Deactivate versions preserves historical ClassSession & deletes draft cleanly
        try:
            r_deact = self._req("POST", f"/timetable/versions/{ver5a_id}/deactivate", headers=adm)
            self.assertEqual(r_deact.status_code, 200)
            self.assertEqual(self._req("DELETE", f"/timetable/versions/{draft_id}", headers=adm).status_code, 200)
            self.assertEqual(self._req("POST", f"/timetable/versions/{ver7_id}/deactivate", headers=adm).status_code, 200)
            self.assertEqual(self._req("DELETE", f"/timetable/versions/{ver7_id}", headers=adm).status_code, 200)
            self.assertEqual(self._req("DELETE", f"/timetable/versions/{ver5a_id}", headers=adm).status_code, 200)
        finally:
            db = SessionLocal()
            try:
                sess_id_5a = r_s1.json()["session"]["id"]
                db.query(Attendance).filter_by(session_id=sess_id_5a).delete()
                db.query(ClassSession).filter_by(id=sess_id_5a).delete()
                db.query(Student).filter_by(usn="4TT23CS501").delete()
                db.query(User).filter(User.username.in_(["swathi_s", "malathi_m", "mahadev_p", "tt_stu5a"])).delete(synchronize_session=False)
                db.query(Subject).filter(Subject.code.in_(["BCS701", "BCS702", "BCS703"])).delete(synchronize_session=False)
                db.commit()
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
