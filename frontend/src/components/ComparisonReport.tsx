import { useRef, useState } from "react";
import type {
  AIAssessmentData,
  AttemptDelta,
  MeasurementValidity,
} from "../types/analysis";
import type { ComparisonData, DifferenceSegment, FeedbackComment } from "../types/education";
import AssessmentScoreGrid from "./AssessmentScoreGrid";
import AutomatedAssessmentInsights, { AttemptDeltaPill } from "./AutomatedAssessmentInsights";
import { KeyModeBadge } from "./KeyModeSelector";
import PitchWaveformVisualisation from "./PitchWaveformVisualisation";

interface ComparisonReportProps {
  comparison: ComparisonData;
  comments?: FeedbackComment[];
  keyMode?: string | null;
  referenceLabel?: string | null;
  hasReferenceTrack?: boolean;
  referenceStatus?: string | null;
  referenceError?: string | null;
  onPlaySegment?: (start: number, end?: number) => void;
  defaultExpandedCharts?: boolean;
  alwaysExpandedAi?: boolean;
  aiAssessment?: AIAssessmentData | null;
  aiStatus?: string | null;
  validity?: MeasurementValidity | null;
  attemptDelta?: AttemptDelta | null;
  showTeacherInsights?: boolean;
  onGenerateAi?: () => void;
  onRegenerateAi?: () => void;
  onCheckAiStatus?: () => void;
  isRegeneratingAi?: boolean;
  pollTimedOutAi?: boolean;
  networkErrorAi?: boolean;
}

export default function ComparisonReport({
  comparison,
  comments = [],
  keyMode = null,
  referenceLabel = null,
  hasReferenceTrack = true,
  referenceStatus = null,
  referenceError = null,
  onPlaySegment,
  defaultExpandedCharts = true,
  alwaysExpandedAi = false,
  aiAssessment,
  aiStatus,
  validity: propValidity,
  attemptDelta,
  showTeacherInsights = false,
  onGenerateAi,
  onRegenerateAi,
  onCheckAiStatus,
  isRegeneratingAi = false,
  pollTimedOutAi = false,
  networkErrorAi = false,
}: ComparisonReportProps) {
  const [selectedSegment, setSelectedSegment] = useState<DifferenceSegment | null>(null);
  const observationCardRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const validity = propValidity ?? comparison.validity ?? null;
  const effectiveKeyMode = comparison.key_mode ?? keyMode;
  const keyValid = validity ? validity.key_valid : Boolean(comparison.student_key && comparison.student_key !== "unknown");
  const stabilityValid = validity ? validity.vocal_stability_valid : true;
  const shiftSt = comparison.detected_transposition_semitones ?? comparison.octave_offset_semitones ?? 0;
  const covPct =
    typeof comparison.reference_coverage === "number"
      ? Math.round(comparison.reference_coverage * 100)
      : null;

  const segKey = (seg: DifferenceSegment) => `${seg.start_time}-${seg.end_time}-${seg.type}`;

  const handleSelectSegment = (seg: DifferenceSegment) => {
    setSelectedSegment(seg);
    onPlaySegment?.(seg.start_time, seg.end_time);
    const el = observationCardRefs.current[segKey(seg)];
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };

  const aiObservations = aiAssessment?.timestamp_observations || [];
  const aiRecommendations = aiAssessment?.status === "completed" ? aiAssessment.practice_recommendations || [] : [];

  const findGroundedObservation = (seg: DifferenceSegment) =>
    aiObservations.find(
      (obs) =>
        Math.abs(obs.start_time - seg.start_time) <= 0.6 ||
        obs.timestamp_label === seg.timestamp_label
    );

  return (
    <div className="space-y-5">
      {/* 1. Automated Musique Assessment */}
      <div className="card space-y-5">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <p className="card-title !mb-0">Automated Musique Assessment</p>
              {attemptDelta && <AttemptDeltaPill delta={attemptDelta} />}
            </div>
            <p className="text-[12px] text-text-dim">
              Calculated automatically by Musique&apos;s audio pipeline comparing pitch, rhythm, and tempo against{" "}
              {referenceLabel ? referenceLabel : "the reference recording"}.
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {effectiveKeyMode && <KeyModeBadge keyMode={effectiveKeyMode} />}
            <span className="h-badge !text-accent border border-border">Automated Analysis</span>
          </div>
        </div>

        <AssessmentScoreGrid
          overallScore={comparison.overall_comparison_score}
          pitchScore={comparison.pitch_accuracy}
          rhythmScore={comparison.rhythm_accuracy}
          tempoScore={comparison.tempo_accuracy}
          size={115}
        />

        {/* Comparison metrics strip (with validity gating on key & vocal steadiness) */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-4 border-t border-border-soft">
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted">Tempo comparison</p>
            {(comparison.student_tempo_bpm && comparison.student_tempo_bpm > 0) ||
            (comparison.reference_tempo_bpm && comparison.reference_tempo_bpm > 0) ? (
              <p className="text-[13px] text-text-secondary mt-0.5">
                {comparison.student_tempo_bpm && comparison.student_tempo_bpm > 0
                  ? `${Math.round(comparison.student_tempo_bpm)} BPM`
                  : "--"}
                <span className="text-text-faint">
                  {" "}vs{" "}
                  {comparison.reference_tempo_bpm && comparison.reference_tempo_bpm > 0
                    ? `${Math.round(comparison.reference_tempo_bpm)} BPM`
                    : "--"}{" "}
                  ref
                </span>
              </p>
            ) : (
              <p className="text-[12px] text-text-faint mt-0.5">No steady beat detected</p>
            )}
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted" title="100 cents equals 1 semitone">
              Avg pitch offset
            </p>
            <p className="text-[13px] text-text-secondary mt-0.5">
              {comparison.mean_abs_cents_diff != null
                ? `${Math.round(comparison.mean_abs_cents_diff)} cents (${comparison.pitch_bias})`
                : "--"}
            </p>
            <p className="text-[10px] text-text-faint">100 cents = 1 semitone</p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted">Key alignment</p>
            {keyValid && comparison.student_key ? (
              <p className="text-[13px] text-text-secondary mt-0.5">
                {comparison.student_key}
                {comparison.reference_key ? (
                  <span className={comparison.key_match ? "text-[#3F7D52] font-medium" : "text-text-faint"}>
                    {" "}({comparison.key_match ? "Matches ref" : `Ref: ${comparison.reference_key}`})
                  </span>
                ) : null}
              </p>
            ) : (
              <p className="text-[12px] text-text-faint mt-0.5">Unavailable (short or unpitched clip)</p>
            )}
            {shiftSt !== 0 && (
              <p className="text-[10px] text-text-muted mt-0.5">
                {comparison.is_transposed
                  ? `Transposed ${shiftSt > 0 ? "+" : ""}${shiftSt} st (aligned)`
                  : `Octave offset ${shiftSt > 0 ? "+" : ""}${shiftSt} st`}
              </p>
            )}
            {covPct !== null && covPct < 95 && (
              <p className="text-[10px] text-[#B23A0E] mt-0.5">
                Reference coverage: {covPct}%
              </p>
            )}
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted">Vocal steadiness</p>
            {stabilityValid ? (
              <p className="text-[13px] text-text-secondary mt-0.5">{comparison.vocal_stability_score}%</p>
            ) : (
              <p className="text-[12px] text-text-faint mt-0.5">Insufficient sustained frames</p>
            )}
          </div>
        </div>

        {/* AI Interpretation Layer */}
        <AutomatedAssessmentInsights
          aiAssessment={aiAssessment}
          aiStatus={aiStatus}
          validity={validity}
          attemptDelta={attemptDelta}
          showTeacherInsights={showTeacherInsights}
          showPracticeFocus={false}
          alwaysExpanded={alwaysExpandedAi}
          onPlaySegment={onPlaySegment}
          onGenerate={onGenerateAi}
          onRegenerate={onRegenerateAi}
          onCheckStatus={onCheckAiStatus}
          isRegenerating={isRegeneratingAi}
          pollTimedOut={pollTimedOutAi}
          networkError={networkErrorAi}
          selectedTimestamp={
            selectedSegment ? { start: selectedSegment.start_time, end: selectedSegment.end_time } : null
          }
        />
      </div>

      {/* 2 & 3. Two-Card Layout: Sections Differing From Reference & Suggested Practice Focus */}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="card-title !mb-0">Sections Differing From Reference</p>
              <p className="text-[11px] text-text-faint mt-0.5">
                Click any section, chart divergence, or flagged waveform region to replay &amp; inspect
              </p>
            </div>
            <span className="text-[11px] text-text-soft shrink-0">{comparison.difference_segments.length} found</span>
          </div>
          {comparison.difference_segments.length === 0 ? (
            <p className="text-[13px] text-text-dim py-6 text-center">
              No major pitch or tempo deviations from the reference performance detected.
            </p>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {comparison.difference_segments.map((seg, i) => {
                const isSelected =
                  selectedSegment != null &&
                  selectedSegment.start_time === seg.start_time &&
                  selectedSegment.end_time === seg.end_time &&
                  selectedSegment.type === seg.type;
                const matchedObs = findGroundedObservation(seg);
                return (
                  <button
                    key={i}
                    ref={(el) => {
                      observationCardRefs.current[segKey(seg)] = el;
                    }}
                    type="button"
                    onClick={() => handleSelectSegment(seg)}
                    className={`w-full text-left p-3 rounded-2xl border flex items-start justify-between gap-3 transition-colors ${
                      isSelected
                        ? "border-[#D9541E] bg-[#D9541E]/10"
                        : "border-border-soft bg-[#FBF8F1]"
                    } ${onPlaySegment ? "cursor-pointer hover:border-ink" : ""}`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[11px] font-mono text-accent">{seg.timestamp_label}</span>
                        <span className="h-badge capitalize">{seg.type}</span>
                        {seg.severity && (
                          <span
                            className="text-[10px] px-2 py-0.5 rounded-full capitalize font-medium"
                            style={{
                              color: seg.severity === "high" ? "#B23A0E" : "#141414",
                              background: seg.severity === "high" ? "rgba(217, 84, 30,0.22)" : "rgba(20, 20, 20,0.12)",
                              border: seg.severity === "high" ? "1px solid #D9541E" : "1px solid rgba(20, 20, 20,0.28)",
                            }}
                          >
                            {seg.severity}
                          </span>
                        )}
                      </div>
                      <p className="text-[12px] text-text-secondary">{seg.description}</p>
                      {matchedObs?.correction_suggestion && (
                        <p className="text-[11px] text-[#3F7D52]">
                          Focus: {matchedObs.correction_suggestion}
                        </p>
                      )}
                    </div>
                    {onPlaySegment && (
                      <span className="text-[11px] text-accent font-medium shrink-0 mt-0.5">▶ Play</span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="card space-y-3">
          <div className="flex items-center justify-between gap-2">
            <p className="card-title !mb-0">Suggested Practice Focus</p>
            <span className="text-[10px] uppercase tracking-wider text-text-faint">
              {aiRecommendations.length > 0 ? "AI + Pipeline" : "Audio Pipeline"}
            </span>
          </div>

          {aiRecommendations.length > 0 ? (
            <div className="space-y-2.5">
              {aiRecommendations.map((rec) => (
                <div key={`${rec.priority}-${rec.title}`} className="p-3 rounded-2xl border border-border-soft bg-[#F3EDE1] space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded-full bg-[#141414] text-[#FFFDF7] text-[10px] font-semibold flex items-center justify-center shrink-0">
                      {rec.priority}
                    </span>
                    <p className="text-[12px] font-semibold text-text-primary">{rec.title}</p>
                  </div>
                  <p className="text-[12px] text-text-secondary leading-relaxed">{rec.exercise}</p>
                  <p className="text-[11px] text-[#3F7D52] font-medium">Next goal: {rec.next_attempt_focus}</p>
                </div>
              ))}
              {comparison.areas_for_improvement.length > 0 && (
                <ul className="space-y-1.5 pt-2 border-t border-border-soft">
                  {comparison.areas_for_improvement.map((area, i) => (
                    <li key={i} className="flex items-start gap-2 text-[12px] text-text-dim leading-relaxed">
                      <span className="w-1.5 h-1.5 rounded-full bg-accent mt-1.5 shrink-0" />
                      <span>{area}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <ul className="space-y-2.5">
              {comparison.areas_for_improvement.map((area, i) => (
                <li key={i} className="flex items-start gap-2.5 text-[13px] text-text-secondary leading-relaxed">
                  <span className="w-1.5 h-1.5 rounded-full bg-accent mt-2 shrink-0" />
                  <span>{area}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* 4, 5 & 6. Detailed Pitch Contour & Waveform Comparison (toggleable via Hide Charts) */}
      <PitchWaveformVisualisation
        mode="comparison"
        defaultExpanded={defaultExpandedCharts}
        hasReferenceTrack={hasReferenceTrack}
        referenceStatus={referenceStatus}
        referenceError={referenceError}
        alignedPitchData={comparison.aligned_pitch_comparison}
        refWaveform={comparison.reference_waveform}
        stuWaveform={comparison.student_waveform}
        refDuration={comparison.reference_duration_seconds || 0}
        stuDuration={comparison.student_duration_seconds || 0}
        segments={comparison.difference_segments}
        observations={aiObservations}
        comments={comments}
        selectedSegment={selectedSegment}
        onSelectSegment={handleSelectSegment}
        onSeekStudent={onPlaySegment ? (sec) => onPlaySegment(sec) : undefined}
      />
    </div>
  );
}
