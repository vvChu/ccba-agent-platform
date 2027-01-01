"""Config-driven Semantic Anchor Injector with Amendment Quote Isolation (OKF v2.5)."""

from __future__ import annotations

import re
import unicodedata

from ccba_legal.gold_standard.profiles import DocProfile, get_doc_profile
from ccba_legal.gold_standard.sanitizers import strip_existing_anchors

_AMENDMENT_LEADIN_RE = re.compile(
    r"\b(?:sửa\s+đổi|bổ\s+sung|thay\s+thế)\b[^;\n]*?(?:\bnhư\s+sau\s*:|:\s*)$"
    r"|\b(?:sửa\s+đổi|bổ\s+sung|thay\s+thế)(?:,\s*bổ\s+sung)?\s+"
    r"(?:một\s+số\s+điều|(?:các\s+)?(?:khoản|điểm)\b[^;\n]*?\bĐiều\s+\d+|Điều\s+\d+[a-zA-ZđĐ]?)\b",
    re.IGNORECASE,
)
_LEADIN_TARGET_DIEU_RE = re.compile(r"\bĐiều\s+(\d+[a-zA-ZđĐ]?)\b", re.IGNORECASE)
_OUTER_CHAPTER_RE = re.compile(
    r"^#*\s*(?:__|\*\*)?\s*(?:Chương|CHƯƠNG|Phần|PHẦN)\s+[IVXLCDM0-9]+\b"
)
_ATTACHED_REGULATION_RE = re.compile(r"^#*\s*(?:__|\*\*)?\s*(QUY\s+ĐỊNH|QUY\s+CHẾ|ĐIỀU\s+LỆ)\b")
_OPEN_QUOTE_RE = re.compile(r"^#*\s*(?:__|\*\*)?\s*[“\"‟]")
_CLOSE_QUOTE_RE = re.compile(r"[”\"]\s*(?:__|\*\*)?\s*[.;]?\s*$")
_OUTER_AMEND_VERB_RE = re.compile(
    r"^(?:Sửa\s+đổi|Bổ\s+sung|Bãi\s+bỏ|Thay\s+thế|Đổi\s+tên)\b",
    re.IGNORECASE,
)


def _extract_khoan_parts(khoan_match: re.Match[str]) -> tuple[str, str]:
    """Extract `(khoan_num, khoan_rest)` across profile `khoan_pattern` capture shapes."""
    if khoan_match.lastindex == 2:
        return khoan_match.group(1), khoan_match.group(2)
    if khoan_match.lastindex and khoan_match.lastindex >= 3:
        return (khoan_match.group(1) or khoan_match.group(2)), khoan_match.group(3)
    return khoan_match.group(1), ""


def _unique_anchor_id(cand_id: str, emitted_ids: dict[str, int]) -> str:
    """Guarantee per-document anchor uniqueness deterministically without sub-clause collision."""
    cnt = emitted_ids.get(cand_id, 0) + 1
    emitted_ids[cand_id] = cnt
    if cnt == 1:
        return cand_id
    alt = f"{cand_id}-dup{cnt}"
    while alt in emitted_ids:
        cnt += 1
        alt = f"{cand_id}-dup{cnt}"
    emitted_ids[alt] = 1
    return alt


def _has_unbalanced_midline_open_quote(stripped: str) -> bool:
    """Detect lines like `1. Sửa đổi ... như sau: “1. ...` that open an unclosed curly quote."""
    return stripped.count("“") > stripped.count("”")


def inject_semantic_anchors(
    text: str, profile: DocProfile | str | None = None, archetype: str | None = None
) -> str:
    """Inject hidden inline semantic anchors into Markdown text (idempotent & quote-safe)."""
    if isinstance(profile, str) or profile is None:
        p_name = profile or archetype or "vbpl"
        profile = get_doc_profile(str(p_name))
    text = strip_existing_anchors(unicodedata.normalize("NFC", text))
    lines = text.splitlines()
    processed_lines: list[str] = []
    emitted_ids: dict[str, int] = {}
    section_ns = ""
    current_dieu = ""
    last_outer_khoan = 0
    quote_mode = ""
    pending_amendment_leadin = False
    leadin_target_dieus: set[str] = set()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            processed_lines.append(line)
            continue
        if re.match(r"^([-*]\s+)+", stripped):
            stripped = re.sub(r"^([-*]\s+)+", "- ", stripped)
            line = stripped

        dieu_match = profile.dieu_pattern.match(stripped)
        khoan_match = profile.khoan_pattern.match(stripped)
        has_open_quote = bool(_OPEN_QUOTE_RE.match(stripped))
        has_close_quote = bool(_CLOSE_QUOTE_RE.search(stripped))

        if not quote_mode and current_dieu:
            m_reg = _ATTACHED_REGULATION_RE.match(stripped)
            if m_reg and ("dieu-1" in emitted_ids):
                raw_kind = m_reg.group(1).upper()
                section_ns = (
                    "quy-che-"
                    if "CHẾ" in raw_kind
                    else ("dieu-le-" if "LỆ" in raw_kind else "quy-dinh-")
                )
                current_dieu = ""
                last_outer_khoan = 0

        if quote_mode:
            if _OUTER_CHAPTER_RE.match(stripped) and not has_open_quote:
                quote_mode = ""
                pending_amendment_leadin = False
                leadin_target_dieus.clear()
            elif quote_mode == "BARE_AMENDMENT":
                if (
                    dieu_match
                    and leadin_target_dieus
                    and dieu_match.group(2).lower() not in leadin_target_dieus
                ):
                    quote_mode = ""
                    leadin_target_dieus.clear()
                elif (
                    dieu_match
                    and not leadin_target_dieus
                    and current_dieu.isdigit()
                    and dieu_match.group(2).isdigit()
                    and int(dieu_match.group(2)) == int(current_dieu) + 1
                ):
                    quote_mode = ""
                elif khoan_match and current_dieu:
                    k_num_s, k_rest_s = _extract_khoan_parts(khoan_match)
                    if (
                        k_num_s.isdigit()
                        and int(k_num_s) == last_outer_khoan + 1
                        and _OUTER_AMEND_VERB_RE.match(k_rest_s.strip())
                    ):
                        quote_mode = ""
                        leadin_target_dieus.clear()

            if quote_mode:
                processed_lines.append(line)
                if has_close_quote:
                    quote_mode = ""
                    pending_amendment_leadin = False
                    leadin_target_dieus.clear()
                continue

        if has_open_quote and (pending_amendment_leadin or dieu_match or khoan_match):
            processed_lines.append(line)
            if has_close_quote:
                pending_amendment_leadin = False
                leadin_target_dieus.clear()
            else:
                quote_mode = "QUOTED"
                pending_amendment_leadin = False
            continue

        if pending_amendment_leadin and dieu_match:
            cand_num = dieu_match.group(2).lower()
            is_next_outer_dieu = (
                not leadin_target_dieus
                and current_dieu.isdigit()
                and cand_num.isdigit()
                and int(cand_num) == int(current_dieu) + 1
            )
            if not is_next_outer_dieu and (
                not leadin_target_dieus or cand_num in leadin_target_dieus
            ):
                processed_lines.append(line)
                pending_amendment_leadin = False
                if has_close_quote:
                    leadin_target_dieus.clear()
                else:
                    quote_mode = "BARE_AMENDMENT"
                continue

        if dieu_match:
            current_dieu = dieu_match.group(2)
            last_outer_khoan = 0
            dieu_clean = re.sub(r"^(?:[#\s_*]+)|(?:[#\s_*]+)$", "", dieu_match.group(1)).strip()
            aid = _unique_anchor_id(f"{section_ns}dieu-{current_dieu.lower()}", emitted_ids)
            lead_nl = "\n" if (processed_lines and processed_lines[-1].strip() != "") else ""
            processed_lines.append(f'{lead_nl}<a id="{aid}"></a>\n### {dieu_clean}')
            if _has_unbalanced_midline_open_quote(stripped):
                quote_mode = "QUOTED"
                pending_amendment_leadin = False
                leadin_target_dieus.clear()
            else:
                pending_amendment_leadin = bool(_AMENDMENT_LEADIN_RE.search(stripped))
                leadin_target_dieus = {
                    m.group(1).lower()
                    for m in _LEADIN_TARGET_DIEU_RE.finditer(stripped)
                    if m.group(1).lower() != current_dieu.lower()
                }
            continue

        sec_match = profile.sec_pattern.match(stripped)
        if sec_match:
            sec_num = sec_match.group(2).replace(".", "-").lower()
            aid = _unique_anchor_id(f"{section_ns}{profile.section_prefix}-{sec_num}", emitted_ids)
            lead_nl = "\n" if (processed_lines and processed_lines[-1].strip() != "") else ""
            processed_lines.append(f'{lead_nl}<a id="{aid}"></a>\n### {sec_match.group(1)}')
            pending_amendment_leadin = False
            leadin_target_dieus.clear()
            continue

        if khoan_match and current_dieu:
            khoan_num, khoan_rest = _extract_khoan_parts(khoan_match)
            if khoan_num.isdigit() and last_outer_khoan > 0 and int(khoan_num) <= last_outer_khoan:
                processed_lines.append(f"**{khoan_num}.** {khoan_rest}")
                if _has_unbalanced_midline_open_quote(stripped):
                    quote_mode = "QUOTED"
                continue
            if khoan_num.isdigit():
                last_outer_khoan = int(khoan_num)
            aid = _unique_anchor_id(
                f"{section_ns}dieu-{current_dieu.lower()}-khoan-{khoan_num}", emitted_ids
            )
            processed_lines.append(f'<a id="{aid}"></a>\n**{khoan_num}.** {khoan_rest}')
            if _has_unbalanced_midline_open_quote(stripped):
                quote_mode = "QUOTED"
                pending_amendment_leadin = False
                leadin_target_dieus.clear()
            else:
                pending_amendment_leadin = bool(_AMENDMENT_LEADIN_RE.search(stripped))
                leadin_target_dieus = {
                    m.group(1).lower() for m in _LEADIN_TARGET_DIEU_RE.finditer(stripped)
                }
            continue

        if _has_unbalanced_midline_open_quote(stripped):
            quote_mode = "QUOTED"
            pending_amendment_leadin = False
            leadin_target_dieus.clear()
            processed_lines.append(line)
            continue

        pending_amendment_leadin = bool(_AMENDMENT_LEADIN_RE.search(stripped))
        if pending_amendment_leadin:
            leadin_target_dieus = {
                m.group(1).lower() for m in _LEADIN_TARGET_DIEU_RE.finditer(stripped)
            }
        else:
            leadin_target_dieus.clear()
        processed_lines.append(line)

    return "\n".join(processed_lines)
