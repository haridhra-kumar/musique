import { useEffect, useRef } from "react";
import type { DifferenceSegment, FeedbackComment } from "../types/education";
import { formatSec } from "./SecureAudioPlayer";

interface ComparisonWaveformProps {
  refWaveform: { time: number; amp: number }[];
  stuWaveform: { time: number; amp: number }[];
  refDuration: number;
  stuDuration: number;
  segments?: DifferenceSegment[];
  comments?: FeedbackComment[];
  selectedSegment?: DifferenceSegment | null;
  onSeekStudent?: (seconds: number) => void;
  onSelectSegment?: (segment: DifferenceSegment) => void;
}

const TARGET_WAVEFORM_BARS = 56;

/**
 * Downsample real waveform energy bins by peak/mean envelope into crisp discrete blocks
 * without ever synthesizing amplitudes.
 */
function aggregateRealBins(bins: { time: number; amp: number }[], maxBars = TARGET_WAVEFORM_BARS): number[] {
  if (!bins || bins.length === 0) return [];
  const clean = bins.map((b) => (typeof b.amp === "number" && Number.isFinite(b.amp) ? Math.max(0, Math.min(1, b.amp)) : 0));
  if (clean.length <= maxBars) return clean;
  const out: number[] = [];
  const chunk = clean.length / maxBars;
  for (let i = 0; i < maxBars; i++) {
    const start = Math.floor(i * chunk);
    const end = Math.max(start + 1, Math.floor((i + 1) * chunk));
    let sum = 0;
    let peak = 0;
    for (let j = start; j < end && j < clean.length; j++) {
      sum += clean[j];
      if (clean[j] > peak) peak = clean[j];
    }
    const mean = sum / Math.max(1, end - start);
    out.push(0.6 * mean + 0.4 * peak);
  }
  return out;
}

export default function ComparisonWaveform({
  refWaveform,
  stuWaveform,
  refDuration,
  stuDuration,
  segments = [],
  comments = [],
  selectedSegment = null,
  onSeekStudent,
  onSelectSegment,
}: ComparisonWaveformProps) {
  const refCanvas = useRef<HTMLCanvasElement>(null);
  const stuCanvas = useRef<HTMLCanvasElement>(null);

  const hasRefBins = Boolean(refWaveform && refWaveform.length > 0);
  const hasStuBins = Boolean(stuWaveform && stuWaveform.length > 0);

  useEffect(() => {
    drawTrack(refCanvas.current, refWaveform, refDuration, "rgba(154,166,179,0.78)", [], [], null);
  }, [refWaveform, refDuration]);

  useEffect(() => {
    drawTrack(stuCanvas.current, stuWaveform, stuDuration, "rgba(20, 20, 20,0.88)", segments, comments, selectedSegment);
  }, [stuWaveform, stuDuration, segments, comments, selectedSegment]);

  const handleStudentClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (stuDuration <= 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const clickedTime = ratio * stuDuration;
    onSeekStudent?.(clickedTime);

    if (onSelectSegment && segments.length > 0) {
      const tolerance = Math.max(0.15, stuDuration * 0.015);
      const matched = segments.find(
        (s) => clickedTime >= s.start_time - tolerance && clickedTime <= s.end_time + tolerance
      );
      if (matched) {
        onSelectSegment(matched);
      }
    }
  };

  return (
    <div className="card space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="card-title !mb-0">Waveform Comparison</p>
        <span className="text-[11px] text-text-faint">
          Click student waveform to jump to timestamp · Click highlighted bands to open observation
        </span>
      </div>

      <div>
        <div className="flex items-center justify-between text-[11px] text-text-muted mb-1">
          <span>Teacher Reference</span>
          <span>{refDuration > 0 ? formatSec(refDuration) : "--"}</span>
        </div>
        {hasRefBins ? (
          <canvas
            ref={refCanvas}
            aria-label="Teacher reference audio waveform"
            className="w-full rounded-xl bg-[#F3EDE1] border border-border-soft"
            style={{ height: "68px" }}
          />
        ) : (
          <div className="w-full rounded-xl bg-[#F3EDE1] border border-border-soft flex items-center justify-center text-[11px] text-text-faint" style={{ height: "68px" }}>
            Reference waveform data unavailable for this track.
          </div>
        )}
      </div>

      <div>
        <div className="flex items-center justify-between text-[11px] text-[#3F7D52] font-medium mb-1">
          <span>Student Performance</span>
          <span>{stuDuration > 0 ? formatSec(stuDuration) : "--"}</span>
        </div>
        {hasStuBins ? (
          <canvas
            ref={stuCanvas}
            onClick={handleStudentClick}
            aria-label="Student performance audio waveform"
            className={`w-full rounded-xl bg-[#F3EDE1] border border-border-soft ${
              onSeekStudent || onSelectSegment ? "cursor-pointer" : ""
            }`}
            style={{ height: "78px" }}
          />
        ) : (
          <div className="w-full rounded-xl bg-[#F3EDE1] border border-border-soft flex items-center justify-center text-[11px] text-text-faint" style={{ height: "78px" }}>
            Student waveform data unavailable for this recording.
          </div>
        )}
      </div>

      {segments.length > 0 && onSelectSegment && (
        <div className="flex items-center justify-between flex-wrap gap-2 pt-1 border-t border-border-soft">
          <span className="text-[11px] text-text-muted">Flagged regions:</span>
          <div className="flex flex-wrap gap-1.5">
            {segments.map((seg, i) => {
              const isSelected =
                selectedSegment != null &&
                selectedSegment.start_time === seg.start_time &&
                selectedSegment.end_time === seg.end_time &&
                selectedSegment.type === seg.type;
              return (
                <button
                  key={i}
                  type="button"
                  onClick={() => {
                    onSeekStudent?.(seg.start_time);
                    onSelectSegment(seg);
                  }}
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-mono border transition-colors cursor-pointer ${
                    isSelected
                      ? "bg-[#D9541E] text-[#FFFDF7] border-[#D9541E]"
                      : "bg-[#D9541E]/12 text-[#B23A0E] border-[#D9541E]/35 hover:bg-[#D9541E]/22"
                  }`}
                >
                  {seg.timestamp_label} · {seg.type}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

function drawTrack(
  canvas: HTMLCanvasElement | null,
  bins: { time: number; amp: number }[],
  duration: number,
  barColor: string,
  segments: DifferenceSegment[],
  comments: FeedbackComment[],
  selectedSegment: DifferenceSegment | null
) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  if (rect.width === 0) return;
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  ctx.scale(dpr, dpr);

  const w = rect.width;
  const h = rect.height;
  ctx.clearRect(0, 0, w, h);

  const dur = Math.max(duration, 1);

  // Highlight automated difference segments
  segments.forEach((s) => {
    const x1 = (s.start_time / dur) * w;
    const x2 = Math.max(x1 + 6, (s.end_time / dur) * w);
    const isSelected =
      selectedSegment != null &&
      selectedSegment.start_time === s.start_time &&
      selectedSegment.end_time === s.end_time &&
      selectedSegment.type === s.type;
    ctx.fillStyle = isSelected
      ? "rgba(217, 84, 30, 0.42)"
      : s.severity === "high"
      ? "rgba(217, 84, 30, 0.28)"
      : "rgba(217, 84, 30, 0.16)";
    ctx.fillRect(x1, 0, x2 - x1, h);
    if (isSelected) {
      ctx.strokeStyle = "#D9541E";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(x1, 0.75, x2 - x1, h - 1.5);
    }
  });

  // Highlight teacher feedback comment ranges
  comments.forEach((c) => {
    const x1 = (c.start_seconds / dur) * w;
    const x2 = Math.max(x1 + 3, (c.end_seconds / dur) * w);
    ctx.fillStyle = "rgba(63, 125, 82, 0.85)";
    ctx.fillRect(x1, 0, x2 - x1, 4);
  });

  const bars = aggregateRealBins(bins);
  if (bars.length === 0) return;

  const centerY = h / 2;
  const slotW = w / bars.length;
  const gap = Math.max(1.5, Math.min(3, slotW * 0.16));
  const barW = Math.max(2, slotW - gap);
  ctx.fillStyle = barColor;
  bars.forEach((amp, i) => {
    const x = i * slotW + gap / 2;
    const ampH = Math.max(5, amp * (h * 0.76));
    ctx.fillRect(x, centerY - ampH / 2, barW, ampH);
  });
}
