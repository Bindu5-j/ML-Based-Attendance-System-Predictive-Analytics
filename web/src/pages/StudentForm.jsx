import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link, navigate } from "../router";
import { DataState, Field, Notice, PageHeader, Section } from "../ui";

const EMPTY = { usn: "", full_name: "", department: "CSE", semester: "", section: "A", email: "", parent_name: "",
                parent_phone: "", face_consent: false, initial_password: "", status: "active" };

// Map FastAPI validation errors onto the matching form fields.
function fieldErrors(err) {
  const out = {};
  if (Array.isArray(err?.detail)) {
    err.detail.forEach((e) => {
      const f = (e.loc || []).slice(-1)[0];
      if (f) out[f] = e.msg.replace(/^Value error, /, "");
    });
  }
  return out;
}

export default function StudentForm({ params }) {
  const editing = Boolean(params.id);
  const { user } = useAuth();
  const [form, setForm] = useState(EMPTY);
  const [loading, setLoading] = useState(editing);
  const [loadError, setLoadError] = useState(null);
  const [errors, setErrors] = useState({});
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [resetPw, setResetPw] = useState("");

  useEffect(() => {
    if (!editing) return;
    api(`/students/${params.id}`)
      .then((s) => setForm({ ...EMPTY, ...s, email: s.email || "" }))
      .catch(setLoadError)
      .finally(() => setLoading(false));
  }, [editing, params.id]);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  async function submit(e) {
    e.preventDefault();
    setErrors({});
    setMsg(null);
    setBusy(true);
    const body = { ...form, semester: Number(form.semester), email: form.email || null };
    try {
      if (editing) {
        delete body.usn; delete body.initial_password;
        await api(`/students/${params.id}`, { method: "PUT", body });
        setMsg({ kind: "success", text: "Changes saved." });
      } else {
        delete body.status;
        const s = await api("/students", { method: "POST", body });
        // confirm the record really exists in the database before reporting success
        const saved = await api(`/students/${s.id}`);
        navigate(saved.face_consent ? `/students/${saved.id}/face` : "/students");
      }
    } catch (err) {
      setErrors(fieldErrors(err));
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete ${form.usn}? This cannot be undone.`)) return;
    try {
      await api(`/students/${params.id}`, { method: "DELETE" });
      navigate("/students");
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function resetPassword() {
    try {
      const r = await api(`/students/${params.id}/reset-password`, { method: "POST", body: { new_password: resetPw } });
      setMsg({ kind: "success", text: r.message });
      setResetPw("");
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title={editing ? `Edit ${form.usn || "student"}` : "Register student"}
                  intro={editing ? null : "The student logs in to the Android app with their USN and the temporary password below, and must change it on first login."} />
      <DataState loading={loading} error={loadError}>
        <Section>
          <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
          <form onSubmit={submit} noValidate={false}>
            <div className="form-grid">
              {!editing && (
                <Field label="USN" hint="e.g. 4MN23CS016" error={errors.usn}>
                  <input value={form.usn} onChange={set("usn")} required maxLength={20} />
                </Field>
              )}
              <Field label="Full name" error={errors.full_name}>
                <input value={form.full_name} onChange={set("full_name")} required maxLength={120} />
              </Field>
              <Field label="Department" error={errors.department}>
                <input value={form.department} onChange={set("department")} required maxLength={20} />
              </Field>
              <Field label="Semester" error={errors.semester}>
                <select value={form.semester} onChange={set("semester")} required>
                  <option value="">Choose</option>
                  {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </Field>
              <Field label="Section" error={errors.section}>
                <input value={form.section} onChange={set("section")} required maxLength={5} />
              </Field>
              <Field label="Email (optional)" error={errors.email}>
                <input type="email" value={form.email} onChange={set("email")} maxLength={120} />
              </Field>
              <Field label="Parent or guardian name" error={errors.parent_name}>
                <input value={form.parent_name} onChange={set("parent_name")} required maxLength={120} />
              </Field>
              <Field label="Parent mobile number" hint="10-digit Indian mobile; receives attendance alerts" error={errors.parent_phone}>
                <input type="tel" value={form.parent_phone} onChange={set("parent_phone")} required />
              </Field>
              {!editing && (
                <Field label="Temporary app password" hint="8+ characters with letters and numbers" error={errors.initial_password}>
                  <input value={form.initial_password} onChange={set("initial_password")} required minLength={8} />
                </Field>
              )}
              {editing && (
                <Field label="Status">
                  <select value={form.status} onChange={set("status")}>
                    <option value="active">Active</option>
                    <option value="inactive">Inactive (left the course; history is kept)</option>
                  </select>
                </Field>
              )}
              <label className="check wide">
                <input type="checkbox" checked={form.face_consent} onChange={set("face_consent")} />
                <span>
                  <strong>The student has agreed to face recognition.</strong>{" "}
                  Only numeric face features are stored, never the photos. Unticking this later deletes the face data.
                </span>
              </label>
            </div>
            <div className="form-actions">
              <button className="btn" disabled={busy}>{editing ? "Save changes" : "Register student"}</button>
              <Link className="btn ghost" to="/students">Cancel</Link>
              {editing && <Link className="btn ghost" to={`/students/${params.id}/face`}>Enrol face</Link>}
            </div>
          </form>
        </Section>

        {editing && (
          <Section title="App password">
            <p className="muted" style={{ marginTop: 0 }}>Set a new temporary password if the student forgot theirs.</p>
            <div className="filters">
              <Field label="New temporary password">
                <input value={resetPw} onChange={(e) => setResetPw(e.target.value)} minLength={8} />
              </Field>
              <button className="btn ghost" disabled={resetPw.length < 8} onClick={resetPassword}>Reset password</button>
            </div>
          </Section>
        )}
        {editing && user.role === "admin" && (
          <Section title="Delete student">
            <p className="muted" style={{ marginTop: 0 }}>
              Only possible when the student has no attendance records. Otherwise set the status to inactive.
            </p>
            <button className="btn danger ghost" onClick={remove}>Delete student</button>
          </Section>
        )}
      </DataState>
    </>
  );
}
