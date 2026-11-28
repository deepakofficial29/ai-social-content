"""Phase 8 provider contract tests. Ordinary tests never call paid APIs."""

import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.config import get_settings
from app.providers.base import ProviderConfigError, ProviderError
from app.providers.openai.provider import OpenAITextGenerationProvider, OpenAIVisionProvider
from app.providers.gemini.text_provider import GeminiTextGenerationProvider
from app.schemas.provider_requests import ImageInput, VisionRequest


def test_missing_gemini_text_credentials():
    settings = get_settings()
    old = settings.GEMINI_API_KEY
    settings.GEMINI_API_KEY = ""
    try:
        with pytest.raises(ProviderConfigError):
            GeminiTextGenerationProvider().generate("test")
    finally:
        settings.GEMINI_API_KEY = old


def test_missing_openai_text_credentials():
    settings = get_settings()
    old = settings.OPENAI_API_KEY
    settings.OPENAI_API_KEY = ""
    try:
        with pytest.raises(ProviderConfigError):
            OpenAITextGenerationProvider().generate("test")
    finally:
        settings.OPENAI_API_KEY = old


def test_openai_text_generation_mocked():
    settings = get_settings()
    old = settings.OPENAI_API_KEY
    settings.OPENAI_API_KEY = "test-key"
    try:
        fake_response = SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"variants":[]}'))
            ]
        )
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kwargs: fake_response)
            )
        )
        with patch("openai.OpenAI", return_value=fake_client):
            result = OpenAITextGenerationProvider().generate("test")
        assert '"variants"' in result
    finally:
        settings.OPENAI_API_KEY = old


def test_openai_vision_generation_mocked():
    settings = get_settings()
    old = settings.OPENAI_API_KEY
    settings.OPENAI_API_KEY = "test-key"
    try:
        fake_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"scene_description":"test","detected_objects":[{"label":"test object","confidence":"high"}],"extracted_text":[],"overall_confidence":"high"}'
                    )
                )
            ]
        )
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kwargs: fake_response)
            )
        )
        request = VisionRequest(images=[
            ImageInput(
                data=b"\x89PNG",
                filename="test.png",
                media_id="img-1",
                mime_type="image/png",
            )
        ])
        with patch("openai.OpenAI", return_value=fake_client):
            observations = OpenAIVisionProvider().analyse(request)
        assert observations[0].detected_objects[0].label == "test object"
        assert observations[0].provider == "openai"
    finally:
        settings.OPENAI_API_KEY = old


def test_openai_vision_malformed_json_is_sanitized():
    settings = get_settings()
    old = settings.OPENAI_API_KEY
    settings.OPENAI_API_KEY = "test-key"
    try:
        fake_response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="not json"))]
        )
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kwargs: fake_response)
            )
        )
        request = VisionRequest(images=[
            ImageInput(data=b"png", filename="test.png", media_id="img-1")
        ])
        with patch("openai.OpenAI", return_value=fake_client):
            with pytest.raises(ProviderError) as exc:
                OpenAIVisionProvider().analyse(request)
        assert "malformed" in str(exc.value).lower()
    finally:
        settings.OPENAI_API_KEY = old


@pytest.mark.skipif(
    not os.getenv("RUN_LIVE_PROVIDER_TESTS") or (
        not os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY")
    ),
    reason="Set RUN_LIVE_PROVIDER_TESTS=1 and provider credentials explicitly.",
)
def test_live_provider_gate_exists_but_is_not_run_in_ci():
    """This opt-in test validates configuration only; no paid call is made."""
    assert os.getenv("RUN_LIVE_PROVIDER_TESTS") == "1"
