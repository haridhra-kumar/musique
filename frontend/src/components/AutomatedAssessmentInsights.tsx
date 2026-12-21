import { useState } from "react";
import { motion } from "framer-motion";
import type {
  AIAssessmentData,
  AttemptDelta,
  MeasurementValidity,
} from "../types/analysis";

interface AutomatedAssessmentInsightsProps {
  aiAssessment?: AIAssessmentData | null;
  aiStatus?: string | null;
  validity?: MeasurementValidity | null;
  attemptDelta?: AttemptDelta | null;
  showTeacherInsights?: boolean;
  showPracticeFocus?: boolean;
  defaultReportExpanded?: boolean;
  alwaysExpanded?: boolean;
  onPlaySegment?: (startSeconds: number, endSeconds?: number) => void;
  timestampLinkBaseUrl?: string;
  onGenerate?: () => void;
  onRegenerate?: () => void;
  onCheckStatus?: () => void;
  isRegenerating?: boolean;
  pollTimedOut?: boolean;
  networkError?: boolean;
  compact?: boolean;
  selectedTimestamp?: { start: number; end: number } | null;
}

export function AttemptDeltaPill({ delta }: { delta: AttemptDelta }) {
  const positive = delta.score_delta >= 0;
  return (
    <span
      className="px-2.5 py-0.5 rounded-full text-[11px] font-medium border"
      style={{
        color: positive ? "#3F7D52" : "#B23A0E",
        background: positive ? "rgba(63, 125, 82, 0.14)" : "rgba(217, 84, 30, 0.14)",
        borderColor: positive ? "rgba(63, 125, 82, 0.35)" : "rgba(217, 84, 30, 0.35)",
      }}
    >
      {positive ? "+" : ""}
      {delta.score_delta}% vs{" "}
      {delta.previous_attempt_number != null
        ? `Attempt #${delta.previous_attempt_number}`
        : "previous take"}
    </span>
  );
}

export default function AutomatedAssessmentInsights({
  aiAssessment,
  aiStatus,
  validity,
  attemptDelta,
  showTeacherInsights = false,
  showPracticeFocus = true,
  defaultReportExpanded = false,
  alwaysExpanded = false,
  onPlaySegment,
  timestampLinkBaseUrl,
  onGenerate,
  onRegenerate,
  onCheckStatus,
  isRegenerating = false,
  pollTimedOut = false,
  networkError = false,
  compact = false,
  selectedTimestamp = null,
}: AutomatedAssessmentInsightsProps) {
  const [reportExpanded, setReportExpanded] = useState(defaultReportExpanded);
  const isExpanded = alwaysExpanded || reportExpanded;
  const explanation = aiAssessment?.performance_explanation;
  const recommendations = aiAssessment?.practice_recommendations || [];
  const observations = aiAssessment?.timestamp_observations || [];
  const teacherInsights = showTeacherInsights ? aiAssessment?.teacher_insights : null;

  const effectiveStatus = aiAssessment?.status || aiStatus || "not_started";

  if (!aiAssessment || effectiveStatus !== "completed" || !explanation) {
    const isQueued = effectiveStatus === "queued";
    const isProcessing = effectiveStatus === "processing" || effectiveStatus === "pending";
    const isActiveJob = (isQueued || isProcessing || isRegenerating) && !pollTimedOut && !networkError;
    const isFailed = effectiveStatus === "failed";
    const isNotStarted = effectiveStatus === "not_started";
    const isUnavailable = effectiveStatus === "unavailable";

    let statusHeadline = "AI coaching interpretation has not been generated yet.";
    if (networkError) {
      statusHeadline = "Could not reach the server to check AI interpretation status.";
    } else if (pollTimedOut) {
      statusHeadline = "AI generation is taking longer than expected — check status or retry.";
    } else if (isQueued) {
      statusHeadline = "AI interpretation queued — waiting to start…";
    } else if (isProcessing || isRegenerating) {
      statusHeadline = "Generating personalised coaching summary from your audio metrics…";
    } else if (isFailed) {
      statusHeadline =
        aiAssessment?.error_message ||
        "AI interpretation failed — deterministic scores & charts above remain complete.";
    } else if (isUnavailable) {
      statusHeadline =
        aiAssessment?.error_message ||
        "AI interpretation unavailable (configure LLM provider keys on server for AI explanations).";
    }

    const triggerAction = isNotStarted ? (onGenerate || onRegenerate) : onRegenerate;
    const actionLabel = isNotStarted ? "Generate AI Insights" : "Retry AI Insights";

    return (
      <div className="rounded-2xl border border-border-soft bg-[#F3EDE1] p-4 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="h-badge">AI Interpretation</span>
            <p className="text-[12px] font-medium text-text-secondary">{statusHeadline}</p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {(pollTimedOut || networkError) && onCheckStatus && (
              <button
                type="button"
                onClick={onCheckStatus}
                className="btn-secondary !py-1 !px-3 !text-[11px]"
              >
                Check Status
              </button>
            )}
            {!isActiveJob && !isUnavailable && triggerAction && (
              <button
                type="button"
                onClick={triggerAction}
                disabled={isRegenerating}
                className="btn-secondary !py-1 !px-3 !text-[11px]"
              >
                {actionLabel}
              </button>
            )}
          </div>
        </div>

        {isActiveJob && (
          <div className="space-y-1.5">
            <div
              role="progressbar"
              aria-label="Generating AI interpretation"
              aria-busy="true"
              className="h-2 w-full rounded-full overflow-hidden bg-[#EFE8DA] border border-border-soft"
            >
              <motion.div
                className="h-full w-2/5 rounded-full"
                style={{ backgroundColor: "#3F7D52" }}
                initial={{ x: "-100%" }}
                animate={{ x: ["-100%", "260%"] }}
                transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
              />
            </div>
            <p className="text-[11px] text-text-faint">
              {isQueued
                ? "Queued in background worker…"
                : "Analysing pitch, rhythm, and timestamped observations…"}
            </p>
          </div>
        )}

        {attemptDelta && (
          <div>
            <AttemptDeltaPill delta={attemptDelta} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Confidence / SNR / Ornamentation disclaimer when warranted */}
      {(explanation.confidence_note || validity?.quality_warning) && (
        <div className="rounded-2xl border border-[#D9541E]/40 bg-[#D9541E]/10 px-4 py-3 text-[12px] text-[#B23A0E]">
          <span className="font-semibold">Measurement note: </span>
          {explanation.confidence_note ||
            "Recording clarity was moderate/noisy; minor pitch inflection and vocal ornamentation should be interpreted gently."}
        </div>
      )}

      {/* Overall summary + collapsible full AI report dropdown */}
      <div className="rounded-2xl border border-border-soft bg-[#FBF8F1] p-4 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="h-badge">AI Assessment Summary</span>
            {attemptDelta && <AttemptDeltaPill delta={attemptDelta} />}
            {teacherInsights?.attention_needed && (
              <span
                className="px-2.5 py-0.5 rounded-full text-[11px] font-medium border"
                style={{
                  color: "#B23A0E",
                  background: "rgba(217, 84, 30, 0.14)",
                  borderColor: "rgba(217, 84, 30, 0.35)",
                }}
              >
                Attention Suggested
              </span>
            )}
          </div>
          <div className="flex items-center gap-2.5 flex-wrap">
            {aiAssessment.provider && (
              <span className="text-[10px] uppercase tracking-wider text-text-faint">
                Grounded DSP + {aiAssessment.provider}
              </span>
            )}
            {!alwaysExpanded && (
              <button
                type="button"
                aria-expanded={reportExpanded}
                onClick={() => setReportExpanded((prev) => !prev)}
                className="px-3 py-1 rounded-full border border-border-soft bg-[#FFFDF7] hover:border-ink text-[11px] font-medium text-text-primary inline-flex items-center gap-1.5 transition-colors cursor-pointer"
              >
                <span>{reportExpanded ? "Hide full report" : "View full report"}</span>
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className={`transition-transform ${reportExpanded ? "rotate-180" : ""}`}
                  aria-hidden="true"
                >
                  <polyline points="6 9 12 15 18 9" />
                </svg>
              </button>
            )}
          </div>
        </div>

        <p className="text-[13px] text-text-primary leading-relaxed">
          {explanation.overall_summary}
        </p>

        {isExpanded && (
          <div className="space-y-4 pt-2 border-t border-border-soft">
            {!compact && (
              <div className="grid sm:grid-cols-3 gap-3">
                <div className="rounded-xl bg-[#FFFDF7] border border-border-soft p-3">
                  <p className="text-[10px] uppercase tracking-wider text-text-muted mb-1">Pitch</p>
                  <p className="text-[12px] text-text-secondary leading-relaxed">
                    {explanation.pitch_explanation}
                  </p>
                </div>
                <div className="rounded-xl bg-[#FFFDF7] border border-border-soft p-3">
                  <p className="text-[10px] uppercase tracking-wider text-text-muted mb-1">Rhythm</p>
                  <p className="text-[12px] text-text-secondary leading-relaxed">
                    {explanation.rhythm_explanation}
                  </p>
                </div>
                <div className="rounded-xl bg-[#FFFDF7] border border-border-soft p-3">
                  <p className="text-[10px] uppercase tracking-wider text-text-muted mb-1">Tempo</p>
                  <p className="text-[12px] text-text-secondary leading-relaxed">
                    {explanation.tempo_explanation}
                  </p>
                </div>
              </div>
            )}

            {explanation.reference_differences_summary && (
              <p className="text-[12px] text-text-dim leading-relaxed">
                <span className="font-medium text-text-secondary">Compared with teacher reference: </span>
                {explanation.reference_differences_summary}
              </p>
            )}

            {/* Strengths & Areas to improve */}
            <div className="grid md:grid-cols-2 gap-3">
              {explanation.strengths.length > 0 && (
                <div className="rounded-xl border border-[#3F7D52]/30 bg-[#3F7D52]/8 p-3">
                  <p className="text-[10px] uppercase tracking-wider font-semibold text-[#3F7D52] mb-1.5">
                    Strengths
                  </p>
                  <ul className="space-y-1.5">
                    {explanation.strengths.map((s, i) => (
                      <li key={i} className="flex items-start gap-2 text-[12px] text-text-secondary">
                        <span className="text-[#3F7D52] font-bold shrink-0">✓</span>
                        <span>{s}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {explanation.areas_to_improve.length > 0 && (
                <div className="rounded-xl border border-[#D9541E]/30 bg-[#D9541E]/8 p-3">
                  <p className="text-[10px] uppercase tracking-wider font-semibold text-[#B23A0E] mb-1.5">
                    Areas to Improve
                  </p>
                  <ul className="space-y-1.5">
                    {explanation.areas_to_improve.map((area, i) => (
                      <li key={i} className="flex items-start gap-2 text-[12px] text-text-secondary">
                        <span className="text-[#D9541E] font-bold shrink-0">•</span>
                        <span>{area}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {/* Timestamp-specific AI Observations */}
            {observations.length > 0 && (
              <div className="rounded-2xl border border-border-soft bg-[#FFFDF7] p-4">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <p className="card-title !mb-0">Timestamp-Specific Observations</p>
                    <p className="text-[11px] text-text-faint mt-0.5">
                      Grounded strictly in measured deviations from the audio pipeline
                    </p>
                  </div>
                  <span className="text-[11px] text-text-soft">{observations.length} flagged</span>
                </div>
                <div className="space-y-2.5">
                  {observations.map((obs, idx) => {
                    const isHighlighted =
                      selectedTimestamp != null &&
                      Math.abs(obs.start_time - selectedTimestamp.start) <= 0.6;
                    return (
                      <div
                        key={idx}
                        className={`rounded-2xl border p-3.5 space-y-1.5 transition-colors ${
                          isHighlighted
                            ? "border-[#D9541E] bg-[#D9541E]/10"
                            : "border-border-soft bg-[#FBF8F1]"
                        }`}
                      >
                        <div className="flex items-center justify-between flex-wrap gap-2">
                          <div className="flex items-center gap-2 flex-wrap">
                            {onPlaySegment ? (
                              <button
                                type="button"
                                onClick={() => onPlaySegment(obs.start_time, obs.end_time)}
                                className="px-2.5 py-0.5 rounded-full bg-[#141414] text-[#FFFDF7] font-mono text-[11px] hover:bg-[#D9541E] transition-colors cursor-pointer"
                              >
                                ▶ {obs.timestamp_label}
                              </button>
                            ) : timestampLinkBaseUrl ? (
                              <a
                                href={`${timestampLinkBaseUrl}?t=${obs.start_time}`}
                                className="px-2.5 py-0.5 rounded-full bg-[#141414] text-[#FFFDF7] font-mono text-[11px] hover:bg-[#D9541E] transition-colors"
                              >
                                ▶ {obs.timestamp_label}
                              </a>
                            ) : (
                              <span className="font-mono text-[11px] text-accent">{obs.timestamp_label}</span>
                            )}
                            <span className="h-badge capitalize">{obs.issue_type}</span>
                            <span className="text-[11px] font-medium text-[#B23A0E]">
                              {obs.measured_deviation}
                            </span>
                          </div>
                        </div>
                        <p className="text-[12px] text-text-secondary leading-relaxed">{obs.explanation}</p>
                        <p className="text-[12px] text-[#3F7D52] leading-relaxed">
                          <span className="font-semibold">Try this: </span>
                          {obs.correction_suggestion}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Prioritised Practice Recommendations (omitted when ComparisonReport renders Suggested Practice Focus) */}
            {showPracticeFocus && recommendations.length > 0 && (
              <div className="rounded-2xl border border-border-soft bg-[#FFFDF7] p-4">
                <p className="card-title">Personalised Practice Focus</p>
                <div className="grid sm:grid-cols-2 gap-3">
                  {recommendations.map((rec, i) => (
                    <div
                      key={i}
                      className="rounded-2xl border border-border-soft bg-[#F3EDE1] p-4 space-y-1.5"
                    >
                      <div className="flex items-center gap-2">
                        <span className="w-5 h-5 rounded-full bg-[#141414] text-[#FFFDF7] text-[10px] font-semibold flex items-center justify-center shrink-0">
                          {rec.priority}
                        </span>
                        <p className="text-[13px] font-semibold text-text-primary">{rec.title}</p>
                      </div>
                      <p className="text-[12px] text-text-secondary leading-relaxed">{rec.exercise}</p>
                      <p className="text-[11px] text-text-dim pt-1">
                        <span className="font-medium text-text-primary">Next attempt: </span>
                        {rec.next_attempt_focus}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Teacher-only AI Diagnostic Insights (never shown to students) */}
            {teacherInsights && (
              <div
                className="rounded-2xl border bg-[#FFFDF7] p-4 space-y-3"
                style={{ borderColor: teacherInsights.attention_needed ? "#D9541E" : "rgba(20, 20, 20, 0.35)" }}
              >
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div>
                    <p className="card-title !mb-0">AI Coaching Insights (Teacher View)</p>
                    <p className="text-[11px] text-text-dim mt-0.5">
                      Private automated summary to support lesson planning — separate from your personal review above.
                    </p>
                  </div>
                  <span className="h-badge">
                    {teacherInsights.attention_needed ? "Attention Suggested" : "Automated Summary"}
                  </span>
                </div>

                <p className="text-[13px] text-text-primary leading-relaxed">{teacherInsights.summary}</p>

                {teacherInsights.attention_needed && teacherInsights.attention_reason && (
                  <div className="rounded-xl border border-[#D9541E]/40 bg-[#D9541E]/10 px-3 py-2 text-[12px] text-[#B23A0E]">
                    <span className="font-semibold">Why attention is suggested: </span>
                    {teacherInsights.attention_reason}
                  </div>
                )}

                <div className="grid sm:grid-cols-2 gap-3">
                  {teacherInsights.recurring_issues.length > 0 && (
                    <div className="rounded-xl bg-[#FBF8F1] border border-border-soft p-3">
                      <p className="text-[10px] uppercase tracking-wider text-text-muted mb-1.5">
                        Recurring Across Attempts
                      </p>
                      <ul className="space-y-1 text-[12px] text-text-secondary">
                        {teacherInsights.recurring_issues.map((issue, idx) => (
                          <li key={idx}>• {issue}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {teacherInsights.suggested_next_lesson_topics.length > 0 && (
                    <div className="rounded-xl bg-[#FBF8F1] border border-border-soft p-3">
                      <p className="text-[10px] uppercase tracking-wider text-[#3F7D52] font-semibold mb-1.5">
                        Suggested Next Lesson Focus
                      </p>
                      <ul className="space-y-1 text-[12px] text-text-secondary">
                        {teacherInsights.suggested_next_lesson_topics.map((topic, idx) => (
                          <li key={idx}>→ {topic}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
