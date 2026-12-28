import { useEffect, useState } from "react";
import Icon from "./icons";
import { ThemeToggle } from "./ui";
import { useAuth } from "./auth";
import { Link, match, useRoute } from "./router";
import Login, { ChangePassword } from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Students from "./pages/Students";
import StudentForm from "./pages/StudentForm";
import FaceEnroll from "./pages/FaceEnroll";
import Subjects from "./pages/Subjects";
import Sessions from "./pages/Sessions";
import LiveAttendance from "./pages/LiveAttendance";
import Reports from "./pages/Reports";
import Predictions from "./pages/Predictions";
import Analytics from "./pages/Analytics";
import Announcements from "./pages/Announcements";
import Models from "./pages/Models";
import SyntheticData from "./pages/SyntheticData";
import AbsenceRequests from "./pages/AbsenceRequests";
import Notifications from "./pages/Notifications";
import Settings from "./pages/Settings";
import Users from "./pages/Users";
import Assignments from "./pages/Assignments";
import ImportStudents from "./pages/ImportStudents";
import Timetable from "./pages/Timetable";
import TeacherDashboard from "./pages/TeacherDashboard";
import Leaves from "./pages/Leaves";
import StudentReport from "./pages/StudentReport";

// The admin (HOD) and teachers get different dashboards.
function Home(props) {
  const { user } = useAuth();
  return user.role === "admin" ? <Dashboard {...props} /> : <TeacherDashboard {...props} />;
}

// [path pattern, component, admin only]. The backend enforces the same rules; this only hides pages.
const ROUTES = [
  ["/", Home],
  ["/students", Students],
  ["/students/new", StudentForm, true],
  ["/students/import", ImportStudents, true],
  ["/students/:id/edit", StudentForm, true],
  ["/students/:id/face", FaceEnroll],
  ["/subjects", Subjects, true],
  ["/assignments", Assignments, true],
  ["/sessions", Sessions],
  ["/timetable", Timetable],
  ["/smart-timetable", Timetable, true],
  ["/sessions/:id/live", LiveAttendance],
  ["/reports", Reports],
  ["/student-report", StudentReport],
  ["/reports/student", StudentReport],
  ["/predictions", Predictions],
  ["/analytics", Analytics],
  ["/announcements", Announcements],
  ["/models", Models],
  ["/synthetic-data", SyntheticData, true],
  ["/absences", AbsenceRequests],
  ["/leaves", Leaves],
  ["/leaves/:id", Leaves],
  ["/notifications", Notifications],
  ["/settings", Settings, true],
  ["/users", Users, true],
  ["/password", ChangePassword],
];

const NAV = [
  { group: "Today" },
  { to: "/", label: "Dashboard", icon: "home" },
  { to: "/sessions", label: "Attendance sessions", icon: "camera" },
  { to: "/timetable", label: "AI Smart Timetable", teacherLabel: "My timetable", icon: "calendar" },
  { group: "Records" },
  { to: "/students", label: "Students", teacherLabel: "My students", icon: "users" },
  { to: "/student-report", label: "Student report", teacherLabel: "Student report", icon: "userCard" },
  { to: "/reports", label: "Reports & register", icon: "register" },
  { to: "/analytics", label: "Analytics & graphs", icon: "chart" },
  { to: "/predictions", label: "Shortage predictions", icon: "trend" },
  { to: "/models", label: "Model comparison", icon: "compare" },
  { to: "/synthetic-data", label: "Synthetic Test Data", admin: true, icon: "chart" },
  { group: "Requests & messages" },
  { to: "/absences", label: "Absence reasons", icon: "message" },
  { to: "/leaves", label: "Leave certificates", icon: "certificate" },
  { to: "/announcements", label: "Announcements", icon: "megaphone" },
  { to: "/notifications", label: "Parent SMS alerts", icon: "sms" },
  { group: "Setup", admin: true },
  { to: "/subjects", label: "Subjects", admin: true, icon: "book" },
  { to: "/users", label: "Staff accounts", admin: true, icon: "staff" },
  { to: "/assignments", label: "Teacher assignments", admin: true, icon: "link" },
  { to: "/settings", label: "Settings", admin: true, icon: "settings" },
];

function initials(name) {
  return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
}

function Shell({ path, children }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const isActive = (to) => (to === "/" ? path === "/" : path === to || path.startsWith(to + "/"));
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return (
    <div className={"shell" + (open ? " menu-open" : "")}>
      <header className="topbar">
        <button className="icon-btn" aria-expanded={open} aria-controls="sidebar" onClick={() => setOpen(!open)}
                aria-label={open ? "Close menu" : "Open menu"}>
          <Icon name={open ? "close" : "menu"} size={22} />
        </button>
        <span className="topbar-title">Attendance Register</span>
        <ThemeToggle className="compact" />
      </header>
      <div className="scrim" onClick={() => setOpen(false)} aria-hidden="true" />
      <aside className="sidebar" id="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="32" height="32"><rect x="3" y="3" width="26" height="26" rx="6" />
              <path d="M10 3v26" /><path d="M14 11h10M14 16h10M14 21h7" /></svg>
          </span>
          <div>
            <strong>Attendance Register</strong>
            <span>MIT Thandavapura · CS&amp;E</span>
          </div>
        </div>
        <nav aria-label="Main">
          <ul className="nav">
            {NAV.filter((n) => !n.admin || user.role === "admin").map((n) =>
              n.group ? (
                <li key={n.group} className="group">{n.group}</li>
              ) : (
                <li key={n.to}>
                  <Link to={n.to} className={isActive(n.to) ? "active" : ""}
                        aria-current={isActive(n.to) ? "page" : undefined}>
                    <Icon name={n.icon} size={19} />
                    <span>{user.role !== "admin" && n.teacherLabel ? n.teacherLabel : n.label}</span>
                  </Link>
                </li>
              )
            )}
          </ul>
        </nav>
        <div className="account">
          <div className="who">
            <span className="avatar" aria-hidden="true">{initials(user.full_name)}</span>
            <div>
              <div className="name">{user.full_name}</div>
              <div className="role">{user.role === "admin" ? "Administrator" : "Teacher"} · {user.username}</div>
            </div>
          </div>
          <div className="account-actions">
            <ThemeToggle iconOnly className="side-btn square" />
            <Link to="/password" className="side-btn" title="Change password"><Icon name="key" size={17} /><span>Password</span></Link>
            <button className="side-btn" onClick={logout}><Icon name="logout" size={17} /><span>Log out</span></button>
          </div>
        </div>
      </aside>
      <main className="main" id="main">
        <div key={path} className="page">{children}</div>
      </main>
    </div>
  );
}

export default function App() {
  const { user, checking } = useAuth();
  const path = useRoute();

  if (checking) return <div className="boot" role="status" aria-label="Loading"><span /></div>;
  if (!user) return <Login />;
  if (user.must_change_password) return <ChangePassword forced />;

  let page = null;
  for (const [pattern, Component, adminOnly] of ROUTES) {
    const params = match(pattern, path);
    if (params) {
      page = adminOnly && user.role !== "admin"
        ? <p className="notice error">Only administrators can open this page.</p>
        : <Component params={params} />;
      break;
    }
  }
  return (
    <Shell path={path.split("?")[0]}>
      {page || (
        <div>
          <h1>Page not found</h1>
          <p><Link to="/">Go to the dashboard</Link></p>
        </div>
      )}
    </Shell>
  );
}
