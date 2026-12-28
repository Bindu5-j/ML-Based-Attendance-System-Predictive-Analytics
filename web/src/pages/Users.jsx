import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link } from "../router";
import { DataState, Field, Notice, PageHeader, Section, useLoad } from "../ui";

const EMPTY = { username: "", full_name: "", role: "faculty", password: "" };

export default function Users() {
  const { user: me } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api("/users"));
  const [form, setForm] = useState(EMPTY);
  const [msg, setMsg] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function create(e) {
    e.preventDefault();
    try {
      await api("/users", { method: "POST", body: form });
      setMsg({ kind: "success", text: `Account ${form.username} created. They must change the password at first login.` });
      setForm(EMPTY);
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function update(u, body, done) {
    try {
      await api(`/users/${u.id}`, { method: "PATCH", body });
      setMsg({ kind: "success", text: done });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  function resetPassword(u) {
    const pw = window.prompt(`New temporary password for ${u.username} (8+ characters, letters and numbers):`);
    if (pw) update(u, { new_password: pw }, `Password reset for ${u.username}.`);
  }

  return (
    <>
      <PageHeader title="Staff accounts"
                  intro="Teachers see only the classes assigned to them and can take attendance there. Administrators manage students, subjects, settings and accounts.">
        <Link to="/assignments" className="btn ghost">Assign classes to teachers</Link>
      </PageHeader>
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <Section title="Add an account">
        <form onSubmit={create}>
          <div className="form-grid">
            <Field label="Username"><input value={form.username} onChange={set("username")} required pattern="[A-Za-z0-9._\-]{3,50}" /></Field>
            <Field label="Full name"><input value={form.full_name} onChange={set("full_name")} required /></Field>
            <Field label="Role">
              <select value={form.role} onChange={set("role")}><option value="faculty">Teacher (faculty)</option><option value="admin">Administrator</option></select>
            </Field>
            <Field label="Temporary password"><input value={form.password} onChange={set("password")} required minLength={8} /></Field>
          </div>
          <div className="form-actions"><button className="btn">Add account</button></div>
        </form>
      </Section>
      <Section title="Accounts">
        <DataState loading={loading} error={error} onRetry={reload}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Username</th><th>Role</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {data?.map((u) => (
                  <tr key={u.id}>
                    <td>{u.full_name}</td><td>{u.username}</td>
                    <td>{u.role === "admin" ? "Administrator" : "Teacher"}</td>
                    <td>{u.is_active ? "Active" : "Disabled"}</td>
                    <td className="actions">
                      <button className="btn ghost small" onClick={() => resetPassword(u)}>Reset password</button>
                      {u.id !== me.id && (u.is_active
                        ? <button className="btn danger ghost small" onClick={() => update(u, { is_active: false }, `${u.username} disabled.`)}>Disable</button>
                        : <button className="btn ghost small" onClick={() => update(u, { is_active: true }, `${u.username} enabled.`)}>Enable</button>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </Section>
    </>
  );
}
