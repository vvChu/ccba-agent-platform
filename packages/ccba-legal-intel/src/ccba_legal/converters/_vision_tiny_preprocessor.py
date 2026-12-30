# Copyright (c) 2026 CCBA. All rights reserved.
"""Root-Cause Vision Preprocessor, Single-Pass Math Lexer & 2-Up / 1-to-K Table Guards (OKF v2.5).

Provides deterministic, pure-function building blocks shared across Hub extraction handlers,
retroactive bundle rehydration, and Spoke static CI Sub-Gates (13.6, 14.4 & 14.5):
1. ViT-safe raster preprocessing: flattens `mode=P`/`RGBA` transparency onto white RGB, adds 24px
   white margin, and upscales micro-formulas (`height < 64` or `width < 120`) 4x via Lanczos.
2. Context-aware Vision cache v2 key (`ALGO_ID + model_id + canonical_docx_ctx`) and prompt builder.
3. Single-pass left-to-right lexical math scanner (`iter_raw_math_spans`) parsing `$` / `$$` before
   inline code backticks while preserving indented variable-length CommonMark fences.
4. Pure static document-glossary symbol consistency auditor (`audit_formula_symbol_consistency`).
5. Lossless 5-Key `unfold_two_up_parallel_table` & 4-Key `can_safely_expand_stacked_table` (`K-to-K`
   and full-grammar `1-to-K`) predicates preventing false splits on prose, callouts, or Before/After grids.
"""

from __future__ import annotations

import hashlib
import io
import re
import unicodedata
import xml.etree.ElementTree as ET

ALGO_ID = "v2|rgb_white_pad24_x4_lanczos_unsharp1"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_V_NS = "urn:schemas-microsoft-com:vml"


def xml_plain_text(el: ET.Element) -> str:
    """Extract collapsed single-line text from OpenXML `<w:t>`, `<w:br>`, and `<w:tab>` nodes."""
    parts: list[str] = []
    for node in el.iter():
        tag = node.tag.split("}")[-1]
        if tag == "t" and node.text:
            parts.append(node.text.replace("\xa0", " "))
        elif tag in ("br", "tab"):
            parts.append(" ")
    return " ".join("".join(parts).split()).strip()


def xml_rids(el: ET.Element) -> list[str]:
    """Return ordered DrawingML `a:blip` and VML `v:imagedata` relationship IDs."""
    rids: list[str] = []
    for blip in el.findall(f".//{{{_A_NS}}}blip"):
        rid = blip.attrib.get(f"{{{_R_NS}}}embed")
        if rid and rid not in rids:
            rids.append(rid)
    for idata in el.findall(f".//{{{_V_NS}}}imagedata"):
        rid = idata.attrib.get(f"{{{_R_NS}}}id")
        if rid and rid not in rids:
            rids.append(rid)
    return rids


_FOOTNOTE_ROW_PREFIX_RE = re.compile(
    r"^(?:\*\*|_|\s)*(?:<sup\b[^>]*>\s*[0-9a-zA-Z\*†]+\)?\s*</sup>\s*|"
    r"CHÚ\s+THÍCH\b|CHÚ\s+DẪN\b|GHI\s+CHÚ\b|[1-9]\)\s+|(?:\([1-9a-zA-Z\*]+\))\s+|"
    r"(?:Các\s+)?ký\s+hiệu\s+trong\b)",
    re.IGNORECASE,
)
_ORDINAL_SEG_RE = re.compile(
    r"^(?:\(?[0-9]{1,3}\)?[\.\)]?|[a-zđ][\.\)]|[IVXLCDM]{1,5}[\.\)]?|STT|TT)$",
    re.IGNORECASE,
)
_QUANT_RATIO_RANGE_RE = re.compile(
    r"^(?:[+-]?\d+(?:[., ]\d+)*(?:\s*[\/÷–—\-±]\s*[+-]?\d+(?:[., ]\d+)*)?(?:\s*%)?|"
    r"Từ\s+[+-]?\d+(?:[.,]\d+)?\s+đến\s+[+-]?\d+(?:[.,]\d+)?(?:\s*%)?|"
    r"(?:≤|≥|<|>|\\le|\\ge)\s*[+-]?\d+(?:[.,]\d+)?)$",
    re.IGNORECASE,
)
_DASH_ONLY_RE = re.compile(r"^[-–—]$")
_STEEL_GRADE_RE = re.compile(r"^[A-Z]{1,5}\d{2,4}[A-Z0-9\-\/]*$")
_SINGLE_MATH_SYM_RE = re.compile(r"^\$?[A-Za-z\\][^\s$]{0,32}\$?$")
_CALLOUT_OR_CAT_PREFIX_RE = re.compile(r"^(?:[0-9]{1,2}|[A-ZĐ])\s*[\.\)\-–—]\s+\S")
_RARE_HALLUCINATION_CMD_RE = re.compile(
    r"\\(ddot|dddot|mathcal|mathfrak|mathbb|mathscr|breve|check)\b"
)
_GARBLED_SUBSCRIPT_RE = re.compile(r"_\{?[A-Za-z]+\s*,\s*[A-Za-z]+\s*,\s*\d+[A-Za-z]+\}?")
_MD_CELL_DIAG_RE = re.compile(r"!\[[^\]]*\]\(((?:\.\./)?figures/images/tbl_[^)\s]+)\)")
_CSV_CELL_DIAG_MARKER_RE = re.compile(
    r"(?<!!)\[Sơ\s+đồ:\s*((?:\.\./)?figures/images/tbl_[^\]\s]+)\]"
)
_TABLE_CAP_NUM_RE = re.compile(
    r"^(?:Bảng|BẢNG)\s+([A-Za-zĐđ]\s*-\s*\d+|[0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*(?:[\-–—:\.\(]|$)"
)
_DIAGRAM_HEADER_RE = re.compile(
    r"(?:sơ\s*đồ|hình\s*dạng|hình\s*dáng|hình\s*vẽ|minh\s*họa|biểu\s*đồ|"
    r"loại\s*tải\s*trọng|sơ\s*đồ\s*tải\s*trọng|cách\s*liên\s*kết|"
    r"dạng\s*liên\s*kết|dạng\s*cấu\s*tạo|dạng\s*đường\s*bao|"
    r"vị\s*trí\s*đặt|tiết\s*diện\s*ngang|yếu\s*tố\s*ảnh\s*hưởng|"
    r"đặc\s*điểm\s*liên\s*kết)",
    re.IGNORECASE,
)
_EXACT_TIET_DIEN_RE = re.compile(r"^(?:tiết\s*diện(?:\s*—\s*tiết\s*diện)?)$", re.IGNORECASE)
_FORMULA_COL_RE = re.compile(
    r"(?:^|—\s*)(?:giá\s*trị|hệ\s*số|các\s*hệ\s*số|công\s*thức|số\s*công\s*thức)\b",
    re.IGNORECASE,
)
_DIAGRAM_REFUSAL_CELL_RE = re.compile(
    r"(?:\*\(Hình\s+vẽ\s+kỹ\s+thuật\s*[—–-]\s*xem\s+PDF\s+gốc\)\*|"
    r"^\s*\[Sơ\s+đồ:\s*(?:\.\./)?figures/images/[^\]\s]+\]\s*$|"
    r"10\s*\\cdot\s*K\s*\\cdot\s*\\sqrt\{P\}\s*\\tag\{1\}|"
    r"\\text\{Hình\s+(?:ảnh|vẽ)\s+(?:kỹ\s+thuật|minh\s+họa)[^}]*\}|"
    r"this\s+image\s+is\s+a\s+diagram|text\s+inside\s+the\s+image|"
    r"không\s+chứa\s+công\s+thức|không\s+tìm\s+thấy\s+công\s+thức|"
    r"hình\s+ảnh\s+này\s+là\s+một\s+sơ\s+đồ|hình\s+ảnh\s+bạn\s+cung\s+cấp)",
    re.IGNORECASE,
)
_PLACEHOLDER_OR_COT_CELL_RE = re.compile(
    r"(?:\*\(Hình\s+vẽ\s+kỹ\s+thuật\s*[—–-]\s*xem\s+PDF\s+gốc\)\*|"
    r"\[Sơ\s+đồ:\s*(?:\.\./)?figures/images/|"
    r"10\s*\\cdot\s*K\s*\\cdot\s*\\sqrt\{P\}\s*\\tag\{1\}|"
    r"\\text\{Hình\s+(?:ảnh|vẽ)\s+(?:kỹ\s+thuật|minh\s+họa)[^}]*\}|"
    r"final\s+string\s+is|as\s+requested|delimiters|this\s+image\s+is\s+a\s+diagram|"
    r"text\s+inside\s+the\s+image|không\s+chứa\s+công\s+thức|không\s+tìm\s+thấy\s+công\s+thức|"
    r"hình\s+ảnh\s+bạn\s+cung\s+cấp|constructing\s+the\s+latex|final\s+construction)",
    re.IGNORECASE,
)


def classify_table_cell_media(
    col_header: str,
    row_header_col0: str = "",
    existing_cell_hint: str = "",
    *,
    has_explicit_diagram_col: bool = False,
) -> str:
    """Classify an embedded `<w:tc>` image as `'CELL_DIAGRAM'` or `'CELL_FORMULA'`."""
    ch = " ".join(unicodedata.normalize("NFC", col_header or "").split()).strip()
    rh = " ".join(unicodedata.normalize("NFC", row_header_col0 or "").split()).strip()
    if _FORMULA_COL_RE.search(ch):
        return "CELL_FORMULA"
    if _DIAGRAM_HEADER_RE.search(ch) or (
        _EXACT_TIET_DIEN_RE.match(ch) and not has_explicit_diagram_col
    ):
        return "CELL_DIAGRAM"
    if _DIAGRAM_HEADER_RE.search(rh):
        return "CELL_DIAGRAM"
    if existing_cell_hint and _DIAGRAM_REFUSAL_CELL_RE.search(existing_cell_hint):
        return "CELL_DIAGRAM"
    return "CELL_FORMULA"


def parse_caption_table_num(caption_txt: str) -> str | None:
    """Extract normalized table number (e.g. `D.5`, `F.1`) from a caption line."""
    m = _TABLE_CAP_NUM_RE.match(caption_txt.strip())
    return re.sub(r"\s*-\s*", ".", m.group(1)) if m else None


def table_slug_from_caption(caption_txt: str, fallback_idx: int) -> str:
    """Build deterministic snake_case table slug from caption or fallback index."""
    t_num = parse_caption_table_num(caption_txt)
    if not t_num:
        return f"t{fallback_idx:02d}"
    raw = t_num.lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
    return f"0{raw}" if raw.isdigit() and len(raw) == 1 else raw


def markdown_cell_to_csv_cell(cell_md: str) -> str:
    """Convert GFM cell diagram syntax `![Sơ đồ](...figures/images/tbl_*.png)` to CSV marker."""

    def _sub(m: re.Match[str]) -> str:
        rel = m.group(1).removeprefix("../").lstrip("./")
        return f"[Sơ đồ: {rel}]"

    return _MD_CELL_DIAG_RE.sub(_sub, cell_md)


def format_gfm_grid_for_md(grid: list[list[str]], rel_prefix: str) -> str:
    """Render canonical 2D grid into GFM pipe table, adjusting `figures/images/` prefix & `↳`."""
    if not grid:
        return ""

    def _norm_md_cell(raw_c: str) -> str:
        c = _CSV_CELL_DIAG_MARKER_RE.sub(
            lambda m: f"![Sơ đồ]({m.group(1).removeprefix('../')})", raw_c
        )
        return c.replace("../figures/images/", "figures/images/").replace(
            "figures/images/", f"{rel_prefix}figures/images/"
        )

    hdr = [_norm_md_cell(c) for c in grid[0]]
    sep = "| " + " | ".join(":---" for _ in hdr) + " |"
    body_lines: list[str] = []
    prev_diag_by_col: dict[int, str] = {}
    for row in grid[1:]:
        out_cells: list[str] = []
        for ci, cell in enumerate(row):
            adj = _norm_md_cell(cell)
            if "![Sơ đồ](" in adj:
                if prev_diag_by_col.get(ci) == adj:
                    out_cells.append("↳")
                else:
                    prev_diag_by_col[ci] = adj
                    out_cells.append(adj)
            else:
                prev_diag_by_col.pop(ci, None)
                out_cells.append(adj)
        body_lines.append("| " + " | ".join(out_cells) + " |")
    return "\n".join(["| " + " | ".join(hdr) + " |", sep, *body_lines]) + "\n"


def unique_json_headers(headers: list[str]) -> list[str]:
    """Return unique JSON row keys preserving every column without colliding with `_row_id`."""
    out: list[str] = []
    seen: dict[str, int] = {}
    for idx, raw in enumerate(headers):
        base = (raw or "").strip() or f"col_{idx + 1}"
        if base == "_row_id":
            base = "col__row_id"
        cnt = seen.get(base, 0) + 1
        seen[base] = cnt
        out.append(base if cnt == 1 else f"{base} ({cnt})")
    return out


def normalize_latex_nfc(latex: str) -> str:
    """Normalize LaTeX string to NFC with collapsed whitespace and stripped outer `$`."""
    s = unicodedata.normalize("NFC", latex or "").strip()
    if s.startswith("$$") and s.endswith("$$") and len(s) >= 4:
        s = s[2:-2].strip()
    elif s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1].strip()
    s = re.sub(r"\s*<!--.*?-->\s*", "", s)
    return " ".join(s.split())


def iter_raw_math_spans(content: str) -> list[tuple[str, int, str]]:
    """Scan raw Markdown/text left-to-right for `$$...$$` and `$...$` before inline backticks.

    Preserves indented variable-length fenced code blocks (` ``` ` / ` ~~~ `), literal escapes
    (`\\$`, `\\\\`, `` \\` ``), and unclosed literal backticks while preventing dual backticks
    inside `$...$` across table cells from masking CoT leaks.

    Args:
        content: Decoded Markdown or leaf cell text string.

    Returns:
        Ordered list of `(kind, start_line_no, inner_text)` where `kind` is `'display'` or
        `'inline'`, and unclosed math spans report `inner_text == '__UNCLOSED__'`.
    """
    spans: list[tuple[str, int, str]] = []
    n = len(content)
    i = 0
    line_no = 1
    in_fence: str | None = None

    while i < n:
        ch = content[i]
        at_line_start = i == 0 or content[i - 1] == "\n"
        if at_line_start:
            j = i
            while j < n and j - i < 3 and content[j] == " ":
                j += 1
            if j + 3 <= n and content[j] in ("`", "~") and content[j : j + 3] in ("```", "~~~"):
                fch = content[j]
                flen = 0
                while j + flen < n and content[j + flen] == fch:
                    flen += 1
                nl = content.find("\n", j + flen)
                rest = content[j + flen : n if nl == -1 else nl]
                toggled = False
                if in_fence is None:
                    if fch == "~" or "`" not in rest:
                        in_fence = fch * flen
                        toggled = True
                elif fch == in_fence[0] and flen >= len(in_fence) and rest.strip(" \t\r") == "":
                    in_fence = None
                    toggled = True
                if toggled:
                    if nl == -1:
                        break
                    line_no += 1
                    i = nl + 1
                    continue
        if in_fence is not None:
            if ch == "\n":
                line_no += 1
            i += 1
            continue
        if ch == "\\" and i + 1 < n and content[i + 1] in ("$", "\\", "`"):
            i += 2
            continue
        if ch == "`":
            tick_end = i
            while tick_end < n and content[tick_end] == "`":
                tick_end += 1
            ticks = content[i:tick_end]
            close_idx = content.find(ticks, tick_end)
            if close_idx != -1 and "\n" not in content[tick_end:close_idx]:
                i = close_idx + len(ticks)
                continue
            i = tick_end
            continue
        if content[i : i + 2] == "$$":
            start_ln = line_no
            k = i + 2
            close_idx = -1
            while k < n:
                if content[k] == "\\" and k + 1 < n and content[k + 1] in ("$", "\\"):
                    k += 2
                    continue
                if content[k : k + 2] == "$$":
                    close_idx = k
                    break
                k += 1
            if close_idx == -1:
                spans.append(("display", start_ln, "__UNCLOSED__"))
                i += 2
                continue
            inner = content[i + 2 : close_idx]
            spans.append(("display", start_ln, inner))
            line_no += inner.count("\n")
            i = close_idx + 2
            continue
        if ch == "$":
            start_ln = line_no
            k = i + 1
            close_idx = -1
            stopped_at_display = False
            while k < n:
                if content[k] == "\\" and k + 1 < n and content[k + 1] in ("$", "\\"):
                    k += 2
                    continue
                if content[k : k + 2] == "$$":
                    stopped_at_display = True
                    break
                if content[k] == "$":
                    close_idx = k
                    break
                k += 1
            if close_idx == -1:
                spans.append(("inline", start_ln, "__UNCLOSED__"))
                next_i = k if stopped_at_display else n
                line_no += content[i:next_i].count("\n")
                i = next_i
                continue
            inner = content[i + 1 : close_idx]
            spans.append(("inline", start_ln, inner))
            line_no += inner.count("\n")
            i = close_idx + 1
            continue
        if ch == "\n":
            line_no += 1
        i += 1
    return spans


def preprocess_formula_image_for_vit(img_bytes: bytes) -> tuple[bytes, int, int]:
    """Flatten transparency onto white RGB, pad 24px margin, and 4x Lanczos upscale micro-crops."""
    from PIL import Image, ImageFilter, ImageOps

    with Image.open(io.BytesIO(img_bytes)) as im:
        orig_w, orig_h = im.size
        if im.mode in ("P", "RGBA", "LA"):
            rgba = im.convert("RGBA")
            white_bg = Image.new("RGB", rgba.size, (255, 255, 255))
            white_bg.paste(rgba, mask=rgba.split()[-1])
            rgb = white_bg
        else:
            rgb = im.convert("RGB")

        if orig_h < 64 or orig_w < 120:
            rgb = rgb.resize((max(1, orig_w * 4), max(1, orig_h * 4)), Image.Resampling.LANCZOS)
            rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=2))

        padded = ImageOps.expand(rgb, border=24, fill=(255, 255, 255))
        buf = io.BytesIO()
        padded.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), orig_w, orig_h


def compute_v2_cache_key(raw_img_bytes: bytes, model_id: str, canonical_docx_ctx: str) -> str:
    """Compute deterministic v2 cache key binding raw image, preprocessor algo, model, and DOCX ctx."""
    norm_ctx = " ".join(unicodedata.normalize("NFC", canonical_docx_ctx or "").split())
    payload = (
        raw_img_bytes
        + b"|"
        + ALGO_ID.encode("utf-8")
        + b"|"
        + (model_id or "default").strip().encode("utf-8")
        + b"|"
        + norm_ctx.encode("utf-8")
    )
    return hashlib.sha256(payload).hexdigest()


def build_context_aware_vision_prompt(
    base_prompt: str,
    local_ctx: str = "",
    caption_ctx: str = "",
    doc_symbols: list[str] | None = None,
) -> str:
    """Build context-grounded Vision OCR prompt using pure DOCX `<w:t>` text and standard glossary."""
    ctx_lines: list[str] = []
    if caption_ctx.strip():
        ctx_lines.append(f"- Thuộc bảng/hình/mục: {caption_ctx.strip()[:160]}")
    if local_ctx.strip():
        ctx_lines.append(
            f'- Câu văn/ô chứa công thức này trong tài liệu gốc: "{local_ctx.strip()[:240]}"'
        )
    if doc_symbols:
        syms = ", ".join(doc_symbols[:45])
        ctx_lines.append(f"- Từ vựng ký hiệu chuẩn của tiêu chuẩn này: {syms}")
    if not ctx_lines:
        return base_prompt
    return (
        f"{base_prompt}\n\n"
        "Ngữ cảnh xác thực từ văn bản gốc (BẮT BUỘC đối chiếu để chọn đúng ký hiệu và chỉ số dưới, "
        "ví dụ phân biệt \\bar{\\sigma} với \\bar{\\varepsilon}, pr với pt, yL với yH, u,max):\n"
        + "\n".join(ctx_lines)
    )


def extract_symbol_vocabulary_from_texts(md_texts: list[str]) -> set[str]:
    """Extract canonical LaTeX commands and symbol tokens defined in `Ký hiệu` sections."""
    vocab: set[str] = set()
    in_glossary = False
    for text in md_texts:
        for ln in text.splitlines():
            s = ln.strip()
            if re.match(r"^#{1,4}\s+(?:\d+(?:\.\d+)*\s+)?Ký\s+hiệu\b", s, re.IGNORECASE):
                in_glossary = True
                continue
            if in_glossary and re.match(
                r"^#{1,3}\s+\d+(?:\.\d+)*\s+(?!Ký\s+hiệu)", s, re.IGNORECASE
            ):
                if not re.match(r"^#{1,4}\s+3\.2\.", s):
                    in_glossary = False
            if in_glossary:
                for cmd in re.findall(r"\\[A-Za-z]+", s):
                    vocab.add(cmd)
                for math_m in re.findall(r"\$([^$\n]{1,40})\$", s):
                    vocab.add(math_m.strip())
    return vocab


def audit_formula_symbol_consistency(
    latex: str,
    adjacent_gloss: str = "",
    doc_vocab: set[str] | None = None,
) -> list[str]:
    """Pure static check returning suspect reasons when a formula exhibits OCR hallucination traits."""
    reasons: list[str] = []
    if "SUSPECT_OCR_UNRESOLVED" in latex:
        reasons.append("unresolved_offline_vision_marker")
        return reasons

    norm = normalize_latex_nfc(latex)
    if not norm:
        return reasons
    vocab = doc_vocab or set()

    for m_cmd in _RARE_HALLUCINATION_CMD_RE.finditer(norm):
        cmd_tok = f"\\{m_cmd.group(1)}"
        if cmd_tok not in vocab:
            reasons.append(f"out_of_glossary_command:{cmd_tok}")

    if m_sub := _GARBLED_SUBSCRIPT_RE.search(norm):
        if m_sub.group(0) not in vocab:
            reasons.append(f"garbled_subscript:{m_sub.group(0)}")

    gloss_low = unicodedata.normalize("NFC", adjacent_gloss or "").lower().strip()
    if gloss_low.startswith("là ứng suất") and "=" in norm:
        if r"\ddot" in norm or not any(
            tok in norm for tok in (r"\sigma", r"\tau", "f", "R", "σ", "τ")
        ):
            reasons.append("lhs_mismatch_stress_gloss")
    elif gloss_low.startswith("là biến dạng") and "=" not in norm:
        if norm in (r"\mathcal{E}", "E") and "đàn hồi" not in gloss_low:
            reasons.append("symbol_mismatch_strain_gloss")
    return reasons


def is_footnote_leadin_row(cells: list[str]) -> bool:
    """Return True when a row is a single-span or leading-prefix table footnote/legend row."""
    non_empty = [c.strip() for c in cells if c.strip()]
    if not non_empty:
        return False
    if len(set(non_empty)) == 1 and _FOOTNOTE_ROW_PREFIX_RE.match(non_empty[0]):
        return True
    if len(cells) >= 2 and cells[0].strip() and all(not c.strip() for c in cells[1:]):
        return bool(_FOOTNOTE_ROW_PREFIX_RE.match(cells[0].strip()))
    return False


def _is_quant_or_grade_segment(seg: str) -> bool:
    cleaned = re.sub(r"</?(?:strong|b|em|i)>|\*\*", "", seg).strip()
    return bool(
        _QUANT_RATIO_RANGE_RE.fullmatch(cleaned)
        or _STEEL_GRADE_RE.fullmatch(cleaned)
        or _DASH_ONLY_RE.fullmatch(cleaned)
    )


def _is_non_ordinal_witness_column(segs: list[str], *, allow_math_sym: bool = False) -> bool:
    """Check Key 3: non-ordinal column whose K segments all full-match one homogeneous family."""
    cleaned = [re.sub(r"</?(?:strong|b|em|i)>|\*\*", "", s).strip() for s in segs]
    if all(_ORDINAL_SEG_RE.fullmatch(s) for s in cleaned):
        return False
    if all(s.isdigit() for s in cleaned):
        nums = [int(s) for s in cleaned]
        if nums == list(range(1, len(nums) + 1)):
            return False
    if all(_QUANT_RATIO_RANGE_RE.fullmatch(s) or _DASH_ONLY_RE.fullmatch(s) for s in cleaned):
        return any(_QUANT_RATIO_RANGE_RE.fullmatch(s) for s in cleaned)
    if all(_STEEL_GRADE_RE.fullmatch(s) for s in cleaned):
        return True
    if allow_math_sym and all(
        _SINGLE_MATH_SYM_RE.fullmatch(s) and not _ORDINAL_SEG_RE.fullmatch(s) for s in cleaned
    ):
        return True
    return False


def _parse_strict_float(val: str) -> float | None:
    s = re.sub(r"</?(?:strong|b|em|i)>|\*\*", "", val).strip().replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", s):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _expand_half_rows(
    half_rows: list[list[str]],
    vmerge_cont_flags: list[bool] | None,
    other_half_rows: list[list[str]],
) -> tuple[bool, list[list[str]]]:
    """Validate equal `<br>` counts per half-row, deduplicate vMerge-repeated blocks, and unstack."""
    out: list[list[str]] = []
    for r_i, h_row in enumerate(half_rows):
        if not any(c.strip() for c in h_row):
            continue
        if (
            vmerge_cont_flags is not None
            and r_i < len(vmerge_cont_flags)
            and vmerge_cont_flags[r_i]
        ):
            continue
        split_cols = [
            [seg.strip() for seg in re.split(r"<br\s*/?>|\n", c) if seg.strip()] for c in h_row
        ]
        if any(not col for col in split_cols):
            return False, []
        k_len = len(split_cols[0])
        if any(len(col) != k_len for col in split_cols):
            return False, []
        if (
            vmerge_cont_flags is None
            and r_i > 0
            and k_len >= 3
            and h_row == half_rows[r_i - 1]
            and other_half_rows[r_i] != other_half_rows[r_i - 1]
        ):
            continue
        for sub_i in range(k_len):
            out.append([split_cols[c_i][sub_i] for c_i in range(len(split_cols))])
    return bool(out), out


def unfold_two_up_parallel_table(
    headers: list[str],
    data_rows: list[list[str]],
    *,
    dom_left_vmerge_cont: list[bool] | None = None,
    dom_right_vmerge_cont: list[bool] | None = None,
) -> tuple[bool, list[str], list[list[str]]]:
    """Unfold symmetrical `2M`-column continuation lookup tables (`Bảng D.1`) into `M` columns.

    Enforces 5 lossless guards: (1) even `2M` (`M >= 2`) & exact normalized half-headers;
    (2) equal `<br>` counts within each half-row; (3) half-row deduplication ONLY on `vMerge`;
    (4) strictly monotonic & disjoint numeric lookup keys (`max(left) < min(right)` or mirror);
    (5) all non-key value cells match quantitative/dash grammar.
    """
    n_cols = len(headers)
    if n_cols < 4 or n_cols % 2 != 0:
        return False, headers, data_rows
    m_half = n_cols // 2
    norm_hdrs = [" ".join(unicodedata.normalize("NFC", h).split()) for h in headers]
    if norm_hdrs[:m_half] != norm_hdrs[m_half:]:
        return False, headers, data_rows

    clean_rows = [
        r
        for r in data_rows
        if len(r) == n_cols and any(c.strip() for c in r) and not is_footnote_leadin_row(r)
    ]
    if not clean_rows:
        return False, headers, data_rows

    left_raw = [r[:m_half] for r in clean_rows]
    right_raw = [r[m_half:] for r in clean_rows]
    ok_l, left_exp = _expand_half_rows(left_raw, dom_left_vmerge_cont, right_raw)
    ok_r, right_exp = _expand_half_rows(right_raw, dom_right_vmerge_cont, left_raw)
    if not (ok_l and ok_r) or len(left_exp) < 2 or len(right_exp) < 2:
        return False, headers, data_rows

    left_keys = [_parse_strict_float(r[0]) for r in left_exp]
    right_keys = [_parse_strict_float(r[0]) for r in right_exp]
    if any(k is None for k in left_keys) or any(k is None for k in right_keys):
        return False, headers, data_rows
    lk = [k for k in left_keys if k is not None]
    rk = [k for k in right_keys if k is not None]

    asc = all(lk[i] < lk[i + 1] for i in range(len(lk) - 1)) and all(
        rk[i] < rk[i + 1] for i in range(len(rk) - 1)
    )
    desc = all(lk[i] > lk[i + 1] for i in range(len(lk) - 1)) and all(
        rk[i] > rk[i + 1] for i in range(len(rk) - 1)
    )
    if asc and not (max(lk) < min(rk)):
        return False, headers, data_rows
    if desc and not (min(lk) > max(rk)):
        return False, headers, data_rows
    if not (asc or desc):
        return False, headers, data_rows

    for sub_r in left_exp + right_exp:
        if any(not _is_quant_or_grade_segment(cell) for cell in sub_r[1:]):
            return False, headers, data_rows

    return True, headers[:m_half], left_exp + right_exp


def _row_passes_one_to_k_keys(
    split_cols: list[list[str]],
    dom_check: tuple[list[int], list[int]] | None = None,
) -> tuple[bool, list[list[str]], bool]:
    """Evaluate strict full-segment quantitative grammar for `1-to-K` grouped numeric rows."""
    n_cols = len(split_cols)
    g_lead = 0
    while g_lead < n_cols and len(split_cols[g_lead]) == 1:
        g_lead += 1
    if g_lead == 0 or n_cols - g_lead < 2:
        return False, [], False

    k_len = len(split_cols[g_lead])
    if k_len < 4 or any(len(col) != k_len for col in split_cols[g_lead:]):
        return False, [], False

    for col in split_cols[g_lead:]:
        if not all(_is_quant_or_grade_segment(seg) for seg in col):
            return False, [], False

    witness_cols = sum(1 for col in split_cols[g_lead:] if _is_non_ordinal_witness_column(col))
    if witness_cols == 0:
        return False, [], False

    if dom_check is not None:
        p_counts, br_counts = dom_check
        if any(b > 0 for b in br_counts):
            return False, [], True
        if len(p_counts) == n_cols and (
            any(pc != 1 for pc in p_counts[:g_lead]) or any(pc != k_len for pc in p_counts[g_lead:])
        ):
            return False, [], True

    expanded = [
        [
            *(split_cols[c][0] for c in range(g_lead)),
            *(split_cols[c][r] for c in range(g_lead, n_cols)),
        ]
        for r in range(k_len)
    ]
    return True, expanded, False


def _row_passes_text_keys(
    row_cells: list[str],
    *,
    is_uncaptioned_glossary: bool = False,
    dom_check: tuple[list[int], list[int]] | None = None,
) -> tuple[bool, list[list[str]], bool]:
    """Evaluate `K-to-K` (Keys 3 & 4) or strict `1-to-K` grouped quantitative expansion."""
    if len(row_cells) < 2 or is_footnote_leadin_row(row_cells):
        return False, [], False
    split_cols = [
        [seg.strip() for seg in re.split(r"<br\s*/?>|\n", cell) if seg.strip()]
        for cell in row_cells
    ]
    if any(not col for col in split_cols):
        return False, [], False

    k_len = len(split_cols[0])
    if k_len == 1 and not is_uncaptioned_glossary:
        return _row_passes_one_to_k_keys(split_cols, dom_check=dom_check)

    if k_len < 3 or any(len(col) != k_len for col in split_cols):
        return False, [], False

    witness_cols = sum(
        1
        for c_idx, col in enumerate(split_cols)
        if _is_non_ordinal_witness_column(
            col, allow_math_sym=(is_uncaptioned_glossary and len(split_cols) == 2 and c_idx == 0)
        )
    )
    if witness_cols == 0:
        return False, [], False

    for c_idx, col in enumerate(split_cols):
        is_glossary_def_col = is_uncaptioned_glossary and len(split_cols) == 2 and c_idx == 1
        for seg_idx, seg in enumerate(col):
            plain = re.sub(r"\$[^$]*\$|<[^>]+>|\*\*", "", seg).strip()
            if _CALLOUT_OR_CAT_PREFIX_RE.match(seg):
                return False, [], False
            if is_glossary_def_col:
                continue
            if re.search(r"[:;]\s+\S", plain):
                return False, [], False
            words = [w for w in plain.split() if re.search(r"[A-Za-zÀ-ỹĐđ]", w)]
            if len(words) >= 4 and witness_cols < 2:
                return False, [], False
            if seg_idx > 0:
                prev_plain = re.sub(r"\$[^$]*\$|<[^>]+>|\*\*", "", col[seg_idx - 1]).strip()
                if (
                    prev_plain
                    and plain
                    and prev_plain[-1].islower()
                    and plain[0].islower()
                    and witness_cols < 2
                ):
                    return False, [], False

    if dom_check is not None:
        p_counts, br_counts = dom_check
        if any(b > 0 for b in br_counts) or any(pc != k_len for pc in p_counts):
            return False, [], True

    expanded_rows = [[split_cols[c][r] for c in range(len(split_cols))] for r in range(k_len)]
    return True, expanded_rows, False


def can_safely_expand_stacked_table(
    data_rows: list[list[str]],
    *,
    is_uncaptioned_glossary: bool = False,
    dom_tr_checks: list[tuple[list[int], list[int]]] | None = None,
    exempt_row_indices: set[int] | None = None,
) -> tuple[bool, list[list[str]], list[int]]:
    """Evaluate 4-Key `K-to-K` and full-grammar `1-to-K` predicates on `data_rows`.

    Args:
        data_rows: Table data rows excluding header hierarchy and footnote rows.
        is_uncaptioned_glossary: True ONLY for 2-column uncaptioned `Ký hiệu` symbol tables.
        dom_tr_checks: Optional per-data-row `(w_p_counts_per_tc, w_br_counts_per_tc)` from DOCX.
        exempt_row_indices: Optional set of 0-based `clean_data` row indices exempted via
            `keep_soft_br_rows` in `tables_catalog.json` (checked per row rather than skipping file).

    Returns:
        `(should_expand, expanded_data_rows, keep_soft_br_row_indices)`
    """
    paired_clean = [
        (
            r,
            dom_tr_checks[orig_idx]
            if dom_tr_checks is not None and orig_idx < len(dom_tr_checks)
            else None,
        )
        for orig_idx, r in enumerate(data_rows)
        if any(c.strip() for c in r) and not is_footnote_leadin_row(r)
    ]
    if not paired_clean:
        return False, data_rows, []

    exempt = exempt_row_indices or set()
    active_indices = [idx for idx in range(len(paired_clean)) if idx not in exempt]
    if not active_indices:
        return False, data_rows, sorted(exempt)

    per_row_expanded: list[list[str]] = []
    keep_soft_br: list[int] = []
    expanded_any = False

    for r_idx, (row, dom_chk) in enumerate(paired_clean):
        if r_idx in exempt:
            per_row_expanded.append(row)
            continue
        ok_text, exp_rows, soft_br = _row_passes_text_keys(
            row, is_uncaptioned_glossary=is_uncaptioned_glossary, dom_check=dom_chk
        )
        if soft_br:
            keep_soft_br.append(r_idx)
            per_row_expanded.append(row)
            continue
        if not ok_text:
            return False, data_rows, []
        per_row_expanded.extend(exp_rows)
        if len(exp_rows) > 1:
            expanded_any = True

    if keep_soft_br:
        return False, data_rows, keep_soft_br
    return expanded_any, per_row_expanded, []
