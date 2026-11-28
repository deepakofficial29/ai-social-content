"""OpenAI Whisper API transcription provider.

Uses the openai SDK (openai package).
Model: whisper-1 (Whisper large-v2 hosted by OpenAI).

Configuration (via .env):
  OPENAI_API_KEY          — required
  OPENAI_WHISPER_MODEL    — default: whisper-1

If OPENAI_API_KEY is missing the provider raises ProviderConfigError on
first use.  The application starts normally; only transcription calls fail.

Limitations:
  - 25 MB file size limit per request
  - Timestamps are segment-level (not word-level) via the verbose_json format
  - Code-mixed speech accuracy is not guaranteed
"""

import time
import base64
import json
from pathlib import Path
from typing import List

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import (
    AudioTranscriptionProvider,
    ProviderConfigError,
    ProviderError,
    TextGenerationProvider,
    VisionProvider,
    safe_provider_message,
)
from app.schemas.evidence import (
    ConfidenceLevel,
    DetectedObject,
    ExtractedText,
    ImageObservation,
    TranscriptionResult,
    TranscriptionSegment,
)
from app.schemas.provider_requests import TranscriptionRequest, VisionRequest

logger = get_logger(__name__)

_PROVIDER_NAME = "openai-whisper"
_MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB Whisper API limit


def _get_api_key() -> str:
    key = get_settings().OPENAI_API_KEY
    if not key:
        raise ProviderConfigError(
            _PROVIDER_NAME,
            "OPENAI_API_KEY is not configured. "
            "Set it in .env to enable OpenAI Whisper transcription.",
        )
    return key


def _get_client():
    try:
        from openai import OpenAI  # type: ignore
    except ImportError:
        raise ProviderConfigError(
            _PROVIDER_NAME,
            "openai package is not installed. Run: pip install openai",
        )
    return OpenAI(api_key=_get_api_key())


def _whisper_model() -> str:
    return get_settings().OPENAI_WHISPER_MODEL or "whisper-1"


class OpenAIWhisperProvider(AudioTranscriptionProvider):
    """OpenAI Whisper API transcription provider."""

    def health_check(self) -> bool:
        try:
            _get_api_key()
            return True
        except ProviderConfigError:
            return False

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        file_path = Path(request.file_path)
        if not file_path.exists():
            raise ProviderError(_PROVIDER_NAME, f"Audio file not found: {request.file_path}")

        file_size = file_path.stat().st_size
        if file_size > _MAX_FILE_SIZE_BYTES:
            raise ProviderError(
                _PROVIDER_NAME,
                f"Audio file ({file_size / 1024 / 1024:.1f} MB) exceeds the 25 MB Whisper API limit. "
                "Consider chunking the audio before transcription.",
            )

        client = _get_client()
        model_name = _whisper_model()
        start = time.monotonic()

        try:
            with open(file_path, "rb") as f:
                response = client.audio.transcriptions.create(
                    model=model_name,
                    file=f,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                    language=request.language_hint,
                    timeout=120,
                )
        except Exception as exc:
            # Distinguish rate limit (retryable) from other errors
            err_str = str(exc).lower()
            retryable = "rate" in err_str or "429" in err_str or "timeout" in err_str
            raise ProviderError(_PROVIDER_NAME, f"Whisper API call failed: {exc}", retryable=retryable)

        elapsed_ms = int((time.monotonic() - start) * 1000)

        # Parse segments
        segments = []
        raw_segments = getattr(response, "segments", None) or []
        for seg in raw_segments:
            text = getattr(seg, "text", "") or ""
            start_s = float(getattr(seg, "start", 0))
            end_s = float(getattr(seg, "end", 0))
            if text.strip():
                segments.append(
                    TranscriptionSegment(
                        text=text.strip(),
                        start_seconds=start_s,
                        end_seconds=end_s,
                        confidence=ConfidenceLevel.MEDIUM,  # Whisper API does not return per-segment confidence
                        language=getattr(seg, "language", None),
                    )
                )

        detected_language = getattr(response, "language", None)
        full_text = getattr(response, "text", "") or ""

        return TranscriptionResult(
            media_id=request.media_id,
            full_text=full_text.strip(),
            segments=segments,
            detected_language=detected_language,
            detected_languages=[detected_language] if detected_language else [],
            is_code_mixed=False,  # Whisper API does not detect code-mixing
            provider=_PROVIDER_NAME,
            model_version=model_name,
            processing_time_ms=elapsed_ms,
            warnings=[
                "Whisper API does not provide per-segment confidence scores.",
                "Code-mixed speech detection is not supported by this provider.",
            ],
        )


class OpenAITextGenerationProvider(TextGenerationProvider):
    provider_name = "openai"

    def health_check(self) -> bool:
        return bool(_get_api_key_quiet())

    def generate(self, prompt: str, timeout_seconds: int = 120) -> str:
        key = _get_api_key()
        model_name = get_settings().OPENAI_TEXT_MODEL or "gpt-4o-mini"
        try:
            from openai import OpenAI
            client = OpenAI(api_key=key)
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": "Return grounded JSON only. Do not invent facts."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
                timeout=timeout_seconds,
            )
            text = response.choices[0].message.content if response.choices else ""
            if not text:
                raise ProviderError("openai", "OpenAI returned an empty text response.")
            return str(text).strip()
        except ProviderError:
            raise
        except Exception as exc:
            message = str(exc).lower()
            retryable = "429" in message or "rate" in message or "timeout" in message or "503" in message
            raise ProviderError(
                "openai",
                safe_provider_message("openai", exc, key),
                retryable=retryable,
            ) from exc


class OpenAIVisionProvider(VisionProvider):
    provider_name = "openai"

    def health_check(self) -> bool:
        return bool(_get_api_key_quiet())

    def analyse(self, request: VisionRequest) -> List[ImageObservation]:
        key = _get_api_key()
        model_name = get_settings().OPENAI_VISION_MODEL or "gpt-4o-mini"
        observations: List[ImageObservation] = []

        prompt = (
            "Analyse the image and return ONLY valid JSON with: "
            "scene_description, detected_objects (label/confidence), "
            "activities, extracted_text (text/confidence/language), "
            "dominant_colours, estimated_setting, mood_or_tone, "
            "notable_details, spatial_relationships, overall_confidence. "
            "Describe only what is visible."
        )
        try:
            from openai import OpenAI
            client = OpenAI(api_key=key)
            for image in request.images:
                encoded = base64.b64encode(image.data).decode("ascii")
                mime = image.mime_type or "image/jpeg"
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "high"},
                                },
                            ],
                        }
                    ],
                    temperature=0.1,
                    timeout=120,
                )
                raw = response.choices[0].message.content if response.choices else ""
                if not raw:
                    raise ProviderError("openai", "OpenAI returned an empty vision response.")
                raw = raw.strip()
                if raw.startswith("```"):
                    lines = raw.splitlines()
                    raw = "\n".join(lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:])
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ProviderError("openai", "OpenAI returned malformed vision JSON.") from exc

                objects = [
                    DetectedObject(
                        label=item.get("label", ""),
                        confidence=ConfidenceLevel(item.get("confidence", "medium"))
                        if item.get("confidence") in {"high", "medium", "low"}
                        else ConfidenceLevel.MEDIUM,
                    )
                    for item in data.get("detected_objects", [])
                    if isinstance(item, dict) and item.get("label")
                ]
                texts = [
                    ExtractedText(
                        text=item.get("text", ""),
                        confidence=ConfidenceLevel(item.get("confidence", "medium"))
                        if item.get("confidence") in {"high", "medium", "low"}
                        else ConfidenceLevel.MEDIUM,
                        language=item.get("language"),
                    )
                    for item in data.get("extracted_text", [])
                    if isinstance(item, dict) and item.get("text")
                ]
                observations.append(ImageObservation(
                    media_id=image.media_id,
                    sequence_index=image.sequence_index,
                    detected_objects=objects,
                    extracted_text=texts,
                    dominant_colours=data.get("dominant_colours", []),
                    estimated_setting=data.get("estimated_setting"),
                    scene_description=data.get("scene_description"),
                    activities=data.get("activities", []),
                    mood_or_tone=data.get("mood_or_tone"),
                    notable_details=data.get("notable_details", []),
                    spatial_relationships=data.get("spatial_relationships", []),
                    confidence=ConfidenceLevel(data.get("overall_confidence", "medium"))
                    if data.get("overall_confidence") in {"high", "medium", "low"}
                    else ConfidenceLevel.MEDIUM,
                    provider="openai",
                    model_version=model_name,
                    warnings=data.get("warnings", []),
                ))
            return observations
        except ProviderError:
            raise
        except Exception as exc:
            message = str(exc).lower()
            retryable = "429" in message or "rate" in message or "timeout" in message or "503" in message
            raise ProviderError(
                "openai",
                safe_provider_message("openai", exc, key),
                retryable=retryable,
            ) from exc


def _get_api_key_quiet() -> str:
    return get_settings().OPENAI_API_KEY
