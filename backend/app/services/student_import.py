"""Read a student list from CSV, Excel (.xlsx) or PDF and check every row before anything is saved.

Flow: the admin uploads a file -> preview() returns every row with status and problems -> the admin checks it on
screen -> commit() re-checks the rows on the server and saves the good ones.

Column headers are recognised by common names ("USN", "Reg No", "Student Name", "Sem", "Sec", "Father Mobile" ...).
When a value is missing it may be taken from the USN (department from the branch code, semester from the year of
admission) - such values are always shown as warnings so the admin can check them, never silently.
"""
import csv
import io
import re
from datetime import date

from ..schemas import normalize_phone

MAX_ROWS = 1000
MAX_BYTES = 5 * 1024 * 1024

# ---------------------------------------------------------------- column recognition
FIELD_LABELS = {
    "sno": "S.No", "usn": "USN", "full_name": "Student name", "department": "Department", "semester": "Semester",
    "section": "Section", "email": "Email", "parent_name": "Parent name", "parent_phone": "Parent mobile",
}

_ALIASES = {
    "sno": {"sno", "slno", "sino", "serialno", "serialnumber", "srno", "no", "sl", "serial"},
    "usn": {"usn", "usnno", "usnnumber", "universityseatnumber", "regno", "registerno", "registerednumber",
            "registrationno", "registrationnumber", "registernumber", "rollno", "rollnumber", "studentusn"},
    "full_name": {"name", "studentname", "nameofthestudent", "fullname", "student", "nameofstudent", "studentsname"},
    "department": {"department", "dept", "branch", "programme", "program", "course", "deptname"},
    "semester": {"semester", "sem", "currentsemester", "semno"},
    "section": {"section", "sec", "division", "div", "sectionname"},
    "email": {"email", "emailid", "mailid", "studentemail", "emailaddress", "mail"},
    "parent_name": {"parentname", "fathername", "fathersname", "guardianname", "parentguardianname",
                    "mothername", "mothersname", "nameofparent", "parent", "guardian", "father", "mother"},
    "parent_phone": {"parentmobile", "parentphone", "parentmobilenumber", "parentphonenumber", "parentcontact",
                     "parentcontactnumber", "fathermobile", "fathersmobile", "fatherphone", "fathermobileno",
                     "parentmobileno", "guardianmobile", "guardianphone", "mothermobile", "parentno",
                     "fathercontact", "guardiancontact", "parentsmobile", "parentsmobilenumber"},
}
# a plain "Mobile"/"Phone" column is used for the parent only if no parent-specific column exists
_GENERIC_PHONE = {"mobile", "mobileno", "mobilenumber", "phone", "phoneno", "phonenumber", "contact",
                  "contactno", "contactnumber", "cellno"}


def _key(header) -> str:
    return re.sub(r"[^a-z0-9]", "", str(header or "").lower())


def map_columns(headers: list) -> tuple[dict[int, str], list[dict]]:
    """Returns ({column index: field}, [{header, field, note}])."""
    mapping: dict[int, str] = {}
    used: set[str] = set()
    generic_phone = None
    for i, h in enumerate(headers):
        k = _key(h)
        field = next((f for f, names in _ALIASES.items() if k in names), None)
        if field is None and ("mobile" in k or "phone" in k or "contact" in k) and \
                any(w in k for w in ("parent", "father", "mother", "guardian")):
            field = "parent_phone"
        if field and field not in used:
            mapping[i] = field
            used.add(field)
        elif field is None and k in _GENERIC_PHONE and generic_phone is None:
            generic_phone = i
    notes = {}
    if "parent_phone" not in used and generic_phone is not None:
        mapping[generic_phone] = "parent_phone"
        notes[generic_phone] = "No parent-specific column found; this number is assumed to be the parent's"
    columns = [{"header": str(h or "").strip(), "field": mapping.get(i), "note": notes.get(i)}
               for i, h in enumerate(headers)]
    return mapping, columns


def _find_header(rows: list[list]) -> int | None:
    """Index of the first row that looks like a header (has a USN or name column plus one more)."""
    for i, row in enumerate(rows[:20]):
        mapping, _ = map_columns(row)
        fields = set(mapping.values())
        if ("usn" in fields or "full_name" in fields) and len(fields) >= 2:
            return i
    return None


# ---------------------------------------------------------------- reading files
class ImportError_(Exception):
    pass


def detect_type(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:2] == b"PK" and (name.endswith(".xlsx") or name.endswith(".xlsm") or not name):
        return "xlsx"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ImportError_("Old Excel format (.xls) is not supported. In Excel choose File > Save As > "
                           "Excel Workbook (.xlsx) or CSV, then upload again.")
    if name.endswith(".csv") or name.endswith(".txt") or not name:
        return "csv"
    if data[:2] == b"PK":
        return "xlsx"
    raise ImportError_("Upload a CSV, Excel (.xlsx) or PDF file.")


def _read_csv(data: bytes) -> list[list]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect)]


def _read_xlsx(data: bytes) -> list[list]:
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        raise ImportError_("Excel support is not installed. Run: pip install openpyxl")
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise ImportError_("Could not open the Excel file. Make sure it is a valid .xlsx workbook.")
    best: list[list] = []
    for ws in wb.worksheets:  # use the first sheet that has a recognisable header
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if _find_header(rows) is not None:
            best = rows
            break
        if not best:
            best = rows
    wb.close()
    return best


_USN_LINE = re.compile(r"^\s*(?:(\d{1,4})[.)]?\s+)?([0-9][A-Za-z]{2}\d{2}[A-Za-z]{2,3}\d{3})\s+(.+?)\s*$")


def _read_pdf(data: bytes) -> tuple[list[list], str]:
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover
        raise ImportError_("PDF support is not installed. Run: pip install pdfplumber")
    tables: list[list] = []
    text_lines: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages[:50]:
                for table in page.extract_tables():
                    tables.extend([[c if c is not None else "" for c in row] for row in table])
                text_lines.extend((page.extract_text() or "").splitlines())
    except Exception:
        raise ImportError_("Could not read the PDF file.")
    if tables and _find_header(tables) is not None:
        return tables, "table"
    # no ruled table: fall back to lines such as "1  4MN23CS016  Asha Rao"
    rows = [["S.No", "USN", "Name"]]
    for line in text_lines:
        m = _USN_LINE.match(line)
        if m:
            rows.append([m.group(1) or "", m.group(2), m.group(3)])
    if len(rows) > 1:
        return rows, "text"
    if not "".join(text_lines).strip():
        raise ImportError_("This PDF has no readable text - it is probably a scanned image. Export the list from "
                           "the original Excel/system as .xlsx or .csv instead.")
    raise ImportError_("No student table was found in this PDF. Make sure it has a header row with USN and Name, "
                       "or upload the list as Excel/CSV.")


def read_rows(filename: str, data: bytes) -> tuple[str, list, list[list]]:
    """-> (file type, header row, data rows)."""
    if not data:
        raise ImportError_("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ImportError_("The file is larger than 5 MB.")
    kind = detect_type(filename, data)
    how = kind
    if kind == "csv":
        rows = _read_csv(data)
    elif kind == "xlsx":
        rows = _read_xlsx(data)
    else:
        rows, how = _read_pdf(data)
        how = "pdf" if how == "table" else "pdf (text lines)"
    h = _find_header(rows)
    if h is None:
        raise ImportError_("Could not find a header row. The first rows must include column names such as "
                           "USN, Name, Semester, Section, Parent Mobile. Download the template to see the layout.")
    header = rows[h]
    body = []
    for r in rows[h + 1:]:
        if not any(str(c or "").strip() for c in r):
            continue  # blank line
        if [_key(c) for c in r] == [_key(c) for c in header]:
            continue  # header repeated on the next PDF/Excel page
        body.append(r)
    if len(body) > MAX_ROWS:
        raise ImportError_(f"The file has {len(body)} rows. Import at most {MAX_ROWS} at a time.")
    return how, header, body


# ---------------------------------------------------------------- understanding values
BRANCH_TO_DEPT = {
    "CS": "CSE", "IS": "ISE", "EC": "ECE", "EE": "EEE", "ME": "ME", "CV": "CIVIL", "AI": "AIML", "AD": "AIDS",
    "CD": "CSD", "CI": "CSE-AIML", "CG": "CSE-DS", "CY": "CSE-CY", "ET": "ETE", "TE": "TCE", "IM": "IEM",
    "BT": "BT", "CH": "CHEM", "AE": "AERO", "AU": "AUTO", "IP": "IPE", "ML": "MECH-AI", "RI": "ROBOTICS",
}
USN_RE = re.compile(r"^[0-9]?[A-Z]{2}(\d{2})([A-Z]{2,3})\d{3}$")
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return " ".join(str(v).split())


def parse_semester(v) -> int | None:
    s = _text(v).upper().replace("SEMESTER", "").replace("SEM", "").strip(" .-")
    s = re.sub(r"(ST|ND|RD|TH)$", "", s).strip()
    if s in _ROMAN:
        return _ROMAN[s]
    if s.isdigit() and 1 <= int(s) <= 8:
        return int(s)
    return None


def parse_section(v) -> str:
    s = _text(v).upper()
    s = re.sub(r"^(SECTION|SEC)\b[\s.:-]*", "", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def semester_from_usn(usn: str, on: date) -> int | None:
    """Estimate today's semester from the admission year in the USN (e.g. 4MN23CS016 -> joined 2023).
    Odd semesters run roughly August-January, even semesters February-July. Lateral entry and repeat years
    break this, so the result is only a suggestion for the admin to confirm."""
    m = USN_RE.match(usn)
    if not m:
        return None
    joined = 2000 + int(m.group(1))
    years = on.year - joined
    sem = years * 2 + 1 if on.month >= 8 else years * 2
    return sem if 1 <= sem <= 8 else None


def department_from_usn(usn: str) -> str | None:
    m = USN_RE.match(usn)
    return BRANCH_TO_DEPT.get(m.group(2)[:2]) if m else None


def clean_row(raw: dict, defaults: dict, on: date) -> tuple[dict, list[str], list[str]]:
    """raw: field -> cell value. Returns (clean data, errors, warnings). Used for both preview and commit."""
    errors, warnings = [], []
    usn = re.sub(r"\s", "", _text(raw.get("usn"))).upper()
    name = _text(raw.get("full_name"))
    if not usn:
        errors.append("USN missing")
    elif not re.match(r"^[A-Z0-9]{6,20}$", usn):
        errors.append(f"USN '{usn}' is not valid (letters and numbers only, 6-20 characters)")
    if len(name) < 2:
        errors.append("Student name missing")
    elif len(name) > 120:
        errors.append("Student name is longer than 120 characters")

    dept = re.sub(r"[^A-Z0-9-]", "", _text(raw.get("department")).upper())
    if not dept and defaults.get("department"):
        dept = defaults["department"]
    if not dept and usn:
        guess = department_from_usn(usn)
        if guess:
            dept = guess
            warnings.append(f"Department {guess} taken from the USN branch code")
    if not dept:
        errors.append("Department missing")
    elif len(dept) > 20:
        errors.append("Department is longer than 20 characters")

    sem = parse_semester(raw.get("semester")) if _text(raw.get("semester")) else None
    if _text(raw.get("semester")) and sem is None:
        errors.append(f"Semester '{_text(raw.get('semester'))}' is not 1-8")
    if sem is None and not _text(raw.get("semester")):
        if defaults.get("semester"):
            sem = int(defaults["semester"])
        elif usn:
            guess = semester_from_usn(usn, on)
            if guess:
                sem = guess
                warnings.append(f"Semester {guess} estimated from the USN admission year - please check")
        if sem is None:
            errors.append("Semester missing")

    section = parse_section(raw.get("section")) or (defaults.get("section") or "")
    if not section:
        errors.append("Section missing")
    elif len(section) > 5:
        errors.append(f"Section '{section}' is longer than 5 characters")

    phone_raw = _text(raw.get("parent_phone"))
    phone = ""
    if not phone_raw:
        errors.append("Parent mobile number missing")
    else:
        try:
            phone = normalize_phone(phone_raw.split("/")[0].split(",")[0])
        except ValueError:
            errors.append(f"Parent mobile '{phone_raw}' is not a valid 10-digit Indian mobile number")

    parent = _text(raw.get("parent_name"))
    if len(parent) < 2:
        parent = "Not provided"
        warnings.append("Parent name not given")
    email = _text(raw.get("email")).lower() or None
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", email):
        warnings.append(f"Email '{email}' ignored (not a valid address)")
        email = None

    data = {"usn": usn, "full_name": name[:120], "department": dept, "semester": sem, "section": section,
            "parent_name": parent[:120], "parent_phone": phone, "email": email}
    return data, errors, warnings


def rows_to_raw(header: list, body: list[list]) -> tuple[list[dict], list[dict]]:
    mapping, columns = map_columns(header)
    raws = []
    for r in body:
        raw = {}
        for i, field in mapping.items():
            if i < len(r):
                raw[field] = r[i]
        raws.append(raw)
    return raws, columns
