"""Unit tests for Dynamic Model Discovery & Heuristic Succession Resolution."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ccba_ai.antigravity_provider import (
    AntigravityCLIProvider,
    canonicalize_model_name,
    extract_available_models_from_stderr,
    is_unrecognized_model_error,
    normalize_gemini_cli_model,
    resolve_latest_compatible_model,
)
from ccba_ai.eval_runner import run_eval_benchmark, validate_case_output

SAMPLE_AGY_STDERR = """error: invalid model selection (--model "gemini-4-hydrogen" --effort ""): model gemini-4-hydrogen is not recognized as a known model or custom model in settings
Available models:
  Gemini 4 Hydrogen (High)
  Gemini 4 Hydrogen (Medium)
  Gemini 4 Hydrogen (Low)
  Gemini 4 Neon (High)
  Gemini 4 Neon (Medium)
  Gemini 4 Neon (Low)
  Gemini 3.1 Pro (High)
  Claude Sonnet 4.6 (Thinking)
  Claude Opus 4.6 (Thinking)
  GPT-OSS 120B (Medium)
"""


class TestCanonicalizeModelName:
    """Test converting human-readable model names to canonical slugs."""

    def test_gemini_names(self) -> None:
        assert canonicalize_model_name("Gemini 4 Hydrogen (High)") == "gemini-4-hydrogen-high"
        assert canonicalize_model_name("Gemini 4 Hydrogen (Medium)") == "gemini-4-hydrogen-medium"
        assert canonicalize_model_name("Gemini 3.1 Pro (Low)") == "gemini-3.1-pro-low"
        assert canonicalize_model_name("Claude Opus 5.5 (High)") == "claude-opus-5-5-high"
        assert canonicalize_model_name("Claude Sonnet 5.5 (Medium)") == "claude-sonnet-5-5-medium"

    def test_already_canonical(self) -> None:
        assert canonicalize_model_name("gemini-4-hydrogen-medium") == "gemini-4-hydrogen-medium"

    def test_empty(self) -> None:
        assert canonicalize_model_name("") == ""
        assert canonicalize_model_name("   ") == ""

    def test_normalize_bare_gemini_cli_models(self) -> None:
        assert normalize_gemini_cli_model("gemini-4-hydrogen") == "gemini-4-hydrogen-high"
        assert normalize_gemini_cli_model("gemini-4-neon") == "gemini-4-neon-high"
        assert normalize_gemini_cli_model("gemini-4-hydrogen-medium") == "gemini-4-hydrogen-medium"
        assert normalize_gemini_cli_model("gemini-4-neon-low") == "gemini-4-neon-low"
        assert normalize_gemini_cli_model("claude-opus-4-6-thinking") == "claude-opus-4-6-thinking"


class TestExtractAvailableModels:
    """Test parsing available model list from agy stderr output."""

    def test_parse_real_stderr(self) -> None:
        models = extract_available_models_from_stderr(SAMPLE_AGY_STDERR)
        assert len(models) == 10
        assert models[0] == "gemini-4-hydrogen-high"
        assert models[1] == "gemini-4-hydrogen-medium"
        assert "claude-sonnet-4-6-thinking" in models or "claude-sonnet-4.6-thinking" in models

    def test_no_marker(self) -> None:
        models = extract_available_models_from_stderr("Some other error without marker")
        assert models == []

    def test_is_unrecognized_model_error(self) -> None:
        assert is_unrecognized_model_error(SAMPLE_AGY_STDERR) is True
        assert is_unrecognized_model_error("error: invalid model selection") is True
        assert is_unrecognized_model_error("fatal error: disk full") is False


class TestResolveLatestCompatibleModel:
    """Test heuristic successor resolution logic."""

    def test_upgrade_version_same_tier_and_effort(self) -> None:
        available = [
            "gemini-4.1-hydrogen-high",
            "gemini-4.1-hydrogen-medium",
            "gemini-4.1-hydrogen-low",
            "gemini-3.5-flash-lite",
        ]
        resolved = resolve_latest_compatible_model("gemini-4.0-hydrogen-medium", available)
        assert resolved == "gemini-4.1-hydrogen-medium"

    def test_upgrade_version_high_effort(self) -> None:
        available = [
            "gemini-4.1-hydrogen-high",
            "gemini-4.1-hydrogen-medium",
            "gemini-4-neon-high",
        ]
        resolved = resolve_latest_compatible_model("gemini-4.0-hydrogen-high", available)
        assert resolved == "gemini-4.1-hydrogen-high"

    def test_upgrade_claude_46_to_55(self) -> None:
        available = [
            "gemini-4-neon-medium",
            "claude-opus-5-5-low",
            "claude-opus-5-5-medium",
            "claude-opus-5-5-high",
            "claude-sonnet-5-5-high",
        ]
        assert (
            resolve_latest_compatible_model("claude-opus-4-6-thinking", available)
            == "claude-opus-5-5-high"
        )
        assert (
            resolve_latest_compatible_model("claude-sonnet-4-6", available)
            == "claude-sonnet-5-5-high"
        )

    def test_already_supported_returns_original(self) -> None:
        available = ["gemini-4-hydrogen-medium", "gemini-4-neon-medium"]
        resolved = resolve_latest_compatible_model("gemini-4-hydrogen-medium", available)
        assert resolved == "gemini-4-hydrogen-medium"

    def test_empty_available_returns_original(self) -> None:
        resolved = resolve_latest_compatible_model("gemini-4-hydrogen-medium", [])
        assert resolved == "gemini-4-hydrogen-medium"

    def test_fallback_to_same_tier_when_effort_missing(self) -> None:
        available = ["gemini-4.1-hydrogen-high", "gemini-3.5-flash-lite"]
        resolved = resolve_latest_compatible_model("gemini-4.0-hydrogen-medium", available)
        assert resolved == "gemini-4.1-hydrogen-high"


class TestAntigravitySelfHealingRetry:
    """Test automatic retry on unrecognized model in AntigravityCLIProvider."""

    @patch("shutil.which", return_value="/usr/bin/agy")
    @patch("subprocess.run")
    def test_chat_self_healing_retry(self, mock_run: MagicMock, mock_which: MagicMock) -> None:
        provider = AntigravityCLIProvider(default_model="gemini-4.0-hydrogen-medium")

        # 1st call fails with unrecognized model
        fail_res = MagicMock()
        fail_res.returncode = 1
        fail_res.stderr = SAMPLE_AGY_STDERR
        fail_res.stdout = ""

        # 2nd call (retry) succeeds with gemini-4-hydrogen-medium
        success_res = MagicMock()
        success_res.returncode = 0
        success_res.stderr = ""
        success_res.stdout = json.dumps(
            {"event": "result", "result": {"response": "Hello from Gemini 4 Hydrogen"}}
        )

        mock_run.side_effect = [fail_res, success_res]

        response_text, usage = provider.chat("Hello")
        assert response_text == "Hello from Gemini 4 Hydrogen"
        assert mock_run.call_count == 2

        # Verify retry command used the resolved model
        retry_cmd = mock_run.call_args_list[1][0][0]
        assert "--model" in retry_cmd
        model_idx = retry_cmd.index("--model") + 1
        assert retry_cmd[model_idx] == "gemini-4-hydrogen-medium"

    @pytest.mark.asyncio
    @patch("shutil.which", return_value="/usr/bin/agy")
    @patch("asyncio.create_subprocess_exec")
    async def test_chat_async_self_healing_retry(
        self, mock_exec: MagicMock, mock_which: MagicMock
    ) -> None:
        provider = AntigravityCLIProvider(default_model="gemini-4.0-hydrogen-medium")

        # 1st proc fails
        proc1 = AsyncMock()
        proc1.returncode = 1
        proc1.communicate.return_value = (b"", SAMPLE_AGY_STDERR.encode("utf-8"))

        # 2nd proc succeeds
        proc2 = AsyncMock()
        proc2.returncode = 0
        success_stdout = json.dumps(
            {"event": "result", "result": {"response": "Hello from async Gemini 4 Hydrogen"}}
        ).encode("utf-8")
        proc2.communicate.return_value = (success_stdout, b"")

        mock_exec.side_effect = [proc1, proc2]

        response_text, usage = await provider.chat_async("Hello")
        assert response_text == "Hello from async Gemini 4 Hydrogen"
        assert mock_exec.call_count == 2


class TestEvalRunnerValidation:
    """Test benchmark validation types in eval_runner."""

    def test_validate_json_keys(self) -> None:
        case = {
            "validation_type": "json_keys",
            "expected_keys": ["name", "age"],
        }
        passed, err = validate_case_output(case, '{"name": "Alice", "age": 30}')
        assert passed is True

        passed, err = validate_case_output(case, '{"name": "Alice"}')
        assert passed is False
        assert "Missing required JSON keys" in (err or "")

    def test_validate_verbatim_keywords(self) -> None:
        case = {
            "validation_type": "verbatim_keywords",
            "expected_keywords": ["Ủy ban nhân dân", "Sở Xây dựng"],
        }
        passed, _ = validate_case_output(
            case, "Theo quy định, Ủy ban nhân dân và Sở Xây dựng phối hợp."
        )
        assert passed is True

        passed, err = validate_case_output(case, "Không có cơ quan liên quan.")
        assert passed is False

    def test_validate_code_ast(self) -> None:
        case = {
            "validation_type": "code_ast",
            "expected_keywords": ["def test_func", "return"],
        }
        valid_code = "```python\ndef test_func(x: int) -> int:\n    return x * 2\n```"
        passed, _ = validate_case_output(case, valid_code)
        assert passed is True

        invalid_code = "def syntax error: return"
        passed, err = validate_case_output(case, invalid_code)
        assert passed is False

    def test_mock_eval_benchmark_execution(self) -> None:
        # Test benchmark execution with mock provider
        ret = run_eval_benchmark(
            target_model="mock-gemini-4-hydrogen",
            mock=True,
        )
        assert ret == 0
