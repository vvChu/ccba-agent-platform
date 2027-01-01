"""Tests and Hypothesis PBTs for _peer_prompt_context.py."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ccba_harness import _peer_prompt_context as ctx_mod
from ccba_harness import peer as peer_mod
from ccba_harness._peer_dedup import build_dispatch_dedup_key
from ccba_harness._peer_profiles import AUDIT_BASE_SYSTEM_PROMPT, inject_turn_budget_guidance
from ccba_harness._peer_refusal_guard import DEFAULT_LOCAL_PROMPT_MAX_BYTES
from ccba_harness._peer_watchdog import _resolve_grok_profile_options
from ccba_harness.cli.commands.peer import run_peer_dispatch_cli

pytestmark = pytest.mark.fast


def _git(repo: Path, *args: str) -> str:
    """Run a git command inside repo and return stdout."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout


def _init_repo(tmp_path: Path) -> Path:
    """Initialize a minimal git repository with branch main and an initial commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "src").mkdir()
    (repo / "tests").mkdir()
    (repo / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (repo / "tests" / "test_app.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    return repo


def _base_opts(ws: Path, profile: str = "code_review", max_turns: int = 8) -> dict[str, Any]:
    """Return baseline resolved dispatch options for enrichment tests."""
    return {
        "max_turns": max_turns,
        "tools": ["read_file", "grep", "list_dir"],
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "effective_profile": profile,
        "workspace_root": ws,
        "explicit_max_turns": False,
        "timeout": 60.0,
        "reasoning_effort": "high",
    }


def test_code_review_diff_complete_and_prod_complete_and_partial(tmp_path: Path) -> None:
    """Verify 3-tier suggested_max_turns (5, 6, None) and merge-base diff without reverse hunks."""
    repo = _init_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/x")
    (repo / "src" / "app.py").write_text("def run():\n    return 42\n", encoding="utf-8")
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "feat change")
    _git(repo, "checkout", "main")
    (repo / "src" / "main_only.py").write_text("MAIN_ONLY = True\n", encoding="utf-8")
    _git(repo, "add", "src/main_only.py")
    _git(repo, "commit", "-m", "main advance")
    _git(repo, "checkout", "feat/x")

    prompt = repo / "prompt.md"
    prompt.write_text("---\nrequest_id: r1\n---\n\nReview changes.\n", encoding="utf-8")
    out, sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        prompt.read_text(encoding="utf-8"), prompt, _base_opts(repo)
    )
    assert (sug, mode) == (5, "diff_complete")
    assert "return 42" in out
    assert "MAIN_ONLY" not in out

    # Add large test file so prod stays complete while non-prod is omitted -> Tier 2 (6)
    (repo / "tests" / "test_big.py").write_text(
        ("x = '" + "a" * 100 + "'\n") * 400, encoding="utf-8"
    )
    out2, sug2, mode2 = ctx_mod.enrich_prompt_with_workspace_context(
        prompt.read_text(encoding="utf-8"), prompt, _base_opts(repo)
    )
    assert (sug2, mode2) == (6, "diff_prod_complete")
    assert "tests/test_big.py" in out2
    assert "[OMITTED FROM INLINE DIFF" in out2

    # Add huge prod file -> Tier 3 (None)
    (repo / "src" / "huge.py").write_text(("y = '" + "b" * 100 + "'\n") * 400, encoding="utf-8")
    _, sug3, mode3 = ctx_mod.enrich_prompt_with_workspace_context(
        prompt.read_text(encoding="utf-8"), prompt, _base_opts(repo)
    )
    assert (sug3, mode3) == (None, "diff_partial")


def test_secret_denied_path_never_inlined_or_nudged(tmp_path: Path) -> None:
    """Case-folded secret paths are withheld from diff and [OMITTED...], forcing Tier 3."""
    repo = _init_repo(tmp_path)
    env_dummy = "".join(("sk", "-", "proj-", "1234567890", "abcdef"))
    src_dummy = "".join(("sk", "-", "1234567890", "1234567890", "1234"))
    (repo / ".ENV").write_text(
        "=".join((f"OPENAI_API_{'KEY'}", env_dummy)) + "\n", encoding="utf-8"
    )
    (repo / "id_ed25519").write_text("PRIVATE KEY\n", encoding="utf-8")
    (repo / "cert.p12").write_bytes(b"\x00\x01binary")
    (repo / "src" / "secret_scanner.py").write_text(f"API_KEY = '{src_dummy}'\n", encoding="utf-8")
    prompt = repo / "prompt.md"
    raw = "---\nrequest_id: r2\n---\n\nReview.\n"
    prompt.write_text(raw, encoding="utf-8")

    rendered, sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo)
    )
    assert (sug, mode) == (None, "diff_partial")
    for denied_item in (".ENV", "id_ed25519", "cert.p12", env_dummy):
        assert denied_item not in rendered
    assert "src/secret_scanner.py" in rendered
    assert src_dummy not in rendered


def test_merge_base_missing_or_unborn_head_or_maskara_error_noops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mode A returns exact 3-tuple no-op on unborn HEAD, missing merge-base, or Maskara failure."""
    # Unborn HEAD
    unborn = tmp_path / "unborn"
    unborn.mkdir()
    _git(unborn, "init", "-b", "main")
    (unborn / "a.py").write_text("x = 1\n", encoding="utf-8")
    prompt = unborn / "p.md"
    raw = "Review please."
    assert ctx_mod.enrich_prompt_with_workspace_context(raw, prompt, _base_opts(unborn)) == (
        raw,
        None,
        None,
    )

    # Missing merge-base (unrelated history / failure) -> NO HEAD fallback
    repo = _init_repo(tmp_path)
    (repo / "src" / "app.py").write_text("def run():\n    return 99\n", encoding="utf-8")
    orig_git = ctx_mod._run_git_ro

    def _no_mb(root: Path, args: tuple[str, ...]) -> str | None:
        if "merge-base" in args:
            return None
        return orig_git(root, args)

    monkeypatch.setattr(ctx_mod, "_run_git_ro", _no_mb)
    assert ctx_mod.enrich_prompt_with_workspace_context(raw, repo / "p.md", _base_opts(repo)) == (
        raw,
        None,
        None,
    )

    # target_ref == "HEAD" (detached/orphan without main/origin) -> no-op (COND-HEAD-BASE-TIER)
    monkeypatch.setattr(ctx_mod, "_run_git_ro", orig_git)
    monkeypatch.setattr(ctx_mod, "resolve_git_base_ref", lambda _root: "HEAD")
    assert ctx_mod.enrich_prompt_with_workspace_context(raw, repo / "p.md", _base_opts(repo)) == (
        raw,
        None,
        None,
    )
    monkeypatch.undo()

    # Maskara failure -> fail-closed no-op
    monkeypatch.setattr(ctx_mod, "_run_git_ro", orig_git)
    monkeypatch.setattr(
        ctx_mod, "_load_maskara_redactor", lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    assert ctx_mod.enrich_prompt_with_workspace_context(raw, repo / "p.md", _base_opts(repo)) == (
        raw,
        None,
        None,
    )


def test_quoted_rename_delete_and_binary_diff_splitting(tmp_path: Path) -> None:
    """Verify patch splitter handles quoted paths, renames, deletions, and binary patches."""
    repo = _init_repo(tmp_path)
    diff_text = "\n".join(
        [
            'diff --git "a/src/a file.py" "b/src/a file.py"',
            "--- a/src/a file.py",
            "+++ b/src/a file.py",
            "@@ -1 +1 @@",
            "-x = 1",
            "+x = 2",
            "diff --git a/src/old.py b/src/new.py",
            "similarity index 90%",
            "rename from src/old.py",
            "rename to src/new.py",
            "diff --git a/src/gone.py b/src/gone.py",
            "deleted file mode 100644",
            "--- a/src/gone.py",
            "+++ /dev/null",
            "@@ -1 +0,0 @@",
            "-old = 1",
            "diff --git a/src/blob.dat b/src/blob.dat",
            "Binary files a/src/blob.dat and b/src/blob.dat differ",
        ]
    )
    prod, non_prod, _, _, withheld = ctx_mod._collect_diff_entries(repo, diff_text, "")
    prod_paths = [p for p, _ in prod]
    assert "src/a file.py" in prod_paths
    assert "src/new.py" in prod_paths
    assert "src/gone.py" in prod_paths
    assert "src/blob.dat" not in prod_paths
    assert not non_prod
    assert withheld == 1


def test_anchor_excerpts_all_formats_and_clamp_sets_partial(tmp_path: Path) -> None:
    """Verify :10, :L10, #L10 anchor extraction and >40-line clamp keeping audit_plan at 9."""
    repo = _init_repo(tmp_path)
    for idx in range(1, 4):
        (repo / "src" / f"m{idx}.py").write_text(
            "\n".join(f"line_{n} = {n}" for n in range(1, 80)), encoding="utf-8"
        )
    raw = "Inspect src/m1.py:15, src/m2.py:L20, and src/m3.py#L25."
    rendered, sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, repo / "p.md", _base_opts(repo, profile="audit_plan", max_turns=9)
    )
    assert (sug, mode) == (7, "anchors_complete")
    assert "[AUTO-INJECTED ANCHOR EXCERPTS]" in rendered
    assert "15: line_15 = 15" in rendered
    assert "20: line_20 = 20" in rendered
    assert "25: line_25 = 25" in rendered

    # Explicit range > 40 lines clamps and increments omitted_anchors -> keeps max_turns unchanged
    raw_big = "Inspect src/m1.py:1-60, src/m2.py:L20, and src/m3.py#L25."
    _, sug2, mode2 = ctx_mod.enrich_prompt_with_workspace_context(
        raw_big, repo / "p.md", _base_opts(repo, profile="audit_plan", max_turns=9)
    )
    assert (sug2, mode2) == (None, "anchors_partial")


def test_explicit_max_turns_setter_dedup_key_and_dry_run_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify explicit_max_turns, kill-switch in dedup key, and --dry-run post-enrichment turns."""
    repo = _init_repo(tmp_path)
    (repo / "src" / "app.py").write_text("def run():\n    return 7\n", encoding="utf-8")
    spec = peer_mod.PROFILE_SPECS["code_review"]
    opts_auto = _resolve_grok_profile_options(
        spec, None, None, None, False, None, None, effective_profile="code_review"
    )
    opts_exp = _resolve_grok_profile_options(
        spec, None, 8, None, False, None, None, effective_profile="code_review"
    )
    assert opts_auto["explicit_max_turns"] is False
    assert opts_exp["explicit_max_turns"] is True

    # Kill-switch toggles build_dispatch_dedup_key
    target = repo / "out.md"
    monkeypatch.setenv("CCBA_PEER_AUTO_CONTEXT", "1")
    k_on = build_dispatch_dedup_key(
        target, "r1", "sha", "code_review", None, None, None, False, False, "ws"
    )
    monkeypatch.setenv("CCBA_PEER_AUTO_CONTEXT", "0")
    k_off = build_dispatch_dedup_key(
        target, "r1", "sha", "code_review", None, None, None, False, False, "ws"
    )
    assert k_on != k_off

    # Dry-run shows Max Turns: 5 when auto-context is enabled
    monkeypatch.setenv("CCBA_PEER_AUTO_CONTEXT", "1")
    pe = repo / ".md" / "peer_exchange"
    pe.mkdir(parents=True)
    prompt = pe / "prompt_cr.md"
    prompt.write_text(
        "---\nrequest_id: r-dry\nprofile: code_review\noutput_path: .md/peer_exchange/out.md\n---\n\nCheck.\n",
        encoding="utf-8",
    )
    rc = run_peer_dispatch_cli(
        ["--prompt-file", str(prompt), "--root", str(repo), "--model", "grok-4.7", "--dry-run"]
    )
    assert rc == 0
    captured = capsys.readouterr().out
    assert "[DRY-RUN] Max Turns: 5" in captured


def test_execute_candidate_once_catches_prepare_error_for_failover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_execute_candidate_once returns False and records error instead of aborting failover."""
    prompt = tmp_path / "p.md"
    prompt.write_text("Body", encoding="utf-8")
    monkeypatch.setattr(
        peer_mod,
        "prepare_effective_prompt_file",
        lambda *a, **kw: (_ for _ in ()).throw(OSError("disk full")),
    )
    diag: dict[str, Any] = {}
    ok = peer_mod._execute_candidate_once(
        prompt,
        tmp_path / "out.md",
        "grok-4.7",
        _base_opts(tmp_path),
        False,
        "sid-x",
        diag_out=diag,
        is_fallback=False,
        cwd=tmp_path,
    )
    assert ok is False
    assert "OSError" in diag.get("error", "")


def test_diff_first_guidance_and_anti_duplicate_read_global() -> None:
    """Anti-duplicate-read is global while Verbatim/Concise stay local-only."""
    cloud = inject_turn_budget_guidance(
        "Body",
        5,
        tools_enabled=True,
        profile="code_review",
        is_local=False,
        inline_context_mode="diff_complete",
    )
    assert "Anti-duplicate-read" in cloud
    assert "Diff-First / Excerpt-First Verification" in cloud
    assert "Verbatim Evidence Lock" not in cloud
    assert "Concise Output" not in cloud


@settings(derandomize=True, max_examples=50, deadline=None)
@given(
    prod_sizes=st.lists(st.integers(min_value=100, max_value=8_000), min_size=1, max_size=6),
    test_sizes=st.lists(st.integers(min_value=100, max_value=8_000), min_size=0, max_size=6),
)
def test_pbt_tiered_diff_budget_prioritizes_prod(
    prod_sizes: list[int], test_sizes: list[int]
) -> None:
    """PBT: Prod patches are always packed before non-prod patches within 24 KB."""
    prod = [
        (f"src/p{i}.py", f"diff --git a/src/p{i}.py b/src/p{i}.py\n" + "+" * sz)
        for i, sz in enumerate(prod_sizes)
    ]
    tests = [
        (f"tests/test_{i}.py", f"diff --git a/tests/test_{i}.py b/tests/test_{i}.py\n" + "+" * sz)
        for i, sz in enumerate(test_sizes)
    ]
    block, om_prod, om_non_prod = ctx_mod._pack_tiered_diff_block(
        prod, tests, [], [], ctx_mod.DEFAULT_DIFF_BUDGET_BYTES
    )
    assert len(block.encode("utf-8")) <= ctx_mod.DEFAULT_DIFF_BUDGET_BYTES
    if om_prod:
        # Whenever any prod patch is omitted, NO test patch body may be inlined.
        for rel, _ in tests:
            assert f"diff --git a/{rel} " not in block
    assert set(om_prod).isdisjoint(om_non_prod)


def test_symlink_to_secret_is_never_read_or_inlined(tmp_path: Path) -> None:
    """In-repo symlink with benign name pointing to .env is refused in both modes."""
    repo = _init_repo(tmp_path)
    symlink_dummy = "".join(("sk", "-", "symlink-", "testval-", "123456"))
    (repo / ".env").write_text("=".join((f"API_{'KEY'}", symlink_dummy)) + "\n", encoding="utf-8")
    link = repo / "src" / "benign.py"
    try:
        link.symlink_to(repo / ".env")
    except OSError:
        pytest.skip("symlinks unavailable")
    prompt = repo / "p.md"
    raw = "Inspect src/benign.py:1."
    cr_out, sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo, profile="code_review")
    )
    assert symlink_dummy not in cr_out
    assert (sug, mode) == (None, None)
    ap_out, ap_sug, ap_mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo, profile="audit_plan", max_turns=9)
    )
    assert symlink_dummy not in ap_out
    assert (ap_sug, ap_mode) == (None, None)


def test_dedup_workspace_digest_tracks_moved_merge_base(tmp_path: Path) -> None:
    """Moving branch base ref changes _resolve_workspace_state_digest inside TTL window."""
    from ccba_harness._peer_dedup import _resolve_workspace_state_digest

    repo = _init_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/base-move")
    (repo / "src" / "app.py").write_text("def run():\n    return 5\n", encoding="utf-8")
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "feat")
    d1 = _resolve_workspace_state_digest(repo)
    _git(repo, "checkout", "main")
    (repo / "src" / "base_extra.py").write_text("X = 1\n", encoding="utf-8")
    _git(repo, "add", "src/base_extra.py")
    _git(repo, "commit", "-m", "advance main")
    _git(repo, "checkout", "feat/base-move")
    _git(repo, "rebase", "main")
    d2 = _resolve_workspace_state_digest(repo)
    assert d1 and d2 and d1 != d2


@settings(derandomize=True, max_examples=30, deadline=None)
@given(
    raw_len=st.integers(min_value=100, max_value=39_500),
    redacted_item_count=st.integers(min_value=0, max_value=8),
)
def test_pbt_local_prompt_never_exceeds_40960_after_maskara(
    tmp_path_factory: pytest.TempPathFactory, raw_len: int, redacted_item_count: int
) -> None:
    """PBT: is_local=True rendered prompt stays <= 40,960 B even when Maskara expands text."""
    base = tmp_path_factory.mktemp("pbt_local")
    repo = _init_repo(base)
    dummy_val = "".join(("sk", "-", "1234567890", "1234567890", "1234567890"))
    items = "\n".join(f"ITEM_{i} = '{dummy_val}'" for i in range(redacted_item_count))
    (repo / "src" / "app.py").write_text(f"x = 1\n{items}\n" + "a = 1\n" * 400, encoding="utf-8")
    raw = "R" * raw_len
    prompt = repo / "p.md"
    prompt.write_text(raw, encoding="utf-8")
    opts = _base_opts(repo, profile="code_review", max_turns=4)
    rendered = ctx_mod.render_prompt_with_context_and_budget(raw, prompt, opts, is_local=True)
    plain_trailer = inject_turn_budget_guidance(
        raw, 4, tools_enabled=True, profile="code_review", is_local=True
    )
    if len(plain_trailer.encode("utf-8")) <= DEFAULT_LOCAL_PROMPT_MAX_BYTES:
        assert len(rendered.encode("utf-8")) <= DEFAULT_LOCAL_PROMPT_MAX_BYTES
    else:
        assert opts["inline_context_mode"] is None


def test_excluded_docs_index_and_minified_artifacts_preserve_diff_complete(tmp_path: Path) -> None:
    """Excluded docs/index.html and minified assets never crowd out real diffs; similar paths stay."""
    repo = _init_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/excl")
    (repo / "docs").mkdir()
    (repo / "assets").mkdir()
    (repo / "docs" / "index.html").write_text(
        "<html>" + "x" * 35_000 + "</html>\n", encoding="utf-8"
    )
    (repo / "assets" / "app.min.js").write_text("var a=" + "1" * 30_000 + ";\n", encoding="utf-8")
    (repo / "assets" / "app.min.css").write_text("body{color:red}\n", encoding="utf-8")
    (repo / "assets" / "app.js.map").write_text('{"version":3}\n', encoding="utf-8")
    (repo / "tests" / "test_app.py").write_text(
        "def test_ok():\n    assert 2 == 2\n", encoding="utf-8"
    )
    (repo / "README.md").write_text("# Updated guide\n", encoding="utf-8")
    prompt = repo / "p.md"
    raw = "---\nrequest_id: r-excl\n---\n\nReview.\n"
    prompt.write_text(raw, encoding="utf-8")

    rendered, sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo)
    )
    assert (sug, mode) == (5, "diff_complete")
    assert "assert 2 == 2" in rendered
    assert "# Updated guide" in rendered
    for excluded in (
        "docs/index.html",
        "assets/app.min.js",
        "assets/app.min.css",
        "assets/app.js.map",
    ):
        assert excluded not in rendered

    # Negative controls: nested src/docs/index.html and src/min.js must NOT be excluded
    (repo / "src" / "docs").mkdir()
    (repo / "src" / "docs" / "index.html").write_text("<p>real app</p>\n", encoding="utf-8")
    (repo / "src" / "min.js").write_text("export const x = 1;\n", encoding="utf-8")
    rendered2, sug2, mode2 = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo)
    )
    assert (sug2, mode2) == (5, "diff_complete")
    assert "src/docs/index.html" in rendered2
    assert "src/min.js" in rendered2


def test_large_corpus_branch_caps_summary_header_and_prioritizes_target_files(
    tmp_path: Path,
) -> None:
    """700+ changed corpus files do not blow 24 KB summary header, and target_files pack first."""
    repo = _init_repo(tmp_path)
    (repo / "legal_docs").mkdir()
    for idx in range(700):
        (repo / "legal_docs" / f"doc_{idx:04d}_long_corpus_bundle_table.csv").write_text(
            f"col1,col2\n{idx},val\n", encoding="utf-8"
        )
    (repo / "scripts").mkdir()
    (repo / "scripts" / "spoke_cli.py").write_text(
        "def upgrade_v25() -> int:\n    return 25\n", encoding="utf-8"
    )
    prompt = repo / "prompt_review.md"
    raw = (
        "---\nrequest_id: req-large-corpus\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: Spoke Wave 2\ntimestamp: '2026-12-28T06:00:00Z'\n"
        "output_path: .md/peer_exchange/out.md\ntarget_files:\n  - scripts/spoke_cli.py\n---\nReview.\n"
    )
    prompt.write_text(raw, encoding="utf-8")

    rendered, _sug, mode = ctx_mod.enrich_prompt_with_workspace_context(
        raw, prompt, _base_opts(repo)
    )
    assert mode == "diff_partial"
    assert "[AUTO-INJECTED DIFF SUMMARY]" in rendered
    assert "... (+" in rendered
    assert "diff --git a/scripts/spoke_cli.py b/scripts/spoke_cli.py" in rendered
    assert "def upgrade_v25() -> int:" in rendered

    # Tiny budget edge cases (< 256 B) never exceed budget_bytes
    prod = [("scripts/a.py", "diff --git a/scripts/a.py b/scripts/a.py\n+1")]
    blk_tiny, om_p, _ = ctx_mod._pack_tiered_diff_block(prod, [], [], [], 20)
    assert blk_tiny == ""
    assert om_p == ["scripts/a.py"]
    blk_120, _, _ = ctx_mod._pack_tiered_diff_block(prod, [], [], [], 120)
    assert len(blk_120.encode("utf-8")) <= 120


@settings(derandomize=True, max_examples=50, deadline=None)
@given(
    budget=st.integers(min_value=0, max_value=24_576),
    n_corpus=st.integers(min_value=1, max_value=60),
    target_idx=st.integers(min_value=0, max_value=59),
)
def test_pbt_summary_header_and_target_priority_never_exceed_budget(
    budget: int, n_corpus: int, target_idx: int
) -> None:
    """PBT: Any budget 0..24576 stays <= budget and prioritizes target prod before tests."""
    t_rel = f"scripts/t_{target_idx % n_corpus}.py"
    prod = [
        (f"legal/c_{i:03d}.csv", f"diff --git a/legal/c_{i:03d}.csv b/legal/c_{i:03d}.csv\n+x")
        for i in range(n_corpus)
    ] + [(t_rel, f"diff --git a/{t_rel} b/{t_rel}\n+target")]
    tests = [("tests/test_x.py", "diff --git a/tests/test_x.py b/tests/test_x.py\n+t")]
    block, om_prod, _ = ctx_mod._pack_tiered_diff_block(
        prod, tests, [], [], budget, target_set=frozenset({t_rel})
    )
    assert len(block.encode("utf-8")) <= budget
    if om_prod:
        assert "diff --git a/tests/test_x.py " not in block


def test_arch_audit_post_impl_diff_vs_pre_impl_anchors_and_dry_run(tmp_path: Path) -> None:
    """Post-Impl arch_audit gets 24 KB git diff while Pre-Impl arch_audit keeps plan anchors."""
    from ccba_harness._peer_models import PeerPromptEnvelope
    from ccba_harness._peer_profiles import PROFILE_SPECS

    repo = _init_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/arch-diff")
    (repo / "src" / "app.py").write_text("def run():\n    return 2\n", encoding="utf-8")

    # 1. Post-Impl arch_audit (request_type: review) via direct enrich (without opts['system_prompt'])
    pe_dir = repo / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    p_rev = pe_dir / "prompt_grok_review_arch.md"
    raw_rev = (
        "---\nrequest_id: req-arch-rev-01\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: arch_audit\nsubject: Post-Impl Arch Review\n"
        "output_path: .md/peer_exchange/grok_arch_rev.md\n---\n"
        "Check `src/app.py:1-2`.\n"
    )
    p_rev.write_text(raw_rev, encoding="utf-8")
    enriched_direct, turns_direct, mode_direct = ctx_mod.enrich_prompt_with_workspace_context(
        raw_rev,
        p_rev,
        {"effective_profile": "arch_audit", "tools": ["read_file"], "workspace_root": repo},
    )
    assert mode_direct == "diff_complete"
    assert turns_direct == 5
    assert "[AUTO-INJECTED DIFF SUMMARY]" in enriched_direct
    assert "diff --git a/src/app.py" in enriched_direct

    # 2. Full _resolve_grok_profile_options + preview_dry_run_opts parity
    env_rev = PeerPromptEnvelope(
        request_id="req-arch-rev-01",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="arch_audit",
        subject="Post-Impl Arch Review",
        output_path=".md/peer_exchange/grok_arch_rev.md",
    )
    opts_rev = _resolve_grok_profile_options(
        PROFILE_SPECS["arch_audit"],
        env_rev,
        None,
        None,
        False,
        None,
        None,
        p_rev,
        effective_profile="arch_audit",
    )
    prev_rev = ctx_mod.preview_dry_run_opts(opts_rev, p_rev, raw_rev, "grok-4.7", repo)
    assert prev_rev["inline_context_mode"] == "diff_complete"
    assert prev_rev["max_turns"] == 5

    # 3. Pre-Impl arch_audit (request_type: plan) stays on anchor excerpts (not git diff)
    p_plan = pe_dir / "prompt_grok_plan_arch.md"
    raw_plan = (
        "---\nrequest_id: req-arch-plan-01\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: plan\nprofile: arch_audit\nsubject: Pre-Impl Arch Plan\n"
        "output_path: .md/peer_exchange/grok_arch_plan.md\n---\n"
        "Inspect `src/app.py:1-2`.\n"
    )
    p_plan.write_text(raw_plan, encoding="utf-8")
    enriched_plan, _, mode_plan = ctx_mod.enrich_prompt_with_workspace_context(
        raw_plan,
        p_plan,
        {"effective_profile": "arch_audit", "tools": ["read_file"], "workspace_root": repo},
    )
    assert mode_plan == "anchors_partial"
    assert "[AUTO-INJECTED ANCHOR EXCERPTS]" in enriched_plan
    assert "[AUTO-INJECTED DIFF SUMMARY]" not in enriched_plan


def test_signoff_rubric_lock_phase_and_local_40kb_ceiling(tmp_path: Path) -> None:
    """Verify [SIGNOFF RUBRIC LOCK] matches code vs plan phase and enforces <= 40,960 B on local."""
    from ccba_harness._peer_profiles import CODE_REVIEW_SYSTEM_PROMPT

    p = tmp_path / "prompt_signoff.md"
    raw_small = "---\nrequest_id: req-s1\n---\nSignoff delta.\n"
    opts_code: dict[str, Any] = {
        "max_turns": 4,
        "tools": ["read_file"],
        "system_prompt": CODE_REVIEW_SYSTEM_PROMPT,
        "effective_profile": "signoff_diff",
        "workspace_root": tmp_path,
    }
    rendered_code = ctx_mod.render_prompt_with_context_and_budget(
        raw_small, p, opts_code, is_local=True
    )
    assert "[SIGNOFF RUBRIC LOCK]" in rendered_code
    assert "Blocking Rule (Code Review):" in rendered_code

    opts_plan = {**opts_code, "system_prompt": AUDIT_BASE_SYSTEM_PROMPT}
    rendered_plan = ctx_mod.render_prompt_with_context_and_budget(
        raw_small, p, opts_plan, is_local=True
    )
    assert "[SIGNOFF RUBRIC LOCK]" in rendered_plan
    assert "Blocking Rule (Plan Audit):" in rendered_plan

    # Near-40KB raw prompt on local falls back to raw so trailer never breaks 40,960 B hard ceiling
    raw_near_cap = "A" * (DEFAULT_LOCAL_PROMPT_MAX_BYTES - 100)
    rendered_cap = ctx_mod.render_prompt_with_context_and_budget(
        raw_near_cap, p, opts_code, is_local=True
    )
    assert rendered_cap == raw_near_cap
    assert len(rendered_cap.encode("utf-8")) <= DEFAULT_LOCAL_PROMPT_MAX_BYTES
