import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { orgApi, classesApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import type { OrgStats, Organisation, PracticeClass } from "../types/education";

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

export default function OrgAdminDashboard() {
  const user = useAuthStore((s) => s.user);

  const { data: org } = useQuery<Organisation | null>({
    queryKey: ["org-current"],
    queryFn: async () => (await orgApi.current()).data,
  });

  const { data: stats } = useQuery<OrgStats>({
    queryKey: ["org-stats"],
    queryFn: async () => (await orgApi.stats()).data,
    enabled: !!org,
  });

  const { data: classes = [] } = useQuery<PracticeClass[]>({
    queryKey: ["classes"],
    queryFn: async () => (await classesApi.list()).data,
    enabled: !!org,
  });

  return (
    <motion.div variants={stagger} initial="hidden" animate="show">
      <motion.div variants={fadeIn} className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-7">
        <div>
          <h1 className="page-title">{org?.name || user?.organisation_name || "Organisation Dashboard"}</h1>
          <p className="page-sub">Manage teachers, student batches, class assignments, and studio settings.</p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/org/teachers"><button className="btn-secondary">Invite teacher</button></Link>
          <Link to="/classes"><button className="btn-primary">Manage classes</button></Link>
        </div>
      </motion.div>

      <motion.div variants={fadeIn} className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-7">
        <div className="metric">
          <p className="metric-label">Teachers</p>
          <p className="metric-val">{stats?.teachers_count ?? 0}</p>
          <p className="metric-delta neutral">Active coaches</p>
        </div>
        <div className="metric">
          <p className="metric-label">Students</p>
          <p className="metric-val">{stats?.students_count ?? 0}</p>
          <p className="metric-delta neutral">Enrolled learners</p>
        </div>
        <div className="metric">
          <p className="metric-label">Classes</p>
          <p className="metric-val gold">{stats?.classes_count ?? 0}</p>
          <p className="metric-delta neutral">Active groups</p>
        </div>
        <div className="metric">
          <p className="metric-label">Submissions</p>
          <p className="metric-val">{stats?.total_submissions_count ?? 0}</p>
          <p className="metric-delta neutral">{stats?.pending_reviews_count ?? 0} pending review</p>
        </div>
      </motion.div>

      {org && (
        <motion.div variants={fadeIn} className="card mb-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="card-title !mb-1">Organisation Join Code</p>
            <p className="text-[12px] text-text-dim">
              Share this code with students to join your studio, or create targeted invitations on the Teachers &amp; Students pages.
            </p>
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            <span className="font-mono text-[15px] font-semibold text-accent px-4 py-1.5 rounded-full bg-[#F3EDE1] border border-border-soft">
              {org.join_code}
            </span>
            <Link to="/org/settings">
              <button className="btn-secondary">Settings</button>
            </Link>
          </div>
        </motion.div>
      )}

      <motion.div variants={fadeIn} className="card">
        <div className="flex items-center justify-between mb-4">
          <p className="card-title !mb-0">Classes &amp; Batches</p>
          <Link to="/classes" className="text-[12px] font-medium text-accent hover:text-accent-hover">
            View all →
          </Link>
        </div>
        {classes.length === 0 ? (
          <div className="py-8 text-center">
            <p className="text-[13px] text-text-dim mb-3">No classes created yet</p>
            <Link to="/classes"><button className="btn-primary">Create first class</button></Link>
          </div>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {classes.slice(0, 6).map((c) => (
              <Link
                key={c.id}
                to={`/classes/${c.id}`}
                className="rounded-2xl p-4 border border-border-soft bg-[#FBF8F1] hover:border-accent hover:bg-[#F3EDE1] transition-colors block"
              >
                <p className="text-[14px] font-medium text-text-primary truncate">{c.name}</p>
                <p className="text-[12px] text-text-dim mt-1">
                  {c.teacher_count} teachers · {c.student_count} students
                </p>
                <p className="text-[11px] text-text-faint mt-2 font-mono">Code: {c.join_code}</p>
              </Link>
            ))}
          </div>
        )}
      </motion.div>
    </motion.div>
  );
}
