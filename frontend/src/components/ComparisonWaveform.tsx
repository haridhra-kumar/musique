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
  onSeekStudent?: (seconds: number) => void;
}

export default function ComparisonWaveform({
  refWaveform,
  stuWaveform,
  refDuration,
  stuDuration,
  segments = [],
  comments = [],
  onSeekStudent,
}: ComparisonWaveformProps) {
  const refCanvas = useRef<HTMLCanvasElement>(null);
  const stuCanvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    drawTrack(refCanvas.current, refWaveform, refDuration, "rgba(154,166,179,0.72)", [], []);
  }, [refWaveform, refDuration]);

  useEffect(() => {
    drawTrack(stuCanvas.current, stuWaveform, stuDuration, "rgba(20, 20, 20,0.85)", segments, comments);
  }, [stuWaveform, stuDuration, segments, comments]);

  const handleStudentClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!onSeekStudent || stuDuration <= 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    onSeekStudent(ratio * stuDuration);
  };

  return (
    <div className="card space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="card-title !mb-0">Waveform Comparison</p>
        <span className="text-[11px] text-text-faint">Click student waveform to jump to timestamp</span>
      </div>

      <div>
        <div className="flex items-center justify-between text-[11px] text-text-muted mb-1">
          <span>Teacher Reference</span>
          <span>{formatSec(refDuration)}</span>
        </div>
        <canvas ref={refCanvas} className="w-full rounded-xl bg-[#F3EDE1] border border-border-soft" style={{ height: "68px" }} />
      </div>

      <div>
        <div className="flex items-center justify-between text-[11px] text-[#3F7D52] font-medium mb-1">
          <span>Student Performance</span>
          <span>{formatSec(stuDuration)}</span>
        </div>
        <canvas
          ref={stuCanvas}
          onClick={handleStudentClick}
          className={`w-full rounded-xl bg-[#F3EDE1] border border-border-soft ${onSeekStudent ? "cursor-pointer" : ""}`}
          style={{ height: "78px" }}
        />
      </div>
    </div>
  );
}

function drawTrack(
  canvas: HTMLCanvasElement | null,
  bins: { time: number; amp: number }[],
  duration: number,
  barColor: string,
  segments: DifferenceSegment[],
  comments: FeedbackComment[]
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
    const x2 = Math.max(x1 + 4, (s.end_time / dur) * w);
    ctx.fillStyle = s.severity === "high" ? "rgba(217, 84, 30,0.32)" : "rgba(217, 84, 30,0.18)";
    ctx.fillRect(x1, 0, x2 - x1, h);
  });

  // Highlight teacher feedback comment ranges
  comments.forEach((c) => {
    const x1 = (c.start_seconds / dur) * w;
    const x2 = Math.max(x1 + 3, (c.end_seconds / dur) * w);
    ctx.fillStyle = "rgba(63, 125, 82,0.85)";
    ctx.fillRect(x1, 0, x2 - x1, 4);
  });

  const centerY = h / 2;
  if (bins && bins.length > 0) {
    const barW = Math.max(1.5, w / bins.length - 1);
    ctx.fillStyle = barColor;
    bins.forEach((b, i) => {
      const x = (i / bins.length) * w;
      const ampH = Math.max(2, b.amp * (h * 0.8));
      ctx.fillRect(x, centerY - ampH / 2, barW, ampH);
    });
  } else {
    ctx.strokeStyle = "rgba(20, 20, 20,0.16)";
    ctx.beginPath();
    ctx.moveTo(0, centerY);
    ctx.lineTo(w, centerY);
    ctx.stroke();
  }
}
