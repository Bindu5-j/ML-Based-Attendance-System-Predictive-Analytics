"""Builds Project_Viva_Complete.html and renders Project_Viva_Complete.pdf via headless Edge."""

import html
import re
import subprocess
import sys
from pathlib import Path

from qa_sections_1_to_5 import (
    ARCHITECTURE_SVG,
    EXISTING_VS_PROPOSED,
    SECTIONS_1_TO_5,
    THEORY_ESSAYS,
)
from qa_sections_6_to_9 import (
    DEMO_SEQUENCE,
    GLOSSARY,
    MISCONCEPTIONS,
    PITCH_ONE_MINUTE,
    RECOVERY_PLAYBOOK,
    SECTIONS_6_TO_9,
    SOURCE_MAP,
    SYNTH_BENCHMARK_TABLE,
)

OUT_DIR = Path(__file__).resolve().parent
HTML_PATH = OUT_DIR / "Project_Viva_Complete.html"
PDF_PATH = OUT_DIR / "Project_Viva_Complete.pdf"
EDGE_PATH = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def fmt(text: str) -> str:
    """HTML-escape text while converting `backticks` to inline <code> spans."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if len(p) >= 2 and p.startswith("`") and p.endswith("`"):
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
        else:
            out.append(html.escape(p))
    return "".join(out)


def badge_class(diff: str) -> str:
    d = diff.lower()
    if d == "easy":
        return "badge-easy"
    if d == "medium":
        return "badge-med"
    return "badge-tech"


CSS = """
@page {
  size: A4;
  margin: 16mm 13mm 17mm 13mm;
  @top-left {
    content: "ML BASED ATTENDANCE SYSTEM PREDICTIVE ANALYTICS";
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 7.5pt;
    font-weight: 600;
    color: #64748B;
  }
  @top-right {
    content: "Exam & Viva Q&A Handbook";
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 7.5pt;
    color: #64748B;
  }
  @bottom-left {
    content: "MIT Thandavapura · Source-Verified Against Repository";
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 7.5pt;
    color: #64748B;
  }
  @bottom-right {
    content: "Page " counter(page) " of " counter(pages);
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 8pt;
    font-weight: 700;
    color: #14213D;
  }
}
@page :first {
  margin: 12mm;
  @top-left { content: none; }
  @top-right { content: none; }
  @bottom-left { content: none; }
  @bottom-right { content: none; }
}
* { box-sizing: border-box; }
body {
  font-family: "Segoe UI", Arial, sans-serif;
  font-size: 9.3pt;
  line-height: 1.44;
  color: #1E293B;
  margin: 0;
  padding: 0;
  background: #FFFFFF;
}
code {
  font-family: Consolas, "Courier New", monospace;
  font-size: 8.3pt;
  background: #F1F5F9;
  color: #0F172A;
  padding: 0.8pt 3.5pt;
  border-radius: 3px;
  border: 0.5pt solid #E2E8F0;
}
.cover {
  page-break-after: always;
  border: 1.5pt solid #14213D;
  border-radius: 10px;
  padding: 18mm 14mm;
  min-height: 266mm;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: linear-gradient(180deg, #F8FAFC 0%, #FFFFFF 45%, #F0FDFA 100%);
}
.cover-tag {
  display: inline-block;
  background: #14213D;
  color: #FFFFFF;
  font-size: 8.5pt;
  font-weight: 700;
  letter-spacing: 0.8pt;
  padding: 4pt 10pt;
  border-radius: 4px;
}
.cover-title {
  font-size: 23pt;
  line-height: 1.18;
  font-weight: 800;
  color: #14213D;
  margin: 14pt 0 8pt 0;
}
.cover-sub {
  font-size: 12pt;
  font-weight: 600;
  color: #0F766E;
  margin: 0 0 14pt 0;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8pt;
  margin: 12pt 0;
}
.stat-box {
  background: #FFFFFF;
  border: 1pt solid #CBD5E1;
  border-top: 3pt solid #0F766E;
  border-radius: 6px;
  padding: 8pt;
}
.stat-val { font-size: 13pt; font-weight: 800; color: #14213D; }
.stat-lbl { font-size: 7.8pt; color: #475569; margin-top: 2pt; }
.callout {
  background: #FFFBEB;
  border: 1pt solid #F59E0B;
  border-left: 4pt solid #B45309;
  border-radius: 6px;
  padding: 9pt 11pt;
  margin: 10pt 0;
  break-inside: avoid;
}
.callout-teal {
  background: #F0FDFA;
  border: 1pt solid #99F6E4;
  border-left: 4pt solid #0F766E;
}
.callout-navy {
  background: #F1F5F9;
  border: 1pt solid #CBD5E1;
  border-left: 4pt solid #14213D;
}
h1 {
  font-size: 15pt;
  color: #14213D;
  border-bottom: 2pt solid #0F766E;
  padding-bottom: 4pt;
  margin: 14pt 0 8pt 0;
  break-after: avoid;
}
h2 {
  font-size: 11.5pt;
  color: #0F766E;
  margin: 12pt 0 5pt 0;
  break-after: avoid;
}
.toc-page { page-break-after: always; }
.toc-table { width: 100%; border-collapse: collapse; margin-top: 6pt; }
.toc-table th, .toc-table td {
  border-bottom: 0.7pt solid #E2E8F0;
  padding: 5.5pt 6pt;
  text-align: left;
  font-size: 9pt;
}
.toc-table th { background: #14213D; color: #FFFFFF; font-size: 8.5pt; }
.sec-banner {
  background: #14213D;
  color: #FFFFFF;
  padding: 8pt 11pt;
  border-radius: 6px;
  margin: 14pt 0 7pt 0;
  break-inside: avoid;
  break-after: avoid;
}
.sec-banner h1 {
  color: #FFFFFF;
  border: none;
  margin: 0;
  padding: 0;
  font-size: 13pt;
}
.sec-banner p { margin: 3pt 0 0 0; font-size: 8.5pt; color: #CBD5E1; }
.essay-box {
  border: 1pt solid #CBD5E1;
  border-left: 4pt solid #1D4ED8;
  border-radius: 6px;
  padding: 9pt 11pt;
  margin-bottom: 9pt;
  background: #F8FAFC;
  break-inside: avoid;
}
.essay-box h3 { margin: 0 0 5pt 0; color: #14213D; font-size: 10.5pt; }
.essay-label { font-weight: 700; color: #0F766E; font-size: 8.3pt; text-transform: uppercase; letter-spacing: 0.4pt; }
.qa-card {
  border: 0.8pt solid #CBD5E1;
  border-radius: 6px;
  padding: 7.5pt 10pt;
  margin-bottom: 7.5pt;
  background: #FFFFFF;
  break-inside: avoid;
  page-break-inside: avoid;
}
.qa-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8pt;
  margin-bottom: 4pt;
}
.qa-q {
  font-weight: 700;
  color: #14213D;
  font-size: 9.6pt;
  flex: 1;
}
.badge {
  font-size: 7.3pt;
  font-weight: 700;
  padding: 1.5pt 6pt;
  border-radius: 10px;
  white-space: nowrap;
}
.badge-easy { background: #DCFCE7; color: #166534; }
.badge-med { background: #FEF3C7; color: #92400E; }
.badge-tech { background: #DBEAFE; color: #1E40AF; }
.qa-short { margin: 0 0 3.5pt 0; color: #0F172A; }
.qa-short strong { color: #0F766E; }
.qa-detail { margin: 0 0 3pt 0; color: #334155; font-size: 8.9pt; }
.qa-ref { font-size: 7.8pt; color: #64748B; font-style: italic; margin: 0; }
table.data {
  width: 100%;
  border-collapse: collapse;
  margin: 7pt 0 11pt 0;
  font-size: 8.3pt;
}
table.data th, table.data td {
  border: 0.7pt solid #CBD5E1;
  padding: 4.5pt 6pt;
  text-align: left;
  vertical-align: top;
}
table.data th {
  background: #14213D;
  color: #FFFFFF;
  font-weight: 700;
}
table.data tr { break-inside: avoid; }
table.data tr:nth-child(even) td { background: #F8FAFC; }
.diagram-box {
  border: 1pt solid #CBD5E1;
  border-radius: 8px;
  padding: 8pt;
  background: #FFFFFF;
  margin: 8pt 0 12pt 0;
  break-inside: avoid;
}
.cheat-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8pt;
  margin-top: 6pt;
}
.cheat-card {
  border: 0.8pt solid #CBD5E1;
  border-radius: 6px;
  padding: 8pt;
  background: #F8FAFC;
  break-inside: avoid;
}
.cheat-card h4 { margin: 0 0 4pt 0; font-size: 9.2pt; color: #14213D; }
.cheat-card ul { margin: 0; padding-left: 14pt; font-size: 8.3pt; }
.cheat-card li { margin-bottom: 2.5pt; }
.page-break { page-break-before: always; }
"""


def build_html() -> tuple[str, int]:
    all_sections = SECTIONS_1_TO_5 + SECTIONS_6_TO_9
    total_q = sum(len(s["questions"]) for s in all_sections)

    parts = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Project Viva &amp; Exam Handbook — ML Based Attendance System Predictive Analytics</title>
<style>{CSS}</style>
</head>
<body>
"""]

    # ---------------- COVER PAGE ----------------
    parts.append(f"""
<div class="cover">
  <div>
    <span class="cover-tag">MIT THANDAVAPURA · MAJOR PROJECT VIVA &amp; EXAM HANDBOOK</span>
    <h1 class="cover-title" style="border:none;">ML BASED ATTENDANCE SYSTEM PREDICTIVE ANALYTICS</h1>
    <p class="cover-sub">Complete Source-Verified Guide: Theory Essays, 166 Viva Questions, Math Walkthroughs, Benchmarks, System Flows &amp; Live Demo Playbook</p>
    <div class="stat-grid">
      <div class="stat-box"><div class="stat-val">{total_q} Q&amp;As</div><div class="stat-lbl">Easy → Deep Technical Follow-ups</div></div>
      <div class="stat-box"><div class="stat-val">18 Tables</div><div class="stat-lbl">MySQL Schema + 16 FastAPI Routers</div></div>
      <div class="stat-box"><div class="stat-val">3 Clients</div><div class="stat-lbl">React 19 Web + Android Room + REST</div></div>
      <div class="stat-box"><div class="stat-val">134 Tests</div><div class="stat-lbl">122 Backend (1 skip) + 12 Android JUnit</div></div>
    </div>
    <div class="callout">
      <strong>Strict Verification &amp; Academic Honesty Disclosure (Verified Directly on Codebase):</strong>
      <ul style="margin:5pt 0 0 0;padding-left:15pt;font-size:8.6pt;">
        <li><strong>Live Attendance DB State:</strong> MySQL currently holds <code>27</code> students, <code>14</code> subjects, <code>34</code> SFace embeddings (512B each), <code>82</code> closed sessions, <code>856</code> verified attendance rows, and <code>1,875</code> separate <code>SYNTHETIC_TEST_DATA</code> rows.</li>
        <li><strong>Trained ML File Status:</strong> <code>backend/ml/risk_model.joblib</code> does <strong>not</strong> exist on disk yet (only <code>2</code> finished real subject histories vs <code>40</code>-snapshot minimum); live deployment serves the transparent baseline formula (<code>0.6 × recent + 0.4 × overall</code>). Reproducible metrics in Section 6 come from <code>model_lab.py</code> on <code>synthetic(300, seed=7)</code>.</li>
        <li><strong>Passive Liveness Status:</strong> <code>MiniFASNetV2.onnx</code> on disk exports symbolic shape <code>['batch_size', 3, 80, 80]</code> while <code>passive_liveness.py</code> checks strict <code>[1, 3, 80, 80]</code>, failing closed (HTTP 503) at runtime until aligned. API tests verify recognition using <code>FakeLiveness</code>.</li>
      </ul>
    </div>
  </div>
  <div style="border-top:1pt solid #CBD5E1;padding-top:10pt;font-size:8.6pt;color:#475569;">
    <strong>Source Root:</strong> <code>C:\\Projects\\ml-attendance-system</code> &nbsp;|&nbsp;
    <strong>Handbook Location:</strong> <code>C:\\Projects\\ml-attendance-system\\docs\\viva\\Project_Viva_Complete.pdf</code><br/>
    Every file path, SQL constraint, algorithm, metric, and UI rule in this handbook was audited directly from source code and runtime inspection without altering project code or database records.
  </div>
</div>
""")

    # ---------------- TABLE OF CONTENTS + ARCH DIAGRAM ----------------
    parts.append("""
<div class="toc-page">
  <h1>Table of Contents &amp; Exam Navigation</h1>
  <table class="toc-table">
    <thead><tr><th style="width:22%;">Part / Section</th><th style="width:54%;">Coverage</th><th style="width:24%;">Items / Questions</th></tr></thead>
    <tbody>
      <tr><td><strong>Part A · Theory Exam</strong></td><td>5 Short + Long Exam Essays (Intro, Objectives, Methodology, Architecture, Results) &amp; System Comparison</td><td>5 Essays + Table</td></tr>
      <tr><td><strong>Part B · Architecture</strong></td><td>Labeled Full-Stack System Architecture Diagram &amp; Data/Control Flows</td><td>SVG Diagram</td></tr>
      <tr><td><strong>Section 1</strong></td><td>Project Overview, Roles, Scope, Startup &amp; Known Limitations</td><td>Q1 – Q18 (18 Qs)</td></tr>
      <tr><td><strong>Section 2</strong></td><td>Algorithms, Libraries &amp; Code Walkthrough (YuNet, SFace, RF, Binomial, OCR, Security)</td><td>Q19 – Q38 (20 Qs)</td></tr>
      <tr><td><strong>Section 3</strong></td><td>Face Recognition &amp; Image Processing (Pixels, Bytes, JPEG vs Raw, Embeddings, Liveness)</td><td>Q39 – Q58 (20 Qs)</td></tr>
      <tr><td><strong>Section 4</strong></td><td>Datasets, Live MySQL Balances, Leakage Prevention &amp; Synthetic Data Isolation</td><td>Q59 – Q74 (16 Qs)</td></tr>
      <tr><td><strong>Section 5</strong></td><td>Predictive Analytics Formulas, Risk Classification &amp; Worked Numerical Examples</td><td>Q75 – Q92 (18 Qs)</td></tr>
      <tr><td><strong>Section 6</strong></td><td>Accuracy, Metrics, Confusion Matrix Worked Example &amp; Synthetic Benchmark Table</td><td>Q93 – Q108 (16 Qs)</td></tr>
      <tr><td><strong>Section 7</strong></td><td>Full-Stack Engineering (React 19, FastAPI, MySQL, Smart Timetable, Reports, Android Room Offline)</td><td>Q109 – Q132 (24 Qs)</td></tr>
      <tr><td><strong>Section 8</strong></td><td>Testing Suites, Security Controls, Startup Commands &amp; 5-Minute Live Demo Playbook</td><td>Q133 – Q150 (18 Qs)</td></tr>
      <tr><td><strong>Section 9</strong></td><td>Challenging Examiner Follow-Ups, 1-Min Spoken Pitch &amp; Misconceptions vs Code Truth</td><td>Q151 – Q166 (16 Qs)</td></tr>
      <tr><td><strong>Appendices</strong></td><td>Last-Minute Revision Sheet, Technical Glossary (15 terms) &amp; Compact Source Map</td><td>Quick Reference</td></tr>
    </tbody>
  </table>
  <h2>System Architecture Diagram (Source-Verified)</h2>
  <div class="diagram-box">
""")
    parts.append(ARCHITECTURE_SVG)
    parts.append("""
  </div>
  <h2>Verified Technology Stack Summary</h2>
  <table class="data">
    <thead><tr><th style="width:18%;">Layer</th><th style="width:36%;">Technologies &amp; Libraries</th><th style="width:46%;">Exact Role in Project</th></tr></thead>
    <tbody>
      <tr><td><strong>Web Portal</strong></td><td>React <code>19.0</code>, Vite <code>7.0</code>, custom SVG &amp; hash router</td><td>Admin &amp; Faculty UI, live camera frame capture, timetable import, analytics &amp; exports</td></tr>
      <tr><td><strong>Mobile App</strong></td><td>Android Java <code>17</code> (API 24–35), Material 3, Room <code>2.6.1</code>, WorkManager <code>2.9.1</code></td><td>Offline-first Student app (8 cached entities, AES-GCM Keystore JWT, Canvas charts)</td></tr>
      <tr><td><strong>Backend API</strong></td><td>FastAPI <code>>=0.115</code>, Uvicorn, SQLAlchemy <code>2.0.30</code>, PyJWT, PBKDF2</td><td>16 REST routers, RBAC + section <code>Scope</code>, background SMS/OCR tasks, report builders</td></tr>
      <tr><td><strong>Vision &amp; ML</strong></td><td>OpenCV DNN (YuNet, SFace), ONNX Runtime <code>1.18+</code> (MiniFASNetV2), scikit-learn <code>1.4+</code></td><td>128-D embeddings (512B), 5-frame liveness gate, 5-model attendance shortage comparison</td></tr>
      <tr><td><strong>Docs &amp; Alerts</strong></td><td><code>pdfplumber</code>, <code>pypdfium2</code>, Tesseract OCR, <code>openpyxl</code>, Fast2SMS / Mock</td><td>Multi-format timetable extraction, certificate tampering forensics + ELA, SMS alerts</td></tr>
      <tr><td><strong>Database</strong></td><td>MySQL 8 (live <code>mysql</code> via PyMySQL); SQLite (test isolation &amp; Android Room)</td><td>18 normalized relational tables with strict <code>UNIQUE</code> guards &amp; synthetic isolation</td></tr>
    </tbody>
  </table>
</div>
""")

    # ---------------- PART A: WRITTEN THEORY EXAM ANSWERS ----------------
    parts.append("""
<h1>Part A · Written Theory Exam Model Answers (Short &amp; Long Formats)</h1>
<p style="margin-top:0;">Use the <strong>Short Answer</strong> for 2-mark / quick viva openings and the <strong>Long Answer</strong> for 8–10 mark university written exams.</p>
""")
    for essay in THEORY_ESSAYS:
        parts.append(f"""
<div class="essay-box">
  <h3>{fmt(essay['title'])}</h3>
  <p style="margin:0 0 4pt 0;"><span class="essay-label">Short Exam / Viva Answer:</span> {fmt(essay['short'])}</p>
  <p style="margin:0;"><span class="essay-label">Detailed Written Exam Answer:</span> {fmt(essay['long'])}</p>
</div>
""")

    parts.append("""
<h2>Existing System vs. Proposed System</h2>
<table class="data">
  <thead><tr><th style="width:18%;">Dimension</th><th style="width:38%;">Existing / Traditional System</th><th style="width:44%;">Proposed System (Verified Implementation)</th></tr></thead>
  <tbody>
""")
    for dim, old, new in EXISTING_VS_PROPOSED:
        parts.append(f"    <tr><td><strong>{fmt(dim)}</strong></td><td>{fmt(old)}</td><td>{fmt(new)}</td></tr>\n")
    parts.append("  </tbody>\n</table>\n")

    # ---------------- PART B: SECTIONS 1 TO 9 Q&As ----------------
    for sec in all_sections:
        parts.append(f"""
<div class="sec-banner" id="{sec['id']}">
  <h1>{fmt(sec['title'])}</h1>
  <p>{fmt(sec['intro'])}</p>
</div>
""")
        # Insert benchmark table cleanly at start of Section 6
        if sec["id"] == "sec6":
            parts.append("""
<div class="callout callout-teal">
  <strong>Reproducible In-Memory ML Benchmark (<code>model_lab.py</code> on <code>synthetic(300, seed=7)</code> — Demo Only, Not Live Students):</strong>
  <p style="margin:3pt 0 5pt 0;font-size:8.4pt;">12,000 early-to-end snapshots (225 training students / 75 test students, 35.3% shortage share, 5-fold GroupKFold CV). Real DB model <code>risk_model.joblib</code> is absent on disk.</p>
  <table class="data" style="margin:0;">
    <thead><tr><th>Model</th><th>CV F1</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>ROC-AUC</th><th>MAE / RMSE / R²</th><th>Status</th></tr></thead>
    <tbody>
""")
            for row in SYNTH_BENCHMARK_TABLE:
                cells = "".join(f"<td>{fmt(c)}</td>" for c in row)
                parts.append(f"      <tr>{cells}</tr>\n")
            parts.append("    </tbody>\n  </table>\n</div>\n")

        for q in sec["questions"]:
            bcls = badge_class(q["difficulty"])
            detail_html = f'<p class="qa-detail">{fmt(q["detail"])}</p>' if q["detail"] else ""
            ref_html = f'<p class="qa-ref">Verified in: {fmt(q["code_ref"])}</p>' if q["code_ref"] else ""
            parts.append(f"""
<div class="qa-card">
  <div class="qa-head">
    <div class="qa-q">Q{q['num']}. {fmt(q['question'])}</div>
    <span class="badge {bcls}">{html.escape(q['difficulty'])}</span>
  </div>
  <p class="qa-short"><strong>Short answer:</strong> {fmt(q['short'])}</p>
  {detail_html}
  {ref_html}
</div>
""")

    # ---------------- PART C: DEMO PLAYBOOK, PITCH, CHEAT SHEET, GLOSSARY & SOURCE MAP ----------------
    parts.append("""
<div class="page-break"></div>
<h1>Examiner Readiness: 1-Minute Spoken Pitch &amp; Live 5-Minute Expo Demo</h1>
<div class="callout callout-navy">
  <strong>1-Minute Spoken Project Introduction (Memorize This Flow):</strong>
  <p style="margin:4pt 0 0 0;">""" + fmt(PITCH_ONE_MINUTE) + """</p>
</div>

<h2>5-Minute Live Expo Demo Sequence</h2>
<table class="data">
  <thead><tr><th style="width:13%;">Time</th><th style="width:20%;">Stage</th><th style="width:37%;">Exact Action</th><th style="width:30%;">Expected Verified Output</th></tr></thead>
  <tbody>
""")
    for t, stage, action, out in DEMO_SEQUENCE:
        parts.append(f"    <tr><td><strong>{fmt(t)}</strong></td><td><strong>{fmt(stage)}</strong></td><td>{fmt(action)}</td><td>{fmt(out)}</td></tr>\n")
    parts.append("  </tbody>\n</table>\n")

    parts.append("""
<h2>Demo Recovery Playbook (If Something Fails Live)</h2>
<table class="data">
  <thead><tr><th style="width:32%;">Failure Scenario</th><th style="width:68%;">Immediate Safe Recovery Action</th></tr></thead>
  <tbody>
""")
    for fail, fix in RECOVERY_PLAYBOOK:
        parts.append(f"    <tr><td><strong>{fmt(fail)}</strong></td><td>{fmt(fix)}</td></tr>\n")
    parts.append("  </tbody>\n</table>\n")

    parts.append("""
<h2>Common Misconceptions vs. Verified Code Truth</h2>
<table class="data">
  <thead><tr><th style="width:42%;">Common Misconception</th><th style="width:58%;">Actual Codebase Truth</th></tr></thead>
  <tbody>
""")
    for myth, truth in MISCONCEPTIONS:
        parts.append(f"    <tr><td>{fmt(myth)}</td><td>{fmt(truth)}</td></tr>\n")
    parts.append("  </tbody>\n</table>\n")

    parts.append("""
<h2>Last-Minute Quick-Revision Sheet</h2>
<div class="cheat-grid">
  <div class="cheat-card">
    <h4>Exact Attendance &amp; Prediction Formulas</h4>
    <ul>
      <li><strong>Rate:</strong> <code>attended / held × 100</code> (closed sessions only)</li>
      <li><strong>Excused Default:</strong> <code>excluded</code> (omitted from numerator &amp; denominator)</li>
      <li><strong>Baseline Expected:</strong> <code>0.6 × last5_rate + 0.4 × overall_rate</code></li>
      <li><strong>Projected %:</strong> <code>(attended + expected × rem) / (held + rem) × 100</code></li>
      <li><strong>Classes Needed:</strong> <code>ceil((T × held - 100 × attended) / (100 - T))</code></li>
      <li><strong>Can Miss:</strong> <code>floor(100 × attended / T - held)</code></li>
    </ul>
  </div>
  <div class="cheat-card">
    <h4>Critical Thresholds &amp; Constants</h4>
    <ul>
      <li><strong>SFace Cosine Cutoff:</strong> <code>0.363</code>; tie margin: <code>0.05</code></li>
      <li><strong>Embedding Size:</strong> <code>128 floats × 4B = 512 bytes</code> (no photos)</li>
      <li><strong>Quality Gates:</strong> face <code>>= 60px</code>, gray <code>45..225</code>, blur var <code>>= 20</code></li>
      <li><strong>Liveness Target:</strong> <code>5</code> frames, <code>>= 4</code> live <code>>= 0.90</code>, spread <code><= 0.25</code></li>
      <li><strong>Patterns:</strong> <code>>= 3</code> classes, <code>>= 40%</code> absent, <code>+25%</code> gap, <code>p &lt; 0.01</code></li>
      <li><strong>Security:</strong> PBKDF2 <code>600k</code>, 5-fail 300s lock, JWT <code>8h</code>, GCM Keystore</li>
    </ul>
  </div>
</div>

<h1>Technical Glossary</h1>
<table class="data">
  <thead><tr><th style="width:24%;">Term</th><th style="width:76%;">Concise Project-Specific Definition</th></tr></thead>
  <tbody>
""")
    for term, defn in GLOSSARY:
        parts.append(f"    <tr><td><strong>{fmt(term)}</strong></td><td>{fmt(defn)}</td></tr>\n")
    parts.append("  </tbody>\n</table>\n")

    parts.append("""
<h1>Compact Source Map (Claim → Project File &amp; Symbols)</h1>
<table class="data">
  <thead><tr><th style="width:32%;">System Claim / Feature</th><th style="width:38%;">Exact File Path(s)</th><th style="width:30%;">Key Symbols / Functions</th></tr></thead>
  <tbody>
""")
    for feat, fpath, syms in SOURCE_MAP:
        parts.append(f"    <tr><td>{fmt(feat)}</td><td><code>{html.escape(fpath)}</code></td><td><code>{html.escape(syms)}</code></td></tr>\n")
    parts.append("  </tbody>\n</table>\n</body>\n</html>\n")

    return "".join(parts), total_q


def main() -> None:
    html_text, total_q = build_html()
    HTML_PATH.write_text(html_text, encoding="utf-8")
    print(f"Wrote {HTML_PATH} ({total_q} questions)")

    if not EDGE_PATH.exists():
        sys.exit(f"Edge not found at {EDGE_PATH}")

    cmd = [
        str(EDGE_PATH),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_PATH}",
        HTML_PATH.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0 or not PDF_PATH.exists():
        sys.exit(f"PDF export failed ({res.returncode}): {res.stderr}")
    print(f"Generated {PDF_PATH} ({PDF_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
