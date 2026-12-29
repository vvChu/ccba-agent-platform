"""_peer_co_review.py - Multi-agent peer co-review orchestration and consensus synthesis (ADR-0065)."""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from ._peer_models import (
    CombinedTelemetry,
    PeerCondition,
    PeerConsensusReport,
    PeerPromptEnvelope,
    PeerVerdictBlock,
    PeerVerdictTelemetry,
    ProfileTelemetryItem,
    extract_frontmatter,
    parse_envelope_from_md,
    parse_verdict_from_md,
    render_prompt_header,
)
from ._peer_profiles import PROFILE_SPECS, VERDICT_LATTICE_RANK, VerdictType
from ._peer_progress import peer_sigterm_guard


def _merge_profile_conditions(
    comp_profiles: list[str],
    verdicts: dict[str, PeerVerdictBlock],
) -> list[PeerCondition]:
    """Deduplicates and OR-merges blocking conditions across completed profiles."""
    consolidated: list[PeerCondition] = []
    seen_descs: dict[str, PeerCondition] = {}
    for prof in comp_profiles:
        for cond in verdicts[prof].conditions:
            key = cond.description.strip().lower()
            if key in seen_descs:
                seen_descs[key].blocking = seen_descs[key].blocking or cond.blocking
                if prof not in seen_descs[key].source_profiles:
                    seen_descs[key].source_profiles.append(prof)
            else:
                new_c = PeerCondition(
                    id=cond.id,
                    description=cond.description,
                    blocking=cond.blocking,
                    source_profile=prof,
                    source_profiles=[prof],
                )
                seen_descs[key] = new_c
                consolidated.append(new_c)
    return consolidated


def _intersect_reviewed_files_sha256(
    comp_profiles: list[str],
    verdicts: dict[str, PeerVerdictBlock],
) -> dict[str, str] | None:
    """Intersect non-None reviewed_files_sha256 maps across completed profiles (preserving `{}`)."""
    from ._door_snapshot import BULK_OVERFLOW_SENTINEL_KEY, TOCTOU_MODIFIED_SENTINEL

    if not comp_profiles:
        return None
    raw_maps = [verdicts[p].reviewed_files_sha256 for p in comp_profiles]
    if any(m is None for m in raw_maps):
        return None
    maps: list[dict[str, str]] = [m for m in raw_maps if m is not None]
    if any(BULK_OVERFLOW_SENTINEL_KEY in m for m in maps):
        common: dict[str, str] = {}
        if all(m.get(BULK_OVERFLOW_SENTINEL_KEY) == "1" for m in maps):
            common[BULK_OVERFLOW_SENTINEL_KEY] = "1"
        all_keys = sorted({k for m in maps for k in m if k != BULK_OVERFLOW_SENTINEL_KEY})
        for key in all_keys:
            vals = [m.get(key) for m in maps]
            first = vals[0]
            if (
                first is not None
                and first != TOCTOU_MODIFIED_SENTINEL
                and all(v == first for v in vals)
            ):
                common[key] = first
            else:
                common[key] = TOCTOU_MODIFIED_SENTINEL
        return common
    common = dict(maps[0])
    for m in maps[1:]:
        common = {k: v for k, v in common.items() if m.get(k) == v}
    return common


def _consolidate_peer_conditions(
    comp_profiles: list[str],
    failed_profiles: list[str],
    verdicts: dict[str, PeerVerdictBlock],
) -> list[PeerCondition]:
    """Consolidates conditions with deterministic ordering, quorum failure, and degraded-reasoning checks."""
    consolidated = _merge_profile_conditions(comp_profiles, verdicts)
    if failed_profiles:
        msg = f"Missing peer review from profiles: {', '.join(failed_profiles)}"
        consolidated.append(
            PeerCondition(
                id="COND-QUORUM-FAIL",
                description=msg,
                blocking=True,
                source_profile="orchestrator",
                source_profiles=["orchestrator"],
            )
        )
    degraded = [
        p
        for p in comp_profiles
        if isinstance(verdicts[p].telemetry, PeerVerdictTelemetry)
        and verdicts[p].telemetry.degraded_reasoning  # type: ignore[union-attr]
    ]
    if degraded:
        msg = f"High/xhigh reasoning profile returned 0 reasoning_tokens (silent reasoning degradation in: {', '.join(degraded)})."
        consolidated.append(
            PeerCondition(
                id="COND-DEGRADED-REASONING",
                description=msg,
                blocking=True,
                source_profile="telemetry",
                source_profiles=degraded,
            )
        )
    return consolidated


def _to_profile_telemetry_item(tel: PeerVerdictTelemetry) -> ProfileTelemetryItem:
    """Converts a single PeerVerdictTelemetry into a ProfileTelemetryItem."""
    raw_sid = (tel.session_id or "").strip()
    clean_sid = raw_sid if raw_sid and raw_sid.lower() not in {"none", "unknown"} else None
    return ProfileTelemetryItem(
        model=tel.primary_model,
        session_id=clean_sid,
        input_tokens=tel.input_tokens or 0,
        output_tokens=tel.output_tokens or 0,
        reasoning_tokens=tel.reasoning_tokens or 0,
        cached_read_tokens=tel.cached_read_tokens or 0,
        total_tokens=tel.total_tokens or 0,
        cost_usd=round(tel.cost_usd or 0.0, 4),
        duration_seconds=round(tel.duration_seconds or 0.0, 2),
    )


def format_co_review_session_ids(report: Any) -> str | None:
    """Format per-profile session_id summary line for peer-co-review CLI output."""
    tel = getattr(report, "combined_telemetry", None)
    bd = getattr(tel, "profile_breakdown", None) if tel is not None else None
    if not isinstance(bd, dict):
        return None
    parts = [
        f"{prof}={sid}"
        for prof, item in bd.items()
        if (sid := str(getattr(item, "session_id", "") or "").strip())
    ]
    return f"Session IDs: {', '.join(parts)}" if parts else None


def render_co_review_cli_output(report: Any, as_json: bool) -> int:
    """Print co-review consensus summary (including per-profile session IDs) and return exit code."""
    if as_json:
        print(report.model_dump_json(indent=2))
    else:
        print(f"[OK] Consensus Verdict: {report.verdict} (Risk: {report.risk_score}/5)")
        print(
            f"Quorum: {len(report.completed_profiles)}/{len(report.expected_profiles)} completed."
        )
        if sid_line := format_co_review_session_ids(report):
            print(sid_line)
        if report.conditions:
            print(f"Conditions ({len(report.conditions)}):")
            for c in report.conditions:
                tag = "[BLOCKING]" if c.blocking else "[ADVISORY]"
                print(f"  - {c.id} {tag}: {c.description}")
    if report.verdict in ("APPROVE", "APPROVE_PLAN", "FINAL_ACCEPT", "GATE_PASS"):
        return 0
    if report.verdict in ("APPROVE_WITH_CONDITIONS", "APPROVE_WITH_RESERVATIONS"):
        return 2
    if report.verdict == "REVISE_PLAN":
        return 3
    if report.verdict in ("REJECT", "REJECT_PLAN", "GATE_FAIL"):
        return 4
    return 5 if report.verdict == "HANDOFF" else 1


def _consolidate_peer_telemetry(
    comp_profiles: list[str],
    verdicts: dict[str, PeerVerdictBlock],
    duration_seconds: float,
) -> CombinedTelemetry | None:
    """Consolidates profile telemetry into CombinedTelemetry without failing consensus synthesis."""
    try:
        agg = {"total": 0, "inp": 0, "out": 0, "rsn": 0, "cached": 0}
        cost_usd, sum_secs, all_exact, has_any = 0.0, 0.0, True, False
        breakdown: dict[str, ProfileTelemetryItem] = {}
        for prof in comp_profiles:
            tel = verdicts[prof].telemetry
            if isinstance(tel, PeerVerdictTelemetry):
                has_any = True
                agg["total"] += tel.total_tokens or 0
                agg["inp"] += tel.input_tokens or 0
                agg["out"] += tel.output_tokens or 0
                agg["rsn"] += tel.reasoning_tokens or 0
                agg["cached"] += tel.cached_read_tokens or 0
                cost_usd += tel.cost_usd or 0.0
                sum_secs += tel.duration_seconds or 0.0
                all_exact = all_exact and (tel.cost_mode == "exact")
                breakdown[prof] = _to_profile_telemetry_item(tel)
            else:
                all_exact = False
        if not has_any:
            return None
        return CombinedTelemetry(
            total_tokens=agg["total"],
            input_tokens=agg["inp"],
            output_tokens=agg["out"],
            reasoning_tokens=agg["rsn"],
            cached_read_tokens=agg["cached"],
            cost_usd=round(cost_usd, 4),
            wall_seconds=round(duration_seconds, 2),
            sum_agent_seconds=round(sum_secs, 2),
            cost_mode="exact" if all_exact else "estimated",
            profile_breakdown=breakdown,
        )
    except Exception:
        return None


def _resolve_baseline_consensus_verdict(
    comp_profiles: list[str],
    failed_profiles: list[str],
    verdicts: dict[str, PeerVerdictBlock],
) -> VerdictType:
    """Computes baseline consensus verdict using strict lattice rank and quorum rules."""
    completed_verdicts = [verdicts[p].verdict for p in comp_profiles]
    if not completed_verdicts:
        return "HANDOFF"
    completed_max = max(completed_verdicts, key=lambda t: VERDICT_LATTICE_RANK.get(t, 0))
    handoff_rank = VERDICT_LATTICE_RANK.get("HANDOFF", 70)
    if failed_profiles and VERDICT_LATTICE_RANK.get(completed_max, 0) < handoff_rank:
        return "HANDOFF"
    return completed_max


def synthesize_verdicts(
    request_id: str,
    verdicts: dict[str, PeerVerdictBlock],
    expected_profiles: Sequence[str] | None = None,
    duration_seconds: float = 0.0,
) -> PeerConsensusReport:
    """Synthesizes multiple peer verdicts into a unified deterministic consensus report (ADR-0065)."""
    if not verdicts and not expected_profiles:
        raise ValueError(
            "Cannot synthesize consensus from empty verdicts and empty expected profiles."
        )
    exp = list(expected_profiles) if expected_profiles is not None else list(verdicts.keys())
    comp = [p for p in exp if p in verdicts]
    failed = [p for p in exp if p not in verdicts]
    pass_set = {"APPROVE", "APPROVE_PLAN", "FINAL_ACCEPT", "GATE_PASS", "APPROVE_WITH_RESERVATIONS"}

    c_verdict = _resolve_baseline_consensus_verdict(comp, failed, verdicts)
    conds = _consolidate_peer_conditions(comp, failed, verdicts)
    valid_risks = [r for p in comp if (r := verdicts[p].risk_score) is not None]
    c_risk = max(valid_risks) if valid_risks else 1
    if c_verdict in pass_set and (any(c.blocking for c in conds) or c_risk >= 4):
        c_verdict = "APPROVE_WITH_CONDITIONS"

    lines = [
        f"Consensus Verdict: **{c_verdict}** (Risk Score: {c_risk}/5).",
        f"Quorum: {len(comp)}/{len(exp)} completed.",
    ]
    if failed:
        lines.append(f"Failed Profiles: {', '.join(failed)}.")
    lines.extend(f"- **{p}** ({verdicts[p].verdict}): {verdicts[p].summary}" for p in comp)
    return PeerConsensusReport(
        request_id=request_id,
        verdict=c_verdict,
        risk_score=c_risk,
        summary="\n".join(lines),
        expected_profiles=exp,
        completed_profiles=comp,
        failed_profiles=failed,
        individual_verdicts=verdicts,
        conditions=conds,
        reviewed_files_sha256=_intersect_reviewed_files_sha256(comp, verdicts),
        combined_telemetry=_consolidate_peer_telemetry(comp, verdicts, duration_seconds),
    )


def render_consensus_report_markdown(report: PeerConsensusReport) -> str:
    """Renders a complete markdown document for a consensus report with standard frontmatter."""
    fm_payload: dict[str, Any] = {
        "request_id": report.request_id,
        "verdict": report.verdict,
        "risk_score": report.risk_score,
        "timestamp": report.created_at,
        "summary": report.summary,
        "profiles": report.completed_profiles,
        "expected_profiles": report.expected_profiles,
        "failed_profiles": report.failed_profiles,
        "conditions": [c.model_dump(exclude_none=True) for c in report.conditions],
    }
    if report.reviewed_files_sha256 is not None:
        fm_payload["reviewed_files_sha256"] = report.reviewed_files_sha256
    if report.combined_telemetry:
        fm_payload["telemetry"] = report.combined_telemetry.model_dump(exclude_none=True)
    header = f"---\n{yaml.dump(fm_payload, sort_keys=False, allow_unicode=True)}---\n"

    body = [
        f"# 🤝 Multi-Agent Peer Consensus Report: `{report.request_id}`\n",
        f"- **Consensus Verdict**: `{report.verdict}`",
        f"- **Consolidated Risk Score**: `{report.risk_score}/5`",
        f"- **Quorum**: `{len(report.completed_profiles)}/{len(report.expected_profiles)}` profiles completed\n",
        "## 1. Executive Summary\n",
        report.summary,
        "\n## 2. Consolidated Conditions\n",
    ]
    for c in report.conditions or []:
        tag = "🔴 [BLOCKING]" if c.blocking else "🟡 [ADVISORY]"
        srcs = (
            ", ".join(c.source_profiles) if c.source_profiles else (c.source_profile or "unknown")
        )
        body.append(f"- **{c.id}** {tag} ({srcs}): {c.description}")
    if not report.conditions:
        body.append("*(No conditions attached)*")
    body.append("\n## 3. Individual Profile Verdicts\n")
    for prof, vb in report.individual_verdicts.items():
        body.append(
            f"### Profile: `{prof}`\n- **Verdict**: `{vb.verdict}` (Risk: `{vb.risk_score or 'N/A'}`)\n- **Summary**: {vb.summary}\n"
        )
    if report.combined_telemetry:
        t = report.combined_telemetry
        body.append(
            f"## 4. Telemetry & Cost Provenance\n\n- **Total Tokens**: {t.total_tokens:,} (Input: {t.input_tokens:,}, Output: {t.output_tokens:,}, Reasoning: {t.reasoning_tokens:,})\n- **Total Cost**: ${t.cost_usd:.4f} (mode: `{t.cost_mode}`)\n- **Duration**: Wall clock `{t.wall_seconds}s` | Sum agent time `{t.sum_agent_seconds}s`\n"
        )
    return header + "\n".join(body) + "\n"


def _run_co_review_workers(
    tasks: list[tuple[str, Path, Path]],
    max_workers: int,
    timeout: float | None,
    worktree: bool,
    workspace_root: Path | None = None,
    *,
    fork_session: bool | None = None,
) -> dict[str, PeerVerdictBlock]:
    """Dispatches co-review profile tasks in parallel via ThreadPoolExecutor."""
    from . import peer as _peer_mod

    def _worker(item: tuple[str, Path, Path]) -> tuple[str, PeerVerdictBlock | None]:
        from ._peer_refusal_guard import suppress_non_canonical_path_warnings  # noqa: PLC0415

        p_name, p_prompt, p_out = item
        spec = PROFILE_SPECS.get(p_name, {})
        with suppress_non_canonical_path_warnings():
            ok = _peer_mod.invoke_grok_cli(
                prompt_path=p_prompt,
                profile=p_name,
                timeout=timeout if timeout is not None else spec.get("timeout"),
                worktree=worktree,
                fork_session=fork_session,
                workspace_root=workspace_root,
            )
        if not ok or not p_out.exists():
            return p_name, None
        out_str, _ = _peer_mod.safe_read_and_hash(p_out)
        return p_name, parse_verdict_from_md(out_str or "")

    verdicts: dict[str, PeerVerdictBlock] = {}
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        for fut in [pool.submit(_worker, t) for t in tasks]:
            try:
                p_name, vb = fut.result()
                if vb is not None:
                    verdicts[p_name] = vb
            except Exception:
                pass
    return verdicts


def _prepare_co_review_tasks(
    profiles: Sequence[str],
    envelope: PeerPromptEnvelope,
    content: str,
    temp_dir: Path,
) -> list[tuple[str, Path, Path]]:
    """Writes isolated per-profile prompt files inside temp_dir and returns worker task tuples."""
    from . import peer as _peer_mod

    tasks: list[tuple[str, Path, Path]] = []
    _, body = extract_frontmatter(content)
    for prof in profiles:
        prof_prompt = temp_dir / f"prompt_{prof}.md"
        prof_out_name = f"grok_{prof}.md"
        prof_env = envelope.model_copy()
        prof_env.profile = prof  # type: ignore[assignment]
        prof_env.output_path = prof_out_name
        _peer_mod.atomic_write_text(prof_prompt, render_prompt_header(prof_env) + body.lstrip())
        tasks.append((prof, prof_prompt, temp_dir / prof_out_name))
    return tasks


def _validate_co_review_profiles(profiles: Sequence[str]) -> None:
    """Validates profile names against PROFILE_SPECS allowlist."""
    for prof in profiles:
        if not re.match(r"^[a-z0-9_]{1,32}$", prof):
            raise ValueError(f"Invalid profile name '{prof}': must match ^[a-z0-9_]{{1,32}}$")
        if prof not in PROFILE_SPECS:
            raise ValueError(
                f"Unknown execution profile '{prof}': must be one of {sorted(PROFILE_SPECS.keys())}"
            )


def _resolve_co_review_final_out(
    prompt_path: Path, output_file: Path | None, eff_root: Path | None
) -> Path:
    """Resolves final output path for a peer-co-review consensus report."""
    from . import _peer_sync

    stem = prompt_path.stem.replace("prompt_", "")
    return (
        _peer_sync.resolve_path_against_root(output_file, eff_root)
        if output_file is not None
        else (prompt_path.parent / f"grok_consensus_{stem}.md")
    )


def _finalize_co_review_report(
    prompt_path: Path,
    output_file: Path | None,
    eff_root: Path | None,
    report: PeerConsensusReport,
    *,
    request_id: str | None = None,
    resume_session_id: str | None = None,
) -> None:
    """Writes consensus markdown, syncs peer_exchange, and mirrors linked worktree artifacts."""
    from . import _peer_sync
    from . import peer as _peer_mod
    from ._peer_refusal_guard import check_parent_verdict_overwrite

    final_out = _resolve_co_review_final_out(prompt_path, output_file, eff_root)
    eff_req_id = request_id or report.request_id
    if not check_parent_verdict_overwrite(
        final_out, request_id=eff_req_id, resume_session_id=resume_session_id
    ):
        return
    _peer_mod.atomic_write_text(final_out, render_consensus_report_markdown(report))
    _peer_mod._sync_if_peer_exchange_dir(final_out.parent)
    _peer_sync.mirror_worktree_peer_artifacts(eff_root, prompt_path, final_out)


def orchestrate_peer_co_review(
    prompt_path: Path,
    profiles: Sequence[str] = ("code_review", "arch_audit"),
    output_file: Path | None = None,
    max_workers: int | None = None,
    timeout: float | None = None,
    worktree: bool = False,
    workspace_root: Path | None = None,
) -> PeerConsensusReport | None:
    """Orchestrates multi-agent co-review execution in parallel threads with isolated outputs (ADR-0065)."""
    from . import _peer_sync
    from . import peer as _peer_mod

    _validate_co_review_profiles(profiles)
    content, _ = _peer_mod.safe_read_and_hash(prompt_path)
    envelope = parse_envelope_from_md(content or "")
    if not envelope:
        return None

    from ._peer_refusal_guard import (
        check_parent_verdict_overwrite,
        warn_non_canonical_exchange_path,
    )

    eff_root = (
        workspace_root.resolve()
        if workspace_root is not None
        else _peer_sync.infer_workspace_root_from_prompt(prompt_path)
    )
    final_out = _resolve_co_review_final_out(prompt_path, output_file, eff_root)
    if not check_parent_verdict_overwrite(
        final_out, request_id=envelope.request_id, resume_session_id=envelope.resume_session_id
    ):
        return None
    warn_non_canonical_exchange_path(prompt_path, final_out, eff_root)
    temp_dir_obj = tempfile.TemporaryDirectory(prefix=f"peer_co_review_{envelope.request_id[:8]}_")
    temp_dir = Path(temp_dir_obj.name)
    try:
        with peer_sigterm_guard():
            with contextlib.suppress(OSError):
                os.chmod(temp_dir, 0o700)
            start_time = time.time()
            from ._peer_telemetry import _OPT_OUT_RESUME_TOKENS  # noqa: PLC0415

            raw_res = str(envelope.resume_session_id or "").strip()
            eff_fork = True if (raw_res and raw_res.lower() not in _OPT_OUT_RESUME_TOKENS) else None
            tasks = _prepare_co_review_tasks(profiles, envelope, content or "", temp_dir)
            workers_count = max_workers if max_workers is not None else min(len(profiles), 4)
            verdicts = _run_co_review_workers(
                tasks,
                workers_count,
                timeout,
                worktree,
                workspace_root=eff_root,
                fork_session=eff_fork,
            )
            report = synthesize_verdicts(
                request_id=envelope.request_id,
                verdicts=verdicts,
                expected_profiles=profiles,
                duration_seconds=time.time() - start_time,
            )
            _finalize_co_review_report(
                prompt_path,
                output_file,
                eff_root,
                report,
                request_id=envelope.request_id,
                resume_session_id=envelope.resume_session_id,
            )
            return report
    finally:
        temp_dir_obj.cleanup()
