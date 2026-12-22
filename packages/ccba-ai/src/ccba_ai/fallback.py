"""Multi-Tier Failover Matrix & Fallback Router for CCBA AI Gateway.

Provides automatic cascade routing across 5 tiers:
- Tier 1 (Default): LiteLLM Server Spark (:8090)
- Tier 2 (Cloud Direct): Direct API calls via Cloud Provider Environment Variables
- Tier 3 (Antigravity CLI): Zero-config fallback via ``agy -p`` subprocess (~30-40s latency)
- Tier 4 (Local Offline, opt-in): Local Ollama daemon (`OLLAMA_URL` / `OLLAMA_HOST` / `CCBA_AI_ENABLE_OLLAMA=1`)
- Tier 5 (Deterministic Mock): In-memory mock engine for unit tests and offline CI
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from collections.abc import Callable, Iterator
from enum import Enum
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI, OpenAI

from ccba_ai.antigravity_provider import AntigravityCLIProvider
from ccba_ai.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from ccba_ai.copilot_provider import CopilotCLIProvider
from ccba_ai.mock_provider import MockProvider

logger = logging.getLogger("ccba_ai.fallback")

RETRYABLE_EXCEPTIONS = (APIConnectionError, APITimeoutError, CircuitBreakerOpenError)


class TierType(str, Enum):
    """Tier classification for LLM Failover Router."""

    TIER1_GATEWAY = "tier1_gateway"
    TIER2_CLOUD = "tier2_cloud"
    TIER3_CLI = "tier3_cli"
    TIER3_ANTIGRAVITY = "tier3_antigravity"
    TIER3_COPILOT = "tier3_copilot"
    TIER4_OLLAMA = "tier4_ollama"
    TIER5_MOCK = "tier5_mock"


def is_mock_mode_enabled() -> bool:
    """Check if mock mode is globally enabled via environment variables."""
    val = os.environ.get("CCBA_AI_MOCK", "").lower().strip()
    return val in ("1", "true", "yes", "on")


TIER_FALLBACK_MATRIX: dict[str, dict[str, str]] = {
    "gemini-4-neon-xhigh": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "gemini-4-neon-high": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "gemini-4-neon-medium": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-medium",
        TierType.TIER2_CLOUD.value: "gemini-2.5-flash",
        TierType.TIER3_COPILOT.value: "gpt-5.4-mini",
    },
    "gemini-4-neon-low": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-low",
        TierType.TIER2_CLOUD.value: "gemini-2.5-flash",
        TierType.TIER3_COPILOT.value: "gpt-5.4-mini",
    },
    "gemini-4-hydrogen-high": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "gemini-4-hydrogen-medium": {
        TierType.TIER1_GATEWAY.value: "gemini-3.5-flash-lite",
        TierType.TIER2_CLOUD.value: "gemini-2.5-flash",
        TierType.TIER3_COPILOT.value: "gpt-5.4-mini",
    },
    "gemini-4-hydrogen-low": {
        TierType.TIER1_GATEWAY.value: "gemini-3.5-flash-lite",
        TierType.TIER2_CLOUD.value: "gemini-2.5-flash",
        TierType.TIER3_COPILOT.value: "gpt-5.4-mini",
    },
    "claude-opus-5-5-high": {
        TierType.TIER1_GATEWAY.value: "claude-opus-5-5-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "claude-sonnet-5-5-high": {
        TierType.TIER1_GATEWAY.value: "claude-sonnet-5-5-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "gemini-4-carbon-high": {
        TierType.TIER1_GATEWAY.value: "gemini-4-hydrogen-high",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "claude-sonnet-5-5": {
        TierType.TIER1_GATEWAY.value: "claude-sonnet-5-5",
        TierType.TIER2_CLOUD.value: "gemini-2.5-pro",
        TierType.TIER3_COPILOT.value: "gpt-5.4",
    },
    "gemini-3.5-flash-lite": {
        TierType.TIER1_GATEWAY.value: "gemini-3.5-flash-lite",
        TierType.TIER2_CLOUD.value: "gemini-2.5-flash",
        TierType.TIER3_COPILOT.value: "gpt-5.4-mini",
    },
}


def _is_high_effort_request(req: str) -> bool:
    """Check if model string requests high reasoning effort."""
    return any(k in req for k in ("high", "reasoning", "pro", "o1", "o3"))


def map_model_for_tier(requested_model: str, tier: TierType, provider_type: str = "gemini") -> str:
    """Map standard model archetype alias to appropriate model name for target tier."""
    if tier == TierType.TIER5_MOCK:
        return requested_model or "mock-model"
    if tier == TierType.TIER4_OLLAMA:
        return (os.environ.get("OLLAMA_MODEL") or "").strip() or "qwen2.5-coder:7b"

    req = (requested_model or "").lower().strip()
    if req in TIER_FALLBACK_MATRIX and tier.value in TIER_FALLBACK_MATRIX[req]:
        if tier != TierType.TIER2_CLOUD or provider_type == "gemini":
            return TIER_FALLBACK_MATRIX[req][tier.value]

    is_high = _is_high_effort_request(req)
    if tier in (TierType.TIER3_COPILOT, TierType.TIER3_CLI) and any(
        k in req for k in ("gpt", "o1", "o3", "codex", "copilot")
    ):
        return "gpt-5.4" if is_high else "gpt-5.4-mini"

    if tier in (TierType.TIER3_ANTIGRAVITY, TierType.TIER3_CLI):
        if req.endswith(("-high", "-xhigh", "-medium", "-low", "-thinking")):
            return req
        return "gemini-4-hydrogen-high" if is_high else "gemini-4-hydrogen-medium"

    if tier == TierType.TIER3_COPILOT:
        return "gpt-5.4" if is_high else "gpt-5.4-mini"

    if tier == TierType.TIER2_CLOUD:
        if provider_type == "gemini":
            return "gemini-2.5-pro" if is_high else "gemini-2.5-flash"
        if provider_type == "groq":
            return (
                "deepseek-r1-distill-llama-70b"
                if (is_high or "deepseek" in req)
                else "llama-3.3-70b-versatile"
            )
        if provider_type == "openai":
            return "o3-mini" if is_high else "gpt-4o-mini"

    return requested_model


class TieredFallbackRouter:
    """Orchestrates multi-tier failover and graceful degradation across LLM providers."""

    def __init__(
        self,
        mock_provider: MockProvider | None = None,
        agy_provider: AntigravityCLIProvider | None = None,
        copilot_provider: CopilotCLIProvider | None = None,
        enable_fallback: bool = True,
        enable_mock_fallback: bool = False,
        mock_mode: bool | None = None,
    ) -> None:
        self.mock_provider = mock_provider or MockProvider()
        self.agy_provider = agy_provider
        self.copilot_provider = copilot_provider
        self.enable_fallback = enable_fallback
        self.mock_mode = mock_mode
        self.enable_mock_fallback = enable_mock_fallback or (
            mock_mode if mock_mode is not None else is_mock_mode_enabled()
        )
        self._sync_clients: dict[str, Any] = {}
        self._async_clients: dict[str, Any] = {}
        self._client_lock = threading.Lock()

    def get_tier2_config(self) -> dict[str, str] | None:
        """Discover available Cloud Direct provider configuration from environment."""
        # 1. Check Google Gemini
        g_val = os.environ.get("GEMINI_API_KEY", "").strip()
        if g_val:
            cfg: dict[str, str] = {}
            cfg["provider"] = "gemini"
            cfg["endpoint"] = (
                os.environ.get("GEMINI_BASE_URL") or ""
            ).strip() or "https://generativelanguage.googleapis.com/v1beta/openai/"
            cfg["secret"] = g_val
            cfg["default_model"] = "gemini-2.5-flash"
            return cfg

        # 2. Check Groq
        groq_val = os.environ.get("GROQ_API_KEY", "").strip()
        if groq_val:
            cfg = {}
            cfg["provider"] = "groq"
            cfg["endpoint"] = (
                os.environ.get("GROQ_BASE_URL") or ""
            ).strip() or "https://api.groq.com/openai/v1"
            cfg["secret"] = groq_val
            cfg["default_model"] = "llama-3.3-70b-versatile"
            return cfg

        # 3. Check OpenAI Direct (distinct from mock/placeholder)
        o_val = os.environ.get("OPENAI_API_KEY", "").strip()
        if o_val and not o_val.startswith("mock") and o_val != "fake":
            cfg = {}
            cfg["provider"] = "openai"
            cfg["endpoint"] = (
                os.environ.get("OPENAI_BASE_URL") or ""
            ).strip() or "https://api.openai.com/v1"
            cfg["secret"] = o_val
            cfg["default_model"] = "gpt-4o-mini"
            return cfg

        return None

    def _get_agy_provider(self) -> AntigravityCLIProvider | None:
        """Get or lazily create AntigravityCLIProvider.

        Returns None if explicitly disabled (agy_provider=False passed to __init__
        is not supported; simply don't set it).
        """
        if self.agy_provider is None:
            with self._client_lock:
                if self.agy_provider is None:
                    self.agy_provider = AntigravityCLIProvider()
        return self.agy_provider

    def _get_copilot_provider(self) -> CopilotCLIProvider | None:
        """Get or lazily create CopilotCLIProvider.

        Returns None if explicitly disabled.
        """
        if self.copilot_provider is None:
            with self._client_lock:
                if self.copilot_provider is None:
                    self.copilot_provider = CopilotCLIProvider()
        return self.copilot_provider

    def get_tier4_ollama_config(self) -> dict[str, str] | None:
        """Discover Local Ollama daemon configuration when explicitly opted in.

        Returns None by default when neither OLLAMA_URL/OLLAMA_HOST nor
        CCBA_AI_ENABLE_OLLAMA=1 is set, avoiding blind loopback probes on :11434
        now that production inference runs on vLLM + LiteLLM (:8090) (Issue #1122).
        Setting CCBA_AI_ENABLE_OLLAMA=0/false/no/off disables Tier 4 even if
        OLLAMA_URL or OLLAMA_HOST is present in the environment.
        """
        enable_flag = (os.environ.get("CCBA_AI_ENABLE_OLLAMA") or "").strip().lower()
        if enable_flag in ("0", "false", "no", "off"):
            return None

        raw_url = (os.environ.get("OLLAMA_URL") or "").strip() or (
            os.environ.get("OLLAMA_HOST") or ""
        ).strip()
        opt_in_enabled = enable_flag in ("1", "true", "yes", "on")

        if not raw_url:
            if not opt_in_enabled:
                return None
            ollama_url = "http://127.0.0.1:11434/v1"
        else:
            if not raw_url.lower().startswith(("http://", "https://")):
                raw_url = f"http://{raw_url}"
            stripped = raw_url.rstrip("/")
            ollama_url = stripped if stripped.endswith("/v1") else f"{stripped}/v1"

        cfg: dict[str, str] = {}
        cfg["provider"] = "ollama"
        cfg["endpoint"] = ollama_url
        cfg["secret"] = "ollama"
        cfg["default_model"] = (os.environ.get("OLLAMA_MODEL") or "").strip() or "qwen2.5-coder:7b"
        return cfg

    @staticmethod
    def _build_client_cache_key(
        tier: TierType, timeout: float, provider_cfg: dict[str, str] | None
    ) -> str:
        """Build client cache key incorporating endpoint, timeout, and hashed credential."""
        endpoint = provider_cfg.get("endpoint", "") if provider_cfg else ""
        val = provider_cfg.get("secret", "") if provider_cfg else ""
        fp = hashlib.sha256(val.encode("utf-8")).hexdigest()[:16] if val else ""
        return f"{tier.value}_{endpoint}_{timeout}_{fp}"

    def get_sync_client(
        self, tier: TierType, timeout: float = 30.0, provider_cfg: dict[str, str] | None = None
    ) -> Any:
        """Get or create cached OpenAI client for specified tier."""
        if tier == TierType.TIER5_MOCK:
            return self.mock_provider.sync_client

        cache_key = self._build_client_cache_key(tier, timeout, provider_cfg)
        with self._client_lock:
            if cache_key not in self._sync_clients and provider_cfg:
                val = provider_cfg["secret"]
                self._sync_clients[cache_key] = OpenAI(
                    base_url=provider_cfg["endpoint"],
                    api_key=val,
                    timeout=timeout,
                )
            return self._sync_clients.get(cache_key)

    def get_async_client(
        self, tier: TierType, timeout: float = 30.0, provider_cfg: dict[str, str] | None = None
    ) -> Any:
        """Get or create cached AsyncOpenAI client for specified tier."""
        if tier == TierType.TIER5_MOCK:
            return self.mock_provider.async_client

        cache_key = self._build_client_cache_key(tier, timeout, provider_cfg)
        with self._client_lock:
            if cache_key not in self._async_clients and provider_cfg:
                val = provider_cfg["secret"]
                self._async_clients[cache_key] = AsyncOpenAI(
                    base_url=provider_cfg["endpoint"],
                    api_key=val,
                    timeout=timeout,
                )
            return self._async_clients.get(cache_key)

    def is_tier_failover_exception(self, exc: Exception) -> bool:
        """Check whether caught exception triggers fallback to subsequent tier."""
        if isinstance(exc, RETRYABLE_EXCEPTIONS):
            return True
        if isinstance(exc, APIStatusError):
            if exc.status_code == 429:
                return True
            if exc.status_code == 400 and (
                "budget" in str(exc).lower() and "exceeded" in str(exc).lower()
            ):
                return True
            if exc.status_code >= 500:
                return True
        return False

    def _is_mock_active(self) -> bool:
        """Check whether mock mode is active for this router."""
        return self.mock_mode if self.mock_mode is not None else is_mock_mode_enabled()

    def _iter_cli_candidates(
        self, model: str, *, is_async: bool
    ) -> Iterator[tuple[str, Any, str, bool]]:
        """Yield Tier 3 CLI candidates ordered by Model-Family Affinity."""
        is_openai_affinity = any(
            k in (model or "").lower() for k in ("gpt", "o1", "o3", "codex", "copilot")
        )
        cli_order = ["copilot", "antigravity"] if is_openai_affinity else ["antigravity", "copilot"]
        for cli_name in cli_order:
            if cli_name == "copilot":
                copilot = self._get_copilot_provider()
                if copilot and copilot.is_available():
                    mapped = map_model_for_tier(model, TierType.TIER3_COPILOT)
                    cop_client: Any = copilot.async_client if is_async else copilot.sync_client
                    yield (f"Tier 3 (Copilot CLI: {mapped})", cop_client, mapped, False)
            elif cli_name == "antigravity":
                agy = self._get_agy_provider()
                if agy and agy.is_available():
                    mapped = map_model_for_tier(model, TierType.TIER3_ANTIGRAVITY)
                    agy_client: Any = agy.async_client if is_async else agy.sync_client
                    yield (f"Tier 3 (Antigravity CLI: {mapped})", agy_client, mapped, False)

    def _iter_fallback_candidates(
        self, model: str, timeout: float, *, is_async: bool
    ) -> Iterator[tuple[str, Any, str, bool]]:
        """Yield ordered failover steps (label, client_adapter, mapped_model, is_terminal_mock)."""
        client_getter = self.get_async_client if is_async else self.get_sync_client

        tier2_cfg = self.get_tier2_config()
        if tier2_cfg:
            mapped_t2 = map_model_for_tier(model, TierType.TIER2_CLOUD, tier2_cfg["provider"])
            c_t2 = client_getter(TierType.TIER2_CLOUD, timeout=timeout, provider_cfg=tier2_cfg)
            yield (f"Tier 2 ({tier2_cfg['provider']}: {mapped_t2})", c_t2, mapped_t2, False)

        yield from self._iter_cli_candidates(model, is_async=is_async)

        tier4_cfg = self.get_tier4_ollama_config()
        if tier4_cfg:
            mapped_t4 = map_model_for_tier(model, TierType.TIER4_OLLAMA)
            c_t4 = client_getter(
                TierType.TIER4_OLLAMA, timeout=min(timeout, 30.0), provider_cfg=tier4_cfg
            )
            yield (f"Tier 4 (Local Ollama: {mapped_t4})", c_t4, mapped_t4, False)

        if self.enable_mock_fallback:
            mock_c = self.mock_provider.async_client if is_async else self.mock_provider.sync_client
            yield ("Tier 5 (Mock Provider)", mock_c, model, True)

    def execute_sync(
        self,
        primary_fn: Callable[[], Any],
        model: str,
        timeout: float = 90.0,
        circuit_breaker: CircuitBreaker | None = None,
        fallback_fn_builder: Callable[[Any, str], Any] | None = None,
    ) -> Any:
        """Execute request with automatic multi-tier fallback cascade (sync)."""
        if self._is_mock_active():
            if fallback_fn_builder:
                return fallback_fn_builder(self.mock_provider.sync_client, model)
            return primary_fn()

        try:
            return primary_fn()
        except Exception as primary_exc:
            if not self.enable_fallback or not self.is_tier_failover_exception(primary_exc):
                raise
            logger.warning(
                f"[ccba-ai] Primary Gateway (Tier 1) connection failed: {primary_exc}. Attempting multi-tier failover..."
            )
            if fallback_fn_builder:
                for label, client, mapped, is_mock_tier in self._iter_fallback_candidates(
                    model, timeout, is_async=False
                ):
                    try:
                        logger.info(f"[ccba-ai] Failing over to {label}...")
                        return fallback_fn_builder(client, mapped)
                    except Exception as tier_exc:
                        if is_mock_tier:
                            raise
                        logger.warning(f"[ccba-ai] {label} failed: {tier_exc}")
            raise primary_exc

    async def execute_async(
        self,
        primary_coro_fn: Callable[[], Any],
        model: str,
        timeout: float = 90.0,
        circuit_breaker: CircuitBreaker | None = None,
        fallback_coro_builder: Callable[[Any, str], Any] | None = None,
    ) -> Any:
        """Execute request with automatic multi-tier fallback cascade (async)."""
        if self._is_mock_active():
            if fallback_coro_builder:
                return await fallback_coro_builder(self.mock_provider.async_client, model)
            return await primary_coro_fn()

        try:
            return await primary_coro_fn()
        except Exception as primary_exc:
            if not self.enable_fallback or not self.is_tier_failover_exception(primary_exc):
                raise
            logger.warning(
                f"[ccba-ai] Primary Gateway (Tier 1) async connection failed: {primary_exc}. Attempting multi-tier failover..."
            )
            if fallback_coro_builder:
                for label, client, mapped, is_mock_tier in self._iter_fallback_candidates(
                    model, timeout, is_async=True
                ):
                    try:
                        logger.info(f"[ccba-ai] Failing over to {label}...")
                        return await fallback_coro_builder(client, mapped)
                    except Exception as tier_exc:
                        if is_mock_tier:
                            raise
                        logger.warning(f"[ccba-ai] {label} async failed: {tier_exc}")
            raise primary_exc
