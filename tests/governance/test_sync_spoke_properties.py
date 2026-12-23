"""test_sync_spoke_properties.py - Deterministic Hypothesis PBT for spoke sync and adopter."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import yaml

try:
    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover — hypothesis optional in Hub root venv
    pytest.skip("hypothesis not installed", allow_module_level=True)
    HealthCheck = None  # type: ignore[misc]
    given = None  # type: ignore[misc]
    settings = None  # type: ignore[misc]
    st = None  # type: ignore[misc]
from scripts.spoke.spoke_adopter import merge_workspace_context
from scripts.spoke.sync.coordinator import merge_agents_constitution, parse_invariants_section
from scripts.spoke.sync.graduation import (
    INVARIANT_KEY_ALIASES,
    merge_core_invariants_block,
    normalize_invariant_key,
    split_markdown_sections,
)

pytestmark = pytest.mark.fast

_SAFE_WORD_ST = (
    st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters=" "),
        min_size=3,
        max_size=18,
    )
    .map(lambda s: " ".join(s.split()))
    .filter(lambda s: len(s) >= 3)
)

_SECTION_NAME_ST = _SAFE_WORD_ST.filter(lambda s: s.lower() != "core invariants")
_HUB_SUFFIX_ST = st.sampled_from(("", " (ADR-0061)", " v2.0", " (ADR-0058)"))


def _build_invariants_section(entries: list[tuple[str, str]]) -> str:
    """Render a markdown '## Core Invariants' section from (title, body) pairs."""
    lines = ["## Core Invariants", ""]
    for title, body in entries:
        lines.append(f"- **{title}**: {body}")
    return "\n".join(lines) + "\n"


def _build_agents_md(
    title: str,
    invariant_entries: list[tuple[str, str]],
    extra_sections: list[tuple[str, str]],
) -> str:
    """Render a synthetic AGENTS.md document with unique level-2 headings."""
    parts = [f"# {title}\n", _build_invariants_section(invariant_entries).rstrip()]
    for heading, body in extra_sections:
        parts.append(f"## {heading}\n\n{body}")
    return "\n\n".join(parts) + "\n"


@given(
    hub_keys=st.lists(_SAFE_WORD_ST, min_size=1, max_size=3, unique=True),
    hub_suffix=_HUB_SUFFIX_ST,
    spoke_custom_keys=st.lists(_SAFE_WORD_ST, min_size=1, max_size=4, unique=True),
    spoke_extra_headings=st.lists(_SECTION_NAME_ST, min_size=1, max_size=3, unique=True),
    alias_pair=st.sampled_from(sorted(INVARIANT_KEY_ALIASES.items())),
)
def test_constitution_merge_non_destructive_preservation(
    hub_keys: list[str],
    hub_suffix: str,
    spoke_custom_keys: list[str],
    spoke_extra_headings: list[str],
    alias_pair: tuple[str, str],
) -> None:
    """Theorem 10 (C5): Preserve custom Spoke sections and invariant keys while deduping aliases."""
    alias_src, alias_target = alias_pair
    hub_inv_entries = [(f"{k}{hub_suffix}", f"Hub rule for {k}") for k in hub_keys]
    hub_inv_entries.append((f"{alias_target.title()}{hub_suffix}", "Canonical hub alias rule"))
    hub_norm = {normalize_invariant_key(k) for k, _ in hub_inv_entries}

    distinct_spoke_keys = [
        k for k in spoke_custom_keys if normalize_invariant_key(k) not in hub_norm
    ]
    spoke_inv_entries = [(k, f"Spoke rule for {k}") for k in distinct_spoke_keys]
    spoke_inv_entries.append((alias_src.title(), "Legacy spoke alias duplicate"))

    hub_inv = _build_invariants_section(hub_inv_entries)
    spoke_inv = _build_invariants_section(spoke_inv_entries)
    merged_inv = merge_core_invariants_block(hub_inv, spoke_inv, parse_invariants_section)
    _, merged_items = parse_invariants_section(merged_inv)
    merged_norm_keys = [normalize_invariant_key(k) for k, _ in merged_items]

    for custom_key in distinct_spoke_keys:
        assert normalize_invariant_key(custom_key) in merged_norm_keys
    assert merged_norm_keys.count(normalize_invariant_key(alias_target)) == 1

    hub_md = _build_agents_md("Hub", hub_inv_entries, [("Hub Section", "Hub body")])
    unique_spoke_headings = [h for h in spoke_extra_headings if h != "Hub Section"]
    spoke_md = _build_agents_md(
        "Spoke",
        spoke_inv_entries,
        [(h, f"Body for {h}") for h in unique_spoke_headings],
    )
    merged_md = merge_agents_constitution(hub_md, spoke_md, spoke_root=None)
    merged_headings = {h for h, _ in split_markdown_sections(merged_md) if h}
    for heading in unique_spoke_headings:
        assert f"## {heading}" in merged_headings


@given(
    hub_keys=st.lists(_SAFE_WORD_ST, min_size=1, max_size=3, unique=True),
    spoke_keys=st.lists(_SAFE_WORD_ST, min_size=0, max_size=3, unique=True),
    hub_sections=st.lists(_SECTION_NAME_ST, min_size=0, max_size=3, unique=True),
    spoke_sections=st.lists(_SECTION_NAME_ST, min_size=0, max_size=3, unique=True),
)
def test_constitution_merge_idempotency(
    hub_keys: list[str],
    spoke_keys: list[str],
    hub_sections: list[str],
    spoke_sections: list[str],
) -> None:
    """Theorem 11 (C5): Merging AGENTS.md twice with unique level-2 headings equals merging once."""
    hub_md = _build_agents_md(
        "Hub Constitution",
        [(k, f"Hub value {k}") for k in hub_keys],
        [(h, f"Hub body {h}") for h in hub_sections],
    )
    spoke_md = _build_agents_md(
        "Spoke Constitution",
        [(k, f"Spoke value {k}") for k in spoke_keys],
        [(h, f"Spoke body {h}") for h in spoke_sections],
    )
    once = merge_agents_constitution(hub_md, spoke_md, spoke_root=None)
    twice = merge_agents_constitution(hub_md, once, spoke_root=None)
    assert twice == once


@given(
    project_name=_SAFE_WORD_ST,
    milestone=_SAFE_WORD_ST,
    existing_hub_value=st.sampled_from(
        (
            None,
            r"C:\GitHubProjects\ccba-agent-platform",
            "/abs/path/to/hub",
        )  # ccba:allow-machine-path
    ),
    include_top_level_hub=st.booleans(),
)
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
def test_merge_workspace_context_cross_drive_portability(
    project_name: str,
    milestone: str,
    existing_hub_value: str | None,
    include_top_level_hub: bool,
    tmp_path: Path,
) -> None:
    """Theorem 12 (C6, N3): Cross-drive relpath ValueError sets project.hub_path to None on tmp_path."""
    with tempfile.TemporaryDirectory(dir=tmp_path) as case_dir:
        spoke_root = Path(case_dir) / "spoke"
        md_dir = spoke_root / ".md"
        md_dir.mkdir(parents=True)
        ctx_path = md_dir / "workspace_context.yaml"

        initial: dict[str, Any] = {
            "project_name": project_name,
            "milestones": [milestone],
            "project": {"name": project_name},
        }
        if existing_hub_value is not None:
            initial["project"]["hub_path"] = existing_hub_value
        if include_top_level_hub and existing_hub_value is not None:
            initial["hub_path"] = existing_hub_value
        ctx_path.write_text(yaml.safe_dump(initial, allow_unicode=True), encoding="utf-8")

        fake_hub = Path(case_dir) / "hub"
        with patch(
            "scripts.spoke.spoke_adopter.os.path.relpath",
            side_effect=ValueError("path is on mount 'D:', start on mount 'C:'"),
        ):
            merged, backup_path = merge_workspace_context(ctx_path, fake_hub)

        assert backup_path.is_file()
        assert merged["project"]["hub_path"] is None
        assert merged["milestones"] == [milestone]
        if include_top_level_hub and existing_hub_value is not None:
            assert "hub_path" not in merged
