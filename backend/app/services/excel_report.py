"""Excel (.xlsx) and CSV report generation for Student Attendance Reports."""
import csv
from datetime import datetime
import io
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def generate_student_attendance_excel(report: dict, college_name: str = "MIT Thandavapura",
                                      app_title: str = "ML BASED ATTENDANCE SYSTEM PREDICTIVE ANALYTICS") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Attendance Report"
    ws.views.sheetView[0].showGridLines = True

    # Styling definitions
    font_title = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Calibri", size=10, bold=True, color="E0E7FF")
    font_section = Font(name="Calibri", size=11, bold=True, color="1E3A8A")
    font_meta_label = Font(name="Calibri", size=10, bold=True, color="4B5563")
    font_meta_val = Font(name="Calibri", size=10, bold=False, color="111827")
    font_th = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_tb = Font(name="Calibri", size=10, bold=False, color="1F2937")
    font_tb_bold = Font(name="Calibri", size=10, bold=True, color="1F2937")

    fill_navy = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    fill_blue_light = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
    fill_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    fill_total = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")

    fill_green = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    font_green = Font(name="Calibri", size=10, bold=True, color="166534")

    fill_red = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    font_red = Font(name="Calibri", size=10, bold=True, color="991B1B")

    thin_border_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)
    border_header = Border(left=thin_border_side, right=thin_border_side,
                           top=Side(style="medium", color="1E3A8A"), bottom=Side(style="medium", color="1E3A8A"))

    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    student = report
    overall = student.get("overall", {})
    threshold = student.get("threshold", 75.0)
    subjects = student.get("subjects", [])
    academic_year = student.get("academic_year", "2026 - 2027")
    generated_at = student.get("generated_at") or datetime.now().strftime("%d-%b-%Y %I:%M %p")

    # 1. College Header
    ws.merge_cells("A1:G1")
    ws["A1"] = "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA"
    ws["A1"].font = font_title
    ws["A1"].fill = fill_navy
    ws["A1"].alignment = align_center

    ws.merge_cells("A2:G2")
    dept = student.get("department", "CSE").upper()
    ws["A2"] = f"DEPARTMENT OF {dept} · VTU BELAGAVI AFFILIATED"
    ws["A2"].font = font_subtitle
    ws["A2"].fill = fill_navy
    ws["A2"].alignment = align_center

    ws.merge_cells("A3:G3")
    ws["A3"] = f"{app_title} — STUDENT ATTENDANCE REPORT"
    ws["A3"].font = font_subtitle
    ws["A3"].fill = fill_navy
    ws["A3"].alignment = align_center

    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 18
    ws.row_dimensions[4].height = 10

    # 2. Student Metadata Box
    meta_rows = [
        [("Student Name", student.get("full_name", "-")), ("USN", student.get("usn", "-")), ("Academic Year", academic_year)],
        [("Department", student.get("department", "-")), ("Semester", str(student.get("semester", "-"))), ("Section", student.get("section", "-"))],
        [("Report Date", generated_at), ("Required Attendance", f"{threshold:.0f}%"),
         ("Overall Status", "ELIGIBLE" if (overall.get("percent") or 0) >= threshold else "SHORTAGE")]
    ]

    cur_r = 5
    for r_idx, row in enumerate(meta_rows):
        # A, B | C, D | E, F, G
        # Pair 1: A=label, B=val
        ws.cell(cur_r, 1, row[0][0]).font = font_meta_label
        ws.cell(cur_r, 1).fill = fill_blue_light
        ws.cell(cur_r, 1).border = border_cell
        ws.cell(cur_r, 2, row[0][1]).font = font_meta_val
        ws.cell(cur_r, 2).fill = fill_blue_light
        ws.cell(cur_r, 2).border = border_cell

        # Pair 2: C=label, D=val
        ws.cell(cur_r, 3, row[1][0]).font = font_meta_label
        ws.cell(cur_r, 3).fill = fill_blue_light
        ws.cell(cur_r, 3).border = border_cell
        ws.cell(cur_r, 4, row[1][1]).font = font_meta_val
        ws.cell(cur_r, 4).fill = fill_blue_light
        ws.cell(cur_r, 4).border = border_cell

        # Pair 3: E=label, F..G=val
        ws.cell(cur_r, 5, row[2][0]).font = font_meta_label
        ws.cell(cur_r, 5).fill = fill_blue_light
        ws.cell(cur_r, 5).border = border_cell

        val_cell = ws.cell(cur_r, 6, row[2][1])
        ws.merge_cells(start_row=cur_r, start_column=6, end_row=cur_r, end_column=7)
        for col_i in (6, 7):
            ws.cell(cur_r, col_i).fill = fill_blue_light
            ws.cell(cur_r, col_i).border = border_cell

        if row[2][0] == "Overall Status":
            is_ok = row[2][1] == "ELIGIBLE"
            val_cell.font = font_green if is_ok else font_red
            val_cell.fill = fill_green if is_ok else fill_red
            val_cell.alignment = align_center
        else:
            val_cell.font = font_meta_val

        ws.row_dimensions[cur_r].height = 20
        cur_r += 1

    cur_r += 1

    # 3. Summary Analytics Box
    ov_pct = overall.get("percent")
    kpis = [
        ("Overall Attendance", f"{ov_pct:.1f}%" if ov_pct is not None else "0.0%"),
        ("Conducted Classes", overall.get("held", 0)),
        ("Attended Classes", overall.get("attended", 0)),
        ("Absent Classes", overall.get("absent", 0)),
        ("Total Subjects", len(subjects)),
        ("Shortage Subjects", sum(1 for s in subjects if s.get("percent") is not None and s.get("percent") < threshold)),
        ("Eligible Subjects", sum(1 for s in subjects if s.get("percent") is not None and s.get("percent") >= threshold)),
    ]

    for c_idx, (lbl, val) in enumerate(kpis, 1):
        c1 = ws.cell(cur_r, c_idx, lbl)
        c1.font = font_meta_label
        c1.alignment = align_center
        c1.border = border_cell
        c1.fill = fill_blue_light

        c2 = ws.cell(cur_r + 1, c_idx, val)
        c2.font = font_section
        c2.alignment = align_center
        c2.border = border_cell
        c2.fill = fill_zebra

    ws.row_dimensions[cur_r].height = 18
    ws.row_dimensions[cur_r + 1].height = 22
    cur_r += 3

    # 4. Table Header
    headers = ["Subject Code", "Subject Name", "Total Classes", "Classes Attended", "Classes Absent", "Attendance %", "Status"]
    for c_idx, h in enumerate(headers, 1):
        cell = ws.cell(cur_r, c_idx, h)
        cell.font = font_th
        cell.fill = fill_navy
        cell.alignment = align_center if c_idx not in (1, 2) else align_left
        cell.border = border_header

    ws.row_dimensions[cur_r].height = 24
    cur_r += 1

    # Table rows
    start_data_row = cur_r
    for idx, sub in enumerate(subjects):
        pct = sub.get("attendance_percentage") if "attendance_percentage" in sub else sub.get("percent")
        pct_val = (pct / 100.0) if pct is not None else 0.0
        sub_held = sub.get("total_classes", sub.get("held", 0))
        sub_att = sub.get("classes_attended", sub.get("attended", 0))
        sub_abs = sub.get("classes_absent", sub.get("absent", 0))
        code = sub.get("subject_code") or sub.get("code", "-")
        name = sub.get("subject_name") or sub.get("name", "-")
        is_eligible = (pct is not None and pct >= threshold) if sub_held > 0 else True
        st_text = sub.get("status") or ("Eligible" if is_eligible else "Shortage")

        row_fill = fill_zebra if idx % 2 == 1 else PatternFill(fill_type=None)

        # 1: Code
        c = ws.cell(cur_r, 1, code)
        c.font = font_tb_bold
        c.alignment = align_left
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 2: Name
        c = ws.cell(cur_r, 2, name)
        c.font = font_tb
        c.alignment = align_left
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 3: Total Classes
        c = ws.cell(cur_r, 3, sub_held)
        c.font = font_tb
        c.alignment = align_center
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 4: Attended
        c = ws.cell(cur_r, 4, sub_att)
        c.font = font_tb
        c.alignment = align_center
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 5: Absent
        c = ws.cell(cur_r, 5, sub_abs)
        c.font = font_tb
        c.alignment = align_center
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 6: Percentage
        c = ws.cell(cur_r, 6, pct_val)
        c.number_format = "0.0%"
        c.font = font_tb_bold
        c.alignment = align_center
        c.border = border_cell
        if row_fill.fill_type: c.fill = row_fill

        # 7: Status
        c = ws.cell(cur_r, 7, st_text)
        c.font = font_green if is_eligible else font_red
        c.fill = fill_green if is_eligible else fill_red
        c.alignment = align_center
        c.border = border_cell

        ws.row_dimensions[cur_r].height = 20
        cur_r += 1

    # Total Row
    ws.cell(cur_r, 1, "Overall Total").font = font_tb_bold
    ws.cell(cur_r, 1).border = border_cell
    ws.cell(cur_r, 1).fill = fill_total

    ws.cell(cur_r, 2, f"{len(subjects)} Subjects").font = font_tb
    ws.cell(cur_r, 2).border = border_cell
    ws.cell(cur_r, 2).fill = fill_total

    # Held
    c = ws.cell(cur_r, 3, overall.get("held", 0))
    c.font = font_tb_bold; c.alignment = align_center; c.border = border_cell; c.fill = fill_total

    # Attended
    c = ws.cell(cur_r, 4, overall.get("attended", 0))
    c.font = font_tb_bold; c.alignment = align_center; c.border = border_cell; c.fill = fill_total

    # Absent
    c = ws.cell(cur_r, 5, overall.get("absent", 0))
    c.font = font_tb_bold; c.alignment = align_center; c.border = border_cell; c.fill = fill_total

    # Overall %
    c = ws.cell(cur_r, 6, (ov_pct / 100.0) if ov_pct is not None else 0.0)
    c.number_format = "0.0%"
    c.font = font_tb_bold; c.alignment = align_center; c.border = border_cell; c.fill = fill_total

    # Overall status
    ov_eligible = (ov_pct is not None and ov_pct >= threshold)
    c = ws.cell(cur_r, 7, "Eligible" if ov_eligible else "Shortage")
    c.font = font_green if ov_eligible else font_red
    c.fill = fill_green if ov_eligible else fill_red
    c.alignment = align_center; c.border = border_cell

    ws.row_dimensions[cur_r].height = 22
    cur_r += 2

    # Notes
    ws.merge_cells(start_row=cur_r, start_column=1, end_row=cur_r, end_column=7)
    ws.cell(cur_r, 1, f"* Minimum attendance requirement: {threshold:.0f}%. Students below this threshold are placed under attendance shortage.").font = font_meta_label
    ws.row_dimensions[cur_r].height = 18

    # Set column widths
    widths = [16, 32, 14, 16, 14, 15, 14]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_student_attendance_csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)

    student = report
    overall = student.get("overall", {})
    threshold = student.get("threshold", 75.0)
    subjects = student.get("subjects", [])
    academic_year = student.get("academic_year", "2026 - 2027")

    w.writerow(["Student Attendance Report"])
    w.writerow(["Student Name", student.get("full_name", "")])
    w.writerow(["USN", student.get("usn", "")])
    w.writerow(["Department", student.get("department", "")])
    w.writerow(["Semester", student.get("semester", "")])
    w.writerow(["Section", student.get("section", "")])
    w.writerow(["Academic Year", academic_year])
    w.writerow(["Overall Percentage", f"{overall.get('percent', 0.0):.1f}%"])
    w.writerow(["Overall Status", "Eligible" if (overall.get("percent") or 0) >= threshold else "Shortage"])
    w.writerow([])
    w.writerow(["Subject Code", "Subject Name", "Total Classes", "Classes Attended", "Classes Absent", "Attendance Percentage", "Status"])

    for s in subjects:
        pct = s.get("attendance_percentage") if "attendance_percentage" in s else s.get("percent")
        pct_str = f"{pct:.1f}%" if pct is not None else "0.0%"
        sub_held = s.get("total_classes", s.get("held", 0))
        sub_att = s.get("classes_attended", s.get("attended", 0))
        sub_abs = s.get("classes_absent", s.get("absent", 0))
        code = s.get("subject_code") or s.get("code", "")
        name = s.get("subject_name") or s.get("name", "")
        is_eligible = (pct is not None and pct >= threshold) if sub_held > 0 else True
        st = s.get("status") or ("Eligible" if is_eligible else "Shortage")
        w.writerow([code, name, sub_held, sub_att, sub_abs, pct_str, st])

    w.writerow([])
    w.writerow(["Total", f"{len(subjects)} Subjects", overall.get("held", 0), overall.get("attended", 0), overall.get("absent", 0),
                f"{overall.get('percent', 0.0):.1f}%", "Eligible" if (overall.get("percent") or 0) >= threshold else "Shortage"])

    return buf.getvalue()
