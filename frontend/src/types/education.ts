import type {
  AIAssessmentData,
  AttemptDelta,
  KeyMode,
  MeasurementValidity,
} from "./analysis";

export type UserRole = "student" | "teacher" | "org_admin";

export interface Organisation {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  join_code: string;
  member_role?: string | null;
  created_at: string;
}

export interface OrgMember {
  user_id: string;
  name: string;
  email: string;
  role: UserRole;
  status: string;
  joined_at: string;
  class_count: number;
}

export interface Invitation {
  id: string;
  organisation_id: string;
  class_id?: string | null;
  class_name?: string | null;
  email?: string | null;
  role: "teacher" | "student";
  code: string;
  status: string;
  created_at: string;
}

export interface OrgStats {
  teachers_count: number;
  students_count: number;
  classes_count: number;
  assignments_count: number;
  pending_reviews_count: number;
  total_submissions_count: number;
}

export interface ClassMemberPerson {
  id: string;
  name: string;
  email: string;
  joined_at?: string | null;
  submissions_count: number;
  completed_assignments: number;
  avg_score?: number | null;
}

export interface PracticeClass {
  id: string;
  organisation_id: string;
  name: string;
  description?: string | null;
  instrument_focus?: string | null;
  join_code: string;
  archived: boolean;
  teacher_count: number;
  student_count: number;
  assignment_count: number;
  teachers: ClassMemberPerson[];
  created_at: string;
}

export interface PracticeClassDetail extends PracticeClass {
  students: ClassMemberPerson[];
  assignments: AssignmentSummary[];
}

export interface ReferenceTrack {
  id: string;
  organisation_id: string;
  title: string;
  file_name: string;
  media_url: string;
  duration_seconds?: number | null;
  analysis_status: "processing" | "completed" | "failed";
  analysis_error?: string | null;
  key_detected?: string | null;
  tempo_bpm?: number | null;
  pitch_data: { time: number; freq: number; confidence: number; note: string }[];
  waveform_data: { time: number; amp: number }[];
  created_at: string;
}

export interface AssignmentSummary {
  id: string;
  title: string;
  instructions?: string | null;
  class_id?: string | null;
  class_name?: string | null;
  teacher_id: string;
  teacher_name?: string | null;
  reference_track_id?: string | null;
  reference_track_title?: string | null;
  due_date?: string | null;
  status: "draft" | "published" | "archived";
  effective_status: "draft" | "published" | "due_soon" | "completed" | "overdue" | "archived";
  target_mode: "class" | "selected_students";
  allow_resubmission: boolean;
  key_mode?: KeyMode;
  targeted_count: number;
  submitted_count: number;
  pending_review_count: number;
  reviewed_count: number;
  my_submission_id?: string | null;
  my_submission_status?: string | null;
  my_review_status?: string | null;
  my_score?: number | null;
  created_at: string;
  updated_at: string;
}

export interface AssignmentDetail extends AssignmentSummary {
  reference_track?: ReferenceTrack | null;
  target_student_ids: string[];
  my_submissions: SubmissionSummary[];
}

export interface FeedbackComment {
  id: string;
  submission_id: string;
  teacher_id: string;
  teacher_name?: string | null;
  start_seconds: number;
  end_seconds: number;
  comment_text: string;
  category: "pitch" | "rhythm" | "tempo" | "technique" | "praise" | "general";
  voice_media_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SubmissionSummary {
  id: string;
  assignment_id: string;
  assignment_title?: string | null;
  class_name?: string | null;
  student_id: string;
  student_name?: string | null;
  student_email?: string | null;
  analysis_id?: string | null;
  file_name: string;
  attempt_number: number;
  status: "processing" | "analyzed" | "analysis_failed" | "reviewed" | "missing";
  review_status: "pending" | "reviewed" | "overdue";
  error_message?: string | null;
  overall_comparison_score?: number | null;
  pitch_accuracy_score?: number | null;
  rhythm_accuracy_score?: number | null;
  tempo_accuracy_score?: number | null;
  overall_personal_score?: number | null;
  teacher_overall_feedback?: string | null;
  key_mode?: KeyMode | null;
  comments_count: number;
  ai_assessment_status?: string | null;
  ai_summary_headline?: string | null;
  needs_attention?: boolean;
  due_date?: string | null;
  is_overdue: boolean;
  submitted_at: string;
  reviewed_at?: string | null;
}

export interface AlignedPitchPoint {
  time: number;
  ref_time: number;
  ref_freq: number;
  student_freq: number;
  ref_note: string;
  student_note: string;
  cents_diff: number;
}

export interface DifferenceSegment {
  start_time: number;
  end_time: number;
  timestamp_label: string;
  type: "pitch" | "rhythm" | "tempo";
  severity: "medium" | "high";
  avg_cents_diff?: number | null;
  description: string;
}

export interface ComparisonData {
  overall_comparison_score: number;
  pitch_accuracy: number;
  rhythm_accuracy: number;
  tempo_accuracy: number;
  vocal_stability_score: number;
  mean_abs_cents_diff?: number | null;
  pitch_bias: string;
  octave_offset_semitones: number;
  detected_transposition_semitones?: number | null;
  detected_transposition_cents?: number | null;
  key_mode?: KeyMode | string | null;
  is_transposed?: boolean | null;
  reference_coverage?: number | null;
  alignment_confidence?: number | null;
  alignment_method?: string | null;
  reference_tempo_bpm?: number | null;
  student_tempo_bpm?: number | null;
  tempo_diff_bpm?: number | null;
  reference_key?: string | null;
  student_key?: string | null;
  key_match: boolean;
  reference_duration_seconds?: number | null;
  student_duration_seconds?: number | null;
  aligned_pitch_comparison: AlignedPitchPoint[];
  reference_waveform: { time: number; amp: number }[];
  student_waveform: { time: number; amp: number }[];
  reference_pitch_data: { time: number; freq: number; confidence: number; note: string }[];
  student_pitch_data: { time: number; freq: number; confidence: number; note: string }[];
  difference_segments: DifferenceSegment[];
  areas_for_improvement: string[];
  validity?: MeasurementValidity | null;
}

export interface SubmissionDetail extends SubmissionSummary {
  student_media_url: string;
  reference_media_url?: string | null;
  reference_track?: ReferenceTrack | null;
  instructions?: string | null;
  reviewer_name?: string | null;
  comparison?: ComparisonData | null;
  analysis_result?: {
    id: string;
    overall_score: number;
    pitch_score: number;
    rhythm_score: number;
    tempo_score: number;
    vocal_stability_score: number;
    key_detected?: string | null;
    octave_shift?: number | null;
    tempo_bpm?: number | null;
    quality_warning: boolean;
    snr_db?: number | null;
    duration_seconds?: number | null;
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
    pitch_data: { time: number; freq: number; confidence: number; note: string }[];
    waveform_data?: { time: number; amp: number }[];
    rhythm_data: { tempo: number; beat_count: number; beat_confidence: number; tempo_curve: { time: number; bpm: number }[] };
  } | null;
  validity?: MeasurementValidity | null;
  attempt_delta?: AttemptDelta | null;
  prior_attempts?: SubmissionSummary[];
  ai_assessment?: AIAssessmentData | null;
  comments: FeedbackComment[];
}

export interface StudentLatestAssessment {
  source_type: "submission" | "solo";
  source_id: string;
  title: string;
  subtitle?: string | null;
  recorded_at: string;
  overall_score: number;
  pitch_score: number;
  rhythm_score: number;
  tempo_score: number;
  vocal_stability_score?: number | null;
  key_detected?: string | null;
  reference_key?: string | null;
  key_match?: boolean | null;
  validity: MeasurementValidity;
  attempt_delta?: AttemptDelta | null;
  flagged_timestamps: Array<{
    start_time?: number;
    end_time?: number;
    time_seconds?: number;
    timestamp_label?: string;
    timestamp?: string;
    type?: string;
    severity?: string;
    description?: string;
  }>;
  ai_assessment_status: string;
  ai_assessment?: AIAssessmentData | null;
  detail_url: string;
  reference_duration_seconds?: number | null;
  student_duration_seconds?: number | null;
  difference_segments?: DifferenceSegment[];
  aligned_pitch_comparison?: AlignedPitchPoint[];
  reference_waveform?: { time: number; amp: number }[];
  student_waveform?: { time: number; amp: number }[];
  pitch_data?: { time: number; freq: number; confidence?: number; note?: string }[];
  mistakes?: Array<{
    time_seconds: number;
    timestamp: string;
    type: string;
    severity: "low" | "medium" | "high";
    description: string;
  }>;
}

export interface TeacherStudentAssessmentCard {
  submission_id: string;
  assignment_id: string;
  assignment_title: string;
  class_name?: string | null;
  student_id: string;
  student_name: string;
  attempt_number: number;
  submitted_at: string;
  review_status: string;
  overall_score?: number | null;
  pitch_score?: number | null;
  rhythm_score?: number | null;
  tempo_score?: number | null;
  attempt_delta?: AttemptDelta | null;
  needs_attention: boolean;
  attention_reasons: string[];
  recurring_issues: string[];
  flagged_timestamps: Array<{
    start_time?: number;
    end_time?: number;
    time_seconds?: number;
    timestamp_label?: string;
    timestamp?: string;
    type?: string;
    severity?: string;
    description?: string;
  }>;
  ai_assessment_status: string;
  ai_assessment?: AIAssessmentData | null;
}

export interface TeacherDashboardData {
  assigned_classes_count: number;
  total_students_count: number;
  active_assignments_count: number;
  pending_submissions_count: number;
  recently_reviewed: SubmissionSummary[];
  upcoming_deadlines: AssignmentSummary[];
  assigned_classes: PracticeClass[];
  automated_assessments?: TeacherStudentAssessmentCard[];
}

export interface StudentDashboardData {
  assigned_tasks_count: number;
  pending_submissions_count: number;
  completed_assignments_count: number;
  upcoming_tasks: AssignmentSummary[];
  recent_feedback: SubmissionSummary[];
  classes_count: number;
  latest_assessment?: StudentLatestAssessment | null;
}

export interface StudentClassHistory {
  student: ClassMemberPerson;
  class_id: string;
  class_name: string;
  total_assigned: number;
  completed_count: number;
  pending_count: number;
  avg_comparison_score?: number | null;
  submissions: SubmissionSummary[];
}
