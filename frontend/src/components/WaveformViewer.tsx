import { useEffect, useRef } from "react";

interface Mistake {
  time_seconds: number;
  start_time?: number;
  end_time?: number;
  severity: "low" | "medium" | "high";
  type: string;
}

interface WaveformViewerProps {
  duration: number;
  mistakes: Mistake[];
  waveformData?: { time: number; amp: number }[];
}

export default function WaveformViewer({
  duration,
  mistakes,
  waveformData = [],
}: WaveformViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const hasRealWaveform = Boolean(waveformData && waveformData.length > 0 && duration > 0);

  useEffect(() => {
    if (!hasRealWaveform) return;
    const canvas = canvasRef.current;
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

    const bgGrad = ctx.createLinearGradient(0, 0, w, 0);
    bgGrad.addColorStop(0, "rgba(243, 237, 225,0.95)");
    bgGrad.addColorStop(0.5, "rgba(255, 253, 247,0.95)");
    bgGrad.addColorStop(1, "rgba(243, 237, 225,0.95)");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);

    const severityColors: Record<string, string> = {
      low: "rgba(63, 125, 82,0.18)",
      medium: "rgba(20, 20, 20,0.14)",
      high: "rgba(217, 84, 30,0.28)",
    };

    mistakes.forEach((m) => {
      const hasSpan =
        typeof m.start_time === "number" &&
        typeof m.end_time === "number" &&
        m.end_time > m.start_time;
      const startSec = hasSpan ? m.start_time! : Math.max(0, m.time_seconds - 1);
      const endSec = hasSpan ? m.end_time! : Math.min(duration, m.time_seconds + 1);
      const x1 = (startSec / duration) * w;
      const x2 = (endSec / duration) * w;
      const regionW = Math.max(8, x2 - x1);
      const x = hasSpan ? x1 : (m.time_seconds / duration) * w - regionW / 2;

      ctx.fillStyle = severityColors[m.severity] || severityColors.low;
      ctx.fillRect(x, 0, regionW, h);
      ctx.strokeStyle =
        m.severity === "high" ? "rgba(217, 84, 30,0.65)" : "rgba(63, 125, 82,0.45)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x1, 0);
      ctx.lineTo(x1, h);
      ctx.stroke();
    });

    const centerY = h / 2;
    const barCount = Math.min(72, waveformData.length);
    const step = waveformData.length / barCount;
    const slotW = w / barCount;
    const gap = Math.max(1.5, Math.min(2.5, slotW * 0.16));
    const barW = Math.max(2, slotW - gap);

    ctx.fillStyle = "rgba(20, 20, 20, 0.85)";
    for (let i = 0; i < barCount; i++) {
      const start = Math.floor(i * step);
      const end = Math.max(start + 1, Math.floor((i + 1) * step));
      let peak = 0;
      let sum = 0;
      for (let j = start; j < end && j < waveformData.length; j++) {
        const amp = Number.isFinite(waveformData[j].amp)
          ? Math.max(0, Math.min(1, waveformData[j].amp))
          : 0;
        sum += amp;
        if (amp > peak) peak = amp;
      }
      const mean = sum / Math.max(1, end - start);
      const ampVal = 0.6 * mean + 0.4 * peak;
      const ampH = Math.max(4, ampVal * (h * 0.72));
      const x = i * slotW + gap / 2;
      ctx.fillRect(x, centerY - ampH / 2, barW, ampH);
    }

    ctx.strokeStyle = "rgba(20, 20, 20,0.22)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, centerY);
    ctx.lineTo(w, centerY);
    ctx.stroke();

    ctx.fillStyle = "#6E6A60";
    ctx.font = "10px Inter, sans-serif";
    const interval = duration > 120 ? 30 : duration > 60 ? 15 : duration > 30 ? 10 : 5;
    for (let t = 0; t <= duration; t += interval) {
      const x = (t / duration) * w;
      ctx.fillText(
        `${Math.floor(t / 60)}:${(t % 60).toString().padStart(2, "0")}`,
        x + 2,
        h - 4
      );
      ctx.strokeStyle = "rgba(20, 20, 20,0.06)";
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
  }, [duration, hasRealWaveform, mistakes, waveformData]);

  return (
    <div className="card p-5">
      <p className="section-label mb-3">Waveform Overview</p>
      {hasRealWaveform ? (
        <>
          <canvas
            ref={canvasRef}
            aria-label="Audio waveform amplitude overview"
            className="w-full rounded-xl border border-border-soft"
            style={{ height: "100px" }}
          />
          <div className="flex items-center gap-4 mt-2.5 text-[10px] text-text-muted">
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm" style={{ background: "#3F7D52" }} /> Low
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm" style={{ background: "#141414" }} /> Medium
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm" style={{ background: "#D9541E" }} /> High
            </span>
          </div>
        </>
      ) : (
        <div
          className="w-full rounded-xl border border-border-soft bg-[#F3EDE1] flex items-center justify-center text-[12px] text-text-faint"
          style={{ height: "100px" }}
        >
          Stored waveform amplitude data is unavailable for this recording.
        </div>
      )}
    </div>
  );
}
