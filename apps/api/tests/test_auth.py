from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from core.config import get_settings
from modules.auth.service import create_jwt_token


@pytest.mark.asyncio
async def test_request_otp_happy_path(client: AsyncClient) -> None:
    """POST /api/v1/auth/request-otp returns 200 and dev_otp in dev mode."""
    res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201234567890", "purpose": "login"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["expires_in"] == 300
    assert data["dev_otp"] is not None
    assert len(data["dev_otp"]) == 6


@pytest.mark.asyncio
async def test_request_otp_invalid_phone(client: AsyncClient) -> None:
    """POST /api/v1/auth/request-otp rejects non-E.164 or invalid phone numbers."""
    res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "not-a-phone", "purpose": "login"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_phone"


@pytest.mark.asyncio
async def test_request_otp_rate_limit(client: AsyncClient) -> None:
    """4th OTP request for the same phone within 15 minutes returns 429."""
    payload = {"phone": "+201001112233", "purpose": "login"}
    for _ in range(3):
        res = await client.post("/api/v1/auth/request-otp", json=payload)
        assert res.status_code == 200

    fourth = await client.post("/api/v1/auth/request-otp", json=payload)
    assert fourth.status_code == 429
    assert fourth.json()["error"]["code"] == "rate_limit_exceeded"


@pytest.mark.asyncio
async def test_request_otp_prod_hides_dev_otp(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In production environment, dev_otp is omitted from response."""
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")

    res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201009998877", "purpose": "login"},
    )
    assert res.status_code == 200
    assert res.json()["dev_otp"] is None


@pytest.mark.asyncio
async def test_verify_otp_login_and_me_flow(client: AsyncClient) -> None:
    """Full OTP request -> verify -> GET /me -> PATCH /me happy path."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201112223344", "purpose": "login"},
    )
    code = req_res.json()["dev_otp"]

    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": "+201112223344", "code": code, "purpose": "login"},
    )
    assert ver_res.status_code == 200
    body = ver_res.json()
    assert body["user"]["phone"] == "+201112223344"
    assert body["user"]["language"] == "ar"

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["id"] == body["user"]["id"]

    patch_res = await client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"name": "محمود حسن", "language": "en"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "محمود حسن"
    assert patch_res.json()["language"] == "en"


@pytest.mark.asyncio
async def test_verify_otp_register_requires_name(client: AsyncClient) -> None:
    """Registration verify without name returns 422."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201112223355", "purpose": "register"},
    )
    code = req_res.json()["dev_otp"]

    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": "+201112223355", "code": code, "purpose": "register"},
    )
    assert ver_res.status_code == 422
    assert ver_res.json()["error"]["code"] == "name_required"


@pytest.mark.asyncio
async def test_verify_otp_register_with_name(client: AsyncClient) -> None:
    """Registration verify with name creates verified user."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201112223366", "purpose": "register"},
    )
    code = req_res.json()["dev_otp"]

    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={
            "phone": "+201112223366",
            "code": code,
            "purpose": "register",
            "name": "أحمد علي",
        },
    )
    assert ver_res.status_code == 200
    assert ver_res.json()["user"]["name"] == "أحمد علي"


@pytest.mark.asyncio
async def test_verify_otp_wrong_code_and_max_attempts(client: AsyncClient) -> None:
    """Wrong OTP increments attempts and locks after 5 attempts."""
    await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201223334455", "purpose": "login"},
    )
    for _ in range(5):
        res = await client.post(
            "/api/v1/auth/verify-otp",
            json={"phone": "+201223334455", "code": "000000", "purpose": "login"},
        )
        assert res.status_code == 401

    locked = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": "+201223334455", "code": "000000", "purpose": "login"},
    )
    assert locked.status_code == 400
    assert locked.json()["error"]["code"] == "otp_max_attempts"


@pytest.mark.asyncio
async def test_verify_otp_expired(client: AsyncClient, db_store: dict[str, list[Any]]) -> None:
    """Expired OTP returns 400 otp_expired."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201223334466", "purpose": "login"},
    )
    code = req_res.json()["dev_otp"]
    db_store["otp_codes"][-1].expires_at = datetime.now(tz=UTC) - timedelta(minutes=1)

    res = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": "+201223334466", "code": code, "purpose": "login"},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "otp_expired"


@pytest.mark.asyncio
async def test_verify_otp_not_found(client: AsyncClient) -> None:
    """Verifying when no OTP was requested returns 400 otp_not_found."""
    res = await client.post(
        "/api/v1/auth/verify-otp",
        json={"phone": "+201223334477", "code": "123456", "purpose": "login"},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "otp_not_found"


@pytest.mark.asyncio
async def test_refresh_rotation_and_reuse_rejection(client: AsyncClient) -> None:
    """Refresh rotates tokens and invalidates the old refresh token."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201556667788", "purpose": "login"},
    )
    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={
            "phone": "+201556667788",
            "code": req_res.json()["dev_otp"],
            "purpose": "login",
        },
    )
    old_refresh = ver_res.json()["refresh_token"]

    ref_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert ref_res.status_code == 200
    assert ref_res.json()["refresh_token"] != old_refresh

    reuse_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert reuse_res.status_code == 401
    assert reuse_res.json()["error"]["code"] == "refresh_revoked"


@pytest.mark.asyncio
async def test_refresh_missing_and_wrong_type(client: AsyncClient) -> None:
    """Missing refresh token or passing an access token returns 401."""
    missing = await client.post("/api/v1/auth/refresh", json={})
    assert missing.status_code == 401

    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201556667799", "purpose": "login"},
    )
    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={
            "phone": "+201556667799",
            "code": req_res.json()["dev_otp"],
            "purpose": "login",
        },
    )
    access_token = ver_res.json()["access_token"]
    wrong_type = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": access_token},
    )
    assert wrong_type.status_code == 401


@pytest.mark.asyncio
async def test_logout_blacklists_access_token(client: AsyncClient) -> None:
    """POST /logout blacklists access token jti so /me returns 401 afterward."""
    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201067778899", "purpose": "login"},
    )
    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={
            "phone": "+201067778899",
            "code": req_res.json()["dev_otp"],
            "purpose": "login",
        },
    )
    headers = {"Authorization": f"Bearer {ver_res.json()['access_token']}"}

    out_res = await client.post("/api/v1/auth/logout", headers=headers)
    assert out_res.status_code == 204

    me_after = await client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 401
    assert me_after.json()["error"]["code"] == "token_revoked"


@pytest.mark.asyncio
async def test_me_requires_auth_and_rejects_expired_token(client: AsyncClient) -> None:
    """GET /me rejects missing and expired JWT tokens with 401."""
    no_auth = await client.get("/api/v1/auth/me")
    assert no_auth.status_code == 401

    from uuid import uuid4

    expired_token, _, _ = create_jwt_token(
        user_id=uuid4(),
        token_type="access",
        expires_delta=timedelta(seconds=-10),
    )
    exp_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert exp_res.status_code == 401
    assert exp_res.json()["error"]["code"] == "token_expired"


@pytest.mark.asyncio
async def test_me_rejects_invalid_token_and_refresh_type(client: AsyncClient) -> None:
    """GET /me rejects malformed tokens and refresh tokens used as access tokens."""
    bad_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert bad_res.status_code == 401

    req_res = await client.post(
        "/api/v1/auth/request-otp",
        json={"phone": "+201099887766", "purpose": "login"},
    )
    ver_res = await client.post(
        "/api/v1/auth/verify-otp",
        json={
            "phone": "+201099887766",
            "code": req_res.json()["dev_otp"],
            "purpose": "login",
        },
    )
    refresh_tok = ver_res.json()["refresh_token"]
    wrong_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_tok}"},
    )
    assert wrong_res.status_code == 401
    assert wrong_res.json()["error"]["code"] == "invalid_token"
