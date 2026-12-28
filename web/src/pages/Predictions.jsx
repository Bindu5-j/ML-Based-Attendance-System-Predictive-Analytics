import { Fragment, useState } from "react";
import { api } from "../api";
import { Link } from "../router";
import { DataState, Field, Notice, PageHeader, Pct, Risk, Section, useLoad } from "../ui";

export default function Predictions() {
  const [f, setF] = useState({ department: "", semester: "", section: "", risk: "", include_synthetic: false });
  const [open, setOpen] = useState(null);
  const [msg, setMsg] = useState(null);
  const { data, error, loading, reload } = useLoad(() => api("/predictions", { query: f }), [JSON.stringify(f)]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const rules = data?.rules;
  const t = rules?.threshold;

  async function alertParent(r) {
    try {
      const res = await api(`/notifications/students/${r.student_id}`, { method: "POST" });
      setMsg({ kind: res.status === "failed" ? "error" : "success",
               text: res.status === "mock" ? `Alert for ${r.full_name} recorded (mock mode – no SMS sent).`
                 : res.status === "sent" ? `SMS sent to ${r.full_name}'s parent.` : `SMS failed: ${res.error}` });
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Shortage predictions"
                  intro="Which students are likely to finish the semester below the attendance threshold, and what each needs to recover." />
      {rules && (
        <Section title="How this is worked out">
          <p style={{ marginTop: 0, maxWidth: "75ch" }}>
            {rules.formula}. Excused absences are {rules.excused_counts_as === "excluded" ? "left out of classes held" : "counted as attended"}.
            The projection {rules.baseline.replace("projected % ", "")}, over the classes still planned for each subject.
          </p>
          <ul style={{ margin: "0 0 10px", paddingLeft: 20 }}>
            {Object.entries(rules.risk_levels).map(([k, v]) => <li key={k}><Risk level={k} /> {v}</li>)}
          </ul>
          {rules.model.available ? (
            <Notice kind={String(rules.model.data_source).startsWith("synthetic") ? "warn" : "info"}>
              {rules.model.chosen_name
                ? <>The ML columns come from <strong>{rules.model.chosen_name}</strong> (shortage probability) and Linear Regression
                    (predicted %), chosen by comparing four models – see <Link to="/models">Model comparison</Link>. </>
                : "A trained model adds a shortage probability. "}
              Trained on: {rules.model.data_source} ({rules.model.trained_at}).
              {String(rules.model.data_source).startsWith("synthetic") && " This is a demonstration model – do not use its numbers for real decisions."}
            </Notice>
          ) : (
            <p className="muted" style={{ margin: 0 }}>{rules.model.description}</p>
          )}
          <p className="muted" style={{ marginBottom: 0 }}>{rules.limitations}</p>
        </Section>
      )}
      <Section>
        <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
        {data?.scope === "your subjects only" && (
          <p className="muted" style={{ marginTop: 0 }}>
            Percentages here cover only the subjects you teach. Parent alerts use the student's overall attendance.
          </p>
        )}
        <div className="filters">
          <Field label="Department"><input value={f.department} onChange={set("department")} size={5} /></Field>
          <Field label="Semester">
            <select value={f.semester} onChange={set("semester")}>
              <option value="">All</option>{[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
          <Field label="Section"><input value={f.section} onChange={set("section")} size={3} /></Field>
          <Field label="Risk">
            <select value={f.risk} onChange={set("risk")}>
              <option value="">All</option><option value="critical">Critical</option><option value="high">High</option>
              <option value="medium">Medium</option><option value="low">On track</option><option value="unknown">No data</option>
            </select>
          </Field>
          {data?.synthetic_available > 0 && (
            <label className="check" style={{ paddingBottom: 6 }}>
              <input type="checkbox" checked={f.include_synthetic}
                     onChange={(e) => setF({ ...f, include_synthetic: e.target.checked })} />
              <span>Include <code>SYNTHETIC_TEST_DATA</code> ({data.synthetic_available})</span>
            </label>
          )}
        </div>
        {data?.includes_synthetic && (
          <Notice kind="warn">
            <strong>SYNTHETIC_TEST_DATA INCLUDED:</strong> {data.synthetic_notice} (Verified: {data.verified_records} · Synthetic: {data.synthetic_records})
          </Notice>
        )}
        <DataState loading={loading} error={error} onRetry={reload} empty={data?.items.length === 0}
                   emptyText="No students match.">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Student</th><th>Now</th><th>Projected</th>{rules?.model.available && <th>ML predicted</th>}<th>Best possible</th><th>To recover</th>
                  {rules?.model.available && <th>Probability</th>}<th>Risk</th><th></th>
                </tr>
              </thead>
              <tbody>
                {data?.items.map((r) => {
                  const o = r.overall;
                  return (
                    <Fragment key={r.student_id}>
                      <tr>
                        <td>{r.full_name}<span className="sub">{r.usn} · {r.department} {r.semester}{r.section}</span>
                          {r.patterns?.map((p, i) => <span key={i} className={"pattern-tag " + p.strength} title={p.detail}>{p.title}</span>)}</td>
                        <td><Pct value={o.percent} threshold={t} /><span className="sub">{o.attended}/{o.held}</span></td>
                        <td><Pct value={o.projected_percent} threshold={t} /></td>
                        {rules?.model.available && <td><Pct value={o.ml_predicted_percent} threshold={t} /></td>}
                        <td><Pct value={o.max_possible_percent} threshold={t} /></td>
                        <td>{o.classes_needed !== null ? `attend next ${o.classes_needed}`
                          : o.can_miss !== null ? `can miss ${o.can_miss}` : "–"}
                          {o.consecutive_absences > 1 && <span className="sub below">{o.consecutive_absences} absences in a row</span>}</td>
                        {rules?.model.available && <td className="num">{o.shortage_probability !== null ? Math.round(o.shortage_probability * 100) + "%" : "–"}</td>}
                        <td><Risk level={o.risk_level} /></td>
                        <td className="actions">
                          <button className="btn ghost small" aria-expanded={open === r.student_id}
                                  onClick={() => setOpen(open === r.student_id ? null : r.student_id)}>
                            {open === r.student_id ? "Hide subjects" : "By subject"}
                          </button>
                          {!data?.includes_synthetic && o.percent !== null && o.percent < t &&
                            <button className="btn ghost small" onClick={() => alertParent(r)}>Alert parent</button>}
                        </td>
                      </tr>
                      {open === r.student_id && (
                        <tr>
                          <td colSpan={9} className="expanded-row">
                            <table>
                              <thead><tr><th>Subject</th><th>Held</th><th>Now</th><th>Projected</th>{rules?.model.available && <th>ML predicted</th>}{rules?.model.available && <th>Probability</th>}<th>Remaining</th><th>To recover</th><th>Risk</th></tr></thead>
                              <tbody>
                                {r.subjects.map((s) => (
                                  <tr key={s.subject_id}>
                                    <td>{s.code}<span className="sub">{s.name}</span></td>
                                    <td className="num">{s.attended}/{s.held}{s.excused ? ` (+${s.excused} excused)` : ""}</td>
                                    <td><Pct value={s.percent} threshold={t} /></td>
                                    <td><Pct value={s.projected_percent} threshold={t} /></td>
                                    {rules?.model.available && <td><Pct value={s.ml_predicted_percent} threshold={t} /></td>}
                                    {rules?.model.available && <td className="num">{s.shortage_probability !== null && s.shortage_probability !== undefined ? Math.round(s.shortage_probability * 100) + "%" : "–"}</td>}
                                    <td className="num">{s.remaining_sessions}</td>
                                    <td>{s.classes_needed !== null ? `attend next ${s.classes_needed}` : s.can_miss !== null ? `can miss ${s.can_miss}` : "–"}</td>
                                    <td><Risk level={s.risk_level} /></td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>
    </>
  );
}
