import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

const EMPTY = { code: "", name: "", department: "CSE", semester: "", planned_sessions: 40 };

export default function Subjects() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const { data, error, loading, reload } = useLoad(() => api("/subjects"));
  const [form, setForm] = useState(EMPTY);
  const [editId, setEditId] = useState(null);
  const [msg, setMsg] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    const body = { ...form, semester: Number(form.semester), planned_sessions: Number(form.planned_sessions) };
    try {
      await api(editId ? `/subjects/${editId}` : "/subjects", { method: editId ? "PUT" : "POST", body });
      setMsg({ kind: "success", text: editId ? "Subject updated." : "Subject added." });
      setForm(EMPTY);
      setEditId(null);
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Subjects"
                  intro="Planned sessions is the number of classes expected this semester. Predictions use it to work out how many classes remain." />
      {isAdmin && (
        <Section title={editId ? "Edit subject" : "Add a subject"}>
          <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
          <form onSubmit={submit}>
            <div className="form-grid">
              <Field label="Code"><input value={form.code} onChange={set("code")} required maxLength={20} /></Field>
              <Field label="Name"><input value={form.name} onChange={set("name")} required maxLength={120} /></Field>
              <Field label="Department"><input value={form.department} onChange={set("department")} required /></Field>
              <Field label="Semester">
                <select value={form.semester} onChange={set("semester")} required>
                  <option value="">Choose</option>
                  {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
                </select>
              </Field>
              <Field label="Planned sessions">
                <input type="number" min={1} max={200} value={form.planned_sessions} onChange={set("planned_sessions")} required />
              </Field>
            </div>
            <div className="form-actions">
              <button className="btn">{editId ? "Save subject" : "Add subject"}</button>
              {editId && <button type="button" className="btn ghost" onClick={() => { setEditId(null); setForm(EMPTY); }}>Cancel</button>}
            </div>
          </form>
        </Section>
      )}
      <Section title="All subjects">
        <DataState loading={loading} error={error} onRetry={reload} empty={data?.length === 0}
                   emptyText={isAdmin ? "No subjects yet. Add the first one above." : "No subjects yet. Ask an administrator to add them."}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Code</th><th>Name</th><th>Department</th><th>Semester</th><th>Planned</th>{isAdmin && <th></th>}</tr></thead>
              <tbody>
                {data?.map((s) => (
                  <tr key={s.id}>
                    <td>{s.code}</td><td>{s.name}</td><td>{s.department}</td><td>{s.semester}</td>
                    <td className="num">{s.planned_sessions}</td>
                    {isAdmin && (
                      <td className="actions">
                        <button className="btn ghost small" onClick={() => { setEditId(s.id); setForm(s); window.scrollTo(0, 0); }}>Edit</button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>
    </>
  );
}
