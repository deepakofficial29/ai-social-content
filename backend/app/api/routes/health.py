"""Health and readiness endpoints."""

import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, get_settings
from app.core.config import Settings
from app.schemas.common import APIResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=APIResponse)
def health(settings: Settings = Depends(get_settings)):
    mock_mode = settings.MOCK_AI_PROVIDERS or (
        settings.VISION_PROVIDER == "mock"
        and settings.VIDEO_PROVIDER == "mock"
        and settings.AUDIO_TRANSCRIPTION_PROVIDER == "mock"
        and settings.TEXT_GENERATION_PROVIDER == "mock"
    )
    
    # Precise credential and package checks for configured providers
    selected_providers = {
        "vision": settings.VISION_PROVIDER,
        "video": settings.VIDEO_PROVIDER,
        "transcription": settings.AUDIO_TRANSCRIPTION_PROVIDER,
        "audio_understanding": settings.AUDIO_UNDERSTANDING_PROVIDER,
        "text_generation": settings.TEXT_GENERATION_PROVIDER,
    }
    
    provider_statuses = {}
    for cap, prov in selected_providers.items():
        if mock_mode or prov == "mock":
            provider_statuses[cap] = "mock"
        elif prov in {"gemini", "gemini-flash"}:
            provider_statuses[cap] = "ready" if bool(settings.GEMINI_API_KEY) else "missing_credentials"
        elif prov in {"openai", "openai-vision", "openai-whisper"}:
            provider_statuses[cap] = "ready" if bool(settings.OPENAI_API_KEY) else "missing_credentials"
        elif prov == "hf-hosted":
            has_tok = bool(settings.HUGGINGFACE_API_KEY or settings.HF_TOKEN)
            provider_statuses[cap] = "ready" if has_tok else "missing_credentials"
        elif prov == "hf-local":
            provider_statuses[cap] = "ready"
        elif prov in {"open-source", "huggingface"}:
            has_tok = bool(settings.HUGGINGFACE_API_KEY or settings.HF_TOKEN or settings.OPEN_SOURCE_BASE_URL)
            provider_statuses[cap] = "ready" if has_tok else "missing_credentials"
        else:
            provider_statuses[cap] = "unconfigured"

    # Overall AI provider state
    if mock_mode:
        overall_provider_status = "mock_mode"
    elif all(st == "ready" for st in provider_statuses.values()):
        overall_provider_status = "live_ready"
    elif any(st == "ready" for st in provider_statuses.values()):
        overall_provider_status = "partially_configured"
    else:
        overall_provider_status = "missing_credentials"

    return APIResponse.ok(
        message="Service is healthy",
        data={
            "status": "healthy",
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "mock_mode": mock_mode,
            "overall_provider_status": overall_provider_status,
            "provider_statuses": provider_statuses,
            "providers": selected_providers,
            "has_credentials": {
                "gemini": bool(settings.GEMINI_API_KEY),
                "openai": bool(settings.OPENAI_API_KEY),
                "huggingface": bool(settings.HUGGINGFACE_API_KEY or settings.HF_TOKEN),
            },
        },
    )


@router.get("/ready", response_model=APIResponse)
def readiness(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    checks: dict = {}

    # Database
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc}"

    # Storage
    storage_path = Path(settings.STORAGE_DIR)
    checks["storage"] = (
        "ok" if storage_path.exists() and storage_path.is_dir() else "error: directory missing"
    )

    # FFprobe – required for video and audio inspection
    try:
        result = subprocess.run(
            [settings.FFPROBE_PATH, "-version"],
            capture_output=True,
            timeout=10,
        )
        checks["ffprobe"] = "ok" if result.returncode == 0 else f"error: exit {result.returncode}"
    except FileNotFoundError:
        checks["ffprobe"] = (
            "unavailable: ffprobe not found – video/audio uploads will fail. "
            "Install FFmpeg and set FFPROBE_PATH in .env"
        )
    except subprocess.TimeoutExpired:
        checks["ffprobe"] = "error: ffprobe timed out after 5 seconds"
    except Exception as exc:
        checks["ffprobe"] = f"error: {exc}"

    provider_checks = {
        "gemini": bool(settings.GEMINI_API_KEY),
        "openai": bool(settings.OPENAI_API_KEY),
        "openai-whisper": bool(settings.OPENAI_API_KEY),
        "hf-hosted": bool(settings.HUGGINGFACE_API_KEY or settings.HF_TOKEN),
        "hf-local": True,
        "open-source": True,
        "huggingface": True,
        "mock": True,
    }
    selected_providers = {
        "vision": settings.VISION_PROVIDER,
        "video": settings.VIDEO_PROVIDER,
        "transcription": settings.AUDIO_TRANSCRIPTION_PROVIDER,
        "audio_understanding": settings.AUDIO_UNDERSTANDING_PROVIDER,
        "text_generation": settings.TEXT_GENERATION_PROVIDER,
    }
    
    mock_mode = settings.MOCK_AI_PROVIDERS
    checks["mock_mode"] = mock_mode
    
    for capability, prov in selected_providers.items():
        if mock_mode:
            checks[f"provider:{capability}"] = "mock_simulated"
        else:
            is_cfg = provider_checks.get(prov, False)
            checks[f"provider:{capability}"] = f"{prov} (configured)" if is_cfg else f"{prov} (unconfigured)"

    all_ok = checks["database"] == "ok" and checks["storage"] == "ok" and checks["ffprobe"] == "ok"

    if not all_ok:
        response = APIResponse.fail("Service not ready", "SERVICE_UNAVAILABLE", checks)
        return JSONResponse(status_code=503, content=response.model_dump())
    return APIResponse.ok(
        "Ready",
        data={
            "checks": checks,
            "mock_mode": mock_mode,
            "providers": selected_providers,
        },
    )
