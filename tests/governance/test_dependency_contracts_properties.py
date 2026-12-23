"""Hypothesis Property-Based Tests for `check_dependency_contracts` (Wave 3B-1 / #1124)."""

from __future__ import annotations

import ast
import keyword
import tempfile
from pathlib import Path

import pytest

try:
    from hypothesis import given
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover
    pytest.skip("hypothesis not installed", allow_module_level=True)
    given = None  # type: ignore[misc]
    st = None  # type: ignore[misc]
from scripts.governance._dependency_quarantine import (
    is_valid_quarantine_path,
    parse_quarantine_marker,
)
from scripts.governance.check_dependency_contracts import (
    DependencyASTVisitor,
    SeamCardRestriction,
    check_init_lazy_exports_parity,
)

pytestmark = [pytest.mark.fast, pytest.mark.unit]

_VALID_IDENT = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=6)
_SEAM_ID = st.builds(
    lambda stem, ver: f"{stem}.v{ver}",
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=2, max_size=10).filter(
        lambda s: s[0].isalpha()
    ),
    st.integers(min_value=1, max_value=99),
)
_FORBIDDEN_MODS = st.sampled_from(["fitz", "pymupdf", "openpyxl", "docx", "fpdf", "graphviz"])
_PRIVATE_MODS = st.sampled_from(
    [
        "ccba_harness._peer_failover",
        "ccba_ooxml.docx._internal",
        "ccba_maskara._locator",
    ]
)

_CARD_MAP = {
    "ai_chat.v1": {
        "seam_id": "ai_chat.v1",
        "implementation_packages": ["ccba_ai"],
        "forbidden_substitute_imports": [],
        "import_path": "ccba_ai:ai",
    },
    "pdf_preprocessor.v1": {
        "seam_id": "pdf_preprocessor.v1",
        "implementation_packages": ["ccba_pdf_prep"],
        "forbidden_substitute_imports": ["fitz", "pymupdf"],
        "import_path": "ccba_pdf_prep:PDFProcessingPipeline",
    },
}

_RESTRICTIONS = {
    "fitz": SeamCardRestriction(
        "pdf_preprocessor.v1", {"ccba_pdf_prep"}, "ccba_pdf_prep", ["fitz"]
    ),
    "pymupdf": SeamCardRestriction(
        "pdf_preprocessor.v1", {"ccba_pdf_prep"}, "ccba_pdf_prep", ["pymupdf"]
    ),
    "openpyxl": SeamCardRestriction("ooxml.v1", {"ccba_ooxml"}, "ccba_ooxml", ["openpyxl"]),
    "docx": SeamCardRestriction("ooxml.v1", {"ccba_ooxml"}, "ccba_ooxml", ["docx"]),
    "fpdf": SeamCardRestriction("md.v1", {"mdconverter"}, "mdconverter", ["fpdf"]),
    "graphviz": SeamCardRestriction("diag.v1", {"ccba_diagram"}, "ccba_diagram", ["graphviz"]),
}


@given(mod=_FORBIDDEN_MODS)
def test_empty_forbidden_list_card_never_exempts_quarantine(mod: str) -> None:
    """3B-CDC-1: Cards with empty `forbidden_substitute_imports` cannot quarantine any module."""
    code = (
        f"import {mod}  # ccba:quarantine seam_id=ai_chat.v1 reason=seam_capability_gap "
        "until=2028-12-31 issue=https://github.com/vvChu/ccba-agent-platform/issues/1124\n"
    )
    visitor = DependencyASTVisitor(
        current_package="ccba_qc_core",
        current_file=Path("adapters/quarantine/ai_chat.v1.py"),
        raw_lines=code.splitlines(),
        bypass_restrictions=_RESTRICTIONS,
        card_map=_CARD_MAP,
        enforce_quarantine_path=True,
    )
    visitor.visit(ast.parse(code))
    assert any(v.rule_name == "QuarantineMarkerViolation" for v in visitor.violations)
    assert not visitor.active_quarantines


@given(
    mod=st.one_of(_FORBIDDEN_MODS, _PRIVATE_MODS),
    alias=_VALID_IDENT.filter(lambda s: not keyword.iskeyword(s)),
    style=st.sampled_from(
        [
            "importlib_attr",
            "importlib_submodule",
            "from_importlib",
            "pos_package",
            "kw_package",
            "dunder",
            "dunder_assign",
        ]
    ),
)
def test_dynamic_import_matches_static_violation_detection(
    mod: str, alias: str, style: str
) -> None:
    """3B-CDC-2: Dynamic imports with arbitrary aliases raise the same violation as static imports."""
    if style == "importlib_attr":
        code = f"import importlib as {alias}\n{alias}.import_module('{mod}')\n"
    elif style == "importlib_submodule":
        code = f"import importlib.util\nimportlib.import_module('{mod}')\n"
    elif style == "from_importlib":
        code = f"from importlib import import_module as {alias}\n{alias}('{mod}')\n"
    elif style == "pos_package":
        parts = mod.split(".")
        rel = f".{'.'.join(parts[1:])}" if len(parts) > 1 else "."
        code = f"import importlib\nimportlib.import_module('{rel}', '{parts[0]}')\n"
    elif style == "kw_package":
        parts = mod.split(".")
        rel = f".{'.'.join(parts[1:])}" if len(parts) > 1 else "."
        code = f"import importlib\nimportlib.import_module('{rel}', package='{parts[0]}')\n"
    elif style == "dunder":
        code = f"__import__('{mod}')\n"
    else:
        code = f"{alias} = __import__\n{alias}('{mod}')\n"

    static_visitor = DependencyASTVisitor(
        current_package="ccba_qc_core",
        current_file=Path("packages/ccba-qc-core/src/ccba_qc_core/check.py"),
        raw_lines=[f"import {mod}"],
        bypass_restrictions=_RESTRICTIONS,
        card_map=_CARD_MAP,
    )
    static_visitor.visit(ast.parse(f"import {mod}\n"))

    dyn_visitor = DependencyASTVisitor(
        current_package="ccba_qc_core",
        current_file=Path("packages/ccba-qc-core/src/ccba_qc_core/check.py"),
        raw_lines=code.splitlines(),
        bypass_restrictions=_RESTRICTIONS,
        card_map=_CARD_MAP,
    )
    dyn_visitor.visit(ast.parse(code))
    assert {v.rule_name for v in dyn_visitor.violations} == {
        v.rule_name for v in static_visitor.violations
    }
    assert dyn_visitor.violations


@given(
    year=st.integers(min_value=2027, max_value=2035),
    month=st.integers(min_value=1, max_value=9),
    day=st.integers(min_value=1, max_value=9),
)
def test_non_padded_iso_dates_are_always_rejected(year: int, month: int, day: int) -> None:
    """3B-CDC-3: Non-zero-padded dates like `2028-1-5` always trigger QuarantineMarkerViolation."""
    for bad_date in (f"{year}-{month}-{day}", f"{year}-0{month}-{day}", f"{year}-{month}-0{day}"):
        code = (
            "import fitz  # ccba:quarantine seam_id=pdf_preprocessor.v1 "
            f"reason=seam_capability_gap until={bad_date} "
            "issue=https://github.com/vvChu/ccba-agent-platform/issues/1124\n"
        )
        visitor = DependencyASTVisitor(
            current_package="ccba_qc_core",
            current_file=Path("adapters/quarantine/pdf_preprocessor.v1.py"),
            raw_lines=code.splitlines(),
            bypass_restrictions=_RESTRICTIONS,
            card_map=_CARD_MAP,
            enforce_quarantine_path=True,
        )
        visitor.visit(ast.parse(code))
        assert any(
            v.rule_name == "QuarantineMarkerViolation" and "Invalid date format" in v.message
            for v in visitor.violations
        )


@given(seam_id=_SEAM_ID, wrong_stem=_VALID_IDENT)
def test_quarantine_path_requires_exact_adapters_quarantine_seam_filename(
    seam_id: str, wrong_stem: str
) -> None:
    """3B-CDC-3: Only `adapters/quarantine/<seam_id>.py` passes path containment."""
    assert is_valid_quarantine_path(Path(f"adapters/quarantine/{seam_id}.py"), seam_id)
    assert is_valid_quarantine_path(
        Path(f"packages/ccba-qc-core/src/ccba_qc_core/adapters/quarantine/{seam_id}.py"), seam_id
    )
    assert not is_valid_quarantine_path(Path(f"quarantine/{seam_id}.py"), seam_id)
    assert not is_valid_quarantine_path(Path(f"adapters/quarantine/sub/{seam_id}.py"), seam_id)
    if wrong_stem != seam_id.split(".")[0]:
        assert not is_valid_quarantine_path(Path(f"adapters/quarantine/{wrong_stem}.py"), seam_id)


@given(
    seam_id=_SEAM_ID,
    issue_num=st.integers(min_value=1, max_value=99999),
)
def test_parse_quarantine_marker_roundtrip(seam_id: str, issue_num: int) -> None:
    """Valid canonical marker lines always parse identically and idempotently."""
    issue_url = f"https://github.com/vvChu/ccba-agent-platform/issues/{issue_num}"
    line = (
        f"import fitz  # ccba:quarantine seam_id={seam_id} "
        f"reason=seam_capability_gap until=2028-06-30 issue={issue_url}"
    )
    parsed = parse_quarantine_marker(line)
    assert parsed == {
        "seam_id": seam_id,
        "reason": "seam_capability_gap",
        "until": "2028-06-30",
        "issue": issue_url,
    }


@given(
    sym=st.from_regex(r"[A-Z][a-zA-Z0-9]{1,12}", fullmatch=True),
    target=st.sampled_from(["all", "lazy"]),
)
def test_deprecated_shims_must_be_disjoint_from_all_and_lazy_exports(sym: str, target: str) -> None:
    """COND-SHIM-PARITY-MYPY: `_DEPRECATED_SHIMS` cannot overlap `__all__` or `*_EXPORTS`."""
    if target == "all":
        src = (
            f'__all__: list[str] = ["{sym}"]\n'
            "_LAZY_EXPORTS: dict[str, tuple[str, str]] = {}\n"
            f'_DEPRECATED_SHIMS: dict[str, tuple[str, str]] = {{"{sym}": ("pkg.sub", "{sym}")}}\n'
        )
        expected_rule = "DeprecatedShimInAllViolation"
    else:
        src = (
            "__all__ = []\n"
            f'_LAZY_EXPORTS = {{"{sym}": ("pkg.sub", "{sym}")}}\n'
            f'_DEPRECATED_SHIMS = {{"{sym}": ("pkg.sub", "{sym}")}}\n'
        )
        expected_rule = "DeprecatedShimInLazyExportsViolation"
    with tempfile.TemporaryDirectory() as tmp_dir:
        init_py = Path(tmp_dir) / "__init__.py"
        init_py.write_text(src, encoding="utf-8")
        violations = check_init_lazy_exports_parity(init_py, "demo_pkg")
    assert any(v.rule_name == expected_rule and sym in v.message for v in violations)
