"""Configurable LLM provider module for Daily Brew (Gemini & Groq).

Reads credentials and model settings from environment/.env, invokes the
configured provider with timeouts and error handling, and returns actual
provider-reported token counts alongside the response text.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import httpx
from dotenv import load_dotenv

# Load .env from project root if present without overriding explicit env vars.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env", override=False)

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash-lite",
    "groq": "openai/gpt-oss-20b",
}

# Published API pricing in USD per 1,000,000 tokens.
# Pricing date: 2026-12 (verified standard list pricing for low-cost tiers).
MODEL_PRICING_USD_PER_M: dict[str, dict[str, object]] = {
    "gemini-2.5-flash-lite": {
        "provider": "gemini",
        "input_per_m": 0.10,
        "output_per_m": 0.40,
        "pricing_date": "2026-12",
    },
    "gemini-2.0-flash": {
        "provider": "gemini",
        "input_per_m": 0.10,
        "output_per_m": 0.40,
        "pricing_date": "2026-12",
    },
    "gemini-2.0-flash-lite": {
        "provider": "gemini",
        "input_per_m": 0.075,
        "output_per_m": 0.30,
        "pricing_date": "2026-12",
    },
    "gemini-2.5-flash": {
        "provider": "gemini",
        "input_per_m": 0.30,
        "output_per_m": 2.50,
        "pricing_date": "2026-12",
    },
    "openai/gpt-oss-20b": {
        "provider": "groq",
        "input_per_m": 0.17,
        "output_per_m": 0.36,
        "pricing_date": "2026-12",
    },
    "openai/gpt-oss-120b": {
        "provider": "groq",
        "input_per_m": 0.33,
        "output_per_m": 0.71,
        "pricing_date": "2026-12",
    },
    "llama-3.1-8b-instant": {
        "provider": "groq",
        "input_per_m": 0.05,
        "output_per_m": 0.08,
        "pricing_date": "2026-03",
    },
    "llama-3.3-70b-versatile": {
        "provider": "groq",
        "input_per_m": 0.59,
        "output_per_m": 0.79,
        "pricing_date": "2026-03",
    },
}


class LLMProviderError(Exception):
    """Base safe exception raised when an LLM provider call fails."""

    def __init__(self, message: str, error_code: str = "provider_error") -> None:
        super().__init__(message)
        self.safe_message = message
        self.error_code = error_code


class LLMConfigError(LLMProviderError):
    """Raised when provider configuration or API key is missing/invalid."""


class LLMAuthError(LLMProviderError):
    """Raised when the provider rejects the API key."""


class LLMRateLimitError(LLMProviderError):
    """Raised when the provider rate limit (HTTP 429) is exceeded."""

    def __init__(
        self,
        message: str,
        error_code: str = "rate_limit",
        retry_after_s: Optional[float] = None,
    ) -> None:
        super().__init__(message, error_code=error_code)
        self.retry_after_s = retry_after_s


class LLMTimeoutError(LLMProviderError):
    """Raised when the provider request times out."""


class LLMNetworkError(LLMProviderError):
    """Raised on network or transport failure."""


@dataclass(frozen=True)
class ProviderConfig:
    """Resolved runtime configuration for the active LLM provider."""

    provider: str
    model: str
    api_key: str
    usd_to_inr: float
    timeout_s: float


def get_provider_config() -> ProviderConfig:
    """Read current provider configuration from environment variables."""
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower() or "gemini"
    if provider not in ("gemini", "groq"):
        provider = "gemini"

    model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS[provider]
    if provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
    else:
        api_key = os.getenv("GROQ_API_KEY", "").strip()

    raw_rate = os.getenv("USD_TO_INR", "86.0").strip()
    try:
        usd_to_inr = float(raw_rate)
        if usd_to_inr <= 0:
            usd_to_inr = 86.0
    except ValueError:
        usd_to_inr = 86.0

    raw_timeout = os.getenv("LLM_TIMEOUT_S", "25.0").strip()
    try:
        timeout_s = max(3.0, float(raw_timeout))
    except ValueError:
        timeout_s = 25.0

    return ProviderConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        usd_to_inr=usd_to_inr,
        timeout_s=timeout_s,
    )


def get_model_pricing(model: Optional[str] = None, provider: Optional[str] = None) -> dict[str, object]:
    """Return pricing metadata for cost calculation."""
    cfg = get_provider_config()
    resolved_model = (model or cfg.model).strip()
    resolved_provider = (provider or cfg.provider).strip().lower()

    if resolved_model in MODEL_PRICING_USD_PER_M:
        entry = dict(MODEL_PRICING_USD_PER_M[resolved_model])
        entry["model"] = resolved_model
        entry["usd_to_inr"] = cfg.usd_to_inr
        return entry

    # Fallback to default low-cost tier for the selected provider.
    fallback_model = DEFAULT_MODELS.get(resolved_provider, "gemini-2.5-flash-lite")
    entry = dict(MODEL_PRICING_USD_PER_M[fallback_model])
    entry["model"] = resolved_model
    entry["pricing_note"] = f"Fallback rate from {fallback_model}"
    entry["usd_to_inr"] = cfg.usd_to_inr
    return entry


def calculate_cost_inr(
    input_tokens: Optional[int],
    output_tokens: Optional[int],
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> float:
    """Compute cost in INR using exact formula from assignment spec."""
    if input_tokens is None or output_tokens is None:
        return 0.0
    pricing = get_model_pricing(model=model, provider=provider)
    in_price = float(pricing["input_per_m"])
    out_price = float(pricing["output_per_m"])
    usd_to_inr = float(pricing["usd_to_inr"])
    cost_usd = ((input_tokens * in_price) + (output_tokens * out_price)) / 1_000_000.0
    return round(cost_usd * usd_to_inr, 6)


def _call_gemini(system: str, user: str, cfg: ProviderConfig) -> Tuple[str, Optional[int], Optional[int]]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 450,
        },
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": cfg.api_key,
    }
    try:
        with httpx.Client(timeout=cfg.timeout_s) as client:
            resp = client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError(
            "Brew Buddy took too long to respond. Please try again in a moment.",
            error_code="timeout",
        ) from exc
    except httpx.RequestError as exc:
        raise LLMNetworkError(
            "Unable to reach the AI service right now. Please try again shortly.",
            error_code="network_error",
        ) from exc

    if resp.status_code in (401, 403):
        raise LLMAuthError(
            "AI service authentication failed. Please check the configured API key.",
            error_code="invalid_api_key",
        )
    if resp.status_code == 429:
        raw_retry = resp.headers.get("retry-after")
        try:
            retry_after = float(raw_retry) if raw_retry else None
        except ValueError:
            retry_after = None
        raise LLMRateLimitError(
            "Brew Buddy is receiving too many requests right now. Please wait a moment and retry.",
            error_code="rate_limit",
            retry_after_s=retry_after,
        )
    if resp.status_code >= 400:
        raise LLMProviderError(
            "The AI service returned an unexpected error. Please try again.",
            error_code=f"http_{resp.status_code}",
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMProviderError(
            "Received an unreadable response from the AI service.",
            error_code="invalid_json_response",
        ) from exc

    candidates = data.get("candidates") or []
    answer_parts: list[str] = []
    if candidates and isinstance(candidates, list):
        content = candidates[0].get("content") or {}
        for part in content.get("parts") or []:
            text = part.get("text")
            if isinstance(text, str):
                answer_parts.append(text)

    answer_text = "".join(answer_parts).strip()
    if not answer_text:
        raise LLMProviderError(
            "Brew Buddy returned an empty response. Please rephrase your question.",
            error_code="empty_response",
        )

    usage = data.get("usageMetadata") or {}
    raw_in = usage.get("promptTokenCount")
    raw_out = usage.get("candidatesTokenCount")
    tok_in = int(raw_in) if isinstance(raw_in, int) else None
    tok_out = int(raw_out) if isinstance(raw_out, int) else None
    return answer_text, tok_in, tok_out


def _call_groq(system: str, user: str, cfg: ProviderConfig) -> Tuple[str, Optional[int], Optional[int]]:
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": cfg.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "max_tokens": 800,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg.api_key}",
    }
    try:
        with httpx.Client(timeout=cfg.timeout_s) as client:
            resp = client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError(
            "Brew Buddy took too long to respond. Please try again in a moment.",
            error_code="timeout",
        ) from exc
    except httpx.RequestError as exc:
        raise LLMNetworkError(
            "Unable to reach the AI service right now. Please try again shortly.",
            error_code="network_error",
        ) from exc

    if resp.status_code in (401, 403):
        raise LLMAuthError(
            "AI service authentication failed. Please check the configured API key.",
            error_code="invalid_api_key",
        )
    if resp.status_code == 429:
        raw_retry = resp.headers.get("retry-after")
        try:
            retry_after = float(raw_retry) if raw_retry else None
        except ValueError:
            retry_after = None
        raise LLMRateLimitError(
            "Brew Buddy is receiving too many requests right now. Please wait a moment and retry.",
            error_code="rate_limit",
            retry_after_s=retry_after,
        )
    if resp.status_code >= 400:
        raise LLMProviderError(
            "The AI service returned an unexpected error. Please try again.",
            error_code=f"http_{resp.status_code}",
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMProviderError(
            "Received an unreadable response from the AI service.",
            error_code="invalid_json_response",
        ) from exc

    choices = data.get("choices") or []
    answer_text = ""
    if choices and isinstance(choices, list):
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            answer_text = content.strip()

    if not answer_text:
        raise LLMProviderError(
            "Brew Buddy returned an empty response. Please rephrase your question.",
            error_code="empty_response",
        )

    usage = data.get("usage") or {}
    raw_in = usage.get("prompt_tokens")
    raw_out = usage.get("completion_tokens")
    tok_in = int(raw_in) if isinstance(raw_in, int) else None
    tok_out = int(raw_out) if isinstance(raw_out, int) else None
    return answer_text, tok_in, tok_out


def call_llm(system: str, user: str) -> Tuple[str, Optional[int], Optional[int]]:
    """Call the configured LLM provider and return (answer_text, input_tokens, output_tokens)."""
    cfg = get_provider_config()
    if not cfg.api_key:
        env_var = "GEMINI_API_KEY" if cfg.provider == "gemini" else "GROQ_API_KEY"
        raise LLMConfigError(
            f"AI assistant is not configured yet ({env_var} is missing in .env).",
            error_code="missing_api_key",
        )

    if cfg.provider == "groq":
        return _call_groq(system, user, cfg)
    return _call_gemini(system, user, cfg)
