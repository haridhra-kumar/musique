import { useState } from "react";
import type { ComparisonData, FeedbackComment } from "../types/education";
import ComparisonPitchGraph from "./ComparisonPitchGraph";
import ComparisonWaveform from "./ComparisonWaveform";
import ScoreGauge from "./ScoreGauge";

interface ComparisonReportProps {
  comparison: ComparisonData;
  comments?: FeedbackComment[];
  onPlaySegment?: (start: number, end?: number) => void;
  defaultExpandedCharts?: boolean;
}

export default function ComparisonReport({
  comparison,
  comments = [],
  onPlaySegment,
  defaultExpandedCharts = true,
}: ComparisonReportProps) {
  const [showCharts, setShowCharts] = useState(defaultExpandedCharts);

  return (
    <div className="space-y-5">
      {/* Header badge clearly distinguishing Automated Musique Assessment */}
      <div className="card">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-5">
          <div>
            <p className="card-title !mb-1">Automated Musique Assessment</p>
            <p className="text-[12px] text-text-dim">
              Calculated automatically by Musique&apos;s audio pipeline comparing your pitch, rhythm, and tempo against the teacher&apos;s reference recording.
            </p>
          </div>
          <span className="h-badge !text-accent border border-border">Automated Analysis</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-5">
          <ScoreGauge score={comparison.overall_comparison_score} label="Overall match" size={115} />
          <ScoreGauge score={comparison.pitch_accuracy} label="Pitch accuracy" size={115} />
          <ScoreGauge score={comparison.rhythm_accuracy} label="Rhythm accuracy" size={115} />
          <ScoreGauge score={comparison.tempo_accuracy} label="Tempo match" size={115} />
        </div>

        {/* Comparison metrics strip */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-4 border-t border-border-soft">
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted">Tempo comparison</p>
            <p className="text-[13px] text-text-secondary mt-0.5">
              {comparison.student_tempo_bpm != null ? `${Math.round(comparison.student_tempo_bpm)} BPM` : "--"}
              <span className="text-text-faint"> vs {comparison.reference_tempo_bpm != null ? `${Math.round(comparison.reference_tempo_bpm)} BPM` : "--"} ref</span>
            </p>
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
            <p className="text-[13px] text-text-secondary mt-0.5">
              {comparison.student_key || "--"}
              {comparison.reference_key ? (
                <span className={comparison.key_match ? "text-accent" : "text-text-faint"}>
                  {" "}({comparison.key_match ? "Matches ref" : `Ref: ${comparison.reference_key}`})
                </span>
              ) : null}
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wider text-text-muted">Vocal steadiness</p>
            <p className="text-[13px] text-text-secondary mt-0.5">{comparison.vocal_stability_score}%</p>
          </div>
        </div>
      </div>

      {/* Timestamped Differences & Improvement Areas */}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="card-title !mb-0">Sections Differing From Reference</p>
              <p className="text-[11px] text-text-faint mt-0.5">Click any section to hear that moment in your recording</p>
            </div>
            <span className="text-[11px] text-text-soft shrink-0">{comparison.difference_segments.length} found</span>
          </div>
          {comparison.difference_segments.length === 0 ? (
            <p className="text-[13px] text-text-dim py-6 text-center">
              No major pitch or tempo deviations from the reference performance detected.
            </p>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {comparison.difference_segments.map((seg, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => onPlaySegment?.(seg.start_time, seg.end_time)}
                  className={`w-full text-left p-2.5 rounded-md border border-border bg-bg-input flex items-start justify-between gap-3 ${
                    onPlaySegment ? "cursor-pointer hover:border-accent transition-colors" : ""
                  }`}
                >
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-[11px] font-mono text-accent">{seg.timestamp_label}</span>
                      <span className="h-badge capitalize">{seg.type}</span>
                      <span
                        className="text-[10px] px-1.5 py-0.5 rounded capitalize"
                        style={{
                          color: seg.severity === "high" ? "#DFACAC" : "#EAE0C8",
                          background: seg.severity === "high" ? "rgba(184,121,121,0.22)" : "rgba(234,224,200,0.12)",
                          border: seg.severity === "high" ? "1px solid #B87979" : "1px solid rgba(234,224,200,0.28)",
                        }}
                      >
                        {seg.severity}
                      </span>
                    </div>
                    <p className="text-[12px] text-text-secondary">{seg.description}</p>
                  </div>
                  {onPlaySegment && (
                    <span className="text-[11px] text-accent shrink-0 mt-0.5">▶ Play</span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <p className="card-title">Suggested Practice Focus</p>
          <ul className="space-y-2.5">
            {comparison.areas_for_improvement.map((area, i) => (
              <li key={i} className="flex items-start gap-2.5 text-[13px] text-text-secondary leading-relaxed">
                <span className="w-1.5 h-1.5 rounded-full bg-accent mt-2 shrink-0" />
                <span>{area}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Progressive disclosure for detailed pitch contour & waveform charts */}
      <div className="flex items-center justify-between rounded-lg border border-border bg-bg-card px-4 py-3">
        <div>
          <p className="text-[13px] font-medium text-text-secondary">Detailed Pitch &amp; Waveform Visualisation</p>
          <p className="text-[11px] text-text-dim">
            Inspect frame-by-frame pitch curves and side-by-side waveforms against the teacher&apos;s track
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCharts((v) => !v)}
          className="btn-secondary !py-1.5 !px-3.5 !text-[12px] shrink-0"
        >
          {showCharts ? "Hide charts" : "Show charts"}
        </button>
      </div>

      {showCharts && (
        <div className="space-y-5">
          <ComparisonPitchGraph
            alignedData={comparison.aligned_pitch_comparison}
            segments={comparison.difference_segments}
          />
          <ComparisonWaveform
            refWaveform={comparison.reference_waveform}
            stuWaveform={comparison.student_waveform}
            refDuration={comparison.reference_duration_seconds || 0}
            stuDuration={comparison.student_duration_seconds || 0}
            segments={comparison.difference_segments}
            comments={comments}
            onSeekStudent={onPlaySegment ? (sec) => onPlaySegment(sec) : undefined}
          />
        </div>
      )}
    </div>
  );
}
