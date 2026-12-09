import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { assignmentsApi, authApi, orgApi, userApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import SetupChecklist from "../components/SetupChecklist";
import StatusBadge from "../components/StatusBadge";
import StudentLatestAssessmentCard from "../components/StudentLatestAssessmentCard";
import type { StudentDashboardData } from "../types/education";

interface HistoryItem {
  id: string;
  created_at: string;
  overall_score: number;
  pitch_score: number;
  rhythm_score: number;
  duration_seconds: number;
  file_name: string;
}

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

function getGreeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

function formatDue(iso?: string | null): string {
  if (!iso) return "No deadline";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export default function StudentDashboard() {
  const { user, setUser } = useAuthStore();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [joinCode, setJoinCode] = useState("");
  const [joinError, setJoinError] = useState("");

  const { data: dash, isLoading: dashLoading } = useQuery<StudentDashboardData>({
    queryKey: ["student-dashboard"],
    queryFn: async () => (await assignmentsApi.studentDashboard()).data,
  });

  const { data: history = [] } = useQuery<HistoryItem[]>({
    queryKey: ["history"],
    queryFn: async () => (await userApi.history()).data,
  });

  const joinMutation = useMutation({
    mutationFn: (code: string) => orgApi.join(code),
    onSuccess: async () => {
      setJoinCode("");
      setJoinError("");
      const meRes = await authApi.me();
      setUser(meRes.data);
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Invalid class or studio code. Check with your teacher and try again.";
      setJoinError(msg);
    },
  });

  const scored = history.filter((h) => h.overall_score != null);
  const bestScore = scored.length > 0 ? Math.max(...scored.map((s) => s.overall_score)) : null;

  const hasJoinedClass = (dash?.classes_count ?? 0) > 0;
  const hasCompletedAssignment = (dash?.completed_assignments_count ?? 0) > 0;
  const hasTeacherFeedback = (dash?.recent_feedback.length ?? 0) > 0;

  return (
    <motion.div variants={stagger} initial="hidden" animate="show">
      <motion.div variants={fadeIn} className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="page-title">
            {getGreeting()}, {user?.name?.split(" ")[0] || "there"}
          </h1>
          <p className="page-sub">
            Your guided practice assignments and personal vocal studio.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/upload?mode=record">
            <button type="button" className="btn-secondary">Record solo</button>
          </Link>
          <Link to="/upload">
            <button type="button" className="btn-primary">Free practice</button>
          </Link>
        </div>
      </motion.div>

      {/* First-time Student Onboarding Checklist */}
      <motion.div variants={fadeIn}>
        <SetupChecklist
          storageKey={`student-setup-${user?.id || "anon"}`}
          heading="How Guided Practice Works"
          subtitle="You can practise solo anytime, or join a teacher's class for guided feedback."
          steps={[
            {
              id: "join-class",
              title: "Join a music class with your teacher's code",
              description: "Ask your teacher for their class code (e.g. CLS-XXXXXX) and enter it below or on Classes.",
              done: hasJoinedClass,
              actionLabel: "Go to Classes",
              actionTo: "/classes",
            },
            {
              id: "submit-practice",
              title: "Listen to the reference & record your practice",
              description: "Open an assignment, listen to your teacher's recording, then record or upload your own take.",
              done: hasCompletedAssignment,
              actionLabel: "View assignments",
              actionTo: "/assignments",
            },
            {
              id: "review-feedback",
              title: "Compare automated scores & teacher feedback",
              description: "Musique scores your pitch and rhythm immediately; your teacher then adds personal timestamped notes.",
              done: hasTeacherFeedback,
            },
          ]}
        />
      </motion.div>

      {/* Metrics */}
      <motion.div variants={fadeIn} className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <div
          role="button"
          tabIndex={0}
          onClick={() => navigate("/assignments")}
          onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate("/assignments"); } }}
          className="metric cursor-pointer hover:border-[#D9541E] transition-colors"
          style={(dash?.pending_submissions_count ?? 0) > 0 ? { borderColor: "#D9541E", background: "rgba(217, 84, 30, 0.12)" } : undefined}
        >
          <p className="metric-label">To practise</p>
          <p className="metric-val" style={{ color: (dash?.pending_submissions_count ?? 0) > 0 ? "#B23A0E" : "#141414" }}>
            {dash?.pending_submissions_count ?? 0}
          </p>
          <p className="text-[11px]" style={{ color: (dash?.pending_submissions_count ?? 0) > 0 ? "#B23A0E" : "#3F7D52" }}>
            Pending assignments
          </p>
        </div>
        <div className="metric" style={{ borderColor: "rgba(63, 125, 82, 0.32)" }}>
          <p className="metric-label">Completed</p>
          <p className="metric-val" style={{ color: "#3F7D52" }}>{dash?.completed_assignments_count ?? 0}</p>
          <p className="text-[11px] text-text-faint">of {dash?.assigned_tasks_count ?? 0} assigned</p>
        </div>
        <div className="metric">
          <p className="metric-label">Classes</p>
          <p className="metric-val">{dash?.classes_count ?? 0}</p>
          <p className="text-[11px] text-text-faint">Active enrolments</p>
        </div>
        <div className="metric">
          <p className="metric-label">Personal best</p>
          <p className="metric-val" style={{ color: bestScore != null ? "#3F7D52" : "#141414" }}>
            {bestScore != null ? `${Math.round(bestScore)}%` : "--"}
          </p>
          <p className="text-[11px] text-text-faint">{scored.length} total recordings</p>
        </div>
      </motion.div>

      {/* Join a music class banner when student has no classes yet */}
      {!dashLoading && dash && !hasJoinedClass && (
        <motion.div variants={fadeIn} className="card mb-6">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <p className="card-title !mb-1">Join a Music Class</p>
              <p className="text-[13px] text-text-dim">
                Enter your teacher&apos;s class or studio code to receive practice assignments. Your personal recordings always stay yours.
              </p>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (joinCode.trim()) joinMutation.mutate(joinCode.trim());
              }}
              className="flex items-center gap-2 shrink-0"
            >
              <input
                type="text"
                aria-label="Class or studio join code"
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value)}
                placeholder="CLS-XXXXXX"
                className="input-field !w-44 uppercase font-mono"
              />
              <button type="submit" disabled={joinMutation.isPending || !joinCode.trim()} className="btn-primary whitespace-nowrap">
                {joinMutation.isPending ? "Joining…" : "Join class"}
              </button>
            </form>
          </div>
          {joinError && <p className="text-[12px] text-error mt-2">{joinError}</p>}
        </motion.div>
      )}

      {/* Automated Musique Assessment */}
      <motion.div variants={fadeIn}>
        <StudentLatestAssessmentCard assessment={dash?.latest_assessment} loading={dashLoading} />
      </motion.div>

      {/* Practice Assignments + Recent Teacher Feedback */}
      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        <motion.div variants={fadeIn} className="card">
          <div className="flex items-center justify-between mb-4">
            <p className="card-title !mb-0">Practice Assignments</p>
            <Link to="/assignments" className="text-[11px] text-accent hover:text-accent-hover">
              View all →
            </Link>
          </div>
          {!dash || dash.upcoming_tasks.length === 0 ? (
            <div className="py-8 text-center">
              <p className="text-[13px] text-text-secondary mb-1">No pending practice assignments</p>
              <p className="text-[12px] text-text-dim mb-4">
                {hasJoinedClass
                  ? "You're caught up! Practise solo anytime or replay a completed recording."
                  : "Join a class above to receive assignments, or start a free solo session."}
              </p>
              <Link to="/upload">
                <button type="button" className="btn-secondary !py-1.5 !text-[12px]">Start free practice</button>
              </Link>
            </div>
          ) : (
            <div>
              {dash.upcoming_tasks.map((task) => (
                <div
                  key={task.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => navigate(`/assignments/${task.id}`)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/assignments/${task.id}`); } }}
                  className="history-item"
                >
                  <div className="min-w-0">
                    <p className="h-title truncate">{task.title}</p>
                    <p className="h-meta">
                      {task.class_name || "Assignment"} · {formatDue(task.due_date)}
                    </p>
                  </div>
                  <span className="text-[12px] text-accent font-medium shrink-0">
                    {task.my_score != null ? `${task.my_score}%` : "Practise →"}
                  </span>
                  <StatusBadge status={task.effective_status} audience="student" />
                </div>
              ))}
            </div>
          )}
        </motion.div>

        <motion.div variants={fadeIn} className="card">
          <div className="flex items-center justify-between mb-4">
            <p className="card-title !mb-0">Teacher Feedback</p>
            <Link to="/assignments" className="text-[11px] text-text-soft hover:text-accent">
              Assignments
            </Link>
          </div>
          {!dash || dash.recent_feedback.length === 0 ? (
            <div className="py-8 text-center">
              <p className="text-[13px] text-text-secondary mb-1">No teacher feedback yet</p>
              <p className="text-[12px] text-text-dim">
                When your teacher reviews one of your practice recordings, their notes and timestamps appear here.
              </p>
            </div>
          ) : (
            <div>
              {dash.recent_feedback.map((sub) => (
                <div
                  key={sub.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => navigate(`/submissions/${sub.id}`)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/submissions/${sub.id}`); } }}
                  className="history-item"
                >
                  <div className="min-w-0">
                    <p className="h-title truncate">{sub.assignment_title}</p>
                    <p className="h-meta truncate">
                      {sub.teacher_overall_feedback || `${sub.comments_count} timestamped notes`}
                    </p>
                  </div>
                  <span className="h-score great">
                    {sub.overall_comparison_score != null ? `${sub.overall_comparison_score}%` : "--"}
                  </span>
                  <StatusBadge status={sub.review_status} audience="student" />
                </div>
              ))}
            </div>
          )}
        </motion.div>
      </div>

      {/* Personal practice history */}
      <motion.div variants={fadeIn} className="card">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="card-title !mb-0">Personal Practice History</p>
            <p className="text-[11px] text-text-dim mt-0.5">
              All of your solo and assignment recordings remain permanently in your account.
            </p>
          </div>
          <div className="flex items-center gap-4 shrink-0">
            <Link to="/progress" className="text-[11px] text-text-soft hover:text-accent">
              Progress trends
            </Link>
            <Link to="/recordings" className="text-[11px] text-accent hover:text-accent-hover">
              My Recordings →
            </Link>
          </div>
        </div>
        {scored.length === 0 ? (
          <div className="py-8 text-center">
            <p className="text-[13px] text-text-dim mb-3">No recordings analysed yet</p>
            <Link to="/upload">
              <button type="button" className="btn-primary">Start first session</button>
            </Link>
          </div>
        ) : (
          <div>
            {scored.slice(0, 5).map((item) => (
              <div
                key={item.id}
                role="button"
                tabIndex={0}
                onClick={() => navigate(`/results/${item.id}`)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/results/${item.id}`); } }}
                className="history-item"
              >
                <div className="min-w-0">
                  <p className="h-title truncate">{item.file_name}</p>
                  <p className="h-meta">
                    {new Date(item.created_at).toLocaleDateString("en-US", { month: "short", day: "numeric" })} · Pitch {Math.round(item.pitch_score || 0)}% · Rhythm {Math.round(item.rhythm_score || 0)}%
                  </p>
                </div>
                <span className="h-score great">{Math.round(item.overall_score)}%</span>
                <span className="h-badge">Automated report</span>
              </div>
            ))}
          </div>
        )}
      </motion.div>
    </motion.div>
  );
}
