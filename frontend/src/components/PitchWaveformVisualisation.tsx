import { useState } from "react";
import type { TimestampObservation } from "../types/analysis";
import type { AlignedPitchPoint, DifferenceSegment, FeedbackComment } from "../types/education";
import ComparisonPitchGraph from "./ComparisonPitchGraph";
import ComparisonWaveform from "./ComparisonWaveform";
import WaveformViewer from "./WaveformViewer";

interface SoloMistake {
  time_seconds: number;
  severity: "low" | "medium" | "high";
  type: string;
}

interface PitchWaveformVisualisationProps {
  mode: "comparison" | "solo";
  subtitle?: string;
  defaultExpanded?: boolean;
  // Comparison mode props
  hasReferenceTrack?: boolean;
  referenceStatus?: string | null;
  referenceError?: string | null;
  alignedPitchData?: AlignedPitchPoint[];
  refWaveform?: { time: number; amp: number }[];
  stuWaveform?: { time: number; amp: number }[];
  refDuration?: number;
  stuDuration?: number;
  segments?: DifferenceSegment[];
  observations?: TimestampObservation[];
  comments?: FeedbackComment[];
  selectedSegment?: DifferenceSegment | null;
  onSelectSegment?: (segment: DifferenceSegment) => void;
  onSeekStudent?: (seconds: number) => void;
  // Solo mode props
  pitchData?: { time: number; freq: number; confidence?: number; note?: string }[];
  waveformData?: { time: number; amp: number }[];
  mistakes?: SoloMistake[];
  duration?: number;
}

export default function PitchWaveformVisualisation({
  mode,
  subtitle,
  defaultExpanded = true,
  hasReferenceTrack = true,
  referenceStatus = null,
  referenceError = null,
  alignedPitchData = [],
  refWaveform = [],
  stuWaveform = [],
  refDuration = 0,
  stuDuration = 0,
  segments = [],
  observations = [],
  comments = [],
  selectedSegment,
  onSelectSegment,
  onSeekStudent,
  pitchData = [],
  waveformData = [],
  mistakes = [],
  duration = 0,
}: PitchWaveformVisualisationProps) {
  const [showCharts, setShowCharts] = useState(defaultExpanded);

  const hasComparisonData =
    alignedPitchData.length > 0 || refWaveform.length > 0 || stuWaveform.length > 0 || !hasReferenceTrack;
  const hasSoloData = pitchData.length > 0 || waveformData.length > 0 || duration > 0;

  if (mode === "comparison" && !hasComparisonData) return null;
  if (mode === "solo" && !hasSoloData) return null;

  const defaultSubtitle =
    mode === "comparison"
      ? "Inspect frame-by-frame pitch curves and side-by-side waveforms against the teacher's track"
      : "Inspect reference-vs-student pitch alignment status alongside your waveform";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-bg-card px-4 py-3">
        <div>
          <p className="text-[13px] font-medium text-text-secondary">
            Detailed Pitch &amp; Waveform Visualisation
          </p>
          <p className="text-[11px] text-text-dim">{subtitle || defaultSubtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => setShowCharts((v) => !v)}
          className="btn-secondary !py-1.5 !px-3.5 !text-[12px] shrink-0"
        >
          {showCharts ? "Hide charts" : "Show charts"}
        </button>
      </div>

      {showCharts &&
        (mode === "comparison" ? (
          <div className="space-y-5">
            <ComparisonPitchGraph
              alignedData={alignedPitchData}
              segments={segments}
              observations={observations}
              hasReferenceTrack={hasReferenceTrack}
              referenceStatus={referenceStatus}
              referenceError={referenceError}
              selectedSegment={selectedSegment}
              onSelectSegment={onSelectSegment}
              onSeekStudent={onSeekStudent}
            />
            <ComparisonWaveform
              refWaveform={refWaveform}
              stuWaveform={stuWaveform}
              refDuration={refDuration}
              stuDuration={stuDuration}
              segments={segments}
              comments={comments}
              selectedSegment={selectedSegment}
              onSeekStudent={onSeekStudent}
              onSelectSegment={onSelectSegment}
            />
          </div>
        ) : (
          <div className="space-y-5">
            <ComparisonPitchGraph
              alignedData={[]}
              segments={[]}
              observations={observations}
              hasReferenceTrack={hasReferenceTrack}
              referenceStatus={referenceStatus}
              referenceError={referenceError}
              onSeekStudent={onSeekStudent}
            />
            <div className="card space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <p className="card-title !mb-0">Waveform Comparison</p>
                <span className="text-[11px] text-text-faint">
                  Shaded regions indicate pipeline-flagged moments
                </span>
              </div>
              <WaveformViewer
                duration={Math.max(duration, 1)}
                mistakes={mistakes}
                waveformData={waveformData}
              />
            </div>
          </div>
        ))}
    </div>
  );
}
