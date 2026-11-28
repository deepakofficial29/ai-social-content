"""Hugging Face & Open-Source Provider Package."""

from app.providers.huggingface.client import HuggingFaceClient, get_hf_token, require_hf_token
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
from app.providers.huggingface.router import (
    OpenSourceUnifiedAudioUnderstandingProvider,
    OpenSourceUnifiedTextProvider,
    OpenSourceUnifiedTranscriptionProvider,
    OpenSourceUnifiedVideoProvider,
    OpenSourceUnifiedVisionProvider,
)

__all__ = [
    "HuggingFaceClient",
    "get_hf_token",
    "require_hf_token",
    "HuggingFaceHostedVisionProvider",
    "HuggingFaceHostedTextProvider",
    "HuggingFaceHostedTranscriptionProvider",
    "HuggingFaceHostedAudioUnderstandingProvider",
    "HuggingFaceHostedVideoProvider",
    "HuggingFaceLocalVisionProvider",
    "HuggingFaceLocalTextProvider",
    "HuggingFaceLocalTranscriptionProvider",
    "HuggingFaceLocalAudioUnderstandingProvider",
    "HuggingFaceLocalVideoProvider",
    "OpenSourceUnifiedVisionProvider",
    "OpenSourceUnifiedTextProvider",
    "OpenSourceUnifiedTranscriptionProvider",
    "OpenSourceUnifiedAudioUnderstandingProvider",
    "OpenSourceUnifiedVideoProvider",
]
