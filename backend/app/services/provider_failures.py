"""Helpers for recording sanitized modality-specific provider failures."""

from app.providers.base import ProviderError
from app.schemas.evidence import ProviderFailure


def build_provider_failure(
    error: ProviderError,
    modality: str,
    provider: str,
    model_id: str,
) -> ProviderFailure:
    return ProviderFailure(
        modality=modality,
        provider=error.provider or provider,
        model_id=model_id if isinstance(model_id, str) else provider,
        http_status=error.http_status,
        category=error.category,
        retryable=error.retryable,
        message=error.message,
    )
