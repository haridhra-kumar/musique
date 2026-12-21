"""End-to-end tests for Organisation Admin, Teacher, Student, Comparison, Review, and RBAC."""
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def _make_mock_analysis(freq: float = 440.0, bpm: float = 120.0, score: int = 88) -> dict:
    return {
        "overall_score": score,
        "pitch_score": score,
        "rhythm_score": 86,
        "tempo_score": 90,
        "vocal_stability_score": 85,
        "key_detected": "A minor",
        "octave_shift": 0,
        "tempo_bpm": bpm,
        "quality_warning": False,
        "snr_db": 26.0,
        "duration_seconds": 12.0,
        "processing_time_seconds": 0.4,
        "mistakes": [],
        "feedback_beginner": "Solid performance.",
        "feedback_musician": "Steady intonation.",
        "pitch_data": [
            {"time": round(i * 0.1, 2), "freq": freq, "confidence": 0.92, "note": "A4"}
            for i in range(60)
        ],
        "waveform_data": [{"time": round(i * 0.2, 2), "amp": 0.5} for i in range(30)],
        "rhythm_data": {
            "tempo": bpm,
            "beat_count": 24,
            "beat_confidence": 0.9,
            "tempo_curve": [{"time": float(i), "bpm": bpm} for i in range(6)],
        },
    }


@pytest.mark.asyncio
async def test_full_teacher_student_practice_workflow(monkeypatch):
    # Mock pipeline.analyze and disable Celery broker so FastAPI BackgroundTasks runs directly
    monkeypatch.setattr("pipeline.analyze", lambda path: _make_mock_analysis())
    from tasks.analyze_task import run_reference_track, run_submission_analysis

    def _no_celery(*args, **kwargs):
        raise ConnectionError("No broker in test")

    monkeypatch.setattr(run_reference_track, "delay", _no_celery)
    monkeypatch.setattr(run_submission_analysis, "delay", _no_celery)

    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as admin_c,
        AsyncClient(transport=transport, base_url="http://test") as teacher_c,
        AsyncClient(transport=transport, base_url="http://test") as student_c,
        AsyncClient(transport=transport, base_url="http://test") as outsider_c,
    ):
        # 1. Register Organisation + Org Admin
        r = await admin_c.post("/api/auth/register", json={
            "email": "admin@conservatory.edu",
            "name": "Maestro Admin",
            "password": "password123",
            "role": "org_admin",
            "organisation_name": "Conservatory Studio",
        })
        assert r.status_code == 201, r.text
        admin_token = r.json()["access_token"]
        admin_c.headers["Authorization"] = f"Bearer {admin_token}"
        assert r.json()["user"]["role"] == "org_admin"
        assert r.json()["user"]["organisation_name"] == "Conservatory Studio"

        # 2. Admin invites a Teacher
        r = await admin_c.post("/api/orgs/current/invitations", json={
            "email": "teacher@conservatory.edu",
            "role": "teacher",
        })
        assert r.status_code == 201
        teacher_invite_code = r.json()["code"]

        # 3. Teacher registers with invite code
        r = await teacher_c.post("/api/auth/register", json={
            "email": "teacher@conservatory.edu",
            "name": "Elena Vocal Coach",
            "password": "password123",
            "role": "teacher",
            "invite_code": teacher_invite_code,
        })
        assert r.status_code == 201, r.text
        teacher_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        teacher_id = r.json()["user"]["id"]
        assert r.json()["user"]["role"] == "teacher"

        # 4. Admin creates a class and assigns the teacher
        r = await admin_c.post("/api/classes", json={
            "name": "Vocal Foundations Batch A",
            "instrument_focus": "Vocals",
        })
        assert r.status_code == 201
        class_id = r.json()["id"]
        class_join_code = r.json()["join_code"]

        r = await admin_c.post(f"/api/classes/{class_id}/teachers", json={"teacher_id": teacher_id})
        assert r.status_code == 200
        assert r.json()["teacher_count"] == 1

        # 5. Student registers independently, records a personal session first, then joins class via code
        r = await student_c.post("/api/auth/register", json={
            "email": "student@example.com",
            "name": "Aria Student",
            "password": "password123",
        })
        assert r.status_code == 201
        student_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        # Join class using class_join_code
        r = await student_c.post("/api/orgs/join", json={"code": class_join_code})
        assert r.status_code == 200
        assert r.json()["class_id"] == class_id

        # 6. Outsider student registers (not in class/org)
        r = await outsider_c.post("/api/auth/register", json={
            "email": "outsider@example.com",
            "name": "Outsider User",
            "password": "password123",
        })
        assert r.status_code == 201
        outsider_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        # Student cannot create assignments (RBAC check)
        r = await student_c.post("/api/assignments", json={
            "title": "Illegal Assignment",
            "class_id": class_id,
        })
        assert r.status_code == 403

        # 7. Teacher uploads reference audio track
        dummy_wav = b"RIFF" + b"\x00" * 36 + b"WAVEfmt " + b"\x00" * 20 + b"data" + b"\x00" * 100
        r = await teacher_c.post(
            "/api/assignments/reference-tracks",
            files={"file": ("reference_scale.wav", dummy_wav, "audio/wav")},
            data={"title": "A Minor Vocalise"},
        )
        assert r.status_code == 201, r.text
        ref_track_id = r.json()["id"]

        # Verify reference track analyzed and accessible to teacher + enrolled student, NOT outsider
        r = await student_c.get(f"/api/assignments/reference-tracks/{ref_track_id}")
        assert r.status_code == 200
        assert r.json()["analysis_status"] == "completed"

        r = await outsider_c.get(f"/api/assignments/reference-tracks/{ref_track_id}")
        assert r.status_code == 403

        # 8. Teacher publishes an assignment
        r = await teacher_c.post("/api/assignments", json={
            "title": "Week 1: A Minor Scale",
            "instructions": "Sing cleanly in A minor matching 120 BPM.",
            "class_id": class_id,
            "reference_track_id": ref_track_id,
            "status": "published",
        })
        assert r.status_code == 201, r.text
        assignment_id = r.json()["id"]

        # Student sees assignment & can stream reference audio
        r = await student_c.get("/api/assignments")
        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["id"] == assignment_id

        r = await student_c.get(f"/api/media/reference/{ref_track_id}")
        assert r.status_code == 200

        # Outsider cannot stream reference audio or view assignment
        r = await outsider_c.get(f"/api/media/reference/{ref_track_id}")
        assert r.status_code == 403
        r = await outsider_c.get(f"/api/assignments/{assignment_id}")
        assert r.status_code == 403

        # 9. Student submits recording -> runs analysis + reference comparison
        r = await student_c.post(
            f"/api/assignments/{assignment_id}/submit",
            files={"file": ("aria_take1.wav", dummy_wav, "audio/wav")},
        )
        assert r.status_code == 202, r.text
        submission_id = r.json()["id"]

        # Check submission status & detail
        r = await student_c.get(f"/api/submissions/{submission_id}/status")
        assert r.status_code == 200
        assert r.json()["status"] == "analyzed"

        r = await student_c.get(f"/api/submissions/{submission_id}")
        assert r.status_code == 200
        sub_detail = r.json()
        assert sub_detail["comparison"]["overall_comparison_score"] >= 85
        assert sub_detail["comparison"]["pitch_accuracy"] >= 85
        assert sub_detail["analysis_result"]["overall_score"] == 88

        # Verify submission also appears in student's personal recording history!
        r = await student_c.get("/api/user/history")
        assert r.status_code == 200
        assert len(r.json()) == 1

        # Outsider cannot view student submission or stream student audio
        r = await outsider_c.get(f"/api/submissions/{submission_id}")
        assert r.status_code == 403
        r = await outsider_c.get(f"/api/media/submission/{submission_id}")
        assert r.status_code == 403

        # 10. Teacher reviews submission & leaves timestamped comment + optional voice note
        r = await teacher_c.get("/api/submissions/reviews/queue?filter_by=pending_review")
        assert r.status_code == 200
        assert len(r.json()) == 1

        r = await teacher_c.post(
            f"/api/submissions/{submission_id}/comments",
            data={
                "start_seconds": "2.0",
                "end_seconds": "5.5",
                "comment_text": "Keep breath steady on the sustained A4.",
                "category": "pitch",
            },
            files={"voice_file": ("coach_note.wav", dummy_wav, "audio/wav")},
        )
        assert r.status_code == 201, r.text
        comment_id = r.json()["id"]
        assert r.json()["voice_media_url"] == f"/api/media/feedback-voice/{comment_id}"

        # Teacher edits comment
        r = await teacher_c.patch(
            f"/api/submissions/{submission_id}/comments/{comment_id}",
            json={"comment_text": "Keep breath steady on the sustained A4 — much better!"},
        )
        assert r.status_code == 200
        assert "much better" in r.json()["comment_text"]

        # Teacher publishes overall review
        r = await teacher_c.put(
            f"/api/submissions/{submission_id}/review",
            json={"teacher_overall_feedback": "Great tone quality overall!", "mark_reviewed": True},
        )
        assert r.status_code == 200
        assert r.json()["review_status"] == "reviewed"

        # 11. Student views teacher review & plays voice feedback
        r = await student_c.get(f"/api/submissions/{submission_id}")
        assert r.status_code == 200
        assert r.json()["teacher_overall_feedback"] == "Great tone quality overall!"
        assert len(r.json()["comments"]) == 1

        r = await student_c.get(f"/api/media/feedback-voice/{comment_id}")
        assert r.status_code == 200

        # 12. Student leaves organisation and retains personal recordings & history
        r = await student_c.post("/api/orgs/leave")
        assert r.status_code == 200

        r = await student_c.get("/api/user/history")
        assert r.status_code == 200
        assert len(r.json()) == 1


@pytest.mark.asyncio
async def test_independent_teacher_and_unique_code():
    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as t1_c,
        AsyncClient(transport=transport, base_url="http://test") as t2_c,
        AsyncClient(transport=transport, base_url="http://test") as stu_c,
    ):
        # 1. Check code availability before registering
        r = await t1_c.get("/api/auth/check-code", params={"code": "MAESTRO-99"})
        assert r.status_code == 200
        assert r.json()["available"] is True

        # 2. Independent teacher registers with custom code (no org invite code)
        r = await t1_c.post("/api/auth/register", json={
            "email": "indie1@music.com",
            "name": "Indie Coach",
            "password": "password123",
            "role": "teacher",
            "teacher_code": "maestro-99",
            "studio_name": "Indie Vocal Studio",
        })
        assert r.status_code == 201, r.text
        t1_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        assert r.json()["user"]["role"] == "teacher"
        assert r.json()["user"]["organisation_name"] == "Indie Vocal Studio"

        # 3. Check-code now reports taken
        r = await t2_c.get("/api/auth/check-code", params={"code": "MAESTRO-99"})
        assert r.status_code == 200
        assert r.json()["available"] is False
        assert "already exists" in r.json()["message"].lower()

        # 4. Second independent teacher trying the same code gets 409 asking to change it
        r = await t2_c.post("/api/auth/register", json={
            "email": "indie2@music.com",
            "name": "Second Coach",
            "password": "password123",
            "role": "teacher",
            "teacher_code": "MAESTRO-99",
        })
        assert r.status_code == 409
        assert "already exists" in r.json()["detail"].lower()

        # 5. Second teacher registers leaving code blank (auto-generated)
        r = await t2_c.post("/api/auth/register", json={
            "email": "indie2@music.com",
            "name": "Second Coach",
            "password": "password123",
            "role": "teacher",
        })
        assert r.status_code == 201
        t2_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        # 6. Teacher 1 can access dashboard, create classes, and student can join using MAESTRO-99
        r = await t1_c.get("/api/assignments/dashboard/teacher")
        assert r.status_code == 200

        r = await stu_c.post("/api/auth/register", json={
            "email": "indie_student@music.com",
            "name": "Indie Student",
            "password": "password123",
            "invite_code": "MAESTRO-99",
        })
        assert r.status_code == 201
        assert r.json()["user"]["organisation_name"] == "Indie Vocal Studio"

        # 7. Teacher 2 cannot change their code to MAESTRO-99 either
        r = await t2_c.patch("/api/orgs/current/join-code", json={"code": "MAESTRO-99"})
        assert r.status_code == 409
        r = await t2_c.patch("/api/orgs/current/join-code", json={"code": "SECOND-01"})
        assert r.status_code == 200
        assert r.json()["join_code"] == "SECOND-01"


@pytest.mark.asyncio
async def test_key_mode_persistence_inheritance_and_soundcheck_preference(monkeypatch):
    import math

    def _melody_mock(shift_st: float = 0.0, key_name: str = "C major") -> dict:
        melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
        frames = []
        t = 0.0
        for m in melody:
            freq = 440.0 * (2.0 ** ((m + shift_st - 69.0) / 12.0))
            for _ in range(10):
                frames.append({"time": round(t, 2), "freq": round(freq, 2), "confidence": 0.94, "note": "C4"})
                t += 0.06
        return {
            "overall_score": 92,
            "pitch_score": 92,
            "rhythm_score": 94,
            "tempo_score": 95,
            "vocal_stability_score": 88,
            "key_detected": key_name,
            "octave_shift": 0,
            "tempo_bpm": 100.0,
            "quality_warning": False,
            "snr_db": 28.0,
            "duration_seconds": round(t, 2),
            "processing_time_seconds": 0.2,
            "mistakes": [],
            "feedback_beginner": "Clean.",
            "feedback_musician": "Steady.",
            "pitch_data": frames,
            "waveform_data": [{"time": round(k * 0.1, 2), "amp": 0.5} for k in range(30)],
            "rhythm_data": {
                "tempo": 100.0,
                "beat_count": 16,
                "beat_confidence": 0.9,
                "tempo_curve": [{"time": float(k), "bpm": 100.0} for k in range(8)],
            },
        }

    # Route mock by magic bytes written into uploaded file (since save_upload uses UUID keys)
    def _mock_analyze(path: str) -> dict:
        with open(path, "rb") as fh:
            head = fh.read(32)
        if b"TRANS5" in head:
            return _melody_mock(shift_st=5.0, key_name="F major")
        return _melody_mock(shift_st=0.0, key_name="C major")

    monkeypatch.setattr("pipeline.analyze", _mock_analyze)
    from tasks.analyze_task import run_analysis, run_reference_track, run_submission_analysis

    def _no_celery(*args, **kwargs):
        raise ConnectionError("No broker")

    monkeypatch.setattr(run_reference_track, "delay", _no_celery)
    monkeypatch.setattr(run_submission_analysis, "delay", _no_celery)
    monkeypatch.setattr(run_analysis, "delay", _no_celery)

    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as teacher_c,
        AsyncClient(transport=transport, base_url="http://test") as student_c,
        AsyncClient(transport=transport, base_url="http://test") as solo_c,
    ):
        # Register teacher + class + student
        r = await teacher_c.post("/api/auth/register", json={
            "email": "km_teacher@music.com",
            "name": "Key Coach",
            "password": "password123",
            "role": "teacher",
            "teacher_code": "KEY-COACH",
            "studio_name": "Key Policy Studio",
        })
        assert r.status_code == 201
        teacher_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        r = await teacher_c.post("/api/classes", json={"name": "Intonation Lab"})
        assert r.status_code == 201
        class_id = r.json()["id"]
        class_join_code = r.json()["join_code"]

        r = await student_c.post("/api/auth/register", json={
            "email": "km_student@music.com",
            "name": "Key Student",
            "password": "password123",
            "invite_code": class_join_code,
        })
        assert r.status_code == 201
        student_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        # Upload teacher reference track
        dummy_wav = b"RIFF" + b"\x00" * 40
        r = await teacher_c.post(
            "/api/assignments/reference-tracks",
            data={"title": "Ref Scale"},
            files={"file": ("ref_c.wav", dummy_wav, "audio/wav")},
        )
        assert r.status_code == 201
        ref_id = r.json()["id"]

        # 1. Default assignment key_mode MUST be allow_octave (never silently allow_transposition)
        r = await teacher_c.post("/api/assignments", json={
            "title": "Default Policy Check",
            "class_id": class_id,
            "reference_track_id": ref_id,
            "target_mode": "class",
            "status": "published",
        })
        assert r.status_code == 201
        assert r.json()["key_mode"] == "allow_octave"

        # 2. Assignment with explicit exact_key
        r = await teacher_c.post("/api/assignments", json={
            "title": "Exact Key Piece",
            "class_id": class_id,
            "reference_track_id": ref_id,
            "target_mode": "class",
            "status": "published",
            "key_mode": "exact_key",
        })
        assert r.status_code == 201
        exact_asgn_id = r.json()["id"]
        assert r.json()["key_mode"] == "exact_key"

        # Patch test to verify updating key_mode persists cleanly
        r = await teacher_c.patch(f"/api/assignments/{exact_asgn_id}", json={"key_mode": "exact_key"})
        assert r.status_code == 200
        assert r.json()["key_mode"] == "exact_key"

        # Student sees key_mode on assignment detail and inherits exact_key on +5st submission
        r = await student_c.get(f"/api/assignments/{exact_asgn_id}")
        assert r.status_code == 200
        assert r.json()["key_mode"] == "exact_key"

        trans5_wav = b"RIFFTRANS5" + b"\x00" * 40
        r = await student_c.post(
            f"/api/assignments/{exact_asgn_id}/submit",
            files={"file": ("take_trans5.wav", trans5_wav, "audio/wav")},
        )
        assert r.status_code == 202
        sub_id = r.json()["id"]
        assert r.json()["key_mode"] == "exact_key"

        r = await student_c.get(f"/api/submissions/{sub_id}")
        assert r.status_code == 200
        detail = r.json()
        assert detail["key_mode"] == "exact_key"
        assert detail["comparison"]["key_mode"] == "exact_key"
        assert detail["comparison"]["pitch_accuracy"] < 35
        assert detail["comparison"]["detected_transposition_semitones"] == 0

        # 3. Independent Soundcheck with allow_transposition + reference_file (no org/class required)
        r = await solo_c.post("/api/auth/register", json={
            "email": "solo_soundcheck@music.com",
            "name": "Solo Singer",
            "password": "password123",
        })
        assert r.status_code == 201
        solo_c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        r = await solo_c.post(
            "/api/analyze/upload",
            data={"key_mode": "allow_transposition"},
            files={
                "file": ("solo_trans5.wav", trans5_wav, "audio/wav"),
                "reference_file": ("guide_c.wav", dummy_wav, "audio/wav"),
            },
        )
        assert r.status_code == 202
        job_id = r.json()["job_id"]

        r = await solo_c.get(f"/api/analyze/{job_id}/result")
        assert r.status_code == 200
        res_data = r.json()
        assert res_data["key_mode"] == "allow_transposition"
        assert res_data["reference_file_name"] == "guide_c.wav"
        assert res_data["comparison"] is not None
        assert res_data["comparison"]["key_mode"] == "allow_transposition"
        assert res_data["comparison"]["detected_transposition_semitones"] == 5
        assert res_data["comparison"]["pitch_accuracy"] >= 95
        assert math.isfinite(res_data["comparison"]["overall_comparison_score"])


