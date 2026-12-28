import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Link } from "../router";
import { DataState, Field, fmtTime, Notice, PageHeader, Section, useLoad } from "../ui";
import { TimetableTable, WeekGrid } from "../timetableParts";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const ACCEPT_TYPES = ".xlsx,.xls,.csv,.pdf,.jpg,.jpeg,.png";
const LIST_TEMPLATE = [
  "Day,Start,End,Semester,Section,Subject Code,Faculty,Room",
  "Monday,9:00,9:55,5,A,21CS51,ravi,LH-201",
  "Monday,9:55,10:50,5,A,21CS52,Meena S,LH-201",
  "Tuesday,13:45,16:30,5,A,21CSL57,MS,Lab-3",
].join("\r\n");

function saveFile(name, text) {
  const url = URL.createObjectURL(new Blob(["\uFEFF" + text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function fmtBytes(bytes) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function Timetable() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [refresh, setRefresh] = useState(0);
  const [focusClass, setFocusClass] = useState(null);
  return (
    <>
      <PageHeader
        title={isAdmin ? "AI Smart Timetable" : "My timetable"}
        intro={isAdmin
          ? "Upload any college timetable (Excel, CSV, digital or scanned PDF, JPG/PNG image), review AI-matched subjects and faculty, resolve conflicts, and import safely."
          : "Your weekly teaching schedule. Live scheduled classes appear on your Dashboard and Sessions page."}
      >
        {isAdmin && (
          <button className="btn ghost" onClick={() => saveFile("timetable_template.csv", LIST_TEMPLATE)}>
            Download CSV template
          </button>
        )}
      </PageHeader>
      {isAdmin && (
        <SmartUpload
          onSaved={(clsInfo) => {
            if (clsInfo) setFocusClass({ ...clsInfo, _ts: Date.now() });
            setRefresh((n) => n + 1);
          }}
        />
      )}
      {isAdmin ? <ScheduleManager refresh={refresh} focusClass={focusClass} onChanged={() => setRefresh((n) => n + 1)} /> : <MyWeek />}
    </>
  );
}

// ---------------------------------------------------------------- teacher: own week
function MyWeek() {
  const [day, setDay] = useState("");
  const [search, setSearch] = useState("");
  const [layout, setLayout] = useState("grid");
  const mine = useLoad(() => api("/timetable", { query: { mine: true } }));

  const filtered = useMemo(() => {
    const items = mine.data?.items || [];
    const q = search.trim().toLowerCase();
    return items.filter((s) => {
      if (day !== "" && String(s.weekday) !== String(day)) return false;
      if (q && !`${s.subject_code} ${s.subject_name} ${s.section} ${s.room || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [mine.data, day, search]);

  return (
    <Section
      title="Periods you teach"
      aside={
        <div className="header-actions no-print">
          <button className={"btn small" + (layout === "grid" ? "" : " ghost")} onClick={() => setLayout("grid")}>Weekly grid</button>
          <button className={"btn small" + (layout === "table" ? "" : " ghost")} onClick={() => setLayout("table")}>Table view</button>
          <button className="btn ghost small" onClick={() => window.print()}>Print</button>
        </div>
      }
    >
      <div className="filters">
        <Field label="Search">
          <input value={search} placeholder="Subject, code, section or room..." onChange={(e) => setSearch(e.target.value)} />
        </Field>
        <Field label="Schedule">
          <select value={day} onChange={(e) => setDay(e.target.value)}>
            <option value="">Weekly schedule</option>
            {DAYS.map((d, i) => <option key={d} value={i}>{d} (Daily)</option>)}
          </select>
        </Field>
      </div>
      <DataState
        loading={mine.loading}
        error={mine.error}
        onRetry={mine.reload}
        empty={!mine.data?.items?.length}
        emptyText="No timetable periods name you yet. The administrator uploads the timetable."
      >
        {layout === "table"
          ? <TimetableTable slots={filtered} />
          : <WeekGrid slots={filtered} breaks={mine.data?.breaks || []} timeSlots={mine.data?.time_slots || []} showClass showTeacher={false} />}
      </DataState>
    </Section>
  );
}

// ---------------------------------------------------------------- admin: AI Smart Timetable Upload + Editable Preview
function SmartUpload({ onSaved }) {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [imgUrl, setImgUrl] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [defaults, setDefaults] = useState({ semester: "", section: "", merge_mode: "replace" });
  const [preview, setPreview] = useState(null);
  const [rows, setRows] = useState([]);
  const [newSubjects, setNewSubjects] = useState([]);
  const [showAddSubj, setShowAddSubj] = useState(null); // index of row adding a missing subject
  const [subDraft, setSubDraft] = useState({ code: "", name: "", department: "CSE", semester: 7 });
  const [commitConflicts, setCommitConflicts] = useState([]);
  const [view, setView] = useState("review");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [progressText, setProgressText] = useState("");
  const [createAssignments, setCreateAssignments] = useState(true);
  const [confirmUncertain, setConfirmUncertain] = useState(false);
  const [showBreaks, setShowBreaks] = useState(false);

  useEffect(() => {
    setPreview(null);
    setRows([]);
    setNewSubjects([]);
    setCommitConflicts([]);
    setConfirmUncertain(false);
    if (!file) { setImgUrl(null); return undefined; }
    if (file.type.startsWith("image/") || /\.(jpg|jpeg|png)$/i.test(file.name)) {
      const url = URL.createObjectURL(file);
      setImgUrl(url);
      return () => URL.revokeObjectURL(url);
    }
    setImgUrl(null);
    return undefined;
  }, [file]);

  function pickFile(f) {
    if (!f) return;
    setFile(f);
    setMsg(null);
  }

  function onDrop(e) {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer?.files?.[0];
    if (f) pickFile(f);
  }

  async function extractTimetable(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg(null);
    setProgressText("Extracting timetable structure, running OCR/keyword matching & conflict checks...");
    const form = new FormData();
    form.append("file", file);
    if (defaults.semester) form.append("default_semester", defaults.semester);
    if (defaults.section) form.append("default_section", defaults.section);
    form.append("merge_mode", defaults.merge_mode);
    try {
      const p = await api("/timetable/import/preview", { method: "POST", form });
      const candidates = (p.new_subject_candidates || []).filter((c) => c.code && c.name && c.semester >= 1 && c.semester <= 8);
      const preparedNewSubjects = candidates.map((c) => ({
        code: c.code.toUpperCase(),
        name: c.name,
        department: (c.department || p.metadata?.department || "CSE").toUpperCase(),
        semester: Number(c.semester),
      }));
      const candByCode = new Map(preparedNewSubjects.map((c) => [c.code, c]));
      const mappedRows = p.periods.map((item, idx) => {
        const lc = (item.legend_subject_code || "").toUpperCase();
        const cand = !item.subject_id ? candByCode.get(lc) : null;
        if (cand) {
          return {
            ...item,
            _id: idx,
            new_subject_code: cand.code,
            subject_code: cand.code,
            subject_name: cand.name,
            semester: cand.semester,
            department: (cand.department || item.department || "CSE").toUpperCase(),
            uncertain: false,
            confidence: 0.99,
            confidence_label: "high",
            errors: [],
          };
        }
        return { ...item, _id: idx, new_subject_code: null };
      });
      setPreview(p);
      setRows(mappedRows);
      setNewSubjects(preparedNewSubjects);
      setCommitConflicts([]);
      setConfirmUncertain(false);
      const needsReview = mappedRows.some((x) => x.errors.length || x.uncertain || x.warnings.length);
      setView(needsReview ? "review" : "week");
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
      setProgressText("");
    }
  }

  // Client-side validation snapshot when admin edits rows inline
  const analyzed = useMemo(() => {
    const subjectsById = new Map((preview?.catalog?.subjects || []).map((s) => [s.id, s]));
    const subjectsByCode = new Map(newSubjects.map((s) => [s.code, s]));
    const teachersById = new Map((preview?.catalog?.teachers || []).map((t) => [t.id, t]));
    const seenExact = new Set();
    const validForOverlap = [];

    return rows.map((r) => {
      const errs = [];
      const subj = r.subject_id ? subjectsById.get(Number(r.subject_id)) : null;
      const newSubj = !subj && r.new_subject_code ? subjectsByCode.get(r.new_subject_code) : null;
      const effectiveSubj = subj || newSubj;
      const teacher = r.teacher_id ? teachersById.get(Number(r.teacher_id)) : null;

      if (!effectiveSubj) errs.push("Missing subject — select from dropdown or add subject");
      if (!r.semester || r.semester < 1 || r.semester > 8) errs.push("Missing valid semester (1–8)");
      if (!r.section || !String(r.section).trim()) errs.push("Missing section");
      if (!r.department || !String(r.department).trim()) errs.push("Missing department");
      if (!r.start_time || !r.end_time || r.start_time >= r.end_time) errs.push("Start time must be before end time");
      if (subj && r.semester && Number(subj.semester) !== Number(r.semester)) {
        errs.push(`${subj.code} is Sem ${subj.semester}, row is Sem ${r.semester}`);
      }

      let isDup = false;
      let isConflict = Boolean(r.conflict);
      if (!errs.length) {
        const cls = `${r.department}|${r.semester}|${r.section}`;
        const exactK = `${cls}|${r.weekday}|${r.start_time}|${r.end_time}|${effectiveSubj.code}`;
        if (seenExact.has(exactK)) {
          isDup = true;
          errs.push("Duplicate period in this preview");
        } else {
          seenExact.add(exactK);
          for (const prev of validForOverlap) {
            if (prev.weekday !== Number(r.weekday)) continue;
            const overlaps = prev.start_time < r.end_time && r.start_time < prev.end_time;
            if (!overlaps) continue;
            if (prev.cls === cls) {
              isConflict = true;
              errs.push(`Overlaps ${prev.code} (${prev.start_time}–${prev.end_time})`);
              break;
            }
            if (teacher && prev.teacher_id && Number(prev.teacher_id) === Number(teacher.id)) {
              isConflict = true;
              errs.push(`Faculty clash: ${teacher.full_name} already assigned to ${prev.cls.replace(/\|/g, " ")} at ${prev.start_time}–${prev.end_time}`);
              break;
            }
            const curRoom = (r.room || "").trim().toUpperCase();
            if (curRoom && prev.room && curRoom === prev.room) {
              isConflict = true;
              errs.push(`Room clash: ${curRoom} already booked for ${prev.cls.replace(/\|/g, " ")} at ${prev.start_time}–${prev.end_time}`);
              break;
            }
          }
          if (!errs.length) {
            validForOverlap.push({
              cls, weekday: Number(r.weekday), start_time: r.start_time, end_time: r.end_time,
              code: effectiveSubj.code, teacher_id: teacher?.id || null, room: (r.room || "").trim().toUpperCase(),
            });
          }
        }
      }
      // Keep original backend cross-class conflict messages if present and time/teacher unchanged
      if (!errs.length && r.errors?.some((e) => e.includes("another class's timetable"))) {
        isConflict = true;
        errs.push(...r.errors.filter((e) => e.includes("another class's timetable")));
      }

      return {
        ...r,
        _subject: effectiveSubj,
        _teacher: teacher,
        _errors: errs,
        _duplicate: isDup,
        _conflict: isConflict,
      };
    });
  }, [rows, newSubjects, preview]);

  const good = analyzed.filter((r) => !r._errors.length);
  const uncertainRows = good.filter((r) => r.uncertain);
  const goodClasses = new Set(good.map((r) => `${r.department} ${r.semester}${r.section}`));

  function updateRow(idx, patch) {
    setRows((prev) => prev.map((row, i) => {
      if (i !== idx) return row;
      const next = { ...row, ...patch };
      if ("subject_id" in patch) {
        const s = preview.catalog.subjects.find((x) => x.id === Number(patch.subject_id));
        next.subject_id = s ? s.id : null;
        next.subject_code = s ? s.code : null;
        next.subject_name = s ? s.name : null;
        next.new_subject_code = null;
        if (s) {
          next.semester = s.semester;
          next.department = next.department || s.department;
          next.uncertain = false;
          next.confidence = 1.0;
          next.confidence_label = "high";
          next.warnings = (next.warnings || []).filter((w) => !w.includes("Auto-assigned Sem") && !w.includes("Uncertain subject"));
        }
      }
      if ("teacher_id" in patch) {
        const t = preview.catalog.teachers.find((x) => x.id === Number(patch.teacher_id));
        next.teacher_id = t ? t.id : null;
        next.teacher_name = t ? t.full_name : null;
        next.uncertain = false;
      }
      if ("errors" in patch === false) next.errors = [];
      return next;
    }));
  }

  function removeRow(idx) {
    setRows((prev) => prev.filter((_, i) => i !== idx));
  }

  function openAddSubject(idx, row) {
    setShowAddSubj(idx);
    setSubDraft({
      code: (row.legend_subject_code || (row.cell || "").replace(/[^A-Za-z0-9]/g, "")).slice(0, 12).toUpperCase() || "NEW101",
      name: row.legend_subject_name || row.cell || "New Subject",
      department: row.department || preview?.metadata?.department || "CSE",
      semester: row.semester || 7,
    });
  }

  function confirmAddSubject(e) {
    e.preventDefault();
    const code = subDraft.code.trim().toUpperCase();
    const name = subDraft.name.trim();
    if (!code || !name) return;
    setNewSubjects((prev) => [...prev.filter((s) => s.code !== code), { ...subDraft, code, name, semester: Number(subDraft.semester) }]);
    updateRow(showAddSubj, {
      subject_id: null,
      new_subject_code: code,
      subject_code: code,
      subject_name: name,
      department: subDraft.department.trim().toUpperCase(),
      semester: Number(subDraft.semester),
      uncertain: false,
      confidence: 1.0,
      confidence_label: "high",
    });
    setShowAddSubj(null);
  }

  function addLegendSubjects(candidates) {
    const validCands = (candidates || []).filter((c) => c.code && c.name && c.semester >= 1 && c.semester <= 8);
    if (!validCands.length) return;
    setNewSubjects((prev) => {
      const merged = new Map(prev.map((s) => [s.code, s]));
      for (const c of validCands) {
        merged.set(c.code.toUpperCase(), {
          code: c.code.toUpperCase(),
          name: c.name,
          department: (c.department || preview?.metadata?.department || "CSE").toUpperCase(),
          semester: Number(c.semester),
        });
      }
      return [...merged.values()];
    });
    const byCode = new Map(validCands.map((c) => [c.code.toUpperCase(), c]));
    setRows((prev) => prev.map((row) => {
      const lc = (row.legend_subject_code || "").toUpperCase();
      const cand = byCode.get(lc);
      if (!cand || row.subject_id) return row;
      return {
        ...row,
        new_subject_code: cand.code.toUpperCase(),
        subject_code: cand.code.toUpperCase(),
        subject_name: cand.name,
        semester: Number(cand.semester),
        department: (cand.department || row.department || "CSE").toUpperCase(),
        uncertain: false,
        confidence: 0.99,
        confidence_label: "high",
        errors: [],
      };
    }));
  }

  async function save(asDraft = false) {
    const targetRows = asDraft ? rows : good;
    if (!targetRows.length) return;
    if (!asDraft && analyzed.length > good.length) {
      setMsg({
        kind: "error",
        text: `${analyzed.length - good.length} period(s) still have missing subject or metadata errors. Resolve them in 'Needs review' so morning & afternoon classes aren't skipped.`,
      });
      setView("review");
      return;
    }
    if (!asDraft && uncertainRows.length > 0 && !confirmUncertain) {
      setMsg({ kind: "error", text: "Please check 'Confirm uncertain matches' or save as Draft before activating." });
      return;
    }
    if (!asDraft) {
      const modeLabel = defaults.merge_mode === "merge" ? "merge into" : "replace existing";
      const text = `Validate and activate ALL ${good.length} timetable periods for ${goodClasses.size} class(es) (${modeLabel})?`;
      if (!window.confirm(text)) return;
    }

    setBusy(true);
    setMsg(null);
    try {
      const r = await api("/timetable/import/commit", {
        method: "POST",
        body: {
          create_assignments: createAssignments,
          merge_mode: defaults.merge_mode,
          confirmed_uncertain: confirmUncertain || uncertainRows.length === 0,
          save_as_draft: asDraft,
          breaks: preview.metadata?.breaks || [],
          time_slots: preview.metadata?.time_slots || [],
          default_room: preview.metadata?.default_room || null,
          class_teacher: preview.metadata?.class_teacher || null,
          create_missing_subjects: newSubjects,
          file_sha256: preview.file_sha256,
          file_name: preview.file_name,
          file_type: preview.file_type,
          college: preview.metadata?.college || null,
          department: preview.metadata?.department || null,
          academic_year: preview.metadata?.academic_year || null,
          periods: targetRows.filter((p) => p.department && p.semester && p.section).map((p) => ({
            department: p.department,
            semester: Number(p.semester),
            section: String(p.section).toUpperCase(),
            weekday: Number(p.weekday),
            start_time: p.start_time,
            end_time: p.end_time,
            subject_id: p.subject_id || null,
            new_subject_code: p.new_subject_code || null,
            teacher_id: p.teacher_id || null,
            teacher_label: p.teacher_name || p.legend_faculty_name || null,
            topic_label: p.topic_label || null,
            room: p.room || null,
            class_type: p.class_type || p.session_type || null,
            uncertain: Boolean(p.uncertain),
          })),
        },
      });
      setMsg({ kind: "success", text: r.message });
      setPreview(null);
      setRows([]);
      setNewSubjects([]);
      setCommitConflicts([]);
      setFile(null);
      const savedCls = !r.draft && (r.versions || []).length === 1
        ? { department: r.versions[0].department, semester: String(r.versions[0].semester), section: r.versions[0].section }
        : (!r.draft ? { department: "", semester: "", section: "" } : null);
      onSaved(savedCls);
    } catch (err) {
      const problems = err.detail?.problems;
      const clashes = err.detail?.conflicts;
      if (Array.isArray(clashes) && clashes.length) setCommitConflicts(clashes);
      setMsg({ kind: "error", text: err.message + (problems ? " " + problems.slice(0, 3).join(" · ") : "") });
    } finally {
      setBusy(false);
    }
  }

  const shown = analyzed.filter((r) => {
    if (view === "all") return true;
    if (view === "review") return r._errors.length || r.uncertain || r.warnings?.length;
    return !r._errors.length;
  });

  return (
    <>
      <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>
      <Section title="AI Smart Timetable Upload">
        <form onSubmit={extractTimetable}>
          <div
            className={"dropzone" + (dragging ? " drag" : "")}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
          >
            <input
              ref={inputRef}
              type="file"
              accept={ACCEPT_TYPES}
              onChange={(e) => pickFile(e.target.files?.[0] || null)}
            />
            <strong>{dragging ? "Drop timetable file here" : "Drag & drop any timetable file, or click to browse"}</strong>
            <span className="muted">Supports Excel (.xlsx, .xls), CSV, Digital & Scanned PDF, and Photos (.jpg, .jpeg, .png) up to 8 MB</span>
          </div>

          {file && (
            <div className="file-chip">
              {imgUrl && <img src={imgUrl} alt="Timetable preview" className="file-thumb" />}
              <div style={{ flex: 1, minWidth: 180 }}>
                <strong>{file.name}</strong>
                <div className="muted" style={{ fontSize: ".88rem" }}>
                  {fmtBytes(file.size)} · Ready for smart extraction
                </div>
              </div>
              <button type="button" className="btn ghost small" onClick={() => setFile(null)}>Clear file</button>
            </div>
          )}

          <div className="form-grid">
            <Field label="Default Semester" hint="Used only if missing from title/sheet/file name">
              <select value={defaults.semester} onChange={(e) => setDefaults({ ...defaults, semester: e.target.value })}>
                <option value="">Auto-detect from file</option>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>Semester {s}</option>)}
              </select>
            </Field>
            <Field label="Default Section" hint="e.g. A, B, C (multi-section uploads supported)">
              <input
                value={defaults.section}
                maxLength={5}
                placeholder="Auto-detect"
                onChange={(e) => setDefaults({ ...defaults, section: e.target.value.toUpperCase() })}
              />
            </Field>
            <Field label="Import Mode" hint="Replace overwrites uploaded classes; Merge keeps existing periods">
              <select value={defaults.merge_mode} onChange={(e) => setDefaults({ ...defaults, merge_mode: e.target.value })}>
                <option value="replace">Replace class timetable(s)</option>
                <option value="merge">Merge with existing slots</option>
              </select>
            </Field>
          </div>

          {busy && progressText && (
            <div style={{ marginTop: 14 }}>
              <span className="muted" style={{ fontSize: ".9rem" }}>{progressText}</span>
              <div className="progress-bar"><span /></div>
            </div>
          )}

          <div className="form-actions">
            <button className="btn" disabled={!file || busy}>
              {busy && !preview ? "Extracting & matching..." : "Extract & Preview Timetable"}
            </button>
          </div>
        </form>
      </Section>

      {preview && (
        <Section
          title="Extracted Timetable Review & Confirmation"
          aside={<span className="muted">{preview.file_name} · {preview.file_type.toUpperCase()}{preview.metadata?.ocr_used ? " (OCR)" : ""}</span>}
        >
          {preview.duplicate_upload && (
            <Notice kind="warn">
              Duplicate upload detected: this exact file was previously uploaded as "{preview.duplicate_upload.file_name}"
              ({preview.duplicate_upload.classes_summary}, {preview.duplicate_upload.periods_count} periods). Confirm carefully before overwriting.
            </Notice>
          )}

          <div className="student-card-grid">
            <div className="student-card-item">
              <span className="label">College / Institution</span>
              <span className="val">{preview.metadata?.college || "Auto-detected / Not specified"}</span>
            </div>
            <div className="student-card-item">
              <span className="label">Department</span>
              <span className="val">{preview.metadata?.department || "From subjects"}</span>
            </div>
            <div className="student-card-item">
              <span className="label">Academic Year</span>
              <span className="val">{preview.metadata?.academic_year || "Not specified"}</span>
            </div>
            <div className="student-card-item">
              <span className="label">Default Room / Class Teacher</span>
              <span className="val">
                {preview.metadata?.default_room || "–"}
                {preview.metadata?.class_teacher ? ` · ${preview.metadata.class_teacher}` : ""}
              </span>
            </div>
            <div className="student-card-item">
              <span className="label">Classes Detected</span>
              <span className="val">
                {preview.classes.length
                  ? preview.classes.map((c) => `${c.department} ${c.semester}${c.section}`).join(", ")
                  : "Needs review"}
              </span>
            </div>
            <div className="student-card-item">
              <span className="label">Breaks Excluded</span>
              <span className="val">
                {preview.breaks_skipped?.length || 0} slot(s)
                {preview.breaks_skipped?.length > 0 && (
                  <button type="button" className="link" onClick={() => setShowBreaks((b) => !b)} style={{ fontSize: ".82rem" }}>
                    {showBreaks ? "Hide" : "Show"}
                  </button>
                )}
              </span>
            </div>
          </div>

          {newSubjects.length > 0 && (
            <Notice kind="success">
              Auto-prepared {newSubjects.length} subject(s) from the timetable legend ({newSubjects.map((s) => s.code).join(", ")}) so all morning and afternoon classes can be saved. They will be registered when you click Validate & Activate.
            </Notice>
          )}

          {(preview.conflicts?.length > 0 || commitConflicts.length > 0) && (
            <div className="clash-list">
              {(commitConflicts.length ? commitConflicts : preview.conflicts).map((c, idx) => (
                <div key={idx} className="clash-card">
                  <strong>
                    {c.type?.replace(/_/g, " ")} · {c.day_name || DAYS[c.weekday]} {c.time}
                    {c.resource ? ` · ${c.resource}` : ""}
                  </strong>
                  <div>{c.message}</div>
                  {c.suggestion && <div className="hint">Suggested fix: {c.suggestion}</div>}
                </div>
              ))}
            </div>
          )}

          {analyzed.length > good.length && (
            <Notice kind="warn">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <span>
                  {analyzed.length - good.length} extracted row(s) still have missing subject/metadata errors and would be skipped on activation.
                  Map them above, add their subject, or remove non-attendance rows.
                </span>
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() => {
                    const badIds = new Set(analyzed.filter((x) => x._errors.length).map((x) => x._id));
                    setRows((prev) => prev.filter((x) => !badIds.has(x._id)));
                    setView("ok");
                  }}
                >
                  Exclude {analyzed.length - good.length} unresolved row(s)
                </button>
              </div>
            </Notice>
          )}

          {showBreaks && preview.breaks_skipped?.length > 0 && (
            <Notice kind="info">
              Excluded non-teaching slots: {preview.breaks_skipped.map((b) => `${b.day} ${b.time} (${b.label})`).join(" · ")}
            </Notice>
          )}

          {preview.notes.map((n, i) => <Notice key={i} kind="warn">{n}</Notice>)}

          <div className="header-actions" role="tablist" style={{ margin: "12px 0" }}>
            {[
              ["review", `Needs review (${analyzed.filter((r) => r._errors.length || r.uncertain || r.warnings?.length).length})`],
              ["ok", `Ready (${good.length})`],
              ["all", `All extracted (${analyzed.length})`],
              ["week", "Week preview"],
            ].map(([k, label]) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={view === k}
                className={"btn small" + (view === k ? "" : " ghost")}
                onClick={() => setView(k)}
              >
                {label}
              </button>
            ))}
          </div>

          {view === "week" ? (
            [...goodClasses].map((cls) => {
              const subset = good.filter((r) => `${r.department} ${r.semester}${r.section}` === cls).map((r) => ({
                ...r,
                subject_code: r._subject?.code,
                subject_name: r._subject?.name,
                teacher_name: r._teacher?.full_name,
              }));
              return (
                <div key={cls} style={{ marginBottom: 18 }}>
                  <h3>{cls}</h3>
                  <WeekGrid slots={subset} breaks={preview.metadata?.breaks || []} timeSlots={preview.metadata?.time_slots || []} />
                </div>
              );
            })
          ) : (
            <div className="table-wrap">
              <table className="edit-table">
                <thead>
                  <tr>
                    <th>Sem / Sec / Dept</th>
                    <th>Day & Time</th>
                    <th>Subject (Extracted → Match)</th>
                    <th>Faculty</th>
                    <th>Room</th>
                    <th>Confidence & Validation</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => {
                    const realIdx = rows.findIndex((orig) => orig._id === r._id);
                    const clsName = r._errors.length ? "row-error" : r.uncertain ? "row-uncertain" : "";
                    const badgeKind = r._errors.length
                      ? (r._duplicate || r._conflict ? "conflict" : "missing")
                      : (r.uncertain ? "uncertain" : "high");
                    const badgeLabel = r._duplicate ? "Duplicate"
                      : r._conflict ? "Conflict"
                      : !r._subject ? "Missing info"
                      : r._errors.length ? "Missing info"
                      : r.uncertain ? `Needs Review (${Math.round((r.confidence || 0) * 100)}%)`
                      : `Auto-Matched (${Math.round((r.confidence || 1) * 100)}%)`;

                    return (
                      <tr key={r._id} className={clsName}>
                        <td>
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", alignItems: "center" }}>
                            <select
                              aria-label="Semester"
                              value={r.semester || ""}
                              onChange={(e) => updateRow(realIdx, { semester: Number(e.target.value) })}
                              style={{ width: 64 }}
                            >
                              <option value="">?</option>
                              {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>{s}</option>)}
                            </select>
                            <input
                              aria-label="Section"
                              value={r.section || ""}
                              maxLength={4}
                              style={{ width: 48 }}
                              onChange={(e) => updateRow(realIdx, { section: e.target.value.toUpperCase() })}
                            />
                            <input
                              aria-label="Department"
                              value={r.department || ""}
                              maxLength={12}
                              style={{ width: 64 }}
                              onChange={(e) => updateRow(realIdx, { department: e.target.value.toUpperCase() })}
                            />
                          </div>
                        </td>
                        <td>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                            <select value={r.weekday} onChange={(e) => updateRow(realIdx, { weekday: Number(e.target.value) })}>
                              {DAYS.map((d, di) => <option key={d} value={di}>{d}</option>)}
                            </select>
                            <div style={{ display: "flex", gap: 4 }}>
                              <input
                                type="time"
                                value={r.start_time}
                                onChange={(e) => updateRow(realIdx, { start_time: e.target.value })}
                              />
                              <input
                                type="time"
                                value={r.end_time}
                                onChange={(e) => updateRow(realIdx, { end_time: e.target.value })}
                              />
                            </div>
                          </div>
                        </td>
                        <td>
                          <div className="muted" style={{ fontSize: ".78rem", marginBottom: 3 }}>
                            Raw: “{r.cell}”
                            {r.session_type === "lab" && <span className="tag-mini lab">LAB</span>}
                          </div>
                          <select
                            value={r.subject_id || ""}
                            style={{ maxWidth: 230 }}
                            onChange={(e) => updateRow(realIdx, { subject_id: e.target.value ? Number(e.target.value) : null })}
                          >
                            <option value="">
                              {r.new_subject_code ? `[NEW] ${r.new_subject_code} – ${r.subject_name}` : "-- Select subject --"}
                            </option>
                            {preview.catalog.subjects.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.code} – {s.name} (Sem {s.semester})
                              </option>
                            ))}
                          </select>
                          {!r._subject && r.subject_suggestions?.length > 0 && (
                            <div style={{ marginTop: 4, display: "flex", flexWrap: "wrap", gap: 4 }}>
                              {r.subject_suggestions.map((sg) => (
                                <button
                                  key={sg.id}
                                  type="button"
                                  className="tag-mini"
                                  style={{ border: 0, cursor: "pointer", marginLeft: 0 }}
                                  onClick={() => updateRow(realIdx, { subject_id: sg.id })}
                                >
                                  Use {sg.code} ({Math.round(sg.score * 100)}%)
                                </button>
                              ))}
                            </div>
                          )}
                          {!r._subject && (
                            <div>
                              <button type="button" className="link" style={{ paddingLeft: 0, fontSize: ".8rem" }}
                                      onClick={() => openAddSubject(realIdx, r)}>
                                + Create new subject
                              </button>
                            </div>
                          )}
                        </td>
                        <td>
                          <select
                            value={r.teacher_id || ""}
                            style={{ maxWidth: 190 }}
                            onChange={(e) => updateRow(realIdx, { teacher_id: e.target.value ? Number(e.target.value) : null })}
                          >
                            <option value="">No faculty</option>
                            {preview.catalog.teachers.map((t) => (
                              <option key={t.id} value={t.id}>{t.full_name} ({t.username})</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <input
                            value={r.room || ""}
                            placeholder="Room"
                            maxLength={25}
                            style={{ width: 90 }}
                            onChange={(e) => updateRow(realIdx, { room: e.target.value })}
                          />
                        </td>
                        <td style={{ maxWidth: 260 }}>
                          <span className={`conf-badge ${badgeKind}`}>{badgeLabel}</span>
                          {r._errors.map((x, j) => <span key={"e" + j} className="sub below">{x}</span>)}
                          {!r._errors.length && r.warnings?.map((x, j) => (
                            <span key={"w" + j} className="sub" style={{ color: "var(--amber)" }}>{x}</span>
                          ))}
                        </td>
                        <td>
                          <button type="button" className="btn danger ghost small" title="Exclude row" onClick={() => removeRow(realIdx)}>
                            Remove
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {shown.length === 0 && <p className="muted state">No rows in this filter tab.</p>}
            </div>
          )}

          {uncertainRows.length > 0 && (
            <label className="check" style={{ marginTop: 14 }}>
              <input type="checkbox" checked={confirmUncertain} onChange={(e) => setConfirmUncertain(e.target.checked)} />
              <span style={{ color: "var(--amber)", fontWeight: 700 }}>
                I have reviewed all {uncertainRows.length} uncertain match(es) and confirm they point to the right subject/faculty.
              </span>
            </label>
          )}
          <label className="check" style={{ marginTop: 10 }}>
            <input type="checkbox" checked={createAssignments} onChange={(e) => setCreateAssignments(e.target.checked)} />
            <span>Automatically map assigned faculty to their subjects and sections (Teacher Assignments)</span>
          </label>

          <div className="form-actions">
            <button
              type="button"
              className="btn"
              disabled={!good.length || analyzed.length > good.length || busy || (uncertainRows.length > 0 && !confirmUncertain)}
              onClick={() => save(false)}
            >
              {busy ? "Activating..." : `Validate & Activate (${good.length} period${good.length === 1 ? "" : "s"})`}
            </button>
            <button
              type="button"
              className="btn ghost"
              disabled={!rows.length || busy}
              onClick={() => save(true)}
            >
              Save as Draft
            </button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => { setPreview(null); setRows([]); }}>
              Cancel preview
            </button>
          </div>
        </Section>
      )}

      {showAddSubj !== null && (
        <div className="dialog-backdrop" role="dialog" aria-modal="true">
          <div className="dialog">
            <h2>Add Missing Subject for Import</h2>
            <p className="muted">This creates the subject only when you confirm the final timetable import.</p>
            <form onSubmit={confirmAddSubject}>
              <div className="form-grid">
                <Field label="Subject Code">
                  <input required value={subDraft.code} onChange={(e) => setSubDraft({ ...subDraft, code: e.target.value.toUpperCase() })} />
                </Field>
                <Field label="Subject Name">
                  <input required value={subDraft.name} onChange={(e) => setSubDraft({ ...subDraft, name: e.target.value })} />
                </Field>
                <Field label="Department">
                  <input required value={subDraft.department} onChange={(e) => setSubDraft({ ...subDraft, department: e.target.value.toUpperCase() })} />
                </Field>
                <Field label="Semester">
                  <select value={subDraft.semester} onChange={(e) => setSubDraft({ ...subDraft, semester: Number(e.target.value) })}>
                    {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </Field>
              </div>
              <div className="form-actions">
                <button className="btn">Attach subject to row</button>
                <button type="button" className="btn ghost" onClick={() => setShowAddSubj(null)}>Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}

// ---------------------------------------------------------------- admin: filter, view, versions, clashes & edit timetable
function ScheduleManager({ refresh, focusClass = null, onChanged }) {
  const [filters, setFilters] = useState({ department: "", semester: "", section: "", teacher_id: "", subject_id: "", weekday: "", search: "" });
  useEffect(() => {
    if (!focusClass) return;
    setFilters((prev) => ({
      ...prev,
      department: focusClass.department ?? "",
      semester: focusClass.semester ?? "",
      section: focusClass.section ?? "",
      teacher_id: "",
      subject_id: "",
      weekday: "",
      search: "",
    }));
  }, [focusClass]);
  const [layout, setLayout] = useState("grid"); // grid (primary weekly college register) | table
  const [msg, setMsg] = useState(null);
  const [editing, setEditing] = useState(null); // null or slot object (id undefined => create)
  const [showHistory, setShowHistory] = useState(false);
  const [showVersions, setShowVersions] = useState(true);
  const [clashReport, setClashReport] = useState(null);
  const [verBusy, setVerBusy] = useState(null);

  const query = useMemo(() => {
    const q = {};
    if (filters.department) q.department = filters.department;
    if (filters.semester) q.semester = filters.semester;
    if (filters.section) q.section = filters.section;
    if (filters.teacher_id) q.teacher_id = filters.teacher_id;
    if (filters.subject_id) q.subject_id = filters.subject_id;
    if (filters.weekday !== "") q.weekday = filters.weekday;
    return q;
  }, [filters.department, filters.semester, filters.section, filters.teacher_id, filters.subject_id, filters.weekday]);

  const slots = useLoad(() => api("/timetable", { query }), [JSON.stringify(query), refresh]);
  const subjects = useLoad(() => api("/subjects"), [refresh]);
  const teachers = useLoad(() => api("/users", { query: { role: "faculty" } }), [refresh]);
  const classes = useLoad(() => api("/timetable/classes"), [refresh]);
  const versions = useLoad(() => api("/timetable/versions"), [refresh]);
  const uploads = useLoad(() => api("/timetable/uploads"), [refresh]);

  const facultyList = useMemo(() => (teachers.data?.items || teachers.data || []).filter((u) => u.is_active !== false), [teachers.data]);
  const subjectList = useMemo(() => subjects.data?.items || subjects.data || [], [subjects.data]);
  const uniqueDepts = useMemo(() => [...new Set((classes.data || []).map((c) => c.department))].sort(), [classes.data]);
  const uniqueSections = useMemo(() => [...new Set((classes.data || []).map((c) => c.section))].sort(), [classes.data]);

  const visibleSlots = useMemo(() => {
    const items = slots.data?.items || [];
    const q = filters.search.trim().toLowerCase();
    if (!q) return items;
    return items.filter((s) =>
      `${s.day_name} ${s.subject_code} ${s.subject_name} ${s.teacher_name || ""} ${s.department} ${s.semester}${s.section} ${s.room || ""} ${s.class_type || s.session_type}`
        .toLowerCase()
        .includes(q)
    );
  }, [slots.data, filters.search]);

  async function runConflictCheck(versionId = null) {
    setMsg(null);
    try {
      const r = await api("/timetable/conflicts", { query: versionId ? { version_id: versionId } : {} });
      setClashReport(r);
      if (r.count === 0) {
        setMsg({ kind: "success", text: "No faculty, room, section, subject, or time clashes found." });
      }
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function activateVer(v) {
    setVerBusy(v.id);
    setMsg(null);
    setClashReport(null);
    try {
      const r = await api(`/timetable/versions/${v.id}/activate`, { method: "POST" });
      setMsg({ kind: "success", text: r.message });
      onChanged();
    } catch (err) {
      if (err.detail?.conflicts) setClashReport({ version_id: v.id, conflicts: err.detail.conflicts, count: err.detail.conflicts.length });
      setMsg({ kind: "error", text: err.message });
    } finally {
      setVerBusy(null);
    }
  }

  async function deactivateVer(v) {
    if (!window.confirm(`Deactivate v${v.version_number} for ${v.department} Sem ${v.semester}-${v.section}? Historical attendance stays safe.`)) return;
    setVerBusy(v.id);
    try {
      const r = await api(`/timetable/versions/${v.id}/deactivate`, { method: "POST" });
      setMsg({ kind: "success", text: r.message });
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setVerBusy(null);
    }
  }

  async function deleteVer(v) {
    if (!window.confirm(`Delete draft/inactive version v${v.version_number} (${v.department} Sem ${v.semester}-${v.section})?`)) return;
    setVerBusy(v.id);
    try {
      const r = await api(`/timetable/versions/${v.id}`, { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setVerBusy(null);
    }
  }

  async function deleteSlot(slot) {
    if (!window.confirm(`Delete ${slot.subject_code} (${slot.day_name} ${fmtTime(slot.start_time)}–${fmtTime(slot.end_time)}) for ${slot.semester}${slot.section}?`)) return;
    try {
      const r = await api(`/timetable/slots/${slot.id}`, { method: "DELETE" });
      setMsg({ kind: "success", text: r.message });
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function deleteFilteredClass() {
    const matching = classes.data?.filter((c) =>
      (!filters.semester || String(c.semester) === String(filters.semester))
      && (!filters.section || c.section === filters.section)
    );
    if (!matching?.length || matching.length !== 1) {
      setMsg({ kind: "warn", text: "Select one specific Semester and Section in the filters above to clear an entire class timetable." });
      return;
    }
    const c = matching[0];
    if (!window.confirm(`Delete all periods of ${c.department} Sem ${c.semester} – ${c.section}? Past attendance sessions stay intact.`)) return;
    try {
      const r = await api("/timetable/class", {
        method: "DELETE",
        query: { department: c.department, semester: c.semester, section: c.section },
      });
      setMsg({ kind: "success", text: r.message });
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  async function saveSlot(e) {
    e.preventDefault();
    try {
      const payload = {
        department: editing.department.trim().toUpperCase(),
        semester: Number(editing.semester),
        section: editing.section.trim().toUpperCase(),
        weekday: Number(editing.weekday),
        start_time: editing.start_time,
        end_time: editing.end_time,
        subject_id: Number(editing.subject_id),
        teacher_id: editing.teacher_id ? Number(editing.teacher_id) : null,
        room: editing.room?.trim() || null,
        class_type: editing.class_type || null,
      };
      if (editing.id) {
        await api(`/timetable/slots/${editing.id}`, { method: "PUT", body: payload });
        setMsg({ kind: "success", text: "Timetable period updated." });
      } else {
        await api("/timetable/slots", { method: "POST", body: payload });
        setMsg({ kind: "success", text: "Timetable period added." });
      }
      setEditing(null);
      onChanged();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }

  function openNewSlot() {
    const firstSubj = subjectList[0];
    setEditing({
      department: firstSubj?.department || "CS",
      semester: Number(filters.semester) || firstSubj?.semester || 5,
      section: filters.section || "A",
      weekday: filters.weekday !== "" ? Number(filters.weekday) : 0,
      start_time: "09:00",
      end_time: "09:55",
      subject_id: firstSubj?.id || "",
      teacher_id: facultyList[0]?.id || "",
      room: "",
      class_type: "theory",
    });
  }

  const isInstitutional = !filters.semester && !filters.section && (classes.data?.length || 0) > 1;
  const activeVerMeta = (slots.data?.active_versions || []).length === 1 ? slots.data.active_versions[0] : null;
  const classGridHeading = activeVerMeta
    ? `${activeVerMeta.department} · Semester ${activeVerMeta.semester} – Section ${activeVerMeta.section}`
    : (isInstitutional ? "Combined Institutional Timetable (All Active Classes)" : "Weekly Timetable Grid");
  const classGridSubheading = activeVerMeta
    ? [
        activeVerMeta.academic_year && `AY ${activeVerMeta.academic_year}`,
        activeVerMeta.default_room && `Room: ${activeVerMeta.default_room}`,
        activeVerMeta.class_teacher && `Class Teacher: ${activeVerMeta.class_teacher}`,
      ].filter(Boolean).join(" · ")
    : "";

  return (
    <>
      <Section
        title="Saved Timetable & Schedule Manager"
        aside={
          <div className="header-actions no-print">
            <button className={"btn small" + (layout === "grid" ? "" : " ghost")} onClick={() => setLayout("grid")}>Weekly grid</button>
            <button className={"btn small" + (layout === "table" ? "" : " ghost")} onClick={() => setLayout("table")}>Structured table</button>
            <button className="btn ghost small" onClick={() => runConflictCheck(null)}>Check institutional clashes</button>
            <button className="btn ghost small" onClick={() => window.print()}>Print</button>
            <button className="btn small" onClick={openNewSlot}>+ Add period</button>
          </div>
        }
      >
        <Notice kind={msg?.kind} onClose={() => setMsg(null)}>{msg?.text}</Notice>

        {clashReport && clashReport.count > 0 && (
          <div className="clash-list">
            <strong style={{ color: "var(--margin-red)" }}>
              {clashReport.count} Scheduling Clash(es) Detected{clashReport.version_id ? ` (Draft/Version #${clashReport.version_id})` : " (Institutional)"}:
            </strong>
            {clashReport.conflicts.map((c, i) => (
              <div key={i} className="clash-card">
                <strong>{c.type?.replace(/_/g, " ")} · {c.day_name || DAYS[c.weekday]} {c.time} · {c.resource}</strong>
                <div>{c.message}</div>
                {c.suggestion && <div className="hint">Suggested resolution: {c.suggestion}</div>}
              </div>
            ))}
          </div>
        )}

        {(classes.data?.length || 0) > 0 && (
          <div className="tt-class-pills no-print">
            <button
              type="button"
              className={"tt-class-pill" + (!filters.department && !filters.semester && !filters.section ? " active" : "")}
              onClick={() => setFilters({ ...filters, department: "", semester: "", section: "" })}
            >
              Institutional (All {classes.data.length} class{classes.data.length === 1 ? "" : "es"})
            </button>
            {classes.data.map((c) => {
              const active = filters.department === c.department
                && String(filters.semester) === String(c.semester)
                && filters.section === c.section;
              return (
                <button
                  key={`${c.department}-${c.semester}-${c.section}`}
                  type="button"
                  className={"tt-class-pill" + (active ? " active" : "")}
                  onClick={() => setFilters({ ...filters, department: c.department, semester: String(c.semester), section: c.section })}
                >
                  {c.department} Sem {c.semester} – {c.section} ({c.periods})
                </button>
              );
            })}
          </div>
        )}

        <div className="filters no-print">
          <Field label="Search">
            <input
              value={filters.search}
              placeholder="Code, subject, faculty, room..."
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
            />
          </Field>
          <Field label="Department">
            <select value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value })}>
              <option value="">All depts</option>
              {uniqueDepts.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </Field>
          <Field label="Semester">
            <select value={filters.semester} onChange={(e) => setFilters({ ...filters, semester: e.target.value })}>
              <option value="">All semesters</option>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>Sem {s}</option>)}
            </select>
          </Field>
          <Field label="Section">
            <select value={filters.section} onChange={(e) => setFilters({ ...filters, section: e.target.value })}>
              <option value="">All sections</option>
              {uniqueSections.map((sec) => <option key={sec} value={sec}>Sec {sec}</option>)}
            </select>
          </Field>
          <Field label="Faculty">
            <select value={filters.teacher_id} onChange={(e) => setFilters({ ...filters, teacher_id: e.target.value })}>
              <option value="">All faculty</option>
              {facultyList.map((f) => <option key={f.id} value={f.id}>{f.full_name}</option>)}
            </select>
          </Field>
          <Field label="Subject">
            <select value={filters.subject_id} onChange={(e) => setFilters({ ...filters, subject_id: e.target.value })}>
              <option value="">All subjects</option>
              {subjectList.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name}</option>)}
            </select>
          </Field>
          <Field label="View (Weekly / Daily)">
            <select value={filters.weekday} onChange={(e) => setFilters({ ...filters, weekday: e.target.value })}>
              <option value="">Weekly (Mon–Sat)</option>
              {DAYS.map((d, i) => <option key={d} value={i}>{d} (Daily)</option>)}
            </select>
          </Field>
        </div>

        <DataState
          loading={slots.loading}
          error={slots.error}
          onRetry={slots.reload}
          empty={!visibleSlots.length}
          emptyText="No active timetable periods match the selected filters. Upload a timetable above or activate a saved draft below."
        >
          {slots.data && layout === "table" && (
            <>
              <p className="muted no-print" style={{ fontSize: ".88rem", marginTop: 0 }}>
                Showing {visibleSlots.length} period(s). Lab & Project sessions are highlighted.
              </p>
              <TimetableTable
                slots={visibleSlots}
                onEdit={(s) => setEditing({ ...s, teacher_id: s.teacher_id || "" })}
                onDelete={deleteSlot}
              />
            </>
          )}

          {slots.data && layout === "grid" && (
            <WeekGrid
              slots={visibleSlots}
              breaks={slots.data.breaks || []}
              timeSlots={slots.data.time_slots || []}
              showClass={isInstitutional || !filters.semester || !filters.section}
              heading={classGridHeading}
              subheading={classGridSubheading}
              onSelectSlot={(s) => setEditing({ ...s, teacher_id: s.teacher_id || "" })}
            />
          )}
        </DataState>

        <div className="form-actions no-print">
          <button className="btn danger ghost small" onClick={deleteFilteredClass}>Clear selected class timetable</button>
          <button className="btn ghost small" onClick={() => setShowVersions((v) => !v)}>
            {showVersions ? "Hide draft & version manager" : `Drafts & versions (${versions.data?.items?.length || 0})`}
          </button>
          <button className="btn ghost small" onClick={() => setShowHistory((h) => !h)}>
            {showHistory ? "Hide upload history" : `Upload history (${uploads.data?.items?.length || 0})`}
          </button>
        </div>

        {showVersions && (
          <div className="no-print" style={{ marginTop: 18 }}>
            <h3 style={{ marginBottom: 8 }}>Timetable Drafts, Active Schedules & Version History</h3>
            <div className="table-wrap" style={{ margin: 0 }}>
              <table>
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Class</th>
                    <th>Academic Year & Room</th>
                    <th>Periods</th>
                    <th>Clashes</th>
                    <th>Status</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {(versions.data?.items || []).map((v) => (
                    <tr key={v.id}>
                      <td className="num">
                        <strong>v{v.version_number}</strong>
                        <span className="sub">{v.file_name || "manual"}</span>
                      </td>
                      <td><strong>{v.department} Sem {v.semester} – {v.section}</strong></td>
                      <td>
                        {v.academic_year || "–"}
                        <span className="sub">{v.default_room || ""}{v.class_teacher ? ` · ${v.class_teacher}` : ""}</span>
                      </td>
                      <td className="num">{v.periods_count}</td>
                      <td>
                        {v.conflicts_count > 0
                          ? <span className="conf-badge conflict">{v.conflicts_count} clash(es)</span>
                          : <span className="conf-badge high">Clean</span>}
                      </td>
                      <td>
                        <span className={"pill " + (v.status === "active" ? "active" : v.status === "draft" ? "pending" : "closed")}>
                          {v.status.toUpperCase()}
                        </span>
                      </td>
                      <td className="actions">
                        <button type="button" className="btn ghost small" disabled={verBusy === v.id} onClick={() => runConflictCheck(v.id)}>
                          Inspect clashes
                        </button>
                        {v.status !== "active" ? (
                          <>
                            <button type="button" className="btn small" disabled={verBusy === v.id} onClick={() => activateVer(v)}>
                              Activate
                            </button>
                            <button type="button" className="btn danger ghost small" disabled={verBusy === v.id} onClick={() => deleteVer(v)}>
                              Delete
                            </button>
                          </>
                        ) : (
                          <button type="button" className="btn danger ghost small" disabled={verBusy === v.id} onClick={() => deactivateVer(v)}>
                            Deactivate
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {!versions.data?.items?.length && (
                    <tr><td colSpan={7} className="muted">No saved drafts or timetable versions yet. Upload a timetable above.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {showHistory && (
          <div className="table-wrap" style={{ marginTop: 14 }}>
            <table>
              <thead><tr><th>File</th><th>Format</th><th>Academic Year</th><th>Classes</th><th>Periods</th><th>Uploaded</th></tr></thead>
              <tbody>
                {(uploads.data?.items || []).map((u) => (
                  <tr key={u.id}>
                    <td>{u.file_name}</td>
                    <td>{u.file_type?.toUpperCase()}</td>
                    <td>{u.academic_year || "–"}</td>
                    <td>{u.classes_summary || "–"}</td>
                    <td className="num">{u.periods_count}</td>
                    <td className="muted">{u.created_at ? new Date(u.created_at).toLocaleString() : "–"}</td>
                  </tr>
                ))}
                {!uploads.data?.items?.length && <tr><td colSpan={6} className="muted">No smart uploads recorded yet.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      {editing && (
        <div className="dialog-backdrop" role="dialog" aria-modal="true">
          <div className="dialog">
            <h2>{editing.id ? "Edit Timetable Period" : "Add Timetable Period"}</h2>
            <form onSubmit={saveSlot}>
              <div className="form-grid">
                <Field label="Department">
                  <input required value={editing.department} onChange={(e) => setEditing({ ...editing, department: e.target.value.toUpperCase() })} />
                </Field>
                <Field label="Semester">
                  <select value={editing.semester} onChange={(e) => setEditing({ ...editing, semester: Number(e.target.value) })}>
                    {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </Field>
                <Field label="Section">
                  <input required maxLength={5} value={editing.section} onChange={(e) => setEditing({ ...editing, section: e.target.value.toUpperCase() })} />
                </Field>
                <Field label="Day">
                  <select value={editing.weekday} onChange={(e) => setEditing({ ...editing, weekday: Number(e.target.value) })}>
                    {DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
                  </select>
                </Field>
                <Field label="Start Time">
                  <input required type="time" value={editing.start_time} onChange={(e) => setEditing({ ...editing, start_time: e.target.value })} />
                </Field>
                <Field label="End Time">
                  <input required type="time" value={editing.end_time} onChange={(e) => setEditing({ ...editing, end_time: e.target.value })} />
                </Field>
                <div className="wide">
                  <Field label="Subject">
                    <select required value={editing.subject_id} onChange={(e) => setEditing({ ...editing, subject_id: Number(e.target.value) })}>
                      {subjectList.map((s) => <option key={s.id} value={s.id}>{s.code} – {s.name} (Sem {s.semester})</option>)}
                    </select>
                  </Field>
                </div>
                <Field label="Faculty">
                  <select value={editing.teacher_id || ""} onChange={(e) => setEditing({ ...editing, teacher_id: e.target.value })}>
                    <option value="">No faculty assigned</option>
                    {facultyList.map((f) => <option key={f.id} value={f.id}>{f.full_name}</option>)}
                  </select>
                </Field>
                <Field label="Room">
                  <input maxLength={30} value={editing.room || ""} onChange={(e) => setEditing({ ...editing, room: e.target.value })} />
                </Field>
                <Field label="Class Type">
                  <select
                    value={editing.class_type || editing.session_type || "theory"}
                    onChange={(e) => setEditing({ ...editing, class_type: e.target.value })}
                  >
                    <option value="theory">Theory</option>
                    <option value="lab">Lab / Practical</option>
                    <option value="project">Project</option>
                  </select>
                </Field>
              </div>
              <div className="form-actions">
                <button className="btn">{editing.id ? "Save changes" : "Add period"}</button>
                {editing.id && (
                  <button
                    type="button"
                    className="btn danger ghost"
                    onClick={() => { const s = editing; setEditing(null); deleteSlot(s); }}
                  >
                    Delete period
                  </button>
                )}
                <button type="button" className="btn ghost" onClick={() => setEditing(null)}>Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
