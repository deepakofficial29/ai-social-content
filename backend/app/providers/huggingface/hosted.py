"""Hugging Face Hosted open-source provider adapters.

Implements:
- HuggingFaceHostedVisionProvider (Qwen2-VL / SmolVLM / Llama-3.2-Vision)
- HuggingFaceHostedTextProvider (Qwen2.5-Instruct / Llama-3.2-Instruct)
- HuggingFaceHostedTranscriptionProvider (Whisper models)
- HuggingFaceHostedAudioUnderstandingProvider
- HuggingFaceHostedVideoProvider (Composite keyframe + Whisper)
"""

import base64
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import (
    AudioTranscriptionProvider,
    AudioUnderstandingProvider,
    ProviderConfigError,
    ProviderError,
    TextGenerationProvider,
    VideoUnderstandingProvider,
    VisionProvider,
    safe_provider_message,
)
from app.providers.huggingface.client import HuggingFaceClient, get_hf_token, require_hf_token
from app.schemas.evidence import (
    AudioObservation,
    ConfidenceLevel,
    DetectedObject,
    ExtractedText,
    FrameObservation,
    ImageObservation,
    TranscriptionResult,
    TranscriptionSegment,
    VideoObservation,
)
from app.schemas.provider_requests import (
    AudioUnderstandingRequest,
    TranscriptionRequest,
    VideoRequest,
    VisionRequest,
)

logger = get_logger(__name__)

_PROVIDER_NAME = "hf-hosted"


def _clean_json_markdown(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:])
    return cleaned.strip()


class HuggingFaceHostedVisionProvider(VisionProvider):
    """Vision provider using hosted open-weight VLM models (e.g. Qwen2-VL)."""

    provider_name = "hf-hosted"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or get_settings().HF_VISION_MODEL or "Qwen/Qwen2-VL-2B-Instruct"
        self.client = HuggingFaceClient()

    def health_check(self) -> bool:
        return bool(get_hf_token() or get_settings().OPEN_SOURCE_BASE_URL)

    def analyse(self, request: VisionRequest) -> List[ImageObservation]:
        require_hf_token("hf-hosted")
        observations: List[ImageObservation] = []

        system_prompt = (
            "You are an expert multimodal visual analysis model. "
            "Analyse the provided image and return ONLY a valid JSON object with the following schema: "
            "{\n"
            '  "scene_description": string,\n'
            '  "detected_objects": [{"label": string, "confidence": "high"|"medium"|"low"}],\n'
            '  "activities": [string],\n'
            '  "extracted_text": [{"text": string, "confidence": "high"|"medium"|"low", "language": string}],\n'
            '  "dominant_colours": [string],\n'
            '  "estimated_setting": "indoor"|"outdoor"|"studio",\n'
            '  "mood_or_tone": string,\n'
            '  "notable_details": [string],\n'
            '  "spatial_relationships": [string],\n'
            '  "overall_confidence": "high"|"medium"|"low"\n'
            "}\n"
            "Strict rules: Only report facts directly observable in the image. Do not invent objects, text, or brands."
        )

        for image in request.images:
            start_time = time.monotonic()
            encoded = base64.b64encode(image.data).decode("ascii")
            mime = image.mime_type or "image/jpeg"

            messages = [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Describe all observable visual elements in this image as JSON."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{encoded}"},
                        },
                    ],
                },
            ]

            raw_text = self.client.post_chat_completion(
                model_id=self.model_id,
                messages=messages,
                max_tokens=1200,
                temperature=0.1,
            )

            if not raw_text:
                raise ProviderError(self.provider_name, f"Hosted VLM '{self.model_id}' returned an empty response.")

            cleaned = _clean_json_markdown(raw_text)
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                # If model returned text without valid JSON, synthesize basic observation from text
                logger.warning("VLM '%s' did not return strict JSON: %s", self.model_id, exc)
                data = {
                    "scene_description": raw_text[:300].strip(),
                    "detected_objects": [],
                    "activities": [],
                    "extracted_text": [],
                    "dominant_colours": [],
                    "estimated_setting": None,
                    "mood_or_tone": None,
                    "notable_details": [],
                    "spatial_relationships": [],
                    "overall_confidence": "medium",
                }

            elapsed_ms = int((time.monotonic() - start_time) * 1000)

            detected_objects = [
                DetectedObject(
                    label=str(item.get("label", "")).strip(),
                    confidence=ConfidenceLevel(item.get("confidence", "medium"))
                    if item.get("confidence") in {"high", "medium", "low"}
                    else ConfidenceLevel.MEDIUM,
                )
                for item in data.get("detected_objects", [])
                if isinstance(item, dict) and item.get("label")
            ]

            extracted_text = [
                ExtractedText(
                    text=str(item.get("text", "")).strip(),
                    confidence=ConfidenceLevel(item.get("confidence", "medium"))
                    if item.get("confidence") in {"high", "medium", "low"}
                    else ConfidenceLevel.MEDIUM,
                    language=item.get("language"),
                )
                for item in data.get("extracted_text", [])
                if isinstance(item, dict) and item.get("text")
            ]

            conf_str = data.get("overall_confidence", "medium")
            confidence = ConfidenceLevel(conf_str) if conf_str in {"high", "medium", "low"} else ConfidenceLevel.MEDIUM

            obs = ImageObservation(
                media_id=image.media_id,
                sequence_index=image.sequence_index,
                detected_objects=detected_objects,
                extracted_text=extracted_text,
                dominant_colours=list(data.get("dominant_colours") or []),
                estimated_setting=data.get("estimated_setting"),
                scene_description=data.get("scene_description"),
                activities=list(data.get("activities") or []),
                mood_or_tone=data.get("mood_or_tone"),
                notable_details=list(data.get("notable_details") or []),
                spatial_relationships=list(data.get("spatial_relationships") or []),
                confidence=confidence,
                provider=self.provider_name,
                model_version=self.model_id,
                processing_time_ms=elapsed_ms,
            )
            observations.append(obs)

        return observations


class HuggingFaceHostedTextProvider(TextGenerationProvider):
    """Text generation provider using hosted open-weight models (e.g. Qwen2.5-Instruct)."""

    provider_name = "hf-hosted"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or get_settings().HF_TEXT_MODEL or "Qwen/Qwen2.5-1.5B-Instruct"
        self.client = HuggingFaceClient()

    def health_check(self) -> bool:
        return bool(get_hf_token() or get_settings().OPEN_SOURCE_BASE_URL)

    def generate(self, prompt: str, timeout_seconds: int = 120) -> str:
        require_hf_token("hf-hosted")
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a strict, grounded AI assistant for social media caption generation. "
                    "You MUST output valid JSON only, without any markdown formatting, preamble, or commentary. "
                    "Never invent unobserved facts or claims not supported by the provided evidence."
                ),
            },
            {"role": "user", "content": prompt},
        ]
        self.client.timeout = timeout_seconds
        raw = self.client.post_chat_completion(
            model_id=self.model_id,
            messages=messages,
            max_tokens=1500,
            temperature=0.7,
        )
        if not raw:
            raise ProviderError(self.provider_name, f"Hosted text model '{self.model_id}' returned an empty response.")
        return _clean_json_markdown(raw)


class HuggingFaceHostedTranscriptionProvider(AudioTranscriptionProvider):
    """Speech transcription provider using hosted Whisper endpoints."""

    provider_name = "hf-hosted"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or "openai/whisper-large-v3-turbo"
        self.client = HuggingFaceClient()

    def health_check(self) -> bool:
        return bool(get_hf_token() or get_settings().OPEN_SOURCE_BASE_URL)

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        require_hf_token("hf-hosted")
        file_path = Path(request.file_path)
        if not file_path.exists():
            raise ProviderError(self.provider_name, f"Audio file not found: {request.file_path}")

        start_time = time.monotonic()
        data = file_path.read_bytes()

        # Send raw audio binary to Hugging Face automatic-speech-recognition endpoint
        res = self.client.post_model(
            model_id=self.model_id,
            data=data,
            content_type="audio/flac" if file_path.suffix.lower() == ".flac" else "audio/wav",
        )

        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        full_text = ""
        segments: List[TranscriptionSegment] = []
        if isinstance(res, dict):
            full_text = res.get("text", "") or ""
            raw_chunks = res.get("chunks", [])
            for chunk in raw_chunks:
                text = chunk.get("text", "").strip()
                timestamp = chunk.get("timestamp", [0.0, 0.0])
                start_s = float(timestamp[0]) if timestamp and timestamp[0] is not None else 0.0
                end_s = float(timestamp[1]) if timestamp and len(timestamp) > 1 and timestamp[1] is not None else start_s
                if text:
                    segments.append(
                        TranscriptionSegment(
                            text=text,
                            start_seconds=start_s,
                            end_seconds=end_s,
                            confidence=ConfidenceLevel.HIGH,
                        )
                    )
        elif isinstance(res, list) and len(res) > 0 and isinstance(res[0], dict):
            full_text = res[0].get("text", "") or ""

        return TranscriptionResult(
            media_id=request.media_id,
            full_text=full_text.strip(),
            segments=segments,
            detected_language=request.language_hint,
            detected_languages=[request.language_hint] if request.language_hint else [],
            is_code_mixed=False,
            provider=self.provider_name,
            model_version=self.model_id,
            processing_time_ms=elapsed_ms,
        )


class HuggingFaceHostedAudioUnderstandingProvider(AudioUnderstandingProvider):
    """Acoustic and audio classification provider."""

    provider_name = "hf-hosted"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or "MIT/ast-finetuned-audioset-10-10-0.4593"
        self.client = HuggingFaceClient()

    def health_check(self) -> bool:
        return bool(get_hf_token() or get_settings().OPEN_SOURCE_BASE_URL)

    def analyse(self, request: AudioUnderstandingRequest) -> AudioObservation:
        require_hf_token("hf-hosted")
        file_path = Path(request.file_path)
        if not file_path.exists():
            raise ProviderError(self.provider_name, f"Audio file not found: {request.file_path}")

        start_time = time.monotonic()
        data = file_path.read_bytes()

        sound_events: List[str] = []
        try:
            res = self.client.post_model(
                model_id=self.model_id,
                data=data,
                content_type="audio/wav",
            )
            if isinstance(res, list):
                sound_events = [
                    item.get("label", "")
                    for item in res
                    if isinstance(item, dict) and item.get("score", 0.0) > 0.15 and item.get("label")
                ][:8]
        except Exception as exc:
            logger.warning("Audio classification model failed: %s", exc)

        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        has_speech = any("speech" in s.lower() or "singing" in s.lower() or "voice" in s.lower() for s in sound_events)
        has_music = any(
            "music" in s.lower() or "instrument" in s.lower() or "guitar" in s.lower()
            or "piano" in s.lower() or "song" in s.lower() or "melody" in s.lower()
            for s in sound_events
        )

        return AudioObservation(
            media_id=request.media_id,
            has_speech=has_speech if sound_events else None,
            has_music=has_music if sound_events else None,
            sound_events=sound_events,
            ambient_sounds=[s for s in sound_events if not ("speech" in s.lower() or "music" in s.lower())],
            general_summary=", ".join(sound_events) if sound_events else "Audio processed without detected prominent events.",
            provider=self.provider_name,
            model_version=self.model_id,
            processing_time_ms=elapsed_ms,
        )


class HuggingFaceHostedVideoProvider(VideoUnderstandingProvider):
    """Composite video understanding provider: keyframe extraction + VLM + Whisper."""

    provider_name = "hf-hosted"

    def __init__(self, vision_model_id: Optional[str] = None):
        self.vision_provider = HuggingFaceHostedVisionProvider(model_id=vision_model_id)

    def health_check(self) -> bool:
        return self.vision_provider.health_check()

    def analyse(self, request: VideoRequest) -> VideoObservation:
        require_hf_token("hf-hosted")
        from app.services.video_understanding import extract_keyframes
        from app.schemas.provider_requests import ImageInput

        start_time = time.monotonic()
        video_path = Path(request.file_path)
        if not video_path.exists():
            raise ProviderError(self.provider_name, f"Video file not found: {request.file_path}")

        keyframes = extract_keyframes(video_path, max_frames=5)
        frame_observations: List[FrameObservation] = []

        all_objects = set()
        all_activities = set()

        for idx, (timestamp, frame_bytes) in enumerate(keyframes):
            img_req = VisionRequest(
                images=[
                    ImageInput(
                        data=frame_bytes,
                        filename=f"frame_{idx:03d}.jpg",
                        media_id=f"{request.media_id}_frame_{idx}",
                        sequence_index=idx,
                        mime_type="image/jpeg",
                    )
                ]
            )
            obs_list = self.vision_provider.analyse(img_req)
            if obs_list:
                obs = obs_list[0]
                frame_observations.append(
                    FrameObservation(
                        timestamp_seconds=timestamp,
                        frame_index=idx,
                        observation=obs,
                    )
                )
                for obj in obs.detected_objects:
                    all_objects.add(obj.label)
                for act in obs.activities:
                    all_activities.add(act)

        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        description = (
            f"Video analyzed across {len(frame_observations)} keyframes. "
            f"Observed subjects: {', '.join(sorted(all_objects)) if all_objects else 'various subjects'}. "
            f"Activities: {', '.join(sorted(all_activities)) if all_activities else 'unspecified'}."
        )

        return VideoObservation(
            media_id=request.media_id,
            frame_observations=frame_observations,
            overall_description=description,
            key_events=list(all_activities),
            detected_activities=list(all_activities),
            has_audio=request.has_audio,
            frames_analysed=len(frame_observations),
            total_duration_seconds=request.duration_seconds,
            provider=self.provider_name,
            model_version=self.vision_provider.model_id,
            processing_time_ms=elapsed_ms,
        )
