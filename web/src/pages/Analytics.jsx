import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Bars, ChartCard, Columns, RISK_COLOR, SERIES, STATUS } from "../charts";
import { Link } from "../router";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

const RISK_TEXT = { critical: "Critical", high: "High", medium: "Medium", low: "On track", unknown: "No data" };
const SHORT_DAY = { Monday: "Mon", Tuesday: "Tue", Wednesday: "Wed", Thursday: "Thu", Friday: "Fri", Saturday: "Sat", Sunday: "Sun" };
const pct = (v) => (v === null || v === undefined ? "–" : `${v}%`);

export default function Analytics() {
  const { user } = useAuth();
  const [f, setF] = useState({ department: "", semester: "", section: "", subject_id: "", include_synthetic: false });
  const subjects = useLoad(() => api("/subjects"));
  const charts = useLoad(() => api("/analytics/charts", { query: f }), [JSON.stringify(f)]);
  const pats = useLoad(() => api("/analytics/patterns", { query: { department: f.department, semester: f.semester, section: f.section, include_synthetic: f.include_synthetic } }),
                       [f.department, f.semester, f.section, f.include_synthetic]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const c = charts.data;
  const t = c?.threshold;

  return (
    <>
      <PageHeader title="Attendance analytics"
                  intro={user.role === "admin"
                    ? "Graphs from the attendance recorded in the database (closed classes only), and absence patterns found in each student's records."
                    : "Graphs for your classes and subjects only, from the attendance recorded in the database."} />
      <div className="filters">
        <Field label="Department"><input value={f.department} onChange={set("department")} size={5} /></Field>
        <Field label="Semester">
          <select value={f.semester} onChange={set("semester")}>
            <option value="">All</option>{[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Section"><input value={f.section} onChange={set("section")} size={3} /></Field>
        <Field label="Subject">
          <select value={f.subject_id} onChange={set("subject_id")}>
            <option value="">All subjects</option>
            {(subjects.data?.items || subjects.data || []).map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}</option>)}
          </select>
        </Field>
        {c?.synthetic_available > 0 && (
          <label className="check" style={{ paddingBottom: 6 }}>
            <input type="checkbox" checked={f.include_synthetic}
                   onChange={(e) => setF({ ...f, include_synthetic: e.target.checked })} />
            <span>Include <code>SYNTHETIC_TEST_DATA</code> ({c.synthetic_available})</span>
          </label>
        )}
      </div>

      {c?.includes_synthetic && (
        <Notice kind="warn">
          <strong>SYNTHETIC_TEST_DATA ACTIVE:</strong> {c.synthetic_notice} (Verified: {c.verified_records} · Synthetic: {c.synthetic_records})
        </Notice>
      )}

      <DataState loading={charts.loading && !c} error={charts.error} onRetry={charts.reload}
                 empty={c && c.present_absent.present + c.present_absent.absent + c.present_absent.excused === 0}
                 emptyText="No closed classes match these filters yet. Graphs appear once attendance has been taken and sessions closed.">
        {c && (
          <div style={{ opacity: charts.loading ? 0.6 : 1 }}>
            <p className="muted" style={{ marginTop: 0 }}>
              {c.students} student{c.students === 1 ? "" : "s"} · {c.scope} · required attendance {t}% ·
              excused absences {c.excused_counts_as === "excluded" ? "left out of classes held" : "counted as attended"}
            </p>
            {c.model.available && c.model.synthetic && (
              <Notice kind="warn">The ML predictions shown here come from a model trained on <strong>synthetic test data</strong>{" "}
                (<Link to="/models">Model comparison</Link>). Use them to demonstrate the method, not for real decisions.</Notice>
            )}
            <div className="chart-grid">
              <MonthlyChart c={c} />
              <SubjectChart c={c} />
              <PresentAbsentChart c={c} />
              <PredictedActualChart c={c} />
              <WeekdayChart c={c} />
              <RiskChart c={c} />
            </div>
          </div>
        )}
      </DataState>

      <Patterns data={pats.data} loading={pats.loading} error={pats.error} reload={pats.reload} />
    </>
  );
}

function MonthlyChart({ c }) {
  const cats = c.monthly.map((m) => ({ key: m.month, label: m.label, short: m.label.slice(0, 3), values: { percent: m.percent }, m }));
  return (
    <ChartCard title="Monthly attendance" subtitle={`Attendance % of all classes held each month; the dashed line marks ${c.threshold}%`}
               table={{ columns: ["Month", "Attendance", "Present", "Absent", "Excused"],
                        rows: c.monthly.map((m) => [m.label, pct(m.percent), m.present, m.absent, m.excused]) }}>
      <Columns categories={cats} series={[{ key: "percent", label: "Attendance", color: SERIES.blue }]}
               threshold={c.threshold} label="Monthly attendance percentage"
               tipExtra={(x) => [{ label: "present", value: x.m.present }, { label: "absent", value: x.m.absent }]} />
    </ChartCard>
  );
}

function SubjectChart({ c }) {
  return (
    <ChartCard title="Subject-wise attendance" subtitle={`Attendance % per subject; the dashed line marks ${c.threshold}%`}
               table={{ columns: ["Subject", "Attendance", "Present", "Absent", "Excused"],
                        rows: c.subjects.map((s) => [`${s.code} – ${s.name}`, pct(s.percent), s.present, s.absent, s.excused]) }}>
      <Bars rows={c.subjects.map((s) => ({ key: s.code, label: s.code, value: s.percent, color: SERIES.blue, title: s.name }))}
            max={100} unit="%" threshold={c.threshold} label="Attendance percentage per subject" />
    </ChartCard>
  );
}

function PresentAbsentChart({ c }) {
  const p = c.present_absent;
  const cats = c.monthly.map((m) => ({ key: m.month, label: m.label, short: m.label.slice(0, 3),
                                        values: { present: m.present, absent: m.absent }, m }));
  return (
    <ChartCard title="Present vs absent" subtitle={`${p.present.toLocaleString("en-IN")} present · ${p.absent.toLocaleString("en-IN")} absent · ${p.excused} excused (${pct(p.percent)} overall)`}
               legend={[{ label: "Present", color: STATUS.present }, { label: "Absent", color: STATUS.absent }]}
               table={{ columns: ["Month", "Present", "Absent", "Excused"],
                        rows: [...c.monthly.map((m) => [m.label, m.present, m.absent, m.excused]), ["Total", p.present, p.absent, p.excused]] }}
               footer="Excused absences are listed in the table view.">
      <Columns categories={cats} stacked percent={false}
               series={[{ key: "present", label: "present", color: STATUS.present }, { key: "absent", label: "absent", color: STATUS.absent }]}
               label="Present and absent marks per month"
               tipExtra={(x) => [{ label: "excused", value: x.m.excused }]} />
    </ChartCard>
  );
}

export function PredictionGraphs() {
  const { data, error, loading, reload } = useLoad(() => api("/analytics/charts"));
  return (
    <Section title="Prediction graphs" aside={<Link to="/analytics">All graphs and patterns</Link>}>
      <DataState loading={loading} error={error} onRetry={reload}
                 empty={data && data.present_absent.present + data.present_absent.absent === 0}
                 emptyText="Graphs appear once attendance has been taken and sessions closed.">
        {data && <div className="chart-grid"><RiskChart c={data} /><PredictedActualChart c={data} /></div>}
      </DataState>
    </Section>
  );
}

function PredictedActualChart({ c }) {
  const ml = c.model.available;
  const series = [{ key: "actual", label: "Actual now", color: SERIES.blue },
                  { key: "projected", label: "Predicted – baseline", color: SERIES.orange }];
  if (ml) series.push({ key: "ml_predicted", label: "Predicted – ML model", color: SERIES.aqua });
  const cats = c.predicted_vs_actual.map((s) => ({ key: s.code, label: `${s.code} – ${s.name}`, short: s.code,
                                                   values: { actual: s.actual, projected: s.projected, ml_predicted: s.ml_predicted }, s }));
  return (
    <ChartCard title="Predicted vs actual attendance"
               subtitle={`Class average now, and the predicted end-of-semester % if students keep their current pattern; dashed line ${c.threshold}%`}
               legend={series.map((s) => ({ label: s.label, color: s.color }))}
               table={{ columns: ["Subject", "Students", ...series.map((s) => s.label)],
                        rows: c.predicted_vs_actual.map((s) => [`${s.code} – ${s.name}`, s.students, ...series.map((x) => pct(s[x.key]))]) }}
               footer={ml ? null : "Only the baseline prediction is shown: no ML model has been trained (see Model comparison)."}>
      <Columns categories={cats} series={series} threshold={c.threshold} label="Actual and predicted attendance per subject"
               tipExtra={(x) => [{ label: "students", value: x.s.students }]} />
    </ChartCard>
  );
}

function WeekdayChart({ c }) {
  const cats = c.weekday.map((w) => ({ key: w.day, label: w.day, short: SHORT_DAY[w.day], values: { rate: w.absence_rate }, w }));
  const worst = [...c.weekday].sort((a, b) => b.absence_rate - a.absence_rate)[0];
  return (
    <ChartCard title="Weekday absence pattern"
               subtitle={worst ? `Share of classes missed on each weekday – highest on ${worst.day}s (${worst.absence_rate}%)` : "Share of classes missed on each weekday"}
               table={{ columns: ["Day", "Absence rate", "Classes", "Absent"],
                        rows: c.weekday.map((w) => [w.day, pct(w.absence_rate), w.classes, w.absent]) }}>
      <Columns categories={cats} series={[{ key: "rate", label: "absent", color: STATUS.absent }]}
               label="Absence rate per weekday" tipExtra={(x) => [{ label: "classes", value: x.w.classes }]} />
    </ChartCard>
  );
}

function RiskChart({ c }) {
  return (
    <ChartCard title="Risk distribution" subtitle="Students by predicted risk of finishing below the threshold"
               table={{ columns: ["Risk", "Students"], rows: c.risk_distribution.map((r) => [RISK_TEXT[r.level], r.students]) }}
               footer={<Link to="/predictions">See the students in each group →</Link>}>
      <Bars rows={c.risk_distribution.map((r) => ({ key: r.level, label: RISK_TEXT[r.level], value: r.students, color: RISK_COLOR[r.level] }))}
            label="Number of students per risk level" />
    </ChartCard>
  );
}

const TYPE_TEXT = { weekday: "Weekday", subject: "Subject", repeated: "Whole days", streak: "In a row" };

function Patterns({ data, loading, error, reload }) {
  const [type, setType] = useState("");
  const items = (data?.items || []).filter((i) => !type || i.findings.some((f) => f.type === type));
  return (
    <Section title="Absence patterns"
             aside={<select aria-label="Filter by pattern type" value={type} onChange={(e) => setType(e.target.value)}>
               <option value="">All patterns</option><option value="weekday">Weekday</option>
               <option value="subject">Subject</option><option value="repeated">Whole days missed</option>
               <option value="streak">Absent in a row</option>
             </select>}>
      {data && (
        <p className="muted" style={{ marginTop: 0, maxWidth: "80ch" }}>
          {data.students_checked} students checked. {data.rules.weekday} {data.rules.overlap} {data.rules.repeated}
        </p>
      )}
      <DataState loading={loading && !data} error={error} onRetry={reload} empty={data && items.length === 0}
                 emptyText="No absence patterns found for these students.">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Student</th><th>Absence rate</th><th>Pattern</th><th>Details</th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.student_id}>
                  <td>{i.full_name}<span className="sub">{i.usn} · {i.class}</span></td>
                  <td className="num">{Math.round(i.absence_rate * 100)}%<span className="sub">of {i.classes} classes</span></td>
                  <td>{i.findings.map((f, n) => (
                    <div key={n} className="finding">
                      <span className={"strength " + f.strength}>{f.strength === "strong" ? "Strong" : "Moderate"}</span>
                      {f.title}<span className="sub">{TYPE_TEXT[f.type]}</span>
                    </div>
                  ))}</td>
                  <td>{i.findings.map((f, n) => <div key={n} className="finding muted">{f.detail}</div>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataState>
    </Section>
  );
}
