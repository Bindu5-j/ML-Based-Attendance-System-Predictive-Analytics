import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { DataState, fmtDateTime, Notice, PageHeader, Pager, Section, useLoad } from "../ui";

const STATUS_TEXT = { sent: "Sent", mock: "Recorded (mock)", failed: "Failed", pending: "Sending" };

export default function Notifications() {
  const { user } = useAuth();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(() => api("/notifications", { query: { status, page } }), [status, page]);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const p = data?.provider;

  async function runCheck() {
    setBusy(true);
    try {
      const r = await api("/notifications/run-check", { method: "POST" });
      setMsg({ kind: r.failed ? "warn" : "success",
               text: `Checked ${r.checked} students: ${r.below_threshold} below the threshold, ${r.alerted} alerted, ` +
                     `${r.skipped_cooldown} skipped (alerted recently), ${r.failed} failed.` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Parent SMS alerts"
                  intro="Alerts go out automatically when a session is closed and a student's overall attendance is below the threshold. Each parent gets at most one alert per cooldown period.">
        {user.role === "admin" &&
          <button className="btn" onClick={runCheck} disabled={busy}>{busy ? "Checking…" : "Check all students now"}</button>}
      </PageHeader>
      {p && (p.live ? (
        <Notice kind={p.credentials_present ? "info" : "error"}>
          Live SMS is on through {p.configured_provider}.
          {!p.credentials_present && " The provider's credentials are missing in backend/.env, so sending will fail."}
        </Notice>
      ) : (
        <Notice kind="warn">
          Mock mode: messages are recorded here but no SMS is sent. To send real SMS, set SMS_PROVIDER and SMS_LIVE=true in backend/.env.
        </Notice>
      ))}
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <Section aside={
        <select aria-label="Filter by status" value={status} onChange={(e) => { setPage(1); setStatus(e.target.value); }}>
          <option value="">All</option><option value="sent">Sent</option><option value="mock">Mock</option>
          <option value="failed">Failed</option><option value="pending">Sending</option>
        </select>}>
        <DataState loading={loading} error={error} onRetry={reload} empty={data?.items.length === 0}
                   emptyText="No alerts yet.">
          {data && (
            <>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>When</th><th>Student</th><th>To</th><th>Message</th><th>Status</th></tr></thead>
                  <tbody>
                    {data.items.map((n) => (
                      <tr key={n.id}>
                        <td>{fmtDateTime(n.created_at)}<span className="sub">{n.triggered_by === "manual" ? "Sent by hand" : "Automatic"}</span></td>
                        <td>{n.student_name}<span className="sub">{n.usn} · {n.attendance_percent}%</span></td>
                        <td className="num">{n.phone}</td>
                        <td style={{ maxWidth: "50ch" }}>{n.message}</td>
                        <td>{STATUS_TEXT[n.status]}<span className="sub">{n.provider}</span>
                          {n.error && <span className="sub below">{n.error}</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          )}
        </DataState>
      </Section>
    </>
  );
}
