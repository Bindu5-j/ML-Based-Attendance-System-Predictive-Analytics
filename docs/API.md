# API reference

Base URL: `http://localhost:8000/api` · Full interactive docs: http://localhost:8000/docs
All requests except login and health need `Authorization: Bearer <token>`.
Errors always look like `{"detail": "..."}` (validation errors: `{"detail": [{"loc": [...], "msg": "..."}]}`).

## PowerShell set-up for the examples

```powershell
$base = "http://localhost:8000/api"
$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType "application/json" `
         -Body (@{ username = "admin"; password = "YOUR_PASSWORD" } | ConvertTo-Json)
$h = @{ Authorization = "Bearer $($login.access_token)" }
# To see the error body when a call fails:
#   try { ... } catch { $_.Exception.Response.StatusCode.value__; $_.ErrorDetails.Message }
```

## The three core attendance endpoints

### Who can see what

- **Admin (HOD):** everything.
- **Teacher (faculty):** only the subject + section pairs assigned to them under *Teacher assignments*, and the
  students of those classes. Asking for anything else returns 403 ("not assigned to you") or 404 (a student
  outside their classes is reported as not found). Every endpoint below applies this rule on the server.
- **Student:** only their own records (Android app).

### `POST /sessions` – create an attendance session (admin, assigned teacher)

```powershell
$body = @{ subject_id = 1; section = "A"; session_date = (Get-Date -Format "yyyy-MM-dd"); start_time = "09:00"; topic = "UML" } | ConvertTo-Json
$s = Invoke-RestMethod -Method Post -Uri "$base/sessions" -Headers $h -ContentType "application/json" -Body $body
$s
```

| Case | Status |
|---|---|
| Created | **201** with `id`, `status: "active"`, `class_strength`, counts |
| No/invalid token | 401 |
| Student account | 403 |
| Subject does not exist | 404 |
| Missing fields, date in the future or > 30 days back, section with no students | 422 |
| Same subject + section + date + time already exists | 409 |

Check in MySQL: `SELECT * FROM class_sessions ORDER BY id DESC LIMIT 1;`

### `POST /attendance` – mark a student by hand (admin, teacher of that class)

```powershell
$body = @{ session_id = $s.id; usn = "4MN23CS016"; status = "present" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/attendance" -Headers $h -ContentType "application/json" -Body $body
```

| Case | Status |
|---|---|
| Recorded | **201** with the record (`method: "manual"`) |
| Student/session not found (unknown student) | 404 |
| Student inactive or not in the session's class; neither `student_id` nor `usn` | 422 |
| Already recorded for this session (duplicate) | 409 |
| Session closed or cancelled | 409 |

The database also has `UNIQUE(session_id, student_id)`, so a duplicate can never be stored even if two requests
arrive together. Check: `SELECT * FROM attendance WHERE session_id = <id>;`

### `GET /attendance` – search records (admin, faculty; students get only their own)

Filters (all optional): `session_id, student_id, usn, date, date_from, date_to, department, semester, section,
subject_id, status (present|absent|excused), page, page_size (≤500)`.

```powershell
Invoke-RestMethod -Uri "$base/attendance?session_id=$($s.id)" -Headers $h
Invoke-RestMethod -Uri "$base/attendance?status=absent&department=CSE&date_from=2026-10-01" -Headers $h
```

Response: `{"items": [...], "total": 12, "page": 1, "page_size": 50}`. No matches → `items: []`, `total: 0`.
Bad filter values (e.g. `status=late`, `date=yesterday`, `date_from` after `date_to`) → 422.
Cancelled sessions are never included. CSV version: `GET /attendance/export.csv` with the same filters.

## All endpoints

| Method & path | Who | Purpose |
|---|---|---|
| POST `/auth/login` | anyone | `{username, password}` → token + user. 5 failures in 5 min → 429 |
| GET `/auth/me` · POST `/auth/change-password` | logged in | current user · change own password |
| GET/POST `/users`, PATCH `/users/{id}` | admin | staff accounts (create, disable, reset password) |
| GET `/students`, GET `/students/{id}` | admin: all · teacher: own classes | search and view |
| POST `/students`, PUT/DELETE `/students/{id}` | admin | register, edit; delete refused if records exist |
| POST `/students/import/preview` | admin | multipart `file` (.xlsx, .csv, .pdf) + optional `default_department`, `default_semester`, `default_section`, `update_existing` → every row with status new / update / exists / error and its problems. Nothing is saved |
| POST `/students/import/commit` | admin | `{rows: [...], update_existing}` → rows are checked again, then saved; returns the one-time temporary passwords |
| POST `/timetable/import/preview` | admin | multipart `file` (.xlsx, .pdf, .csv) + optional `default_semester`, `default_section` → every period found, with problems (unknown subject/teacher, clashes); nothing saved |
| POST `/timetable/import/commit` | admin | `{periods: [...], create_assignments}` → checked again; replaces those classes' timetables; refuses the whole save (409) if any period has a problem |
| GET `/timetable` | admin: any class · teacher: own periods | filters `department`, `semester`, `section`, `mine` |
| GET `/timetable/classes` · DELETE `/timetable/class` | staff · admin | classes that have a timetable · remove one class's timetable |
| GET `/timetable/today` | staff | today's periods (teacher: own) with the session status of each |
| POST `/timetable/slots/{id}/start` | teacher of that period / admin | opens today's session for the period, creating it the first time |
| GET/POST `/assignments`, DELETE `/assignments/{id}` | admin | which teacher teaches which subject to which section |
| GET `/assignments/mine` | staff | the logged-in teacher's own classes |
| GET `/teacher/overview` | teacher (admin: `?teacher_id=`) | teacher dashboard: their classes, today, students below threshold |
| POST `/students/{id}/reset-password` | staff | new temporary app password |
| GET/POST/DELETE `/students/{id}/face` | staff | enrolment status · enrol 3–10 images (base64) · remove face data |
| GET `/subjects`, POST/PUT `/subjects` | read: admin all, teacher own · write: admin | subjects with planned sessions |
| GET `/classes` | staff | department/semester/section combinations with student counts |
| GET `/sessions`, GET `/sessions/{id}` | staff | list (filters: status, session_date, subject_id, section, mine) |
| POST `/sessions/{id}/close` · `/cancel` | teacher of that class or admin | close (unmarked → absent, alerts) · cancel (ignored in stats) |
| POST `/attendance/recognize` | staff | `{session_id, frames: [five base64 JPEG/PNG frames]}` → liveness gate then faces with status marked / already_marked / spoof / liveness_uncertain / unknown / ambiguous / low_quality |
| PATCH `/attendance/{id}` | teacher of that class or admin | correct a status |
| POST `/absence-requests` | student | multipart: `attendance_id`, `reason`, optional `attachment` |
| GET `/absence-requests` | student: own · staff: all | filter by `status` |
| GET `/absence-requests/{id}/attachment` | owner or staff | download the file |
| POST `/absence-requests/{id}/review` | staff | `{decision: approved|rejected, note}` |
| GET `/analytics/summary` | admin | institution dashboard: students, teachers, today, classes, risk |
| GET `/analytics/students` | staff | per-student percentages |
| GET `/predictions`, GET `/predictions/students/{id}` | staff | risk, projection, rules and model info |
| GET `/notifications` · POST `/notifications/run-check` · POST `/notifications/students/{id}` | staff (force: admin) | alert history · check everyone · alert one parent |
| GET/PUT `/settings` | read: staff · write: admin | threshold, cooldown, recognition strictness |
| GET `/me/summary` | student | own overall and per-subject attendance and advice, ML outputs when a model exists, and own absence patterns (`patterns.findings`, `patterns.weekdays`) |
| GET `/me/history` | student | `?month=YYYY-MM` → `months` (present/absent/excused/% for every month) and `days` of that month (default: latest), each with its classes in time order |
| GET `/me/notifications` | student | newest first, last 45 days: attendance marks, shortage warning, leave and absence-reason decisions, announcements for the student's class; `unread`, `server_time`. `?since=<ISO time>` returns only items from that time on (the app's background check) |
| POST `/me/notifications/seen` | student | marks everything as read (unread count 0) |
| POST `/announcements` | admin: anyone · teacher: one of their own classes | `{title, body, department?, semester?, section?, important}`; empty target = all students |
| GET `/announcements` · DELETE `/announcements/{id}` | admin: all · teacher: own and college-wide / own only | |
| POST `/leaves` | student | multipart: `start_date`, `end_date` (YYYY-MM-DD), `reason` (10+ chars), `certificate` (JPG/PNG/PDF ≤ 5 MB). Checks: end ≥ start, at most `leave_max_days` days, ends no more than `leave_deadline_days` ago, starts ≤ 30 days ahead, no overlap with a pending/approved leave. The certificate is analysed in the background |
| GET `/leaves` | student: own (status and correction only, no warning signs) · teacher: their students (read-only) · admin: all | filters `status`, `verdict` (staff) |
| GET `/leaves/{id}` | owner, teacher of the student, admin | staff get the verdict, indicators, extracted details, OCR text, the classes in the leave period with what approval will change, and the change history |
| GET `/leaves/{id}/certificate` · `/error-level` | owner/staff · staff | the uploaded file · error-level image for JPEG photos (visual aid only) |
| POST `/leaves/{id}/review` | admin | `{decision: approved|rejected, note, verified}`. Rejection needs a note. A certificate that is not "none_found" can only be approved with `verified: true` and a note. Approval changes every *absent* record of that student in the dates to *excused* (logged) |
| POST `/leaves/{id}/reanalyse` | admin | run the automatic check again (pending leaves only) |
| GET `/attendance-audit` | admin: all · teacher: own classes | every attendance change: old → new status, source (`manual_correction`, `absence_request`, `leave`), reference, who, when; filters `student_id`, `session_id`, `source` |
| GET `/analytics/charts` | admin: all · teacher: own classes and subjects | the six graphs from real records (closed classes): `monthly`, `subjects`, `present_absent`, `predicted_vs_actual` (class average now vs baseline and ML prediction per subject), `weekday` (absence rate per weekday), `risk_distribution`. Filters `department`, `semester`, `section`, `subject_id` |
| GET `/analytics/patterns` | staff (scoped) | students whose records show a weekday, subject, whole-day or in-a-row absence pattern, with the rules; filter `type` |
| GET `/analytics/models` | staff | the current model: data source (real or synthetic), the comparison table, the chosen model and why, predicted-vs-actual test points, per-pattern results |
| POST `/analytics/models/train` | admin | `{source: synthetic|real, students: 40–2000, seed}` → compares the four models and saves the chosen one. Real data needs finished subjects (422 otherwise) |
| DELETE `/analytics/models` | admin | remove the model; predictions go back to the baseline only |
| GET `/analytics/synthetic-demo` | staff | `?students=48&seed=7` → simulated students with planted patterns and what the pattern analysis found. Generated per request, never stored |
| GET `/health` | anyone | database, face-engine, liveness-engine and certificate-OCR status |

`POST /attendance/recognize` requires five consecutive frames. The backend checks face tracking,
image quality, and MiniFASNetV2 liveness before computing recognition embeddings. Only live faces can
be matched against the class roster; missing/uncertain liveness never falls back to face recognition
alone. Single-image requests from older clients fail validation. See
[ANTI_SPOOFING.md](ANTI_SPOOFING.md) for model setup and limitations.
