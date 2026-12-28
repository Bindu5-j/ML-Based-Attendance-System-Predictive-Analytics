"""Unit tests for reading timetables (no server or database needed).

Run from the backend folder:  python -m unittest tests.test_timetable_parser -v
"""
import sys
import unittest
from datetime import time
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests  # noqa: E402,F401  (temporary database etc. before the app is imported)

from app.services import timetable_import as tt  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
SUBJECTS = [N(id=1, code="21CS51", name="Software Engineering", department="CSE", semester=5),
            N(id=2, code="21CS52", name="Computer Networks", department="CSE", semester=5),
            N(id=3, code="21CS53", name="Database Management Systems", department="CSE", semester=5),
            N(id=4, code="21CS54", name="Artificial Intelligence", department="CSE", semester=5),
            N(id=5, code="21CSL57", name="Computer Networks Lab", department="CSE", semester=5)]
TEACHERS = [N(id=10, username="ravi", full_name="Ravi Kumar"), N(id=11, username="meena", full_name="Meena S"),
            N(id=12, username="anil", full_name="Anil Rao")]


def run(name, **kw):
    cat = tt.Catalog(SUBJECTS, TEACHERS, kw.pop("assignments", []))
    others = kw.pop("others", [])
    _, blocks = tt.read_blocks(name, (FIX / name).read_bytes())
    periods, notes = tt.extract(blocks, cat, **kw)
    tt.check_periods(periods, cat, others)
    return periods, notes


def find(periods, cls, day, start):
    return next(p for p in periods if f"{p['semester']}{p['section']}" == cls and p["weekday"] == day
                and p["start_time"] == start)


class SmallParsers(unittest.TestCase):
    def test_time_ranges(self):
        self.assertEqual(tt.parse_time_range("9:00-9:55"), (time(9, 0), time(9, 55)))
        self.assertEqual(tt.parse_time_range("1:45-2:40"), (time(13, 45), time(14, 40)))      # afternoon
        self.assertEqual(tt.parse_time_range("12:00-1:00"), (time(12, 0), time(13, 0)))
        self.assertEqual(tt.parse_time_range("09.00 to 09.55 am"), (time(9, 0), time(9, 55)))
        self.assertEqual(tt.parse_time_range("2:00 pm - 3:00 pm"), (time(14, 0), time(15, 0)))
        self.assertIsNone(tt.parse_time_range("9-10"))
        self.assertIsNone(tt.parse_time_range("LUNCH"))

    def test_days_and_class_titles(self):
        self.assertEqual([tt.parse_day(d) for d in ("MON", "Tuesday", "wed.", "Sat", "Mango")], [0, 1, 2, 5, None])
        self.assertEqual(tt.find_class("V Sem A Sec"), (5, "A"))
        self.assertEqual(tt.find_class("Semester: 7  Section: C"), (7, "C"))
        self.assertEqual(tt.find_class("III SEM 'B' SEC"), (3, "B"))
        self.assertEqual(tt.find_class("CSE 5A"), (5, "A"))
        self.assertEqual(tt.find_class("Sheet1"), (None, None))

    def test_teacher_matching(self):
        self.assertEqual(tt.resolve_teacher("Prof. Ravi Kumar", TEACHERS)[0].id, 10)
        self.assertEqual(tt.resolve_teacher("RK", TEACHERS)[0].id, 10)      # initials
        self.assertEqual(tt.resolve_teacher("MS", TEACHERS)[0].id, 11)      # initials, not the title "Ms"
        self.assertEqual(tt.resolve_teacher("anil", TEACHERS)[0].id, 12)    # username
        teacher, problem = tt.resolve_teacher("XYZ", TEACHERS)
        self.assertIsNone(teacher)
        self.assertIn("not found", problem)


class Files(unittest.TestCase):
    def test_excel_grid(self):
        periods, notes = run("timetable_grid.xlsx")
        self.assertEqual(notes, [])
        a = [p for p in periods if p["section"] == "A"]
        self.assertEqual(len(a), 26)  # breaks, lunch, library, sports, mentoring and '-' are not periods
        p = find(periods, "5A", 0, "09:00")
        self.assertEqual((p["subject_code"], p["teacher_name"], p["teacher_source"]), ("21CS51", "Ravi Kumar", "timetable"))
        p = find(periods, "5A", 0, "12:00")  # "AI" -> Artificial Intelligence, teacher from the legend
        self.assertEqual((p["subject_code"], p["teacher_name"], p["teacher_source"]), ("21CS54", "Anil Rao", "legend"))
        lab = find(periods, "5A", 0, "13:45")  # merged over three periods -> one lab period
        self.assertEqual((lab["subject_code"], lab["end_time"]), ("21CSL57", "16:30"))
        self.assertTrue(all(not p["errors"] for p in a))

    def test_excel_grid_problems(self):
        periods, _ = run("timetable_grid.xlsx")
        clash = find(periods, "5B", 0, "09:00")
        self.assertIn("also teaching 21CS51 to 5A", clash["errors"][0])
        unknown = find(periods, "5B", 0, "12:00")
        self.assertIn("'21CS99' not found", unknown["errors"][0])
        self.assertEqual(unknown["department"], "CSE")  # still counted under its class

    def test_clash_with_saved_timetable_of_another_class(self):
        other = [{"teacher_id": 10, "weekday": 0, "start_time": "09:30", "end_time": "10:30", "subject_code": "21CS51",
                  "semester": 5, "section": "D"}]
        periods, _ = run("timetable_grid.xlsx", others=other)
        self.assertIn("another class's timetable", find(periods, "5A", 0, "09:00")["errors"][0])

    def test_pdf_grid_with_separate_legend_table(self):
        periods, notes = run("timetable_grid.pdf")
        self.assertEqual(notes, [])
        self.assertEqual(len(periods), 10)
        self.assertEqual(find(periods, "5A", 0, "09:55")["teacher_name"], "Meena S")
        self.assertEqual(find(periods, "5A", 0, "13:45")["end_time"], "16:30")

    def test_list_layout(self):
        periods, _ = run("timetable_list.csv")
        self.assertEqual(len(periods), 3)  # LUNCH row ignored
        p = periods[1]
        self.assertEqual((p["subject_code"], p["teacher_name"], p["room"], p["section"]),
                         ("21CS52", "Meena S", "LH-201", "C"))  # subject matched by its name

    def test_existing_assignment_supplies_teacher(self):
        _, blocks = tt.read_blocks("x.csv", b"Day,Time,Semester,Section,Subject\nMon,9:00-9:55,5,E,21CS53\n")
        cat = tt.Catalog(SUBJECTS, TEACHERS, [(12, 3, "E")])
        periods, _ = tt.extract(blocks, cat)
        self.assertEqual((periods[0]["teacher_name"], periods[0]["teacher_source"]), ("Anil Rao", "existing assignment"))

    def test_section_needed(self):
        _, blocks = tt.read_blocks("x.csv", b"Day,Time,Subject\nMon,9:00-9:55,21CS51\n")
        periods, _ = tt.extract(blocks, tt.Catalog(SUBJECTS, TEACHERS, []))
        self.assertIn("Section not found", periods[0]["errors"][0])
        periods, _ = tt.extract(blocks, tt.Catalog(SUBJECTS, TEACHERS, []), default_section="A")
        self.assertEqual((periods[0]["errors"], periods[0]["semester"]), ([], 5))

    def test_rejections(self):
        with self.assertRaisesRegex(tt.TimetableError, "image"):
            tt.read_blocks("photo.jpg", b"\xff\xd8\xff\xe0" + b"0" * 50)
        with self.assertRaisesRegex(tt.TimetableError, r"\.xls"):
            tt.read_blocks("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 50)
        with self.assertRaisesRegex(tt.TimetableError, "Unsupported"):
            tt.read_blocks("weird.bin", b"RANDOM_BINARY_DATA")
        with self.assertRaisesRegex(tt.TimetableError, "empty"):
            tt.read_blocks("x.csv", b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)
