"""Phase 9 evaluation framework tests."""

import pytest

from app.evaluation.metrics import evaluate_sample
from app.evaluation.runner import load_evaluation_dataset, run_evaluation
from app.schemas.evaluation import EvaluationConfig
from app.schemas.generation import ClaimClassification, GroundingClaim, GroundingResult
from tests.conftest import TestingSessionLocal


def test_dataset_contains_50_unique_synthetic_samples():
    samples = load_evaluation_dataset()
    assert len(samples) == 50
    assert len({sample.sample_id for sample in samples}) == 50
    assert all(sample.source.value == "synthetic" for sample in samples)


def test_grounding_hallucination_and_diversity_metrics():
    grounding = GroundingResult(
        status="unverified",
        is_verified=False,
        claims=[
            GroundingClaim(
                claim="supported fact",
                classification=ClaimClassification.SUPPORTED,
                evidence_ids=["ev-1"],
                explanation="supported",
            ),
            GroundingClaim(
                claim="invented fact",
                classification=ClaimClassification.UNSUPPORTED,
                evidence_ids=[],
                explanation="unsupported",
            ),
            GroundingClaim(
                claim="style only",
                classification=ClaimClassification.NON_FACTUAL,
                evidence_ids=[],
                explanation="stylistic",
            ),
        ],
    )
    metrics = evaluate_sample(
        captions=["supported fact", "invented fact"],
        grounding_results=[grounding, grounding],
        observable_facts=["supported fact"],
        objective="engagement",
        audience="general",
        platform="instagram",
        tone="friendly",
        language="english",
        expected_length="medium",
        hashtags=[["#test"], ["#test"]],
    )
    assert metrics.factual_claim_count == 4
    assert metrics.supported_claim_count == 2
    assert metrics.unsupported_claim_count == 2
    assert 0.0 <= metrics.grounding_rate <= 1.0
    assert 0.0 <= metrics.hallucination_rate <= 1.0


def test_duplicate_evaluation_samples_are_not_allowed(tmp_path):
    path = tmp_path / "dataset.json"
    path.write_text(
        '[{"sample_id":"A","media_type":"image","media_reference":"test","source":"synthetic"},'
        '{"sample_id":"A","media_type":"image","media_reference":"test","source":"synthetic"}]',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unique"):
        from app.evaluation.runner import load_evaluation_dataset
        load_evaluation_dataset(path)


def test_mock_evaluation_run_persists_and_preserves_history():
    with TestingSessionLocal() as db:
        from app.database import repository as repo
        first = run_evaluation(
            db,
            EvaluationConfig(provider="mock", model_id="mock-v1", live=False),
            ["IMG_001"],
        )
        second = run_evaluation(
            db,
            EvaluationConfig(provider="mock", model_id="mock-v1", live=False),
            ["IMG_002"],
        )
        assert first.run_id != second.run_id
        assert repo.get_evaluation_run(db, first.run_id) is not None
        assert len(repo.list_evaluation_runs(db)) >= 2


def test_evaluation_api_dataset_and_start(client):
    dataset = client.get("/api/v1/evaluation/dataset")
    assert dataset.status_code == 200
    assert len(dataset.json()["data"]) == 50

    started = client.post(
        "/api/v1/evaluation/runs",
        json={
            "provider": "mock",
            "model_id": "mock-v1",
            "platform": "instagram",
            "objective": "engagement",
            "audience": "general",
            "tone": "friendly",
            "language": "english",
            "variant_count": 3,
            "live": False,
        },
        params={"sample_ids": ["IMG_001"]},
    )
    assert started.status_code == 200
    run_id = started.json()["data"]["run_id"]
    assert client.get(f"/api/v1/evaluation/runs/{run_id}").status_code == 200
    assert client.get(f"/api/v1/evaluation/runs/{run_id}/samples").status_code == 200


def test_evaluation_human_review_and_comparison(client):
    started = client.post(
        "/api/v1/evaluation/runs",
        json={
            "provider": "mock",
            "model_id": "mock-v1",
            "platform": "instagram",
            "objective": "engagement",
            "audience": "general",
            "tone": "friendly",
            "language": "english",
            "variant_count": 3,
            "live": False,
        },
        params={"sample_ids": ["IMG_001"]},
    )
    run_id = started.json()["data"]["run_id"]
    review = client.post(
        f"/api/v1/evaluation/runs/{run_id}/samples/IMG_001/human-review",
        json={
            "reviewer_id": "qa-reviewer",
            "grounding": 5,
            "semantic_relevance": 4,
            "context_relevance": 4,
            "instruction_adherence": 5,
            "notes": "Automated estimate only",
        },
    )
    assert review.status_code == 200

    compared = client.post(
        "/api/v1/evaluation/compare",
        json=[run_id],
    )
    assert compared.status_code == 200
