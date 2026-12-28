# Architecture

```
 Faculty / Admin browser                    Student phone
 ┌─────────────────────────┐               ┌──────────────────────────┐
 │ React website (web/)    │               │ Android app (android/)   │
 │ five webcam frames      │               │ Java, HttpURLConnection  │
 └────────────┬────────────┘               └─────────────┬────────────┘
              │  HTTPS/HTTP + JSON, "Authorization: Bearer <JWT>"  │
              ▼                                                    ▼
 ┌────────────────────────────────────────────────────────────────────────┐
 │ FastAPI backend (backend/app)                                          │
 │  routers/   auth · students · sessions · attendance · absences ·       │
 │             insights (dashboard, predictions, notifications, settings) │
 │  security   PBKDF2 passwords, JWT, role checks on every endpoint       │
 │  services/  passive_liveness (MiniFASNetV2, ONNX Runtime)              │
 │             face_engine (OpenCV YuNet + SFace)                         │
 │             analytics   (percentages, projection, risk, optional ML)   │
 │             sms         (mock / Fast2SMS / Twilio, history, cooldown)  │
 └───────────────┬───────────────────────────────┬────────────────────────┘
                 ▼                               ▼
        MySQL (attendance_db)            backend/uploads (absence attachments)
```

The four layers from the project report map like this:

| Report layer | Implementation |
|---|---|
| Image acquisition | Browser camera on *Live attendance* sends five consecutive frames every 2 s; built-in and USB devices can be selected |
| Processing | `services/passive_liveness.py` checks tracked face crops first; only live faces proceed to `services/face_engine.py` for YuNet/SFace matching |
| Database | MySQL tables below, accessed only through SQLAlchemy (parameterised queries) |
| Application | React website for staff, Java Android app for students, both on the same REST API |

## Database tables

| Table | Key columns | Rules enforced by the database |
|---|---|---|
| `users` | username, role (admin/faculty/student), password_hash | username unique; a student user links to one student |
| `students` | usn, name, department, semester, section, parent_phone, face_consent | usn unique |
| `face_embeddings` | student_id, 128 floats | deleted with the student |
| `subjects` | code, department, semester, planned_sessions | code unique |
| `class_sessions` | subject_id, section, date, start_time, faculty_id, status | unique (subject, section, date, time) |
| `attendance` | session_id, student_id, status (present/absent/excused), method, confidence | **unique (session_id, student_id)** – one record per student per class |
| `absence_requests` | attendance_id, reason, attachment, status, reviewer | – |
| `notifications` | student_id, masked phone, message, status (pending/sent/failed/mock) | – |
| `teacher_assignments` | teacher_id, subject_id, section | unique (teacher, subject, section); decides what a teacher can see |
| `timetable_slots` | class (department, semester, section), weekday, start/end time, subject_id, teacher_id, room | unique (class, weekday, start time); a new upload replaces a class's periods |
| `leave_requests` | student_id, start/end date, reason, file (path, type, SHA-256), analysis status, verdict, extracted details, indicators, OCR text, status, reviewer, verified_manually, corrected_count | – |
| `attendance_audit` | attendance_id, session_id, student_id, old → new status, source, reference, changed_by, time | written for every change to an existing mark |
| `announcements` | title, body, department/semester/section (empty = all), important, created_by | – |
| `notice_reads` | user_id, seen_at | when a student last opened Notifications (unread count) |
| `app_settings` | key, value | threshold, leave limits etc., editable by admin |

## Main flows

**Attendance.** Faculty creates a session (`POST /api/sessions`) → five camera frames go to
`POST /api/attendance/recognize` → the backend tracks faces and checks passive liveness; only stable live
faces are compared with enrolled students of that class → a match is accepted when the similarity ≥ 0.363
*and* beats the next student by ≥ 0.05 → the backend checks the session is active and inserts the record;
a second match returns "already marked" instead of a duplicate. Missing or uncertain liveness fails closed.
Faculty can also mark by hand (`POST /api/attendance`). Closing the session (`POST /api/sessions/{id}/close`)
records every unmarked student as absent and starts the parent-alert check in the background.

**Absence reasons.** The student taps an absence in the app → `POST /api/absence-requests` (multipart, reason +
optional JPG/PNG/PDF, checked by file signature, max 5 MB) → faculty approves or rejects on the website →
approval changes the record to *excused*, which is left out of "classes held" (configurable).

**Prediction.** For each student and subject: current % (closed sessions only), a projected end-of-semester %
assuming future attendance = 0.6 × last-5-classes rate + 0.4 × overall rate, the best possible %, and how many
classes they must attend (or can still miss). Risk: critical / high / medium / low. An optional logistic
comparison (`app/services/model_lab.py`, run from the Model comparison page or `backend/ml/train_model.py`) adds
a shortage probability and an ML-predicted final % next to the baseline, and always reports what data it was
trained on.

**Model comparison.** Training data are snapshots of a student's subject record after 5, 10, 15 … classes,
labelled with how that student actually finished. Inputs: current rate, rate over the last 5 classes,
absences in a row, share of the semester elapsed, and the worst weekday's absence rate above the student's
usual rate. Students are split 75/25 (all snapshots of a student stay on one side); 5-fold cross-validation
on the training students picks the classifier with the best F1 among Logistic Regression, Decision Tree and
Random Forest; Linear Regression predicts the final %. The test students give the scores shown, next to the
baseline rule's.

**Synthetic dataset.** `app/services/synthetic.py` simulates a 16-week Monday–Saturday semester with planted
student patterns (Monday absentee, Saturday absentee, one-subject avoider, declining, improving, irregular,
sick spell, regular). It is generated in memory, every id starts with `SYN-`, and it is never written to the
database, so it cannot affect real attendance. It is used to train a demo model and to check that the pattern
analysis finds what was planted.

**Absence patterns.** `app/services/patterns.py`: a weekday or subject is reported when the student missed at
least 40% of at least 3 classes, 25+ points more than elsewhere, and a binomial test says chance is unlikely
(p < 0.01). If a weekday and a subject are both flagged, each is re-tested without the other, so a subject
taught only on Mondays is not reported as a Monday habit. Whole days missed (days with 2+ classes) and
absences in a row are also reported.

**Graphs.** Plain SVG (`web/src/charts.jsx`), no chart library. Every graph has a table view; colours were
checked for colour-blind separation (ink blue / orange / aqua for series, blue / red for present / absent).

**Alerts.** After a session closes, students whose overall % is below the threshold (and who have had at least
3 classes) get one SMS to the parent, at most once per 7 days (both configurable). Every attempt is stored with
its status. Real SMS only when `SMS_LIVE=true`.

**Leave certificates.** The student uploads dates, a reason and the certificate from the app
(`POST /api/leaves`). The request is saved immediately; the check runs in the background (OCR can take a few
seconds): text from the PDF or Tesseract OCR → USN, name, leave dates, issue date, issuer, registration number →
indicators (identity, dates, document properties such as editing software or AI-generator markers, a file
already submitted) → verdict *indicators found* / *inconclusive* / *none detected*. The admin reviews on the
website; a flagged or inconclusive certificate needs "I verified this" and a note. On approval only that
student's *absent* records inside the dates become *excused*; present marks stay; a class in the dates that is
closed later is excused automatically. Every change is written to `attendance_audit`.

**Student notifications.** Nothing is stored per message: `app/services/notices.py` builds each student's feed
from the records (attendance marks, leave and reason decisions, a shortage warning while at risk) plus
announcements, so it can never disagree with the data. The Android app shows it under Notifications and,
through a JobScheduler job about every 15 minutes, as phone notifications for anything new (no Firebase).

## Why these choices

- **FastAPI (Python)** – the face recognition and ML are Python, so one language for the whole backend avoids a
  second service. Automatic request validation and interactive docs at `/docs`.
- **OpenCV YuNet + SFace** – installs with `pip` on Windows (no dlib/C++ build), runs on a normal CPU, permissive
  licences, and OpenCV publishes a recommended match threshold.
- **Plain Android framework in Java** – no extra libraries, so the project builds with only Android Studio and is
  easy to read for beginners.
- **Hash router and SVG charts in React** – no extra packages beyond React and Vite.
