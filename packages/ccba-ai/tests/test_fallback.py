"""Unit tests for TieredFallbackRouter in ccba_ai.fallback."""

from unittest.mock import MagicMock, patch

import pytest
from openai import APIConnectionError

from ccba_ai import AIClient, AsyncAIClient
from ccba_ai.circuit_breaker import CircuitBreaker
from ccba_ai.fallback import (
    TIER_FALLBACK_MATRIX,
    TieredFallbackRouter,
    TierType,
    map_model_for_tier,
)


def test_map_model_for_tier():
    """Verify map_model_for_tier correctly translates model names."""
    assert "gpt-oss-120b" not in TIER_FALLBACK_MATRIX

    # Tier 5 Mock
    assert map_model_for_tier("tier-fast", TierType.TIER5_MOCK) == "tier-fast"

    # Tier 4 Ollama
    with patch.dict("os.environ", {"OLLAMA_MODEL": "custom-ollama:latest"}):
        assert map_model_for_tier("tier-fast", TierType.TIER4_OLLAMA) == "custom-ollama:latest"

    # Tier 2 Cloud (Gemini)
    assert map_model_for_tier("tier-fast", TierType.TIER2_CLOUD, "gemini") == "gemini-2.5-flash"
    assert (
        map_model_for_tier("gemini-4-hydrogen-high", TierType.TIER2_CLOUD, "gemini")
        == "gemini-2.5-pro"
    )

    # Tier 2 Cloud (Groq)
    assert (
        map_model_for_tier("tier-fast", TierType.TIER2_CLOUD, "groq") == "llama-3.3-70b-versatile"
    )
    assert (
        map_model_for_tier("deepseek-r1", TierType.TIER2_CLOUD, "groq")
        == "deepseek-r1-distill-llama-70b"
    )

    # Tier 2 Cloud (OpenAI)
    assert map_model_for_tier("tier-fast", TierType.TIER2_CLOUD, "openai") == "gpt-4o-mini"
    assert map_model_for_tier("reasoning-model", TierType.TIER2_CLOUD, "openai") == "o3-mini"

    # Tier 3 CLI (Copilot)
    assert map_model_for_tier("gpt-4o-mini", TierType.TIER3_COPILOT) == "gpt-5.4-mini"
    assert map_model_for_tier("gpt-4o-high", TierType.TIER3_COPILOT) == "gpt-5.4"
    assert map_model_for_tier("o1-preview", TierType.TIER3_COPILOT) == "gpt-5.4"

    # Tier 3 CLI (Antigravity)
    assert map_model_for_tier("tier-fast", TierType.TIER3_ANTIGRAVITY) == "gemini-4-hydrogen-medium"
    assert (
        map_model_for_tier("gemini-4-hydrogen-high", TierType.TIER3_ANTIGRAVITY)
        == "gemini-4-hydrogen-high"
    )
    assert (
        map_model_for_tier("gemini-4-neon-xhigh", TierType.TIER3_ANTIGRAVITY)
        == "gemini-4-neon-xhigh"
    )
    assert (
        map_model_for_tier("gemini-4-neon-medium", TierType.TIER3_ANTIGRAVITY)
        == "gemini-4-neon-medium"
    )
    assert (
        map_model_for_tier("gemini-4-neon-high", TierType.TIER1_GATEWAY) == "gemini-4-hydrogen-high"
    )
    assert (
        map_model_for_tier("gemini-4-carbon-high", TierType.TIER1_GATEWAY)
        == "gemini-4-hydrogen-high"
    )
    assert map_model_for_tier("claude-sonnet-5-5", TierType.TIER1_GATEWAY) == "claude-sonnet-5-5"
    assert (
        map_model_for_tier("gemini-3.5-flash-lite", TierType.TIER1_GATEWAY)
        == "gemini-3.5-flash-lite"
    )
    assert map_model_for_tier("gemini-4-neon-medium", TierType.TIER3_COPILOT) == "gpt-5.4-mini"
    assert (
        map_model_for_tier("gemini-4-hydrogen-medium", TierType.TIER1_GATEWAY)
        == "gemini-3.5-flash-lite"
    )
    assert (
        map_model_for_tier("gemini-4-hydrogen-low", TierType.TIER1_GATEWAY)
        == "gemini-3.5-flash-lite"
    )


def test_fallback_to_tier2_cloud_sync():
    """Test sync AIClient falls back to Tier 2 when Tier 1 connection fails."""
    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    # Simulate Tier 2 available with Gemini
    mock_tier2_cfg = {
        "provider": "gemini",
        "endpoint": "https://fake.gemini/v1",
        "secret": "test-key-direct",
        "default_model": "gemini-2.5-flash",
    }

    # Mock tier 2 client
    mock_tier2_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Response from Tier 2 Gemini Cloud"
    mock_tier2_client.chat.completions.create.return_value = mock_response

    with patch.object(router, "get_tier2_config", return_value=mock_tier2_cfg):
        with patch.object(router, "get_sync_client", return_value=mock_tier2_client):
            client = AIClient(
                base_url="http://spark.gateway:8090/v1",
                api_key="spark-key",
                fallback_router=router,
                max_retries=0,
                mock_mode=False,
            )

            # Primary client fails with APIConnectionError
            with patch.object(
                client._client.chat.completions,
                "create",
                side_effect=APIConnectionError(request=MagicMock()),
            ):
                reply = client.chat("Test fallback to Tier 2")
                assert reply == "Response from Tier 2 Gemini Cloud"


def test_fallback_to_tier3_ollama_sync():
    """Test sync AIClient falls back to Tier 3 Ollama when Tier 1 and 2 fail."""
    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    mock_tier3_cfg = {
        "provider": "ollama",
        "endpoint": "http://127.0.0.1:11434/v1",
        "secret": "ollama",
        "default_model": "qwen2.5-coder:7b",
    }

    mock_tier3_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Response from Tier 3 Local Ollama"
    mock_tier3_client.chat.completions.create.return_value = mock_response

    # Tier 2 has no keys, Tier 3 Antigravity & Copilot skipped, Tier 4 Ollama is configured
    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_agy_provider", return_value=None):
            with patch.object(router, "_get_copilot_provider", return_value=None):
                with patch.object(router, "get_tier4_ollama_config", return_value=mock_tier3_cfg):
                    with patch.object(router, "get_sync_client", return_value=mock_tier3_client):
                        client = AIClient(
                            base_url="http://spark.gateway:8090/v1",
                            api_key="spark-key",
                            fallback_router=router,
                            max_retries=0,
                            mock_mode=False,
                        )

                        with patch.object(
                            client._client.chat.completions,
                            "create",
                            side_effect=APIConnectionError(request=MagicMock()),
                        ):
                            reply = client.chat("Test fallback to Tier 4 Ollama")
                            assert reply == "Response from Tier 3 Local Ollama"


def test_fallback_to_tier5_mock_when_enabled():
    """Test AIClient falls back to Tier 5 Mock Provider when all live tiers fail."""
    router = TieredFallbackRouter(enable_fallback=True, enable_mock_fallback=True, mock_mode=False)

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_agy_provider", return_value=None):
            with patch.object(router, "_get_copilot_provider", return_value=None):
                with patch.object(router, "get_tier4_ollama_config", return_value=None):
                    client = AIClient(
                        base_url="http://spark.gateway:8090/v1",
                        api_key="spark-key",
                        fallback_router=router,
                        max_retries=0,
                        mock_mode=False,
                    )

                    with patch.object(
                        client._client.chat.completions,
                        "create",
                        side_effect=APIConnectionError(request=MagicMock()),
                    ):
                        reply = client.chat("Test fallback to Tier 5")
                        assert "[MOCK:" in reply


@pytest.mark.asyncio
async def test_async_fallback_to_tier2():
    """Test async AIClient falls back to Tier 2 when primary fails."""
    from unittest.mock import AsyncMock

    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    mock_tier2_cfg = {
        "provider": "gemini",
        "endpoint": "https://fake.gemini/v1",
        "secret": "test-key-direct",
        "default_model": "gemini-2.5-flash",
    }

    mock_tier2_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Async response from Tier 2 Cloud"
    mock_tier2_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch.object(router, "get_tier2_config", return_value=mock_tier2_cfg):
        with patch.object(router, "get_async_client", return_value=mock_tier2_client):
            client = AsyncAIClient(
                base_url="http://spark.gateway:8090/v1",
                api_key="spark-key",
                fallback_router=router,
                max_retries=0,
                mock_mode=False,
            )

            with patch.object(
                client._client.chat.completions,
                "create",
                new_callable=AsyncMock,
                side_effect=APIConnectionError(request=MagicMock()),
            ):
                reply = await client.chat("Test async fallback")
                assert reply == "Async response from Tier 2 Cloud"


def test_circuit_breaker_triggers_fallback():
    """Test that an OPEN CircuitBreaker triggers failover instead of failing completely."""
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=60.0)
    cb.record_failure()
    assert cb.allow_request() is False

    router = TieredFallbackRouter(enable_fallback=True, enable_mock_fallback=True, mock_mode=False)

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_agy_provider", return_value=None):
            with patch.object(router, "_get_copilot_provider", return_value=None):
                with patch.object(router, "get_tier4_ollama_config", return_value=None):
                    client = AIClient(
                        base_url="http://spark.gateway:8090/v1",
                        api_key="spark-key",
                        circuit_breaker=cb,
                        fallback_router=router,
                        mock_mode=False,
                    )
                    # Circuit breaker is open on Tier 1 -> falls back to mock
                    reply = client.chat("Test circuit breaker fallback")
                    assert "[MOCK:" in reply


def test_fallback_to_tier3_copilot_sync():
    """Test sync AIClient falls back to Tier 3 Copilot CLI when model has OpenAI affinity."""
    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    mock_copilot = MagicMock()
    mock_copilot.is_available.return_value = True
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Response from Copilot CLI"
    mock_copilot.sync_client.chat.completions.create.return_value = mock_response

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_copilot_provider", return_value=mock_copilot):
            with patch.object(router, "_get_agy_provider", return_value=None):
                client = AIClient(
                    base_url="http://spark.gateway:8090/v1",
                    api_key="spark-key",
                    fallback_router=router,
                    max_retries=0,
                    mock_mode=False,
                )

                with patch.object(
                    client._client.chat.completions,
                    "create",
                    side_effect=APIConnectionError(request=MagicMock()),
                ):
                    reply = client.chat("Explain quantum computing", model="gpt-4o")
                    assert reply == "Response from Copilot CLI"
                    mock_copilot.sync_client.chat.completions.create.assert_called_once()


def test_fallback_to_tier3_antigravity_sync():
    """Test sync AIClient falls back to Tier 3 Antigravity CLI when model has Gemini affinity."""
    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    mock_agy = MagicMock()
    mock_agy.is_available.return_value = True
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Response from Antigravity CLI"
    mock_agy.sync_client.chat.completions.create.return_value = mock_response

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_copilot_provider", return_value=None):
            with patch.object(router, "_get_agy_provider", return_value=mock_agy):
                client = AIClient(
                    base_url="http://spark.gateway:8090/v1",
                    api_key="spark-key",
                    fallback_router=router,
                    max_retries=0,
                    mock_mode=False,
                )

                with patch.object(
                    client._client.chat.completions,
                    "create",
                    side_effect=APIConnectionError(request=MagicMock()),
                ):
                    reply = client.chat("Explain relativity", model="gemini-4-hydrogen-medium")
                    assert reply == "Response from Antigravity CLI"
                    mock_agy.sync_client.chat.completions.create.assert_called_once()


def test_tier3_cross_cli_failover():
    """Test Cross-CLI failover when primary CLI in affinity order fails."""
    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    # Copilot CLI fails
    mock_copilot = MagicMock()
    mock_copilot.is_available.return_value = True
    mock_copilot.sync_client.chat.completions.create.side_effect = RuntimeError(
        "Copilot quota exceeded"
    )

    # Antigravity CLI succeeds
    mock_agy = MagicMock()
    mock_agy.is_available.return_value = True
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Recovered via Antigravity CLI"
    mock_agy.sync_client.chat.completions.create.return_value = mock_response

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_copilot_provider", return_value=mock_copilot):
            with patch.object(router, "_get_agy_provider", return_value=mock_agy):
                client = AIClient(
                    base_url="http://spark.gateway:8090/v1",
                    api_key="spark-key",
                    fallback_router=router,
                    max_retries=0,
                    mock_mode=False,
                )

                with patch.object(
                    client._client.chat.completions,
                    "create",
                    side_effect=APIConnectionError(request=MagicMock()),
                ):
                    # gpt model -> tries copilot first (fails), then antigravity (succeeds)
                    reply = client.chat("Test failover", model="gpt-5.4-mini")
                    assert reply == "Recovered via Antigravity CLI"
                    mock_copilot.sync_client.chat.completions.create.assert_called_once()
                    mock_agy.sync_client.chat.completions.create.assert_called_once()


@pytest.mark.asyncio
async def test_async_fallback_to_tier3_copilot():
    """Test async AIClient falls back to Tier 3 Copilot CLI."""
    from unittest.mock import AsyncMock

    router = TieredFallbackRouter(enable_fallback=True, mock_mode=False)

    mock_copilot = MagicMock()
    mock_copilot.is_available.return_value = True
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = "Async response from Copilot CLI"
    mock_copilot.async_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch.object(router, "get_tier2_config", return_value=None):
        with patch.object(router, "_get_copilot_provider", return_value=mock_copilot):
            with patch.object(router, "_get_agy_provider", return_value=None):
                client = AsyncAIClient(
                    base_url="http://spark.gateway:8090/v1",
                    api_key="spark-key",
                    fallback_router=router,
                    max_retries=0,
                    mock_mode=False,
                )

                with patch.object(
                    client._client.chat.completions,
                    "create",
                    new_callable=AsyncMock,
                    side_effect=APIConnectionError(request=MagicMock()),
                ):
                    reply = await client.chat("Async copilot test", model="gpt-4o")
                    assert reply == "Async response from Copilot CLI"


def test_is_tier_failover_exception_status_codes():
    """Verify is_tier_failover_exception correctly triggers for 429, 400 budget_exceeded, and >= 500."""
    import httpx
    import openai

    router = TieredFallbackRouter()
    req = httpx.Request("POST", "http://localhost:8090/v1/chat/completions")

    # 1. HTTP 429 Rate Limit
    resp_429 = httpx.Response(
        429, request=req, text='{"error": {"message": "Rate limit exceeded", "type": "rate_limit"}}'
    )
    exc_429 = openai.APIStatusError(message="rate_limit", response=resp_429, body={})
    assert router.is_tier_failover_exception(exc_429) is True

    # 2. HTTP 400 budget_exceeded
    resp_400_budget = httpx.Response(
        400,
        request=req,
        text='{"error": {"message": "Budget has been exceeded!", "type": "budget_exceeded"}}',
    )
    exc_400_budget = openai.APIStatusError(
        message="budget_exceeded", response=resp_400_budget, body={}
    )
    assert router.is_tier_failover_exception(exc_400_budget) is True

    # 2b. HTTP 400 raw LiteLLM message (no budget_exceeded type)
    resp_400_raw_budget = httpx.Response(
        400,
        request=req,
        text='{"error": {"message": "Budget has been exceeded! Current cost: 5.01, Max budget: 5.0"}}',
    )
    exc_400_raw_budget = openai.APIStatusError(
        message="Budget has been exceeded!", response=resp_400_raw_budget, body={}
    )
    assert router.is_tier_failover_exception(exc_400_raw_budget) is True

    # 3. HTTP 400 normal bad request (should NOT trigger failover)
    resp_400_other = httpx.Response(
        400, request=req, text='{"error": {"message": "Invalid model parameter"}}'
    )
    exc_400_other = openai.APIStatusError(
        message="invalid_request_error", response=resp_400_other, body={}
    )
    assert router.is_tier_failover_exception(exc_400_other) is False

    # 4. HTTP 5xx Server Errors
    for code in (500, 502, 503, 504):
        resp_5xx = httpx.Response(code, request=req, text=f'{{"error": "Server Error {code}"}}')
        exc_5xx = openai.APIStatusError(message=f"error_{code}", response=resp_5xx, body={})
        assert router.is_tier_failover_exception(exc_5xx) is True


def test_tier4_ollama_config_normalizes_scheme_trailing_slash_and_whitespace() -> None:
    """Verify OLLAMA_URL/OLLAMA_HOST normalization prevents /v1/v1 and missing http:// scheme."""
    router = TieredFallbackRouter()
    base_ollama_env = {
        "OLLAMA_URL": "",
        "OLLAMA_HOST": "",
        "CCBA_AI_ENABLE_OLLAMA": "",
        "OLLAMA_MODEL": "",
    }

    with patch.dict(
        "os.environ",
        {**base_ollama_env, "OLLAMA_URL": "http://127.0.0.1:11434/v1/"},
        clear=False,
    ):
        cfg = router.get_tier4_ollama_config()
        assert cfg is not None
        assert cfg["endpoint"] == "http://127.0.0.1:11434/v1"

    with patch.dict(
        "os.environ",
        {**base_ollama_env, "OLLAMA_HOST": "127.0.0.1:11434"},
        clear=False,
    ):
        cfg = router.get_tier4_ollama_config()
        assert cfg is not None
        assert cfg["endpoint"] == "http://127.0.0.1:11434/v1"

    with patch.dict(
        "os.environ",
        {**base_ollama_env, "OLLAMA_URL": "   "},
        clear=False,
    ):
        cfg = router.get_tier4_ollama_config()
        assert cfg is None

    with patch.dict(
        "os.environ",
        {**base_ollama_env, "CCBA_AI_ENABLE_OLLAMA": "1"},
        clear=False,
    ):
        cfg = router.get_tier4_ollama_config()
        assert cfg is not None
        assert cfg["endpoint"] == "http://127.0.0.1:11434/v1"
        assert cfg["default_model"] == "qwen2.5-coder:7b"

    with patch.dict(
        "os.environ",
        {
            **base_ollama_env,
            "OLLAMA_URL": "HTTP://127.0.0.1:11434/v1/",
            "OLLAMA_MODEL": "   ",
        },
        clear=False,
    ):
        cfg = router.get_tier4_ollama_config()
        assert cfg is not None
        assert cfg["endpoint"] == "HTTP://127.0.0.1:11434/v1"
        assert cfg["default_model"] == "qwen2.5-coder:7b"
        assert map_model_for_tier("tier-fast", TierType.TIER4_OLLAMA) == "qwen2.5-coder:7b"

    with patch.dict(
        "os.environ",
        {"GEMINI_API_KEY": "gk-test", "GEMINI_BASE_URL": "  "},
        clear=False,
    ):
        cfg2 = router.get_tier2_config()
        assert cfg2 is not None
        assert cfg2["endpoint"] == "https://generativelanguage.googleapis.com/v1beta/openai/"


def test_tier4_ollama_skipped_in_default_failover_without_opt_in() -> None:
    """Issue #1122: Default failover chain omits Tier 4 Ollama unless explicitly configured."""
    router = TieredFallbackRouter(enable_fallback=True, enable_mock_fallback=False)
    clean_env = {
        "OLLAMA_URL": "",
        "OLLAMA_HOST": "",
        "CCBA_AI_ENABLE_OLLAMA": "",
        "OLLAMA_MODEL": "",
        "GEMINI_API_KEY": "",
        "GROQ_API_KEY": "",
        "OPENAI_API_KEY": "",
    }
    with (
        patch.dict("os.environ", clean_env, clear=False),
        patch.object(router, "_iter_cli_candidates", return_value=iter(())),
    ):
        sync_labels = [
            label
            for label, _, _, _ in router._iter_fallback_candidates(
                "tier-fast", 30.0, is_async=False
            )
        ]
        async_labels = [
            label
            for label, _, _, _ in router._iter_fallback_candidates("tier-fast", 30.0, is_async=True)
        ]
        assert not any("Ollama" in label for label in sync_labels)
        assert not any("Ollama" in label for label in async_labels)

    for opt_out_value in ("0", "false", "no", "off"):
        explicit_disable_env = {
            **clean_env,
            "OLLAMA_URL": "http://127.0.0.1:11434/v1",
            "CCBA_AI_ENABLE_OLLAMA": opt_out_value,
        }
        with patch.dict("os.environ", explicit_disable_env, clear=False):
            assert router.get_tier4_ollama_config() is None

    opt_in_env = {**clean_env, "CCBA_AI_ENABLE_OLLAMA": "1"}
    with (
        patch.dict("os.environ", opt_in_env, clear=False),
        patch.object(router, "_iter_cli_candidates", return_value=iter(())),
    ):
        opt_in_labels = [
            label
            for label, _, _, _ in router._iter_fallback_candidates(
                "tier-fast", 30.0, is_async=False
            )
        ]
        assert any("Ollama" in label for label in opt_in_labels)


def test_client_cache_respects_rotated_secret_key() -> None:
    """Verify rotating API secret returns a fresh client instead of reusing revoked key."""
    router = TieredFallbackRouter()
    cfg_old = {
        "provider": "gemini",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "secret": "old-revoked-key",
        "default_model": "gemini-2.5-flash",
    }
    cfg_new = {**cfg_old, "secret": "new-rotated-key"}

    c_old = router.get_sync_client(TierType.TIER2_CLOUD, timeout=30.0, provider_cfg=cfg_old)
    c_new = router.get_sync_client(TierType.TIER2_CLOUD, timeout=30.0, provider_cfg=cfg_new)
    assert c_old is not c_new
    assert c_new.api_key == "new-rotated-key"

    ac_old = router.get_async_client(TierType.TIER2_CLOUD, timeout=30.0, provider_cfg=cfg_old)
    ac_new = router.get_async_client(TierType.TIER2_CLOUD, timeout=30.0, provider_cfg=cfg_new)
    assert ac_old is not ac_new
    assert ac_new.api_key == "new-rotated-key"
