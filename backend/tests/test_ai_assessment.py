"""Tests for AI assessment validity gating, schema validation, timestamp grounding,
dual-provider rate-limit failover, hash deduplication, and role isolation.
"""
from __future__ import annotations

import json
import uuid

import httpx
import pytest

from app.config import Settings
from app.services.llm_assessment import (
    build_assessment_input,
    compute_input_hash,
    generate_structured_ai_assessment,
    validate_and_ground_payload,
)
from pipeline.assessment_context import compute_comparison_validity, compute_solo_validity


def test_validity_gates_short_clip_and_unknown_key():
    short_result = {
        "duration_seconds": 1.8,
        "key_detected": "unknown",
        "tempo_bpm": 0.0,
        "quality_warning": True,
        "snr_db": 4.2,
        "pitch_data": [{"time": 0.1, "freq": 440.0, "confidence": 0.85, "note": "A4"}],
        "rhythm_data": {"tempo": 0.0, "beat_count": 1, "beat_confidence": 0.2},
    }
    v = compute_solo_validity(short_result, voiced_frame_count=10, mean_pitch_confidence=0.85)
    assert v["key_valid"] is False
    assert v["vocal_stability_valid"] is False
    assert v["rhythm_valid"] is False
    assert v["tempo_valid"] is False
    assert v["quality_warning"] is True

    full_ref = {
        "duration_seconds": 6.0,
        "key_detected": "C major",
        "tempo_bpm": 120.0,
        "quality_warning": False,
        "pitch_data": [{"time": i * 0.05, "freq": 440.0, "confidence": 0.9, "note": "A4"} for i in range(10)],
        "rhythm_data": {"tempo": 120.0, "beat_count": 8, "beat_confidence": 0.8},
    }
    full_stu = dict(full_ref)
    comp = {
        "aligned_pitch_comparison": [{"time": i * 0.1, "cents_diff": 5.0} for i in range(10)],
        "pitch_accuracy": 92,
        "rhythm_accuracy": 88,
        "tempo_accuracy": 95,
        "vocal_stability_score": 90,
        "reference_key": "C major",
        "student_key": "C major",
    }
    cv = compute_comparison_validity(full_ref, full_stu, comp)
    assert cv["dtw_valid"] is True
    assert cv["key_valid"] is True
    assert cv["vocal_stability_valid"] is True
    assert cv["pitch_valid"] is True


def test_timestamp_grounding_rejects_invented_timestamps_and_strips_teacher_for_student():
    context = build_assessment_input(
        mode="submission_comparison",
        scores={"overall_score": 81, "pitch_score": 78, "rhythm_score": 85, "tempo_score": 82, "vocal_stability_score": 80},
        validity={"key_valid": True, "vocal_stability_valid": True, "quality_warning": False},
        segments=[
            {
                "start_time": 4.2,
                "end_time": 5.8,
                "timestamp_label": "00:04–00:05",
                "type": "pitch",
                "severity": "medium",
                "avg_cents_diff": -38.0,
                "description": "Pitch averaged 38 cents flat vs reference.",
            }
        ],
    )
    raw = json.dumps({
        "performance_explanation": {
            "overall_summary": "Solid vocal take at 81% overall accuracy with mostly centered pitch.",
            "pitch_explanation": "Pitch accuracy was 78%, dipping slightly flat in one mid-phrase hold.",
            "rhythm_explanation": "Rhythm remained steady at 85% across phrasing.",
            "tempo_explanation": "Tempo matched the reference closely at 82%.",
            "reference_differences_summary": "Only one brief flat stretch separated your take from the teacher reference.",
            "strengths": ["Consistent rhythm (85%)", "Balanced tempo (82%)"],
            "areas_to_improve": ["Lift breath support during 00:04-00:05"],
            "confidence_note": None,
        },
        "timestamp_observations": [
            {
                "start_time": 4.25,
                "end_time": 5.8,
                "timestamp_label": "00:04",
                "issue_type": "pitch",
                "measured_deviation": "-38 cents flat",
                "explanation": "Sustained tone slipped 38 cents below the reference target.",
                "correction_suggestion": "Engage abdominal support before entering the sustained note.",
            },
            {
                "start_time": 99.0,
                "end_time": 102.0,
                "timestamp_label": "01:39-01:42",
                "issue_type": "rhythm",
                "measured_deviation": "Invented rushing",
                "explanation": "Hallucinated timestamp not present in pipeline output.",
                "correction_suggestion": "Should be stripped.",
            },
        ],
        "practice_recommendations": [
            {
                "priority": 1,
                "title": "Breath-Supported Sustain Drill",
                "exercise": "Sustain the target note for 4 beats on 'ah' while checking pitch center.",
                "next_attempt_focus": "Keep pitch centered through 00:04-00:05.",
            },
            {
                "priority": 2,
                "title": "Reference Loop Echo",
                "exercise": "Listen to the first 6 seconds of the reference and echo immediately.",
                "next_attempt_focus": "Lock entry pitch cleanly.",
            },
        ],
        "teacher_insights": {
            "summary": "Student handles pacing well but dips flat on sustained mid-phrase notes.",
            "recurring_issues": [],
            "attention_needed": False,
            "attention_reason": None,
            "suggested_next_lesson_topics": ["Appoggio breath support on sustains"],
        },
    })

    student_payload = validate_and_ground_payload(raw, context, include_teacher=False)
    assert len(student_payload.timestamp_observations) == 1
    assert student_payload.timestamp_observations[0].start_time == 4.2
    assert student_payload.timestamp_observations[0].timestamp_label == "00:04–00:05"
    assert student_payload.teacher_insights is None

    teacher_payload = validate_and_ground_payload(raw, context, include_teacher=True)
    assert teacher_payload.teacher_insights is not None
    assert "Appoggio" in teacher_payload.teacher_insights.suggested_next_lesson_topics[0]


def test_provider_failover_on_rate_limit(monkeypatch):
    valid_json = json.dumps({
        "performance_explanation": {
            "overall_summary": "Steady performance scoring 84% overall with reliable beat placement.",
            "pitch_explanation": "Pitch accuracy measured 82% with centered intonation.",
            "rhythm_explanation": "Rhythm regularity scored 86%.",
            "tempo_explanation": "Tempo consistency scored 85%.",
            "reference_differences_summary": None,
            "strengths": ["Strong rhythm (86%)"],
            "areas_to_improve": ["Sustain pitch slightly cleaner on long phrases"],
            "confidence_note": None,
        },
        "timestamp_observations": [],
        "practice_recommendations": [
            {
                "priority": 1,
                "title": "Slow Pitch Centering",
                "exercise": "Sing single sustained pitches slowly using a chromatic tuner to center pitch accurately.",
                "next_attempt_focus": "Maintain centered pitch on sustained tones.",
            },
            {
                "priority": 2,
                "title": "Pulse Subdivision",
                "exercise": "Clap steady eighth-note subdivisions while keeping your beat placement even.",
                "next_attempt_focus": "Preserve tempo stability.",
            },
        ],
        "teacher_insights": {
            "summary": "Strong baseline accuracy ready for phrasing nuance.",
            "recurring_issues": [],
            "attention_needed": False,
            "attention_reason": None,
            "suggested_next_lesson_topics": ["Dynamic shaping"],
        },
    })

    calls = []

    def fake_post(url, *args, **kwargs):
        calls.append(url)
        req = httpx.Request("POST", url)
        if "generativelanguage.googleapis.com" in url:
            return httpx.Response(429, json={"error": {"message": "Quota exceeded"}}, request=req)
        if "api.groq.com" in url:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": valid_json}}]},
                request=req,
            )
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(httpx, "post", fake_post)

    cfg = Settings(
        llm_enabled=True,
        llm_provider_order="gemini,groq",
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
    )
    context = build_assessment_input(
        mode="solo",
        scores={"overall_score": 84, "pitch_score": 82, "rhythm_score": 86, "tempo_score": 85},
        validity={"key_valid": False, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
    )
    status, provider, model, payload, err = generate_structured_ai_assessment(
        context, include_teacher=True, settings=cfg
    )
    assert status == "completed"
    assert provider == "groq"
    assert payload is not None
    assert err is None
    assert len(calls) == 2
    assert "generativelanguage.googleapis.com" in calls[0]
    assert "api.groq.com" in calls[1]


def test_deterministic_fallback_when_all_providers_fail(monkeypatch):
    def always_fail(url, *args, **kwargs):
        req = httpx.Request("POST", url)
        return httpx.Response(503, text="Service unavailable", request=req)

    monkeypatch.setattr(httpx, "post", always_fail)

    cfg = Settings(
        llm_enabled=True,
        llm_provider_order="gemini,groq",
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
    )
    context = build_assessment_input(
        mode="solo",
        scores={"overall_score": 70, "pitch_score": 70, "rhythm_score": 70, "tempo_score": 70},
        validity={"key_valid": False, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
    )
    status, provider, model, payload, err = generate_structured_ai_assessment(
        context, include_teacher=False, settings=cfg
    )
    assert status == "failed"
    assert payload is None
    assert err is not None


def test_input_hash_stable():
    ctx_a = build_assessment_input(
        mode="solo",
        scores={"overall_score": 80, "pitch_score": 80, "rhythm_score": 80, "tempo_score": 80},
        validity={"key_valid": False, "vocal_stability_valid": True},
        segments=[],
    )
    ctx_b = build_assessment_input(
        mode="solo",
        scores={"tempo_score": 80, "rhythm_score": 80, "pitch_score": 80, "overall_score": 80},
        validity={"vocal_stability_valid": True, "key_valid": False},
        segments=[],
    )
    assert compute_input_hash(ctx_a) == compute_input_hash(ctx_b)


@pytest.mark.asyncio
async def test_role_scoped_assessment_and_dashboards(client):
    from app.models.analysis import Analysis
    from app.models.education import (
        AIAssessment,
        Assignment,
        OrganisationMembership,
        PracticeClass,
        Submission,
    )
    from tests.conftest import TestSession

    # Register teacher + student + create class/assignment/submission
    t_reg = await client.post(
        "/api/auth/register",
        json={
            "email": "ai_teacher@example.com",
            "name": "AI Teacher",
            "password": "password123",
            "role": "teacher",
            "teacher_code": f"AIT{uuid.uuid4().hex[:4].upper()}",
            "studio_name": "AI Studio",
        },
    )
    assert t_reg.status_code == 201
    t_token = t_reg.json()["access_token"]
    t_id = uuid.UUID(t_reg.json()["user"]["id"])
    org_id = uuid.UUID(t_reg.json()["user"]["organisation_id"])

    s_reg = await client.post(
        "/api/auth/register",
        json={
            "email": "ai_student@example.com",
            "name": "AI Student",
            "password": "password123",
            "role": "student",
        },
    )
    assert s_reg.status_code == 201
    s_token = s_reg.json()["access_token"]
    s_id = uuid.UUID(s_reg.json()["user"]["id"])

    # Seed analyzed submission + AIAssessment directly cleanly
    async with TestSession() as db:
        cls = PracticeClass(
            organisation_id=org_id,
            name="AI Vocal Class",
            join_code="CLS-AI001",
            created_by=t_id,
        )
        db.add(cls)
        db.add(OrganisationMembership(organisation_id=org_id, user_id=s_id, role="student", status="active"))
        await db.flush()

        asg = Assignment(
            organisation_id=org_id,
            class_id=cls.id,
            teacher_id=t_id,
            title="AI Assessment Piece",
            status="published",
            target_mode="class",
        )
        db.add(asg)
        await db.flush()

        ana = Analysis(
            user_id=s_id,
            file_url="/api/media/x",
            file_name="take1.wav",
            status="completed",
            overall_score=58,
            pitch_score=52,
            rhythm_score=64,
            tempo_score=62,
            vocal_stability_score=70,
            key_detected="C major",
            duration_seconds=8.0,
            result_json={"mistakes": [], "pitch_data": [], "rhythm_data": {"beat_count": 8, "beat_confidence": 0.8, "tempo": 100}},
        )
        db.add(ana)
        await db.flush()

        sub = Submission(
            assignment_id=asg.id,
            student_id=s_id,
            analysis_id=ana.id,
            storage_key="uploads/fake.wav",
            file_url="/api/media/submission/fake",
            file_name="take1.wav",
            attempt_number=1,
            status="analyzed",
            review_status="pending",
            overall_comparison_score=58,
            pitch_accuracy_score=52,
            rhythm_accuracy_score=64,
            tempo_accuracy_score=62,
            comparison_json={
                "overall_comparison_score": 58,
                "pitch_accuracy": 52,
                "rhythm_accuracy": 64,
                "tempo_accuracy": 62,
                "vocal_stability_score": 70,
                "mean_abs_cents_diff": 46.0,
                "pitch_bias": "flat",
                "octave_offset_semitones": 0,
                "reference_tempo_bpm": 100.0,
                "student_tempo_bpm": 96.0,
                "tempo_diff_bpm": -4.0,
                "reference_key": "C major",
                "student_key": "C major",
                "key_match": True,
                "aligned_pitch_comparison": [{"time": 1.0, "ref_time": 1.0, "ref_freq": 440, "student_freq": 428, "ref_note": "A4", "student_note": "G#4", "cents_diff": -46.0}],
                "reference_waveform": [],
                "student_waveform": [],
                "reference_pitch_data": [],
                "student_pitch_data": [],
                "difference_segments": [
                    {
                        "start_time": 1.0,
                        "end_time": 2.4,
                        "timestamp_label": "00:01–00:02",
                        "type": "pitch",
                        "severity": "high",
                        "avg_cents_diff": -46.0,
                        "description": "Pitch averaged 46 cents flat vs reference.",
                    }
                ],
                "areas_for_improvement": ["Focus on pitch matching."],
                "validity": {"pitch_valid": True, "vocal_stability_valid": True, "key_valid": True, "rhythm_valid": True, "tempo_valid": True, "dtw_valid": True, "quality_warning": False},
            },
        )
        db.add(sub)
        await db.flush()

        db.add(
            AIAssessment(
                submission_id=sub.id,
                status="completed",
                input_hash="abc",
                provider="gemini",
                model="gemini-2.5-flash",
                payload_json={
                    "performance_explanation": {
                        "overall_summary": "Score 58% shows pitch sitting flat across early sustains.",
                        "pitch_explanation": "Pitch accuracy measured 52% with a 46-cent flat tendency.",
                        "rhythm_explanation": "Rhythm was 64%.",
                        "tempo_explanation": "Tempo was 62%.",
                        "reference_differences_summary": "Flattened pitch at 00:01-00:02.",
                        "strengths": ["Tempo near reference (-4 BPM)"],
                        "areas_to_improve": ["Raise pitch center during 00:01–00:02"],
                        "confidence_note": None,
                    },
                    "timestamp_observations": [
                        {
                            "start_time": 1.0,
                            "end_time": 2.4,
                            "timestamp_label": "00:01–00:02",
                            "issue_type": "pitch",
                            "measured_deviation": "46 cents flat",
                            "explanation": "Phrase landed flat relative to reference.",
                            "correction_suggestion": "Support breath from the onset.",
                        }
                    ],
                    "practice_recommendations": [
                        {
                            "priority": 1,
                            "title": "Pitch Center Matching",
                            "exercise": "Play reference A4 and hum gently before singing.",
                            "next_attempt_focus": "Lift pitch center at 00:01.",
                        },
                        {
                            "priority": 2,
                            "title": "Tempo Pulse Locking",
                            "exercise": "Count 4 steady beats before entering.",
                            "next_attempt_focus": "Match 100 BPM pulse.",
                        },
                    ],
                    "teacher_insights": {
                        "summary": "Student needs intervention on intonation (52%).",
                        "recurring_issues": ["Flat pitch entries"],
                        "attention_needed": True,
                        "attention_reason": "Pitch accuracy below 65%",
                        "suggested_next_lesson_topics": ["Breath support & ear-pitch matching"],
                    },
                },
            )
        )
        await db.commit()
        sub_id = str(sub.id)

    # Student sees assessment WITHOUT teacher_insights
    s_detail = await client.get(f"/api/submissions/{sub_id}", headers={"Authorization": f"Bearer {s_token}"})
    assert s_detail.status_code == 200
    s_json = s_detail.json()
    assert s_json["ai_assessment"]["status"] == "completed"
    assert s_json["ai_assessment"]["teacher_insights"] is None

    s_dash = await client.get("/api/assignments/dashboard/student", headers={"Authorization": f"Bearer {s_token}"})
    assert s_dash.status_code == 200
    assert s_dash.json()["latest_assessment"]["overall_score"] == 58
    assert s_dash.json()["latest_assessment"]["ai_assessment"]["teacher_insights"] is None

    # Teacher sees assessment WITH teacher_insights and attention flag on dashboard
    t_detail = await client.get(f"/api/submissions/{sub_id}", headers={"Authorization": f"Bearer {t_token}"})
    assert t_detail.status_code == 200
    assert t_detail.json()["ai_assessment"]["teacher_insights"]["attention_needed"] is True

    t_dash = await client.get("/api/assignments/dashboard/teacher", headers={"Authorization": f"Bearer {t_token}"})
    assert t_dash.status_code == 200
    cards = t_dash.json()["automated_assessments"]
    assert len(cards) == 1
    assert cards[0]["needs_attention"] is True
    assert cards[0]["ai_assessment"]["teacher_insights"]["attention_needed"] is True


@pytest.mark.asyncio
async def test_ai_lifecycle_states_concurrency_retry_and_stale_recovery(client, monkeypatch):
    import asyncio
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from app.config import get_settings
    from app.models.analysis import Analysis
    from app.models.education import (
        AIAssessment,
        Assignment,
        OrganisationMembership,
        PracticeClass,
        Submission,
    )
    from app.services import assessment_builder
    from app.services.llm_assessment import AI_PROMPT_VERSION
    from tests.conftest import TestSession

    settings = get_settings()
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")

    # 1. Missing record returns "not_started" (when enabled) and "unavailable" (when disabled)
    unstarted_status, unstarted_out = assessment_builder.serialize_ai_assessment(
        None, include_teacher=False, settings=settings
    )
    assert unstarted_status == "not_started"
    assert unstarted_out is not None and unstarted_out.status == "not_started"
    monkeypatch.setattr(settings, "llm_enabled", False)
    unavail_status, unavail_out = assessment_builder.serialize_ai_assessment(
        None, include_teacher=False, settings=settings
    )
    assert unavail_status == "unavailable"
    assert unavail_out is None
    monkeypatch.setattr(settings, "llm_enabled", True)

    # 2. Register teacher + student and seed analyzed submission WITHOUT ai_assessments row
    t_reg = await client.post(
        "/api/auth/register",
        json={
            "email": "life_teacher@example.com",
            "name": "Life Teacher",
            "password": "password123",
            "role": "teacher",
            "teacher_code": f"LIF{uuid.uuid4().hex[:4].upper()}",
            "studio_name": "Life Studio",
        },
    )
    assert t_reg.status_code == 201
    t_token = t_reg.json()["access_token"]
    t_id = uuid.UUID(t_reg.json()["user"]["id"])
    org_id = uuid.UUID(t_reg.json()["user"]["organisation_id"])

    s_reg = await client.post(
        "/api/auth/register",
        json={
            "email": "life_student@example.com",
            "name": "Life Student",
            "password": "password123",
            "role": "student",
        },
    )
    assert s_reg.status_code == 201
    s_token = s_reg.json()["access_token"]
    s_id = uuid.UUID(s_reg.json()["user"]["id"])

    async with TestSession() as db:
        cls = PracticeClass(
            organisation_id=org_id,
            name="Life Vocal Class",
            join_code="CLS-LIFE1",
            created_by=t_id,
        )
        db.add(cls)
        db.add(OrganisationMembership(organisation_id=org_id, user_id=s_id, role="student", status="active"))
        await db.flush()

        asg = Assignment(
            organisation_id=org_id,
            class_id=cls.id,
            teacher_id=t_id,
            title="Lifecycle Test Piece",
            status="published",
            target_mode="class",
        )
        db.add(asg)
        await db.flush()

        ana = Analysis(
            user_id=s_id,
            file_url="/api/media/x",
            file_name="life1.wav",
            status="completed",
            overall_score=74,
            pitch_score=72,
            rhythm_score=78,
            tempo_score=73,
            vocal_stability_score=76,
            key_detected="C major",
            duration_seconds=8.0,
            result_json={"mistakes": [], "pitch_data": [], "rhythm_data": {"beat_count": 8, "beat_confidence": 0.8, "tempo": 100}},
        )
        db.add(ana)
        await db.flush()

        sub = Submission(
            assignment_id=asg.id,
            student_id=s_id,
            analysis_id=ana.id,
            storage_key="uploads/life1.wav",
            file_url="/api/media/submission/life1",
            file_name="life1.wav",
            attempt_number=1,
            status="analyzed",
            review_status="pending",
            overall_comparison_score=74,
            pitch_accuracy_score=72,
            rhythm_accuracy_score=78,
            tempo_accuracy_score=73,
            comparison_json={
                "overall_comparison_score": 74,
                "pitch_accuracy": 72,
                "rhythm_accuracy": 78,
                "tempo_accuracy": 73,
                "vocal_stability_score": 76,
                "mean_abs_cents_diff": 25.0,
                "pitch_bias": "flat",
                "octave_offset_semitones": 0,
                "reference_tempo_bpm": 100.0,
                "student_tempo_bpm": 98.0,
                "tempo_diff_bpm": -2.0,
                "reference_key": "C major",
                "student_key": "C major",
                "key_match": True,
                "aligned_pitch_comparison": [{"time": 1.0, "ref_time": 1.0, "ref_freq": 440, "student_freq": 434, "ref_note": "A4", "student_note": "A4", "cents_diff": -24.0}],
                "reference_waveform": [],
                "student_waveform": [],
                "reference_pitch_data": [],
                "student_pitch_data": [],
                "difference_segments": [
                    {
                        "start_time": 1.0,
                        "end_time": 2.2,
                        "timestamp_label": "00:01–00:02",
                        "type": "pitch",
                        "severity": "medium",
                        "avg_cents_diff": -24.0,
                        "description": "Pitch averaged 24 cents flat vs reference.",
                    }
                ],
                "areas_for_improvement": ["Center pitch on 00:01-00:02"],
                "validity": {"pitch_valid": True, "vocal_stability_valid": True, "key_valid": True, "rhythm_valid": True, "tempo_valid": True, "dtw_valid": True, "quality_warning": False},
            },
        )
        db.add(sub)
        await db.commit()
        sub_id = str(sub.id)

    # Missing AI record on analyzed submission MUST return not_started (not pending)
    detail_before = await client.get(f"/api/submissions/{sub_id}", headers={"Authorization": f"Bearer {s_token}"})
    assert detail_before.status_code == 200
    assert detail_before.json()["ai_assessment"]["status"] == "not_started"

    # Mock dispatch_ai_assessment so regenerate endpoint records dispatch count cleanly without spawning background loop SQLite contention
    dispatched: list[tuple[str, str, bool]] = []
    from tasks import analyze_task

    def fake_dispatch(kind: str, target_id: str, force: bool = False):
        dispatched.append((kind, target_id, force))
        return "thread"

    monkeypatch.setattr(analyze_task, "dispatch_ai_assessment", fake_dispatch)

    # 3. 6 concurrent /regenerate calls only enqueue & dispatch ONE job
    responses = await asyncio.gather(
        *[
            client.post(f"/api/submissions/{sub_id}/ai-assessment/regenerate", headers={"Authorization": f"Bearer {s_token}"})
            for _ in range(6)
        ]
    )
    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["ai_assessment_status"] in {"queued", "processing"} for r in responses)
    assert len(dispatched) == 1

    # Verify DB has exactly ONE row with prompt_version
    async with TestSession() as db:
        rows = (await db.execute(select(AIAssessment).where(AIAssessment.submission_id == uuid.UUID(sub_id)))).scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "queued"

    # 4. Stale active job (>90s without update) reports failed cleanly so UI recovers
    async with TestSession() as db:
        row = (await db.execute(select(AIAssessment).where(AIAssessment.submission_id == uuid.UUID(sub_id)))).scalar_one()
        row.updated_at = datetime.now(timezone.utc) - timedelta(seconds=120)
        await db.commit()

    stale_detail = await client.get(f"/api/submissions/{sub_id}", headers={"Authorization": f"Bearer {s_token}"})
    assert stale_detail.status_code == 200
    assert stale_detail.json()["ai_assessment"]["status"] == "failed"
    assert stale_detail.json()["ai_assessment"]["error_message"]

    # 5. Retry from failed/stale enqueues without re-running audio analysis and without changing comparison_json
    retry_res = await client.post(
        f"/api/submissions/{sub_id}/ai-assessment/regenerate",
        headers={"Authorization": f"Bearer {s_token}"},
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["ai_assessment_status"] == "queued"
    assert len(dispatched) == 2

    # 6. Completed matching prompt_version hits cache without dispatching a job
    async with TestSession() as db:
        row = (await db.execute(select(AIAssessment).where(AIAssessment.submission_id == uuid.UUID(sub_id)))).scalar_one()
        row.status = "completed"
        row.prompt_version = AI_PROMPT_VERSION
        row.provider = "groq"
        row.model = "openai/gpt-oss-120b"
        row.payload_json = {
            "performance_explanation": {
                "overall_summary": "Balanced 74% overall take.",
                "pitch_explanation": "Pitch was 72%.",
                "rhythm_explanation": "Rhythm was 78%.",
                "tempo_explanation": "Tempo was 73%.",
                "reference_differences_summary": "Brief flat dip at 00:01–00:02.",
                "strengths": ["Steady rhythm"],
                "areas_to_improve": ["Lift pitch at 00:01"],
                "confidence_note": None,
            },
            "timestamp_observations": [
                {
                    "start_time": 1.0,
                    "end_time": 2.2,
                    "timestamp_label": "00:01–00:02",
                    "issue_type": "pitch",
                    "measured_deviation": "24 cents flat",
                    "explanation": "Slight dip.",
                    "correction_suggestion": "Lift support.",
                }
            ],
            "practice_recommendations": [
                {"priority": 1, "title": "Onset tuning", "exercise": "Match A4 reference.", "next_attempt_focus": "Center 00:01."},
                {"priority": 2, "title": "Steady breath", "exercise": "Sustain 4 beats.", "next_attempt_focus": "Keep tone stable."},
            ],
            "teacher_insights": {
                "summary": "Minor onset flattening.",
                "recurring_issues": ["Flat onset"],
                "attention_needed": False,
                "attention_reason": None,
                "suggested_next_lesson_topics": ["Breath onset"],
            },
        }
        await db.commit()

    cached_res = await client.post(
        f"/api/submissions/{sub_id}/ai-assessment/regenerate?force=false",
        headers={"Authorization": f"Bearer {t_token}"},
    )
    assert cached_res.status_code == 200
    assert cached_res.json()["ai_assessment_status"] == "completed"
    assert cached_res.json()["ai_assessment"]["prompt_version"] == AI_PROMPT_VERSION
    assert len(dispatched) == 2  # No extra LLM dispatch


def test_solo_context_and_prompt_differentiation(monkeypatch):
    from app.services.llm_assessment import REFERENCE_SYSTEM_PROMPT, SOLO_SYSTEM_PROMPT

    solo_ctx = build_assessment_input(
        mode="solo",
        scores={"overall_score": 84, "pitch_score": 76, "rhythm_score": 95, "tempo_score": 93, "vocal_stability_score": 88},
        validity={"key_valid": True, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
        extra_metrics={
            "student_tempo_bpm": 125.0,
            "student_key": "G# minor",
            "reference_key": "Should Be Stripped",
            "reference_tempo_bpm": 999.0,
            "tempo_diff_bpm": 50.0,
            "key_match": True,
        },
    )
    assert solo_ctx["has_reference"] is False
    assert solo_ctx["metrics"]["has_reference"] is False
    assert solo_ctx["metrics"]["estimated_tempo_bpm"] == 125.0
    assert solo_ctx["metrics"]["detected_key"] == "G# minor"
    assert "reference_key" not in solo_ctx["metrics"]
    assert "reference_tempo_bpm" not in solo_ctx["metrics"]
    assert "tempo_diff_bpm" not in solo_ctx["metrics"]
    assert "key_match" not in solo_ctx["metrics"]

    captured_systems: list[str] = []

    def fake_post(url, *args, **kwargs):
        body = kwargs.get("json") or {}
        if "messages" in body:
            captured_systems.append(body["messages"][0]["content"])
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({
                                "performance_explanation": {
                                    "overall_summary": "Solid solo session scoring 84% with steady pulse (95%) and tempo stability (93%).",
                                    "pitch_explanation": "Pitch accuracy measured 76% against chromatic note centers near detected G# minor.",
                                    "rhythm_explanation": "Rhythm score of 95% shows very regular beat-to-beat pulse intervals.",
                                    "tempo_explanation": "Tempo consistency scored 93% around an estimated tempo of 125.0 BPM.",
                                    "reference_differences_summary": None,
                                    "strengths": ["Steady pulse regularity (95%)", "Consistent internal tempo (93%)"],
                                    "areas_to_improve": ["Raise chromatic pitch accuracy from 76%"],
                                    "confidence_note": None,
                                },
                                "timestamp_observations": [],
                                "practice_recommendations": [
                                    {
                                        "priority": 1,
                                        "title": "Slow Tuner Intonation Check",
                                        "exercise": "Sustain single notes slowly with a chromatic tuner around G# minor to tighten pitch centering.",
                                        "next_attempt_focus": "Improve pitch-center accuracy from 76%.",
                                    },
                                    {
                                        "priority": 2,
                                        "title": "Steady Pulse Clapping",
                                        "exercise": "Tap a steady, comfortable pulse while singing short phrases slowly to maintain your 95% beat regularity while focusing on pitch.",
                                        "next_attempt_focus": "Keep pulse steady while lifting pitch accuracy.",
                                    },
                                ],
                                "teacher_insights": None,
                            })
                        }
                    }
                ]
            },
            request=req,
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    cfg = Settings(llm_enabled=True, llm_provider_order="groq", groq_api_key="k")

    status, _, _, payload, _ = generate_structured_ai_assessment(solo_ctx, include_teacher=False, settings=cfg)
    assert status == "completed"
    assert payload is not None
    assert payload.performance_explanation.reference_differences_summary is None
    assert captured_systems[-1] == SOLO_SYSTEM_PROMPT

    ref_ctx = build_assessment_input(
        mode="submission_comparison",
        scores={"overall_score": 84, "pitch_score": 76, "rhythm_score": 95, "tempo_score": 93},
        validity={"key_valid": True, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
        extra_metrics={"reference_key": "G# minor", "student_key": "G# minor", "key_match": True},
    )
    assert ref_ctx["has_reference"] is True
    generate_structured_ai_assessment(ref_ctx, include_teacher=False, settings=cfg)
    assert captured_systems[-1] == REFERENCE_SYSTEM_PROMPT


def test_solo_grounding_rejects_hallucinated_reference_and_ungrounded_claims():
    solo_ctx = build_assessment_input(
        mode="solo",
        scores={"overall_score": 84, "pitch_score": 76, "rhythm_score": 95, "tempo_score": 93, "vocal_stability_score": 88},
        validity={"key_valid": True, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
        extra_metrics={"student_tempo_bpm": 125.0, "student_key": "G# minor"},
    )

    bad_cases = [
        ("with the reference", {"tempo_explanation": "Tempo aligns well with the reference at 125 BPM."}),
        ("matching the reference", {"tempo_explanation": "Tempo scored 93%, matching the reference tempo of 125 BPM closely."}),
        ("compare to the reference", {"recs_exercise": "Record and compare to the reference tempo, aiming for zero drift."}),
        ("backing track", {"recs_exercise": "Play a backing track in G# minor at 125 BPM."}),
        ("higher passages", {"areas_to_improve": ["Maintain vocal stability during higher passages."]}),
        ("note values", {"rhythm_explanation": "Rhythm reflects consistent note values throughout."}),
        ("articulation", {"rhythm_explanation": "Rhythm received 95%, reflecting clean articulation of phrasing."}),
        ("overall musical expression", {"areas_to_improve": ["Overall musical expression could be improved."]}),
        ("subtle dynamics", {"areas_to_improve": ["Integrate subtle dynamics across phrases."]}),
        ("breath support", {"recs_exercise": "Sustain single notes slowly, focusing on breath support."}),
        ("chord", {"recs_exercise": "Play a sustained G# minor chord on a piano or tuner."}),
        ("125 BPM", {"recs_exercise": "Set a metronome to 125 BPM and sing through the melody."}),
    ]
    for _err_phrase, patch in bad_cases:
        pe = {
            "overall_summary": "Solo recording scored 84% overall.",
            "pitch_explanation": "Pitch accuracy was 76% against chromatic note centers.",
            "rhythm_explanation": "Rhythm beat regularity scored 95%.",
            "tempo_explanation": "Internal tempo consistency around the estimated 125.0 BPM scored 93%.",
            "reference_differences_summary": None,
            "strengths": ["Steady pulse (95%)"],
            "areas_to_improve": ["Raise pitch accuracy (76%)"],
            "confidence_note": None,
        }
        pe.update({k: v for k, v in patch.items() if k in pe})
        raw = json.dumps({
            "performance_explanation": pe,
            "timestamp_observations": [],
            "practice_recommendations": [
                {
                    "priority": 1,
                    "title": "Intonation Drill",
                    "exercise": patch.get("recs_exercise", "Check pitch centers slowly on a chromatic tuner."),
                    "next_attempt_focus": "Improve pitch centering.",
                },
                {
                    "priority": 2,
                    "title": "Pulse Steadiness",
                    "exercise": "Maintain steady beat spacing while tapping a comfortable pulse.",
                    "next_attempt_focus": "Keep pulse consistency above 90%.",
                },
            ],
            "teacher_insights": None,
        })
        with pytest.raises(ValueError, match="Solo (?:assessment|practice drill)"):
            validate_and_ground_payload(raw, solo_ctx, include_teacher=False)


def test_solo_grounding_corrective_retry_recovers_from_ungrounded_first_attempt(monkeypatch):
    solo_ctx = build_assessment_input(
        mode="solo",
        scores={"overall_score": 84, "pitch_score": 76, "rhythm_score": 95, "tempo_score": 93, "vocal_stability_score": 88},
        validity={"key_valid": True, "vocal_stability_valid": True, "quality_warning": False},
        segments=[],
        extra_metrics={"student_tempo_bpm": 125.0, "student_key": "G# minor"},
    )
    calls: list[dict] = []

    def fake_post(url, *args, **kwargs):
        body = kwargs.get("json") or {}
        calls.append(json.loads(body["messages"][1]["content"]))
        if len(calls) == 1:
            content = json.dumps({
                "performance_explanation": {
                    "overall_summary": "Strong 84% solo session.",
                    "pitch_explanation": "Pitch accuracy measured 76% against chromatic centers.",
                    "rhythm_explanation": "Rhythm scored 95% with clean articulation of note values.",
                    "tempo_explanation": "Matching the reference tempo of 125 BPM at 93%.",
                    "reference_differences_summary": None,
                    "strengths": ["Steady pulse (95%)"],
                    "areas_to_improve": ["Overall musical expression"],
                    "confidence_note": None,
                },
                "timestamp_observations": [],
                "practice_recommendations": [
                    {
                        "priority": 1,
                        "title": "Chord Drill",
                        "exercise": "Play a sustained G# minor chord on a piano.",
                        "next_attempt_focus": "Match pitch centers.",
                    },
                    {
                        "priority": 2,
                        "title": "Metronome Drill",
                        "exercise": "Set a metronome to 125 BPM and compare to the reference tempo.",
                        "next_attempt_focus": "Keep steady tempo.",
                    },
                ],
                "teacher_insights": None,
            })
        else:
            content = json.dumps({
                "performance_explanation": {
                    "overall_summary": "Solo session scored 84% overall with strong pulse regularity (95%) and internal tempo consistency (93%), while pitch accuracy scored 76%.",
                    "pitch_explanation": "Chromatic pitch-center accuracy scored 76%, showing room to tighten intonation around detected G# minor.",
                    "rhythm_explanation": "Beat-interval pulse regularity scored 95%, indicating steady spacing between detected beats.",
                    "tempo_explanation": "Internal tempo consistency around the estimated 125.0 BPM scored 93%.",
                    "reference_differences_summary": None,
                    "strengths": ["Strong beat-interval regularity (95%)", "Consistent internal tempo (93%)"],
                    "areas_to_improve": ["Raise chromatic pitch accuracy from 76%"],
                    "confidence_note": None,
                },
                "timestamp_observations": [],
                "practice_recommendations": [
                    {
                        "priority": 1,
                        "title": "Slow Tuner Intonation Check",
                        "exercise": "Sing single sustained pitches slowly while watching a chromatic tuner to reduce cents deviation from 76% pitch accuracy.",
                        "next_attempt_focus": "Center sustained notes cleanly on the tuner.",
                    },
                    {
                        "priority": 2,
                        "title": "Self-Paced Pulse Check",
                        "exercise": "Tap a comfortable steady pulse while humming short phrases slowly so pitch remains accurate without losing your 95% rhythm regularity.",
                        "next_attempt_focus": "Keep beat spacing even during intonation practice.",
                    },
                ],
                "teacher_insights": None,
            })
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    cfg = Settings(llm_enabled=True, llm_provider_order="groq", groq_api_key="k")
    status, provider, _, payload, err = generate_structured_ai_assessment(
        solo_ctx, include_teacher=False, settings=cfg
    )
    assert status == "completed", err
    assert provider == "groq"
    assert len(calls) == 2
    assert "validation_repair_required" in calls[1]
    assert payload is not None
    assert "125.0 BPM" in payload.performance_explanation.tempo_explanation


@pytest.mark.asyncio
async def test_solo_previous_take_delta_ignores_assignment_submissions(monkeypatch):
    from datetime import datetime, timedelta, timezone

    from httpx import ASGITransport, AsyncClient

    from app.main import app
    from app.models.analysis import Analysis
    from app.models.education import Assignment, Organisation, OrganisationMembership, Submission
    from app.models.user import User
    from app.services.auth import create_access_token, hash_password
    from tests.conftest import TestSession

    base_t = datetime(2026, 12, 15, 18, 0, 0, tzinfo=timezone.utc)
    user_id = uuid.uuid4()
    solo1_id = uuid.uuid4()
    sub_analysis_id = uuid.uuid4()
    solo2_id = uuid.uuid4()

    async with TestSession() as db:
        user = User(
            id=user_id,
            email=f"delta-{uuid.uuid4().hex[:6]}@musique.local",
            name="Delta Checker",
            password_hash=hash_password("password123"),
        )
        org = Organisation(
            name="Delta Org",
            slug=f"delta-org-{uuid.uuid4().hex[:6]}",
            join_code=f"DLT-{uuid.uuid4().hex[:4]}",
            created_by=user_id,
        )
        db.add_all([user, org])
        await db.flush()
        db.add(OrganisationMembership(organisation_id=org.id, user_id=user_id, role="student", status="active"))
        asgn = Assignment(
            organisation_id=org.id,
            teacher_id=user_id,
            title="Fly Me",
            status="published",
        )
        db.add(asgn)
        await db.flush()

        # Solo take 1 (Scale 1.mp3, score 84)
        db.add(Analysis(
            id=solo1_id,
            user_id=user_id,
            file_url="/uploads/s1.mp3",
            file_name="Scale 1.mp3",
            status="completed",
            overall_score=84,
            pitch_score=76,
            rhythm_score=95,
            tempo_score=93,
            vocal_stability_score=88,
            result_json={"pitch_data": [], "waveform_data": [], "rhythm_data": {}, "mistakes": []},
            created_at=base_t,
        ))
        # Intervening assignment submission analysis (score 86 — must NOT be compared against solo takes!)
        db.add(Analysis(
            id=sub_analysis_id,
            user_id=user_id,
            file_url="/uploads/sub.mp3",
            file_name="Fly Me — Scale 2.mp3",
            status="completed",
            overall_score=86,
            pitch_score=79,
            rhythm_score=94,
            tempo_score=95,
            vocal_stability_score=86,
            result_json={"pitch_data": [], "waveform_data": [], "rhythm_data": {}, "mistakes": []},
            created_at=base_t + timedelta(minutes=10),
        ))
        db.add(Submission(
            assignment_id=asgn.id,
            student_id=user_id,
            analysis_id=sub_analysis_id,
            storage_key="sub.mp3",
            file_url="/uploads/sub.mp3",
            file_name="Scale 2.mp3",
            status="analyzed",
        ))
        # Solo take 2 (Scale 1.mp3, score 84)
        db.add(Analysis(
            id=solo2_id,
            user_id=user_id,
            file_url="/uploads/s1_take2.mp3",
            file_name="Scale 1.mp3",
            status="completed",
            overall_score=84,
            pitch_score=76,
            rhythm_score=95,
            tempo_score=93,
            vocal_stability_score=88,
            result_json={"pitch_data": [], "waveform_data": [], "rhythm_data": {}, "mistakes": []},
            created_at=base_t + timedelta(minutes=20),
        ))
        await db.commit()

    token = create_access_token(user_id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get(f"/api/analyze/{solo2_id}/result", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200, res.text
        delta = res.json()["attempt_delta"]
        assert delta is not None
        # Must compare against solo1_id (score 84 -> delta 0), NOT sub_analysis_id (score 86 -> -2)!
        assert delta["previous_id"] == str(solo1_id)
        assert delta["score_delta"] == 0


