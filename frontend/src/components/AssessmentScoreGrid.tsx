import ScoreGauge from "./ScoreGauge";

interface AssessmentScoreGridProps {
  overallScore?: number | null;
  pitchScore?: number | null;
  rhythmScore?: number | null;
  tempoScore?: number | null;
  size?: number;
  className?: string;
}

export default function AssessmentScoreGrid({
  overallScore,
  pitchScore,
  rhythmScore,
  tempoScore,
  size = 115,
  className = "",
}: AssessmentScoreGridProps) {
  const gapClass = size <= 96 ? "gap-3" : "gap-4";
  return (
    <div className={`grid grid-cols-2 sm:grid-cols-4 ${gapClass} ${className}`.trim()}>
      <ScoreGauge score={overallScore} label="Overall Match" size={size} />
      <ScoreGauge score={pitchScore} label="Pitch Accuracy" size={size} />
      <ScoreGauge score={rhythmScore} label="Rhythm Accuracy" size={size} />
      <ScoreGauge score={tempoScore} label="Tempo Match" size={size} />
    </div>
  );
}
