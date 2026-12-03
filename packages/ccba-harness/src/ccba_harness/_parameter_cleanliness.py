"""Pure-stdlib scanner seam for raw models, hardcoded IPs, and machine paths.

Zero intra-package or third-party imports so this module can also run as a
standalone Tier-0 guardrail synced into Spoke ``scripts/_guardrails/``.
"""

from __future__ import annotations

import ast
import ipaddress
import os
import re
import subprocess
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path

_APPROVED_MODEL_ALIASES: frozenset[str] = frozenset(
    "ocr-primary ocr-fallback ocr-tier4 ocr-proxy rag-core rag-light "
    "local-coder local-instruct fast-realtime text-auto text-gemma "
    "text-gemma-12b text-gemma-4b text-light-gemma text-light-auto auto "
    "reasoning-gemma reasoning-fallback qwen-local qwen-local-primary "  # ccba:allow-raw-model
    "gemini-flash-latest gemini-reasoning-latest embedding-default "  # ccba:allow-raw-model
    "audio-primary whisper-primary whisper-local tier-reasoning tier-fast tier-ocr tier-local".split()
)

_DEPRECATED_MODEL_PREFIXES: tuple[str, ...] = tuple(
    "gemini-2.5- gemini-3.5-flash-low gemini-3.5-flash-medium gemini-3.5-flash-high "  # ccba:allow-raw-model
    "gemini-3.6- gemini-3.7- gemini-3.8- gemini-38- gemini-4-argon "  # ccba:allow-raw-model
    "gemini-3.1-pro gemini-3.1-flash-lite gemini-3-flash gemini-3-pro gemini-pro-agent "  # ccba:allow-raw-model
    "claude-haiku-4 claude-sonnet-4- claude-opus-4- claude-3- "  # ccba:allow-raw-model
    "claude-sonnet-5-5-thinking claude-opus-5-5-thinking gpt-oss-120b "  # ccba:allow-raw-model
    "qwen-3.5-35b qwen3.5-35b gemma-3-27b smart-brain smartest-brain ocr-tier3".split()  # ccba:allow-raw-model
)

# Pairwise substring-disjoint tokens banned in active living documentation & root configs.
_LIVING_DOC_BANNED_TOKENS: tuple[tuple[str, str], ...] = (
    (".agent/skills/", "Deprecated singular skill path '.agent/skills/' (use '.agents/skills/')"),
    (
        ".config/antigravity/gui_config.json",
        "Deprecated gui_config.json path (use '~/.antigravity_tools/gui_config.json')",
    ),
    ("vllm_ext_Utils.sh", "Non-existent script reference 'vllm_ext_Utils.sh'"),
    (
        "ingestion/stages/",
        "Removed ingestion path 'ingestion/stages/' (consolidated into 'services/rag-service/ingestion/pipeline.py')",
    ),
    (
        "ingestion/orchestrator.py",
        "Removed module 'ingestion/orchestrator.py' (consolidated into 'DocumentIngestionPipeline' in 'pipeline.py')",
    ),
    ("gemini-2.5-", "Deprecated model family 'gemini-2.5-*'"),
    ("gemini-3.6-", "Deprecated model family 'gemini-3.6-*'"),
    ("gemini-3.7-", "Deprecated model family 'gemini-3.7-*'"),
    ("gemma-3-27b", "Retired model 'gemma-3-27b'"),
    ("Qwen3.5-35B", "Deprecated local model checkpoint 'Qwen3.5-35B' (use 'Qwen3.6-35B-A3B-FP8')"),
    ("Qwen 35B", "Outdated local model label 'Qwen 35B' (use 'Qwen 3.6 35B')"),
    (
        "qwen-3.5-35b",
        "Deprecated local model alias 'qwen-3.5-35b' (use 'qwen-3.6-35b' or 'qwen-local-primary')",
    ),
    (
        "qwen3.5-35b",
        "Deprecated local model name 'qwen3.5-35b' (use 'qwen-3.6-35b' or 'qwen-local-primary')",
    ),
    ("vllm-35b", "Deprecated vLLM service/job name 'vllm-35b' (use 'vllm-36b' or 'qwen36b')"),
    ("smart-brain", "Deprecated model alias 'smart-brain' (use 'tier-fast' or 'rag-core')"),
    (
        "smartest-brain",
        "Deprecated model alias 'smartest-brain' (use 'tier-reasoning' or 'rag-core')",
    ),
    ("ocr-tier3", "Removed OCR tier alias 'ocr-tier3' (use 'ocr-tier4' or 'ocr-proxy')"),
    ("legal_docs_v3", "Deprecated Milvus collection 'legal_docs_v3' (use 'legal_docs_v12_okf')"),
    ("legal_docs_v11", "Deprecated Milvus collection 'legal_docs_v11' (use 'legal_docs_v12_okf')"),
    (
        "gemini-3.5-flash-low",
        "Deprecated model alias 'gemini-3.5-flash-low' (use 'gemini-4-hydrogen-low' or 'fast-realtime')",
    ),
    (
        "gemini-3.5-flash-medium",
        "Deprecated model alias 'gemini-3.5-flash-medium' (use 'gemini-4-hydrogen-medium' or 'tier-fast')",
    ),
    (
        "gemini-3.5-flash-high",
        "Deprecated model alias 'gemini-3.5-flash-high' (use 'gemini-4-hydrogen-high' or 'tier-reasoning')",
    ),
    (
        "gemini-3.8-",
        "Retired model family 'gemini-3.8-*' (use 'gemini-4-hydrogen-*' or 'tier-fast')",
    ),
    ("gemini-38-", "Retired model alias 'gemini-38-*' (use 'gemini-4-hydrogen-*' or 'tier-fast')"),
    (
        "gemini-4-argon",
        "Retired model family 'gemini-4-argon*' (use 'gemini-4-hydrogen-*' or 'gemini-4-neon-*')",
    ),
    (
        "gemini-3.1-pro",
        "Retired model family 'gemini-3.1-pro*' (use 'gemini-4-carbon-high' or 'tier-reasoning')",
    ),
    (
        "gemini-3-flash",
        "Retired model alias 'gemini-3-flash*' (use 'tier-fast' or 'gemini-4-hydrogen-medium')",
    ),
    (
        "gemini-3-pro",
        "Retired model alias 'gemini-3-pro*' (use 'gemini-3.1-flash-image' or 'tier-reasoning')",
    ),
    ("gemini-pro-agent", "Retired model alias 'gemini-pro-agent' (use 'tier-reasoning')"),
    (
        "claude-haiku-4",
        "Retired model family 'claude-haiku-4*' (use 'fast-realtime' or 'gemini-3.5-flash-lite')",
    ),
    (
        "claude-sonnet-4-",
        "Retired model family 'claude-sonnet-4-*' (use 'claude-sonnet-5-5' or 'tier-reasoning')",
    ),
    ("claude-opus-4-5", "Retired model 'claude-opus-4-5*' (use 'claude-opus-5-5-high')"),
    ("claude-opus-4-6", "Retired model 'claude-opus-4-6*' (use 'claude-opus-5-5-high')"),
    (
        "claude-3-",
        "Retired model family 'claude-3-*' (use 'claude-sonnet-5-5' or 'tier-reasoning')",
    ),
    (
        "claude-sonnet-5-5-thinking",
        "Retired alias 'claude-sonnet-5-5-thinking' (use 'claude-sonnet-5-5-high')",
    ),
    (
        "claude-opus-5-5-thinking",
        "Retired alias 'claude-opus-5-5-thinking' (use 'claude-opus-5-5-high')",
    ),
    ("gpt-oss-120b", "Retired model alias 'gpt-oss-120b*' (use 'tier-fast' or 'tier-reasoning')"),
    (
        "Qwen-3.5-35B",
        "Deprecated local model alias 'Qwen-3.5-35B*' (use 'Qwen-3.6-35B-FP8' or 'qwen-local-primary')",
    ),
)

_RAW_MODEL_PREFIXES: tuple[str, ...] = tuple(
    "gemini- claude- gpt- llama- mistral- qwen- deepseek- gemma- grok- "
    "text-embedding- openai/ anthropic/ gemini/".split()
)

_MODEL_PATTERN = re.compile(
    r"^(?:gemini[-/]|gpt[-/]|claude[-/]|llama[-/]|mistral[-/]|qwen[-/]|deepseek[-/]|"
    r"gemma[-/]|grok[-/]|openai/|anthropic/|text-embedding[-/])[a-zA-Z0-9_\-\.]+$",
    re.IGNORECASE,
)

_IPV4_CANDIDATE_RE = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")
_STANDARD_PUBLIC_DNS: frozenset[str] = frozenset(
    "8.8.8.8 8.8.4.4 1.1.1.1 1.0.0.1 255.255.255.255".split()  # ccba:allow-raw-ip
)

_STATUTORY_CLAUSE_REF_RE = re.compile(
    r"""(?:(?:["']{3}|^\s*#{1,6})\s*|\b(?:tại|điểm|khoản|mục|điều|chương|phụ\s+lục|"""
    r"""qcvn|tcvn|như|bảng|hình|chú\s+thích(?:\s+tại)?|tuân\s+thủ|quy\s+định\s+tại|"""
    r"""nêu\s+tại|theo)\s+)(\d{1,2}\.\d{1,2}\.\d{1,2}\.\d{1,2})(?=\s{2,}|[\s.,);:"']|$)""",
    re.IGNORECASE,
)

_WIN_PATH_RE = re.compile(
    r"""(?:[rR]?["'][A-Za-z]:(?:[\\/]+[^"'\n]*|[\\/]*["'])|"""
    r"""[=:]\s*[A-Za-z]:[\\/]+[A-Za-z0-9_.\-\\/]+)"""
)
_POSIX_HOME_RE = re.compile(r"""(?:["']|[=:]\s*)/home/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+""")
_SHAREPOINT_MARKER_RE = re.compile(r"/?:[a-z]:/[grs]/", re.IGNORECASE)
_IP_HINT_RE = re.compile(r"\d\.\d+\.\d")
_PATH_HINT_RE = re.compile(r"""(?:["'=:]\s*[A-Za-z]:[\\/\"']|/?:[a-zA-Z]:/[grsGRS]/)""")
_MODEL_HINT_RE = re.compile(
    r"""["'](?:\\[nrt]|\s)*(?:gemini[-/"']|gpt[-/"']|claude[-/"']|llama[-/"']|"""  # ccba:allow-raw-model
    r"""mistral[-/"']|qwen[-/3"']|deepseek[-/"']|gemma[-/"']|grok[-/"']|"""  # ccba:allow-raw-model
    r"""openai/|anthropic/|text-embedding[-/"']|smart-brain|smartest-brain|ocr-tier3)"""  # ccba:allow-raw-model
)

_PRUNED_DIR_NAMES: frozenset[str] = frozenset(
    ".venv venv .git .md build dist archive legacy_scripts tests "
    "__pycache__ node_modules .mypy_cache .pytest_cache .ruff_cache".split()
)

_DEFAULT_EXEMPT_MODEL_FILES: frozenset[str] = frozenset(
    "routing.py fallback.py mock_provider.py copilot_provider.py "
    "litellm_config.yaml custom_callbacks.py check_spoke_cleanliness.py _parameter_cleanliness.py".split()
)

_COMMENT_PREFIXES: tuple[str, ...] = ("#", "//", "/*", "*", '"""', "'''")
_PATH_NOISE_TOKENS: tuple[str, ...] = ("path/to", "example", "dummy")
_VALID_RULES: frozenset[str] = frozenset({"raw_model", "raw_ip", "machine_path"})


@dataclass(frozen=True)
class ParameterViolation:
    """Structured finding emitted by stdlib cleanliness scanners."""

    file_path: Path
    line_number: int
    rule_name: str
    message: str


def is_statutory_clause_match(line: str, match: re.Match[str]) -> bool:
    """Return True when a 4-part dotted number is a statutory clause citation."""
    has_group = bool(match.lastindex and match.lastindex >= 1)
    ip_str = match.group(1) if has_group else match.group(0)
    span_start, span_end = match.span(1) if has_group else match.span(0)
    parts = ip_str.split(".")
    if len(parts) != 4 or any(int(part) > 30 for part in parts):
        return False
    prefix = line[:span_end]
    for clause_match in _STATUTORY_CLAUSE_REF_RE.finditer(line):
        if clause_match.start(1) == span_start and clause_match.end(1) == span_end:
            return True
    return prefix.lstrip().startswith(f"{ip_str}  ")


def _collect_docstring_lines(tree: ast.AST) -> set[int]:
    """Collect 1-indexed line numbers belonging to Python AST docstrings."""
    doc_lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            continue
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            start_ln = getattr(node.body[0], "lineno", 0)
            end_ln = getattr(node.body[0], "end_lineno", start_ln)
            doc_lines.update(range(start_ln, end_ln + 1))
    return doc_lines


def _resolve_py_context(
    filepath: Path,
    content: str,
) -> tuple[bool, ast.AST | None, set[int], list[str]]:
    """Parse Python AST safely and return docstring lines and splitlines."""
    lines = content.splitlines()
    if filepath.suffix.lower() != ".py":
        return False, None, set(), lines
    try:
        tree = ast.parse(content, filename=str(filepath))
    except SyntaxError:
        return False, None, set(), lines
    return True, tree, _collect_docstring_lines(tree), lines


def _collect_exempt_stmt_lines(tree: ast.AST | None, lines: list[str], tag: str) -> set[int]:
    """Return all line numbers spanned by statements containing the exemption tag."""
    if tree is None or not any(tag in ln or "noqa" in ln for ln in lines):
        return set()
    exempt_lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        start = getattr(node, "lineno", 0)
        end = getattr(node, "end_lineno", start) or start
        span = lines[max(0, start - 1) : min(len(lines), end)]
        if any(tag in sl or "noqa" in sl for sl in span):
            exempt_lines.update(range(start, end + 1))
    return exempt_lines


def _is_whitelisted_path(path: Path) -> bool:
    """Return True when path lies inside pruned folders or exempt filename patterns."""
    if any(part in _PRUNED_DIR_NAMES for part in path.parts):
        return True
    if path.name.startswith(("test_", "verify_")):
        return True
    normalized = path.as_posix()
    if "ccba_maskara" in normalized and "_locator.py" in normalized:
        return True
    return path.name in _DEFAULT_EXEMPT_MODEL_FILES and (
        "ccba_ai" in normalized or path.name == "_parameter_cleanliness.py"
    )


def _iter_walk_py_files(root_dir: Path, pruned_dirs: AbstractSet[str]) -> list[Path]:
    """Walk directory tree sorting subdirectories and pruning ignored trees in-place."""
    collected: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in pruned_dirs)
        base = Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                cand = base / fname
                if not _is_whitelisted_path(cand):
                    collected.append(cand)
    return sorted(collected, key=lambda p: p.as_posix())


class _ParameterCleanlinessScanner:
    """Stateful helper executing unified stdlib AST + regex cleanliness rules."""

    def __init__(
        self,
        *,
        rules: AbstractSet[str],
        allowed_model_aliases: AbstractSet[str],
        exempt_model_files: AbstractSet[str],
        check_posix_home: bool,
    ) -> None:
        self._rules = rules
        self._aliases = frozenset(a.lower() for a in allowed_model_aliases)
        self._exempt_model_files = exempt_model_files
        self._check_posix_home = check_posix_home

    def _prefilter(self, filepath: Path, content: str) -> tuple[bool, bool, bool]:
        """Fast regex/substring prefilter returning (need_models, need_ips, need_paths)."""
        is_py = filepath.suffix.lower() == ".py"
        has_m = (
            "raw_model" in self._rules
            and is_py
            and filepath.name not in self._exempt_model_files
            and "ccba:allow-raw-model-file" not in content[:500]
            and bool(_MODEL_HINT_RE.search(content.lower()))
        )
        has_i = "raw_ip" in self._rules and "." in content and bool(_IP_HINT_RE.search(content))
        has_p = "machine_path" in self._rules and bool(
            (":" in content and _PATH_HINT_RE.search(content))
            or (self._check_posix_home and "/home/" in content and _POSIX_HOME_RE.search(content))
        )
        return has_m, has_i, has_p

    def scan_file(self, filepath: Path, content: str) -> list[ParameterViolation]:
        """Run enabled rules on a single in-memory file payload."""
        has_m, has_i, has_p = self._prefilter(filepath, content)
        if not (has_m or has_i or has_p):
            return []
        if filepath.suffix.lower() == ".py" and not has_m:
            raw_lines = content.splitlines()
            probe_i = has_i and bool(self._scan_ips(filepath, True, None, set(), raw_lines))
            probe_p = has_p and bool(
                self._scan_machine_paths(filepath, True, None, set(), raw_lines)
            )
            if not (probe_i or probe_p):
                return []
        is_py, tree, doc_lines, lines = _resolve_py_context(filepath, content)
        violations: list[ParameterViolation] = []
        if has_m and is_py and tree is not None:
            violations.extend(self._scan_models(filepath, tree, doc_lines, lines))
        if has_i:
            violations.extend(self._scan_ips(filepath, is_py, tree, doc_lines, lines))
        if has_p:
            violations.extend(self._scan_machine_paths(filepath, is_py, tree, doc_lines, lines))
        violations.sort(key=lambda v: (v.file_path.as_posix(), v.line_number, v.rule_name))
        return violations

    def _scan_models(
        self,
        filepath: Path,
        tree: ast.AST,
        doc_lines: set[int],
        lines: list[str],
    ) -> list[ParameterViolation]:
        """Detect unapproved raw LLM model literals via AST inspection."""
        if filepath.name in self._exempt_model_files:
            return []
        if any("ccba:allow-raw-model-file" in line for line in lines[:5]):
            return []
        exempt_lines = _collect_exempt_stmt_lines(tree, lines, "ccba:allow-raw-model")
        findings: list[ParameterViolation] = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            lineno = getattr(node, "lineno", 0)
            end_lineno = getattr(node, "end_lineno", lineno) or lineno
            if lineno in doc_lines or lineno in exempt_lines or not (0 < lineno <= len(lines)):
                continue
            span_lines = lines[max(0, lineno - 1) : min(len(lines), end_lineno)]
            if any("ccba:allow-raw-model" in sl or "noqa" in sl for sl in span_lines):
                continue
            if self._is_raw_model_literal(node.value):
                msg = (
                    f"Raw model string '{node.value}' detected. "
                    "Use ccba_ai.routing or alias, or annotate '# ccba:allow-raw-model'."
                )
                findings.append(
                    ParameterViolation(filepath, lineno, "RawModelStringViolation", msg)
                )
        return findings

    def _is_raw_model_literal(self, raw_value: str) -> bool:
        """Return True when string matches a raw provider model or deprecated prefix."""
        val = raw_value.strip().lower()
        if not val or " " in val or len(val) >= 60 or val in self._aliases:
            return False
        if _MODEL_PATTERN.match(val):
            return True
        return any(val.startswith(pfx) for pfx in _RAW_MODEL_PREFIXES + _DEPRECATED_MODEL_PREFIXES)

    @staticmethod
    def _iter_active_lines(
        is_py: bool,
        tree: ast.AST | None,
        doc_lines: set[int],
        lines: list[str],
        marker: str,
    ) -> Iterable[tuple[int, str, str]]:
        """Yield non-comment, non-docstring, non-exempt lines as (line_num, line, stripped)."""
        exempt_lines = _collect_exempt_stmt_lines(tree, lines, marker)
        in_docstring = False
        for line_num, line in enumerate(lines, start=1):
            stripped = line.strip()
            was_in = in_docstring
            if not is_py and (stripped.count('"""') % 2 == 1 or stripped.count("'''") % 2 == 1):
                in_docstring = not in_docstring
            skip_doc = (
                line_num in doc_lines or line_num in exempt_lines
                if is_py
                else (was_in or in_docstring)
            )
            if (
                skip_doc
                or stripped.startswith(_COMMENT_PREFIXES)
                or marker in stripped
                or "noqa" in stripped
            ):
                continue
            yield line_num, line, stripped

    def _scan_ips(
        self,
        filepath: Path,
        is_py: bool,
        tree: ast.AST | None,
        doc_lines: set[int],
        lines: list[str],
    ) -> list[ParameterViolation]:
        """Detect hardcoded non-exempt IPv4 literals while honoring statutory citations."""
        findings: list[ParameterViolation] = []
        for line_num, line, _ in self._iter_active_lines(
            is_py, tree, doc_lines, lines, "ccba:allow-raw-ip"
        ):
            for match in _IPV4_CANDIDATE_RE.finditer(line):
                ip_str = match.group(1)
                if self._is_exempt_ipv4(line, match, ip_str):
                    continue
                msg = (
                    f"Hardcoded IP address '{ip_str}' detected. "
                    "Use env vars (e.g. GATEWAY_PROXY_URL) or annotate '# ccba:allow-raw-ip'."
                )
                findings.append(
                    ParameterViolation(filepath, line_num, "HardcodedNetworkIPViolation", msg)
                )
                break
        return findings

    @staticmethod
    def _is_exempt_ipv4(line: str, match: re.Match[str], ip_str: str) -> bool:
        """Return True when candidate IPv4 is loopback, unspecified, DNS, version, or statutory."""
        try:
            ip = ipaddress.IPv4Address(ip_str)
        except ValueError:
            return True
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip_str in _STANDARD_PUBLIC_DNS:
            return True
        if ip_str.endswith(".0") and "version" in line[: match.start()].lower():
            return True
        return is_statutory_clause_match(line, match)

    def _scan_machine_paths(
        self,
        filepath: Path,
        is_py: bool,
        tree: ast.AST | None,
        doc_lines: set[int],
        lines: list[str],
    ) -> list[ParameterViolation]:
        """Detect hardcoded Windows drive paths (including spaces) and optional POSIX home paths."""
        findings: list[ParameterViolation] = []
        for line_num, _line, stripped in self._iter_active_lines(
            is_py, tree, doc_lines, lines, "ccba:allow-machine-path"
        ):
            if any(tok in stripped for tok in _PATH_NOISE_TOKENS):
                continue
            desc = self._match_machine_path_desc(_SHAREPOINT_MARKER_RE.sub("", stripped))
            if desc is not None:
                msg = (
                    f"{desc} detected. Use env vars (e.g. CCBA_HUB_PATH) "
                    "or annotate with '# ccba:allow-machine-path'."
                )
                findings.append(
                    ParameterViolation(filepath, line_num, "HardcodedMachinePathViolation", msg)
                )
        return findings

    def _match_machine_path_desc(self, sanitized_line: str) -> str | None:
        """Match Windows drive path or POSIX home path patterns on a sanitized line."""
        if _WIN_PATH_RE.search(sanitized_line):
            return "Hardcoded Windows drive path"
        if self._check_posix_home and _POSIX_HOME_RE.search(sanitized_line):
            return "Hardcoded POSIX user home path"
        return None


def _expand_targets(
    targets: Path | Sequence[Path],
    pruned_dirs: AbstractSet[str],
    respect_whitelist: bool,
) -> list[Path]:
    """Expand files/directories into sorted list of concrete paths to scan."""
    target_seq: Iterable[Path] = (targets,) if isinstance(targets, Path) else targets
    by_key: dict[str, Path] = {}
    for item in target_seq:
        if item.is_dir():
            for child in _iter_walk_py_files(item, pruned_dirs):
                by_key.setdefault(child.as_posix(), child)
        elif not (respect_whitelist and _is_whitelisted_path(item)):
            by_key.setdefault(item.as_posix(), item)
    return sorted(by_key.values(), key=lambda p: p.as_posix())


def scan_parameter_cleanliness(
    targets: Path | Sequence[Path],
    *,
    content: str | None = None,
    rules: Sequence[str] | None = None,
    allowed_model_aliases: AbstractSet[str] | None = None,
    exempt_model_files: AbstractSet[str] | None = None,
    check_posix_home: bool = False,
    pruned_dirs: AbstractSet[str] | None = None,
    respect_whitelist: bool = True,
) -> list[ParameterViolation]:
    """Scan Python or config targets for raw models, IPs, and hardcoded machine paths."""
    active_rules = _VALID_RULES if rules is None else frozenset(rules) & _VALID_RULES
    scanner = _ParameterCleanlinessScanner(
        rules=active_rules,
        allowed_model_aliases=_APPROVED_MODEL_ALIASES | frozenset(allowed_model_aliases or ()),
        exempt_model_files=_DEFAULT_EXEMPT_MODEL_FILES | frozenset(exempt_model_files or ()),
        check_posix_home=check_posix_home,
    )
    if content is not None and isinstance(targets, Path):
        if respect_whitelist and _is_whitelisted_path(targets):
            return []
        return scanner.scan_file(targets, content)

    effective_pruned = _PRUNED_DIR_NAMES if pruned_dirs is None else pruned_dirs
    files = _expand_targets(targets, effective_pruned, respect_whitelist)
    all_violations: list[ParameterViolation] = []
    for filepath in files:
        try:
            text = filepath.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        all_violations.extend(scanner.scan_file(filepath, text))
    all_violations.sort(key=lambda v: (v.file_path.as_posix(), v.line_number, v.rule_name))
    return all_violations


_PEER_EXCHANGE_TRACKED_ALLOWLIST: frozenset[str] = frozenset(
    {"PEER_HANDSHAKE.md", "README.md", ".gitkeep"}
)


def _run_git_ro(repo_root: Path, args: Sequence[str]) -> str | None:
    """Run a read-only git command under a 5s timeout, returning stdout or None on failure."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def find_tracked_peer_exchange_drafts(spoke_root: Path) -> list[str]:
    """Return sorted git-tracked non-protocol files in .md/peer_exchange/ on Spokes (silent on Hub)."""
    if not (spoke_root / ".git").exists():
        return []
    origin = _run_git_ro(spoke_root, ("remote", "get-url", "origin"))
    if origin is not None and "ccba-agent-platform" in origin.lower():
        return []
    listed = _run_git_ro(spoke_root, ("ls-files", ".md/peer_exchange/"))
    if listed is None:
        return []
    drafts = [
        line.strip()
        for line in listed.splitlines()
        if line.strip() and Path(line.strip()).name not in _PEER_EXCHANGE_TRACKED_ALLOWLIST
    ]
    return sorted(drafts)
