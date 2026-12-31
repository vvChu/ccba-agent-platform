"""Deterministic OpenXML `<w:sym>` Symbol-to-Unicode Decoder & Signature Frame Guard (OKF v2.5).

Single Source of Truth (SSOT) replacing fragmented symbol maps across `docx_sanitizer.py`
and `run_renderer.py`. Decodes Adobe Symbol, Wingdings 2, and Word PUA `0xF020..0xF0FF`
glyphs into canonical Unicode NFC `<w:t>` runs in-place before downstream table, clause,
footnote, and template extractors read the OpenXML DOM.
"""

from __future__ import annotations

import re

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
QN_W_SYM = f"{{{W_NS}}}sym"
QN_W_T = f"{{{W_NS}}}t"
QN_W_FONT = f"{{{W_NS}}}font"
QN_W_CHAR = f"{{{W_NS}}}char"
QN_XML_SPACE = f"{{{XML_NS}}}space"

# Adobe Symbol font byte (0x20..0xFF) -> Unicode NFC mapping (covers both 0x00XX and PUA 0xF0XX)
_SYMBOL_BYTE_MAP: dict[int, str] = {
    0x20: " ",
    0x22: "∀",
    0x24: "∃",
    0x27: "∋",
    0x2A: "∗",
    0x2B: "+",
    0x2D: "−",
    0x3D: "=",
    0x40: "≅",
    0x41: "Α",
    0x42: "Β",
    0x43: "Χ",
    0x44: "Δ",
    0x45: "Ε",
    0x46: "Φ",
    0x47: "Γ",
    0x48: "Η",
    0x49: "Ι",
    0x4A: "ϑ",
    0x4B: "Κ",
    0x4C: "Λ",
    0x4D: "Μ",
    0x4E: "Ν",
    0x4F: "Ο",
    0x50: "Π",
    0x51: "Θ",
    0x52: "Ρ",
    0x53: "Σ",
    0x54: "Τ",
    0x55: "Υ",
    0x56: "ς",
    0x57: "Ω",
    0x58: "Ξ",
    0x59: "Ψ",
    0x5A: "Ζ",
    0x5C: "∴",
    0x5E: "⊥",
    0x61: "α",
    0x62: "β",
    0x63: "χ",
    0x64: "δ",
    0x65: "ε",
    0x66: "φ",
    0x67: "γ",
    0x68: "η",
    0x69: "ι",
    0x6A: "ϕ",
    0x6B: "κ",
    0x6C: "λ",
    0x6D: "μ",
    0x6E: "ν",
    0x6F: "ο",
    0x70: "π",
    0x71: "θ",
    0x72: "ρ",
    0x73: "σ",
    0x74: "τ",
    0x75: "υ",
    0x76: "ϖ",
    0x77: "ω",
    0x78: "ξ",
    0x79: "ψ",
    0x7A: "ζ",
    0x7E: "∼",
    0xA3: "≤",
    0xA4: "⁄",
    0xA5: "∞",
    0xA6: "ƒ",
    0xAB: "↔",
    0xAC: "←",
    0xAD: "↑",
    0xAE: "→",
    0xAF: "↓",
    0xB0: "°",
    0xB1: "±",
    0xB2: "″",
    0xB3: "≥",
    0xB4: "×",
    0xB5: "∝",
    0xB6: "∂",
    0xB7: "·",
    0xB8: "÷",
    0xB9: "≠",
    0xBA: "≡",
    0xBB: "≈",
    0xBC: "…",
    0xC5: "⊗",
    0xC6: "⊕",
    0xC7: "∅",
    0xC8: "∩",
    0xC9: "∪",
    0xCA: "⊃",
    0xCB: "⊇",
    0xCC: "⊄",
    0xCD: "⊂",
    0xCE: "⊆",
    0xCF: "∈",
    0xD0: "∉",
    0xD1: "∠",
    0xD2: "∇",
    0xD5: "∏",
    0xD6: "√",
    0xD7: "⋅",
    0xD8: "¬",
    0xD9: "∧",
    0xDA: "∨",
    0xDB: "⇔",
    0xDC: "⇐",
    0xDD: "⇑",
    0xDE: "⇒",
    0xDF: "⇓",
    0xE5: "∑",
    0xF2: "∫",
}

_WINGDINGS2_BYTE_MAP: dict[int, str] = {
    0x20: " ",
    0x50: "✓",
    0x51: "✗",
    0x52: "☑",
    0x53: "☒",
    0xA3: "☐",
    0xA4: "■",
    0xA5: "□",
    0x97: "●",
    0x98: "○",
}

_SIG_BLOCK_PAT = re.compile(
    r"(?:người\s+lập|người\s+chủ\s+trì|người\s+kiểm\s+tra|"
    r"ký,\s*(?:ghi\s+rõ\s+)?họ\s+tên|ký\s+tên,\s*đóng\s+dấu|"
    r"thủ\s+trưởng\s+đơn\s+vị|đại\s+diện\s+hợp\s+pháp)",
    re.IGNORECASE,
)


def decode_sym_char(font: str | None, char_hex: str | None) -> str:
    """Decode a `<w:sym w:font="..." w:char="..."/>` pair to canonical Unicode NFC text.

    Args:
        font: OpenXML font name attribute (e.g. ``"Symbol"``, ``"Wingdings 2"``, ``"Arial"``).
        char_hex: Hexadecimal character code string (e.g. ``"F06D"``, ``"00B0"``).

    Returns:
        Decoded Unicode string, or empty string if unmapped/invalid.
    """
    if not char_hex:
        return ""
    cleaned = char_hex.strip().upper().removeprefix("0X")
    try:
        code = int(cleaned, 16)
    except ValueError:
        return ""

    low_byte = code & 0xFF
    is_pua = 0xF000 <= code <= 0xF0FF
    font_low = (font or "").strip().lower()

    if "wingdings 2" in font_low:
        return _WINGDINGS2_BYTE_MAP.get(low_byte, "")

    if "symbol" in font_low or is_pua:
        if low_byte in _SYMBOL_BYTE_MAP:
            return _SYMBOL_BYTE_MAP[low_byte]
        if is_pua and 0x20 <= low_byte <= 0x7E:
            return chr(low_byte)
        return ""

    if 0x20 <= code <= 0xFFFF and not (0xE000 <= code <= 0xF8FF):
        return chr(code)
    return ""


def decode_symbol_font_text(raw_t: str) -> str:
    """Decode ASCII/PUA characters inside a `Symbol`-font `<w:t>` run without double-decoding."""
    out_chars: list[str] = []
    for ch in raw_t:
        cp = ord(ch)
        if cp > 0xFF and not (0xF020 <= cp <= 0xF0FF):
            out_chars.append(ch)
            continue
        b = cp & 0xFF
        if b == 0x60:
            out_chars.append("")
        elif b in _SYMBOL_BYTE_MAP:
            out_chars.append(_SYMBOL_BYTE_MAP[b])
        else:
            out_chars.append(ch)
    return "".join(out_chars)


def decode_openxml_sym_nodes(root: etree._Element) -> int:
    """Replace every `<w:sym>` element in-place with a canonical `<w:t>` node.

    Removing `<w:sym>` after in-place replacement ensures downstream renderers
    (such as `run_renderer.py`) never double-emit symbols on sanitized DOM trees.

    Args:
        root: Parsed `word/document.xml` root element.

    Returns:
        Number of `<w:sym>` elements decoded and replaced.
    """
    replaced = 0
    # Pass 1: Decode `<w:r>` runs styled with `w:rFonts w:ascii="Symbol"` / `w:hAnsi="Symbol"`
    # BEFORE replacing `<w:sym>` nodes so newly-inserted Unicode `<w:t>` glyphs can never be
    # double-decoded (COND-2). Also guard `ord(ch)` to ASCII/Latin-1 or Word PUA `0xF020..0xF0FF`.
    qn_r = f"{{{W_NS}}}r"
    qn_rpr = f"{{{W_NS}}}rPr"
    qn_rfonts = f"{{{W_NS}}}rFonts"
    qn_ascii = f"{{{W_NS}}}ascii"
    qn_hansi = f"{{{W_NS}}}hAnsi"
    for r_el in list(root.iter(qn_r)):
        rpr = r_el.find(qn_rpr)
        if rpr is None:
            continue
        rfonts = rpr.find(qn_rfonts)
        if rfonts is None:
            continue
        f_ascii = (rfonts.get(qn_ascii) or "").strip().lower()
        f_hansi = (rfonts.get(qn_hansi) or "").strip().lower()
        if f_ascii != "symbol" and f_hansi != "symbol":
            continue
        for t_el in r_el.findall(QN_W_T):
            raw_t = t_el.text or ""
            if not raw_t:
                continue
            new_t = decode_symbol_font_text(raw_t)
            if new_t != raw_t:
                t_el.text = new_t
                t_el.set(QN_XML_SPACE, "preserve")
                replaced += 1
        if f_ascii == "symbol":
            rfonts.attrib.pop(qn_ascii, None)
        if f_hansi == "symbol":
            rfonts.attrib.pop(qn_hansi, None)

    # Pass 2: Replace every `<w:sym>` element in-place with a canonical Unicode `<w:t>` node
    for sym_el in list(root.iter(QN_W_SYM)):
        parent = sym_el.getparent()
        if parent is None:
            continue
        decoded = decode_sym_char(sym_el.get(QN_W_FONT), sym_el.get(QN_W_CHAR))
        idx = parent.index(sym_el)
        if decoded:
            t_el = etree.Element(QN_W_T)
            t_el.text = decoded
            t_el.set(QN_XML_SPACE, "preserve")
            parent.insert(idx, t_el)
            replaced += 1
        parent.remove(sym_el)
    return replaced


def is_signature_block_table_v25(
    tbl_text: str, rows_cnt: int, cols_cnt: int, num_density: float
) -> bool:
    """Return True for 1–3 row non-numeric signature layout frames (`NGƯỜI LẬP | NGƯỜI CHỦ TRÌ`)."""
    if rows_cnt > 3 or cols_cnt > 3 or num_density >= 0.12:
        return False
    low = " ".join((tbl_text or "").lower().split())
    if not low or len(low) > 260:
        return False
    return bool(_SIG_BLOCK_PAT.search(low))


__all__ = [
    "decode_openxml_sym_nodes",
    "decode_sym_char",
    "is_signature_block_table_v25",
]
