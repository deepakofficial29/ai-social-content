"""Reproducible AI evaluation schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class EvaluationSource(str, Enum):
    MANUAL = "manual"
    SYNTHETIC = "synthetic"
    EXTERNAL = "external"


class EvaluationSample(BaseModel):
    sample_id: str
    media_type: str
    media_reference: str
    observable_facts: List[str] = Field(default_factory=list)
    contextual_information: List[str] = Field(default_factory=list)
    avoid_claims: List[str] = Field(default_factory=list)
    expected_objective: str = "engagement"
    expected_audience: str = "general"
    evaluation_notes: str = ""
    reference_caption: Optional[str] = None
    source: EvaluationSource = EvaluationSource.SYNTHETIC
    license: Optional[str] = None
    fixture_path: Optional[str] = None
    human_review_required: bool = True


class EvaluationConfig(BaseModel):
    provider: str = "mock"
    model_id: str = "mock-v1"
    platform: str = "instagram"
    objective: str = "engagement"
    audience: str = "general"
    tone: str = "friendly"
    language: str = "english"
    variant_count: int = Field(default=3, ge=1, le=5)
    live: bool = False
    caption_variants_enabled: bool = True
    dataset_path: Optional[str] = None


class HumanReview(BaseModel):
    reviewer_id: str
    grounding: Optional[int] = Field(default=None, ge=1, le=5)
    semantic_relevance: Optional[int] = Field(default=None, ge=1, le=5)
    context_relevance: Optional[int] = Field(default=None, ge=1, le=5)
    instruction_adherence: Optional[int] = Field(default=None, ge=1, le=5)
    factual_correctness: Optional[int] = Field(default=None, ge=1, le=5)
    readability: Optional[int] = Field(default=None, ge=1, le=5)
    naturalness: Optional[int] = Field(default=None, ge=1, le=5)
    usefulness: Optional[int] = Field(default=None, ge=1, le=5)
    brand_suitability: Optional[int] = Field(default=None, ge=1, le=5)
    unsupported_claims: List[str] = Field(default_factory=list)
    notes: str = ""
    reviewed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SampleMetricResult(BaseModel):
    grounding_rate: float
    hallucination_rate: float
    semantic_relevance: float
    context_relevance: float
    instruction_adherence: float
    caption_diversity: float
    factual_claim_count: int
    supported_claim_count: int
    unsupported_claim_count: int
    contradicted_claim_count: int
    human_reviews: List[HumanReview] = Field(default_factory=list)
    raw_evidence: Dict[str, object] = Field(default_factory=dict)


class EvaluationSampleResult(BaseModel):
    sample_id: str
    metrics: SampleMetricResult
    generated_variants: List[Dict[str, object]] = Field(default_factory=list)
    grounding: Dict[str, object] = Field(default_factory=dict)
    latency_ms: Optional[int] = None
    status: str = "complete"
    error: Optional[str] = None
    fixture_path: Optional[str] = None
    media_type: Optional[str] = None
    license: Optional[str] = None
    source: Optional[str] = None
    provider: Optional[str] = None
    model_id: Optional[str] = None
    actual_provider: Optional[str] = None
    actual_model: Optional[str] = None
    execution_mode: str = "mock"  # mock | local | hosted | failed
    dataset_type: str = "synthetic"  # synthetic | real
    config_version: Optional[str] = "v1"
    evidence_package_id: Optional[str] = None
    quality_results: Dict[str, object] = Field(default_factory=dict)
    token_usage: Optional[Dict[str, int]] = None
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    warnings: List[str] = Field(default_factory=list)


class EvaluationRun(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    provider: str
    model_id: str
    actual_provider: Optional[str] = None
    actual_model: Optional[str] = None
    execution_mode: str = "mock"  # mock | local | hosted | failed
    dataset_type: str = "synthetic"  # synthetic | real
    config: EvaluationConfig
    result_type: str = "mock"
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    sample_results: List[EvaluationSampleResult] = Field(default_factory=list)
    aggregate_metrics: Dict[str, float] = Field(default_factory=dict)
    provider_comparison_id: Optional[str] = None


class EvaluationComparison(BaseModel):
    comparison_id: str = Field(default_factory=lambda: str(uuid4()))
    run_ids: List[str]
    providers: List[str]
    result_type: str = "mock"
    execution_mode: Optional[str] = None
    dataset_type: Optional[str] = None
    aggregate: Dict[str, Dict[str, float]] = Field(default_factory=dict)
    sample_comparisons: List[Dict[str, object]] = Field(default_factory=list)
    detailed_comparison: Dict[str, object] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
