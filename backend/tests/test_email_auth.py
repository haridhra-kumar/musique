from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.models.auth_token import AuthToken
from app.models.user import User
from app.services import auth as auth_service
from app.services import email as email_service
from tests.conftest import TestSession


def _extract_token_from_text(text: str) -> str:
    match = re.search(r"https?://\S+", text)
    assert match, f"No URL found in email body:\n{text}"
    parsed = urlparse(match.group(0))
    tokens = parse_qs(parsed.query).get("token")
    assert tokens, f"No token query param in URL: {match.group(0)}"
    return tokens[0]


@pytest.fixture
def captured_emails(monkeypatch):
    sent: list[dict[str, str]] = []

    async def _fake_send_email(*, to_email: str, subject: str, html_body: str, text_body: str) -> bool:
        sent.append(
            {
                "to": to_email,
                "subject": subject,
                "html": html_body,
                "text": text_body,
            }
        )
        return True

    monkeypatch.setattr(email_service, "send_email", _fake_send_email)
    return sent


@pytest.mark.asyncio
async def test_register_and_verify_email_flow(client: AsyncClient, captured_emails):
    resp = await client.post(
        "/api/auth/register",
        json={"email": "Verify@Example.com", "name": "Asha Rao", "password": "secret123"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["is_email_verified"] is False
    assert data["user"]["email_verified_at"] is None
    assert len(captured_emails) == 1
    assert captured_emails[0]["to"] == "verify@example.com"
    verify_token = _extract_token_from_text(captured_emails[0]["text"])

    # DB stores only SHA-256 hash, never raw token
    async with TestSession() as session:
        rec = (await session.execute(select(AuthToken))).scalar_one()
        assert rec.token_hash != verify_token
        assert rec.token_hash == auth_service.hash_auth_token(verify_token)
        assert rec.purpose == "email_verify"

    # Wrong purpose token should fail reset validation
    val = await client.get("/api/auth/reset-password/validate", params={"token": verify_token})
    assert val.status_code == 200
    assert val.json()["valid"] is False

    # Verify succeeds once
    v_resp = await client.post("/api/auth/verify-email", json={"token": verify_token})
    assert v_resp.status_code == 200
    assert v_resp.json()["is_email_verified"] is True

    # /me reflects verified status
    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["is_email_verified"] is True
    assert me.json()["email_verified_at"] is not None

    # Reuse rejected
    reuse = await client.post("/api/auth/verify-email", json={"token": verify_token})
    assert reuse.status_code == 400


@pytest.mark.asyncio
async def test_expired_verification_token_rejected(client: AsyncClient, captured_emails):
    await client.post(
        "/api/auth/register",
        json={"email": "expired@example.com", "name": "Exp User", "password": "secret123"},
    )
    verify_token = _extract_token_from_text(captured_emails[0]["text"])

    async with TestSession() as session:
        rec = (await session.execute(select(AuthToken))).scalar_one()
        rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await session.commit()

    resp = await client.post("/api/auth/verify-email", json={"token": verify_token})
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_resend_verification_replaces_old_token_and_no_enumeration(
    client: AsyncClient, captured_emails, monkeypatch
):
    # Unknown email returns generic 200 without sending email
    unknown = await client.post("/api/auth/resend-verification", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert len(captured_emails) == 0

    reg = await client.post(
        "/api/auth/register",
        json={"email": "resend@example.com", "name": "Resend User", "password": "secret123"},
    )
    first_token = _extract_token_from_text(captured_emails[0]["text"])
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Immediate authenticated resend hits cooldown (429)
    too_soon = await client.post("/api/auth/resend-verification", headers=headers)
    assert too_soon.status_code == 429

    # Disable cooldown for testing token replacement
    monkeypatch.setenv("AUTH_EMAIL_COOLDOWN_SECONDS", "0")
    get_settings.cache_clear()
    try:
        again = await client.post("/api/auth/resend-verification", headers=headers)
        assert again.status_code == 200
        assert len(captured_emails) == 2
        second_token = _extract_token_from_text(captured_emails[1]["text"])
        assert first_token != second_token

        # Old token invalidated, new token works
        old_resp = await client.post("/api/auth/verify-email", json={"token": first_token})
        assert old_resp.status_code == 400
        new_resp = await client.post("/api/auth/verify-email", json={"token": second_token})
        assert new_resp.status_code == 200
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_forgot_and_reset_password_invalidates_old_jwt(client: AsyncClient, captured_emails):
    reg = await client.post(
        "/api/auth/register",
        json={"email": "resetme@example.com", "name": "Reset User", "password": "oldpassword"},
    )
    old_jwt = reg.json()["access_token"]
    captured_emails.clear()

    # Unknown email returns same generic 200 without sending email
    no_user = await client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})
    assert no_user.status_code == 200
    assert len(captured_emails) == 0

    # Known email triggers reset email
    req = await client.post("/api/auth/forgot-password", json={"email": "resetme@example.com"})
    assert req.status_code == 200
    assert req.json()["message"] == no_user.json()["message"]
    assert len(captured_emails) == 1
    reset_token = _extract_token_from_text(captured_emails[0]["text"])

    # Validate endpoint confirms token is valid (without consuming it)
    val = await client.get("/api/auth/reset-password/validate", params={"token": reset_token})
    assert val.status_code == 200
    assert val.json()["valid"] is True

    # Cannot use reset token to verify email directly
    wrong_purpose = await client.post("/api/auth/verify-email", json={"token": reset_token})
    assert wrong_purpose.status_code == 400

    # Reset password succeeds
    reset = await client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "newpassword123"},
    )
    assert reset.status_code == 200
    assert any("changed" in e["subject"].lower() for e in captured_emails)

    # Reuse rejected
    reuse = await client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "anotherpassword"},
    )
    assert reuse.status_code == 400

    # Old JWT invalidated immediately
    old_me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_jwt}"})
    assert old_me.status_code == 401

    # Old password rejected, new password works, and email marked verified via inbox proof
    bad_login = await client.post(
        "/api/auth/login",
        json={"email": "resetme@example.com", "password": "oldpassword"},
    )
    assert bad_login.status_code == 401

    good_login = await client.post(
        "/api/auth/login",
        json={"email": "resetme@example.com", "password": "newpassword123"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["is_email_verified"] is True


@pytest.mark.asyncio
async def test_change_password_rotates_token(auth_client: AsyncClient, captured_emails):
    old_auth_header = auth_client.headers["Authorization"]

    # Wrong current password
    wrong = await auth_client.post(
        "/api/auth/change-password",
        json={"current_password": "wrong", "new_password": "updatedpass123"},
    )
    assert wrong.status_code == 400

    # Same password rejected
    same = await auth_client.post(
        "/api/auth/change-password",
        json={"current_password": "testpass123", "new_password": "testpass123"},
    )
    assert same.status_code == 400

    # Valid change rotates JWT and invalidates old token
    ok = await auth_client.post(
        "/api/auth/change-password",
        json={"current_password": "testpass123", "new_password": "updatedpass123"},
    )
    assert ok.status_code == 200
    new_token = ok.json()["access_token"]
    assert f"Bearer {new_token}" != old_auth_header

    old_check = await auth_client.get("/api/auth/me", headers={"Authorization": old_auth_header})
    assert old_check.status_code == 401

    new_check = await auth_client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert new_check.status_code == 200
    assert any("changed" in e["subject"].lower() for e in captured_emails)


@pytest.mark.asyncio
async def test_require_email_verification_flag(client: AsyncClient, captured_emails, monkeypatch):
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")
    get_settings.cache_clear()
    try:
        await client.post(
            "/api/auth/register",
            json={"email": "strict@example.com", "name": "Strict User", "password": "secret123"},
        )
        verify_token = _extract_token_from_text(captured_emails[0]["text"])

        blocked = await client.post(
            "/api/auth/login",
            json={"email": "strict@example.com", "password": "secret123"},
        )
        assert blocked.status_code == 403
        assert "verify" in blocked.json()["detail"].lower()

        await client.post("/api/auth/verify-email", json={"token": verify_token})

        allowed = await client.post(
            "/api/auth/login",
            json={"email": "strict@example.com", "password": "secret123"},
        )
        assert allowed.status_code == 200
    finally:
        get_settings.cache_clear()
        async with TestSession() as session:
            u = (await session.execute(select(User))).scalar_one_or_none()
            if u:
                assert u.is_email_verified is True
