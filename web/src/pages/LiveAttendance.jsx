import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link, navigate } from "../router";
import { DataState, fmtDate, fmtTime, Mark, Notice, PageHeader, Section, useCamera, useLoad } from "../ui";

const SCAN_MS = 2000;
const LIVENESS_FRAMES = 5;
const LIVENESS_FRAME_GAP_MS = 160;

export default function LiveAttendance({ params }) {
  const { user } = useAuth();
  const id = params.id;
  const session = useLoad(() => api(`/sessions/${id}`), [id]);
  const s = session.data;
  const roster = useLoad(
    () => (s ? api("/students", { query: { department: s.department, semester: s.semester, section: s.section,
                                            status: "active", page_size: 200 } }) : Promise.resolve(null)),
    [s?.id]
  );
  const records = useLoad(() => api("/attendance", { query: { session_id: id, page_size: 500 } }), [id]);

  const cam = useCamera();
  const [scanning, setScanning] = useState(false);
  const [selectedCamera, setSelectedCamera] = useState("");
  const [faces, setFaces] = useState({ list: [], frame: null });
  const [log, setLog] = useState([]);
  const [msg, setMsg] = useState(null);
  const [hint, setHint] = useState(null);
  const busy = useRef(false);
  const boxRef = useRef(null);

  const addLog = (text, kind) => setLog((l) => [{ t: new Date(), text, kind }, ...l].slice(0, 40));

  const captureSequence = useCallback(async () => {
    const frames = [];
    let trackId = null;
    for (let i = 0; i < LIVENESS_FRAMES; i++) {
      const video = cam.videoRef.current;
      const stream = video?.srcObject;
      const track = stream?.getVideoTracks()[0];
      if (!track || track.readyState !== "live" || (trackId && track.id !== trackId)) return null;
      trackId = track.id;
      const image = cam.capture(0.72);
      if (!image) return null;
      frames.push(image);
      if (i < LIVENESS_FRAMES - 1) {
        await new Promise((resolve) => window.setTimeout(resolve, LIVENESS_FRAME_GAP_MS));
      }
    }
    const currentTrack = cam.videoRef.current?.srcObject?.getVideoTracks()[0];
    if (!currentTrack || currentTrack.readyState !== "live" || currentTrack.id !== trackId) return null;
    return frames;
  }, [cam.capture, cam.videoRef]);

  const scan = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      const frames = await captureSequence();
      if (!frames) return;
      const r = await api("/attendance/recognize", {
        method: "POST",
        body: { session_id: Number(id), frames },
      });
      setFaces({ list: r.faces, frame: r.frame });
      setHint(r.message);
      let changed = false;
      r.faces.forEach((f) => {
        if (f.status === "marked") { addLog(`${f.student.full_name} (${f.student.usn}) marked present`, "ok"); changed = true; }
        if (f.status === "unknown" && f.score !== null) addLog("Unknown face – not marked", "bad");
        if (f.status === "ambiguous") addLog("Two students look similar – mark manually", "bad");
        if (f.status === "spoof" || f.status === "liveness_uncertain") {
          addLog("Liveness not verified – not marked", "bad");
        }
      });
      if (changed) { records.reload(); session.reload(); }
    } catch (err) {
      setScanning(false);
      setMsg({ kind: "error", text: err.message });
    } finally {
      busy.current = false;
    }
  }, [cam, captureSequence, id, records, session]);

  useEffect(() => {
    if (cam.state === "on") setSelectedCamera(cam.activeDeviceId || "");
  }, [cam.state, cam.activeDeviceId]);

  async function switchCamera(deviceId) {
    setScanning(false);
    setSelectedCamera(deviceId);
    if (cam.state === "on") {
      cam.stop();
      await cam.start(deviceId);
    }
  }

  useEffect(() => {
    if (!scanning || cam.state !== "on") return;
    const timer = setInterval(scan, SCAN_MS);
    return () => clearInterval(timer);
  }, [scanning, cam.state, scan]);

  useEffect(() => { if (cam.state !== "on") setScanning(false); }, [cam.state]);

  async function markManually(student) {
    try {
      await api("/attendance", { method: "POST", body: { session_id: Number(id), student_id: student.id } });
      addLog(`${student.full_name} marked present by hand`, "ok");
      records.reload();
      session.reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function closeSession() {
    const unmarked = (roster.data?.items.length || 0) - (records.data?.items.length || 0);
    if (!window.confirm(`Close this session? ${unmarked} student(s) not yet marked will be recorded absent.`)) return;
    try {
      cam.stop();
      await api(`/sessions/${id}/close`, { method: "POST" });
      navigate(`/reports?session_id=${id}`);
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  // place face boxes over the video, which is letter-boxed with object-fit: contain
  function boxStyle(f) {
    const v = cam.videoRef.current, el = boxRef.current;
    if (!v || !el || !faces.frame || !v.videoWidth) return { display: "none" };
    const cw = el.clientWidth, ch = el.clientHeight;
    const scale = Math.min(cw / v.videoWidth, ch / v.videoHeight);
    const ox = (cw - v.videoWidth * scale) / 2, oy = (ch - v.videoHeight * scale) / 2;
    const k = (v.videoWidth / faces.frame.width) * scale;
    const [x, y, w, h] = f.box;
    return { left: ox + x * k, top: oy + y * k, width: w * k, height: h * k };
  }

  const marked = new Map((records.data?.items || []).map((r) => [r.student_id, r]));
  const canClose = s && (user.role === "admin" || s.faculty_id === user.id);

  return (
    <DataState loading={session.loading && !s} error={session.error} onRetry={session.reload}>
      {s && (
        <>
          <PageHeader title={`${s.subject_code} – section ${s.section}`}
                      intro={`${s.subject_name} · ${fmtDate(s.session_date)}, ${fmtTime(s.start_time)} · ${s.faculty_name}`}>
            {s.status === "active" && canClose && <button className="btn danger" onClick={closeSession}>Close session</button>}
            <Link className="btn ghost" to="/sessions">All sessions</Link>
          </PageHeader>
          <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
          {s.status !== "active" && (
            <Notice kind="warn">This session is {s.status}. Attendance can no longer be marked here. <Link to={`/reports?session_id=${s.id}`}>View its records</Link>.</Notice>
          )}
          <div className="live">
            <Section title="Camera" aside={<span className="muted">{s.present_count} of {s.class_strength} present</span>}>
              <div className="camera" ref={boxRef}>
                <video ref={cam.videoRef} muted playsInline aria-label="Classroom camera" />
                {cam.state !== "on" && (
                  <div className="placeholder">
                    {cam.state === "starting" ? "Starting camera…" : "Start the camera, then ask students to look at it one or two at a time."}
                  </div>
                )}
                <div className="overlay" aria-hidden="true">
                  {cam.state === "on" && faces.list.map((f, i) => (
                    <div key={i} className={"facebox " + f.status} style={boxStyle(f)}>
                      <span>{f.student ? f.student.full_name
                        : ["low_quality", "spoof", "liveness_uncertain"].includes(f.status) ? f.message
                        : f.status === "ambiguous" ? "Unsure" : "Unknown"}</span>
                    </div>
                  ))}
                </div>
              </div>
              <Notice kind="error">{cam.error}</Notice>
              <div className="camera-bar">
                {cam.state !== "on" ? (
                  <>
                    <button className="btn" onClick={() => cam.start(selectedCamera)} disabled={s.status !== "active"}>Start camera</button>
                    <label className="muted">
                      Camera{" "}
                      <select value={selectedCamera} onChange={(e) => switchCamera(e.target.value)}>
                        <option value="">Browser default</option>
                        {cam.devices.map((device, i) => (
                          <option key={device.deviceId} value={device.deviceId}>
                            {device.label || `Camera ${i + 1}`}
                          </option>
                        ))}
                      </select>
                    </label>
                  </>
                ) : (
                  <>
                    <button className="btn" onClick={() => setScanning(!scanning)}>
                      {scanning ? "Pause recognition" : "Start recognition"}
                    </button>
                    <button className="btn ghost" onClick={scan} disabled={scanning}>Scan once</button>
                    <label className="muted">
                      Camera{" "}
                      <select value={selectedCamera} onChange={(e) => switchCamera(e.target.value)}>
                        <option value="">Browser default</option>
                        {cam.devices.map((device, i) => (
                          <option key={device.deviceId} value={device.deviceId}>
                            {device.label || `Camera ${i + 1}`}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button className="btn ghost" onClick={cam.stop}>Stop camera</button>
                  </>
                )}
                <span className="muted" role="status">
                  <span className={"scan-dot" + (scanning ? " on" : "")} style={{ background: scanning ? undefined : "var(--rule-strong)" }} />{" "}
                  {scanning ? "Checking liveness and identity every 2 seconds" : "Recognition paused"}
                  {hint ? ` · ${hint}` : ""}
                </span>
              </div>
              <h3 style={{ marginTop: 18 }}>Activity</h3>
              {log.length === 0 ? <p className="muted">Recognised students will appear here.</p> : (
                <ul className="log">
                  {log.map((l, i) => (
                    <li key={i} style={{ color: l.kind === "bad" ? "var(--margin-red)" : undefined }}>
                      {l.t.toLocaleTimeString("en-IN")} – {l.text}
                    </li>
                  ))}
                </ul>
              )}
              <p className="muted" style={{ fontSize: ".85rem" }}>
                Passive liveness is checked from five consecutive camera frames before face recognition.
                Spoof, uncertain, low-quality, or untracked faces are not marked.
              </p>
            </Section>
            <Section title="Class roster">
              <DataState loading={roster.loading} error={roster.error} empty={roster.data?.items.length === 0}
                         emptyText="No active students in this class.">
                <ul className="roster">
                  {roster.data?.items.map((st) => {
                    const rec = marked.get(st.id);
                    return (
                      <li key={st.id}>
                        <span>{st.full_name}<span className="sub">{st.usn}{st.face_samples === 0 ? " · face not enrolled" : ""}</span></span>
                        {rec ? <Mark status={rec.status} /> : s.status === "active"
                          ? <button className="btn ghost small" onClick={() => markManually(st)}>Mark present</button>
                          : <span className="muted">–</span>}
                      </li>
                    );
                  })}
                </ul>
              </DataState>
            </Section>
          </div>
        </>
      )}
    </DataState>
  );
}
