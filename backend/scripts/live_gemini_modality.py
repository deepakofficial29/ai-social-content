"""Run one genuine Gemini modality check without falling back to mocks."""

import argparse
import json
import mimetypes
import re
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.providers.base import ProviderError
from app.providers.gemini.provider import (
    GeminiAudioUnderstandingProvider,
    GeminiTranscriptionProvider,
    GeminiVideoProvider,
    GeminiVisionProvider,
)
from app.providers.gemini.text_provider import GeminiTextGenerationProvider
from app.schemas.provider_requests import (
    AudioUnderstandingRequest,
    ImageInput,
    TranscriptionRequest,
    VideoRequest,
    VisionRequest,
)


def _validate_response(modality: str, result: Any) -> tuple[bool, str]:
    if modality == "text":
        text = str(result).strip()
        return "GEMINI_LIVE_TEXT_OK" in text, text[:240]
    if modality == "image":
        observations = result
        valid = bool(observations) and any(
            observation.scene_description or observation.detected_objects
            for observation in observations
        )
        return valid, f"observations={len(observations)}"
    if modality == "audio-transcription":
        text = result.full_text.strip()
        words = re.findall(r"\b[\w']+\b", text)
        valid = len(text) >= 8 and len(words) >= 2 and any(char.isalpha() for char in text)
        return valid, json.dumps({
            "transcript": text[:240],
            "word_count": len(words),
            "segments": len(result.segments),
        })
    if modality == "audio-understanding":
        has_observation = result.has_speech is not None or result.has_music is not None
        has_detected_sounds = bool(result.ambient_sounds or result.sound_events)
        valid = bool(result.general_summary and result.general_summary.strip()) and has_observation and has_detected_sounds
        return valid, json.dumps({
            "summary": result.general_summary,
            "has_speech": result.has_speech,
            "has_music": result.has_music,
            "ambient_sounds": result.ambient_sounds,
            "sound_events": result.sound_events,
        })
    timestamp_pattern = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b|\b\d+(?:\.\d+)?\s*(?:s|sec|seconds)\b", re.IGNORECASE)
    timestamped_events = [
        event for event in result.key_events
        if timestamp_pattern.search(event)
    ]
    valid = bool(result.overall_description and result.overall_description.strip()) and bool(timestamped_events)
    if result.has_audio:
        valid = valid and bool(result.audio_description and result.audio_description.strip())
    return valid, json.dumps({
        "scene_description": result.overall_description,
        "key_events": result.key_events,
        "timestamped_key_events": len(timestamped_events),
        "has_audio": result.has_audio,
        "audio_description": result.audio_description,
    })


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "modality",
        choices=("text", "image", "audio-transcription", "audio-understanding", "video"),
    )
    parser.add_argument("--file", type=Path, help="Required for image, audio, and video checks")
    parser.add_argument(
        "--alternative",
        action="store_true",
        help="Explicitly test GEMINI_ALTERNATIVE_MODEL instead of the configured modality model",
    )
    args = parser.parse_args()

    settings = get_settings()
    model_ids = {
        "text": settings.GEMINI_TEXT_MODEL or "gemini-2.0-flash",
        "image": settings.GEMINI_VISION_MODEL,
        "audio-transcription": settings.GEMINI_AUDIO_MODEL,
        "audio-understanding": settings.GEMINI_AUDIO_MODEL,
        "video": settings.GEMINI_VIDEO_MODEL,
    }
    model_id = (
        settings.GEMINI_ALTERNATIVE_MODEL
        if args.alternative
        else model_ids[args.modality]
    )
    if args.alternative and args.modality == "text":
        settings.GEMINI_TEXT_MODEL = model_id
    elif args.alternative and args.modality == "image":
        settings.GEMINI_VISION_MODEL = model_id
    elif args.alternative and args.modality in {"audio-transcription", "audio-understanding"}:
        settings.GEMINI_AUDIO_MODEL = model_id
    elif args.alternative and args.modality == "video":
        settings.GEMINI_VIDEO_MODEL = model_id

    if settings.MOCK_AI_PROVIDERS:
        print(json.dumps({
            "modality": args.modality,
            "model_id": model_id,
            "execution_mode": "MOCK",
            "success": False,
            "error": "MOCK_AI_PROVIDERS must be false for a live test.",
        }))
        return 2
    if not settings.GEMINI_API_KEY:
        print(json.dumps({
            "modality": args.modality,
            "model_id": model_id,
            "execution_mode": "LIVE",
            "success": False,
            "error": "GEMINI_API_KEY is not configured.",
        }))
        return 2
    if args.modality != "text" and (not args.file or not args.file.is_file()):
        parser.error("--file must point to an existing media file for this modality")

    input_detail = None
    try:
        if args.modality == "text":
            provider = GeminiTextGenerationProvider()
            result = provider.generate(
                "Reply with exactly this token and nothing else: GEMINI_LIVE_TEXT_OK"
            )
        elif args.modality == "image":
            path = args.file.resolve()
            input_detail = {"name": path.name, "bytes": path.stat().st_size}
            mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
            if not mime_type.startswith("image/"):
                parser.error("--file must be an image")
            provider = GeminiVisionProvider()
            result = provider.analyse(VisionRequest(images=[
                ImageInput(
                    data=path.read_bytes(),
                    filename=path.name,
                    media_id="gemini-live-test",
                    mime_type=mime_type,
                )
            ]))
        elif args.modality == "audio-transcription":
            path = args.file.resolve()
            input_detail = {"name": path.name, "bytes": path.stat().st_size}
            provider = GeminiTranscriptionProvider()
            result = provider.transcribe(TranscriptionRequest(
                file_path=str(path),
                filename=path.name,
                media_id="gemini-live-test",
            ))
        elif args.modality == "audio-understanding":
            path = args.file.resolve()
            input_detail = {"name": path.name, "bytes": path.stat().st_size}
            provider = GeminiAudioUnderstandingProvider()
            result = provider.analyse(AudioUnderstandingRequest(
                file_path=str(path),
                filename=path.name,
                media_id="gemini-live-test",
            ))
        else:
            path = args.file.resolve()
            input_detail = {"name": path.name, "bytes": path.stat().st_size}
            provider = GeminiVideoProvider()
            from app.utils.media_utils import run_ffprobe

            probe = run_ffprobe(str(path))
            has_audio = any(
                stream.get("codec_type") == "audio"
                for stream in probe.get("streams", [])
            )
            input_detail.update({
                "duration_seconds": probe.get("format", {}).get("duration"),
                "has_audio": has_audio,
            })
            result = provider.analyse(VideoRequest(
                file_path=str(path),
                filename=path.name,
                media_id="gemini-live-test",
                extension=path.suffix.lstrip(".").lower(),
                has_audio=has_audio,
            ))
    except ProviderError as exc:
        print(json.dumps({
            "modality": args.modality,
            "model_id": model_id,
            "input_file": input_detail,
            "http_status": exc.http_status,
            "execution_mode": "LIVE",
            "success": False,
            "category": exc.category,
            "retryable": exc.retryable,
            "error": exc.message,
        }))
        return 1
    except OSError as exc:
        print(json.dumps({
            "modality": args.modality,
            "model_id": model_id,
            "input_file": input_detail,
            "execution_mode": "LIVE",
            "success": False,
            "error": f"Unable to read media file: {exc}",
        }))
        return 2

    valid, summary = _validate_response(args.modality, result)
    print(json.dumps({
        "modality": args.modality,
        "model_id": model_id,
        "input_file": input_detail,
        "http_status": 200,
        "execution_mode": "LIVE",
        "success": valid,
        "validated_output": summary if valid else None,
        "error": None if valid else "The model returned no validated output for this modality.",
    }))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
