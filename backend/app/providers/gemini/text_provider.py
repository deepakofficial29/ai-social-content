"""Gemini text-generation adapter using the Google Gen AI SDK."""

from app.core.config import get_settings
from app.providers.gemini.client import generate_content, get_client
from app.providers.base import (
    ProviderError,
    TextGenerationProvider,
)


class GeminiTextGenerationProvider(TextGenerationProvider):
    provider_name = "gemini"

    def health_check(self) -> bool:
        return bool(get_settings().GEMINI_API_KEY)

    def generate(self, prompt: str, timeout_seconds: int = 120) -> str:
        settings = get_settings()
        model_name = settings.GEMINI_TEXT_MODEL or "gemini-2.0-flash"
        response = generate_content(
            get_client(),
            model_name,
            prompt,
            temperature=0.7,
            timeout_seconds=timeout_seconds,
            operation="text generation",
        )
        text = getattr(response, "text", None)
        if not text:
            raise ProviderError("gemini", "Gemini returned an empty text response.")
        return str(text).strip()
