export type KeyMode = "exact_key" | "allow_octave" | "allow_transposition";

export interface MeasurementValidity {
  pitch_valid: boolean;
  vocal_stability_valid: boolean;
  key_valid: boolean;
  rhythm_valid: boolean;
  tempo_valid: boolean;
  dtw_valid?: boolean | null;
  aligned_points_count?: number | null;
  mean_pitch_confidence?: number | null;
  beat_confidence?: number | null;
  quality_warning: boolean;
  snr_db?: number | null;
}

export interface AttemptDelta {
  previous_id: string;
  previous_attempt_number?: number | null;
  previous_score: number;
  score_delta: number;
  pitch_delta?: number | null;
  rhythm_delta?: number | null;
  tempo_delta?: number | null;
}

export interface PerformanceExplanation {
  overall_summary: string;
  pitch_explanation: string;
  rhythm_explanation: string;
  tempo_explanation: string;
  reference_differences_summary?: string | null;
  strengths: string[];
  areas_to_improve: string[];
  confidence_note?: string | null;
}

export interface TimestampObservation {
  start_time: number;
  end_time: number;
  timestamp_label: string;
  issue_type: "pitch" | "rhythm" | "tempo" | "unclear";
  measured_deviation: string;
  explanation: string;
  correction_suggestion: string;
}

export interface PracticeRecommendation {
  priority: number;
  title: string;
  exercise: string;
  next_attempt_focus: string;
}

export interface TeacherInsights {
  summary: string;
  recurring_issues: string[];
  attention_needed: boolean;
  attention_reason?: string | null;
  suggested_next_lesson_topics: string[];
}

export interface AIAssessmentData {
  status: string;
  provider?: string | null;
  model?: string | null;
  prompt_version?: string | null;
  error_message?: string | null;
  generated_at?: string | null;
  performance_explanation?: PerformanceExplanation | null;
  timestamp_observations: TimestampObservation[];
  practice_recommendations: PracticeRecommendation[];
  teacher_insights?: TeacherInsights | null;
}

export interface AnalysisResult {
  id?: string;
  file_name?: string;
  overall_score: number;
  pitch_score: number;
  rhythm_score: number;
  tempo_score: number;
  vocal_stability_score: number;
  key_detected: string;
  octave_shift: number;
  tempo_bpm: number;
  quality_warning: boolean;
  snr_db: number;
  duration_seconds: number;
  mistakes: {
    timestamp: string;
    time_seconds: number;
    start_time?: number;
    end_time?: number;
    type: "pitch" | "rhythm" | "tempo" | "unclear";
    severity: "low" | "medium" | "high";
    description: string;
    confidence: number;
  }[];
  feedback_beginner: string;
  feedback_musician: string;
  processing_time_seconds: number;
  pitch_data: { time: number; freq: number; confidence: number; note: string }[];
  waveform_data?: { time: number; amp: number }[];
  rhythm_data: { tempo: number; beat_count: number; beat_confidence: number; tempo_curve: { time: number; bpm: number }[] };
  key_mode?: KeyMode;
  comparison?: import("./education").ComparisonData | null;
  reference_file_name?: string | null;
  validity?: MeasurementValidity | null;
  attempt_delta?: AttemptDelta | null;
  ai_assessment_status?: string;
  ai_assessment?: AIAssessmentData | null;
  created_at?: string;
}