"""link_auditor.py - Markdown internal link, code symbol reference validation & auto-fixer.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from ccba_harness import parse_markdown_frontmatter

from .base import (
    CODE_REF_RE,
    ENV_VAR_RE,
    IGNORE_CODE_REFS,
    IGNORE_ENV_PREFIXES,
    IGNORE_ENV_VARS,
    LINK_RE,
    AuditIssue,
    BaseAuditor,
)

_CODE_EXTENSIONS: tuple[str, ...] = (".py", ".js", ".cjs", ".ts", ".go", ".sh")
_BASE_CODE_EXCLUDES: frozenset[str] = frozenset(
    {
        "tests",
        "venv",
        ".venv",
        "node_modules",
        "dist",
        "build",
        ".md",
        ".git",
        "__pycache__",
    }
)
# Lookahead prevents overlapping keywords (e.g. "def class Foo") from masking the second declaration.
_DECL_SYMBOL_RE = re.compile(
    r"\b(?:def|class|function)(?=\s+(\w+)\b)|\b(?:const|let)(?=\s+(\w+)\s*=)"
)
_WORD_SYMBOL_RE = re.compile(r"^\w+$")
_GIT_ENV_STRIP: tuple[str, ...] = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def strip_inline_code_spans(line: str) -> str:
    """Strip CommonMark inline code spans matching exact opening/closing backtick run lengths."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] != "`":
            out.append(line[i])
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        ticks = j - i
        k = j
        found = -1
        while k < n:
            if line[k] == "`":
                m = k
                while m < n and line[m] == "`":
                    m += 1
                if m - k == ticks:
                    found = m
                    break
                k = m
            else:
                k += 1
        if found != -1:
            i = found
        else:
            out.append(line[i:j])
            i = j
    return "".join(out)


class LinkAuditor(BaseAuditor):
    """Deep Sub-Auditor for Markdown links, code symbols, and auto-fixing non-portable paths."""

    def __init__(self, project_root: Path | None = None) -> None:
        super().__init__(project_root)
        self._symbol_cache: dict[tuple[str, tuple[str, ...]], bool] = {}
        self._file_list_cache: dict[tuple[str, ...], list[Path]] = {}
        self._declared_symbols_cache: dict[tuple[str, ...], set[str]] = {}
        self._file_symbols_cache: dict[Path, frozenset[str]] = {}
        self._gitignored_cache: dict[Path, bool] = {}
        self._is_git_repo: bool | None = None

    def _lexical_in_root(self, filepath: Path, base_href: str) -> Path | None:
        """Resolve a relative href lexically inside project_root without resolving symlinks."""
        root_abs = Path(os.path.abspath(self.project_root))
        lexical = Path(
            os.path.abspath(
                os.path.normpath(os.path.join(os.path.abspath(filepath.parent), base_href))
            )
        )
        return lexical if lexical.is_relative_to(root_abs) else None

    def _find_gitignored_paths(self, lexical_paths: list[Path]) -> set[Path]:
        """Batch-check which lexical in-repo paths are gitignored (excluding tracked files)."""
        root_abs = Path(os.path.abspath(self.project_root))
        unique_paths = list(dict.fromkeys(lexical_paths))
        ignored = {p for p in unique_paths if self._gitignored_cache.get(p) is True}
        if self._is_git_repo is False:
            return ignored
        uncached = [
            p
            for p in unique_paths
            if p not in self._gitignored_cache and p.is_relative_to(root_abs) and p != root_abs
        ]
        if not uncached:
            return ignored
        rel_map = {p.relative_to(root_abs).as_posix(): p for p in uncached}
        payload = ("\0".join(rel_map.keys()) + "\0").encode("utf-8")
        clean_env = {k: v for k, v in os.environ.items() if k not in _GIT_ENV_STRIP}
        try:
            proc = subprocess.run(
                ["git", "-C", str(root_abs), "check-ignore", "-z", "--stdin"],
                input=payload,
                env=clean_env,
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
            return ignored
        if proc.returncode == 0:
            self._is_git_repo = True
            matched = {
                item for item in proc.stdout.decode("utf-8", errors="ignore").split("\0") if item
            }
            for rel_posix, path_obj in rel_map.items():
                is_ign = rel_posix in matched
                self._gitignored_cache[path_obj] = is_ign
                if is_ign:
                    ignored.add(path_obj)
        elif proc.returncode == 1:
            self._is_git_repo = True
            for path_obj in uncached:
                self._gitignored_cache[path_obj] = False
        elif proc.returncode == 128:
            stderr_low = proc.stderr.decode("utf-8", errors="ignore").lower()
            if "not a git repository" in stderr_low or "work tree" in stderr_low:
                self._is_git_repo = False
                for path_obj in uncached:
                    self._gitignored_cache[path_obj] = False
        return ignored

    def parse_frontmatter(self, content: str) -> tuple[dict[str, Any] | None, str]:
        """Parse YAML frontmatter from document content."""
        spec = parse_markdown_frontmatter(content)
        if not spec.has_frontmatter:
            stripped = content.lstrip()
            if stripped != content:
                spec = parse_markdown_frontmatter(stripped)
        if spec.has_frontmatter and spec.error is None:
            return spec.metadata, spec.body
        return None, content

    def extract_code_references(self, content: str) -> list[tuple[int, str]]:
        """Extract code symbol references like `my_func()` or `MyClass`."""
        references = []
        lines = content.splitlines()
        in_code_block = False
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue
            matches = CODE_REF_RE.findall(line)
            for ref in matches:
                clean_ref = ref.replace("()", "")
                if clean_ref.lower() in IGNORE_CODE_REFS:
                    continue
                if ref.endswith("()") or (
                    clean_ref and clean_ref[0].isupper() and any(c.islower() for c in clean_ref)
                ):
                    references.append((idx + 1, ref))
        return references

    def extract_internal_links(self, content: str) -> list[tuple[int, str, str]]:
        """Extract relative internal Markdown links."""
        links = []
        lines = content.splitlines()
        in_code_block = False
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            # Loại bỏ inline code spans (kể cả multi-backtick theo CommonMark) để không bắt nhầm link ví dụ
            line_no_inline_code = strip_inline_code_spans(line)
            matches = LINK_RE.findall(line_no_inline_code)
            for text, href in matches:
                if href.startswith("http") or href.startswith("#") or href.startswith("mailto:"):
                    continue
                links.append((idx + 1, text, href))
        return links

    def _collect_source_files(
        self, search_dirs: list[Path], dirs_key: tuple[str, ...]
    ) -> list[Path]:
        """Collect deduplicated source files under search_dirs using pruned directory walks."""
        if dirs_key in self._file_list_cache:
            return self._file_list_cache[dirs_key]

        files: list[Path] = []
        seen_paths: set[Path] = set()
        for sdir in search_dirs:
            if not sdir.exists():
                continue
            sdir_excludes = set(_BASE_CODE_EXCLUDES)
            if ".agents" not in sdir.parts:
                sdir_excludes.add(".agents")
            if any(p in sdir.parts for p in sdir_excludes):
                continue

            for dirpath, dirnames, filenames in os.walk(sdir):
                dirnames[:] = sorted(d for d in dirnames if d not in sdir_excludes)
                for fname in sorted(filenames):
                    if not fname.endswith(_CODE_EXTENSIONS):
                        continue
                    candidate = Path(dirpath) / fname
                    try:
                        resolved = candidate.resolve()
                    except OSError:
                        resolved = candidate
                    if resolved not in seen_paths:
                        seen_paths.add(resolved)
                        files.append(candidate)

        self._file_list_cache[dirs_key] = files
        return files

    def _extract_declared_symbols(self, filepath: Path) -> frozenset[str]:
        """Extract declared symbol names from a single source file with per-file caching."""
        try:
            resolved = filepath.resolve()
        except OSError:
            resolved = filepath
        if resolved in self._file_symbols_cache:
            return self._file_symbols_cache[resolved]

        try:
            with open(filepath, encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except OSError:
            self._file_symbols_cache[resolved] = frozenset()
            return frozenset()

        symbols = frozenset(m.group(1) or m.group(2) for m in _DECL_SYMBOL_RE.finditer(content))
        self._file_symbols_cache[resolved] = symbols
        return symbols

    def _get_declared_symbols_index(
        self, search_dirs: list[Path], dirs_key: tuple[str, ...]
    ) -> set[str]:
        """Build and cache the union of declared symbols across all files for dirs_key."""
        if dirs_key not in self._declared_symbols_cache:
            index: set[str] = set()
            for filepath in self._collect_source_files(search_dirs, dirs_key):
                index.update(self._extract_declared_symbols(filepath))
            self._declared_symbols_cache[dirs_key] = index
        return self._declared_symbols_cache[dirs_key]

    def search_codebase_for_symbol(
        self, symbol: str, search_dirs: list[Path] | None = None
    ) -> bool:
        """Check if symbol declaration exists in codebase source files."""
        if search_dirs is None:
            search_dirs = [
                self.project_root / "src",
                self.project_root / "packages",
                self.project_root / "scripts",
            ]

        dirs_key = tuple(str(d.resolve()) for d in search_dirs)
        cache_key = (symbol, dirs_key)
        if cache_key in self._symbol_cache:
            return self._symbol_cache[cache_key]

        clean_sym = symbol.replace("()", "")
        if _WORD_SYMBOL_RE.fullmatch(clean_sym):
            found = clean_sym in self._get_declared_symbols_index(search_dirs, dirs_key)
        else:
            escaped = re.escape(clean_sym)
            patterns = [
                re.compile(r"\bdef\s+" + escaped + r"\b"),
                re.compile(r"\bclass\s+" + escaped + r"\b"),
                re.compile(r"\bfunction\s+" + escaped + r"\b"),
                re.compile(r"\bconst\s+" + escaped + r"\s*="),
                re.compile(r"\blet\s+" + escaped + r"\s*="),
            ]
            found = False
            for filepath in self._collect_source_files(search_dirs, dirs_key):
                try:
                    with open(filepath, encoding="utf-8", errors="ignore") as f:
                        file_content = f.read()
                    if any(pat.search(file_content) for pat in patterns):
                        found = True
                        break
                except OSError:
                    continue

        self._symbol_cache[cache_key] = found
        return found

    def validate_markdown_file(
        self,
        filepath: Path,
        search_dirs: list[Path] | None = None,
        env_example_vars: set[str] | None = None,
        fix: bool = False,
        registry_map: dict[Path, dict[str, Any]] | None = None,
    ) -> dict[str, list[Any]]:
        """Validate a single markdown file for inconsistencies, broken links, and hallucinations."""
        if search_dirs is None:
            resolved_search_dirs = [
                self.project_root / "src",
                self.project_root / "packages",
                self.project_root / "scripts",
            ]
        else:
            resolved_search_dirs = list(search_dirs)

        # Dynamic Skill Scope: nạp thêm scripts của skill nếu đang audit file trong skill đó
        resolved_path = filepath.resolve()
        parts = resolved_path.parts
        if ".agents" in parts and "skills" in parts:
            try:
                idx = parts.index("skills")
                if idx + 1 < len(parts):
                    skill_root = Path(*parts[: idx + 2])
                    skill_scripts = skill_root / "scripts"
                    if (
                        skill_scripts.exists()
                        and skill_scripts.is_dir()
                        and skill_scripts not in resolved_search_dirs
                    ):
                        resolved_search_dirs.append(skill_scripts)
            except Exception:
                pass

        search_dirs = resolved_search_dirs

        issues: dict[str, list[Any]] = {
            "code_refs": [],
            "links": [],
            "env_vars": [],
            "okf_frontmatter": [],
            "okf_links": [],
            "okf_conflicts": [],
        }

        try:
            with open(filepath, encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception as e:
            issues["links"].append((0, "Error reading file", str(e)))
            return issues

        is_okf = False
        bundle_root = None
        parts = filepath.resolve().parts
        if "legal_docs" in parts:
            idx = parts.index("legal_docs")
            if idx + 1 < len(parts):
                is_okf = True
                bundle_root = Path(*parts[: idx + 2])

        frontmatter = None
        if content.strip().startswith("---"):
            frontmatter, _ = self.parse_frontmatter(content)
            if frontmatter and isinstance(frontmatter, dict):
                okf_keywords = {
                    "Law",
                    "Decree",
                    "Circular",
                    "Standard",
                    "Appendix",
                    "Section",
                    "Consolidated Document",
                    "Guiding Document",
                }
                if (
                    "legal_docs" in parts
                    or "document_number" in frontmatter
                    or "parent_document" in frontmatter
                    or frontmatter.get("type") in okf_keywords
                    or (
                        isinstance(frontmatter.get("type"), str)
                        and any(
                            k in frontmatter
                            for k in ("resource", "status", "timestamp", "okf_version")
                        )
                    )
                ):
                    is_okf = True
                    if not bundle_root:
                        bundle_root = filepath.parent

        if is_okf:
            if frontmatter is None:
                issues["okf_frontmatter"].append(
                    (1, "frontmatter", "Missing YAML frontmatter for OKF Bundle file")
                )
            else:
                if "type" not in frontmatter:
                    issues["okf_frontmatter"].append((1, "type", "Missing required field: 'type'"))
                else:
                    okf_keywords = {
                        "Law",
                        "Decree",
                        "Circular",
                        "Standard",
                        "Appendix",
                        "Section",
                        "Consolidated Document",
                        "Guiding Document",
                    }
                    if frontmatter["type"] not in okf_keywords:
                        issues["okf_frontmatter"].append(
                            (
                                1,
                                "type",
                                f"Invalid type: '{frontmatter['type']}'. Must be one of {sorted(okf_keywords)}",
                            )
                        )

                if "resource" not in frontmatter:
                    issues["okf_frontmatter"].append(
                        (1, "resource", "Missing required field: 'resource'")
                    )

                if "status" not in frontmatter and "document_number" not in frontmatter:
                    issues["okf_frontmatter"].append(
                        (
                            1,
                            "status/document_number",
                            "Missing required field: 'status' or 'document_number'",
                        )
                    )

                if "timestamp" not in frontmatter:
                    issues["okf_frontmatter"].append(
                        (1, "timestamp", "Missing required field: 'timestamp'")
                    )

        # 1. Code symbol references
        code_refs = self.extract_code_references(content)
        for line_num, ref in code_refs:
            if not self.search_codebase_for_symbol(ref, search_dirs):
                issues["code_refs"].append((line_num, ref, "Symbol is not defined in codebase"))

        # 2. Links validation
        links = self.extract_internal_links(content)
        fixed_content = content
        file_modified = False
        lines = content.splitlines()
        existing_rel_links: list[tuple[int, str, Path]] = []

        for line_num, _text, href in links:
            base_href = href.split("#")[0]
            anchor = href.split("#", 1)[1] if "#" in href else ""
            target_path = None

            if base_href:
                if is_okf and bundle_root and href.startswith("/"):
                    target_path = (bundle_root / base_href.lstrip("/")).resolve()
                    if not target_path.exists():
                        issues["okf_links"].append(
                            (line_num, href, f"Resolved file does not exist: {target_path}")
                        )
                elif base_href.startswith("file:") or bool(re.match(r"^[a-zA-Z]:", base_href)):
                    clean_path = (
                        base_href.replace("file:///", "").replace("file://", "").replace("\\", "/")
                    )
                    workspace_name = self.project_root.name
                    rel_path_guess = None

                    # 1. Thử resolve đường dẫn tuyệt đối trực tiếp
                    try:
                        target_path = Path(clean_path).resolve()
                        if target_path.is_relative_to(self.project_root):
                            rel_path_guess = os.path.relpath(target_path, filepath.parent).replace(
                                os.sep, "/"
                            )
                        elif target_path.is_relative_to(self.project_root.parent):
                            rel_path_guess = os.path.relpath(target_path, filepath.parent).replace(
                                os.sep, "/"
                            )
                    except (ValueError, Exception):
                        pass

                    # 2. Nếu không resolve được (ví dụ chạy trên Linux nhưng link có D:/workspace), tách theo tên workspace
                    if not rel_path_guess and workspace_name in clean_path:
                        parts_link = clean_path.split(workspace_name + "/", 1)
                        if len(parts_link) > 1:
                            target_in_root = self.project_root / parts_link[1]
                            try:
                                rel_path_guess = os.path.relpath(
                                    target_in_root, filepath.parent
                                ).replace(os.sep, "/")
                            except ValueError:
                                pass

                    if rel_path_guess:
                        rel_path_guess = os.path.normpath(rel_path_guess).replace(os.sep, "/")
                        fixed_href = f"{rel_path_guess}#{anchor}" if anchor else rel_path_guess
                        if fix:
                            fixed_content = fixed_content.replace(f"]({href})", f"]({fixed_href})")
                            file_modified = True
                            issues["links"].append(
                                (
                                    line_num,
                                    href,
                                    f"[AUTO-FIXED] Non-portable absolute file link. Fixed to: '{fixed_href}'",
                                )
                            )
                        else:
                            issues["links"].append(
                                (
                                    line_num,
                                    href,
                                    f"Non-portable absolute file link. Must use repo-relative link: '{fixed_href}'",
                                )
                            )
                    else:
                        issues["links"].append(
                            (
                                line_num,
                                href,
                                f"Non-portable absolute file link cannot be resolved to workspace: '{clean_path}'",
                            )
                        )
                    continue

                else:
                    target_path = (filepath.parent / base_href).resolve()
                    if is_okf and bundle_root:
                        try:
                            is_inside = target_path.is_relative_to(bundle_root)
                        except ValueError:
                            is_inside = False
                        if is_inside:
                            issues["okf_links"].append(
                                (
                                    line_num,
                                    href,
                                    "Cross-link inside bundle must start with '/' (absolute path relative to bundle root)",
                                )
                            )
                    if not target_path.exists():
                        issues["links"].append(
                            (line_num, href, f"File does not exist: {base_href}")
                        )
                    else:
                        lexical_abs = self._lexical_in_root(filepath, base_href)
                        if lexical_abs is not None:
                            existing_rel_links.append((line_num, href, lexical_abs))

            else:
                target_path = filepath.resolve()

            # Cross-Validity conflicts
            if anchor and registry_map and target_path:
                doc = registry_map.get(target_path)
                if doc:
                    clauses = doc.get("clauses", {})
                    if anchor in clauses:
                        clause = clauses[anchor]
                        status = clause.get("status")
                        if status in ("amended", "superseded"):
                            idx = line_num - 1
                            start = max(0, idx - 3)
                            end = min(len(lines), idx + 4)
                            accompanied = False
                            for i in range(start, end):
                                if "> [!WARNING]" in lines[i]:
                                    accompanied = True
                                    break
                            if not accompanied:
                                issues["okf_conflicts"].append(
                                    (
                                        line_num,
                                        href,
                                        f"Link points to {status} clause '{anchor}' in '{doc.get('id')}' but is not accompanied by a > [!WARNING] block",
                                    )
                                )

        if existing_rel_links:
            root_abs = Path(os.path.abspath(self.project_root))
            gitignored_targets = self._find_gitignored_paths(
                [item[2] for item in existing_rel_links]
            )
            for line_num, href, lexical_abs in existing_rel_links:
                if lexical_abs in gitignored_targets:
                    rel_posix = lexical_abs.relative_to(root_abs).as_posix()
                    issues["links"].append(
                        (
                            line_num,
                            href,
                            f"Link points to gitignored file '{rel_posix}'; use inline code (`{rel_posix}`) instead of a Markdown link",
                        )
                    )

        if fix and file_modified:
            try:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(fixed_content)
            except Exception as e:
                issues["links"].append((0, "Error writing fixed file", str(e)))

        # 3. Environment variables check
        env_vars = []
        for idx, line in enumerate(lines):
            if line.strip().startswith("```"):
                continue
            matches = ENV_VAR_RE.findall(line)
            for var1, var2 in matches:
                var = var1 or var2
                if not var:
                    continue
                if any(var.startswith(prefix) for prefix in IGNORE_ENV_PREFIXES):
                    continue
                if var in IGNORE_ENV_VARS:
                    continue
                env_vars.append((idx + 1, var))

        for line_num, var in env_vars:
            if env_example_vars and var not in env_example_vars:
                issues["env_vars"].append((line_num, var, "Variable is missing in .env.example"))

        # 4. Superseded legal doc check
        superseded_docs_patterns = [
            (r"Nghị định 06/2021", "NĐ 06/2021 đã bị thay thế bởi NĐ 105/2025/NĐ-CP"),
            (r"Nghị định 15/2021", "NĐ 15/2021 đã bị thay thế bởi NĐ 105/2025/NĐ-CP"),
            (
                r"Luật Xây dựng 2014",
                "Luật XD 2014 đã bị thay thế bởi Luật Xây dựng 2025 (135/2025/QH15)",
            ),
        ]
        for line_idx, line_str in enumerate(lines, 1):
            for pattern, note in superseded_docs_patterns:
                if re.search(pattern, line_str, re.IGNORECASE):
                    if not re.search(
                        r"(thay thế|superseded|105/2025|135/2025)", line_str, re.IGNORECASE
                    ):
                        issues["okf_conflicts"].append(
                            (
                                line_idx,
                                line_str.strip()[:60],
                                f"[WARNING] Tham chiếu văn bản hết hiệu lực: '{pattern}'. {note}",
                            )
                        )

        return issues

    def fix_relative_links(self, filepath: Path) -> tuple[bool, list[AuditIssue]]:
        """Auto-fix absolute or file:// links in a markdown file to repo-relative links."""
        issues_dict = self.validate_markdown_file(filepath, fix=True)
        res_issues: list[AuditIssue] = []
        str_path = str(
            filepath.relative_to(self.project_root)
            if filepath.is_relative_to(self.project_root)
            else filepath
        )
        for cat, items in issues_dict.items():
            for line, subj, msg in items:
                res_issues.append(
                    AuditIssue(
                        line_number=line,
                        subject=subj,
                        message=msg,
                        category=cat,
                        file_path=str_path,
                    )
                )
        file_modified = any("[AUTO-FIXED]" in issue.message for issue in res_issues)
        return file_modified, res_issues

    def audit(self, target: Path) -> list[AuditIssue]:
        """Audit a single markdown file and return standard AuditIssue list."""
        issues_dict = self.validate_markdown_file(target)
        res: list[AuditIssue] = []
        str_path = str(
            target.relative_to(self.project_root)
            if target.is_relative_to(self.project_root)
            else target
        )
        for cat, items in issues_dict.items():
            for line, subj, msg in items:
                res.append(
                    AuditIssue(
                        line_number=line,
                        subject=subj,
                        message=msg,
                        category=cat,
                        file_path=str_path,
                    )
                )
        return res
