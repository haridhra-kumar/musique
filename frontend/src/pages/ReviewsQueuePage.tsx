import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { submissionsApi } from "../lib/api";
import StatusBadge from "../components/StatusBadge";
import type { SubmissionSummary } from "../types/education";

export default function ReviewsQueuePage() {
  const navigate = useNavigate();
  const [filterBy, setFilterBy] = useState<string>("pending_review");

  const { data: submissions = [], isLoading } = useQuery<SubmissionSummary[]>({
    queryKey: ["review-queue", filterBy],
    queryFn: async () =>
      (await submissionsApi.reviewQueue(filterBy === "all" ? undefined : filterBy)).data,
  });

  const tabs = [
    { id: "pending_review", label: "Waiting for feedback" },
    { id: "reviewed", label: "Feedback shared" },
    { id: "overdue", label: "Submitted late" },
    { id: "all", label: "All recordings" },
  ];

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="mb-7">
        <h1 className="page-title">Student Reviews</h1>
        <p className="page-sub">
          Listen to student practice recordings, check automated comparisons against your reference track, and leave timestamped coaching notes.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 mb-5">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilterBy(tab.id)}
            className={`px-3.5 py-1.5 rounded-full text-[12px] font-medium border transition-colors cursor-pointer ${
              filterBy === tab.id
                ? "bg-accent-bg border-accent text-accent"
                : "bg-[#FFFDF7] border-border-soft text-text-dim hover:text-text-secondary"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => <div key={i} className="card h-20 animate-pulse" />)}
        </div>
      ) : submissions.length === 0 ? (
        <div className="card !p-10 text-center">
          <p className="text-[14px] text-text-primary mb-1">
            {filterBy === "pending_review" ? "All caught up!" : "No practice recordings here"}
          </p>
          <p className="text-[12px] text-text-dim mb-4">
            {filterBy === "pending_review"
              ? "There are no student recordings waiting for your feedback right now."
              : "Switch tabs above or publish a practice assignment to collect student recordings."}
          </p>
          <Link to="/assignments">
            <button type="button" className="btn-secondary">View practice assignments</button>
          </Link>
        </div>
      ) : (
        <div className="card">
          {submissions.map((sub) => (
            <div
              key={sub.id}
              role="button"
              tabIndex={0}
              onClick={() => navigate(`/reviews/${sub.id}`)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/reviews/${sub.id}`); } }}
              className="history-item !py-3.5"
            >
              <div className="min-w-0">
                <p className="h-title truncate">
                  {sub.student_name} — {sub.assignment_title}
                </p>
                <p className="h-meta">
                  {sub.class_name || "Class"} · Attempt #{sub.attempt_number} ·{" "}
                  {new Date(sub.submitted_at).toLocaleString()}
                  {sub.comments_count > 0 ? ` · ${sub.comments_count} timestamp note(s)` : ""}
                </p>
              </div>
              <div className="flex items-center gap-2.5 shrink-0">
                <span className="h-score great">
                  {sub.overall_comparison_score != null ? `${sub.overall_comparison_score}%` : "--"}
                </span>
                <StatusBadge
                  status={sub.status === "analysis_failed" ? "analysis_failed" : sub.status === "processing" ? "processing" : sub.review_status}
                  audience="teacher"
                />
                <span className="btn-secondary !py-1 !px-2.5 !text-[11px]">
                  {sub.review_status === "reviewed" ? "Open" : "Review →"}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </motion.div>
  );
}
