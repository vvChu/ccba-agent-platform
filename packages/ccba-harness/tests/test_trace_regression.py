"""test_trace_regression.py - Fast offline unit tests for Issue #1105 (COND-01..06)."""

from __future__ import annotations

import ast
import asyncio
import builtins
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from ccba_harness import FailureTraceBundle, LockedRegressionCase, TraceRegressionHarness
from ccba_harness._trace_regression_models import DeterministicCheckSpec, TraceTriageResult

pytestmark = pytest.mark.fast

HARNESS_SRC = Path(__file__).resolve().parents[1] / "src" / "ccba_harness"
FORBIDDEN_NETWORK_DB_IMPORTS: frozenset[str] = frozenset(
    {"redis", "httpx", "requests", "urllib", "aiohttp", "socket", "http"}
)


def _make_clean_code_defect_bundle(**overrides: Any) -> FailureTraceBundle:
    """Create a sanitized code_defect bundle fixture for offline testing."""
    payload: dict[str, Any] = {
        "bundle_id": "bundle-code-001",
        "trace_id": "trace-abc123",
        "source_repo": "vvChu/ccba-agent-platform",
        "config_snapshot": {"model": "local-coder", "outcome": "answered", "result_count": 3},
        "input_payload": {"question": "Normalize Vietnamese table header"},
        "retrieved_context": [{"doc_id": "qcvn_06", "text": "Dieu 2.5.1"}],
        "tool_outputs": [{"tool": "parser", "status": "ok"}],
        "span_tree": [
            {"action": "retrieve", "duration_ms": 12.4, "result_count": 3},
            {"action": "format_table", "duration_ms": 4.1, "error": "ValueError: bad header"},
        ],
        "failure_class": "code_defect",
        "maskara_verified": True,
        "target_paths": ["packages/ccba-ooxml/src/ccba_ooxml/tables.py"],
        "retrieval_hits": 3,
        "citation_nodes": ["qcvn_06:2.5.1"],
    }
    payload.update(overrides)
    return FailureTraceBundle.model_validate(payload)


def test_cond02_ast_purity_zero_network_or_redis_imports() -> None:
    """COND-02: Both new leaf modules must contain zero network/Redis/HTTP imports."""
    for filename in ("_trace_regression_models.py", "trace_regression.py"):
        src = (HARNESS_SRC / filename).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=filename)
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        leaks = imported & FORBIDDEN_NETWORK_DB_IMPORTS
        assert not leaks, f"COND-02 violated in {filename}: forbidden imports {sorted(leaks)}"


def test_extra_forbid_and_cond06_human_gate_invariants() -> None:
    """Verify extra='forbid' on contracts and immutable COND-06 human gate flags."""
    with pytest.raises(ValidationError):
        FailureTraceBundle.model_validate(
            {**_make_clean_code_defect_bundle().model_dump(), "unexpected_field": 123}
        )
    with pytest.raises(ValidationError):
        DeterministicCheckSpec(kind="llm_rubric", name="bad")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        TraceTriageResult(
            bundle_id="b1",
            trace_id="t1",
            resolved_class="code_defect",
            allowed_for_coding_agent=True,
            reason="ok",
            failure_signature="abc",
            auto_merge_allowed=True,
        )
    with pytest.raises(ValidationError):
        TraceTriageResult(
            bundle_id="b1",
            trace_id="t1",
            resolved_class="code_defect",
            allowed_for_coding_agent=True,
            reason="ok",
            failure_signature="abc",
            human_approval_required=False,
        )


def test_cond04_blocks_corpus_gap_and_infra_fault_via_query_tracer_adapter() -> None:
    """COND-04: corpus_gap (retrieval_hits==0 / citation_nodes==[]) & infra_fault block coding agent."""
    harness = TraceRegressionHarness()

    # 1. Corpus gap via real dgx-spark-toolkit QueryTracer.finalize() schema (result_count == 0)
    raw_corpus_gap = {
        "query_id": "a1b2c3d4e5f6",
        "user_query": "Quy dinh moi ve chieu rong hanh lang",
        "session_id": "sess-01",
        "steps": [{"action": "retrieve", "duration_ms": 21.5, "result_count": 0}],
        "total_latency_ms": 44.2,
        "outcome": "no_results",
        "result_count": 0,
        "cache_hit": False,
        "model": "rag-core",
        "timestamp": 1766400000.0,
    }
    bundle_gap = FailureTraceBundle.from_query_tracer_dict(raw_corpus_gap, maskara_verified=True)
    triage_gap = harness.triage_bundle(bundle_gap)
    assert triage_gap.resolved_class == "corpus_gap"
    assert triage_gap.allowed_for_coding_agent is False
    assert triage_gap.rejected_by_cond == "COND-04"
    assert triage_gap.human_approval_required is True
    assert triage_gap.auto_merge_allowed is False

    # 2. Empty citation_nodes == [] with positive retrieval_hits still triggers corpus_gap
    bundle_empty_cit = _make_clean_code_defect_bundle(citation_nodes=[])
    triage_cit = harness.triage_bundle(bundle_empty_cit)
    assert triage_cit.resolved_class == "corpus_gap"
    assert triage_cit.allowed_for_coding_agent is False

    # 3. Infra fault via QueryTracer adapter (outcome='infra_timeout' & HTTP 503 step)
    raw_infra = {
        "query_id": "f6e5d4c3b2a1",
        "user_query": "Tra cuu Dieu 5",
        "session_id": "sess-02",
        "steps": [{"action": "generate", "duration_ms": 15000.0, "status_code": 503}],
        "total_latency_ms": 15020.0,
        "outcome": "infra_timeout",
        "result_count": 2,
        "cache_hit": False,
        "model": "rag-core",
        "timestamp": 1766400010.0,
    }
    bundle_infra = FailureTraceBundle.from_query_tracer_dict(raw_infra, maskara_verified=True)
    triage_infra = harness.triage_bundle(bundle_infra)
    assert triage_infra.resolved_class == "infra_fault"
    assert triage_infra.allowed_for_coding_agent is False
    assert triage_infra.rejected_by_cond == "COND-04"

    # Locking is fail-closed blocked for COND-04 traces
    locked, status = harness.lock_regression_case(
        bundle_gap,
        checks=[DeterministicCheckSpec(kind="regex", name="r1", pattern="Dieu")],
        locked_by_commit="fb611352",
    )
    assert locked is None
    assert status == "blocked_by_guard"


@pytest.mark.parametrize(
    "forbidden_path",
    [
        "packages/ccba-maskara/src/ccba_maskara/_scanner.py",
        "packages/CCBA-Maskara/tests/test_scanner.py",
        "packages\\ccba-maskara\\src\\ccba_maskara\\__init__.py",
        "packages/ccba-harness/src/ccba_harness/door_policy.py",
        "packages/ccba-harness/src/ccba_harness/Door_Policy.py",
        "packages/ccba-harness/src/ccba_harness/_door_evidence.py",
        "tests/test_door_policy.py",
        "AGENTS.md",
        "agents.md",
        "Agents.md",
        "AGENTS.MD",
        "AGENTS.md.",
        "AGENTS.md ",
        ".agents/AGENTS.md",
        "tests/AGENTS.md",
        "docs/adr./0001-test.md",
        "docs/adr /0001-test.md",
        "services/api/authz_middleware.py",
        "../packages/ccba-maskara/src/ccba_maskara/__init__.py",
        "C:\\repo\\packages\\ccba-harness\\src\\ccba_harness\\door_policy.py",
    ],
)
def test_cond03_hard_rejects_security_and_constitution_perimeters(forbidden_path: str) -> None:
    """COND-03: Hard-reject casefold/Windows/traversal perimeter targets even when timeout also exists."""
    harness = TraceRegressionHarness()
    bundle = _make_clean_code_defect_bundle(
        target_paths=[forbidden_path],
        config_snapshot={"outcome": "infra_timeout", "result_count": 0},
    )
    triage = harness.triage_bundle(bundle)
    # COND-03 must take precedence over COND-04 (infra_timeout / result_count==0)
    assert triage.resolved_class == "security_perimeter_violation"
    assert triage.allowed_for_coding_agent is False
    assert triage.rejected_by_cond == "COND-03"


def test_cond01_and_cond05_lock_dedup_and_offline_cassette_replay(tmp_path: Path) -> None:
    """COND-01/05/06: Lock code_defect, deduplicate canonical signature, and replay offline."""
    harness = TraceRegressionHarness()
    store_file = tmp_path / "locked_cases.jsonl"

    bundle_1 = _make_clean_code_defect_bundle(
        bundle_id="bundle-001",
        trace_id="trace-11111111-2222-3333-4444-555555555555",
        input_payload={
            "question": "Normalize table 11111111-2222-3333-4444-555555555555",
            "timestamp": 1700000001,
        },
    )
    # Second bundle differs only in volatile IDs/timestamps -> must deduplicate via COND-05
    bundle_2 = _make_clean_code_defect_bundle(
        bundle_id="bundle-999",
        trace_id="trace-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        input_payload={
            "question": "Normalize table aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            "timestamp": 1799999999,
        },
    )

    checks = [
        DeterministicCheckSpec(kind="exact_match", name="exact_out", case_sensitive=False),
        DeterministicCheckSpec(
            kind="regex", name="has_clause_case", pattern=r"Dieu 2\.5\.1", case_sensitive=True
        ),
        DeterministicCheckSpec(
            kind="json_schema", name="valid_json", required_keys=["clause", "status"]
        ),
    ]
    golden = json.dumps({"clause": "Dieu 2.5.1", "status": "ok"})

    case_1, status_1 = harness.lock_regression_case(
        bundle_1,
        checks=checks,
        locked_by_commit="fb611352",
        model_provenance={"model": "local-coder", "session_id": "offline-test"},
        golden_answer=golden,
        store_path=store_file,
    )
    assert status_1 == "locked"
    assert isinstance(case_1, LockedRegressionCase)
    assert case_1.human_approval_required is True
    assert case_1.auto_merge_allowed is False
    assert case_1.eval_item.metadata["cassette"]["retrieved_context"] == bundle_1.retrieved_context

    # Duplicate signature must be skipped (COND-05)
    case_2, status_2 = harness.lock_regression_case(
        bundle_2,
        checks=checks,
        locked_by_commit="fb611352",
        golden_answer=golden,
        store_path=store_file,
    )
    assert status_2 == "duplicate_skipped"
    assert case_2 is not None
    assert case_2.case_id == case_1.case_id
    assert len(store_file.read_text(encoding="utf-8").splitlines()) == 1

    # Sync offline cassette replay passes when candidate uses frozen cassette
    def _good_candidate(item: Any) -> str:
        ctx = item.metadata["cassette"]["retrieved_context"][0]["text"]
        return json.dumps({"clause": ctx, "status": "ok"})

    replay_ok = harness.replay_offline(case_1, _good_candidate)
    assert replay_ok.passed is True
    assert replay_ok.composite_score == 100.0
    assert replay_ok.cassette_isolated is True

    # Case-sensitive RegexScorer must fail when casing mismatches
    replay_bad_case = harness.replay_offline(
        case_1, lambda _item: json.dumps({"clause": "dieu 2.5.1", "status": "ok"})
    )
    assert replay_bad_case.passed is False
    regex_outcome = next(
        o for o in replay_bad_case.scorer_outcomes if o.check_name == "has_clause_case"
    )
    assert regex_outcome.passed is False

    # Async replay supports awaitable candidates and replay_offline rejects active loops
    async def _async_check() -> None:
        with pytest.raises(RuntimeError, match="replay_offline_async"):
            harness.replay_offline(case_1, _good_candidate)

        async def _async_candidate(item: Any) -> str:
            return _good_candidate(item)

        res = await harness.replay_offline_async(case_1, _async_candidate)
        assert res.passed is True

    asyncio.run(_async_check())


def test_maskara_anti_spoofing_secrets_pii_and_import_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """COND-MASKARA-SCAN: Block maskara_verified=False, leaked secrets/PII (including multiline), and ImportError."""
    harness = TraceRegressionHarness()

    # 1. maskara_verified=False rejected on load_bundle and triage_bundle
    unverified_path = tmp_path / "unverified.json"
    unverified = _make_clean_code_defect_bundle(maskara_verified=False)
    unverified_path.write_text(unverified.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="maskara_verified"):
        harness.load_bundle(unverified_path)
    with pytest.raises(ValueError, match="maskara_verified"):
        harness.triage_bundle(unverified)

    # 2. Spoofed maskara_verified=True with unredacted API key or Vietnamese PII (phone/CCCD) rejected
    synthetic_key = "sk-" + "aB12" * 12
    leaked_key_bundle = _make_clean_code_defect_bundle(
        maskara_verified=True,
        input_payload={"note": f"line1\n{synthetic_key}\nline3"},
    )
    with pytest.raises(ValueError, match="COND-MASKARA-SCAN"):
        harness.triage_bundle(leaked_key_bundle)

    fake_vn_phone = "091" + "2345678"
    leaked_pii = _make_clean_code_defect_bundle(
        maskara_verified=True,
        retrieved_context=[{"snippet": f"Lien he SDT {fake_vn_phone}\nDong thu hai"}],
    )
    with pytest.raises(ValueError, match="COND-MASKARA-SCAN"):
        harness.triage_bundle(leaked_pii)

    # 2b. Caller-supplied golden_answer / model_provenance and poisoned JSONL store rejected
    clean_for_lock = _make_clean_code_defect_bundle()
    check_spec = [DeterministicCheckSpec(kind="exact_match", name="em")]
    store_poison = tmp_path / "poisoned.jsonl"
    with pytest.raises(ValueError, match="COND-MASKARA-SCAN"):
        harness.lock_regression_case(
            clean_for_lock,
            checks=check_spec,
            locked_by_commit="fb611352",
            golden_answer=f"key {synthetic_key}",
            store_path=store_poison,
        )
    assert not store_poison.exists()

    with pytest.raises(ValueError, match="COND-MASKARA-SCAN"):
        harness.lock_regression_case(
            clean_for_lock,
            checks=check_spec,
            locked_by_commit="fb611352",
            model_provenance={"owner_phone": fake_vn_phone},
            store_path=store_poison,
        )
    assert not store_poison.exists()

    # Poisoned JSONL record on disk must be rejected on reload before dedup return
    locked_clean, _ = harness.lock_regression_case(
        clean_for_lock,
        checks=check_spec,
        locked_by_commit="fb611352",
        golden_answer="safe",
        store_path=store_poison,
    )
    assert locked_clean is not None
    tampered = locked_clean.model_copy(update={"model_provenance": {"note": fake_vn_phone}})
    store_poison.write_text(tampered.model_dump_json() + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="COND-MASKARA-SCAN"):
        harness.lock_regression_case(
            clean_for_lock,
            checks=check_spec,
            locked_by_commit="fb611352",
            golden_answer="safe",
            store_path=store_poison,
        )

    # 3. Fail-closed RuntimeError if ccba_maskara cannot be imported
    clean_bundle = _make_clean_code_defect_bundle()
    real_import = builtins.__import__

    def _blocked_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "ccba_maskara" or name.startswith("ccba_maskara."):
            raise ImportError("simulated missing ccba_maskara")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "ccba_maskara", raising=False)
    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    with pytest.raises(RuntimeError, match="ccba-maskara is required"):
        harness.verify_maskara_clean(clean_bundle)
