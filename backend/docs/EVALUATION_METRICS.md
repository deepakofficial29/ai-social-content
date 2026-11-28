# Evaluation Metric Definitions

## Evidence grounding rate

Supported factual claims divided by all factual claims. Partial support is counted conservatively as supported; contradicted and unsupported claims are not supported.

## Hallucination rate

Unsupported factual claims plus contradicted factual claims, divided by all factual claims.

## Semantic relevance

The fraction of words in observed-fact text that overlap with the generated caption text, capped at 1.0. This is a lexical estimate, not semantic equivalence.

## Context relevance

A deterministic 0.5 to 1.0 estimate based on the objective and non-general audience terms appearing in the caption.

## Instruction adherence

Average pass fraction across caption length, known platform name, known tone, non-empty language and correctly prefixed hashtags.

## Caption diversity

The fraction of caption pairs that are not textually identical after normalization.

## Human review

Human evaluators independently score grounding, semantic relevance, context relevance and instruction adherence from 1 to 5. Human scores are stored separately and are never replaced with a percentage.

Phase 10 human review also stores factual correctness, readability, naturalness, usefulness, brand suitability, unsupported claims and comments. Small-sample confidence intervals are not reported as universal performance estimates.
