import { useState } from "react";
import { api, downloadFile } from "../api";
import { DataState, Field, fmtDate, fmtDateTime, Notice, PageHeader, Section, useLoad } from "../ui";

export default function AbsenceRequests() {
  const [status, setStatus] = useState("pending");
  const { data, error, loading, reload } = useLoad(() => api("/absence-requests", { query: { status } }), [status]);
  const [reviewing, setReviewing] = useState(null);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState(null);

  async function decide(decision) {
    try {
      await api(`/absence-requests/${reviewing.id}/review`, { method: "POST", body: { decision, note: note || null } });
      setMsg({ kind: "success", text: decision === "approved"
        ? `Approved. ${reviewing.student_name}'s absence is now excused.` : "Rejected. The student can see your note in the app." });
      setReviewing(null);
      setNote("");
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function openAttachment(r) {
    try {
      await downloadFile(`/absence-requests/${r.id}/attachment`);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Absence reasons"
                  intro="Students submit these from the Android app. Approving one marks that absence as excused." />
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <Section aside={
        <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="pending">Waiting for review</option><option value="approved">Approved</option>
          <option value="rejected">Rejected</option><option value="">All</option>
        </select>}>
        <DataState loading={loading} error={error} onRetry={reload} empty={data?.items.length === 0}
                   emptyText={status === "pending" ? "No reasons are waiting for review." : "No reasons in this list."}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Student</th><th>Missed class</th><th>Reason</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {data?.items.map((r) => (
                  <tr key={r.id}>
                    <td>{r.student_name}<span className="sub">{r.usn}</span></td>
                    <td>{r.subject_code}<span className="sub">{fmtDate(r.session_date)}</span></td>
                    <td style={{ maxWidth: "45ch" }}>{r.reason}
                      <span className="sub">Sent {fmtDateTime(r.created_at)}</span>
                      {r.review_note && <span className="sub">Note from {r.reviewer_name}: {r.review_note}</span>}
                    </td>
                    <td>{r.status === "pending" ? "Waiting" : r.status === "approved" ? "Approved" : "Rejected"}</td>
                    <td className="actions">
                      {r.has_attachment && <button className="btn ghost small" onClick={() => openAttachment(r)}>Open attachment</button>}
                      {r.status === "pending" && <button className="btn small" onClick={() => { setReviewing(r); setNote(""); }}>Review</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>

      {reviewing && (
        <div className="dialog-backdrop" onClick={(e) => e.target === e.currentTarget && setReviewing(null)}>
          <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="review-title">
            <h2 id="review-title">Review reason from {reviewing.student_name}</h2>
            <p><strong>{reviewing.subject_code}</strong>, {fmtDate(reviewing.session_date)}</p>
            <p style={{ whiteSpace: "pre-wrap" }}>{reviewing.reason}</p>
            <Field label="Note to the student" hint="Required when rejecting.">
              <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} autoFocus />
            </Field>
            <div className="form-actions">
              <button className="btn" onClick={() => decide("approved")}>Approve</button>
              <button className="btn danger ghost" onClick={() => decide("rejected")} disabled={!note.trim()}>Reject</button>
              <button className="btn ghost" onClick={() => setReviewing(null)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
