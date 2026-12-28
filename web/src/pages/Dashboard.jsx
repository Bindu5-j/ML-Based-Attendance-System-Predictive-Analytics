import { api } from "../api";
import { useAuth } from "../auth";
import Icon from "../icons";
import { Link } from "../router";
import { PredictionGraphs } from "./Analytics";
import { CountUp, DataState, fmtDate, fmtDateTime, fmtTime, Mark, Notice, Pct, Risk, Section, TodayRegister, TrendBars, useLoad } from "../ui";

export default function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api("/analytics/summary"));

  return (
    <>
      <TodayRegister name={user.full_name} present={data?.today.present || 0} absent={data?.today.absent || 0}
                     running={data?.active_sessions.length || 0}>
        <Link to="/sessions" className="btn"><Icon name="play" size={16} />Start attendance</Link>
        <Link to="/students/new" className="btn ghost"><Icon name="plus" size={16} />Add student</Link>
      </TodayRegister>
      <DataState loading={loading && !data} error={error} onRetry={reload}>
        {data && <Body d={data} />}
      </DataState>
    </>
  );
}

function Body({ d }) {
  const t = d.threshold;
  return (
    <>
      <div className="band four">
        <div><div className="figure"><CountUp value={d.total_students} /></div><div className="what">active students</div></div>
        <div><div className="figure"><CountUp value={d.total_teachers} /></div><div className="what"><Link to="/assignments">teachers</Link></div></div>
        <div>
          <div className="figure"><CountUp value={d.today.present} /><span className="what" style={{ fontSize: "1rem" }}> / {d.today.present + d.today.absent}</span></div>
          <div className="what">present today</div>
        </div>
        <div><div className="figure"><CountUp value={d.total_sessions} /></div><div className="what">classes held</div></div>
        <div>
          <div className={"figure" + (d.overall_percent !== null && d.overall_percent < t ? " alert" : "")}>
            {d.overall_percent === null ? "–" : <CountUp value={d.overall_percent} decimals={1} suffix="%" />}
          </div>
          <div className="what">overall attendance</div>
        </div>
        <div>
          <div className={"figure" + (d.below_threshold_count ? " alert" : "")}><CountUp value={d.below_threshold_count} /></div>
          <div className="what">below {t}%</div>
        </div>
        <div>
          <div className={"figure" + (d.at_risk_count ? " alert" : "")}><CountUp value={d.at_risk_count} /></div>
          <div className="what">predicted shortage</div>
        </div>
        <div>
          <div className={"figure" + (d.pending_leave_requests ? " alert" : "")}>
            <CountUp value={d.pending_absence_requests + d.pending_leave_requests} />
          </div>
          <div className="what">to review: <Link to="/absences">{d.pending_absence_requests} reasons</Link>,{" "}
            <Link to="/leaves">{d.pending_leave_requests} leave certificates</Link></div>
        </div>
      </div>

      <p className="muted" style={{ margin: "-10px 0 22px", fontSize: ".88rem" }}>
        Figures count closed sessions only (verified attendance); a class in progress is added when it is closed.
      </p>
      {d.synthetic_records_count > 0 && (
        <Notice kind="info">
          <strong>{d.synthetic_records_count} SYNTHETIC_TEST_DATA</strong> record(s) are stored separately for ML
          testing and analytics validation and are excluded from real dashboard totals.{" "}
          <Link to="/synthetic-data">Manage synthetic test data</Link>
        </Notice>
      )}
      {d.active_sessions.length > 0 && (
        <Section title="Sessions in progress">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Subject</th><th>Class</th><th>Started</th><th>Marked</th><th></th></tr></thead>
              <tbody>
                {d.active_sessions.map((s) => (
                  <tr key={s.id}>
                    <td>{s.subject_code}<span className="sub">{s.subject_name}</span></td>
                    <td>{s.department} sem {s.semester} – {s.section}</td>
                    <td>{fmtDate(s.session_date)}, {fmtTime(s.start_time)}<span className="sub">{s.faculty_name}</span></td>
                    <td className="num">{s.present_count} of {s.class_strength}</td>
                    <td className="actions"><Link className="btn small" to={`/sessions/${s.id}/live`}>Open live attendance</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <div className="two-col">
        <Section title="Last 14 days" aside={<span className="muted">dashed line: {t}% threshold</span>}>
          <TrendBars points={d.trend} threshold={t} />
        </Section>
        <Section title={`Below ${t}%`} aside={<Link to="/predictions">All predictions</Link>}>
          <DataState empty={d.below_threshold.length === 0} emptyText="No student is below the threshold.">
            <table>
              <tbody>
                {d.below_threshold.map((s) => (
                  <tr key={s.student_id}>
                    <td>{s.full_name}<span className="sub">{s.usn}</span></td>
                    <td><Pct value={s.percent} threshold={t} /></td>
                    <td><Risk level={s.risk_level} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataState>
        </Section>
      </div>

      <div style={{ height: 22 }} />
      <PredictionGraphs />
      <Section title="Students per class" aside={<Link to="/assignments">Teacher assignments</Link>}>
        <DataState empty={d.classes.length === 0} emptyText="No students registered yet.">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Department</th><th>Semester</th><th>Section</th><th>Students</th></tr></thead>
              <tbody>
                {d.classes.map((c) => (
                  <tr key={c.department + c.semester + c.section}>
                    <td>{c.department}</td><td>{c.semester}</td><td>{c.section}</td><td className="num">{c.students}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>
      <Section title="Recently marked" aside={<Link to="/reports">Open reports</Link>}>
        <DataState empty={d.recent_attendance.length === 0}
                   emptyText="No attendance has been marked yet. Create a session to begin.">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Student</th><th>Subject</th><th>Class date</th><th>Status</th><th>How</th><th>When</th></tr></thead>
              <tbody>
                {d.recent_attendance.map((a) => (
                  <tr key={a.id}>
                    <td>{a.student_name}<span className="sub">{a.usn}</span></td>
                    <td>{a.subject_code}</td>
                    <td>{fmtDate(a.session_date)}</td>
                    <td><Mark status={a.status} /></td>
                    <td>{methodText(a)}</td>
                    <td className="muted">{fmtDateTime(a.marked_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>

      <Section title="Parent SMS alerts">
        <p style={{ margin: 0 }}>
          Sent {d.notifications.sent} · Recorded in mock mode {d.notifications.mock} · Failed {d.notifications.failed}.{" "}
          <Link to="/notifications">View alert history</Link>
        </p>
      </Section>
    </>
  );
}

export function methodText(a) {
  if (a.method === "face") return `Face match${a.confidence !== null ? ` (${a.confidence.toFixed(2)})` : ""}`;
  if (a.method === "auto_absent") return "Not seen when class closed";
  if (a.method === "excused") return "Reason approved";
  if (a.method === "leave") return "Leave certificate";
  return "Marked by faculty";
}
