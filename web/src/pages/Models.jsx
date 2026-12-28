import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Bars, ChartCard, Scatter, SERIES } from "../charts";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

const SHORT_FEATURE = ["Current rate", "Last 5 classes", "Absences in a row", "Semester elapsed", "Weekday gap"];
const f3 = (v) => (v === null || v === undefined ? "–" : v.toFixed(3));
const PROFILE_TEXT = {
  regular: "Regular", monday_absentee: "Monday absentee", weekend_absentee: "Saturday absentee",
  subject_avoider: "Avoids one subject", declining: "Declining", improving: "Improving", irregular: "Irregular",
  sick_spell: "Sick for 1–2 weeks",
};

export default function Models() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const info = useLoad(() => api("/analytics/models"));
  const demo = useLoad(() => api("/analytics/synthetic-demo", { query: { students: 48 } }));
  const [n, setN] = useState("300");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const m = info.data;

  async function train(source) {
    setBusy(true);
    setMsg({ kind: "info", text: "Training and comparing the four models… this takes a few seconds." });
    try {
      await api("/analytics/models/train", { method: "POST", body: { source, students: Number(n) } });
      setMsg({ kind: "success", text: source === "synthetic"
        ? "Done. The model was trained on synthetic data and is labelled 'demo only' wherever it appears."
        : "Done. The model was trained on your finished subjects." });
      info.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    try {
      await api("/analytics/models", { method: "DELETE" });
      setMsg({ kind: "success", text: "Model removed. Predictions now use the baseline rule only." });
      info.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  return (
    <>
      <PageHeader title="Model comparison"
                  intro="Four machine-learning models are compared with the transparent baseline rule on the same data. The one that predicts attendance shortage best on students it has never seen is used next to the baseline." />
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>

      {isAdmin && (
        <Section title="Train">
          <p style={{ marginTop: 0, maxWidth: "80ch" }}>
            <strong>Real records</strong> can be used once subjects are finished (all planned classes held), because the
            model learns from how students actually finished. Until then, use the <strong>synthetic test dataset</strong>:
            simulated students with known patterns, generated in memory and never stored in the database.
          </p>
          <div className="filters" style={{ alignItems: "flex-end" }}>
            <Field label="Simulated students">
              <select value={n} onChange={(e) => setN(e.target.value)} disabled={busy}>
                {["100", "300", "600", "1000"].map((x) => <option key={x}>{x}</option>)}
              </select>
            </Field>
            <button className="btn" disabled={busy} onClick={() => train("synthetic")}>Train on synthetic data</button>
            <button className="btn ghost" disabled={busy} onClick={() => train("real")}>Train on real records</button>
            {m?.available && <button className="btn danger ghost" disabled={busy} onClick={remove}>Remove model</button>}
          </div>
        </Section>
      )}

      <DataState loading={info.loading && !m} error={info.error} onRetry={info.reload}>
        {m && !m.available && (
          <Section title="Current model">
            <p style={{ margin: 0 }}>{m.description}</p>
          </Section>
        )}
        {m?.available && <Comparison m={m} />}
      </DataState>

      <SyntheticPatternTest demo={demo} />
    </>
  );
}

function Comparison({ m }) {
  if (!m.results) {  // a model file from before Update 5
    return <Section title="Current model"><p style={{ margin: 0 }}>{m.description} · trained on {m.data_source}. Train again to see the comparison.</p></Section>;
  }
  const chosen = m.results.find((r) => r.chosen);
  return (
    <>
      <Notice kind={m.synthetic ? "warn" : "info"}>
        Trained on <strong>{m.data_source}</strong> on {new Date(m.trained_at).toLocaleString("en-IN")}.
        {m.synthetic && " This is a demonstration model – its probabilities describe simulated students, not yours."}
      </Notice>
      <Section title={`Chosen: ${chosen.name}`}>
        <p style={{ marginTop: 0, maxWidth: "85ch" }}>{m.reason} {m.regressor_note}</p>
        <p className="muted" style={{ maxWidth: "85ch" }}>
          {m.samples.toLocaleString("en-IN")} snapshots (a student's record after 5, 10, 15 … classes of a subject) from{" "}
          {m.train_students + m.test_students} students. {m.train_students} students were used for training with{" "}
          {m.cv_folds}-fold cross-validation; {m.test_students} students were kept aside and only used for the scores below.
          {" "}{Math.round(m.shortage_share * 100)}% of snapshots ended in a shortage.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Model</th><th>Cross-val. F1</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>ROC-AUC</th><th>Error in final %</th></tr>
            </thead>
            <tbody>
              {m.results.map((r) => (
                <tr key={r.key} className={r.chosen ? "chosen" : ""}>
                  <td>{r.name}{r.chosen && <span className="sub">chosen for shortage probability</span>}
                    {r.key === "linear_regression" && <span className="sub">used for the predicted %</span>}
                    {r.key === "baseline" && <span className="sub">always shown</span>}</td>
                  <td className="num">{r.cv_f1 === null ? "–" : `${f3(r.cv_f1)} ± ${f3(r.cv_f1_std)}`}</td>
                  <td className="num">{f3(r.accuracy)}</td><td className="num">{f3(r.precision)}</td>
                  <td className="num">{f3(r.recall)}</td><td className="num">{f3(r.f1)}</td>
                  <td className="num">{f3(r.roc_auc)}</td>
                  <td className="num">{r.mae === null ? "–" : `${r.mae} pts`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ marginBottom: 0, maxWidth: "85ch" }}>
          Precision: of the students flagged, how many really finished short. Recall: of those who finished short, how
          many were flagged. F1 balances the two. Error in final %: average distance between the predicted and the
          actual end-of-semester attendance, in percentage points.
        </p>
      </Section>

      <div className="chart-grid">
        <ChartCard title="Predicted vs actual final attendance"
                   subtitle="Linear Regression on the test students; dots on the diagonal were predicted exactly"
                   table={{ columns: ["Actual final %", "Linear Regression", "Baseline", "Semester elapsed"],
                            rows: m.predicted_vs_actual.slice(0, 60).map((p) => [p.actual, p.linear, p.baseline, `${Math.round(p.elapsed * 100)}%`]) }}
                   footer={`${m.predicted_vs_actual.length} test snapshots shown. The red lines mark ${m.threshold}%.`}>
          <Scatter points={m.predicted_vs_actual} xKey="actual" yKey="linear" threshold={m.threshold}
                   xLabel="Actual" yLabel="Predicted" label="Predicted against actual final attendance" />
        </ChartCard>
        {m.feature_importance && (
          <ChartCard title="What the Random Forest relies on" subtitle="Share of the forest's decisions made on each input"
                     table={{ columns: ["Input", "Importance"], rows: m.features.map((f, i) => [f, f3(m.feature_importance[i])]) }}>
            <Bars rows={m.features.map((f, i) => ({ key: f, label: SHORT_FEATURE[i] || f, value: Math.round(m.feature_importance[i] * 100), color: SERIES.blue }))}
                  unit="%" max={100} label="Feature importance" />
          </ChartCard>
        )}
      </div>

      {m.by_profile?.length > 0 && (
        <Section title="Pattern-based test: how the chosen model does for each kind of student">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Simulated pattern</th><th>Finished short</th><th>Flagged by model</th><th>Correct</th></tr></thead>
              <tbody>
                {m.by_profile.map((p) => (
                  <tr key={p.profile}>
                    <td>{PROFILE_TEXT[p.profile] || p.profile}<span className="sub">{p.description}</span></td>
                    <td className="num">{Math.round(p.shortage_rate * 100)}%</td>
                    <td className="num">{Math.round(p.flagged_by_model * 100)}%</td>
                    <td className="num">{Math.round(p.accuracy * 100)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}
    </>
  );
}

function SyntheticPatternTest({ demo }) {
  const d = demo.data;
  const [show, setShow] = useState(false);
  return (
    <Section title="Synthetic test dataset: are planted patterns found?">
      <DataState loading={demo.loading} error={demo.error} onRetry={demo.reload}>
        {d && (
          <>
            <Notice kind="warn">{d.notice}</Notice>
            <p style={{ marginTop: 0, maxWidth: "85ch" }}>
              {d.description}. Each simulated student is given a pattern – for example "absent on most Mondays" – and the
              same absence-pattern analysis used for real students is run on their records.
            </p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Planted pattern</th><th>Students</th><th>Expected</th><th>As expected</th></tr></thead>
                <tbody>
                  {d.recovery.map((r) => (
                    <tr key={r.profile}>
                      <td>{PROFILE_TEXT[r.profile]}<span className="sub">{r.planted}</span></td>
                      <td className="num">{r.students}</td>
                      <td>{r.expected}</td>
                      <td className="num">{r.found} of {r.students}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button className="btn ghost small" style={{ marginTop: 10 }} aria-expanded={show} onClick={() => setShow(!show)}>
              {show ? "Hide the simulated students" : "Show the simulated students"}
            </button>
            {show && (
              <div className="table-wrap" style={{ marginTop: 10 }}>
                <table>
                  <thead><tr><th>Simulated student</th><th>Planted</th><th>Attendance</th><th>Found</th></tr></thead>
                  <tbody>
                    {d.students.map((s) => (
                      <tr key={s.id}>
                        <td>{s.id}<span className="sub">synthetic</span></td>
                        <td>{s.planted}{s.avoided_subject && ` (${s.avoided_subject})`}</td>
                        <td className="num">{s.percent}%</td>
                        <td>{s.findings.length ? s.findings.map((f, i) => <div key={i}>{f.title}</div>) : <span className="muted">no pattern</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </DataState>
    </Section>
  );
}
