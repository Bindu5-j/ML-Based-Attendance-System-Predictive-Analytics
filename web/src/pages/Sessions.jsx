import { useState } from "react";
import { api } from "../api";
import { useClassOptions } from "../classOptions";
import { TodayPeriods } from "../timetableParts";
import { Link, navigate } from "../router";
import { DataState, Field, fmtDate, fmtTime, Notice, PageHeader, Pager, Section, todayISO, useLoad } from "../ui";

function nowTime() {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${d.getMinutes() < 30 ? "00" : "30"}`;
}

export default function Sessions() {
  const opts = useClassOptions();
  const subjects = opts.subjects;
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const list = useLoad(() => api("/sessions", { query: { status, page, page_size: 20 } }), [status, page]);
  const [form, setForm] = useState({ subject_id: "", section: "", session_date: todayISO(), start_time: nowTime(), topic: "" });
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const subject = subjects.data?.find((s) => String(s.id) === String(form.subject_id));
  const sections = opts.sectionsFor(subject);

  async function create(e) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const s = await api("/sessions", { method: "POST",
        body: { ...form, subject_id: Number(form.subject_id), topic: form.topic || null } });
      navigate(`/sessions/${s.id}/live`);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function act(s, action) {
    const question = action === "close"
      ? `Close ${s.subject_code} – ${s.section}? Students not marked will be recorded absent.`
      : `Cancel ${s.subject_code} – ${s.section}? Use this only if the class did not happen; it will not count.`;
    if (!window.confirm(question)) return;
    try {
      await api(`/sessions/${s.id}/${action}`, { method: "POST" });
      setMsg({ kind: "success", text: action === "close" ? "Session closed." : "Session cancelled." });
      list.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Attendance sessions"
                  intro="A session is one class period. Start it from today's timetable (or create an extra one), take attendance with the camera, then close it." />
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <TodayPeriods />
      <Section title="New session (extra class not in the timetable)">
        <DataState loading={opts.loading} error={opts.error} empty={subjects.data?.length === 0}
                   emptyText={opts.isAdmin ? "No subjects exist yet. Add them on the Subjects page first."
                     : "No classes are assigned to you yet. Ask the administrator to assign your subjects and sections."}>
          <form onSubmit={create}>
            <div className="form-grid">
              <Field label="Subject">
                <select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value, section: "" })} required>
                  <option value="">Choose a subject</option>
                  {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} (sem {s.semester})</option>)}
                </select>
              </Field>
              <Field label="Section" hint={subject && sections.length === 0
                ? (opts.isAdmin ? "No registered students for this subject's semester yet" : "No section of this subject is assigned to you")
                : null}>
                <select value={form.section} onChange={set("section")} required disabled={!subject}>
                  <option value="">Choose</option>
                  {sections.map((c) => <option key={c.section} value={c.section}>{c.section} ({c.students} students)</option>)}
                </select>
              </Field>
              <Field label="Date"><input type="date" value={form.session_date} max={todayISO()} onChange={set("session_date")} required /></Field>
              <Field label="Start time"><input type="time" value={form.start_time} onChange={set("start_time")} required /></Field>
              <Field label="Topic (optional)"><input value={form.topic} onChange={set("topic")} maxLength={200} /></Field>
            </div>
            <div className="form-actions">
              <button className="btn" disabled={busy}>{busy ? "Creating…" : "Create and take attendance"}</button>
            </div>
          </form>
        </DataState>
      </Section>

      <Section title="Sessions" aside={
        <select aria-label="Filter by status" value={status} onChange={(e) => { setPage(1); setStatus(e.target.value); }}>
          <option value="">All statuses</option><option value="active">In progress</option>
          <option value="closed">Closed</option><option value="cancelled">Cancelled</option>
        </select>}>
        <DataState loading={list.loading} error={list.error} onRetry={list.reload} empty={list.data?.items.length === 0}
                   emptyText="No sessions yet.">
          {list.data && (
            <>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Date</th><th>Subject</th><th>Class</th><th>Faculty</th><th>Present</th><th>Status</th><th></th></tr></thead>
                  <tbody>
                    {list.data.items.map((s) => {
                      return (
                        <tr key={s.id}>
                          <td>{fmtDate(s.session_date)}<span className="sub">{fmtTime(s.start_time)}</span></td>
                          <td>{s.subject_code}<span className="sub">{s.topic || s.subject_name}</span></td>
                          <td>{s.department} sem {s.semester} – {s.section}</td>
                          <td>{s.faculty_name}</td>
                          <td className="num">{s.present_count}{s.status === "closed" ? ` of ${s.present_count + s.absent_count + s.excused_count}` : ` of ${s.class_strength}`}</td>
                          <td><span className={"pill " + s.status}>{s.status === "active" ? "In progress" : s.status === "closed" ? "Closed" : "Cancelled"}</span></td>
                          <td className="actions">
                            {s.status === "active" && <Link className="btn small" to={`/sessions/${s.id}/live`}>Take attendance</Link>}
                            {s.status === "active" && <button className="btn ghost small" onClick={() => act(s, "close")}>Close</button>}
                            {s.status === "active" && <button className="btn ghost small" onClick={() => act(s, "cancel")}>Cancel</button>}
                            {s.status === "closed" && <Link className="btn ghost small" to={`/reports?session_id=${s.id}`}>View records</Link>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
            </>
          )}
        </DataState>
      </Section>
    </>
  );
}
