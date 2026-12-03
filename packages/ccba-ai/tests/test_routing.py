"""Unit tests for ModelArchetype and choose_model in ccba_ai.routing."""

from ccba_ai.routing import ModelArchetype, choose_model


def test_model_archetype_constants() -> None:
    """Verify all archetype constants are non-empty valid strings."""
    assert ModelArchetype.OCR == "ocr-primary"
    assert ModelArchetype.OCR_FALLBACK == "ocr-fallback"
    assert ModelArchetype.OCR_TIER4 == "ocr-tier4"
    assert ModelArchetype.STANDARD == "gemini-4-hydrogen-medium"
    assert ModelArchetype.STANDARD_MEDIUM == "gemini-4-hydrogen-medium"
    assert ModelArchetype.REASONING == "gemini-4-hydrogen-high"
    assert not hasattr(ModelArchetype, "GEMINI_38_FLASH")
    assert not hasattr(ModelArchetype, "GEMINI_4_ARGON")
    assert ModelArchetype.REASONING_ALT == "claude-sonnet-4-6-thinking"
    assert ModelArchetype.LOCAL == "qwen-local-primary"
    assert ModelArchetype.RAG == "rag-core"
    assert ModelArchetype.CLAUDE_OPUS_46 == "claude-opus-4-6"
    assert ModelArchetype.GEMINI_35_FLASH_LITE == "gemini-3.5-flash-lite"
    assert ModelArchetype.GEMINI_4_HYDROGEN == "gemini-4-hydrogen"
    assert ModelArchetype.GEMINI_4_HYDROGEN_XHIGH == "gemini-4-hydrogen-xhigh"
    assert ModelArchetype.GEMINI_4_CARBON == "gemini-4-carbon"
    assert ModelArchetype.GEMINI_4_CARBON_HIGH == "gemini-4-carbon-high"
    assert ModelArchetype.GEMINI_4_NEON == "gemini-4-neon"
    assert ModelArchetype.GEMINI_4_NEON_LOW == "gemini-4-neon-low"
    assert ModelArchetype.GEMINI_4_NEON_MEDIUM == "gemini-4-neon-medium"
    assert ModelArchetype.GEMINI_4_NEON_HIGH == "gemini-4-neon-high"
    assert ModelArchetype.GEMINI_4_NEON_XHIGH == "gemini-4-neon-xhigh"
    assert ModelArchetype.GPT_OSS_120B == "gpt-oss-120b"
    assert ModelArchetype.CLAUDE_SONNET_46 == "claude-sonnet-4-6"
    assert ModelArchetype.CLAUDE_SONNET_55 == "claude-sonnet-5-5"
    assert ModelArchetype.CLAUDE_SONNET_55_HIGH == "claude-sonnet-5-5-high"
    assert ModelArchetype.CLAUDE_OPUS_55 == "claude-opus-5-5"
    assert ModelArchetype.CLAUDE_OPUS_55_HIGH == "claude-opus-5-5-high"
    assert ModelArchetype.TIER_OCR == "tier-ocr"
    assert ModelArchetype.TIER_FAST == "tier-fast"
    assert ModelArchetype.TIER_REASONING == "tier-reasoning"
    assert ModelArchetype.TIER_LOCAL == "tier-local"
    assert ModelArchetype.LOCAL_CODER == "local-coder"


def test_choose_model_routing() -> None:
    """Verify choose_model maps task types to canonical virtual capability tiers."""
    assert choose_model("ocr") == ModelArchetype.TIER_OCR
    assert choose_model("coding") == ModelArchetype.TIER_FAST
    assert choose_model("reasoning") == ModelArchetype.TIER_REASONING
    assert choose_model("audit") == ModelArchetype.TIER_REASONING
    assert choose_model("legal") == ModelArchetype.TIER_REASONING
    assert choose_model("private") == ModelArchetype.TIER_LOCAL
    assert choose_model("rag") == ModelArchetype.TIER_LOCAL
    assert choose_model("synthesis") == ModelArchetype.TIER_REASONING
    assert choose_model("deep_reasoning") == ModelArchetype.TIER_REASONING
    assert choose_model("embedding") == "embedding-default"


def test_choose_model_fallback() -> None:
    """Verify unknown task type falls back to tier-fast."""
    assert choose_model("unknown-task-type") == ModelArchetype.TIER_FAST
    assert choose_model("") == ModelArchetype.TIER_FAST


def test_is_reasoning_model() -> None:
    """Verify is_reasoning_model correctly identifies reasoning models."""
    from ccba_ai.routing import is_reasoning_model

    assert is_reasoning_model("gemini-3.7-flash-high") is True
    assert is_reasoning_model("claude-sonnet-4-6-thinking") is True
    assert is_reasoning_model("claude-opus-4-6") is True
    assert is_reasoning_model("claude-opus-4.6") is True
    assert is_reasoning_model("opus-4.6") is True
    assert is_reasoning_model("claude-opus-4-6-thinking") is True
    assert is_reasoning_model("custom-opus-4-6") is True
    assert is_reasoning_model("custom-opus-4.6") is True
    assert is_reasoning_model("reasoning-gemma") is True
    assert is_reasoning_model("o1-preview") is True
    assert is_reasoning_model("o3-mini") is True
    assert is_reasoning_model("custom-high") is True
    assert is_reasoning_model("claude-opus-5-5") is True
    assert is_reasoning_model("claude-sonnet-5-5") is True
    assert is_reasoning_model("opus-5.5") is True
    assert is_reasoning_model("sonnet-5.5") is True
    assert is_reasoning_model("claude-opus-5-5-high") is True
    assert is_reasoning_model("claude-sonnet-5-5-high") is True

    assert is_reasoning_model("claude-opus-5-5-low") is False
    assert is_reasoning_model("claude-sonnet-5-5-low") is False
    assert is_reasoning_model("opus-5.5-low") is False
    assert is_reasoning_model("sonnet-5.5-low") is False
    assert is_reasoning_model("gpt-oss-120b") is False
    assert is_reasoning_model("gemini-4-hydrogen-high") is True
    assert is_reasoning_model("gemini-4-hydrogen-medium") is True
    assert is_reasoning_model("gemini-4-hydrogen-xhigh") is True
    assert is_reasoning_model("gemini-4-carbon-medium") is True
    assert is_reasoning_model("gemini-4-hydrogen-low") is False
    assert is_reasoning_model("gemini-3.5-flash-lite") is False
    assert is_reasoning_model("gemini-4-neon-xhigh") is True
    assert is_reasoning_model("gemini-4-neon-high") is True
    assert is_reasoning_model("gemini-4-neon-low") is False
    assert is_reasoning_model("gemini-4-neon-medium") is False
    assert is_reasoning_model("gemini-3.7-flash") is False
    assert is_reasoning_model("qwen-local-primary") is False
    assert is_reasoning_model("ocr-primary") is False
    assert is_reasoning_model("") is False


def test_resolve_max_tokens_auto_elevation() -> None:
    """Verify resolve_max_tokens elevates reasoning models from default to 16384."""
    from ccba_ai.routing import resolve_max_tokens

    # Default 1024 on reasoning model -> elevated to 16384
    assert resolve_max_tokens("gemini-3.7-flash-high", 1024, baseline_default=1024) == 16384
    assert resolve_max_tokens("claude-sonnet-4-6-thinking", 1024, baseline_default=1024) == 16384

    # Default 2048 on reasoning model (multi-turn) -> elevated to 16384
    assert resolve_max_tokens("gemini-3.7-flash-high", 2048, baseline_default=2048) == 16384

    # Non-reasoning model keeps default
    assert resolve_max_tokens("gemini-3.7-flash", 1024, baseline_default=1024) == 1024

    # Explicit custom max_tokens is preserved even on reasoning models
    assert resolve_max_tokens("gemini-3.7-flash-high", 500, baseline_default=1024) == 500
    assert resolve_max_tokens("gemini-3.7-flash-high", 32768, baseline_default=1024) == 32768
    assert resolve_max_tokens("gemini-3.7-flash-high", 65536, baseline_default=1024) == 65536
