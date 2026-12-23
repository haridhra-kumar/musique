from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from .ai_assessment import (
    AIAssessmentOut,
    AttemptDeltaOut,
    MeasurementValidityOut,
    StudentLatestAssessmentOut,
    TeacherStudentAssessmentCardOut,
)

# ── Organisations & Memberships ──────────────────────────────────────────────


class OrganisationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None


class OrganisationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = None


class OrganisationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    join_code: str
    member_role: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class OrgMemberOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    role: str
    status: str
    joined_at: datetime
    class_count: int = 0


class OrgMemberUpdate(BaseModel):
    role: Literal["org_admin", "teacher", "student"] | None = None
    status: Literal["active", "removed"] | None = None


class InvitationCreate(BaseModel):
    email: EmailStr | None = None
    role: Literal["teacher", "student"] = "teacher"
    class_id: uuid.UUID | None = None


class InvitationOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    class_id: uuid.UUID | None
    class_name: str | None = None
    email: str | None
    role: str
    code: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class JoinByCodeRequest(BaseModel):
    code: str = Field(min_length=3, max_length=32)


class JoinResultOut(BaseModel):
    organisation_id: uuid.UUID
    organisation_name: str
    class_id: uuid.UUID | None = None
    class_name: str | None = None
    role: str


class OrgStatsOut(BaseModel):
    teachers_count: int
    students_count: int
    classes_count: int
    assignments_count: int
    pending_reviews_count: int
    total_submissions_count: int


# ── Classes / Groups ─────────────────────────────────────────────────────────


class PracticeClassCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    instrument_focus: str | None = Field(default=None, max_length=80)


class PracticeClassUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = None
    instrument_focus: str | None = Field(default=None, max_length=80)
    archived: bool | None = None


class ClassMemberPerson(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    joined_at: datetime | None = None
    submissions_count: int = 0
    completed_assignments: int = 0
    avg_score: float | None = None


class PracticeClassOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    name: str
    description: str | None
    instrument_focus: str | None
    join_code: str
    archived: bool
    teacher_count: int = 0
    student_count: int = 0
    assignment_count: int = 0
    teachers: list[ClassMemberPerson] = []
    created_at: datetime


class PracticeClassDetailOut(PracticeClassOut):
    students: list[ClassMemberPerson] = []
    assignments: list[AssignmentSummaryOut] = []


class AssignTeacherRequest(BaseModel):
    teacher_id: uuid.UUID | None = None
    email: EmailStr | None = None


class AddStudentRequest(BaseModel):
    student_id: uuid.UUID | None = None
    email: EmailStr | None = None


class StudentClassHistoryOut(BaseModel):
    student: ClassMemberPerson
    class_id: uuid.UUID
    class_name: str
    total_assigned: int
    completed_count: int
    pending_count: int
    avg_comparison_score: float | None
    submissions: list[SubmissionSummaryOut]


# ── Reference Tracks & Assignments ───────────────────────────────────────────


KeyModeLiteral = Literal["exact_key", "allow_octave", "allow_transposition"]


class ReferenceTrackOut(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    title: str
    file_name: str
    media_url: str
    duration_seconds: float | None
    analysis_status: str
    analysis_error: str | None
    key_detected: str | None
    tempo_bpm: float | None
    pitch_data: list[dict] = []
    waveform_data: list[dict] = []
    created_at: datetime


class AssignmentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    instructions: str | None = None
    class_id: uuid.UUID | None = None
    reference_track_id: uuid.UUID | None = None
    due_date: datetime | None = None
    target_mode: Literal["class", "selected_students"] = "class"
    target_student_ids: list[uuid.UUID] = []
    status: Literal["draft", "published"] = "published"
    allow_resubmission: bool = True
    key_mode: KeyModeLiteral = "allow_octave"


class AssignmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    instructions: str | None = None
    class_id: uuid.UUID | None = None
    reference_track_id: uuid.UUID | None = None
    due_date: datetime | None = None
    target_mode: Literal["class", "selected_students"] | None = None
    target_student_ids: list[uuid.UUID] | None = None
    status: Literal["draft", "published", "archived"] | None = None
    allow_resubmission: bool | None = None
    key_mode: KeyModeLiteral | None = None


class AssignmentSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    instructions: str | None
    class_id: uuid.UUID | None
    class_name: str | None = None
    teacher_id: uuid.UUID
    teacher_name: str | None = None
    reference_track_id: uuid.UUID | None
    reference_track_title: str | None = None
    due_date: datetime | None
    status: str
    effective_status: str
    target_mode: str
    allow_resubmission: bool
    key_mode: str = "allow_octave"
    targeted_count: int = 0
    submitted_count: int = 0
    pending_review_count: int = 0
    reviewed_count: int = 0
    my_submission_id: uuid.UUID | None = None
    my_submission_status: str | None = None
    my_review_status: str | None = None
    my_score: int | None = None
    created_at: datetime
    updated_at: datetime


class AssignmentDetailOut(AssignmentSummaryOut):
    reference_track: ReferenceTrackOut | None = None
    target_student_ids: list[uuid.UUID] = []
    my_submissions: list[SubmissionSummaryOut] = []


# ── Submissions & Teacher Feedback ───────────────────────────────────────────


class FeedbackCommentOut(BaseModel):
    id: uuid.UUID
    submission_id: uuid.UUID
    teacher_id: uuid.UUID
    teacher_name: str | None = None
    start_seconds: float
    end_seconds: float
    comment_text: str
    category: str
    voice_media_url: str | None = None
    created_at: datetime
    updated_at: datetime


class FeedbackCommentUpdate(BaseModel):
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    comment_text: str | None = Field(default=None, min_length=1)
    category: Literal["pitch", "rhythm", "tempo", "technique", "praise", "general"] | None = None


class SubmissionSummaryOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    assignment_title: str | None = None
    class_name: str | None = None
    student_id: uuid.UUID
    student_name: str | None = None
    student_email: str | None = None
    analysis_id: uuid.UUID | None = None
    file_name: str
    attempt_number: int
    status: str
    review_status: str
    error_message: str | None = None
    overall_comparison_score: int | None = None
    pitch_accuracy_score: int | None = None
    rhythm_accuracy_score: int | None = None
    tempo_accuracy_score: int | None = None
    overall_personal_score: int | None = None
    teacher_overall_feedback: str | None = None
    key_mode: str | None = None
    comments_count: int = 0
    ai_assessment_status: str | None = None
    ai_summary_headline: str | None = None
    needs_attention: bool = False
    due_date: datetime | None = None
    is_overdue: bool = False
    submitted_at: datetime
    reviewed_at: datetime | None = None


class SubmissionStatusOut(BaseModel):
    id: uuid.UUID
    status: str
    review_status: str
    progress: int
    stage: str
    message: str
    error: str | None = None


class SubmissionDetailOut(SubmissionSummaryOut):
    student_media_url: str
    reference_media_url: str | None = None
    reference_track: ReferenceTrackOut | None = None
    instructions: str | None = None
    reviewer_name: str | None = None
    comparison: dict | None = None
    analysis_result: dict | None = None
    validity: MeasurementValidityOut | None = None
    attempt_delta: AttemptDeltaOut | None = None
    prior_attempts: list[SubmissionSummaryOut] = []
    ai_assessment: AIAssessmentOut | None = None
    comments: list[FeedbackCommentOut] = []


class SubmissionReviewRequest(BaseModel):
    teacher_overall_feedback: str | None = None
    mark_reviewed: bool = True


# ── Role Dashboards ──────────────────────────────────────────────────────────


class TeacherDashboardOut(BaseModel):
    assigned_classes_count: int
    total_students_count: int
    active_assignments_count: int
    pending_submissions_count: int
    recently_reviewed: list[SubmissionSummaryOut]
    upcoming_deadlines: list[AssignmentSummaryOut]
    assigned_classes: list[PracticeClassOut]
    automated_assessments: list[TeacherStudentAssessmentCardOut] = []


class StudentDashboardOut(BaseModel):
    assigned_tasks_count: int
    pending_submissions_count: int
    completed_assignments_count: int
    upcoming_tasks: list[AssignmentSummaryOut]
    recent_feedback: list[SubmissionSummaryOut]
    classes_count: int
    latest_assessment: StudentLatestAssessmentOut | None = None


# Resolve forward refs
PracticeClassDetailOut.model_rebuild()
AssignmentDetailOut.model_rebuild()
StudentClassHistoryOut.model_rebuild()
