"""Unified Open-Source Provider Router.

Routes calls to either Hugging Face Hosted (API) or Local (on-device)
based on configuration (HF_EXECUTION_MODE, tokens, and hardware).
"""

from typing import List, Optional

from app.core.config import get_settings
from app.providers.base import (
    AudioTranscriptionProvider,
    AudioUnderstandingProvider,
    TextGenerationProvider,
    VideoUnderstandingProvider,
    VisionProvider,
)
from app.providers.huggingface.hosted import (
    HuggingFaceHostedAudioUnderstandingProvider,
    HuggingFaceHostedTextProvider,
    HuggingFaceHostedTranscriptionProvider,
    HuggingFaceHostedVideoProvider,
    HuggingFaceHostedVisionProvider,
)
from app.providers.huggingface.local import (
    HuggingFaceLocalAudioUnderstandingProvider,
    HuggingFaceLocalTextProvider,
    HuggingFaceLocalTranscriptionProvider,
    HuggingFaceLocalVideoProvider,
    HuggingFaceLocalVisionProvider,
)
from app.schemas.evidence import AudioObservation, ImageObservation, TranscriptionResult, VideoObservation
from app.schemas.provider_requests import (
    AudioUnderstandingRequest,
    TranscriptionRequest,
    VideoRequest,
    VisionRequest,
)


def _should_use_hosted() -> bool:
    settings = get_settings()
    mode = (settings.HF_EXECUTION_MODE or "auto").lower()
    if mode == "hosted":
        return True
    if mode == "local":
        return False
    # auto: prefer hosted if token or custom OSS endpoint is set
    return bool(settings.hf_api_token or settings.OPEN_SOURCE_BASE_URL)


class OpenSourceUnifiedVisionProvider(VisionProvider):
    provider_name = "open-source"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id
        self._hosted = HuggingFaceHostedVisionProvider(model_id=model_id)
        self._local = HuggingFaceLocalVisionProvider(model_id=model_id)

    def health_check(self) -> bool:
        return self._hosted.health_check() if _should_use_hosted() else self._local.health_check()

    def analyse(self, request: VisionRequest) -> List[ImageObservation]:
        if _should_use_hosted():
            return self._hosted.analyse(request)
        return self._local.analyse(request)


class OpenSourceUnifiedTextProvider(TextGenerationProvider):
    provider_name = "open-source"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id
        self._hosted = HuggingFaceHostedTextProvider(model_id=model_id)
        self._local = HuggingFaceLocalTextProvider(model_id=model_id)

    def health_check(self) -> bool:
        return self._hosted.health_check() if _should_use_hosted() else self._local.health_check()

    def generate(self, prompt: str, timeout_seconds: int = 120) -> str:
        if _should_use_hosted():
            return self._hosted.generate(prompt, timeout_seconds=timeout_seconds)
        return self._local.generate(prompt, timeout_seconds=timeout_seconds)


class OpenSourceUnifiedTranscriptionProvider(AudioTranscriptionProvider):
    provider_name = "open-source"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id
        self._hosted = HuggingFaceHostedTranscriptionProvider(model_id=model_id)
        self._local = HuggingFaceLocalTranscriptionProvider(model_id=model_id)

    def health_check(self) -> bool:
        return self._hosted.health_check() if _should_use_hosted() else self._local.health_check()

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        if _should_use_hosted():
            return self._hosted.transcribe(request)
        return self._local.transcribe(request)


class OpenSourceUnifiedAudioUnderstandingProvider(AudioUnderstandingProvider):
    provider_name = "open-source"

    def __init__(self, model_id: Optional[str] = None):
        self.model_id = model_id
        self._hosted = HuggingFaceHostedAudioUnderstandingProvider(model_id=model_id)
        self._local = HuggingFaceLocalAudioUnderstandingProvider()

    def health_check(self) -> bool:
        return self._hosted.health_check() if _should_use_hosted() else self._local.health_check()

    def analyse(self, request: AudioUnderstandingRequest) -> AudioObservation:
        if _should_use_hosted():
            return self._hosted.analyse(request)
        return self._local.analyse(request)


class OpenSourceUnifiedVideoProvider(VideoUnderstandingProvider):
    provider_name = "open-source"

    def __init__(self, vision_model_id: Optional[str] = None):
        self._hosted = HuggingFaceHostedVideoProvider(vision_model_id=vision_model_id)
        self._local = HuggingFaceLocalVideoProvider(vision_model_id=vision_model_id)

    def health_check(self) -> bool:
        return self._hosted.health_check() if _should_use_hosted() else self._local.health_check()

    def analyse(self, request: VideoRequest) -> VideoObservation:
        if _should_use_hosted():
            return self._hosted.analyse(request)
        return self._local.analyse(request)
