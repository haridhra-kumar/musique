"""Idempotent migration tool to copy existing local uploads to Cloudflare R2
and verify/backfill database storage_key references without deleting local files.

Usage (from backend/):
  python -m scripts.migrate_local_to_r2 --dry-run
  python -m scripts.migrate_local_to_r2 --execute
  python -m scripts.migrate_local_to_r2 --verify-only
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.models.analysis import Analysis
from app.models.education import ReferenceTrack, Submission, SubmissionFeedbackComment
from app.services.storage import extract_storage_key, get_s3_client, guess_mime_type


@dataclass
class MigrationReport:
    mode: str
    bucket: str
    upload_dir: str
    local_files_found: int = 0
    already_in_r2: int = 0
    would_upload: int = 0
    uploaded: int = 0
    verified: int = 0
    size_mismatches: list[str] = field(default_factory=list)
    db_rows_backfilled: int = 0
    db_referenced_keys: int = 0
    missing_from_local_and_r2: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _build_sync_engine_url(database_url: str) -> str:
    url = database_url.replace("+asyncpg", "").replace("sqlite+aiosqlite://", "sqlite://")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    if "postgresql" in url:
        url = re.sub(r"([?&])ssl=([^&]+)", r"\1sslmode=\2", url)
    return url


def _collect_local_files(upload_dir: str) -> list[tuple[str, str, int]]:
    items: list[tuple[str, str, int]] = []
    if not os.path.isdir(upload_dir):
        return items
    for root, _, filenames in os.walk(upload_dir):
        for fname in sorted(filenames):
            if fname.startswith("."):
                continue
            full_path = os.path.join(root, fname)
            if not os.path.isfile(full_path):
                continue
            rel_key = os.path.relpath(full_path, upload_dir).replace(os.sep, "/")
            items.append((rel_key, full_path, os.path.getsize(full_path)))
    return items


def _collect_referenced_keys(session: Session) -> set[str]:
    keys: set[str] = set()
    for storage_key, file_url in session.execute(select(Analysis.storage_key, Analysis.file_url)):
        k = extract_storage_key(storage_key, file_url)
        if k:
            keys.add(k)
    for (k,) in session.execute(select(ReferenceTrack.storage_key)):
        if k:
            keys.add(k)
    for (k,) in session.execute(select(Submission.storage_key)):
        if k:
            keys.add(k)
    for (k,) in session.execute(select(SubmissionFeedbackComment.voice_storage_key)):
        if k:
            keys.add(k)
    return keys


def _head_object_size(s3, bucket: str, key: str) -> int | None:
    try:
        resp = s3.head_object(Bucket=bucket, Key=key)
        return int(resp.get("ContentLength", -1))
    except ClientError as exc:
        resp = getattr(exc, "response", None) or {}
        err = resp.get("Error") or {}
        code = str(err.get("Code") or "")
        status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
        if code in ("404", "NotFound", "NoSuchKey") or status == 404:
            return None
        raise


def migrate_local_to_r2(
    *,
    execute: bool = False,
    verify_only: bool = False,
    backfill_db: bool = True,
    settings: Settings | None = None,
    session: Session | None = None,
    s3_client=None,
) -> MigrationReport:
    cfg = settings or get_settings()
    mode = "verify-only" if verify_only else ("execute" if execute else "dry-run")
    bucket = cfg.effective_storage_bucket
    report = MigrationReport(mode=mode, bucket=bucket, upload_dir=cfg.upload_dir)

    s3 = s3_client or get_s3_client(cfg)
    local_files = _collect_local_files(cfg.upload_dir)
    report.local_files_found = len(local_files)

    own_session = False
    if session is None:
        engine = create_engine(_build_sync_engine_url(cfg.database_url))
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
        own_session = True

    try:
        if backfill_db:
            missing_sk = session.execute(
                select(Analysis).where(Analysis.storage_key.is_(None), Analysis.file_url.is_not(None))
            ).scalars().all()
            for a in missing_sk:
                k = extract_storage_key(None, a.file_url)
                if k:
                    if execute and not verify_only:
                        a.storage_key = k
                    report.db_rows_backfilled += 1
            if execute and not verify_only and report.db_rows_backfilled:
                session.commit()

        local_by_key = {k: (path, size) for k, path, size in local_files}

        for key, full_path, local_size in local_files:
            try:
                remote_size = _head_object_size(s3, bucket, key)
            except (ClientError, BotoCoreError) as exc:
                report.errors.append(f"head_object({key}): {exc}")
                continue

            if remote_size is not None:
                if remote_size == local_size:
                    report.already_in_r2 += 1
                    report.verified += 1
                else:
                    report.size_mismatches.append(f"{key} (local={local_size}, r2={remote_size})")
                continue

            if verify_only:
                report.would_upload += 1
                continue

            if not execute:
                report.would_upload += 1
                continue

            try:
                with open(full_path, "rb") as f:
                    s3.put_object(
                        Bucket=bucket,
                        Key=key,
                        Body=f.read(),
                        ContentType=guess_mime_type(key),
                    )
                verified_size = _head_object_size(s3, bucket, key)
                if verified_size != local_size:
                    report.size_mismatches.append(
                        f"{key} post-upload mismatch (local={local_size}, r2={verified_size})"
                    )
                else:
                    report.uploaded += 1
                    report.verified += 1
            except (ClientError, BotoCoreError, OSError) as exc:
                report.errors.append(f"upload({key}): {exc}")

        referenced = _collect_referenced_keys(session)
        report.db_referenced_keys = len(referenced)
        for ref_key in sorted(referenced):
            if ref_key in local_by_key:
                # Already checked above for R2 when execute/verify ran
                if verify_only:
                    try:
                        if _head_object_size(s3, bucket, ref_key) is None:
                            report.missing_from_local_and_r2.append(f"{ref_key} (not yet in R2)")
                    except (ClientError, BotoCoreError) as exc:
                        report.errors.append(f"verify({ref_key}): {exc}")
                continue
            try:
                if _head_object_size(s3, bucket, ref_key) is None:
                    report.missing_from_local_and_r2.append(ref_key)
            except (ClientError, BotoCoreError) as exc:
                report.errors.append(f"verify({ref_key}): {exc}")
    finally:
        if own_session:
            session.close()

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Idempotent local uploads -> Cloudflare R2 migrator")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Inspect files and R2 without uploading (default)")
    group.add_argument("--execute", action="store_true", help="Upload missing objects and verify sizes in R2")
    group.add_argument("--verify-only", action="store_true", help="Verify all DB-referenced & local files exist in R2")
    parser.add_argument("--no-backfill", action="store_true", help="Skip Analysis.storage_key backfill")
    args = parser.parse_args(argv)

    report = migrate_local_to_r2(
        execute=args.execute,
        verify_only=args.verify_only,
        backfill_db=not args.no_backfill,
    )
    print(json.dumps(asdict(report), indent=2))
    if report.errors or report.size_mismatches:
        return 1
    if args.verify_only and report.missing_from_local_and_r2:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
