import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { assignmentsApi, orgApi, submissionsApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import CopyCodePill from "../components/CopyCodePill";
import SetupChecklist from "../components/SetupChecklist";
import StatusBadge from "../components/StatusBadge";
import TeacherAssessmentOverview from "../components/TeacherAssessmentOverview";
import type { Organisation, SubmissionSummary, TeacherDashboardData } from "../types/education";

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

function formatDue(iso?: string | null): string {
  if (!iso) return "No deadline";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export default function TeacherDashboard() {
  const user = useAuthStore((s) => s.user);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [editingCode, setEditingCode] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [codeError, setCodeError] = useState("");

  const { data, isLoading } = useQuery<TeacherDashboardData>({
    queryKey: ["teacher-dashboard"],
    queryFn: async () => (await assignmentsApi.teacherDashboard()).data,
  });

  const { data: pendingQueue = [] } = useQuery<SubmissionSummary[]>({
    queryKey: ["review-queue", "pending_review"],
    queryFn: async () => (await submissionsApi.reviewQueue("pending_review")).data,
  });

  const { data: org } = useQuery<Organisation | null>({
    queryKey: ["org-current"],
    queryFn: async () => (await orgApi.current()).data,
  });

  const updateCodeMutation = useMutation({
    mutationFn: (code: string) => orgApi.updateCode(code),
    onSuccess: () => {
      setEditingCode(false);
      setCodeError("");
      queryClient.invalidateQueries({ queryKey: ["org-current"] });
    },
    onError: (err: unknown) => {
      setCodeError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Could not update code"
      );
    },
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-10 w-56 bg-bg-card rounded animate-pulse" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => <div key={i} className="metric h-24 animate-pulse" />)}
        </div>
      </div>
    );
  }

  const hasClasses = (data?.assigned_classes_count ?? 0) > 0;
  const hasStudents = (data?.total_students_count ?? 0) > 0;
  const hasAssignments = (data?.active_assignments_count ?? 0) > 0;
  const hasReviews =
    (data?.recently_reviewed.length ?? 0) > 0 || (data?.pending_submissions_count ?? 0) > 0;

  return (
    <motion.div variants={stagger} initial="hidden" animate="show">
      <motion.div variants={fadeIn} className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="page-title">Coach Studio — {user?.name?.split(" ")[0] || "Teacher"}</h1>
          <p className="page-sub">
            {user?.organisation_name
              ? `Guiding practice and feedback in ${user.organisation_name}.`
              : "Overview of your classes, practice assignments, and student feedback."}
          </p>
        </div>
        <div className="flex items-center gap-2.5 flex-wrap">
          <Link to="/reviews">
            <button type="button" className="btn-secondary">
              Review queue{pendingQueue.length > 0 ? ` (${pendingQueue.length})` : ""}
            </button>
          </Link>
          <Link to="/assignments/new">
            <button type="button" className="btn-primary">+ New assignment</button>
          </Link>
        </div>
      </motion.div>

      {/* First-time Teacher Onboarding Checklist (auto-hides once complete or dismissed) */}
      <motion.div variants={fadeIn}>
        <SetupChecklist
          storageKey={`teacher-setup-${user?.id || "anon"}`}
          heading="Getting Started as a Coach"
          subtitle="Follow these steps once to set up your guided practice workflow."
          steps={[
            {
              id: "create-class",
              title: "Create a music class",
              description: "Group students by batch, level, or instrument so you can share practice assignments.",
              done: hasClasses,
              actionLabel: "Go to Classes",
              actionTo: "/classes",
            },
            {
              id: "invite-students",
              title: "Share your class join code with students",
              description: "Students enter the class code (or your studio code below) on their Home or Classes page to join.",
              done: hasStudents,
              actionLabel: hasClasses ? "View class code" : undefined,
              actionTo: hasClasses ? `/classes/${data?.assigned_classes[0]?.id}` : undefined,
            },
            {
              id: "first-assignment",
              title: "Upload a reference track & publish an assignment",
              description: "Musique automatically compares each student recording against your reference track.",
              done: hasAssignments,
              actionLabel: "Create assignment",
              actionTo: "/assignments/new",
            },
            {
              id: "review-submissions",
              title: "Listen & leave timestamped feedback",
              description: "Student practice recordings appear in Reviews where you can pin notes to exact moments.",
              done: hasReviews,
              actionLabel: "Open Reviews",
              actionTo: "/reviews",
            },
          ]}
        />
      </motion.div>

      {/* Visual hierarchy: primary highlight card for pending reviews + compact overview stats */}
      <motion.div variants={fadeIn} className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <div
          onClick={() => navigate("/reviews")}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate("/reviews"); } }}
          className="metric cursor-pointer hover:border-[#D9541E] transition-colors"
          style={pendingQueue.length > 0 ? { borderColor: "#D9541E", background: "rgba(217, 84, 30, 0.12)" } : undefined}
        >
          <p className="metric-label">Waiting for feedback</p>
          <p className="metric-val" style={{ color: pendingQueue.length > 0 ? "#B23A0E" : "#141414" }}>
            {data?.pending_submissions_count ?? 0}
          </p>
          <p className="text-[11px]" style={{ color: pendingQueue.length > 0 ? "#B23A0E" : "#3F7D52" }}>
            {pendingQueue.length > 0 ? "Open review queue →" : "All caught up"}
          </p>
        </div>
        <div className="metric">
          <p className="metric-label">Classes</p>
          <p className="metric-val">{data?.assigned_classes_count ?? 0}</p>
          <p className="text-[11px] text-text-faint">{data?.total_students_count ?? 0} enrolled students</p>
        </div>
        <div className="metric">
          <p className="metric-label">Active assignments</p>
          <p className="metric-val">{data?.active_assignments_count ?? 0}</p>
          <p className="text-[11px] text-text-faint">Published tasks</p>
        </div>
        <div className="metric" style={{ borderColor: "rgba(63, 125, 82, 0.32)" }}>
          <p className="metric-label">Reviewed recently</p>
          <p className="metric-val" style={{ color: "#3F7D52" }}>{data?.recently_reviewed.length ?? 0}</p>
          <p className="text-[11px] text-[#3F7D52]">Latest feedback shared</p>
        </div>
      </motion.div>

      {/* Priority Action Card: Pending Student Submissions */}
      {pendingQueue.length > 0 && (
        <motion.div variants={fadeIn} className="card mb-6" style={{ borderColor: "rgba(217, 84, 30, 0.45)" }}>
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="card-title !mb-0 !text-[#B23A0E]">Ready for Your Feedback ({pendingQueue.length})</p>
              <p className="text-[12px] text-text-dim mt-0.5">
                Listen to student practice recordings and leave timestamped coaching notes.
              </p>
            </div>
            <Link to="/reviews" className="text-[12px] text-[#3F7D52] hover:text-[#141414]">
              View all →
            </Link>
          </div>
          <div>
            {pendingQueue.slice(0, 4).map((sub) => (
              <div
                key={sub.id}
                role="button"
                tabIndex={0}
                onClick={() => navigate(`/reviews/${sub.id}`)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/reviews/${sub.id}`); } }}
                className="history-item"
              >
                <div className="min-w-0">
                  <p className="h-title truncate">
                    {sub.student_name} — {sub.assignment_title}
                  </p>
                  <p className="h-meta">
                    {sub.class_name || "Class"} · Attempt #{sub.attempt_number} ·{" "}
                    {new Date(sub.submitted_at).toLocaleDateString()}
                  </p>
                </div>
                <span className="h-score great">
                  {sub.overall_comparison_score != null ? `${sub.overall_comparison_score}% match` : "--"}
                </span>
                <span className="btn-secondary !py-1 !px-3 !text-[11px]">Review</span>
              </div>
            ))}
          </div>
        </motion.div>
      )}

      {/* Automated Musique Assessment (AI-powered student insights) */}
      <motion.div variants={fadeIn}>
        <TeacherAssessmentOverview assessments={data?.automated_assessments} />
      </motion.div>

      {/* Assigned Classes */}
      <motion.div variants={fadeIn} className="card mb-6">
        <div className="flex items-center justify-between mb-4">
          <p className="card-title !mb-0">Your Classes</p>
          <Link to="/classes" className="text-[12px] text-accent hover:text-accent-hover transition-colors">
            {hasClasses ? "Manage classes →" : "Create a class →"}
          </Link>
        </div>

        {!data || data.assigned_classes.length === 0 ? (
          <div className="py-6 text-center">
            <p className="text-[13px] text-text-secondary mb-1">No classes yet</p>
            <p className="text-[12px] text-text-dim mb-4">
              {user?.organisation_id
                ? "Create your first class to generate a join code and organize your students."
                : "Accept a teacher invitation from an organisation admin to begin."}
            </p>
            {user?.organisation_id && (
              <Link to="/classes">
                <button type="button" className="btn-primary">Create first class</button>
              </Link>
            )}
          </div>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {data.assigned_classes.map((cls) => (
              <div
                key={cls.id}
                role="button"
                tabIndex={0}
                onClick={() => navigate(`/classes/${cls.id}`)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/classes/${cls.id}`); } }}
                className="rounded-2xl p-4 border border-border-soft bg-[#FBF8F1] hover:border-accent hover:bg-[#F3EDE1] transition-colors cursor-pointer flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-1.5">
                    <p className="text-[14px] font-medium text-text-primary truncate">{cls.name}</p>
                    {cls.instrument_focus && <span className="h-badge">{cls.instrument_focus}</span>}
                  </div>
                  <p className="text-[12px] text-text-dim">
                    {cls.student_count} {cls.student_count === 1 ? "student" : "students"} · {cls.assignment_count} practice assignments
                  </p>
                </div>
                <div className="flex items-center justify-between">
                  <CopyCodePill code={cls.join_code} prefix="Code:" size="sm" />
                  <span className="text-[11px] text-accent">Open →</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </motion.div>

      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        {/* Upcoming deadlines */}
        <motion.div variants={fadeIn} className="card">
          <div className="flex items-center justify-between mb-4">
            <p className="card-title !mb-0">Upcoming Deadlines</p>
            <Link to="/assignments" className="text-[11px] text-text-soft hover:text-accent transition-colors">
              All assignments
            </Link>
          </div>
          {!data || data.upcoming_deadlines.length === 0 ? (
            <div className="py-6 text-center">
              <p className="text-[13px] text-text-dim mb-3">No upcoming deadlines</p>
              <Link to="/assignments/new">
                <button type="button" className="btn-secondary !py-1.5 !text-[12px]">Create assignment</button>
              </Link>
            </div>
          ) : (
            <div>
              {data.upcoming_deadlines.map((a) => (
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
                      {a.class_name || "Selected students"} · Due {formatDue(a.due_date)}
                    </p>
                  </div>
                  <span className="text-[12px] text-text-soft shrink-0">
                    {a.submitted_count}/{a.targeted_count}
                  </span>
                  <StatusBadge status={a.effective_status} audience="teacher" />
                </div>
              ))}
            </div>
          )}
        </motion.div>

        {/* Recently reviewed */}
        <motion.div variants={fadeIn} className="card">
          <div className="flex items-center justify-between mb-4">
            <p className="card-title !mb-0">Recently Reviewed</p>
            <Link to="/reviews" className="text-[11px] text-text-soft hover:text-accent transition-colors">
              Review queue
            </Link>
          </div>
          {!data || data.recently_reviewed.length === 0 ? (
            <p className="text-[13px] text-text-dim py-6 text-center">
              Reviewed student recordings will appear here once you publish feedback.
            </p>
          ) : (
            <div>
              {data.recently_reviewed.map((s) => (
                <div
                  key={s.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => navigate(`/reviews/${s.id}`)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/reviews/${s.id}`); } }}
                  className="history-item"
                >
                  <div className="min-w-0">
                    <p className="h-title truncate">{s.student_name} — {s.assignment_title}</p>
                    <p className="h-meta truncate">
                      {s.teacher_overall_feedback || `${s.comments_count} timestamped notes`}
                    </p>
                  </div>
                  <span className="h-score great">
                    {s.overall_comparison_score != null ? `${s.overall_comparison_score}%` : "--"}
                  </span>
                  <StatusBadge status={s.review_status} audience="teacher" />
                </div>
              ))}
            </div>
          )}
        </motion.div>
      </div>

      {/* Studio Join Code (compact footer utility card) */}
      {org && (
        <motion.div variants={fadeIn} className="card">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="card-title !mb-1">Studio Join Code</p>
              <p className="text-[12px] text-text-dim">
                Share this code with students to join <span className="text-text-secondary">{org.name}</span> directly.
              </p>
            </div>
            {editingCode ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (newCode.trim()) updateCodeMutation.mutate(newCode.trim());
                }}
                className="flex items-center gap-2 flex-wrap"
              >
                <input
                  type="text"
                  aria-label="Custom studio join code"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value.toUpperCase())}
                  placeholder="CUSTOM-CODE"
                  className="input-field !w-44 uppercase font-mono"
                />
                <button type="submit" disabled={updateCodeMutation.isPending} className="btn-primary !py-2">
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setEditingCode(false);
                    setCodeError("");
                  }}
                  className="btn-secondary !py-2"
                >
                  Cancel
                </button>
              </form>
            ) : (
              <div className="flex items-center gap-2.5 flex-wrap">
                <CopyCodePill code={org.join_code} />
                <button
                  type="button"
                  onClick={() => {
                    setNewCode(org.join_code);
                    setEditingCode(true);
                    setCodeError("");
                  }}
                  className="btn-secondary !py-1.5"
                >
                  Change code
                </button>
              </div>
            )}
          </div>
          {codeError && <p className="text-[12px] text-error mt-2">{codeError}</p>}
        </motion.div>
      )}
    </motion.div>
  );
}
