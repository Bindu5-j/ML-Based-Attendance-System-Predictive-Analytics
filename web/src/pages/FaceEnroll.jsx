import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link } from "../router";
import { DataState, fileToDataUrl, Notice, PageHeader, Section, useCamera, useLoad } from "../ui";

const MAX_SHOTS = 6;

export default function FaceEnroll({ params }) {
  const { user } = useAuth();
  const { data: student, error, loading, reload } = useLoad(() => api(`/students/${params.id}`), [params.id]);
  const cam = useCamera();
  const [shots, setShots] = useState([]);
  const [msg, setMsg] = useState(null);
  const [rejected, setRejected] = useState([]);
  const [busy, setBusy] = useState(false);

  function take() {
    const img = cam.capture(0.9);
    if (img) setShots((s) => [...s, img].slice(-MAX_SHOTS));
  }

  async function addFiles(e) {
    const files = [...e.target.files].slice(0, MAX_SHOTS);
    const urls = await Promise.all(files.map(fileToDataUrl));
    setShots((s) => [...s, ...urls].slice(-MAX_SHOTS));
    e.target.value = "";
  }

  async function submit() {
    setBusy(true);
    setMsg(null);
    setRejected([]);
    try {
      const r = await api(`/students/${params.id}/face`, { method: "POST", body: { images: shots } });
      setMsg({ kind: "success", text: r.message + "." });
      setRejected(r.rejected || []);
      setShots([]);
      cam.stop();
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
      setRejected(err.detail?.rejected || []);
    } finally {
      setBusy(false);
    }
  }

  async function removeFace() {
    if (!window.confirm("Delete this student's face data?")) return;
    try {
      const r = await api(`/students/${params.id}/face`, { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <DataState loading={loading} error={error} onRetry={reload}>
      {student && (
        <>
          <PageHeader title={`Enrol face: ${student.full_name}`}
                      intro={`${student.usn} · ${student.department} sem ${student.semester} – ${student.section}. Currently ${student.face_samples} face sample(s) on record.`}>
            <Link className="btn ghost" to="/students">Back to students</Link>
          </PageHeader>
          <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
          {rejected.length > 0 && (
            <Notice kind="warn">
              Not used: {rejected.map((r) => `photo ${r.image} – ${r.reason}`).join("; ")}
            </Notice>
          )}
          {!student.face_consent ? (
            <Section>
              <Notice kind="warn">
                Face consent is not recorded for this student.{" "}
                {user.role === "admin"
                  ? <><Link to={`/students/${student.id}/edit`}>Edit the student</Link> and tick the consent box first.</>
                  : "Ask the administrator to record the student's consent first."}
              </Notice>
            </Section>
          ) : (
            <div className="live">
              <Section title="Camera">
                <div className="camera">
                  <video ref={cam.videoRef} muted playsInline aria-label="Camera preview" />
                  {cam.state !== "on" && (
                    <div className="placeholder">
                      {cam.state === "starting" ? "Starting camera…" : "Camera is off. Start it, or upload photos instead."}
                    </div>
                  )}
                </div>
                <Notice kind="error">{cam.error}</Notice>
                <div className="camera-bar">
                  {cam.state === "on"
                    ? <><button className="btn" onClick={take} disabled={shots.length >= MAX_SHOTS}>Take photo</button>
                        <button className="btn ghost" onClick={cam.stop}>Stop camera</button></>
                    : <button className="btn" onClick={cam.start}>Start camera</button>}
                  <label className="btn ghost">
                    Upload photos
                    <input type="file" accept="image/jpeg,image/png" multiple hidden onChange={addFiles} />
                  </label>
                </div>
              </Section>
              <Section title={`Photos (${shots.length} of ${MAX_SHOTS})`}>
                <p className="muted" style={{ marginTop: 0 }}>
                  Take 3 to 6 photos with only this student in frame, good front lighting, and small changes of
                  angle between shots. The photos are turned into face features and then discarded.
                </p>
                <div className="thumbs">
                  {shots.map((s, i) => (
                    <figure key={i}>
                      <img src={s} alt={`Photo ${i + 1}`} />
                      <button className="btn small danger" aria-label={`Remove photo ${i + 1}`}
                              onClick={() => setShots(shots.filter((_, j) => j !== i))}>×</button>
                    </figure>
                  ))}
                </div>
                <div className="form-actions">
                  <button className="btn" disabled={shots.length < 3 || busy} onClick={submit}>
                    {busy ? "Enrolling…" : "Save face enrolment"}
                  </button>
                  {student.face_samples > 0 && (
                    <button className="btn danger ghost" onClick={removeFace}>Delete face data</button>
                  )}
                </div>
              </Section>
            </div>
          )}
        </>
      )}
    </DataState>
  );
}
