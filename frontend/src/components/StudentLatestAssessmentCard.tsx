import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { analyzeApi, submissionsApi } from "../lib/api";
import type { DifferenceSegment, StudentLatestAssessment } from "../types/education";
import AssessmentScoreGrid from "./AssessmentScoreGrid";
import AutomatedAssessmentInsights, { AttemptDeltaPill } from "./AutomatedAssessmentInsights";
import PitchWaveformVisualisation from "./PitchWaveformVisualisation";

interface StudentLatestAssessmentCardProps {
  assessment?: StudentLatestAssessment | null;
  loading?: boolean;
  pollTimedOut?: boolean;
  networkError?: boolean;
  onCheckStatus?: () => void;
  onResetPollingTimeout?: () => void;
}

export default function StudentLatestAssessmentCard({
  assessment,
  loading = false,
  pollTimedOut = false,
  networkError = false,
  onCheckStatus,
  onResetPollingTimeout,
}: StudentLatestAssessmentCardProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedSegment, setSelectedSegment] = useState<DifferenceSegment | null>(null);

  const aiMutation = useMutation({
    mutationFn: (force: boolean) => {
      if (!assessment) {
        return Promise.reject(new Error("No assessment selected"));
      }
      return assessment.source_type === "submission"
        ? submissionsApi.regenerateAi(assessment.source_id, force)
        : analyzeApi.regenerateAi(assessment.source_id, force);
    },
    onSuccess: () => {
      onResetPollingTimeout?.();
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
    },
  });

  if (loading && !assessment) {
    return (
      <div className="card mb-6 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="space-y-2">
            <div className="h-4 w-48 rounded bg-[#EAE5DA] animate-pulse" />
            <div className="h-3 w-64 rounded bg-[#EFECE3] animate-pulse" />
          </div>
          <span className="h-badge">Automated Analysis</span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 rounded-2xl bg-[#F4F0E6] animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (!assessment) {
    return (
      <div className="card mb-6">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
          <div>
            <p className="card-title !mb-0">Automated Musique Assessment</p>
            <p className="text-[12px] text-text-dim mt-0.5">
              AI-powered pitch, rhythm, tempo, and timestamp insights appear here after your first analysed recording.
            </p>
          </div>
          <span className="h-badge">Automated Analysis</span>
        </div>
        <div className="pt-2">
          <Link to="/upload">
            <button type="button" className="btn-secondary !py-1.5 !text-[12px]">
              Record or upload your first take
            </button>
          </Link>
        </div>
      </div>
    );
  }

  const v = assessment.validity;

  return (
    <div className="card mb-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <p className="card-title !mb-0">Automated Musique Assessment</p>
            <span className="h-badge">Automated Analysis</span>
            {assessment.attempt_delta && <AttemptDeltaPill delta={assessment.attempt_delta} />}
          </div>
          <p className="text-[15px] font-medium text-text-primary">{assessment.title}</p>
          <p className="text-[12px] text-text-dim">
            {assessment.subtitle || (assessment.source_type === "solo" ? "Solo recording" : "Assignment submission")}
            {" · "}
            {new Date(assessment.recorded_at).toLocaleDateString()}
          </p>
        </div>

        <Link to={assessment.detail_url} className="shrink-0">
          <button type="button" className="btn-primary !py-2 !px-4 !text-[12px]">
            Open full assessment →
          </button>
        </Link>
      </div>

      {/* Deterministic DSP score gauges */}
      <AssessmentScoreGrid
        overallScore={assessment.overall_score}
        pitchScore={assessment.pitch_score}
        rhythmScore={assessment.rhythm_score}
        tempoScore={assessment.tempo_score}
        size={110}
      />

      {/* Validity-gated key & vocal steadiness metrics */}
      {(v.key_valid || v.vocal_stability_valid) && (
        <div className="flex flex-wrap gap-3 pt-3 border-t border-border-soft text-[12px]">
          {v.key_valid && assessment.key_detected && (
            <div className="px-3 py-1.5 rounded-full bg-[#F3EDE1] border border-border-soft text-text-secondary">
              Key: <span className="font-medium text-text-primary">{assessment.key_detected}</span>
              {assessment.reference_key && (
                <span className={assessment.key_match ? "text-[#3F7D52] font-medium" : "text-text-dim"}>
                  {" "}({assessment.key_match ? "Matches reference" : `Ref: ${assessment.reference_key}`})
                </span>
              )}
            </div>
          )}
          {v.vocal_stability_valid && assessment.vocal_stability_score != null && (
            <div className="px-3 py-1.5 rounded-full bg-[#F3EDE1] border border-border-soft text-text-secondary">
              Vocal steadiness: <span className="font-medium text-text-primary">{assessment.vocal_stability_score}%</span>
            </div>
          )}
        </div>
      )}

      {/* Grounded AI explanation, strengths, improvements, practice focus & timestamp navigation */}
      <AutomatedAssessmentInsights
        aiAssessment={assessment.ai_assessment}
        aiStatus={assessment.ai_assessment_status}
        validity={assessment.validity}
        timestampLinkBaseUrl={assessment.detail_url}
        onPlaySegment={(start) => navigate(`${assessment.detail_url}?t=${start}`)}
        onGenerate={() => aiMutation.mutate(false)}
        onRegenerate={() => aiMutation.mutate(true)}
        onCheckStatus={onCheckStatus}
        isRegenerating={aiMutation.isPending}
        pollTimedOut={pollTimedOut}
        networkError={networkError}
        compact
        selectedTimestamp={
          selectedSegment ? { start: selectedSegment.start_time, end: selectedSegment.end_time } : null
        }
      />

      {/* Detailed Pitch Contour & Waveform Comparison inside Automated Musique Assessment */}
      {assessment.source_type === "submission" &&
      ((assessment.aligned_pitch_comparison?.length ?? 0) > 0 ||
        (assessment.reference_waveform?.length ?? 0) > 0 ||
        (assessment.student_waveform?.length ?? 0) > 0) ? (
        <PitchWaveformVisualisation
          mode="comparison"
          defaultExpanded
          hasReferenceTrack={Boolean(
            (assessment.reference_waveform?.length ?? 0) > 0 || assessment.reference_key != null
          )}
          alignedPitchData={assessment.aligned_pitch_comparison}
          refWaveform={assessment.reference_waveform}
          stuWaveform={assessment.student_waveform}
          refDuration={assessment.reference_duration_seconds || 0}
          stuDuration={assessment.student_duration_seconds || 0}
          segments={assessment.difference_segments}
          observations={assessment.ai_assessment?.timestamp_observations || []}
          selectedSegment={selectedSegment}
          onSelectSegment={setSelectedSegment}
          onSeekStudent={(sec) => navigate(`${assessment.detail_url}?t=${sec}`)}
        />
      ) : (
        <PitchWaveformVisualisation
          mode="solo"
          hasReferenceTrack={false}
          defaultExpanded
          pitchData={assessment.pitch_data}
          waveformData={assessment.student_waveform}
          mistakes={assessment.mistakes}
          duration={assessment.student_duration_seconds || 0}
          observations={assessment.ai_assessment?.timestamp_observations || []}
          onSeekStudent={(sec) => navigate(`${assessment.detail_url}?t=${sec}`)}
        />
      )}

      {/* Fallback deterministic timestamp chips if AI observations list is empty */}
      {(!assessment.ai_assessment?.timestamp_observations ||
        assessment.ai_assessment.timestamp_observations.length === 0) &&
        assessment.flagged_timestamps.length > 0 && (
          <div className="pt-2 border-t border-border-soft">
            <p className="text-[11px] uppercase tracking-wider text-text-muted mb-2">
              Flagged Sections (click to inspect)
            </p>
            <div className="flex flex-wrap gap-2">
              {assessment.flagged_timestamps.map((seg, i) => {
                const start = seg.start_time ?? seg.time_seconds ?? 0;
                const label = seg.timestamp_label || seg.timestamp || `${Math.round(start)}s`;
                return (
                  <button
                    key={i}
                    type="button"
                    onClick={() => navigate(`${assessment.detail_url}?t=${start}`)}
                    className="px-3 py-1 rounded-full border border-border-soft bg-[#FBF8F1] hover:border-ink text-[11px] font-mono text-text-primary cursor-pointer transition-colors"
                  >
                    ▶ {label} · {seg.type || "pitch"}
                  </button>
                );
              })}
            </div>
          </div>
        )}
    </div>
  );
}
