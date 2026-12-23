"""Package `__all__`, PEP 562 `*_EXPORTS`, and `_DEPRECATED_SHIMS` parity helpers."""

from __future__ import annotations

import ast
import importlib
import sys
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any

ViolationFactory = Callable[[Path, int, str, str, str], Any]


def _extract_string_keys(value: ast.expr) -> tuple[list[str], bool]:
    """Extract literal string keys and whether a dict contains dynamic `**unpack` entries."""
    if isinstance(value, ast.Dict):
        has_unpack = any(k is None for k in value.keys)
        keys = [
            k.value for k in value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)
        ]
        return keys, has_unpack
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        keys = [
            elt.value
            for elt in value.elts
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
        ]
        return keys, False
    keys = [
        elt.value
        for elt in ast.walk(value)
        if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
    ]
    return keys, False


def _parse_init_exports(
    tree: ast.Module,
) -> tuple[
    list[str] | None,
    list[tuple[str, int, list[str]]],
    tuple[int, list[str]] | None,
    list[tuple[str, int]],
]:
    """Extract `__all__`, `*_EXPORTS`, `_DEPRECATED_SHIMS`, and unpack-flagged dict names."""
    all_list: list[str] | None = None
    export_sets: list[tuple[str, int, list[str]]] = []
    deprecated_shims: tuple[int, list[str]] | None = None
    unpacked_dicts: list[tuple[str, int]] = []
    for node in tree.body:
        pairs: list[tuple[ast.expr, ast.expr]] = []
        if isinstance(node, ast.Assign):
            pairs = [(t, node.value) for t in node.targets]
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            pairs = [(node.target, node.value)]
        for target, val in pairs:
            if not isinstance(target, ast.Name):
                continue
            if target.id == "__all__" and isinstance(val, (ast.List, ast.Tuple)):
                all_list, _ = _extract_string_keys(val)
            elif target.id.endswith("_EXPORTS"):
                keys, has_unpack = _extract_string_keys(val)
                export_sets.append((target.id, node.lineno, keys))
                if has_unpack:
                    unpacked_dicts.append((target.id, node.lineno))
            elif target.id == "_DEPRECATED_SHIMS":
                keys, has_unpack = _extract_string_keys(val)
                deprecated_shims = (node.lineno, keys)
                if has_unpack:
                    unpacked_dicts.append((target.id, node.lineno))
    return all_list, export_sets, deprecated_shims, unpacked_dicts


def _check_lazy_export_sets(
    init_file: Path,
    label: str,
    all_set: set[str],
    export_sets: list[tuple[str, int, list[str]]],
    shim_set: set[str],
    make_violation: ViolationFactory,
) -> list[Any]:
    """Check `*_EXPORTS` members against `__all__` and `_DEPRECATED_SHIMS`."""
    violations: list[Any] = []
    for set_name, lineno, vals in export_sets:
        for sym in vals:
            if "." in sym:
                continue
            if sym in shim_set:
                msg = f"Deprecated shim '{sym}' must not remain in {label}.{set_name}."
                rule = "DeprecatedShimInLazyExportsViolation"
                violations.append(make_violation(init_file, lineno, label, rule, msg))
            elif sym not in all_set:
                msg = f"Symbol '{sym}' in {set_name} is missing from {label}.__all__."
                violations.append(
                    make_violation(init_file, lineno, label, "OrphanLazyExportViolation", msg)
                )
    return violations


def check_init_lazy_exports_parity(
    init_file: Path,
    mod_name: str,
    *,
    make_violation: ViolationFactory,
) -> list[Any]:
    """Verify AST parity among `__all__`, `_*_EXPORTS`, and `_DEPRECATED_SHIMS` in `__init__.py`."""
    if not init_file.is_file():
        return []
    label = mod_name or init_file.parent.name
    try:
        tree = ast.parse(init_file.read_text(encoding="utf-8"), filename=str(init_file))
    except Exception:
        return []

    all_list, export_sets, deprecated_shims, unpacked_dicts = _parse_init_exports(tree)
    if all_list is None:
        return []
    all_set = set(all_list)
    shim_set = set(deprecated_shims[1]) if deprecated_shims is not None else set()
    violations = _check_lazy_export_sets(
        init_file, label, all_set, export_sets, shim_set, make_violation
    )
    violations.extend(
        make_violation(
            init_file,
            lineno,
            label,
            "DynamicExportsUnpackViolation",
            f"Dynamic `**unpack` in {label}.{name} prevents static parity verification.",
        )
        for name, lineno in unpacked_dicts
    )
    if deprecated_shims is not None:
        shim_line, shim_syms = deprecated_shims
        violations.extend(
            make_violation(
                init_file,
                shim_line,
                label,
                "DeprecatedShimInAllViolation",
                f"Deprecated shim '{sym}' must be removed from {label}.__all__.",
            )
            for sym in shim_syms
            if sym in all_set
        )
    return violations


def probe_lazy_export_symbol(
    mod: Any,
    sym: str,
    mod_name: str,
    init_file: Path,
    *,
    monorepo_root_modules: set[str],
    make_violation: ViolationFactory,
    rule_name: str = "UnboundAllExportViolation",
    container_label: str = "__all__",
) -> Any | None:
    """Probe a single exported/shim symbol, skipping uninstalled external third-party deps."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            is_bound = hasattr(mod, sym)
    except ModuleNotFoundError as exc:
        missing_root = (exc.name or "").split(".", 1)[0]
        if missing_root and missing_root not in monorepo_root_modules:
            return None
        return make_violation(
            init_file,
            1,
            mod_name,
            rule_name,
            f"Symbol '{sym}' in {mod_name}.{container_label} failed lazy import: {exc}",
        )
    if not is_bound:
        return make_violation(
            init_file,
            1,
            mod_name,
            rule_name,
            f"Symbol '{sym}' in {mod_name}.{container_label} is not bound at runtime.",
        )
    return None


def _probe_deprecated_shims(
    mod: Any,
    mod_name: str,
    init_file: Path,
    *,
    monorepo_root_modules: set[str],
    make_violation: ViolationFactory,
) -> list[Any]:
    """Probe every symbol registered in `_DEPRECATED_SHIMS` at runtime."""
    deprecated_shims = getattr(mod, "_DEPRECATED_SHIMS", None)
    if not isinstance(deprecated_shims, (dict, list, tuple, set, frozenset)):
        return []
    violations: list[Any] = []
    for sym in sorted(deprecated_shims):
        if not isinstance(sym, str):
            continue
        v = probe_lazy_export_symbol(
            mod,
            sym,
            mod_name,
            init_file,
            monorepo_root_modules=monorepo_root_modules,
            make_violation=make_violation,
            rule_name="UnboundDeprecatedShimViolation",
            container_label="_DEPRECATED_SHIMS",
        )
        if v:
            violations.append(v)
    return violations


def _probe_single_package_exports(
    mod: Any,
    mod_name: str,
    init_file: Path,
    *,
    monorepo_root_modules: set[str],
    make_violation: ViolationFactory,
) -> list[Any]:
    """Check duplicate entries and runtime binding for `__all__` and `_DEPRECATED_SHIMS`."""
    violations: list[Any] = []
    exports = getattr(mod, "__all__", None)
    if isinstance(exports, (list, tuple)):
        seen: set[str] = set()
        for sym in exports:
            if sym in seen:
                violations.append(
                    make_violation(
                        init_file,
                        1,
                        mod_name,
                        "DuplicateAllExportViolation",
                        f"Duplicate symbol '{sym}' in {mod_name}.__all__.",
                    )
                )
            seen.add(sym)
            if v := probe_lazy_export_symbol(
                mod,
                sym,
                mod_name,
                init_file,
                monorepo_root_modules=monorepo_root_modules,
                make_violation=make_violation,
            ):
                violations.append(v)

    violations.extend(
        _probe_deprecated_shims(
            mod,
            mod_name,
            init_file,
            monorepo_root_modules=monorepo_root_modules,
            make_violation=make_violation,
        )
    )
    return violations


def check_package_all_exports(
    packages_dir: Path,
    project_root: Path | None,
    *,
    package_map: dict[str, str],
    monorepo_root_modules: set[str],
    make_violation: ViolationFactory,
) -> list[Any]:
    """Verify every package `__all__` & `_DEPRECATED_SHIMS` is bound, unique, and in parity."""
    violations: list[Any] = []
    if packages_dir.is_dir():
        for pkg_folder, mod_name in sorted(package_map.items()):
            init_file = packages_dir / pkg_folder / "src" / mod_name / "__init__.py"
            if not init_file.is_file():
                continue
            violations.extend(
                check_init_lazy_exports_parity(init_file, mod_name, make_violation=make_violation)
            )
            src_dir = str(packages_dir / pkg_folder / "src")
            if src_dir not in sys.path:
                sys.path.insert(0, src_dir)
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                continue
            violations.extend(
                _probe_single_package_exports(
                    mod,
                    mod_name,
                    init_file,
                    monorepo_root_modules=monorepo_root_modules,
                    make_violation=make_violation,
                )
            )

    root = project_root or packages_dir.parent
    tools_dir = root / "tools"
    if tools_dir.is_dir():
        for init_file in sorted(tools_dir.glob("*/__init__.py"), key=lambda p: p.as_posix()):
            violations.extend(
                check_init_lazy_exports_parity(
                    init_file,
                    f"tools.{init_file.parent.name}",
                    make_violation=make_violation,
                )
            )
    return violations
