"""Automatic analysis of leave certificates.

What it does
  1. Reads the text: PDF text layer, or OCR (Tesseract) for photos and scanned PDFs.
  2. Pulls out details: USN, whether the student's name appears, issue date, leave dates, issuing authority,
     doctor's registration number.
  3. Looks for warning signs ("indicators"):
       - identity: a different USN, the student's name missing
       - dates: certificate dates do not cover the requested leave, issue date in the future, end before start
       - document properties: made/edited with photo or PDF editing software, AI-generator markers,
         changed after creation, saved several times
       - the same file already submitted (by this or another student)
  4. Gives one of three results:
       indicators_found  - at least one strong or possible indicator: check before approving
       inconclusive      - the text could not be read, or key details are missing
       none_found        - no indicators detected. THIS DOES NOT PROVE THE CERTIFICATE IS GENUINE.

Limits (also shown to reviewers): automated checks can miss skilled forgeries and can raise false alarms;
there is no reliable way to prove that text was written by AI. A person must make the final decision.
"""
import io
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from ..config import settings

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
USN_RE = re.compile(r"\b[1-4][A-Z]{2}\d{2}[A-Z]{2,3}\d{3}\b")
EDITORS = ["Photoshop", "GIMP", "Canva", "Illustrator", "Inkscape", "PicsArt", "Snapseed", "Lightroom", "Pixlr",
           "Fotor", "Paint.NET", "Affinity", "Sejda", "PDFescape", "PDF-XChange Editor", "Smallpdf", "PDFfiller",
           "pdfFiller", "Foxit PhantomPDF", "Foxit PDF Editor", "Nitro PDF", "Wondershare PDFelement", "PDFelement",
           "iLovePDF", "DocHub", "Soda PDF"]
AI_MARKERS = ["trainedAlgorithmicMedia", "Midjourney", "Stable Diffusion", "DALL-E", "DALL·E", "Firefly", "OpenAI",
              "ChatGPT", "Gemini", "Imagen", "NovelAI", "ComfyUI", "InvokeAI", "Leonardo.Ai", "Ideogram"]


@dataclass
class Indicator:
    code: str
    severity: str  # strong | possible | info
    message: str


# ---------------------------------------------------------------- reading text
def tesseract_cmd() -> str | None:
    if settings.TESSERACT_CMD and Path(settings.TESSERACT_CMD).exists():
        return settings.TESSERACT_CMD
    found = shutil.which("tesseract")
    if found:
        return found
    for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if Path(p).exists():
            return p
    return None


def ocr_status() -> str:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return "pytesseract is not installed (pip install pytesseract)"
    return "available" if tesseract_cmd() else "Tesseract OCR is not installed (see README: Leave certificates)"


def _ocr_image(img) -> str:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd()
    img = img.convert("L")
    if img.width < 1500:  # small phone photos: enlarge so letters are big enough for OCR
        scale = 1500 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    return pytesseract.image_to_string(img, config="--psm 3", timeout=60)


def read_text(data: bytes, kind: str) -> tuple[str, str, str | None]:
    """-> (text, method, note). method: pdf_text | ocr | none."""
    from PIL import Image
    if kind == "pdf":
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages[:5])
        if len(text.strip()) >= 40:
            return text, "pdf_text", None
        if ocr_status() != "available":
            return text, "none", "Scanned PDF and " + ocr_status() + " - text could not be read"
        import pypdfium2
        pdf = pypdfium2.PdfDocument(data)
        parts = []
        for i in range(min(len(pdf), 3)):
            parts.append(_ocr_image(pdf[i].render(scale=300 / 72).to_pil()))
        return "\n".join(parts), "ocr", None
    if ocr_status() != "available":
        return "", "none", ocr_status() + " - text could not be read from the photo"
    img = Image.open(io.BytesIO(data))
    img.load()
    return _ocr_image(img), "ocr", None


# ---------------------------------------------------------------- finding details in the text
_CONFUSE = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2", "G": "6"})


def usn_close(seen: str, usn: str) -> bool:
    """True if an OCR reading is the student's USN apart from typical OCR confusions (O/0, I/1, S/5, B/8 ...)
    or one extra/missing character. A genuinely different digit or letter (a classmate's USN) is NOT close."""
    a, b = seen.upper().translate(_CONFUSE), usn.upper().translate(_CONFUSE)
    if a == b:
        return True
    if abs(len(a) - len(b)) == 1:
        longer, shorter = (a, b) if len(a) > len(b) else (b, a)
        return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))
    return False


_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_D_NUM = re.compile(r"(?<!\d)(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)")       # 03/11/2026, 3-11-26
_D_TXT1 = r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s*[\-\s]?\s*" + _MON + r"\.?[,\s\-]*(\d{4}|\d{2})(?!\d)"  # 3rd November 2026
_D_TXT2 = r"\b" + _MON + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)"                          # November 3, 2026


def _year(y: str) -> int:
    return int(y) + 2000 if len(y) == 2 else int(y)


def find_dates(text: str) -> list[tuple[int, int, date]]:
    """All dates in the text as (start, end, date). Numeric dates are read day-first (Indian format)."""
    found = []
    for m in re.finditer(_D_NUM, text):
        try:
            found.append((m.start(), m.end(), date(_year(m.group(3)), int(m.group(2)), int(m.group(1)))))
        except ValueError:
            pass
    for m in re.finditer(_D_TXT1, text, re.I):
        try:
            found.append((m.start(), m.end(), date(_year(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1)))))
        except ValueError:
            pass
    for m in re.finditer(_D_TXT2, text, re.I):
        try:
            found.append((m.start(), m.end(), date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))))
        except ValueError:
            pass
    found.sort()
    out, last_end = [], -1
    for s, e, d in found:  # drop overlapping matches of the same text
        if s >= last_end:
            out.append((s, e, d))
            last_end = e
    return out


def extract_details(text: str, usn: str, full_name: str) -> dict:
    flat = " ".join(text.split())
    dates = find_dates(flat)
    leave_from = leave_to = issue = None
    for (s1, e1, d1), (s2, e2, d2) in zip(dates, dates[1:]):  # "from 03/11/2026 to 05/11/2026"
        between = flat[e1:s2].strip().lower()
        if re.fullmatch(r"(?:to|till|until|up ?to|upto|-|–|and|through)(?:\s+the)?", between):
            leave_from, leave_to = d1, d2
            break
    if leave_from is None:
        m = re.search(r"for\s+(?:a\s+period\s+of\s+)?(\d{1,2})\s*(?:\(\w+\)\s*)?days?\s+(?:from|w\.?e\.?f\.?|starting|commencing)\s+", flat, re.I)
        if m:
            nxt = next((d for s, e, d in dates if s >= m.end() - 1), None)
            if nxt:
                leave_from, leave_to = nxt, nxt + timedelta(days=int(m.group(1)) - 1)
    if leave_from is None:
        on = [d for s, e, d in dates if re.search(r"\bon\s*:?\s*$", flat[max(0, s - 6):s], re.I)]
        if on:
            leave_from = leave_to = on[0]
    for s, e, d in dates:  # "Date: 06/11/2026", "Dated 06-11-2026"
        if re.search(r"\bdated?\s*[:.\-]?\s*$", flat[max(0, s - 10):s], re.I):
            issue = d
            break

    usns = sorted(set(USN_RE.findall(flat.upper())))
    # OCR often confuses O/0, I/1, S/5, B/8 or adds a character: treat near-identical USNs as the same
    near = [t for t in re.findall(r"\b[0-9A-Z]{8,12}\b", flat.upper()) if usn_close(t, usn)]
    name_tokens = [t for t in re.split(r"[\s.]+", full_name.upper()) if len(t) >= 3]
    upper = flat.upper()
    name_hits = [t for t in name_tokens if re.search(r"\b" + re.escape(t) + r"\b", upper)]
    name_found = bool(name_tokens) and len(name_hits) >= max(1, min(2, len(name_tokens)))

    keywords = re.compile(r"hospital|clinic|nursing home|medical|health cent|m\.?b\.?b\.?s|\bdr\.|doctor|physician|"
                          r"surgeon|\bm\.?d\.?\b|principal|head of|h\.?o\.?d|registrar|government|primary health", re.I)
    authority = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if 4 <= len(line) <= 90 and keywords.search(line) and line not in authority:
            authority.append(line)
    reg = re.search(r"reg(?:istration|n|d)?\.?\s*no\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,19})", flat, re.I)
    return {
        "text_length": len(flat),
        "usns_found": usns,
        "usn_matches": usn.upper() in usns or bool(near),
        "usn_read_as": near[0] if near and usn.upper() not in usns else None,
        "name_found": name_found,
        "name_words_found": name_hits,
        "issue_date": issue.isoformat() if issue else None,
        "leave_from": leave_from.isoformat() if leave_from else None,
        "leave_to": leave_to.isoformat() if leave_to else None,
        "all_dates": sorted({d.isoformat() for _, _, d in dates}),
        "issuing_authority": authority[:3],
        "registration_no": reg.group(1) if reg else None,
    }


# ---------------------------------------------------------------- document properties
def _pdf_date(v) -> datetime | None:
    m = re.match(r"D?:?(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?", str(v or ""))
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0), int(m.group(5) or 0))
    except ValueError:
        return None


def property_indicators(data: bytes, kind: str) -> tuple[list[Indicator], dict]:
    out, props = [], {}
    sample = data[:200_000] + data[-200_000:]
    if kind == "pdf":
        import pdfplumber
        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                meta = {k: str(v)[:120] for k, v in (pdf.metadata or {}).items()
                        if k in ("Producer", "Creator", "CreationDate", "ModDate", "Author", "Title")}
        except Exception:
            meta = {}
        props.update(meta)
        tools = " ".join(str(meta.get(k, "")) for k in ("Producer", "Creator"))
        for name in EDITORS:
            if name.lower() in tools.lower():
                out.append(Indicator("editing_software", "possible", f"The PDF was produced with {name}, an editing tool."))
                break
        created, modified = _pdf_date(meta.get("CreationDate")), _pdf_date(meta.get("ModDate"))
        if created and modified and modified - created > timedelta(days=1):
            out.append(Indicator("modified_after_creation", "possible",
                                 f"The PDF was modified on {modified:%d %b %Y}, {(modified - created).days} days after it was "
                                 f"created ({created:%d %b %Y})."))
        saves = data.count(b"startxref")
        if saves > (2 if b"/Linearized" in data[:2048] else 1):
            out.append(Indicator("saved_again", "possible",
                                 f"The PDF has been saved {saves} times; later saves can change its content."))
        props["saves"] = saves
    else:
        from PIL import Image
        try:
            img = Image.open(io.BytesIO(data))
            exif = img.getexif()
            software = str(exif.get(0x0131, "") or "")
            if software:
                props["Software"] = software[:80]
            if exif.get(0x0110):
                props["Camera"] = str(exif.get(0x0110))[:60]
            texts = {k: str(v)[:200] for k, v in getattr(img, "text", {}).items()}
        except Exception:
            software, texts = "", {}
        blob = sample.decode("latin-1") + " " + software + " " + " ".join(f"{k} {v}" for k, v in texts.items())
        for name in EDITORS:
            if name.lower() in blob.lower():
                out.append(Indicator("editing_software", "possible",
                                     f"The image file records editing with {name}."))
                break
        if any(k.lower() in ("parameters", "prompt", "workflow", "dream", "sd-metadata") for k in texts):
            out.append(Indicator("ai_generator", "strong", "The image contains settings written by an AI image generator."))
    blob = sample.decode("latin-1")
    hits = [m for m in AI_MARKERS if m.lower() in blob.lower()]
    if hits and not any(i.code == "ai_generator" for i in out):
        out.append(Indicator("ai_generator", "strong", f"The file carries AI-generation markers ({', '.join(hits[:3])})."))
    if "c2pa" in blob.lower() and not hits:
        out.append(Indicator("content_credentials", "info", "The file has Content Credentials (C2PA); check them with a "
                                                            "C2PA verifier for its editing history."))
    return out, props


def error_level_image(data: bytes) -> bytes | None:
    """Error-level view of a JPEG photo for a person to inspect: pasted or retouched areas sometimes look different.
    Not used as an automatic indicator - document text creates strong edges that make it unreliable on its own."""
    from PIL import Image, ImageChops
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((1600, 1600))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90)
        diff = ImageChops.difference(img, Image.open(io.BytesIO(buf.getvalue())))
        extrema = max(e[1] for e in diff.getextrema()) or 1
        diff = diff.point(lambda v: min(255, int(v * 255 / extrema)))
        out = io.BytesIO()
        diff.save(out, "PNG")
        return out.getvalue()
    except Exception:
        return None


# ---------------------------------------------------------------- putting it together
def content_indicators(det: dict, usn: str, start: date, end: date, today: date, readable: bool) -> list[Indicator]:
    out = []
    others = [u for u in det["usns_found"] if u != usn.upper() and not usn_close(u, usn)]
    if others and not det["usn_matches"]:
        out.append(Indicator("usn_mismatch", "strong", f"The certificate mentions USN {', '.join(others)}, not {usn}."))
    if readable and not det["name_found"]:
        out.append(Indicator("name_missing", "possible", "The student's name was not found on the certificate."))
    lf = date.fromisoformat(det["leave_from"]) if det["leave_from"] else None
    lt = date.fromisoformat(det["leave_to"]) if det["leave_to"] else None
    if lf and lt:
        if lt < lf:
            out.append(Indicator("dates_inconsistent", "strong", "The leave on the certificate ends before it starts."))
        elif start < lf or end > lt:
            out.append(Indicator("dates_not_covered", "strong",
                                 f"The certificate covers {lf:%d %b %Y} to {lt:%d %b %Y}, but leave was requested for "
                                 f"{start:%d %b %Y} to {end:%d %b %Y}."))
    issue = date.fromisoformat(det["issue_date"]) if det["issue_date"] else None
    if issue and issue > today:
        out.append(Indicator("issue_date_future", "strong", f"The issue date {issue:%d %b %Y} is in the future."))
    elif issue and lf and issue < lf - timedelta(days=2):
        out.append(Indicator("issued_before_leave", "possible",
                             f"The certificate was issued on {issue:%d %b %Y}, before the leave started."))
    if any(d > (today + timedelta(days=60)).isoformat() for d in det["all_dates"]):
        out.append(Indicator("odd_dates", "possible", "The certificate contains dates far in the future."))
    return out


def analyse(data: bytes, kind: str, usn: str, full_name: str, start: date, end: date, today: date,
            duplicate_of: list[dict]) -> dict:
    try:
        text, method, note = read_text(data, kind)
    except Exception as e:  # unreadable file
        text, method, note = "", "none", f"The file could not be read ({type(e).__name__})."
    readable = len(" ".join(text.split())) >= 40
    det = extract_details(text, usn, full_name) if text else extract_details("", usn, full_name)
    det["text_method"] = method
    indicators, props = property_indicators(data, kind)
    det["document_properties"] = props
    indicators += content_indicators(det, usn, start, end, today, readable)
    for d in duplicate_of:
        if d["same_student"]:
            indicators.append(Indicator("duplicate_file", "possible",
                                        f"The same file was already submitted for leave #{d['id']}."))
        else:
            indicators.append(Indicator("duplicate_file", "strong",
                                        f"The same file was submitted by another student ({d['usn']}, leave #{d['id']})."))
    missing = []
    if not readable:
        missing.append(note or "The text of the certificate could not be read.")
    else:
        if not det["leave_from"]:
            missing.append("No leave period (e.g. 'from 03/11/2026 to 05/11/2026') was found.")
        if not det["issuing_authority"]:
            missing.append("No hospital, doctor or issuing authority was recognised.")
    if any(i.severity in ("strong", "possible") for i in indicators):
        verdict = "indicators_found"
    elif missing:
        verdict = "inconclusive"
    else:
        verdict = "none_found"
    return {"verdict": verdict, "details": det, "indicators": [asdict(i) for i in indicators],
            "missing": missing, "text": text[:20000]}


VERDICT_TEXT = {
    "indicators_found": "Possible AI/editing indicators detected - verify before approving",
    "none_found": "No indicators detected - this does not prove the certificate is genuine",
    "inconclusive": "Inconclusive - the certificate could not be checked fully; verify before approving",
}
