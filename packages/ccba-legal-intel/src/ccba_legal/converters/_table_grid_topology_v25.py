# Copyright (c) 2026 CCBA. All rights reserved.
"""Canonical 2D Table Grid Topology, Footnote Ordering & Poisoned-Symbol Healer (OKF v2.5)."""

from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image

from ccba_legal.converters._vision_tiny_preprocessor import normalize_latex_nfc, xml_plain_text
from ccba_legal.converters.technical_formulas import (
    LEGACY_INLINE_SYMBOLS_MAP,
    load_bundle_formula_overrides,
)

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

_EQ_TAG_ONLY_RE = re.compile(r"^\([0-9A-Za-zĐđ]+(?:[.\-][0-9A-Za-zĐđ]+)*\)$")
_NUMERIC_OR_ORD_ROW0_RE = re.compile(r"^(?:\(?[0-9]{1,3}\)?[.)]?|[a-zđ][.)]?)$", re.IGNORECASE)
_POISON_SIGNATURES: tuple[str, ...] = (
    r"\frac{q_{sw,1} Z_1}{R_s A_{s,1}}",
    r"\frac{s_{w,\max}}{h_0}",
    r"\frac{s_w}{h_0}",
)
DOUBLE_CMP_OPERATOR_RE = re.compile(
    r"(?:≤[ \t]*≤|≥[ \t]*≥|\\le(?:q)?\b[ \t]*\\le(?:q)?\b|\\ge(?:q)?\b[ \t]*\\ge(?:q)?\b)"
)
_CHU_THICH_NUM_RE = re.compile(
    r"^(?:\*\*)?\s*(?:CHÚ\s+THÍCH|Chú\s+thích|CHÚ\s+DẪN|Chú\s+dẫn)\s+([0-9]+)\s*[:.–-]\s*(?:\*\*)?\s*(.*)$",
    re.DOTALL,
)
_CHU_THICH_UNNUM_RE = re.compile(
    r"^(?:\*\*)?\s*(?:CHÚ\s+THÍCH|Chú\s+thích|CHÚ\s+DẪN|Chú\s+dẫn)\s*[:.–-]\s*(?:\*\*)?\s*(.*)$",
    re.DOTALL,
)


def is_poisoned_inline_formula(text: str, doc_id: str = "") -> bool:
    """Return True if `text` contains a leaked TCVN-5574 `INLINE_SYMBOLS_MAP` formula."""
    if doc_id == "tcvn_5574_2018" or not text:
        return False
    return any(sig in text for sig in _POISON_SIGNATURES)


def has_dropped_var_double_operator(text: str) -> bool:
    """Return True if `text` contains dropped-variable double comparison operators (`0,8 ≤≤ 4`)."""
    return bool(text and DOUBLE_CMP_OPERATOR_RE.search(text))


def is_section_banner_span_text(text: str, span: int, total_cols: int) -> bool:
    """Return True when a horizontal `gridSpan >= 2` cell acts as an in-table group banner."""
    if span < 2 or total_cols < 3:
        return False
    clean = re.sub(r"<[^>]+>|\*", "", text or "").strip()
    if not clean or len(clean) > 120:
        return False
    if any(ch in clean for ch in ("=", "≤", "≥", "<", ">", "$", "\\frac", "\\sqrt")):
        return False
    if span == total_cols:
        return not clean.lower().startswith(("chú thích", "ghi chú", "chú dẫn", "các ký hiệu"))
    return bool(
        re.match(
            r"^(?:[0-9IVX]+\.\s+\S|Tầng\s+(?:trên|giữa|dưới)\b|Các\s+trường\s+hợp\s+riêng\b|"
            r"Phần\s+[0-9IVXA-Z]+\b|Nhóm\s+[0-9IVXA-Z]+\b|Loại\s+[0-9IVXA-Z]+\b)",
            clean,
            re.IGNORECASE,
        )
    )


def detect_and_merge_multirow_headers_v25(
    grid: list[list[str]], max_tiers: int = 4
) -> tuple[list[list[str]], list[str]]:
    """Combine 1..4 header rows into single-row composite headers separated by ` — `."""
    if not grid:
        return [], []
    max_w = max(len(r) for r in grid)
    padded = [r + [""] * (max_w - len(r)) for r in grid]
    from ccba_legal.converters._table_headerless_guard_v25 import (
        build_synthetic_headers_v25,
        is_headerless_data_grid,
    )

    if is_headerless_data_grid(padded):
        syn_hdrs = build_synthetic_headers_v25(padded)
        return [syn_hdrs, *padded], syn_hdrs
    if len(padded) < 2:
        hdrs = [" ".join(c.split()).strip() or f"col_{i + 1}" for i, c in enumerate(padded[0])]
        return [hdrs], hdrs

    hdr_cnt = 1
    for r_i in range(1, min(max_tiers, len(padded))):
        prev_r, curr_r = padded[r_i - 1], padded[r_i]
        if any("![Sơ đồ" in c or "[Sơ đồ:" in c for c in curr_r):
            break
        c0_curr, c0_prev = curr_r[0].strip(), prev_r[0].strip()
        if _NUMERIC_OR_ORD_ROW0_RE.match(c0_curr) and c0_curr != c0_prev:
            break
        non_empty = [c.strip() for c in curr_r if c.strip()]
        if len(set(non_empty)) == 1 and len(non_empty) > 1:
            break
        # Reject pure numeric data rows (e.g. `['[3]', '[4]']` column index rows stay separate or data)
        if non_empty and all(
            re.match(r"^[+-]?\d+(?:[.,]\d+)?%?$", x.replace(" ", "")) for x in non_empty
        ):
            break
        c0_same = bool(c0_curr and c0_curr == c0_prev)
        has_sub = any(
            c > 0 and prev_r[c] and prev_r[c] == prev_r[c - 1] and curr_r[c] != curr_r[c - 1]
            for c in range(max_w)
        )
        is_unit_tier = bool(
            non_empty
            and sum(1 for x in non_empty if re.match(r"^\([^)]+\)$", x))
            >= max(1, len(non_empty) // 2)
            and r_i >= 2
        )
        if is_unit_tier:
            hdr_cnt = r_i + 1
            break
        if (r_i == 1 and (has_sub or c0_same)) or (r_i >= 2 and c0_same):
            hdr_cnt = r_i + 1
        else:
            break

    if hdr_cnt == 1:
        hdrs = [" ".join(c.split()).strip() or f"col_{i + 1}" for i, c in enumerate(padded[0])]
        return [hdrs, *padded[1:]], hdrs

    composite: list[str] = []
    for c in range(max_w):
        parts: list[str] = []
        for r_i in range(hdr_cnt):
            val = " ".join(padded[r_i][c].replace("<br>", " ").split()).strip()
            if val and val not in ("—", "-") and (not parts or parts[-1] != val):
                parts.append(val)
        composite.append(" — ".join(parts) if parts else f"col_{c + 1}")
    return [composite, *padded[hdr_cnt:]], composite


def _merge_formula_subrow_tokens(cells: list[str]) -> str:
    """Collapse deduplicated horizontal tokens of a formula sub-grid (`formula` + `(22)` / `trong đó:`)."""
    dedup: list[str] = []
    for raw in cells:
        s = raw.strip()
        if s and (not dedup or dedup[-1] != s):
            dedup.append(s)
    if not dedup:
        return ""
    if len(dedup) == 1:
        return dedup[0]
    if len(dedup) == 2 and _EQ_TAG_ONLY_RE.match(dedup[1]):
        lhs, tag = dedup[0], dedup[1]
        bare_tag = tag.strip("()")
        if tag in lhs or f"\\tag{{{bare_tag}}}" in lhs:
            return lhs
        if lhs.startswith("$") and lhs.endswith("$") and not lhs.startswith("$$"):
            return f"${lhs[1:-1].strip()} \\qquad {tag}$"
        return f"{lhs} {tag}"
    if dedup[0].lower().startswith("trong đó"):
        return f"{dedup[0]} " + "; ".join(dedup[1:])
    return "; ".join(dedup)


def _classify_same_header_group(hdr_text: str, sub_rows: list[list[str]]) -> str:
    """Classify a contiguous duplicate-header column group into `'identical'`, `'formula'`, `'cond'`, or `'keep'`."""
    non_empty_rows = [r for r in sub_rows if any(c.strip() for c in r)]
    if not non_empty_rows:
        return "identical"

    all_identical = all(
        len({c.strip() for c in r if c.strip()}) <= 1
        and (not any(c.strip() for c in r) or all(c.strip() == r[0].strip() for c in r))
        for r in non_empty_rows
    )
    if all_identical:
        return "identical"

    # Check auxiliary equation-tag column or formula + "trong đó:" sub-grid (e.g. Bảng 8, 9, 10)
    is_formula_subgrid = True
    has_eq_or_trong_do = False
    for r in non_empty_rows:
        uniq: list[str] = []
        for c in r:
            cs = c.strip()
            if cs and (not uniq or uniq[-1] != cs):
                uniq.append(cs)
        if len(uniq) <= 1:
            continue
        if _EQ_TAG_ONLY_RE.match(uniq[-1]):
            has_eq_or_trong_do = True
            continue
        if uniq[0].lower().startswith("trong đó"):
            has_eq_or_trong_do = True
            continue
        is_formula_subgrid = False
        break
    if is_formula_subgrid and has_eq_or_trong_do:
        return "formula"

    # Check condition sub-columns with >= 50% horizontal spans (e.g. Bảng 23 "Điều kiện áp dụng...")
    if "điều kiện" in hdr_text.lower():
        spanned_cnt = sum(
            1
            for r in non_empty_rows
            if len({c.strip() for c in r if c.strip()}) == 1 and all(c.strip() for c in r)
        )
        if spanned_cnt * 2 >= len(non_empty_rows):
            return "cond"
    return "keep"


def coalesce_same_leaf_header_subcolumns_v25(
    headers: list[str], data_rows: list[list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Coalesce phantom `gridCol` splits, equation-tag columns, and condition sub-grids safely."""
    if len(headers) < 2 or not data_rows:
        return headers, data_rows
    n_cols = len(headers)
    padded_rows = [r + [""] * (n_cols - len(r)) for r in data_rows]

    groups: list[tuple[int, int, str]] = []
    c = 0
    while c < n_cols:
        end = c
        while end + 1 < n_cols and headers[end + 1] == headers[c] and headers[c].strip():
            end += 1
        if end > c:
            sub_r = [[row[k] for k in range(c, end + 1)] for row in padded_rows]
            mode = _classify_same_header_group(headers[c], sub_r)
            groups.append((c, end, mode))
        else:
            groups.append((c, c, "single"))
        c = end + 1

    def _is_keep_banner(row: list[str], s_i: int, e_i: int) -> bool:
        seg = [row[k].strip() for k in range(s_i, e_i + 1)]
        if not seg[0] or len(set(seg)) != 1:
            return False
        if is_section_banner_span_text(seg[0], e_i - s_i + 1, n_cols):
            return True
        return bool(
            s_i == 1
            and re.match(r"^[IVXLCDM]+\.?$", row[0].strip())
            and all(not row[k].strip() for k in range(e_i + 1, n_cols))
        )

    def _isolate_full_banners(rows_in: list[list[str]]) -> list[list[str]]:
        if not rows_in or len(rows_in[0]) < 2:
            return rows_in
        w = len(rows_in[0])
        return [
            [f"**{r[0].strip().strip('*')}**", *[""] * (w - 1)]
            if all(c.strip() for c in r)
            and len({c.strip() for c in r}) == 1
            and is_section_banner_span_text(r[0], w, w)
            else r
            for r in rows_in
        ]

    if all(m in ("single", "keep") for _, _, m in groups):
        cleaned_rows = _isolate_full_banners([list(r) for r in padded_rows])
        for s_i, e_i, mode in groups:
            if mode == "keep":
                for row in cleaned_rows:
                    if _is_keep_banner(row, s_i, e_i):
                        row[s_i] = f"**{row[s_i].strip().strip('*')}**"
                        for k in range(s_i + 1, e_i + 1):
                            row[k] = ""
        return headers, cleaned_rows

    new_headers: list[str] = []
    new_rows: list[list[str]] = [[] for _ in padded_rows]
    for s_i, e_i, mode in groups:
        if mode in ("single", "keep"):
            for k in range(s_i, e_i + 1):
                new_headers.append(headers[k])
            for r_idx, row in enumerate(padded_rows):
                seg = [row[k] for k in range(s_i, e_i + 1)]
                if mode == "keep" and _is_keep_banner(row, s_i, e_i):
                    seg = [f"**{seg[0].strip().strip('*')}**", *[""] * (e_i - s_i)]
                new_rows[r_idx].extend(seg)
        else:
            new_headers.append(headers[s_i])
            for r_idx, row in enumerate(padded_rows):
                seg = [row[k] for k in range(s_i, e_i + 1)]
                val = (
                    next((x.strip() for x in seg if x.strip()), "")
                    if mode == "identical"
                    else _merge_formula_subrow_tokens(seg)
                )
                new_rows[r_idx].append(val)
    return new_headers, _isolate_full_banners(new_rows)


def order_and_normalize_footnotes_v25(raw_footnotes: list[str]) -> list[str]:
    """Ensure `CHÚ THÍCH 1..N` are numbered monotonically and restore displaced unnumbered Note 1."""
    cleaned: list[str] = []
    for item in raw_footnotes:
        for sub in [s.strip() for s in str(item).splitlines() if s.strip()]:
            s_norm = re.sub(r"^>\s*", "", sub).strip()
            if s_norm in ("", "_CHÚ THÍCH:_", "**CHÚ THÍCH:**"):
                continue
            if s_norm not in cleaned:
                cleaned.append(s_norm)
    if not cleaned:
        return []

    numbered_nums: set[int] = set()
    unnum_indices: list[int] = []
    for idx, fn in enumerate(cleaned):
        m_n = _CHU_THICH_NUM_RE.match(fn)
        if m_n:
            numbered_nums.add(int(m_n.group(1)))
        elif _CHU_THICH_UNNUM_RE.match(fn):
            unnum_indices.append(idx)

    # Retroactive heal for PAT-03: CHÚ THÍCH 2 exists, CHÚ THÍCH 1 missing, 1 unnumbered CHÚ THÍCH
    if 2 in numbered_nums and 1 not in numbered_nums and len(unnum_indices) == 1:
        u_idx = unnum_indices[0]
        m_u = _CHU_THICH_UNNUM_RE.match(cleaned[u_idx])
        if m_u:
            body = m_u.group(1).strip().rstrip("*").strip()
            cleaned[u_idx] = f"CHÚ THÍCH 1: {body}"
            numbered_nums.add(1)

    legends, numbered_pairs, others = [], [], []
    seen_num_body: set[tuple[int, str]] = set()
    num_bodies: set[str] = set()
    for idx, fn in enumerate(cleaned):
        if m_n := _CHU_THICH_NUM_RE.match(fn):
            num, body = int(m_n.group(1)), m_n.group(2).strip().rstrip("*").strip()
            b_key = " ".join(body.split()).lower()
            num_bodies.add(b_key)
            if (num, b_key) not in seen_num_body:
                seen_num_body.add((num, b_key))
                numbered_pairs.append((num, idx, f"CHÚ THÍCH {num}: {body}"))
        elif re.match(r"^(?:\*\*)?(?:Các\s+)?ký\s+hiệu\s+trong\b", fn, re.IGNORECASE):
            legends.append(fn.strip("*").strip())
        elif m_u := _CHU_THICH_UNNUM_RE.match(fn):
            u_body = m_u.group(1).strip().rstrip("*").strip()
            if " ".join(u_body.split()).lower() not in num_bodies:
                others.append(f"CHÚ THÍCH: {u_body}")
        else:
            others.append(fn)
    dedup_leg = [lg for lg in legends if not any(lg != o and lg in o for o in legends)]
    numbered_pairs.sort(key=lambda x: (x[0], x[1]))
    return list(dict.fromkeys([*dedup_leg, *(p[2] for p in numbered_pairs), *others]))


def harvest_markdown_post_table_footnotes_v25(bundle_dir: Path) -> dict[str, list[str]]:
    """Harvest `Các ký hiệu trong Bảng X` + `> CHÚ THÍCH...` blocks right below Markdown tables."""
    md_files = [
        p
        for p in sorted(bundle_dir.rglob("*.md"), key=lambda x: x.as_posix())
        if "sources" not in p.relative_to(bundle_dir).parts
        and "cards" not in p.relative_to(bundle_dir).parts
        and "templates" not in p.relative_to(bundle_dir).parts
        and p.name not in ("index.md", "README.md", "bang_so_sanh_thay_doi.md")
    ]
    harvested: dict[str, list[str]] = {}
    anchor_re = re.compile(r'^<a\s+id="bang-([^"]+)"')
    cap_re = re.compile(
        r"^(?:#{2,4}\s+|\*\*)?Bảng\s+([0-9A-Za-zĐđ]+(?:[.\-_][0-9A-Za-zĐđ]+)*)\b",
        re.IGNORECASE,
    )
    stop_re = re.compile(
        r"^(?:#{1,6}\s+|<a\s+id=\"(?:muc|dieu|khoan|bang|hinh|phu-luc)-|"
        r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+\S|Bảng\s+[0-9A-Za-zĐđ]|Hình\s+[0-9A-Za-zĐđ])"
    )

    for md_p in md_files:
        lines = md_p.read_text(encoding="utf-8", errors="ignore").splitlines()
        n = len(lines)
        i = 0
        pending_keys: list[str] = []
        while i < n:
            s = lines[i].strip()
            m_anc = anchor_re.match(s)
            if m_anc:
                raw_k = m_anc.group(1).replace("-", "_")
                pending_keys.append(raw_k if raw_k.startswith("bang_") else f"bang_{raw_k}")
                i += 1
                continue
            m_cap = cap_re.match(s)
            if m_cap:
                tok = m_cap.group(1).lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
                pending_keys.append(f"bang_{int(tok):02d}" if tok.isdigit() else f"bang_{tok}")
                i += 1
                continue
            if s.startswith("| ") and s.endswith(" |"):
                while i < n and lines[i].strip().startswith("|"):
                    i += 1
                notes, mode = [], ""
                while i < n:
                    cur = lines[i].strip()
                    if not cur:
                        i += 1
                        continue
                    if stop_re.match(cur):
                        break
                    if cur.startswith(">"):
                        if inner := re.sub(r"^>\s*", "", cur).strip():
                            notes.append(inner)
                        mode, i = "bq", i + 1
                        continue
                    if re.match(r"^(?:\*\*)?(?:Các\s+)?ký\s+hiệu\s+trong\s+Bảng\b", cur, re.I):
                        notes.append(cur)
                        mode, i = "leg", i + 1
                        continue
                    if re.match(r"^(?:\*\*)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN|GHI\s+CHÚ)\b", cur, re.I):
                        notes.append(cur)
                        mode, i = "ct", i + 1
                        continue
                    if mode == "leg" and not cur.startswith("<!--"):
                        notes[-1] = f"{notes[-1]} {cur}".strip()
                        i += 1
                        continue
                    if mode == "ct" and re.match(
                        r"^(?:<br\s*/?>|\([0-9a-zA-Z\*]+\)|[0-9a-zA-ZđĐ]{1,3}[\.\)]\s|\\-|-|\*|&nbsp;)",
                        cur,
                        re.I,
                    ):
                        c_it = re.sub(r"^<br\s*/?>\s*", "", cur).strip()
                        if notes and re.sub(r"[\*_:–\-\s]", "", notes[-1]).lower() in (
                            "chúthích",
                            "chúdẫn",
                            "ghichú",
                        ):
                            notes[-1] = f"CHÚ THÍCH: {c_it}"
                        else:
                            notes.append(c_it)
                        i += 1
                        continue
                    break
                if notes and pending_keys:
                    norm_notes = order_and_normalize_footnotes_v25(notes)
                    for k in set(pending_keys):
                        harvested[k] = norm_notes
                pending_keys.clear()
                continue
            if s and not s.startswith(("#", "**Bảng", "Bảng", "*(")):
                pending_keys.clear()
            i += 1
    return harvested


def _resolve_true_override_for_rid(
    rid: str,
    overrides: dict[str, tuple[str, str]],
    mtef_map: dict[str, str],
    docx_zf: zipfile.ZipFile,
    images_dir: Path,
    rel_prefix: str,
    bundle_dir: Path,
) -> str | None:
    """Resolve verified Markdown replacement for a previously `INLINE_SYMBOLS_MAP`-hijacked `rId`."""
    val_raw = (
        overrides[rid][1]
        if rid in overrides
        else (
            mtef_map[rid].splitlines()[0]
            if rid in mtef_map
            and "PLACEHOLDER" not in mtef_map[rid]
            and "DIAGRAM" not in mtef_map[rid]
            else ""
        )
    )
    if not val_raw:
        return None
    val_s = val_raw.strip()
    if val_s.startswith("TEXT:"):
        return val_s.removeprefix("TEXT:").strip()
    if val_s.startswith("DIAGRAM:"):
        media_ref = val_s.removeprefix("DIAGRAM:").strip().lstrip("/")
        zip_key = media_ref if media_ref.startswith("word/") else f"word/{media_ref}"
        if zip_key not in docx_zf.namelist():
            return None
        raw_b = docx_zf.read(zip_key)
        out_name = f"inline_{Path(zip_key).stem}_{hashlib.sha256(raw_b).hexdigest()[:8]}.png"
        dst = images_dir / out_name
        if not dst.resolve().is_relative_to(bundle_dir.resolve()):
            return None
        images_dir.mkdir(parents=True, exist_ok=True)
        if not dst.is_file():
            with Image.open(io.BytesIO(raw_b)) as im:
                im.convert("RGB").save(dst, format="PNG", optimize=True)
        return f"![Sơ đồ kỹ thuật]({rel_prefix}figures/images/{out_name})"
    return f"${normalize_latex_nfc(val_s)}$"


def heal_poisoned_inline_symbols_from_docx(
    bundle_dir: Path, docx_path: Path | None, md_targets: list[Path]
) -> int:
    """Deterministically replace leaked `INLINE_SYMBOLS_MAP` tokens in prose, captions, and catalogs."""
    if bundle_dir.name == "tcvn_5574_2018" or docx_path is None or not docx_path.is_file():
        return 0
    overrides = load_bundle_formula_overrides(bundle_dir)
    from ccba_legal.formula_harvester import harvest_docx_formula_images

    mtef_map = harvest_docx_formula_images(docx_path, skip_vision=True)
    images_dir = bundle_dir / "figures" / "images"
    healed_total = 0

    with zipfile.ZipFile(docx_path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return 0
        root = ET.fromstring(zf.read("word/document.xml"))
        para_repairs: list[tuple[str, list[tuple[str, str, str]]]] = []
        for p_el in root.iter(f"{{{_W_NS}}}p"):
            p_rids = [
                rid
                for node in p_el.iter()
                if (
                    rid := node.attrib.get(f"{{{_R_NS}}}embed") or node.attrib.get(f"{{{_R_NS}}}id")
                )
                and rid in LEGACY_INLINE_SYMBOLS_MAP
            ]
            if not p_rids:
                continue
            plain = unicodedata.normalize("NFC", xml_plain_text(p_el))
            toks = [w.lower() for w in re.findall(r"[0-9]+|[A-Za-zÀ-ỹĐđ]{2,}", plain)][:10]
            pairs: list[tuple[str, str, str]] = []
            for rid in p_rids:
                poison = f"${LEGACY_INLINE_SYMBOLS_MAP[rid]}$"
                rep_root = _resolve_true_override_for_rid(
                    rid, overrides, mtef_map, zf, images_dir, "", bundle_dir
                )
                rep_sub = _resolve_true_override_for_rid(
                    rid, overrides, mtef_map, zf, images_dir, "../", bundle_dir
                )
                if rep_root and rep_sub and rep_root != poison:
                    pairs.append((poison, rep_root, rep_sub))
            if pairs:
                para_repairs.append((" ".join(toks), pairs))

    if not para_repairs:
        return 0

    def _is_subseq(needle_s: str, hay_toks: list[str]) -> bool:
        if not needle_s:
            return True
        it = iter(hay_toks)
        return all(tok in it for tok in needle_s.split())

    def _heal_seg(seg: str, is_sub_dir: bool) -> tuple[str, int]:
        if not any(sig in seg for sig in LEGACY_INLINE_SYMBOLS_MAP.values()):
            return seg, 0
        s_cl = unicodedata.normalize("NFC", seg)
        for sig in LEGACY_INLINE_SYMBOLS_MAP.values():
            s_cl = s_cl.replace(f"${sig}$", " ").replace(sig, " ")
        s_cl = re.sub(r"[\$_{}^]|</?su[bp]>", "", s_cl)
        s_toks = [w.lower() for w in re.findall(r"[0-9]+|[A-Za-zÀ-ỹĐđ]{2,}", s_cl)]
        best_p, best_l = None, -1
        for needle_s, pairs in para_repairs:
            nl = len(needle_s.split())
            if nl >= best_l and pairs[0][0] in seg and _is_subseq(needle_s, s_toks):
                best_p, best_l = pairs, nl
        if best_p is None:
            return seg, 0
        c_s = 0
        for poison, rep_r, rep_s in best_p:
            if poison in seg:
                seg = seg.replace(poison, rep_s if is_sub_dir else rep_r, 1)
                c_s += 1
        return seg, c_s

    def _apply_line_repairs(text: str, is_sub_dir: bool) -> tuple[str, int]:
        cnt, out_lines = 0, []
        for ln in text.splitlines():
            if (
                ln.startswith("| ")
                and ln.endswith(" |")
                and any(sig in ln for sig in LEGACY_INLINE_SYMBOLS_MAP.values())
            ):
                cells = [_heal_seg(c, is_sub_dir) for c in ln[2:-2].split(" | ")]
                ln = "| " + " | ".join(c[0] for c in cells) + " |"
                cnt += sum(c[1] for c in cells)
            else:
                ln, c_l = _heal_seg(ln, is_sub_dir)
                cnt += c_l
            out_lines.append(ln)
        return "\n".join(out_lines) + ("\n" if text.endswith("\n") else ""), cnt

    for md_p in [*md_targets, bundle_dir / "tables" / "README.md"]:
        if not md_p.is_file():
            continue
        is_sub = len(md_p.relative_to(bundle_dir).parts) > 1
        orig = md_p.read_text(encoding="utf-8")
        patched, c = _apply_line_repairs(orig, is_sub)
        if c and patched != orig:
            md_p.write_text(patched, encoding="utf-8")
            healed_total += c

    def _heal_json(node: object) -> tuple[object, int]:
        if isinstance(node, str):
            return _apply_line_repairs(node, False)
        if isinstance(node, list):
            pairs_l = [_heal_json(it) for it in node]
            return [p[0] for p in pairs_l], sum(p[1] for p in pairs_l)
        if isinstance(node, dict):
            pairs_d = {k: _heal_json(v) for k, v in node.items()}
            return {k: p[0] for k, p in pairs_d.items()}, sum(p[1] for p in pairs_d.values())
        return node, 0

    j_files = [
        *(
            sorted((bundle_dir / "tables" / "json").glob("*.json"))
            if (bundle_dir / "tables" / "json").is_dir()
            else []
        ),
        bundle_dir / "tables" / "tables_catalog.json",
    ]
    for jf in j_files:
        if not jf.is_file():
            continue
        try:
            patched_obj, cj = _heal_json(json.loads(jf.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
        if cj:
            jf.write_text(
                json.dumps(patched_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            healed_total += cj
    return healed_total


from ccba_legal.converters._vbpl_openxml_helpers import (  # noqa: E402
    clamp_overspanned_table_width_v25 as clamp_overspanned_table_width_v25,
)


def map_xml_cols_to_csv_cols_v25(headers_md: list[str], csv_hdrs: list[str]) -> dict[int, int]:
    """Map raw XML column indices `0..n_cols-1` onto existing CSV column indices (Pass-1 & Pass-2 safe)."""
    from ccba_legal.converters._vision_tiny_preprocessor import markdown_cell_to_csv_cell

    if not csv_hdrs:
        return {}
    if len(csv_hdrs) == len(headers_md):
        return {ci: ci for ci in range(len(headers_md))}
    norm_csv = [" ".join(h.split()).strip() for h in csv_hdrs]
    mapping: dict[int, int] = {}
    cursor = 0
    for ci, h_md in enumerate(headers_md):
        target = " ".join(markdown_cell_to_csv_cell(h_md).split()).strip()
        found = next(
            (k for k in range(cursor, len(norm_csv)) if norm_csv[k] == target),
            next((k for k, c in enumerate(norm_csv) if c == target), -1),
        )
        if found != -1:
            mapping[ci] = cursor = found
    return mapping


def resolve_coalesced_csv_cell_fallback_v25(
    *,
    ci: int,
    tc: ET.Element,
    row_items: list[tuple[ET.Element, int, bool]],
    headers_md: list[str],
    csv_rows: list[list[str]],
    data_cursor: int,
    xml_to_csv_col: dict[int, int],
    doc_id: str,
) -> str:
    """Resolve clean fallback LaTeX cell from either uncoalesced (Pass 1) or coalesced (Pass 2) CSV."""
    if data_cursor >= len(csv_rows) or ci not in xml_to_csv_col:
        return ""
    csv_c = xml_to_csv_col[ci]
    if csv_c >= len(csv_rows[data_cursor]):
        return ""
    raw_fb = csv_rows[data_cursor][csv_c].strip()
    if (
        not raw_fb
        or is_poisoned_inline_formula(raw_fb, doc_id)
        or has_dropped_var_double_operator(raw_fb)
    ):
        return ""
    norm_fb = re.sub(r"<[^>]+>|\s+", " ", raw_fb).strip().lower()
    norm_hdr = re.sub(r"<[^>]+>|\s+", " ", headers_md[ci]).strip().lower()
    if norm_fb == norm_hdr:
        return ""

    # When reading from an already-coalesced Pass-2 CSV, unpack sub-tokens cleanly
    if csv_rows and len(csv_rows[0]) < len(headers_md):
        s_i = ci
        while s_i > 0 and headers_md[s_i - 1] == headers_md[ci]:
            s_i -= 1
        e_i = ci
        while e_i + 1 < len(headers_md) and headers_md[e_i + 1] == headers_md[ci]:
            e_i += 1
        if e_i > s_i:
            if raw_fb.lower().startswith("trong đó:"):
                body = raw_fb[len("trong đó:") :].strip()
                parts = [
                    p.strip()
                    for p in re.split(r";\s+(?=(?:[^$]*\$[^$]*\$)*[^$]*$)", body)
                    if p.strip()
                ]
                distinct_formula_tcs: list[ET.Element] = []
                for k in range(s_i, min(e_i + 1, len(row_items))):
                    tk = row_items[k][0]
                    if tk not in distinct_formula_tcs and not xml_plain_text(tk).lower().startswith(
                        "trong đó"
                    ):
                        distinct_formula_tcs.append(tk)
                if tc in distinct_formula_tcs and parts:
                    idx = distinct_formula_tcs.index(tc)
                    return parts[idx] if idx < len(parts) else parts[-1]
            if "điều kiện" in headers_md[ci].lower() and e_i - s_i == 1 and "; " in raw_fb:
                c_parts = [
                    p.strip()
                    for p in re.split(r";\s+(?=(?:[^$]*\$[^$]*\$)*[^$]*$)", raw_fb)
                    if p.strip()
                ]
                if (
                    len(c_parts) >= 2
                    and s_i < len(row_items)
                    and e_i < len(row_items)
                    and row_items[s_i][0] is not row_items[e_i][0]
                ):
                    return "; ".join(c_parts[:-1]) if ci == s_i else c_parts[-1]
            has_sep_tag = any(
                k != ci
                and k < len(row_items)
                and row_items[k][0] is not tc
                and _EQ_TAG_ONLY_RE.match(xml_plain_text(row_items[k][0]).strip())
                for k in range(s_i, e_i + 1)
            )
            if has_sep_tag:
                raw_fb = re.sub(r"\s*\\qquad\s*\([^)]+\)(?=\$\s*$)", "", raw_fb).strip()
    return raw_fb


def coalesce_markdown_duplicate_header_tables_v25(text: str) -> tuple[str, int]:
    """Coalesce duplicate leaf-header columns in GFM Markdown pipe tables idempotently."""
    lines, out, coalesced_tables, i = text.splitlines(), [], 0, 0
    sep_re = re.compile(r"^:?-{3,}:?$")
    num_re = re.compile(r"^[0-9\.,\-\+\s%±\/÷]+$")
    while i < len(lines):
        ln = lines[i]
        if (
            ln.startswith("| ")
            and ln.endswith(" |")
            and i + 1 < len(lines)
            and lines[i + 1].startswith("| ")
        ):
            seps = [c.strip() for c in lines[i + 1][2:-2].split(" | ")]
            if len(seps) >= 2 and all(sep_re.match(c) for c in seps):
                hdrs = [c.strip() for c in ln[2:-2].split(" | ")]
                j, raw_data, ok = i + 2, [], len(hdrs) == len(seps)
                while j < len(lines) and lines[j].startswith("| ") and lines[j].endswith(" |"):
                    rc = [c.strip() for c in lines[j][2:-2].split(" | ")]
                    ok = ok and (len(rc) == len(hdrs))
                    raw_data.append(rc)
                    j += 1
                if (
                    ok
                    and raw_data
                    and any(hdrs[k] and hdrs[k] == hdrs[k + 1] for k in range(len(hdrs) - 1))
                ):
                    new_h, new_d = coalesce_same_leaf_header_subcolumns_v25(hdrs, raw_data)
                    if new_h != hdrs or new_d != raw_data:
                        coalesced_tables += 1
                        aligns = [
                            ":---:"
                            if (vs := [r[ci] for r in new_d if ci < len(r) and r[ci].strip()])
                            and all(num_re.match(v.replace("<br>", " ")) for v in vs)
                            else ":---"
                            for ci in range(len(new_h))
                        ]
                        out.extend(
                            [
                                "| " + " | ".join(new_h) + " |",
                                "| " + " | ".join(aligns) + " |",
                                *("| " + " | ".join(r) + " |" for r in new_d),
                            ]
                        )
                        i = j
                        continue
        out.append(ln)
        i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), coalesced_tables
