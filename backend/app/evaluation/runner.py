"""Dataset loading and evaluation run execution."""

import json
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Iterable, List, Optional

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import repository as repo
from app.core.config import get_settings
from app.evaluation.metrics import evaluate_sample
from app.generation.grounding import validate_caption
from app.schemas.evaluation import (
    EvaluationConfig,
    EvaluationRun,
    EvaluationSample,
    EvaluationSampleResult,
)
from app.schemas.generation import CaptionVariant
from app.schemas.unified_evidence import (
    EvidenceCategory,
    EvidenceItem,
    EvidenceSource,
    ObservationType,
    SourceModality,
    UnifiedMediaEvidence,
)


DATASET_PATH = Path(__file__).resolve().parents[2] / "evaluation_dataset.json"
REAL_DATASET_PATH = Path(__file__).resolve().parents[2] / "evaluation_dataset_real.json"


def load_evaluation_dataset(path: Optional[Path] = None) -> List[EvaluationSample]:
    dataset_path = path or DATASET_PATH
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Evaluation dataset root must be a JSON list")
    samples = [EvaluationSample.model_validate(item) for item in raw]
    ids = [sample.sample_id for sample in samples]
    if len(ids) != len(set(ids)):
        raise ValueError("Evaluation dataset sample IDs must be unique")
    return samples


def load_real_evaluation_dataset(path: Optional[Path] = None) -> List[EvaluationSample]:
    dataset_path = path or REAL_DATASET_PATH
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    samples = [EvaluationSample.model_validate(item) for item in raw]
    ready = []
    for sample in samples:
        if sample.source == "synthetic":
            raise ValueError(f"Real dataset sample {sample.sample_id} is labelled synthetic.")
        if not sample.fixture_path:
            raise ValueError(f"Real dataset sample {sample.sample_id} has no fixture_path.")
        fixture_p = Path(sample.fixture_path)
        candidates = [
            fixture_p,
            Path(__file__).resolve().parents[2] / sample.fixture_path,
            dataset_path.parent / sample.fixture_path,
        ]
        fixture = next((c for c in candidates if c.exists() and c.is_file()), candidates[1])
        if not fixture.exists():
            raise ValueError(
                f"Real fixture unavailable for {sample.sample_id}: {sample.fixture_path}"
            )
        if not sample.observable_facts:
            raise ValueError(f"Real dataset sample {sample.sample_id} has no observable facts.")
        if not sample.license or sample.license == "PENDING_LICENSE_VERIFICATION":
            raise ValueError(f"Real dataset sample {sample.sample_id} has no verified license.")
        ready.append(sample)
    return ready


def _synthetic_package(sample: EvaluationSample) -> UnifiedMediaEvidence:
    items = []
    for index, fact in enumerate(sample.observable_facts):
        items.append(EvidenceItem(
            category=EvidenceCategory.OTHER,
            observation_type=ObservationType.DIRECT_OBSERVATION,
            value=fact,
            source=EvidenceSource(
                media_id=f"{sample.sample_id}-media",
                collection_id=f"{sample.sample_id}-collection",
                media_type=sample.media_type,
                modality=SourceModality.SYSTEM,
            ),
        ))
    return UnifiedMediaEvidence(
        collection_id=f"{sample.sample_id}-collection",
        collection_type=sample.media_type,
        asset_ids=[f"{sample.sample_id}-media"],
        evidence_items=items,
    )


def run_evaluation(
    db: Session,
    config: EvaluationConfig,
    sample_ids: Optional[List[str]] = None,
) -> EvaluationRun:
    if config.live:
        settings = get_settings()
        if config.provider == "gemini" and not settings.GEMINI_API_KEY:
            raise ValueError("Live Gemini evaluation requires GEMINI_API_KEY.")
        if config.provider == "openai" and not settings.OPENAI_API_KEY:
            raise ValueError("Live OpenAI evaluation requires OPENAI_API_KEY.")
        if config.provider not in {"gemini", "openai"}:
            raise ValueError("Live evaluation provider must be gemini or openai.")
        raise ValueError(
            "Live real-media evaluation is pending implementation. "
            "The runner must load verified real fixtures and provider-generated evidence "
            "before live=true can create benchmark results."
        )
    samples = load_evaluation_dataset()
    if sample_ids:
        selected = {sample_id for sample_id in sample_ids}
        samples = [sample for sample in samples if sample.sample_id in selected]
        missing = selected - {sample.sample_id for sample in samples}
        if missing:
            raise ValueError(f"Unknown evaluation sample IDs: {sorted(missing)}")

    run = EvaluationRun(
        provider="mock (synthetic)",
        model_id="mock-v1",
        config=config,
        result_type="mock",
        execution_mode="mock",
        dataset_type="synthetic",
        actual_provider="mock",
        actual_model="mock-v1",
    )

    for sample in samples:
        started = time.monotonic()
        package = _synthetic_package(sample)
        captions = [
            f"{fact}." for fact in sample.observable_facts[:1]
        ] if sample.observable_facts else ["No confirmed observations are available."]
        if len(captions) < config.variant_count:
            captions.extend([
                f"Evidence from {sample.media_type}: {fact}"
                for fact in sample.observable_facts[: max(0, config.variant_count - len(captions))]
            ])
        captions = captions[:config.variant_count]

        grounding_results = [validate_caption(caption, package) for caption in captions]
        hashtags = [["#" + sample.media_type] for _ in captions]
        metrics = evaluate_sample(
            captions=captions,
            grounding_results=grounding_results,
            observable_facts=sample.observable_facts,
            objective=sample.expected_objective,
            audience=sample.expected_audience,
            platform=config.platform,
            tone=config.tone,
            language=config.language,
            expected_length="medium",
            hashtags=hashtags,
        )
        latency_ms = int((time.monotonic() - started) * 1000)
        run.sample_results.append(EvaluationSampleResult(
            sample_id=sample.sample_id,
            metrics=metrics,
            generated_variants=[
                {
                    "caption_text": caption,
                    "hashtags": hashtags[index],
                    "evidence_ids": [item.evidence_id for item in package.evidence_items],
                }
                for index, caption in enumerate(captions)
            ],
            grounding={
                str(index): result.model_dump(mode="json")
                for index, result in enumerate(grounding_results)
            },
            latency_ms=latency_ms,
            status="complete",
            provider="mock (synthetic)",
            model_id="mock-v1",
            execution_mode="mock",
            dataset_type="synthetic",
            actual_provider="mock",
            actual_model="mock-v1",
        ))

    if run.sample_results:
        keys = [
            "grounding_rate",
            "hallucination_rate",
            "semantic_relevance",
            "context_relevance",
            "instruction_adherence",
            "caption_diversity",
        ]
        run.aggregate_metrics = {
            key: round(
                sum(getattr(result.metrics, key) for result in run.sample_results)
                / len(run.sample_results),
                4,
            )
            for key in keys
        }
    run.completed_at = datetime.now(timezone.utc)
    repo.save_evaluation_run(db, run)
    db.commit()
    return run


def evaluation_statistics(run: EvaluationRun) -> dict[str, object]:
    from app.evaluation.metrics import mean_with_95_ci

    by_media: dict[str, dict[str, object]] = {}
    for sample in run.sample_results:
        media_type = "unknown"
        try:
            media_type = sample.generated_variants[0].get("media_type", "unknown")
        except (IndexError, AttributeError):
            pass
        bucket = by_media.setdefault(media_type, {"sample_count": 0, "metrics": {}})
        bucket["sample_count"] = int(bucket["sample_count"]) + 1

    metric_names = [
        "grounding_rate",
        "hallucination_rate",
        "semantic_relevance",
        "context_relevance",
        "instruction_adherence",
        "caption_diversity",
    ]
    overall = {}
    for name in metric_names:
        values = [getattr(result.metrics, name) for result in run.sample_results]
        overall[name] = mean_with_95_ci(values)

    return {
        "provider": run.provider,
        "model_id": run.model_id,
        "result_type": run.result_type,
        "sample_count": len(run.sample_results),
        "missing_evaluations": sum(
            1 for result in run.sample_results if result.status != "complete"
        ),
        "human_review_count": sum(
            len(result.metrics.human_reviews)
            for result in run.sample_results
        ),
        "overall": overall,
        "by_media_type": by_media,
    }
