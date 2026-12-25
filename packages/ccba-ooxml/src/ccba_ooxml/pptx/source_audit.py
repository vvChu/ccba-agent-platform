"""Phase 1 Source Table Arithmetic & Year-Consistency Pre-Audit (.docx / .xlsx).

Automatically detects numeric discrepancies in source report tables before
slide generation:
1. Total-row reconciliation: compares rows labeled "Tổng" / "Tổng cộng" / "Total"
   against the exact sum of preceding detail rows (parsing Vietnamese `1.234,56`
   and English `1,234.56` numeric formats while skipping percentage/ratio columns).
2. Year-typo detection: flags suspicious year references (e.g., `2026` inside a
   `2027` planning table header or caption when `target_year` is supplied).

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

_TOTAL_KEYWORDS = ("tổng cộng", "tổng số", "tổng", "cộng", "total")
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_NUM_CLEAN_RE = re.compile(r"[^\d.,+\-]")


@dataclass
class TableAuditIssue:
    """Single arithmetic or year-consistency discrepancy detected in a source table."""

    table_label: str
    kind: str  # "sum_mismatch" | "year_mismatch"
    row_index: int
    column_label: str
    reported: str
    expected: str
    delta: float | None = None
    message: str = ""


@dataclass
class SourceAuditReport:
    """Aggregated Phase 1 pre-audit report for a `.docx` or `.xlsx` source document."""

    source_path: Path
    tables_scanned: int
    issues: list[TableAuditIssue] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        """Return True when zero arithmetic or year discrepancies were detected."""
        return len(self.issues) == 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-compatible dictionary."""
        return {
            "source_path": str(self.source_path),
            "tables_scanned": self.tables_scanned,
            "clean": self.clean,
            "issue_count": len(self.issues),
            "issues": [asdict(i) for i in self.issues],
        }


def parse_vn_number(raw: str) -> float | None:
    """Parse a Vietnamese or international numeric cell string into a float.

    Returns ``None`` for empty strings, percentages (`%`), ranges (`3-5`),
    dates (`21/12/2026`), or non-numeric labels.
    """
    txt = (raw or "").strip()
    if not txt or "%" in txt or "/" in txt or "–" in txt:
        return None
    if re.search(r"\d\s*-\s*\d", txt):
        return None
    cleaned = _NUM_CLEAN_RE.sub("", txt)
    if not cleaned or cleaned in ("+", "-", ".", ","):
        return None

    # Disambiguate `.` and `,` separators (VN: 1.234,56 vs EN: 1,234.56)
    if "." in cleaned and "," in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) > 2 or (
            len(parts) == 2 and len(parts[1]) == 3 and len(parts[0].lstrip("+-")) <= 3
        ):
            normalized = cleaned.replace(",", "")
        else:
            normalized = cleaned.replace(",", ".")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts) > 2 or (
            len(parts) == 2 and len(parts[1]) == 3 and len(parts[0].lstrip("+-")) <= 3
        ):
            normalized = cleaned.replace(".", "")
        else:
            normalized = cleaned
    else:
        normalized = cleaned

    try:
        return float(normalized)
    except ValueError:
        return None


def _is_total_row(row: list[str]) -> bool:
    """Return True if the first two cells indicate a summary/total row."""
    head = " ".join(c.strip().lower() for c in row[:2] if c)
    return any(kw in head for kw in _TOTAL_KEYWORDS)


def _audit_grid(
    table_label: str,
    rows: list[list[str]],
    *,
    target_year: int | None = None,
    rel_tol: float = 0.001,
    abs_tol: float = 0.05,
) -> list[TableAuditIssue]:
    """Audit one 2D table grid for total-row sum mismatches and header year anomalies."""
    issues: list[TableAuditIssue] = []
    if len(rows) < 2:
        return issues

    headers = [c.strip() for c in rows[0]]
    if target_year is not None:
        header_text = " ".join(headers)
        years = {int(y) for y in _YEAR_RE.findall(header_text)}
        if years and target_year not in years and (target_year - 1) in years:
            # Only flag when header mentions a single older year without comparing multi-year trends
            if len(years) == 1:
                issues.append(
                    TableAuditIssue(
                        table_label=table_label,
                        kind="year_mismatch",
                        row_index=0,
                        column_label="header",
                        reported=str(next(iter(years))),
                        expected=str(target_year),
                        message=(
                            f"{table_label}: header references year {next(iter(years))} "
                            f"(verify against target year {target_year})"
                        ),
                    )
                )

    data_rows: list[list[str]] = []
    for r_idx, row in enumerate(rows[1:], start=1):
        if _is_total_row(row):
            if len(data_rows) >= 2:
                num_cols = min(len(headers), len(row))
                for c_idx in range(1, num_cols):
                    col_name = headers[c_idx] or f"Col {c_idx + 1}"
                    if (
                        "%" in col_name
                        or "tỷ lệ" in col_name.lower()
                        or "tỉ lệ" in col_name.lower()
                    ):
                        continue
                    reported_val = parse_vn_number(row[c_idx])
                    if reported_val is None or reported_val == 0:
                        continue
                    detail_vals = [
                        parse_vn_number(dr[c_idx]) for dr in data_rows if c_idx < len(dr)
                    ]
                    numeric_details = [v for v in detail_vals if v is not None]
                    if len(numeric_details) < 2:
                        continue
                    expected_sum = sum(numeric_details)
                    diff = reported_val - expected_sum
                    tol = max(abs_tol, abs(reported_val) * rel_tol)
                    if abs(diff) > tol:
                        issues.append(
                            TableAuditIssue(
                                table_label=table_label,
                                kind="sum_mismatch",
                                row_index=r_idx,
                                column_label=col_name,
                                reported=f"{reported_val:,.3f}".rstrip("0").rstrip("."),
                                expected=f"{expected_sum:,.3f}".rstrip("0").rstrip("."),
                                delta=round(diff, 4),
                                message=(
                                    f"{table_label} [{col_name}]: total row reports "
                                    f"{reported_val:g} vs sum of {len(numeric_details)} rows = "
                                    f"{expected_sum:g} (delta={diff:+g})"
                                ),
                            )
                        )
            data_rows = []
        else:
            data_rows.append(row)
    return issues


def _extract_docx_tables(docx_path: Path) -> list[tuple[str, list[list[str]]]]:
    """Extract all tables from a `.docx` file as `(label, rows)` tuples."""
    from docx import Document

    doc = Document(str(docx_path))
    extracted: list[tuple[str, list[list[str]]]] = []
    for idx, tbl in enumerate(doc.tables, start=1):
        rows = [[cell.text.strip().replace("\n", " ") for cell in row.cells] for row in tbl.rows]
        extracted.append((f"Table {idx:02d}", rows))
    return extracted


def _extract_xlsx_tables(xlsx_path: Path) -> list[tuple[str, list[list[str]]]]:
    """Extract non-empty worksheet grids from an `.xlsx` workbook."""
    import openpyxl

    wb = openpyxl.load_workbook(str(xlsx_path), data_only=True, read_only=True)
    extracted: list[tuple[str, list[list[str]]]] = []
    try:
        for name in wb.sheetnames:
            ws = wb[name]
            rows: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else str(v).strip() for v in row]
                if any(vals):
                    rows.append(vals)
            if rows:
                extracted.append((f"Sheet '{name}'", rows))
    finally:
        wb.close()
    return extracted


def audit_source_tables(
    source_path: str | Path,
    *,
    target_year: int | None = None,
) -> SourceAuditReport:
    """Audit all tables in a `.docx` or `.xlsx` source document before building slides."""
    target = Path(source_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"Source file not found: {target}")

    ext = target.suffix.lower()
    if ext == ".docx":
        tables = _extract_docx_tables(target)
    elif ext in (".xlsx", ".xlsm"):
        tables = _extract_xlsx_tables(target)
    else:
        raise ValueError(f"Unsupported source extension '{ext}'. Expected .docx or .xlsx.")

    all_issues: list[TableAuditIssue] = []
    for label, rows in tables:
        all_issues.extend(_audit_grid(label, rows, target_year=target_year))
    return SourceAuditReport(source_path=target, tables_scanned=len(tables), issues=all_issues)


__all__ = [
    "SourceAuditReport",
    "TableAuditIssue",
    "audit_source_tables",
    "parse_vn_number",
]
