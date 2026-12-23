from __future__ import annotations

import io
import os
import uuid
import wave

import pytest
from botocore.exceptions import ClientError
from httpx import AsyncClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.models.analysis import Analysis
from app.models.education import (
    Assignment,
    Organisation,
    OrganisationMembership,
    PracticeClass,
    ReferenceTrack,
    Submission,
    SubmissionFeedbackComment,
)
from app.models.user import User
from app.services import storage
from app.services.auth import create_access_token, hash_password
from scripts.migrate_local_to_r2 import migrate_local_to_r2
from tasks import analyze_task
from tests.conftest import TestSession


def _make_wav_bytes(duration_sec: float = 0.25, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    n = int(duration_sec * sr)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x10" * n)
    return buf.getvalue()


class _FakeR2Body:
    def __init__(self, data: bytes):
        self._data = data
        self.closed = False

    def iter_chunks(self, chunk_size: int = 65536):
        for i in range(0, len(self._data), chunk_size):
            yield self._data[i : i + chunk_size]

    def close(self):
        self.closed = True


class InMemoryR2Client:
    """In-memory S3-compatible fake mirroring Cloudflare R2 behavior."""

    def __init__(self):
        self.objects: dict[tuple[str, str], dict] = {}
        self.put_calls: list[dict] = []
        self.get_calls: list[dict] = []
        self.delete_calls: list[dict] = []
        self.force_get_error: Exception | None = None

    @staticmethod
    def _not_found(key: str) -> ClientError:
        return ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": f"{key} not found"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            "GetObject",
        )

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str = "application/octet-stream"):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, "Size": len(Body), "ContentType": ContentType})
        self.objects[(Bucket, Key)] = {"body": bytes(Body), "content_type": ContentType}
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def head_object(self, *, Bucket: str, Key: str):
        obj = self.objects.get((Bucket, Key))
        if not obj:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {"ContentLength": len(obj["body"]), "ContentType": obj["content_type"]}

    def get_object(self, *, Bucket: str, Key: str, Range: str | None = None):
        self.get_calls.append({"Bucket": Bucket, "Key": Key, "Range": Range})
        if self.force_get_error is not None:
            raise self.force_get_error
        obj = self.objects.get((Bucket, Key))
        if not obj:
            raise self._not_found(Key)
        data: bytes = obj["body"]
        total = len(data)
        if Range:
            spec = Range.strip().lower().replace("bytes=", "", 1)
            start_s, end_s = spec.split("-", 1)
            if not start_s:
                suffix = int(end_s)
                if suffix <= 0 or total == 0:
                    raise ClientError(
                        {"Error": {"Code": "InvalidRange", "Message": "Invalid"}, "ResponseMetadata": {"HTTPStatusCode": 416}},
                        "GetObject",
                    )
                start = max(0, total - suffix)
                end = total - 1
            else:
                start = int(start_s)
                end = int(end_s) if end_s else total - 1
            if start < 0 or start >= total or start > end:
                raise ClientError(
                    {"Error": {"Code": "InvalidRange", "Message": "Invalid"}, "ResponseMetadata": {"HTTPStatusCode": 416}},
                    "GetObject",
                )
            end = min(end, total - 1)
            sliced = data[start : end + 1]
            return {
                "Body": _FakeR2Body(sliced),
                "ContentLength": len(sliced),
                "ContentRange": f"bytes {start}-{end}/{total}",
                "ContentType": obj["content_type"],
            }
        return {
            "Body": _FakeR2Body(data),
            "ContentLength": total,
            "ContentType": obj["content_type"],
        }

    def download_file(self, Bucket: str, Key: str, Filename: str):
        obj = self.objects.get((Bucket, Key))
        if not obj:
            raise self._not_found(Key)
        with open(Filename, "wb") as f:
            f.write(obj["body"])

    def delete_object(self, *, Bucket: str, Key: str):
        self.delete_calls.append({"Bucket": Bucket, "Key": Key})
        self.objects.pop((Bucket, Key), None)
        return {"ResponseMetadata": {"HTTPStatusCode": 204}}


def _r2_settings(upload_dir: str = "test_uploads") -> Settings:
    return Settings(
        storage_backend="r2",
        upload_dir=upload_dir,
        r2_account_id="acct123",
        r2_access_key_id="r2-key",
        r2_secret_access_key="r2-secret",
        r2_bucket_name="musique-audio",
        r2_endpoint_url="",
    )


def test_r2_settings_resolution_and_legacy_aliases():
    cfg = _r2_settings()
    assert cfg.is_object_storage is True
    assert cfg.is_s3_storage is True
    assert cfg.effective_storage_bucket == "musique-audio"
    assert cfg.effective_storage_endpoint_url == "https://acct123.r2.cloudflarestorage.com"
    assert cfg.effective_storage_region == "auto"

    local_cfg = Settings(
        storage_backend="local",
        r2_account_id="acct123",
        r2_access_key_id="k",
        r2_secret_access_key="s",
    )
    assert local_cfg.is_object_storage is False

    s3_cfg = Settings(
        storage_backend="s3",
        s3_access_key="ak",
        s3_secret_key="sk",
        s3_bucket="legacy-bucket",
        s3_region="us-east-1",
    )
    assert s3_cfg.is_object_storage is True
    assert s3_cfg.effective_storage_bucket == "legacy-bucket"
    assert s3_cfg.effective_storage_region == "us-east-1"


@pytest.mark.asyncio
async def test_r2_upload_stream_range_and_error_handling(client: AsyncClient, monkeypatch):
    fake_r2 = InMemoryR2Client()
    cfg = _r2_settings()
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_s3_client", lambda _cfg=None: fake_r2)

    reg = await client.post(
        "/api/auth/register",
        json={"email": "r2user@example.com", "name": "R2 User", "password": "password123"},
    )
    assert reg.status_code in (200, 201), reg.text
    login = await client.post(
        "/api/auth/login",
        json={"email": "r2user@example.com", "password": "password123"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Prevent background pipeline from running on Fake DB / local env during upload HTTP check
    monkeypatch.setattr(analyze_task, "is_celery_broker_available", lambda: False)
    monkeypatch.setattr(analyze_task, "run_analysis_background", lambda *args, **kwargs: {"status": "ok"})

    wav_bytes = _make_wav_bytes(0.25)
    up_res = await client.post(
        "/api/analyze/upload",
        headers=headers,
        files={"file": ("take.wav", wav_bytes, "audio/wav")},
    )
    assert up_res.status_code == 202
    job_id = uuid.UUID(up_res.json()["job_id"])

    assert len(fake_r2.put_calls) == 1
    uploaded_key = fake_r2.put_calls[0]["Key"]
    assert "/" not in uploaded_key  # preserves flat legacy key convention
    assert fake_r2.put_calls[0]["Bucket"] == "musique-audio"
    assert fake_r2.put_calls[0]["ContentType"] == "audio/wav"

    async with TestSession() as db:
        ana = (await db.execute(select(Analysis).where(Analysis.id == job_id))).scalar_one()
        assert ana.storage_key == uploaded_key
        assert ana.file_url == f"r2://musique-audio/{uploaded_key}"

    # Full GET stream (200) directly from R2 (no temp file download)
    media_res = await client.get(f"/api/media/analysis/{job_id}", headers=headers)
    assert media_res.status_code == 200
    assert media_res.headers["accept-ranges"] == "bytes"
    assert media_res.headers["content-type"].startswith("audio/wav")
    assert media_res.content == wav_bytes
    assert fake_r2.get_calls[-1]["Range"] is None

    # Byte range seek (206 Partial Content)
    range_res = await client.get(
        f"/api/media/analysis/{job_id}",
        headers={**headers, "Range": "bytes=8-31"},
    )
    assert range_res.status_code == 206
    assert range_res.headers["content-range"] == f"bytes 8-31/{len(wav_bytes)}"
    assert range_res.headers["content-length"] == "24"
    assert range_res.content == wav_bytes[8:32]
    assert fake_r2.get_calls[-1]["Range"] == "bytes=8-31"

    # Invalid range (416)
    bad_range = await client.get(
        f"/api/media/analysis/{job_id}",
        headers={**headers, "Range": f"bytes={len(wav_bytes) + 10}-{len(wav_bytes) + 50}"},
    )
    assert bad_range.status_code == 416

    # Missing object in R2 (404)
    fake_r2.objects.pop(("musique-audio", uploaded_key))
    missing_res = await client.get(f"/api/media/analysis/{job_id}", headers=headers)
    assert missing_res.status_code == 404

    # Upstream R2 error (502)
    fake_r2.force_get_error = ClientError(
        {"Error": {"Code": "InternalError", "Message": "R2 outage"}, "ResponseMetadata": {"HTTPStatusCode": 500}},
        "GetObject",
    )
    err_res = await client.get(f"/api/media/analysis/{job_id}", headers=headers)
    assert err_res.status_code == 502


@pytest.mark.asyncio
async def test_legacy_analysis_without_storage_key_streams_from_file_url(client: AsyncClient, monkeypatch):
    fake_r2 = InMemoryR2Client()
    cfg = _r2_settings()
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_s3_client", lambda _cfg=None: fake_r2)

    legacy_key = f"{uuid.uuid4().hex}.mp3"
    mp3_bytes = b"ID3-legacy-mp3-audio-payload"
    fake_r2.put_object(Bucket="musique-audio", Key=legacy_key, Body=mp3_bytes, ContentType="audio/mpeg")

    user_id = uuid.uuid4()
    analysis_id = uuid.uuid4()
    async with TestSession() as db:
        db.add(
            User(
                id=user_id,
                email=f"legacy-{uuid.uuid4().hex[:6]}@musique.local",
                name="Legacy User",
                password_hash=hash_password("password123"),
            )
        )
        await db.flush()
        db.add(
            Analysis(
                id=analysis_id,
                user_id=user_id,
                storage_key=None,
                file_url=f"/uploads/{legacy_key}",
                file_name="legacy.mp3",
                status="completed",
            )
        )
        await db.commit()

    token = create_access_token(str(user_id))
    res = await client.get(
        f"/api/media/analysis/{analysis_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.content == mp3_bytes


def test_worker_downloads_r2_to_temp_and_always_cleans_up(monkeypatch):
    fake_r2 = InMemoryR2Client()
    cfg = _r2_settings()
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_s3_client", lambda _cfg=None: fake_r2)

    key = f"{uuid.uuid4().hex}.wav"
    wav_bytes = _make_wav_bytes(0.2)
    fake_r2.put_object(Bucket="musique-audio", Key=key, Body=wav_bytes, ContentType="audio/wav")

    sync_engine = create_engine("sqlite:///./test.db")
    SyncSessionLocal = sessionmaker(bind=sync_engine)
    monkeypatch.setattr(analyze_task, "SyncSession", SyncSessionLocal)
    monkeypatch.setattr(analyze_task, "dispatch_ai_assessment", lambda **kwargs: None)

    analysis_id = uuid.uuid4()
    user_id = uuid.uuid4()
    with SyncSessionLocal() as db:
        db.add(
            User(
                id=user_id,
                email=f"worker-{uuid.uuid4().hex[:6]}@musique.local",
                name="Worker User",
                password_hash=hash_password("password123"),
            )
        )
        db.flush()
        db.add(
            Analysis(
                id=analysis_id,
                user_id=user_id,
                storage_key=key,
                file_url=f"r2://musique-audio/{key}",
                file_name="worker.wav",
                status="processing",
            )
        )
        db.commit()

    seen_paths: list[str] = []
    import pipeline

    def fake_analyze_ok(path: str):
        seen_paths.append(path)
        assert os.path.isfile(path)
        assert open(path, "rb").read() == wav_bytes
        return {
            "overall_score": 88,
            "pitch_score": 85,
            "rhythm_score": 90,
            "tempo_score": 89,
            "vocal_stability_score": 87,
            "key_detected": "C major",
            "octave_shift": 0,
            "tempo_bpm": 120.0,
            "quality_warning": False,
            "snr_db": 30.0,
            "duration_seconds": 0.2,
            "processing_time_seconds": 0.05,
            "mistakes": [],
            "feedback_beginner": "Good",
            "feedback_musician": "Good",
            "pitch_data": [],
            "waveform_data": [],
            "rhythm_data": {},
        }

    monkeypatch.setattr(pipeline, "analyze", fake_analyze_ok)
    out = analyze_task.process_analysis(str(analysis_id), key)
    assert out["status"] == "completed"
    assert len(seen_paths) == 1
    assert not os.path.exists(seen_paths[0])  # temp file cleaned up

    # Verify temp file is also cleaned up if pipeline crashes on an uncompleted analysis
    analysis_id_fail = uuid.uuid4()
    with SyncSessionLocal() as db:
        db.add(
            Analysis(
                id=analysis_id_fail,
                user_id=user_id,
                storage_key=key,
                file_url=f"r2://musique-audio/{key}",
                file_name="worker-fail.wav",
                status="processing",
            )
        )
        db.commit()

    def fake_analyze_fail(path: str):
        seen_paths.append(path)
        assert os.path.isfile(path)
        raise RuntimeError("DSP failure")

    monkeypatch.setattr(pipeline, "analyze", fake_analyze_fail)
    with pytest.raises(RuntimeError, match="DSP failure"):
        analyze_task.process_analysis(str(analysis_id_fail), key)
    assert len(seen_paths) == 2
    assert not os.path.exists(seen_paths[1])


@pytest.mark.asyncio
async def test_shared_key_safe_deletion_and_voice_comment_cleanup(client: AsyncClient, monkeypatch):
    fake_r2 = InMemoryR2Client()
    cfg = _r2_settings()
    monkeypatch.setattr(storage, "get_settings", lambda: cfg)
    monkeypatch.setattr(storage, "get_s3_client", lambda _cfg=None: fake_r2)

    teacher_id = uuid.uuid4()
    student_id = uuid.uuid4()
    shared_key = f"{uuid.uuid4().hex}.wav"
    voice_key = f"{uuid.uuid4().hex}.webm"
    fake_r2.put_object(Bucket="musique-audio", Key=shared_key, Body=b"student-take", ContentType="audio/wav")
    fake_r2.put_object(Bucket="musique-audio", Key=voice_key, Body=b"teacher-voice", ContentType="audio/webm")

    async with TestSession() as db:
        teacher = User(id=teacher_id, email=f"t-{uuid.uuid4().hex[:6]}@musique.local", name="Teacher", password_hash=hash_password("pw123456"))
        student = User(id=student_id, email=f"s-{uuid.uuid4().hex[:6]}@musique.local", name="Student", password_hash=hash_password("pw123456"))
        db.add_all([teacher, student])
        await db.flush()

        org = Organisation(name="R2 Studio", slug=f"r2-{uuid.uuid4().hex[:6]}", join_code=f"R2-{uuid.uuid4().hex[:4]}", created_by=teacher_id)
        db.add(org)
        await db.flush()
        db.add(OrganisationMembership(organisation_id=org.id, user_id=teacher_id, role="teacher", status="active"))
        db.add(OrganisationMembership(organisation_id=org.id, user_id=student_id, role="student", status="active"))

        cls = PracticeClass(
            organisation_id=org.id,
            name="Vocal Lab",
            join_code=f"CLS-{uuid.uuid4().hex[:4]}",
            created_by=teacher_id,
        )
        db.add(cls)
        await db.flush()

        asgn = Assignment(
            organisation_id=org.id,
            class_id=cls.id,
            teacher_id=teacher_id,
            title="Draft With Sub",
            status="draft",
        )
        db.add(asgn)
        await db.flush()

        ana = Analysis(
            user_id=student_id,
            storage_key=shared_key,
            file_url=f"r2://musique-audio/{shared_key}",
            file_name="take.wav",
            status="completed",
        )
        db.add(ana)
        await db.flush()

        sub = Submission(
            assignment_id=asgn.id,
            student_id=student_id,
            analysis_id=ana.id,
            storage_key=shared_key,
            file_url=f"r2://musique-audio/{shared_key}",
            file_name="take.wav",
            status="analyzed",
        )
        db.add(sub)
        await db.flush()

        comment = SubmissionFeedbackComment(
            submission_id=sub.id,
            teacher_id=teacher_id,
            start_seconds=0.0,
            end_seconds=2.0,
            comment_text="Nice tone",
            voice_storage_key=voice_key,
            voice_url=f"r2://musique-audio/{voice_key}",
        )
        db.add(comment)
        await db.commit()
        asgn_id, sub_id, comment_id = asgn.id, sub.id, comment.id

    teacher_headers = {"Authorization": f"Bearer {create_access_token(str(teacher_id))}"}

    # 1. Deleting voice comment frees unreferenced voice_key from R2
    del_comment = await client.delete(
        f"/api/submissions/{sub_id}/comments/{comment_id}",
        headers=teacher_headers,
    )
    assert del_comment.status_code == 204
    assert ("musique-audio", voice_key) not in fake_r2.objects

    # 2. Deleting draft assignment deletes Submission, but MUST keep shared_key because Analysis still owns it!
    del_asgn = await client.delete(f"/api/assignments/{asgn_id}", headers=teacher_headers)
    assert del_asgn.status_code == 204
    assert ("musique-audio", shared_key) in fake_r2.objects


def test_idempotent_local_to_r2_migration(tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    key1 = f"{uuid.uuid4().hex}.wav"
    key2 = f"{uuid.uuid4().hex}.mp3"
    (upload_dir / key1).write_bytes(b"wav-content-12345")
    (upload_dir / key2).write_bytes(b"mp3-content-67890")

    fake_r2 = InMemoryR2Client()
    cfg = _r2_settings(upload_dir=str(upload_dir))

    sync_engine = create_engine("sqlite:///./test.db")
    SyncSessionLocal = sessionmaker(bind=sync_engine)
    with SyncSessionLocal() as db:
        u = User(email=f"mig-{uuid.uuid4().hex[:6]}@musique.local", name="Mig", password_hash=hash_password("pw123456"))
        db.add(u)
        db.flush()
        db.add(
            Analysis(
                user_id=u.id,
                storage_key=None,
                file_url=f"/uploads/{key1}",
                file_name="m1.wav",
                status="completed",
            )
        )
        db.add(
            ReferenceTrack(
                organisation_id=uuid.uuid4(),
                uploaded_by=u.id,
                title="Ref",
                file_name="m2.mp3",
                storage_key=key2,
                file_url=f"/uploads/{key2}",
                analysis_status="completed",
            )
        )
        db.commit()

        # 1. Dry run reports what would be uploaded & backfilled without touching R2 or local disk
        dry = migrate_local_to_r2(execute=False, settings=cfg, session=db, s3_client=fake_r2)
        assert dry.local_files_found == 2
        assert dry.would_upload == 2
        assert dry.uploaded == 0
        assert dry.db_rows_backfilled == 1
        assert len(fake_r2.objects) == 0

        # 2. Live execute uploads, verifies, backfills Analysis.storage_key, and keeps local files intact
        live = migrate_local_to_r2(execute=True, settings=cfg, session=db, s3_client=fake_r2)
        assert live.uploaded == 2
        assert live.verified == 2
        assert live.db_rows_backfilled == 1
        assert not live.errors
        assert not live.size_mismatches
        assert (upload_dir / key1).exists()
        assert (upload_dir / key2).exists()
        ana = db.execute(select(Analysis)).scalar_one()
        assert ana.storage_key == key1

        # 3. Re-running execute is idempotent
        rerun = migrate_local_to_r2(execute=True, settings=cfg, session=db, s3_client=fake_r2)
        assert rerun.already_in_r2 == 2
        assert rerun.uploaded == 0

        # 4. Verify-only passes cleanly
        verified = migrate_local_to_r2(verify_only=True, settings=cfg, session=db, s3_client=fake_r2)
        assert not verified.missing_from_local_and_r2
        assert verified.already_in_r2 == 2
