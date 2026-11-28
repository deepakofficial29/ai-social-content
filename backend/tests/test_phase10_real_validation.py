"""Phase 10 real-dataset and live-provider safety tests."""

import json

import pytest

from app.evaluation.runner import load_real_evaluation_dataset
from app.schemas.evaluation import EvaluationConfig
from app.evaluation.runner import run_evaluation
from tests.conftest import TestingSessionLocal


def test_real_dataset_placeholder_fails_closed():
    with pytest.raises(ValueError):
        load_real_evaluation_dataset()


def test_real_dataset_requires_license_fixture_and_facts(tmp_path):
    dataset = tmp_path / "real.json"
    dataset.write_text(json.dumps([
        {
            "sample_id": "REAL_1",
            "media_type": "image",
            "media_reference": "fixture",
            "fixture_path": "fixtures/real/missing.jpg",
            "license": "CC0",
            "source": "external",
            "observable_facts": ["a red circle"],
        }
    ]), encoding="utf-8")
    from app.evaluation import runner
    with pytest.raises(ValueError):
        runner.load_real_evaluation_dataset(dataset)


def test_live_gemini_requires_credentials(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            run_evaluation(
                db,
                EvaluationConfig(
                    provider="gemini",
                    model_id="gemini-test",
                    live=True,
                ),
            )


def test_live_openai_requires_credentials(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            run_evaluation(
                db,
                EvaluationConfig(
                    provider="openai",
                    model_id="openai-test",
                    live=True,
                ),
            )


def test_live_execution_never_falls_back_to_synthetic(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    with TestingSessionLocal() as db:
        with pytest.raises(ValueError, match="Live real-media evaluation is pending"):
            run_evaluation(
                db,
                EvaluationConfig(
                    provider="gemini",
                    model_id="gemini-test",
                    live=True,
                ),
            )


def test_real_dataset_api_reports_not_ready(client):
    response = client.get("/api/v1/evaluation/real-dataset")
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "REAL_DATASET_NOT_READY"
