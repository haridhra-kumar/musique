import { useEffect, useRef, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import { analyzeApi } from "../lib/api";
import { useAiPollingState } from "../hooks/useAiPollingState";
import AssessmentScoreGrid from "../components/AssessmentScoreGrid";
import AutomatedAssessmentInsights, { AttemptDeltaPill } from "../components/AutomatedAssessmentInsights";
import PitchWaveformVisualisation from "../components/PitchWaveformVisualisation";
import MistakeTimeline from "../components/MistakeTimeline";
import type { AnalysisResult } from "../types/analysis";

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

function formatDuration(sec?: number | null): string {
  if (sec == null || isNaN(sec) || sec < 0) return "--";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function fillClass(score: number): string {
  if (score >= 75) return "";
  if (score >= 55) return "mid";
  return "low";
}

export default function Results() {
  const { jobId } = useParams<{ jobId: string }>();
  const queryClient = useQueryClient();
  const [feedbackMode, setFeedbackMode] = useState<"beginner" | "musician">("beginner");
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

  const scoreCategories = [
    ...(result.overall_score != null ? [{ label: "Overall Match", score: Math.round(result.overall_score) }] : []),
    ...(result.pitch_score != null ? [{ label: "Pitch Accuracy", score: Math.round(result.pitch_score) }] : []),
    ...(result.rhythm_score != null ? [{ label: "Rhythm Accuracy", score: Math.round(result.rhythm_score) }] : []),
    ...(result.tempo_score != null ? [{ label: "Tempo Match", score: Math.round(result.tempo_score) }] : []),
    ...(stabilityValid && result.vocal_stability_score != null
      ? [{ label: "Vocal stability", score: Math.round(result.vocal_stability_score) }]
      : []),
  ];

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
      <motion.div variants={fadeIn} className="mb-5">
        <AutomatedAssessmentInsights
          aiAssessment={result.ai_assessment}
          aiStatus={result.ai_assessment_status}
          validity={result.validity}
          attemptDelta={result.attempt_delta}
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

      {/* Detailed Pitch Contour & Waveform Visualisation */}
      <motion.div variants={fadeIn} className="mb-5">
        <PitchWaveformVisualisation
          mode="solo"
          hasReferenceTrack={false}
          defaultExpanded={true}
          pitchData={result.pitch_data}
          waveformData={result.waveform_data}
          mistakes={result.mistakes}
          observations={result.ai_assessment?.timestamp_observations || []}
          duration={result.duration_seconds || 0}
        />
      </motion.div>

      {/* Score breakdown bars */}
      <motion.div variants={fadeIn} className="card mb-5">
        <p className="card-title">Score breakdown</p>
        <div className="flex flex-col gap-2.5">
          {scoreCategories.map((cat) => (
            <div key={cat.label} className="bar-row !grid-cols-[140px_1fr_36px]">
              <span className="bar-name">{cat.label}</span>
              <div className="bar-track">
                <motion.div className={`bar-fill ${fillClass(cat.score)}`}
                  initial={{ width: 0 }} animate={{ width: `${cat.score}%` }} transition={{ duration: 0.6, delay: 0.15 }} />
              </div>
              <span className="bar-pct">{cat.score}%</span>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Pipeline summary + mistakes timeline */}
      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        <motion.div variants={fadeIn} className="card">
          <div className="flex items-center justify-between mb-4">
            <p className="card-title !mb-0">Pipeline Summary</p>
            <div className="flex items-center rounded-full overflow-hidden border border-border-soft bg-[#F3EDE1] p-0.5">
              <button onClick={() => setFeedbackMode("beginner")}
                className={`px-3 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer ${feedbackMode === "beginner" ? "bg-[#141414] text-[#FFFDF7]" : "text-text-muted hover:text-text-soft"}`}>
                Beginner
              </button>
              <button onClick={() => setFeedbackMode("musician")}
                className={`px-3 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer ${feedbackMode === "musician" ? "bg-[#141414] text-[#FFFDF7]" : "text-text-muted hover:text-text-soft"}`}>
                Musician
              </button>
            </div>
          </div>
          <AnimatePresence mode="wait">
            <motion.div key={feedbackMode} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              className="text-[13px] text-text-secondary leading-relaxed whitespace-pre-line">
              {feedbackMode === "beginner" ? result.feedback_beginner : result.feedback_musician}
            </motion.div>
          </AnimatePresence>
          {Boolean(result.octave_shift) && (
            <p className="mt-4 text-[12px] text-text-dim">
              <span className="text-accent">Note:</span> octave shift of {result.octave_shift! > 0 ? "+" : ""}{result.octave_shift! / 12} detected.
            </p>
          )}
        </motion.div>

        <motion.div variants={fadeIn}>
          <MistakeTimeline mistakes={result.mistakes} />
        </motion.div>
      </div>

      {/* Actions */}
      <motion.div variants={fadeIn} className="flex flex-col sm:flex-row items-center justify-center gap-3">
        <Link to="/upload"><button className="btn-primary">New session</button></Link>
        <Link to="/history"><button className="btn-secondary">View history</button></Link>
      </motion.div>
    </motion.div>
  );
}
