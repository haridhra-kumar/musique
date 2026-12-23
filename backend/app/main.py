from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import pipeline.numpy_compat  # noqa: F401

from .api.router import api_router
from .config import get_settings
from .database import Base, engine

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from sqlalchemy import inspect, text

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def _ensure_columns(sync_conn):
            insp = inspect(sync_conn)
            tables = set(insp.get_table_names())
            if "ai_assessments" in tables:
                cols = {c["name"] for c in insp.get_columns("ai_assessments")}
                if "prompt_version" not in cols:
                    sync_conn.execute(text("ALTER TABLE ai_assessments ADD COLUMN prompt_version VARCHAR(32)"))
            if "assignments" in tables:
                cols = {c["name"] for c in insp.get_columns("assignments")}
                if "key_mode" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE assignments ADD COLUMN key_mode VARCHAR(30) NOT NULL DEFAULT 'allow_octave'")
                    )
            if "analyses" in tables:
                cols = {c["name"] for c in insp.get_columns("analyses")}
                if "key_mode" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE analyses ADD COLUMN key_mode VARCHAR(30) NOT NULL DEFAULT 'allow_octave'")
                    )
            if "users" in tables:
                cols = {c["name"] for c in insp.get_columns("users")}
                if "is_email_verified" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE users ADD COLUMN is_email_verified BOOLEAN NOT NULL DEFAULT FALSE")
                    )
                if "email_verified_at" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE users ADD COLUMN email_verified_at TIMESTAMP")
                    )
                if "token_version" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
                    )
                if "password_changed_at" not in cols:
                    sync_conn.execute(
                        text("ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMP")
                    )

        await conn.run_sync(_ensure_columns)
    yield
    await engine.dispose()


app = FastAPI(
    title="AudioCoach AI",
    description="AI-powered singing & instrument performance coach",
    version="1.0.0",
    lifespan=lifespan,
)

origins = settings.cors_origin_list
allow_credentials = True
allow_origin_regex = settings.cors_origin_regex or None

if "*" in origins:
    # Starlette raises an error if allow_origins has '*' when allow_credentials is True
    # Using a catch-all regex preserves credentials support for all origins
    allow_origins = []
    allow_origin_regex = r"^https?://.*"
else:
    allow_origins = origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_origin_regex=allow_origin_regex,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name}
