// Shared building blocks used by every page.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import Icon from "./icons";

const reduceMotion = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// ---------------------------------------------------------------- toasts (confirmations that fade away)
const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const seq = useRef(0);
  const dismiss = useCallback((id) => setToasts((t) => t.map((x) => (x.id === id ? { ...x, leaving: true } : x))), []);
  const push = useCallback((text, kind = "success") => {
    const id = ++seq.current;
    setToasts((t) => [...t.slice(-3), { id, text, kind }]);
    setTimeout(() => dismiss(id), kind === "error" ? 8000 : 4500);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), (kind === "error" ? 8000 : 4500) + 300);
  }, [dismiss]);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite" aria-relevant="additions">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}${t.leaving ? " leaving" : ""}`} role={t.kind === "error" ? "alert" : "status"}>
            <Icon name={t.kind === "error" ? "alert" : "check"} size={18} />
            <span>{t.text}</span>
            <button className="toast-close" onClick={() => dismiss(t.id)} aria-label="Dismiss"><Icon name="close" size={16} /></button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// ---------------------------------------------------------------- light / dark theme
const THEME_KEY = "attendance-theme";
function readTheme() {
  try { return localStorage.getItem(THEME_KEY) || "system"; } catch { return "system"; }
}
const ThemeContext = createContext(null);
export const useTheme = () => useContext(ThemeContext);

export function ThemeProvider({ children }) {
  const [choice, setChoice] = useState(readTheme);
  const systemDark = () => window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  const [, force] = useState(0);
  useEffect(() => {
    const root = document.documentElement;
    if (choice === "system") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", choice);
    try { localStorage.setItem(THEME_KEY, choice); } catch { /* private window: the choice lasts this visit */ }
  }, [choice]);
  useEffect(() => {  // follow the computer's setting while on "system"
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    const f = () => force((n) => n + 1);
    mq?.addEventListener?.("change", f);
    return () => mq?.removeEventListener?.("change", f);
  }, []);
  const dark = choice === "dark" || (choice === "system" && systemDark());
  return <ThemeContext.Provider value={{ dark, toggle: () => setChoice(dark ? "light" : "dark") }}>{children}</ThemeContext.Provider>;
}

export function ThemeToggle({ className = "", iconOnly = false }) {
  const { dark, toggle } = useTheme();
  return (
    <button type="button" className={"theme-toggle " + className} onClick={toggle} aria-pressed={dark}
            aria-label="Dark mode" title={dark ? "Switch to light mode" : "Switch to dark mode"}>
      <Icon name={dark ? "sun" : "moon"} size={18} />
      {!iconOnly && <span aria-hidden="true">{dark ? "Light mode" : "Dark mode"}</span>}
    </button>
  );
}

// ---------------------------------------------------------------- numbers that count up once
export function CountUp({ value, decimals = 0, suffix = "" }) {
  const [shown, setShown] = useState(() => (reduceMotion() || typeof value !== "number" ? value : 0));
  useEffect(() => {
    if (typeof value !== "number" || reduceMotion()) { setShown(value); return undefined; }
    let raf;
    const start = performance.now();
    const from = 0;
    const tick = (now) => {
      const k = Math.min(1, (now - start) / 700);
      const eased = 1 - (1 - k) ** 3;
      setShown(from + (value - from) * eased);
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  if (typeof value !== "number") return <>{value ?? "–"}</>;
  return <>{Number(shown).toFixed(decimals)}{suffix}</>;
}

export function Skeleton({ lines = 4 }) {
  return (
    <div className="skeleton" role="status" aria-label="Loading">
      {Array.from({ length: lines }, (_, i) => <span key={i} style={{ width: `${92 - ((i * 17) % 40)}%` }} />)}
    </div>
  );
}

// ---------------------------------------------------------------- data loading
export function useLoad(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const seq = useRef(0);
  const reload = useCallback(() => {
    const n = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    return loader()
      .then((data) => n === seq.current && setState({ data, error: null, loading: false }))
      .catch((error) => n === seq.current && setState({ data: null, error, loading: false }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

export function DataState({ loading, error, empty, emptyText, onRetry, children }) {
  if (loading) return <Skeleton />;
  if (error) {
    return (
      <div className="notice error" role="alert">
        {error.message}
        {onRetry && <button className="link" onClick={onRetry}>Try again</button>}
      </div>
    );
  }
  if (empty) return <p className="empty-state">{emptyText || "Nothing here yet."}</p>;
  return children;
}

// ---------------------------------------------------------------- layout pieces
export function PageHeader({ title, intro, children }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {intro && <p className="intro">{intro}</p>}
      </div>
      {children && <div className="header-actions">{children}</div>}
    </header>
  );
}

export function Section({ title, aside, children }) {
  return (
    <section className="ruled">
      {(title || aside) && (
        <div className="section-head">
          {title && <h2>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

// Success messages become toasts; errors, warnings and information stay where they happened.
export function Notice({ kind = "info", children, onClose }) {
  const toast = useToast();
  const asToast = kind === "success" && !!children && !!onClose;
  useEffect(() => {
    if (asToast) {
      toast(children, "success");
      onClose();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asToast, children]);
  if (!children || asToast) return null;
  const icon = { error: "alert", warn: "alert", success: "check" }[kind] || "info";
  return (
    <div className={`notice ${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon name={icon} size={18} className="notice-icon" />
      <span className="notice-text">{children}</span>
      {onClose && <button className="link" onClick={onClose} aria-label="Dismiss">Dismiss</button>}
    </div>
  );
}

export function Field({ label, hint, error, children }) {
  return (
    <label className={"field" + (error ? " has-error" : "")}>
      <span className="label">{label}</span>
      {children}
      {hint && !error && <span className="hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}

export function Pager({ page, pageSize, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  return (
    <nav className="pager" aria-label="Pages">
      <button className="btn ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
      <span className="muted">Page {page} of {pages} · {total} records</span>
      <button className="btn ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </nav>
  );
}

// ---------------------------------------------------------------- badges & formatting
const STATUS_TEXT = { present: "Present", absent: "Absent", excused: "Excused" };
export function Mark({ status }) {
  return <span className={`mark ${status}`}>{STATUS_TEXT[status] || status}</span>;
}

const RISK_TEXT = { critical: "Critical", high: "High", medium: "Medium", low: "On track", unknown: "No data" };
export function Risk({ level }) {
  return <span className={`risk ${level}`}>{RISK_TEXT[level] || level}</span>;
}

export function Pct({ value, threshold }) {
  if (value === null || value === undefined) return <span className="muted">–</span>;
  const low = threshold !== undefined && value < threshold;
  return <span className={"num" + (low ? " below" : "")}>{value.toFixed(1)}%</span>;
}

export function fmtDate(d) {
  if (!d) return "";
  const dt = new Date(String(d).length === 10 ? d + "T00:00:00" : d);
  return dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
export function fmtTime(t) {
  if (!t) return "";
  const [h, m] = String(t).split(":");
  const d = new Date();
  d.setHours(+h, +m);
  return d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}
export function fmtDateTime(dt) {
  if (!dt) return "";
  return new Date(dt).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}
export function todayISO() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

// ---------------------------------------------------------------- charts (plain SVG)
export function TrendBars({ points, threshold }) {
  const w = 560, h = 160, pad = 28;
  const bw = (w - pad) / points.length;
  const y = (v) => h - 20 - (v / 100) * (h - 34);
  return (
    <svg className="chart" viewBox={`0 0 ${w} ${h}`} role="img"
         aria-label="Daily attendance percentage for the last 14 days">
      {[0, 50, 100].map((v) => (
        <g key={v}>
          <line x1={pad} x2={w} y1={y(v)} y2={y(v)} className="grid" />
          <text x={pad - 6} y={y(v) + 4} className="axis" textAnchor="end">{v}</text>
        </g>
      ))}
      {threshold !== undefined && (
        <line x1={pad} x2={w} y1={y(threshold)} y2={y(threshold)} className="threshold-line" />
      )}
      {points.map((p, i) => {
        const x = pad + i * bw + bw * 0.18;
        const label = new Date(p.date + "T00:00:00").getDate();
        return (
          <g key={p.date}>
            {p.percent !== null ? (
              <rect x={x} width={bw * 0.64} y={y(p.percent)} height={h - 20 - y(p.percent)}
                    className={p.percent < threshold ? "bar below" : "bar"}>
                <title>{`${fmtDate(p.date)}: ${p.percent}% (${p.present} present, ${p.absent} absent)`}</title>
              </rect>
            ) : (
              <rect x={x} width={bw * 0.64} y={h - 22} height={2} className="bar none">
                <title>{`${fmtDate(p.date)}: no closed classes`}</title>
              </rect>
            )}
            <text x={x + bw * 0.32} y={h - 6} className="axis" textAnchor="middle">{label}</text>
          </g>
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------- webcam
export function useCamera() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [state, setState] = useState("off"); // off | starting | on | error
  const [error, setError] = useState(null);
  const [devices, setDevices] = useState([]);
  const [activeDeviceId, setActiveDeviceId] = useState("");

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const inputs = await navigator.mediaDevices.enumerateDevices();
      setDevices(inputs.filter((device) => device.kind === "videoinput"));
    } catch (e) {
      setError("Could not list connected cameras: " + e.message);
    }
  }, []);

  const stop = useCallback(() => {
    const stream = streamRef.current;
    streamRef.current = null;
    stream?.getTracks().forEach((t) => t.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    setActiveDeviceId("");
    setState("off");
  }, []);

  const start = useCallback(async (deviceId = "") => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setState("error");
      setError("This browser cannot use the camera. Open the site as http://localhost (or over HTTPS) in Chrome or Edge.");
      return;
    }
    setState("starting");
    try {
      const video = { width: { ideal: 1280 }, height: { ideal: 720 } };
      if (deviceId) video.deviceId = { exact: deviceId };
      const stream = await navigator.mediaDevices.getUserMedia({ video, audio: false });
      streamRef.current = stream;
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
      const track = stream.getVideoTracks()[0];
      setActiveDeviceId(track?.getSettings().deviceId || deviceId);
      track?.addEventListener("ended", () => {
        if (streamRef.current !== stream) return;
        streamRef.current = null;
        if (videoRef.current?.srcObject === stream) videoRef.current.srcObject = null;
        setActiveDeviceId("");
        setState("error");
        setError("The camera disconnected. Reconnect it and select a camera again.");
      }, { once: true });
      setState("on");
      await refreshDevices();
    } catch (e) {
      setState("error");
      setError(e.name === "NotAllowedError"
        ? "Camera permission was denied. Allow camera access in the browser's address bar and try again."
        : e.name === "NotFoundError" ? "No camera was found. Connect a webcam and try again."
        : e.name === "OverconstrainedError" ? "That camera is no longer available. Choose another camera."
        : e.name === "NotReadableError" ? "The camera is being used by another app. Close it and try again."
        : "Could not start the camera: " + e.message);
    }
  }, [refreshDevices]);

  useEffect(() => stop, [stop]);
  useEffect(() => {
    if (!navigator.mediaDevices?.addEventListener) return undefined;
    const onDeviceChange = () => { refreshDevices(); };
    navigator.mediaDevices.addEventListener("devicechange", onDeviceChange);
    return () => navigator.mediaDevices.removeEventListener("devicechange", onDeviceChange);
  }, [refreshDevices]);

  const capture = useCallback((quality = 0.85) => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return null;
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d").drawImage(v, 0, 0);
    return c.toDataURL("image/jpeg", quality);
  }, []);

  return { videoRef, state, error, start, stop, capture, devices, activeDeviceId };
}

export function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(new Error("Could not read " + file.name));
    r.readAsDataURL(file);
  });
}

// ---------------------------------------------------------------- dashboard opening: today's register
function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export function TodayRegister({ name, present, absent, running, children }) {
  const now = new Date();
  const marked = present + absent;
  const pct = marked ? Math.round((present / marked) * 100) : null;
  const first = (name || "").split(/\s+/)[0];
  return (
    <section className="today" aria-label="Today">
      <div className="date" aria-hidden="true">
        <b>{now.getDate()}</b>
        <span>{now.toLocaleDateString("en-IN", { weekday: "short" })}, {now.toLocaleDateString("en-IN", { month: "short" })}</span>
      </div>
      <div>
        <h1 className="hello">{greeting()}, {first}</h1>
        <p>
          {running > 0 ? `${running} class${running === 1 ? " is" : "es are"} taking attendance right now. ` : ""}
          {marked ? `${present} of ${marked} marks today are present.` : "No attendance has been closed today yet."}
        </p>
        {pct !== null && (
          <div className="ribbon" aria-label={`${pct}% present today`}>
            <div className="bar"><i style={{ width: `${pct}%` }} /></div>
            <small><span>{pct}% present today</span><span>{absent} absent</span></small>
          </div>
        )}
      </div>
      {children && <div className="actions">{children}</div>}
    </section>
  );
}
