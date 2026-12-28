import { useEffect, useRef, useState } from "react";
import { api, downloadFile } from "../api";
import Icon from "../icons";
import { CountUp, DataState, Notice, PageHeader, Section, useToast } from "../ui";

function hashQuery() {
  const q = window.location.hash.split("?")[1] || "";
  return Object.fromEntries(new URLSearchParams(q));
}

export default function StudentReport() {
  const toast = useToast();
  const initial = hashQuery();
  const [searchTerm, setSearchTerm] = useState(initial.usn || initial.name || "");
  const [suggestions, setSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [focusedIndex, setFocusedIndex] = useState(-1);
  const [isSearching, setIsSearching] = useState(false);

  const [studentId, setStudentId] = useState(initial.id || initial.usn || "");
  const [includeSynthetic, setIncludeSynthetic] = useState(false);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [downloading, setDownloading] = useState(null); // "pdf" | "excel" | "csv" | null

  const searchBoxRef = useRef(null);
  const searchTimer = useRef(null);

  // Load student report when studentId changes
  useEffect(() => {
    if (!studentId) return;
    let cancelled = false;

    async function fetchReport() {
      setLoading(true);
      setError(null);
      try {
        const data = await api(`/reports/student/${encodeURIComponent(studentId)}`, {
          query: includeSynthetic ? { include_synthetic: true } : undefined,
        });
        if (!cancelled) {
          setReport(data);
          setSearchTerm(`${data.usn} – ${data.full_name}`);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Failed to load student attendance report.");
          setReport(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    fetchReport();
    return () => {
      cancelled = true;
    };
  }, [studentId, includeSynthetic]);

  // Debounced live suggestions when typing in search input
  const handleInputChange = (e) => {
    const val = e.target.value;
    setSearchTerm(val);
    setFocusedIndex(-1);

    if (searchTimer.current) clearTimeout(searchTimer.current);

    if (!val.trim()) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }

    searchTimer.current = setTimeout(async () => {
      setIsSearching(true);
      try {
        const res = await api("/reports/students/search", { query: { q: val.trim(), limit: 12 } });
        setSuggestions(res.items || []);
        setShowSuggestions(true);
      } catch {
        setSuggestions([]);
      } finally {
        setIsSearching(false);
      }
    }, 200);
  };

  // Close suggestions when clicking outside
  useEffect(() => {
    const onClickOutside = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const selectStudent = (item) => {
    setStudentId(item.usn || item.id);
    setSearchTerm(`${item.usn} – ${item.full_name}`);
    setShowSuggestions(false);
    setSuggestions([]);
    window.location.hash = `/student-report?usn=${encodeURIComponent(item.usn)}`;
  };

  const handleKeyDown = (e) => {
    if (!showSuggestions || suggestions.length === 0) {
      if (e.key === "Enter" && searchTerm.trim()) {
        e.preventDefault();
        setStudentId(searchTerm.trim());
        setShowSuggestions(false);
      }
      return;
    }

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setFocusedIndex((prev) => (prev < suggestions.length - 1 ? prev + 1 : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setFocusedIndex((prev) => (prev > 0 ? prev - 1 : suggestions.length - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (focusedIndex >= 0 && suggestions[focusedIndex]) {
        selectStudent(suggestions[focusedIndex]);
      } else if (suggestions.length > 0) {
        selectStudent(suggestions[0]);
      }
    } else if (e.key === "Escape") {
      setShowSuggestions(false);
    }
  };

  const clearSearch = () => {
    setSearchTerm("");
    setSuggestions([]);
    setShowSuggestions(false);
    setStudentId("");
    setReport(null);
    window.location.hash = "/student-report";
  };

  // Downloads
  const downloadReport = async (kind) => {
    if (!report) return;
    const identifier = report.student_id || report.usn;
    setDownloading(kind);
    try {
      if (kind === "pdf") {
        await downloadFile(`/reports/student/${identifier}/pdf`, null, `Attendance_Report_${report.usn}.pdf`);
        toast?.("PDF attendance report downloaded successfully.", "success");
      } else if (kind === "excel") {
        await downloadFile(`/reports/student/${identifier}/excel`, null, `Attendance_Report_${report.usn}.xlsx`);
        toast?.("Excel attendance report downloaded successfully.", "success");
      } else if (kind === "csv") {
        await downloadFile(`/reports/student/${identifier}/csv`, null, `Attendance_Report_${report.usn}.csv`);
        toast?.("CSV attendance report downloaded successfully.", "success");
      }
    } catch (err) {
      toast?.(`Download failed: ${err.message}`, "error");
    } finally {
      setDownloading(null);
    }
  };

  const analytics = report?.analytics || {};
  const overall = report?.overall || {};
  const threshold = report?.threshold || 75;
  const isEligible = (analytics.overall_attendance_percentage ?? 0) >= threshold;

  return (
    <>
      <PageHeader
        title="Student Attendance Report"
        intro="Search for an individual student by USN or Name to inspect complete subject-wise attendance records, analytics, and download official reports."
      />

      {/* 1. Student Search Functionality with Suggestions */}
      <div className="search-container" ref={searchBoxRef}>
        <label htmlFor="student-search-input" className="label" style={{ display: "block", marginBottom: 6, fontWeight: 700 }}>
          Find Student (by USN or Name)
        </label>
        <div className="search-input-wrap">
          <span className="search-icon-left">
            <Icon name="search" size={20} />
          </span>
          <input
            id="student-search-input"
            type="text"
            placeholder="Type USN or Student Name (e.g., 4MT22CS001, Darshan Gowda)..."
            value={searchTerm}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
            onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
            autoComplete="off"
            aria-autocomplete="list"
            aria-expanded={showSuggestions}
          />
          {searchTerm && (
            <button
              type="button"
              className="search-clear-btn"
              onClick={clearSearch}
              title="Clear search"
              aria-label="Clear search"
            >
              <Icon name="close" size={16} />
            </button>
          )}
        </div>

        {/* Suggestions Dropdown */}
        {showSuggestions && (
          <ul className="search-dropdown" role="listbox">
            {suggestions.map((item, idx) => (
              <li
                key={item.id}
                role="option"
                aria-selected={idx === focusedIndex}
                className={`search-dropdown-item${idx === focusedIndex ? " focused" : ""}`}
                onClick={() => selectStudent(item)}
              >
                <div>
                  <strong>{item.full_name}</strong>
                  <div className="sub-text">
                    {item.department} · Semester {item.semester} · Section {item.section}
                  </div>
                </div>
                <span className="usn-tag">{item.usn}</span>
              </li>
            ))}
            {suggestions.length === 0 && !isSearching && (
              <li className="search-dropdown-empty">No matching students found for "{searchTerm}"</li>
            )}
          </ul>
        )}
      </div>

      {/* Loading & Error States */}
      <DataState
        loading={loading}
        error={error}
        onRetry={() => {
          const s = studentId;
          setStudentId("");
          setTimeout(() => setStudentId(s), 10);
        }}
        empty={!studentId && !report}
        emptyText="Enter a student's USN or Name above to view their attendance report."
      >
        {report && (
          <>
            {report.synthetic_available > 0 && (
              <div style={{ marginBottom: 14 }}>
                <label className="check">
                  <input type="checkbox" checked={includeSynthetic}
                         onChange={(e) => setIncludeSynthetic(e.target.checked)} />
                  <span>
                    Include <code>SYNTHETIC_TEST_DATA</code> ({report.synthetic_available} test record(s)) for ML/analytics validation
                  </span>
                </label>
              </div>
            )}
            {report.includes_synthetic && (
              <Notice kind="warn">
                <strong>SYNTHETIC_TEST_DATA INCLUDED:</strong> {report.synthetic_notice} (Verified: {report.verified_records} · Synthetic: {report.synthetic_records}. PDF/Excel/CSV downloads below remain verified attendance only.)
              </Notice>
            )}
            {/* 2. Individual Student Information Card */}
            <Section
              title={
                <>
                  Student Details
                  {report.includes_synthetic && <span className="tag-mini lab" style={{ marginLeft: 10 }}>SYNTHETIC_TEST_DATA</span>}
                </>
              }
              aside={
                <div className="report-actions">
                  <button
                    type="button"
                    className="btn"
                    onClick={() => downloadReport("pdf")}
                    disabled={downloading !== null}
                    title="Download Official PDF Attendance Report"
                  >
                    <Icon name="filePdf" size={16} />
                    {downloading === "pdf" ? "Generating PDF..." : "Download PDF"}
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() => downloadReport("excel")}
                    disabled={downloading !== null}
                    title="Download Excel Spreadsheet"
                  >
                    <Icon name="fileExcel" size={16} />
                    {downloading === "excel" ? "Generating Excel..." : "Download Excel"}
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() => downloadReport("csv")}
                    disabled={downloading !== null}
                    title="Download CSV"
                  >
                    <Icon name="download" size={16} />
                    {downloading === "csv" ? "Exporting..." : "Download CSV"}
                  </button>
                </div>
              }
            >
              <div className="student-card-grid">
                <div className="student-card-item">
                  <span className="label">Student Name</span>
                  <span className="val">{report.full_name}</span>
                </div>
                <div className="student-card-item">
                  <span className="label">USN</span>
                  <span className="val" style={{ fontFamily: "monospace", letterSpacing: "0.03em" }}>
                    {report.usn}
                  </span>
                </div>
                <div className="student-card-item">
                  <span className="label">Department</span>
                  <span className="val">{report.department}</span>
                </div>
                <div className="student-card-item">
                  <span className="label">Semester</span>
                  <span className="val">{report.semester}</span>
                </div>
                <div className="student-card-item">
                  <span className="label">Section</span>
                  <span className="val">{report.section}</span>
                </div>
                <div className="student-card-item">
                  <span className="label">Academic Year</span>
                  <span className="val">{report.academic_year || "2026 - 2027"}</span>
                </div>
                <div className="student-card-item">
                  <span className="label">Parent / Guardian</span>
                  <span className="val" style={{ fontSize: "0.95rem" }}>
                    {report.parent_name || "–"} ({report.parent_phone || "–"})
                  </span>
                </div>
                <div className="student-card-item">
                  <span className="label">Overall Status</span>
                  <span>
                    <span className={`status-badge ${isEligible ? "eligible" : "shortage"}`}>
                      {isEligible ? "Eligible" : "Shortage"}
                    </span>
                  </span>
                </div>
              </div>
            </Section>

            {/* 3. Attendance Analytics Summary Cards */}
            <Section title="Attendance Analytics">
              <div className="band" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", marginBottom: 20 }}>
                <div>
                  <div className={`figure${!isEligible ? " alert" : ""}`}>
                    {analytics.overall_attendance_percentage !== null && analytics.overall_attendance_percentage !== undefined ? (
                      <CountUp value={analytics.overall_attendance_percentage} decimals={1} suffix="%" />
                    ) : (
                      "0.0%"
                    )}
                  </div>
                  <div className="what">Overall Attendance</div>
                </div>

                <div>
                  <div className="figure">
                    <CountUp value={analytics.total_classes_conducted || 0} />
                  </div>
                  <div className="what">Total Classes Conducted</div>
                </div>

                <div>
                  <div className="figure" style={{ color: "var(--present)" }}>
                    <CountUp value={analytics.total_classes_attended || 0} />
                  </div>
                  <div className="what">Total Classes Attended</div>
                </div>

                <div>
                  <div className="figure" style={{ color: "var(--margin-red)" }}>
                    <CountUp value={analytics.total_classes_absent || 0} />
                  </div>
                  <div className="what">Total Classes Absent</div>
                </div>

                <div>
                  <div className="figure">
                    <CountUp value={analytics.number_of_subjects || 0} />
                  </div>
                  <div className="what">Number of Subjects</div>
                </div>

                <div>
                  <div className="figure" style={{ color: "var(--present)" }}>
                    <CountUp value={analytics.subjects_above_required || 0} />
                  </div>
                  <div className="what">Subjects Above Required ({threshold}%)</div>
                </div>

                <div>
                  <div className={`figure${(analytics.subjects_below_required || 0) > 0 ? " alert" : ""}`}>
                    <CountUp value={analytics.subjects_below_required || 0} />
                  </div>
                  <div className="what">Subjects Below Required ({threshold}%)</div>
                </div>
              </div>
            </Section>

            {/* 4. Subject-wise Attendance Table */}
            <Section title="Subject-wise Attendance Breakdown">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th style={{ width: "12%" }}>Subject Code</th>
                      <th style={{ width: "32%" }}>Subject Name</th>
                      <th style={{ width: "11%", textAlign: "center" }}>Total Classes</th>
                      <th style={{ width: "11%", textAlign: "center" }}>Classes Attended</th>
                      <th style={{ width: "11%", textAlign: "center" }}>Classes Absent</th>
                      <th style={{ width: "12%", textAlign: "center" }}>Attendance Percentage</th>
                      <th style={{ width: "11%", textAlign: "center" }}>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.subjects.map((sub) => {
                      const subPct = sub.attendance_percentage;
                      const subEligible = sub.status === "Eligible";
                      return (
                        <tr key={sub.subject_code || sub.subject_id}>
                          <td>
                            <strong style={{ fontFamily: "monospace" }}>{sub.subject_code}</strong>
                          </td>
                          <td>
                            {sub.subject_name}
                            {sub.planned_sessions && (
                              <span className="sub">Planned: {sub.planned_sessions} sessions</span>
                            )}
                          </td>
                          <td style={{ textAlign: "center" }} className="num">
                            {sub.total_classes}
                          </td>
                          <td style={{ textAlign: "center", color: "var(--present)", fontWeight: 700 }} className="num">
                            {sub.classes_attended}
                          </td>
                          <td style={{ textAlign: "center", color: "var(--margin-red)", fontWeight: 700 }} className="num">
                            {sub.classes_absent}
                          </td>
                          <td style={{ textAlign: "center" }} className="num">
                            <strong style={{ color: subEligible ? "var(--present)" : "var(--margin-red)" }}>
                              {subPct !== null && subPct !== undefined ? `${subPct.toFixed(1)}%` : "0.0%"}
                            </strong>
                            {sub.classes_needed ? (
                              <span className="sub" style={{ color: "var(--margin-red)" }}>
                                Needs {sub.classes_needed} classes
                              </span>
                            ) : sub.can_miss ? (
                              <span className="sub">Can miss {sub.can_miss} classes</span>
                            ) : null}
                          </td>
                          <td style={{ textAlign: "center" }}>
                            <span className={`status-badge ${subEligible ? "eligible" : "shortage"}`}>
                              {sub.status}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  <tfoot>
                    <tr style={{ background: "var(--surface-2)", fontWeight: 700 }}>
                      <td colSpan={2} style={{ padding: "12px 10px" }}>
                        Overall Total ({report.subjects.length} Subjects)
                      </td>
                      <td style={{ textAlign: "center" }} className="num">
                        {analytics.total_classes_conducted}
                      </td>
                      <td style={{ textAlign: "center", color: "var(--present)" }} className="num">
                        {analytics.total_classes_attended}
                      </td>
                      <td style={{ textAlign: "center", color: "var(--margin-red)" }} className="num">
                        {analytics.total_classes_absent}
                      </td>
                      <td style={{ textAlign: "center" }} className="num">
                        <strong style={{ color: isEligible ? "var(--present)" : "var(--margin-red)", fontSize: "1.05rem" }}>
                          {analytics.overall_attendance_percentage !== null && analytics.overall_attendance_percentage !== undefined
                            ? `${analytics.overall_attendance_percentage.toFixed(1)}%`
                            : "0.0%"}
                        </strong>
                      </td>
                      <td style={{ textAlign: "center" }}>
                        <span className={`status-badge ${isEligible ? "eligible" : "shortage"}`}>
                          {analytics.overall_status || (isEligible ? "Eligible" : "Shortage")}
                        </span>
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
              <p className="muted" style={{ fontSize: ".88rem", marginTop: 12 }}>
                * Minimum required attendance is {threshold}%. Eligible status indicates student meets the VTU examination criteria.
              </p>
            </Section>
          </>
        )}
      </DataState>
    </>
  );
}
