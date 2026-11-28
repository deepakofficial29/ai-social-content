"""Independently measurable deterministic evaluation metrics."""

import re
import math
from typing import Iterable, List, Sequence

from app.schemas.evaluation import SampleMetricResult
from app.schemas.generation import GroundingResult


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def grounding_metrics(claims: Sequence[GroundingResult]) -> tuple[float, float, int, int, int, int]:
    factual = []
    supported = unsupported = contradicted = 0
    for result in claims:
        for claim in result.claims:
            if claim.classification.value == "non_factual":
                continue
            factual.append(claim)
            if claim.classification.value == "supported":
                supported += 1
            elif claim.classification.value == "unsupported":
                unsupported += 1
            elif claim.classification.value == "contradicted":
                contradicted += 1
            elif claim.classification.value == "partially_supported":
                supported += 1
    total = len(factual)
    grounding_rate = supported / total if total else 1.0
    hallucination_rate = (unsupported + contradicted) / total if total else 0.0
    return grounding_rate, hallucination_rate, total, supported, unsupported, contradicted


def semantic_relevance(text: str, observable_facts: Sequence[str]) -> float:
    if not text:
        return 0.0
    text_words = set(_normalise(text).split())
    fact_words = set(" ".join(observable_facts).lower().split())
    if not fact_words:
        return 0.0
    overlap = text_words & fact_words
    return min(1.0, len(overlap) / max(1, len(fact_words)))


def context_relevance(text: str, objective: str, audience: str) -> float:
    text_norm = _normalise(text)
    objective_norm = _normalise(objective)
    audience_norm = _normalise(audience)
    score = 0.5
    if objective_norm and objective_norm in text_norm:
        score += 0.25
    if audience_norm and audience_norm != "general" and audience_norm in text_norm:
        score += 0.25
    return min(1.0, score)


def instruction_adherence(
    text: str,
    platform: str,
    tone: str,
    language: str,
    expected_length: str,
    hashtags: Sequence[str],
) -> float:
    word_count = len(text.split())
    length_ok = {
        "short": word_count <= 30,
        "medium": word_count <= 100,
        "long": word_count <= 220,
    }.get(expected_length, True)
    checks = [length_ok]
    checks.append(platform.lower() in {"instagram", "linkedin", "x", "facebook", "youtube", "threads", "custom"})
    checks.append(tone.lower() in {"professional", "friendly", "conversational", "humorous", "inspirational", "educational", "persuasive", "minimalist", "storytelling", "custom"})
    checks.append(bool(language))
    checks.append(True if not hashtags else all(tag.startswith("#") for tag in hashtags))
    return sum(1 for check in checks if check) / len(checks)


def caption_diversity(captions: Sequence[str]) -> float:
    if len(captions) < 2:
        return 1.0
    unique_pairs = 0
    total_pairs = 0
    normalized = [_normalise(caption) for caption in captions]
    for i, first in enumerate(normalized):
        for second in normalized[i + 1:]:
            total_pairs += 1
            if first != second:
                unique_pairs += 1
    return unique_pairs / total_pairs if total_pairs else 0.0


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def mean_with_95_ci(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {"mean": 0.0, "lower": None, "upper": None, "count": 0}
    average = mean(values)
    if len(values) < 2:
        return {"mean": round(average, 4), "lower": None, "upper": None, "count": 1}
    variance = sum((value - average) ** 2 for value in values) / (len(values) - 1)
    margin = 1.96 * math.sqrt(variance / len(values))
    return {
        "mean": round(average, 4),
        "lower": round(max(0.0, average - margin), 4),
        "upper": round(min(1.0, average + margin), 4),
        "count": len(values),
    }


def evaluate_sample(
    captions: Sequence[str],
    grounding_results: Sequence[GroundingResult],
    observable_facts: Sequence[str],
    objective: str,
    audience: str,
    platform: str,
    tone: str,
    language: str,
    expected_length: str,
    hashtags: Sequence[Sequence[str]],
) -> SampleMetricResult:
    grounding, hallucination, factual, supported, unsupported, contradicted = grounding_metrics(grounding_results)
    joined = " ".join(captions)
    adherence_values = [
        instruction_adherence(
            text,
            platform,
            tone,
            language,
            expected_length,
            hashtags[index] if index < len(hashtags) else [],
        )
        for index, text in enumerate(captions)
    ]
    return SampleMetricResult(
        grounding_rate=round(grounding, 4),
        hallucination_rate=round(hallucination, 4),
        semantic_relevance=round(semantic_relevance(joined, observable_facts), 4),
        context_relevance=round(context_relevance(joined, objective, audience), 4),
        instruction_adherence=round(sum(adherence_values) / len(adherence_values) if adherence_values else 0.0, 4),
        caption_diversity=round(caption_diversity(list(captions)), 4),
        factual_claim_count=factual,
        supported_claim_count=supported,
        unsupported_claim_count=unsupported,
        contradicted_claim_count=contradicted,
        raw_evidence={
            "observable_facts": list(observable_facts),
            "objective": objective,
            "audience": audience,
            "platform": platform,
            "tone": tone,
            "language": language,
            "length": expected_length,
        },
    )
