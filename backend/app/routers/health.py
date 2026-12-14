"""Health check router."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.config import Settings

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health_check(request: Request) -> dict[str, object]:
    """Return service status and non-sensitive key configuration booleans."""
    settings: Settings = request.app.state.settings
    return {
        "status": "ok",
        "service": "tailguard-ai-backend",
        "coingecko_key_configured": settings.has_coingecko_key,
        "gemini_key_configured": settings.has_gemini_key,
    }
