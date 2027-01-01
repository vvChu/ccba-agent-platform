# Copyright (c) 2026 CCBA. All rights reserved.
"""Specialized Figure Card & Diagram Handler for Technical Standards (OKF v2.4)."""

from __future__ import annotations

import re
from typing import Any


def normalize_katex_in_title(title: str) -> str:
    """Normalize HTML subscripts and math symbols in figure/table titles to KaTeX."""
    title = re.sub(r"c<sub>e</sub>", r"$c_e$", title, flags=re.IGNORECASE)
    title = re.sub(r"c<sub>x</sub>", r"$c_x$", title, flags=re.IGNORECASE)
    title = re.sub(r"c<sub>(?:β|\\beta)</sub>", r"$c_\\beta$", title, flags=re.IGNORECASE)
    title = re.sub(r"c<sub>(?:x∞|x\\infty)</sub>", r"$c_{x\\infty}$", title, flags=re.IGNORECASE)
    title = re.sub(r"k<sub>(?:λ|\\lambda)</sub>", r"$k_\\lambda$", title, flags=re.IGNORECASE)
    title = re.sub(r"k<sub>([0-9A-Za-z]+)</sub>", r"$k_{\1}$", title)
    title = re.sub(r"z<sub>([0-9A-Za-z]+)</sub>", r"$z_{\1}$", title)
    title = re.sub(r"([A-Za-z])<sub>([0-9A-Za-z]+)</sub>", r"$\1_{\2}$", title)
    return title


def handle_figure_card(
    ctx: Any,
    text: str,
    i: int,
) -> int | None:
    """Handle Figure Card triggers (e.g. Hình 1 - ..., Hình 15 (kết thúc))."""
    # 1. Multi-part figure continuation/end marker: Hình X (kết thúc)
    m_fig_end = re.match(
        r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ\.\-]+)\s*\((kết\s+thúc|tiếp\s+theo)\)", text, re.IGNORECASE
    )
    if m_fig_end:
        fig_num = m_fig_end.group(1)
        suffix = m_fig_end.group(2).strip()
        ctx.emit(f'<p align="center"><strong>Hình {fig_num} ({suffix})</strong></p>\n\n')
        ctx.state_mgr.reset()
        return i + 1

    # 2. Main Figure Card
    m_fig = re.match(
        r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*[\-–—:]\s*(.+)$", text
    )
    if not m_fig:
        m_fig = re.match(
            r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\.\s+([A-ZÀ-Ỹ0-9].+)$", text
        )
    if m_fig:
        fig_num = m_fig.group(1)
        fig_title = normalize_katex_in_title(m_fig.group(2).strip())
        fig_slug = fig_num.lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
        anchor = f"hinh-{fig_slug}"
        img_path = f"figures/images/hinh_{fig_slug}.png"

        # 5-Point Hard Fence: collect preceding CHÚ DẪN / CHÚ THÍCH (+ at most 1 legend GFM table)
        chudan_parts: list[str] = []
        removed_collision_blocks: list[str] = []
        fig_rids: set[str] = getattr(ctx, "figure_rids", set()) or set()
        parts_buf = getattr(ctx, "active_parts", getattr(ctx, "body_md_parts", []))
        consumed_gfm_table = False

        def _is_hard_stop(chunk_s: str) -> bool:
            if re.search(
                r"(?:^|\n)(?:#{1,6}\s+|(?:Điều|ĐIỀU|Bảng|BẢNG|Hình|HÌNH|PHỤ\s+LỤC|CHƯƠNG)\s+[0-9A-Za-zĐđ]|"
                r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+|[0-9]{1,2}\.\s+\S)",
                chunk_s,
            ):
                return True
            if '<a id="' in chunk_s or "<strong>Hình " in chunk_s:
                return True
            return bool(
                re.match(
                    r"^>\s*(?:\*\*)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN|GHI\s+CHÚ)", chunk_s, re.IGNORECASE
                )
            )

        provision_re = re.compile(
            r"\b(?:phạm\s+vi(?:\s+áp\s+dụng)?\s+của|phạm\s+vi\s+áp\s+dụng|quy\s+định\s+chung|"
            r"tài\s+liệu\s+viện\s+dẫn|thuật\s+ngữ\s+và\s+định\s+nghĩa|phải\s+được|cần\s+được|"
            r"không\s+được\s+phép|được\s+xác\s+định\s+theo|theo\s+công\s+thức)\b",
            re.IGNORECASE,
        )

        def _is_legend_callout(chunk_s: str) -> bool:
            if chunk_s.startswith(">") or len(chunk_s) > 220 or chunk_s.endswith(":"):
                return False
            if provision_re.search(chunk_s):
                return False
            if re.match(r"^[0-9]{1,2}\s+[A-ZÀ-ỸĐa-zà-ỹđ]", chunk_s):
                return (
                    len(chunk_s) <= 80
                    and not chunk_s.endswith((".", ";"))
                    and len(chunk_s.split()) <= 9
                )
            return bool(
                re.match(
                    r"^(?:[0-9A-Za-z\.'\-]+(?<!\.)\s*[-–—:\)]|(?:&nbsp;|\s)*\\?[\-–—•]\s+|"
                    r"(?:[A-ZĐ][0-9]?|\$[A-Za-z0-9_,\{\}\\]+\$)\s+[A-ZÀ-ỸĐa-zà-ỹđ0-9\(])",
                    chunk_s,
                )
            )

        def _is_gfm_table_chunk(chunk_s: str) -> bool:
            lns = [ln.strip() for ln in chunk_s.splitlines() if ln.strip()]
            return len(lns) >= 2 and all(ln.startswith("|") and ln.endswith("|") for ln in lns)

        def _gfm_legend_to_bullets(chunk_s: str) -> str:
            items: list[str] = []
            for ln in chunk_s.splitlines():
                s = ln.strip()
                if not (s.startswith("|") and s.endswith("|")):
                    continue
                if re.match(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$", s):
                    continue
                cells = [c.strip() for c in s.strip("|").split("|") if c.strip()]
                if cells:
                    items.append("- " + "; ".join(cells))
            return ("\n".join(items) + "\n\n") if items else chunk_s

        while parts_buf:
            raw_last = parts_buf[-1]
            last = raw_last.strip()
            if not last:
                parts_buf.pop()
                continue
            if _is_hard_stop(last):
                break
            # Drop display math block ONLY if its rId belongs to figure_rids (e.g. RID659 = Hình B.1)
            if last.startswith("$$") or "formula_id:" in last:
                m_rid = re.search(r"RID(\d+)\"", last)
                if m_rid and f"rId{m_rid.group(1)}" in fig_rids:
                    removed_collision_blocks.append(parts_buf.pop())
                    continue
                break
            if last.startswith("<!--"):
                parts_buf.pop()
                continue
            if _is_gfm_table_chunk(last) and not consumed_gfm_table:
                # Peek immediate previous non-empty sibling: MUST be non-blockquote CHÚ THÍCH / CHÚ DẪN
                k_prev = len(parts_buf) - 2
                while k_prev >= 0 and not parts_buf[k_prev].strip():
                    k_prev -= 1
                prev_s = parts_buf[k_prev].strip() if k_prev >= 0 else ""
                if not prev_s.startswith(">") and re.match(
                    r"^(?:\*\*)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)\b", prev_s, re.IGNORECASE
                ):
                    consumed_gfm_table = True
                    parts_buf.pop()
                    chudan_parts.insert(0, _gfm_legend_to_bullets(last))
                    continue
                break
            if not last.startswith(">") and re.match(
                r"^(?:\*\*)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)\b", last, re.IGNORECASE
            ):
                chudan_parts.insert(0, parts_buf.pop())
                # Peek at most one immediately preceding non-empty note header (e.g. CHÚ THÍCH above CHÚ DẪN), then stop!
                while parts_buf and not parts_buf[-1].strip():
                    parts_buf.pop()
                if (
                    parts_buf
                    and not parts_buf[-1].strip().startswith(">")
                    and re.match(
                        r"^(?:\*\*)?(?:CHÚ\s+THÍCH|CHÚ\s+DẪN)\b",
                        parts_buf[-1].strip(),
                        re.IGNORECASE,
                    )
                ):
                    chudan_parts.insert(0, parts_buf.pop())
                break
            if _is_legend_callout(last):
                chudan_parts.insert(0, parts_buf.pop())
            else:
                break

        full_chudan = "".join(chudan_parts)
        if not re.search(r"CHÚ\s+(?:DẪN|THÍCH)", full_chudan, re.IGNORECASE):
            for p in chudan_parts:
                parts_buf.append(p)
            chudan_parts = []

        ctx.emit(
            f'\n<a id="{anchor}"></a>\n\n<p align="center">\n\n![Hình {fig_num}]({img_path})\n\n</p>\n\n'
        )

        if chudan_parts:
            for p in chudan_parts:
                ctx.emit(p)
            if not full_chudan.endswith("\n\n"):
                ctx.emit("\n\n")

        ctx.emit(f'<p align="center"><strong>Hình {fig_num} — {fig_title}</strong></p>\n\n')
        ctx.state_mgr.reset()
        return i + 1

    return None
