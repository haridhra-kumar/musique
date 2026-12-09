import { Link, useNavigate } from "react-router-dom";
import type { TeacherStudentAssessmentCard } from "../types/education";
import { AttemptDeltaPill } from "./AutomatedAssessmentInsights";
import StatusBadge from "./StatusBadge";

interface TeacherAssessmentOverviewProps {
  assessments?: TeacherStudentAssessmentCard[];
}

export default function TeacherAssessmentOverview({
  assessments = [],
}: TeacherAssessmentOverviewProps) {
  const navigate = useNavigate();
  const attentionCount = assessments.filter((a) => a.needs_attention).length;

  return (
    <div className="card mb-6">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <p className="card-title !mb-0">Automated Musique Assessment</p>
            <span className="h-badge">AI Student Insights</span>
            {attentionCount > 0 && (
              <span
                className="px-2.5 py-0.5 rounded-full text-[11px] font-medium"
                style={{
                  color: "#B23A0E",
                  background: "rgba(217, 84, 30, 0.14)",
                  border: "1px solid rgba(217, 84, 30, 0.4)",
                }}
              >
                {attentionCount} needing attention
              </span>
            )}
          </div>
          <p className="text-[12px] text-text-dim mt-0.5">
            Automated score summaries, AI coaching observations, recurring patterns, and flagged timestamps across your classes (kept separate from your written feedback).
          </p>
        </div>
        <Link to="/reviews" className="text-[12px] text-accent hover:text-accent-hover shrink-0">
          Review queue →
        </Link>
      </div>

      {assessments.length === 0 ? (
        <p className="text-[13px] text-text-dim py-6 text-center">
          Once students submit practice recordings, automated score summaries and AI coaching insights will appear here.
        </p>
      ) : (
        <div className="grid md:grid-cols-2 gap-3.5">
          {assessments.map((item) => {
            const insights = item.ai_assessment?.teacher_insights;
            const summaryText =
              insights?.summary ||
              item.ai_assessment?.performance_explanation?.overall_summary;

            return (
              <div
                key={item.submission_id}
                className="rounded-2xl border p-4 flex flex-col justify-between gap-3 transition-colors"
                style={{
                  borderColor: item.needs_attention
                    ? "rgba(217, 84, 30, 0.55)"
                    : "rgba(20, 20, 20, 0.14)",
                  background: item.needs_attention
                    ? "rgba(217, 84, 30, 0.05)"
                    : "#FBF8F1",
                }}
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-[14px] font-medium text-text-primary truncate">
                        {item.student_name}
                      </p>
                      <p className="text-[11px] text-text-dim truncate">
                        {item.assignment_title} · Attempt #{item.attempt_number}
                        {item.class_name ? ` · ${item.class_name}` : ""}
                      </p>
                    </div>
                    <StatusBadge
                      status={item.review_status === "reviewed" ? "reviewed" : "pending"}
                      audience="teacher"
                    />
                  </div>

                  {/* Deterministic scores + previous-attempt delta */}
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="px-2.5 py-0.5 rounded-full bg-[#141414] text-[#FFFDF7] font-semibold">
                      Overall {item.overall_score != null ? `${item.overall_score}%` : "--"}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-[#F3EDE1] border border-border-soft text-text-secondary">
                      Pitch {item.pitch_score != null ? `${item.pitch_score}%` : "--"}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-[#F3EDE1] border border-border-soft text-text-secondary">
                      Rhythm {item.rhythm_score != null ? `${item.rhythm_score}%` : "--"}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-[#F3EDE1] border border-border-soft text-text-secondary">
                      Tempo {item.tempo_score != null ? `${item.tempo_score}%` : "--"}
                    </span>
                    {item.attempt_delta && <AttemptDeltaPill delta={item.attempt_delta} />}
                  </div>

                  {/* Attention callout */}
                  {item.needs_attention && item.attention_reasons.length > 0 && (
                    <div className="text-[11px] text-[#B23A0E] font-medium">
                      Attention: {item.attention_reasons.join(" · ")}
                    </div>
                  )}

                  {/* AI summary */}
                  {summaryText ? (
                    <p className="text-[12px] text-text-secondary leading-relaxed">{summaryText}</p>
                  ) : (
                    <p className="text-[12px] text-text-dim">
                      Automated scores recorded. Open full view to inspect pitch contours and waveforms.
                    </p>
                  )}

                  {/* Recurring patterns & lesson suggestions */}
                  {item.recurring_issues.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {item.recurring_issues.map((iss, idx) => (
                        <span key={idx} className="h-badge">
                          {iss}
                        </span>
                      ))}
                    </div>
                  )}

                  {insights && insights.suggested_next_lesson_topics.length > 0 && (
                    <p className="text-[11px] text-[#3F7D52]">
                      <span className="font-semibold">Next lesson topic: </span>
                      {insights.suggested_next_lesson_topics.join(" · ")}
                    </p>
                  )}
                </div>

                {/* Timestamp quick-links + Open detail */}
                <div className="flex items-center justify-between flex-wrap gap-2 pt-2 border-t border-border-soft">
                  <div className="flex flex-wrap gap-1.5">
                    {item.flagged_timestamps.slice(0, 2).map((seg, i) => {
                      const start = seg.start_time ?? seg.time_seconds ?? 0;
                      const label = seg.timestamp_label || seg.timestamp || `${Math.round(start)}s`;
                      return (
                        <button
                          key={i}
                          type="button"
                          onClick={() => navigate(`/reviews/${item.submission_id}?t=${start}`)}
                          className="px-2 py-0.5 rounded-full bg-[#FFFDF7] border border-border-soft hover:border-ink font-mono text-[10px] text-text-primary cursor-pointer"
                        >
                          ▶ {label}
                        </button>
                      );
                    })}
                  </div>
                  <Link
                    to={`/reviews/${item.submission_id}`}
                    className="text-[12px] font-medium text-accent hover:text-accent-hover"
                  >
                    Inspect &amp; review →
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
