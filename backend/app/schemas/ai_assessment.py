"""Pydantic schemas for grounded AI-powered performance explanations & dashboard summaries."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class MeasurementValidityOut(BaseModel):
    pitch_valid: bool = True
    vocal_stability_valid: bool = True
    key_valid: bool = False
    rhythm_valid: bool = True
    tempo_valid: bool = True
    dtw_valid: bool | None = None
    aligned_points_count: int | None = None
    mean_pitch_confidence: float | None = None
    beat_confidence: float | None = None
    quality_warning: bool = False
    snr_db: float | None = None


class AttemptDeltaOut(BaseModel):
    previous_id: uuid.UUID
    previous_attempt_number: int | None = None
    previous_score: int
    score_delta: int
    pitch_delta: int | None = None
    rhythm_delta: int | None = None
    tempo_delta: int | None = None


class PerformanceExplanationOut(BaseModel):
    overall_summary: str = Field(min_length=10, max_length=700)
    pitch_explanation: str = Field(min_length=5, max_length=500)
    rhythm_explanation: str = Field(min_length=5, max_length=500)
    tempo_explanation: str = Field(min_length=5, max_length=500)
    reference_differences_summary: str | None = Field(default=None, max_length=500)
    strengths: list[str] = Field(default_factory=list, max_length=5)
    areas_to_improve: list[str] = Field(default_factory=list, max_length=5)
    confidence_note: str | None = Field(default=None, max_length=400)


class TimestampObservationOut(BaseModel):
    start_time: float = Field(ge=0)
    end_time: float = Field(ge=0)
    timestamp_label: str = Field(min_length=2, max_length=40)
    issue_type: Literal["pitch", "rhythm", "tempo", "unclear"]
    measured_deviation: str = Field(min_length=2, max_length=160)
    explanation: str = Field(min_length=5, max_length=400)
    correction_suggestion: str = Field(min_length=5, max_length=400)

    @field_validator("issue_type", mode="before")
    @classmethod
    def _normalize_issue_type(cls, v: object) -> str:
        s = str(v or "unclear").strip().lower()
        return s if s in ("pitch", "rhythm", "tempo", "unclear") else "unclear"

    @field_validator("measured_deviation", mode="before")
    @classmethod
    def _coerce_measured_deviation(cls, v: object) -> str:
        if isinstance(v, (int, float)):
            formatted = f"{float(v):+.1f}"
            return formatted if len(formatted) >= 2 else f"{formatted} units"
        s = str(v or "N/A").strip()
        return s[:160] if len(s) >= 2 else "N/A"


class PracticeRecommendationOut(BaseModel):
    priority: int = Field(ge=1, le=4)
    title: str = Field(min_length=3, max_length=120)
    exercise: str = Field(min_length=10, max_length=450)
    next_attempt_focus: str = Field(min_length=5, max_length=300)

    @field_validator("priority", mode="before")
    @classmethod
    def _clamp_priority(cls, v: object) -> int:
        try:
            n = int(float(v))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            n = 1
        return max(1, min(4, n))


class TeacherInsightsOut(BaseModel):
    summary: str = Field(min_length=10, max_length=700)
    recurring_issues: list[str] = Field(default_factory=list, max_length=5)
    attention_needed: bool = False
    attention_reason: str | None = Field(default=None, max_length=300)
    suggested_next_lesson_topics: list[str] = Field(default_factory=list, max_length=4)


class AIAssessmentPayload(BaseModel):
    performance_explanation: PerformanceExplanationOut
    timestamp_observations: list[TimestampObservationOut] = Field(default_factory=list, max_length=8)
    practice_recommendations: list[PracticeRecommendationOut] = Field(min_length=1, max_length=4)
    teacher_insights: TeacherInsightsOut | None = None


class AIAssessmentOut(BaseModel):
    status: str = "not_started"  # not_started | queued | processing | completed | failed | unavailable
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    error_message: str | None = None
    generated_at: datetime | None = None
    performance_explanation: PerformanceExplanationOut | None = None
    timestamp_observations: list[TimestampObservationOut] = []
    practice_recommendations: list[PracticeRecommendationOut] = []
    teacher_insights: TeacherInsightsOut | None = None


class StudentLatestAssessmentOut(BaseModel):
    source_type: Literal["submission", "solo"]
    source_id: uuid.UUID
    title: str
    subtitle: str | None = None
    recorded_at: datetime
    overall_score: int
    pitch_score: int
    rhythm_score: int
    tempo_score: int
    vocal_stability_score: int | None = None
    key_detected: str | None = None
    reference_key: str | None = None
    key_match: bool | None = None
    validity: MeasurementValidityOut
    attempt_delta: AttemptDeltaOut | None = None
    flagged_timestamps: list[dict] = []
    ai_assessment_status: str = "unavailable"
    ai_assessment: AIAssessmentOut | None = None
    detail_url: str
    reference_duration_seconds: float | None = None
    student_duration_seconds: float | None = None
    difference_segments: list[dict] = []
    aligned_pitch_comparison: list[dict] = []
    reference_waveform: list[dict] = []
    student_waveform: list[dict] = []
    pitch_data: list[dict] = []
    mistakes: list[dict] = []


class TeacherStudentAssessmentCardOut(BaseModel):
    submission_id: uuid.UUID
    assignment_id: uuid.UUID
    assignment_title: str
    class_name: str | None = None
    student_id: uuid.UUID
    student_name: str
    attempt_number: int
    submitted_at: datetime
    review_status: str
    overall_score: int | None = None
    pitch_score: int | None = None
    rhythm_score: int | None = None
    tempo_score: int | None = None
    attempt_delta: AttemptDeltaOut | None = None
    needs_attention: bool = False
    attention_reasons: list[str] = []
    recurring_issues: list[str] = []
    flagged_timestamps: list[dict] = []
    ai_assessment_status: str = "unavailable"
    ai_assessment: AIAssessmentOut | None = None
