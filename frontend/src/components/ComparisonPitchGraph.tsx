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
            <span className="w-3 h-0.5 bg-[#6E6A60]" />
            Teacher reference
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-[#3F7D52]" />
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
          <LineChart data={alignedData} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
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
            <Tooltip
              contentStyle={{
                background: "#FFFDF7",
                border: "1px solid rgba(20, 20, 20,0.22)",
                borderRadius: "12px",
                color: "#2A2A2A",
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
            {pitchSegs.map((seg, i) => {
              const minT = alignedData[0]?.time ?? 0;
              const maxT = alignedData[alignedData.length - 1]?.time ?? seg.end_time;
              const x1 = Math.max(minT, seg.start_time);
              const x2 = Math.min(maxT, seg.end_time);
              if (x2 <= x1) return null;
              return (
                <ReferenceArea
                  key={i}
                  x1={x1}
                  x2={x2}
                  fill="#D9541E"
                  fillOpacity={seg.severity === "high" ? 0.24 : 0.14}
                  stroke="#D9541E"
                  strokeOpacity={0.45}
                />
              );
            })}
            <Line
              type="monotone"
              dataKey="ref_freq"
              stroke="#6E6A60"
              strokeWidth={1.5}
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
    </div>
  );
}
