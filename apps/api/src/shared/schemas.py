from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: Literal["ok", "degraded"]
    version: str
    db: Literal["ok", "error"]
    redis: Literal["ok", "error"]
