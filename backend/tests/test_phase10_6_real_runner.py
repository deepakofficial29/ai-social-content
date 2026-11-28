"""Tests for Phase 10.6 Real-Media Evaluation Runner and Live Execution Layer."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.database import repository as repo
from app.evaluation.real_runner import (
    compare_evaluation_runs,
    execute_one_sample,
    execute_real_sample,
    get_provider_modality_support,
    run_real_evaluation,
    validate_real_sample,
)
from app.schemas.evaluation import (
    EvaluationConfig,
    EvaluationRun,
    EvaluationSample,
    EvaluationSource,
)
from tests.conftest import TestingSessionLocal, make_jpeg, make_png, make_wav


@pytest.fixture
def sample_real_image(tmp_path) -> Path:
    img_path = tmp_path / "real_sample.jpg"
    img_path.write_bytes(make_jpeg())
    return img_path


@pytest.fixture
def sample_real_audio(tmp_path) -> Path:
    return make_wav(tmp_path)


@pytest.fixture
def real_dataset_file(tmp_path, sample_real_image) -> Path:
    dataset = [
        {
            "sample_id": "TEST_REAL_IMG_001",
            "media_type": "image",
            "media_reference": "fixtures/real_sample.jpg",
            "fixture_path": str(sample_real_image),
            "license": "CC-BY-4.0",
            "source": "external",
            "observable_facts": ["A red geometric pattern is displayed."],
            "expected_objective": "brand_awareness",
            "expected_audience": "designers",
        }
    ]
    path = tmp_path / "real_dataset.json"
    path.write_text(json.dumps(dataset), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Sample and fixture validation tests
# ---------------------------------------------------------------------------

def test_validate_real_sample_success(sample_real_image):
    sample = EvaluationSample(
        sample_id="VALID_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(sample_real_image),
        license="CC0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["red square"],
    )
    resolved = validate_real_sample(sample)
    assert resolved.exists()
    assert resolved == sample_real_image.resolve()


def test_validate_real_sample_synthetic_fails(sample_real_image):
    sample = EvaluationSample(
        sample_id="SYN_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(sample_real_image),
        license="CC0",
        source=EvaluationSource.SYNTHETIC,
        observable_facts=["test fact"],
    )
    with pytest.raises(ValueError, match="strictly prohibits synthetic samples"):
        validate_real_sample(sample)


def test_validate_real_sample_pending_license_fails(sample_real_image):
    sample = EvaluationSample(
        sample_id="PEND_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(sample_real_image),
        license="PENDING_LICENSE_VERIFICATION",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["test fact"],
    )
    with pytest.raises(ValueError, match="no verified license"):
        validate_real_sample(sample)


def test_validate_real_sample_missing_facts_fails(sample_real_image):
    sample = EvaluationSample(
        sample_id="NO_FACTS_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(sample_real_image),
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=[],
    )
    with pytest.raises(ValueError, match="no human-authored observable facts"):
        validate_real_sample(sample)


def test_validate_real_sample_traversal_blocked(tmp_path):
    sample = EvaluationSample(
        sample_id="TRAVERSAL_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path="../../../../../../../Windows/win.ini",
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["something"],
    )
    with pytest.raises(ValueError, match="attempts path traversal"):
        validate_real_sample(sample, base_dir=tmp_path)


def test_validate_real_sample_missing_fixture_fails(tmp_path):
    missing_file = tmp_path / "does_not_exist.jpg"
    sample = EvaluationSample(
        sample_id="MISSING_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(missing_file),
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["something visible"],
    )
    with pytest.raises(ValueError, match="Real fixture unavailable"):
        validate_real_sample(sample)


# ---------------------------------------------------------------------------
# Modality support tests
# ---------------------------------------------------------------------------

def test_modality_support_gemini_and_mock():
    for provider in ("gemini", "mock"):
        for modality in ("image", "carousel", "video", "audio"):
            supported, reason = get_provider_modality_support(provider, modality)
            assert supported is True
            assert reason == ""


def test_modality_support_openai_restrictions():
    supported, _ = get_provider_modality_support("openai", "image")
    assert supported is True

    supported, _ = get_provider_modality_support("openai", "carousel")
    assert supported is True

    supported, reason = get_provider_modality_support("openai", "video")
    assert supported is False
    assert "video understanding" in reason.lower()

    supported, reason = get_provider_modality_support("openai", "audio")
    assert supported is True
    assert "whisper" in reason.lower()


# ---------------------------------------------------------------------------
# Execution and persistence tests
# ---------------------------------------------------------------------------

def test_execute_real_sample_image_mock(sample_real_image):
    sample = EvaluationSample(
        sample_id="EXEC_001",
        media_type="image",
        media_reference="ref.jpg",
        fixture_path=str(sample_real_image),
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A red square is visible."],
    )
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=False, variant_count=2)

    with TestingSessionLocal() as db:
        result = execute_real_sample(db, sample, config, sample_real_image)
        assert result.status == "completed"
        assert result.sample_id == "EXEC_001"
        assert result.media_type == "image"
        assert result.license == "CC-BY-4.0"
        assert result.provider == "mock"
        assert result.evidence_package_id is not None
        assert len(result.generated_variants) == 2
        assert result.metrics.grounding_rate >= 0.0
        assert result.latency_ms is not None
        assert result.latency_ms >= 0


def test_execute_real_sample_unsupported_modality(sample_real_image):
    sample = EvaluationSample(
        sample_id="UNSUPP_001",
        media_type="video",
        media_reference="video.mp4",
        fixture_path=str(sample_real_image),
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A video is playing."],
    )
    config = EvaluationConfig(provider="openai", model_id="gpt-4o-mini", live=False)

    with TestingSessionLocal() as db:
        result = execute_real_sample(db, sample, config, sample_real_image)
        assert result.status == "unsupported"
        assert "video understanding" in result.error.lower()
        assert result.generated_variants == []


def test_execute_real_sample_corrupt_fixture_handled(tmp_path):
    corrupt_file = tmp_path / "corrupt.jpg"
    corrupt_file.write_bytes(b"not a valid jpeg or png file")

    sample = EvaluationSample(
        sample_id="CORRUPT_001",
        media_type="image",
        media_reference="corrupt.jpg",
        fixture_path=str(corrupt_file),
        license="CC-BY-4.0",
        source=EvaluationSource.EXTERNAL,
        observable_facts=["A red square"],
    )
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=False)

    with TestingSessionLocal() as db:
        result = execute_real_sample(db, sample, config, corrupt_file)
        assert result.status == "failed"
        assert result.error is not None


# ---------------------------------------------------------------------------
# Live execution safety tests
# ---------------------------------------------------------------------------

def test_live_credentials_preflight_missing_gemini(monkeypatch, real_dataset_file):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    config = EvaluationConfig(provider="gemini", model_id="gemini-2.0-flash", live=True)

    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            run_real_evaluation(db, config, dataset_path=real_dataset_file)


def test_live_credentials_preflight_missing_openai(monkeypatch, real_dataset_file):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")

    config = EvaluationConfig(provider="openai", model_id="gpt-4o-mini", live=True)

    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            run_real_evaluation(db, config, dataset_path=real_dataset_file)


def test_live_execution_rejects_mock_provider(real_dataset_file):
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=True)

    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="Live evaluation provider must be one of"):
            run_real_evaluation(db, config, dataset_path=real_dataset_file)


# ---------------------------------------------------------------------------
# Dataset and one-sample execution tests
# ---------------------------------------------------------------------------

def test_run_real_evaluation_full_dataset(real_dataset_file):
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=False, variant_count=2)

    with TestingSessionLocal() as db:
        run = run_real_evaluation(db, config, dataset_path=real_dataset_file)
        assert isinstance(run, EvaluationRun)
        assert run.provider == "mock"
        assert run.result_type == "mock"
        assert len(run.sample_results) == 1
        assert run.sample_results[0].status == "completed"
        assert "grounding_rate" in run.aggregate_metrics

        # Verify persisted in database
        loaded = repo.get_evaluation_run(db, run.run_id)
        assert loaded is not None
        assert loaded.run_id == run.run_id
        assert len(loaded.sample_results) == 1


def test_execute_one_sample_workflow(real_dataset_file):
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=False, variant_count=1)

    with TestingSessionLocal() as db:
        run = execute_one_sample(db, "TEST_REAL_IMG_001", config, dataset_path=real_dataset_file)
        assert len(run.sample_results) == 1
        assert run.sample_results[0].sample_id == "TEST_REAL_IMG_001"
        assert run.sample_results[0].status == "completed"


def test_execute_one_sample_unknown_id_fails(real_dataset_file):
    config = EvaluationConfig(provider="mock", model_id="mock-v1", live=False)

    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="Unknown real evaluation sample IDs"):
            execute_one_sample(db, "NONEXISTENT_SAMPLE_ID", config, dataset_path=real_dataset_file)


# ---------------------------------------------------------------------------
# Provider comparison tests
# ---------------------------------------------------------------------------

def test_compare_evaluation_runs_same_modality(real_dataset_file):
    with TestingSessionLocal() as db:
        config1 = EvaluationConfig(provider="mock", model_id="mock-v1", live=False, tone="friendly")
        config2 = EvaluationConfig(provider="mock", model_id="mock-v2", live=False, tone="professional")

        run1 = run_real_evaluation(db, config1, dataset_path=real_dataset_file)
        run2 = run_real_evaluation(db, config2, dataset_path=real_dataset_file)

        comp = compare_evaluation_runs(db, [run1.run_id, run2.run_id])
        assert comp.comparison_id is not None
        assert len(comp.run_ids) == 2
        assert len(comp.sample_comparisons) == 1
        assert comp.sample_comparisons[0]["sample_id"] == "TEST_REAL_IMG_001"
        assert "providers" in comp.sample_comparisons[0]
        assert comp.result_type == "mock"


def test_compare_evaluation_runs_rejects_mock_vs_live(real_dataset_file, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "GEMINI_API_KEY", "test-key")

    with TestingSessionLocal() as db:
        config_mock = EvaluationConfig(provider="mock", model_id="mock-v1", live=False)
        run_mock = run_real_evaluation(db, config_mock, dataset_path=real_dataset_file)

        # Create a simulated live run record
        run_live = EvaluationRun(
            provider="gemini",
            model_id="gemini-2.0-flash",
            config=EvaluationConfig(provider="gemini", live=True),
            result_type="real",
        )
        repo.save_evaluation_run(db, run_live)
        db.commit()

        with pytest.raises(ValueError, match="Cannot compare mock and live"):
            compare_evaluation_runs(db, [run_mock.run_id, run_live.run_id])


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------

def test_api_real_runs_endpoint(client, real_dataset_file):
    payload = {
        "provider": "mock",
        "model_id": "mock-v1",
        "live": False,
        "variant_count": 2,
    }
    r = client.post(
        f"/api/v1/evaluation/real-runs?dataset_path={real_dataset_file}",
        json=payload,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["data"]["provider"] == "mock"
    assert len(body["data"]["sample_results"]) == 1


def test_api_real_runs_one_endpoint(client, real_dataset_file):
    payload = {
        "provider": "mock",
        "model_id": "mock-v1",
        "live": False,
        "variant_count": 1,
    }
    r = client.post(
        f"/api/v1/evaluation/real-runs/one?sample_id=TEST_REAL_IMG_001&dataset_path={real_dataset_file}",
        json=payload,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["data"]["sample_results"][0]["sample_id"] == "TEST_REAL_IMG_001"


def test_provider_execution_context_openai_isolation(monkeypatch):
    from app.core.config import get_settings
    from app.evaluation.real_runner import provider_execution_context

    settings = get_settings()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-openai-key")
    with provider_execution_context("openai", live=True):
        assert settings.VISION_PROVIDER == "openai"
        assert settings.VIDEO_PROVIDER == "openai"
        assert settings.AUDIO_TRANSCRIPTION_PROVIDER == "openai-whisper"
        assert settings.AUDIO_UNDERSTANDING_PROVIDER == "openai"
        assert settings.TEXT_GENERATION_PROVIDER == "openai"


def test_provider_execution_context_gemini_isolation(monkeypatch):
    from app.core.config import get_settings
    from app.evaluation.real_runner import provider_execution_context

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key")
    with provider_execution_context("gemini", live=True):
        assert settings.VISION_PROVIDER == "gemini"
        assert settings.VIDEO_PROVIDER == "gemini"
        assert settings.AUDIO_TRANSCRIPTION_PROVIDER == "gemini"
        assert settings.AUDIO_UNDERSTANDING_PROVIDER == "gemini"
        assert settings.TEXT_GENERATION_PROVIDER == "gemini"


def test_provider_execution_context_mock_safety_when_not_live():
    from app.core.config import get_settings
    from app.evaluation.real_runner import provider_execution_context

    settings = get_settings()
    with provider_execution_context("gemini", live=False):
        assert settings.VISION_PROVIDER == "mock"
        assert settings.VIDEO_PROVIDER == "mock"
        assert settings.AUDIO_TRANSCRIPTION_PROVIDER == "mock"
        assert settings.AUDIO_UNDERSTANDING_PROVIDER == "mock"
        assert settings.TEXT_GENERATION_PROVIDER == "mock"


def test_api_compare_endpoint(client, real_dataset_file):
    with TestingSessionLocal() as db:
        c1 = EvaluationConfig(provider="mock", model_id="m1", live=False)
        c2 = EvaluationConfig(provider="mock", model_id="m2", live=False)
        r1 = run_real_evaluation(db, c1, dataset_path=real_dataset_file)
        r2 = run_real_evaluation(db, c2, dataset_path=real_dataset_file)

    r = client.post("/api/v1/evaluation/compare", json=[r1.run_id, r2.run_id])
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert len(body["data"]["run_ids"]) == 2
