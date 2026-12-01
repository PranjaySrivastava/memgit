"""Tamper-evident log verification, snapshots, and demo reset endpoints (Team A & D)."""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["security"])
