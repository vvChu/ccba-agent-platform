# Copyright (c) 2026 CCBA. All rights reserved.
"""Tier-Aware Clause Slicing & OKF v2.5 Multipart/Annex/Adjacency Resolution Helpers.

Extracted from `engine.py` to stay safely under the 800-LOC Hub module ceiling while
supporting:
- Multipart (`muc-p02-1-1`) and modular annex (`muc-a-1`, `phu-luc-a-muc-1-1`) slicing.
- Non-truncation across inline asset anchors (`formula-*`, `hinh-*`, `bang-*`).
- Reverse lookup of absorbed asset anchors via `adjacency.{formulas,figures,tables}`.
- Unambiguous single-candidate alias resolution vs explicit `ambiguous: True` error payloads.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ccba_legal._bundle_assets import assert_safe_contained_path

if TYPE_CHECKING:
    from ccba_legal.engine import LegalKnowledgeEngine

_ASSET_ANCHOR_PREFIX_RE = re.compile(r"^(?:formula|hinh|bang)[-_]", re.IGNORECASE)
_MUC_SLICE_ID_RE = re.compile(
    r"^(?:phu-luc-([a-z0-9]+)-(?:(p[0-9]{2})-)?muc-|muc-(?:(p[0-9]{2})-)?)"
    r"([a-z0-9đ]+(?:-[a-z0-9đ]+)*)$",
    re.IGNORECASE,
)


def find_anchor_pos(text: str, anchor_id: str) -> int:
    """Find the start character index of an anchor tag in text."""
    for aid in (anchor_id, anchor_id.replace("-", "_"), anchor_id.replace("_", "-")):
        pat = re.compile(
            r"<a\s+(?:id|name)=[\"']" + re.escape(aid) + r"[\"']\s*(?:/>|>\s*</a>|>)",
            re.IGNORECASE,
        )
        m = pat.search(text)
        if m:
            return m.start()
    return -1


def slice_article_region(md_text: str, art_num: str) -> str | None:
    """Extract full article text (`Điều X`) up to the next article or structural heading."""
    md_text = unicodedata.normalize("NFC", md_text)
    art_start = find_anchor_pos(md_text, f"dieu-{art_num}")
    if art_start == -1:
        m = re.search(
            r"(?m)^#{1,3}\s+Điều\s+0*" + re.escape(art_num) + r"\b.*$",
            md_text,
            re.IGNORECASE,
        )
        if m:
            art_start = m.start()
    if art_start == -1:
        return None

    search_region = md_text[art_start:]
    stop_patterns = [
        re.compile(
            r"<a\s+(?:id|name)=[\"']dieu[-_](?!0*"
            + re.escape(art_num)
            + r"(?:[-_]khoan|[-_]diem|_|\b))[^\"']*[\"']",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?m)^#{1,3}\s+(?:Điều\s+(?!0*" + re.escape(art_num) + r"\b)|Chương|Mục|Phần|Phụ lục)",
            re.IGNORECASE,
        ),
    ]
    first_stop = len(search_region)
    first_line_end = search_region.find("\n")
    min_offset = first_line_end + 1 if first_line_end >= 0 else len(search_region)
    for spat in stop_patterns:
        for sm in spat.finditer(search_region):
            if min_offset <= sm.start() < first_stop:
                first_stop = sm.start()
    return search_region[:first_stop].strip()


def slice_clause_in_article(md_text: str, art_num: str, khoan_num: str) -> str | None:
    """Extract a specific clause (`Khoản Y`) scoped within `Điều X`."""
    md_text = unicodedata.normalize("NFC", md_text)
    art_text = slice_article_region(md_text, art_num)
    if art_text is None:
        k_start = find_anchor_pos(md_text, f"dieu-{art_num}-khoan-{khoan_num}")
        if k_start == -1:
            return None
        art_text = md_text
    else:
        k_start = find_anchor_pos(art_text, f"dieu-{art_num}-khoan-{khoan_num}")
        if k_start == -1:
            k_start = find_anchor_pos(art_text, f"khoan-{khoan_num}")
        if k_start == -1:
            m = re.search(
                r"(?m)^\s*(?:\*{0,2})0*" + re.escape(khoan_num) + r"\.(?:\*{0,2})\s+", art_text
            )
            if m:
                k_start = m.start()
        if k_start == -1:
            return None

    k_region = art_text[k_start:]
    k_stops = [
        re.compile(
            r"<a\s+(?:id|name)=[\"'](?:dieu[-_]"
            + re.escape(art_num)
            + r"[-_])?khoan[-_](?!0*"
            + re.escape(khoan_num)
            + r"(?:[-_]diem|_|\b))[^\"']*[\"']",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?m)^\s*(?:\*{0,2})(?!0*" + re.escape(khoan_num) + r"\b)[0-9]+\.(?:\*{0,2})\s+"
        ),
        re.compile(
            r"<a\s+(?:id|name)=[\"']dieu[-_](?!0*"
            + re.escape(art_num)
            + r"(?:[-_]khoan|[-_]diem|_|\b))[^\"']*[\"']",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?m)^#{1,3}\s+(?:Điều\s+(?!0*" + re.escape(art_num) + r"\b)|Chương|Mục|Phần|Phụ lục)",
            re.IGNORECASE,
        ),
    ]
    first_k_stop = len(k_region)
    first_line_end = k_region.find("\n")
    min_offset = first_line_end + 1 if first_line_end >= 0 else len(k_region)
    for spat in k_stops:
        for sm in spat.finditer(k_region):
            if min_offset <= sm.start() < first_k_stop:
                first_k_stop = sm.start()
    return k_region[:first_k_stop].strip()


def slice_point_in_clause(
    engine: LegalKnowledgeEngine, doc_id: str, art_num: str, khoan_num: str, diem_id: str
) -> str | None:
    """Extract a specific point (`Điểm Z`) scoped within `Điều X Khoản Y`."""
    clause_dict = engine.get_clause(doc_id, f"dieu-{art_num}-khoan-{khoan_num}")
    if not clause_dict or not clause_dict.get("content"):
        return None
    k_content = unicodedata.normalize("NFC", str(clause_dict["content"]))

    d_start = find_anchor_pos(k_content, f"dieu-{art_num}-khoan-{khoan_num}-diem-{diem_id}")
    if d_start == -1:
        d_start = find_anchor_pos(k_content, f"diem-{diem_id}")
    if d_start == -1:
        m = re.search(r"(?m)^\s*" + re.escape(diem_id) + r"\)\s+", k_content, re.IGNORECASE)
        if m:
            d_start = m.start()
    if d_start == -1:
        return None

    d_region = k_content[d_start:]
    first_line_end = d_region.find("\n")
    min_offset = first_line_end + 1 if first_line_end >= 0 else len(d_region)
    d_stops = [
        re.compile(
            r"<a\s+(?:id|name)=[\"'][^\"']*diem[-_](?!0*" + re.escape(diem_id) + r"\b)[^\"']*[\"']",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?m)^\s*(?!0*" + re.escape(diem_id) + r"\b)(?:[a-zđ][0-9]*|[0-9]+)\)\s+",
            re.IGNORECASE,
        ),
    ]
    first_d_stop = len(d_region)
    for spat in d_stops:
        for sm in spat.finditer(d_region):
            if min_offset <= sm.start() < first_d_stop:
                first_d_stop = sm.start()
    return d_region[:first_d_stop].strip()


def slice_section_region(md_text: str, full_anchor_id: str, sec_tail: str) -> str | None:
    """Extract a technical standard or annex section without stopping on asset anchors."""
    md_text = unicodedata.normalize("NFC", md_text)
    sec_dotted = sec_tail.replace("-", ".")
    sec_start = find_anchor_pos(md_text, full_anchor_id)
    if sec_start == -1:
        m = re.search(
            r"(?m)^#{1,4}\s+" + re.escape(sec_dotted) + r"(?!\.[0-9])\b.*$",
            md_text,
            re.IGNORECASE,
        )
        if m:
            sec_start = m.start()
    if sec_start == -1:
        return None

    prefix_base = full_anchor_id[: len(full_anchor_id) - len(sec_tail)]
    full_alt = full_anchor_id.replace("-", "_")
    search_region = md_text[sec_start:]
    stop_patterns = [
        re.compile(
            r"<a\s+(?:id|name)=[\"'](?!formula[-_]|hinh[-_]|bang[-_])(?:"
            + re.escape(prefix_base)
            + r"(?!(?:"
            + re.escape(sec_tail)
            + r"\b|"
            + re.escape(sec_tail + "-")
            + r"))[^\"']+|(?!\Q\E)(?:phan|chuong|dieu|phu-luc)[-_][^\"']+)[\"']".replace(
                r"(?!\Q\E)", ""
            ),
            re.IGNORECASE,
        ),
        re.compile(
            r"<a\s+(?:id|name)=[\"']muc[-_](?!(?:"
            + re.escape(full_anchor_id.removeprefix("muc-"))
            + r"\b|"
            + re.escape(full_anchor_id.removeprefix("muc-") + "-")
            + r"|"
            + re.escape(full_alt.removeprefix("muc_"))
            + r"(?:_|\b)))[^\"']*[\"']",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?m)^#{1,4}\s+(?!Bảng\b|Hình\b)(?!(?:"
            + re.escape(sec_dotted)
            + r"\b|"
            + re.escape(sec_dotted + ".")
            + r"))(?:[A-ZĐ]\.|[0-9]+\b)(?:[0-9.]*)\s+",
            re.IGNORECASE,
        ),
        re.compile(r"(?m)^#{1,3}\s+(?:Chương|Phần|Phụ lục)\b", re.IGNORECASE),
    ]
    first_stop = len(search_region)
    first_line_end = search_region.find("\n")
    min_offset = first_line_end + 1 if first_line_end >= 0 else len(search_region)
    for spat in stop_patterns:
        for sm in spat.finditer(search_region):
            if min_offset <= sm.start() < first_stop:
                first_stop = sm.start()
    return search_region[:first_stop].strip()


def slice_fallback_anchor(
    md_text: str, canonical_id: str, m_khoan_top: re.Match[str] | None
) -> str | None:
    """Extract top-level Khoản or generic anchor region while ignoring inline asset anchors."""
    md_text = unicodedata.normalize("NFC", md_text)
    start_idx = find_anchor_pos(md_text, canonical_id)
    if start_idx == -1 and m_khoan_top:
        m = re.search(r"(?m)^\s*0*" + re.escape(m_khoan_top.group(1)) + r"\.\s+", md_text)
        if m:
            start_idx = m.start()
    if start_idx == -1:
        return None

    search_region = md_text[start_idx:]
    first_line_end = search_region.find("\n")
    min_offset = first_line_end + 1 if first_line_end >= 0 else len(search_region)
    if first_line_end >= 0 and not m_khoan_top:
        first_line = search_region[:first_line_end].strip()
        if re.fullmatch(
            r"<a\s+(?:id|name)=[\"'][^\"']+[\"']\s*(?:/>|>\s*</a>|>)",
            first_line,
            re.IGNORECASE,
        ) and search_region[min_offset:].startswith("#"):
            second_line_end = search_region.find("\n", min_offset)
            min_offset = second_line_end + 1 if second_line_end >= 0 else len(search_region)

    stop_anchor_re = (
        re.compile(r"<a\s+(?:id|name)=[\"'][^\"']+[\"']", re.IGNORECASE)
        if _ASSET_ANCHOR_PREFIX_RE.match(canonical_id)
        else re.compile(
            r"<a\s+(?:id|name)=[\"'](?!formula[-_]|hinh[-_]|bang[-_])[^\"']+[\"']",
            re.IGNORECASE,
        )
    )
    stop_patterns = [
        stop_anchor_re,
        re.compile(r"(?m)^#{1,4}\s+(?!Bảng\b|Hình\b)", re.IGNORECASE),
    ]
    if m_khoan_top:
        stop_patterns.append(
            re.compile(r"(?m)^\s*(?!0*" + re.escape(m_khoan_top.group(1)) + r"\b)[0-9]+\.\s+")
        )
    first_stop = len(search_region)
    for spat in stop_patterns:
        for sm in spat.finditer(search_region):
            if min_offset <= sm.start() < first_stop:
                first_stop = sm.start()
    return search_region[:first_stop].strip()


def dispatch_clause_slice(
    engine: LegalKnowledgeEngine, doc_id: str, md_text: str, canonical_id: str
) -> str | None:
    """Dispatch tier-aware slicing across VBPL articles/clauses and QCVN/TCVN/Annex sections."""
    if m_art := re.match(r"^dieu-([0-9]+[a-zđ]?)$", canonical_id):
        return slice_article_region(md_text, m_art.group(1))
    if m_clause := re.match(r"^dieu-([0-9]+[a-zđ]?)-khoan-([0-9]+)$", canonical_id):
        return slice_clause_in_article(md_text, m_clause.group(1), m_clause.group(2))
    if m_point := re.match(
        r"^dieu-([0-9]+[a-zđ]?)-khoan-([0-9]+)-diem-([a-zđ0-9]+)$", canonical_id
    ):
        return slice_point_in_clause(
            engine, doc_id, m_point.group(1), m_point.group(2), m_point.group(3)
        )
    if m_muc := _MUC_SLICE_ID_RE.match(canonical_id):
        return slice_section_region(md_text, canonical_id, m_muc.group(4))
    return slice_fallback_anchor(md_text, canonical_id, re.match(r"^khoan-([0-9]+)$", canonical_id))


def resolve_clause_target_v25(
    bundle_dir: Path,
    bundle_data: dict[str, Any],
    canonical_id: str,
) -> tuple[str, dict[str, Any] | None, str, str, dict[str, Any] | None]:
    """Resolve `canonical_id` against `clauses.json` (direct, reverse-asset, or multipart alias).

    Returns:
        `(effective_id, matched_node, target_md_text, source_file_rel, extra_meta_or_ambiguous)`
        When `extra_meta_or_ambiguous` contains `"ambiguous": True`, caller MUST short-circuit.
    """
    clauses: list[dict[str, Any]] = [
        c for c in bundle_data.get("clauses", []) if isinstance(c, dict)
    ]
    default_md_path: Path | None = bundle_data.get("main_md_path")
    default_rel = default_md_path.name if default_md_path else ""
    default_text = str(bundle_data.get("md_text") or "")

    cand_low = canonical_id.lower()
    matched_node = next(
        (
            c
            for c in clauses
            if canonical_id in (c.get("clause_id"), c.get("anchor"))
            or canonical_id in (c.get("aliases") or ())
        ),
        None,
    )
    if matched_node is None:
        matched_node = next(
            (
                c
                for c in clauses
                if cand_low
                in (
                    str(c.get("clause_id") or "").lower(),
                    str(c.get("anchor") or "").lower(),
                    *(str(a).lower() for a in (c.get("aliases") or ())),
                )
            ),
            None,
        )
    extra_meta: dict[str, Any] = {}
    effective_id = (
        str(matched_node.get("clause_id") or matched_node.get("anchor") or canonical_id)
        if matched_node is not None
        else canonical_id
    )

    # 1. Reverse adjacency lookup when caller passes an absorbed asset anchor (formula-*, hinh-*, bang-*)
    if matched_node is None and _ASSET_ANCHOR_PREFIX_RE.match(canonical_id):
        alt_us = canonical_id.replace("-", "_")
        alt_NoBang = canonical_id.removeprefix("bang-").replace("-", "_")
        probe_set = {canonical_id, alt_us, alt_NoBang, f"bang_{alt_NoBang}"}
        for c in clauses:
            adj = c.get("adjacency")
            if not isinstance(adj, dict):
                continue
            pool: set[str] = set()
            for k in ("formulas", "figures", "tables", "table_anchors"):
                vals = adj.get(k)
                if isinstance(vals, list):
                    pool.update(str(v).lower() for v in vals)
            if probe_set & pool:
                matched_node = c
                effective_id = str(c.get("clause_id") or c.get("anchor") or canonical_id)
                extra_meta["resolved_from_asset"] = canonical_id
                break

    # 2. Multipart bare-section alias check (e.g. muc-1-1 -> muc-p01-1-1 if unambiguous)
    if matched_node is None and re.match(r"^muc-(?!p[0-9]{2}-)(.+)$", canonical_id):
        tail = canonical_id.removeprefix("muc-")
        part_pat = re.compile(rf"^muc-p[0-9]{{2}}-{re.escape(tail)}$")
        cands = sorted(
            {
                str(c.get("clause_id") or c.get("anchor"))
                for c in clauses
                if part_pat.match(str(c.get("clause_id") or c.get("anchor") or ""))
            }
        )
        if len(cands) == 1:
            effective_id = cands[0]
            matched_node = next(
                (c for c in clauses if effective_id in (c.get("clause_id"), c.get("anchor"))),
                None,
            )
            extra_meta["resolved_from_alias"] = canonical_id
        elif len(cands) >= 2:
            return (
                canonical_id,
                None,
                "",
                "",
                {
                    "ambiguous": True,
                    "ambiguous_candidates": cands,
                    "error": (
                        f"Ambiguous clause_id '{canonical_id}' matches multiple parts: {cands}"
                    ),
                },
            )

    # 3. Load target source_file safely with CWE-22 symlink containment
    if matched_node is not None and matched_node.get("source_file"):
        src_rel = str(matched_node["source_file"]).replace("\\", "/").lstrip("/")
        if src_rel and src_rel != default_rel:
            safe_md = assert_safe_contained_path(bundle_dir / src_rel, bundle_dir)
            if safe_md.is_file():
                try:
                    txt = safe_md.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    txt = safe_md.read_text(encoding="utf-8-sig")
                return (
                    effective_id,
                    matched_node,
                    unicodedata.normalize("NFC", txt),
                    src_rel,
                    extra_meta,
                )

    return effective_id, matched_node, default_text, default_rel, extra_meta
