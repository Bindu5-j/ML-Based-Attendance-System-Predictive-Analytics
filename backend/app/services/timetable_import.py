"""AI Smart Timetable Extraction & Entity Matching Engine.

Supports:
- Excel workbooks (.xlsx via openpyxl, legacy .xls via xlrd or HTML/XML ERP fallback)
- CSV / delimited text files
- Digital PDFs (pdfplumber tables & borderless text-word grid reconstruction)
- Scanned PDFs (pypdfium2 -> Tesseract OCR bounding-box reconstruction)
- Timetable images (.jpg, .jpeg, .png via Tesseract OCR bounding-box clustering)

Preserves the two core timetable structures:
1. GRID tables (single or multiple stacked tables per sheet/page; merged cells = multi-period labs)
2. LIST tables (any column order matching flexible header aliases)

Matches subjects and teachers using codes, acronyms, academic keyword/synonym expansion
(e.g. ML <-> Machine Learning, DBMS <-> Database Management Systems, Lab <-> Laboratory),
TF-IDF character n-gram cosine similarity (scikit-learn), and SequenceMatcher confidence scores.
Uncertain matches are flagged explicitly so admins can review and confirm before saving.
"""
import csv
import difflib
import hashlib
from html.parser import HTMLParser
import io
import re
from statistics import median
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import time

MAX_BYTES = 8 * 1024 * 1024
DAYS = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NON_TEACHING = {
    "BREAK", "LUNCH", "LUNCHBREAK", "TEABREAK", "SHORTBREAK", "RECESS", "TEA",
    "LIBRARY", "SPORTS", "MENTORING", "COUNSELLING", "COUNSELING", "FREE", "NA",
    "NIL", "PROCTOR", "PROCTORING", "CLUB", "ACTIVITY", "YOGA", "NSS", "HOLIDAY", "PET",
}
BREAK_WORDS = {"BREAK", "LUNCH", "LUNCHBREAK", "TEABREAK", "SHORTBREAK", "RECESS", "TEA"}
CONT = object()  # marks a cell covered by a merged cell (a lab spanning several periods)

# Academic abbreviation & keyword synonym dictionary (uppercase normalized tokens)
SUBJECT_SYNONYMS: dict[str, list[str]] = {
    "ML": ["MACHINE LEARNING"],
    "AI": ["ARTIFICIAL INTELLIGENCE"],
    "AIML": ["ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING", "AI AND ML", "ARTIFICIAL INTELLIGENCE MACHINE LEARNING"],
    "DBMS": ["DATABASE MANAGEMENT SYSTEM", "DATABASE MANAGEMENT SYSTEMS", "DATA BASE MANAGEMENT"],
    "CN": ["COMPUTER NETWORK", "COMPUTER NETWORKS", "DATA COMMUNICATION AND NETWORKS"],
    "OS": ["OPERATING SYSTEM", "OPERATING SYSTEMS"],
    "SE": ["SOFTWARE ENGINEERING", "SOFTWARE DESIGN"],
    "DSA": ["DATA STRUCTURES AND ALGORITHMS", "DATA STRUCTURES"],
    "DS": ["DATA STRUCTURES", "DATA SCIENCE"],
    "DAA": ["DESIGN AND ANALYSIS OF ALGORITHMS", "ALGORITHMS"],
    "TOC": ["THEORY OF COMPUTATION", "AUTOMATA THEORY", "FORMAL LANGUAGES"],
    "ATCD": ["AUTOMATA THEORY AND COMPILER DESIGN"],
    "CD": ["COMPILER DESIGN"],
    "COA": ["COMPUTER ORGANIZATION AND ARCHITECTURE", "COMPUTER ORGANIZATION"],
    "CA": ["COMPUTER ARCHITECTURE"],
    "OOP": ["OBJECT ORIENTED PROGRAMMING"],
    "OOPS": ["OBJECT ORIENTED PROGRAMMING", "OBJECT ORIENTED CONCEPTS"],
    "CC": ["CLOUD COMPUTING"],
    "WT": ["WEB TECHNOLOGY", "WEB TECHNOLOGIES", "WEB PROGRAMMING"],
    "BDA": ["BIG DATA ANALYTICS", "BIG DATA"],
    "CNS": ["CRYPTOGRAPHY AND NETWORK SECURITY", "CRYPTOGRAPHY", "NETWORK SECURITY"],
    "IOT": ["INTERNET OF THINGS"],
    "PC": ["PARALLEL COMPUTING", "PARLLEL COMPUTING"],
    "DL": ["DEEP LEARNING"],
    "NLP": ["NATURAL LANGUAGE PROCESSING"],
    "CV": ["COMPUTER VISION"],
    "RM": ["RESEARCH METHODOLOGY", "RESEARCH METHODOLOGY AND IPR"],
}

_LAB_WORDS = {"LAB", "LABORATORY", "PRACTICAL", "PRACTICALS", "PRAC", "WORKSHOP"}
_DEPT_ALIASES = {
    "COMPUTER SCIENCE": "CSE", "CSE": "CSE", "CS": "CS",
    "INFORMATION SCIENCE": "ISE", "ISE": "ISE", "IT": "IT",
    "ARTIFICIAL INTELLIGENCE": "AIML", "AIML": "AIML", "AI ML": "AIML",
    "DATA SCIENCE": "DS", "ELECTRONICS": "ECE", "ECE": "ECE",
    "ELECTRICAL": "EEE", "EEE": "EEE", "MECHANICAL": "ME", "ME": "ME", "CIVIL": "CV",
}


class TimetableError(Exception):
    pass


@dataclass
class Block:
    name: str                       # "Sheet '5A'" / "PDF page 2" / "Image OCR"
    rows: list                      # cell values; CONT for merged continuation cells
    context: str = ""               # title text near the table, used to find semester/section/meta
    group: str = ""                 # tables on the same sheet / PDF page share one subject-teacher legend
    source_kind: str = "grid"       # digital | ocr


@dataclass
class Catalog:
    """What the database already knows, used to recognise subjects and teachers."""
    subjects: list = field(default_factory=list)      # objects with id, code, name, department, semester
    teachers: list = field(default_factory=list)      # faculty users: id, username, full_name
    assignments: list = field(default_factory=list)   # (teacher_id, subject_id, section)


# ---------------------------------------------------------------- small parsers
def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(v) -> str:
    if v is None or v is CONT:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return " ".join(str(v).split())


def key(v) -> str:
    return re.sub(r"[^A-Z0-9]", "", norm(v).upper())


_TIME_RANGE = re.compile(
    r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*(?:-|–|—|to)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?",
    re.I,
)


def _hour(h: int, ampm: str | None) -> int:
    if ampm:
        pm = ampm.lower().startswith("p")
        return (h % 12) + (12 if pm else 0)
    return h + 12 if 1 <= h <= 7 else h  # college periods: 1:00-7:59 without am/pm means afternoon


def parse_time_range(v) -> tuple[time, time] | None:
    text = norm(v)
    m = _TIME_RANGE.search(text)
    if not m or (m.group(2) is None and m.group(5) is None):  # need minutes on at least one side ("9-10" is too vague)
        return None
    h1, m1, ap1, h2, m2, ap2 = m.groups()
    try:
        start = time(_hour(int(h1), ap1), int(m1 or 0))
        end = time(_hour(int(h2), ap2), int(m2 or 0))
    except ValueError:
        return None
    if end <= start and end.hour < 12:
        end = time(end.hour + 12, end.minute)
    return (start, end) if end > start else None


def parse_time(v) -> time | None:
    if isinstance(v, time):
        return v.replace(second=0, microsecond=0)
    if hasattr(v, "time") and callable(v.time):  # datetime from Excel
        return v.time().replace(second=0, microsecond=0)
    if isinstance(v, float) and 0 <= v < 1:  # Excel fraction of a day
        mins = round(v * 24 * 60)
        if 0 <= mins < 1440:
            return time(mins // 60, mins % 60)
    m = re.match(r"^\s*(\d{1,2})[:.](\d{2})\s*(am|pm|a\.m\.|p\.m\.)?\s*$", norm(v), re.I)
    if not m:
        return None
    try:
        return time(_hour(int(m.group(1)), m.group(3)), int(m.group(2)))
    except ValueError:
        return None


def parse_day(v) -> int | None:
    k = key(v)
    if len(k) >= 2 and k[:3] in DAYS and (len(k) <= 3 or DAY_NAMES[DAYS[k[:3]]].upper().startswith(k)):
        return DAYS[k[:3]]
    return None


_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}
_WORD_SEM = {
    "FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4,
    "FIFTH": 5, "SIXTH": 6, "SEVENTH": 7, "EIGHTH": 8,
}


def _sem_value(s: str) -> int | None:
    s = s.upper().strip()
    if s in _WORD_SEM:
        return _WORD_SEM[s]
    if s in _ROMAN:
        return _ROMAN[s]
    return int(s) if s.isdigit() and 1 <= int(s) <= 8 else None


_NON_CLASS_PREFIX = re.compile(r"\b(?:ROOM|RM|LH|CR|LAB|HALL|BLOCK|FLOOR|BATCH|UNIT|PART|STAGE|NO|CYCLE|WEF)\s*[:.]?\s*$", re.I)
_SEM_TOKEN_RE = r"(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|VIII|VII|VI|IV|V|III|II|I|[1-8])"


def find_class_details(text: str) -> tuple[int | None, str | None, bool, bool]:
    """Extract (semester, section, explicit_sem, explicit_sec) from titles, sheet names, or filenames.
    Handles English ordinals ('SEVENTH SEMESTER'), Romans ('VII SEM'), digits ('7th Sem'),
    double-quoted sections (''A''), Roman sections ('Section II'), and never guesses Semester 1.
    """
    raw = re.sub(r"\.[a-z0-9]{2,5}$", "", norm(text))
    cleaned = re.sub(r"[|_\[\]/]+", " ", raw)
    cleaned = re.sub(r"\b20\d{2}\s*[-–]\s*(?:20)?\d{2}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}[:.]\d{2}\s*(?:a\.?m\.?|p\.?m\.?)?\b", " ", cleaned, flags=re.I)
    t = " " + re.sub(r"\s*-\s*", " ", cleaned).upper() + " "

    sem = sec = None
    explicit_sem = explicit_sec = False

    m = (re.search(rf"\bSEM(?:ESTER)?\s*[:\-.]?\s*({_SEM_TOKEN_RE})(?:\s*(?:ST|ND|RD|TH))?\b", t)
         or re.search(rf"\b({_SEM_TOKEN_RE})\s*(?:ST|ND|RD|TH)?\s*SEM(?:ESTER)?\b", t))
    if m:
        sem = _sem_value(m.group(1))
        if sem is not None:
            explicit_sem = True

    m = (re.search(r"\bSEC(?:TION)?\s*[:\-.]?\s*['\"‘’“”]*(III|II|I|[A-Z])['\"‘’“”]*\b", t)
         or re.search(r"['\"‘’“”]+(III|II|I|[A-Z])['\"‘’“”]+\s*SEC(?:TION)?\b", t)
         or re.search(r"\b(III|II|[A-Z])\s*SEC(?:TION)?\b", t))
    if m:
        sec = m.group(1)
        explicit_sec = True

    if sem is None or sec is None:
        for m in re.finditer(r"(?:^|\s)([1-8]|VIII|VII|VI|IV|V|III|II)\s*(III|II|[A-Z])(?=\s|$)", t):
            before = t[:m.start()]
            if _NON_CLASS_PREFIX.search(before):
                continue
            cand_sem = _sem_value(m.group(1))
            if cand_sem is not None:
                if sem is None:
                    sem = cand_sem
                if sec is None:
                    sec = m.group(2)
                break

    return sem, sec, explicit_sem, explicit_sec


def _detect_room(text: str) -> str | None:
    m = re.search(r"\b(?:ROOM|RM|VENUE|HALL|LAB)\s*(?:NO\.?)?\s*[:\-–]?\s*([A-Z0-9]+\s*[-–]?\s*[A-Z0-9]+)\b", norm(text), re.I)
    if m:
        return re.sub(r"\s*[-–]\s*", "-", m.group(1).strip().upper())
    return None


def _detect_class_teacher(text: str) -> str | None:
    m = re.search(r"\bCLASS\s+TEACHER\s*[:\-]\s*([A-Za-z.\s]{3,60}?)(?=\s{2,}|\n|ACADEMIC|ROOM|SEM|$)", text, re.I)
    return norm(m.group(1)) if m else None


def find_class(text: str) -> tuple[int | None, str | None]:
    """Semester and section from a title or filename, e.g. 'V Sem A Sec', 'CSE_5B_TT.xlsx', 'Semester: 6 Section: C'."""
    sem, sec, _, _ = find_class_details(text)
    return sem, sec


def _detect_department(text: str, catalog: Catalog | None = None) -> str | None:
    t = " " + norm(text).upper() + " "
    known_depts = {norm(s.department).upper() for s in (catalog.subjects if catalog else []) if norm(s.department)}
    m = re.search(r"(?:DEPARTMENT|DEPT)\.?\s*(?:OF\s+)?([A-Z &]{2,50})", t)
    if m:
        cand = norm(m.group(1))
        for k_phrase, code in _DEPT_ALIASES.items():
            if k_phrase in cand:
                if code in known_depts:
                    return code
                for kd in known_depts:
                    if kd in cand or cand.startswith(kd) or code.startswith(kd):
                        return kd
                return code
    for kd in sorted(known_depts, key=len, reverse=True):
        if re.search(rf"\b{re.escape(kd)}\b", t):
            return kd
    for k_phrase, code in _DEPT_ALIASES.items():
        if re.search(rf"\b{re.escape(k_phrase)}\b", t):
            for kd in known_depts:
                if kd == code or code.startswith(kd):
                    return kd
            return code
    return None


def _detect_academic_year(text: str) -> str | None:
    t = norm(text)
    cleaned = re.sub(r"\(?\s*NBA\s+ACCREDITED[^)\n]*\)?", " ", t, flags=re.I)
    m = re.search(r"\bACADEMIC\s+YEAR\s*[:\-–]?\s*(20\d{2}\s*[-–/]\s*(?:20)?\d{2})\b", cleaned, re.I)
    if not m:
        m = re.search(r"\b(20\d{2}\s*[-–/]\s*(?:20)?\d{2})\b", cleaned)
    return re.sub(r"\s+", "", m.group(1)).replace("–", "-") if m else None


def _detect_college(lines: list[str]) -> str | None:
    for line in lines[:12]:
        u = line.upper()
        if any(w in u for w in ("INSTITUTE", "COLLEGE", "UNIVERSITY", "ACADEMY", "POLYTECHNIC", "SCHOOL OF")):
            cleaned = re.sub(r"TIME\s*TABLE.*$", "", line, flags=re.I).strip(" -:|,")
            if len(cleaned) >= 5:
                return cleaned[:150]
    return None


# ---------------------------------------------------------------- OCR & bounding-box table reconstruction
def _tesseract_cmd() -> str | None:
    try:
        from .certificate import tesseract_cmd as cert_tesseract
        return cert_tesseract()
    except Exception:
        return None


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        return _tesseract_cmd() is not None
    except ImportError:
        return False


def _preprocess_image_for_ocr(img):
    from PIL import Image, ImageOps, ImageFilter
    gray = ImageOps.grayscale(img)
    w, h = gray.size
    if w < 1400:
        scale = min(3.0, 1600.0 / max(1, w))
        gray = gray.resize((int(w * scale), int(h * scale)), Image.Resampling.BICUBIC)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    return gray.filter(ImageFilter.SHARPEN)


def _words_to_grid_rows(words: list[dict]) -> tuple[list[list], str]:
    """Turn word bounding boxes [{text, left, top, width, height}] into table rows + context text.
    Aligns cells to detected time-range columns when present so merged lab cells become CONT.
    """
    if not words:
        return [], ""
    heights = [max(8, w["height"]) for w in words]
    med_h = float(median(heights)) if heights else 14.0
    row_tol = max(8.0, med_h * 0.65)

    # 1. Cluster into visual lines by vertical center
    sorted_w = sorted(words, key=lambda w: (w["top"] + w["height"] / 2.0, w["left"]))
    lines: list[list[dict]] = []
    line_cys: list[float] = []
    for w in sorted_w:
        cy = w["top"] + w["height"] / 2.0
        if lines and abs(cy - line_cys[-1]) <= row_tol:
            lines[-1].append(w)
            n = len(lines[-1])
            line_cys[-1] = ((line_cys[-1] * (n - 1)) + cy) / n
        else:
            lines.append([w])
            line_cys.append(cy)

    # 2. Merge adjacent horizontal words inside each line into cell tokens
    gap_tol = max(14.0, med_h * 1.45)
    cell_lines: list[list[dict]] = []
    for ln in lines:
        ln.sort(key=lambda w: w["left"])
        cells: list[dict] = []
        for w in ln:
            right = w["left"] + w["width"]
            if cells and (w["left"] - cells[-1]["right"]) <= gap_tol:
                cells[-1]["text"] += " " + w["text"]
                cells[-1]["right"] = max(cells[-1]["right"], right)
            else:
                cells.append({"left": w["left"], "right": right, "text": w["text"]})
        cell_lines.append(cells)

    line_texts = [" ".join(c["text"] for c in cl) for cl in cell_lines]
    context_text = "\n".join(line_texts[:10])

    # 3. Check if any line looks like a time-range header row (>= 2 time ranges)
    hdr_idx = None
    hdr_times: list[dict] = []
    for idx, cl in enumerate(cell_lines[:20]):
        found = [c for c in cl if parse_time_range(c["text"])]
        if len(found) >= 2:
            hdr_idx = idx
            hdr_times = found
            break

    if hdr_idx is not None:
        # Column geometry from header time cells (plus a leading Day column on the left)
        first_time_left = hdr_times[0]["left"]
        cols = [{"left": 0, "right": max(1, first_time_left - 4)}]
        for k_i, hc in enumerate(hdr_times):
            nxt_left = hdr_times[k_i + 1]["left"] if k_i + 1 < len(hdr_times) else 10**9
            cols.append({"left": hc["left"] - max(10, med_h), "right": min(hc["right"] + max(10, med_h), nxt_left - 2)})

        rows: list[list] = []
        for idx, cl in enumerate(cell_lines):
            row: list = [""] * len(cols)
            for c in cl:
                c_mid = (c["left"] + c["right"]) / 2.0
                # Find column(s) overlapped by cell box
                hit_indices = []
                for ci, col in enumerate(cols):
                    if idx == hdr_idx and ci > 0:
                        if c is hdr_times[ci - 1]:
                            hit_indices = [ci]
                            break
                    else:
                        ov = min(c["right"], col["right"]) - max(c["left"], col["left"])
                        if ov > 0 and (c_mid >= col["left"] or ov > med_h):
                            hit_indices.append(ci)
                if not hit_indices:
                    best = min(range(len(cols)), key=lambda ci: abs(c_mid - (cols[ci]["left"] + cols[ci]["right"]) / 2.0))
                    hit_indices = [best]
                first_ci = hit_indices[0]
                row[first_ci] = (row[first_ci] + " " + c["text"]).strip() if row[first_ci] not in ("", CONT) else c["text"]
                for extra_ci in hit_indices[1:]:
                    if extra_ci > 0 and row[extra_ci] == "":
                        row[extra_ci] = CONT
            rows.append(row)
        return rows, context_text

    # 4. Fallback: cluster cell left positions into tabular columns (works for list timetables)
    all_lefts = sorted(c["left"] for cl in cell_lines for c in cl)
    anchors: list[float] = []
    col_tol = max(24.0, med_h * 2.2)
    for lx in all_lefts:
        if not anchors or abs(lx - anchors[-1]) > col_tol:
            anchors.append(float(lx))
    rows = []
    for cl in cell_lines:
        row = [""] * max(1, len(anchors))
        for c in cl:
            best = min(range(len(anchors)), key=lambda ai: abs(c["left"] - anchors[ai]))
            row[best] = (row[best] + " " + c["text"]).strip() if row[best] else c["text"]
        rows.append(row)
    return rows, context_text


def _ocr_image_to_blocks(img, label: str, group: str) -> list[Block]:
    try:
        import pytesseract
    except ImportError:
        raise TimetableError("OCR support (pytesseract) is not installed on the server.")
    cmd = _tesseract_cmd()
    if not cmd:
        raise TimetableError("Tesseract OCR is not installed on the server. Install Tesseract or upload Excel/CSV/text PDF.")
    pytesseract.pytesseract.tesseract_cmd = cmd

    prep = _preprocess_image_for_ocr(img)
    data = pytesseract.image_to_data(prep, output_type=pytesseract.Output.DICT, config="--psm 6")
    words = []
    n = len(data.get("text", []))
    for i in range(n):
        txt = (data["text"][i] or "").strip()
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1
        if txt and conf > 10:
            words.append({
                "text": txt,
                "left": int(data["left"][i]),
                "top": int(data["top"][i]),
                "width": max(1, int(data["width"][i])),
                "height": max(8, int(data["height"][i])),
            })
    rows, ctx = _words_to_grid_rows(words)
    if not rows:
        raw_text = pytesseract.image_to_string(prep, config="--psm 6") or ""
        rows = [[ln.strip()] for ln in raw_text.splitlines() if ln.strip()]
        ctx = "\n".join(ln.strip() for ln in raw_text.splitlines()[:10] if ln.strip())
    if not rows:
        raise TimetableError(f"{label}: could not detect readable timetable text in the image.")
    return [Block(name=label, rows=rows, context=ctx[:600], group=group, source_kind="ocr")]


# ---------------------------------------------------------------- reading files into blocks
def _excel_blocks(data: bytes) -> list[Block]:
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        raise TimetableError("Excel support is not installed. Run: pip install openpyxl")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)  # not read-only: merged cells are needed
    except Exception:
        raise TimetableError("Could not open the Excel file. Make sure it is a valid .xlsx workbook.")
    blocks = []
    for ws in wb.worksheets:
        if ws.max_row > 400 or ws.max_column > 60:
            raise TimetableError(f"Sheet '{ws.title}' is too large to be a timetable.")
        rows = [[c.value for c in r] for r in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column)]
        for rng in ws.merged_cells.ranges:  # merged cells: keep the value in the first cell, mark the rest
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    if (r, c) != (rng.min_row, rng.min_col) and r == rng.min_row:
                        rows[r - 1][c - 1] = CONT
        top_ctx = "\n".join(" ".join(norm(c) for c in r if norm(c)) for r in rows[:10] if any(norm(c) for c in r))
        blocks.append(Block(name=f"Sheet '{ws.title}'", rows=rows, context=f"{ws.title}\n{top_ctx}".strip(), group=ws.title))
    return blocks


class _HTMLTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables: list[list[list]] = []
        self._table: list[list] | None = None
        self._row: list | None = None
        self._cell: list[str] | None = None
        self._colspan = 1

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "table":
            self._table = []
        elif t == "tr" and self._table is not None:
            self._row = []
        elif t in ("td", "th") and self._row is not None:
            self._cell = []
            d = dict(attrs)
            try:
                self._colspan = max(1, int(d.get("colspan", 1)))
            except ValueError:
                self._colspan = 1

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            for _ in range(self._colspan - 1):
                self._row.append(CONT)
            self._cell = None
        elif t == "tr" and self._row is not None and self._table is not None:
            if any(c for c in self._row):
                self._table.append(self._row)
            self._row = None
        elif t == "table" and self._table is not None:
            if self._table:
                self.tables.append(self._table)
            self._table = None


def _xls_blocks(data: bytes) -> list[Block]:
    """Read legacy .xls BIFF workbooks (via xlrd) or HTML/SpreadsheetML .xls ERP exports."""
    head = data[:256].lstrip().lower()
    if head.startswith(b"<html") or head.startswith(b"<table") or b"<table" in head:
        parser = _HTMLTableParser()
        parser.feed(data.decode("utf-8", errors="replace"))
        if parser.tables:
            return [Block(name=f"XLS Table {i}", rows=t, group="xls") for i, t in enumerate(parser.tables, 1)]
    if head.startswith(b"<?xml") or b"<workbook" in head:
        try:
            root = ET.fromstring(data)
            ns = {"ss": "urn:schemas-microsoft-com:office:spreadsheet"}
            blocks = []
            for ws in root.findall(".//ss:Worksheet", ns) or root.findall(".//Worksheet"):
                wname = ws.attrib.get("{urn:schemas-microsoft-com:office:spreadsheet}Name") or ws.attrib.get("Name") or "Sheet"
                rows = []
                for tr in ws.findall(".//ss:Row", ns) or ws.findall(".//Row"):
                    r = []
                    for tc in tr.findall("./ss:Cell", ns) or tr.findall("./Cell"):
                        d = tc.find("./ss:Data", ns) or tc.find("./Data")
                        r.append((d.text or "").strip() if d is not None else "")
                        span = int(tc.attrib.get("{urn:schemas-microsoft-com:office:spreadsheet}MergeAcross", 0) or 0)
                        for _ in range(span):
                            r.append(CONT)
                    rows.append(r)
                blocks.append(Block(name=f"Sheet '{wname}'", rows=rows, context=wname, group=wname))
            if blocks:
                return blocks
        except Exception:
            pass

    try:
        import xlrd
    except ImportError:
        raise TimetableError("Legacy .xls support requires 'xlrd'. Run: pip install xlrd")
    try:
        try:
            wb = xlrd.open_workbook(file_contents=data, formatting_info=True)
        except Exception:
            wb = xlrd.open_workbook(file_contents=data, formatting_info=False)
    except Exception:
        raise TimetableError("Could not open the .xls Excel file. Make sure it is a valid Excel workbook.")
    blocks = []
    for ws in wb.sheets():
        if ws.nrows > 400 or ws.ncols > 60:
            raise TimetableError(f"Sheet '{ws.name}' is too large to be a timetable.")
        rows = []
        for r in range(ws.nrows):
            row = []
            for c in range(ws.ncols):
                cell = ws.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt = xlrd.xldate_as_datetime(cell.value, wb.datemode)
                    row.append(dt.time())
                else:
                    row.append(cell.value)
            rows.append(row)
        for rlo, rhi, clo, chi in getattr(ws, "merged_cells", []):
            for c in range(clo + 1, chi):
                rows[rlo][c] = CONT
        top_ctx = "\n".join(" ".join(norm(c) for c in r if norm(c)) for r in rows[:10] if any(norm(c) for c in r))
        blocks.append(Block(name=f"Sheet '{ws.name}'", rows=rows, context=f"{ws.name}\n{top_ctx}".strip(), group=ws.name))
    return blocks


def _pdf_blocks(data: bytes) -> list[Block]:
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover
        raise TimetableError("PDF support is not installed. Run: pip install pdfplumber")
    blocks: list[Block] = []
    scanned_pages: list[int] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for n, page in enumerate(pdf.pages[:20], start=1):
                text = page.extract_text() or ""
                found_tables = page.find_tables() or []
                if found_tables:
                    prev_bottom = 0.0
                    for t_i, tbl in enumerate(found_tables, start=1):
                        raw_tbl = tbl.extract() or []
                        rows = [[CONT if c is None else c for c in row] for row in raw_tbl]
                        top_y = float(tbl.bbox[1]) if getattr(tbl, "bbox", None) else 0.0
                        bot_y = float(tbl.bbox[3]) if getattr(tbl, "bbox", None) else 0.0
                        above_crop = ""
                        if top_y > prev_bottom + 2:
                            try:
                                above_crop = page.crop((0, max(0.0, prev_bottom - 2), page.width, top_y + 2)).extract_text() or ""
                            except Exception:
                                above_crop = ""
                        prev_bottom = max(prev_bottom, bot_y)
                        local_ctx = above_crop.strip() or text[:600]
                        blocks.append(Block(
                            name=f"PDF page {n}" + (f" table {t_i}" if len(found_tables) > 1 else ""),
                            rows=rows, context=local_ctx[:700], group=f"page{n}",
                        ))
                elif text.strip():
                    # Borderless text PDF: reconstruct grid/list rows from word positions
                    words = [
                        {
                            "text": w["text"],
                            "left": int(round(w["x0"])),
                            "top": int(round(w["top"])),
                            "width": max(1, int(round(w["x1"] - w["x0"]))),
                            "height": max(8, int(round(w["bottom"] - w["top"]))),
                        }
                        for w in (page.extract_words() or [])
                    ]
                    rows, ctx = _words_to_grid_rows(words)
                    if rows:
                        blocks.append(Block(name=f"PDF page {n}", rows=rows, context=(text[:400] + "\n" + ctx).strip(), group=f"page{n}"))
                else:
                    scanned_pages.append(n)
    except TimetableError:
        raise
    except Exception:
        raise TimetableError("Could not read the PDF file.")

    if scanned_pages:
        try:
            import pypdfium2 as pdfium
        except ImportError:
            if not blocks:
                raise TimetableError("This PDF appears to be scanned and pypdfium2 is not installed for OCR.")
            pdfium = None
        if pdfium is not None:
            pdf_doc = pdfium.PdfDocument(data)
            try:
                for pno in scanned_pages[:10]:
                    page = pdf_doc[pno - 1]
                    bmp = page.render(scale=220 / 72)
                    img = bmp.to_pil()
                    try:
                        blocks.extend(_ocr_image_to_blocks(img, f"Scanned PDF page {pno}", f"page{pno}"))
                    except TimetableError:
                        if not blocks:
                            raise
            finally:
                pdf_doc.close()

    if not blocks:
        raise TimetableError("No readable timetable table was found in the PDF.")
    return blocks


def _image_blocks(data: bytes, filename: str) -> list[Block]:
    try:
        from PIL import Image
    except ImportError:
        raise TimetableError("Image support (Pillow) is not installed.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise TimetableError("Could not open the image file. Make sure it is a valid JPG or PNG.")
    return _ocr_image_to_blocks(img, f"Image '{filename or 'upload'}'", "ocr")


def _csv_blocks(data: bytes) -> list[Block]:
    text = ""
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        raise TimetableError("The CSV file is empty.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [Block(name="CSV file", rows=list(csv.reader(io.StringIO(text), dialect)))]


def read_blocks(filename: str, data: bytes) -> tuple[str, list[Block]]:
    if not data:
        raise TimetableError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise TimetableError("The file is larger than 8 MB.")
    name = (filename or "").lower()
    if data[:5] == b"%PDF-":
        return "pdf", _pdf_blocks(data)
    if data[:2] == b"PK":
        return "xlsx", _excel_blocks(data)
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or name.endswith(".xls"):
        return "xls", _xls_blocks(data)
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or name.endswith((".jpg", ".jpeg", ".png")):
        ftype = "png" if (data[:8] == b"\x89PNG\r\n\x1a\n" or name.endswith(".png")) else "jpg"
        return ftype, _image_blocks(data, filename)
    if name.endswith((".csv", ".txt")):
        return "csv", _csv_blocks(data)
    raise TimetableError("Unsupported format. Upload the timetable as Excel (.xlsx, .xls), CSV, PDF, JPG or PNG.")


# ---------------------------------------------------------------- recognising subjects and teachers
_TITLES = re.compile(r"\b(DR|PROF|PROFESSOR|MR|MRS|MS|MISS|SMT|SRI|SHRI|ASST|ASSOC)\b\.?", re.I)


def _strip_titles(text: str) -> str:
    """'Dr. Meena S' -> 'Meena S', but 'MS' alone stays 'MS' (it may be initials, not the title Ms)."""
    words = norm(text).split()
    while len(words) > 1 and _TITLES.fullmatch(words[0]):
        words = words[1:]
    return " ".join(words)


def _initials(full_name: str) -> str:
    words = [w for w in re.split(r"[\s.]+", _strip_titles(full_name)) if w]
    return "".join(w[0] for w in words).upper()


def _match_single_teacher_candidate(t: str, teachers: list):
    tk = key(t)
    if not tk:
        return None, 0.0, None, False, []

    # 1. Exact username / faculty ID
    by_user = [u for u in teachers if key(u.username) == tk]
    if len(by_user) == 1:
        return by_user[0], 1.0, None, False, [{"id": by_user[0].id, "name": by_user[0].full_name, "score": 1.0}]

    # 2. Exact full name
    by_exact = [u for u in teachers if key(u.full_name) == tk]
    if len(by_exact) == 1:
        return by_exact[0], 0.98, None, False, [{"id": by_exact[0].id, "name": by_exact[0].full_name, "score": 0.98}]

    # 3. Multi-word token/prefix matching ('Swathi S' -> 'SWATHI SURESH', 'Swathi' -> 'SWATHI SURESH', 'Mahadev P')
    words = [key(w) for w in re.split(r"[\s.]+", t) if key(w)]
    if words:
        word_hits = []
        for u in teachers:
            u_words = [key(w) for w in re.split(r"[\s.]+", _strip_titles(u.full_name)) if key(w)]
            if not u_words:
                continue
            if len(words) == 1 and len(words[0]) >= 4:
                if (u_words[0] == words[0] or u_words[0].startswith(words[0])
                        or (len(u_words[0]) >= 5 and words[0].startswith(u_words[0]))
                        or key(u.username) == words[0]):
                    word_hits.append(u)
            elif len(words) >= 2 and len(words[0]) >= 3:
                first_ok = (u_words[0].startswith(words[0])
                            or (len(u_words[0]) >= 5 and words[0].startswith(u_words[0])))
                if first_ok and all(
                    any(uw.startswith(pw) or (len(uw) >= 4 and pw.startswith(uw)) for uw in u_words[1:])
                    for pw in words[1:] if len(pw) >= 2 or pw in u_words[1:]
                ):
                    word_hits.append(u)
        if len(word_hits) == 1:
            return word_hits[0], 0.93, None, False, [{"id": word_hits[0].id, "name": word_hits[0].full_name, "score": 0.93}]
        if len(word_hits) > 1:
            sugg = [{"id": u.id, "name": u.full_name, "score": 0.74} for u in word_hits[:4]]
            return None, 0.74, f"'{t}' matches more than one teacher", True, sugg

    # 4. Substring (>= 4 chars)
    by_name = [u for u in teachers if len(tk) >= 4 and (tk in key(u.full_name) or key(u.full_name) in tk)]
    if len(by_name) == 1:
        return by_name[0], 0.91, None, False, [{"id": by_name[0].id, "name": by_name[0].full_name, "score": 0.91}]
    if len(by_name) > 1:
        sugg = [{"id": u.id, "name": u.full_name, "score": 0.72} for u in by_name[:4]]
        return None, 0.72, f"'{t}' matches more than one teacher", True, sugg

    # 5. Initials (e.g. RK -> Ravi Kumar, SS -> Swathi Suresh)
    if 2 <= len(tk) <= 4 and tk.isalpha():
        exact_init = [u for u in teachers if _initials(u.full_name) == tk]
        by_init = exact_init if exact_init else [u for u in teachers if key(u.username).startswith(tk)]
        if len(by_init) == 1:
            return by_init[0], 0.88, None, False, [{"id": by_init[0].id, "name": by_init[0].full_name, "score": 0.88}]
        if len(by_init) > 1:
            sugg = [{"id": u.id, "name": u.full_name, "score": 0.70} for u in by_init[:4]]
            return None, 0.70, f"Initials '{t}' match more than one faculty member", True, sugg

    # 6. Fuzzy similarity (recovers minor OCR typos)
    scored = []
    for u in teachers:
        ratio = max(
            difflib.SequenceMatcher(None, tk, key(u.full_name)).ratio(),
            difflib.SequenceMatcher(None, tk, key(u.username)).ratio(),
        )
        scored.append((ratio, u))
    scored.sort(key=lambda x: x[0], reverse=True)
    sugg = [{"id": u.id, "name": u.full_name, "score": round(r, 2)} for r, u in scored[:3] if r >= 0.45]
    if scored and scored[0][0] >= 0.82 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.08):
        best_r, best_u = scored[0]
        return best_u, round(best_r, 2), None, best_r < 0.86, sugg
    if scored and scored[0][0] >= 0.68:
        best_r, best_u = scored[0]
        return best_u, round(best_r, 2), f"Low-confidence teacher match '{t}' -> {best_u.full_name} ({int(best_r*100)}%)", True, sugg
    return None, 0.0, f"Teacher '{t}' not found among faculty accounts", True, sugg


def match_teacher(text: str, teachers: list) -> tuple[object | None, float, str | None, bool, list[dict]]:
    """Smart teacher matcher -> (teacher, confidence, problem, uncertain, suggestions)."""
    raw = norm(text)
    if not raw:
        return None, 0.0, None, False, []

    candidates = []
    cleaned_whole = _strip_titles(raw.strip(" ()[]-/:,")).strip(" ()[]-/:,")
    if cleaned_whole:
        candidates.append(cleaned_whole)
    for grp in re.findall(r"[\(\[]([^\)\]]+)[\)\]]", raw):
        g = _strip_titles(grp.strip(" ()[]-/:,")).strip(" ()[]-/:,")
        if g and g not in candidates:
            candidates.append(g)
    for part in re.split(r"[/|,\-;]+", raw):
        p = _strip_titles(part.strip(" ()[]-/:,")).strip(" ()[]-/:,")
        if p and p not in candidates:
            candidates.append(p)

    best_fail = (None, 0.0, None, False, [])
    for idx, cand in enumerate(candidates):
        res = _match_single_teacher_candidate(cand, teachers)
        if res[0] is not None and not res[3]:
            return res
        if res[0] is not None and best_fail[0] is None:
            best_fail = res
        elif idx == 0 or (len(res[4]) > len(best_fail[4]) and best_fail[0] is None):
            best_fail = res
    return best_fail


def resolve_teacher(text: str, teachers: list) -> tuple[object | None, str | None]:
    """-> (teacher, problem). Backward-compatible wrapper around match_teacher."""
    t, _, prob, uncertain, _ = match_teacher(text, teachers)
    if t is not None and uncertain:
        return None, prob
    return t, prob


def _acronym(name: str) -> str:
    small = {"AND", "OF", "THE", "FOR", "IN", "TO", "WITH", "LAB", "LABORATORY", "PRACTICAL"}
    return "".join(w[0] for w in re.split(r"[\s&/-]+", name.upper()) if w and w not in small)


def _expand_subject_phrases(text: str) -> list[str]:
    """Generate normalized candidate strings expanding academic abbreviations (ML -> MACHINE LEARNING)."""
    u = norm(text).upper()
    has_lab = any(re.search(rf"\b{w}\b", u) for w in _LAB_WORDS)
    tokens = [tok for tok in re.split(r"[\s(/\-:,]+", u) if tok]
    expansions = [u]
    for tok in tokens:
        tk = key(tok)
        if tk in SUBJECT_SYNONYMS:
            for phrase in SUBJECT_SYNONYMS[tk]:
                expansions.append(f"{phrase} LABORATORY" if has_lab else phrase)
                expansions.append(phrase)
    return list(dict.fromkeys(expansions))


def _tfidf_similarity(query: str, names: list[str]) -> list[float]:
    if not names or not query:
        return [0.0] * len(names)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        mat = vec.fit_transform([query.lower()] + [n.lower() for n in names])
        sims = cosine_similarity(mat[0:1], mat[1:])[0]
        return [float(s) for s in sims]
    except Exception:
        return [difflib.SequenceMatcher(None, query.lower(), n.lower()).ratio() for n in names]


def _strip_subject_noise(rest: str, subject) -> str:
    """Remove matched subject name or short synonym from leftover text so teacher extraction stays clean."""
    out = rest
    if subject and norm(subject.name):
        out = re.sub(re.escape(subject.name), " ", out, flags=re.I)
        sk = key(subject.name)
        for abbr, phrases in SUBJECT_SYNONYMS.items():
            if sk == abbr or any(key(p) == sk for p in phrases):
                out = re.sub(rf"\b{re.escape(abbr)}\b", " ", out, flags=re.I)
                for p in phrases:
                    out = re.sub(rf"\b{re.escape(p)}\b", " ", out, flags=re.I)
    return norm(out)


def match_subject(text: str, catalog: Catalog, semester: int | None) -> tuple[object | None, str, float, str, bool, list[dict]]:
    """Smart subject matcher. Matches DB subject codes FIRST before fuzzy/synonym matching.
    -> (subject, leftover_text, confidence, reason, uncertain, suggestions)
    """
    t = norm(text)
    if not t:
        return None, "", 0.0, "empty", True, []

    by_code = {key(s.code): s for s in catalog.subjects}
    # 1. Exact subject code anywhere in tokens (supports 'BCS701', 'BCS-701', '21CSL57' across ALL semesters)
    for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{2,14}", t):
        s = by_code.get(key(tok))
        if s:
            rest = _strip_subject_noise(re.sub(re.escape(tok), " ", t, count=1, flags=re.I), s)
            return s, rest, 1.0, "subject_code", False, [{"id": s.id, "code": s.code, "name": s.name, "score": 1.0}]

    # Near-exact OCR code recovery (e.g. 2ICS51 -> 21CS51 or BC5701 -> BCS701)
    for tok in re.findall(r"[A-Za-z0-9]{5,12}", t):
        tu = key(tok)
        best_code = max(
            ((difflib.SequenceMatcher(None, tu, c_key).ratio(), s) for c_key, s in by_code.items()),
            key=lambda x: x[0],
            default=(0.0, None),
        )
        if best_code[1] and best_code[0] >= 0.85:
            s = best_code[1]
            rest = _strip_subject_noise(re.sub(re.escape(tok), " ", t, count=1, flags=re.I), s)
            return s, rest, round(best_code[0], 2), "code_ocr_fuzzy", True, [
                {"id": s.id, "code": s.code, "name": s.name, "score": round(best_code[0], 2)}
            ]

    sem_pool = [s for s in catalog.subjects if semester is None or s.semester == semester]
    search_pool = sem_pool if sem_pool else list(catalog.subjects)
    tk = key(t)
    t_has_lab = any(re.search(rf"\b{w}\b", t.upper()) for w in _LAB_WORDS)

    # 2. Exact full name contained in cell (avoid tiny dummy names like 'aa' matching 'Big Data Analytics')
    for s in search_pool:
        sk = key(s.name)
        if sk and (tk == sk or (len(sk) >= 4 and sk in tk)):
            rest = norm(re.sub(re.escape(s.name), " ", t, flags=re.I))
            return s, rest, 0.97, "exact_name", False, [{"id": s.id, "code": s.code, "name": s.name, "score": 0.97}]

    # 3. Bidirectional acronym & synonym expansion
    first = key(re.split(r"[\s(/\-]+", t)[0]) if t else ""
    acr = [s for s in search_pool if _acronym(s.name) == first]
    if first and len(acr) == 1:
        s = acr[0]
        rest = norm(t[len(re.split(r"[\s(/\-]+", t)[0]):])
        return s, rest, 0.91, "acronym", False, [{"id": s.id, "code": s.code, "name": s.name, "score": 0.91}]

    expanded_queries = _expand_subject_phrases(t)
    alias_hits = []
    for s in catalog.subjects:
        sk = key(s.name)
        s_is_lab = any(w in s.name.upper() for w in _LAB_WORDS) or "L" in re.sub(r"[^A-Z]", "", s.code.upper())[-2:]
        subj_forms = {sk}
        for abbr, phrases in SUBJECT_SYNONYMS.items():
            if sk == abbr or any(key(p) == sk for p in phrases):
                subj_forms.add(abbr)
                subj_forms.update(key(p) for p in phrases)
        matched_form = exact_form = False
        for eq in expanded_queries:
            ek = key(eq)
            if not ek:
                continue
            for sf in subj_forms:
                if sf and (ek == sf or (len(ek) >= 4 and len(sf) >= 4 and (ek in sf or sf in ek))):
                    matched_form = True
                    if ek == sf:
                        exact_form = True
                    break
            if matched_form:
                break
        if matched_form:
            base = 0.91 if (semester is None or s.semester == semester) else 0.72
            if exact_form:
                base += 0.04
            base += 0.04 if t_has_lab == s_is_lab else -0.09
            alias_hits.append((min(0.96, max(0.5, base)), s))
    if alias_hits:
        alias_hits.sort(key=lambda x: x[0], reverse=True)
        top_score, top_s = alias_hits[0]
        ambiguous = len(alias_hits) > 1 and abs(alias_hits[0][0] - alias_hits[1][0]) < 0.05
        uncertain = ambiguous or top_score < 0.80
        sugg = [{"id": s.id, "code": s.code, "name": s.name, "score": round(sc, 2)} for sc, s in alias_hits[:3]]
        rest = _strip_subject_noise(t, top_s)
        return top_s, rest, round(top_score, 2), "keyword_synonym", uncertain, sugg

    # 4. TF-IDF + SequenceMatcher fuzzy similarity against search_pool
    if not catalog.subjects:
        return None, t, 0.0, "no_catalog", True, []
    names = [s.name for s in catalog.subjects]
    best_scores = [0.0] * len(catalog.subjects)
    for eq in expanded_queries[:3]:
        tf_scores = _tfidf_similarity(eq, names)
        for i, s in enumerate(catalog.subjects):
            seq_r = difflib.SequenceMatcher(None, eq.upper(), s.name.upper()).ratio()
            sc = 0.6 * tf_scores[i] + 0.4 * seq_r
            if semester is not None and s.semester == semester:
                sc += 0.05
            s_is_lab = any(w in s.name.upper() for w in _LAB_WORDS)
            if t_has_lab and not s_is_lab:
                sc -= 0.12
            best_scores[i] = max(best_scores[i], min(0.92, sc))

    ranked = sorted(zip(best_scores, catalog.subjects), key=lambda x: x[0], reverse=True)
    sugg = [{"id": s.id, "code": s.code, "name": s.name, "score": round(max(0.0, sc), 2)} for sc, s in ranked[:3] if sc >= 0.35]
    if ranked and ranked[0][0] >= 0.60:
        top_sc, top_s = ranked[0]
        margin = top_sc - (ranked[1][0] if len(ranked) > 1 else 0.0)
        uncertain = top_sc < 0.82 or margin < 0.07 or (semester is not None and top_s.semester != semester)
        return top_s, "", round(top_sc, 2), "fuzzy_similarity", uncertain, sugg

    return None, t, 0.0, "not_found", True, sugg


def resolve_subject(text: str, catalog: Catalog, semester: int | None) -> tuple[object | None, str]:
    """-> (subject, leftover text). Preserves exact behavior for unambiguous matches."""
    s, rest, conf, _, uncertain, _ = match_subject(text, catalog, semester)
    if s is None or (uncertain and conf < 0.80):
        return None, text if s is None else rest
    return s, rest


# ---------------------------------------------------------------- block splitting & table parsers
def _header_row(rows: list, start_idx: int = 0) -> tuple[int, dict] | None:
    limit = min(len(rows), start_idx + 25)
    for i in range(start_idx, limit):
        row = rows[i]
        times = {}
        for j, c in enumerate(row):
            rng = parse_time_range(c)
            if rng:
                times[j] = rng
        if len(times) >= 2:
            return i, times
    return None


def _split_stacked_blocks(block: Block) -> list[Block]:
    """Split sheets/PDF pages that contain multiple vertically stacked timetables, giving each its own local heading."""
    headers = []
    i = 0
    while i < len(block.rows):
        hdr = _header_row(block.rows, start_idx=i)
        if hdr is None:
            break
        headers.append(hdr[0])
        i = hdr[0] + 2
    if len(headers) <= 1:
        return [block]
    cuts = [0]
    for k in range(1, len(headers)):
        prev_hdr, h_idx = headers[k - 1], headers[k]
        last_day = prev_hdr
        for r_idx in range(prev_hdr + 1, h_idx):
            first_cell = next((c for c in block.rows[r_idx][:2] if norm(c)), "")
            if parse_day(first_cell) is not None:
                last_day = r_idx
        cuts.append(max(last_day + 1, h_idx - 6))
    cuts.append(len(block.rows))

    sub_blocks: list[Block] = []
    for k, h_idx in enumerate(headers):
        prev_cut, next_cut = cuts[k], cuts[k + 1]
        sub_rows = block.rows[prev_cut:next_cut]
        local_lines = "\n".join(" ".join(norm(c) for c in r if norm(c)) for r in block.rows[prev_cut:h_idx] if any(norm(c) for c in r))
        sub_ctx = local_lines.strip() if k > 0 else f"{local_lines}\n{block.context}".strip()
        sub_blocks.append(Block(
            name=f"{block.name} (part {k + 1})",
            rows=sub_rows,
            context=sub_ctx[:700],
            group=block.group or block.name,
            source_kind=block.source_kind,
        ))
    return sub_blocks


_LIST_ALIASES = {
    "day": {"day", "weekday", "dayname", "days"},
    "time": {"time", "timing", "periodtime", "slot", "timings", "period"},
    "start": {"start", "from", "starttime", "begins", "startat"},
    "end": {"end", "to", "endtime", "ends", "endat"},
    "semester": {"semester", "sem", "term"},
    "section": {"section", "sec", "division", "div"},
    "department": {"department", "dept", "branch", "program"},
    "subject": {"subject", "subjectcode", "course", "coursecode", "code", "subjectname", "coursename", "paper"},
    "subject_name": {"subjecttitle", "coursetitle", "subjectfullname"},
    "teacher": {"teacher", "faculty", "staff", "facultyname", "teachername", "handledby", "facultyinitials", "facultyid", "lecturer", "instructor"},
    "room": {"room", "venue", "classroom", "hall", "roomno", "lab", "location"},
    "type": {"type", "sessiontype", "category", "mode"},
}


def _list_header(rows: list) -> tuple[int, dict] | None:
    for i, row in enumerate(rows[:15]):
        cols = {}
        for j, c in enumerate(row):
            k = re.sub(r"[^a-z0-9]", "", norm(c).lower())
            for f, names in _LIST_ALIASES.items():
                if k in names and f not in cols:
                    cols[f] = j
        if "day" in cols and "subject" in cols and ("time" in cols or "start" in cols):
            return i, cols
    return None


def _class_type_for(cell_text: str, subject, room: str | None, start: time, end: time, course_type: str = "") -> str:
    ct = (course_type or "").upper()
    combined = f"{cell_text} {room or ''} {subject.name if subject else ''} {subject.code if subject else ''}".upper()
    if "PROJ" in ct or re.search(r"\b(PRJ|PROJECT)\b", combined):
        return "project"
    duration = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    if any(re.search(rf"\b{w}\b", combined) for w in _LAB_WORDS):
        return "lab"
    is_theory_course = ct in ("PCC", "PEC", "OEC")
    is_training = any(w in combined for w in ("PLACEMENT", "RESUME", "PROGRAMMING LANGUAGES", "LANGUAGES", "TRAINING", "SEMINAR"))
    if duration >= 95 and not is_theory_course and not is_training:
        return "lab"
    return "theory"


def _is_lab_slot(cell_text: str, subject, room: str | None, start: time, end: time) -> str:
    ctype = _class_type_for(cell_text, subject, room, start, end)
    return "lab" if ctype == "lab" else ctype


def _parse_rich_legend(rows: list, catalog: Catalog, skip_rows: set[int]) -> dict:
    """Parse legend tables like:
    'Subject Code | Course | Subject | Initials | Faculty Name | Initials | Credits'
    Returns {'by_subj_id': {sid: teacher}, 'by_abbr': {abbr_key: entry}, 'by_init': {init_key: entry}}.
    """
    by_code = {key(s.code): s for s in catalog.subjects}
    by_subj_id: dict[int, object] = {}
    by_abbr: dict[str, dict] = {}
    by_init: dict[str, dict] = {}

    legend_hdr = None
    for i, r in enumerate(rows):
        if i in skip_rows:
            continue
        joined = " ".join(norm(c).upper() for c in r if norm(c))
        if ("SUBJECT CODE" in joined or "COURSE" in joined) and ("FACULTY" in joined or "INITIAL" in joined):
            legend_hdr = i
            break

    if legend_hdr is not None:
        hdr_row = rows[legend_hdr]
        col_code = col_course = col_subj = col_fac = None
        init_cols = []
        for j, c in enumerate(hdr_row):
            u = norm(c).upper()
            if "CODE" in u:
                col_code = j
            elif "COURSE" in u:
                col_course = j
            elif "SUBJECT" in u and col_subj is None:
                col_subj = j
            elif "FACULTY" in u:
                col_fac = j
            elif "INITIAL" in u:
                init_cols.append(j)
        col_subj_init = init_cols[0] if init_cols else None
        col_fac_init = init_cols[-1] if len(init_cols) >= 2 else (init_cols[0] if init_cols and col_fac is not None else None)

        for r in rows[legend_hdr + 1:]:
            cells = [norm(c) for c in r]
            if not any(cells):
                continue
            # Stop if signature / HoD row reached
            line_u = " ".join(cells).upper()
            if any(w in line_u for w in ("HOD", "PRINCIPAL", "DEAN")) and not any(by_code.get(key(c)) for c in cells):
                continue
            code = norm(r[col_code]) if col_code is not None and col_code < len(r) else ""
            course_type = norm(r[col_course]) if col_course is not None and col_course < len(r) else ""
            subj_name = norm(r[col_subj]) if col_subj is not None and col_subj < len(r) else ""
            abbr = norm(r[col_subj_init]) if col_subj_init is not None and col_subj_init < len(r) else ""
            fac_name = norm(r[col_fac]) if col_fac is not None and col_fac < len(r) else ""
            fac_inits = norm(r[col_fac_init]) if col_fac_init is not None and col_fac_init < len(r) else ""

            db_subj = by_code.get(key(code)) if code else None
            if db_subj is None and not code and (subj_name or abbr):
                db_subj, _, _, _, _, _ = match_subject(subj_name or abbr, catalog, None)
            db_teacher = None
            if fac_name and "," not in fac_name:
                db_teacher, _ = resolve_teacher(fac_name, catalog.teachers)
            if db_subj and db_teacher:
                by_subj_id[db_subj.id] = db_teacher

            entry = {
                "code": code.upper() or (db_subj.code if db_subj else (abbr.upper() if abbr else "")),
                "course_type": course_type.upper() or ("TRAINING" if "PLACEMENT" in subj_name.upper() or "TRAINING" in subj_name.upper() else ""),
                "name": subj_name or (db_subj.name if db_subj else ""),
                "abbr": abbr,
                "faculty_name": fac_name,
                "faculty_initials": fac_inits,
                "subject": db_subj,
                "teacher": db_teacher,
            }
            if abbr:
                by_abbr[key(abbr)] = entry
                if db_subj:
                    by_abbr[key(abbr + "LAB")] = entry
            if code:
                by_abbr[key(code)] = entry
            if subj_name:
                by_abbr.setdefault(key(subj_name), entry)

            # Map comma-separated initials ('PKP,HBK,KVS') individually too
            fac_parts = [norm(x) for x in fac_name.split(",") if norm(x)]
            init_parts = [norm(x) for x in fac_inits.split(",") if norm(x)]
            for idx_i, ini in enumerate(init_parts):
                fn = fac_parts[idx_i] if idx_i < len(fac_parts) else (fac_parts[0] if len(fac_parts) == 1 else "")
                dt = None
                if fn:
                    dt, _ = resolve_teacher(fn, catalog.teachers)
                    if dt is None:
                        dt, _, _, _, _ = match_teacher(fn, catalog.teachers)
                by_init[key(ini)] = {"teacher": dt or db_teacher, "faculty_name": fn or fac_name, "initials": ini}

    # Also keep classic unstructured legend detection
    for i, row in enumerate(rows):
        if i in skip_rows or i == legend_hdr:
            continue
        cells = [norm(c) for c in row if norm(c)]
        subj = next((by_code[key(c)] for c in cells if key(c) in by_code), None)
        if not subj:
            joined = " ".join(cells)
            subj = next((by_code[tok.upper()] for tok in re.findall(r"[A-Za-z0-9]{4,12}", joined) if tok.upper() in by_code), None)
        if not subj:
            continue
        for c in cells:
            if key(c) == key(subj.code) or key(c) == key(subj.name):
                continue
            teacher, _, _, unc, _ = match_teacher(c, catalog.teachers)
            if teacher and not unc:
                by_subj_id.setdefault(subj.id, teacher)
                break

    return {"by_subj_id": by_subj_id, "by_abbr": by_abbr, "by_init": by_init}


def _detect_break_columns(rows: list, day_rows: list[tuple[int, int]], time_cols: list[int], times: dict) -> tuple[set[int], list[dict]]:
    """Detect vertical Tea Break / Lunch Break columns (e.g. T-E-A-B-R-E-A-K stacked down Mon-Fri)."""
    break_cols: set[int] = set()
    breaks_meta: list[dict] = []
    break_signatures = {
        "TEABREAK": ("Tea Break", "tea_break"),
        "SHORTBREAK": ("Short Break", "tea_break"),
        "COFFEEBREAK": ("Tea Break", "tea_break"),
        "LUNCHBREAK": ("Lunch Break", "lunch_break"),
        "LUNCH": ("Lunch Break", "lunch_break"),
        "BREAK": ("Break", "break"),
        "RECESS": ("Recess", "break"),
        "TEA": ("Tea Break", "tea_break"),
    }
    for col in time_cols:
        col_vals = [norm(rows[i][col]) if col < len(rows[i]) else "" for i, _ in day_rows]
        joined = "".join(re.sub(r"[^A-Z]", "", v.upper()) for v in col_vals)
        matched = None
        for sig, meta in break_signatures.items():
            if joined == sig or (len(sig) >= 5 and sig in joined and max((len(re.sub(r"[^A-Z]", "", v.upper())) for v in col_vals), default=0) <= 5):
                matched = meta
                break
        if matched is None and col_vals and all((not v or key(v) in BREAK_WORDS) for v in col_vals) and any(v for v in col_vals):
            first_v = next(v for v in col_vals if v)
            matched = ("Lunch Break", "lunch_break") if "LUNCH" in first_v.upper() else ("Tea Break", "tea_break")
        if matched:
            break_cols.add(col)
            st, et = times[col]
            breaks_meta.append({
                "start_time": st.strftime("%H:%M"),
                "end_time": et.strftime("%H:%M"),
                "label": matched[0],
                "kind": matched[1],
            })
    return break_cols, breaks_meta


def _confidence_label(conf: float, uncertain: bool, has_subject: bool) -> str:
    if not has_subject:
        return "missing"
    if uncertain or conf < 0.80:
        return "uncertain"
    return "high"


def _period(
    block, weekday, start, end, cell_text, catalog, sem, sec, legend,
    room=None, teacher_text=None, department=None, semester_hint=None, session_type_hint=None,
    rich_legend=None,
):
    sem_for_lookup = sem or semester_hint
    rich = rich_legend or {"by_subj_id": legend or {}, "by_abbr": {}, "by_init": {}}
    by_abbr = rich.get("by_abbr", {})
    by_init = rich.get("by_init", {})

    # 1. Check rich legend abbreviation first (e.g. 'IoT SWS', 'PC LAB MM', 'PRJ-PH II HBK', 'BDA MS')
    tokens = [norm(tok) for tok in re.split(r"[\s/\n]+", cell_text) if norm(tok)]
    cell_no_lab = norm(re.sub(r"\b(LAB|LABORATORY|PRACTICAL)\b", " ", cell_text, flags=re.I))
    legend_entry = None
    leftover_for_teacher = cell_text
    # Try matching cell_no_lab, whole cell, first 2 tokens ('PRJ-PH II'), or first token ('IoT', 'PC', 'CNS')
    for probe, cut_len in (
        (cell_no_lab, len(cell_no_lab)),
        (" ".join(tokens[:2]), len(" ".join(tokens[:2]))) if len(tokens) >= 2 else ("", 0),
        (tokens[0], len(tokens[0])) if tokens else ("", 0),
    ):
        pk = key(probe)
        if pk and pk in by_abbr:
            legend_entry = by_abbr[pk]
            # Remove abbreviation token from remainder cleanly so faculty initials ('SWS', 'MYN', 'HBK') remain
            leftover_for_teacher = norm(re.sub(re.escape(probe), " ", cell_no_lab, count=1, flags=re.I))
            break
    if legend_entry is None and "PTT" in by_abbr and any(w in cell_text.upper() for w in ("RESUME BUILDING", "PROGRAMMING LANGUAGES", "PLACEMENT")):
        legend_entry = by_abbr["PTT"]
        leftover_for_teacher = cell_text

    if legend_entry and legend_entry.get("subject"):
        subject = legend_entry["subject"]
        rest = leftover_for_teacher
        subj_conf, subj_reason, subj_uncertain = 0.99, "legend_match", False
        subj_sugg = [{"id": subject.id, "code": subject.code, "name": subject.name, "score": 0.99}]
    elif legend_entry is not None:
        subject, rest, subj_conf, subj_reason, subj_uncertain, subj_sugg = None, leftover_for_teacher, 0.0, "legend_unregistered", True, []
    else:
        subject, rest, subj_conf, subj_reason, subj_uncertain, subj_sugg = match_subject(cell_text, catalog, sem_for_lookup)
        if subject:
            leftover_for_teacher = rest

    course_type = legend_entry.get("course_type", "") if legend_entry else ""
    ctype = _class_type_for(cell_text, subject, room, start, end, course_type=course_type)
    is_training = any(w in cell_text.upper() for w in ("PLACEMENT", "RESUME", "PROGRAMMING LANGUAGES", "LANGUAGES", "TRAINING", "SEMINAR"))
    is_theory_course = course_type in ("PCC", "PEC", "OEC") and not any(re.search(rf"\b{w}\b", cell_text.upper()) for w in _LAB_WORDS)
    if session_type_hint == "lab" and ctype == "theory" and not is_training and not is_theory_course:
        ctype = "lab"

    topic_label = None
    if course_type == "TRAINING" or (legend_entry and (legend_entry.get("code") == "PTT" or legend_entry.get("abbr") == "PTT")):
        # Strip trailing faculty initials ('RESUME BUILDING PKP' -> 'Resume Building')
        clean_title = norm(cell_text)
        for ini in re.split(r"[\s,/]+", legend_entry.get("faculty_initials") or ""):
            if ini:
                clean_title = norm(re.sub(rf"\b{re.escape(ini)}\b", " ", clean_title, flags=re.I))
        if clean_title:
            topic_label = clean_title.title() if clean_title.isupper() else clean_title

    p = {
        "source": f"{block.name}, {DAY_NAMES[weekday]} {start.strftime('%H:%M')}",
        "cell": cell_text,
        "weekday": weekday,
        "start_time": start.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "department": department,
        "semester": sem,
        "section": sec,
        "subject_id": None,
        "subject_code": legend_entry["code"] if legend_entry and legend_entry.get("code") else None,
        "subject_name": legend_entry["name"] if legend_entry and legend_entry.get("name") else None,
        "teacher_id": None,
        "teacher_name": legend_entry["faculty_name"] if legend_entry and legend_entry.get("faculty_name") else None,
        "teacher_label": None,
        "topic_label": topic_label,
        "teacher_source": None,
        "room": room,
        "session_type": ctype,
        "class_type": ctype,
        "legend_subject_code": legend_entry.get("code") if legend_entry else None,
        "legend_subject_name": legend_entry.get("name") if legend_entry else None,
        "legend_faculty_name": legend_entry.get("faculty_name") if legend_entry else None,
        "legend_faculty_initials": legend_entry.get("faculty_initials") if legend_entry else None,
        "confidence": subj_conf,
        "confidence_label": _confidence_label(subj_conf, subj_uncertain, subject is not None),
        "match_reason": subj_reason,
        "uncertain": False,
        "duplicate": False,
        "conflict": False,
        "subject_suggestions": subj_sugg,
        "teacher_suggestions": [],
        "teacher_confidence": 0.0,
        "errors": [],
        "warnings": [],
    }
    if subject is None:
        t_txt = norm(teacher_text if teacher_text is not None else leftover_for_teacher)
        for tok in re.split(r"[\s,/()\[\]\-]+", t_txt):
            tk = key(tok)
            if tk and tk in by_init:
                info_i = by_init[tk]
                t_obj = info_i.get("teacher")
                if t_obj:
                    p.update(teacher_id=t_obj.id, teacher_name=t_obj.full_name, teacher_label=t_obj.full_name, teacher_source="legend initials", teacher_confidence=0.95)
                elif info_i.get("faculty_name"):
                    p.update(teacher_name=info_i["faculty_name"], teacher_label=info_i["faculty_name"], teacher_source="legend initials")
                break
        if not p["teacher_label"] and p["teacher_name"]:
            p["teacher_label"] = p["teacher_name"]
        if legend_entry and (legend_entry.get("code") or legend_entry.get("name")):
            lbl = f"{legend_entry.get('code') or legend_entry.get('abbr')} – {legend_entry.get('name')}"
            p["errors"].append(f"Subject '{lbl}' is listed in the timetable legend but not registered in Subjects DB yet. Add it to Subjects or map inline.")
        else:
            p["errors"].append(f"Subject '{cell_text}' not found in Subjects DB. Pick an existing subject or create it.")
        p["uncertain"] = True
        return p

    p.update(subject_id=subject.id, subject_code=subject.code, subject_name=subject.name)
    if department and subject.department and department != subject.department:
        p["warnings"].append(f"Header department '{department}' differs from DB subject department '{subject.department}'. Using '{subject.department}'.")
        p["department"] = subject.department
    else:
        p["department"] = department or subject.department

    # Database subject semester validation: never leave a matched DB subject stuck on Semester 1
    if p["semester"] is None:
        p["semester"] = subject.semester
    elif p["semester"] != subject.semester:
        detected = p["semester"]
        p["semester"] = subject.semester
        if subj_reason in ("subject_code", "legend_match") or not subj_uncertain:
            p["uncertain"] = True
            p["confidence_label"] = "uncertain"
            p["warnings"].append(
                f"Header indicated Sem {detected}, but DB subject {subject.code} belongs to Sem {subject.semester}. Auto-assigned Sem {subject.semester} from database — please review."
            )
    if subj_uncertain:
        p["uncertain"] = True
        p["warnings"].append(f"Uncertain subject match '{cell_text}' -> {subject.code} {subject.name} ({int(subj_conf * 100)}%). Confirm before importing.")

    # Extract optional classroom code embedded in cell if room wasn't given
    if not p["room"]:
        rm = re.search(r"\b((?:LH|CR|RM|CS|LAB|ROOM)[\s\-]*\d+[A-Z0-9]*)\b", rest or cell_text, re.I)
        if rm and rm.group(1).upper() != subject.code.upper():
            p["room"] = re.sub(r"\s*[-–]\s*", "-", norm(rm.group(1)).upper())
            rest = norm(re.sub(re.escape(rm.group(1)), " ", rest, flags=re.I))

    # Teacher resolution: 1) legend initials token in cell, 2) direct teacher matcher, 3) legend faculty map, 4) DB assignment
    text = teacher_text if teacher_text is not None else leftover_for_teacher
    teacher = None
    t_conf, problem, t_uncertain, t_sugg = 0.0, None, False, []
    for tok in re.split(r"[\s,/()\[\]\-]+", norm(text)):
        tk = key(tok)
        if tk and tk in by_init and by_init[tk].get("teacher"):
            teacher = by_init[tk]["teacher"]
            t_conf, p["teacher_source"] = 0.96, "legend initials"
            break
    if teacher is None and norm(text).strip(" ()[]-/:,"):
        teacher, t_conf, problem, t_uncertain, t_sugg = match_teacher(text, catalog.teachers)
    p["teacher_suggestions"] = t_sugg
    p["teacher_confidence"] = t_conf
    if teacher and not p["teacher_source"]:
        p["teacher_source"] = "fuzzy" if t_uncertain else "timetable"
        if t_uncertain:
            p["uncertain"] = True
            if problem:
                p["warnings"].append(problem)
    elif problem and teacher is None:
        p["warnings"].append(problem)

    if teacher is None and legend_entry and legend_entry.get("teacher"):
        teacher, p["teacher_source"], p["teacher_confidence"] = legend_entry["teacher"], "legend", 0.95
    if teacher is None and subject.id in rich.get("by_subj_id", {}):
        teacher, p["teacher_source"], p["teacher_confidence"] = rich["by_subj_id"][subject.id], "legend", 0.95
    if teacher is None and sec:
        assigned = [tid for tid, sid, s in catalog.assignments if sid == subject.id and s == sec]
        if len(assigned) == 1:
            teacher = next((u for u in catalog.teachers if u.id == assigned[0]), None)
            if teacher:
                p["teacher_source"], p["teacher_confidence"] = "existing assignment", 0.90
    if teacher:
        p.update(teacher_id=teacher.id, teacher_name=teacher.full_name, teacher_label=teacher.full_name)
    else:
        if legend_entry and legend_entry.get("faculty_name"):
            p["teacher_name"] = legend_entry["faculty_name"]
            p["teacher_label"] = legend_entry["faculty_name"]
        p["warnings"].append(
            f"Faculty not matched to a staff account"
            + (f" (legend: {legend_entry['faculty_name']})" if legend_entry and legend_entry.get("faculty_name") else "")
            + " — assign manually if needed."
        )
    return p


def _legend(block, catalog, skip_rows: set[int]) -> dict:
    """Rows like '21CS51 | Software Engineering | Prof. Ravi Kumar' anywhere outside the grid."""
    by_code = {key(s.code): s for s in catalog.subjects}
    legend = {}
    for i, row in enumerate(block.rows):
        if i in skip_rows:
            continue
        cells = [norm(c) for c in row if norm(c)]
        subj = next((by_code[key(c)] for c in cells if key(c) in by_code), None)
        if not subj:
            # also try extracting embedded subject code inside a single OCR legend line
            joined = " ".join(cells)
            subj = next((by_code[tok.upper()] for tok in re.findall(r"[A-Za-z0-9]{4,12}", joined) if tok.upper() in by_code), None)
        if not subj:
            continue
        for c in cells:
            if key(c) == key(subj.code) or key(c) == key(subj.name):
                continue
            teacher, _ = resolve_teacher(c, catalog.teachers)
            if teacher:
                legend[subj.id] = teacher
                break
    return legend


def _extract_core(blocks: list[Block], catalog: Catalog, default_semester=None, default_section=None, filename: str = ""):
    periods, notes, breaks_skipped, breaks_meta = [], [], [], []
    by_code = {key(sb.code) for sb in catalog.subjects}
    file_sem, file_sec = find_class(filename) if filename else (None, None)
    file_dept = _detect_department(filename, catalog) if filename else None
    expanded_blocks = [sb for b in blocks for sb in _split_stacked_blocks(b)]

    group_rich: dict[str, dict] = {}
    for block in expanded_blocks:
        hdr = _header_row(block.rows)
        skip = set() if hdr is None else {hdr[0]} | {
            i for i, r in enumerate(block.rows)
            if i > hdr[0] and parse_day(next((c for c in r[:2] if norm(c)), "")) is not None
        }
        rl = _parse_rich_legend(block.rows, catalog, skip)
        g = block.group or block.name
        bucket = group_rich.setdefault(g, {"by_subj_id": {}, "by_abbr": {}, "by_init": {}})
        bucket["by_subj_id"].update(rl["by_subj_id"])
        bucket["by_abbr"].update(rl["by_abbr"])
        bucket["by_init"].update(rl["by_init"])

    seen_breaks = set()
    time_slots_seen = {}
    block_rooms = []
    block_class_teachers = []

    for block in expanded_blocks:
        rows = block.rows
        lst = _list_header(rows)
        if lst:
            h, cols = lst
            for r_i, row in enumerate(rows[h + 1:], start=h + 2):
                get = lambda f: row[cols[f]] if f in cols and cols[f] < len(row) else None  # noqa: E731
                if not any(norm(c) for c in row):
                    continue
                day = parse_day(get("day"))
                rng = parse_time_range(get("time")) if "time" in cols else None
                if rng is None and "start" in cols:
                    s, e = parse_time(get("start")), parse_time(get("end"))
                    rng = (s, e) if s and e and e > s else None
                if day is None or rng is None:
                    notes.append(f"{block.name} row {r_i}: day or time not understood - skipped")
                    continue
                subj_text = norm(get("subject"))
                if "subject_name" in cols and norm(get("subject_name")):
                    subj_text = f"{subj_text} {norm(get('subject_name'))}".strip()
                if not subj_text or key(subj_text) in NON_TEACHING:
                    if subj_text and any(bw in key(subj_text) for bw in BREAK_WORDS):
                        breaks_skipped.append({"day": DAY_NAMES[day], "time": f"{rng[0].strftime('%H:%M')}-{rng[1].strftime('%H:%M')}", "label": subj_text})
                    continue
                sem = (_sem_value(norm(get("semester"))) if norm(get("semester")) else None) or default_semester or file_sem
                raw_sec = norm(get("section")).upper().replace("SECTION", "").replace("SEC", "").strip()
                sec = re.sub(r"[^A-Z0-9]", "", raw_sec) or default_section or file_sec
                dept = re.sub(r"[^A-Z0-9-]", "", norm(get("department")).upper()) or file_dept
                stype = "lab" if ("type" in cols and "LAB" in norm(get("type")).upper()) else None
                periods.append(_period(
                    block, day, rng[0], rng[1], subj_text, catalog, sem, sec, {},
                    room=norm(get("room")) or None, teacher_text=norm(get("teacher")),
                    department=dept, session_type_hint=stype,
                ))
            continue

        hdr = _header_row(rows)
        if hdr is None:
            looks_like_legend = any(key(c) in by_code for r in rows for c in r)
            if any(norm(c) for r in rows for c in r) and not looks_like_legend:
                notes.append(f"{block.name}: no row of period times (e.g. 9:00-9:55) was found - skipped")
            continue
        h, times = hdr
        local_title = " ".join(norm(c) for r in rows[:h] for c in r)
        combined_title = f"{local_title}\n{block.context}".strip()
        sem, sec, explicit_sem, _ = find_class_details(local_title)
        if sem is None or sec is None:
            sem2, sec2, exp2, _ = find_class_details(block.context)
            if sem is None and sem2 is not None:
                sem, explicit_sem = sem2, exp2
            sec = sec or sec2
        if default_semester is not None:
            sem, explicit_sem = default_semester, True
        elif sem is None and file_sem is not None:
            sem = file_sem
        sec = sec or default_section or file_sec
        block_dept = _detect_department(local_title, catalog) or _detect_department(block.context, catalog) or file_dept
        block_room = _detect_room(local_title) or _detect_room(block.context)
        if block_room:
            block_rooms.append(block_room)
        ct = _detect_class_teacher(combined_title)
        if ct:
            block_class_teachers.append(ct)

        day_rows = [(i, parse_day(next((c for c in r[:2] if norm(c)), ""))) for i, r in enumerate(rows) if i > h]
        day_rows = [(i, d) for i, d in day_rows if d is not None]
        if not day_rows:
            notes.append(f"{block.name}: no day rows (MON, TUE ...) under the time row - skipped")
            continue

        time_cols = sorted(times)
        for col_t in time_cols:
            st_c, et_c = times[col_t]
            st_s, et_s = st_c.strftime("%H:%M"), et_c.strftime("%H:%M")
            time_slots_seen[(st_s, et_s)] = {"start_time": st_s, "end_time": et_s}
        break_cols, col_breaks = _detect_break_columns(rows, day_rows, time_cols, times)
        for br in col_breaks:
            bk = (br["start_time"], br["end_time"], br["label"])
            if bk not in seen_breaks:
                seen_breaks.add(bk)
                breaks_meta.append(br)
                breaks_skipped.append({"day": "All days", "time": f"{br['start_time']}-{br['end_time']}", "label": br["label"]})

        local_rich = _parse_rich_legend(rows, catalog, {h} | {i for i, _ in day_rows})
        g_rich = group_rich.get(block.group or block.name, {"by_subj_id": {}, "by_abbr": {}, "by_init": {}})
        rich_legend = {
            "by_subj_id": {**g_rich["by_subj_id"], **local_rich["by_subj_id"]},
            "by_abbr": {**g_rich["by_abbr"], **local_rich["by_abbr"]},
            "by_init": {**g_rich["by_init"], **local_rich["by_init"]},
        }
        legend = rich_legend["by_subj_id"]
        first_new = len(periods)
        for i, day in day_rows:
            row = rows[i]
            idx = 0
            while idx < len(time_cols):
                col = time_cols[idx]
                if col in break_cols:
                    idx += 1
                    continue
                cell = row[col] if col < len(row) else None
                text = norm(cell)
                start, end = times[col]
                nxt = idx + 1  # merged across consecutive NON-break columns (labs, projects)
                while (nxt < len(time_cols) and time_cols[nxt] not in break_cols
                       and time_cols[nxt] < len(row) and row[time_cols[nxt]] is CONT):
                    end = times[time_cols[nxt]][1]
                    nxt += 1
                merged_span = nxt - idx
                idx = nxt
                if not text or set(text) <= set("-–—_ ."):
                    continue
                if key(text) in NON_TEACHING:
                    if any(bw in key(text) for bw in BREAK_WORDS):
                        breaks_skipped.append({"day": DAY_NAMES[day], "time": f"{start.strftime('%H:%M')}-{end.strftime('%H:%M')}", "label": text})
                    continue
                stype_hint = "lab" if merged_span >= 2 else None
                if " / " in text or re.search(r"\bB1\b.*\bB2\b", text, re.I):
                    p = _period(block, day, start, end, text, catalog, sem, sec, legend,
                                room=block_room, department=block_dept, semester_hint=sem,
                                session_type_hint=stype_hint, rich_legend=rich_legend)
                    p["uncertain"] = True
                    p["warnings"].append("Cell appears to contain multiple batches (B1/B2); review and split if needed.")
                    periods.append(p)
                    continue
                periods.append(_period(block, day, start, end, text, catalog, sem, sec, legend,
                                       room=block_room, department=block_dept, semester_hint=sem,
                                       session_type_hint=stype_hint, rich_legend=rich_legend))

        block_periods = periods[first_new:]
        # If semester came only from a weak shorthand (e.g. non-SEM label) and ALL exact DB subject codes agree on another semester, prefer the DB subject semester
        if not explicit_sem and block_periods:
            exact_subjs = [next((s for s in catalog.subjects if s.id == p["subject_id"]), None)
                           for p in block_periods if p.get("match_reason") == "subject_code" and p.get("subject_id")]
            exact_sems = {s.semester for s in exact_subjs if s is not None}
            if len(exact_sems) == 1:
                consensus_sem = next(iter(exact_sems))
                if sem != consensus_sem:
                    for p in block_periods:
                        p["semester"] = consensus_sem
        depts = [p["department"] for p in block_periods if p["department"]]
        if depts:
            common = max(set(depts), key=depts.count)
            for p in block_periods:
                p["department"] = p["department"] or common

    for p in periods:
        if not p["section"]:
            p["errors"].append("Section not found. Put 'Section: A' in the title, name the sheet '5A', or pick Section on the form.")
        if not p["semester"]:
            p["errors"].append("Semester not found. Choose Default Semester or include it in the timetable heading.")

    all_lines = [line for b in expanded_blocks for line in (b.context.splitlines() + [" ".join(norm(c) for c in r if norm(c)) for r in b.rows[:8]]) if line.strip()]
    joined_meta = "\n".join(all_lines) + "\n" + (filename or "")
    metadata = {
        "college": _detect_college(all_lines),
        "department": _detect_department(joined_meta, catalog) or (periods[0]["department"] if periods else None),
        "academic_year": _detect_academic_year(joined_meta),
        "default_room": block_rooms[0] if block_rooms else None,
        "class_teacher": block_class_teachers[0] if block_class_teachers else None,
        "breaks": breaks_meta,
        "time_slots": sorted(time_slots_seen.values(), key=lambda x: (x["start_time"], x["end_time"])),
        "semesters": sorted({p["semester"] for p in periods if p.get("semester")}),
        "sections": sorted({p["section"] for p in periods if p.get("section")}),
        "ocr_used": any(b.source_kind == "ocr" for b in expanded_blocks),
    }
    return periods, notes, metadata, breaks_skipped


def extract(blocks: list[Block], catalog: Catalog, default_semester=None, default_section=None) -> tuple[list, list]:
    """-> (periods, notes). Backward-compatible entrypoint."""
    periods, notes, _, _ = _extract_core(blocks, catalog, default_semester=default_semester, default_section=default_section)
    return periods, notes


def extract_smart(blocks: list[Block], catalog: Catalog, default_semester=None, default_section=None, filename: str = "") -> dict:
    """Full AI Smart Timetable extraction returning periods, notes, metadata, and break summary."""
    periods, notes, metadata, breaks_skipped = _extract_core(
        blocks, catalog, default_semester=default_semester, default_section=default_section, filename=filename
    )
    return {"periods": periods, "notes": notes, "metadata": metadata, "breaks_skipped": breaks_skipped}


# ---------------------------------------------------------------- 5-way conflict validation
def _overlap(a, b) -> bool:
    return a["start_time"] < b["end_time"] and b["start_time"] < a["end_time"]


def _room_key(room: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (room or "").upper())


def check_periods(periods: list, catalog: Catalog, other_slots: list) -> list[dict]:
    """Adds errors/warnings/flags in place and returns structured conflict objects for:
    - FACULTY_CLASH
    - ROOM_CLASH
    - SECTION_CLASH
    - SUBJECT_MISMATCH
    - TIME_ERROR
    """
    subjects = {s.id: s for s in catalog.subjects}
    teachers = {u.id: u for u in catalog.teachers}
    conflicts: list[dict] = []

    for p in periods:
        s = subjects.get(p["subject_id"])
        if p["subject_id"] and not s:
            p["errors"].append("Subject does not exist")
        if s and p["semester"] and s.semester != p["semester"]:
            msg = f"{s.code} is a semester {s.semester} subject, but this row is set to semester {p['semester']}"
            p["errors"].append(msg)
            conflicts.append({
                "type": "SUBJECT_MISMATCH",
                "semester": p["semester"], "section": p["section"], "department": p["department"],
                "resource": s.code, "subjects": [s.code],
                "time": f"{p['start_time']}-{p['end_time']}", "weekday": p["weekday"],
                "day_name": DAY_NAMES[p["weekday"]], "message": msg,
                "suggestion": f"Change row semester to {s.semester} or select a Semester {p['semester']} subject.",
            })
        if s and p["department"] and s.department != p["department"]:
            p["warnings"].append(f"{s.code} belongs to {s.department}, timetable class is {p['department']}")
        if p["teacher_id"] and p["teacher_id"] not in teachers:
            p["errors"].append("Teacher account not found or not active")
        if p["start_time"] >= p["end_time"]:
            msg = "Start time is not before end time"
            p["errors"].append(msg)
            conflicts.append({
                "type": "TIME_ERROR",
                "semester": p["semester"], "section": p["section"], "department": p["department"],
                "resource": f"{p['start_time']}-{p['end_time']}", "subjects": [p.get("subject_code") or p.get("cell")],
                "time": f"{p['start_time']}-{p['end_time']}", "weekday": p["weekday"],
                "day_name": DAY_NAMES[p["weekday"]], "message": msg,
                "suggestion": "Set an end time strictly after the start time.",
            })

    seen_exact = set()
    ok = [p for p in periods if not p["errors"]]
    for i, a in enumerate(ok):
        cls_a = (a["department"], a["semester"], a["section"])
        exact_k = (cls_a, a["weekday"], a["start_time"], a["end_time"], a["subject_id"])
        if exact_k in seen_exact:
            a["duplicate"] = True
            a["errors"].append(f"Duplicate entry: {a['subject_code']} {a['start_time']}-{a['end_time']} already appears in this class")
            continue
        seen_exact.add(exact_k)

        for b in ok[i + 1:]:
            if a["weekday"] != b["weekday"] or not _overlap(a, b):
                continue
            cls_b = (b["department"], b["semester"], b["section"])
            if cls_a == cls_b:
                if a["start_time"] == b["start_time"] and a["end_time"] == b["end_time"] and a["subject_id"] == b["subject_id"]:
                    b["duplicate"] = True
                    b["errors"].append(f"Duplicate entry: {b['subject_code']} {b['start_time']}-{b['end_time']} already appears")
                else:
                    b["conflict"] = True
                    msg = f"Overlaps {a['subject_code']} {a['start_time']}-{a['end_time']} in {cls_a[0]} {cls_a[1]}{cls_a[2]}"
                    b["errors"].append(msg)
                    conflicts.append({
                        "type": "SECTION_CLASH",
                        "semester": b["semester"], "section": b["section"], "department": b["department"],
                        "resource": f"Class {b['semester']}{b['section']}",
                        "subjects": [a.get("subject_code"), b.get("subject_code")],
                        "time": f"{a['start_time']}-{a['end_time']} vs {b['start_time']}-{b['end_time']}",
                        "weekday": b["weekday"], "day_name": DAY_NAMES[b["weekday"]], "message": msg,
                        "suggestion": f"Move one period out of {a['start_time']}-{a['end_time']} or merge batches.",
                    })
            else:
                if a["teacher_id"] and a["teacher_id"] == b["teacher_id"]:
                    b["conflict"] = True
                    msg = f"{b['teacher_name']} is also teaching {a['subject_code']} to {a['semester']}{a['section']} at this time"
                    b["errors"].append(msg)
                    conflicts.append({
                        "type": "FACULTY_CLASH",
                        "semester": b["semester"], "section": b["section"], "department": b["department"],
                        "resource": b["teacher_name"],
                        "subjects": [f"{a.get('subject_code')} ({a['semester']}{a['section']})", f"{b.get('subject_code')} ({b['semester']}{b['section']})"],
                        "time": f"{a['start_time']}-{a['end_time']} vs {b['start_time']}-{b['end_time']}",
                        "weekday": b["weekday"], "day_name": DAY_NAMES[b["weekday"]], "message": msg,
                        "suggestion": f"Assign a different faculty member or reschedule {b.get('subject_code')}.",
                    })
                rk_a, rk_b = _room_key(a.get("room")), _room_key(b.get("room"))
                if rk_a and rk_a == rk_b:
                    b["conflict"] = True
                    msg = f"Room {b.get('room')} is already booked by {a['semester']}{a['section']} ({a['subject_code']}) at {a['start_time']}-{a['end_time']}"
                    b["errors"].append(msg)
                    conflicts.append({
                        "type": "ROOM_CLASH",
                        "semester": b["semester"], "section": b["section"], "department": b["department"],
                        "resource": f"Room {b.get('room')}",
                        "subjects": [f"{a.get('subject_code')} ({a['semester']}{a['section']})", f"{b.get('subject_code')} ({b['semester']}{b['section']})"],
                        "time": f"{a['start_time']}-{a['end_time']} vs {b['start_time']}-{b['end_time']}",
                        "weekday": b["weekday"], "day_name": DAY_NAMES[b["weekday"]], "message": msg,
                        "suggestion": f"Change classroom from {b.get('room')} or move time slot.",
                    })

        for o in other_slots:
            if o["weekday"] != a["weekday"] or not _overlap(a, o):
                continue
            same_cls = (o.get("department") == a["department"] and o.get("semester") == a["semester"] and o.get("section") == a["section"])
            if same_cls:
                a["conflict"] = True
                msg = f"Overlaps existing slot {o['subject_code']} {o['start_time']}-{o['end_time']} in this class"
                a["errors"].append(msg)
                conflicts.append({
                    "type": "SECTION_CLASH",
                    "semester": a["semester"], "section": a["section"], "department": a["department"],
                    "resource": f"Class {a['semester']}{a['section']}",
                    "subjects": [a.get("subject_code"), o.get("subject_code")],
                    "time": f"{a['start_time']}-{a['end_time']} vs {o['start_time']}-{o['end_time']}",
                    "weekday": a["weekday"], "day_name": DAY_NAMES[a["weekday"]], "message": msg,
                    "suggestion": "Choose another time slot or replace the existing class timetable.",
                })
            else:
                if a["teacher_id"] and o.get("teacher_id") == a["teacher_id"]:
                    a["conflict"] = True
                    msg = f"{a['teacher_name']} already teaches {o['subject_code']} to {o['semester']}{o['section']} at this time (another class's timetable)"
                    a["errors"].append(msg)
                    conflicts.append({
                        "type": "FACULTY_CLASH",
                        "semester": a["semester"], "section": a["section"], "department": a["department"],
                        "resource": a["teacher_name"],
                        "subjects": [f"{a.get('subject_code')} ({a['semester']}{a['section']})", f"{o['subject_code']} ({o['semester']}{o['section']})"],
                        "time": f"{a['start_time']}-{a['end_time']} vs {o['start_time']}-{o['end_time']}",
                        "weekday": a["weekday"], "day_name": DAY_NAMES[a["weekday"]], "message": msg,
                        "suggestion": f"Reassign faculty or adjust slot away from {o['start_time']}-{o['end_time']}.",
                    })
                rk_a, rk_o = _room_key(a.get("room")), _room_key(o.get("room"))
                if rk_a and rk_a == rk_o:
                    a["conflict"] = True
                    msg = f"Room {a.get('room')} already booked by {o['semester']}{o['section']} ({o['subject_code']} {o['start_time']}-{o['end_time']})"
                    a["errors"].append(msg)
                    conflicts.append({
                        "type": "ROOM_CLASH",
                        "semester": a["semester"], "section": a["section"], "department": a["department"],
                        "resource": f"Room {a.get('room')}",
                        "subjects": [f"{a.get('subject_code')} ({a['semester']}{a['section']})", f"{o['subject_code']} ({o['semester']}{o['section']})"],
                        "time": f"{a['start_time']}-{a['end_time']} vs {o['start_time']}-{o['end_time']}",
                        "weekday": a["weekday"], "day_name": DAY_NAMES[a["weekday"]], "message": msg,
                        "suggestion": f"Assign a different room than {a.get('room')} or move slot.",
                    })
    return conflicts
