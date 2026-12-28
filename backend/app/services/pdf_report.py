"""Pure-Python professional PDF report generator for Student Attendance Reports.
Produces valid, standard PDF 1.4 documents with vector text, lines, boxes, and tables.
No third-party binary or ReportLab installation required.
"""
from datetime import datetime
import io


class Canvas:
    """Minimal vector PDF canvas for drawing text, shapes, and tables."""

    def __init__(self, page_width: float = 595.28, page_height: float = 841.89):
        self.width = page_width
        self.height = page_height
        self.pages = []
        self._current_ops = []

    def new_page(self):
        if self._current_ops:
            self.pages.append("\n".join(self._current_ops))
            self._current_ops = []

    def _op(self, s: str):
        self._current_ops.append(s)

    def _esc(self, s: str) -> str:
        s = str(s if s is not None else "")
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def rect(self, x: float, y: float, w: float, h: float,
             fill_rgb: tuple[float, float, float] | None = None,
             stroke_rgb: tuple[float, float, float] | None = None,
             line_width: float = 1.0):
        """Draw rectangle at (x, y) with width w and height h (from bottom-left)."""
        ops = []
        if stroke_rgb:
            ops.append(f"{line_width:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        if fill_rgb:
            ops.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb and stroke_rgb:
            ops.append("B")
        elif fill_rgb:
            ops.append("f")
        elif stroke_rgb:
            ops.append("S")
        self._op(" ".join(ops))

    def line(self, x1: float, y1: float, x2: float, y2: float,
             stroke_rgb: tuple[float, float, float] = (0, 0, 0),
             line_width: float = 1.0):
        self._op(f"{line_width:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def text(self, text: str, x: float, y: float, font: str = "/F1", size: float = 10,
             fill_rgb: tuple[float, float, float] = (0, 0, 0), align: str = "left",
             approx_width: float | None = None):
        """Draw text. align can be 'left', 'center', 'right'. If center/right and approx_width given, adjust x."""
        txt = self._esc(text)
        if approx_width and align == "center":
            # rough font width estimate: 0.5 * size * len
            char_w = size * 0.52 if "Bold" in font else size * 0.48
            est_w = len(text) * char_w
            x = x + (approx_width - est_w) / 2.0
        elif approx_width and align == "right":
            char_w = size * 0.52 if "Bold" in font else size * 0.48
            est_w = len(text) * char_w
            x = x + approx_width - est_w

        self._op(
            f"BT {font} {size:.1f} Tf {fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg {x:.2f} {y:.2f} Td ({txt}) Tj ET"
        )

    def to_bytes(self) -> bytes:
        if self._current_ops:
            self.pages.append("\n".join(self._current_ops))
            self._current_ops = []

        if not self.pages:
            self.pages.append("")

        num_pages = len(self.pages)
        # Objects layout:
        # 1: Catalog
        # 2: Pages root
        # Fonts: F1 (Helvetica), F2 (Helvetica-Bold), F3 (Helvetica-Oblique)
        # Font objs: 3, 4, 5
        # Page objs: 6 to 6 + num_pages - 1
        # Contents objs: 6 + num_pages to 6 + 2*num_pages - 1

        objs = []
        page_kids = " ".join(f"{6 + i} 0 R" for i in range(num_pages))
        objs.append("<< /Type /Catalog /Pages 2 0 R >>")
        objs.append(f"<< /Type /Pages /Kids [{page_kids}] /Count {num_pages} >>")
        objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique >>")

        content_start = 6 + num_pages
        for i in range(num_pages):
            content_id = content_start + i
            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width:.2f} {self.height:.2f}] "
                f"/Contents {content_id} 0 R "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> >>"
            )
            objs.append(page_obj)

        for i, body in enumerate(self.pages):
            body_bytes = body.encode("latin-1", errors="replace")
            content_obj = f"<< /Length {len(body_bytes)} >>\nstream\n{body}\nendstream"
            objs.append(content_obj)

        out = bytearray(b"%PDF-1.4\n")
        offs = []
        for idx, obj in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{idx} 0 obj\n{obj}\nendobj\n".encode("latin-1", errors="replace")

        xref_offset = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1")
        for o in offs:
            out += f"{o:010d} 00000 n \n".encode("latin-1")

        trailer = (
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        )
        out += trailer.encode("latin-1")
        return bytes(out)


def generate_student_attendance_pdf(report: dict, college_name: str = "MIT Thandavapura",
                                    app_title: str = "ML BASED ATTENDANCE SYSTEM PREDICTIVE ANALYTICS") -> bytes:
    """Generate a high-grade professional PDF attendance report for an individual student."""
    c = Canvas(595.28, 841.89)  # standard A4
    margin_x = 36.0
    page_w = 595.28
    content_w = page_w - 2 * margin_x  # 523.28 pt

    # Palette
    c_navy = (0.09, 0.18, 0.37)       # #172e5e
    c_navy_light = (0.92, 0.95, 0.99) # #ebf2fc
    c_blue = (0.13, 0.38, 0.77)       # #2161c4
    c_dark = (0.12, 0.15, 0.19)       # #1f2630
    c_muted = (0.40, 0.45, 0.52)      # #667385
    c_border = (0.82, 0.86, 0.91)     # #d1dbe7
    c_white = (1.0, 1.0, 1.0)
    c_zebra = (0.97, 0.98, 1.0)
    c_green = (0.08, 0.56, 0.24)      # #148f3d
    c_green_bg = (0.92, 0.98, 0.94)
    c_red = (0.82, 0.15, 0.15)        # #d12626
    c_red_bg = (0.99, 0.93, 0.93)

    student = report
    overall = student.get("overall", {})
    threshold = student.get("threshold", 75.0)
    subjects = student.get("subjects", [])
    academic_year = student.get("academic_year", "2026 - 2027")
    generated_at = student.get("generated_at") or datetime.now().strftime("%d-%b-%Y %I:%M %p")

    # 1. Header Box
    y = 805.0
    c.rect(margin_x, y - 65, content_w, 65, fill_rgb=c_navy_light, stroke_rgb=c_border, line_width=1.0)
    c.rect(margin_x, y - 65, 6, 65, fill_rgb=c_navy)

    c.text("MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA", margin_x + 16, y - 18, font="/F2", size=13.5, fill_rgb=c_navy)
    c.text(f"DEPARTMENT OF {student.get('department', 'CSE').upper()} · VTU BELAGAVI AFFILIATED", margin_x + 16, y - 32, font="/F2", size=9.0, fill_rgb=c_blue)
    c.text(f"Project: {app_title}", margin_x + 16, y - 46, font="/F1", size=8.5, fill_rgb=c_muted)
    c.text(f"Generated: {generated_at}", margin_x + content_w - 180, y - 46, font="/F1", size=8.5, fill_rgb=c_muted)

    # Title Banner
    y = y - 92
    c.rect(margin_x, y, content_w, 24, fill_rgb=c_navy)
    c.text("STUDENT-WISE SUBJECT ATTENDANCE REPORT", margin_x, y + 7, font="/F2", size=10.5, fill_rgb=c_white, align="center", approx_width=content_w)

    # 2. Student Information Grid Card
    y = y - 72
    card_h = 66
    c.rect(margin_x, y, content_w, card_h, fill_rgb=c_white, stroke_rgb=c_border, line_width=1.0)
    # Divider lines
    col_w = content_w / 3.0
    c.line(margin_x + col_w, y, margin_x + col_w, y + card_h, stroke_rgb=c_border, line_width=0.7)
    c.line(margin_x + col_w * 2, y, margin_x + col_w * 2, y + card_h, stroke_rgb=c_border, line_width=0.7)

    # Row 1
    r1_y = y + card_h - 18
    r2_y = y + card_h - 38
    r3_y = y + card_h - 58

    # Col 1: Name & Department
    c.text("Student Name:", margin_x + 10, r1_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(student.get("full_name", "-"), margin_x + 75, r1_y, font="/F2", size=9.0, fill_rgb=c_dark)
    c.text("Department:", margin_x + 10, r2_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(student.get("department", "-"), margin_x + 75, r2_y, font="/F1", size=9.0, fill_rgb=c_dark)
    c.text("Semester:", margin_x + 10, r3_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(str(student.get("semester", "-")), margin_x + 75, r3_y, font="/F1", size=9.0, fill_rgb=c_dark)

    # Col 2: USN & Section & Academic Year
    c.text("Student USN:", margin_x + col_w + 10, r1_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(student.get("usn", "-"), margin_x + col_w + 75, r1_y, font="/F2", size=9.5, fill_rgb=c_navy)
    c.text("Section:", margin_x + col_w + 10, r2_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(student.get("section", "-"), margin_x + col_w + 75, r2_y, font="/F1", size=9.0, fill_rgb=c_dark)
    c.text("Academic Year:", margin_x + col_w + 10, r3_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(academic_year, margin_x + col_w + 75, r3_y, font="/F1", size=9.0, fill_rgb=c_dark)

    # Col 3: Overall Status & Requirement
    ov_pct = overall.get("percent")
    is_eligible = (ov_pct is not None and ov_pct >= threshold)
    badge_bg = c_green_bg if is_eligible else c_red_bg
    badge_fg = c_green if is_eligible else c_red
    status_label = "ELIGIBLE" if is_eligible else "SHORTAGE"

    c.text("Overall Status:", margin_x + col_w * 2 + 10, r1_y, font="/F2", size=8.5, fill_rgb=c_muted)
    # Badge
    c.rect(margin_x + col_w * 2 + 75, r1_y - 2, 65, 14, fill_rgb=badge_bg, stroke_rgb=badge_fg, line_width=0.8)
    c.text(status_label, margin_x + col_w * 2 + 75, r1_y + 1, font="/F2", size=8.0, fill_rgb=badge_fg, align="center", approx_width=65)

    c.text("Required %:", margin_x + col_w * 2 + 10, r2_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(f"{threshold:.0f}% Minimum", margin_x + col_w * 2 + 75, r2_y, font="/F1", size=9.0, fill_rgb=c_dark)
    c.text("Total Subjects:", margin_x + col_w * 2 + 10, r3_y, font="/F2", size=8.5, fill_rgb=c_muted)
    c.text(str(len(subjects)), margin_x + col_w * 2 + 75, r3_y, font="/F1", size=9.0, fill_rgb=c_dark)

    # 3. Analytics KPI Summary Cards
    y = y - 56
    kpi_h = 48
    kpi_w = (content_w - 20) / 5.0  # 5 cards with 5pt gap

    kpis = [
        ("Overall Attendance", f"{ov_pct:.1f}%" if ov_pct is not None else "0.0%", badge_fg),
        ("Classes Conducted", str(overall.get("held", 0)), c_navy),
        ("Classes Attended", str(overall.get("attended", 0)), c_green),
        ("Classes Absent", str(overall.get("absent", 0)), c_red),
        ("Shortage Subjects", str(sum(1 for s in subjects if s.get("percent") is not None and s.get("percent") < threshold)),
         c_red if any(s.get("percent") is not None and s.get("percent") < threshold for s in subjects) else c_green),
    ]

    for i, (title, val, val_col) in enumerate(kpis):
        kx = margin_x + i * (kpi_w + 5)
        c.rect(kx, y, kpi_w, kpi_h, fill_rgb=c_white, stroke_rgb=c_border, line_width=0.8)
        c.rect(kx, y + kpi_h - 3, kpi_w, 3, fill_rgb=val_col)
        c.text(title, kx, y + kpi_h - 16, font="/F2", size=7.5, fill_rgb=c_muted, align="center", approx_width=kpi_w)
        c.text(val, kx, y + 10, font="/F2", size=13.0, fill_rgb=val_col, align="center", approx_width=kpi_w)

    # 4. Subject-wise Attendance Table
    y = y - 26
    c.text("SUBJECT-WISE ATTENDANCE BREAKDOWN", margin_x, y, font="/F2", size=9.5, fill_rgb=c_navy)

    # Table layout
    # Columns:
    # 0: Sl.No (26pt)
    # 1: Code (65pt)
    # 2: Subject Name (170pt)
    # 3: Total Classes (56pt)
    # 4: Attended (54pt)
    # 5: Absent (50pt)
    # 6: Attendance % (56pt)
    # 7: Status (46pt)
    # Sum: 26 + 65 + 170 + 56 + 54 + 50 + 56 + 46 = 523pt!
    col_widths = [26, 65, 170, 56, 54, 50, 56, 46]
    headers = ["#", "Subject Code", "Subject Name", "Total Classes", "Attended", "Absent", "Attendance %", "Status"]

    y = y - 22
    th_h = 20
    # Header fill
    c.rect(margin_x, y, content_w, th_h, fill_rgb=c_navy)

    cur_x = margin_x
    for i, (h_title, w) in enumerate(zip(headers, col_widths)):
        align = "left" if i in (0, 1, 2) else "center"
        tx = cur_x + 4 if align == "left" else cur_x
        c.text(h_title, tx, y + 6, font="/F2", size=7.8, fill_rgb=c_white, align=align, approx_width=w if align != "left" else None)
        cur_x += w

    row_h = 19
    for idx, sub in enumerate(subjects, 1):
        y = y - row_h
        # New page check if content overflows
        if y < 90:
            c.new_page()
            y = 790.0
            # Redraw minimal table header on next page
            c.rect(margin_x, y, content_w, th_h, fill_rgb=c_navy)
            cur_x = margin_x
            for i, (h_title, w) in enumerate(zip(headers, col_widths)):
                align = "left" if i in (0, 1, 2) else "center"
                tx = cur_x + 4 if align == "left" else cur_x
                c.text(h_title, tx, y + 6, font="/F2", size=7.8, fill_rgb=c_white, align=align, approx_width=w if align != "left" else None)
                cur_x += w
            y = y - row_h

        bg_col = c_zebra if (idx % 2 == 0) else c_white
        c.rect(margin_x, y, content_w, row_h, fill_rgb=bg_col, stroke_rgb=c_border, line_width=0.4)

        pct = sub.get("attendance_percentage") if "attendance_percentage" in sub else sub.get("percent")
        pct_str = f"{pct:.1f}%" if pct is not None else "0.0%"
        sub_held = sub.get("total_classes", sub.get("held", 0))
        sub_att = sub.get("classes_attended", sub.get("attended", 0))
        sub_abs = sub.get("classes_absent", sub.get("absent", 0))
        code = sub.get("subject_code") or sub.get("code", "-")
        name = sub.get("subject_name") or sub.get("name", "-")

        sub_eligible = (pct is not None and pct >= threshold) if sub_held > 0 else True
        st_text = sub.get("status") or ("Eligible" if sub_eligible else "Shortage")
        st_col = c_green if (st_text == "Eligible") else c_red

        cur_x = margin_x
        # Col 0: Sl No
        c.text(str(idx), cur_x + 6, y + 5, font="/F1", size=8.0, fill_rgb=c_muted)
        cur_x += col_widths[0]

        # Col 1: Code
        c.text(code, cur_x + 4, y + 5, font="/F2", size=8.0, fill_rgb=c_dark)
        cur_x += col_widths[1]

        # Col 2: Name (truncated if too long)
        if len(name) > 34:
            name = name[:32] + ".."
        c.text(name, cur_x + 4, y + 5, font="/F1", size=8.0, fill_rgb=c_dark)
        cur_x += col_widths[2]

        # Col 3: Total classes
        c.text(str(sub_held), cur_x, y + 5, font="/F1", size=8.0, fill_rgb=c_dark, align="center", approx_width=col_widths[3])
        cur_x += col_widths[3]

        # Col 4: Classes attended
        c.text(str(sub_att), cur_x, y + 5, font="/F1", size=8.0, fill_rgb=c_green, align="center", approx_width=col_widths[4])
        cur_x += col_widths[4]

        # Col 5: Classes absent
        c.text(str(sub_abs), cur_x, y + 5, font="/F1", size=8.0, fill_rgb=c_red, align="center", approx_width=col_widths[5])
        cur_x += col_widths[5]

        # Col 6: Percentage
        c.text(pct_str, cur_x, y + 5, font="/F2", size=8.0, fill_rgb=st_col, align="center", approx_width=col_widths[6])
        cur_x += col_widths[6]

        # Col 7: Status
        # Small status badge
        badge_w = 40
        badge_h = 13
        bx = cur_x + (col_widths[7] - badge_w) / 2.0
        c.rect(bx, y + 3, badge_w, badge_h, fill_rgb=c_green_bg if sub_eligible else c_red_bg,
               stroke_rgb=st_col, line_width=0.5)
        c.text(st_text, bx, y + 5.5, font="/F2", size=7.0, fill_rgb=st_col, align="center", approx_width=badge_w)

    # Total / Summary Row at bottom of table
    y = y - row_h
    c.rect(margin_x, y, content_w, row_h, fill_rgb=c_navy_light, stroke_rgb=c_border, line_width=0.8)
    cur_x = margin_x
    c.text("TOTAL / OVERALL", cur_x + 8, y + 5, font="/F2", size=8.0, fill_rgb=c_navy)
    cur_x += col_widths[0] + col_widths[1] + col_widths[2]

    # Conducted
    c.text(str(overall.get("held", 0)), cur_x, y + 5, font="/F2", size=8.5, fill_rgb=c_navy, align="center", approx_width=col_widths[3])
    cur_x += col_widths[3]
    # Attended
    c.text(str(overall.get("attended", 0)), cur_x, y + 5, font="/F2", size=8.5, fill_rgb=c_green, align="center", approx_width=col_widths[4])
    cur_x += col_widths[4]
    # Absent
    c.text(str(overall.get("absent", 0)), cur_x, y + 5, font="/F2", size=8.5, fill_rgb=c_red, align="center", approx_width=col_widths[5])
    cur_x += col_widths[5]
    # Overall %
    c.text(f"{ov_pct:.1f}%" if ov_pct is not None else "0.0%", cur_x, y + 5, font="/F2", size=8.5, fill_rgb=badge_fg, align="center", approx_width=col_widths[6])
    cur_x += col_widths[6]
    # Overall status
    c.text(status_label, cur_x, y + 5, font="/F2", size=7.5, fill_rgb=badge_fg, align="center", approx_width=col_widths[7])

    # 5. Policy & Verification Notes
    y = y - 36
    c.rect(margin_x, y, content_w, 24, fill_rgb=c_zebra, stroke_rgb=c_border, line_width=0.5)
    c.text("* Note: Under VTU regulations, a minimum of 75% attendance in each subject is mandatory to appear for semester examinations.",
           margin_x + 8, y + 13, font="/F3", size=7.2, fill_rgb=c_dark)
    c.text("* System calculated attendance based on verified closed sessions and approved leave requests.",
           margin_x + 8, y + 4, font="/F3", size=7.2, fill_rgb=c_muted)

    # 6. Signature block
    y = y - 48
    sig_w = content_w / 3.0
    c.line(margin_x + 10, y + 16, margin_x + sig_w - 20, y + 16, stroke_rgb=c_muted, line_width=0.8)
    c.text("Student Signature", margin_x + 10, y + 4, font="/F2", size=8.0, fill_rgb=c_muted)

    c.line(margin_x + sig_w + 10, y + 16, margin_x + sig_w * 2 - 20, y + 16, stroke_rgb=c_muted, line_width=0.8)
    c.text("Faculty Advisor / Proctor", margin_x + sig_w + 10, y + 4, font="/F2", size=8.0, fill_rgb=c_muted)

    c.line(margin_x + sig_w * 2 + 10, y + 16, margin_x + content_w - 10, y + 16, stroke_rgb=c_muted, line_width=0.8)
    c.text("Head of Department", margin_x + sig_w * 2 + 10, y + 4, font="/F2", size=8.0, fill_rgb=c_muted)

    # 7. Document Footer
    c.line(margin_x, 30, margin_x + content_w, 30, stroke_rgb=c_border, line_width=0.5)
    c.text(f"Generated by {app_title} · MIT Thandavapura", margin_x, 20, font="/F1", size=7.0, fill_rgb=c_muted)
    c.text("Page 1 of 1", margin_x + content_w - 50, 20, font="/F1", size=7.0, fill_rgb=c_muted)

    return c.to_bytes()
