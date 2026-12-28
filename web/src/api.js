// Small fetch wrapper: adds the login token, turns error responses into readable messages,
// and logs the user out automatically when the server says the token is invalid or expired.
const BASE = (import.meta.env.VITE_API_URL || "") + "/api";
const TOKEN_KEY = "attendance_token";

export function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}
export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch { /* storage blocked: the session simply won't survive a refresh */ }
}

export class ApiError extends Error {
  constructor(status, message, detail) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function messageFrom(status, body) {
  const d = body && body.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    // FastAPI validation errors: [{loc: ["body", "parent_phone"], msg: "..."}]
    return d.map((e) => {
      const field = (e.loc || []).filter((p) => p !== "body" && p !== "query").join(".");
      return field ? `${field.replace(/_/g, " ")}: ${e.msg.replace(/^Value error, /, "")}` : e.msg;
    }).join("; ");
  }
  if (d && typeof d === "object" && d.message) return d.message;
  if (status === 0) return "Cannot reach the server. Is the backend running?";
  // The website's dev server answers 500/502/504 with an empty body when the backend on port 8000 is not running.
  if (!body && [500, 502, 503, 504].includes(status)) {
    return "Cannot reach the backend server. Check that the backend window is running, then try again.";
  }
  return `Request failed (${status})`;
}

export async function api(path, { method = "GET", body, query, form, raw } = {}) {
  let url = BASE + path;
  if (query) {
    const qs = new URLSearchParams();
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.append(k, v);
    });
    const s = qs.toString();
    if (s) url += "?" + s;
  }
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = "Bearer " + token;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(url, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, messageFrom(0));
  }
  if (res.status === 401 && token) {
    setToken(null);
    window.dispatchEvent(new Event("auth:logout"));
  }
  if (!res.ok) {
    let data = null;
    try { data = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(res.status, messageFrom(res.status, data), data && data.detail);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

// Download a protected file (CSV, attachment) using the token, then open/save it.
export async function downloadFile(path, query, filename) {
  const res = await api(path, { query, raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  if (filename) a.download = filename;
  else a.target = "_blank";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
