import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TimestampObservation } from "../types/analysis";
import type { AlignedPitchPoint, DifferenceSegment } from "../types/education";
import { formatSec } from "./SecureAudioPlayer";

interface ComparisonPitchGraphProps {
  alignedData: AlignedPitchPoint[];
  segments?: DifferenceSegment[];
  observations?: TimestampObservation[];
  hasReferenceTrack?: boolean;
  referenceStatus?: string | null;
  referenceError?: string | null;
  selectedSegment?: DifferenceSegment | null;
  onSelectSegment?: (segment: DifferenceSegment) => void;
  onSeekStudent?: (seconds: number) => void;
}

interface SanitizedContourPoint {
  time: number;
  ref_freq: number | null;
  student_freq: number | null;
  ref_note?: string;
  student_note?: string;
  cents_diff?: number;
}

function isValidHz(freq: unknown): freq is number {
  return typeof freq === "number" && Number.isFinite(freq) && freq >= 40 && freq <= 2000;
}

/**
 * Normalize aligned frames so unvoiced/invalid estimates become `null` and gaps
 * across silent rests insert an explicit break instead of drawing straight lines.
 */
function buildChartSeries(alignedData: AlignedPitchPoint[]): SanitizedContourPoint[] {
  const sorted = [...alignedData]
    .filter((d) => typeof d.time === "number" && Number.isFinite(d.time) && d.time >= 0)
    .sort((a, b) => a.time - b.time);

  if (sorted.length === 0) return [];

  const deltas: number[] = [];
  for (let i = 1; i < sorted.length; i++) {
    const dt = sorted[i].time - sorted[i - 1].time;
    if (dt > 0) deltas.push(dt);
  }
  deltas.sort((a, b) => a - b);
  const medianStep = deltas.length > 0 ? deltas[Math.floor(deltas.length / 2)] : 0.08;
  const gapThreshold = Math.max(0.35, medianStep * 3.5);

  const series: SanitizedContourPoint[] = [];
  for (let i = 0; i < sorted.length; i++) {
    const pt = sorted[i];
    if (i > 0 && pt.time - sorted[i - 1].time > gapThreshold) {
      series.push({
        time: Number(((sorted[i - 1].time + pt.time) / 2).toFixed(3)),
        ref_freq: null,
        student_freq: null,
      });
    }
    series.push({
      time: pt.time,
      ref_freq: isValidHz(pt.ref_freq) ? pt.ref_freq : null,
      student_freq: isValidHz(pt.student_freq) ? pt.student_freq : null,
      ref_note: pt.ref_note,
      student_note: pt.student_note,
      cents_diff: pt.cents_diff,
    });
  }
  return series;
}

function ContourTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: SanitizedContourPoint }>;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;

  const hasDiff = typeof pt.cents_diff === "number" && Number.isFinite(pt.cents_diff);
  const roundedCents = hasDiff ? Math.round(pt.cents_diff!) : 0;

  return (
    <div
      className="rounded-xl px-3 py-2 shadow-sm text-[11px] space-y-1"
      style={{
        background: "#FFFDF7",
        border: "1px solid rgba(20, 20, 20, 0.22)",
        color: "#2A2A2A",
      }}
    >
      <p className="font-mono font-semibold text-[#141414]">Time: {formatSec(pt.time)}</p>
      <p className="flex items-center justify-between gap-4">
        <span className="text-[#6E6A60]">Teacher reference</span>
        <span className="font-medium text-[#141414]">
          {pt.ref_freq != null ? `${Math.round(pt.ref_freq)} Hz${pt.ref_note ? ` (${pt.ref_note})` : ""}` : "Unvoiced"}
        </span>
      </p>
      <p className="flex items-center justify-between gap-4">
        <span className="text-[#3F7D52] font-medium">Student voice</span>
        <span className="font-medium text-[#141414]">
          {pt.student_freq != null
            ? `${Math.round(pt.student_freq)} Hz${pt.student_note ? ` (${pt.student_note})` : ""}`
            : "Unvoiced"}
        </span>
      </p>
      {hasDiff && pt.ref_freq != null && pt.student_freq != null && (
        <p className="text-[10px] text-[#B23A0E] pt-0.5 border-t border-black/10">
          Deviation:{" "}
          {roundedCents === 0
            ? "On target (0 cents)"
            : `${Math.abs(roundedCents)} cents ${roundedCents > 0 ? "sharp" : "flat"}`}
        </p>
      )}
    </div>
  );
}

export default function ComparisonPitchGraph({
  alignedData,
  segments = [],
  observations = [],
  hasReferenceTrack = true,
  referenceStatus = null,
  referenceError = null,
  selectedSegment,
  onSelectSegment,
  onSeekStudent,
}: ComparisonPitchGraphProps) {
  const [internalSelected, setInternalSelected] = useState<DifferenceSegment | null>(null);
  const activeSegment = selectedSegment !== undefined ? selectedSegment : internalSelected;

  const chartData = buildChartSeries(alignedData || []);
  const freqs = chartData
    .flatMap((d) => [d.ref_freq, d.student_freq])
    .filter((f): f is number => f != null && f > 0);
  const hasRefValues = chartData.some((d) => d.ref_freq != null);
  const hasStudentValues = chartData.some((d) => d.student_freq != null);

  if (!hasReferenceTrack || chartData.length === 0 || freqs.length === 0 || !hasRefValues || !hasStudentValues) {
    const isRefFailed = hasReferenceTrack && referenceStatus === "failed";
    const isRefPending = hasReferenceTrack && (referenceStatus === "processing" || referenceStatus === "pending");
    const badgeLabel = isRefFailed ? "Analysis failed" : isRefPending ? "Analyzing reference" : "Unavailable";
    const reason = !hasReferenceTrack
      ? "Reference pitch data is unavailable for this recording, so Reference vs. Student pitch contour cannot be plotted."
      : isRefFailed
      ? referenceError || "Teacher reference audio analysis failed, so aligned pitch contour could not be generated."
      : isRefPending
      ? "Teacher reference track is still being analyzed; aligned pitch contour will appear once analysis completes."
      : !hasRefValues
      ? "Reference pitch contour data was not detected cleanly in the teacher track."
      : "Insufficient voiced pitch frames to render Reference vs. Student pitch contour.";
    return (
      <div className="card space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <p className="card-title !mb-0">Reference vs. Student Pitch Contour</p>
          <span className="h-badge">{badgeLabel}</span>
        </div>
        <div className="rounded-2xl border border-border-soft bg-[#F3EDE1] py-10 px-6 text-center">
          <p className="text-[13px] text-text-muted max-w-xl mx-auto">{reason}</p>
        </div>
      </div>
    );
  }

  const minFreq = Math.max(50, Math.min(...freqs) * 0.85);
  const maxFreq = Math.min(1200, Math.max(...freqs) * 1.15);
  const pitchSegs = segments.filter((s) => s.type === "pitch");

  const minT = chartData[0].time;
  const maxT = chartData[chartData.length - 1].time;

  const findSegmentAtTime = (t: number) =>
    pitchSegs.find((seg) => t >= seg.start_time - 0.15 && t <= seg.end_time + 0.15) ||
    segments.find((seg) => t >= seg.start_time - 0.15 && t <= seg.end_time + 0.15);

  const matchObservation = (seg: DifferenceSegment | null) => {
    if (!seg || observations.length === 0) return null;
    return (
      observations.find(
        (obs) =>
          Math.abs(obs.start_time - seg.start_time) <= 0.6 ||
          obs.timestamp_label === seg.timestamp_label
      ) ?? null
    );
  };

  const selectDivergence = (seg: DifferenceSegment) => {
    setInternalSelected(seg);
    onSelectSegment?.(seg);
  };

  const matchedObs = matchObservation(activeSegment ?? null);

  return (
    <div className="card space-y-3">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <p className="card-title !mb-0">Reference vs. Student Pitch Contour</p>
        <div className="flex items-center gap-4 text-[11px] text-text-muted flex-wrap">
          <span className="flex items-center gap-1.5">
            <span className="w-3.5 border-t-2 border-dashed border-[#8A8476]" />
            Teacher reference
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3.5 h-0.5 bg-[#3F7D52]" />
            Student voice
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-2 rounded-sm bg-[#D9541E]" />
            Divergence
          </span>
        </div>
      </div>

      <div className="h-[300px] md:h-[360px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={chartData}
            margin={{ top: 10, right: 16, left: 4, bottom: 8 }}
            style={onSeekStudent || onSelectSegment ? { cursor: "pointer" } : undefined}
            onClick={(state) => {
              if (!state) return;
              const rawState = state as {
                activeLabel?: number | string;
                activePayload?: Array<{ payload?: SanitizedContourPoint }>;
              };
              const labelTime =
                rawState.activeLabel != null
                  ? Number(rawState.activeLabel)
                  : rawState.activePayload?.[0]?.payload?.time;
              if (labelTime == null || !Number.isFinite(labelTime)) return;

              const hit = findSegmentAtTime(labelTime);
              if (hit) {
                selectDivergence(hit);
                if (!onSelectSegment) {
                  onSeekStudent?.(labelTime);
                }
                return;
              }
              onSeekStudent?.(labelTime);
            }}
          >
            <CartesianGrid stroke="#EFE8DA" />
            <XAxis
              dataKey="time"
              type="number"
              domain={["dataMin", "dataMax"]}
              tickFormatter={formatSec}
              stroke="#E6DECD"
              tick={{ fontSize: 11, fill: "#6E6A60" }}
              minTickGap={35}
            />
            <YAxis
              domain={[minFreq, maxFreq]}
              stroke="#E6DECD"
              tick={{ fontSize: 11, fill: "#6E6A60" }}
              tickFormatter={(v: number) => `${Math.round(v)}Hz`}
              width={52}
            />
            <Tooltip content={<ContourTooltip />} />
            {pitchSegs.map((seg, i) => {
              const x1 = Math.max(minT, seg.start_time);
              const x2 = Math.min(maxT, seg.end_time);
              if (x2 <= x1) return null;
              const isSelected =
                activeSegment != null &&
                activeSegment.start_time === seg.start_time &&
                activeSegment.end_time === seg.end_time &&
                activeSegment.type === seg.type;
              return (
                <ReferenceArea
                  key={i}
                  x1={x1}
                  x2={x2}
                  fill="#D9541E"
                  fillOpacity={isSelected ? 0.34 : seg.severity === "high" ? 0.24 : 0.14}
                  stroke="#D9541E"
                  strokeWidth={isSelected ? 1.5 : 1}
                  strokeOpacity={isSelected ? 0.85 : 0.45}
                  onClick={() => selectDivergence(seg)}
                  style={{ cursor: "pointer" }}
                />
              );
            })}
            <Line
              type="monotone"
              dataKey="ref_freq"
              stroke="#8A8476"
              strokeWidth={1.6}
              strokeDasharray="5 3"
              dot={false}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="student_freq"
              stroke="#3F7D52"
              strokeWidth={1.9}
              dot={false}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {pitchSegs.length > 0 && (
        <div className="flex items-center justify-between flex-wrap gap-2 pt-1">
          <span className="text-[11px] text-text-faint">
            Click anywhere on the contour to jump in the recording, or click a divergence region to inspect its observation:
          </span>
          <div className="flex flex-wrap gap-1.5">
            {pitchSegs.map((seg, i) => {
              const isSelected =
                activeSegment != null &&
                activeSegment.start_time === seg.start_time &&
                activeSegment.end_time === seg.end_time;
              return (
                <button
                  key={i}
                  type="button"
                  onClick={() => selectDivergence(seg)}
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-mono border transition-colors cursor-pointer ${
                    isSelected
                      ? "bg-[#D9541E] text-[#FFFDF7] border-[#D9541E]"
                      : "bg-[#D9541E]/12 text-[#B23A0E] border-[#D9541E]/35 hover:bg-[#D9541E]/22"
                  }`}
                >
                  ▶ {seg.timestamp_label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {activeSegment && (
        <div className="rounded-2xl border border-[#D9541E]/45 bg-[#D9541E]/8 p-3.5 space-y-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-[11px] font-semibold text-[#B23A0E]">
                {activeSegment.timestamp_label}
              </span>
              <span className="h-badge capitalize">{matchedObs?.issue_type || activeSegment.type}</span>
              {(matchedObs?.measured_deviation || activeSegment.avg_cents_diff != null) && (
                <span className="text-[11px] font-medium text-[#B23A0E]">
                  {matchedObs?.measured_deviation ||
                    `${Math.abs(Math.round(activeSegment.avg_cents_diff!))} cents ${
                      activeSegment.avg_cents_diff! > 0 ? "sharp" : "flat"
                    }`}
                </span>
              )}
            </div>
            {onSeekStudent && (
              <button
                type="button"
                onClick={() => onSeekStudent(activeSegment.start_time)}
                className="px-2.5 py-0.5 rounded-full bg-[#141414] text-[#FFFDF7] font-mono text-[11px] hover:bg-[#D9541E] transition-colors cursor-pointer"
              >
                ▶ Listen at {formatSec(activeSegment.start_time)}
              </button>
            )}
          </div>
          <p className="text-[12px] text-text-secondary leading-relaxed">
            {matchedObs?.explanation || activeSegment.description}
          </p>
          {matchedObs?.correction_suggestion && (
            <p className="text-[12px] text-[#3F7D52] leading-relaxed">
              <span className="font-semibold">Try this: </span>
              {matchedObs.correction_suggestion}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
