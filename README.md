# ML-Based Attendance System Predictive Analysis

MIT Thandavapura · Dept. of CS&E · 2025–26

One backend and one database, used by two apps:

| Part | Who uses it | What it does |
|---|---|---|
| **Website** (`web/`, React) | Admin (HOD) and teachers | **Admin:** students, subjects, staff accounts, teacher assignments, timetables, leave-certificate review, settings, institution dashboard, analytics graphs, model comparison. **Teachers:** only their assigned classes – own dashboard, webcam attendance, class register, reports, analytics graphs, predictions, absence reasons, alerts |
| **Android app** (`android/`, **Java**) | Students | Name, USN, class; overall and per-subject attendance with present/absent counts; Green/Yellow/Red indicator; expected end-of-semester % and shortage chance; absence patterns; daily and monthly history; subject-wise prediction and weekday graphs; notifications (attendance marks, shortage warnings, leave decisions, announcements) on the phone; absence reasons and leave certificates |
| **Backend** (`backend/`, Python FastAPI) | Both apps | REST API, MySQL storage, OpenCV face recognition, prediction, SMS |

See `docs/ARCHITECTURE.md` for how the parts fit together, `docs/API.md` for every endpoint with PowerShell
examples, `docs/TESTING.md` for what has been tested and how, and `docs/DEMO.md` for the college demonstration.

---

## 1. Install the tools (once)

| Tool | Version | Used for |
|---|---|---|
| Python | 3.12 (python.org, tick "Add to PATH") | backend |
| MySQL Server | 8.x (MySQL Installer for Windows) | database |
| Node.js | 20 or newer LTS | website |
| Android Studio | current version | Android app (it brings its own JDK and SDK) |
| Tesseract OCR | 5.x (UB Mannheim Windows installer) | reading photos of leave certificates – optional, see section 3a |

Check in a new PowerShell window:

```powershell
py -3.12 --version
node --version
mysql --version     # if "not recognized", use "MySQL 8.x Command Line Client" from the Start menu instead
```

## 2. Create the MySQL database

Open **MySQL Command Line Client** (Start menu), log in as root, and run (choose your own password):

```sql
CREATE DATABASE attendance_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'attendance_app'@'localhost' IDENTIFIED BY 'Choose-A-Strong-Password-1';
GRANT ALL PRIVILEGES ON attendance_db.* TO 'attendance_app'@'localhost';
FLUSH PRIVILEGES;
```

The backend creates the tables itself on first start. `backend/sql/schema_mysql.sql` shows the exact tables,
keys and constraints if you want to review them.

## 3. Backend

PowerShell, in the project folder:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # copy the output
notepad .env
```

In `.env` set:
- `DATABASE_URL=mysql+pymysql://attendance_app:YOUR_PASSWORD@localhost:3306/attendance_db?charset=utf8mb4`
- `SECRET_KEY=` the long random text you just printed

Then:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\download_models.ps1   # YuNet + SFace face models
powershell -ExecutionPolicy Bypass -File .\scripts\download_liveness_model.ps1  # MiniFASNetV2 anti-spoof model
python scripts\create_admin.py --username admin --full-name "Your Name"   # asks for a password
python -m unittest discover -s tests -v                               # 97 tests, uses a temporary database
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/api/health. Expected:
`{"status":"ok","database":"connected","face_engine":"available","liveness_engine":"available","certificate_ocr":"available"}`
(`certificate_ocr` says what is missing if Tesseract is not installed – see 3a).
Interactive API docs: http://localhost:8000/docs

> `--host 0.0.0.0` lets the Android phone on the same Wi-Fi reach the server. Windows Firewall will ask once;
> allow it on **private** networks.

Optional: `python scripts\seed_demo.py` adds clearly-labelled demo students and 10 weeks of past classes (with
planted Monday / Saturday / one-subject absence patterns) so the
dashboard and predictions have data (`--remove` deletes them again).

## 3a. Tesseract OCR for leave certificates (recommended)

Leave certificates arrive as phone photos or PDFs. Typed PDFs are read without anything extra; **photos and
scanned PDFs need Tesseract** (free, open source). Without it those certificates are marked *Inconclusive* and
must be checked by eye.

1. Download the Windows installer **tesseract-ocr-w64-setup-5.x.exe** from
   https://github.com/UB-Mannheim/tesseract/wiki and install with the default options
   (folder `C:\Program Files\Tesseract-OCR`). English is included.
2. Check in a new PowerShell window: `& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version`
3. Nothing else is needed: the backend finds it in that folder. If you installed it elsewhere, set
   `TESSERACT_CMD=D:\path\to\tesseract.exe` in `backend\.env`.
4. Restart the backend; `/api/health` should show `"certificate_ocr":"available"`.

## 4. Website

A second PowerShell window (keep the backend running):

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173 and log in as the admin. The camera works on `localhost` in Chrome or Edge.

To serve the website from the backend instead (one address for everything): `npm run build`, then restart the
backend and open http://localhost:8000.

## 5. Android app (Java)

1. Android Studio → **Open** → choose the `android` folder. Let Gradle sync finish. If it asks to install
   SDK Platform 35 or to upgrade the Android Gradle Plugin, accept.
2. Run ▶ on an emulator, or on a phone with USB debugging enabled.
3. On the login screen set **Server address**:
   - Emulator: `http://10.0.2.2:8000` (already filled in)
   - Real phone: `http://<your PC's IP>:8000`. Find the IP with `ipconfig` (IPv4 Address of the Wi-Fi adapter). The phone must be on the same Wi-Fi.
4. Log in with a student's USN and the temporary password set when the student was registered. The app makes
   the student choose a new password first.

5. On Android 13 and newer the app asks to **allow notifications** – tap Allow. About every 15 minutes (when
   Android lets it and the phone has a connection) the app asks the server for news and shows new attendance
   marks, shortage warnings, leave decisions and announcements as phone notifications. This needs the phone to
   reach the server, so on Wi-Fi it only works while the phone is on the college/PC network. Instant push to
   phones anywhere would need Firebase Cloud Messaging (a free Firebase project) and a public server.

Command-line build (optional): `cd android; .\gradlew.bat assembleDebug` → `app\build\outputs\apk\debug\app-debug.apk`.

## 6. SMS alerts

The default is **mock mode**: alerts are recorded on the *Parent SMS alerts* page but nothing is sent.
For real SMS, in `backend/.env` set `SMS_PROVIDER=fast2sms` (or `twilio`), add the API key, and set
`SMS_LIVE=true`. Restart the backend. Indian business SMS normally needs DLT registration; Fast2SMS's
"Quick SMS" route (`FAST2SMS_ROUTE=q`) is meant for testing. Never paste API keys into chat or commit `.env`.

## 7. Important limitations

- Passive face liveness checks use MiniFASNetV2 across five webcam frames before face recognition.
  Camera/model failures fail closed for camera-based attendance. See [docs/ANTI_SPOOFING.md](docs/ANTI_SPOOFING.md)
  for model setup, limitations, and the required real-camera/spoof test checklist. The model is not
  calibrated for your cameras until you evaluate consenting live and attack samples in your environment;
  no spoof acceptance or genuine-user rejection rates have been measured here.
- Face recognition accuracy depends on lighting, camera and enrolment photos. Measure it on volunteers with
  `python tests\check_face_models.py <folder>` before claiming any accuracy figure.
- Predictions are estimates. The baseline is a transparent rule. The ML model (Model comparison page, or
  `python ml\train_model.py`) compares Linear Regression, Logistic Regression, Decision Tree and Random Forest;
  trained on real records it needs finished subjects (all planned classes held). Until then it can be trained
  on the **synthetic test dataset** – simulated students that are never stored in the database – and is then
  labelled "synthetic – demo only" everywhere it appears. Remove that demo model before real use.
- Absence patterns are descriptive and need enough classes (at least 3 on a weekday or in a subject) and a
  difference that is unlikely to be chance; a new student will show none.
- **Leave-certificate checks are indicators, not proof.** The automatic check reads the text and the file's
  properties and lists warning signs (wrong USN, dates that do not match, editing software, AI-generator
  markers, re-used files). It can miss a skilled forgery and can raise false alarms; "No indicators detected"
  does **not** prove a certificate is genuine. There is no reliable way to prove text was written by AI.
  The HOD/admin always makes the decision, and approving a flagged certificate requires a manual verification note.
- The demo server uses HTTP on the local network. A real deployment needs HTTPS.

## Privacy

Face photos are **not stored**. Only 128-number face features are kept, and only after the student's consent
is recorded. Unticking consent deletes them. Parent phone numbers are masked in the alert history.
Absence attachments are stored under `backend/uploads` with random file names and are visible only to the
student and staff. Back up the MySQL database with:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe" -u attendance_app -p attendance_db > backup.sql
```
