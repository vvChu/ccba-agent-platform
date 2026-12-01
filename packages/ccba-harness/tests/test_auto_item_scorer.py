"""Unit tests for AutoItemScorer hard gates, rubric caching, and run_eval_pipeline scorer routing."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from ccba_harness.evals.models import EvalItem
from ccba_harness.evals.runner import AutoItemScorer, load_eval_dataset, run_eval_pipeline

REPO_ROOT = Path(__file__).resolve().parents[3]
TEST_CASES_DIR = REPO_ROOT / ".agents" / "skills" / "ccba-eval-gate" / "test_cases"


def _make_mock_ai_client(reply: str) -> Any:
    """Return a minimal sync callable/chat client returning a fixed judge response."""

    class _Client:
        def __init__(self) -> None:
            self.calls = 0

        def chat(self, prompt: str, model: str = "") -> str:
            self.calls += 1
            return reply

    return _Client()


def test_auto_item_scorer_legal_intel_assertions_hard_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real eval_legal_intel.json item fails assertions gate first and routes valid output to rubric."""
    monkeypatch.setenv("CCBA_EVAL_CACHE_DB", ":memory:")
    items = load_eval_dataset(TEST_CASES_DIR / "eval_legal_intel.json")
    assert items, "eval_legal_intel.json must contain items"
    item = items[0]
    assert isinstance(item.golden_answer, dict)
    assert item.metadata.get("assertions")

    scorer = AutoItemScorer()
    bad_res = asyncio.run(scorer.score("Nội dung ngắn sai hoàn toàn", item))
    assert bad_res.score == 0.0
    assert bad_res.is_critical_fail is True

    valid_output = (
        "Theo Luật Xây dựng 2025 (135/2025/QH15), Cơ quan chuyên môn về xây dựng "
        "thuộc UBND cấp tỉnh (Sở Xây dựng) chủ trì thẩm định Báo cáo NCKT dự án nhóm B."
    )
    client = _make_mock_ai_client("<thinking>Đạt chuẩn</thinking><score>5</score>")
    with patch("ccba_ai.async_ai", client):
        ok_res = asyncio.run(scorer.score(valid_output, item))
    assert ok_res.score == 1.0
    assert client.calls == 1


def test_auto_item_scorer_ccba_ask_rubric_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real eval_ccba_ask.json item uses cached LLMRubricScorer instead of ExactMatch on dict."""
    monkeypatch.setenv("CCBA_EVAL_CACHE_DB", ":memory:")
    items = load_eval_dataset(TEST_CASES_DIR / "eval_ccba_ask.json")
    assert items
    item = items[0]
    assert isinstance(item.golden_answer, dict)
    assert item.rubric

    scorer = AutoItemScorer()
    client = _make_mock_ai_client("<thinking>Tốt</thinking><score>5</score>")
    with patch("ccba_ai.async_ai", client):
        res1 = asyncio.run(scorer.score("Khuyến nghị Mode A read-only", item))
        res2 = asyncio.run(scorer.score("Khuyến nghị Mode A read-only", item))
    assert res1.score == 1.0
    assert res2.score == 1.0
    assert item.rubric in scorer._rubric_cache
    # Second call hits in-memory SQLite cache inside the cached LLMRubricScorer instance
    assert client.calls == 1


def test_auto_item_scorer_platform_tooling_dict_only_fails_closed() -> None:
    """Real eval_platform_tooling.json items with dict golden and no rubric/assertions fail closed."""
    items = load_eval_dataset(TEST_CASES_DIR / "eval_platform_tooling.json")
    assert len(items) == 5
    scorer = AutoItemScorer()
    for item in items:
        res = asyncio.run(scorer.score("Bất kỳ chuỗi không rỗng nào", item))
        assert res.score == 0.0
        assert "UNSCORED_DICT_GOLDEN" in res.reasoning


def test_auto_item_scorer_unsupported_assertions_fails_closed() -> None:
    """Assertions list with zero supported assertion types must fail closed instead of passing."""
    item = EvalItem(
        id="unsupported_ass",
        input_prompt="Check",
        metadata={"assertions": [{"type": "negative_regex", "pattern": "bad"}]},
    )
    scorer = AutoItemScorer()
    res = asyncio.run(scorer.score("bad output", item))
    assert res.score == 0.0
    assert "UNSUPPORTED_ASSERTIONS" in res.reasoning


def test_auto_item_scorer_supported_assertions_only_passes() -> None:
    """Item with only supported assertions and no rubric/golden passes with 1.0."""
    item = EvalItem(
        id="ass_only",
        input_prompt="Check",
        metadata={
            "assertions": [
                {"type": "regex", "pattern": "ADR-0058", "is_critical": True},
                {"type": "length", "min_length": 5, "max_length": 200},
            ]
        },
    )
    scorer = AutoItemScorer()
    res = asyncio.run(scorer.score("Tuân thủ ADR-0058 đầy đủ.", item))
    assert res.score == 1.0


def test_auto_item_scorer_scalar_str_golden_uses_exact_match() -> None:
    """Scalar string golden_answer continues routing to ExactMatchScorer."""
    item = EvalItem(id="scalar", input_prompt="Ping", golden_answer="PONG")
    scorer = AutoItemScorer()
    assert asyncio.run(scorer.score("pong", item)).score == 1.0
    assert asyncio.run(scorer.score("wrong", item)).score == 0.0


@pytest.mark.parametrize("scorers_arg", [None, []])
@pytest.mark.parametrize("skill_arg", [None, "copywriting"])
def test_run_eval_pipeline_scorer_routing_contract(
    tmp_path: Path,
    scorers_arg: list[Any] | None,
    skill_arg: str | None,
) -> None:
    """Verify Option b: auto_tune passes scorers=None to GitRatchetOptimizer; normal eval uses AutoItemScorer."""
    skills_dir = tmp_path / ".agents" / "skills" / "ccba-copywriting"
    skills_dir.mkdir(parents=True, exist_ok=True)
    skill_file = skills_dir / "SKILL.md"
    skill_file.write_text("---\nname: ccba-copywriting\n---\n# Guide\n", encoding="utf-8")
    if skill_arg is None:
        (tmp_path / "program.md").write_text(
            "- **Target File**: `.agents/skills/ccba-copywriting/SKILL.md`\n", encoding="utf-8"
        )

    dataset_file = tmp_path / "cases.json"
    dataset_file.write_text(
        json.dumps([{"id": "c1", "input_prompt": "P", "golden_answer": "OK"}]),
        encoding="utf-8",
    )

    async def mock_task(item: EvalItem) -> str:
        return "OK"

    # 1. Normal eval (auto_tune=False) uses AutoItemScorer
    rep = run_eval_pipeline(
        skill=skill_arg,
        trials=1,
        auto_tune=False,
        dataset=dataset_file,
        project_root=tmp_path,
        task=mock_task,
        scorers=scorers_arg,
    )
    assert rep.passed_items == 1
    assert rep.item_results[0].scores[0].scorer_name == "exact_match"

    # 2. Auto-tune (auto_tune=True) forwards scorers=None so tuner resolves domain scorers
    captured_kwargs: dict[str, Any] = {}

    class _FakeTuner:
        def __init__(self, **kwargs: Any) -> None:
            captured_kwargs.update(kwargs)

        def run(self) -> Any:
            return type(
                "_R", (), {"kept_commits": 0, "to_dict": lambda self: {"kept_commits": 0}}
            )()

        def evaluate_content(self, content: str) -> Any:
            return rep

    with patch("ccba_harness.evals.tuner.GitRatchetOptimizer", _FakeTuner):
        run_eval_pipeline(
            skill=skill_arg,
            trials=1,
            auto_tune=True,
            dataset=dataset_file,
            project_root=tmp_path,
            task=mock_task,
            scorers=scorers_arg,
            dry_run_git=True,
        )
    assert captured_kwargs["scorers"] is None
