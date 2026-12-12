import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, ReferenceArea,
} from "recharts";

interface PitchDataPoint {
  time: number;
  freq: number;
  confidence?: number;
  note?: string;
}

interface PitchGraphProps {
  data: PitchDataPoint[];
  mistakes?: { time_seconds: number; type: string; severity?: string }[];
}

const noteFreqs: Record<string, number> = {
  C2: 65.41, D2: 73.42, E2: 82.41, F2: 87.31, G2: 98.0, A2: 110.0, B2: 123.47,
  C3: 130.81, D3: 146.83, E3: 164.81, F3: 174.61, G3: 196.0, A3: 220.0, B3: 246.94,
  C4: 261.63, D4: 293.66, E4: 329.63, F4: 349.23, G4: 392.0, A4: 440.0, B4: 493.88,
  C5: 523.25, D5: 587.33, E5: 659.25, F5: 698.46, G5: 783.99, A5: 880.0, B5: 987.77,
  C6: 1046.5,
};

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function PitchGraph({ data, mistakes = [] }: PitchGraphProps) {
  if (!data || data.length === 0) {
    return (
      <div className="card p-5 flex items-center justify-center h-56">
        <p className="text-sm text-text-muted">No pitch data available</p>
      </div>
    );
  }

  const maxPoints = 500;
  const step = Math.max(1, Math.floor(data.length / maxPoints));
  const rawSampled = data.filter((_, i) => i % step === 0);
  const validFreqs = rawSampled
    .filter((d) => typeof d.freq === "number" && Number.isFinite(d.freq) && d.freq >= 40 && d.freq <= 2000 && (d.confidence == null || d.confidence >= 0.35))
    .map((d) => d.freq);

  if (validFreqs.length === 0) {
    return (
      <div className="card p-5 flex items-center justify-center h-56">
        <p className="text-sm text-text-muted">Insufficient valid voiced pitch frames to plot pitch contour.</p>
      </div>
    );
  }

  const minFreq = Math.max(50, Math.min(...validFreqs) * 0.8);
  const maxFreq = Math.min(1200, Math.max(...validFreqs) * 1.2);

  const refNotes = Object.entries(noteFreqs)
    .filter(([, f]) => f >= minFreq && f <= maxFreq)
    .filter((_, i) => i % 2 === 0);

  const chartData: Array<{
    time: number;
    freq: number | null;
    confidence?: number;
    note?: string;
    timeLabel: string;
  }> = [];

  for (let i = 0; i < rawSampled.length; i++) {
    const d = rawSampled[i];
    if (i > 0 && d.time - rawSampled[i - 1].time > 0.45) {
      const midT = (rawSampled[i - 1].time + d.time) / 2;
      chartData.push({ time: midT, freq: null, timeLabel: formatTime(midT) });
    }
    const voiced =
      typeof d.freq === "number" &&
      Number.isFinite(d.freq) &&
      d.freq >= 40 &&
      d.freq <= 2000 &&
      (d.confidence == null || d.confidence >= 0.35);
    chartData.push({
      time: d.time,
      freq: voiced ? d.freq : null,
      confidence: d.confidence,
      note: d.note,
      timeLabel: formatTime(d.time),
    });
  }

  // Total time span, used to size the shaded drift band around each mistake
  const tSpan = rawSampled.length > 1 ? rawSampled[rawSampled.length - 1].time - rawSampled[0].time : 1;
  const bandHalf = Math.max(0.35, tSpan * 0.012); // seconds either side of the mistake
  const pitchMistakes = mistakes.filter((m) => m.type === "pitch");

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <p className="card-title !mb-0">Timestamped pitch map</p>
        <div className="flex items-center gap-4 text-[11px] text-text-muted">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full" style={{ background: "#141414" }} />
            Your voice
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full" style={{ background: "#8A8476" }} />
            Reference notes
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-4 h-1.5 rounded-sm" style={{ background: "#D9541E" }} />
            Drift zone
          </span>
        </div>
      </div>
      <div className="h-[340px] md:h-[440px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
            <CartesianGrid stroke="#EFE8DA" />
            <XAxis dataKey="time" type="number" domain={["dataMin", "dataMax"]} tickFormatter={formatTime} stroke="#E6DECD"
              tick={{ fontSize: 11, fill: "#6E6A60" }} axisLine={{ stroke: "#E6DECD" }} minTickGap={35} />
            <YAxis domain={[minFreq, maxFreq]} stroke="#E6DECD"
              tick={{ fontSize: 11, fill: "#6E6A60" }} axisLine={{ stroke: "#E6DECD" }}
              tickFormatter={(v: number) => `${Math.round(v)}Hz`} width={52} />
            <Tooltip contentStyle={{
              background: "#FFFDF7", border: "1px solid rgba(20, 20, 20,0.22)", borderRadius: "12px", color: "#2A2A2A", fontSize: "11px",
            }} formatter={(value: unknown, name: string) => {
              if (name === "freq" && typeof value === "number") return [`${Math.round(value)} Hz`, "Frequency"];
              return [String(value ?? ""), name];
            }} labelFormatter={(label: number) => formatTime(label)} />
            {refNotes.map(([note, freq]) => (
              <ReferenceLine key={note} y={freq} stroke="#8A8476" strokeDasharray="4 4" strokeOpacity={0.5}
                label={{ value: note, position: "left", fill: "#6E6A60", fontSize: 9 }} />
            ))}
            {pitchMistakes.map((m, i) => (
              <ReferenceArea
                key={`drift-${i}`}
                x1={m.time_seconds - bandHalf}
                x2={m.time_seconds + bandHalf}
                fill="#D9541E"
                fillOpacity={m.severity === "high" ? 0.28 : 0.16}
                stroke="#D9541E"
                strokeOpacity={0.45}
              />
            ))}
            <Line type="monotone" dataKey="freq" stroke="#141414" strokeWidth={1.7}
              dot={false} connectNulls={false} animationDuration={2000} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {pitchMistakes.length === 0 && (
        <p className="text-[11px] text-text-faint mt-3">No pitch drift detected — you stayed on the notes.</p>
      )}
    </div>
  );
}
