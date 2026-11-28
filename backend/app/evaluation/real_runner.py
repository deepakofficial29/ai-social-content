"""Real-media evaluation runner and live provider execution.

Connects:
Real media fixture → Media understanding → Evidence construction →
Caption generation → Grounding evaluation → Quality evaluation →
Persistence → Human review.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import mimetypes
import os
import sys
import time
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.database import repository as repo
from app.database.connection import get_db
from app.evaluation.metrics import evaluate_sample
from app.evaluation.runner import load_real_evaluation_dataset
from app.evidence.pipeline import build_unified_evidence
from app.generation.pipeline import run_generation_pipeline
from app.pipelines.understanding_pipeline import run_understanding_pipeline
from app.schemas.evaluation import (
    EvaluationComparison,
    EvaluationConfig,
    EvaluationRun,
    EvaluationSample,
    EvaluationSampleResult,
    EvaluationSource,
    SampleMetricResult,
)
from app.schemas.generation import GenerationConfig
from app.services.metadata_service import (
    extract_audio_metadata,
    extract_image_metadata,
    extract_video_metadata,
)
from app.services.validation_service import validate_image_bytes
from app.storage.local_storage import LocalStorage

logger = get_logger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Modality support matrix
# ---------------------------------------------------------------------------

PROVIDER_MODALITIES: Dict[str, Dict[str, Tuple[bool, str]]] = {
    "gemini": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (True, ""),
        "audio": (True, ""),
    },
    "openai": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (False, "OpenAI does not support native video understanding in this platform."),
        "audio": (True, "Speech transcription supported via Whisper; acoustic understanding not supported."),
    },
    "hf-hosted": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (True, "Supported via composite keyframe extraction + VLM + Whisper."),
        "audio": (True, "Speech transcription via Whisper; acoustic classification via AST."),
    },
    "hf-local": {
        "image": (True, "Supported on-device when torch and transformers are installed."),
        "carousel": (True, "Supported on-device when torch and transformers are installed."),
        "video": (True, "Supported via composite keyframe extraction + local VLM."),
        "audio": (True, "Speech transcription via local Whisper when dependencies are installed."),
    },
    "open-source": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (True, ""),
        "audio": (True, ""),
    },
    "huggingface": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (True, ""),
        "audio": (True, ""),
    },
    "mock": {
        "image": (True, ""),
        "carousel": (True, ""),
        "video": (True, ""),
        "audio": (True, ""),
    },
}


def get_provider_modality_support(provider: str, media_type: str) -> Tuple[bool, str]:
    """Check if the selected provider supports the given media modality."""
    provider_norm = provider.lower().strip()
    if provider_norm not in PROVIDER_MODALITIES:
        # Fall back to checking prefix (e.g. gemini-flash, hf-hosted-*)
        for base_key in ("gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface", "mock"):
            if provider_norm.startswith(base_key):
                provider_norm = base_key
                break
        else:
            return False, f"Unknown provider '{provider}'"

    support_map = PROVIDER_MODALITIES.get(provider_norm, {})
    return support_map.get(
        media_type,
        (False, f"Media type '{media_type}' is not supported by provider '{provider}'"),
    )


# ---------------------------------------------------------------------------
# Sample and fixture validation
# ---------------------------------------------------------------------------

def _is_within_allowed_roots(path: Path, allowed_roots: List[Path]) -> bool:
    """Verify that a path does not escape allowed project or fixture directories."""
    try:
        resolved = path.resolve()
        for root in allowed_roots:
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False
    except (OSError, RuntimeError):
        return False


def resolve_fixture_path(
    fixture_path: str,
    base_dir: Optional[Path] = None,
) -> Path:
    """Resolve a fixture path against standard search directories."""
    candidates = [
        Path(fixture_path),
        BACKEND_ROOT / fixture_path,
        REPO_ROOT / fixture_path,
    ]
    if base_dir:
        candidates.insert(0, base_dir / fixture_path)

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()

    return candidates[0]


def validate_real_sample(
    sample: EvaluationSample,
    base_dir: Optional[Path] = None,
) -> Path:
    """Validate that a sample has verified metadata, license, and an existing fixture file."""
    if sample.source == EvaluationSource.SYNTHETIC or sample.source == "synthetic":
        raise ValueError(
            f"Sample '{sample.sample_id}' is labelled synthetic. "
            "Real-media execution strictly prohibits synthetic samples."
        )

    if not sample.fixture_path:
        raise ValueError(f"Sample '{sample.sample_id}' has no fixture_path configured.")

    if not sample.license or sample.license == "PENDING_LICENSE_VERIFICATION":
        raise ValueError(
            f"Sample '{sample.sample_id}' has no verified license "
            f"(license: {sample.license!r})."
        )

    if not sample.observable_facts:
        raise ValueError(
            f"Sample '{sample.sample_id}' has no human-authored observable facts."
        )

    resolved = resolve_fixture_path(sample.fixture_path, base_dir)

    # Path traversal security boundary check
    allowed_roots = [
        REPO_ROOT,
        BACKEND_ROOT,
        Path(tempfile.gettempdir()),
    ]
    if base_dir:
        allowed_roots.append(base_dir)

    if not _is_within_allowed_roots(resolved, allowed_roots):
        raise ValueError(
            f"Security error: fixture path '{sample.fixture_path}' attempts path traversal "
            "outside allowed dataset and repository boundaries."
        )

    if not resolved.exists() or not resolved.is_file():
        raise ValueError(
            f"Real fixture unavailable for sample '{sample.sample_id}': {sample.fixture_path} "
            f"(resolved: {resolved})"
        )

    return resolved


# ---------------------------------------------------------------------------
# Provider execution context
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def provider_execution_context(
    provider: str,
    live: bool,
    model_id: Optional[str] = None,
) -> Generator[None, None, None]:
    """Configure settings for the selected provider during execution.

    Enforces live credential checks and prevents automatic provider switching.
    Restores original settings on exit.
    """
    settings = get_settings()

    if live:
        if provider.startswith("gemini") and not settings.GEMINI_API_KEY:
            raise ValueError("Live Gemini evaluation requires GEMINI_API_KEY.")
        if provider.startswith("openai") and not settings.OPENAI_API_KEY:
            raise ValueError("Live OpenAI evaluation requires OPENAI_API_KEY.")
        if (provider.startswith("hf-hosted") or provider in {"huggingface"}) and not (settings.hf_api_token or settings.OPEN_SOURCE_BASE_URL):
            raise ValueError("Live Hugging Face hosted evaluation requires HUGGINGFACE_API_KEY or HF_TOKEN.")
        if provider.startswith("hf-local"):
            from app.providers.huggingface.local import _check_local_environment
            _check_local_environment()
        if provider == "open-source":
            if (settings.HF_EXECUTION_MODE or "").lower() == "local":
                from app.providers.huggingface.local import _check_local_environment
                _check_local_environment()
            elif not (settings.hf_api_token or settings.OPEN_SOURCE_BASE_URL):
                raise ValueError("Live open-source evaluation requires HUGGINGFACE_API_KEY, HF_TOKEN, or OPEN_SOURCE_BASE_URL.")
        allowed_live_prefixes = ("gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface")
        if not any(provider.startswith(p) for p in allowed_live_prefixes):
            raise ValueError(
                f"Live evaluation provider must be one of {allowed_live_prefixes}, got '{provider}'."
            )

    original_vision = settings.VISION_PROVIDER
    original_video = settings.VIDEO_PROVIDER
    original_transcription = settings.AUDIO_TRANSCRIPTION_PROVIDER
    original_audio = settings.AUDIO_UNDERSTANDING_PROVIDER
    original_text = settings.TEXT_GENERATION_PROVIDER
    original_gemini_text = settings.GEMINI_TEXT_MODEL
    original_openai_text = settings.OPENAI_TEXT_MODEL
    original_hf_text = settings.HF_TEXT_MODEL

    try:
        if provider == "mock" or not live:
            settings.VISION_PROVIDER = "mock"
            settings.VIDEO_PROVIDER = "mock"
            settings.AUDIO_TRANSCRIPTION_PROVIDER = "mock"
            settings.AUDIO_UNDERSTANDING_PROVIDER = "mock"
            settings.TEXT_GENERATION_PROVIDER = "mock"
        elif provider.startswith("gemini"):
            settings.VISION_PROVIDER = "gemini"
            settings.VIDEO_PROVIDER = "gemini"
            settings.AUDIO_TRANSCRIPTION_PROVIDER = "gemini"
            settings.AUDIO_UNDERSTANDING_PROVIDER = "gemini"
            settings.TEXT_GENERATION_PROVIDER = "gemini"
            if model_id:
                settings.GEMINI_TEXT_MODEL = model_id
        elif provider.startswith("openai"):
            settings.VISION_PROVIDER = "openai"
            settings.VIDEO_PROVIDER = "openai"
            settings.AUDIO_TRANSCRIPTION_PROVIDER = "openai-whisper"
            settings.AUDIO_UNDERSTANDING_PROVIDER = "openai"
            settings.TEXT_GENERATION_PROVIDER = "openai"
            if model_id:
                settings.OPENAI_TEXT_MODEL = model_id
        elif provider.startswith("hf-hosted"):
            settings.VISION_PROVIDER = "hf-hosted"
            settings.VIDEO_PROVIDER = "hf-hosted"
            settings.AUDIO_TRANSCRIPTION_PROVIDER = "hf-hosted"
            settings.AUDIO_UNDERSTANDING_PROVIDER = "hf-hosted"
            settings.TEXT_GENERATION_PROVIDER = "hf-hosted"
            if model_id:
                settings.HF_TEXT_MODEL = model_id
        elif provider.startswith("hf-local"):
            settings.VISION_PROVIDER = "hf-local"
            settings.VIDEO_PROVIDER = "hf-local"
            settings.AUDIO_TRANSCRIPTION_PROVIDER = "hf-local"
            settings.AUDIO_UNDERSTANDING_PROVIDER = "hf-local"
            settings.TEXT_GENERATION_PROVIDER = "hf-local"
            if model_id:
                settings.HF_TEXT_MODEL = model_id
        elif provider in {"open-source", "huggingface"}:
            settings.VISION_PROVIDER = provider
            settings.VIDEO_PROVIDER = provider
            settings.AUDIO_TRANSCRIPTION_PROVIDER = provider
            settings.AUDIO_UNDERSTANDING_PROVIDER = provider
            settings.TEXT_GENERATION_PROVIDER = provider
            if model_id:
                settings.HF_TEXT_MODEL = model_id

        yield
    finally:
        settings.VISION_PROVIDER = original_vision
        settings.VIDEO_PROVIDER = original_video
        settings.AUDIO_TRANSCRIPTION_PROVIDER = original_transcription
        settings.AUDIO_UNDERSTANDING_PROVIDER = original_audio
        settings.TEXT_GENERATION_PROVIDER = original_text
        settings.GEMINI_TEXT_MODEL = original_gemini_text
        settings.OPENAI_TEXT_MODEL = original_openai_text
        settings.HF_TEXT_MODEL = original_hf_text


# ---------------------------------------------------------------------------
# Real media sample execution
# ---------------------------------------------------------------------------

def _empty_metrics(observable_facts: List[str]) -> SampleMetricResult:
    """Produce a zeroed SampleMetricResult for failed or unsupported samples."""
    return SampleMetricResult(
        grounding_rate=0.0,
        hallucination_rate=0.0,
        semantic_relevance=0.0,
        context_relevance=0.0,
        instruction_adherence=0.0,
        caption_diversity=0.0,
        factual_claim_count=len(observable_facts),
        supported_claim_count=0,
        unsupported_claim_count=0,
        contradicted_claim_count=0,
    )


def execute_real_sample(
    db: Session,
    sample: EvaluationSample,
    config: EvaluationConfig,
    fixture_path: Path,
) -> EvaluationSampleResult:
    """Execute the end-to-end pipeline on an actual media file for a single sample."""
    started = time.monotonic()
    warnings: List[str] = []

    # 1. Check modality support for provider
    supported, reason = get_provider_modality_support(config.provider, sample.media_type)
    if not supported:
        logger.warning(
            "Provider '%s' does not support media type '%s' for sample '%s': %s",
            config.provider, sample.media_type, sample.sample_id, reason,
        )
        return EvaluationSampleResult(
            sample_id=sample.sample_id,
            metrics=_empty_metrics(sample.observable_facts),
            latency_ms=int((time.monotonic() - started) * 1000),
            status="unsupported",
            error=reason,
            fixture_path=sample.fixture_path,
            media_type=sample.media_type,
            license=sample.license,
            source=sample.source.value if hasattr(sample.source, "value") else str(sample.source),
            provider=config.provider,
            model_id=config.model_id,
            config_version="v1",
            warnings=[reason],
        )

    try:
        # 2. Load actual fixture bytes and extract metadata
        data = fixture_path.read_bytes()
        ext = fixture_path.suffix.lstrip(".").lower()
        if not ext:
            ext = "jpg" if sample.media_type == "image" else ("mp4" if sample.media_type == "video" else "mp3")

        mime, _ = mimetypes.guess_type(str(fixture_path))
        if not mime:
            mime = "image/jpeg" if sample.media_type == "image" else "application/octet-stream"

        if sample.media_type == "image":
            validate_image_bytes(data, ext)
            metadata = extract_image_metadata(data)
            collection_type = "single"
        elif sample.media_type == "video":
            metadata = extract_video_metadata(data, ext)
            collection_type = "video"
        elif sample.media_type == "audio":
            metadata = extract_audio_metadata(data, ext)
            collection_type = "audio"
        elif sample.media_type == "carousel":
            validate_image_bytes(data, ext)
            metadata = extract_image_metadata(data)
            collection_type = "carousel"
        else:
            raise ValueError(f"Unsupported media modality: {sample.media_type}")

        # 3. Store media in storage and database
        storage = LocalStorage()
        storage_key = storage.generate_key(f".{ext}")
        storage.save(data, storage_key)

        collection = repo.create_collection(db, collection_type=collection_type)
        asset = repo.create_asset(
            db,
            original_filename=fixture_path.name,
            stored_filename=storage_key,
            media_type=sample.media_type if sample.media_type != "carousel" else "image",
            mime_type=mime,
            file_size=len(data),
            storage_key=storage_key,
            metadata_json=json.dumps(metadata),
            collection_id=collection.id,
            sequence_index=0,
        )
        job = repo.create_job(db, asset_id=asset.id, collection_id=collection.id)
        db.commit()

        # 4. Media understanding
        with provider_execution_context(config.provider, config.live, config.model_id):
            media_evidence = run_understanding_pipeline(collection.id, db)

            if media_evidence.processing_status == "failed":
                errors = "; ".join(media_evidence.processing_errors)
                raise AppError(f"Media understanding pipeline failed: {errors}")
            if media_evidence.processing_errors:
                warnings.extend(media_evidence.processing_errors)

            # 5. Evidence construction & provenance
            unified_package = build_unified_evidence(media_evidence)
            repo.save_evidence_package(db, unified_package, processing_job_id=job.id)
            db.commit()

            # 6. Caption generation
            variant_count = config.variant_count if config.caption_variants_enabled else 1
            gen_config = GenerationConfig(
                platform=config.platform,
                objective=config.objective,
                audience=config.audience,
                tone=config.tone,
                language=config.language,
                variant_count=variant_count,
            )
            gen_request = run_generation_pipeline(db, collection.id, unified_package, gen_config)
            if gen_request.warnings:
                warnings.extend(gen_request.warnings)
                if config.live:
                    for warning_msg in gen_request.warnings:
                        if "failed" in warning_msg.lower() or "invalid" in warning_msg.lower():
                            raise AppError(f"Live provider execution failed: {warning_msg}")

        # 7. Grounding and quality evaluation
        captions = [v.caption_text for v in gen_request.variants]
        grounding_results = [gen_request.grounding[v.variant_id] for v in gen_request.variants]
        hashtags = [v.hashtags for v in gen_request.variants]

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

        # Determine explicit execution mode & actual provider/model
        if not config.live:
            sample_execution_mode = "mock"
            sample_actual_provider = "mock"
            sample_actual_model = "mock-v1"
            display_provider = config.provider
            display_model = "mock-v1" if config.provider == "mock" else config.model_id
        else:
            sample_execution_mode = "local" if config.provider.startswith("hf-local") else "hosted"
            sample_actual_provider = config.provider
            sample_actual_model = config.model_id
            display_provider = config.provider
            display_model = config.model_id

        return EvaluationSampleResult(
            sample_id=sample.sample_id,
            metrics=metrics,
            generated_variants=[v.model_dump(mode="json") for v in gen_request.variants],
            grounding={
                v.variant_id: gen_request.grounding[v.variant_id].model_dump(mode="json")
                for v in gen_request.variants
            },
            quality_results={
                v.variant_id: gen_request.quality[v.variant_id].model_dump(mode="json")
                for v in gen_request.variants
            },
            latency_ms=latency_ms,
            status="completed",
            fixture_path=sample.fixture_path,
            media_type=sample.media_type,
            license=sample.license,
            source=sample.source.value if hasattr(sample.source, "value") else str(sample.source),
            provider=display_provider,
            model_id=display_model,
            execution_mode=sample_execution_mode,
            dataset_type="real",
            actual_provider=sample_actual_provider,
            actual_model=sample_actual_model,
            config_version="v1",
            evidence_package_id=unified_package.package_id,
            warnings=warnings,
        )

    except Exception as exc:
        db.rollback()
        latency_ms = int((time.monotonic() - started) * 1000)
        logger.error("Execution failed for sample '%s': %s", sample.sample_id, exc, exc_info=True)
        return EvaluationSampleResult(
            sample_id=sample.sample_id,
            metrics=_empty_metrics(sample.observable_facts),
            latency_ms=latency_ms,
            status="failed",
            error=str(exc),
            fixture_path=sample.fixture_path,
            media_type=sample.media_type,
            license=sample.license,
            source=sample.source.value if hasattr(sample.source, "value") else str(sample.source),
            provider=config.provider,
            model_id=config.model_id if config.live else ("mock-v1" if config.provider == "mock" else config.model_id),
            execution_mode="failed" if config.live else "mock",
            dataset_type="real",
            actual_provider=config.provider if config.live else "mock",
            actual_model=config.model_id if config.live else "mock-v1",
            config_version="v1",
            warnings=warnings + [str(exc)],
        )


# ---------------------------------------------------------------------------
# Dedicated real-media evaluation runner
# ---------------------------------------------------------------------------

def run_real_evaluation(
    db: Session,
    config: EvaluationConfig,
    sample_ids: Optional[List[str]] = None,
    dataset_path: Optional[Path] = None,
) -> EvaluationRun:
    """Execute the real-media evaluation runner across verified dataset samples.

    Guarantees:
    - Never uses synthetic samples in real evaluation.
    - Validates credentials before live execution.
    - Captures failures and unsupported modalities explicitly.
    - Persists every run independently.
    """
    settings = get_settings()

    # Credential and environment pre-flight for live runs
    if config.live:
        if config.provider.startswith("gemini") and not settings.GEMINI_API_KEY:
            raise ValueError("Live Gemini evaluation requires GEMINI_API_KEY.")
        if config.provider.startswith("openai") and not settings.OPENAI_API_KEY:
            raise ValueError("Live OpenAI evaluation requires OPENAI_API_KEY.")
        if (config.provider.startswith("hf-hosted") or config.provider in {"huggingface"}) and not (settings.hf_api_token or settings.OPEN_SOURCE_BASE_URL):
            raise ValueError("Live Hugging Face hosted evaluation requires HUGGINGFACE_API_KEY or HF_TOKEN.")
        if config.provider.startswith("hf-local"):
            from app.providers.huggingface.local import _check_local_environment
            _check_local_environment()
        if config.provider == "open-source":
            if (settings.HF_EXECUTION_MODE or "").lower() == "local":
                from app.providers.huggingface.local import _check_local_environment
                _check_local_environment()
            elif not (settings.hf_api_token or settings.OPEN_SOURCE_BASE_URL):
                raise ValueError("Live open-source evaluation requires HUGGINGFACE_API_KEY, HF_TOKEN, or OPEN_SOURCE_BASE_URL.")
        allowed_live_prefixes = ("gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface")
        if not any(config.provider.startswith(p) for p in allowed_live_prefixes):
            raise ValueError(
                f"Live evaluation provider must be one of {allowed_live_prefixes}, got '{config.provider}'."
            )

    # Load dataset
    samples = load_real_evaluation_dataset(dataset_path)

    if sample_ids:
        selected = set(sample_ids)
        samples = [s for s in samples if s.sample_id in selected]
        missing = selected - {s.sample_id for s in samples}
        if missing:
            raise ValueError(f"Unknown real evaluation sample IDs: {sorted(missing)}")

    execution_mode = "mock" if not config.live else ("local" if config.provider.startswith("hf-local") else "hosted")
    result_type = "mock" if not config.live else f"real_{execution_mode}"
    display_provider = config.provider
    display_model = config.model_id if config.live or config.provider != "mock" else "mock-v1"

    run = EvaluationRun(
        provider=display_provider,
        model_id=display_model,
        config=config,
        result_type=result_type,
        execution_mode=execution_mode,
        dataset_type="real",
        actual_provider=config.provider if config.live else "mock",
        actual_model=config.model_id if config.live else "mock-v1",
    )

    base_dir = dataset_path.parent if dataset_path else BACKEND_ROOT

    for sample in samples:
        try:
            fixture_file = validate_real_sample(sample, base_dir)
            sample_result = execute_real_sample(db, sample, config, fixture_file)
        except Exception as exc:
            logger.error("Sample validation failed for %s: %s", sample.sample_id, exc)
            sample_result = EvaluationSampleResult(
                sample_id=sample.sample_id,
                metrics=_empty_metrics(sample.observable_facts),
                status="failed",
                error=str(exc),
                fixture_path=sample.fixture_path,
                media_type=sample.media_type,
                license=sample.license,
                source=sample.source.value if hasattr(sample.source, "value") else str(sample.source),
                provider=display_provider,
                model_id=display_model,
                execution_mode="failed" if config.live else "mock",
                dataset_type="real",
                actual_provider=config.provider if config.live else "mock",
                actual_model=config.model_id if config.live else "mock-v1",
                warnings=[str(exc)],
            )

        run.sample_results.append(sample_result)

    # Compute aggregate metrics over completed samples
    completed = [r for r in run.sample_results if r.status in {"complete", "completed"}]
    if completed:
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
                sum(getattr(r.metrics, key) for r in completed) / len(completed),
                4,
            )
            for key in keys
        }

    run.completed_at = datetime.now(timezone.utc)
    repo.save_evaluation_run(db, run)
    db.commit()
    return run


def execute_one_sample(
    db: Session,
    sample_id: str,
    config: EvaluationConfig,
    dataset_path: Optional[Path] = None,
) -> EvaluationRun:
    """Run exactly one real sample and return the completed EvaluationRun."""
    return run_real_evaluation(
        db=db,
        config=config,
        sample_ids=[sample_id],
        dataset_path=dataset_path,
    )


# ---------------------------------------------------------------------------
# Cross-provider comparison
# ---------------------------------------------------------------------------

def compare_evaluation_runs(
    db: Session,
    run_ids: List[str],
) -> EvaluationComparison:
    """Compare evaluation runs across providers with equivalent configuration.

    Guarantees:
    - Never compares mock and live runs as equivalent benchmark results.
    - Deeply compares media understanding, evidence completeness, grounding,
      hallucination, caption relevance, instruction adherence, human review,
      latency, and token usage.
    """
    if len(run_ids) < 2:
        raise ValueError("Comparison requires at least two evaluation run IDs.")

    runs: List[EvaluationRun] = []
    for run_id in run_ids:
        run = repo.get_evaluation_run(db, run_id)
        if not run:
            raise AppError(f"Evaluation run '{run_id}' not found.")
        runs.append(run)

    # Check mock vs live consistency
    result_types = {run.result_type for run in runs}
    if len(result_types) > 1:
        raise ValueError(
            "Cannot compare mock and live evaluation runs as equivalent benchmark results. "
            f"Found mixed result types: {sorted(result_types)}"
        )

    result_type = result_types.pop() if result_types else "mock"
    providers = [run.provider for run in runs]

    # Map sample results by sample_id per run
    samples_by_run: Dict[str, Dict[str, EvaluationSampleResult]] = {}
    all_sample_ids: List[str] = []
    for run in runs:
        sample_map = {sr.sample_id: sr for sr in run.sample_results}
        samples_by_run[run.run_id] = sample_map
        for sid in sample_map:
            if sid not in all_sample_ids:
                all_sample_ids.append(sid)

    sample_comparisons: List[Dict[str, object]] = []
    for sid in all_sample_ids:
        per_provider_data: Dict[str, object] = {}
        for run in runs:
            sr = samples_by_run[run.run_id].get(sid)
            if not sr:
                continue

            human_scores = [
                h.factual_correctness for h in sr.metrics.human_reviews
                if h.factual_correctness is not None
            ]
            mean_human_score = (
                round(sum(human_scores) / len(human_scores), 2) if human_scores else None
            )

            per_provider_data[run.provider] = {
                "run_id": run.run_id,
                "status": sr.status,
                "latency_ms": sr.latency_ms,
                "token_usage": sr.token_usage,
                "media_type": sr.media_type,
                "evidence_package_id": sr.evidence_package_id,
                "grounding_rate": sr.metrics.grounding_rate,
                "hallucination_rate": sr.metrics.hallucination_rate,
                "semantic_relevance": sr.metrics.semantic_relevance,
                "context_relevance": sr.metrics.context_relevance,
                "instruction_adherence": sr.metrics.instruction_adherence,
                "caption_diversity": sr.metrics.caption_diversity,
                "supported_claim_count": sr.metrics.supported_claim_count,
                "unsupported_claim_count": sr.metrics.unsupported_claim_count,
                "contradicted_claim_count": sr.metrics.contradicted_claim_count,
                "human_review_count": len(sr.metrics.human_reviews),
                "mean_human_score": mean_human_score,
                "variant_count": len(sr.generated_variants),
                "first_caption": sr.generated_variants[0].get("caption_text") if sr.generated_variants else None,
                "error": sr.error,
            }

        sample_comparisons.append({
            "sample_id": sid,
            "providers": per_provider_data,
        })

    aggregate = {run.provider: run.aggregate_metrics for run in runs}

    detailed_comparison = {
        "sample_count": len(all_sample_ids),
        "result_type": result_type,
        "runs": [
            {
                "run_id": run.run_id,
                "provider": run.provider,
                "model_id": run.model_id,
                "result_type": run.result_type,
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                "sample_count": len(run.sample_results),
                "completed_sample_count": sum(1 for r in run.sample_results if r.status in {"complete", "completed"}),
                "unsupported_sample_count": sum(1 for r in run.sample_results if r.status == "unsupported"),
                "failed_sample_count": sum(1 for r in run.sample_results if r.status == "failed"),
            }
            for run in runs
        ],
    }

    comparison = EvaluationComparison(
        run_ids=run_ids,
        providers=list(dict.fromkeys(providers)),
        result_type=result_type,
        aggregate=aggregate,
        sample_comparisons=sample_comparisons,
        detailed_comparison=detailed_comparison,
    )

    repo.save_evaluation_comparison(db, comparison)
    db.commit()
    return comparison


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Multimodal Real-Media Evaluation Runner")
    parser.add_argument("--sample-id", type=str, default=None, help="Run a single sample by ID")
    parser.add_argument(
        "--provider",
        type=str,
        default="mock",
        choices=["gemini", "openai", "hf-hosted", "hf-local", "open-source", "huggingface", "mock"],
        help="AI provider",
    )
    parser.add_argument("--model-id", type=str, default=None, help="Custom model ID override")
    parser.add_argument("--live", action="store_true", default=False, help="Enable live provider execution")
    parser.add_argument("--variants", type=int, default=3, help="Number of caption variants (1-5)")
    parser.add_argument("--disable-variants", action="store_true", default=False, help="Disable multi-variant captioning")
    parser.add_argument("--dataset-path", type=str, default=None, help="Path to real evaluation dataset JSON")
    parser.add_argument("--compare", nargs="+", help="Run IDs to compare")

    args = parser.parse_args()

    from app.database.connection import SessionLocal, create_tables

    create_tables()

    with SessionLocal() as db:
        if args.compare:
            print(f"Comparing runs: {args.compare}")
            comp = compare_evaluation_runs(db, args.compare)
            print(json.dumps(comp.model_dump(mode="json"), indent=2))
            return

        default_model = "mock-v1"
        if args.provider == "gemini":
            default_model = "gemini-2.0-flash"
        elif args.provider == "openai":
            default_model = "gpt-4o-mini"
        elif args.provider in {"hf-hosted", "open-source", "huggingface"}:
            default_model = "Qwen/Qwen2.5-1.5B-Instruct"
        elif args.provider == "hf-local":
            default_model = "Qwen/Qwen2.5-1.5B-Instruct"

        config = EvaluationConfig(
            provider=args.provider,
            model_id=args.model_id or default_model,
            live=args.live,
            variant_count=args.variants,
            caption_variants_enabled=not args.disable_variants,
            dataset_path=args.dataset_path,
        )

        dataset_path = Path(args.dataset_path) if args.dataset_path else None

        if args.sample_id:
            print(f"Executing sample '{args.sample_id}' with provider '{args.provider}' (live={args.live})...")
            run = execute_one_sample(db, args.sample_id, config, dataset_path=dataset_path)
        else:
            print(f"Executing real dataset with provider '{args.provider}' (live={args.live})...")
            run = run_real_evaluation(db, config, dataset_path=dataset_path)

        print("\n--- Evaluation Run Summary ---")
        print(f"Run ID:      {run.run_id}")
        print(f"Provider:    {run.provider}")
        print(f"Model:       {run.model_id}")
        print(f"Result Type: {run.result_type}")
        print(f"Samples:     {len(run.sample_results)}")
        for sr in run.sample_results:
            print(f"  [{sr.status.upper()}] {sr.sample_id} ({sr.media_type}) - latency {sr.latency_ms}ms")
            if sr.error:
                print(f"    Error: {sr.error}")
            elif sr.generated_variants:
                print(f"    Caption: {sr.generated_variants[0].get('caption_text')[:80]}...")
        print(f"Aggregate Metrics: {json.dumps(run.aggregate_metrics, indent=2)}")


if __name__ == "__main__":
    main()
