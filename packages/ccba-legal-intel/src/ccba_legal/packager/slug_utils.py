"""Slug generation and path sanitization utilities (OKF v2.5 Pure ASCII)."""

from __future__ import annotations

import re
import unicodedata


def sanitize_slug(text: str, max_len: int = 60) -> str:
    """Create a deterministic pure-ASCII slug (`^[a-z0-9_]+$`) from Vietnamese text.

    Args:
        text: Input title, code, or URL string (NFC or NFD).
        max_len: Maximum character length of returned slug.

    Returns:
        Lowercase ASCII slug matching `^[a-z0-9_]+$` (fallback `'item'`).
    """
    norm = unicodedata.normalize("NFC", text).lower()
    norm = norm.replace("đ", "d").replace("/", " ").replace("\\", " ").replace(".", " ")
    decomposed = unicodedata.normalize("NFKD", norm)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9]+", "_", ascii_only).strip("_")
    if len(cleaned) > max_len:
        cut = cleaned[:max_len].rstrip("_")
        last_sep = cut.rfind("_")
        if last_sep >= max_len // 2:
            cut = cut[:last_sep].rstrip("_")
        cleaned = cut
    return cleaned or "item"
