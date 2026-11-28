"""Shared Google Gen AI SDK helpers for Gemini providers."""

import mimetypes
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import ProviderConfigError, ProviderError

logger = get_logger(__name__)
_MAX_ATTEMPTS = 3
_BACKOFF_BASE_SECONDS = 0.5
_T = TypeVar("_T")


def _sdk():
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ProviderConfigError(
            "gemini",
            "The google-genai SDK is not installed. Install the backend requirements.",
        ) from exc
    return genai, types


def get_client():
    api_key = get_settings().GEMINI_API_KEY
    if not api_key:
        raise ProviderConfigError(
            "gemini",
            "GEMINI_API_KEY is not configured. Set it in .env to enable Gemini.",
        )
    genai, _ = _sdk()
    return genai.Client(api_key=api_key)


def _request_error(operation: str, exc: Exception) -> ProviderError:
    code = getattr(exc, "code", None)
    try:
        status = int(code) if code is not None else None
    except (TypeError, ValueError):
        status = None

    message = _error_message(exc)
    details = message.lower()
    if status in {401, 403} or any(
        phrase in details
        for phrase in ("api key not valid", "api_key_invalid", "unauthenticated")
    ):
        return ProviderConfigError(
            "gemini",
            f"Gemini authentication failed (HTTP {status or 'unknown'}): {message}",
            http_status=status,
            category="authentication",
        )
    if status == 404 or any(
        phrase in details
        for phrase in (
            "model not found",
            "not found for api version",
            "unsupported model",
            "model is not supported",
            "not supported for generatecontent",
        )
    ):
        return ProviderConfigError(
            "gemini",
            f"Configured Gemini model is unavailable for {operation} "
            f"(HTTP {status or 'unknown'}): {message}",
            http_status=status,
            category="unsupported_model",
        )
    if status == 429:
        if any(
            phrase in details
            for phrase in ("quota exceeded", "current quota", "per day limit exceeded")
        ):
            return ProviderError(
                "gemini",
                f"Gemini quota exhausted during {operation} (HTTP {status}): {message}",
                retryable=False,
                http_status=status,
                category="quota_exhausted",
            )
        return ProviderError(
            "gemini",
            f"Gemini rate limit during {operation} (HTTP {status}): {message}",
            retryable=True,
            http_status=status,
            category="rate_limit",
        )
    if status is not None and status >= 500:
        return ProviderError(
            "gemini",
            f"Gemini service error during {operation} (HTTP {status}): {message}",
            retryable=True,
            http_status=status,
            category="service_error",
        )
    if status == 408 or (
        status is None
        and any(phrase in details for phrase in ("timed out", "timeout", "readtimeout"))
    ):
        return ProviderError(
            "gemini",
            f"Gemini request timed out during {operation}: {message}",
            retryable=True,
            http_status=status,
            category="network_timeout",
        )

    status_text = f" (HTTP {status})" if status is not None else ""
    return ProviderError(
        "gemini",
        f"Gemini {operation} failed{status_text}: {message}",
        retryable=False,
        http_status=status,
        category="request_error",
    )


def _error_message(exc: Exception) -> str:
    message = getattr(exc, "message", None)
    response = getattr(exc, "response", None)
    if not message and response is not None:
        try:
            payload = response.json()
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            message = error.get("message") if isinstance(error, dict) else None
        except (AttributeError, TypeError, ValueError):
            message = None
    if not message:
        message = str(exc)

    settings = get_settings()
    for secret in (settings.GEMINI_API_KEY, settings.HUGGINGFACE_API_KEY, settings.HF_TOKEN):
        if secret:
            message = str(message).replace(secret, "[REDACTED]")
    return " ".join(str(message).replace("\r", " ").replace("\n", " ").split())[:1000]


def _with_retry(operation: str, request: Callable[[], _T]) -> _T:
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            return request()
        except ProviderConfigError:
            raise
        except ProviderError as exc:
            if not exc.retryable or attempt == _MAX_ATTEMPTS:
                raise
            delay = _BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
            logger.warning(
                "Retrying Gemini %s after temporary failure (HTTP %s, attempt %d/%d, delay %.1fs)",
                operation,
                exc.http_status or "unknown",
                attempt,
                _MAX_ATTEMPTS,
                delay,
            )
            time.sleep(delay)

    raise RuntimeError(f"Gemini retry loop ended unexpectedly for {operation}")


def generate_content(
    client: Any,
    model: str,
    contents: Any,
    *,
    temperature: float,
    timeout_seconds: int,
    operation: str,
):
    _, types = _sdk()

    def request():
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
                ),
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise _request_error(operation, exc) from exc

    return _with_retry(operation, request)


def upload_file(
    client: Any,
    file_path: Path,
    *,
    timeout_seconds: int,
    operation: str,
):
    _, types = _sdk()
    mime_type = mimetypes.guess_type(file_path.name)[0]

    def upload():
        try:
            return client.files.upload(
                file=str(file_path),
                config=types.UploadFileConfig(mime_type=mime_type) if mime_type else None,
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise _request_error(f"{operation} file upload", exc) from exc

    uploaded = _with_retry(f"{operation} file upload", upload)
    name = getattr(uploaded, "name", None)
    if not name:
        return uploaded

    deadline = time.monotonic() + timeout_seconds
    while str(getattr(uploaded, "state", "")).upper().endswith("PROCESSING"):
        if time.monotonic() >= deadline:
            raise ProviderError(
                "gemini",
                f"Gemini file processing timed out during {operation}.",
                retryable=True,
                category="file_processing_timeout",
            )

        def get_file():
            try:
                return client.files.get(name=name)
            except ProviderError:
                raise
            except Exception as exc:
                raise _request_error(f"{operation} file status check", exc) from exc

        uploaded = _with_retry(f"{operation} file status check", get_file)
        if str(getattr(uploaded, "state", "")).upper().endswith("PROCESSING"):
            time.sleep(2)

    if str(getattr(uploaded, "state", "")).upper().endswith("FAILED"):
        raise ProviderError(
            "gemini",
            f"Gemini could not process the uploaded file during {operation}.",
            category="file_processing_error",
        )
    return uploaded


def delete_uploaded_file(client: Any, uploaded: Any) -> None:
    name = getattr(uploaded, "name", None)
    if not name:
        return
    try:
        client.files.delete(name=name)
    except Exception as exc:
        logger.warning("Gemini remote file cleanup failed (%s)", type(exc).__name__)
