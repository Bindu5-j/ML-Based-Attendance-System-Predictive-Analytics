import { useState } from "react";
import { api } from "../api";
import { Link } from "../router";
import { Field, Notice, PageHeader, Section } from "../ui";

const TEMPLATE = [
  "S.No,USN,Student Name,Department,Semester,Section,Parent Name,Parent Mobile,Email",
  "1,4MN23CS001,Asha Rao,CSE,5,A,Ramesh Rao,9876543210,asha@example.com",
  "2,4MN23CS002,Bharath K,CSE,5,A,Krishna K,9876543211,",
].join("\r\n");

const STATUS = {
  new: { text: "Ready", cls: "present" },
  update: { text: "Will update", cls: "excused" },
  exists: { text: "Already registered", cls: "" },
  error: { text: "Problem", cls: "absent" },
};

function saveFile(name, text) {
  const url = URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

const csvCell = (v) => {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export default function ImportStudents() {
  const [file, setFile] = useState(null);
  const [defaults, setDefaults] = useState({ department: "", semester: "", section: "" });
  const [updateExisting, setUpdateExisting] = useState(false);
  const [preview, setPreview] = useState(null);
  const [view, setView] = useState("all");
  const [result, setResult] = useState(null);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [inputKey, setInputKey] = useState(0); // changing it empties the file box, so the same file can be chosen again

  async function check(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg(null);
    setResult(null);
    setPreview(null);
    const form = new FormData();
    form.append("file", file);
    if (defaults.department) form.append("default_department", defaults.department);
    if (defaults.semester) form.append("default_semester", defaults.semester);
    if (defaults.section) form.append("default_section", defaults.section);
    form.append("update_existing", updateExisting ? "true" : "false");
    try {
      const p = await api("/students/import/preview", { method: "POST", form });
      setPreview(p);
      setView(p.summary.error ? "problems" : "all");
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  const toSave = preview ? preview.rows.filter((r) => r.status === "new" || r.status === "update") : [];

  async function commit() {
    const n = toSave.length;
    if (!window.confirm(`Save ${n} student record${n === 1 ? "" : "s"}? Rows with problems and students who are already registered are skipped.`)) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await api("/students/import/commit", { method: "POST",
        body: { rows: toSave.map((x) => x.data), update_existing: updateExisting } });
      setResult(r);
      setPreview(null);
      setFile(null);
      setInputKey((k) => k + 1);
      window.scrollTo(0, 0);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  function downloadLogins() {
    const lines = ["USN,Student Name,Department,Semester,Section,Temporary Password"];
    result.credentials.forEach((c) => lines.push([c.usn, c.full_name, c.department, c.semester, c.section,
      c.temporary_password].map(csvCell).join(",")));
    saveFile("student_app_logins.csv", lines.join("\r\n"));
  }

  const shown = !preview ? [] : preview.rows.filter((r) =>
    view === "all" ? true : view === "problems" ? r.status === "error" || r.warnings.length > 0 : r.status === "new" || r.status === "update");

  return (
    <>
      <PageHeader title="Import students"
                  intro="Upload a class list as Excel (.xlsx), CSV or PDF. Every row is checked and shown to you before anything is saved.">
        <button className="btn ghost" onClick={() => saveFile("student_list_template.csv", TEMPLATE)}>Download template</button>
        <Link className="btn ghost" to="/students">Back to students</Link>
      </PageHeader>
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>

      {result && <ImportResult result={result} onDownload={downloadLogins} />}

      <Section title="1. Choose the file">
        <form onSubmit={check}>
          <div className="form-grid">
            <Field label="Student list" hint="Columns are recognised by name: USN, Name, Semester, Section, Department, Parent Mobile, Parent Name, Email">
              <input key={inputKey} type="file" accept=".xlsx,.csv,.pdf" required
                     onChange={(e) => { setFile(e.target.files[0] || null); setPreview(null); }} />
            </Field>
            <Field label="Department (if not in the file)" hint="Otherwise taken from the USN branch code">
              <input value={defaults.department} maxLength={20}
                     onChange={(e) => setDefaults({ ...defaults, department: e.target.value.toUpperCase() })} />
            </Field>
            <Field label="Semester (if not in the file)" hint="Otherwise estimated from the USN year">
              <select value={defaults.semester} onChange={(e) => setDefaults({ ...defaults, semester: e.target.value })}>
                <option value="">Not set</option>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
              </select>
            </Field>
            <Field label="Section (if not in the file)">
              <input value={defaults.section} maxLength={5}
                     onChange={(e) => setDefaults({ ...defaults, section: e.target.value.toUpperCase() })} />
            </Field>
            <label className="check wide">
              <input type="checkbox" checked={updateExisting} onChange={(e) => { setUpdateExisting(e.target.checked); setPreview(null); }} />
              <span>
                <strong>Update students who are already registered</strong> – use this at the start of a new semester to move
                students to their new semester and section. Passwords, face data and attendance are not changed.
              </span>
            </label>
          </div>
          <div className="form-actions">
            <button className="btn" disabled={!file || busy}>{busy && !preview ? "Checking…" : "Check file"}</button>
          </div>
        </form>
      </Section>

      {preview && (
        <Section title="2. Check the rows" aside={<span className="muted">{preview.file_name} · read as {preview.file_type}</span>}>
          <div className="band" style={{ marginBottom: 16 }}>
            <div><div className="figure">{preview.summary.total}</div><div className="what">rows found</div></div>
            <div><div className="figure">{preview.summary.new}</div><div className="what">new students</div></div>
            <div><div className="figure">{preview.summary.update}</div><div className="what">will be updated</div></div>
            <div><div className="figure">{preview.summary.exists}</div><div className="what">already registered</div></div>
            <div><div className={"figure" + (preview.summary.error ? " alert" : "")}>{preview.summary.error}</div><div className="what">with problems</div></div>
          </div>

          <p style={{ marginTop: 0 }}>
            <strong>Columns:</strong>{" "}
            {preview.columns.filter((c) => c.header).map((c, i) => (
              <span key={i} className="pill" style={{ marginRight: 6 }} title={c.note || ""}>
                {c.header} → {c.field ? labelFor(c.field) : "ignored"}{c.note ? " *" : ""}
              </span>
            ))}
          </p>
          {preview.columns.some((c) => c.note) && <Notice kind="warn">* {preview.columns.find((c) => c.note).note}.</Notice>}
          {preview.missing_columns.length > 0 && (
            <Notice kind="info">Not in the file: {preview.missing_columns.join(", ")}. These come from the values you entered above or from the USN where possible.</Notice>
          )}

          <div className="header-actions" role="tablist" style={{ margin: "10px 0" }}>
            {[["all", `All (${preview.rows.length})`],
              ["problems", `Problems and warnings (${preview.rows.filter((r) => r.status === "error" || r.warnings.length).length})`],
              ["ready", `Will be saved (${toSave.length})`]].map(([k, label]) => (
              <button key={k} role="tab" aria-selected={view === k} className={"btn small" + (view === k ? "" : " ghost")}
                      onClick={() => setView(k)}>{label}</button>
            ))}
          </div>

          <div className="table-wrap">
            <table>
              <thead><tr><th>Row</th><th>USN</th><th>Name</th><th>Class</th><th>Parent mobile</th><th>Status</th><th>Notes</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.row}>
                    <td className="num">{r.row}</td>
                    <td className="num">{r.data.usn || <span className="muted">–</span>}</td>
                    <td>{r.data.full_name || <span className="muted">–</span>}</td>
                    <td>{r.data.department || "?"} sem {r.data.semester || "?"} – {r.data.section || "?"}</td>
                    <td className="num">{r.data.parent_phone || <span className="muted">–</span>}</td>
                    <td><span className={"mark " + STATUS[r.status].cls}>{STATUS[r.status].text}</span></td>
                    <td style={{ maxWidth: "40ch" }}>
                      {r.errors.map((x, i) => <span key={i} className="sub below">{x}</span>)}
                      {r.warnings.map((x, i) => <span key={"w" + i} className="sub" style={{ color: "var(--amber)" }}>{x}</span>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shown.length === 0 && <p className="muted state">No rows in this view.</p>}

          <div className="form-actions">
            <button className="btn" disabled={toSave.length === 0 || busy} onClick={commit}>
              {busy ? "Saving…" : `Save ${toSave.length} student${toSave.length === 1 ? "" : "s"}`}
            </button>
            {preview.summary.error > 0 && (
              <span className="muted" style={{ alignSelf: "center" }}>
                Rows with problems are skipped. Fix them in the file and check it again, or add them later.
              </span>
            )}
          </div>
        </Section>
      )}
    </>
  );
}

function labelFor(field) {
  return { sno: "S.No", usn: "USN", full_name: "Name", department: "Department", semester: "Semester", section: "Section",
           email: "Email", parent_name: "Parent name", parent_phone: "Parent mobile" }[field] || field;
}

function ImportResult({ result, onDownload }) {
  return (
    <Section title="Import finished">
      <Notice kind={result.failed.length ? "warn" : "success"}>
        {result.created} new student{result.created === 1 ? "" : "s"} registered, {result.updated} updated,{" "}
        {result.skipped} already registered (skipped){result.failed.length ? `, ${result.failed.length} not saved because of problems` : ""}.
      </Notice>
      {result.credentials.length > 0 && (
        <>
          <Notice kind="warn">
            Download the app logins now. The temporary passwords are shown only once – the system stores them in a form
            that cannot be read back. Each student must choose a new password at first login.
          </Notice>
          <div className="form-actions" style={{ marginTop: 0, marginBottom: 12 }}>
            <button className="btn" onClick={onDownload}>Download app logins (CSV)</button>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>USN</th><th>Name</th><th>Class</th><th>Temporary password</th></tr></thead>
              <tbody>
                {result.credentials.map((c) => (
                  <tr key={c.usn}>
                    <td className="num">{c.usn}</td><td>{c.full_name}</td>
                    <td>{c.department} sem {c.semester} – {c.section}</td>
                    <td className="num" style={{ fontFamily: "Consolas, monospace" }}>{c.temporary_password}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {result.failed.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary>Rows not saved ({result.failed.length})</summary>
          <ul>
            {result.failed.map((f) => <li key={f.row}>{f.usn || "Row without USN"}: {f.errors.join("; ")}</li>)}
          </ul>
        </details>
      )}
      <p style={{ marginBottom: 0 }}><Link to="/students">Go to the student list</Link></p>
    </Section>
  );
}
