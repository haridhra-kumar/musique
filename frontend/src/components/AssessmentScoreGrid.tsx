import ScoreGauge from "./ScoreGauge";

interface AssessmentScoreGridProps {
  overallScore?: number | null;
  pitchScore?: number | null;
  rhythmScore?: number | null;
  tempoScore?: number | null;
  overallLabel?: string;
  size?: number;
  className?: string;
}

export default function AssessmentScoreGrid({
  overallScore,
  pitchScore,
  rhythmScore,
  tempoScore,
  overallLabel = "Overall Match",
  size = 115,
  className = "",
}: AssessmentScoreGridProps) {
  const gapClass = size <= 96 ? "gap-3" : "gap-4";
  return (
    <div className={`grid grid-cols-2 sm:grid-cols-4 ${gapClass} ${className}`.trim()}>
      <ScoreGauge score={overallScore} label={overallLabel} size={size} />
      <ScoreGauge score={pitchScore} label="Pitch Accuracy" size={size} />
      <ScoreGauge score={rhythmScore} label="Rhythm Accuracy" size={size} />
      <ScoreGauge score={tempoScore} label="Tempo Match" size={size} />
    </div>
  );
}
