"""HTTP Client for Hugging Face Inference API and OpenAI-compatible Open-Source endpoints.

Supports:
- Hugging Face Serverless Inference API / Router
- Hugging Face Inference Endpoints
- Local / remote OpenAI-compatible OSS endpoints (Ollama, vLLM, TGI, LM Studio)
- Safe token redaction
- Automatic retry on 503 (model warming up)
"""

import base64
import json
import time
from typing import Any, Dict, List, Optional, Union

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.providers.base import ProviderConfigError, ProviderError, safe_provider_message

logger = get_logger(__name__)

DEFAULT_TIMEOUT_SECONDS = 90
MAX_503_WAIT_SECONDS = 30


def get_hf_token() -> str:
    """Return the configured Hugging Face API token or empty string."""
    return get_settings().hf_api_token


def require_hf_token(provider_name: str = "hf-hosted") -> str:
    """Return the HF token or raise a clean ProviderConfigError."""
    token = get_hf_token()
    if not token:
        raise ProviderConfigError(
            provider_name,
            "Hugging Face token is not configured. "
            "Set HUGGINGFACE_API_KEY or HF_TOKEN in .env or environment.",
        )
    return token


class HuggingFaceClient:
    """Synchronous HTTP client for Hugging Face and open-source endpoints."""

    def __init__(
        self,
        api_token: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
    ):
        settings = get_settings()
        self.api_token = api_token if api_token is not None else get_hf_token()
        self.base_url = (base_url or settings.HF_API_BASE_URL).rstrip("/")
        self.oss_base_url = settings.OPEN_SOURCE_BASE_URL.rstrip("/") if settings.OPEN_SOURCE_BASE_URL else None
        self.timeout = timeout

    def _get_headers(self) -> Dict[str, str]:
        headers: Dict[str, str] = {
            "User-Agent": "MultimodalCaptionGenerator/0.1.0",
        }
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        return headers

    def post_model(
        self,
        model_id: str,
        data: Optional[bytes] = None,
        json_payload: Optional[Dict[str, Any]] = None,
        content_type: Optional[str] = None,
        wait_for_model: bool = True,
    ) -> Any:
        """Post a request to a Hugging Face model endpoint."""
        token = self.api_token or require_hf_token("hf-hosted")
        url = f"{self.base_url}/{model_id}"
        headers = self._get_headers()
        headers["Authorization"] = f"Bearer {token}"
        if wait_for_model:
            headers["x-wait-for-model"] = "true"

        if content_type:
            headers["Content-Type"] = content_type

        start_time = time.monotonic()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    url,
                    headers=headers,
                    content=data,
                    json=json_payload if data is None else None,
                )

                # Check if model is loading (503)
                if response.status_code == 503 and wait_for_model:
                    try:
                        err_body = response.json()
                        estimated_time = float(err_body.get("estimated_time", 10.0))
                    except Exception:
                        estimated_time = 10.0

                    sleep_dur = min(estimated_time, MAX_503_WAIT_SECONDS)
                    logger.info(
                        "Model '%s' is loading. Waiting %.1f seconds before retry...",
                        model_id, sleep_dur,
                    )
                    time.sleep(sleep_dur)
                    response = client.post(
                        url,
                        headers=headers,
                        content=data,
                        json=json_payload if data is None else None,
                    )

                if response.status_code == 401:
                    raise ProviderConfigError("hf-hosted", "Invalid or missing Hugging Face API token.")
                if response.status_code == 403:
                    raise ProviderConfigError("hf-hosted", "Hugging Face API token lacks permissions or access is forbidden.")
                if response.status_code == 429:
                    raise ProviderError("hf-hosted", "Hugging Face rate limit exceeded.", retryable=True)
                if response.status_code != 200:
                    msg = response.text
                    clean_msg = safe_provider_message("hf-hosted", Exception(msg), token)
                    raise ProviderError("hf-hosted", f"HF API HTTP {response.status_code}: {clean_msg}")

                return response.json()
        except httpx.TimeoutException:
            raise ProviderError("hf-hosted", f"Request to model '{model_id}' timed out after {self.timeout}s.")
        except ProviderError:
            raise
        except Exception as exc:
            clean_msg = safe_provider_message("hf-hosted", exc, token)
            raise ProviderError("hf-hosted", clean_msg)

    def post_chat_completion(
        self,
        model_id: str,
        messages: List[Dict[str, Any]],
        max_tokens: int = 1000,
        temperature: float = 0.7,
    ) -> str:
        """Call chat completion on either OpenAI-compatible OSS endpoint or HF Router."""
        # 1. If custom OPEN_SOURCE_BASE_URL is configured (e.g. Ollama / vLLM / TGI)
        if self.oss_base_url:
            url = f"{self.oss_base_url}/chat/completions"
            headers = {"Content-Type": "application/json"}
            if self.api_token:
                headers["Authorization"] = f"Bearer {self.api_token}"
            payload = {
                "model": model_id,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code != 200:
                        raise ProviderError("open-source", f"OSS endpoint HTTP {resp.status_code}: {resp.text[:300]}")
                    res_json = resp.json()
                    choices = res_json.get("choices", [])
                    if choices and "message" in choices[0]:
                        return choices[0]["message"].get("content", "")
                    return ""
            except Exception as exc:
                clean_msg = safe_provider_message("open-source", exc, self.api_token or "")
                raise ProviderError("open-source", clean_msg)

        # 2. Otherwise use Hugging Face router / inference API chat endpoint
        token = self.api_token or require_hf_token("hf-hosted")
        chat_url = "https://router.huggingface.co/hf-inference/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "MultimodalCaptionGenerator/0.1.0",
        }
        payload = {
            "model": model_id,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(chat_url, headers=headers, json=payload)
                if resp.status_code == 200:
                    res_json = resp.json()
                    choices = res_json.get("choices", [])
                    if choices and "message" in choices[0]:
                        return choices[0]["message"].get("content", "")
                    return ""

                if resp.status_code == 401:
                    raise ProviderConfigError("hf-hosted", "Invalid or missing Hugging Face API token.")
                if resp.status_code == 403:
                    raise ProviderConfigError("hf-hosted", "Hugging Face API token lacks permissions or access is forbidden.")
                if resp.status_code == 429:
                    raise ProviderError("hf-hosted", "Hugging Face rate limit exceeded.", retryable=True)

                if resp.status_code != 404:
                    clean_err = safe_provider_message("hf-hosted", Exception(resp.text), token)
                    raise ProviderError("hf-hosted", f"HF Chat HTTP {resp.status_code}: {clean_err}")

                # Fallback to direct model invocation only if /v1/chat/completions returns 404
                fallback_prompt = ""
                for msg in messages:
                    fallback_prompt += f"{msg.get('role', 'user')}: {msg.get('content', '')}\n"
                fallback_prompt += "assistant:\n"
                raw = self.post_model(
                    model_id=model_id,
                    json_payload={
                        "inputs": fallback_prompt,
                        "parameters": {
                            "max_new_tokens": max_tokens,
                            "temperature": temperature,
                            "return_full_text": False,
                        },
                    },
                )
                if isinstance(raw, list) and len(raw) > 0:
                    return raw[0].get("generated_text", "")
                elif isinstance(raw, dict) and "generated_text" in raw:
                    return raw["generated_text"]
                return str(raw)
        except ProviderError:
            raise
        except Exception as exc:
            clean_msg = safe_provider_message("hf-hosted", exc, token)
            raise ProviderError("hf-hosted", clean_msg)
