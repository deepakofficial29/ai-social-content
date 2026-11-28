"""Contract tests for the google-genai-based Gemini adapters."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import get_settings
from app.providers.base import ProviderConfigError, ProviderError
from app.providers.gemini import client as gemini_client
from app.providers.gemini.provider import (
    GeminiTranscriptionProvider,
    GeminiVisionProvider,
    GeminiVideoProvider,
)
from app.providers.gemini.text_provider import GeminiTextGenerationProvider
from app.schemas.provider_requests import ImageInput, TranscriptionRequest, VideoRequest, VisionRequest
from app.schemas.evidence import MediaEvidence
from app.evidence.pipeline import build_unified_evidence


class FakeApiError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        super().__init__(message)


def _client_with_file_api(response_text: str):
    client = MagicMock()
    client.files.upload.return_value = SimpleNamespace(
        name="files/test-upload",
        state="ACTIVE",
    )
    client.models.generate_content.return_value = SimpleNamespace(text=response_text)
    return client


def test_gemini_text_generation_uses_models_generate_content(monkeypatch):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="Live SDK response")
    monkeypatch.setattr("app.providers.gemini.text_provider.get_client", lambda: client)

    result = GeminiTextGenerationProvider().generate("test prompt", timeout_seconds=17)

    assert result == "Live SDK response"
    call = client.models.generate_content.call_args
    assert call.kwargs["model"] == get_settings().GEMINI_TEXT_MODEL
    assert call.kwargs["contents"] == "test prompt"
    assert call.kwargs["config"].http_options.timeout == 17_000


def test_gemini_vision_uses_inline_google_genai_parts(monkeypatch):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text=json.dumps({
        "scene_description": "A test scene",
        "detected_objects": [{"label": "cup", "confidence": "high"}],
        "activities": [],
        "extracted_text": [],
        "dominant_colours": [],
        "notable_details": [],
        "spatial_relationships": [],
        "overall_confidence": "high",
    }))
    monkeypatch.setattr("app.providers.gemini.provider._get_client", lambda: client)

    observations = GeminiVisionProvider().analyse(VisionRequest(images=[
        ImageInput(data=b"image-bytes", filename="test.png", media_id="image-1", mime_type="image/png"),
    ]))

    assert observations[0].scene_description == "A test scene"
    assert observations[0].detected_objects[0].label == "cup"
    assert client.models.generate_content.call_args.kwargs["contents"][1].inline_data.mime_type == "image/png"


def test_gemini_transcription_uses_file_api_and_preserves_result(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-secret")
    audio_path = tmp_path / "speech.wav"
    audio_path.write_bytes(b"RIFF-test-audio")
    client = _client_with_file_api(json.dumps({
        "full_text": "A real transcript",
        "detected_language": "en",
        "detected_languages": ["en"],
        "is_code_mixed": False,
        "segments": [{
            "text": "A real transcript",
            "start_seconds": 0.0,
            "end_seconds": 1.0,
            "confidence": "high",
            "language": "en",
        }],
        "warnings": [],
    }))
    monkeypatch.setattr("app.providers.gemini.provider._get_client", lambda: client)

    result = GeminiTranscriptionProvider().transcribe(TranscriptionRequest(
        file_path=str(audio_path),
        filename=audio_path.name,
        media_id="audio-1",
    ))

    assert result.full_text == "A real transcript"
    assert result.provider == "gemini"
    assert result.execution_mode == "hosted"
    assert result.model_version == settings.GEMINI_AUDIO_MODEL
    assert client.models.generate_content.call_args.kwargs["model"] == settings.GEMINI_AUDIO_MODEL
    client.files.upload.assert_called_once()
    client.files.delete.assert_called_once_with(name="files/test-upload")


def test_gemini_video_uses_file_api_and_preserves_evidence(monkeypatch, tmp_path):
    settings = get_settings()
    video_path = tmp_path / "clip.mp4"
    video_path.write_bytes(b"test-video")
    client = _client_with_file_api(json.dumps({
        "overall_description": "A person walks through a room.",
        "key_events": ["A person enters the room."],
        "detected_activities": ["walking"],
        "scene_transitions": [],
        "has_audio": False,
        "audio_description": None,
        "overall_confidence": "high",
        "warnings": [],
    }))
    monkeypatch.setattr("app.providers.gemini.provider._get_client", lambda: client)

    result = GeminiVideoProvider().analyse(VideoRequest(
        file_path=str(video_path),
        filename=video_path.name,
        media_id="video-1",
        extension="mp4",
        has_audio=False,
        duration_seconds=1.0,
    ))

    assert result.overall_description == "A person walks through a room."
    assert result.key_events == ["A person enters the room."]
    assert result.provider == "gemini"
    assert result.execution_mode == "hosted"
    assert result.model_version == settings.GEMINI_VIDEO_MODEL
    assert client.models.generate_content.call_args.kwargs["model"] == settings.GEMINI_VIDEO_MODEL
    client.files.upload.assert_called_once()
    client.files.delete.assert_called_once_with(name="files/test-upload")


@pytest.mark.parametrize(
    ("code", "error_type", "retryable"),
    [
        (401, ProviderConfigError, False),
        (404, ProviderConfigError, False),
        (400, ProviderConfigError, False),
        (429, ProviderError, True),
        (503, ProviderError, True),
    ],
)
def test_gemini_api_errors_are_classified_without_secrets(
    monkeypatch, code, error_type, retryable
):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-secret")
    message = (
        "model is not supported for generateContent"
        if code == 400
        else "request failed with unit-test-secret"
    )
    exc = FakeApiError(code, message)

    error = gemini_client._request_error("test call", exc)

    assert isinstance(error, error_type)
    assert error.retryable is retryable
    assert "unit-test-secret" not in str(error)
    if code in {429, 503}:
        assert str(code) in error.message
        assert "request failed" in error.message


def test_gemini_retries_temporary_failures_with_bounded_backoff(monkeypatch):
    client = MagicMock()
    client.models.generate_content.side_effect = [
        FakeApiError(503, "temporary unavailable"),
        FakeApiError(503, "temporary unavailable"),
        SimpleNamespace(text="ok"),
    ]
    delays = []
    monkeypatch.setattr(gemini_client.time, "sleep", delays.append)

    response = gemini_client.generate_content(
        client,
        "gemini-3.8-flash",
        "test",
        temperature=0,
        timeout_seconds=5,
        operation="text test",
    )

    assert response.text == "ok"
    assert client.models.generate_content.call_count == 3
    assert delays == [0.5, 1.0]


def test_gemini_does_not_retry_permanent_model_errors(monkeypatch):
    client = MagicMock()
    client.models.generate_content.side_effect = FakeApiError(
        404, "configured model is unavailable"
    )
    delays = []
    monkeypatch.setattr(gemini_client.time, "sleep", delays.append)

    with pytest.raises(ProviderConfigError) as raised:
        gemini_client.generate_content(
            client,
            "unknown-model",
            "test",
            temperature=0,
            timeout_seconds=5,
            operation="text test",
        )

    assert raised.value.http_status == 404
    assert client.models.generate_content.call_count == 1
    assert delays == []


def test_gemini_does_not_retry_exhausted_daily_quota(monkeypatch):
    client = MagicMock()
    client.models.generate_content.side_effect = FakeApiError(
        429,
        "You exceeded your current quota: Generate content requests per day limit exceeded.",
    )
    delays = []
    monkeypatch.setattr(gemini_client.time, "sleep", delays.append)

    with pytest.raises(ProviderError) as raised:
        gemini_client.generate_content(
            client,
            "gemini-3.8-flash",
            "test",
            temperature=0,
            timeout_seconds=5,
            operation="text test",
        )

    assert raised.value.category == "quota_exhausted"
    assert raised.value.http_status == 429
    assert raised.value.retryable is False
    assert client.models.generate_content.call_count == 1
    assert delays == []


def test_gemini_retries_network_timeouts(monkeypatch):
    client = MagicMock()
    client.models.generate_content.side_effect = [
        TimeoutError("read timed out"),
        SimpleNamespace(text="ok"),
    ]
    delays = []
    monkeypatch.setattr(gemini_client.time, "sleep", delays.append)

    response = gemini_client.generate_content(
        client,
        "gemini-3.8-flash",
        "test",
        temperature=0,
        timeout_seconds=5,
        operation="text test",
    )

    assert response.text == "ok"
    assert client.models.generate_content.call_count == 2
    assert delays == [0.5]


def test_missing_google_genai_sdk_is_provider_configuration_error(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-secret")
    with patch.dict(sys.modules, {"google.genai": None}):
        with pytest.raises(ProviderConfigError, match="google-genai SDK"):
            gemini_client.get_client()


def test_video_understanding_failure_preserves_uploaded_media(monkeypatch, tmp_path):
    from app.services import video_understanding

    video_path = tmp_path / "stored-video.mp4"
    video_path.write_bytes(b"stored-upload")
    settings = get_settings()
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "gemini")

    def fail_analysis(_request):
        raise ProviderError("gemini", "service unavailable")

    monkeypatch.setattr(
        video_understanding,
        "get_video_provider",
        lambda _name: SimpleNamespace(analyse=fail_analysis),
    )

    evidence = video_understanding.analyse_video({
        "media_id": "video-keep",
        "storage_key": video_path.name,
        "original_filename": video_path.name,
        "metadata_json": '{"has_audio": false, "duration_seconds": 1}',
    }, "collection-keep")

    assert evidence.processing_status == "failed"
    assert video_path.exists()


def test_empty_evidence_package_is_failed_and_keeps_asset_id():
    source = MediaEvidence(
        collection_id="empty-collection",
        collection_type="video",
        asset_ids=["uploaded-asset"],
        source_has_audio=False,
        processing_status="complete",
    )

    package = build_unified_evidence(source)

    assert package.processing_status == "failed"
    assert package.quality.overall_status.value == "processing_failed"
    assert package.asset_ids == ["uploaded-asset"]
    assert source.processing_status == "failed"


def test_understanding_route_returns_structured_provider_failure(client):
    from app.providers.base import ProviderError
    from tests.conftest import make_png

    upload = client.post(
        "/api/v1/media/upload",
        files=[("files", ("test.png", make_png(), "image/png"))],
    )
    collection_id = upload.json()["data"]["collection_id"]
    failure = ProviderError(
        "gemini",
        "Gemini service error (HTTP 503): temporary unavailable",
        retryable=True,
        http_status=503,
        category="service_error",
    )

    with patch("app.services.image_understanding.get_vision_provider") as get_provider:
        get_provider.side_effect = failure
        response = client.post(f"/api/v1/understanding/{collection_id}")

    assert response.status_code == 503
    payload = response.json()
    assert payload["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"
    details = payload["error"]["details"]
    assert details["provider_failures"][0]["modality"] == "image"
    assert details["provider_failures"][0]["http_status"] == 503
    assert details["provider_failures"][0]["message"].endswith("temporary unavailable")
