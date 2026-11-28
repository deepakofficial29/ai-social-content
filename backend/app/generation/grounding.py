"""Heuristic grounding validation for generated captions."""

import re
from typing import List

from app.schemas.generation import (
    ClaimClassification,
    GroundingClaim,
    GroundingResult,
)
from app.schemas.unified_evidence import ObservationType, UnifiedMediaEvidence

_NON_FACTUAL_STARTS = (
    "comment ", "explore ", "follow ", "learn more", "let us know",
    "save ", "share ", "tell us ", "what do you think",
)


def _sentences(text: str) -> List[str]:
    values = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return values or ([text.strip()] if text.strip() else [])


def _claim_units(sentence: str) -> List[str]:
    if sentence.rstrip().endswith("?"):
        return [sentence]
    parts = re.split(
        r"\s*[,;]\s*|\s+\b(?:and|or|but|alongside)\b\s+",
        sentence,
        flags=re.IGNORECASE,
    )
    claims = [
        re.sub(r"^(?:and|or|but|alongside)\s+", "", part.strip(), flags=re.IGNORECASE)
        for part in parts
        if part.strip()
    ]
    return claims or [sentence]


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def validate_caption(
    caption: str,
    package: UnifiedMediaEvidence,
) -> GroundingResult:
    evidence_values = {
        item.evidence_id: _normalise(item.value)
        for item in package.evidence_items
        if item.observation_type == ObservationType.DIRECT_OBSERVATION
        and not item.uncertainty_note
    }
    conflict_ids = {
        evidence_id
        for conflict in package.conflicts
        for evidence_id in conflict.conflicting_evidence_ids
    }

    claims: List[GroundingClaim] = []
    unsupported: List[str] = []
    contradicted: List[str] = []

    for sentence in _sentences(caption):
        for claim in _claim_units(sentence):
            normal = _normalise(claim)
            if not normal:
                continue

            claim_words = set(normal.split())
            supporting_ids = []
            for evidence_id, value in evidence_values.items():
                if not value:
                    continue
                evidence_words = set(value.split())
                overlap = claim_words & evidence_words
                if normal in value or (
                    claim_words and len(overlap) / len(claim_words) >= 0.4
                ):
                    supporting_ids.append(evidence_id)

            if any(evidence_id in conflict_ids for evidence_id in supporting_ids):
                classification = ClaimClassification.CONTRADICTED
                contradicted.append(claim)
                explanation = "The claim overlaps evidence that is part of an unresolved contradiction."
            elif supporting_ids:
                classification = ClaimClassification.SUPPORTED
                explanation = "The claim overlaps directly retrievable evidence."
            elif sentence.rstrip().endswith("?") or any(
                normal.startswith(prefix) for prefix in _NON_FACTUAL_STARTS
            ):
                classification = ClaimClassification.NON_FACTUAL
                explanation = "The sentence is phrased as a question or engagement prompt."
            else:
                classification = ClaimClassification.UNSUPPORTED
                unsupported.append(claim)
                explanation = "The claim cannot be grounded in the evidence package."

            claims.append(GroundingClaim(
                claim=claim,
                classification=classification,
                evidence_ids=supporting_ids,
                explanation=explanation,
            ))

    is_verified = not unsupported and not contradicted
    status = "verified" if is_verified else ("contradicted" if contradicted else "unverified")
    return GroundingResult(
        status=status,
        is_verified=is_verified,
        claims=claims,
        unsupported_claims=unsupported,
        contradicted_claims=contradicted,
    )


def correct_supported_caption(
    original: GroundingResult,
    caption: str,
) -> tuple[bool, str]:
    """Remove clearly unsupported sentences and preserve verified/stylistic text."""
    if original.is_verified:
        return False, caption

    unsupported = set(original.unsupported_claims)
    contradicted = set(original.contradicted_claims)
    kept = [
        sentence for sentence in _sentences(caption)
        if not any(
            claim in unsupported or claim in contradicted
            for claim in _claim_units(sentence)
        )
    ]
    return True, " ".join(kept).strip()
