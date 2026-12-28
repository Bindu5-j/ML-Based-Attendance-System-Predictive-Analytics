import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link } from "../router";
import { DataState, Field, PageHeader, Pager, Section, useLoad } from "../ui";

export default function Students() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [filters, setFilters] = useState({ search: "", department: "", semester: "", section: "", status: "active" });
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useLoad(
    () => api("/students", { query: { ...filters, page, page_size: 25 } }),
    [JSON.stringify(filters), page]
  );
  const set = (k) => (e) => { setPage(1); setFilters({ ...filters, [k]: e.target.value }); };

  return (
    <>
      {isAdmin ? (
        <PageHeader title="Students" intro="Register students, keep their details current and enrol their faces for recognition.">
          <Link to="/students/import" className="btn ghost">Import from file</Link>
          <Link to="/students/new" className="btn">Register student</Link>
        </PageHeader>
      ) : (
        <PageHeader title="My students"
                    intro="Students of the classes assigned to you. Student details are managed by the administrator; you can enrol faces." />
      )}
      <Section>
        <div className="filters" role="search">
          <Field label="Search"><input placeholder="USN or name" value={filters.search} onChange={set("search")} /></Field>
          <Field label="Department"><input value={filters.department} onChange={set("department")} size={6} /></Field>
          <Field label="Semester">
            <select value={filters.semester} onChange={set("semester")}>
              <option value="">All</option>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
          <Field label="Section"><input value={filters.section} onChange={set("section")} size={3} /></Field>
          <Field label="Status">
            <select value={filters.status} onChange={set("status")}>
              <option value="active">Active</option><option value="inactive">Inactive</option><option value="">All</option>
            </select>
          </Field>
        </div>
        <DataState loading={loading} error={error} onRetry={reload} empty={data && data.items.length === 0}
                   emptyText={isAdmin ? "No students match. Register a student to get started."
                     : "No students match. If you expected some, ask the administrator to assign your classes."}>
          {data && (
            <>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>USN</th><th>Name</th><th>Class</th><th>Parent</th><th>Face</th><th></th></tr>
                  </thead>
                  <tbody>
                    {data.items.map((s) => (
                      <tr key={s.id}>
                        <td className="num">{s.usn}</td>
                        <td>{s.full_name}{s.status === "inactive" && <span className="sub">Inactive</span>}</td>
                        <td>{s.department} sem {s.semester} – {s.section}</td>
                        <td>{s.parent_name}<span className="sub">{s.parent_phone}</span></td>
                        <td>{s.face_samples > 0 ? `${s.face_samples} samples`
                          : <span className="muted">{s.face_consent ? "Not enrolled" : "No consent"}</span>}</td>
                        <td className="actions">
                          <Link className="btn ghost small" to={`/student-report?usn=${s.usn}`} title="View Student Attendance Report">Report</Link>
                          {isAdmin && <Link className="btn ghost small" to={`/students/${s.id}/edit`}>Edit</Link>}
                          <Link className="btn ghost small" to={`/students/${s.id}/face`}>Enrol face</Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
            </>
          )}
        </DataState>
      </Section>
    </>
  );
}
