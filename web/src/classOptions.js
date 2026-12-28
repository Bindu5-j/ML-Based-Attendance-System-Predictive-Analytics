// Which subject + section combinations the logged-in user can pick in forms.
//  - admin:   any section that has students in the subject's department and semester
//  - teacher: only the sections assigned to them for that subject
import { api } from "./api";
import { useAuth } from "./auth";
import { useLoad } from "./ui";

export function useClassOptions() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const subjects = useLoad(() => api("/subjects"));
  const source = useLoad(() => (isAdmin ? api("/classes") : api("/assignments/mine")), [isAdmin]);

  function sectionsFor(subject) {
    if (!subject || !source.data) return [];
    if (isAdmin) {
      return source.data
        .filter((c) => c.department === subject.department && c.semester === subject.semester)
        .map((c) => ({ section: c.section, students: c.students }));
    }
    return source.data
      .filter((a) => a.subject_id === subject.id)
      .map((a) => ({ section: a.section, students: a.students }));
  }

  return {
    isAdmin,
    subjects,
    loading: subjects.loading || source.loading,
    error: subjects.error || source.error,
    sectionsFor,
  };
}
