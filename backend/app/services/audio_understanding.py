"""Audio understanding service — Phase 2.5.

Orchestrates:
  1. Audio transcription (speech-to-text)
  2. General audio understanding (music, sounds, noise)

Both are independent capabilities.  The absence of speech does not mean
the absence of meaningful audio content.

Partial failures are recorded in MediaEvidence.processing_errors.
"""

from pathlib import Path
from typing import List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import ProviderConfigError, ProviderError
from app.providers.registry import (
    get_audio_understanding_provider,
    get_transcription_provider,
)
from app.schemas.evidence import (
    AudioObservation,
    MediaEvidence,
    ProviderFailure,
    TranscriptionResult,
)
from app.schemas.provider_requests import AudioUnderstandingRequest, TranscriptionRequest
from app.storage.local_storage import LocalStorage
from app.services.provider_failures import build_provider_failure

logger = get_logger(__name__)


def _get_storage() -> LocalStorage:
    return LocalStorage()


def analyse_audio(asset: dict, collection_id: str) -> MediaEvidence:
    """Analyse a standalone audio asset and return a MediaEvidence.

    Args:
        asset: dict with keys: media_id, storage_key, original_filename
        collection_id: the collection this asset belongs to

    Returns:
        MediaEvidence with transcription and audio_observation populated
        where possible.
    """
    settings = get_settings()
    errors: List[str] = []
    provider_failures: List[ProviderFailure] = []

    media_id = asset["media_id"]
    storage_key = asset["storage_key"]

    storage_path = Path(settings.STORAGE_DIR).resolve() / storage_key
    if not storage_path.exists():
        return MediaEvidence(
            collection_id=collection_id,
            collection_type="audio",
            processing_status="failed",
            processing_errors=[f"Audio file not found in storage: {storage_key}"],
        )

    transcription: Optional[TranscriptionResult] = None
    audio_observation: Optional[AudioObservation] = None

    # --- Transcription ---
    transcription_provider_name = settings.AUDIO_TRANSCRIPTION_PROVIDER
    transcription_model_id = (
        settings.GEMINI_AUDIO_MODEL
        if transcription_provider_name.startswith("gemini")
        else transcription_provider_name
    )
    try:
        transcription_provider = get_transcription_provider(transcription_provider_name)
        transcription_model_id = getattr(
            transcription_provider, "model_id", transcription_model_id
        )
        transcription_request = TranscriptionRequest(
            file_path=str(storage_path),
            filename=asset["original_filename"],
            media_id=media_id,
        )
        transcription = transcription_provider.transcribe(transcription_request)
        logger.info("Transcription complete for %s", media_id)
    except ProviderConfigError as exc:
        logger.warning("Transcription provider not configured: %s", exc)
        errors.append(f"Transcription skipped: {exc}")
        provider_failures.append(build_provider_failure(
            exc, "audio_transcription", transcription_provider_name,
            transcription_model_id,
        ))
    except ProviderError as exc:
        logger.error("Transcription error for %s: %s", media_id, exc)
        errors.append(f"Transcription failed: {exc}")
        provider_failures.append(build_provider_failure(
            exc, "audio_transcription", transcription_provider_name,
            transcription_model_id,
        ))

    # --- General audio understanding ---
    audio_understanding_provider_name = settings.AUDIO_UNDERSTANDING_PROVIDER
    audio_model_id = (
        settings.GEMINI_AUDIO_MODEL
        if audio_understanding_provider_name.startswith("gemini")
        else audio_understanding_provider_name
    )
    try:
        audio_provider = get_audio_understanding_provider(audio_understanding_provider_name)
        audio_model_id = getattr(audio_provider, "model_id", audio_model_id)
        audio_request = AudioUnderstandingRequest(
            file_path=str(storage_path),
            filename=asset["original_filename"],
            media_id=media_id,
        )
        audio_observation = audio_provider.analyse(audio_request)
        logger.info("Audio understanding complete for %s", media_id)
    except ProviderConfigError as exc:
        logger.warning("Audio understanding provider not configured: %s", exc)
        errors.append(f"Audio understanding skipped: {exc}")
        provider_failures.append(build_provider_failure(
            exc, "audio_understanding", audio_understanding_provider_name,
            audio_model_id,
        ))
    except ProviderError as exc:
        logger.error("Audio understanding error for %s: %s", media_id, exc)
        errors.append(f"Audio understanding failed: {exc}")
        provider_failures.append(build_provider_failure(
            exc, "audio_understanding", audio_understanding_provider_name,
            audio_model_id,
        ))

    # Determine status
    has_any = any([transcription, audio_observation])
    if not has_any:
        status = "failed"
    elif errors:
        status = "partial"
    else:
        status = "complete"

    providers_used = []
    if transcription and transcription.provider:
        providers_used.append(transcription.provider)
    if audio_observation and audio_observation.provider:
        providers_used.append(audio_observation.provider)

    return MediaEvidence(
        collection_id=collection_id,
        collection_type="audio",
        transcription=transcription,
        audio_observation=audio_observation,
        processing_status=status,
        processing_errors=errors,
        provider_failures=provider_failures,
        has_audio_evidence=audio_observation is not None,
        has_transcription=transcription is not None and bool(transcription.full_text),
        providers_used=list(set(providers_used)),
    )
