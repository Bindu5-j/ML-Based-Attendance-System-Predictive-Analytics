import { api } from "../api";
import { useAuth } from "../auth";
import Icon from "../icons";
import { Link } from "../router";
import { CountUp, DataState, fmtDate, fmtTime, Pct, Risk, Section, TodayRegister, useLoad } from "../ui";
import { TodayPeriods } from "../timetableParts";
import { PredictionGraphs } from "./Analytics";

// Dashboard for a teacher: only the subjects and sections the admin assigned to them.
export default function TeacherDashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api("/teacher/overview"));
  return (
    <>
      <TodayRegister name={user.full_name} present={data?.today.present || 0} absent={data?.today.absent || 0}
                     running={data?.active_sessions?.length || 0}>
        <Link to="/sessions" className="btn"><Icon name="play" size={16} />Start attendance</Link>
        <Link to="/timetable" className="btn ghost"><Icon name="calendar" size={16} />My timetable</Link>
      </TodayRegister>
      <DataState loading={loading && !data} error={error} onRetry={reload}>
        {data && (data.classes.length === 0 ? <NoClasses /> : <Body d={data} />)}
      </DataState>
    </>
  );
}

function NoClasses() {
  return (
    <Section title="No classes assigned yet">
      <p style={{ margin: 0, maxWidth: "65ch" }}>
        The administrator decides which subjects and sections you teach. Once a class is assigned to you, its
        students, sessions, reports and predictions appear here.
      </p>
    </Section>
  );
}

function Body({ d }) {
  const t = d.threshold;
  return (
    <>
      <div className="band">
        <div><div className="figure"><CountUp value={d.classes.length} /></div><div className="what">assigned classes</div></div>
        <div><div className="figure"><CountUp value={d.total_students} /></div><div className="what">students</div></div>
        <div><div className="figure"><CountUp value={d.today.sessions} /></div><div className="what">sessions today</div></div>
        <div>
          <div className="figure"><CountUp value={d.today.present} /><span className="what" style={{ fontSize: "1rem" }}> / {d.today.present + d.today.absent}</span></div>
          <div className="what">present today</div>
        </div>
        <div>
          <div className={"figure" + (d.below_threshold_count ? " alert" : "")}><CountUp value={d.below_threshold_count} /></div>
          <div className="what">below {t}% in your subjects</div>
        </div>
        <div>
          <div className="figure"><CountUp value={d.pending_absence_requests} /></div>
          <div className="what"><Link to="/absences">absence reasons to review</Link></div>
        </div>
      </div>

      <TodayPeriods />

      {d.active_sessions.length > 0 && (
        <Section title="Sessions in progress">
          <table>
            <tbody>
              {d.active_sessions.map((s) => (
                <tr key={s.id}>
                  <td>{s.subject_code}<span className="sub">{s.subject_name}</span></td>
                  <td>Section {s.section}</td>
                  <td>{fmtDate(s.session_date)}, {fmtTime(s.start_time)}</td>
                  <td className="num">{s.present_count} of {s.class_strength} marked</td>
                  <td className="actions"><Link className="btn small" to={`/sessions/${s.id}/live`}>Open live attendance</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}

      <Section title="Your classes">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Subject</th><th>Class</th><th>Students</th><th>Held</th><th>Class attendance</th><th>Below {t}%</th><th>At risk</th><th></th></tr>
            </thead>
            <tbody>
              {d.classes.map((c) => (
                <tr key={c.subject_id + c.section}>
                  <td>{c.subject_code}<span className="sub">{c.subject_name}</span></td>
                  <td>{c.department} sem {c.semester} – {c.section}</td>
                  <td className="num">{c.students}</td>
                  <td className="num">{c.sessions_held} of {c.planned_sessions}</td>
                  <td><Pct value={c.class_percent} threshold={t} /></td>
                  <td className={"num" + (c.below_threshold ? " below" : "")}>{c.below_threshold}</td>
                  <td className="num">{c.at_risk}</td>
                  <td className="actions"><Link className="btn ghost small" to="/reports">Register</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="two-col">
        <Section title={`Students below ${t}%`} aside={<Link to="/predictions">All predictions</Link>}>
          <DataState empty={d.below_threshold.length === 0} emptyText="No student is below the threshold in your subjects.">
            <table>
              <tbody>
                {d.below_threshold.map((s) => (
                  <tr key={s.student_id + s.subject_code}>
                    <td>{s.full_name}<span className="sub">{s.usn} · {s.subject_code} – {s.section}</span></td>
                    <td><Pct value={s.percent} threshold={t} />
                      {s.classes_needed ? <span className="sub">attend next {s.classes_needed}</span> : null}</td>
                    <td><Risk level={s.risk_level} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataState>
        </Section>
        <Section title="Recent sessions" aside={<Link to="/sessions">All sessions</Link>}>
          <DataState empty={d.recent_sessions.length === 0} emptyText="No closed sessions yet.">
            <table>
              <tbody>
                {d.recent_sessions.map((s) => (
                  <tr key={s.id}>
                    <td>{fmtDate(s.session_date)}<span className="sub">{fmtTime(s.start_time)}</span></td>
                    <td>{s.subject_code} – {s.section}</td>
                    <td className="num">{s.present_count}/{s.present_count + s.absent_count + s.excused_count}</td>
                    <td className="actions"><Link className="btn ghost small" to={`/reports?session_id=${s.id}`}>Records</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataState>
        </Section>
      </div>
      <div style={{ height: 22 }} />
      <PredictionGraphs />
    </>
  );
}
