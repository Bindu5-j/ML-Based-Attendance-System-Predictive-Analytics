import { useEffect, useState } from "react";
import { api, downloadFile } from "../api";
import { useAuth } from "../auth";
import { Link } from "../router";
import { DataState, Field, fmtDate, fmtDateTime, fmtTime, Mark, Notice, PageHeader, Pager, Section, useLoad } from "../ui";

export const VERDICT_SHORT = {
  indicators_found: "Indicators found",
  inconclusive: "Inconclusive",
  none_found: "None detected",
};
const SEVERITY = { strong: "Strong", possible: "Possible", info: "Note" };
const STATUS = { pending: "Waiting for review", approved: "Approved", rejected: "Rejected" };
const SOURCE = { manual_correction: "Corrected by staff", absence_request: "Absence reason approved",
                 leave: "Leave certificate" };

export function Verdict({ row }) {
  if (row.analysis_status === "pending") return <span className="verdict checking">Being checked…</span>;
  return <span className={"verdict " + row.verdict}>{VERDICT_SHORT[row.verdict] || row.verdict}</span>;
}

function range(a, b) {
  return a === b ? fmtDate(a) : `${fmtDate(a)} – ${fmtDate(b)}`;
}

// ---------------------------------------------------------------- list
export default function Leaves({ params }) {
  if (params?.id) return <LeaveDetail key={params.id} id={params.id} />;  // fresh state per leave
  return <LeaveList />;
}

function LeaveList() {
  const { user } = useAuth();
  const [status, setStatus] = useState("pending");
  const [verdict, setVerdict] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(
    () => api("/leaves", { query: { status, verdict, page, page_size: 50 } }), [status, verdict, page]);
  const checking = data?.items.some((r) => r.analysis_status === "pending");
  useEffect(() => {  // refresh while certificates are still being checked
    if (!checking) return undefined;
    const t = setTimeout(reload, 3000);
    return () => clearTimeout(t);
  }, [checking, data, reload]);

  return (
    <>
      <PageHeader title="Leave certificates"
                  intro={user.role === "admin"
                    ? "Students upload medical or other leave certificates from the Android app. Each one is checked automatically; you make the final decision. Approving changes every absence in the leave dates to excused."
                    : "Leave certificates submitted by your students. The administrator reviews and approves them; you can view the details."} />
      <Section aside={
        <div className="filters" style={{ margin: 0 }}>
          <select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="pending">Waiting for review</option><option value="approved">Approved</option>
            <option value="rejected">Rejected</option><option value="">All</option>
          </select>
          <select aria-label="Filter by check result" value={verdict} onChange={(e) => { setVerdict(e.target.value); setPage(1); }}>
            <option value="">Any check result</option><option value="indicators_found">Indicators found</option>
            <option value="inconclusive">Inconclusive</option><option value="none_found">None detected</option>
          </select>
        </div>}>
        <DataState loading={loading && !data} error={error} onRetry={reload} empty={data?.items.length === 0}
                   emptyText={status === "pending" ? "No leave certificates are waiting for review." : "No leave certificates in this list."}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Student</th><th>Leave</th><th>Automatic check</th><th>Status</th><th>Submitted</th><th></th></tr></thead>
              <tbody>
                {data?.items.map((r) => (
                  <tr key={r.id}>
                    <td>{r.student_name}<span className="sub">{r.usn} · {r.class}</span></td>
                    <td>{range(r.start_date, r.end_date)}<span className="sub">{r.days} day{r.days === 1 ? "" : "s"}</span></td>
                    <td><Verdict row={r} />
                      {r.indicator_count > 0 && <span className="sub">{r.indicator_count} indicator{r.indicator_count === 1 ? "" : "s"}</span>}</td>
                    <td>{STATUS[r.status]}
                      {r.status === "approved" && <span className="sub">{r.corrected_count} absence{r.corrected_count === 1 ? "" : "s"} excused</span>}
                      {r.reviewer_name && <span className="sub">by {r.reviewer_name}</span>}</td>
                    <td className="muted">{fmtDateTime(r.created_at)}</td>
                    <td className="actions">
                      <Link to={`/leaves/${r.id}`} className={"btn small" + (r.status === "pending" && user.role === "admin" ? "" : " ghost")}>
                        {r.status === "pending" && user.role === "admin" ? "Review" : "Open"}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data && <Pager page={page} pageSize={50} total={data.total} onPage={setPage} />}
        </DataState>
      </Section>
    </>
  );
}

// ---------------------------------------------------------------- detail and review
function LeaveDetail({ id }) {
  const { data: d, error, loading, reload } = useLoad(() => api(`/leaves/${id}`), [id]);
  const [msg, setMsg] = useState(null);
  const [ela, setEla] = useState(null);
  useEffect(() => {
    if (d?.analysis_status !== "pending") return undefined;
    const t = setTimeout(reload, 2500);
    return () => clearTimeout(t);
  }, [d, reload]);

  async function openFile() {
    try { await downloadFile(`/leaves/${id}/certificate`); } catch (err) { setMsg({ kind: "error", text: err.message }); }
  }
  async function showEla() {
    try {
      const res = await api(`/leaves/${id}/error-level`, { raw: true });
      setEla(URL.createObjectURL(await res.blob()));
    } catch (err) { setMsg({ kind: "error", text: err.message }); }
  }
  async function reanalyse() {
    try {
      await api(`/leaves/${id}/reanalyse`, { method: "POST" });
      reload();
    } catch (err) { setMsg({ kind: "error", text: err.message }); }
  }

  return (
    <>
      <p style={{ margin: "0 0 8px" }}><Link to="/leaves">← All leave certificates</Link></p>
      <DataState loading={loading && !d} error={error} onRetry={reload}>
        {d && (
          <>
            <PageHeader title={`Leave #${d.id}: ${d.student_name}`}
                        intro={`${d.usn} · ${d.class} · ${range(d.start_date, d.end_date)} (${d.days} day${d.days === 1 ? "" : "s"}) · ${STATUS[d.status]}`}>
              <button className="btn ghost" onClick={openFile}>Open certificate</button>
              {d.has_error_level_view && <button className="btn ghost" onClick={showEla}>Error-level view</button>}
            </PageHeader>
            <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
            <VerdictBanner d={d} />

            <div className="two-col">
              <Section title="What the check found">
                {d.analysis_status === "pending" ? <p className="muted">The certificate is being read. This page refreshes by itself.</p> : (
                  <>
                    {d.indicators.length === 0 && d.missing.length === 0 && <p className="muted">No indicators detected.</p>}
                    {d.indicators.length > 0 && (
                      <ul className="indicators">
                        {d.indicators.map((i, n) => (
                          <li key={n} className={i.severity}><span className="sev">{SEVERITY[i.severity]}</span>{i.message}</li>
                        ))}
                      </ul>
                    )}
                    {d.missing.length > 0 && (
                      <>
                        <h3 style={{ margin: "14px 0 6px" }}>Could not be checked</h3>
                        <ul className="plain">{d.missing.map((m, n) => <li key={n}>{m}</li>)}</ul>
                      </>
                    )}
                    <h3 style={{ margin: "18px 0 6px" }}>Read from the certificate</h3>
                    <Extracted d={d} />
                    {d.ocr_text && (
                      <details style={{ marginTop: 12 }}>
                        <summary>Full text read ({d.extracted.text_method === "ocr" ? "OCR" : "PDF text"})</summary>
                        <pre className="ocr">{d.ocr_text}</pre>
                      </details>
                    )}
                    {d.extracted.text_method !== "pdf_text" && d.ocr_status !== "available" && (
                      <p className="muted" style={{ marginTop: 10 }}>OCR on the server: {d.ocr_status}</p>
                    )}
                  </>
                )}
              </Section>

              <Section title="Request">
                <p style={{ whiteSpace: "pre-wrap", marginTop: 0 }}>{d.reason}</p>
                <p className="muted">File: {d.file_name} · Sent {fmtDateTime(d.created_at)}</p>
                {d.status === "pending"
                  ? (d.can_review
                      ? <ReviewForm d={d} onDone={(text) => { setMsg({ kind: "success", text }); reload(); }}
                                    onError={(text) => setMsg({ kind: "error", text })} onReanalyse={reanalyse} />
                      : <p className="muted">{d.analysis_status === "pending" ? "You can decide once the check has finished."
                          : "Only the administrator can approve or reject leave certificates."}</p>)
                  : (
                    <div className={"decision " + d.status}>
                      <strong>{STATUS[d.status]}</strong> by {d.reviewer_name} on {fmtDateTime(d.reviewed_at)}
                      {d.verified_manually && <span className="sub">Verified manually by the reviewer</span>}
                      {d.review_note && <span className="sub">Note: {d.review_note}</span>}
                      {d.status === "approved" && <span className="sub">{d.corrected_count} absence{d.corrected_count === 1 ? "" : "s"} changed to excused</span>}
                    </div>
                  )}
              </Section>
            </div>

            <CoveredClasses covered={d.covered} status={d.status} />
            {d.history.length > 0 && (
              <Section title="Attendance changes made by this leave">
                <AuditTable rows={d.history} />
              </Section>
            )}
          </>
        )}
      </DataState>

      {ela && (
        <div className="dialog-backdrop" onClick={(e) => e.target === e.currentTarget && setEla(null)}>
          <div className="dialog wide" role="dialog" aria-modal="true" aria-labelledby="ela-title">
            <h2 id="ela-title">Error-level view</h2>
            <p className="muted">Areas re-saved separately (for example pasted text or numbers) can look brighter than their
              surroundings. Edges and text are naturally bright, so use this only as a visual aid – it is not proof either way.</p>
            <img src={ela} alt="Error-level view of the certificate photo" style={{ width: "100%" }} />
            <div className="form-actions"><button className="btn ghost" onClick={() => setEla(null)}>Close</button></div>
          </div>
        </div>
      )}
    </>
  );
}

function VerdictBanner({ d }) {
  if (d.analysis_status === "pending") {
    return <div className="verdict-banner checking"><strong>Being checked…</strong><span>{d.verdict_text}</span></div>;
  }
  return (
    <div className={"verdict-banner " + d.verdict} role="status">
      <strong>{d.verdict_text}</strong>
      <span>{d.disclaimer}</span>
    </div>
  );
}

function Extracted({ d }) {
  const x = d.extracted;
  const yes = (v) => (v ? "Yes" : "No");
  const rows = [
    ["USN on certificate", x.usns_found?.length ? x.usns_found.join(", ") : (x.usn_read_as || "Not found"),
      x.usn_matches ? `matches ${d.usn}${x.usn_read_as ? ` (read as ${x.usn_read_as})` : ""}` : null],
    ["Student's name", x.name_found === undefined ? "–" : yes(x.name_found), x.name_words_found?.length ? `found: ${x.name_words_found.join(", ")}` : null],
    ["Leave on certificate", x.leave_from ? range(x.leave_from, x.leave_to) : "Not found", `requested ${range(d.start_date, d.end_date)}`],
    ["Issue date", x.issue_date ? fmtDate(x.issue_date) : "Not found", null],
    ["Issued by", x.issuing_authority?.length ? x.issuing_authority.join(" · ") : "Not recognised", null],
    ["Registration no.", x.registration_no || "Not found", null],
  ];
  const props = x.document_properties || {};
  const propRows = Object.entries(props).filter(([, v]) => v !== null && v !== "" && typeof v !== "object");
  return (
    <dl className="kv">
      {rows.map(([k, v, sub]) => (
        <div key={k}><dt>{k}</dt><dd>{v}{sub && <span className="sub">{sub}</span>}</dd></div>
      ))}
      {propRows.length > 0 && (
        <div><dt>File details</dt><dd>{propRows.map(([k, v]) => <span key={k} className="sub">{k.replace(/_/g, " ")}: {String(v)}</span>)}</dd></div>
      )}
    </dl>
  );
}

function ReviewForm({ d, onDone, onError, onReanalyse }) {
  const [note, setNote] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const needsCheck = d.verdict !== "none_found";
  async function decide(decision) {
    setBusy(true);
    try {
      const r = await api(`/leaves/${d.id}/review`, { method: "POST", body: { decision, note: note || null, verified } });
      onDone(r.message);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }
  const approveBlocked = needsCheck && (!verified || note.trim().length < 5);
  return (
    <div className="review-box">
      <p style={{ marginTop: 0 }}>Approving changes <strong>{d.covered.summary.to_excuse}</strong> class
        {d.covered.summary.to_excuse === 1 ? "" : "es"} to excused (listed below). Only {d.student_name}'s attendance changes.</p>
      {needsCheck && (
        <label className="check" style={{ marginBottom: 12 }}>
          <input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} />
          <span>I have verified this certificate myself (for example, called the hospital or checked the original).</span>
        </label>
      )}
      <Field label="Note" hint={needsCheck ? "Required: how you verified it, or why you are rejecting it." : "Required when rejecting. The student sees this note."}>
        <textarea rows={3} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="form-actions">
        <button className="btn" disabled={busy || approveBlocked} onClick={() => decide("approved")}>Approve leave</button>
        <button className="btn danger ghost" disabled={busy || note.trim().length < 5} onClick={() => decide("rejected")}>Reject</button>
        <button className="btn ghost" disabled={busy} onClick={onReanalyse}>Check again</button>
      </div>
    </div>
  );
}

function CoveredClasses({ covered, status }) {
  const s = covered.summary;
  return (
    <Section title="Classes in the leave period">
      <p className="muted" style={{ marginTop: 0 }}>
        {s.total} class{s.total === 1 ? "" : "es"} · {status === "pending" ? `${s.to_excuse} will be excused` : `${s.already_excused} excused`}
        {" "}· {s.attended} attended · {s.not_held} without attendance taken
      </p>
      {covered.classes.length === 0 ? <p className="muted">No classes are scheduled or recorded for these dates.</p> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Time</th><th>Subject</th><th>Marked</th><th>{status === "pending" ? "On approval" : "Result"}</th></tr></thead>
            <tbody>
              {covered.classes.map((c, n) => (
                <tr key={n}>
                  <td>{fmtDate(c.date)}<span className="sub">{c.day}</span></td>
                  <td>{fmtTime(c.start_time)}</td>
                  <td>{c.subject_code}<span className="sub">{c.subject_name}</span></td>
                  <td>{c.current_status ? <Mark status={c.current_status} /> : <span className="muted">–</span>}</td>
                  <td className={c.will_change && status === "pending" ? "changes" : "muted"}>{status === "pending" ? c.outcome : (c.current_status ? "" : c.outcome)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

export function AuditTable({ rows, showStudent = false }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>When</th>{showStudent && <th>Student</th>}<th>Class</th><th>Change</th><th>Why</th><th>By</th></tr></thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id}>
              <td className="muted">{fmtDateTime(a.created_at)}</td>
              {showStudent && <td>{a.student_name}<span className="sub">{a.usn}</span></td>}
              <td>{a.subject_code}<span className="sub">{fmtDate(a.session_date)}, {fmtTime(a.start_time)}</span></td>
              <td>{a.old_status ? <Mark status={a.old_status} /> : <span className="muted">not marked</span>} → <Mark status={a.new_status} /></td>
              <td>{SOURCE[a.source] || a.source}
                {a.reference && (a.reference.startsWith("Leave #")
                  ? <span className="sub"><a href={`#/leaves/${a.reference.slice(7)}`}>{a.reference}</a></span>
                  : <span className="sub">{a.reference}</span>)}
                {a.note && <span className="sub">{a.note}</span>}</td>
              <td>{a.changed_by}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function CorrectionHistory() {
  const [source, setSource] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(
    () => api("/attendance-audit", { query: { source, page, page_size: 50 } }), [source, page]);
  return (
    <Section title="Correction history" aside={
      <select aria-label="Filter by type of change" value={source} onChange={(e) => { setSource(e.target.value); setPage(1); }}>
        <option value="">All changes</option><option value="manual_correction">Corrected by staff</option>
        <option value="absence_request">Absence reasons approved</option><option value="leave">Leave certificates</option>
      </select>}>
      <p className="muted" style={{ marginTop: 0 }}>Every change to an attendance mark after it was first recorded: who changed it, when, and why.</p>
      <DataState loading={loading} error={error} onRetry={reload} empty={data?.items.length === 0}
                 emptyText="No attendance marks have been changed.">
        {data && <AuditTable rows={data.items} showStudent />}
        {data && <Pager page={page} pageSize={50} total={data.total} onPage={setPage} />}
      </DataState>
    </Section>
  );
}
