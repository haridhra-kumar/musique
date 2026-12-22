"""File storage service: local filesystem for development, Cloudflare R2 / S3 for production."""
from __future__ import annotations

import asyncio
import mimetypes
import os
import tempfile
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

import aiofiles

from ..config import Settings, get_settings

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class StorageError(RuntimeError):
    """Raised when an object storage operation fails."""


class StorageNotFoundError(FileNotFoundError):
    """Raised when the requested audio object does not exist in storage."""


class StorageRangeError(ValueError):
    """Raised when an HTTP Range header cannot be satisfied for the stored object."""


EXT_MIME_MAP = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}


def guess_mime_type(storage_key: str) -> str:
    ext = os.path.splitext(storage_key)[1].lower()
    if ext in EXT_MIME_MAP:
        return EXT_MIME_MAP[ext]
    guessed, _ = mimetypes.guess_type(storage_key)
    return guessed or "application/octet-stream"


def extract_storage_key(storage_key: str | None = None, file_url: str | None = None) -> str | None:
    """Resolve authoritative storage_key or extract legacy key from file_url."""
    if storage_key and storage_key.strip():
        return storage_key.strip()
    if not file_url:
        return None
    raw = file_url.strip()
    if not raw:
        return None
    if raw.startswith("/uploads/"):
        return raw[len("/uploads/"):].lstrip("/") or None
    if raw.startswith("r2://") or raw.startswith("s3://"):
        parts = raw.split("/", 3)
        if len(parts) >= 4:
            return parts[3] or None
    if "://" in raw:
        parts = raw.split("/", 4)
        if len(parts) >= 5:
            return parts[4] or None
    return raw.rsplit("/", 1)[-1] or None


@dataclass
class StorageStream:
    status_code: int
    media_type: str
    content_length: int
    total_size: int | None
    content_range: str | None
    accept_ranges: str
    iter_chunks: Callable[[], Iterator[bytes]]


def _is_not_found_client_error(exc: Exception) -> bool:
    resp = getattr(exc, "response", None) or {}
    err = resp.get("Error") or {}
    code = str(err.get("Code") or "")
    http_status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
    return code in ("NoSuchKey", "404", "NotFound") or http_status == 404


def _is_invalid_range_client_error(exc: Exception) -> bool:
    resp = getattr(exc, "response", None) or {}
    err = resp.get("Error") or {}
    code = str(err.get("Code") or "")
    http_status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
    return code == "InvalidRange" or http_status == 416


@lru_cache(maxsize=8)
def _build_s3_client(endpoint_url: str, access_key: str, secret_key: str, region: str):
    import boto3
    from botocore.config import Config

    s3_config = Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        retries={"max_attempts": 3, "mode": "standard"},
    )
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url or None,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region or "auto",
        config=s3_config,
    )


def get_s3_client(cfg: Settings | None = None):
    settings = cfg or get_settings()
    access_key = settings.effective_storage_access_key
    secret_key = settings.effective_storage_secret_key
    if not access_key or not secret_key:
        raise StorageError(
            "Object storage is enabled but R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY (or S3_* aliases) are not configured."
        )
    return _build_s3_client(
        settings.effective_storage_endpoint_url,
        access_key,
        secret_key,
        settings.effective_storage_region,
    )


def _save_object_sync(key: str, content: bytes, content_type: str, cfg: Settings) -> tuple[str, str]:
    from botocore.exceptions import BotoCoreError, ClientError

    bucket = cfg.effective_storage_bucket
    s3 = get_s3_client(cfg)
    try:
        s3.put_object(
            Bucket=bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
        )
    except (ClientError, BotoCoreError) as exc:
        raise StorageError(f"Failed to upload '{key}' to bucket '{bucket}': {exc}") from exc

    scheme = "r2" if cfg.storage_backend.strip().lower() == "r2" or cfg.r2_account_id or cfg.r2_endpoint_url else "s3"
    return key, f"{scheme}://{bucket}/{key}"


def _download_object_sync(key: str, cfg: Settings) -> str:
    from botocore.exceptions import BotoCoreError, ClientError

    bucket = cfg.effective_storage_bucket
    s3 = get_s3_client(cfg)
    ext = os.path.splitext(key)[1]
    fd, tmp_path = tempfile.mkstemp(suffix=ext)
    os.close(fd)
    try:
        s3.download_file(bucket, key, tmp_path)
        return tmp_path
    except ClientError as exc:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        if _is_not_found_client_error(exc):
            raise StorageNotFoundError(f"Audio object '{key}' not found in bucket '{bucket}'") from exc
        raise StorageError(f"Failed to download '{key}' from bucket '{bucket}': {exc}") from exc
    except (BotoCoreError, OSError) as exc:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise StorageError(f"Failed to download '{key}' from bucket '{bucket}': {exc}") from exc


def _delete_object_sync(key: str, cfg: Settings) -> bool:
    if not key:
        return False
    if cfg.is_object_storage:
        from botocore.exceptions import BotoCoreError, ClientError

        bucket = cfg.effective_storage_bucket
        s3 = get_s3_client(cfg)
        try:
            s3.delete_object(Bucket=bucket, Key=key)
            return True
        except ClientError as exc:
            if _is_not_found_client_error(exc):
                return False
            raise StorageError(f"Failed to delete '{key}' from bucket '{bucket}': {exc}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"Failed to delete '{key}' from bucket '{bucket}': {exc}") from exc

    path = os.path.join(cfg.upload_dir, key)
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False


def _parse_local_byte_range(range_header: str, file_size: int) -> tuple[int, int] | None:
    raw = range_header.strip()
    if not raw.lower().startswith("bytes="):
        return None
    spec = raw[6:].strip()
    if "," in spec or "-" not in spec:
        raise StorageRangeError("Unsupported range specification")
    start_str, end_str = spec.split("-", 1)
    if not start_str and not end_str:
        raise StorageRangeError("Empty byte range")
    try:
        if not start_str:
            suffix = int(end_str)
            if suffix <= 0 or file_size == 0:
                raise StorageRangeError("Requested range not satisfiable")
            start = max(0, file_size - suffix)
            end = file_size - 1
        else:
            start = int(start_str)
            end = int(end_str) if end_str else file_size - 1
    except ValueError as exc:
        raise StorageRangeError("Malformed byte range") from exc

    if start < 0 or start >= file_size or start > end:
        raise StorageRangeError("Requested range not satisfiable")
    end = min(end, file_size - 1)
    return start, end


def _open_local_stream_sync(key: str, range_header: str | None, cfg: Settings) -> StorageStream:
    file_path = os.path.join(cfg.upload_dir, key)
    if not os.path.isfile(file_path):
        raise StorageNotFoundError(f"Audio file '{key}' not found")

    file_size = os.path.getsize(file_path)
    media_type = guess_mime_type(key)
    byte_range = _parse_local_byte_range(range_header, file_size) if range_header else None

    if byte_range is not None:
        start, end = byte_range
        chunk_len = end - start + 1

        def _iter_range() -> Iterator[bytes]:
            remaining = chunk_len
            with open(file_path, "rb") as f:
                f.seek(start)
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StorageStream(
            status_code=206,
            media_type=media_type,
            content_length=chunk_len,
            total_size=file_size,
            content_range=f"bytes {start}-{end}/{file_size}",
            accept_ranges="bytes",
            iter_chunks=_iter_range,
        )

    def _iter_full() -> Iterator[bytes]:
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                yield chunk

    return StorageStream(
        status_code=200,
        media_type=media_type,
        content_length=file_size,
        total_size=file_size,
        content_range=None,
        accept_ranges="bytes",
        iter_chunks=_iter_full,
    )


def _open_object_stream_sync(key: str, range_header: str | None, cfg: Settings) -> StorageStream:
    from botocore.exceptions import BotoCoreError, ClientError

    bucket = cfg.effective_storage_bucket
    s3 = get_s3_client(cfg)
    params: dict[str, str] = {"Bucket": bucket, "Key": key}
    normalized_range = range_header.strip() if range_header and range_header.strip().lower().startswith("bytes=") else None
    if normalized_range:
        params["Range"] = normalized_range

    try:
        resp = s3.get_object(**params)
    except ClientError as exc:
        if _is_not_found_client_error(exc):
            raise StorageNotFoundError(f"Audio object '{key}' not found") from exc
        if _is_invalid_range_client_error(exc):
            raise StorageRangeError("Requested range not satisfiable") from exc
        raise StorageError(f"Failed to stream '{key}' from bucket '{bucket}': {exc}") from exc
    except BotoCoreError as exc:
        raise StorageError(f"Failed to stream '{key}' from bucket '{bucket}': {exc}") from exc

    body = resp["Body"]
    content_length = int(resp.get("ContentLength") or 0)
    content_range = resp.get("ContentRange")
    raw_type = str(resp.get("ContentType") or "")
    media_type = guess_mime_type(key) if not raw_type or "octet-stream" in raw_type else raw_type
    status_code = 206 if content_range else 200

    total_size: int | None = None
    if content_range and "/" in content_range:
        tail = content_range.rsplit("/", 1)[-1]
        if tail.isdigit():
            total_size = int(tail)
    elif status_code == 200:
        total_size = content_length

    def _iter_body() -> Iterator[bytes]:
        try:
            for chunk in body.iter_chunks(chunk_size=65536):
                if chunk:
                    yield chunk
        finally:
            try:
                body.close()
            except Exception:
                pass

    return StorageStream(
        status_code=status_code,
        media_type=media_type,
        content_length=content_length,
        total_size=total_size,
        content_range=content_range,
        accept_ranges="bytes",
        iter_chunks=_iter_body,
    )


async def _save_local(key: str, content: bytes, cfg: Settings) -> tuple[str, str]:
    os.makedirs(cfg.upload_dir, exist_ok=True)
    path = os.path.join(cfg.upload_dir, key)
    async with aiofiles.open(path, "wb") as f:
        await f.write(content)
    return key, f"/uploads/{key}"


async def save_upload(
    file_content: bytes,
    original_filename: str,
    *,
    key_prefix: str = "",
) -> tuple[str, str]:
    """Store uploaded bytes in R2/S3 or local disk and return (storage_key, internal_file_url)."""
    cfg = get_settings()
    ext = os.path.splitext(original_filename)[1].lower()
    clean_prefix = key_prefix.strip("/")
    base_name = f"{uuid.uuid4().hex}{ext}"
    key = f"{clean_prefix}/{base_name}" if clean_prefix else base_name

    if cfg.is_object_storage:
        mime = guess_mime_type(original_filename)
        return await asyncio.to_thread(_save_object_sync, key, file_content, mime, cfg)

    return await _save_local(key, file_content, cfg)


def get_file_path_info_sync(storage_key: str) -> tuple[str, bool]:
    """Synchronous helper for Celery/background workers returning (local_path, is_temporary)."""
    cfg = get_settings()
    if cfg.is_object_storage:
        return _download_object_sync(storage_key, cfg), True
    path = os.path.join(cfg.upload_dir, storage_key)
    if not os.path.isfile(path):
        raise StorageNotFoundError(f"Audio file '{storage_key}' not found")
    return path, False


async def get_file_path_info(storage_key: str) -> tuple[str, bool]:
    """Async helper returning (local_path, is_temporary) for pipeline or file access."""
    cfg = get_settings()
    if cfg.is_object_storage:
        tmp_path = await asyncio.to_thread(_download_object_sync, storage_key, cfg)
        return tmp_path, True
    return os.path.join(cfg.upload_dir, storage_key), False


async def get_file_path(storage_key: str) -> str:
    """Returns a local file path for pipeline processing."""
    path, _ = await get_file_path_info(storage_key)
    return path


async def open_storage_stream(storage_key: str, range_header: str | None = None) -> StorageStream:
    """Open a non-blocking local or R2 byte-range stream without downloading full files to /tmp."""
    cfg = get_settings()
    if cfg.is_object_storage:
        return await asyncio.to_thread(_open_object_stream_sync, storage_key, range_header, cfg)
    return await asyncio.to_thread(_open_local_stream_sync, storage_key, range_header, cfg)


async def delete_stored_object(storage_key: str | None) -> bool:
    """Delete an object from R2/S3 or local filesystem without blocking the event loop."""
    if not storage_key or not storage_key.strip():
        return False
    cfg = get_settings()
    return await asyncio.to_thread(_delete_object_sync, storage_key.strip(), cfg)


async def is_storage_key_referenced(db: "AsyncSession", storage_key: str) -> bool:
    """Return True if any persisted DB row still references the given storage_key."""
    from sqlalchemy import or_, select

    from ..models.analysis import Analysis
    from ..models.education import ReferenceTrack, Submission, SubmissionFeedbackComment

    clean = storage_key.strip()
    if not clean:
        return False

    analysis_hit = (
        await db.execute(
            select(Analysis.id)
            .where(
                or_(
                    Analysis.storage_key == clean,
                    Analysis.file_url == f"/uploads/{clean}",
                    Analysis.file_url.like(f"%/{clean}"),
                )
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if analysis_hit is not None:
        return True

    ref_hit = (
        await db.execute(
            select(ReferenceTrack.id).where(ReferenceTrack.storage_key == clean).limit(1)
        )
    ).scalar_one_or_none()
    if ref_hit is not None:
        return True

    sub_hit = (
        await db.execute(
            select(Submission.id).where(Submission.storage_key == clean).limit(1)
        )
    ).scalar_one_or_none()
    if sub_hit is not None:
        return True

    comment_hit = (
        await db.execute(
            select(SubmissionFeedbackComment.id)
            .where(SubmissionFeedbackComment.voice_storage_key == clean)
            .limit(1)
        )
    ).scalar_one_or_none()
    return comment_hit is not None


async def delete_unreferenced_storage_keys(db: "AsyncSession", keys: Iterable[str | None]) -> list[str]:
    """Delete only storage keys no longer referenced by any database row."""
    deleted: list[str] = []
    seen: set[str] = set()
    for raw in keys:
        if not raw or not raw.strip():
            continue
        key = raw.strip()
        if key in seen:
            continue
        seen.add(key)
        if not await is_storage_key_referenced(db, key):
            if await delete_stored_object(key):
                deleted.append(key)
    return deleted
