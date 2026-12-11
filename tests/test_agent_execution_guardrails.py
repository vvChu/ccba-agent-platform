"""Tests for Agent Execution Guardrails and Scoped Test Policy in CCBA Platform."""

from pathlib import Path


def test_agents_md_has_scoped_test_guardrail() -> None:
    """Verify that AGENTS.md links to and enforces scoped test execution rules."""
    root = Path(__file__).resolve().parent.parent
    agents_md = root / ".agents/AGENTS.md"
    assert agents_md.exists(), "AGENTS.md must exist in .agents/"
    content = agents_md.read_text(encoding="utf-8")

    guardrails_doc = root / "docs/rules/execution_runtime_guardrails.md"
    assert guardrails_doc.exists(), "execution_runtime_guardrails.md must exist in docs/rules/"
    guardrails_content = guardrails_doc.read_text(encoding="utf-8")

    coord_doc = root / "docs/rules/execution_coordination_guardrails.md"
    assert coord_doc.exists(), "execution_coordination_guardrails.md must exist in docs/rules/"
    coord_content = coord_doc.read_text(encoding="utf-8")

    assert "execution_runtime_guardrails.md" in content, (
        "AGENTS.md must link to execution_runtime_guardrails.md under Progressive Disclosure"
    )
    assert "execution_coordination_guardrails.md" in content, (
        "AGENTS.md must link to execution_coordination_guardrails.md under Progressive Disclosure"
    )
    for token in (
        "### 20.3.",
        "[ADOPT_AS_IS]",
        "[ADOPT_ADAPTED]",
        "[REBUT_WITH_EVIDENCE]",
        "--require-post-impl-review",
        "14400s",
    ):
        assert token in coord_content, (
            f"execution_coordination_guardrails.md must define Section 20.3 token {token}"
        )
    assert "Scoped Test Execution" in guardrails_content, (
        "execution_runtime_guardrails.md must contain Scoped Test Execution Guardrail rule"
    )
    assert "Bounded Async Task" in guardrails_content, (
        "execution_runtime_guardrails.md must contain Bounded Async Task Handling rule"
    )


def test_eval_gate_skill_has_scoped_test_guidance() -> None:
    """Verify that eval-gate SKILL.md provides scoped test path guidance."""
    root = Path(__file__).resolve().parent.parent
    eval_gate_md = root / ".agents/skills/ccba-eval-gate/SKILL.md"
    assert eval_gate_md.exists(), "ccba-eval-gate/SKILL.md must exist"
    content = eval_gate_md.read_text(encoding="utf-8")

    assert "khoanh vùng" in content.lower() or "scoped" in content.lower(), (
        "eval-gate/SKILL.md must instruct scoped test execution"
    )


def test_agents_md_enforces_post_impl_and_merge_verification_gate() -> None:
    """Verify both AGENTS.md and .agents/AGENTS.md enforce Post-Impl & Merge Verification Gate."""
    root = Path(__file__).resolve().parent.parent
    expected_invariant = (
        "- **Post-Impl & Merge Verification Gate (ADR-0058 / ADR-0067)**: Mọi Execution Plan "
        "triển khai hoặc merge mã nguồn (kể cả sau `/ccba-grilling` hay khi user chỉ gõ lệnh "
        "ngắn như `proceed`/`tiếp`) BẮT BUỘC bao gồm bước `python -m ccba_harness verify-patch` "
        "và — với PR `ONE_WAY_DOOR` trên Spoke `PRIVATE` hoặc đợt gom sóng `pre-live` theo "
        "Hybrid Gate v2.7 — bước `ccba-harness door-triage [--wave-mode pre-live "
        "--since-ref <base>] --require-post-impl-review --logic-loc <N> <changed_files...>` "
        'kèm Post-Impl `code_review`/`arch_audit` (phiên gốc mới `resume_session_id: "new"`, '
        "hội tụ `blocking == 0` trực tiếp hoặc qua `signoff_diff --fork-session`) trước khi "
        "`gh pr merge` / `--apply`; phán quyết Plan Audit (`APPROVE_PLAN`) không thay thế "
        "kiểm định Post-Impl."
    )
    for rel_path in ("AGENTS.md", ".agents/AGENTS.md"):
        agents_file = root / rel_path
        assert agents_file.exists(), f"{rel_path} must exist"
        text = agents_file.read_text(encoding="utf-8")
        assert expected_invariant in text, (
            f"{rel_path} must enforce exact Post-Impl & Merge Verification Gate invariant"
        )


def test_core_layer2_rules_respect_24kb_byte_cap() -> None:
    """Enforce RULE-1.25: every synced Layer-2 rule file must stay <= 24,576 bytes."""
    from scripts.spoke.sync.graduation import CORE_LAYER2_RULES

    root = Path(__file__).resolve().parent.parent
    max_bytes = 24_576
    oversized: list[str] = []
    for rel_path in CORE_LAYER2_RULES:
        rule_file = root / rel_path
        assert rule_file.is_file(), f"Missing Layer-2 rule: {rel_path}"
        size = rule_file.stat().st_size
        if size > max_bytes:
            oversized.append(f"{rel_path} ({size} > {max_bytes} B)")
    assert not oversized, f"RULE-1.25 Layer-2 24KB cap violated: {', '.join(oversized)}"
