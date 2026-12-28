"""Unit tests for the leave-certificate analyser (app/services/certificate.py).

Run from the backend folder:   python -m unittest tests.test_certificate -v
Photo tests need the free Tesseract OCR program; they are skipped (not failed) when it is not installed.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tests  # noqa: E402,F401  (temporary database etc. before the app is imported)

from app.services import certificate as cert  # noqa: E402
from tests.pdfgen import certificate, text_pdf  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
USN, NAME = "4MN23CS016", "Bindu J"
START, END, TODAY = date(2026, 11, 3), date(2026, 11, 5), date(2026, 11, 10)
OCR = cert.ocr_status() == "available"


def run(data, kind="pdf", usn=USN, name=NAME, start=START, end=END, today=TODAY, dups=()):
    return cert.analyse(data, kind, usn, name, start, end, today, list(dups))


def codes(result):
    return {i["code"]: i["severity"] for i in result["indicators"]}


class DateAndUsnReading(unittest.TestCase):
    def test_dates_in_common_formats(self):
        found = [d for _, _, d in cert.find_dates("from 3rd November 2026 till Nov 5, 2026, dated 06.11.26; 31/02/2026")]
        self.assertEqual(found, [date(2026, 11, 3), date(2026, 11, 5), date(2026, 11, 6)])  # 31 Feb ignored

    def test_numeric_dates_are_day_first(self):
        self.assertEqual(cert.find_dates("on 04/11/2026")[0][2], date(2026, 11, 4))

    def test_usn_ocr_confusions_are_tolerated_but_classmates_are_not(self):
        self.assertTrue(cert.usn_close("4MN23CSO16", USN))      # letter O read for zero
        self.assertTrue(cert.usn_close("4MN23CSO016", USN))     # plus one extra character
        self.assertFalse(cert.usn_close("4MN23CS026", USN))     # a classmate
        self.assertFalse(cert.usn_close("4MN23CS099", USN))

    def test_extract_details(self):
        det = cert.extract_details("Dr. A Rao MBBS\nThis is to certify that Bindu J (4MN23CS016) needs rest for 3 days "
                                   "from 03-11-2026. Dated: 06-11-2026  Regn No. KMC/1234", USN, NAME)
        self.assertEqual((det["leave_from"], det["leave_to"], det["issue_date"]),
                         ("2026-11-03", "2026-11-05", "2026-11-06"))
        self.assertTrue(det["usn_matches"] and det["name_found"])
        self.assertEqual(det["registration_no"], "KMC/1234")
        self.assertTrue(det["issuing_authority"])


class Verdicts(unittest.TestCase):
    def test_clean_typed_certificate(self):
        r = run((FIX / "cert_typed.pdf").read_bytes())
        self.assertEqual(r["verdict"], "none_found")
        self.assertEqual(r["indicators"], [])
        self.assertEqual(r["details"]["registration_no"], "KMC-45210")

    def test_generated_certificate_matches_requested_dates(self):
        self.assertEqual(run(certificate())["verdict"], "none_found")

    def test_edited_pdf_is_flagged(self):
        r = run((FIX / "cert_edited.pdf").read_bytes())
        self.assertEqual(r["verdict"], "indicators_found")
        self.assertIn("editing_software", codes(r))
        self.assertIn("modified_after_creation", codes(r))

    def test_ai_generator_marker_is_flagged(self):
        r = run((FIX / "cert_ai.png").read_bytes(), "png")
        self.assertEqual(r["verdict"], "indicators_found")
        self.assertIn("ai_generator", codes(r))

    def test_certificate_of_another_student(self):
        r = run(certificate(usn="4MN23CS099", name="Other Section"))
        self.assertEqual(codes(r).get("usn_mismatch"), "strong")
        self.assertEqual(codes(r).get("name_missing"), "possible")

    def test_dates_not_covering_the_leave(self):
        r = run(certificate(), start=date(2026, 11, 2), end=date(2026, 11, 6))
        self.assertEqual(codes(r).get("dates_not_covered"), "strong")

    def test_dates_inconsistent_and_future_issue(self):
        r = run(certificate(start="05/11/2026", end="03/11/2026", issued="20/11/2026"))
        self.assertEqual(codes(r).get("dates_inconsistent"), "strong")
        self.assertEqual(codes(r).get("issue_date_future"), "strong")

    def test_duplicate_file(self):
        same = run(certificate(), dups=[{"id": 4, "usn": USN, "same_student": True}])
        other = run(certificate(), dups=[{"id": 5, "usn": "4MN23CS026", "same_student": False}])
        self.assertEqual(codes(same)["duplicate_file"], "possible")
        self.assertEqual(codes(other)["duplicate_file"], "strong")
        self.assertIn("4MN23CS026", other["indicators"][0]["message"])

    def test_missing_details_are_inconclusive(self):
        r = run(text_pdf(["To whom it may concern,", "Please excuse Bindu J (4MN23CS016), who was unwell last week.",
                          "Thank you for your understanding."]))
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertTrue(any("leave period" in m for m in r["missing"]))

    def test_unreadable_file_is_inconclusive_not_an_error(self):
        r = run(b"%PDF-1.4 broken")
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertTrue(r["missing"])

    def test_verdict_texts_never_claim_genuine(self):
        self.assertIn("does not prove", cert.VERDICT_TEXT["none_found"])
        for text in cert.VERDICT_TEXT.values():
            self.assertNotIn("genuine certificate", text.lower())


class Photos(unittest.TestCase):
    def test_error_level_view_for_jpeg(self):
        png = cert.error_level_image((FIX / "cert_photo.jpg").read_bytes())
        self.assertTrue(png and png.startswith(b"\x89PNG"))

    @unittest.skipUnless(OCR, "Tesseract OCR is not installed")
    def test_phone_photo_is_read_with_ocr(self):
        r = run((FIX / "cert_photo.jpg").read_bytes(), "jpg")
        self.assertEqual(r["details"]["text_method"], "ocr")
        self.assertTrue(r["details"]["usn_matches"])
        self.assertEqual(r["details"]["leave_from"], "2026-11-03")
        self.assertNotIn("usn_mismatch", codes(r))

    @unittest.skipIf(OCR, "Tesseract OCR is installed")
    def test_photo_without_ocr_is_inconclusive(self):
        r = run((FIX / "cert_photo.jpg").read_bytes(), "jpg")
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertIn("Tesseract", " ".join(r["missing"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
