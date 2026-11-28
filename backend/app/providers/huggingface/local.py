"""Hugging Face Local open-source provider adapters.

Supports on-device inference using transformers / PyTorch when installed,
with hardware capability checks and graceful fail-closed error handling.
"""

import ctypes
import gc
import json
import platform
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
)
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

_PROVIDER_NAME = "hf-local"


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_available_memory_gb() -> Dict[str, float]:
    """Return physical and available memory metrics in GB."""
    if platform.system() == "Windows":
        try:
            ms = _MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return {
                "total_phys_gb": round(ms.ullTotalPhys / (1024**3), 2),
                "avail_phys_gb": round(ms.ullAvailPhys / (1024**3), 2),
                "memory_load_pct": float(ms.dwMemoryLoad),
            }
        except Exception as exc:
            logger.debug("Failed to read memory status via ctypes: %s", exc)
    return {"total_phys_gb": 0.0, "avail_phys_gb": 0.0, "memory_load_pct": 0.0}


MODEL_MEMORY_REQUIREMENTS_GB: Dict[str, float] = {
    "smolvlm-256m": 1.2,
    "smolvlm-500m": 1.8,
    "smolvlm-instruct": 3.5,
    "qwen2-vl-2b": 4.5,
    "qwen2.5-0.5b": 1.0,
    "qwen2.5-1.5b": 2.8,
    "llama-3.2-1b": 2.2,
    "whisper-tiny": 0.4,
    "whisper-base": 0.7,
}


def check_memory_budget(model_id: str) -> None:
    """Enforce physical memory preflight safety before loading model weights."""
    mem = get_available_memory_gb()
    avail = mem.get("avail_phys_gb", 0.0)
    total = mem.get("total_phys_gb", 0.0)
    load = mem.get("memory_load_pct", 0.0)

    # Determine baseline requirement by model family
    req = 1.5
    model_lower = model_id.lower()
    for m_key, m_val in MODEL_MEMORY_REQUIREMENTS_GB.items():
        if m_key in model_lower:
            req = m_val
            break

    # If physical memory can be checked and available RAM is below safety budget
    if total > 0.0 and avail < req:
        raise ProviderError(
            _PROVIDER_NAME,
            f"Insufficient physical RAM for local model '{model_id}'. "
            f"Required: {req:.1f} GB, Available: {avail:.2f} GB (Total: {total:.2f} GB, Load: {load:.0f}%). "
            f"Executing this model locally risks OS memory thrashing, pagefile exhaustion, or sudden termination. "
            f"Consider freeing RAM or switching to hosted execution (provider: 'hf-hosted').",
        )


def _check_local_environment(model_id: Optional[str] = None) -> None:
    """Verify that local ML libraries are available before execution."""
    try:
        import torch  # type: ignore
        import transformers  # type: ignore
    except ImportError as exc:
        raise ProviderConfigError(
            _PROVIDER_NAME,
            f"Local open-source execution requires 'torch' and 'transformers'. "
            f"Missing package: {exc.name}. Install with: pip install torch transformers, "
            f"or switch to hosted execution (provider: 'hf-hosted').",
        )
    if model_id:
        check_memory_budget(model_id)


class HuggingFaceLocalVisionProvider(VisionProvider):
    """Local vision provider using on-device VLM (e.g. SmolVLM or Qwen2-VL)."""

    provider_name = "hf-local"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or get_settings().HF_VISION_MODEL or "HuggingFaceTB/SmolVLM-Instruct"

    def health_check(self) -> bool:
        try:
            _check_local_environment()
            return True
        except ProviderConfigError:
            return False

    def analyse(self, request: VisionRequest) -> List[ImageObservation]:
        _check_local_environment(self.model_id)
        observations: List[ImageObservation] = []

        import io
        import torch  # type: ignore
        from PIL import Image  # type: ignore
        from transformers import AutoProcessor, AutoModelForVision2Seq  # type: ignore

        start_time = time.monotonic()
        device = get_settings().OPEN_SOURCE_DEVICE
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"

        try:
            processor = AutoProcessor.from_pretrained(self.model_id)
            model = AutoModelForVision2Seq.from_pretrained(
                self.model_id,
                torch_dtype=torch.float32 if device == "cpu" else torch.float16,
            ).to(device)

            prompt = (
                "Describe the visual objects, visible text, activities, and scene setting in this image in detail."
            )

            for image in request.images:
                pil_image = Image.open(io.BytesIO(image.data)).convert("RGB")
                inputs = processor(text=prompt, images=pil_image, return_tensors="pt").to(device)
                outputs = model.generate(**inputs, max_new_tokens=256)
                generated_text = processor.decode(outputs[0], skip_special_tokens=True)

                elapsed_ms = int((time.monotonic() - start_time) * 1000)

                obs = ImageObservation(
                    media_id=image.media_id,
                    sequence_index=image.sequence_index,
                    scene_description=generated_text.strip(),
                    detected_objects=[],
                    extracted_text=[],
                    confidence=ConfidenceLevel.MEDIUM,
                    provider=self.provider_name,
                    model_version=self.model_id,
                    processing_time_ms=elapsed_ms,
                    warnings=["Local execution used basic generative VLM parsing."],
                )
                observations.append(obs)

            return observations
        except Exception as exc:
            raise ProviderError(self.provider_name, f"Local VLM inference failed: {exc}")
        finally:
            if "model" in locals():
                del model
            gc.collect()


class HuggingFaceLocalTextProvider(TextGenerationProvider):
    """Local text generation provider using on-device transformer models."""

    provider_name = "hf-local"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or get_settings().HF_TEXT_MODEL or "Qwen/Qwen2.5-1.5B-Instruct"

    def health_check(self) -> bool:
        try:
            _check_local_environment()
            return True
        except ProviderConfigError:
            return False

    def generate(self, prompt: str, timeout_seconds: int = 120) -> str:
        _check_local_environment(self.model_id)

        import torch  # type: ignore
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore

        device = get_settings().OPEN_SOURCE_DEVICE
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"

        try:
            tokenizer = AutoTokenizer.from_pretrained(self.model_id)
            model = AutoModelForCausalLM.from_pretrained(
                self.model_id,
                torch_dtype=torch.float32 if device == "cpu" else torch.float16,
            ).to(device)

            messages = [
                {
                    "role": "system",
                    "content": "You are a grounded social media caption generator. Return JSON only.",
                },
                {"role": "user", "content": prompt},
            ]
            text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = tokenizer([text], return_tensors="pt").to(device)
            outputs = model.generate(**inputs, max_new_tokens=512, temperature=0.7)
            generated_ids = [
                output_ids[len(input_ids) :] for input_ids, output_ids in zip(inputs.input_ids, outputs)
            ]
            response_text = tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
            return response_text.strip()
        except Exception as exc:
            raise ProviderError(self.provider_name, f"Local text model inference failed: {exc}")
        finally:
            if "model" in locals():
                del model
            gc.collect()


class HuggingFaceLocalTranscriptionProvider(AudioTranscriptionProvider):
    """Local Whisper transcription provider using on-device models."""

    provider_name = "hf-local"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id or get_settings().HF_AUDIO_MODEL or "openai/whisper-tiny"

    def health_check(self) -> bool:
        try:
            _check_local_environment()
            return True
        except ProviderConfigError:
            return False

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        _check_local_environment(self.model_id)
        file_path = Path(request.file_path)
        if not file_path.exists():
            raise ProviderError(self.provider_name, f"Audio file not found: {request.file_path}")

        import torch  # type: ignore
        from transformers import pipeline  # type: ignore

        start_time = time.monotonic()
        device = 0 if torch.cuda.is_available() and get_settings().OPEN_SOURCE_DEVICE != "cpu" else -1

        try:
            pipe = pipeline(
                "automatic-speech-recognition",
                model=self.model_id,
                device=device,
                return_timestamps=True,
            )
            result = pipe(str(file_path))
            elapsed_ms = int((time.monotonic() - start_time) * 1000)

            full_text = result.get("text", "").strip()
            chunks = result.get("chunks", [])
            segments: List[TranscriptionSegment] = []
            for chunk in chunks:
                c_text = chunk.get("text", "").strip()
                timestamp = chunk.get("timestamp", (0.0, 0.0))
                start_s = float(timestamp[0]) if timestamp and timestamp[0] is not None else 0.0
                end_s = float(timestamp[1]) if timestamp and len(timestamp) > 1 and timestamp[1] is not None else start_s
                if c_text:
                    segments.append(
                        TranscriptionSegment(
                            text=c_text,
                            start_seconds=start_s,
                            end_seconds=end_s,
                            confidence=ConfidenceLevel.HIGH,
                        )
                    )

            return TranscriptionResult(
                media_id=request.media_id,
                full_text=full_text,
                segments=segments,
                detected_language=request.language_hint,
                detected_languages=[request.language_hint] if request.language_hint else [],
                is_code_mixed=False,
                provider=self.provider_name,
                model_version=self.model_id,
                processing_time_ms=elapsed_ms,
            )
        except Exception as exc:
            raise ProviderError(self.provider_name, f"Local Whisper transcription failed: {exc}")


class HuggingFaceLocalAudioUnderstandingProvider(AudioUnderstandingProvider):
    """Local acoustic classification provider."""

    provider_name = "hf-local"

    def health_check(self) -> bool:
        try:
            _check_local_environment()
            return True
        except ProviderConfigError:
            return False

    def analyse(self, request: AudioUnderstandingRequest) -> AudioObservation:
        _check_local_environment()
        return AudioObservation(
            media_id=request.media_id,
            has_speech=None,
            has_music=None,
            sound_events=[],
            ambient_sounds=[],
            general_summary="Local acoustic classifier placeholder.",
            provider=self.provider_name,
            model_version="local-audio-v1",
        )


class HuggingFaceLocalVideoProvider(VideoUnderstandingProvider):
    """Composite local video understanding: keyframes + local VLM."""

    provider_name = "hf-local"

    def __init__(self, vision_model_id: Optional[str] = None):
        self.vision_provider = HuggingFaceLocalVisionProvider(model_id=vision_model_id)

    def health_check(self) -> bool:
        return self.vision_provider.health_check()

    def analyse(self, request: VideoRequest) -> VideoObservation:
        from app.services.video_understanding import extract_keyframes
        from app.schemas.provider_requests import ImageInput

        start_time = time.monotonic()
        video_path = Path(request.file_path)
        if not video_path.exists():
            raise ProviderError(self.provider_name, f"Video file not found: {request.file_path}")

        keyframes = extract_keyframes(video_path, max_frames=3)
        frame_observations: List[FrameObservation] = []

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
                frame_observations.append(
                    FrameObservation(
                        timestamp_seconds=timestamp,
                        frame_index=idx,
                        observation=obs_list[0],
                    )
                )

        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        return VideoObservation(
            media_id=request.media_id,
            frame_observations=frame_observations,
            overall_description=f"Local video analysis across {len(frame_observations)} keyframes.",
            frames_analysed=len(frame_observations),
            total_duration_seconds=request.duration_seconds,
            provider=self.provider_name,
            model_version=self.vision_provider.model_id,
            processing_time_ms=elapsed_ms,
        )
