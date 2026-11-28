"""Provider package — registers all available providers on import."""

from app.providers.registry import (
    register_audio_understanding_provider,
    register_transcription_provider,
    register_text_generation_provider,
    register_video_provider,
    register_vision_provider,
)


def _register_all() -> None:
    """Register all built-in providers.  Called once at application startup."""
    from app.core.config import get_settings
    from app.providers.mock.provider import (
        MockAudioUnderstandingProvider,
        MockTextGenerationProvider,
        MockTranscriptionProvider,
        MockVideoProvider,
        MockVisionProvider,
    )
    register_vision_provider("mock", MockVisionProvider)
    register_video_provider("mock", MockVideoProvider)
    register_transcription_provider("mock", MockTranscriptionProvider)
    register_audio_understanding_provider("mock", MockAudioUnderstandingProvider)
    register_text_generation_provider("mock", MockTextGenerationProvider)

    if get_settings().MOCK_AI_PROVIDERS:
        from app.providers.mock.provider import (
            MockAudioUnderstandingProvider,
            MockTextGenerationProvider,
            MockTranscriptionProvider,
            MockVideoProvider,
            MockVisionProvider,
        )
        register_vision_provider("gemini", MockVisionProvider)
        register_vision_provider("gemini-flash", MockVisionProvider)
        register_video_provider("gemini", MockVideoProvider)
        register_video_provider("gemini-flash", MockVideoProvider)
        register_transcription_provider("gemini", MockTranscriptionProvider)
        register_transcription_provider("openai-whisper", MockTranscriptionProvider)
        register_audio_understanding_provider("gemini", MockAudioUnderstandingProvider)
        register_audio_understanding_provider("gemini-flash", MockAudioUnderstandingProvider)
        register_text_generation_provider("gemini", MockTextGenerationProvider)
        register_text_generation_provider("gemini-flash", MockTextGenerationProvider)
        register_vision_provider("openai", MockVisionProvider)
        register_vision_provider("openai-vision", MockVisionProvider)
        register_text_generation_provider("openai", MockTextGenerationProvider)

        # Open-source mocks
        for oss_name in ("hf-hosted", "hf-local", "open-source", "huggingface"):
            register_vision_provider(oss_name, MockVisionProvider)
            register_video_provider(oss_name, MockVideoProvider)
            register_transcription_provider(oss_name, MockTranscriptionProvider)
            register_audio_understanding_provider(oss_name, MockAudioUnderstandingProvider)
            register_text_generation_provider(oss_name, MockTextGenerationProvider)
        return
    from app.providers.openai.provider import (
        OpenAITextGenerationProvider,
        OpenAIVisionProvider,
        OpenAIWhisperProvider,
    )
    register_vision_provider("openai", OpenAIVisionProvider)
    register_vision_provider("openai-vision", OpenAIVisionProvider)
    register_text_generation_provider("openai", OpenAITextGenerationProvider)
    from app.providers.gemini.provider import (
        GeminiAudioUnderstandingProvider,
        GeminiTranscriptionProvider,
        GeminiVideoProvider,
        GeminiVisionProvider,
    )
    from app.providers.gemini.text_provider import GeminiTextGenerationProvider

    register_vision_provider("gemini", GeminiVisionProvider)
    register_vision_provider("gemini-flash", GeminiVisionProvider)

    register_video_provider("gemini", GeminiVideoProvider)
    register_video_provider("gemini-flash", GeminiVideoProvider)

    register_transcription_provider("gemini", GeminiTranscriptionProvider)
    register_transcription_provider("openai-whisper", OpenAIWhisperProvider)

    register_audio_understanding_provider("gemini", GeminiAudioUnderstandingProvider)
    register_audio_understanding_provider("gemini-flash", GeminiAudioUnderstandingProvider)
    register_text_generation_provider("gemini", GeminiTextGenerationProvider)
    register_text_generation_provider("gemini-flash", GeminiTextGenerationProvider)

    # -----------------------------------------------------------------------
    # Open-Source & Hugging Face providers (Phase 11)
    # -----------------------------------------------------------------------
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

    # Hosted
    register_vision_provider("hf-hosted", HuggingFaceHostedVisionProvider)
    register_video_provider("hf-hosted", HuggingFaceHostedVideoProvider)
    register_transcription_provider("hf-hosted", HuggingFaceHostedTranscriptionProvider)
    register_audio_understanding_provider("hf-hosted", HuggingFaceHostedAudioUnderstandingProvider)
    register_text_generation_provider("hf-hosted", HuggingFaceHostedTextProvider)

    # Local
    register_vision_provider("hf-local", HuggingFaceLocalVisionProvider)
    register_video_provider("hf-local", HuggingFaceLocalVideoProvider)
    register_transcription_provider("hf-local", HuggingFaceLocalTranscriptionProvider)
    register_audio_understanding_provider("hf-local", HuggingFaceLocalAudioUnderstandingProvider)
    register_text_generation_provider("hf-local", HuggingFaceLocalTextProvider)

    # Unified Router (open-source / huggingface)
    for oss_name in ("open-source", "huggingface"):
        register_vision_provider(oss_name, OpenSourceUnifiedVisionProvider)
        register_video_provider(oss_name, OpenSourceUnifiedVideoProvider)
        register_transcription_provider(oss_name, OpenSourceUnifiedTranscriptionProvider)
        register_audio_understanding_provider(oss_name, OpenSourceUnifiedAudioUnderstandingProvider)
        register_text_generation_provider(oss_name, OpenSourceUnifiedTextProvider)


_register_all()
