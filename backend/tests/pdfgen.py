"""Tiny PDF writer for tests: builds certificates with any dates, so tests never depend on today's date."""


def text_pdf(lines):
    """A minimal, valid one-page PDF with real text (no extra libraries needed)."""
    def esc(s): return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    body = "BT /F1 12 Tf 15 TL 60 780 Td " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            "/Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    return bytes(out)


def certificate(usn="4MN23CS016", name="Bindu J", start="03/11/2026", end="05/11/2026", issued="06/11/2026"):
    return text_pdf(["CITY CARE HOSPITAL (SAMPLE - TEST DATA)", "12 Example Road, Mysuru - 570001",
                     "MEDICAL CERTIFICATE", f"This is to certify that {name}, USN {usn}, student of",
                     "Maharaja Institute of Technology, was under my treatment for viral fever",
                     f"and was advised complete rest from {start} to {end}.", f"Date: {issued}",
                     "Dr. K. Sharma, M.B.B.S., M.D.", "Reg. No: KMC-45210"])
