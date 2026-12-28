"""Unit tests for reading student lists (no server or database needed).

Run from the backend folder:  python -m unittest tests.test_import_parser -v
"""
import io
import sys
import unittest
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
import tests  # noqa: E402,F401  (temporary database etc. before the app is imported)

from app.services import student_import as si  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
NOV_2026 = date(2026, 11, 10)


def xlsx_bytes(rows, title_rows=0):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for i in range(title_rows):
        ws.append([f"Maharaja Institute of Technology - class list (title line {i + 1})"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class ColumnTests(unittest.TestCase):
    def test_common_header_names(self):
        mapping, _ = si.map_columns(["Sl. No", "USN", "Name of the Student", "Sem", "Sec", "Branch",
                                     "Father's Mobile", "Email ID"])
        self.assertEqual(sorted(mapping.values()), sorted(["sno", "usn", "full_name", "semester", "section",
                                                           "department", "parent_phone", "email"]))

    def test_generic_mobile_used_only_without_parent_column(self):
        mapping, cols = si.map_columns(["USN", "Name", "Mobile"])
        self.assertEqual(mapping[2], "parent_phone")
        self.assertIn("assumed", cols[2]["note"])
        mapping, _ = si.map_columns(["USN", "Name", "Mobile", "Parent Mobile"])
        self.assertEqual(mapping.get(3), "parent_phone")
        self.assertNotIn(2, mapping)


class ValueTests(unittest.TestCase):
    def test_semester_formats(self):
        for v, want in [("5", 5), (5.0, 5), ("V", 5), ("5th", 5), ("Sem 3", 3), ("VIII", 8), ("9", None), ("x", None)]:
            self.assertEqual(si.parse_semester(v), want, v)

    def test_section_formats(self):
        self.assertEqual(si.parse_section("Sec A"), "A")
        self.assertEqual(si.parse_section("section-b"), "B")
        self.assertEqual(si.parse_section(" c "), "C")

    def test_from_usn(self):
        self.assertEqual(si.department_from_usn("4MN23CS016"), "CSE")
        self.assertEqual(si.department_from_usn("4MN23IS016"), "ISE")
        self.assertEqual(si.semester_from_usn("4MN23CS016", NOV_2026), 7)     # joined 2023, Nov 2026 -> 7th
        self.assertEqual(si.semester_from_usn("4MN24CS016", date(2026, 3, 1)), 4)  # even semester in March
        self.assertIsNone(si.semester_from_usn("4MN15CS016", NOV_2026))       # would be beyond 8th

    def test_clean_row_good_and_suggested(self):
        data, errors, warnings = si.clean_row({"usn": "4mn23cs016 ", "full_name": " Asha  Rao",
                                               "parent_phone": 9876543210.0, "section": "Sec A"}, {}, NOV_2026)
        self.assertEqual(errors, [])
        self.assertEqual((data["usn"], data["full_name"], data["department"], data["semester"], data["section"],
                          data["parent_phone"]), ("4MN23CS016", "Asha Rao", "CSE", 7, "A", "9876543210"))
        self.assertTrue(any("taken from the USN" in w for w in warnings))
        self.assertTrue(any("estimated from the USN" in w for w in warnings))

    def test_clean_row_defaults_beat_guesses(self):
        data, errors, warnings = si.clean_row({"usn": "4MN23CS016", "full_name": "Asha", "parent_phone": "+91 98765 43210"},
                                              {"department": "CSE", "semester": 5, "section": "B"}, NOV_2026)
        self.assertEqual(errors, [])
        self.assertEqual((data["semester"], data["section"]), (5, "B"))
        self.assertFalse(any("estimated" in w for w in warnings))

    def test_clean_row_errors(self):
        _, errors, _ = si.clean_row({"usn": "", "full_name": "", "parent_phone": "12345", "semester": "11"}, {}, NOV_2026)
        text = " | ".join(errors)
        for part in ("USN missing", "Student name missing", "not a valid 10-digit", "is not 1-8", "Section missing"):
            self.assertIn(part, text)


class FileTests(unittest.TestCase):
    def test_csv_with_semicolons_and_bom(self):
        data = "﻿USN;Name;Sem;Sec;Parent Mobile\n4MN23CS001;A One;5;A;9876500001\n\n4MN23CS002;B Two;5;A;9876500002\n"
        kind, header, body = si.read_rows("list.csv", data.encode("utf-8"))
        self.assertEqual((kind, header[0], len(body)), ("csv", "USN", 2))

    def test_xlsx_with_title_rows(self):
        rows = [["S.No", "USN", "Student Name", "Semester", "Section", "Parent Mobile"],
                [1, "4MN23CS001", "A One", 5, "A", 9876500001], [2, "4MN23CS002", "B Two", 5, "A", 9876500002]]
        kind, header, body = si.read_rows("list.xlsx", xlsx_bytes(rows, title_rows=2))
        self.assertEqual((kind, header[1], len(body)), ("xlsx", "USN", 2))
        raws, _ = si.rows_to_raw(header, body)
        data, errors, _ = si.clean_row(raws[0], {}, NOV_2026)
        self.assertEqual((errors, data["parent_phone"], data["semester"]), ([], "9876500001", 5))

    def test_pdf_table_two_pages(self):
        kind, header, body = si.read_rows("list.pdf", (FIX / "class_list_table.pdf").read_bytes())
        self.assertEqual((kind, len(body)), ("pdf", 45))  # repeated header on page 2 is skipped
        raws, _ = si.rows_to_raw(header, body)
        data, errors, _ = si.clean_row(raws[44], {}, NOV_2026)
        self.assertEqual((errors, data["usn"], data["semester"], data["department"]), ([], "4MN23CS045", 5, "CSE"))

    def test_pdf_text_lines(self):
        kind, header, body = si.read_rows("list.pdf", (FIX / "class_list_text.pdf").read_bytes())
        self.assertEqual((kind, len(body), body[0][1]), ("pdf (text lines)", 5, "4MN23IS001"))

    def test_rejections(self):
        with self.assertRaisesRegex(si.ImportError_, "scanned image"):
            si.read_rows("scan.pdf", (FIX / "class_list_scanned.pdf").read_bytes())
        with self.assertRaisesRegex(si.ImportError_, r"\.xls"):
            si.read_rows("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100)
        with self.assertRaisesRegex(si.ImportError_, "header row"):
            si.read_rows("x.csv", b"just,some,numbers\n1,2,3\n")
        with self.assertRaisesRegex(si.ImportError_, "empty"):
            si.read_rows("x.csv", b"")
        with self.assertRaisesRegex(si.ImportError_, "CSV, Excel"):
            si.read_rows("photo.jpg", b"\xff\xd8\xff\xe0" + b"0" * 50)


if __name__ == "__main__":
    unittest.main(verbosity=2)
