"""Phase 11 Hybrid Open-Source Model Integration & Benchmark Tests."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.core.config import get_settings
from app.database import repository as repo
from app.evaluation.real_runner import (
    compare_evaluation_runs,
    execute_one_sample,
    execute_real_sample,
    get_provider_modality_support,
    run_real_evaluation,
)
from app.schemas.evaluation import EvaluationConfig, EvaluationSample, EvaluationSource
from tests.conftest import TestingSessionLocal, make_jpeg


@pytest.fixture
def real_img(tmp_path) -> Path:
    img = tmp_path / "bench_sample.jpg"
    img.write_bytes(make_jpeg())
    return img


@pytest.fixture
def open_source_dataset(tmp_path, real_img) -> Path:
    data = [
        {
            "sample_id": "OSS_REAL_001",
            "media_type": "image",
            "media_reference": "fixtures/bench_sample.jpg",
            "fixture_path": str(real_img),
            "license": "CC-BY-4.0",
            "source": "external",
            "observable_facts": ["A geometric pattern is visible."],
            "expected_objective": "brand_awareness",
            "expected_audience": "general",
        }
    ]
    p = tmp_path / "oss_dataset.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_open_source_modality_support():
    for provider in ("hf-hosted", "hf-local", "open-source", "huggingface"):
        for modality in ("image", "carousel", "video", "audio"):
            supported, msg = get_provider_modality_support(provider, modality)
            assert supported is True, f"{provider} should support {modality}: {msg}"


def test_live_open_source_fails_closed_without_token(real_img, monkeypatch):
    monkeypatch.setattr(get_settings(), "HUGGINGFACE_API_KEY", "")
    monkeypatch.setattr(get_settings(), "HF_TOKEN", "")
    monkeypatch.setattr(get_settings(), "OPEN_SOURCE_BASE_URL", "")

    sample = EvaluationSample(
        sample_id="OSS_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(real_img),
        license="CC0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A geometric pattern is visible."],
    )
    config = EvaluationConfig(
        provider="hf-hosted",
        model_id="Qwen/Qwen2-VL-2B-Instruct",
        live=True,
    )

    with TestingSessionLocal() as db:
        res = execute_real_sample(db, sample, config, real_img)
        assert res.status == "failed"
        assert "Live Hugging Face hosted evaluation requires" in res.error


def test_execute_real_sample_with_hf_hosted_mock(real_img):
    sample = EvaluationSample(
        sample_id="OSS_MOCK_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(real_img),
        license="CC0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A geometric pattern is visible."],
    )
    config = EvaluationConfig(
        provider="hf-hosted",
        model_id="Qwen/Qwen2.5-1.5B-Instruct",
        live=False,  # mock execution
    )

    with TestingSessionLocal() as db:
        res = execute_real_sample(db, sample, config, real_img)
        assert res.status in {"complete", "completed"}
        assert res.provider == "hf-hosted"
        assert res.execution_mode == "mock"
        assert res.actual_provider == "mock"
        assert len(res.generated_variants) > 0
        assert res.metrics.grounding_rate >= 0.0


def test_execute_one_sample_cli_pipeline(open_source_dataset):
    config = EvaluationConfig(
        provider="open-source",
        model_id="Qwen/Qwen2.5-1.5B-Instruct",
        live=False,
    )
    with TestingSessionLocal() as db:
        run = execute_one_sample(db, "OSS_REAL_001", config, dataset_path=open_source_dataset)
        assert run.run_id is not None
        assert run.provider == "open-source"
        assert run.execution_mode == "mock"
        assert run.result_type == "mock"
        assert len(run.sample_results) == 1
        assert run.sample_results[0].sample_id == "OSS_REAL_001"


def test_compare_open_source_and_mock_runs(open_source_dataset):
    config_mock = EvaluationConfig(provider="mock", model_id="mock-v1", live=False)
    config_oss = EvaluationConfig(provider="hf-hosted", model_id="Qwen/Qwen2.5-1.5B-Instruct", live=False)

    with TestingSessionLocal() as db:
        run1 = execute_one_sample(db, "OSS_REAL_001", config_mock, dataset_path=open_source_dataset)
        run2 = execute_one_sample(db, "OSS_REAL_001", config_oss, dataset_path=open_source_dataset)

        comparison = compare_evaluation_runs(db, [run1.run_id, run2.run_id])
        assert comparison.result_type == "mock"
        assert len(comparison.sample_comparisons) == 1


def test_hf_client_auth_error_handling():
    from app.providers.base import ProviderConfigError, ProviderError
    from app.providers.huggingface.client import HuggingFaceClient
    import httpx

    client = HuggingFaceClient(api_token="test-token")
    mock_resp_401 = httpx.Response(status_code=401, request=httpx.Request("POST", "https://example.com"))
    mock_resp_429 = httpx.Response(status_code=429, request=httpx.Request("POST", "https://example.com"))

    with patch("httpx.Client.post", return_value=mock_resp_401):
        with pytest.raises(ProviderConfigError) as exc_info:
            client.post_model("test-model", json_payload={"inputs": "hello"})
        assert "Invalid or missing" in str(exc_info.value) or "forbidden" in str(exc_info.value)

    with patch("httpx.Client.post", return_value=mock_resp_429):
        with pytest.raises(ProviderError) as exc_info:
            client.post_model("test-model", json_payload={"inputs": "hello"})
        assert "rate limit" in str(exc_info.value)
        assert exc_info.value.retryable is True


def test_live_failure_fallback_mode_attribution():
    from app.generation.generator import generate_variants
    from app.generation.strategy import build_generation_plan
    from app.schemas.generation import GenerationConfig
    from app.schemas.unified_evidence import UnifiedMediaEvidence

    package = UnifiedMediaEvidence(
        collection_id="test-coll",
        collection_type="image",
        asset_ids=["a1"],
        evidence_items=[],
    )
    config = GenerationConfig(
        platform="instagram",
        objective="engagement",
        audience="general",
        tone="friendly",
    )
    plan = build_generation_plan(package, config)

    with patch("app.generation.generator.get_settings") as mock_settings, \
         patch("app.generation.generator.get_text_generation_provider") as mock_get_provider:
        mock_settings.return_value.TEXT_GENERATION_PROVIDER = "hf-hosted"
        mock_settings.return_value.HF_TEXT_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
        mock_provider = mock_get_provider.return_value
        mock_provider.generate.side_effect = RuntimeError("HF router connection failed")

        variants, provider, model, warnings = generate_variants(package, config, plan)

        assert provider == "fallback"
        assert model == "deterministic-grounded-fallback"
        assert variants[0].execution_mode == "fallback"
        assert any("generation failed" in w for w in warnings)
