"""Viva Handbook Content Part 1: Sections 1 to 5 (Q1-Q92) + Theory Exam Essays + Architecture SVG."""

ARCHITECTURE_SVG = """
<svg viewBox="0 0 760 430" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-width:720px;height:auto;display:block;margin:10px auto;">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
    </marker>
    <marker id="arrow-teal" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0F766E"/>
    </marker>
  </defs>

  <!-- Outer System Boundary -->
  <rect x="6" y="6" width="748" height="418" rx="12" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="20" y="26" font-size="11" font-weight="700" fill="#14213D">SYSTEM ARCHITECTURE — ML BASED ATTENDANCE SYSTEM PREDICTIVE ANALYTICS</text>

  <!-- Client Tier -->
  <rect x="20" y="42" width="220" height="115" rx="8" fill="#EFF6FF" stroke="#1D4ED8" stroke-width="1.4"/>
  <text x="32" y="62" font-size="11" font-weight="700" fill="#1E3A8A">1. React 19 + Vite 7 Web Portal</text>
  <text x="32" y="78" font-size="9.5" fill="#334155">• Admin &amp; Faculty (Students blocked)</text>
  <text x="32" y="92" font-size="9.5" fill="#334155">• Live Webcam (1280×720, 5 frames/2s)</text>
  <text x="32" y="106" font-size="9.5" fill="#334155">• Smart Timetable Import &amp; Clash Check</text>
  <text x="32" y="120" font-size="9.5" fill="#334155">• Reports (PDF/XLSX/CSV), Models, Leaves</text>
  <text x="32" y="136" font-size="8.5" font-style="italic" fill="#475569">web/src/App.jsx · api.js (Bearer JWT)</text>

  <rect x="520" y="42" width="220" height="115" rx="8" fill="#ECFEFF" stroke="#0F766E" stroke-width="1.4"/>
  <text x="532" y="62" font-size="11" font-weight="700" fill="#0F766E">2. Android Java Offline-First App</text>
  <text x="532" y="78" font-size="9.5" fill="#334155">• Students only (API 24–35, Material 3)</text>
  <text x="532" y="92" font-size="9.5" fill="#334155">• Room DB v3 (8 entities, ownerUsn isolated)</text>
  <text x="532" y="106" font-size="9.5" fill="#334155">• WorkManager Sync + NoticeJobService</text>
  <text x="532" y="120" font-size="9.5" fill="#334155">• TokenCipher (AES-GCM Android Keystore)</text>
  <text x="532" y="136" font-size="8.5" font-style="italic" fill="#475569">android/.../AttendanceRepository.java</text>

  <!-- Backend API Tier -->
  <rect x="200" y="182" width="360" height="122" rx="8" fill="#FFFFFF" stroke="#14213D" stroke-width="1.6"/>
  <text x="214" y="202" font-size="11.5" font-weight="700" fill="#14213D">3. FastAPI Backend Tier (16 Routers under /api/*)</text>
  <text x="214" y="218" font-size="9" fill="#334155">• Security: PBKDF2-SHA256 (600k), HS256 JWT (8h), 5-fail lockout, Scope RBAC</text>

  <!-- Internal Services Boxes -->
  <rect x="212" y="226" width="106" height="66" rx="5" fill="#F1F5F9" stroke="#64748B" stroke-width="1"/>
  <text x="220" y="241" font-size="9" font-weight="700" fill="#0F172A">Vision &amp; Liveness</text>
  <text x="220" y="254" font-size="8" fill="#334155">YuNet (ONNX)</text>
  <text x="220" y="266" font-size="8" fill="#334155">SFace 128-d (ONNX)</text>
  <text x="220" y="278" font-size="8" fill="#991B1B">MiniFASNetV2 (80×80)</text>

  <rect x="326" y="226" width="110" height="66" rx="5" fill="#F1F5F9" stroke="#64748B" stroke-width="1"/>
  <text x="334" y="241" font-size="9" font-weight="700" fill="#0F172A">Analytics &amp; ML</text>
  <text x="334" y="254" font-size="8" fill="#334155">Baseline Heuristic</text>
  <text x="334" y="266" font-size="8" fill="#334155">LogReg / DT / RF / LinReg</text>
  <text x="334" y="278" font-size="8" fill="#334155">Binomial Pattern Stats</text>

  <rect x="444" y="226" width="106" height="66" rx="5" fill="#F1F5F9" stroke="#64748B" stroke-width="1"/>
  <text x="452" y="241" font-size="9" font-weight="700" fill="#0F172A">Docs, Sched &amp; SMS</text>
  <text x="452" y="254" font-size="8" fill="#334155">TF-IDF + Tesseract OCR</text>
  <text x="452" y="266" font-size="8" fill="#334155">PDF/ELA Cert Audit</text>
  <text x="452" y="278" font-size="8" fill="#334155">Fast2SMS / Mock Alerts</text>

  <!-- Data Tier -->
  <rect x="80" y="334" width="380" height="76" rx="8" fill="#FEFCE8" stroke="#B45309" stroke-width="1.4"/>
  <text x="94" y="354" font-size="11" font-weight="700" fill="#92400E">4. MySQL Database (SQLAlchemy 2.x · 18 Tables)</text>
  <text x="94" y="370" font-size="9" fill="#334155">• Verified Tables: users, students, subjects, class_sessions, attendance (856 rows),</text>
  <text x="94" y="383" font-size="9" fill="#334155">  face_embeddings (512B BLOB), timetable_slots/versions, absence/leave_requests, audit</text>
  <text x="94" y="396" font-size="9" font-weight="700" fill="#B45309">• Isolated Test Table: synthetic_attendance (1,875 rows · SYNTHETIC_TEST_DATA)</text>

  <!-- File & Model Storage -->
  <rect x="480" y="334" width="240" height="76" rx="8" fill="#F1F5F9" stroke="#475569" stroke-width="1.2"/>
  <text x="494" y="354" font-size="10.5" font-weight="700" fill="#1E293B">5. Local Disk Artifacts</text>
  <text x="494" y="370" font-size="9" fill="#334155">• backend/models/*.onnx (YuNet, SFace, Liveness)</text>
  <text x="494" y="383" font-size="9" fill="#334155">• backend/uploads/ (certs, attachments, ELA PNGs)</text>
  <text x="494" y="396" font-size="9" fill="#991B1B">• backend/ml/risk_model.joblib (not saved yet)</text>

  <!-- Arrows -->
  <path d="M 150 157 L 150 220 L 198 220" fill="none" stroke="#334155" stroke-width="1.4" marker-end="url(#arrow)"/>
  <text x="16" y="196" font-size="8.2" fill="#1E3A8A" font-weight="600">HTTPS/JSON + Base64</text>

  <path d="M 610 157 L 610 220 L 562 220" fill="none" stroke="#0F766E" stroke-width="1.4" marker-end="url(#arrow-teal)" marker-start="url(#arrow-teal)"/>
  <text x="618" y="196" font-size="8.2" fill="#0F766E" font-weight="600">REST Sync + Certs</text>

  <path d="M 290 304 L 290 332" fill="none" stroke="#334155" stroke-width="1.4" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
  <path d="M 520 304 L 520 332" fill="none" stroke="#334155" stroke-width="1.4" marker-end="url(#arrow)"/>
</svg>
"""

THEORY_ESSAYS = [
    {
        "title": "Essay 1: Introduction",
        "short": (
            "ML Based Attendance System Predictive Analytics is a college attendance management platform built for "
            "MIT Thandavapura. It combines webcam-based face recognition (with passive anti-spoofing design), a React "
            "web portal for faculty and administrators, an offline-first Android Java app for students, and a FastAPI "
            "+ MySQL backend. Beyond recording who is present or absent, its core contribution is predictive analytics: "
            "forecasting end-of-semester attendance percentages, classifying shortage risk early, computing exact "
            "classes needed or safely skippable, and detecting recurring weekday/subject absence patterns."
        ),
        "long": (
            "Traditional college attendance processes rely on paper registers or basic ERP forms that only tell "
            "administrators about attendance shortages after the semester threshold (such as 75%) is already missed. "
            "Manual roll calls also waste lecture minutes and allow proxy marking. This project addresses both gaps "
            "through an integrated full-stack system implemented across three clients and a central REST API: "
            "(1) a FastAPI 1.0.0 backend with 18 MySQL tables (via SQLAlchemy 2.x), OpenCV DNN face engines (YuNet "
            "detector and SFace recognizer), MiniFASNetV2 passive liveness verification, and scikit-learn predictive "
            "analytics; (2) a React 19 + Vite 7 web portal exclusively for faculty and administrators supporting live "
            "webcam roll-call, smart multi-format timetable upload with 5-way clash detection, leave-certificate "
            "OCR/forensic verification, parent SMS alerts, and PDF/Excel/CSV reporting; and (3) a native Android Java "
            "app backed by Room SQLite v3, WorkManager synchronization, and Android Keystore AES-GCM token encryption "
            "so students can inspect dashboards, subject charts, chronological trend lines, and queue explanations or "
            "medical leaves even without internet or USB connections. Every verified class record remains isolated from "
            "synthetic validation data (`SYNTHETIC_TEST_DATA`) and passes through an audit trail (`attendance_audit`) "
            "whenever manual or leave-based corrections occur."
        ),
    },
    {
        "title": "Essay 2: Objectives",
        "short": (
            "The primary objectives are: (1) automate classroom attendance using YuNet detection and 128-D SFace face "
            "embeddings without saving raw student face photos, (2) gate recognition with passive anti-spoofing, "
            "(3) predict attendance shortage risks early using transparent baselines and scikit-learn classifiers, "
            "(4) provide an offline-first Android app for students and role-scoped React portal for staff, and "
            "(5) automate supporting academic workflows including smart timetable parsing, leave certificate checks, "
            "parent alerts, and auditable report exports."
        ),
        "long": (
            "The system targets five measurable engineering objectives verified in the repository: "
            "(a) Fast, Privacy-Preserving Attendance Capture: extract 512-byte (`128 × float32`) L2-normalized "
            "SFace embeddings (`face_recognition_sface_2021dec.onnx`) from consented students (`face_consent=True`) and "
            "prevent duplicate marking via database unique constraints (`uq_attendance_student_session`). "
            "(b) Fail-Closed Anti-Spoofing Gate: evaluate 5 consecutive webcam frames with `MiniFASNetV2.onnx` before "
            "recognition (`LIVENESS_LIVE_THRESHOLD = 0.90`) so printed or phone-screen replays are blocked when live. "
            "(c) Actionable Predictive Analytics: implement a transparent baseline projection (`0.6 × last-5-class rate "
            "+ 0.4 × overall rate`) alongside optional `LogisticRegression`, `DecisionTree`, `RandomForest`, and "
            "`LinearRegression` models (`model_lab.py`), plus exact recovery (`classes_needed` / `can_miss`) and "
            "one-sided binomial weekday/subject pattern alerts (`patterns.py`). "
            "(d) Strict Data Integrity & Role Isolation: enforce `admin`, `faculty` (section/subject `Scope`), and "
            "`student` separation, separate `attendance` (verified) from `synthetic_attendance` (`SYNTHETIC_TEST_DATA`), "
            "and record every correction in `attendance_audit`. "
            "(e) Resilient Campus Mobility: guarantee instant Android startup and offline viewing via Room v3 (`AppDatabase`) "
            "plus background WorkManager sync and smart Excel/PDF/image timetable ingestion (`timetable_import.py`)."
        ),
    },
    {
        "title": "Essay 3: Methodology",
        "short": (
            "The project follows an iterative modular full-stack methodology: MySQL schema design with strict foreign "
            "keys and uniqueness constraints, FastAPI service-layer separation, OpenCV/ONNX vision pipelines, "
            "teacher-scoped REST APIs, React 19 UI components, and Room-backed Android offline caching, validated by "
            "122 backend tests and 12 Android JUnit tests."
        ),
        "long": (
            "Development followed a data-integrity-first engineering methodology divided into six stages: "
            "Stage 1 (Relational Data Modeling): defined 18 SQLAlchemy tables in `backend/app/models.py` with "
            "`UNIQUE` guards (`uq_session_slot`, `uq_attendance_student_session`, `uq_timetable_class_period`, "
            "`uq_synthetic_student_subject_date_session`) and cascade/audit rules. "
            "Stage 2 (Vision & Anti-Spoofing Integration): built `face_engine.py` around YuNet (`FaceDetectorYN`) and "
            "SFace (`FaceRecognizerSF`) with size, brightness, and Laplacian-blur gates, paired with `passive_liveness.py` "
            "requiring 5 stabilized frames through ONNX Runtime before matching embeddings. "
            "Stage 3 (Analytics & ML Benchmarking): separated closed-session counting rules (`analytics.py`) from "
            "pattern statistics (`patterns.py`) and grouped student-split cross-validation (`model_lab.py` using "
            "`GroupShuffleSplit` and `GroupKFold` so snapshots from the same student never leak across train and test). "
            "Stage 4 (Document & Timetable Intelligence): added `certificate.py` (pdfplumber, pypdfium2, Tesseract OCR, "
            "EXIF/PDF editor markers, JPEG Error Level Analysis) and `timetable_import.py` (TF-IDF character n-grams + "
            "SequenceMatcher + 5-way clash detector). "
            "Stage 5 (Dual Clients): built the React 19 staff dashboard (`web/src/`) and upgraded the Android Java app "
            "with Room DB v3, WorkManager, Android Keystore AES-GCM encryption (`TokenCipher`), and Canvas bar/trend charts. "
            "Stage 6 (Verification): executed `unittest discover -s tests` (122 backend tests passing, 1 OCR-conditional skip), "
            "`./gradlew.bat testDebugUnitTest assembleDebug` (12 JUnit tests passing), and real-device APK UI checks."
        ),
    },
    {
        "title": "Essay 4: System Architecture",
        "short": (
            "The system uses a three-tier client-server architecture plus an offline local store on mobile: React Web UI "
            "and Android Java UI communicate over REST/JSON with FastAPI (`/api/*`), which orchestrates vision models, "
            "ML/statistical services, OCR/SMS modules, and MySQL persistence."
        ),
        "long": (
            "The architecture is organized into four clean layers verified in the repository (`backend/app/`, `web/src/`, "
            "`android/.../mitt/attendance/`): "
            "(1) Staff Web Tier (`React 19`, `Vite 7`, hash router in `router.jsx`): handles admin setup, timetable upload, "
            "webcam capture (`1280×720` ideal `getUserMedia`, 5 JPEG frames at 0.72 quality every 2s), student/session management, "
            "and report downloads (`PDF`, `XLSX`, `CSV`). "
            "(2) Student Mobile Tier (`Android Java`, `Room v3`, `WorkManager`, `JobScheduler`): stores `student_profile`, "
            "`subject_attendance`, `attendance_history`, `monthly_summary`, `prediction_snapshot`, `absence_requests`, "
            "`leave_requests`, and `notifications` locally scoped by `ownerUsn`, while `TokenCipher` protects JWTs in Android Keystore. "
            "(3) FastAPI Application Tier (`main.py`, 16 routers): enforces PBKDF2-SHA256 (`600,000` iterations) login, "
            "8-hour HS256 JWT tokens, and teacher `Scope` authorization, coordinating `face_engine.py`, `passive_liveness.py`, "
            "`analytics.py`, `patterns.py`, `model_lab.py`, `timetable_import.py`, `certificate.py`, `leave.py`, and `sms.py`. "
            "(4) Persistence Tier (`MySQL` via SQLAlchemy 2.x + `backend/uploads/` + `backend/models/`): stores 18 normalized "
            "relational tables, keeping `synthetic_attendance` (`1,875` rows) physically separate from verified `attendance` (`856` rows)."
        ),
    },
    {
        "title": "Essay 5: Results and Current Verification Status",
        "short": (
            "All 122 automated backend integration/unit tests (1 OCR skip) and 12 Android JUnit tests pass, the MySQL "
            "database holds 27 students, 82 closed sessions, and 856 verified attendance rows alongside 1,875 isolated "
            "synthetic rows, and the updated Android APK builds and runs on CMF Phone 1. However, two gaps are honestly "
            "disclosed: no trained `risk_model.joblib` file is saved on disk yet (only 2 finished real subject histories exist), "
            "and live `MiniFASNetV2.onnx` currently rejects shape because it exports dynamic `'batch_size'` vs strict `[1, 3, 80, 80]`."
        ),
        "long": (
            "Verification across the live workspace produced concrete, reproducible results: "
            "(1) Code & Automated Suite: `python -m unittest discover -s tests` passed 122 tests (1 skipped) across API flows, "
            "face engine mocking, certificate heuristics, timetable parsing/clashes, student reports, and synthetic isolation; "
            "Android `FormatTest` passed all 12 pure-Java JUnit assertions and `assembleDebug` generated the APK cleanly. "
            "(2) Live Database State (`MySQL`): verified 36 users, 27 active CSE students (21 in Sem 5A, 6 in Sem 7A), 14 subjects, "
            "34 SFace embeddings (`512` bytes each), 24 timetable slots (2 versions), 82 closed sessions (`2026-09-01` to `2026-11-20`), "
            "856 verified attendance rows (`595` present, `260` absent, `1` excused; `33` marked via face, `565` manual, `257` auto-absent), "
            "and `1,875` isolated `SYNTHETIC_TEST_DATA` rows (`2026-12-01` to `2026-12-22`). "
            "(3) Analytics & ML Benchmark: live `analytics.model_info()` reports `available=False`, so production uses the verified baseline "
            "heuristic. Running reproducible read-only evaluation of `model_lab.py` on `synthetic.generate(300, seed=7)` (`12,000` snapshots, "
            "`225` train / `75` test students, `35.3%` shortage) yielded `Random Forest` chosen with CV F1 `0.764`, test Accuracy `0.819`, "
            "F1 `0.751`, and ROC-AUC `0.895` vs Baseline Accuracy `0.809` and F1 `0.718`. "
            "(4) Disclosed Limitations: live volunteer accuracy for YuNet/SFace and APCER/BPCER for MiniFASNetV2 are unmeasured locally, "
            "and `PassiveLiveness()` currently fails closed at runtime (`unsupported model shape`) because `MiniFASNetV2.onnx` has "
            "`['batch_size', 3, 80, 80]` instead of `[1, 3, 80, 80]`."
        ),
    },
]

EXISTING_VS_PROPOSED = [
    ("Attendance Capture", "Paper register or manual ERP entry (proxy-prone, slow)", "Webcam live YuNet + SFace recognition gated by 5-frame passive liveness design + manual fallback"),
    ("Shortage Detection", "Reactive notice after semester exam eligibility is lost", "Proactive baseline projection, ML risk probability, recovery class count, and binomial patterns"),
    ("Student Access", "Web-only portal or notice board, fails without internet", "Offline-first Android Java app (Room v3 + WorkManager + Keystore JWT), zero USB dependency"),
    ("Timetable Setup", "Manual slot-by-slot data entry across departments", "Smart upload (.xlsx/.xls/.csv/PDF/image OCR) with TF-IDF subject matching & 5-way clash check"),
    ("Leave Verification", "Physical paper medical certificates with no tampering audit", "Automated pdfplumber/Tesseract OCR extraction, metadata/AI/startxref checks, JPEG ELA & audit log"),
    ("Data Governance", "Silent edits with no synthetic/test separation", "Verified `attendance` isolated from `synthetic_attendance`, full `attendance_audit` trail"),
]


def _q(num, difficulty, question, short, detail="", code_ref=""):
    return {
        "num": num,
        "difficulty": difficulty,
        "question": question,
        "short": short,
        "detail": detail,
        "code_ref": code_ref,
    }


SECTIONS_1_TO_5 = [
    {
        "id": "sec1",
        "title": "Section 1: Project Overview, Problem Scope & Architecture",
        "intro": "Core viva openers covering motivation, objectives, system roles, existing vs proposed gaps, and limitations.",
        "questions": [
            _q(1, "Easy", "What is the title of your major project and what problem does it solve?",
               "The project is 'ML Based Attendance System Predictive Analytics'. It automates classroom attendance using face recognition and predicts attendance shortages before a student drops below the required threshold.",
               "Instead of only recording attendance passively, the system warns faculty and students early, calculates exact classes needed to recover 75%, identifies recurring absence habits, and lets students track everything offline on Android.",
               "README.md; backend/app/main.py"),
            _q(2, "Easy", "Why is normal ERP attendance tracking not sufficient in colleges?",
               "Standard ERPs only show past percentages after shortages happen and rely on manual roll calls that take class time and allow proxy attendance.",
               "Our system solves roll-call friction using multi-face YuNet + SFace matching (`33` face-marked rows already recorded in MySQL) and shifts from reactive reporting to forward-looking risk classification (`critical`, `high`, `medium`, `low`).",
               "backend/app/services/analytics.py; docs/ARCHITECTURE.md"),
            _q(3, "Easy", "Who are the three types of users (roles) in your system?",
               "Administrator (`admin`), Faculty (`faculty`), and Student (`student`).",
               "Admins and faculty use the React web portal (`students` are blocked at login on web with a message directing them to Android). Students exclusively use the Android Java application (`LoginActivity` likewise rejects non-student roles).",
               "backend/app/models.py (ROLES); web/src/auth.jsx; android/.../LoginActivity.java"),
            _q(4, "Easy", "What technologies did you use across frontend, mobile, backend, ML, and database?",
               "React 19 + Vite 7 (web), Android Java + Room + WorkManager (mobile), FastAPI + SQLAlchemy 2.x (backend), OpenCV + ONNX Runtime + scikit-learn + Tesseract OCR (vision/ML), and MySQL 8 (database).",
               "Every layer communicates over JSON/REST under `/api/*` using HS256 JWT Bearer authentication. Background sync on Android persists data locally inside SQLite via Room (`mitt_attendance_offline.db`).",
               "web/package.json; android/app/build.gradle; backend/requirements.txt"),
            _q(5, "Easy", "What is the main innovative feature of your project compared to a normal face-attendance project?",
               "Predictive analytics combined with offline-first mobile tracking and automated academic governance (smart timetable clash detection and forensic leave certificate analysis).",
               "Many student projects stop at recognizing faces. Here, every closed class feeds into shortage probability scoring, recovery class calculation (`classes_needed` / `can_miss`), binomial weekday/subject pattern mining, and safe isolation between verified data and synthetic tests.",
               "backend/app/services/analytics.py; patterns.py; synthetic_history.py"),
            _q(6, "Medium", "Walk through the end-to-end attendance workflow from timetable to parent alert.",
               "Admin uploads timetable -> Faculty opens a scheduled session -> Camera streams 5 frames for liveness + SFace face match -> Faculty closes session (auto-absent / auto-excused) -> Analytics updates -> Mock/Fast2SMS alerts low-attendance parents.",
               "During an `active` session, face recognition or manual marking logs rows in `attendance`. Closing the session (`POST /sessions/{id}/close`) assigns `excused` (`method='leave'`) if an approved leave covers the date, else `absent` (`method='auto_absent'`), then triggers background `sms.check_and_alert`.",
               "backend/app/routers/sessions.py (close_session); attendance.py"),
            _q(7, "Medium", "Why did you separate the Student interface onto Android while keeping Staff on React Web?",
               "Students mainly consume personal dashboards, charts, notifications, and submit leave/absence proofs on their phones, whereas faculty need desktop webcam streams, bulk imports, wide registers, and admin controls.",
               "Separating clients reduces classroom setup friction: a laptop webcam handles class capture on React (`1280×720`), while Room v3 on Android guarantees students can inspect their attendance without continuous Wi-Fi or USB.",
               "web/src/auth.jsx; android/.../MainActivity.java"),
            _q(8, "Medium", "How does faculty scoping protect student privacy?",
               "Faculty can only view students, sessions, reports, and predictions belonging to their assigned `(subject_id, section)` classes.",
               "Implemented centrally in `Scope` (`backend/app/scope.py`), which joins `TeacherAssignment` and `Subject`. Attempting to query an unassigned student returns HTTP `404` (`require_student`) so unauthorized users cannot even enumerate whether a USN exists.",
               "backend/app/scope.py (Scope.require_student, Scope.session_filter)"),
            _q(9, "Medium", "How do you prevent attendance from being changed silently by staff?",
               "Every post-marking status edit, absence approval, leave approval, or session auto-close writes an immutable row into `attendance_audit`.",
               "`AttendanceAudit` records `old_status`, `new_status`, `source` (`manual_correction`, `absence_request`, `leave`, `session_close`), `changed_by` user ID, `note`, and `created_at` timestamp, visible in the web `Correction history` tab.",
               "backend/app/models.py (AttendanceAudit); routers/attendance.py; services/leave.py"),
            _q(10, "Medium", "What happens when a session is cancelled instead of closed?",
               "Cancelled sessions (`status='cancelled'`) are completely excluded from attendance denominators, percentages, predictions, and student history.",
               "`analytics.student_reports()` filters `.where(ClassSession.status == 'closed')` and `attendance.py` filters cancelled sessions out of record listings so cancelled lectures never penalize students.",
               "backend/app/services/analytics.py; backend/app/routers/attendance.py"),
            _q(11, "Medium", "How does the system handle an excused absence in percentage calculations?",
               "Configurable via `excused_counts_as` in `app_settings`: by default `'excluded'` removes excused sessions from both numerator and denominator; `'present'` counts them as attended.",
               "In `Counter.counted(mode)` inside `analytics.py`, when `mode == 'excluded'` (default), `attended = present` and `held = present + absent`. When `mode == 'present'`, `attended = present + excused` and `held = present + absent + excused`.",
               "backend/app/services/analytics.py (Counter.counted); backend/app/config.py"),
            _q(12, "Technical", "What happens on FastAPI startup inside `lifespan()`?",
               "It validates `SECRET_KEY`, runs `Base.metadata.create_all(engine)`, applies idempotent timetable schema upgrades, creates upload folders, and loads face, liveness, and OCR availability statuses.",
               "Specifically `ensure_timetable_columns()` checks/adds missing columns (`class_type`, `version_id`, `teacher_label`, `topic_label`, `time_slots_json`) safely on existing databases, and `face_engine.get_engine()` + `passive_liveness.get_engine()` pre-initialize ONNX sessions.",
               "backend/app/main.py (lifespan)"),
            _q(13, "Technical", "What happens if `MiniFASNetV2.onnx` or Tesseract OCR is unavailable at runtime?",
               "Liveness fails closed (recognition endpoint returns HTTP 503), whereas missing Tesseract OCR only degrades document reading cleanly (manual admin review still works).",
               "In `attendance.py`, `recognize` explicitly refuses to mark faces without passing liveness (`LivenessUnavailable` -> 503). In contrast, `certificate.py` returns `analysis_status='failed'` or `'inconclusive'` and lets the admin verify manually with a 5+ character audit note.",
               "backend/app/routers/attendance.py; backend/app/services/passive_liveness.py; certificate.py"),
            _q(14, "Technical", "Is passive liveness currently working in the live local runtime you inspected? Be honest.",
               "No—verified at runtime on disk, `PassiveLiveness()` currently rejects `MiniFASNetV2.onnx` with `'Model has an unsupported input or output shape'` because the ONNX file defines dynamic axis `'batch_size'` (`['batch_size', 3, 80, 80]`) while code strictly checks literal `[1, 3, 80, 80]`.",
               "All 34 API integration tests pass because `test_api.py` swaps in `FakeLiveness`. In live deployment without fixing that shape check or re-exporting with static batch=1, `POST /api/attendance/recognize` fails closed with HTTP 503 as a safety measure.",
               "backend/app/services/passive_liveness.py (_load); models/MiniFASNetV2.onnx"),
            _q(15, "Easy", "What timezone does the backend use for session dates and timestamps?",
               "`Asia/Kolkata` (IST), configured via `settings.TIMEZONE` and stored as timezone-naive college local `datetime`/`date` values.",
               "Using `ZoneInfo('Asia/Kolkata')` inside `models.now()` and `models.today()` ensures a cloud server running in UTC does not roll dates to yesterday/tomorrow before midnight IST.",
               "backend/app/models.py (now, today); backend/app/config.py"),
            _q(16, "Medium", "What are the major current limitations of this system?",
               "1) No saved trained `risk_model.joblib` on disk yet (live system uses baseline heuristic), 2) MiniFASNetV2 dynamic batch shape bug fails closed on live webcam recognize, 3) Uncalibrated volunteer face/liveness ROC metrics, 4) No automatic mobile push notifications via FCM (uses 15-min JobScheduler polling).",
               "Documenting real boundaries honestly shows strong engineering maturity in a viva: we separated synthetic validation from live records, implemented fail-closed guards, and noted exact pending items.",
               "README.md; docs/TESTING.md; backend/app/services/analytics.py"),
            _q(17, "Easy", "What future enhancements are most practical for this system?",
               "Fix static/dynamic batch validation for MiniFASNetV2, accumulate a full semester of closed sessions to train a non-synthetic `risk_model.joblib`, add Firebase Cloud Messaging (FCM) push alerts, and benchmark YuNet/SFace FAR/FRR on consented student cohorts.",
               "Once 2+ full semesters complete, `python ml/train_model.py` (without `--synthetic`) will automatically qualify once `>= 40` finished snapshots across `>= 8` unique students exist.",
               "backend/ml/train_model.py; backend/app/services/model_lab.py"),
            _q(18, "Medium", "Does the web frontend work for students if they try to log in?",
               "No, `web/src/auth.jsx` explicitly checks `if (me.role === 'student')` after `/auth/login`, clears the token, and instructs them to use the Android app.",
               "Similarly, `LoginActivity.java` on Android checks `if (!'student'.equals(role))` so staff accounts cannot accidentally log into student-only mobile screens.",
               "web/src/auth.jsx (login); android/.../LoginActivity.java"),
        ],
    },
    {
        "id": "sec2",
        "title": "Section 2: Algorithms, Libraries & Code-Level Walkthrough",
        "intro": "Maps every algorithm, ONNX/scikit-learn model, and statistical formula to exact files, functions, inputs, outputs, alternatives, and limitations.",
        "questions": [
            _q(19, "Easy", "List the main algorithms and models actually implemented in this project.",
               "YuNet (face detection), SFace (128-D face recognition embeddings), MiniFASNetV2 (passive liveness), Laplacian variance (blur), Linear/Logistic Regression + Decision Tree + Random Forest (analytics), Binomial test (patterns), TF-IDF char n-grams + SequenceMatcher (timetable matching), and PBKDF2/JWT/AES-GCM (security).",
               "Crucially, predictions also always include a non-ML mathematical baseline formula (`0.6 × recent + 0.4 × overall`) so the system never breaks when ML weights are absent.",
               "backend/app/services/; docs/ARCHITECTURE.md"),
            _q(20, "Medium", "Which parts of your system are trained ML models vs deterministic rules or formulas?",
               "Trained ONNX models: YuNet, SFace, MiniFASNetV2. Trainable ML models (currently untrained on disk): Linear Regression, Logistic Regression, Decision Tree, Random Forest. Deterministic rules/formulas: Baseline attendance projection, `classes_needed`/`can_miss`, Risk tags (`critical/high/medium/low`), Binomial p-value patterns, and Certificate forensics.",
               "Distinguishing ML from mathematical rules prevents overclaiming in front of a panel: e.g., leave certificate analysis (`certificate.py`) uses OCR + forensic heuristics, NOT an AI authenticity classifier.",
               "backend/app/services/analytics.py; model_lab.py; certificate.py"),
            _q(21, "Medium", "Explain YuNet: why was it chosen, what are its inputs/outputs, and its limitations?",
               "YuNet (`face_detection_yunet_2023mar.onnx`, 232 KB) is OpenCV's lightweight anchor-free CNN face detector. Input: BGR `uint8` frame with dynamic `(w, h)` size; Output: `(N, 15)` float array containing bounding box, 5 facial landmarks, and confidence.",
               "Why chosen: ~233 KB CPU-fast inference built directly into `cv2.FaceDetectorYN` without needing TensorFlow/PyTorch/dlib. Configured with `score_threshold=0.9`, `nms_threshold=0.3`, `top_k=5000`. Limitation: very tiny faces (`< 60` px) or extreme profile poses drop below 0.9 confidence.",
               "backend/app/services/face_engine.py (FaceEngine._load, detect_faces)"),
            _q(22, "Medium", "Explain SFace: why was it chosen, inputs/outputs, and alternatives?",
               "SFace (`face_recognition_sface_2021dec.onnx`, 38.7 MB) is OpenCV's Sigmoid-constrained Hypersphere loss ResNet model. It aligns a detected face using 5 YuNet landmarks into a `112×112` crop and outputs a `128`-dimensional `float32` embedding vector.",
               "Why chosen: built into `cv2.FaceRecognizerSF`, fast CPU matching via cosine dot product, strong intra/inter-class margin (recommended threshold `0.363`). Alternatives: ArcFace (InsightFace), FaceNet, or dlib ResNet-34 (which requires heavier CMake/dlib compilation on Windows).",
               "backend/app/services/face_engine.py (analyze, match)"),
            _q(23, "Medium", "Explain how blur detection works in `face_engine.py`.",
               "It converts the face crop to grayscale (`cv2.COLOR_BGR2GRAY`) and computes the variance of the 2D Laplacian (`cv2.Laplacian(gray, cv2.CV_64F).var()`). If variance `< 20` (`MIN_SHARPNESS`), the frame is rejected as blurry.",
               "A sharp image has strong high-frequency edges, giving a high Laplacian second-derivative variance. Motion blur smooths edges toward zero variance. Fast `O(pixels)` check prevents enrolling smeared webcam frames.",
               "backend/app/services/face_engine.py (_is_blurry)"),
            _q(24, "Medium", "How does `passive_liveness.py` track multiple faces across 5 frames?",
               "`_track_faces` detects faces in all 5 frames (`1 <= count <= 4`), ensures face count is constant across all 5 frames, and solves frame-to-frame assignment using `itertools.permutations(range(count))` minimizing normalized Euclidean center distance.",
               "With at most 4 faces (`4! = 24` permutations), exhaustive optimal assignment is instantaneous. It rejects if `max(distances) > 0.75` of box size or if the second-best permutation is within `0.10` (ambiguous crossing faces).",
               "backend/app/services/passive_liveness.py (_track_faces)"),
            _q(25, "Medium", "Explain Random Forest and why it won in `model_lab.py`'s synthetic comparison.",
               "Random Forest builds 150 decorrelated Decision Trees (`n_estimators=150, max_depth=8, min_samples_leaf=5, class_weight='balanced'`) on bootstrap samples and averages class probabilities.",
               "On the `synthetic(300, seed=7)` benchmark (`12,000` snapshots), it captured nonlinear interactions (e.g., high consecutive absences + declining recent rate + mid-semester elapsed ratio) better than linear boundaries, achieving highest 5-fold CV F1 (`0.764`) and ROC-AUC (`0.895`).",
               "backend/app/services/model_lab.py (CLASSIFIERS)"),
            _q(26, "Technical", "Why did `model_lab.py` include `LogisticRegression`, `DecisionTree`, and `LinearRegression` alongside `RandomForest`?",
               "To compare linear, single-tree, and ensemble classifiers on the exact same 5-fold student-grouped CV, while `LinearRegression` solves the continuous regression task (predicting final % between `0` and `100`).",
               "`LogisticRegression` uses `make_pipeline(StandardScaler(), LogisticRegression(class_weight='balanced', max_iter=1000))` because linear weights are sensitive to feature scale (`consecutive/10` vs rates). `DecisionTree(max_depth=5, min_samples_leaf=10)` offers interpretable single-tree rules. Ties in CV F1 intentionally favor the simpler model earlier in `CLASSIFIERS`.",
               "backend/app/services/model_lab.py (train)"),
            _q(27, "Medium", "How does `patterns.py` avoid false alarms from random absences?",
               "It runs a minimum-sample gate (`>= 3` classes in bucket and `>= 3` outside), minimum rate (`>= 40%`), minimum gap (`>= +25%`), and an exact one-sided binomial hypothesis test (`p < 0.01`) instead of hardcoding naive percentages.",
               "Suppose a student misses 1 of 1 Monday class (`100%` absent): `classes < 3`, so no pattern is flagged. Even if 2 of 3 (`66.7%`) are missed when overall absence is `30%`, `chance(2, 3, 0.30) = 0.216 >= 0.01`, so it refuses to flag chance noise.",
               "backend/app/services/patterns.py (chance, weekday_test, subject_test)"),
            _q(28, "Technical", "What is confounding separation (`_explain_away`) in `patterns.py`?",
               "If a student skips Mondays *only* because a disliked subject (say CNS) is always taught on Mondays, both 'Monday' and 'CNS' initially look suspicious; `_explain_away` re-tests each after removing the other's classes.",
               "If Monday absence disappears when CNS classes are excluded, Monday was merely a confounding shadow of CNS, so the algorithm drops the spurious Monday alert and keeps CNS.",
               "backend/app/services/patterns.py (_explain_away)"),
            _q(29, "Medium", "How does Smart Timetable Subject Matching combine TF-IDF and SequenceMatcher?",
               "Exact subject code matches first; otherwise it computes weighted similarity `0.6 × TF-IDF character n-gram cosine + 0.4 × SequenceMatcher ratio` alongside a 27-entry acronym/synonym dictionary (`SUBJECT_SYNONYMS`).",
               "`TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4))` handles OCR character swaps (like `PARLLEL` vs `PARALLEL` or `BCS7O1` vs `BCS701`) much better than strict string equality.",
               "backend/app/services/timetable_import.py"),
            _q(30, "Medium", "How are uploaded timetables parsed across Excel, PDF, and Images?",
               "`openpyxl` reads `.xlsx`, `xlrd` (plus HTML/SpreadsheetML fallback) reads `.xls`, `csv` reads `.csv`, `pdfplumber` extracts digital PDF tables/cells, and `pypdfium2` + Pillow preprocessing (`1600px` upscale, autocontrast, sharpen) + `pytesseract` (`--psm 6`) reconstructs scanned grids.",
               "Because college PDFs merge cells across 2-hour labs (`11:00 AM–1:00 PM`), the extractor tracks dynamic column time boundaries and row spans rather than relying on fixed column indices.",
               "backend/app/services/timetable_import.py"),
            _q(31, "Medium", "How does Leave Certificate Verification (`certificate.py`) work, and is it an AI model?",
               "It is NOT an ML model; it is an automated document-processing and forensic rule pipeline combining text extraction, regex parsing, metadata checks, and JPEG Error Level Analysis (ELA).",
               "PDFs with `>= 40` readable characters use `pdfplumber`; scanned PDFs/photos render via `pypdfium2` (300 DPI) + grayscale/upscaled `pytesseract` OCR. Regex extracts VTU USNs (`[1-4][A-Z]{2}\\d{2}[A-Z]{2,3}\\d{3}`) with OCR character confusion tolerance (`O/0`, `I/1`, `S/5`).",
               "backend/app/services/certificate.py (analyse, _inspect_pdf, error_level_image)"),
            _q(32, "Technical", "What does Error Level Analysis (ELA) in `certificate.py` actually show?",
               "ELA re-saves a suspicious image at JPEG quality 90 and amplifies pixel-wise absolute differences (`absdiff`) between the original and re-compressed image.",
               "Unmodified JPEG regions compress uniformly; newly pasted signatures, altered dates, or spliced text often retain a different quantization error level, producing brighter highlight edges for the admin reviewer (`ela_path`).",
               "backend/app/services/certificate.py (error_level_image)"),
            _q(33, "Medium", "How are passwords and JWTs implemented in `security.py`?",
               "Passwords use `hashlib.pbkdf2_hmac('sha256', password, 16-byte random salt, 600,000 iterations)` compared via `hmac.compare_digest`. Tokens use PyJWT HS256 with 8-hour expiry (`TOKEN_HOURS = 8`).",
               "A 600k-iteration PBKDF2 hash dramatically slows offline brute-force cracking compared to plain SHA-256 or MD5, and login also enforces an in-memory 5-failure lockout for 300 seconds (`too_many_failures`).",
               "backend/app/security.py (hash_password, create_token, record_failure)"),
            _q(34, "Technical", "How does Android encrypt stored JWT tokens without storing plaintext?",
               "`TokenCipher` uses a 256-bit `AES/GCM/NoPadding` key stored inside hardware-backed `AndroidKeyStore` (`KEY_ALIAS='mitt_attendance_jwt_v1'`), saving `'v1:<iv>:<ciphertext>'`.",
               "Even if a device is backed up (`allowBackup='false'` also disables ADB backup) or Preferences XML is inspected, raw JWTs never appear in plaintext (`Prefs.saveLogin` fails closed rather than falling back to plaintext).",
               "android/.../TokenCipher.java; android/.../Prefs.java"),
            _q(35, "Medium", "How are PDF reports generated on the backend without heavy external binaries?",
               "`pdf_report.py` contains a lightweight pure-Python PDF 1.4 `Canvas` writer drawing A4 (`595.28 × 841.89 pt`) pages directly with Type 1 Helvetica fonts, tables, header banners, and color badges.",
               "Alternative: ReportLab or WeasyPrint. Writing raw PDF streams kept zero native C-library dependencies (like Cairo/Pango) on Windows deployment servers while still yielding valid `%PDF-1.4` files.",
               "backend/app/services/pdf_report.py (Canvas, build_student_report_pdf)"),
            _q(36, "Medium", "How does CSV export prevent Excel formula-injection attacks?",
               "`_csv_safe(v)` in `routers/attendance.py` and `excel_report.py` checks if any string starts with `=`, `+`, `-`, or `@` and prepends a single quote `'` before writing.",
               "If a student entered `=cmd|'/C calc'!A0` as an absence reason or name, prepending `'` forces Excel/Sheets to treat the cell strictly as literal text instead of executing a spreadsheet formula.",
               "backend/app/routers/attendance.py (_csv_safe)"),
            _q(37, "Medium", "How does the Android cumulative trend chart algorithm (`Format.buildCumulativeTrend`) work?",
               "It iterates chronologically over closed `AttendanceHistoryEntity` records (`ORDER BY sessionDate ASC, startTime ASC`), counts `present` (+1 attended, +1 held) and `absent` (+1 held) while honoring `countExcusedAsPresent`, and emits running percentage points.",
               "If fewer than 2 closed sessions exist, `TrendLineChartView` displays an explicit empty-state message rather than interpolating fake points.",
               "android/.../Format.java (buildCumulativeTrend); TrendLineChartView.java"),
            _q(38, "Technical", "Name one exact file and function for any 5 major features if the examiner asks for code proof.",
               "1) Live Face + Liveness: `routers/attendance.py:recognize`, 2) Analytics Math: `services/analytics.py:evaluate`, 3) ML Benchmark: `services/model_lab.py:train`, 4) Timetable Clashes: `services/timetable_import.py:check_periods`, 5) Offline Sync: `AttendanceRepository.java:syncAllBlocking`.",
               "Having exact paths and function names ready proves you actually built and inspected the codebase rather than reading high-level slides.",
               "See Source Map at end of handbook"),
        ],
    },
    {
        "id": "sec3",
        "title": "Section 3: Face Recognition, Liveness & Image Processing",
        "intro": "Image math fundamentals (pixels, RGB/BGR, bytes, compression) verified directly against OpenCV YuNet, SFace, and MiniFASNetV2 implementation.",
        "questions": [
            _q(39, "Easy", "What is a digital image in terms of pixels, channels, and arrays?",
               "A digital color image is a 3D numeric matrix (NumPy array in Python) of height × width × channels, where each pixel stores light intensities (0–255 for 8-bit `uint8`).",
               "In OpenCV (`cv2.imdecode(..., cv2.IMREAD_COLOR)`), images have shape `(H, W, 3)` with channels ordered **BGR** (Blue, Green, Red) rather than RGB, whereas browser `<canvas>` uses RGBA/RGB.",
               "backend/app/services/face_engine.py (decode_image)"),
            _q(40, "Easy", "How many pixels are in a 640 × 480 image? And in our webcam stream (1280 × 720)?",
               "`640 × 480 = 307,200` pixels (0.31 MP). Our project requests `1280 × 720` (`useCamera`), which has `1280 × 720 = 921,600` pixels (0.92 MP, 3× more detail).",
               "Higher input resolution helps YuNet detect faces accurately even when students sit a few rows back in a classroom before capping `MAX_SIDE = 1280` on the backend.",
               "web/src/ui.jsx (useCamera); backend/app/services/face_engine.py (MAX_SIDE=1280)"),
            _q(41, "Medium", "How many bytes would an uncompressed 8-bit RGB image need for 640 × 480 vs 1280 × 720?",
               "For `640 × 480`: `640 × 480 × 3 channels × 1 byte = 921,600 bytes` (`900 KiB` / `~0.92 MB`). For `1280 × 720`: `1280 × 720 × 3 × 1 = 2,764,800 bytes` (`~2.64 MiB`).",
               "Why? Each pixel has 3 channels (R, G, B) and each 8-bit (`uint8`) value takes 1 byte (`0..255`). So memory in bytes = `Width × Height × 3`.",
               "Illustrative calculation verified against cv2 uint8 decoding"),
            _q(42, "Medium", "Why is the uploaded JPEG frame much smaller than the raw uncompressed byte count?",
               "Because JPEG applies lossy DCT frequency-domain compression, chroma subsampling, and entropy coding; `canvas.toDataURL('image/jpeg', 0.72)` compresses a ~2.64 MiB raw frame down to ~80–250 KB over HTTP.",
               "When the backend calls `cv2.imdecode()`, it expands those ~150 KB compressed JPEG bytes back into the full `H × W × 3` `uint8` NumPy matrix in RAM.",
               "web/src/pages/LiveAttendance.jsx; backend/app/services/face_engine.py"),
            _q(43, "Medium", "What happens to the image byte size and array dtype inside `MiniFASNetV2` preprocessing?",
               "Each face is cropped (up to `2.7×` expanded box), resized to `80 × 80`, converted to `float32` (`4 bytes` per channel value), and transposed to `(1, 3, 80, 80)`.",
               "Memory of that input tensor = `1 × 3 × 80 × 80 × 4 bytes = 76,800 bytes` (`75 KiB`). Notice `uint8` (1 byte/value) becomes `float32` (4 bytes/value) for ONNX neural network matrix math.",
               "backend/app/services/passive_liveness.py (_crop, _predict)"),
            _q(44, "Easy", "Does the app store student photos or face embeddings in MySQL?",
               "ONLY numeric face embeddings (`128` `float32` numbers = `512 bytes` binary BLOB per shot in `face_embeddings`); raw student enrollment or webcam photos are NEVER stored.",
               "Docstring in `models.py` explicitly notes: `'128-number SFace feature vector. The face photo itself is NOT stored.'` Live webcam frames are decoded in RAM during `/recognize` and discarded immediately.",
               "backend/app/models.py (FaceEmbedding); face_engine.py (to_bytes)"),
            _q(45, "Medium", "Prove why each `FaceEmbedding` row in MySQL takes exactly 512 bytes.",
               "SFace produces a 128-dimensional feature vector; `np.asarray(embedding, dtype=np.float32).tobytes()` stores 128 floats × 4 bytes per 32-bit float = `512 bytes`.",
               "On our current MySQL database (`34` rows across consented students), total biometric data stored across the entire college demo is just `34 × 512 = 17,408 bytes` (~17 KB), making gallery loading instantaneous.",
               "backend/app/services/face_engine.py (to_bytes, from_bytes)"),
            _q(46, "Medium", "How does image preprocessing normalize scale and alignment before SFace?",
               "First `decode_image` caps max side at `1280px` using `cv2.INTER_AREA`; then YuNet finds 5 landmarks (two eyes, nose tip, two mouth corners); then `self._recognizer.alignCrop(img, row)` warps/rotates the face into a canonical `112 × 112` pose.",
               "Landmark alignment ensures slight head tilt does not break the `112×112` feature extractor's geometry before L2 normalization.",
               "backend/app/services/face_engine.py (decode_image, analyze)"),
            _q(47, "Medium", "What exact image quality gates reject bad frames before recognition or enrollment?",
               "1) Face size `min(w, h) < 60 px` (`min_face_size`), 2) Cut-off boundary (`crop.size == 0`), 3) Mean grayscale brightness `< 45` (too dark) or `> 225` (overexposed), 4) Blur (`Laplacian variance < 20`).",
               "Enrollment (`students.py`) requires 3 to 10 submitted shots and at least 3 passing single-face non-blurry embeddings; otherwise HTTP 400 explains exactly which photos failed and why.",
               "backend/app/services/face_engine.py (detect_faces, analyze); routers/students.py"),
            _q(48, "Medium", "What is cosine similarity, and why do L2-normalized vectors simplify matching?",
               "Cosine similarity measures the cosine of the angle between two embedding vectors (`A·B / (||A|| ||B||)`). Because embeddings are L2-normalized (`||A|| = ||B|| = 1`), cosine similarity equals a single fast dot product `samples @ embedding`.",
               "Values range from `-1` (opposite) to `+1` (identical). A student's match score is `max(samples @ query)` across their enrolled shots (e.g., 3–6 shots per student).",
               "backend/app/services/face_engine.py (analyze, match)"),
            _q(49, "Medium", "What threshold does SFace use in your project, and why was 0.363 chosen?",
               "Default `recognition_threshold = 0.363` (editable `0.2..0.9` in admin Settings), which is OpenCV's official recommended cosine threshold for SFace.",
               "Any highest gallery score `< 0.363` is rejected as `'Unknown face'`. Higher thresholds reduce false accepts (stricter security) at the cost of more false rejects under varied lighting.",
               "backend/app/config.py (DEFAULT_APP_SETTINGS); face_engine.py (match)"),
            _q(50, "Technical", "What happens if two different students' faces match closely?",
               "If `(best_score - second_best_score) < recognition_margin` (default `0.05`), `match()` marks the face `'Ambiguous match'` and refuses to auto-mark attendance.",
               "Worked example: Suppose Student A scores `0.52` and Student B scores `0.49` against a blurry or similar-looking twin face. Although `0.52 >= 0.363`, the margin `0.52 - 0.49 = 0.03 < 0.05`, so neither student is wrongly credited; faculty must confirm manually.",
               "backend/app/services/face_engine.py (match); config.py (recognition_margin)"),
            _q(51, "Medium", "How does `LiveAttendance.jsx` capture and throttle frames in the browser?",
               "When camera scanning is active, `captureSequence()` captures `5` JPEG frames (`0.72` quality) spaced `160 ms` apart (~0.64s burst) every `SCAN_MS = 2000 ms`, guarded by a `busy.current` lock so requests never pile up.",
               "Before capturing all 5 frames, it verifies `track.id === startTrackId` and `track.readyState === 'live'` so swapping camera devices mid-burst aborts cleanly.",
               "web/src/pages/LiveAttendance.jsx (LIVENESS_FRAMES=5, SCAN_MS=2000)"),
            _q(52, "Medium", "Does your passive liveness ask the student to blink or turn their head?",
               "No. Passive liveness works without user prompts by feeding 5 consecutive frames into `MiniFASNetV2.onnx` (`80×80` expanded crop including background context around the face).",
               "Why expanded `2.7×` crop? Printed photos or phone screens reveal telltale screen bezels, paper borders, moiré patterns, flat lighting gradients, and unnatural background texture around the face.",
               "backend/app/services/passive_liveness.py (_crop); docs/ANTI_SPOOFING.md"),
            _q(53, "Technical", "Explain the exact 3 conditions required for `PassiveLiveness.verify` to return `'live'`.",
               "Across the 5 tracked frames: (1) at least 4 frames must score `live_score >= 0.90` (`LIVENESS_LIVE_THRESHOLD`), (2) `median(live_scores) >= 0.90`, and (3) `max(live_scores) - min(live_scores) <= 0.25` (`MAX_SCORE_SPREAD`).",
               "Conversely, if `>= 3` frames score `spoof_score >= 0.90` (max of classes 0 and 2), verdict becomes `'spoof'`; anything in between returns `'uncertain'`. Only `'live'` bounding boxes are passed to `engine.analyze(..., allowed_boxes=live_boxes)`.",
               "backend/app/services/passive_liveness.py (verify); routers/attendance.py"),
            _q(54, "Technical", "Notice any subtle discrepancy between `docs/ANTI_SPOOFING.md` and `passive_liveness.py`?",
               "Yes: `docs/ANTI_SPOOFING.md` describes `MiniFASNetV2` as receiving `80×80 RGB` images, whereas `passive_liveness.py:_predict` keeps OpenCV's `BGR` crop (`0..255 float32`) without calling `COLOR_BGR2RGB`, and `_load` rejects the disk model's `'batch_size'` symbolic dimension.",
               "Silent Vision models (`MiniFASNet` in PyTorch/ONNX) were originally trained with `cv2.imread` BGR `0..255` tensors (`Silent-Face-Anti-Spoofing`), which explains why BGR `float32` is passed in code—while strict `[1, 3, 80, 80]` shape validation needs a minor check update to accept `'batch_size'` with runtime 1.",
               "backend/app/services/passive_liveness.py (_load, _predict); docs/ANTI_SPOOFING.md"),
            _q(55, "Easy", "How is duplicate attendance prevented if a student stands in front of the webcam for multiple 2-second scans?",
               "Three layers: (1) per-frame `matched_this_frame` set prevents two faces in one frame claiming the same student, (2) pre-check of existing `Attendance` rows skips already-marked students (returning `already_marked` message), and (3) DB `UNIQUE(session_id, student_id)` enforces atomicity.",
               "So standing in front of the camera for 30 seconds records `present` once on the first valid scan and ignores subsequent scans without duplicate rows or errors.",
               "backend/app/routers/attendance.py (recognize); models.py (uq_attendance_student_session)"),
            _q(56, "Medium", "What happens when a student withdraws `face_consent`?",
               "Updating `face_consent=False` in `PUT /api/students/{id}` immediately deletes all `FaceEmbedding` rows for that student from MySQL.",
               "Without consent, attempting `POST /api/students/{id}/face` fails with HTTP 400 (`'Student has not given face-data consent'`), while faculty can still mark attendance manually.",
               "backend/app/routers/students.py (update_student, enroll_face)"),
            _q(57, "Technical", "What payload size limits protect `/api/attendance/recognize` from DoS uploads?",
               "Pydantic `RecognizeIn` mandates `min_length=5, max_length=5` frames, each `>= 100` chars, total base64 length `<= 11,200,000` chars (~8 MB), and `decode_image` caps each decoded frame at `4 MB` (`MAX_IMAGE_BYTES`).",
               "Combined with strict `LIVENESS_TIMEOUT_SECONDS = 5` CPU timeout inside `PassiveLiveness.verify()`, slow requests cannot lock worker threads indefinitely.",
               "backend/app/schemas.py (RecognizeIn); face_engine.py; passive_liveness.py"),
            _q(58, "Medium", "How does enrollment handle multiple faces appearing in the background of an enrollment photo?",
               "`students.py:enroll_face` rejects any shot where `len(usable) != 1` (requiring a single clear non-blurry face) so a bystander's embedding can never be saved under the target student's USN.",
               "Meanwhile during live classroom attendance (`recognize`), multiple faces (up to `MAX_TRACKED_FACES = 4` per burst) *are* allowed and matched independently against the class roster.",
               "backend/app/routers/students.py (enroll_face); passive_liveness.py"),
        ],
    },
    {
        "id": "sec4",
        "title": "Section 4: Datasets, Live Records & Synthetic Isolation",
        "intro": "Exact data sources, MySQL live row counts, class balances, train/test grouping, leakage prevention, and synthetic vs real boundaries.",
        "questions": [
            _q(59, "Easy", "What datasets or data sources exist in this project?",
               "Three distinct data sources: (1) Real MySQL college data (`856` verified attendance rows across `27` students & `82` closed sessions), (2) DB-isolated `synthetic_attendance` (`1,875` generated test rows labeled `SYNTHETIC_TEST_DATA`), and (3) in-memory simulated students in `synthetic.py` (`--synthetic N`) for ML benchmarking.",
               "Additionally, `docs/samples/` contains sample import fixtures (`sample_class_list.pdf`, `sample_class_list.xlsx`, `sample_timetable.xlsx`), and `backend/models/` holds 3 pre-trained ONNX vision weights.",
               "MySQL DB; backend/app/services/synthetic.py; synthetic_history.py"),
            _q(60, "Medium", "What are the exact live MySQL row counts and class balance in the current database?",
               "Verified directly: `users: 36`, `students: 27` (21 in CSE Sem 5A, 6 in CSE Sem 7A), `subjects: 14`, `face_embeddings: 34`, `timetable_slots: 24`, `class_sessions: 82` (all closed, `2026-09-01` to `2026-11-20`), `attendance: 856`, and `synthetic_attendance: 1,875` (`2026-12-01` to `2026-12-22`).",
               "Verified balance in `attendance`: `595` present (`69.5%`), `260` absent (`30.4%`), `1` excused (`0.1%`). Marking methods: `565` manual, `257` auto_absent, `33` face, `1` excused. Balance in `synthetic_attendance`: `1,368` present (`73.0%`), `507` absent (`27.0%`).",
               "Live MySQL query on backend/app/database.py"),
            _q(61, "Easy", "Is there a CSV attendance dataset stored inside `backend/ml/` right now?",
               "No. Only `backend/ml/train_model.py` exists on disk; neither `backend/ml/data/` nor `backend/ml/risk_model.joblib` currently exists.",
               "`train_model.py --synthetic 300 --export ml/data/synthetic_attendance.csv` can optionally generate and export one on demand, clearly marking every row `synthetic`.",
               "backend/ml/train_model.py"),
            _q(62, "Medium", "What are the 5 input features (`FEATURES`) and the target variable in `model_lab.py`?",
               "5 features: `[current_rate, recent_rate_5, consecutive_absences/10, elapsed_fraction, weekday_gap]`. Target: binary `shortage = int(final_percent < threshold)` (classification) and continuous `final_percent` (regression).",
               "Every feature is scaled cleanly into `[0, 1]` bounds (`percent/100`, `min(consecutive, 10)/10`, `clip(k/total, 0, 1)`, `clip(worst_wd_rate - overall_rate, 0, 1)`), keeping linear and tree features aligned.",
               "backend/app/services/model_lab.py (FEATURES, snapshots)"),
            _q(63, "Medium", "How does `snapshots()` turn a student's course history into multiple ML training rows?",
               "For each finished `(student, subject)` series, it takes snapshots after `5, 10, 15, 20, 25, 30, 40, and 50` classes (`CUTS`) and labels each early snapshot with how that student actually *finished* at the end of the term.",
               "Why? Predicting on day 40 is easy; predicting after class 5, 10, or 15 is what helps teachers intervene early. In a 40-session synthetic course (`8` cuts × `5` subjects × `300` students), this generates `12,000` labeled early-to-late training snapshots.",
               "backend/app/services/model_lab.py (CUTS, snapshots)"),
            _q(64, "Technical", "What is data leakage here, and how does `model_lab.py` prevent it?",
               "If snapshot 5 and snapshot 25 of the *same* student landed in train and test sets respectively, a random split would memorize that student's ID/behavior and inflate accuracy artificially.",
               "Our code uses `GroupShuffleSplit(test_size=0.25, random_state=seed)` and `GroupKFold` grouped strictly by `student_id`, guaranteeing all subjects and snapshots of a test student stay completely unseen during training.",
               "backend/app/services/model_lab.py (train)"),
            _q(65, "Medium", "How are missing values handled in features and data?",
               "If `recent_rate` has no prior valid non-excused classes (e.g., all excused so far), `model_features` falls back to `current_rate` (`pct / 100.0`). If `weekday_gap` has `< 2` classes per weekday, it defaults to `0.0` gap.",
               "For ML inference in `analytics.student_reports`, subjects with `< 3` held classes (`held < 3`) or `percent is None` omit ML shortage probability completely rather than guessing on missing inputs.",
               "backend/app/services/analytics.py (model_features, student_reports)"),
            _q(66, "Medium", "How are synthetic test records kept strictly separate from real student attendance?",
               "Two physical boundaries: DB-persisted test rows live exclusively in the separate `synthetic_attendance` table stamped `data_label='SYNTHETIC_TEST_DATA'`, while in-memory simulation (`synthetic.py`) uses `SYN-` IDs and never touches SQL.",
               "Official reports (`/api/reports/.../pdf`, `/excel`, `/csv`), live dashboard analytics (`VERIFIED_ONLY`), and student notifications ONLY query `attendance` + closed `class_sessions`. Synthetic data can only overlay when staff explicitly pass `?include_synthetic=true`, and responses carry warning banners.",
               "backend/app/models.py (SyntheticAttendance); routers/synthetic_data.py; student_reports.py"),
            _q(67, "Medium", "What are the 8 student archetypes simulated in `synthetic.py`?",
               "`regular` (N(0.9, 0.04)), `monday_absentee` (0.15–0.35 on Mon), `weekend_absentee` (0.1–0.3 on Sat), `subject_avoider` (0.2–0.4 on one random subject), `declining` (`base - 0.55*t`), `improving` (`0.5 + 0.45*t`), `irregular` (~0.62), and `sick_spell` (7–14 day block at 0.03).",
               "Weights `[5, 2, 2, 2, 2, 2, 2, 2]` make ~26% regular and mix distinct real-world behavioral profiles so both pattern detectors and ML classifiers can be stress-tested deterministically with a fixed `seed`.",
               "backend/app/services/synthetic.py (WEIGHTS, _build_student)"),
            _q(68, "Medium", "How does `synthetic_history.py` generate December 2026 synthetic records without clashing or duplicating?",
               "It analyzes existing attendance/synthetic baselines (`base_rate + 0.65×wd_delta + 0.65×sub_delta`), iterates missing dates <= `today()` using `TimetableSlot` (or `DEFAULT_SLOTS`), and prevents duplicates via `(student_id, subject_id, session_date, session_slot)` checks + DB unique constraint.",
               "Re-running generation on the same date window is idempotent (`inserted: 0, skipped_duplicates: N`) and never writes to `attendance` or `class_sessions` (verified by `test_synthetic_history.py`).",
               "backend/app/services/synthetic_history.py; tests/test_synthetic_history.py"),
            _q(69, "Medium", "Why isn't `real_series(db)` currently enough to train `risk_model.joblib` on live MySQL?",
               "Verified on live MySQL: `model_lab.real_series(db, 'excluded')` returns only `2` finished subject histories (requiring `held >= planned_sessions`), whereas `model_lab.train` enforces a minimum gate of `>= 40` snapshots and `>= 8` unique student groups.",
               "With 82 closed sessions across 14 subjects (~6 sessions per subject vs `planned_sessions=40`), most courses are still mid-semester—so using the transparent heuristic baseline is scientifically sounder than forcing an overfit ML model on 2 rows.",
               "backend/app/services/model_lab.py (real_series, MIN_SAMPLES=40)"),
            _q(70, "Easy", "What about the Face Recognition and Liveness datasets—where did those models come from?",
               "YuNet (`2023mar`), SFace (`2021dec`), and MiniFASNetV2 are pre-trained open-source ONNX models (`OpenCV Zoo` / `Silent-Face-Anti-Spoofing`), NOT trained from scratch on our campus dataset.",
               "At enrollment time (`POST /students/{id}/face`), we store per-student 128-D SFace gallery embeddings (`face_embeddings`), avoiding expensive neural network retraining whenever a new student joins.",
               "docs/ANTI_SPOOFING.md; backend/scripts/download_liveness_model.ps1"),
            _q(71, "Technical", "State clearly what dataset facts CANNOT be verified from available repository files.",
               "(1) No saved student face photo benchmark folder exists in the repo, so live campus YuNet/SFace ROC/FAR/FRR cannot be verified; (2) No spoof-camera attack log exists, so real-world MiniFASNetV2 APCER/BPCER is unverified; (3) No real finished end-semester dataset (`>= 40` snapshots) exists yet to measure real student ML test accuracy.",
               "Being upfront about unverified empirical benchmarks instead of inventing numbers is mandatory academic integrity.",
               "docs/TESTING.md; docs/ANTI_SPOOFING.md; backend/tests/check_face_models.py"),
            _q(72, "Medium", "How does `synthetic.py` prevent synthetic models from misleading faculty?",
               "The trained meta dictionary tags `data_source='synthetic'` and `synthetic=True`, and both the Web UI (`Models.jsx`, `Predictions.jsx`) and Android App (`demo_model_note`: `'(demo model - synthetic data)'`) display explicit badges.",
               "`insights.py` inspects `info.get('synthetic')` and exposes it cleanly in `/api/me/summary` (`model.synthetic`).",
               "backend/app/routers/insights.py; android/.../MainActivity.java"),
            _q(73, "Technical", "How does class imbalance get handled during ML model training?",
               "`LogisticRegression`, `DecisionTreeClassifier`, and `RandomForestClassifier` all set `class_weight='balanced'`, automatically scaling loss inversely proportional to class frequency (`shortage_share` vs `non-shortage`).",
               "In addition, `model_lab.py` optimizes and selects the best classifier using **F1-score** (macro/positive shortage F1) rather than raw Accuracy, which would hide missed shortage students.",
               "backend/app/services/model_lab.py (CLASSIFIERS, _f1)"),
            _q(74, "Easy", "Does `synthetic_history.py` generate records for future dates or Sundays?",
               "No by default: `end_date` is clamped to `today()`, future generation returns HTTP 400 in `/api/synthetic-attendance/generate`, and Sundays are skipped unless `include_sundays=true`.",
               "It also respects actual scheduled weekdays/periods in `TimetableSlot` for each `(department, semester, section)`.",
               "backend/app/services/synthetic_history.py; routers/synthetic_data.py"),
        ],
    },
    {
        "id": "sec5",
        "title": "Section 5: Predictive Analytics & Worked Numerical Formulas",
        "intro": "Exact implementation math in `analytics.py`, step-by-step student calculations, model fallback hierarchy, and overfitting controls.",
        "questions": [
            _q(75, "Easy", "How does the system calculate a student's current attendance percentage?",
               "`percent = (attended / held) × 100` across `closed` sessions only (`attended` and `held` follow the `excused_counts_as` rule).",
               "Example (Illustrative): A student has `14` closed sessions (`12` present, `1` absent, `1` excused). With default `excused_counts_as='excluded'`, `attended = 12`, `held = 12 + 1 = 13`, so `percent = 12 / 13 × 100 = 92.31%`.",
               "backend/app/services/analytics.py (Counter.counted, evaluate)"),
            _q(76, "Medium", "Walk through the exact Baseline End-of-Semester Projection formula with numbers.",
               "`expected_rate = 0.6 × recent_rate + 0.4 × overall_rate`; then `projected = (attended + expected_rate × remaining) / (held + remaining) × 100`.",
               "Worked Example (Illustrative): Suppose `attended = 14`, `held = 20` (`overall = 0.70`), `remaining = 20` (`planned = 40`), and over the last 5 classes the student attended 4 (`recent_rate = 0.80`). Then `expected = 0.6(0.80) + 0.4(0.70) = 0.48 + 0.28 = 0.76`. Projected = `(14 + 0.76 × 20) / (20 + 20) × 100 = 29.2 / 40 × 100 = 73.0%`.",
               "backend/app/services/analytics.py (evaluate)"),
            _q(77, "Medium", "Why weight recent 5 classes at 60% and overall rate at 40%?",
               "It catches sudden downward slumps (or genuine recovery streaks) faster than pure cumulative averages while dampening single-day noise with the 40% historical anchor.",
               "For overall multi-subject calculation (`student_reports`), the recent window widens from `5` to `10` classes.",
               "backend/app/services/analytics.py (RECENT_WINDOW=5, student_reports window=10)"),
            _q(78, "Medium", "How do you compute exact `classes_needed` when a student is below 75%?",
               "Solving `(attended + x) / (held + x) >= T/100` gives `x = ceil((T × held - 100 × attended) / (100 - T))`.",
               "Worked Example (`T = 75`, `attended = 14`, `held = 20`, `70%`): `(75 × 20 - 100 × 14) / (100 - 75) = (1500 - 1400) / 25 = 4` consecutive classes. Check: `(14 + 4) / (20 + 4) = 18 / 24 = 75.0%` exact!",
               "backend/app/services/analytics.py (evaluate)"),
            _q(79, "Medium", "How do you compute exact `can_miss` when a student is at or above 75%?",
               "Solving `attended / (held + y) >= T/100` gives `y = floor(100 × attended / T - held)`.",
               "Worked Example (`T = 75`, `attended = 12`, `held = 14`, `85.7%` — matching real CMF Phone 1 screenshot!): `floor(100 × 12 / 75 - 14) = floor(16 - 14) = 2` classes. Missing 2 drops to `12 / 16 = 75.0%`; missing 3 drops to `70.6%`.",
               "backend/app/services/analytics.py (evaluate)"),
            _q(80, "Medium", "How is `max_possible_percent` computed, and when is risk classified as `'critical'`?",
               "`max_possible = (attended + remaining) / (held + remaining) × 100`. Risk is `'critical'` whenever `max_possible < threshold`—meaning even 100% attendance for the rest of the term cannot reach 75%.",
               "Example: `attended = 10`, `held = 25`, `remaining = 10` -> `max_possible = 20 / 35 = 57.1% < 75%` -> `'critical'` ('Talk to your class advisor').",
               "backend/app/services/analytics.py (evaluate)"),
            _q(81, "Easy", "List all 5 attendance risk levels and their exact rule conditions.",
               "1) `'unknown'`: `held == 0`; 2) `'critical'`: `max_possible < threshold`; 3) `'high'`: `projected < threshold`; 4) `'medium'`: `percent < threshold` OR `projected < threshold + margin` (default margin `5%`, i.e., `75..80%`); 5) `'low'`: otherwise.",
               "These map directly to traffic lights in Android/Web UI: `low` = Green, `medium` = Yellow, `high`/`critical` = Red, `unknown` = Grey.",
               "backend/app/services/analytics.py; android/.../Format.java"),
            _q(82, "Medium", "When does an output come from the trained ML model vs baseline vs fallback?",
               "Baseline projection, risk level, `classes_needed`, and `can_miss` ALWAYS come from the deterministic mathematical rules. The trained ML model (`risk_model.joblib`, when present) ONLY *adds* two extra fields (`shortage_probability`, `ml_predicted_percent`) for `held >= 3`; if missing, those two fields remain `None` (fallback = hide ML fields gracefully).",
               "In `Format.expected()` on Android, if `ml == null`, it prints only `'XX.X% if you keep your current pattern'`; if `ml != null`, it adds a second line `'YY.Y% predicted by the ML model'`.",
               "backend/app/services/analytics.py; android/.../Format.java"),
            _q(83, "Medium", "Why not replace the mathematical baseline completely with Random Forest?",
               "First, formulas like `classes_needed` and `max_possible` are exact algebraic facts, not guesses. Second, students and HODs need transparent reasons ('attend the next 4 classes'), while ML probabilities remain secondary early-warning signals.",
               "Moreover, before a school finishes its first semester of real histories, the baseline works from day 1 without needing 40+ historical snapshots.",
               "backend/app/services/analytics.py (module docstring)"),
            _q(84, "Technical", "Explain why Linear Regression is clipped `[0, 100]` at test/prediction time.",
               "Unconstrained ordinary least squares `w·x + b` can extrapolate above `100%` or below `0%` for extreme feature combinations; `analytics._predict` clips `max(0.0, min(100.0, float(...)))` so predictions stay valid percentages.",
               "Its shortage accuracy in `model_lab.py` checks `(pred < threshold) == (y_test < threshold)`.",
               "backend/app/services/analytics.py (_predict); model_lab.py"),
            _q(85, "Technical", "How do `DecisionTree` and `RandomForest` hyperparameters prevent overfitting in `model_lab.py`?",
               "Tree depth and leaf size are bounded: Decision Tree uses `max_depth=5, min_samples_leaf=10`; Random Forest uses `max_depth=8, min_samples_leaf=5` across 150 trees.",
               "Unbounded trees memorize individual quirks (e.g., exact `elapsed=0.375`) and get 99% train accuracy but poor test F1. `min_samples_leaf=5..10` ensures every decision leaf generalizes across multiple students.",
               "backend/app/services/model_lab.py (CLASSIFIERS)"),
            _q(86, "Medium", "What happens if `planned_sessions` on a subject is inaccurate (e.g., 40 in DB vs 32 actually taught)?",
               "Remaining sessions `max(planned_sessions - held, 0)` becomes too large, inflating `max_possible` and muting `projected` swings.",
               "Both `analytics.explain_rules()` and UI notes explicitly disclose this limitation (`'Projections assume the subject's planned_sessions value is correct'`). Admins can edit `planned_sessions` per subject.",
               "backend/app/services/analytics.py (explain_rules)"),
            _q(87, "Medium", "If a student gets a medical leave approved AFTER falling below 75%, how do analytics update?",
               "`leave.apply_leave` updates covered `absent` rows to `excused`, logs `AttendanceAudit`, and all future `/analytics/*` or `/me/summary` calls recompute percentages dynamically from DB rows.",
               "Because percentages are computed on the fly from `attendance` + `class_sessions` rather than cached in a stale column on `students`, corrections reflect immediately.",
               "backend/app/services/leave.py; analytics.py"),
            _q(88, "Medium", "How does `weekday_gap` turn absence pattern data into a single ML number?",
               "Among weekdays with at least 2 classes, it finds the highest weekday absence rate `worst` and returns `clamp(worst - overall_absence_rate, 0, 1)`.",
               "Worked Example: Overall absence rate = `0.20`, Friday absence rate across 3 Fridays = `0.67`. `weekday_gap = 0.67 - 0.20 = 0.47`, signaling concentrated Friday skipping to the shortage classifier.",
               "backend/app/services/patterns.py (weekday_gap)"),
            _q(89, "Easy", "How does the Android Subject Detail screen avoid showing fake trend charts for new subjects?",
               "If fewer than 2 closed classes exist in `attendance_history`, `TrendLineChartView` draws an explicit centered empty-state message (`'At least 2 closed classes are needed to chart an attendance trend.'`) instead of plotting zeros.",
               "This guarantees visualizations never fabricate trends from missing data.",
               "android/.../TrendLineChartView.java (onDraw); SubjectDetailActivity.java"),
            _q(90, "Technical", "Can `train_model.py` train on `synthetic_attendance` rows from MySQL?",
               "No—`model_lab.real_series(db)` queries ONLY `Attendance` joined with closed `ClassSession`, completely ignoring `SyntheticAttendance`.",
               "Synthetic training inside `model_lab.py` uses `--synthetic N` (from `synthetic.py`), while `synthetic_attendance` is used exclusively by the admin Synthetic Validation UI (`/api/synthetic-attendance/validate/analytics`) to test reports/overlays without polluting real ML weights.",
               "backend/app/services/model_lab.py (real_series); routers/synthetic_data.py"),
            _q(91, "Medium", "What happens in `/api/predictions` if a student has 0 closed sessions so far?",
               "Overall & subject `percent`, `projected_percent`, `max_possible_percent`, and `ml_predicted_percent` are `None` (rendered as `'–'`), `risk_level` is `'unknown'`, and no false alert is sent.",
               "Subjects still appear in the student's dashboard list from `Student.department + semester` matching even before the first lecture is held.",
               "backend/app/services/analytics.py (student_reports)"),
            _q(92, "Medium", "Explain why parent SMS alerts enforce `min_sessions_before_alert = 3` and `alert_cooldown_days = 7`.",
               "Missing just the first class of a semester gives `0%` (`0/1`), which shouldn't panic parents; requiring 3 closed sessions avoids day-1 false alarms, and a 7-day cooldown prevents daily SMS spam.",
               "Admins can trigger an immediate override manually with `POST /api/notifications/students/{id}?force=true`.",
               "backend/app/services/sms.py (check_and_alert); config.py"),
        ],
    },
]
