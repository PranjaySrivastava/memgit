"""Shared Pydantic data contracts across Teams A, B, C, and D."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """API health status payload."""

    status: str
    service: str = "memgit"
    version: str = "0.1.0"
