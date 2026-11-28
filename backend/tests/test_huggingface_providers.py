"""Unit and integration tests for Hugging Face and Open-Source providers (Phase 11)."""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import get_settings
from app.providers.base import ProviderConfigError, ProviderError
from app.providers.huggingface.client import HuggingFaceClient, require_hf_token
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
    _check_local_environment,
    check_memory_budget,
)
from app.providers.huggingface.router import (
    OpenSourceUnifiedTextProvider,
    OpenSourceUnifiedVisionProvider,
)
from app.providers.registry import (
    get_audio_understanding_provider,
    get_text_generation_provider,
    get_transcription_provider,
    get_video_provider,
    get_vision_provider,
)
from app.schemas.evidence import ConfidenceLevel
from app.schemas.provider_requests import (
    AudioUnderstandingRequest,
    ImageInput,
    TranscriptionRequest,
    VideoRequest,
    VisionRequest,
)


class TestProviderRegistration:
    def test_providers_are_registered(self):
        for name in ("hf-hosted", "hf-local", "open-source", "huggingface"):
            assert get_vision_provider(name) is not None
            assert get_video_provider(name) is not None
            assert get_transcription_provider(name) is not None
            assert get_audio_understanding_provider(name) is not None
            assert get_text_generation_provider(name) is not None


class TestHuggingFaceClient:
    def test_require_hf_token_raises_when_missing(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "HUGGINGFACE_API_KEY", "")
        monkeypatch.setattr(get_settings(), "HF_TOKEN", "")
        with pytest.raises(ProviderConfigError) as exc_info:
            require_hf_token("hf-hosted")
        assert "Hugging Face token is not configured" in str(exc_info.value)

    def test_client_headers_contain_token(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "HUGGINGFACE_API_KEY", "hf_test_secret_token")
        client = HuggingFaceClient()
        headers = client._get_headers()
        assert headers["Authorization"] == "Bearer hf_test_secret_token"
        assert "MultimodalCaptionGenerator" in headers["User-Agent"]

    def test_chat_completion_with_custom_oss_base_url(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "OPEN_SOURCE_BASE_URL", "http://localhost:11434/v1")
        client = HuggingFaceClient()

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": '{"variants": [{"caption_text": "Grounded caption"}]}'}}]
        }

        with patch("httpx.Client.post", return_value=mock_resp) as mock_post:
            result = client.post_chat_completion(
                model_id="qwen2.5:1.5b",
                messages=[{"role": "user", "content": "generate"}],
            )
            assert "Grounded caption" in result
            mock_post.assert_called_once()


class TestHuggingFaceHostedProviders:
    @pytest.fixture(autouse=True)
    def set_test_token(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "HUGGINGFACE_API_KEY", "hf_test_token_123")

    def test_hosted_text_generation(self):
        provider = HuggingFaceHostedTextProvider(model_id="Qwen/Qwen2.5-1.5B-Instruct")
        fake_response = json.dumps({
            "variants": [
                {
                    "approach": "direct and concise",
                    "caption_text": "Sunny morning coffee cup on a wooden table.",
                    "hashtags": ["#coffee", "#morning"],
                    "cta": None,
                    "evidence_ids": ["ev_1"],
                }
            ]
        })

        with patch.object(HuggingFaceClient, "post_chat_completion", return_value=fake_response):
            output = provider.generate("Prompt requesting captions")
            assert "Sunny morning coffee cup" in output
            data = json.loads(output)
            assert len(data["variants"]) == 1

    def test_hosted_vision_analysis(self):
        provider = HuggingFaceHostedVisionProvider(model_id="Qwen/Qwen2-VL-2B-Instruct")
        fake_vision_json = json.dumps({
            "scene_description": "A golden retriever sitting in a green park",
            "detected_objects": [{"label": "dog", "confidence": "high"}, {"label": "grass", "confidence": "high"}],
            "activities": ["sitting"],
            "extracted_text": [],
            "dominant_colours": ["golden", "green"],
            "estimated_setting": "outdoor",
            "mood_or_tone": "peaceful",
            "notable_details": ["wearing a blue collar"],
            "spatial_relationships": ["dog is on the grass"],
            "overall_confidence": "high",
        })

        with patch.object(HuggingFaceClient, "post_chat_completion", return_value=fake_vision_json):
            req = VisionRequest(
                images=[
                    ImageInput(
                        data=b"\xFF\xD8\xFF\xE0fakejpegdata",
                        filename="dog.jpg",
                        media_id="img_001",
                        sequence_index=0,
                        mime_type="image/jpeg",
                    )
                ]
            )
            obs_list = provider.analyse(req)
            assert len(obs_list) == 1
            obs = obs_list[0]
            assert obs.media_id == "img_001"
            assert len(obs.detected_objects) == 2
            assert obs.detected_objects[0].label == "dog"
            assert obs.detected_objects[0].confidence == ConfidenceLevel.HIGH
            assert obs.estimated_setting == "outdoor"
            assert obs.provider == "hf-hosted"

    def test_hosted_transcription(self, tmp_path):
        dummy_audio = tmp_path / "audio.wav"
        dummy_audio.write_bytes(b"RIFFdummydata")

        provider = HuggingFaceHostedTranscriptionProvider(model_id="openai/whisper-large-v3-turbo")
        fake_api_res = {
            "text": "Welcome to our podcast episode today.",
            "chunks": [
                {"text": "Welcome to our podcast", "timestamp": [0.0, 2.5]},
                {"text": "episode today.", "timestamp": [2.5, 4.0]},
            ],
        }

        with patch.object(HuggingFaceClient, "post_model", return_value=fake_api_res):
            req = TranscriptionRequest(
                file_path=str(dummy_audio),
                filename="audio.wav",
                media_id="aud_001",
            )
            res = provider.transcribe(req)
            assert res.media_id == "aud_001"
            assert res.full_text == "Welcome to our podcast episode today."
            assert len(res.segments) == 2
            assert res.segments[0].start_seconds == 0.0
            assert res.segments[0].end_seconds == 2.5

    def test_hosted_audio_understanding(self, tmp_path):
        dummy_audio = tmp_path / "sound.wav"
        dummy_audio.write_bytes(b"RIFFdummydata")

        provider = HuggingFaceHostedAudioUnderstandingProvider()
        fake_labels = [
            {"label": "Speech", "score": 0.88},
            {"label": "Acoustic guitar", "score": 0.65},
        ]

        with patch.object(HuggingFaceClient, "post_model", return_value=fake_labels):
            req = AudioUnderstandingRequest(
                file_path=str(dummy_audio),
                filename="sound.wav",
                media_id="aud_002",
            )
            obs = provider.analyse(req)
            assert obs.has_speech is True
            assert obs.has_music is True
            assert "Speech" in obs.sound_events


class TestHuggingFaceLocalProviders:
    def test_local_environment_check_fails_when_packages_missing(self, monkeypatch):
        # Emulate missing transformers/torch
        with patch.dict("sys.modules", {"transformers": None, "torch": None}):
            with pytest.raises(ProviderConfigError) as exc_info:
                _check_local_environment()
            assert "Local open-source execution requires 'torch' and 'transformers'" in str(exc_info.value)

    def test_local_health_check_returns_false_when_packages_missing(self):
        with patch.dict("sys.modules", {"transformers": None, "torch": None}):
            provider = HuggingFaceLocalVisionProvider()
            assert provider.health_check() is False

    def test_memory_budget_check_fails_when_ram_insufficient(self):
        fake_mem = {"total_phys_gb": 5.83, "avail_phys_gb": 0.45, "memory_load_pct": 92.0}
        with patch("app.providers.huggingface.local.get_available_memory_gb", return_value=fake_mem):
            with pytest.raises(ProviderError) as exc_info:
                check_memory_budget("HuggingFaceTB/SmolVLM-256M-Instruct")
            assert "Insufficient physical RAM for local model" in str(exc_info.value)
            assert "Available: 0.45 GB" in str(exc_info.value)

    def test_memory_budget_check_passes_when_ram_adequate(self):
        fake_mem = {"total_phys_gb": 16.0, "avail_phys_gb": 8.0, "memory_load_pct": 50.0}
        with patch("app.providers.huggingface.local.get_available_memory_gb", return_value=fake_mem):
            check_memory_budget("HuggingFaceTB/SmolVLM-256M-Instruct")


class TestUnifiedRouter:
    def test_router_delegates_to_hosted_when_configured(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "HF_EXECUTION_MODE", "hosted")
        monkeypatch.setattr(get_settings(), "HUGGINGFACE_API_KEY", "hf_test_token")

        router_text = OpenSourceUnifiedTextProvider()
        with patch.object(HuggingFaceHostedTextProvider, "generate", return_value='{"variants": []}') as mock_gen:
            router_text.generate("Test prompt")
            mock_gen.assert_called_once()
