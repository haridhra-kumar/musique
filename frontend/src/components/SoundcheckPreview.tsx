import { motion } from "framer-motion";
import AssessmentScoreGrid from "./AssessmentScoreGrid";
import {
  SOUNDCHECK_REAL_SAMPLE,
  type SoundcheckAssessmentData,
} from "../data/soundcheckSample";

interface SoundcheckPreviewProps {
  assessment?: SoundcheckAssessmentData;
}

function buildSvgContours(assessment: SoundcheckAssessmentData) {
  const pts = assessment.alignedPoints;
  if (!pts.length) {
    return { refPoints: "", stuPoints: "", band: null, maxTime: assessment.durationSeconds || 8 };
  }

  const maxTime = Math.max(pts[pts.length - 1].time, 1);
  const allFreqs = pts.flatMap((p) => [p.ref_freq, p.student_freq]).filter((f) => f > 0);
  const minF = Math.min(...allFreqs) * 0.94;
  const maxF = Math.max(...allFreqs) * 1.06;
  const spanF = Math.max(10, maxF - minF);

  const mapX = (t: number) => 8 + (t / maxTime) * 304;
  const mapY = (f: number) => 78 - ((f - minF) / spanF) * 62;

  const refPoints = pts.map((p) => `${mapX(p.time).toFixed(1)},${mapY(p.ref_freq).toFixed(1)}`).join(" ");
  const stuPoints = pts.map((p) => `${mapX(p.time).toFixed(1)},${mapY(p.student_freq).toFixed(1)}`).join(" ");

  const firstSeg = assessment.differenceSegments[0];
  const band = firstSeg
    ? {
        x1: Math.max(8, mapX(firstSeg.start_time) - 8),
        x2: Math.min(312, mapX(firstSeg.end_time) + 8),
        label: firstSeg.timestamp_label,
      }
    : null;

  return { refPoints, stuPoints, band, maxTime };
}

function formatDurationShort(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export default function SoundcheckPreview({
  assessment = SOUNDCHECK_REAL_SAMPLE,
}: SoundcheckPreviewProps) {
  const { refPoints, stuPoints, band } = buildSvgContours(assessment);

  return (
    <div
      className="rounded-[26px] border border-ink bg-ivory p-5 md:p-6 space-y-5 shadow-[0_14px_30px_-22px_rgba(20,20,20,0.55)]"
      aria-label="Preview of an independent Soundcheck vocal assessment result"
    >
      {/* Top Header */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <span aria-hidden="true" className="inline-block w-2.5 h-2.5 rotate-45 bg-ember" />
          <span className="text-[11px] uppercase tracking-[0.12em] font-semibold text-ink">
            Soundcheck Assessment
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-text-muted">
            {assessment.title} · {formatDurationShort(assessment.durationSeconds)}
          </span>
          <span className="text-[10px] font-medium px-2.5 py-0.5 rounded-full border border-ink bg-butter text-ink">
            Independent
          </span>
        </div>
      </div>

      {/* Four Consistent Circular Ring Charts */}
      <AssessmentScoreGrid
        overallScore={assessment.overallScore}
        pitchScore={assessment.pitchAccuracy}
        rhythmScore={assessment.rhythmAccuracy}
        tempoScore={assessment.tempoMatch}
        overallLabel="Overall Score"
        size={88}
      />

      {/* Reference vs Recorded Vocal Comparison */}
      <div className="rounded-2xl border border-border-soft bg-[#F3EDE1] p-3.5 space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <p className="text-[10px] uppercase tracking-wider font-semibold text-text-secondary">
            Reference vs Recorded Vocal
          </p>
          <div className="flex items-center gap-3 text-[10px] text-text-muted">
            <span className="flex items-center gap-1">
              <span className="inline-block w-3 border-t border-dashed border-[#6E6A60]" />
              Reference
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block w-3 h-0.5 rounded-full bg-[#3F7D52]" />
              Recorded
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block w-2 h-2 rounded-xs bg-[#D9541E]/35 border border-[#D9541E]" />
              Drift
            </span>
          </div>
        </div>
        <div className="h-24 w-full">
          <svg viewBox="0 0 320 90" className="w-full h-full" aria-hidden="true">
            {[20, 45, 70].map((y) => (
              <line
                key={y}
                x1="8"
                y1={y}
                x2="312"
                y2={y}
                stroke="rgba(20,20,20,0.08)"
                strokeWidth="1"
              />
            ))}
            {band && (
              <>
                <rect
                  x={band.x1}
                  y="6"
                  width={Math.max(18, band.x2 - band.x1)}
                  height="78"
                  rx="6"
                  fill="rgba(217, 84, 30, 0.16)"
                  stroke="rgba(217, 84, 30, 0.5)"
                  strokeWidth="1"
                />
                <text
                  x={(band.x1 + band.x2) / 2}
                  y="17"
                  textAnchor="middle"
                  fontSize="8.5"
                  fill="#B23A0E"
                  fontFamily="ui-monospace, monospace"
                >
                  {band.label}
                </text>
              </>
            )}
            {refPoints && (
              <polyline
                fill="none"
                stroke="#6E6A60"
                strokeWidth="1.6"
                strokeDasharray="4 3"
                strokeLinecap="round"
                points={refPoints}
              />
            )}
            {stuPoints && (
              <motion.polyline
                fill="none"
                stroke="#3F7D52"
                strokeWidth="2.3"
                strokeLinecap="round"
                initial={{ pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{ duration: 1.3, ease: "easeOut" }}
                points={stuPoints}
              />
            )}
          </svg>
        </div>
      </div>

      {/* Areas Needing Improvement + Suggested Practice Focus */}
      <div className="grid sm:grid-cols-2 gap-2.5">
        <div className="rounded-2xl border border-[#D9541E]/35 bg-[#D9541E]/8 p-3 space-y-1.5">
          <p className="text-[10px] uppercase tracking-wider font-semibold text-[#B23A0E]">
            Areas to improve
          </p>
          {assessment.areasToImprove.map((item, idx) => (
            <p key={idx} className="text-[11.5px] text-text-secondary leading-snug">
              {item}
            </p>
          ))}
        </div>
        <div className="rounded-2xl border border-[#3F7D52]/35 bg-[#3F7D52]/10 p-3 space-y-1.5">
          <p className="text-[10px] uppercase tracking-wider font-semibold text-[#3F7D52]">
            Suggested practice focus
          </p>
          {assessment.suggestedPracticeFocus.map((item, idx) => (
            <p key={idx} className="text-[11.5px] text-text-secondary leading-snug">
              {item}
            </p>
          ))}
        </div>
      </div>
    </div>
  );
}
