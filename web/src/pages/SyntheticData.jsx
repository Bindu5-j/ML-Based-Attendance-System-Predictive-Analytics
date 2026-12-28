import { useMemo, useState } from "react";
import { api } from "../api";
import { Bars, ChartCard, SERIES } from "../charts";
import { DataState, Field, fmtDate, Notice, PageHeader, Pager, Section, useLoad } from "../ui";

export default function SyntheticData() {
  const [opts, setOpts] = useState({
    days: "30",
    start_date: "",
    end_date: "",
    department: "",
    semester: "",
    section: "",
    seed: "42",
    include_sundays: false,
  });
  const [recFilters, setRecFilters] = useState({ batch_id: "", status: "", page: 1 });
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  const statusQuery = useMemo(() => {
    const q = { days: opts.days, include_sundays: opts.include_sundays };
    if (opts.start_date) q.start_date = opts.start_date;
    if (opts.end_date) q.end_date = opts.end_date;
    if (opts.department) q.department = opts.department;
    if (opts.semester) q.semester = opts.semester;
    if (opts.section) q.section = opts.section;
    return q;
  }, [opts.days, opts.start_date, opts.end_date, opts.include_sundays, opts.department, opts.semester, opts.section]);

  const status = useLoad(() => api("/synthetic-attendance/status", { query: statusQuery }), [JSON.stringify(statusQuery)]);
  const validation = useLoad(() => api("/synthetic-attendance/validate/analytics"), [status.data?.isolation?.synthetic_attendance_count]);
  const records = useLoad(
    () => api("/synthetic-attendance/records", { query: { ...recFilters, page_size: 25 } }),
    [recFilters.batch_id, recFilters.status, recFilters.page, status.data?.isolation?.synthetic_attendance_count]
  );

  function reloadAll() {
    status.reload();
    validation.reload();
    records.reload();
  }

  function payload() {
    return {
      days: Number(opts.days) || 30,
      start_date: opts.start_date || null,
      end_date: opts.end_date || null,
      include_sundays: Boolean(opts.include_sundays),
      department: opts.department || null,
      semester: opts.semester ? Number(opts.semester) : null,
      section: opts.section || null,
      seed: Number(opts.seed) || 42,
    };
  }

  async function runPreview(e) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const p = await api("/synthetic-attendance/preview", { method: "POST", body: payload() });
      setPreview(p);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function generate() {
    if (!window.confirm("Generate and store SYNTHETIC_TEST_DATA records for missing dates? Verified attendance records are never touched.")) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await api("/synthetic-attendance/generate", { method: "POST", body: payload() });
      setMsg({ kind: "success", text: r.message });
      setPreview(null);
      reloadAll();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function deleteBatch(batchId) {
    if (!window.confirm(`Delete synthetic batch ${batchId}? Verified attendance records remain untouched.`)) return;
    try {
      const r = await api(`/synthetic-attendance/batches/${encodeURIComponent(batchId)}`, { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      reloadAll();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function clearAllSynthetic() {
    if (!window.confirm("Delete ALL SYNTHETIC_TEST_DATA records from the separate synthetic table? Real verified attendance records will NOT be affected.")) return;
    try {
      const r = await api("/synthetic-attendance/records", { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      setPreview(null);
      reloadAll();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  const st = status.data;
  const iso = st?.isolation;
  const miss = st?.missing;
  const pat = st?.pattern_analysis;

  return (
    <>
      <PageHeader
        title="Synthetic Test Data (ML Validation)"
        intro="Identify missing dates across the last 30 days, analyse historical synthetic patterns, and generate labeled SYNTHETIC_TEST_DATA records stored strictly separate from real attendance."
      />
      <Notice kind="warn">
        <strong>SYNTHETIC_TEST_DATA Isolation Policy:</strong> Every generated record is stored in a dedicated{" "}
        <code>synthetic_attendance</code> table and labeled <code>SYNTHETIC_TEST_DATA</code>. Verified attendance
        records and real parent SMS notifications are never modified, overwritten, or triggered by synthetic data.
      </Notice>
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>

      <DataState loading={status.loading && !st} error={status.error} onRetry={status.reload}>
        {st && (
          <>
            <div className="band four">
              <div>
                <div className="figure">{iso.verified_attendance_count}</div>
                <div className="what">verified records (protected)</div>
              </div>
              <div>
                <div className="figure">{iso.synthetic_attendance_count}</div>
                <div className="what">SYNTHETIC_TEST_DATA rows</div>
              </div>
              <div>
                <div className={"figure" + (miss.missing_count ? " alert" : "")}>{miss.missing_count}</div>
                <div className="what">missing days (of {miss.teaching_days_checked})</div>
              </div>
              <div>
                <div className="figure">{pat.present_absent_distribution.overall_attendance_percent}%</div>
                <div className="what">analyzed synthetic rate</div>
              </div>
            </div>

            <Section title="1. Previous 30 Days Missing Coverage & Generator">
              <form onSubmit={runPreview}>
                <div className="filters">
                  <Field label="Window (days)">
                    <select value={opts.days} disabled={Boolean(opts.start_date)}
                            onChange={(e) => setOpts({ ...opts, days: e.target.value })}>
                      <option value="14">Last 14 days</option>
                      <option value="30">Last 30 days</option>
                      <option value="60">Last 60 days</option>
                    </select>
                  </Field>
                  <Field label="Start Date (optional)">
                    <input type="date" value={opts.start_date}
                           onChange={(e) => setOpts({ ...opts, start_date: e.target.value })} />
                  </Field>
                  <Field label="End Date (optional)">
                    <input type="date" value={opts.end_date}
                           onChange={(e) => setOpts({ ...opts, end_date: e.target.value })} />
                  </Field>
                  <Field label="Department">
                    <input value={opts.department} size={6} placeholder="All"
                           onChange={(e) => setOpts({ ...opts, department: e.target.value.toUpperCase() })} />
                  </Field>
                  <Field label="Semester">
                    <select value={opts.semester} onChange={(e) => setOpts({ ...opts, semester: e.target.value })}>
                      <option value="">All</option>
                      {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>Sem {s}</option>)}
                    </select>
                  </Field>
                  <Field label="Section">
                    <input value={opts.section} size={4} maxLength={5} placeholder="All"
                           onChange={(e) => setOpts({ ...opts, section: e.target.value.toUpperCase() })} />
                  </Field>
                  <Field label="Random Seed">
                    <input type="number" value={opts.seed} style={{ width: 88 }}
                           onChange={(e) => setOpts({ ...opts, seed: e.target.value })} />
                  </Field>
                </div>

                <label className="check" style={{ marginBottom: 14 }}>
                  <input type="checkbox" checked={opts.include_sundays}
                         onChange={(e) => setOpts({ ...opts, include_sundays: e.target.checked })} />
                  <span>Include Sundays when scanning missing historical dates</span>
                </label>

                <div style={{ marginBottom: 14 }}>
                  <strong style={{ display: "block", marginBottom: 6 }}>
                    Missing dates in {miss.start_date} – {miss.end_date} ({miss.missing_count} day(s)):
                  </strong>
                  {miss.missing_dates.length === 0 ? (
                    <span className="muted">All teaching days in this window already have synthetic test coverage.</span>
                  ) : (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {miss.missing_dates.map((m) => (
                        <span key={m.date} className="tag-mini lab" style={{ marginLeft: 0 }}>
                          {m.date} ({m.day_name.slice(0, 3)})
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="form-actions">
                  <button className="btn" disabled={busy || miss.missing_count === 0}>
                    {busy ? "Analyzing…" : "Preview Missing-Day Generation"}
                  </button>
                  <button type="button" className="btn ghost" disabled={busy || miss.missing_count === 0} onClick={generate}>
                    Generate Now (Skip Duplicates)
                  </button>
                  {iso.synthetic_attendance_count > 0 && (
                    <button type="button" className="btn danger ghost" disabled={busy} onClick={clearAllSynthetic}>
                      Clear All Synthetic Test Data
                    </button>
                  )}
                </div>
              </form>
            </Section>

            {preview && (
              <Section
                title="Preview Before Saving (Read-Only)"
                aside={<span className="conf-badge uncertain">{preview.data_label}</span>}
              >
                <Notice kind="info">{preview.notice}</Notice>
                <div className="student-card-grid">
                  <div className="student-card-item">
                    <span className="label">Candidate Records</span>
                    <span className="val">{preview.estimated_new_records}</span>
                  </div>
                  <div className="student-card-item">
                    <span className="label">Projected Present / Absent</span>
                    <span className="val">{preview.estimated_present} P / {preview.estimated_absent} A</span>
                  </div>
                  <div className="student-card-item">
                    <span className="label">Duplicates Prevented</span>
                    <span className="val">{preview.duplicates_skipped}</span>
                  </div>
                  <div className="student-card-item">
                    <span className="label">Pattern Source</span>
                    <span className="val">{preview.pattern_analysis.analysis_source}</span>
                  </div>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Date</th><th>Student</th><th>Subject</th><th>Slot</th><th>Status</th><th>Label</th><th>Reason</th></tr></thead>
                    <tbody>
                      {preview.sample_records.slice(0, 20).map((r, i) => (
                        <tr key={i}>
                          <td className="num">{r.session_date} ({r.day_name.slice(0, 3)})</td>
                          <td>{r.student_name}<span className="sub">{r.usn}</span></td>
                          <td>{r.subject_code}<span className="sub">{r.subject_name}</span></td>
                          <td className="num">{r.session_slot}</td>
                          <td><span className={"pill " + (r.status === "present" ? "active" : "cancelled")}>{r.status}</span></td>
                          <td><span className="tag-mini lab">{r.data_label}</span></td>
                          <td className="muted" style={{ fontSize: ".82rem" }}>{r.pattern_source} (p={r.expected_prob})</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="form-actions">
                  <button className="btn" disabled={busy || preview.estimated_new_records === 0} onClick={generate}>
                    Confirm & Store {preview.estimated_new_records} {preview.data_label} Record(s)
                  </button>
                  <button type="button" className="btn ghost" onClick={() => setPreview(null)}>Dismiss preview</button>
                </div>
              </Section>
            )}

            <div className="chart-grid" style={{ marginBottom: 22 }}>
              <ChartCard
                title="2. Weekday Synthetic Variations"
                subtitle={`Source: ${pat.analysis_source} (${pat.total_synthetic_records} rows)`}
                table={{
                  columns: ["Day", "Attendance %", "Classes", "Present", "Absent"],
                  rows: pat.weekday_variations.map((w) => [w.day, `${w.attendance_percent}%`, w.classes, w.present, w.absent]),
                }}
              >
                <Bars
                  rows={pat.weekday_variations.map((w) => ({
                    key: w.day, label: w.day.slice(0, 3), value: w.attendance_percent, color: SERIES.blue,
                  }))}
                  max={100}
                  unit="%"
                  label="Weekday synthetic attendance variation"
                />
              </ChartCard>

              <ChartCard
                title="Subject-Wise Synthetic Patterns"
                subtitle="Observed synthetic % or prior baseline by subject"
                table={{
                  columns: ["Subject", "Rate %", "Records", "Present", "Absent"],
                  rows: pat.subject_patterns.map((s) => [`${s.code} – ${s.name}`, `${s.attendance_percent}%`, s.records, s.present, s.absent]),
                }}
              >
                <Bars
                  rows={pat.subject_patterns.slice(0, 10).map((s) => ({
                    key: s.code, label: s.code, value: s.attendance_percent, color: SERIES.teal, title: s.name,
                  }))}
                  max={100}
                  unit="%"
                  label="Subject synthetic attendance rate"
                />
              </ChartCard>
            </div>

            {validation.data && (
              <Section title="3. Analytics & Prediction Validation Check" aside={<span className="tag-mini lab">SYNTHETIC_TEST_DATA</span>}>
                <Notice kind="info">{validation.data.notice}</Notice>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Dataset Scope</th><th>Students with Data</th><th>Average Attendance</th><th>High/Critical Risk Flagged</th></tr></thead>
                    <tbody>
                      <tr>
                        <td><strong>Verified Only</strong> (real DB records)</td>
                        <td className="num">{validation.data.verified_only.students_with_data}</td>
                        <td className="num">{validation.data.verified_only.avg_attendance_percent ?? "–"}%</td>
                        <td className="num">{validation.data.verified_only.high_or_critical_risk}</td>
                      </tr>
                      <tr className="row-uncertain">
                        <td><strong>Combined (Verified + SYNTHETIC_TEST_DATA)</strong></td>
                        <td className="num">{validation.data.combined_validation.students_with_data}</td>
                        <td className="num">{validation.data.combined_validation.avg_attendance_percent ?? "–"}%</td>
                        <td className="num">{validation.data.combined_validation.high_or_critical_risk}</td>
                      </tr>
                      <tr>
                        <td><strong>Synthetic Only (SYNTHETIC_TEST_DATA)</strong></td>
                        <td className="num">{validation.data.synthetic_only.students_with_data}</td>
                        <td className="num">{validation.data.synthetic_only.avg_attendance_percent ?? "–"}%</td>
                        <td className="num">{validation.data.synthetic_only.high_or_critical_risk}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </Section>
            )}

            <Section title="4. Batches & Stored SYNTHETIC_TEST_DATA Records">
              {st.batches.length > 0 && (
                <div className="table-wrap" style={{ marginBottom: 16 }}>
                  <table>
                    <thead><tr><th>Batch ID</th><th>Records</th><th>Date Span</th><th>Label</th><th></th></tr></thead>
                    <tbody>
                      {st.batches.map((b) => (
                        <tr key={b.batch_id}>
                          <td className="num"><strong>{b.batch_id}</strong></td>
                          <td className="num">{b.records}</td>
                          <td className="num">{fmtDate(b.date_from)} – {fmtDate(b.date_to)}</td>
                          <td><span className="tag-mini lab">{b.data_label}</span></td>
                          <td className="actions">
                            <button className="btn ghost small" onClick={() => setRecFilters({ ...recFilters, batch_id: b.batch_id, page: 1 })}>Filter</button>
                            <button className="btn danger ghost small" onClick={() => deleteBatch(b.batch_id)}>Delete batch</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="filters">
                <Field label="Batch Filter">
                  <input value={recFilters.batch_id} placeholder="All batches"
                         onChange={(e) => setRecFilters({ ...recFilters, batch_id: e.target.value, page: 1 })} />
                </Field>
                <Field label="Status">
                  <select value={recFilters.status} onChange={(e) => setRecFilters({ ...recFilters, status: e.target.value, page: 1 })}>
                    <option value="">All</option>
                    <option value="present">Present</option>
                    <option value="absent">Absent</option>
                  </select>
                </Field>
              </div>

              <DataState
                loading={records.loading && !records.data}
                error={records.error}
                empty={records.data?.items?.length === 0}
                emptyText="No synthetic test records stored yet. Use the generator above."
              >
                {records.data && (
                  <>
                    <div className="table-wrap">
                      <table>
                        <thead><tr><th>Date</th><th>Student</th><th>Subject</th><th>Slot</th><th>Status</th><th>Data Label</th><th>Batch</th></tr></thead>
                        <tbody>
                          {records.data.items.map((r) => (
                            <tr key={r.id}>
                              <td className="num">{fmtDate(r.session_date)} ({r.day_name.slice(0, 3)})</td>
                              <td>{r.student_name}<span className="sub">{r.usn} · {r.department} {r.semester}{r.section}</span></td>
                              <td>{r.subject_code}<span className="sub">{r.subject_name}</span></td>
                              <td className="num">{r.session_slot}</td>
                              <td><span className={"pill " + (r.status === "present" ? "active" : "cancelled")}>{r.status}</span></td>
                              <td><span className="tag-mini lab">{r.data_label}</span></td>
                              <td className="num muted">{r.generation_batch}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <Pager page={recFilters.page} pageSize={25} total={records.data.total}
                           onPage={(p) => setRecFilters({ ...recFilters, page: p })} />
                  </>
                )}
              </DataState>
            </Section>
          </>
        )}
      </DataState>
    </>
  );
}
