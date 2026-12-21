import { useEffect, useRef } from "react";
import { useParams, Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { analyzeApi } from "../lib/api";
import { useAiPollingState } from "../hooks/useAiPollingState";
import AssessmentScoreGrid from "../components/AssessmentScoreGrid";
import AutomatedAssessmentInsights, { AttemptDeltaPill } from "../components/AutomatedAssessmentInsights";
import ComparisonReport from "../components/ComparisonReport";
import { KeyModeBadge } from "../components/KeyModeSelector";
import type { AnalysisResult } from "../types/analysis";

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

function formatDuration(sec?: number | null): string {
  if (sec == null || isNaN(sec) || sec < 0) return "--";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function Results() {
  const { jobId } = useParams<{ jobId: string }>();
  const queryClient = useQueryClient();
  const autoRequestedAiRef = useRef<Set<string>>(new Set());

  const { data: result, isLoading, isError, refetch } = useQuery<AnalysisResult>({
    queryKey: ["result", jobId],
    queryFn: async () => (await analyzeApi.result(jobId!)).data,
    enabled: !!jobId,
    retry: 2,
    refetchInterval: (q) => {
      const st = q.state.data?.ai_assessment_status;
      if (q.state.status === "error") return false;
      return st === "queued" || st === "processing" || st === "pending" ? 1500 : false;
    },
  });

  const { pollTimedOut: aiPollTimedOut, resetPollingTimeout } = useAiPollingState({
    targetKey: jobId,
    status: result?.ai_assessment_status,
    isError,
    onTimeout: () => {
      void refetch();
    },
  });

  const generateAiMutation = useMutation({
    mutationFn: (force: boolean) => analyzeApi.regenerateAi(jobId!, force),
    onSuccess: (res) => {
      resetPollingTimeout();
      queryClient.setQueryData(["result", jobId], res.data);
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
    },
  });

  useEffect(() => {
    if (!result || !jobId) return;
    if (result.ai_assessment_status === "not_started" && !autoRequestedAiRef.current.has(jobId)) {
      autoRequestedAiRef.current.add(jobId);
      generateAiMutation.mutate(false);
    }
  }, [result, jobId]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <motion.div className="text-center" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <svg className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2.5" opacity="0.2" />
            <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
          </svg>
          <p className="text-text-dim text-[13px]">Loading results…</p>
        </motion.div>
      </div>
    );
  }

  if (isError || !result) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#D9541E" strokeWidth="1.7" className="mx-auto mb-3">
            <circle cx="12" cy="12" r="10" /><line x1="15" y1="9" x2="9" y2="15" /><line x1="9" y1="9" x2="15" y2="15" />
          </svg>
          <p className="text-text-dim text-[13px] mb-4">Could not load results</p>
          <Link to="/"><button className="btn-primary">Back to dashboard</button></Link>
        </div>
      </div>
    );
  }

  const keyValid = result.validity ? result.validity.key_valid : Boolean(result.key_detected && result.key_detected !== "unknown");
  const stabilityValid = result.validity ? result.validity.vocal_stability_valid : true;

  return (
    <motion.div variants={stagger} initial="hidden" animate="show">
      {/* Header */}
      <motion.div variants={fadeIn} className="mb-7">
        <Link to="/" className="text-[11px] text-text-muted hover:text-accent transition-colors mb-2 inline-flex items-center gap-1 uppercase tracking-wider">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="15 18 9 12 15 6" />
          </svg>
          Dashboard
        </Link>
        <div className="flex items-center gap-3 flex-wrap">
          <h1 className="page-title !mb-0">Session results</h1>
          {result.attempt_delta && <AttemptDeltaPill delta={result.attempt_delta} />}
          <KeyModeBadge keyMode={result.comparison?.key_mode ?? result.key_mode} />
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-1.5 text-[12px] text-text-dim">
          <span>
            Key{" "}
            <span className="text-text-secondary">
              {keyValid && result.key_detected ? result.key_detected : "Unavailable (short clip)"}
            </span>
          </span>
          <span className="w-px h-3 bg-border" />
          <span>Tempo <span className="text-text-secondary">{result.tempo_bpm != null && result.tempo_bpm > 0 ? `${Math.round(result.tempo_bpm)} BPM` : "--"}</span></span>
          <span className="w-px h-3 bg-border" />
          <span>Duration <span className="text-text-secondary">{formatDuration(result.duration_seconds)}</span></span>
        </div>
      </motion.div>

      {/* Quality warning */}
      {result.quality_warning && (
        <motion.div variants={fadeIn} className="rounded-2xl px-4 py-3 flex items-start gap-2.5 mb-5"
          style={{ background: "rgba(217, 84, 30, 0.16)", border: "1px solid #D9541E" }}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#D9541E" strokeWidth="1.8" className="shrink-0 mt-0.5">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
            <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          <div>
            <p className="text-[12px] text-[#B23A0E] font-medium">Low audio quality</p>
            <p className="text-[11px] text-text-dim mt-0.5">SNR {result.snr_db != null ? result.snr_db.toFixed(1) : "--"} dB — record in a quieter space for better accuracy.</p>
          </div>
        </motion.div>
      )}

      {result.comparison ? (
        <motion.div variants={fadeIn} className="mb-6">
          <ComparisonReport
            comparison={result.comparison}
            keyMode={result.key_mode}
            referenceLabel={result.reference_file_name || "your uploaded reference track"}
            hasReferenceTrack={true}
            defaultExpandedCharts={true}
            alwaysExpandedAi={true}
            aiAssessment={result.ai_assessment}
            aiStatus={result.ai_assessment_status}
            validity={result.validity}
            attemptDelta={result.attempt_delta}
            onGenerateAi={() => generateAiMutation.mutate(false)}
            onRegenerateAi={() => generateAiMutation.mutate(true)}
            onCheckAiStatus={() => {
              resetPollingTimeout();
              void refetch();
            }}
            isRegeneratingAi={generateAiMutation.isPending}
            pollTimedOutAi={aiPollTimedOut}
            networkErrorAi={isError || generateAiMutation.isError}
          />
        </motion.div>
      ) : (
        <>
          {/* Score gauges + mini scores */}
          <motion.div variants={fadeIn} className="card mb-5">
            <p className="card-title">Performance scores</p>
            <AssessmentScoreGrid
              overallScore={result.overall_score}
              pitchScore={result.pitch_score}
              rhythmScore={result.rhythm_score}
              tempoScore={result.tempo_score}
              size={120}
            />
            <div className="mt-5 pt-5 border-t border-border-soft flex items-center justify-between flex-wrap gap-3">
              {stabilityValid ? (
                <div className="w-full max-w-xs">
                  <p className="bk-score">{Math.round(result.vocal_stability_score)}%</p>
                  <p className="bk-label">Vocal stability</p>
                  <div className="bk-bar">
                    <div className="bk-bar-fill" style={{
                      width: `${Math.round(result.vocal_stability_score)}%`,
                      background: result.vocal_stability_score >= 75 ? "#3F7D52" : result.vocal_stability_score >= 55 ? "#141414" : "#D9541E",
                    }} />
                  </div>
                </div>
              ) : (
                <p className="text-[12px] text-text-faint">
                  Vocal stability: Unavailable (insufficient sustained voiced frames)
                </p>
              )}
            </div>
          </motion.div>

          {/* AI-Powered Assessment Insights & Personalised Recommendations */}
          <motion.div variants={fadeIn} className="mb-6">
            <AutomatedAssessmentInsights
              aiAssessment={result.ai_assessment}
              aiStatus={result.ai_assessment_status}
              validity={result.validity}
              attemptDelta={result.attempt_delta}
              alwaysExpanded={true}
              onGenerate={() => generateAiMutation.mutate(false)}
              onRegenerate={() => generateAiMutation.mutate(true)}
              onCheckStatus={() => {
                resetPollingTimeout();
                void refetch();
              }}
              isRegenerating={generateAiMutation.isPending}
              pollTimedOut={aiPollTimedOut}
              networkError={isError || generateAiMutation.isError}
            />
          </motion.div>
        </>
      )}

      {/* Actions */}
      <motion.div variants={fadeIn} className="flex flex-col sm:flex-row items-center justify-center gap-3">
        <Link to="/upload"><button className="btn-primary">New session</button></Link>
        <Link to="/history"><button className="btn-secondary">View history</button></Link>
      </motion.div>
    </motion.div>
  );
}
