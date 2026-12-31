# Copyright (c) 2026 CCBA. All rights reserved.
"""Deterministic Markdown Anchor Namespace & Heading Hygiene for OKF v2.5 Bundles.

Closes GAP-01, GAP-02, GAP-03, and GAP-07 across both single-pass DOCX conversion
and `spoke_cli.py upgrade-v25` resynchronization without altering verbatim prose:
1. Eliminates duplicate `<a id="...">` collisions across VBPL amendment quotes,
   multi-part standards (`p01..pNN`), embedded TOCs (`MỤC LỤC`), and modular annexes.
2. Demotes fake `## <N> <UPPERCASE>` list sentences inside hybrid `Điều–Khoản` or
   colon-led lists back to `**<N>.** <TEXT>`.
3. Cleans legacy `"Danh Mục Sơ Đồ Khí Động"` labels and rewrites modular `#fragment` links.
"""

from __future__ import annotations

import re
from pathlib import Path

from ccba_legal.packager.index_builder import rewrite_modular_annex_fragments

_LEADING_FM_RE = re.compile(r"\A(---\r?\n[\s\S]*?\r?\n---\r?\n)")
_TRAILING_APP_LINKS_RE = re.compile(r"((?:\r?\n---\r?\n+)?\r?\n*## 📑[\s\S]*\Z)")
_ANCHOR_TAG_ID_RE = re.compile(
    r'(<a\s+[^>]*?\b(?:id|name)=["\'])([^"\']+)(["\'][^>]*>(?:\s*</a>)?)',
    re.IGNORECASE,
)
_STANDALONE_ANCHOR_LINE_RE = re.compile(
    r'^\s*<a\s+[^>]*?\b(?:id|name)=["\']([^"\']+)["\'][^>]*>\s*(?:</a>)?\s*$',
    re.IGNORECASE,
)
_PLAIN_TOC_LINE_RE = re.compile(r"^\s*MỤC\s+LỤC\s*$", re.IGNORECASE)
_STD_PART_MARKER_RE = re.compile(
    r"^(?:#+\s*)?(?:\*{0,2}|_{0,2})(?:QCVN\s+\d+(?:[-:]\d+)*/\S+|PHẦN\s+(?:[IVXLCDM]+|\d+)\b)",
    re.IGNORECASE,
)
_DIEU_HEAD_RE = re.compile(r"^#{2,4}\s+[*_]{0,3}Điều\s+\d+", re.IGNORECASE)
_CHAPTER_PART_HEAD_RE = re.compile(
    r"^##\s+[*_]{0,3}(?:PHẦN|CHƯƠNG|QUY\s+CHUẨN)\b",
    re.IGNORECASE,
)
_TOP_INT_H2_RE = re.compile(r"^##\s+(\d+)\s+(.+?)\s*$")
_ATTACHED_REG_RE = re.compile(r"^#*\s*(?:__|\*\*)?\s*(QUY\s+ĐỊNH|QUY\s+CHẾ|ĐIỀU\s+LỆ)\b")
_LEGACY_KHI_DONG_RE = re.compile(
    r"\[Danh\s+Mục\s+Sơ\s+Đồ\s+Khí\s+Động\]\((\.?/?figures/figures_catalog\.yaml)\)"
)


def _clean_legacy_labels(text: str) -> str:
    """Replace legacy TCVN 2737 aerodynamic catalog label with universal label."""
    return _LEGACY_KHI_DONG_RE.sub(r"[Danh Mục Hình Vẽ & Sơ Đồ Kỹ Thuật](\1)", text)


def _disambiguate_duplicate_anchors_in_text(text: str, *, is_vbpl: bool = False) -> str:
    """Disambiguate any duplicate `<a id="...">` tags in-place without sub-clause collision."""
    pre_existing = {m.group(2) for m in _ANCHOR_TAG_ID_RE.finditer(text)}
    seen: dict[str, int] = {}
    reg_prefix = ""
    out_lines: list[str] = []

    for line in text.splitlines():
        stripped = line.strip()
        if is_vbpl and not reg_prefix and ("dieu-1" in seen):
            m_reg = _ATTACHED_REG_RE.match(stripped)
            if m_reg:
                kind = m_reg.group(1).upper()
                reg_prefix = (
                    "quy-che-" if "CHẾ" in kind else ("dieu-le-" if "LỆ" in kind else "quy-dinh-")
                )

        def _repl(m: re.Match[str], _reg_pref: str = reg_prefix) -> str:
            open_t, aid, close_t = m.group(1), m.group(2), m.group(3)
            cand = (
                f"{_reg_pref}{aid}" if (is_vbpl and _reg_pref and aid.startswith("dieu-")) else aid
            )
            cnt = seen.get(cand, 0) + 1
            seen[cand] = cnt
            if cnt == 1:
                final_id = cand
            else:
                dup_idx = cnt
                final_id = f"{cand}-dup{dup_idx}"
                while final_id in pre_existing or final_id in seen:
                    dup_idx += 1
                    final_id = f"{cand}-dup{dup_idx}"
                seen[final_id] = 1
            return f"{open_t}{final_id}{close_t}"

        out_lines.append(_ANCHOR_TAG_ID_RE.sub(_repl, line))
    suffix = "\n" if text.endswith("\n") else ""
    return "\n".join(out_lines) + suffix


def _strip_toc_anchors_in_standard_md(text: str) -> str:
    """Promote bare `MỤC LỤC` headings and strip `<a id>` inside embedded TOC blocks only."""
    lines = text.splitlines()
    toc_head_re = re.compile(r"^(?:##\s+)?MỤC\s+LỤC\s*$", re.IGNORECASE)
    loi_head_re = re.compile(r"^(?:#+\s*)?[*_]{0,2}Lời\s+nói\s+đầu[*_]{0,2}\s*$", re.IGNORECASE)
    qcvn_banner_re = re.compile(
        r"^(?:#+\s*)?[*_]{0,2}(?:QUY\s+CHUẨN\s+KỸ\s+THUẬT\s+QUỐC\s+GIA|TIÊU\s+CHUẨN\s+QUỐC\s+GIA)\b",
        re.IGNORECASE,
    )

    toc_spans: list[tuple[int, int]] = []
    toc_heading_lines: set[int] = set()
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if not toc_head_re.match(s):
            continue

        # Case A: End-of-document TOC (e.g. TCVN 7161-1, 8793, 9377-1, 9411)
        if idx >= max(150, len(lines) - 130):
            tail_has_long_prose = any(
                len(x.strip()) >= 95 and not x.strip().startswith(("#", "<a ", "- [", "|"))
                for x in lines[idx + 1 :]
            )
            if not tail_has_long_prose:
                toc_spans.append((idx + 1, len(lines)))
                toc_heading_lines.add(idx)
                continue

        # Case B: Top-of-document TOC (e.g. QCVN 01:2021/BXD)
        if idx < 180:
            end_idx = idx + 1
            for k in range(idx + 1, min(len(lines), idx + 220)):
                sk = lines[k].strip()
                if not sk:
                    continue
                if loi_head_re.match(sk) or qcvn_banner_re.match(sk):
                    end_idx = k
                    break
                if (
                    len(sk) >= 95
                    and not sk.startswith(("#", "<a ", "- [", "|"))
                    and not re.match(r"^\d+(?:\.\d+)*\s+", sk)
                ):
                    end_idx = k
                    while end_idx > idx + 1 and (
                        not lines[end_idx - 1].strip()
                        or lines[end_idx - 1].strip().startswith("#")
                        or _STANDALONE_ANCHOR_LINE_RE.match(lines[end_idx - 1])
                    ):
                        end_idx -= 1
                    break
            if end_idx > idx + 1:
                toc_spans.append((idx + 1, end_idx))
                toc_heading_lines.add(idx)

    if not toc_spans:
        return text

    for h_idx in toc_heading_lines:
        if _PLAIN_TOC_LINE_RE.match(lines[h_idx].strip()):
            lines[h_idx] = "## MỤC LỤC"

    in_span_indices: set[int] = set()
    for s_i, e_i in toc_spans:
        in_span_indices.update(range(s_i, e_i))

    post_toc_ids = {
        m.group(1)
        for idx, ln in enumerate(lines)
        if idx not in in_span_indices and (m := _STANDALONE_ANCHOR_LINE_RE.match(ln))
    }

    out: list[str] = []
    for idx, ln in enumerate(lines):
        if idx in in_span_indices and _STANDALONE_ANCHOR_LINE_RE.match(ln):
            continue
        # Restore missing muc-1 heading anchor when real Section 1 after TOC was plain "1. QUY ĐỊNH CHUNG"
        if idx not in in_span_indices and "muc-1" not in post_toc_ids:
            m_sec1 = re.match(
                r"^1\.?\s+(QUY\s+ĐỊNH\s+CHUNG|PHẠM\s+VI\s+(?:ÁP\s+DỤNG|ĐIỀU\s+CHỈNH))\s*$",
                ln.strip(),
                re.IGNORECASE,
            )
            if m_sec1:
                post_toc_ids.add("muc-1")
                out.append('<a id="muc-1"></a>')
                out.append(f"## 1  {m_sec1.group(1)}")
                continue
        out.append(ln)

    suffix = "\n" if text.endswith("\n") else ""
    return "\n".join(out) + suffix


def _demote_fake_h2_list_items_in_standard_md(text: str, *, is_annex: bool = False) -> str:
    """Demote fake `## <N> <UPPERCASE>` list/form items back to `**<N>.** <TEXT>`."""
    lines = text.splitlines()
    out: list[str] = []
    in_fm = False
    in_fence = False
    in_toc = False
    in_dieu = False
    prev_opens_list = False
    max_top_sec = 0

    for idx, ln in enumerate(lines):
        stripped = ln.strip()
        if idx == 0 and stripped == "---":
            in_fm = True
            out.append(ln)
            continue
        if in_fm:
            if stripped == "---":
                in_fm = False
            out.append(ln)
            continue
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            out.append(ln)
            continue
        if in_fence:
            out.append(ln)
            continue
        if stripped.upper().startswith("## MỤC LỤC"):
            in_toc = True
            out.append(ln)
            continue
        if in_toc:
            out.append(ln)
            continue

        if _STD_PART_MARKER_RE.match(stripped):
            max_top_sec = 0
            in_dieu = False
        elif _DIEU_HEAD_RE.match(stripped):
            in_dieu = True
        elif _CHAPTER_PART_HEAD_RE.match(stripped):
            in_dieu = False

        m_h2 = _TOP_INT_H2_RE.match(stripped)
        if m_h2:
            sec_int = int(m_h2.group(1))
            title_txt = m_h2.group(2).strip()
            is_form_field = is_annex and (title_txt.endswith((":", "%")) or "     %" in title_txt)
            is_nonmono_sentence = (
                not is_annex
                and max_top_sec > 0
                and sec_int <= max_top_sec
                and (title_txt.endswith((";", ":", ",", "%", ".")) or len(title_txt.split()) >= 8)
            )
            if in_dieu or prev_opens_list or is_form_field or is_nonmono_sentence:
                if (
                    out
                    and (m_prev := _STANDALONE_ANCHOR_LINE_RE.match(out[-1]))
                    and "muc-" in m_prev.group(1)
                ):
                    out.pop()
                out.append(f"**{sec_int}.** {title_txt}")
                prev_opens_list = title_txt.endswith(":")
                continue
            max_top_sec = max(max_top_sec, sec_int)
            prev_opens_list = False
            out.append(ln)
            continue

        out.append(ln)
        if stripped and not _STANDALONE_ANCHOR_LINE_RE.match(stripped):
            prev_opens_list = (not stripped.startswith("#")) and stripped.endswith(":")

    suffix = "\n" if text.endswith("\n") else ""
    return "\n".join(out) + suffix


def _prefix_multipart_standard_anchors(text: str) -> str:
    """Prefix unprefixed `muc-*` anchors with `muc-p01-*..muc-pNN-*` on multi-part standards."""
    lines = text.splitlines()
    banner_re = re.compile(
        r"^(?:#+\s*)?(?:\*{0,2}|_{0,2})((?:QCVN\s+\d+(?:-(\d+))?:\d+/[A-ZĐ0-9\-]+)|(?:PHẦN\s+(?:[IVXLCDM]+|\d+)\b))",
        re.IGNORECASE,
    )
    muc1_lines = [
        idx
        for idx, ln in enumerate(lines)
        if (m_a := _STANDALONE_ANCHOR_LINE_RE.match(ln)) and m_a.group(1) in ("muc-1", "muc-1-1")
    ]
    part_boundaries: list[tuple[int, int]] = []
    seen_codes: set[str] = set()
    seq_num = 0
    prev_m1 = -1

    for m1_idx in muc1_lines:
        win_start = max(prev_m1 + 1, m1_idx - 45)
        chosen: tuple[int, str, int | None] | None = None
        for b_idx in range(m1_idx - 1, win_start - 1, -1):
            s_ln = lines[b_idx].strip()
            m_b = banner_re.match(s_ln)
            if not m_b:
                continue
            # Skip normative citation lines like "QCVN 07-3:2023/BXD, Quy chuẩn..."
            after_tok = s_ln[m_b.end() :].lstrip("*_ ")
            if after_tok.startswith(","):
                continue
            code_norm = re.sub(r"\s+", " ", m_b.group(1).upper()).strip()
            explicit_sub = int(m_b.group(2)) if m_b.group(2) else None
            chosen = (b_idx, code_norm, explicit_sub)
            break
        if chosen is not None and chosen[1] not in seen_codes:
            seen_codes.add(chosen[1])
            seq_num += 1
            p_num = chosen[2] if chosen[2] is not None else seq_num
            part_boundaries.append((chosen[0], p_num))
            prev_m1 = m1_idx

    if len(part_boundaries) < 2:
        return text

    out: list[str] = []
    cur_part = 0
    next_ptr = 0
    for idx, ln in enumerate(lines):
        while next_ptr < len(part_boundaries) and idx >= part_boundaries[next_ptr][0]:
            cur_part = part_boundaries[next_ptr][1]
            next_ptr += 1
        if cur_part >= 1:
            m_anc = _STANDALONE_ANCHOR_LINE_RE.match(ln)
            if (
                m_anc
                and m_anc.group(1).startswith("muc-")
                and not re.match(r"^muc-p\d{2}-", m_anc.group(1))
            ):
                rest = m_anc.group(1).removeprefix("muc-")
                out.append(f'<a id="muc-p{cur_part:02d}-{rest}"></a>')
                continue
        out.append(ln)
    suffix = "\n" if text.endswith("\n") else ""
    return "\n".join(out) + suffix


def _normalize_annex_file_anchors(md_path: Path, text: str) -> str:
    """Ensure annex root anchor `<a id="phu-luc-x">` and prefix bare numeric `muc-*`."""
    m_stem = re.match(r"^phu_luc_([a-z0-9]+)(?:_|$)", md_path.stem, re.IGNORECASE)
    if not m_stem:
        return text
    anx_tok = m_stem.group(1).lower()
    root_id = f"phu-luc-{anx_tok}"

    def _prefix_num_muc(m: re.Match[str]) -> str:
        open_t, aid, close_t = m.group(1), m.group(2), m.group(3)
        if re.fullmatch(r"muc-\d+(?:-\d+)*", aid):
            return f"{open_t}{root_id}-{aid}{close_t}"
        return m.group(0)

    updated = _ANCHOR_TAG_ID_RE.sub(_prefix_num_muc, text)
    existing_ids = {m.group(2).lower() for m in _ANCHOR_TAG_ID_RE.finditer(updated)}
    if root_id not in existing_ids:
        lines = updated.splitlines()
        ins_idx = next(
            (i for i, ln in enumerate(lines[:30]) if ln.lstrip().startswith("#")),
            0,
        )
        lines.insert(ins_idx, f'<a id="{root_id}"></a>')
        suffix = "\n" if updated.endswith("\n") else ""
        updated = "\n".join(lines) + suffix
    return updated


def _disambiguate_against_bundle_seen(
    text: str,
    bundle_seen: set[str],
    prefix_slug: str,
    *,
    preserve_root_id: str = "",
) -> str:
    """Ensure normative anchors in `annexes/*.md` do not shadow already-seen bundle anchors."""
    asset_re = re.compile(r"^(?:formula|hinh|bang)-", re.IGNORECASE)

    def _repl(m: re.Match[str]) -> str:
        open_t, aid, close_t = m.group(1), m.group(2), m.group(3)
        if asset_re.match(aid) or (preserve_root_id and aid.lower() == preserve_root_id.lower()):
            bundle_seen.add(aid)
            return m.group(0)
        if aid not in bundle_seen:
            bundle_seen.add(aid)
            return m.group(0)
        cand = f"{prefix_slug}-{aid}"
        idx = 2
        while cand in bundle_seen:
            cand = f"{prefix_slug}-{aid}-dup{idx}"
            idx += 1
        bundle_seen.add(cand)
        return f"{open_t}{cand}{close_t}"

    return _ANCHOR_TAG_ID_RE.sub(_repl, text)


def normalize_bundle_markdown_anchors_v25(
    bundle_dir: Path,
    category: str,
    *,
    is_vbhn: bool = False,
) -> int:
    """Deterministically normalize Markdown anchors, fake H2s, and `#fragment` links in `bundle_dir`."""
    from ccba_legal.gold_standard.anchor_injector import inject_semantic_anchors

    if not bundle_dir.is_dir() or category == "04_appendices":
        return 0

    changed_files = 0
    primary_md = bundle_dir / f"{bundle_dir.name}.md"
    bundle_norm_seen: set[str] = set()

    if category == "01_vbpl":
        if primary_md.is_file():
            raw = primary_md.read_text(encoding="utf-8")
            patched = _clean_legacy_labels(raw)
            if not is_vbhn:
                m_fm = _LEADING_FM_RE.match(patched)
                fm_part = m_fm.group(1) if m_fm else ""
                rest = patched[len(fm_part) :]
                m_tail = _TRAILING_APP_LINKS_RE.search(rest)
                tail_part = m_tail.group(1) if m_tail else ""
                body_part = rest[: len(rest) - len(tail_part)] if tail_part else rest
                reanchored = inject_semantic_anchors(body_part, profile="vbpl").strip("\n")
                tail_norm = f"\n\n{tail_part.lstrip()}" if tail_part.strip() else "\n"
                patched = (
                    f"{fm_part}\n{reanchored}{tail_norm}" if fm_part else f"{reanchored}{tail_norm}"
                )
            patched = _disambiguate_duplicate_anchors_in_text(patched, is_vbpl=True)
            bundle_norm_seen.update(m.group(2) for m in _ANCHOR_TAG_ID_RE.finditer(patched))
            if patched != raw:
                primary_md.write_text(patched, encoding="utf-8")
                changed_files += 1

        for sub_dir_name in ("annexes", "templates"):
            sub_d = bundle_dir / sub_dir_name
            if sub_d.is_dir():
                for mp in sorted(sub_d.rglob("*.md"), key=lambda p: str(p)):
                    raw_s = mp.read_text(encoding="utf-8")
                    patched_s = _disambiguate_duplicate_anchors_in_text(
                        _clean_legacy_labels(raw_s), is_vbpl=False
                    )
                    if sub_dir_name == "annexes":
                        p_slug = (
                            re.sub(r"[^a-z0-9]+", "-", mp.stem.lower()).strip("-")[:24] or "annex"
                        )
                        patched_s = _disambiguate_against_bundle_seen(
                            patched_s, bundle_norm_seen, p_slug
                        )
                    if patched_s != raw_s:
                        mp.write_text(patched_s, encoding="utf-8")
                        changed_files += 1

    elif category in ("02_qcvn", "03_tcvn"):
        if primary_md.is_file():
            raw = primary_md.read_text(encoding="utf-8")
            patched = _clean_legacy_labels(raw)
            if not is_vbhn:
                patched = _strip_toc_anchors_in_standard_md(patched)
                patched = _demote_fake_h2_list_items_in_standard_md(patched, is_annex=False)
                patched = _prefix_multipart_standard_anchors(patched)
            patched = _disambiguate_duplicate_anchors_in_text(patched, is_vbpl=False)
            bundle_norm_seen.update(m.group(2) for m in _ANCHOR_TAG_ID_RE.finditer(patched))
            if patched != raw:
                primary_md.write_text(patched, encoding="utf-8")
                changed_files += 1

        annexes_dir = bundle_dir / "annexes"
        if annexes_dir.is_dir():
            for af in sorted(annexes_dir.glob("*.md"), key=lambda p: p.name):
                raw_a = af.read_text(encoding="utf-8")
                patched_a = _clean_legacy_labels(raw_a)
                if not is_vbhn:
                    patched_a = _demote_fake_h2_list_items_in_standard_md(patched_a, is_annex=True)
                    patched_a = _normalize_annex_file_anchors(af, patched_a)
                patched_a = _disambiguate_duplicate_anchors_in_text(patched_a, is_vbpl=False)
                m_ar = re.match(r"^phu_luc_([a-z0-9]+)(?:_|$)", af.stem, re.I)
                root_keep = f"phu-luc-{m_ar.group(1).lower()}" if m_ar else ""
                p_slug = re.sub(r"[^a-z0-9]+", "-", af.stem.lower()).strip("-")[:24] or "annex"
                patched_a = _disambiguate_against_bundle_seen(
                    patched_a, bundle_norm_seen, p_slug, preserve_root_id=root_keep
                )
                if patched_a != raw_a:
                    af.write_text(patched_a, encoding="utf-8")
                    changed_files += 1

        for sub_dir_name in ("templates", "figures"):
            sub_d = bundle_dir / sub_dir_name
            if sub_d.is_dir():
                for mp in sorted(sub_d.rglob("*.md"), key=lambda p: str(p)):
                    raw_s = mp.read_text(encoding="utf-8")
                    patched_s = _disambiguate_duplicate_anchors_in_text(
                        _clean_legacy_labels(raw_s), is_vbpl=False
                    )
                    if patched_s != raw_s:
                        mp.write_text(patched_s, encoding="utf-8")
                        changed_files += 1

    changed_files += rewrite_modular_annex_fragments(bundle_dir)
    return changed_files
