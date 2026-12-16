"""Contract tests for `.github/workflows/pr-verifier.yml` (ADR-0067 / ADR-0058)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "pr-verifier.yml"


def _load_workflow() -> tuple[str, dict[str, Any]]:
    """Load raw text and parsed YAML mapping for pr-verifier.yml."""
    raw = WORKFLOW_PATH.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)
    return raw, parsed


def _get_steps() -> list[dict[str, Any]]:
    """Return list of job steps from triage-and-verify."""
    _, doc = _load_workflow()
    steps = doc["jobs"]["triage-and-verify"]["steps"]
    assert isinstance(steps, list)
    return steps


def test_workflow_triggers_and_concurrency() -> None:
    """Verify edited trigger and PR-scoped cancel-in-progress concurrency."""
    _, doc = _load_workflow()
    on_block = doc.get("on", doc.get(True))
    assert isinstance(on_block, dict)
    pr_types = on_block["pull_request"]["types"]
    assert "edited" in pr_types
    for required in ("opened", "synchronize", "reopened", "ready_for_review"):
        assert required in pr_types

    conc = doc["concurrency"]
    assert conc["group"] == "pr-verifier-${{ github.event.pull_request.number }}"
    assert conc["cancel-in-progress"] is True


def test_legacy_bash_classifiers_and_injection_removed() -> None:
    """Ensure DANGER_LEVEL, IS_TWO_WAY_DOOR, xargs, and raw PR_BODY interpolation are absent."""
    raw, _ = _load_workflow()
    steps = _get_steps()

    assert "DANGER_LEVEL" not in raw
    assert "IS_TWO_WAY_DOOR" not in raw
    assert "xargs" not in raw
    assert "> 300" not in raw
    assert ">300 LOC" not in raw
    assert "total_loc > 200" in raw

    for step in steps:
        run_script = step.get("run", "")
        assert "${{ github.event.pull_request.body }}" not in run_script


def test_door_triage_uses_null_delimited_single_invocation() -> None:
    """Verify triage step passes git diff -z list once with --enforce-tradeoff-card."""
    steps = _get_steps()
    triage = next(s for s in steps if s.get("id") == "triage")
    assert triage["env"]["PR_BODY"] == "${{ github.event.pull_request.body }}"
    run_script = triage["run"]
    assert '"git", "diff", "-z", "--name-only"' in run_script
    assert '"--enforce-tradeoff-card"' in run_script
    assert '"--pr-body-file"' in run_script
    assert '"--"' in run_script
    assert "pr_body_path.write_text" in run_script


def test_trusted_base_harness_and_ci_preset_behavioral_parity() -> None:
    """Verify triage/verifier run from base-harness and ci preset covers mypy + package tests."""
    from ccba_harness.verifier import resolve_preset_commands

    steps = _get_steps()
    checkout_base = next(s for s in steps if s.get("name") == "Checkout Trusted Base Harness")
    assert "git worktree add --detach" in checkout_base["run"]

    triage = next(s for s in steps if s.get("id") == "triage")
    assert "base-harness/packages/ccba-harness/src" in triage["env"]["PYTHONPATH"]

    verifier = next(s for s in steps if s.get("id") == "verifier")
    assert "base-harness/packages/ccba-harness/src" in verifier["env"]["PYTHONPATH"]
    assert 'preset = "ci"' in verifier["run"]
    assert 'os.environ["PYTHONPATH"] = "."' in verifier["run"]

    ci_cmds = resolve_preset_commands("ci", cwd=REPO_ROOT)
    assert any("mypy packages/*/src" in c for c in ci_cmds)
    assert any("packages/ccba-harness/tests/" in c for c in ci_cmds)


def test_backpressure_steps_use_pagination_created_at_and_unavailable_fallback() -> None:
    """Verify backpressure fetch/eval follow ADR-0067 queue contract."""
    steps = _get_steps()
    bp_fetch = next(s for s in steps if "Fetch Open One-Way Door Queue" in s.get("name", ""))
    assert bp_fetch["if"] == "always()"
    fetch_js = bp_fetch["with"]["script"]
    assert "github.paginate(github.rest.pulls.list" in fetch_js
    assert "pr.created_at" in fetch_js
    assert "pr.updated_at" not in fetch_js
    assert "ok: false" in fetch_js

    bp_eval = next(s for s in steps if "Evaluate Backpressure Queue" in s.get("name", ""))
    assert bp_eval["if"] == "always()"
    eval_py = bp_eval["run"]
    assert "evaluate_backpressure_queue" in eval_py
    assert 'pr_action in ("synchronize", "edited")' in eval_py
    assert 'head_ref.lower().startswith("hotfix/")' in eval_py


def test_comment_labels_and_review_dismissal_contract() -> None:
    """Verify paginated comments, strict exit checks, paved-road gating, and dismissReview."""
    steps = _get_steps()
    report_step = next(s for s in steps if "Post PR Comment" in s.get("name", ""))
    assert report_step["if"] == "always()"
    script = report_step["with"]["script"]

    assert "parseInt" not in script
    for var, raw_name, ok_name in (
        ("MASKARA_EXIT", "maskaraExitRaw", "maskaraOk"),
        ("DOOR_EXIT", "doorExitRaw", "doorOk"),
        ("VERIFY_EXIT", "verifyExitRaw", "verifyOk"),
    ):
        assert f"{var} ||" not in script
        assert f"const {raw_name} = process.env.{var};" in script
        assert f"const {ok_name} = {raw_name} === '0';" in script
    assert "github.paginate(github.rest.issues.listComments" in script
    assert "doorType === 'PAVED_ROAD' && !sampledForAudit" in script
    assert "github.rest.pulls.dismissReview" in script
    assert "staleApprovalRemains = true" in script
    assert "core.setOutput('stale_approval_remains'" in script
    assert "Unavailable" in script


def test_final_gate_runs_always_and_fails_closed() -> None:
    """Verify final gate uses if: always() and rejects missing/failed exits or stale approvals."""
    steps = _get_steps()
    gate = steps[-1]
    assert "Enforce ADR-0067" in gate["name"]
    assert gate["if"] == "always()"
    run_script = gate["run"]
    for var in ("MASKARA_EXIT", "DOOR_EXIT", "VERIFY_EXIT"):
        assert f'"${{{var}:-}}" != "0"' in run_script
    assert '"${STALE_APPROVAL_REMAINS:-}" != "false"' in run_script
