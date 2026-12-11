import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal, TypedDict
from uuid import UUID, uuid4

import bcrypt
import jwt
import phonenumbers
import redis.asyncio as aioredis
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.logging import get_logger
from modules.auth.models import OtpCode, User
from shared.exceptions import AppError

logger = get_logger(__name__)

REFRESH_COOKIE_NAME = "swdias_refresh_token"


class JwtPayload(TypedDict):
    """Typed JWT claims used across access and refresh tokens."""

    sub: str
    type: Literal["access", "refresh"]
    jti: str
    exp: int
    iat: int


def normalize_e164_phone(raw_phone: str) -> str:
    """Validate and normalize a phone number into strict E.164 format."""
    try:
        parsed = phonenumbers.parse(raw_phone.strip(), None)
    except phonenumbers.NumberParseException as exc:
        raise AppError(
            message="Invalid phone number format. Use E.164 format (e.g. +201234567890).",
            code="invalid_phone",
            status_code=422,
        ) from exc

    if not phonenumbers.is_valid_number(parsed):
        raise AppError(
            message="Phone number is not valid.",
            code="invalid_phone",
            status_code=422,
        )
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def hash_otp(code: str) -> str:
    """Hash a 6-digit OTP code using bcrypt."""
    hashed = bcrypt.hashpw(code.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_otp_hash(code: str, code_hash: str) -> bool:
    """Verify a plaintext 6-digit OTP code against its bcrypt hash."""
    return bcrypt.checkpw(code.encode("utf-8"), code_hash.encode("utf-8"))


def create_jwt_token(
    user_id: UUID,
    token_type: Literal["access", "refresh"],
    expires_delta: timedelta,
) -> tuple[str, str, int]:
    """Create a signed HS256 JWT token and return (token, jti, exp_timestamp)."""
    settings = get_settings()
    now = datetime.now(tz=UTC)
    exp_dt = now + expires_delta
    jti = str(uuid4())
    payload: JwtPayload = {
        "sub": str(user_id),
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    encoded = jwt.encode(
        dict(payload),
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return encoded, jti, int(exp_dt.timestamp())


def decode_jwt_token(token: str) -> JwtPayload:
    """Decode and validate an HS256 JWT token."""
    settings = get_settings()
    try:
        raw = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            message="Token has expired.",
            code="token_expired",
            status_code=401,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            message="Invalid authentication token.",
            code="invalid_token",
            status_code=401,
        ) from exc

    return JwtPayload(
        sub=str(raw["sub"]),
        type=raw["type"],
        jti=str(raw["jti"]),
        exp=int(raw["exp"]),
        iat=int(raw["iat"]),
    )


async def enforce_otp_rate_limit(redis: aioredis.Redis, phone: str) -> None:
    """Limit OTP requests to 3 per phone per 15 minutes in Redis."""
    settings = get_settings()
    key = f"otp:rl:{phone}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, settings.otp_rate_limit_window_seconds)
    if count > settings.otp_rate_limit_max:
        raise AppError(
            message="Too many OTP requests. Please wait 15 minutes before trying again.",
            code="rate_limit_exceeded",
            status_code=429,
        )


async def request_otp(
    db: AsyncSession,
    redis: aioredis.Redis,
    raw_phone: str,
    purpose: Literal["login", "register"],
) -> tuple[int, str | None]:
    """Generate, store, and dispatch an OTP code. Returns (expires_in, dev_otp)."""
    settings = get_settings()
    phone = normalize_e164_phone(raw_phone)
    await enforce_otp_rate_limit(redis, phone)

    code = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = datetime.now(tz=UTC) + timedelta(seconds=settings.otp_ttl_seconds)

    otp_record = OtpCode(
        phone=phone,
        code_hash=hash_otp(code),
        purpose=purpose,
        expires_at=expires_at,
        attempts=0,
    )
    db.add(otp_record)
    await db.commit()

    if settings.is_dev:
        logger.info("otp_requested_dev phone=%s purpose=%s code=%s", phone, purpose, code)
        return settings.otp_ttl_seconds, code

    logger.info("otp_requested_prod_stub phone=%s purpose=%s", phone, purpose)
    return settings.otp_ttl_seconds, None


async def issue_token_pair(
    redis: aioredis.Redis,
    user: User,
) -> tuple[str, str]:
    """Issue access + refresh JWT pair and register refresh jti in Redis."""
    settings = get_settings()
    access_token, _access_jti, _ = create_jwt_token(
        user_id=user.id,
        token_type="access",
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    refresh_delta = timedelta(days=settings.refresh_token_expire_days)
    refresh_token, refresh_jti, _ = create_jwt_token(
        user_id=user.id,
        token_type="refresh",
        expires_delta=refresh_delta,
    )
    await redis.setex(
        f"refresh:jti:{refresh_jti}",
        int(refresh_delta.total_seconds()),
        str(user.id),
    )
    return access_token, refresh_token


async def verify_otp(
    db: AsyncSession,
    redis: aioredis.Redis,
    raw_phone: str,
    code: str,
    purpose: Literal["login", "register"],
    name: str | None = None,
) -> tuple[User, str, str]:
    """Verify an OTP code, upsert the user, and return (user, access_token, refresh_token)."""
    settings = get_settings()
    phone = normalize_e164_phone(raw_phone)

    if purpose == "register" and not (name and name.strip()):
        raise AppError(
            message="Name is required for registration.",
            code="name_required",
            status_code=422,
        )

    stmt = (
        select(OtpCode)
        .where(
            OtpCode.phone == phone,
            OtpCode.purpose == purpose,
            OtpCode.consumed_at.is_(None),
        )
        .order_by(desc(OtpCode.created_at))
        .limit(1)
    )
    result = await db.execute(stmt)
    otp_record = result.scalar_one_or_none()

    if otp_record is None:
        raise AppError(
            message="No active OTP found for this phone number.",
            code="otp_not_found",
            status_code=400,
        )

    now = datetime.now(tz=UTC)
    if otp_record.expires_at <= now:
        raise AppError(
            message="OTP code has expired.",
            code="otp_expired",
            status_code=400,
        )

    if otp_record.attempts >= settings.otp_max_attempts:
        raise AppError(
            message="Maximum OTP verification attempts exceeded.",
            code="otp_max_attempts",
            status_code=400,
        )

    if not verify_otp_hash(code, otp_record.code_hash):
        otp_record.attempts += 1
        await db.commit()
        raise AppError(
            message="Invalid OTP code.",
            code="otp_invalid",
            status_code=401,
        )

    otp_record.consumed_at = now

    user_result = await db.execute(select(User).where(User.phone == phone))
    user = user_result.scalar_one_or_none()
    if user is None:
        user = User(
            phone=phone,
            name=name.strip() if name else None,
            language="ar",
            role="farmer",
            is_verified=True,
            last_login_at=now,
        )
        db.add(user)
    else:
        user.is_verified = True
        user.last_login_at = now
        if name and name.strip():
            user.name = name.strip()

    await db.commit()
    await db.refresh(user)

    access_token, refresh_token = await issue_token_pair(redis, user)
    return user, access_token, refresh_token


async def rotate_refresh_token(
    db: AsyncSession,
    redis: aioredis.Redis,
    refresh_token: str,
) -> tuple[str, str]:
    """Validate and rotate a refresh token, invalidating the previous jti."""
    payload = decode_jwt_token(refresh_token)
    if payload["type"] != "refresh":
        raise AppError(
            message="Invalid refresh token type.",
            code="invalid_token",
            status_code=401,
        )

    redis_key = f"refresh:jti:{payload['jti']}"
    stored_user_id = await redis.get(redis_key)
    if stored_user_id is None:
        raise AppError(
            message="Refresh token has been revoked or already used.",
            code="refresh_revoked",
            status_code=401,
        )

    await redis.delete(redis_key)

    user_result = await db.execute(select(User).where(User.id == UUID(payload["sub"])))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise AppError(
            message="User no longer exists.",
            code="user_not_found",
            status_code=401,
        )

    return await issue_token_pair(redis, user)


async def logout_tokens(
    redis: aioredis.Redis,
    access_payload: JwtPayload,
    refresh_token: str | None = None,
) -> None:
    """Blacklist the current access token jti and revoke refresh token if provided."""
    now_ts = int(datetime.now(tz=UTC).timestamp())
    ttl = max(access_payload["exp"] - now_ts, 1)
    await redis.setex(f"jwt:blacklist:{access_payload['jti']}", ttl, "1")

    if refresh_token:
        try:
            refresh_payload = decode_jwt_token(refresh_token)
            if refresh_payload["type"] == "refresh":
                await redis.delete(f"refresh:jti:{refresh_payload['jti']}")
        except AppError:
            pass
