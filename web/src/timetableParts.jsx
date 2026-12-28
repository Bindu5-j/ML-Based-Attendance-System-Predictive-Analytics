// Shared timetable components: College Weekly Merged-Cell Grid, Structured Table, and Today's Scheduled Classes.
import { useState } from "react";
import { api } from "./api";
import { navigate } from "./router";
import { DataState, fmtTime, Notice, Section, useLoad } from "./ui";

const DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const DAY_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function typeLabel(s) {
  const ct = (s.class_type || s.session_type || "theory").toLowerCase();
  if (ct === "lab") return "Lab";
  if (ct === "project") return "Project";
  return "Theory";
}

function subjectColorClass(code) {
  const str = String(code || "SUBJ");
  let h = 0;
  for (let i = 0; i < str.length; i += 1) h = (h * 31 + str.charCodeAt(i)) >>> 0;
  return `c${h % 8}`;
}

// Clean, accessible, responsive timetable schedule table (highlights Lab/Project sessions, avoids clipping faculty names).
export function TimetableTable({ slots, onEdit = null, onDelete = null }) {
  if (!slots.length) return <p className="muted state">No timetable periods match these filters.</p>;
  const showActions = Boolean(onEdit || onDelete);
  return (
    <div className="table-wrap" style={{ margin: 0, padding: 0 }}>
      <table className="tt-table">
        <thead>
          <tr>
            <th>Day</th>
            <th>Start time</th>
            <th>End time</th>
            <th>Subject code</th>
            <th>Subject name</th>
            <th>Semester</th>
            <th>Section</th>
            <th>Faculty</th>
            <th>Room</th>
            <th>Type</th>
            {showActions && <th style={{ textAlign: "right" }}>Actions</th>}
          </tr>
        </thead>
        <tbody>
          {slots.map((s, idx) => {
            const ct = (s.class_type || s.session_type || "theory").toLowerCase();
            return (
              <tr key={s.id || idx} className={ct === "lab" ? "row-lab" : ""}>
                <td data-label="Day"><strong>{s.day_name || DAY_FULL[s.weekday] || s.weekday}</strong></td>
                <td data-label="Start time" className="num" style={{ whiteSpace: "nowrap" }}>{fmtTime(s.start_time)}</td>
                <td data-label="End time" className="num" style={{ whiteSpace: "nowrap" }}>{fmtTime(s.end_time)}</td>
                <td data-label="Subject code"><strong>{s.subject_code}</strong></td>
                <td data-label="Subject name" className="tt-subj">
                  {s.subject_name}
                  {s.topic_label && <span className="sub">{s.topic_label}</span>}
                </td>
                <td data-label="Semester" className="num">{s.semester}</td>
                <td data-label="Section">{s.section}</td>
                <td data-label="Faculty" className="tt-faculty">{s.teacher_name || <span className="muted">Unassigned</span>}</td>
                <td data-label="Room">{s.room || <span className="muted">–</span>}</td>
                <td data-label="Type">
                  <span className={`tag-mini ${ct}`} style={{ marginLeft: 0 }}>
                    {typeLabel(s)}
                  </span>
                </td>
                {showActions && (
                  <td data-label="Actions" className="actions">
                    {onEdit && <button className="btn ghost small" onClick={() => onEdit(s)}>Edit</button>}
                    {onDelete && <button className="btn danger ghost small" onClick={() => onDelete(s)}>Delete</button>}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// Build elementary timeline columns from ALL extracted time slots, break boundaries & class spans.
function buildColumns(slots, breaks, timeSlots = []) {
  const pts = new Set();
  for (const s of slots) {
    if (s.start_time && s.end_time && s.start_time < s.end_time) {
      pts.add(s.start_time);
      pts.add(s.end_time);
    }
  }
  for (const br of breaks) {
    if (br.start_time && br.end_time && br.start_time < br.end_time) {
      pts.add(br.start_time);
      pts.add(br.end_time);
    }
  }
  for (const ts of timeSlots) {
    if (ts.start_time && ts.end_time && ts.start_time < ts.end_time) {
      pts.add(ts.start_time);
      pts.add(ts.end_time);
    }
  }
  const sorted = [...pts].sort();
  const cols = [];
  for (let i = 0; i < sorted.length - 1; i += 1) {
    const start = sorted[i];
    const end = sorted[i + 1];
    const br = breaks.find((b) => b.start_time <= start && b.end_time >= end);
    const hasSlotCrossing = slots.some((s) => s.start_time < end && s.end_time > start);
    const inDeclaredSlot = timeSlots.some((ts) => ts.start_time <= start && ts.end_time >= end);
    if (!hasSlotCrossing && !br && !inDeclaredSlot) continue;
    cols.push({
      key: `${start}-${end}`,
      start,
      end,
      isBreak: Boolean(br && !hasSlotCrossing),
      breakLabel: br?.label || "Break",
    });
  }
  return cols;
}

// Professional College Weekly Timetable Matrix Grid:
// Rows = Monday..Saturday (or selected day), Columns = all extracted time slots & Tea/Lunch breaks,
// Multi-slot Labs & Projects automatically span horizontally with colSpan.
export function WeekGrid({
  slots,
  breaks = [],
  timeSlots = [],
  showClass = false,
  showTeacher = true,
  onSelectSlot = null,
  heading = "",
  subheading = "",
}) {
  if (!slots.length) return <p className="muted state">No periods.</p>;

  const hasSunday = slots.some((s) => s.weekday === 6);
  const slotWeekdays = [...new Set(slots.map((s) => s.weekday))].sort();
  // Show Mon–Sat for full weekly schedule; or exact day(s) when filtered down to 1 weekday
  const days = slotWeekdays.length === 1
    ? slotWeekdays
    : (hasSunday ? [0, 1, 2, 3, 4, 5, 6] : [0, 1, 2, 3, 4, 5]);

  const cols = buildColumns(slots, breaks, timeSlots);

  return (
    <div>
      {(heading || subheading) && (
        <div className="tt-grid-head">
          <div>
            {heading && <h3 style={{ margin: 0 }}>{heading}</h3>}
            {subheading && <span className="muted" style={{ fontSize: ".88rem" }}>{subheading}</span>}
          </div>
        </div>
      )}
      <div className="table-wrap" style={{ marginTop: 4 }}>
        <table className="register week-grid">
          <thead>
            <tr>
              <th className="day-col">Day</th>
              {cols.map((c) => (
                <th key={c.key} className={c.isBreak ? "break-hdr" : ""}>
                  {fmtTime(c.start)}<br />to {fmtTime(c.end)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {days.map((d, dIdx) => {
              const cells = [];
              let ci = 0;
              while (ci < cols.length) {
                const col = cols[ci];
                if (col.isBreak) {
                  if (dIdx === 0) {
                    cells.push(
                      <td key={`br-${col.key}`} rowSpan={days.length} className="tt-break-col">
                        <span className="tt-break-label">{col.breakLabel}</span>
                      </td>
                    );
                  }
                  ci += 1;
                  continue;
                }

                const starting = slots.filter(
                  (s) => s.weekday === d && s.start_time >= col.start && s.start_time < col.end
                );
                if (!starting.length) {
                  // Only render empty cell if no previous multi-column cell already covers it (handled via ci skip)
                  cells.push(<td key={`empty-${d}-${col.key}`} className="empty-slot" />);
                  ci += 1;
                  continue;
                }

                // Compute unified span across consecutive non-break columns up to max(end_time)
                const maxEnd = starting.reduce((m, s) => (s.end_time > m ? s.end_time : m), starting[0].end_time);
                let span = 1;
                while (
                  ci + span < cols.length
                  && !cols[ci + span].isBreak
                  && cols[ci + span].end <= maxEnd
                ) {
                  span += 1;
                }

                cells.push(
                  <td key={`cell-${d}-${col.key}`} colSpan={span}>
                    <div className="tt-cell-stack">
                      {starting.map((s, idx) => {
                        const ct = (s.class_type || s.session_type || "theory").toLowerCase();
                        return (
                          <div
                            key={s.id || idx}
                            className={`tt-block ${subjectColorClass(s.subject_code)} type-${ct}${onSelectSlot ? " clickable" : ""}`}
                            onClick={onSelectSlot ? () => onSelectSlot(s) : undefined}
                            title={`${s.subject_code} – ${s.subject_name} (${fmtTime(s.start_time)}–${fmtTime(s.end_time)})`}
                          >
                            <div className="tt-block-top">
                              <span className="tt-block-code">{s.subject_code}</span>
                              <span className={`tag-mini ${ct}`} style={{ marginLeft: 0 }}>{typeLabel(s)}</span>
                            </div>
                            <div className="tt-block-name">
                              {s.topic_label ? `${s.subject_name} — ${s.topic_label}` : s.subject_name}
                            </div>
                            {showClass && (
                              <div className="tt-block-meta">
                                <strong>{s.department} {s.semester}{s.section}</strong>
                              </div>
                            )}
                            {showTeacher && (
                              <div className="tt-block-meta">{s.teacher_name || "Faculty unassigned"}</div>
                            )}
                            <div className="tt-block-meta">
                              {fmtTime(s.start_time)}–{fmtTime(s.end_time)}
                              {s.room ? ` · ${s.room}` : ""}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </td>
                );
                ci += span;
              }

              return (
                <tr key={d}>
                  <td className="day-cell">
                    <div>{DAY_FULL[d] || DAY_SHORT[d]}</div>
                  </td>
                  {cells}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="tt-legend-bar no-print">
        <span><span className="tag-mini theory" style={{ marginLeft: 0 }}>Theory</span> Classroom lecture</span>
        <span><span className="tag-mini lab" style={{ marginLeft: 0 }}>Lab</span> Practical / merged lab session</span>
        <span><span className="tag-mini project" style={{ marginLeft: 0 }}>Project</span> Project / Studio hours</span>
        {breaks.length > 0 && (
          <span>Breaks: {breaks.map((b) => `${b.label} (${fmtTime(b.start_time)}–${fmtTime(b.end_time)})`).join(" · ")}</span>
        )}
      </div>
    </div>
  );
}

// Today's periods for the logged-in user, highlighting currently live scheduled classes
// and opening verification-based attendance sessions (never auto-marking present).
export function TodayPeriods({ title = "Today's timetable" }) {
  const { data, error, loading, reload } = useLoad(() => api("/timetable/today"));
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(null);

  async function start(slot) {
    setBusy(slot.id);
    setMsg(null);
    try {
      const r = await api(`/timetable/slots/${slot.id}/start`, { method: "POST" });
      navigate(`/sessions/${r.session.id}/live`);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
      reload();
    } finally {
      setBusy(null);
    }
  }

  const liveNow = data?.items?.filter((s) => s.is_now) || [];

  return (
    <Section
      title={data ? `${title} – ${data.day_name}` : title}
      aside={data?.current_time ? <span className="muted num">Now: {fmtTime(data.current_time)}</span> : null}
    >
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      {liveNow.length > 0 && (
        <Notice kind="success">
          Scheduled right now: {liveNow.map((s) => `${s.subject_code} (${s.semester}${s.section})`).join(", ")}.
          Start or open the session below to mark verified attendance.
        </Notice>
      )}
      <DataState
        loading={loading && !data}
        error={error}
        onRetry={reload}
        empty={data?.items.length === 0}
        emptyText="No timetable periods today. You can still create a session by hand below."
      >
        <div className="table-wrap">
          <table>
            <tbody>
              {data?.items.map((s) => (
                <tr key={s.id} className={s.is_now ? "now-row" : ""}>
                  <td className="num" style={{ whiteSpace: "nowrap" }}>
                    {fmtTime(s.start_time)} – {fmtTime(s.end_time)}
                    {s.is_now && <span className="tag-mini live">LIVE NOW</span>}
                    {!s.is_now && s.minutes_until != null && s.minutes_until > 0 && s.minutes_until <= 90 && (
                      <span className="sub">in {s.minutes_until}m</span>
                    )}
                  </td>
                  <td>
                    {s.subject_code}
                    {(s.class_type || s.session_type) !== "theory" && (
                      <span className={`tag-mini ${s.class_type || s.session_type}`}>{typeLabel(s).toUpperCase()}</span>
                    )}
                    <span className="sub">{s.subject_name}</span>
                  </td>
                  <td>
                    {s.department} sem {s.semester} – {s.section}
                    <span className="sub">
                      {s.room ? `${s.room} · ` : ""}
                      {s.eligible_students != null ? `${s.eligible_students} eligible student(s)` : ""}
                    </span>
                  </td>
                  <td>{s.teacher_name || <span className="muted">No teacher</span>}</td>
                  <td>
                    {!s.session ? <span className="muted">Not started</span>
                      : <span className={"pill " + s.session.status}>
                          {s.session.status === "active" ? "In progress" : s.session.status === "closed" ? "Closed" : "Cancelled"}
                        </span>}
                  </td>
                  <td className="actions">
                    {(!s.session || s.session.status === "active") && s.can_start !== false && (
                      <button className="btn small" disabled={busy === s.id} onClick={() => start(s)}>
                        {s.session ? "Open attendance" : "Start attendance"}
                      </button>
                    )}
                    {s.session?.status === "closed" && (
                      <button className="btn ghost small" onClick={() => navigate(`/reports?session_id=${s.session.id}`)}>Records</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataState>
    </Section>
  );
}
