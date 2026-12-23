from __future__ import annotations

import threading
import uuid

import pytest
from fastapi import BackgroundTasks
from sqlalchemy import select

from app.config import Settings
from app.models.analysis import Analysis
from app.models.education import (
    AIAssessment,
    Assignment,
    ClassStudent,
    Organisation,
    OrganisationMembership,
    PracticeClass,
    Submission,
)
from app.models.user import User
from app.services import storage, task_dispatcher
from app.services.auth import create_access_token, hash_password
from tasks import analyze_task
from tests.conftest import TestSession


def _celery_settings() -> Settings:
    return Settings(
        task_runner="celery",
        redis_url="rediss://default:token@upstash.example.com:6379/0",
        celery_broker_url="rediss://default:token@upstash.example.com:6379/0",
        celery_result_backend="rediss://default:token@upstash.example.com:6379/0",
        storage_backend="local",
        upload_dir="test_uploads",
        llm_enabled=True,
        llm_provider_order="groq",
        groq_api_key="test-key",
    )


@pytest.mark.asyncio
async def test_celery_mode_dispatches_all_five_task_types_without_probe_or_fallback(client, tmp_path, monkeypatch):
    cfg = _celery_settings()
    cfg.upload_dir = str(tmp_path)
    monkeypatch.setattr(task_dispatcher, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(analyze_task, "get_settings", lambda: cfg)
    monkeypatch.setattr("app.services.assessment_builder.is_llm_configured", lambda _c=None: True)

    def forbid_probe():
        raise AssertionError("is_celery_broker_available() must be bypassed when TASK_RUNNER=celery")

    orig_thread = threading.Thread

    def forbid_fallback_thread(*args, **kwargs):
        if kwargs.get("daemon") and not kwargs.get("name"):
            raise AssertionError("Daemon threading.Thread fallback must not run in TASK_RUNNER=celery")
        return orig_thread(*args, **kwargs)

    def forbid_ai_thread(*args, **kwargs):
        raise AssertionError("_safe_run_ai_thread fallback must not run in TASK_RUNNER=celery")

    monkeypatch.setattr(analyze_task, "is_celery_broker_available", forbid_probe)
    monkeypatch.setattr(threading, "Thread", forbid_fallback_thread)
    monkeypatch.setattr(analyze_task, "_safe_run_ai_thread", forbid_ai_thread)
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("BackgroundTasks must not run in TASK_RUNNER=celery")))

    calls: list[tuple[str, tuple, dict]] = []
    monkeypatch.setattr(analyze_task.run_analysis, "delay", lambda *a, **kw: calls.append(("run_analysis", a, kw)))
    monkeypatch.setattr(analyze_task.run_reference_track, "delay", lambda *a, **kw: calls.append(("run_reference_track", a, kw)))
    monkeypatch.setattr(analyze_task.run_submission_analysis, "delay", lambda *a, **kw: calls.append(("run_submission_analysis", a, kw)))
    monkeypatch.setattr(analyze_task.run_analysis_ai_assessment, "apply_async", lambda *a, **kw: calls.append(("run_analysis_ai_assessment", a, kw)))
    monkeypatch.setattr(analyze_task.run_submission_ai_assessment, "apply_async", lambda *a, **kw: calls.append(("run_submission_ai_assessment", a, kw)))

    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    async with TestSession() as db:
        db.add(User(id=teacher_id, email="cel-t@example.com", name="T", password_hash=hash_password("pw123456")))
        db.add(User(id=student_id, email="cel-s@example.com", name="S", password_hash=hash_password("pw123456")))
        await db.flush()
        org = Organisation(name="Celery Studio", slug="cel-studio", join_code="CEL1", created_by=teacher_id)
        db.add(org)
        await db.flush()
        db.add(OrganisationMembership(organisation_id=org.id, user_id=teacher_id, role="teacher", status="active"))
        db.add(OrganisationMembership(organisation_id=org.id, user_id=student_id, role="student", status="active"))
        cls = PracticeClass(organisation_id=org.id, name="Celery Class", join_code="CC1", created_by=teacher_id)
        db.add(cls)
        await db.flush()
        db.add(ClassStudent(class_id=cls.id, student_id=student_id))
        asgn = Assignment(organisation_id=org.id, class_id=cls.id, teacher_id=teacher_id, title="Celery Asgn", status="published")
        db.add(asgn)
        await db.commit()
        asgn_id = asgn.id

    teacher_headers = {"Authorization": f"Bearer {create_access_token(str(teacher_id))}"}
    student_headers = {"Authorization": f"Bearer {create_access_token(str(student_id))}"}

    # 1. Soundcheck analysis -> run_analysis.delay
    r1 = await client.post("/api/analyze/upload", headers=student_headers, files={"file": ("s.wav", b"RIFF-1", "audio/wav")})
    assert r1.status_code == 202
    ana_id = r1.json()["job_id"]
    assert calls[-1][0] == "run_analysis"
    assert calls[-1][1][0] == ana_id

    # 2. Reference track -> run_reference_track.delay
    r2 = await client.post("/api/assignments/reference-tracks", headers=teacher_headers, data={"title": "Ref"}, files={"file": ("r.wav", b"RIFF-2", "audio/wav")})
    assert r2.status_code == 201
    assert calls[-1][0] == "run_reference_track"
    assert calls[-1][1][0] == r2.json()["id"]

    # 3. Student submission -> run_submission_analysis.delay
    r3 = await client.post(f"/api/assignments/{asgn_id}/submit", headers=student_headers, files={"file": ("sub.wav", b"RIFF-3", "audio/wav")})
    assert r3.status_code == 202
    sub_id = r3.json()["id"]
    assert calls[-1] == ("run_submission_analysis", (sub_id,), {})

    # Mark analysis & submission completed so AI regenerate endpoints run
    async with TestSession() as db:
        ana = (await db.execute(select(Analysis).where(Analysis.id == uuid.UUID(ana_id)))).scalar_one()
        ana.status = "completed"
        ana.overall_score = 85
        sub = (await db.execute(select(Submission).where(Submission.id == uuid.UUID(sub_id)))).scalar_one()
        sub.status = "analyzed"
        sub.overall_comparison_score = 86
        await db.commit()

    # 4. Analysis AI regenerate -> run_analysis_ai_assessment.apply_async
    r4 = await client.post(f"/api/analyze/{ana_id}/ai-assessment/regenerate?force=true", headers=student_headers)
    assert r4.status_code == 200
    assert calls[-1][0] == "run_analysis_ai_assessment"
    assert calls[-1][2]["args"] == (ana_id,)
    assert calls[-1][2]["kwargs"] == {"force": True}

    # 5. Submission AI regenerate -> run_submission_ai_assessment.apply_async
    r5 = await client.post(f"/api/submissions/{sub_id}/ai-assessment/regenerate?force=false", headers=student_headers)
    assert r5.status_code == 200
    assert calls[-1][0] == "run_submission_ai_assessment"
    assert calls[-1][2]["args"] == (sub_id,)
    assert calls[-1][2]["kwargs"] == {"force": False}

    # 6. Worker-side dispatch_ai_assessment in TASK_RUNNER=celery uses apply_async without probing or threading
    analyze_task.dispatch_ai_assessment(kind="analysis", target_id=ana_id, force=False)
    assert calls[-1][0] == "run_analysis_ai_assessment"
    analyze_task.dispatch_ai_assessment(kind="submission", target_id=sub_id, force=True)
    assert calls[-1][0] == "run_submission_ai_assessment"


@pytest.mark.asyncio
async def test_celery_mode_broker_failure_raises_without_fallback_and_updates_db(client, tmp_path, monkeypatch):
    cfg = _celery_settings()
    cfg.upload_dir = str(tmp_path)
    monkeypatch.setattr(task_dispatcher, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(analyze_task, "get_settings", lambda: cfg)
    monkeypatch.setattr("app.services.assessment_builder.is_llm_configured", lambda _c=None: True)

    orig_thread = threading.Thread

    def forbid_fallback_thread(*args, **kwargs):
        if kwargs.get("daemon") and not kwargs.get("name"):
            raise AssertionError("Must not fall back to daemon thread in TASK_RUNNER=celery")
        return orig_thread(*args, **kwargs)

    def forbid_bg(*args, **kwargs):
        raise AssertionError("Must not fall back to BackgroundTasks in TASK_RUNNER=celery")

    monkeypatch.setattr(threading, "Thread", forbid_fallback_thread)
    monkeypatch.setattr(analyze_task, "_safe_run_ai_thread", forbid_bg)
    monkeypatch.setattr(BackgroundTasks, "add_task", forbid_bg)
    monkeypatch.setattr(analyze_task, "run_analysis_background", forbid_bg)
    monkeypatch.setattr(analyze_task, "run_reference_track_background", forbid_bg)
    monkeypatch.setattr(analyze_task, "run_submission_analysis_background", forbid_bg)

    def broker_down(*args, **kwargs):
        raise ConnectionError("Upstash Redis unreachable")

    monkeypatch.setattr(analyze_task.run_analysis, "delay", broker_down)
    monkeypatch.setattr(analyze_task.run_reference_track, "delay", broker_down)
    monkeypatch.setattr(analyze_task.run_submission_analysis, "delay", broker_down)
    monkeypatch.setattr(analyze_task.run_analysis_ai_assessment, "apply_async", broker_down)
    monkeypatch.setattr(analyze_task.run_submission_ai_assessment, "apply_async", broker_down)

    uid = uuid.uuid4()
    tid = uuid.uuid4()
    ana_id = uuid.uuid4()
    sub_id = uuid.uuid4()
    async with TestSession() as db:
        db.add(User(id=uid, email="cel-fail@example.com", name="Fail", password_hash=hash_password("pw123456")))
        db.add(User(id=tid, email="cel-fail-t@example.com", name="FailT", password_hash=hash_password("pw123456")))
        await db.flush()
        org = Organisation(name="Fail Studio", slug="fail-studio", join_code="FAIL1", created_by=tid)
        db.add(org)
        await db.flush()
        db.add(OrganisationMembership(organisation_id=org.id, user_id=tid, role="teacher", status="active"))
        db.add(OrganisationMembership(organisation_id=org.id, user_id=uid, role="student", status="active"))
        cls = PracticeClass(organisation_id=org.id, name="Fail Class", join_code="FC1", created_by=tid)
        db.add(cls)
        await db.flush()
        db.add(ClassStudent(class_id=cls.id, student_id=uid))
        asgn = Assignment(organisation_id=org.id, class_id=cls.id, teacher_id=tid, title="Fail Asgn", status="published")
        db.add(asgn)
        await db.flush()
        db.add(Analysis(id=ana_id, user_id=uid, storage_key="done.wav", file_url="/uploads/done.wav", file_name="done.wav", status="completed", overall_score=80))
        db.add(Submission(id=sub_id, assignment_id=asgn.id, student_id=uid, analysis_id=ana_id, storage_key="done.wav", file_url="/uploads/done.wav", file_name="done.wav", status="analyzed", overall_comparison_score=80))
        await db.commit()
        asgn_id = asgn.id

    s_headers = {"Authorization": f"Bearer {create_access_token(str(uid))}"}
    t_headers = {"Authorization": f"Bearer {create_access_token(str(tid))}"}

    # All 3 DSP upload endpoints fail with 503 and mark DB failed
    r_ana = await client.post("/api/analyze/upload", headers=s_headers, files={"file": ("fail_ana.wav", b"RIFF", "audio/wav")})
    assert r_ana.status_code == 503

    r_ref = await client.post("/api/assignments/reference-tracks", headers=t_headers, data={"title": "Fail Ref"}, files={"file": ("fail_ref.wav", b"RIFF", "audio/wav")})
    assert r_ref.status_code == 503

    r_sub = await client.post(f"/api/assignments/{asgn_id}/submit", headers=s_headers, files={"file": ("fail_sub.wav", b"RIFF", "audio/wav")})
    assert r_sub.status_code == 503

    # AI regenerate endpoints record failed status cleanly without daemon-thread fallback
    r_ai_ana = await client.post(f"/api/analyze/{ana_id}/ai-assessment/regenerate", headers=s_headers)
    assert r_ai_ana.status_code == 200
    assert r_ai_ana.json()["ai_assessment_status"] == "failed"

    r_ai_sub = await client.post(f"/api/submissions/{sub_id}/ai-assessment/regenerate", headers=s_headers)
    assert r_ai_sub.status_code == 200
    assert r_ai_sub.json()["ai_assessment_status"] == "failed"

    # Worker-side dispatch_ai_assessment propagates error rather than falling back to thread
    with pytest.raises(ConnectionError, match="Upstash Redis unreachable"):
        analyze_task.dispatch_ai_assessment(kind="analysis", target_id=str(ana_id), force=False)

    async with TestSession() as db:
        fa = (await db.execute(select(Analysis).where(Analysis.file_name == "fail_ana.wav"))).scalar_one()
        assert fa.status == "failed"
        ai_a = (await db.execute(select(AIAssessment).where(AIAssessment.analysis_id == ana_id))).scalar_one()
        assert ai_a.status == "failed"


@pytest.mark.asyncio
async def test_auto_mode_preserves_local_background_fallback(monkeypatch):
    auto_cfg = Settings(task_runner="auto")
    bg = BackgroundTasks()
    monkeypatch.setattr(analyze_task, "is_celery_broker_available", lambda: False)

    ran = await task_dispatcher.dispatch_analysis_job(
        analysis_id=str(uuid.uuid4()),
        storage_key="local.wav",
        background_tasks=bg,
        cfg=auto_cfg,
    )
    assert ran == "background"
    assert len(bg.tasks) == 1
