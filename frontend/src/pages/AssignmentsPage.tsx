import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { assignmentsApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import StatusBadge from "../components/StatusBadge";
import type { AssignmentSummary } from "../types/education";

export default function AssignmentsPage() {
  const user = useAuthStore((s) => s.user);
  const isStaff = user?.role === "teacher" || user?.role === "org_admin";
  const navigate = useNavigate();
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const { data: assignments = [], isLoading } = useQuery<AssignmentSummary[]>({
    queryKey: ["assignments", statusFilter],
    queryFn: async () => (await assignmentsApi.list({ status_filter: statusFilter })).data,
  });

  const filters = isStaff
    ? [
        { id: "all", label: "Active" },
        { id: "published", label: "Open" },
        { id: "due_soon", label: "Due soon" },
        { id: "overdue", label: "Overdue" },
        { id: "completed", label: "Completed" },
        { id: "draft", label: "Drafts" },
        { id: "archived", label: "Archived" },
      ]
    : [
        { id: "all", label: "All" },
        { id: "published", label: "Ready to practise" },
        { id: "due_soon", label: "Due soon" },
        { id: "overdue", label: "Overdue" },
        { id: "completed", label: "Completed" },
      ];

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-7">
        <div>
          <h1 className="page-title">Practice Assignments</h1>
          <p className="page-sub">
            {isStaff
              ? "Publish guided practice pieces with a reference recording and optional deadline."
              : "Listen to your teacher's reference recording, practise, and receive feedback."}
          </p>
        </div>
        {isStaff && user?.organisation_id && (
          <Link to="/assignments/new">
            <button type="button" className="btn-primary">+ New assignment</button>
          </Link>
        )}
      </div>

      {/* Filter pills */}
      <div className="flex flex-wrap gap-2 mb-5">
        {filters.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setStatusFilter(f.id)}
            className={`px-3.5 py-1.5 rounded-full text-[12px] font-medium border transition-colors cursor-pointer ${
              statusFilter === f.id
                ? "bg-accent-bg border-accent text-accent"
                : "bg-[#FFFDF7] border-border-soft text-text-dim hover:text-text-secondary"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => <div key={i} className="card h-20 animate-pulse" />)}
        </div>
      ) : assignments.length === 0 ? (
        <div className="card !p-10 text-center">
          <p className="text-[14px] text-text-primary mb-1">
            {isStaff ? "No practice assignments here yet" : "No practice assignments yet"}
          </p>
          <p className="text-[12px] text-text-dim mb-4 max-w-md mx-auto">
            {isStaff
              ? "Create a practice assignment to share a reference recording and instructions with your class."
              : "Once you join a music class and your teacher publishes a piece, it will appear here."}
          </p>
          {isStaff && user?.organisation_id ? (
            <Link to="/assignments/new">
              <button type="button" className="btn-primary">+ Create first assignment</button>
            </Link>
          ) : !isStaff ? (
            <Link to="/classes">
              <button type="button" className="btn-secondary">Join a music class</button>
            </Link>
          ) : null}
        </div>
      ) : (
        <div className="card">
          {assignments.map((a) => (
            <div
              key={a.id}
              role="button"
              tabIndex={0}
              onClick={() => navigate(`/assignments/${a.id}`)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/assignments/${a.id}`); } }}
              className="history-item !py-3.5"
            >
              <div className="min-w-0">
                <p className="h-title truncate">{a.title}</p>
                <p className="h-meta">
                  {a.class_name || "Selected students"}
                  {a.reference_track_title ? ` · Reference: ${a.reference_track_title}` : ""}
                  {a.due_date ? ` · Due ${new Date(a.due_date).toLocaleDateString()}` : " · No deadline"}
                </p>
              </div>
              {isStaff ? (
                <div className="text-right shrink-0">
                  <p className="text-[12px] text-text-secondary">{a.submitted_count}/{a.targeted_count} recordings</p>
                  {a.pending_review_count > 0 && (
                    <p className="text-[10px] text-accent">{a.pending_review_count} waiting for feedback</p>
                  )}
                </div>
              ) : (
                <div className="text-right shrink-0">
                  <p className="text-[12px] text-accent font-medium">
                    {a.my_score != null ? `${a.my_score}% match` : a.my_submission_status ? "Recorded" : "Practise →"}
                  </p>
                  {a.my_review_status === "reviewed" && (
                    <p className="text-[10px] text-success font-medium">Teacher feedback ready</p>
                  )}
                </div>
              )}
              <StatusBadge status={a.effective_status} audience={isStaff ? "teacher" : "student"} />
            </div>
          ))}
        </div>
      )}
    </motion.div>
  );
}
