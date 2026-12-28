# Testing

## What was tested while building this (Linux, Python 3.13, SQLite)

| Area | How | Result |
|---|---|---|
| Backend API – 34 test groups below, plus 13 student-file, 11 timetable-file, 18 certificate and 21 analytics tests | `python -m unittest tests.test_api -v` (real server, temporary SQLite DB) | **Passed** |
| Face detection on real photos | OpenCV YuNet on sample photos (1 and 2 faces) | **Passed** |
| Recognition pipeline on real photos | YuNet + a stand-in ArcFace model (SFace could not be downloaded in the build sandbox): same person matched (0.68–0.95), strangers rejected (≤0.05), two faces in one photo both identified | **Passed – with stand-in model** |
| Passive liveness integration | MiniFASNetV2 ONNX artifact loading/inference smoke check; automated fail-closed API and face-tracking tests | **Integration only; not a camera/spoof accuracy test** |
| Website end to end | Chromium driven by Playwright with a fake webcam showing an enrolled face: login (wrong + right password), add subject, register student (invalid phone rejected), enrol face from photos, create session, live recognition marked the student present, close session auto-marked the other absent, register grid, predictions, alerts, settings, absence reason approved, mobile layout, logout | **Passed** |
| Android Java | Compiled against the Android API 35 platform jar with all generated resource IDs; all XML resource references resolved; `FormatTest` unit tests; the app's exact multipart upload format accepted by the backend | **Passed** |
| Prediction model script | `ml/train_model.py` on empty data (refuses) and `--synthetic 300 --export` (compares 4 models, writes the CSV marked synthetic) | **Passed** |
| Pattern analysis on synthetic students | 400 simulated students: every Monday absentee (45), Saturday absentee (51) and one-subject avoider (38) found; no pattern reported for any of the 110 regular students | **Passed** |
| Analytics in the browser | Playwright: dashboard prediction graphs, the six graphs with hover and table views, subject filter, absence patterns (demo students 03 Mondays, 05 Saturdays, 07 one subject found), training refused on real data, trained on synthetic data, Random Forest chosen, predictions page shows ML columns with the "synthetic" warning, teacher sees no train buttons, 390 px phone width | **Passed** |
| Leave certificates in the browser | Playwright: three uploads (clean, another student's certificate, an edited PDF); the list shows the check results; a flagged one cannot be approved without the verification tick and note; rejection and verified approval; clean approval changed exactly the 6 missed classes; change history on the leave and under Reports; teacher sees no approve button; 390 px phone width without sideways scrolling | **Passed** |
| Certificate OCR | Tesseract 5 on a phone-style photo of a certificate (USN read with an O/0 confusion, still matched) | **Passed (Linux)** |
| Demo seed / remove | `scripts/seed_demo.py` (10 weeks, planted patterns, demo teacher assigned) and `--remove` | **Passed** |

## Not tested yet – do these on your Windows PC

| Item | How to check |
|---|---|
| MySQL connection and tables | Start the backend; `/api/health` shows `"database":"connected"`; in MySQL run `SHOW TABLES FROM attendance_db;` (15 tables) |
| Real SFace model accuracy | `python tests\check_face_models.py face_check` with 2+ consenting volunteers, 3+ photos each |
| Passive liveness hardware and attack testing | Follow the built-in webcam, USB webcam, lighting, print, phone/laptop display, replay-video, multi-face, switch, and disconnect checklist in `docs\ANTI_SPOOFING.md`; report sample counts, false rejects, and spoof accepts |
| Your webcam and lighting | Live attendance page with a real student |
| Student app endpoints with demo data | DEMO0003 (misses Mondays): class CSE 5 A, 78.3% "medium" (yellow), expected 77.1%, "Often absent on Mondays", Monday 70% absent; history for Sep–Nov with day-by-day classes; 39 notifications with a shortage warning; `since=server_time` returns nothing new | **Passed** |
| Announcements in the browser | Admin sends to CSE semester 5 (reaches 12 students, marked important); demo teacher can choose only "CSE semester 5 section A", sends, sees only own announcements; both appear in DEMO0003's notifications; 390 px phone width | **Passed** |
| Android Java code | compiled against Android 35 with all resources; 9 unit tests (Green/Yellow/Red mapping, month/day labels, expected-% text, chart scale, earlier tests) | **Passed** |
| Android app on an emulator/phone | Login, home, records, submit reason with a PDF, see approval; home shows class, counts and the Green/Yellow/Red pill; Predictions and graphs; Daily and monthly history (tap a month); Notifications (unread count clears); allow notifications and receive one after an announcement (may take up to ~15 min); upload a leave certificate photo, see "Being checked" → "Waiting for review" → "Approved" |
| Tesseract on Windows | Install (README 3a); `/api/health` shows `"certificate_ocr":"available"`; upload a phone photo of a certificate |
| Vite build | `npm install` and `npm run build` in `web` (it was checked with an equivalent esbuild bundle) |
| Real SMS delivery | Only after you configure a provider and set `SMS_LIVE=true` |

## The 34 automated API checks (`backend/tests/test_api.py`)

1. Health check and database connectivity
2. Login success, wrong password, unknown user; no password hash in responses
3. Lock-out after 5 failed logins (429)
4. Unauthorised requests: no token / bad token (401), faculty on admin endpoints (403)
5. Subjects: create, duplicate code (409)
6. Register a student and **read it back from the database**; search
7. Duplicate USN (409); invalid phone, semester, weak password, empty and malformed JSON (422)
8. `POST /sessions`: valid (201); duplicate slot (409); unknown subject (404); future date, empty section, missing fields (422)
9. `POST /attendance`: valid (201); duplicate (409); unknown student (404); wrong class, missing ids, bad status (422)
10. Face enrolment: valid; image with no face skipped; two faces rejected; too few images; no consent (400)
11. Recognition: marks a known face; same face again → already marked; unknown face never marked; no face; too dark; too small; corrupt image (422); two faces in one frame
12. `GET /attendance`: by session, USN, status, date + class; empty result; invalid filters (422); CSV export
13. Closing a session marks the rest absent; cannot close twice; no marking after close (409)
14. Percentages (cancelled sessions ignored), prediction risk levels, automatic mock SMS, masked phone, cooldown, manual and forced alerts
15. Threshold is configurable by admin only and changes the counts
16. Student app flow: forced password change, own data only, staff endpoints refused (403), `/me/summary`
17. Absence reason: too short (422), wrong file type (415), PDF accepted, duplicate (409), someone else's record (404), attachment download, review rules, approval → excused
18. Staff accounts; delete rules (faculty 403, student with records 409); deleted student's login removed
19. Faculty cannot close another faculty member's session (403)
20. Expired token (401) and disabled account (403)
21. A teacher with no assigned class sees no students, sessions, records, subjects, reasons, alerts or predictions, and every attempt to mark, correct, close, review or enrol in someone else's class is refused
22. Assignment rules (admin only, faculty accounts only, no duplicates); after assigning, the teacher can work in that class; two teachers can share a class; a teacher sees percentages only for their own subjects; the teacher dashboard figures; removing an assignment takes the class away but keeps recorded attendance
23. Student import preview: header names recognised, defaults applied, duplicate USN in the file, missing parent mobile, already-registered students, department taken from the USN, old .xls rejected, teachers refused
24. Student import save: rows checked again on the server (a tampered phone number is refused), logins created with temporary passwords that work and must be changed, a second import creates nothing, "update existing" moves students to a new semester and section, Excel files

25. Timetable upload: a two-sheet Excel grid is read (26 periods for 5A, lab merged into one period, teachers from initials and the legend), a teacher double-booked across classes and an unknown subject are reported, saving creates the periods and teacher assignments, a clash with a saved timetable refuses the whole save, teachers see only their own periods, photos are refused, a new upload replaces the class timetable, teachers cannot delete timetables
26. Today's timetable: a teacher sees today's own periods, "Start attendance" creates the session once and reopens it after that, another teacher is refused, a period on another day cannot be started, a teacher named in the timetable without an assignment gets it automatically
27. Leave certificate: only students can upload; end before start, too long, past the deadline, too far ahead, short reason (422) and wrong file type (415) refused; a clean certificate is analysed in the background ("none detected", dates and USN read); students never see the warning signs; overlapping upload refused (409); other students and unassigned teachers cannot see it (404); teachers read-only (403 on review); approval excuses only that student's absences inside the dates (present marks, other students and other dates unchanged); a class in the dates closed later is excused automatically; both changes are in the audit log with who made them
28. Flagged certificate: another student's certificate (wrong USN, same file as another student – both strong) cannot be approved without verification and a note; rejection needs a note and changes nothing; the student sees the note; a new upload after rejection, flagged by AI-generator markers, approved after manual verification
29. A teacher's manual correction is logged (old → new, who); a teacher without classes sees no log entries; the leave limits are admin settings and are enforced
30. The six graphs from a class with known records (ECE 3A): totals 21 present / 6 absent = 77.8%, per subject 83.3% and 66.7%, Monday 33.3% vs Wednesday 16.7% absent, risk counts, predicted vs actual per subject; one-subject filter; a teacher sees only their own classes and subjects; students refused
31. Absence patterns: the student who misses every Monday is reported (strong, "3 of 3 Monday classes"), the one who misses one subject taught only on Wednesdays is reported for the subject, not for Wednesdays, the regular student is not; the same findings appear with the predictions and in the student's own app summary
32. Model comparison: synthetic pattern test finds every planted Monday/Saturday/subject pattern and flags no regular student; training is admin-only; real records refused when no subject is finished; synthetic training compares all five, chooses one classifier, is labelled synthetic and adds no students; predictions then show probability and ML-predicted % next to the baseline; removing the model returns to the baseline
33. Student history: monthly totals and % for every month, day-by-day classes in time order for any month, invalid month refused, staff refused
34. Notifications: attendance marks (3 absent, 6 present), shortage warning with the real %, unread count and "seen"; announcements reach only the addressed class, teachers can only address their own classes, college-wide ones reach everyone, `since` returns only newer items, students cannot post, teachers cannot delete others' announcements; leave approval appears in the student's feed

File-reading tests (`python -m unittest tests.test_import_parser -v`): header names, semester formats (5, V, 5th, Sem 5), sections, department/semester from the USN, CSV with semicolons, Excel with title rows, a two-page PDF table with repeated headers, a PDF without table lines, and clear errors for scanned PDFs, .xls, files without a header and empty files.


Timetable-file tests (`python -m unittest tests.test_timetable_parser -v`): time ranges (afternoon periods without am/pm, "to", dots), day names, class titles ("V Sem 'B' Sec", "5A"), teacher matching by name, username and initials ("MS" is initials, not the title Ms), the Excel grid with merged lab cells, breaks and a legend, clashes with another class's saved timetable, a PDF grid whose legend is a separate table, the list layout (subject matched by name), teachers from existing assignments, missing section, and clear errors for photos, .xls and empty files.

Certificate tests (`python -m unittest tests.test_certificate -v`): dates in common formats (03/11/2026, 3rd November 2026, Nov 5, 2026; impossible dates ignored), day-first numeric dates, OCR look-alikes in a USN tolerated (O/0, one extra character) while a classmate's USN is not, leave period from "from … to …" and "for 3 days from …", a clean typed certificate, an edited PDF (Photoshop, modified 7 days after creation), an image with AI-generator settings, another student's certificate, dates that do not cover the leave, impossible and future dates, the same file re-used by the same and by another student, missing details and broken files (inconclusive, not an error), the verdict wording never claims "genuine", the error-level image, and OCR of a phone photo (skipped automatically if Tesseract is not installed).


Analytics tests (`python -m unittest tests.test_analytics -v`): weekday, subject, whole-day and in-a-row patterns; too few classes and chance-level differences are not reported; a subject taught on one day is not a weekday pattern; excused absences ignored; the binomial chance test; the weekday-gap model input; the synthetic dataset is repeatable, labelled and its planted patterns are found (≥ 90%); the model comparison scores all five, chooses by cross-validated F1, never splits a student across training and testing, labels synthetic data, learns something (Linear Regression error < 15 points, ROC-AUC > 0.75), saves a model that ranks a poor attender above a good one, refuses too little data, and still reads model files from before this update.
