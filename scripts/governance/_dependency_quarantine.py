"""Quarantine marker parsing and validation helpers for `check_dependency_contracts`."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_QUARANTINE_REASONS = {
    "hardware_mismatch",
    "seam_regression",
    "health_timeout",
    "version_conflict",
    "seam_capability_gap",
}
ISSUE_URL_PATTERN = re.compile(r"^https://github\.com/vvChu/ccba-agent-platform/issues/\d+$")
QUARANTINE_KV_PATTERN = re.compile(r'(\w+)=(?:"([^"]*)"|\'([^\']*)\'|([^\s#]+))')
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ViolationSink = Callable[[int, str, str, str], None]


def parse_quarantine_marker(line_text: str) -> dict[str, str] | None:
    """Extract key-value parameters from a `# ccba:quarantine` marker line."""
    if "ccba:quarantine" not in line_text:
        return None
    part = line_text.split("ccba:quarantine", 1)[1]
    params: dict[str, str] = {}
    for key, v1, v2, v3 in QUARANTINE_KV_PATTERN.findall(part):
        params[key.strip()] = (v1 or v2 or v3 or "").strip()
    return params


def is_valid_quarantine_path(file_path: Path, seam_id: str) -> bool:
    """Return True iff `file_path` ends with `adapters/quarantine/<seam_id>.py`."""
    if not seam_id or ".." in seam_id or "/" in seam_id or "\\" in seam_id:
        return False
    parts = tuple(p for p in file_path.as_posix().replace("\\", "/").split("/") if p and p != ".")
    return len(parts) >= 3 and parts[-3:] == ("adapters", "quarantine", f"{seam_id}.py")


def _validate_seam_id(
    seam_id: str,
    root_mod: str,
    module_name: str,
    line_number: int,
    card_map: dict[str, dict[str, Any]],
    add_violation: ViolationSink,
) -> None:
    """Validate `seam_id` characters, existence, and forbidden-import governance (3B-CDC-1)."""
    if ".." in seam_id or "/" in seam_id or "\\" in seam_id:
        msg = f"Quarantine seam_id '{seam_id}' contains invalid path characters."
        add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)
    elif card_map and seam_id not in card_map:
        msg = f"Quarantine seam_id '{seam_id}' not found in seam-contracts.yaml."
        add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)
    elif card_map:
        forbidden = card_map.get(seam_id, {}).get("forbidden_substitute_imports", [])
        if not isinstance(forbidden, list) or root_mod not in forbidden:
            msg = (
                f"Quarantine marker for seam '{seam_id}' does not govern forbidden module "
                f"'{root_mod}'. Card governs: {forbidden}."
            )
            add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)


def validate_quarantine_seam_and_reason(
    seam_id: str,
    reason: str,
    issue: str,
    root_mod: str,
    module_name: str,
    line_number: int,
    *,
    card_map: dict[str, dict[str, Any]],
    add_violation: ViolationSink,
) -> None:
    """Validate seam governance, reason whitelist, and canonical GitHub issue URL."""
    _validate_seam_id(seam_id, root_mod, module_name, line_number, card_map, add_violation)
    if reason not in VALID_QUARANTINE_REASONS:
        allowed = sorted(VALID_QUARANTINE_REASONS)
        msg = f"Invalid quarantine reason '{reason}'. Must be one of: {allowed}."
        add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)
    if not ISSUE_URL_PATTERN.match(issue):
        msg = (
            f"Invalid issue URL '{issue}'. Must match format "
            "'https://github.com/vvChu/ccba-agent-platform/issues/<number>'."
        )
        add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)


def validate_quarantine_expiry_and_path(
    seam_id: str,
    until_str: str,
    issue: str,
    module_name: str,
    line_number: int,
    *,
    current_file: Path,
    enforce_quarantine_path: bool,
    add_violation: ViolationSink,
) -> None:
    """Validate strict YYYY-MM-DD expiry date and `adapters/quarantine/<seam_id>.py` path."""
    invalid_date_msg = f"Invalid date format in until='{until_str}'. Expected YYYY-MM-DD."
    if not ISO_DATE_PATTERN.match(until_str):
        add_violation(line_number, module_name, "QuarantineMarkerViolation", invalid_date_msg)
    else:
        try:
            until_date = datetime.strptime(until_str, "%Y-%m-%d").date()
            current_utc_date = datetime.now(timezone.utc).date()
            if until_date < current_utc_date:
                msg = (
                    f"Quarantine for seam '{seam_id}' expired on {until_str} "
                    f"(current UTC date: {current_utc_date}). Issue: {issue}."
                )
                add_violation(line_number, module_name, "QuarantineExpiredViolation", msg)
        except ValueError:
            add_violation(line_number, module_name, "QuarantineMarkerViolation", invalid_date_msg)
    if enforce_quarantine_path and not is_valid_quarantine_path(current_file, seam_id):
        msg = (
            f"Quarantined import must reside in 'adapters/quarantine/{seam_id}.py'. "
            f"Found in '{current_file}'."
        )
        add_violation(line_number, module_name, "QuarantinePathViolation", msg)


def validate_quarantine_marker(
    quarantine_line: str,
    root_mod: str,
    module_name: str,
    line_number: int,
    *,
    current_file: Path,
    card_map: dict[str, dict[str, Any]],
    enforce_quarantine_path: bool,
    add_violation: ViolationSink,
    has_violation_at_line: Callable[[int], bool],
    active_quarantines: list[tuple[Path, int, str, str, str]],
) -> None:
    """Validate all fields of a `# ccba:quarantine` marker and record active exemptions."""
    params = parse_quarantine_marker(quarantine_line) or {}
    missing = [f for f in ("seam_id", "reason", "until", "issue") if not params.get(f)]
    if missing:
        msg = (
            f"Quarantine marker missing required field(s): {', '.join(missing)}. "
            "Required: seam_id=<id> reason=<reason> until=YYYY-MM-DD issue=<url>"
        )
        add_violation(line_number, module_name, "QuarantineMarkerViolation", msg)
        return
    seam_id, reason = params["seam_id"], params["reason"]
    until_str, issue = params["until"], params["issue"]
    validate_quarantine_seam_and_reason(
        seam_id,
        reason,
        issue,
        root_mod,
        module_name,
        line_number,
        card_map=card_map,
        add_violation=add_violation,
    )
    validate_quarantine_expiry_and_path(
        seam_id,
        until_str,
        issue,
        module_name,
        line_number,
        current_file=current_file,
        enforce_quarantine_path=enforce_quarantine_path,
        add_violation=add_violation,
    )
    if not has_violation_at_line(line_number):
        active_quarantines.append((current_file, line_number, root_mod, seam_id, until_str))
