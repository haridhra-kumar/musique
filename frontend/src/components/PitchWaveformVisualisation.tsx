import { useState } from "react";
import type { AlignedPitchPoint, DifferenceSegment, FeedbackComment } from "../types/education";
import ComparisonPitchGraph from "./ComparisonPitchGraph";
import ComparisonWaveform from "./ComparisonWaveform";
import PitchGraph from "./PitchGraph";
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
  alignedPitchData?: AlignedPitchPoint[];
  refWaveform?: { time: number; amp: number }[];
  stuWaveform?: { time: number; amp: number }[];
  refDuration?: number;
  stuDuration?: number;
  segments?: DifferenceSegment[];
  comments?: FeedbackComment[];
  onSeekStudent?: (seconds: number) => void;
  // Solo mode props
  pitchData?: { time: number; freq: number; confidence?: number; note?: string }[];
  mistakes?: SoloMistake[];
  duration?: number;
}

export default function PitchWaveformVisualisation({
  mode,
  subtitle,
  defaultExpanded = true,
  alignedPitchData = [],
  refWaveform = [],
  stuWaveform = [],
  refDuration = 0,
  stuDuration = 0,
  segments = [],
  comments = [],
  onSeekStudent,
  pitchData = [],
  mistakes = [],
  duration = 0,
}: PitchWaveformVisualisationProps) {
  const [showCharts, setShowCharts] = useState(defaultExpanded);

  const hasComparisonData =
    alignedPitchData.length > 0 || refWaveform.length > 0 || stuWaveform.length > 0;
  const hasSoloData = pitchData.length > 0 || duration > 0;

  if (mode === "comparison" && !hasComparisonData) return null;
  if (mode === "solo" && !hasSoloData) return null;

  const defaultSubtitle =
    mode === "comparison"
      ? "Inspect frame-by-frame pitch curves and side-by-side waveforms against the teacher's track"
      : "Inspect your pitch contour alongside flagged waveform sections";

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
            <ComparisonPitchGraph alignedData={alignedPitchData} segments={segments} />
            <ComparisonWaveform
              refWaveform={refWaveform}
              stuWaveform={stuWaveform}
              refDuration={refDuration}
              stuDuration={stuDuration}
              segments={segments}
              comments={comments}
              onSeekStudent={onSeekStudent}
            />
          </div>
        ) : (
          <div className="space-y-5">
            <PitchGraph data={pitchData} mistakes={mistakes} />
            <div className="card space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <p className="card-title !mb-0">Waveform &amp; Section Markers</p>
                <span className="text-[11px] text-text-faint">
                  Shaded regions indicate pipeline-flagged moments
                </span>
              </div>
              <WaveformViewer
                duration={Math.max(duration, 1)}
                mistakes={mistakes}
                pitchData={pitchData}
              />
            </div>
          </div>
        ))}
    </div>
  );
}
