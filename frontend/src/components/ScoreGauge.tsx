import { motion } from "framer-motion";

interface ScoreGaugeProps {
  score?: number | null;
  label: string;
  size?: number;
}

function getScoreRating(score: number): string {
  if (score >= 90) return "Excellent";
  if (score >= 80) return "Great";
  if (score >= 70) return "Good";
  if (score >= 60) return "Fair";
  return "Needs Improvement";
}

export default function ScoreGauge({ score, label, size = 130 }: ScoreGaugeProps) {
  const isAvailable = typeof score === "number" && Number.isFinite(score);
  const clamped = isAvailable ? Math.max(0, Math.min(100, Math.round(score))) : 0;

  const strokeWidth = size <= 96 ? 7 : 8;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const progress = isAvailable ? (clamped / 100) * circumference : 0;
  const compact = size <= 96;

  return (
    <div className="flex flex-col items-center gap-1.5">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" role="img" aria-label={`${label}: ${isAvailable ? `${clamped}% (${getScoreRating(clamped)})` : "Unavailable"}`}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="#EFE8DA"
            strokeWidth={strokeWidth}
          />
          {isAvailable && (
            <motion.circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="#141414"
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={circumference}
              initial={{ strokeDashoffset: circumference }}
              animate={{ strokeDashoffset: circumference - progress }}
              transition={{ duration: 0.9, ease: "easeOut", delay: 0.08 }}
            />
          )}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center px-3 text-center">
          <motion.span
            className={`${compact ? "text-[17px]" : "text-[22px]"} font-semibold leading-none ${
              isAvailable ? "text-[#141414]" : "text-[#8A8476]"
            }`}
            initial={{ opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.3, delay: 0.12 }}
          >
            {isAvailable ? clamped : "--"}
          </motion.span>
          <span
            className={`${compact ? "text-[8px]" : "text-[9px]"} mt-1 max-w-[78%] leading-[1.1] text-text-faint`}
          >
            {isAvailable ? getScoreRating(clamped) : "Unavailable"}
          </span>
        </div>
      </div>
      <span className="text-[11px] uppercase tracking-wider text-text-muted text-center">
        {label}
      </span>
    </div>
  );
}
