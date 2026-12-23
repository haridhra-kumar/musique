from __future__ import annotations

import threading
import uuid

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.models.analysis import Analysis, AnalysisFeedback, AnalysisTimestamp
from app.models.education import (
    AIAssessment,
    Assignment,
    ClassStudent,
    Organisation,
    OrganisationMembership,
    PracticeClass,
    ReferenceTrack,
    Submission,
)
from app.models.user import User
from app.services import task_dispatcher
from app.services.auth import create_access_token, hash_password
from app.services.storage import StorageError, StorageNotFoundError
from tasks import analyze_task, job_runner
from tests.conftest import TestSession


def _cloud_run_settings() -> Settings:
    return Settings(
        task_runner="cloud_run_job",
        gcp_project_id="musique-prod",
        gcp_region="us-central1",
        cloud_run_job_name="musique-worker-job",
        cloud_run_job_timeout_seconds=600,
        storage_backend="local",
        upload_dir="test_uploads",
        llm_enabled=True,
        llm_provider_order="groq",
        groq_api_key="test-key",
    )


def _fake_dsp_result(score: int = 86) -> dict:
    return {
        "overall_score": score,
        "pitch_score": 84,
        "rhythm_score": 88,
        "tempo_score": 87,
        "vocal_stability_score": 85,
        "key_detected": "C major",
        "octave_shift": 0,
        "tempo_bpm": 120.0,
        "quality_warning": False,
        "snr_db": 28.0,
        "duration_seconds": 6.0,
        "processing_time_seconds": 0.2,
        "mistakes": [
            {
                "timestamp": "00:02",
                "time_seconds": 2.0,
                "start_time": 1.8,
                "end_time": 2.6,
                "type": "pitch",
                "severity": "medium",
                "description": "Slightly flat around C4",
                "confidence": 0.9,
            }
        ],
        "feedback_beginner": "Nice pitch control.",
        "feedback_musician": "Minor pitch drift at 2s.",
        "pitch_data": [],
        "waveform_data": [],
        "rhythm_data": {},
    }


@pytest.mark.asyncio
async def test_cloud_run_job_dispatch_and_failure_updates_db(client, tmp_path, monkeypatch):
    cfg = _cloud_run_settings()
    cfg.upload_dir = str(tmp_path)
    monkeypatch.setattr(task_dispatcher, "get_settings", lambda: cfg)

    captured_requests: list[dict] = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured_requests.append({"url": url, "headers": headers, "json": json})
            return httpx.Response(
                200,
                json={"name": f"projects/musique-prod/locations/us-central1/jobs/musique-worker-job/executions/exec-{len(captured_requests)}"},
                request=httpx.Request("POST", url),
            )

    async def fake_token():
        return "ya29.mock-token"

    monkeypatch.setattr(task_dispatcher, "_get_gcp_access_token", fake_token)
    monkeypatch.setattr(task_dispatcher.httpx, "AsyncClient", FakeAsyncClient)

    # Ensure Redis/Celery is never probed when TASK_RUNNER=cloud_run_job
    def fail_broker_probe():
        raise AssertionError("Celery broker must not be probed in cloud_run_job mode")

    monkeypatch.setattr(analyze_task, "is_celery_broker_available", fail_broker_probe)

    # Create teacher & student + org/class/assignment
    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    async with TestSession() as db:
        t = User(id=teacher_id, email="cr-teacher@example.com", name="Teacher", password_hash=hash_password("pass1234"))
        s = User(id=student_id, email="cr-student@example.com", name="Student", password_hash=hash_password("pass1234"))
        db.add_all([t, s])
        await db.flush()
        org = Organisation(name="CR Studio", slug="cr-studio", join_code="CR-1001", created_by=teacher_id)
        db.add(org)
        await db.flush()
        db.add(OrganisationMembership(organisation_id=org.id, user_id=teacher_id, role="teacher", status="active"))
        db.add(OrganisationMembership(organisation_id=org.id, user_id=student_id, role="student", status="active"))
        cls = PracticeClass(organisation_id=org.id, name="Choir", join_code="CHR1", created_by=teacher_id)
        db.add(cls)
        await db.flush()
        db.add(ClassStudent(class_id=cls.id, student_id=student_id))
        asgn = Assignment(
            organisation_id=org.id,
            class_id=cls.id,
            teacher_id=teacher_id,
            title="Cloud Run Assignment",
            status="published",
        )
        db.add(asgn)
        await db.commit()
        asgn_id = asgn.id

    teacher_headers = {"Authorization": f"Bearer {create_access_token(str(teacher_id))}"}
    student_headers = {"Authorization": f"Bearer {create_access_token(str(student_id))}"}

    # 1. Soundcheck upload dispatches Cloud Run Job with exact overrides
    from app.services import storage

    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    res_ana = await client.post(
        "/api/analyze/upload",
        headers=student_headers,
        files={"file": ("solo.wav", b"RIFF-solo", "audio/wav")},
    )
    assert res_ana.status_code == 202
    assert len(captured_requests) == 1
    req1 = captured_requests[0]
    assert req1["url"] == "https://us-central1-run.googleapis.com/v2/projects/musique-prod/locations/us-central1/jobs/musique-worker-job:run"
    assert req1["headers"]["Authorization"] == "Bearer ya29.mock-token"
    envs1 = {e["name"]: e["value"] for e in req1["json"]["overrides"]["containerOverrides"][0]["env"]}
    assert envs1["TASK_KIND"] == "analysis"
    assert envs1["TARGET_ID"] == res_ana.json()["job_id"]
    assert envs1["STORAGE_KEY"].endswith(".wav")

    # 2. Teacher reference upload dispatches Cloud Run Job
    res_ref = await client.post(
        "/api/assignments/reference-tracks",
        headers=teacher_headers,
        data={"title": "CR Ref"},
        files={"file": ("ref.wav", b"RIFF-ref", "audio/wav")},
    )
    assert res_ref.status_code == 201
    envs2 = {e["name"]: e["value"] for e in captured_requests[1]["json"]["overrides"]["containerOverrides"][0]["env"]}
    assert envs2["TASK_KIND"] == "reference_track"
    assert envs2["TARGET_ID"] == res_ref.json()["id"]

    # 3. Student submission dispatches Cloud Run Job
    res_sub = await client.post(
        f"/api/assignments/{asgn_id}/submit",
        headers=student_headers,
        files={"file": ("sub.wav", b"RIFF-sub", "audio/wav")},
    )
    assert res_sub.status_code == 202
    envs3 = {e["name"]: e["value"] for e in captured_requests[2]["json"]["overrides"]["containerOverrides"][0]["env"]}
    assert envs3["TASK_KIND"] == "submission"
    assert envs3["TARGET_ID"] == res_sub.json()["id"]

    # 3b. Manual AI regenerate dispatches analysis_ai job
    completed_id = uuid.UUID(res_ana.json()["job_id"])
    async with TestSession() as db:
        ana_done = (await db.execute(select(Analysis).where(Analysis.id == completed_id))).scalar_one()
        ana_done.status = "completed"
        ana_done.overall_score = 84
        await db.commit()

    monkeypatch.setattr("app.services.assessment_builder.is_llm_configured", lambda _c=None: True)
    res_ai = await client.post(
        f"/api/analyze/{completed_id}/ai-assessment/regenerate?force=true",
        headers=student_headers,
    )
    assert res_ai.status_code == 200
    assert res_ai.json()["ai_assessment_status"] == "queued"
    envs4 = {e["name"]: e["value"] for e in captured_requests[3]["json"]["overrides"]["containerOverrides"][0]["env"]}
    assert envs4["TASK_KIND"] == "analysis_ai"
    assert envs4["TARGET_ID"] == str(completed_id)
    assert envs4["FORCE"] == "true"

    # 3c. Duplicate call while AI job is actively queued does NOT spawn a duplicate Cloud Run execution
    res_dup = await client.post(
        f"/api/analyze/{completed_id}/ai-assessment/regenerate?force=true",
        headers=student_headers,
    )
    assert res_dup.status_code == 200
    assert res_dup.json()["ai_assessment_status"] == "queued"
    assert len(captured_requests) == 4

    # 4. Dispatch 403 Permission Denied updates DB status to failed cleanly (never stuck processing)
    async with TestSession() as db:
        ai_row = (await db.execute(select(AIAssessment).where(AIAssessment.analysis_id == completed_id))).scalar_one()
        ai_row.status = "failed"
        await db.commit()

    class DeniedAsyncClient(FakeAsyncClient):
        async def post(self, url, headers=None, json=None):
            return httpx.Response(403, json={"error": {"message": "Permission denied"}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(task_dispatcher.httpx, "AsyncClient", DeniedAsyncClient)
    res_ai_fail = await client.post(
        f"/api/analyze/{completed_id}/ai-assessment/regenerate?force=true",
        headers=student_headers,
    )
    assert res_ai_fail.status_code == 200
    assert res_ai_fail.json()["ai_assessment_status"] == "failed"

    res_fail = await client.post(
        "/api/analyze/upload",
        headers=student_headers,
        files={"file": ("denied.wav", b"RIFF-denied", "audio/wav")},
    )
    assert res_fail.status_code == 503
    async with TestSession() as db:
        failed_ana = (
            await db.execute(select(Analysis).where(Analysis.file_name == "denied.wav"))
        ).scalar_one()
        assert failed_ana.status == "failed"
        assert "run.jobs.runWithOverrides" in (failed_ana.error_message or "")

    # 5. Invalid UUID validation fails immediately before any HTTP call
    with pytest.raises(task_dispatcher.TaskDispatchError, match="Invalid analysis_id"):
        await task_dispatcher.dispatch_analysis_job(analysis_id="not-a-uuid", storage_key="x.wav", cfg=cfg)


def test_job_runner_inline_ai_and_dsp_isolation_on_ai_failure(tmp_path, monkeypatch):
    sync_engine = create_engine("sqlite:///./test.db")
    SyncSessionLocal = sessionmaker(bind=sync_engine)
    monkeypatch.setattr(analyze_task, "SyncSession", SyncSessionLocal)

    disposed_count = 0
    monkeypatch.setattr(job_runner, "dispose_sync_engine", lambda: nonlocal_inc())

    def nonlocal_inc():
        nonlocal disposed_count
        disposed_count += 1

    # Never spawn daemon threads in Cloud Run Job execution
    def forbid_thread(*args, **kwargs):
        raise AssertionError("Daemon thread must not be spawned inside Cloud Run Job")

    monkeypatch.setattr(threading, "Thread", forbid_thread)

    from app.services import storage

    cfg = _cloud_run_settings()
    cfg.upload_dir = str(tmp_path)
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr("app.services.assessment_builder.get_settings", lambda: cfg)
    monkeypatch.setattr("app.services.assessment_builder.is_llm_configured", lambda _c=None: True)

    key = "inline_test.wav"
    (tmp_path / key).write_bytes(b"RIFF-data")

    ana_id = uuid.uuid4()
    user_id = uuid.uuid4()
    with SyncSessionLocal() as db:
        db.add(User(id=user_id, email=f"job-{uuid.uuid4().hex[:6]}@example.com", name="Job", password_hash=hash_password("pw123456")))
        db.flush()
        db.add(Analysis(id=ana_id, user_id=user_id, storage_key=key, file_url=f"/uploads/{key}", file_name="inline.wav", status="processing"))
        db.commit()

    import pipeline

    dsp_calls = 0

    def fake_analyze(path):
        nonlocal dsp_calls
        dsp_calls += 1
        return _fake_dsp_result(score=89)

    monkeypatch.setattr(pipeline, "analyze", fake_analyze)

    # First run: AI fails, DSP MUST stay completed!
    monkeypatch.setattr(
        "app.services.assessment_builder.generate_structured_ai_assessment",
        lambda *args, **kwargs: ("failed", "groq", None, None, "Provider 503"),
    )
    rc1 = job_runner.main(["--kind", "analysis", "--target-id", str(ana_id), "--storage-key", key])
    assert rc1 == 0
    assert dsp_calls == 1
    assert disposed_count == 1

    with SyncSessionLocal() as db:
        ana = db.execute(select(Analysis).where(Analysis.id == ana_id)).scalar_one()
        ai = db.execute(select(AIAssessment).where(AIAssessment.analysis_id == ana_id)).scalar_one()
        assert ana.status == "completed"
        assert ana.overall_score == 89
        assert ai.status == "failed"

    # Second run (duplicate/retry execution): DSP is skipped idempotently, timestamps not duplicated, AI now completes!
    from app.schemas.ai_assessment import (
        AIAssessmentPayload,
        PerformanceExplanationOut,
        PracticeRecommendationOut,
    )

    good_ai = AIAssessmentPayload(
        performance_explanation=PerformanceExplanationOut(
            overall_summary="Solid solo performance scoring 89%.",
            pitch_explanation="Pitch scored 84%.",
            rhythm_explanation="Rhythm scored 88%.",
            tempo_explanation="Estimated tempo 120 BPM with 87% consistency.",
            strengths=["Steady rhythm (88%)"],
            areas_to_improve=["Tighten intonation at 00:02"],
        ),
        timestamp_observations=[],
        practice_recommendations=[
            PracticeRecommendationOut(
                priority=1,
                title="Intonation Check",
                exercise="Sustain notes slowly with a chromatic tuner.",
                next_attempt_focus="Center pitch around C4.",
            )
        ],
    )
    monkeypatch.setattr(
        "app.services.assessment_builder.generate_structured_ai_assessment",
        lambda *args, **kwargs: ("completed", "gemini", "gemini-3.5-flash-lite", good_ai, None),
    )

    rc2 = job_runner.main(["--kind", "analysis", "--target-id", str(ana_id), "--storage-key", key])
    assert rc2 == 0
    assert dsp_calls == 1  # DSP NOT re-run on duplicate execution!
    assert disposed_count == 2

    with SyncSessionLocal() as db:
        ts_count = len(db.execute(select(AnalysisTimestamp).where(AnalysisTimestamp.analysis_id == ana_id)).scalars().all())
        fb_count = len(db.execute(select(AnalysisFeedback).where(AnalysisFeedback.analysis_id == ana_id)).scalars().all())
        ai2 = db.execute(select(AIAssessment).where(AIAssessment.analysis_id == ana_id)).scalar_one()
        assert ts_count == 1
        assert fb_count == 1
        assert ai2.status == "completed"


def test_job_runner_retry_classification_and_submission_idempotency(tmp_path, monkeypatch):
    sync_engine = create_engine("sqlite:///./test.db")
    SyncSessionLocal = sessionmaker(bind=sync_engine)
    monkeypatch.setattr(analyze_task, "SyncSession", SyncSessionLocal)
    monkeypatch.setattr(job_runner, "dispose_sync_engine", lambda: None)

    # 1. Invalid task ID / kind exits 0 permanently without crashing or retrying
    assert job_runner.main(["--kind", "analysis", "--target-id", "bad-uuid", "--storage-key", "x.wav"]) == 0
    assert job_runner.main(["--kind", "unknown_kind", "--target-id", str(uuid.uuid4())]) == 0

    # 2. Missing object (StorageNotFoundError) marks failed and returns 0 (no wasted Cloud Run retries)
    from app.services import storage

    ana_id = uuid.uuid4()
    user_id = uuid.uuid4()
    sub_id = uuid.uuid4()
    ref_id = uuid.uuid4()
    asgn_id = uuid.uuid4()
    org_id = uuid.uuid4()
    with SyncSessionLocal() as db:
        db.add(User(id=user_id, email=f"retry-{uuid.uuid4().hex[:6]}@example.com", name="Retry", password_hash=hash_password("pw123456")))
        db.flush()
        db.add(Organisation(id=org_id, name="R Org", slug=f"ro-{uuid.uuid4().hex[:4]}", join_code=f"R{uuid.uuid4().hex[:4]}", created_by=user_id))
        db.flush()
        db.add(ReferenceTrack(id=ref_id, organisation_id=org_id, uploaded_by=user_id, title="Ref", file_name="ref.wav", storage_key="ref.wav", file_url="/uploads/ref.wav", analysis_status="completed", analysis_json=_fake_dsp_result(90)))
        db.add(Assignment(id=asgn_id, organisation_id=org_id, teacher_id=user_id, reference_track_id=ref_id, title="Sub Retry", status="published"))
        db.add(Analysis(id=ana_id, user_id=user_id, storage_key="missing.wav", file_url="/uploads/missing.wav", file_name="m.wav", status="processing"))
        db.add(Submission(id=sub_id, assignment_id=asgn_id, student_id=user_id, analysis_id=ana_id, storage_key="sub.wav", file_url="/uploads/sub.wav", file_name="sub.wav", status="processing"))
        db.commit()

    def raise_not_found(_key):
        raise StorageNotFoundError("Missing audio")

    monkeypatch.setattr(storage, "get_file_path_info_sync", raise_not_found)
    assert job_runner.main(["--kind", "analysis", "--target-id", str(ana_id), "--storage-key", "missing.wav"]) == 0
    with SyncSessionLocal() as db:
        assert db.execute(select(Analysis).where(Analysis.id == ana_id)).scalar_one().status == "failed"

    # 3. Transient StorageError exits 1 so Cloud Run retries up to maxRetries
    def raise_transient(_key):
        raise StorageError("Transient R2 timeout")

    monkeypatch.setattr(storage, "get_file_path_info_sync", raise_transient)
    assert job_runner.main(["--kind", "submission", "--target-id", str(sub_id)]) == 1
    with SyncSessionLocal() as db:
        assert db.execute(select(Submission).where(Submission.id == sub_id)).scalar_one().status == "analysis_failed"

    # 4. Retry succeeds cleanly and subsequent duplicate run skips DSP idempotently
    stu_file = tmp_path / "sub.wav"
    stu_file.write_bytes(b"RIFF-sub")
    monkeypatch.setattr(storage, "get_file_path_info_sync", lambda _k: (str(stu_file), False))

    import pipeline
    from pipeline import compare as compare_mod

    compare_calls = 0
    monkeypatch.setattr(pipeline, "analyze", lambda _p: _fake_dsp_result(82))

    def fake_compare(_ref, _stu, key_mode="allow_octave"):
        nonlocal compare_calls
        compare_calls += 1
        return {
            "overall_comparison_score": 85,
            "pitch_accuracy": 83,
            "rhythm_accuracy": 86,
            "tempo_accuracy": 87,
            "vocal_stability_score": 85,
            "mean_abs_cents_diff": 12.0,
            "pitch_bias": 0.0,
            "octave_offset_semitones": 0,
            "reference_tempo_bpm": 120.0,
            "student_tempo_bpm": 120.0,
            "tempo_diff_bpm": 0.0,
            "reference_key": "C major",
            "student_key": "C major",
            "key_match": True,
            "key_mode": key_mode,
            "difference_segments": [],
            "areas_for_improvement": [],
            "aligned_pitch_comparison": [],
            "reference_waveform": [],
            "student_waveform": [],
        }

    monkeypatch.setattr(compare_mod, "compare_to_reference", fake_compare)
    monkeypatch.setattr(
        "app.services.assessment_builder.enqueue_submission_ai_assessment_sync",
        lambda *_a, **_kw: (None, False),
    )

    assert job_runner.main(["--kind", "submission", "--target-id", str(sub_id)]) == 0
    assert job_runner.main(["--kind", "submission", "--target-id", str(sub_id)]) == 0
    assert compare_calls == 1
    with SyncSessionLocal() as db:
        sub = db.execute(select(Submission).where(Submission.id == sub_id)).scalar_one()
        assert sub.status == "analyzed"
        assert sub.error_message is None
        assert sub.overall_comparison_score == 85
