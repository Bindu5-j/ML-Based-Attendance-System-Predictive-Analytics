# College demonstration checklist

Use volunteers who agreed to face recognition. Keep `SMS_LIVE=false` unless you have a working provider.

## Before the demo
- [ ] MySQL running; backend started with `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- [ ] http://localhost:8000/api/health shows database connected and face engine available
- [ ] Website open (http://localhost:5173 or, after `npm run build`, http://localhost:8000)
- [ ] App installed on a phone on the same Wi-Fi; server address set to `http://<PC IP>:8000`
- [ ] Good front lighting for the webcam
- [ ] At least one subject exists (Subjects page) with a sensible *planned sessions* value

## Flow (about 10 minutes)

1. **Registration** – Students → Register student. Show a validation error (wrong phone), then a successful
   registration with face consent ticked.
2. **Face enrolment** – take 4–5 photos with the webcam → *Save face enrolment*. Point out that only face features
   are stored, not photos.
3. **Session** – Attendance sessions → choose subject and section → *Create and take attendance*.
4. **Recognition** – *Start camera* → *Start recognition*. The volunteer looks at the camera → green box with
   their name, roster shows Present. Then show an unenrolled person → red "Unknown", nothing marked. Show that
   the same student again says "already marked" (no duplicates).
5. **Close session** – unmarked students become Absent automatically. Reports → *Class register* shows the P/A grid.
6. **Student app** – volunteer logs in on the phone (forced password change), sees attendance and advice
   ("attend the next N classes"), taps the absence → writes a reason → attaches a PDF/photo → sends.
7. **Review** – Absence reasons page → open attachment → Approve → the phone now shows the class as Excused.
7a. **Leave certificate** – on the phone: *Upload leave certificate*, pick the days the volunteer was absent,
   attach a photo of a (clearly labelled sample) certificate. Website → Leave certificates → open it: show what was
   read, the indicators and the classes that will change. Approve → those absences become Excused; Reports →
   *Correction history* shows who changed what. Mention that "No indicators detected" is not proof of genuineness.
8. **Prediction** – Shortage predictions page: explain current %, projected %, best possible %, risk levels and
   the rule used. (With `scripts/seed_demo.py` data there are students in every risk level.)
8a. **Analytics** – Analytics & graphs: walk through the six graphs (hover a bar, "Show table"), then the
   Absence patterns table: Demo Student 03 (Mondays), 05 (Saturdays), 07 (one subject).
8b. **Model comparison** – show the synthetic pattern test (planted patterns found), click *Train on real
   records* (refused – no finished subjects yet, which is honest), then *Train on synthetic data*: the four
   models are compared and the best one is chosen. Point out the "synthetic – demo only" labels, then
   *Remove model* at the end.
9. **Parent alert** – Parent SMS alerts → *Check all students now* → alert recorded (mock). Explain cooldown and
   that live sending is one setting away.
10. **Security** – log in to the website with a student account → refused; show `/docs` and that every endpoint
    needs a token.

## Questions to be ready for

- *"Can it detect AI-made or edited certificates?"* – It looks for indicators (editing software or AI-generator
  markers in the file, a PDF changed after creation, wrong USN or dates, a re-used file). These can be removed
  by a careful forger and can also appear innocently, so the HOD verifies flagged certificates and the system
  never calls a certificate genuine.
- *Can a photo fool it?* Yes – there is no liveness detection; it is listed as a limitation and future work.
- *How accurate is it?* Show the numbers from `tests/check_face_models.py` on your volunteers – not a general claim.
- *Is the ML prediction trained on real data?* The baseline rule is always used; a trained model is shown with
  its data source. Synthetic-data models are labelled as demo only.
- *What if two students look alike?* The best match must beat the next student by a margin, otherwise
  "Unsure – mark manually".
