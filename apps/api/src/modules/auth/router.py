import redis.asyncio as aioredis
from fastapi import APIRouter, Cookie, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.db import get_db
from core.redis import get_redis_client
from modules.auth.dependencies import get_current_token_payload, get_current_user
from modules.auth.models import User
from modules.auth.schemas import (
    RefreshBody,
    RefreshResponse,
    RequestOtpBody,
    RequestOtpResponse,
    TokenPairResponse,
    UpdateMeBody,
    UserOut,
    VerifyOtpBody,
)
from modules.auth.service import (
    REFRESH_COOKIE_NAME,
    JwtPayload,
    logout_tokens,
    request_otp,
    rotate_refresh_token,
    verify_otp,
)
from shared.exceptions import AppError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Set the refresh token in an httpOnly cookie."""
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=not settings.is_dev,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


@router.post("/request-otp", response_model=RequestOtpResponse)
async def request_otp_endpoint(
    body: RequestOtpBody,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> RequestOtpResponse:
    """Request a 6-digit OTP code for login or registration."""
    expires_in, dev_otp = await request_otp(db, redis, body.phone, body.purpose)
    return RequestOtpResponse(
        message="OTP generated successfully.",
        expires_in=expires_in,
        dev_otp=dev_otp,
    )


@router.post("/verify-otp", response_model=TokenPairResponse)
async def verify_otp_endpoint(
    body: VerifyOtpBody,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> TokenPairResponse:
    """Verify an OTP code and issue access + refresh JWT tokens."""
    user, access_token, refresh_token = await verify_otp(
        db=db,
        redis=redis,
        raw_phone=body.phone,
        code=body.code,
        purpose=body.purpose,
        name=body.name,
    )
    _set_refresh_cookie(response, refresh_token)
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserOut.model_validate(user),
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_endpoint(
    response: Response,
    body: RefreshBody | None = None,
    cookie_refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> RefreshResponse:
    """Rotate a valid refresh token and return a new token pair."""
    token = (body.refresh_token if body else None) or cookie_refresh_token
    if not token:
        raise AppError(
            message="Refresh token is required.",
            code="refresh_missing",
            status_code=401,
        )

    access_token, new_refresh_token = await rotate_refresh_token(db, redis, token)
    _set_refresh_cookie(response, new_refresh_token)
    return RefreshResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
    )


@router.post("/logout", status_code=204)
async def logout_endpoint(
    response: Response,
    payload: JwtPayload = Depends(get_current_token_payload),
    cookie_refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    redis: aioredis.Redis = Depends(get_redis_client),
) -> None:
    """Blacklist the current access token and clear the refresh cookie."""
    await logout_tokens(redis, payload, cookie_refresh_token)
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")


@router.get("/me", response_model=UserOut)
async def get_me_endpoint(
    current_user: User = Depends(get_current_user),
) -> UserOut:
    """Return the authenticated user's profile."""
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut)
async def update_me_endpoint(
    body: UpdateMeBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Update the authenticated user's name or preferred language."""
    if body.name is not None:
        current_user.name = body.name.strip()
    if body.language is not None:
        current_user.language = body.language
    await db.commit()
    await db.refresh(current_user)
    return UserOut.model_validate(current_user)
