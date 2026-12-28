import { useMemo, useState } from "react";
import { api } from "../api";
import { Link } from "../router";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

// Admin page: decide which teacher teaches which subject to which section.
export default function Assignments() {
  const list = useLoad(() => api("/assignments"));
  const teachers = useLoad(() => api("/users"));
  const subjects = useLoad(() => api("/subjects"));
  const classes = useLoad(() => api("/classes"));
  const [form, setForm] = useState({ teacher_id: "", subject_id: "", section: "" });
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState("");

  const faculty = (teachers.data || []).filter((u) => u.role === "faculty" && u.is_active);
  const subject = subjects.data?.find((s) => String(s.id) === String(form.subject_id));
  const sectionChoices = (classes.data || []).filter(
    (c) => subject && c.department === subject.department && c.semester === subject.semester);

  // group the list by teacher so each teacher's load is easy to read
  const grouped = useMemo(() => {
    const rows = (list.data || []).filter((a) => !filter || String(a.teacher_id) === filter);
    const map = new Map();
    rows.forEach((a) => {
      if (!map.has(a.teacher_id)) map.set(a.teacher_id, { name: a.teacher_name, username: a.teacher_username, rows: [] });
      map.get(a.teacher_id).rows.push(a);
    });
    return [...map.values()];
  }, [list.data, filter]);
  const unassigned = faculty.filter((t) => !(list.data || []).some((a) => a.teacher_id === t.id));

  async function add(e) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const a = await api("/assignments", { method: "POST", body: {
        teacher_id: Number(form.teacher_id), subject_id: Number(form.subject_id), section: form.section } });
      setMsg({ kind: "success", text: `${a.teacher_name} now teaches ${a.subject_code} to section ${a.section} (${a.students} students).` });
      setForm({ ...form, section: "" });
      list.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function remove(a) {
    if (!window.confirm(`Remove ${a.subject_code} section ${a.section} from ${a.teacher_name}? Attendance already recorded is kept.`)) return;
    try {
      const r = await api(`/assignments/${a.id}`, { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      list.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Teacher assignments"
                  intro="A teacher sees only the subjects and sections assigned here: their students, sessions, reports and predictions." />
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>

      <Section title="Assign a class">
        <DataState loading={teachers.loading || subjects.loading} error={teachers.error || subjects.error}
                   empty={faculty.length === 0 || subjects.data?.length === 0}
                   emptyText={faculty.length === 0
                     ? "No active teacher accounts yet. Add one under Staff accounts first."
                     : "No subjects yet. Add them on the Subjects page first."}>
          <form onSubmit={add}>
            <div className="form-grid">
              <Field label="Teacher">
                <select value={form.teacher_id} onChange={(e) => setForm({ ...form, teacher_id: e.target.value })} required>
                  <option value="">Choose a teacher</option>
                  {faculty.map((t) => <option key={t.id} value={t.id}>{t.full_name} ({t.username})</option>)}
                </select>
              </Field>
              <Field label="Subject">
                <select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value, section: "" })} required>
                  <option value="">Choose a subject</option>
                  {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} ({s.department} sem {s.semester})</option>)}
                </select>
              </Field>
              <Field label="Section" hint={subject && sectionChoices.length === 0
                ? "No students registered for this semester yet; you can still type a section" : "e.g. A"}>
                <input list="section-choices" value={form.section} required maxLength={5} disabled={!subject}
                       onChange={(e) => setForm({ ...form, section: e.target.value.toUpperCase() })} />
                <datalist id="section-choices">
                  {sectionChoices.map((c) => <option key={c.section} value={c.section}>{c.students} students</option>)}
                </datalist>
              </Field>
            </div>
            <div className="form-actions">
              <button className="btn" disabled={busy}>{busy ? "Assigning…" : "Assign class"}</button>
            </div>
          </form>
        </DataState>
      </Section>

      <Section title="Current assignments" aside={
        <select aria-label="Show one teacher" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All teachers</option>
          {faculty.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
        </select>}>
        {unassigned.length > 0 && !filter && (
          <Notice kind="warn">
            No classes assigned yet: {unassigned.map((t) => t.full_name).join(", ")}. They will see an empty dashboard until you assign one.
          </Notice>
        )}
        <DataState loading={list.loading} error={list.error} onRetry={list.reload} empty={grouped.length === 0}
                   emptyText="No classes are assigned yet.">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Teacher</th><th>Subject</th><th>Class</th><th>Students</th><th></th></tr></thead>
              <tbody>
                {grouped.flatMap((g) => g.rows.map((a, i) => (
                  <tr key={a.id}>
                    <td>{i === 0 ? <>{g.name}<span className="sub">{g.username} · {g.rows.length} class{g.rows.length > 1 ? "es" : ""}</span></> : ""}</td>
                    <td>{a.subject_code}<span className="sub">{a.subject_name}</span></td>
                    <td>{a.department} sem {a.semester} – {a.section}</td>
                    <td className="num">{a.students}</td>
                    <td className="actions"><button className="btn danger ghost small" onClick={() => remove(a)}>Remove</button></td>
                  </tr>
                )))}
              </tbody>
            </table>
          </div>
        </DataState>
        <p className="muted" style={{ marginBottom: 0 }}>
          Teacher accounts are created under <Link to="/users">Staff accounts</Link>.
        </p>
      </Section>
    </>
  );
}
