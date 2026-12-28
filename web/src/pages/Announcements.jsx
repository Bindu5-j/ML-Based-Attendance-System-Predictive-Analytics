import { useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { DataState, Field, fmtDateTime, Notice, PageHeader, Section, useLoad } from "../ui";

// Announcements appear in the students' Android app (Notifications), and as a phone notification when the
// app checks for news. The admin can address everyone, a department, a semester or one class; a teacher
// only the classes assigned to them.
export default function Announcements() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const list = useLoad(() => api("/announcements"));
  const classes = useLoad(() => (isAdmin ? api("/classes") : api("/assignments/mine")), [isAdmin]);
  const [msg, setMsg] = useState(null);

  const options = useMemo(() => {
    const seen = new Map();
    for (const c of classes.data || []) {
      const key = `${c.department}|${c.semester}|${c.section}`;
      if (!seen.has(key)) seen.set(key, { key, department: c.department, semester: c.semester, section: c.section, students: c.students });
    }
    return [...seen.values()].sort((a, b) => a.key.localeCompare(b.key));
  }, [classes.data]);
  const departments = [...new Set(options.map((o) => o.department))].sort();

  async function remove(a) {
    try {
      await api(`/announcements/${a.id}`, { method: "DELETE" });
      setMsg({ kind: "success", text: `Deleted "${a.title}". Students no longer see it.` });
      list.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Announcements"
                  intro={isAdmin
                    ? "Important notices for students. They appear under Notifications in the students' app, and as a phone notification when the app next checks for news."
                    : "Notices for the classes assigned to you. They appear under Notifications in your students' app."} />
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <div className="two-col">
        <Section title="New announcement">
          <DataState loading={classes.loading} error={classes.error} onRetry={classes.reload}
                     empty={!isAdmin && options.length === 0} emptyText="You have no assigned classes, so you cannot send announcements yet.">
            <Composer isAdmin={isAdmin} options={options} departments={departments}
                      onSent={(text) => { setMsg({ kind: "success", text }); list.reload(); }}
                      onError={(text) => setMsg({ kind: "error", text })} />
          </DataState>
        </Section>
        <Section title="Sent">
          <DataState loading={list.loading} error={list.error} onRetry={list.reload} empty={list.data?.items.length === 0}
                     emptyText="No announcements yet.">
            <ul className="announcements">
              {list.data?.items.map((a) => (
                <li key={a.id} className={a.important ? "important" : ""}>
                  <div className="ann-head">
                    <strong>{a.title}</strong>
                    {(isAdmin || a.created_by_id === user.id) && (
                      <button className="btn ghost small danger" onClick={() => remove(a)} aria-label={`Delete ${a.title}`}>Delete</button>
                    )}
                  </div>
                  <p>{a.body}</p>
                  <span className="sub">
                    {a.important && <><b>Important</b> · </>}{a.audience} ({a.students} student{a.students === 1 ? "" : "s"}) ·{" "}
                    {a.created_by || "—"} · {fmtDateTime(a.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          </DataState>
        </Section>
      </div>
    </>
  );
}

function Composer({ isAdmin, options, departments, onSent, onError }) {
  const empty = { title: "", body: "", important: false, department: "", semester: "", section: "", cls: "" };
  const [f, setF] = useState(empty);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const semesters = [...new Set(options.filter((o) => o.department === f.department).map((o) => o.semester))].sort();
  const sections = [...new Set(options.filter((o) => o.department === f.department && String(o.semester) === f.semester)
    .map((o) => o.section))].sort();

  let target = {};
  if (isAdmin) {
    target = { department: f.department || null, semester: f.department && f.semester ? Number(f.semester) : null,
               section: f.department && f.semester && f.section ? f.section : null };
  } else if (f.cls) {
    const o = options.find((x) => x.key === f.cls);
    target = { department: o.department, semester: o.semester, section: o.section };
  }
  const reach = isAdmin
    ? options.filter((o) => (!target.department || o.department === target.department)
        && (!target.semester || o.semester === target.semester) && (!target.section || o.section === target.section))
        .reduce((n, o) => n + (o.students || 0), 0)
    : options.find((x) => x.key === f.cls)?.students;

  async function send(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const a = await api("/announcements", { method: "POST", body: { title: f.title, body: f.body, important: f.important, ...target } });
      onSent(`Sent "${a.title}" to ${a.audience} (${a.students} students).`);
      setF(empty);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={send}>
      <Field label="Title"><input value={f.title} onChange={set("title")} maxLength={120} required minLength={3} /></Field>
      <Field label="Message"><textarea rows={4} value={f.body} onChange={set("body")} maxLength={1000} required minLength={3} /></Field>
      {isAdmin ? (
        <div className="filters" style={{ margin: "4px 0 0" }}>
          <Field label="Department">
            <select value={f.department} onChange={(e) => setF({ ...f, department: e.target.value, semester: "", section: "" })}>
              <option value="">All students</option>{departments.map((d) => <option key={d}>{d}</option>)}
            </select>
          </Field>
          <Field label="Semester">
            <select value={f.semester} disabled={!f.department} onChange={(e) => setF({ ...f, semester: e.target.value, section: "" })}>
              <option value="">All</option>{semesters.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
          <Field label="Section">
            <select value={f.section} disabled={!f.semester} onChange={set("section")}>
              <option value="">All</option>{sections.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
        </div>
      ) : (
        <Field label="Class">
          <select value={f.cls} onChange={set("cls")} required>
            <option value="">Choose one of your classes</option>
            {options.map((o) => <option key={o.key} value={o.key}>{o.department} semester {o.semester} section {o.section}</option>)}
          </select>
        </Field>
      )}
      <label className="check" style={{ marginTop: 8 }}>
        <input type="checkbox" checked={f.important} onChange={set("important")} />
        <span>Important (highlighted in the app)</span>
      </label>
      {reach !== undefined && <p className="muted" style={{ margin: "10px 0 0" }}>Will reach about {reach} student{reach === 1 ? "" : "s"}.</p>}
      <div className="form-actions">
        <button className="btn" disabled={busy || (!isAdmin && !f.cls)}>Send announcement</button>
      </div>
    </form>
  );
}
