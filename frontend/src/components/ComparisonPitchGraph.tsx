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
import type { AlignedPitchPoint, DifferenceSegment } from "../types/education";
import { formatSec } from "./SecureAudioPlayer";

interface ComparisonPitchGraphProps {
  alignedData: AlignedPitchPoint[];
  segments?: DifferenceSegment[];
}

export default function ComparisonPitchGraph({
  alignedData,
  segments = [],
}: ComparisonPitchGraphProps) {
  if (!alignedData || alignedData.length === 0) {
    return (
      <div className="card flex items-center justify-center h-56">
        <p className="text-[13px] text-text-muted">
          Insufficient voiced pitch frames to render side-by-side pitch contour.
        </p>
      </div>
    );
  }

  const freqs = alignedData.flatMap((d) => [d.ref_freq, d.student_freq]).filter((f) => f > 0);
  const minFreq = Math.max(50, Math.min(...freqs) * 0.85);
  const maxFreq = Math.min(1200, Math.max(...freqs) * 1.15);

  const pitchSegs = segments.filter((s) => s.type === "pitch");

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <p className="card-title !mb-0">Reference vs. Student Pitch Contour</p>
        <div className="flex items-center gap-4 text-[11px] text-text-muted">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-[#697583]" />
            Teacher reference
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-[#9BAA9A]" />
            Student voice
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-2 rounded-sm bg-[#B87979]" />
            Divergence
          </span>
        </div>
      </div>

      <div className="h-[300px] md:h-[360px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={alignedData} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
            <CartesianGrid stroke="#273241" />
            <XAxis
              dataKey="time"
              tickFormatter={formatSec}
              stroke="#2E3A4A"
              tick={{ fontSize: 11, fill: "#8E9AA8" }}
              minTickGap={30}
            />
            <YAxis
              domain={[minFreq, maxFreq]}
              stroke="#2E3A4A"
              tick={{ fontSize: 11, fill: "#8E9AA8" }}
              tickFormatter={(v: number) => `${Math.round(v)}Hz`}
              width={52}
            />
            <Tooltip
              contentStyle={{
                background: "#171D25",
                border: "1px solid rgba(234,224,200,0.22)",
                borderRadius: "6px",
                color: "#F3EBDD",
                fontSize: "11px",
              }}
              labelFormatter={(label: number) => `Time: ${formatSec(label)}`}
              formatter={(value: unknown, name: string) => {
                const hz = typeof value === "number" ? `${Math.round(value)} Hz` : String(value);
                if (name === "ref_freq") return [hz, "Reference"];
                if (name === "student_freq") return [hz, "Student"];
                return [hz, name];
              }}
            />
            {pitchSegs.map((seg, i) => (
              <ReferenceArea
                key={i}
                x1={seg.start_time}
                x2={seg.end_time}
                fill="#B87979"
                fillOpacity={seg.severity === "high" ? 0.28 : 0.16}
                stroke="#B87979"
                strokeOpacity={0.45}
              />
            ))}
            <Line
              type="monotone"
              dataKey="ref_freq"
              stroke="#8E9AA8"
              strokeWidth={1.5}
              strokeDasharray="5 3"
              dot={false}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="student_freq"
              stroke="#9BAA9A"
              strokeWidth={1.9}
              dot={false}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
