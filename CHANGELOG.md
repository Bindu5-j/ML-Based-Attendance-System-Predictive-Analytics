# Changelog

## Update 7 – Website redesign: modern register look, dark mode, toasts, animations

- New look across every page, keeping the college-register identity: icons in the menu, rounded panels,
  clearer type sizes, and the red margin line beside every page title.
- Dashboards open with **today's register**: the date, a greeting, how many classes are taking attendance,
  today's present/absent ribbon, and quick buttons (Start attendance, Add student / My timetable).
  Key figures count up when the page opens.
- **Dark mode**: the moon/sun button in the menu (and in the top bar on phones). It follows the computer's
  setting until you choose, and remembers your choice. Graph colours have their own dark-mode versions.
- **Toast confirmations**: "Saved", "Sent", "Approved" etc. pop up in the corner and fade away; errors stay
  on the page where they happened.
- **Loading placeholders** instead of "Loading…", a soft page transition, animated dialogs. All motion is
  switched off when the computer's "reduce motion" setting is on.
- **Phones and tablets**: a top bar with a menu button; the menu slides in and closes after you pick a page
  (or with Esc / tapping outside).
- Login page redesigned: headings only, a live date and clock, and a register that fills itself in day by
  day while a face scan "marks" each roll (decorative sample, not real students); a Show/Hide password
  button, a spinner while logging in, and a shake when the password is wrong. On phones it goes straight to
  the form.
- Fixed: the Settings page refused to save with the default face match threshold 0.363 ("enter a valid
  value") because the field only accepted two decimals.

After updating: restart the website (`npm run dev`, or `npm run build` if you serve the built site). The
backend is unchanged.


## Update 6 – Student Android app: dashboard, history, predictions, notifications

What changed (Android app, Java)
- **Home**: name, USN, department · semester · section; overall %, present / absent / excused counts;
  **Green / Yellow / Red** indicator (a coloured pill with words, so it is clear without colour too);
  what to do next; **expected attendance at the end of the semester** (and the ML prediction and shortage
  chance when a model is trained – marked "demo model" if it was trained on synthetic data); the student's
  **absence patterns** (e.g. "Often absent on Mondays"); each subject with its own indicator.
- **Daily and monthly history**: a monthly attendance graph and list; tap a month to see every day and class.
- **Predictions and graphs**: a subject-wise prediction graph (now / expected / ML), the weekday absence
  pattern graph, and the numbers as text under each graph.
- **Notifications**: attendance marked present / absent / excused, shortage warnings, leave certificate
  received / approved / rejected, absence-reason decisions, and announcements. The button on the home
  screen shows how many are new.
- **Phone notifications** without Firebase: about every 15 minutes the app checks the server and shows new
  items in the phone's notification bar (Android 13+ asks for permission once). See README section 5.

Website
- **Announcements** page: the admin can send a notice to everyone, a department, a semester or one class;
  teachers only to their own classes. Students get it under Notifications in the app.

Backend
- New: `GET /me/history`, `GET /me/notifications`, `POST /me/notifications/seen`, `/announcements`.
- New tables `announcements` and `notice_reads` (created automatically; existing data untouched).

After updating
1. Restart the backend; `python -m unittest discover -s tests` → 97 tests OK (1 skipped without Tesseract).
2. Restart the website; open **Announcements** and send one to a class.
3. Android Studio: open the `android` folder, let Gradle sync, run the app again (version 1.1). Log in as a
   student (e.g. `DEMO0003` / `Demo@1234` with the demo data), allow notifications, and look at the home
   screen, **Predictions and graphs**, **Daily and monthly history** and **Notifications**.


## Update 5 – Predictive analytics: patterns, model comparison, synthetic dataset, six graphs

What changed
- **Analytics & graphs** page (admin: everything; teachers: their own classes and subjects), with filters for
  department, semester, section and subject. Six graphs from the attendance in the database:
  monthly attendance, subject-wise attendance, present vs absent, predicted vs actual, weekday absence pattern,
  risk distribution. Hover a bar for details; every graph has a **Show table** button.
- **Absence patterns** for every student, from their own records:
  - "Often absent on Mondays" (any weekday), "Often misses 21CS52" (one subject), "Missed 5 whole days",
    "Absent for the last 4 classes in a row";
  - reported only with enough classes and when the difference is unlikely to be chance (binomial test);
  - a subject taught only on certain days is not mistaken for a weekday habit (and the other way round).
  Shown on the Analytics page, as tags on Shortage predictions, and in the student's app summary (ready for
  the Android update).
- **Model comparison** page: Linear Regression, Logistic Regression, Decision Tree and Random Forest are
  compared with the baseline rule on the same data, using students the models have never seen and 5-fold
  cross-validation. The best classifier (by F1) gives the shortage probability; Linear Regression gives a
  predicted end-of-semester %. The page shows the score table, why the model was chosen, a predicted-vs-actual
  scatter plot, what the Random Forest relies on, and results per kind of student.
- **Synthetic test dataset** (as the guide suggested): simulated students with planted patterns – Monday
  absentee ("Student A"), Saturday absentee ("Student B"), one-subject avoider ("Student C"), declining,
  improving, irregular, sick spell, regular. Generated in memory, ids start with `SYN-`, **never stored in the
  database**, so real attendance cannot be affected. The page shows that the planted patterns are found.
- Training on **real records** works once subjects are finished (all planned classes held); until then the
  website says so instead of training on too little data.
- **Shortage predictions**: new columns "ML predicted" and "Probability" (overall and per subject) when a
  model exists, plus pattern tags. Everything from a synthetic model is labelled "demo only".
- **Dashboards** (admin and teacher): prediction graphs – risk distribution and predicted vs actual.
- `scripts/seed_demo.py` now creates 10 weeks of demo classes with planted patterns and assigns the demo teacher.
- `ml/train_model.py` runs the same four-model comparison from the command line; `--export file.csv` writes the
  synthetic records (every row marked synthetic).
- Tests now always use a temporary database, whatever order the test files run in.

Database
- No new tables. The model file `backend/ml/risk_model.joblib` has a new format; an old one keeps working
  (probability only) until you train again.

After updating
1. No new packages (scikit-learn was already installed). Restart the backend and the website.
2. `python -m unittest discover -s tests` → 95 tests OK (1 skipped only if Tesseract is missing).
3. Open **Analytics & graphs** and **Model comparison**. For a demo with data:
   `python scripts\seed_demo.py --remove` (if you seeded before), then `python scripts\seed_demo.py`.
4. Train on synthetic data to show the comparison; click **Remove model** before using predictions for real.


## Update 4 – Leave certificates and attendance change history

What changed
- **Android app: Upload leave certificate.** The student chooses the first and last day, writes the reason and
  attaches a photo or PDF of the certificate (required). **My leave certificates** shows each one as
  *Being checked* → *Waiting for review* → *Approved* / *Rejected*, with how many absences were excused and the
  reviewer's note.
- **Automatic check** (backend, runs in the background after upload):
  - reads the text – typed PDFs directly, photos and scanned PDFs with Tesseract OCR;
  - finds the USN, the student's name, the leave period, the issue date, the hospital/doctor and the registration number;
  - looks for warning signs: a different USN, the name missing, certificate dates that do not cover the
    requested days, an issue date in the future, a PDF or photo made with editing software (Photoshop, Canva,
    online PDF editors …), AI-generator markers in the file, a PDF changed long after it was created, the same
    file already submitted by this or another student;
  - result: **Possible AI/editing indicators detected**, **Inconclusive**, or **No indicators detected – this
    does not prove the certificate is genuine**. The wording never claims a certificate is genuine or fake.
  - Students do not see the warning signs (that would teach forgers what is checked).
- **Website: Leave certificates** (admin reviews; teachers can view their students' certificates):
  the result with every indicator and its strength, what was read from the certificate next to what was
  requested, the full OCR text, an error-level view for JPEG photos (visual aid only), and every class in the
  leave dates with what approval will change.
  - Approving a flagged or inconclusive certificate requires ticking **"I have verified this certificate
    myself"** and a note; rejecting requires a note.
  - **On approval** every class the student was *absent* for inside the dates becomes *excused* – only that
    student, only those dates; classes they attended stay *present*. A class in the dates that is closed later
    is excused automatically. A pending absence reason for one of those classes is settled by the certificate.
- **Attendance change history** (Reports → Correction history, and on each leave): every change to a mark –
  teacher corrections, approved absence reasons, leave certificates – with old and new status, who, when and why.
- **Settings:** longest leave per certificate (default 30 days) and the upload deadline after the leave ends
  (default 30 days).
- Admin dashboard: the "to review" figure now counts absence reasons and leave certificates.

Database
- New tables `leave_requests` and `attendance_audit`, created automatically on startup. Existing data is not
  changed. (Changes made before this update are not in the history.)

After updating
1. In the backend window (venv active): `pip install -r requirements.txt` (adds pytesseract, pypdfium2, Pillow).
2. Install Tesseract OCR – README section 3a. Optional, but without it photos are marked *Inconclusive*.
3. `python -m unittest discover -s tests -v` → 71 tests OK (1 skipped only if Tesseract is missing).
4. Restart the backend and the website; rebuild/run the Android app in Android Studio.
5. Try it: log in to the app as a student who was absent, upload a certificate for those days, then open
   **Leave certificates** on the website as admin.


## Update 3 – Timetable

What changed
- **Timetable page** (admin): upload each class's weekly timetable as Excel (.xlsx), PDF or CSV.
  - The usual college grid is understood: days down the side, period times across the top ("9:00-9:55",
    afternoon "1:45-2:40" without am/pm), subject codes in the cells, tea/lunch breaks and non-teaching periods
    (Library, Sports, Mentoring) ignored, labs merged over several periods become one period.
  - The class comes from the title ("Semester: V  Section: A", "V Sem 'B' Sec") or the sheet name ("5A").
  - Teachers are found from the cell ("21CS51 (RK)" – initials, name or username), from a subject–faculty list
    under the timetable, or from an existing teacher assignment.
  - Subjects can be written as codes, full names, or short forms such as "AI" for Artificial Intelligence.
  - A simple list layout (one period per row) is also accepted; download the template from the page.
- **Check before saving**: every period with its class, time, subject and teacher; problems are listed –
  unknown subjects or teachers, two periods at the same time in a class, a teacher in two classes at once
  (also against timetables already saved). Week view shows the result as a grid.
- **Saving replaces the class's timetable** and (optionally) creates the teacher assignments it implies.
- **Teachers: Today's timetable** on the dashboard and the Attendance sessions page, with a
  **Start attendance** button per period. The session gets the period's subject, section and start time, so
  attendance is always tied to the right timetable period. Pressing it again reopens the same session.
- **My timetable** (teachers): a weekly grid of their own periods.
- Photos of timetables cannot be read yet (that needs OCR); the page says so.

Database
- New table `timetable_slots`, created automatically on startup. Existing data is not changed.

After updating
1. Restart the backend (no new packages in this update).
2. Make sure the subjects and teacher accounts exist, then upload the timetable under **Timetable**.
   Try `docs/samples/sample_timetable.xlsx` (test data: subjects 21CS51–21CS54 and 21CSL57, teachers
   "Ravi Kumar", "Meena S", "Anil Rao"). Sheet 5B has a deliberate teacher clash and an unknown subject.


## Update 2 – Bulk student import

What changed
- **Import students** (Students → Import from file, admin only): upload a class list as Excel (.xlsx), CSV or PDF.
- Column names are recognised automatically (USN / Reg No, Name of the Student, Sem, Sec, Branch, Father Mobile ...).
  Title lines above the header and headers repeated on every PDF page are handled.
- Every row is checked **before anything is saved**: duplicate USNs in the file, students already registered,
  missing or invalid parent mobile numbers, missing name/section/semester, invalid USNs and emails.
- Missing department is taken from the USN branch code (CS → CSE), missing semester can be estimated from the
  USN admission year, or you can give a department/semester/section for the whole file. Estimated values are always
  shown as warnings for you to check.
- **App logins are created automatically** with a random temporary password per student. Download them once as a
  CSV after the import; each student must change the password at first login.
- **Update existing students**: re-upload next semester's list to move students to their new semester and section.
  Passwords, face data and attendance stay as they are.
- Download a ready-made template, and try `docs/samples/sample_class_list.xlsx` / `.pdf` (fake test data).
- Scanned (photographed) PDFs cannot be read; the page says so and asks for the Excel/CSV version instead.
- The website now says "Cannot reach the backend server" instead of "Request failed (500)" when the backend is not running.

After updating
1. `pip install -r requirements.txt` (adds `openpyxl` and `pdfplumber`).
2. Restart the backend. No database changes in this update.


## Update 1 – Teacher assignments and role-based dashboards

What changed
- **Teacher assignments** (new admin page): the admin decides which teacher teaches which subject to which section.
- **Teachers see only their own classes**: students, sessions, attendance records, class register, predictions,
  absence reasons and alerts are limited to the assigned subject + section pairs. This is enforced by the backend.
- **Teacher dashboard** (new): assigned classes with class attendance, sessions held, students below the threshold
  in the teacher's subjects, today's attendance, sessions in progress and recent sessions.
- **Admin dashboard**: adds total teachers, today's present/absent, and students per department/semester/section.
- **Student records are admin-only** now (register, edit, reset password), as the requirements document asks.
  Teachers can still view their students and enrol faces.
- **Parent SMS "check all students"** is admin-only. Teachers can still alert the parent of one of their students.
- **College time zone** (`TIMEZONE=Asia/Kolkata`): "today" no longer depends on the server's clock, so the system
  works correctly when hosted on a cloud server that runs in UTC.

Database
- New table `teacher_assignments`. It is created automatically when the backend starts. Existing tables and data
  are not changed.

After updating
1. `pip install -r requirements.txt` (adds `tzdata`).
2. Restart the backend.
3. Log in as admin → **Teacher assignments** → assign each teacher's subjects and sections.
   Until then a teacher's dashboard is empty and they cannot create sessions.
