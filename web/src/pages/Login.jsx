import { useEffect, useState } from "react";
import Icon from "../icons";
import { api } from "../api";
import { useAuth } from "../auth";
import { Field, Notice, PageHeader, ThemeToggle } from "../ui";

export default function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const [shake, setShake] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(username.trim(), password);
      window.location.hash = "/";
    } catch (err) {
      setError(err.message);
      setShake(true);
      setTimeout(() => setShake(false), 500);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <div className="login-side">
        <header className="login-head">
          <h1>Attendance Register</h1>
          <LiveClock />
        </header>
        <LiveRegister />
        <ul className="login-features">
          <li><Icon name="camera" size={20} /><h2>The camera marks the class</h2></li>
          <li><Icon name="sms" size={20} /><h2>Absences reach parents by SMS</h2></li>
          <li><Icon name="trend" size={20} /><h2>Shortages are predicted early</h2></li>
          <li><Icon name="users" size={20} /><h2>Students follow along in the app</h2></li>
        </ul>
      </div>
      <div className="login-form">
        <ThemeToggle />
        <form onSubmit={submit} aria-labelledby="login-title" className={shake ? "shake" : ""}>
          <h2 id="login-title">Log in</h2>
          <Notice kind="error">{error}</Notice>
          <Field label="Username">
            <input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)}
                   required autoFocus />
          </Field>
          <div className="field">
            <label className="label" htmlFor="login-password">Password</label>
            <span className="password-wrap">
              <input id="login-password" type={show ? "text" : "password"} autoComplete="current-password"
                     value={password} onChange={(e) => setPassword(e.target.value)} required />
              <button type="button" className="reveal" onClick={() => setShow(!show)} aria-pressed={show}
                      aria-controls="login-password">{show ? "Hide" : "Show"}</button>
            </span>
          </div>
          <button className={"btn" + (busy ? " busy" : "")} disabled={busy}>
            {busy ? <><span className="spinner" aria-hidden="true" />Logging in…</> : "Log in"}
          </button>
        </form>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- the moving register on the login page
const ROLLS = 7;
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function pattern(seed) {  // mostly present, a few absences; decorative sample, no real students
  let x = seed * 9301 + 49297;
  return Array.from({ length: ROLLS * DAYS.length }, () => {
    x = (x * 9301 + 49297) % 233280;
    return x / 233280 < 0.17 ? "A" : "P";
  });
}

function LiveRegister() {
  const still = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const total = ROLLS * DAYS.length;
  const [round, setRound] = useState(1);
  const [filled, setFilled] = useState(still ? total : 0);
  useEffect(() => {
    if (still) return undefined;
    const t = setInterval(() => {
      setFilled((f) => {
        if (f < total + 8) return f + 1;  // write the marks, then rest a moment
        setRound((r) => r + 1);
        return 0;
      });
    }, 170);
    return () => clearInterval(t);
  }, [still, total]);
  const marks = pattern(round);
  // fill column by column, like a teacher marking each day
  const order = (r, d) => d * ROLLS + r;
  const col = Math.min(DAYS.length - 1, Math.floor(filled / ROLLS));
  const present = marks.filter((m, i) => m === "P" && order(i % ROLLS, Math.floor(i / ROLLS)) < filled).length;
  const shown = Math.min(filled, total);
  return (
    <div className="live-register" aria-hidden="true">
      <div className="lr-top">
        <span className="lr-status"><i className="lr-dot" />{filled < total ? `Marking ${DAYS[col]}` : "Week complete"}</span>
        <span className="lr-count">{shown ? Math.round((present / shown) * 100) : 0}% present</span>
      </div>
      <div className="lr-body">
        <table>
          <thead><tr><th />{DAYS.map((d, i) => <th key={d} className={i === col && filled < total ? "now" : ""}>{d}</th>)}</tr></thead>
          <tbody>
            {Array.from({ length: ROLLS }, (_, r) => (
              <tr key={r}>
                <th>{String(r + 1).padStart(2, "0")}</th>
                {DAYS.map((d, c) => {
                  const m = marks[c * ROLLS + r];
                  const on = order(r, c) < filled;
                  return <td key={d} className={on ? "on " + m : ""}>{on ? m : ""}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
        <FaceScan roll={filled > 0 && filled <= total ? ((filled - 1) % ROLLS) + 1 : null}
                  mark={filled > 0 && filled <= total ? marks[filled - 1] : null} />
      </div>
    </div>
  );
}

function FaceScan({ roll, mark }) {
  return (
    <div className="face-scan">
      <svg viewBox="0 0 120 140" width="120" height="140">
        <path className="face" d="M60 22c-20 0-33 15-33 37 0 25 15 46 33 46s33-21 33-46c0-22-13-37-33-37z" />
        <path className="face" d="M45 58h.01M75 58h.01M50 84c6 5 14 5 20 0" />
        <path className="face" d="M30 128c6-14 17-21 30-21s24 7 30 21" />
        <path className="corner" d="M14 18v-8h8M106 18v-8h-8M14 112v8h8M106 112v8h-8" />
        <rect className="scan" x="16" y="14" width="88" height="3" rx="1.5" />
      </svg>
      <span key={roll + mark} className={"face-label " + (mark || "")}>
        {roll ? <>Roll {String(roll).padStart(2, "0")} · {mark === "A" ? "not seen" : "present"}</> : "Waiting for class"}
      </span>
    </div>
  );
}

function LiveClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 15000);
    return () => clearInterval(t);
  }, []);
  return (
    <p className="login-clock">
      <time dateTime={now.toISOString()}>
        {now.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}
        <b>{now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</b>
      </time>
    </p>
  );
}

export function ChangePassword({ forced }) {
  const { refresh, logout } = useAuth();
  const [form, setForm] = useState({ current: "", next: "", repeat: "" });
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    if (form.next !== form.repeat) return setMsg({ kind: "error", text: "The new passwords do not match." });
    setBusy(true);
    try {
      await api("/auth/change-password", { method: "POST",
        body: { current_password: form.current, new_password: form.next } });
      setMsg({ kind: "success", text: "Password changed." });
      setForm({ current: "", next: "", repeat: "" });
      await refresh();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  const body = (
    <form onSubmit={submit} style={{ maxWidth: 420 }}>
      <Notice kind={msg?.kind}>{msg?.text}</Notice>
      <div style={{ display: "grid", gap: 14 }}>
        <Field label="Current password">
          <input type="password" autoComplete="current-password" value={form.current} onChange={set("current")} required />
        </Field>
        <Field label="New password" hint="At least 8 characters, with letters and numbers.">
          <input type="password" autoComplete="new-password" value={form.next} onChange={set("next")} minLength={8} required />
        </Field>
        <Field label="Repeat new password">
          <input type="password" autoComplete="new-password" value={form.repeat} onChange={set("repeat")} required />
        </Field>
      </div>
      <div className="form-actions">
        <button className="btn" disabled={busy}>Change password</button>
        {forced && <button type="button" className="btn ghost" onClick={logout}>Log out</button>}
      </div>
    </form>
  );

  if (forced) {
    return (
      <div className="login-form" style={{ minHeight: "100vh" }}>
        <div style={{ width: "100%", maxWidth: 420 }}>
          <PageHeader title="Choose a new password"
                      intro="Your account was created with a temporary password. Set your own before continuing." />
          {body}
        </div>
      </div>
    );
  }
  return (
    <>
      <PageHeader title="Change password" />
      <section className="ruled">{body}</section>
    </>
  );
}
