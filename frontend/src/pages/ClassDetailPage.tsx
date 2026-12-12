import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import { classesApi, orgApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import ConfirmButton from "../components/ConfirmButton";
import CopyCodePill from "../components/CopyCodePill";
import StatusBadge from "../components/StatusBadge";
import type { OrgMember, PracticeClassDetail, StudentClassHistory } from "../types/education";

export default function ClassDetailPage() {
  const { classId } = useParams<{ classId: string }>();
  const user = useAuthStore((s) => s.user);
  const isStaff = user?.role === "teacher" || user?.role === "org_admin";
  const isOrgAdmin = user?.role === "org_admin";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [studentEmail, setStudentEmail] = useState("");
  const [teacherIdToAssign, setTeacherIdToAssign] = useState("");
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const [errMsg, setErrMsg] = useState("");

  const { data: cls, isLoading } = useQuery<PracticeClassDetail>({
    queryKey: ["class-detail", classId],
    queryFn: async () => (await classesApi.detail(classId!)).data,
    enabled: !!classId,
  });

  const { data: orgTeachers = [] } = useQuery<OrgMember[]>({
    queryKey: ["org-members", "teacher"],
    queryFn: async () => (await orgApi.members("teacher")).data,
    enabled: isOrgAdmin,
  });

  const { data: studentHistory } = useQuery<StudentClassHistory>({
    queryKey: ["student-class-history", classId, selectedStudentId],
    queryFn: async () => (await classesApi.studentHistory(classId!, selectedStudentId!)).data,
    enabled: !!classId && !!selectedStudentId && isStaff,
  });

  const addStudentMutation = useMutation({
    mutationFn: () => classesApi.addStudent(classId!, { email: studentEmail.trim() }),
    onSuccess: () => {
      setStudentEmail("");
      setErrMsg("");
      setMsg("Student added to class.");
      queryClient.invalidateQueries({ queryKey: ["class-detail", classId] });
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
    onError: (err: unknown) => {
      setMsg("");
      setErrMsg((err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Could not add student");
    },
  });

  const removeStudentMutation = useMutation({
    mutationFn: (sid: string) => classesApi.removeStudent(classId!, sid),
    onSuccess: () => {
      setSelectedStudentId(null);
      setMsg("Student removed from this class.");
      queryClient.invalidateQueries({ queryKey: ["class-detail", classId] });
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
  });

  const assignTeacherMutation = useMutation({
    mutationFn: () => classesApi.assignTeacher(classId!, { teacher_id: teacherIdToAssign }),
    onSuccess: () => {
      setTeacherIdToAssign("");
      queryClient.invalidateQueries({ queryKey: ["class-detail", classId] });
    },
  });

  const leaveClassMutation = useMutation({
    mutationFn: () => classesApi.leave(classId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
      navigate("/classes");
    },
  });

  if (isLoading || !cls) {
    return <div className="card h-56 animate-pulse" />;
  }

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <Link to="/classes" className="text-[11px] text-text-muted hover:text-accent uppercase tracking-wider inline-block mb-3">
        ← Back to classes
      </Link>

      {/* Class Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="page-title !mb-0">{cls.name}</h1>
            {cls.instrument_focus && <span className="h-badge">{cls.instrument_focus}</span>}
          </div>
          <p className="page-sub mt-1">
            {cls.description || "Music practice group for guided assignments and feedback."}
          </p>
        </div>
        <div className="flex items-center gap-2.5 flex-wrap shrink-0">
          {isStaff ? (
            <Link to={`/assignments/new?classId=${cls.id}`}>
              <button type="button" className="btn-primary">+ New assignment</button>
            </Link>
          ) : (
            <ConfirmButton
              label="Leave this class"
              confirmLabel="Confirm leave class"
              onConfirm={() => leaveClassMutation.mutate()}
              className="btn-secondary hover:!text-error hover:!border-error"
            />
          )}
        </div>
      </div>

      {/* How students join banner (for teachers & admins) */}
      {isStaff && (
        <div className="card mb-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="card-title !mb-1">How Students Join This Class</p>
            <p className="text-[12px] text-text-dim">
              Share this class code with your students. They can enter it on their Home or Classes page to join immediately.
            </p>
          </div>
          <CopyCodePill code={cls.join_code} prefix="Class code:" />
        </div>
      )}

      {!isStaff && (
        <p className="text-[12px] text-text-dim mb-5">
          Leaving this class removes you from this group only; your personal recordings and other classes remain untouched.
        </p>
      )}

      {msg && <p className="text-[12px] text-accent mb-4">{msg}</p>}
      {errMsg && <p className="text-[12px] text-error mb-4">{errMsg}</p>}

      {/* Instructors */}
      <div className="card mb-5">
        <div className="flex items-center justify-between flex-wrap gap-3 mb-3">
          <p className="card-title !mb-0">Instructors</p>
          {isOrgAdmin && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (teacherIdToAssign) assignTeacherMutation.mutate();
              }}
              className="flex items-center gap-2"
            >
              <select
                aria-label="Select teacher to assign"
                value={teacherIdToAssign}
                onChange={(e) => setTeacherIdToAssign(e.target.value)}
                className="input-field !w-52 !py-1.5"
              >
                <option value="">Assign teacher…</option>
                {orgTeachers.map((t) => (
                  <option key={t.user_id} value={t.user_id}>{t.name}</option>
                ))}
              </select>
              <button type="submit" disabled={!teacherIdToAssign} className="btn-secondary !py-1.5">
                Assign
              </button>
            </form>
          )}
        </div>
        {cls.teachers.length === 0 ? (
          <p className="text-[13px] text-text-dim">No instructors assigned yet.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {cls.teachers.map((t) => (
              <div key={t.id} className="px-3.5 py-1.5 rounded-full border border-border-soft bg-[#F3EDE1] text-[12px] text-text-secondary">
                {t.name} <span className="text-text-faint">({t.email})</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Practice Assignments */}
      <div className="card mb-5">
        <div className="flex items-center justify-between mb-3">
          <p className="card-title !mb-0">Practice Assignments</p>
          {isStaff && (
            <Link to={`/assignments/new?classId=${cls.id}`} className="text-[11px] font-medium text-accent hover:text-accent-hover">
              + Add assignment
            </Link>
          )}
        </div>
        {cls.assignments.length === 0 ? (
          <div className="py-6 text-center">
            <p className="text-[13px] text-text-dim mb-3">No practice assignments published in this class yet.</p>
            {isStaff && (
              <Link to={`/assignments/new?classId=${cls.id}`}>
                <button type="button" className="btn-secondary !py-1.5 !text-[12px]">Create first assignment</button>
              </Link>
            )}
          </div>
        ) : (
          <div>
            {cls.assignments.map((a) => (
              <div
                key={a.id}
                role="button"
                tabIndex={0}
                onClick={() => navigate(`/assignments/${a.id}`)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/assignments/${a.id}`); } }}
                className="history-item"
              >
                <div className="min-w-0">
                  <p className="h-title truncate">{a.title}</p>
                  <p className="h-meta">
                    {a.reference_track_title ? `Reference: ${a.reference_track_title} · ` : ""}
                    {a.due_date ? `Due ${new Date(a.due_date).toLocaleDateString()}` : "No deadline"}
                  </p>
                </div>
                {isStaff ? (
                  <span className="text-[12px] text-text-soft">{a.submitted_count}/{a.targeted_count} recordings</span>
                ) : (
                  <span className="text-[12px] text-accent">{a.my_score != null ? `${a.my_score}%` : "Practise →"}</span>
                )}
                <StatusBadge status={a.effective_status} audience={isStaff ? "teacher" : "student"} />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Students Roster & Contextual Student Progress (shown only when a student is selected) */}
      {isStaff && (
        <div className={`grid gap-4 ${selectedStudentId ? "lg:grid-cols-2" : "grid-cols-1"}`}>
          <div className="card">
            <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
              <div>
                <p className="card-title !mb-0">Student Roster ({cls.students.length})</p>
                <p className="text-[11px] text-text-dim mt-0.5">
                  Add an existing Musique student by email, or share join code <span className="font-mono text-accent">{cls.join_code}</span>.
                </p>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (studentEmail.trim()) addStudentMutation.mutate();
              }}
              className="flex gap-2 mb-4"
            >
              <input
                type="email"
                aria-label="Student email address"
                value={studentEmail}
                onChange={(e) => setStudentEmail(e.target.value)}
                placeholder="student@example.com"
                className="input-field"
              />
              <button type="submit" disabled={addStudentMutation.isPending || !studentEmail.trim()} className="btn-secondary whitespace-nowrap">
                {addStudentMutation.isPending ? "Adding…" : "Add student"}
              </button>
            </form>

            {cls.students.length === 0 ? (
              <div className="py-8 text-center rounded-2xl border border-border-soft bg-[#F3EDE1] px-4">
                <p className="text-[13px] text-text-secondary mb-1">No students enrolled yet</p>
                <p className="text-[12px] text-text-dim">
                  Share join code <span className="text-accent font-mono">{cls.join_code}</span> with your students, or add a student with their Musique email above.
                </p>
              </div>
            ) : (
              <div>
                {cls.students.map((s) => {
                  const isSelected = selectedStudentId === s.id;
                  return (
                    <div
                      key={s.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedStudentId(isSelected ? null : s.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedStudentId(isSelected ? null : s.id);
                        }
                      }}
                      className={`history-item px-2.5 rounded-xl ${isSelected ? "bg-[#F3EDE1]" : "hover:bg-bg-card-hover"}`}
                    >
                      <div className="min-w-0">
                        <p className="h-title truncate">{s.name}</p>
                        <p className="h-meta">
                          {s.completed_assignments} completed · {s.submissions_count} recordings ·{" "}
                          <span className="text-accent">{isSelected ? "Viewing progress" : "Click for progress"}</span>
                        </p>
                      </div>
                      <span className="h-score great">
                        {s.avg_score != null ? `${Math.round(s.avg_score)}%` : "--"}
                      </span>
                      <ConfirmButton
                        label="Remove"
                        confirmLabel="Remove?"
                        onConfirm={() => removeStudentMutation.mutate(s.id)}
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {selectedStudentId && (
            <div className="card">
              <div className="flex items-center justify-between mb-3">
                <p className="card-title !mb-0">Student Progress</p>
                <button
                  type="button"
                  onClick={() => setSelectedStudentId(null)}
                  className="text-[11px] text-text-soft hover:text-text-primary cursor-pointer"
                >
                  Close ✕
                </button>
              </div>

              {!studentHistory ? (
                <div className="h-32 animate-pulse bg-[#F3EDE1] rounded-2xl" />
              ) : (
                <div className="space-y-4">
                  <div>
                    <p className="text-[15px] font-medium text-text-primary">{studentHistory.student.name}</p>
                    <p className="text-[12px] text-text-dim">{studentHistory.student.email}</p>
                  </div>
                  <div className="grid grid-cols-3 gap-2.5">
                    <div className="metric !p-3">
                      <p className="metric-label">Completed</p>
                      <p className="metric-val !text-[18px]">{studentHistory.completed_count}/{studentHistory.total_assigned}</p>
                    </div>
                    <div className="metric !p-3">
                      <p className="metric-label">Remaining</p>
                      <p className="metric-val !text-[18px]">{studentHistory.pending_count}</p>
                    </div>
                    <div className="metric !p-3">
                      <p className="metric-label">Avg Match</p>
                      <p className="metric-val gold !text-[18px]">
                        {studentHistory.avg_comparison_score != null ? `${Math.round(studentHistory.avg_comparison_score)}%` : "--"}
                      </p>
                    </div>
                  </div>
                  {studentHistory.submissions.length === 0 ? (
                    <p className="text-[12px] text-text-dim py-4 text-center">
                      This student hasn&apos;t submitted a practice recording in this class yet.
                    </p>
                  ) : (
                    <div className="space-y-1">
                      {studentHistory.submissions.map((sub) => (
                        <div
                          key={sub.id}
                          role="button"
                          tabIndex={0}
                          onClick={() => navigate(`/reviews/${sub.id}`)}
                          onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/reviews/${sub.id}`); } }}
                          className="history-item"
                        >
                          <div className="min-w-0">
                            <p className="h-title truncate">{sub.assignment_title}</p>
                            <p className="h-meta">Attempt #{sub.attempt_number}</p>
                          </div>
                          <span className="h-score great">
                            {sub.overall_comparison_score != null ? `${sub.overall_comparison_score}%` : "--"}
                          </span>
                          <StatusBadge status={sub.review_status} audience="teacher" />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </motion.div>
  );
}
