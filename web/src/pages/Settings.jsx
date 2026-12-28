import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

const FIELDS = [
  ["attendance_threshold", "Required attendance (%)", "Students below this are flagged and their parents alerted.", "number", 1, 100, 1],
  ["risk_margin", "Risk margin (%)", "Projected attendance within this margin above the threshold counts as medium risk.", "number", 0, 50, 0.5],
  ["min_sessions_before_alert", "Classes before first alert", "No parent alert until at least this many classes are held.", "number", 1, 100, 1],
  ["alert_cooldown_days", "Days between alerts", "At most one alert per student in this many days.", "number", 0, 60, 1],
  ["recognition_threshold", "Face match threshold", "Higher is stricter. 0.363 is OpenCV's recommended value for SFace.", "number", 0.2, 0.9, 0.001],
  ["recognition_margin", "Face match margin", "The best match must beat the next student by this much, otherwise it is not marked.", "number", 0, 0.5, 0.001],
  ["leave_max_days", "Longest leave per certificate (days)", "Students cannot request more days than this in one upload.", "number", 1, 180, 1],
  ["leave_deadline_days", "Certificate deadline (days)", "Certificates must be uploaded within this many days after the leave ends.", "number", 1, 365, 1],
  ["min_face_size", "Minimum face size (px)", "Smaller faces are rejected as too far from the camera.", "number", 20, 400, 1],
];

export default function Settings() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const { data, error, loading, reload } = useLoad(() => api("/settings"));
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState(null);
  useEffect(() => { if (data) setForm(data); }, [data]);

  async function save(e) {
    e.preventDefault();
    const body = {};
    FIELDS.forEach(([k]) => { body[k] = Number(form[k]); });
    body.excused_counts_as = form.excused_counts_as;
    try {
      setForm(await api("/settings", { method: "PUT", body }));
      setMsg({ kind: "success", text: "Settings saved. Percentages and predictions now use the new values." });
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Settings" intro={isAdmin ? null : "Only administrators can change these values."} />
      <DataState loading={loading} error={error} onRetry={reload}>
        {form && (
          <>
            <Section title="Attendance and recognition">
              <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
              <form onSubmit={save}>
                <fieldset disabled={!isAdmin} style={{ border: 0, padding: 0, margin: 0 }}>
                  <div className="form-grid">
                    {FIELDS.map(([k, label, hint, type, min, max, step]) => (
                      <Field key={k} label={label} hint={hint}>
                        <input type={type} min={min} max={max} step={step} value={form[k]}
                               onChange={(e) => setForm({ ...form, [k]: e.target.value })} required />
                      </Field>
                    ))}
                    <Field label="Approved absence reasons" hint="How an excused absence affects the percentage.">
                      <select value={form.excused_counts_as} onChange={(e) => setForm({ ...form, excused_counts_as: e.target.value })}>
                        <option value="excluded">Leave the class out of the count</option>
                        <option value="present">Count it as attended</option>
                      </select>
                    </Field>
                  </div>
                  {isAdmin && <div className="form-actions"><button className="btn">Save settings</button></div>}
                </fieldset>
              </form>
            </Section>
            <Section title="SMS provider">
              <p style={{ margin: 0 }}>
                Provider: <strong>{form.sms.configured_provider}</strong> · Live sending: <strong>{form.sms.live ? "on" : "off (mock)"}</strong>
                {" "}· Credentials present: <strong>{form.sms.credentials_present ? "yes" : "no"}</strong>
              </p>
              <p className="muted" style={{ marginBottom: 0 }}>
                These come from backend/.env so API keys never pass through the website. Restart the backend after changing them.
              </p>
            </Section>
          </>
        )}
      </DataState>
    </>
  );
}
