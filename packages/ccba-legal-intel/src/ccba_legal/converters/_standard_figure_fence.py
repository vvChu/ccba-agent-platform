# Copyright (c) 2026 CCBA. All rights reserved.
"""Figure catalog enrichment, vertical-stack PNG repair, and 5-Point Hard Fence on Markdown."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any

import yaml

from ccba_legal._figure_zone_helpers import (
    FIGURE_LEGEND_SCAN_WINDOW,
    _body_el_rids,
    _body_el_text,
    _is_blocking_tbl,
    _norm_subcap_label,
    assert_safe_bundle_target,
    collect_contiguous_figure_zone,
    render_figure_zone_png,
)
from ccba_legal.converters.standard.handlers.heading_handler import format_callout_columns

_PLAIN_LEGEND_HDR_RE = re.compile(
    r"^(?:\*\*|_)?(?:CHÚ\s+DẪN|CHÚ\s+THÍCH)\b",
    re.IGNORECASE,
)
_ANNEX_WIDE_NOTE_RE = re.compile(
    r"^(?:\*\*|_)?CHÚ\s+THÍCH[^:]*:(?:\*\*|_)?\s*(?:Phụ\s+lục\s+này|Tiêu\s+chuẩn\s+này|"
    r"Các\s+hình\s+trong\s+Phụ\s+lục\s+này)",
    re.IGNORECASE,
)
_PRE_FIG_HARD_STOP_RE = re.compile(
    r"^(?:#{1,6}\s+|>|<a\s+id=|\|[^\n]+\||"
    r"(?:Bảng|BẢNG|Hình|HÌNH|PHỤ\s+LỤC|CHƯƠNG|ĐIỀU)\s+[0-9A-Za-zĐđ]|"
    r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+\S|[0-9]{1,2}\.\s+\S|\([0-9]+\)\s+[A-ZÀ-ỸĐ])",
)
_PRE_FIG_PROVISION_RE = re.compile(
    r"\b(?:phạm\s+vi(?:\s+áp\s+dụng)?\s+của|phạm\s+vi\s+áp\s+dụng|quy\s+định\s+chung|"
    r"tài\s+liệu\s+viện\s+dẫn|thuật\s+ngữ\s+và\s+định\s+nghĩa|phải\s+được|cần\s+được|"
    r"không\s+được\s+phép|được\s+xác\s+định\s+theo|theo\s+công\s+thức)\b",
    re.IGNORECASE,
)


def _is_relocatable_legend_block(
    block_s: str,
    docx_callouts: dict[str, str] | None = None,
) -> bool:
    """Return True only if every line in an intermediate block is a legend callout or GFM table row."""
    lines = [ln.strip() for ln in block_s.splitlines() if ln.strip()]
    if not lines:
        return False
    dc = docx_callouts or {}
    norm_whole = " ".join(block_s.split()).lower()
    if norm_whole in dc or norm_whole.lstrip("- ").strip() in dc:
        return True
    for ln in lines:
        norm_ln = " ".join(ln.split()).lower()
        if norm_ln in dc or norm_ln.lstrip("- ").strip() in dc:
            continue
        if ln.startswith("|") and ln.endswith("|"):
            continue
        if _PLAIN_LEGEND_HDR_RE.match(ln) and not _ANNEX_WIDE_NOTE_RE.match(ln):
            continue
        max_ln = 380 if ln.startswith("- ") else 220
        if (
            ln.startswith(">")
            or len(ln) > max_ln
            or ln.endswith(":")
            or _PRE_FIG_PROVISION_RE.search(ln)
        ):
            return False
        if re.match(r"^[0-9]{1,2}\.\s+\S", ln):
            return False
        if re.match(r"^[0-9]{1,2}\s+[A-ZÀ-ỸĐa-zà-ỹđ]", ln):
            if len(ln) > 80 or ln.endswith((".", ";")) or len(ln.split()) > 9:
                return False
            continue
        if not re.match(
            r"^(?:[0-9A-Za-z\.'\-]+(?<!\.)\s*[-–—:\)]|(?:&nbsp;|\s)*\\?[\-–—•]\s+|"
            r"(?:[A-ZĐ][0-9]?|\$[A-Za-z0-9_,\{\}\\]+\$)\s+[A-ZÀ-ỸĐa-zà-ỹđ0-9\(])",
            ln,
        ):
            return False
    return True


def _body_el_raw_with_tabs(el: Any) -> str:
    """Extract paragraph text keeping `<w:tab/>` and original multi-space column runs."""
    out: list[str] = []

    def _w(node: Any) -> None:
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag == "Fallback":
            return
        if tag == "t" and node.text:
            out.append(node.text.replace("\xa0", " "))
        elif tag == "tab":
            out.append("\t")
        elif tag == "br":
            out.append(" ")
        for ch in node:
            _w(ch)

    _w(el)
    return _norm_subcap_label("".join(out).strip())


def _norm_subcap_cmp(s: str) -> str:
    """Normalize a sub-caption line for exact per-figure equality matching."""
    folded = _norm_subcap_label(" ".join(s.split()).strip())
    folded = re.sub(r"^(\(?[a-zA-ZđĐ]\)?)\s*\\?-\s*", r"\1 ", folded)
    folded = re.sub(r"[\.;:]\s*$", "", folded)
    return " ".join(folded.split()).lower()


def enrich_figures_catalog_and_get_rids(
    bundle_dir: Path,
    doc: Any | None,
    docx_zf: zipfile.ZipFile | None,
    per_fig_subcaps_out: dict[str, set[str]] | None = None,
    per_fig_docx_callouts_out: dict[str, dict[str, str]] | None = None,
) -> set[str]:
    """Populate `source_rids`/`source_media`, rebuild vertical-stack PNGs, and return figure rIds."""
    cat_path = bundle_dir / "figures" / "figures_catalog.yaml"
    fig_rids: set[str] = set()
    if not cat_path.is_file():
        return fig_rids

    cat_data = yaml.safe_load(cat_path.read_text(encoding="utf-8")) or {}
    figures = cat_data.get("figures") if isinstance(cat_data, dict) else None
    if not isinstance(figures, list):
        return fig_rids

    for entry in figures:
        if isinstance(entry, dict):
            for r in entry.get("source_rids") or []:
                fig_rids.add(str(r))

    if doc is None or docx_zf is None:
        return fig_rids

    rels = doc.part.rels
    media_to_rids: dict[str, list[str]] = {}
    for r_k, r_obj in rels.items():
        tgt = str(r_obj.target_ref).lstrip("/")
        full_m = tgt if tgt.startswith("word/") else f"word/{tgt}"
        media_to_rids.setdefault(full_m, []).append(r_k)

    body = list(doc.element.body.iterchildren())
    changed = False
    for entry in figures:
        if not isinstance(entry, dict):
            continue
        tag = str(entry.get("tag") or "").strip()
        if not tag:
            continue
        anchor = str(entry.get("anchor") or "").strip()
        img_rel = str(entry.get("image_relpath") or "")
        disk_img: Path | None = None
        if img_rel and not Path(img_rel).is_absolute():
            cand_img = bundle_dir / img_rel
            try:
                assert_safe_bundle_target(cand_img, bundle_dir)
                disk_img = cand_img
            except ValueError:
                disk_img = None

        cap_pat = re.compile(
            rf"^(?:Hình|HÌNH)\s+{re.escape(tag)}\s*(?:[\-–—:]|\.\s+[A-ZÀ-ỸĐ])",
            re.IGNORECASE,
        )
        matched_media: list[str] = []
        matched_rids: list[str] = []

        for idx, el in enumerate(body):
            if not el.tag.endswith("p"):
                continue
            txt = _body_el_text(el)
            if not cap_pat.match(txt) or re.search(r"\((?:kết\s+thúc|tiếp\s+theo)\)", txt, re.I):
                continue
            zone_items, _lead = collect_contiguous_figure_zone(
                body, idx, rels, docx_zf, fig_tag=tag
            )
            if not zone_items:
                break
            for rid, full_m, _sub_cap in zone_items:
                if full_m not in matched_media:
                    matched_media.append(full_m)
                for r_cand in [str(rid), *media_to_rids.get(full_m, [])]:
                    r_str = str(r_cand)
                    if r_str and r_str not in matched_rids:
                        matched_rids.append(r_str)
            if per_fig_subcaps_out is not None and anchor and len(zone_items) >= 2:
                caps: set[str] = set()
                split_re = re.compile(r"(?=(?:^|\s)(?:\([a-zA-ZđĐ]\)|[a-zA-ZđĐ]\))\s+\S)")
                for _, _, sc in zone_items:
                    if not sc:
                        continue
                    caps.add(_norm_subcap_cmp(sc))
                    parts_sc = [p.strip() for p in split_re.split(sc) if p and p.strip()]
                    if len(parts_sc) >= 2:
                        caps.update(_norm_subcap_cmp(p) for p in parts_sc)
                if caps:
                    per_fig_subcaps_out[anchor] = caps
            if per_fig_docx_callouts_out is not None and anchor:
                last_img_b = next(
                    (
                        u
                        for u in range(idx - 1, max(-1, idx - FIGURE_LEGEND_SCAN_WINDOW), -1)
                        if _body_el_rids(body[u])
                        and not (body[u].tag.endswith("tbl") and _is_blocking_tbl(body, u))
                    ),
                    None,
                )
                if last_img_b is not None:
                    fig_c_set = (per_fig_subcaps_out or {}).get(anchor, set())
                    cmap: dict[str, str] = {}
                    for u in range(last_img_b + 1, idx):
                        if not body[u].tag.endswith("p") or _body_el_rids(body[u]):
                            continue
                        raw_u = _body_el_raw_with_tabs(body[u])
                        norm_u = " ".join(raw_u.split()).lower()
                        if not norm_u or _norm_subcap_cmp(raw_u) in fig_c_set:
                            continue
                        if _PLAIN_LEGEND_HDR_RE.match(raw_u):
                            cmap[norm_u] = (
                                "**CHÚ DẪN:**"
                                if re.match(r"^CHÚ\s+DẪN\s*:?\s*$", raw_u, re.I)
                                else " ".join(raw_u.split())
                            )
                        elif re.match(r"^[0-9]{1,2}(?:\.[0-9]+)*\s+\S", raw_u):
                            fmt_u = format_callout_columns(raw_u)
                            cmap[norm_u] = fmt_u
                            cmap.setdefault(norm_u.rstrip(".;"), fmt_u)
                        else:
                            clean_u = " ".join(raw_u.split())
                            cmap[norm_u] = clean_u
                            cmap.setdefault(norm_u.rstrip(".;"), clean_u)
                    if cmap:
                        per_fig_docx_callouts_out[anchor] = cmap
            if disk_img is not None:
                if render_figure_zone_png(zone_items, docx_zf, disk_img, allowed_root=bundle_dir):
                    if entry.get("has_image") is not True:
                        entry["has_image"] = True
                        changed = True
            break

        if matched_media and entry.get("source_media") != sorted(set(matched_media)):
            entry["source_media"] = sorted(set(matched_media))
            changed = True
        if matched_rids and entry.get("source_rids") != sorted(set(matched_rids)):
            entry["source_rids"] = sorted(set(matched_rids))
            changed = True
        fig_rids.update(matched_rids)

    if changed:
        cat_path.write_text(
            yaml.safe_dump(cat_data, allow_unicode=True, sort_keys=False, indent=2),
            encoding="utf-8",
        )
    final_rids: set[str] = set()
    for entry in figures:
        if isinstance(entry, dict):
            for r in entry.get("source_rids") or []:
                final_rids.add(str(r))
    return final_rids


def _is_painted_subcap_para(para: str, fig_caps: set[str]) -> bool:
    """Return True if `para` exclusively repeats sub-captions already painted inside the figure."""
    if not fig_caps:
        return False
    s = para.strip()
    if not s or len(s) > 220:
        return False
    if _norm_subcap_cmp(s) in fig_caps:
        return True
    parts = [
        p.strip()
        for p in re.split(r"(?=(?:^|\s{2,})(?:\([a-zA-ZđĐ]\)|[a-zA-ZđĐ]\))\s+\S)", s)
        if p and p.strip()
    ]
    return len(parts) >= 2 and all(_norm_subcap_cmp(p) in fig_caps for p in parts)


_SYN_ANNEX_TBL_RE = re.compile(
    r"^(?:<a\s+id=\"bang-(bang-phu-luc-[a-z0-9\-]+)\">\s*</a>\s*\n+)?###\s+Bảng\s+Phụ\s+lục\b[^\n]*$",
    re.IGNORECASE,
)
_BARE_BANG_ANCHOR_RE = re.compile(r"^<a\s+id=\"bang-(bang-phu-luc-[a-z0-9\-]+)\">\s*</a>$")
_FAKE_CALLOUT_HDG_RE = re.compile(
    r"^(?:<a\s+id=\"((?:phu-luc-[a-z0-9]+-)?muc-[0-9]+(?:-[0-9]+)?)\">\s*</a>\s*\n+)?"
    r"#{2,3}\s+([0-9]{1,2}(?:\.[0-9]+)?\s+[^\n]+)$"
)
_BARE_MUC_ANCHOR_RE = re.compile(
    r"^<a\s+id=\"((?:phu-luc-[a-z0-9]+-)?muc-[0-9]+(?:-[0-9]+)?)\">\s*</a>$"
)
_STANDALONE_CHUDAN_RE = re.compile(r"^(?:\*\*|_)?CHÚ\s+DẪN\s*:?(?:\*\*|_)?$", re.IGNORECASE)


def _gfm_table_to_bullets(tbl_s: str) -> str:
    """Convert a GFM legend table block into `- cell1; cell2` bullets."""
    items: list[str] = []
    for ln in tbl_s.splitlines():
        s = ln.strip()
        if not (s.startswith("|") and s.endswith("|")) or re.match(
            r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$", s
        ):
            continue
        cells = [c.strip() for c in s.strip("|").split("|") if c.strip()]
        if cells:
            items.append("- " + "; ".join(cells))
    return "\n".join(items)


def _unwrap_pre_figure_synthetic_blocks(
    blocks: list[str],
    docx_callouts: dict[str, str],
    pruned_table_slugs: set[str] | None,
) -> bool:
    """Demote fake `### Bảng Phụ lục` legend/subcap tables and fake `## <num>` legend headings."""
    changed = False
    # A. Unwrap synthetic `### Bảng Phụ lục ...` sub-caption ghost tables and `CHÚ DẪN` legend tables
    idx_b = max(0, len(blocks) - FIGURE_LEGEND_SCAN_WINDOW)
    while idx_b < len(blocks) - 1:
        bk_s = blocks[idx_b].strip()
        m_syn = _SYN_ANNEX_TBL_RE.match(bk_s)
        nxt_s = blocks[idx_b + 1].strip()
        is_gfm = nxt_s.startswith("|") and "\n|" in nxt_s
        if not (m_syn and is_gfm):
            idx_b += 1
            continue
        raw_id = m_syn.group(1) or ""
        has_prev_anc = False
        if not raw_id and idx_b > 0:
            m_anc = _BARE_BANG_ANCHOR_RE.match(blocks[idx_b - 1].strip())
            if m_anc:
                raw_id = m_anc.group(1)
                has_prev_anc = True
        prev_content_idx = idx_b - (2 if has_prev_anc else 1)
        prev_content = blocks[prev_content_idx].strip() if prev_content_idx >= 0 else ""
        non_sep = [
            ln
            for ln in nxt_s.splitlines()
            if not re.match(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$", ln.strip())
        ]
        cells = [c.strip() for ln in non_sep for c in ln.strip().strip("|").split("|") if c.strip()]
        is_ghost_subcap = (
            1 <= len(non_sep) <= 3
            and bool(cells)
            and all(len(c) < 180 and _GHOST_SUBCAP_CELL_RE.match(c) for c in cells)
        )
        if _STANDALONE_CHUDAN_RE.match(prev_content):
            bullets = _gfm_table_to_bullets(nxt_s)
            if bullets:
                blocks[prev_content_idx] = "**CHÚ DẪN:**"
                blocks[idx_b + 1] = bullets
                del blocks[idx_b - (1 if has_prev_anc else 0) : idx_b + 1]
                if raw_id and pruned_table_slugs is not None:
                    pruned_table_slugs.add(raw_id.replace("-", "_"))
                changed = True
                idx_b = max(0, prev_content_idx)
                continue
        elif is_ghost_subcap:
            del blocks[idx_b - (1 if has_prev_anc else 0) : idx_b + 2]
            if raw_id and pruned_table_slugs is not None:
                pruned_table_slugs.add(raw_id.replace("-", "_"))
            changed = True
            idx_b = max(0, idx_b - 1)
            continue
        idx_b += 1

    # B. Demote fake `## 1 ...` / `### 1.1 ...` callout headings under `**CHÚ DẪN:**` or in `docx_callouts`
    tail_lo = max(0, len(blocks) - FIGURE_LEGEND_SCAN_WINDOW)
    cd_pos = next(
        (
            p
            for p in range(len(blocks) - 1, tail_lo - 1, -1)
            if _STANDALONE_CHUDAN_RE.match(blocks[p].strip())
        ),
        None,
    )
    scan_lo = cd_pos + 1 if cd_pos is not None else max(0, len(blocks) - FIGURE_LEGEND_SCAN_WINDOW)
    k = len(blocks) - 1
    while k >= scan_lo:
        bk_s = blocks[k].strip()
        if _BARE_MUC_ANCHOR_RE.match(bk_s):
            k -= 1
            continue
        m_fh = _FAKE_CALLOUT_HDG_RE.match(bk_s)
        if not m_fh:
            if cd_pos is not None and _is_relocatable_legend_block(bk_s, docx_callouts):
                k -= 1
                continue
            break
        h_body = m_fh.group(2).strip()
        norm_h = " ".join(h_body.split()).lower()
        in_docx = norm_h in docx_callouts
        allow_fallback = (
            cd_pos is not None
            and not _PRE_FIG_PROVISION_RE.search(h_body)
            and not h_body.endswith(".")
        )
        if not (in_docx or allow_fallback):
            break
        blocks[k] = docx_callouts[norm_h] if in_docx else format_callout_columns(h_body)
        if (
            m_fh.group(1) is None
            and k > scan_lo
            and _BARE_MUC_ANCHOR_RE.match(blocks[k - 1].strip())
        ):
            del blocks[k - 1]
            k -= 1
        changed = True
        k -= 1
    if (
        cd_pos is not None
        and cd_pos < len(blocks)
        and _STANDALONE_CHUDAN_RE.match(blocks[cd_pos].strip())
    ):
        if blocks[cd_pos].strip() != "**CHÚ DẪN:**":
            blocks[cd_pos] = "**CHÚ DẪN:**"
            changed = True
    return changed


def _relocate_plain_legends_and_strip_pre_subcaps(
    text: str,
    per_fig_subcaps: dict[str, set[str]],
    per_fig_docx_callouts: dict[str, dict[str, str]] | None = None,
    pruned_table_slugs_out: set[str] | None = None,
) -> tuple[str, int]:
    """Relocate plain-text `CHÚ DẪN`/`CHÚ THÍCH` below `![Hình]` and strip duplicate painted sub-captions."""
    fixes = 0
    fig_blk_re = re.compile(
        r"(<a\s+id=\"(hinh-[^\"]+)\">\s*</a>\s*\n+<p\s+align=\"center\">\s*\n+!\[Hình[^\]]*\]\([^)]+\)\s*\n+</p>\s*\n+)"
        r"((?:(?!(?:<p\s+align=\"center\"><strong>Hình\s+|#{1,6}\s+|<a\s+id=))[\s\S]){0,1200}?)"
        r"(<p\s+align=\"center\"><strong>Hình\s+[^\n]+</strong></p>)",
    )
    pos = 0
    out_chunks: list[str] = []
    for m in fig_blk_re.finditer(text):
        prefix = text[pos : m.start()]
        img_blk, anchor, existing_mid, cap_blk = (
            m.group(1),
            m.group(2),
            m.group(3) or "",
            m.group(4),
        )
        fig_caps = per_fig_subcaps.get(anchor, set())
        docx_callouts = (per_fig_docx_callouts or {}).get(anchor, {})

        # Split prefix into blank-line-separated blocks and inspect the tail right above `<a id="hinh-...">`
        raw_blocks = re.split(r"\n{2,}", prefix.rstrip("\n"))
        lead_nl = "\n" * (len(prefix) - len(prefix.lstrip("\n"))) if not raw_blocks[0] else ""
        blocks = [b for b in raw_blocks if b.strip()]

        relocated: list[str] = []
        changed_here = _unwrap_pre_figure_synthetic_blocks(
            blocks, docx_callouts, pruned_table_slugs_out
        )
        for _pass in range(2):
            # Pass A: strip trailing painted sub-caption paragraphs or stray `.` backtick noise
            while blocks:
                tail = blocks[-1].strip()
                if tail in ("`.", "`.`"):
                    blocks.pop()
                    changed_here = True
                    continue
                if _is_painted_subcap_para(tail, fig_caps):
                    blocks.pop()
                    changed_here = True
                    continue
                break

            # Pass B: detect nearest contiguous plain-text `CHÚ DẪN:` / `CHÚ THÍCH:` legend block right above figure
            hdr_idx: int | None = None
            scan_start = max(0, len(blocks) - FIGURE_LEGEND_SCAN_WINDOW)
            for k in range(len(blocks) - 1, scan_start - 1, -1):
                bk = blocks[k].strip()
                is_bullet_list = all(
                    s.strip().startswith("- ") for s in bk.splitlines() if s.strip()
                )
                if (
                    _PRE_FIG_HARD_STOP_RE.match(bk)
                    or (len(bk) > 260 and not is_bullet_list)
                    or "$$" in bk
                    or '<p align="center"><strong>' in bk
                    or bk.endswith(":")
                ):
                    if not _PLAIN_LEGEND_HDR_RE.match(bk):
                        break
                if _PLAIN_LEGEND_HDR_RE.match(bk):
                    if _ANNEX_WIDE_NOTE_RE.match(bk):
                        break
                    hdr_idx = k
                    if (
                        k > 0
                        and _PLAIN_LEGEND_HDR_RE.match(blocks[k - 1].strip())
                        and not _ANNEX_WIDE_NOTE_RE.match(blocks[k - 1].strip())
                        and len(blocks[k - 1].strip()) <= 260
                    ):
                        hdr_idx = k - 1
                    break
                if not _is_relocatable_legend_block(bk, docx_callouts):
                    break
            if hdr_idx is None and docx_callouts and blocks:
                d_idx = len(blocks)
                while d_idx > max(0, len(blocks) - 6):
                    cand_b = " ".join(blocks[d_idx - 1].strip().split()).lower()
                    if cand_b in docx_callouts or cand_b.lstrip("- ").strip() in docx_callouts:
                        d_idx -= 1
                    else:
                        break
                if d_idx < len(blocks) and any(
                    blocks[x].lstrip().startswith("- ") for x in range(d_idx, len(blocks))
                ):
                    hdr_idx = d_idx
            if hdr_idx is not None:
                cand_slice = [b.strip() for b in blocks[hdr_idx:] if b.strip() not in ("`.", "`.`")]
                if not any('<p align="center"><strong>' in c for c in cand_slice):
                    relocated = cand_slice + relocated
                    del blocks[hdr_idx:]
                    changed_here = True

        if changed_here:
            fixes += 1
            rebuilt_prefix = (lead_nl + "\n\n".join(blocks) + "\n\n\n") if blocks else lead_nl
            reloc_md = (
                "\n\n".join(p for p in relocated if not _is_painted_subcap_para(p, fig_caps))
                + "\n\n"
                if relocated
                else ""
            )
            mid_clean = existing_mid.strip()
            combined_mid = (
                f"{reloc_md}{mid_clean}\n\n"
                if (reloc_md and mid_clean)
                else (reloc_md or existing_mid)
            )
            out_chunks.append(f"{rebuilt_prefix}{img_blk}{combined_mid}{cap_blk}")
        else:
            out_chunks.append(f"{prefix}{m.group(0)}")
        pos = m.end()

    out_chunks.append(text[pos:])
    return "".join(out_chunks), fixes


def apply_figure_hard_fence_on_markdown(
    text: str,
    fig_rids: set[str],
    fig_media_stems: set[str] | None = None,
    per_fig_subcaps: dict[str, set[str]] | None = None,
    per_fig_docx_callouts: dict[str, dict[str, str]] | None = None,
    pruned_table_slugs_out: set[str] | None = None,
) -> tuple[str, int]:
    """Remove `figure_rids` / `fig_media_stems` collisions and enforce 5-Point Figure Hard Fence."""
    fixes = 0

    # 1. Line-anchored, paragraph-bounded figure_rids formula collision strip (cannot bridge clauses!)
    if fig_rids:

        def _strip_collision(m: re.Match[str]) -> str:
            nonlocal fixes
            if f"rId{m.group(2)}" in fig_rids:
                fixes += 1
                return ""
            return m.group(0)

        text = re.sub(
            r"^\$\$(?:(?!\$\$|\n[ \t]*\n|\n(?:#{1,6}\s|<a\s|<!--|\||>\s|"
            r"(?:Điều|ĐIỀU|Bảng|BẢNG|Hình|HÌNH|PHỤ\s+LỤC|CHƯƠNG)\s+[0-9A-Za-zĐđ]|"
            r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+))[\s\S]){1,1800}?\$\$\s*\n"
            r"<!--\s*formula_id:\s*\"([^\"]*_RID(\d+))\"\s*-->[ \t]*\n*",
            _strip_collision,
            text,
            flags=re.MULTILINE,
        )

    # 1b. Strip duplicate standalone `diagram_<stem>.*` blocks already stitched into `hinh_<slug>.png`
    if fig_media_stems:

        def _strip_dup_diagram(m: re.Match[str]) -> str:
            nonlocal fixes
            if m.group(1) in fig_media_stems:
                fixes += 1
                return ""
            return m.group(0)

        text = re.sub(
            r"(?:<p\s+align=\"center\">\s*\n+)?!\[Sơ\s+đồ\s+kỹ\s+thuật\]\([^)]*diagram_([A-Za-z0-9_]+)\.[A-Za-z0-9]+\)"
            r"(?:\s*\n+</p>)?[ \t]*\n*",
            _strip_dup_diagram,
            text,
        )

    # 2. Relocate non-blockquote `**CHÚ THÍCH:** / **CHÚ DẪN:** + 1 GFM table` below `![Hình ...]`
    fig_legend_pat = re.compile(
        r"(?:^|\n)(\*\*(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)\s*:?\*\*[ \t]*\n+"
        r"((?:\|[^\n]+\|\n)+))\n*"
        r"(<a\s+id=\"hinh-[^\"]+\">\s*</a>\s*\n+<p\s+align=\"center\">\s*\n+!\[Hình[^\]]*\]\([^)]+\)\s*\n+</p>\s*\n+)"
        r"(<p\s+align=\"center\"><strong>Hình\s+[^\n]+</strong></p>)",
        re.IGNORECASE,
    )

    def _relocate_legend(m: re.Match[str]) -> str:
        nonlocal fixes
        full_note_hdr = m.group(1).splitlines()[0].strip()
        bullets: list[str] = []
        for ln in m.group(2).splitlines():
            s = ln.strip()
            if not (s.startswith("|") and s.endswith("|")) or re.match(
                r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$", s
            ):
                continue
            cells = [c.strip() for c in s.strip("|").split("|") if c.strip()]
            if cells:
                bullets.append("- " + "; ".join(cells))
        if not bullets:
            return m.group(0)
        fixes += 1
        legend_md = f"{full_note_hdr}\n\n" + "\n".join(bullets) + "\n\n"
        return f"\n{m.group(3)}{legend_md}{m.group(4)}"

    text = fig_legend_pat.sub(_relocate_legend, text)

    # 3. Relocate 2-row subfigure-caption placeholder layout tables
    subfig_tbl_pat = re.compile(
        r"(?:^|\n)\|[^\n]*(?:xem\s+PDF\s+gốc|Hình\s+ảnh\s+được\s+cung\s+cấp\s+là\s+một\s+sơ\s+đồ)[^\n]*\|\n"
        r"\|(?:\s*:?-{2,}:?\s*\|)+\n"
        r"(\|\s*a\)\s+[^\n]+\|)\n+"
        r"((?:\*\*(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)\s*:?\*\*[\s\S]{0,400}?\n+)?)"
        r"(<a\s+id=\"hinh-[^\"]+\">\s*</a>\s*\n+<p\s+align=\"center\">\s*\n+!\[Hình[^\]]*\]\([^)]+\)\s*\n+</p>\s*\n+)"
        r"(<p\s+align=\"center\"><strong>Hình\s+[^\n]+</strong></p>)",
        re.IGNORECASE,
    )

    def _relocate_subfig_captions(m: re.Match[str]) -> str:
        nonlocal fixes
        labels = [c.strip() for c in m.group(1).strip("|").split("|") if c.strip()]
        if not labels:
            return m.group(0)
        fixes += 1
        sub_html = (
            '<p align="center"><em>' + " &nbsp;&nbsp;&nbsp;&nbsp; ".join(labels) + "</em></p>\n\n"
        )
        return f"\n{m.group(3)}{sub_html}{m.group(2) or ''}{m.group(4)}"

    text = subfig_tbl_pat.sub(_relocate_subfig_captions, text)

    # 4. Relocate plain-text `CHÚ DẪN:` / `CHÚ THÍCH:` blocks and strip painted pre-figure sub-captions
    text, plain_fixes = _relocate_plain_legends_and_strip_pre_subcaps(
        text,
        per_fig_subcaps or {},
        per_fig_docx_callouts=per_fig_docx_callouts,
        pruned_table_slugs_out=pruned_table_slugs_out,
    )
    fixes += plain_fixes
    return text, fixes


_GHOST_SUBCAP_CELL_RE = re.compile(
    r"^(?:\(?[a-zđĐ\u0430-\u044f\u0410-\u042f]\)|"
    r"[a-zđĐ\u0430-\u044f\u0410-\u042f]\s*[\.\)\-–—]|"
    r"[0-9]{1,2}\-[0-9]{1,2}|[0-9]{1,2}\))\s*\S",
    re.IGNORECASE,
)


def _clean_ghost_figure_tables_and_restore_eq_tags(
    text: str,
    docx_eq_tags: set[str],
    stitched_subcaps: set[str] | None = None,
) -> tuple[str, int]:
    """Strip ghost figure-layout GFM tables, stitched `(kết thúc)` leftovers, and restore DOCX equation tags."""
    fixes, in_fence, i = 0, False, 0
    lines = text.splitlines()
    out_lines: list[str] = []
    n = len(lines)
    sep_re = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
    while i < n:
        if lines[i].strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            out_lines.append(lines[i])
            i += 1
            continue
        if not in_fence and lines[i].startswith("|") and i + 1 < n and sep_re.match(lines[i + 1]):
            t_s = i
            while i < n and lines[i].startswith("|"):
                i += 1
            non_sep = [ln for ln in lines[t_s:i] if not sep_re.match(ln)]
            cells = [
                c.strip() for ln in non_sep for c in ln.strip().strip("|").split("|") if c.strip()
            ]
            prev_ne = [p.strip() for p in out_lines[-6:] if p.strip()]
            has_bang = any(
                re.match(r"^(?:#{1,4}\s+|\*\*|<a\s+id=\"bang-)?\s*Bảng\s+", p, re.I)
                for p in prev_ne[-2:]
            )
            near = "\n".join(out_lines[-10:] + lines[i : min(n, i + 18)])
            if (
                not has_bang
                and 1 <= len(non_sep) <= 3
                and cells
                and all(len(c) < 180 and _GHOST_SUBCAP_CELL_RE.match(c) for c in cells)
                and ('id="hinh-' in near or "![Hình" in near or "<strong>Hình " in near)
            ):
                fixes += 1
                continue
            out_lines.extend(lines[t_s:i])
            continue
        out_lines.append(lines[i])
        i += 1

    res = "\n".join(out_lines) + ("\n" if text.endswith("\n") else "")
    cont_pat = re.compile(
        r"(!\[Hình[^\]]*\]\([^)]+\)\s*\n+</p>\s*\n+<p\s+align=\"center\"><strong>Hình\s+([0-9A-Za-zĐđ.]+)\s*[—–-][^\n]+</strong></p>\n+)"
        r"((?:(?:\*\*|_)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)[^\n]*\n+|\s*\n)*)"
        r"([a-zđĐ\u0430-\u044f]\)\s*(?:\\-\s*)?[^\n]{2,140}\n+)?"
        r"((?:(?:\*\*|_)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)[^\n]*\n+|\s*\n)*)"
        r"<p\s+align=\"center\"><strong>Hình\s+\2\s*\((?:kết\s+thúc|Kết\s+thúc)\)</strong></p>[ \t]*\n?",
    )
    stitched_norm = {" ".join(s.split()).lower() for s in (stitched_subcaps or set()) if s}

    def _strip_end(m: re.Match[str]) -> str:
        nonlocal fixes
        fixes += 1
        sub_ln = re.sub(r"^([a-zđĐ\u0430-\u044f]\))\s*\\-\s*", r"\1 ", (m.group(4) or "").strip())
        keep_sub = (
            sub_ln if (sub_ln and " ".join(sub_ln.split()).lower() not in stitched_norm) else ""
        )
        kept = "\n\n".join(
            p.strip() for p in (m.group(3) or "", keep_sub, m.group(5) or "") if p and p.strip()
        )
        return f"{m.group(1)}\n{kept}\n\n" if kept else f"{m.group(1)}\n"

    res = cont_pat.sub(_strip_end, res)
    res = re.sub(r"^([ \t]*)\u0430\)\s+", r"\1a) ", res, flags=re.MULTILINE)
    res = re.sub(r"^([ \t]*[a-zđ]\))\s*\\-\s+", r"\1 ", res, flags=re.MULTILINE)

    if docx_eq_tags:
        eq_pat = re.compile(
            r'(<a\s+id="formula-([a-zđ]{1,2}_\d+[a-z]?|\d+[a-z]?)">\s*</a>\s*\n)'
            r"\$\$((?:(?!\$\$|\n[ \t]*\n|\n(?:#{1,6}\s|<a\s|<!--|\||>\s|"
            r"(?:Điều|ĐIỀU|Bảng|BẢNG|Hình|HÌNH|PHỤ\s+LỤC|CHƯƠNG)\s+[0-9A-Za-zĐđ]|"
            r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+))[\s\S]){1,1800}?)\$\$"
        )

        def _restore_eq(m: re.Match[str]) -> str:
            nonlocal fixes
            anc, raw_id, ltx = m.group(1), m.group(2), m.group(3).strip()
            parts = raw_id.split("_")
            exp_tag = f"{parts[0].upper()}.{parts[1]}" if len(parts) == 2 else raw_id
            norm = re.sub(r"\\(?:text|mathrm)\{([^}]*)\}", r"\1", ltx).replace(" ", "")
            if (
                exp_tag not in docx_eq_tags
                or f"({exp_tag})" in norm
                or f"({exp_tag.lower()})" in norm
                or "\\tag{" in norm
            ):
                return m.group(0)
            fixes += 1
            m_env = re.search(r"(\\end\{(?:aligned|cases|gather|array)\})\s*$", ltx)
            patched = (
                f"{ltx[: m_env.start()].rstrip()} \\qquad ({exp_tag}) {m_env.group(1)}"
                if m_env
                else f"{ltx} \\qquad ({exp_tag})"
            )
            return f"{anc}$${patched}$$"

        res = eq_pat.sub(_restore_eq, res)
    return res, fixes
