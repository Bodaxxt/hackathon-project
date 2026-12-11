from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RequestOtpBody(BaseModel):
    """Request body for generating a 6-digit OTP code."""

    phone: str = Field(
        ...,
        examples=["+201234567890"],
        description="Phone number in E.164 format.",
    )
    purpose: Literal["login", "register"] = Field(
        default="login",
        examples=["login"],
    )


class RequestOtpResponse(BaseModel):
    """Response returned after requesting an OTP code."""

    message: str
    expires_in: int
    dev_otp: str | None = None


class VerifyOtpBody(BaseModel):
    """Request body for verifying an OTP code."""

    phone: str = Field(..., examples=["+201234567890"])
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$", examples=["123456"])
    purpose: Literal["login", "register"] = Field(default="login")
    name: str | None = Field(default=None, min_length=2, max_length=120, examples=["أحمد محمود"])


class UserOut(BaseModel):
    """Public user profile returned in auth responses."""

    id: UUID
    phone: str
    name: str | None
    language: Literal["ar", "en"]
    role: str

    model_config = {"from_attributes": True}


class TokenPairResponse(BaseModel):
    """JWT access and refresh token pair with user profile."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class RefreshBody(BaseModel):
    """Optional JSON body for refreshing tokens when not using cookies."""

    refresh_token: str | None = None


class RefreshResponse(BaseModel):
    """Rotated JWT access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class UpdateMeBody(BaseModel):
    """Profile update payload for onboarding and language preference."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    language: Literal["ar", "en"] | None = None
