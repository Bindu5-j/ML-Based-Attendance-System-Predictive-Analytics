import { useMemo, useState } from "react";
import { api, downloadFile } from "../api";
import { useClassOptions } from "../classOptions";
import { DataState, Field, fmtDate, fmtTime, Mark, Notice, PageHeader, Pager, Section, useLoad } from "../ui";
import { methodText } from "./Dashboard";
import { CorrectionHistory } from "./Leaves";
import StudentReport from "./StudentReport";

function hashQuery() {
  const q = window.location.hash.split("?")[1] || "";
  return Object.fromEntries(new URLSearchParams(q));
}

export default function Reports() {
  const initial = hashQuery();
  const [tab, setTab] = useState(
    initial.tab === "student" ? "student" : initial.session_id ? "records" : initial.tab === "history" ? "history" : "register"
  );
  return (
    <>
      <PageHeader title="Reports & register"
                  intro="The register shows a whole class at a glance. Records lets you filter, correct and export individual entries." />
      <div className="header-actions" role="tablist" style={{ marginBottom: 16 }}>
        <button role="tab" aria-selected={tab === "register"} className={"btn" + (tab === "register" ? "" : " ghost")}
                onClick={() => setTab("register")}>Class register</button>
        <button role="tab" aria-selected={tab === "records"} className={"btn" + (tab === "records" ? "" : " ghost")}
                onClick={() => setTab("records")}>Attendance records</button>
        <button role="tab" aria-selected={tab === "student"} className={"btn" + (tab === "student" ? "" : " ghost")}
                onClick={() => setTab("student")}>Student report</button>
        <button role="tab" aria-selected={tab === "history"} className={"btn" + (tab === "history" ? "" : " ghost")}
                onClick={() => setTab("history")}>Correction history</button>
      </div>
      {tab === "register" ? <Register /> : tab === "records" ? <Records initial={initial} /> : tab === "student" ? <StudentReport /> : <CorrectionHistory />}
    </>
  );
}

// ---------------------------------------------------------------- class register grid
function Register() {
  const opts = useClassOptions();
  const subjects = opts.subjects;
  const [subjectId, setSubjectId] = useState("");
  const [section, setSection] = useState("");
  const subject = subjects.data?.find((s) => String(s.id) === subjectId);
  const sections = opts.sectionsFor(subject);
  const records = useLoad(
    () => (subject && section
      ? api("/attendance", { query: { subject_id: subject.id, section, page_size: 500 } })
      : Promise.resolve(null)),
    [subjectId, section]
  );
  const threshold = useLoad(() => api("/settings")).data?.attendance_threshold ?? 75;

  const grid = useMemo(() => {
    const items = (records.data?.items || []).filter((r) => r.session_status === "closed");
    const sessions = [...new Map(items.map((r) => [r.session_id, r])).values()]
      .sort((a, b) => (a.session_date + a.start_time).localeCompare(b.session_date + b.start_time));
    const students = [...new Map(items.map((r) => [r.student_id, r])).values()].sort((a, b) => a.usn.localeCompare(b.usn));
    const cell = new Map(items.map((r) => [`${r.student_id}-${r.session_id}`, r.status]));
    return { sessions, students, cell };
  }, [records.data]);

  return (
    <Section title="Class register">
      <div className="filters">
        <Field label="Subject">
          <select value={subjectId} onChange={(e) => { setSubjectId(e.target.value); setSection(""); }}>
            <option value="">Choose a subject</option>
            {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}</option>)}
          </select>
        </Field>
        <Field label="Section">
          <select value={section} onChange={(e) => setSection(e.target.value)} disabled={!subject}>
            <option value="">Choose</option>
            {sections.map((c) => <option key={c.section}>{c.section}</option>)}
          </select>
        </Field>
      </div>
      {!subject || !section ? (
        <p className="muted">Choose a subject and section to see its register.</p>
      ) : (
        <DataState loading={records.loading} error={records.error} empty={grid.sessions.length === 0}
                   emptyText="No closed sessions for this class yet.">
          {records.data?.total > 500 && <Notice kind="warn">Showing the latest 500 records only.</Notice>}
          <div className="table-wrap">
            <table className="register">
              <thead>
                <tr>
                  <th className="name">Student</th>
                  {grid.sessions.map((s) => (
                    <th key={s.session_id} title={`${fmtDate(s.session_date)} ${fmtTime(s.start_time)}`}>
                      {new Date(s.session_date + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" })}
                    </th>
                  ))}
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {grid.students.map((st) => {
                  const marks = grid.sessions.map((s) => grid.cell.get(`${st.student_id}-${s.session_id}`));
                  const present = marks.filter((m) => m === "present").length;
                  const counted = marks.filter((m) => m === "present" || m === "absent").length;
                  const pct = counted ? (present / counted) * 100 : null;
                  return (
                    <tr key={st.student_id}>
                      <td className="name">{st.student_name}<span className="sub">{st.usn}</span></td>
                      {marks.map((m, i) => (
                        <td key={i} className={m ? m[0].toUpperCase() : ""}
                            aria-label={m || "no record"}>{m ? m[0].toUpperCase() : "·"}</td>
                      ))}
                      <td className={"total" + (pct !== null && pct < threshold ? " below" : "")}>
                        {present}/{counted}{pct !== null ? ` · ${pct.toFixed(0)}%` : ""}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="muted" style={{ fontSize: ".88rem" }}>
            P present · A absent · E excused (approved reason, not counted). Red totals are below {threshold}%.
          </p>
        </DataState>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- filterable records
function Records({ initial }) {
  const [f, setF] = useState({ session_id: initial.session_id || "", usn: "", date_from: "", date_to: "", department: "",
                               semester: "", section: "", subject_id: "", status: "" });
  const [page, setPage] = useState(1);
  const [msg, setMsg] = useState(null);
  const subjects = useLoad(() => api("/subjects"));
  const list = useLoad(() => api("/attendance", { query: { ...f, page, page_size: 50 } }), [JSON.stringify(f), page]);
  const set = (k) => (e) => { setPage(1); setF({ ...f, [k]: e.target.value }); };

  async function correct(r, status) {
    try {
      await api(`/attendance/${r.id}`, { method: "PATCH", body: { status } });
      setMsg({ kind: "success", text: `${r.student_name} changed to ${status}.` });
      list.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function exportCsv() {
    try {
      await downloadFile("/attendance/export.csv", f, "attendance_report.csv");
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <Section title="Attendance records" aside={<button className="btn ghost" onClick={exportCsv}>Download CSV</button>}>
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <div className="filters" role="search">
        <Field label="From"><input type="date" value={f.date_from} onChange={set("date_from")} /></Field>
        <Field label="To"><input type="date" value={f.date_to} onChange={set("date_to")} /></Field>
        <Field label="Subject">
          <select value={f.subject_id} onChange={set("subject_id")}>
            <option value="">All</option>
            {subjects.data?.map((s) => <option key={s.id} value={s.id}>{s.code}</option>)}
          </select>
        </Field>
        <Field label="Department"><input value={f.department} onChange={set("department")} size={5} /></Field>
        <Field label="Semester">
          <select value={f.semester} onChange={set("semester")}>
            <option value="">All</option>{[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Section"><input value={f.section} onChange={set("section")} size={3} /></Field>
        <Field label="USN"><input value={f.usn} onChange={set("usn")} size={11} /></Field>
        <Field label="Status">
          <select value={f.status} onChange={set("status")}>
            <option value="">All</option><option value="present">Present</option>
            <option value="absent">Absent</option><option value="excused">Excused</option>
          </select>
        </Field>
        {f.session_id && (
          <button className="btn ghost small" onClick={() => setF({ ...f, session_id: "" })}>
            Showing session {f.session_id} only – clear
          </button>
        )}
      </div>
      <DataState loading={list.loading} error={list.error} onRetry={list.reload} empty={list.data?.items.length === 0}
                 emptyText="No records match these filters.">
        {list.data && (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Date</th><th>Subject</th><th>Student</th><th>Class</th><th>Status</th><th>How</th><th>Correct</th></tr>
                </thead>
                <tbody>
                  {list.data.items.map((r) => (
                    <tr key={r.id}>
                      <td>{fmtDate(r.session_date)}<span className="sub">{fmtTime(r.start_time)}</span></td>
                      <td>{r.subject_code}</td>
                      <td>{r.student_name}<span className="sub">{r.usn}</span></td>
                      <td>{r.department} {r.semester}{r.section}</td>
                      <td><Mark status={r.status} />{r.absence_request_status && <span className="sub">Reason {r.absence_request_status}</span>}</td>
                      <td>{methodText(r)}</td>
                      <td className="actions">
                        {r.status !== "present" &&
                          <button className="btn ghost small" onClick={() => correct(r, "present")}>Make present</button>}
                        {r.status === "present" &&
                          <button className="btn ghost small" onClick={() => correct(r, "absent")}>Make absent</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </DataState>
    </Section>
  );
}
