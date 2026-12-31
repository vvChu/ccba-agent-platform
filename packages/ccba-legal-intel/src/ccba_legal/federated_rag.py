"""Federated Legal Ground-Truth Query Engine.

Hybrid Search combining BM25 (keyword) + Embedding (semantic, optional)
+ Reciprocal Rank Fusion over OKF v2.4 legal knowledge bundles.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from ccba_legal._rag_surrogates import (
    ASSET_INTENT_KEYWORDS as _ASSET_INTENT_KEYWORDS,
)
from ccba_legal._rag_surrogates import (
    build_bundle_surrogate_chunks,
)

logger = logging.getLogger(__name__)


class FederatedLegalEngine:
    """Federated Legal Ground-Truth Query Engine (ADR 0049, ADR 0010).

    Hybrid Search combining BM25 + Embedding (optional) + RRF Fusion
    on OKF v2.4 legal knowledge corpus with configurable paths.
    """

    def __init__(
        self,
        corpus_paths: list[Path] | None = None,
        registry_path: Path | None = None,
        embedding_enabled: bool = True,
        embed_timeout: float | None = None,
    ) -> None:
        """Initialize the engine."""
        self._corpus_paths: list[Path] = corpus_paths or []
        self._registry_path: Path | None = registry_path
        self._embedding_enabled: bool = embedding_enabled
        if embed_timeout is not None:
            self._embed_timeout = embed_timeout
        else:
            env_val = os.getenv("CCBA_EMBED_TIMEOUT")
            try:
                self._embed_timeout = float(env_val) if env_val else 10.0
            except (ValueError, TypeError):
                self._embed_timeout = 10.0
        self._chunks: list[dict[str, Any]] = []
        self._bm25_index: Any | None = None
        self._embedding_matrix: Any | None = None
        self._corpus_hash: str = ""

        resolved_paths = self._resolve_corpus_paths()
        if not resolved_paths:
            logger.warning("No corpus paths resolved. Corpus will be empty.")
            return

        self._corpus_paths = resolved_paths
        self._load_corpus()

        if self._chunks:
            self._build_bm25_index()
            if self._embedding_enabled:
                self._build_embedding_index()

    def _resolve_corpus_paths(self) -> list[Path]:
        """Resolve corpus paths from environment, master discovery, or auto-discovery."""
        env_paths = os.environ.get("CCBA_LEGAL_CORPUS_PATH")
        if env_paths:
            separator = ";" if os.name == "nt" else ":"
            raw = [Path(p) for p in env_paths.split(separator) if p.strip()]
            return self._expand_bundle_dirs(raw)

        if self._corpus_paths:
            return self._expand_bundle_dirs(self._corpus_paths)

        # 1. Local Spoke discovery: scan upward from current working directory
        cwd = Path.cwd().resolve()
        for parent in [cwd] + list(cwd.parents):
            for cand_rel in [".md/legal_docs", "legal_docs"]:
                candidate = parent / cand_rel
                if candidate.is_dir():
                    bundles = self._expand_bundle_dirs([candidate])
                    if bundles:
                        return bundles

        # 2. Master registry discovery (Spoke Tri thức gốc)
        try:
            from ccba_legal.registry import discover_master_registry_path

            master_reg = discover_master_registry_path()
            if master_reg and master_reg.exists():
                candidates: list[Path] = []
                reg_parent = master_reg.parent
                candidates.append(reg_parent / "legal_docs")
                candidates.append(reg_parent / ".md" / "legal_docs")
                if reg_parent.name == "data" and reg_parent.parent.name == ".md":
                    project_root = reg_parent.parent.parent
                    candidates.append(project_root / "legal_docs")
                    candidates.append(project_root / ".md" / "legal_docs")

                for cand in candidates:
                    if cand.is_dir():
                        bundles = self._expand_bundle_dirs([cand])
                        if bundles:
                            return bundles
        except Exception:
            pass

        # 3. Fallback: scan upward from library file location
        lib_root = Path(__file__).resolve()
        for parent in lib_root.parents:
            for cand_rel in [".md/legal_docs", "legal_docs"]:
                candidate = parent / cand_rel
                if candidate.is_dir():
                    bundles = self._expand_bundle_dirs([candidate])
                    if bundles:
                        return bundles
        return []

    @staticmethod
    def _expand_bundle_dirs(paths: list[Path]) -> list[Path]:
        """Expand parent directories into individual bundle subdirectories."""
        bundles: list[Path] = []
        for p in paths:
            if not p.is_dir():
                continue
            if (p / "metadata.yaml").exists():
                bundles.append(p)
                continue
            # Recursive scan for any bundle folder containing metadata.yaml
            for meta_file in sorted(p.rglob("metadata.yaml")):
                bundles.append(meta_file.parent)

        # Remove duplicates while preserving order
        seen: set[Path] = set()
        unique_bundles: list[Path] = []
        for b in bundles:
            resolved = b.resolve()
            if resolved not in seen:
                seen.add(resolved)
                unique_bundles.append(b)
        return unique_bundles

    def _load_corpus(self) -> None:
        """Load corpus chunks from bundles."""
        import yaml

        hash_records: list[str] = []
        for bundle_dir in self._corpus_paths:
            if bundle_dir.is_symlink():
                continue
            meta_path = bundle_dir / "metadata.yaml"
            clauses_path = bundle_dir / "clauses.json"

            if (
                meta_path.is_symlink()
                or clauses_path.is_symlink()
                or not meta_path.is_file()
                or not clauses_path.is_file()
            ):
                continue

            try:
                bundle_resolved = bundle_dir.resolve()
                if not meta_path.resolve().is_relative_to(
                    bundle_resolved
                ) or not clauses_path.resolve().is_relative_to(bundle_resolved):
                    continue
                with meta_path.open("r", encoding="utf-8") as f:
                    meta = yaml.safe_load(f) or {}
                with clauses_path.open("r", encoding="utf-8") as f:
                    clauses = json.load(f)

                md_files = sorted(
                    (
                        p
                        for p in bundle_dir.glob("*.md")
                        if not p.is_symlink()
                        and not p.name.startswith("dead_ends")
                        and p.name not in ("index.md", "log.md", "bang_so_sanh_thay_doi.md")
                        and p.resolve().is_relative_to(bundle_resolved)
                    ),
                    key=lambda p: p.name,
                )
                if not md_files:
                    continue

                file_lines_cache: dict[str, list[str] | None] = {}
                default_rel = md_files[0].name
                with md_files[0].open("r", encoding="utf-8") as f:
                    file_lines_cache[default_rel] = f.readlines()

                doc_id = meta.get("doc_id") or meta.get("id") or bundle_dir.name
                citation_url = meta.get("source_url", "")
                doc_status = meta.get("status", "unknown")
                raw_territory = meta.get("territory") or meta.get("territorial_jurisdiction")
                if not raw_territory:
                    raw_territory = "VN-HN" if str(doc_id).startswith("vn_hn_") else "VN"
                territory = str(raw_territory)
                effective_date = str(meta.get("effective_date", "")).strip()
                expiration_date = str(meta.get("expiration_date", "")).strip()
                hierarchy_level = str(
                    meta.get("hierarchy_level", "provincial" if territory != "VN" else "national")
                )

                for clause in clauses:
                    src_rel = str(clause.get("source_file") or default_rel).replace("\\", "/")
                    if src_rel not in file_lines_cache:
                        if ".." in src_rel or src_rel.startswith("/"):
                            file_lines_cache[src_rel] = None
                        else:
                            cand_md = bundle_dir / src_rel
                            has_sym_part = False
                            cur_p = bundle_dir
                            for part in Path(src_rel).parts:
                                cur_p = cur_p / part
                                if cur_p.is_symlink():
                                    has_sym_part = True
                                    break
                            if (
                                not has_sym_part
                                and cand_md.is_file()
                                and cand_md.resolve().is_relative_to(bundle_resolved)
                            ):
                                file_lines_cache[src_rel] = cand_md.read_text(
                                    encoding="utf-8"
                                ).splitlines(keepends=True)
                            else:
                                file_lines_cache[src_rel] = None
                    md_lines = file_lines_cache[src_rel]
                    if md_lines is None:
                        continue

                    raw_start = clause.get("line_start")
                    raw_end = clause.get("line_end")
                    line_start = max(
                        0, (raw_start if isinstance(raw_start, int) and raw_start > 0 else 1) - 1
                    )
                    line_end = max(
                        line_start + 1,
                        raw_end
                        if isinstance(raw_end, int) and raw_end > line_start
                        else line_start + 1,
                    )
                    raw_text = "".join(md_lines[line_start:line_end]).strip()
                    if (
                        not raw_text
                        or (raw_text.startswith("<a id=") and raw_text.endswith("></a>"))
                        or not re.sub(r"<a\s+[^>]*>.*?</a>", "", raw_text, flags=re.DOTALL).strip()
                    ):
                        raw_text = clause.get("title") or clause.get("clause_id", "")

                    breadcrumb = str(clause.get("breadcrumb") or "").strip()
                    text = f"[NGỮ CẢNH: {breadcrumb}]\n{raw_text}" if breadcrumb else raw_text

                    self._chunks.append(
                        {
                            "chunk_type": "clause",
                            "asset_id": clause.get("clause_id", ""),
                            "clause_id": clause.get("clause_id", ""),
                            "document_id": doc_id,
                            "article_num": clause.get("title", ""),
                            "title": clause.get("title", ""),
                            "breadcrumb": breadcrumb,
                            "pdf_page_start": clause.get("pdf_page_start"),
                            "pdf_page_end": clause.get("pdf_page_end"),
                            "text": text,
                            "citation_url": citation_url,
                            "status": doc_status,
                            "effective_date": effective_date,
                            "expiration_date": expiration_date,
                            "domain": meta.get("category", ""),
                            "territory": territory,
                            "hierarchy_level": hierarchy_level,
                        }
                    )
                    hash_records.append(f"clause\x1f{text}")

                sur_chunks, sur_hashes = build_bundle_surrogate_chunks(
                    bundle_dir,
                    bundle_resolved,
                    {
                        "doc_id": str(doc_id),
                        "common": {
                            "citation_url": citation_url,
                            "status": doc_status,
                            "effective_date": effective_date,
                            "expiration_date": expiration_date,
                            "domain": meta.get("category", ""),
                            "territory": territory,
                            "hierarchy_level": hierarchy_level,
                        },
                    },
                )
                self._chunks.extend(sur_chunks)
                hash_records.extend(sur_hashes)
            except Exception as e:
                logger.error("Error loading bundle %s: %s", bundle_dir, e)

        self._corpus_hash = hashlib.sha256("\x1e".join(hash_records).encode("utf-8")).hexdigest()

    def _tokenize(self, text: str) -> list[str]:
        """Tokenize text into unigrams and bigrams."""
        tokens = text.lower().split()
        bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        return tokens + bigrams

    def _build_bm25_index(self) -> None:
        """Build the BM25 index."""
        try:
            from rank_bm25 import BM25Okapi  # type: ignore[import-untyped]

            tokenized_corpus = [self._tokenize(c["text"]) for c in self._chunks]
            self._bm25_index = BM25Okapi(tokenized_corpus)
        except ImportError:
            logger.warning("rank_bm25 is not installed. BM25 search will be disabled.")
            self._bm25_index = None

    def _build_embedding_index(self) -> None:
        """Build or load the embedding index."""
        try:
            import numpy as np

            from ccba_ai import AIClient
        except ImportError:
            self._embedding_matrix = None
            return

        try:
            texts = [c["text"] for c in self._chunks]
            cache_dir = Path(os.environ.get("CCBA_RAG_CACHE_DIR", ".rag_cache"))
            cache_path = cache_dir / "legal_corpus_bge_m3_v1.npy"

            if cache_path.exists():
                matrix = np.load(str(cache_path), allow_pickle=False)
                hash_path = cache_path.with_suffix(".sha256")
                cached_hash = hash_path.read_text().strip() if hash_path.exists() else ""
                if len(matrix) == len(self._chunks) and cached_hash == self._corpus_hash:
                    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                    self._embedding_matrix = matrix / np.maximum(norms, 1e-10)
                    return

            client = AIClient(timeout=self._embed_timeout)
            batch_size = 64
            all_embeddings: list[list[float]] = []
            for i in range(0, len(texts), batch_size):
                chunk_batch = texts[i : i + batch_size]
                emb_batch = client.embed(chunk_batch)
                all_embeddings.extend(emb_batch)
            matrix = np.array(all_embeddings, dtype=np.float32)

            cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.save(str(cache_path), matrix)
            cache_path.with_suffix(".sha256").write_text(self._corpus_hash)

            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            self._embedding_matrix = matrix / np.maximum(norms, 1e-10)
        except Exception as e:
            logger.error("Error building embeddings: %s", e)
            self._embedding_matrix = None

    def _search_bm25(self, query: str, top_k: int) -> list[tuple[int, float]]:
        """Search using BM25."""
        if not self._bm25_index:
            return []

        tokenized = self._tokenize(query)
        scores = self._bm25_index.get_scores(tokenized)

        indexed_scores = [(i, float(s)) for i, s in enumerate(scores)]
        return sorted(indexed_scores, key=lambda x: x[1], reverse=True)[:top_k]

    def _search_embedding(self, query: str, top_k: int) -> list[tuple[int, float]]:
        """Search using embeddings."""
        if self._embedding_matrix is None or len(self._embedding_matrix) == 0 or top_k <= 0:
            return []

        try:
            import numpy as np

            from ccba_ai import AIClient

            raw_emb = AIClient(timeout=self._embed_timeout).embed([query])[0]
            query_emb = np.array(raw_emb, dtype=np.float32)
            query_emb = query_emb / max(float(np.linalg.norm(query_emb)), 1e-10)

            scores = self._embedding_matrix @ query_emb
            n_scores = len(scores)
            if n_scores == 0:
                return []

            k = min(top_k, n_scores)
            if n_scores <= k:
                top_indices = np.argsort(-scores)
            else:
                top_k_idx = np.argpartition(scores, -k)[-k:]
                top_indices = top_k_idx[np.argsort(-scores[top_k_idx])]

            return [(int(i), float(scores[i])) for i in top_indices]
        except Exception:
            return []

    def _rrf_fusion(
        self, *ranked_lists: list[tuple[int, float]], k: int = 60
    ) -> list[tuple[int, float]]:
        """Reciprocal Rank Fusion."""
        from collections import defaultdict

        rrf_scores: dict[int, float] = defaultdict(float)

        for ranked_list in ranked_lists:
            for rank, (doc_id, _) in enumerate(ranked_list):
                rrf_scores[doc_id] += 1.0 / (rank + k)

        fused = list(rrf_scores.items())
        return sorted(fused, key=lambda x: x[1], reverse=True)

    def _format_chunk_result(self, chunk: dict[str, Any], score: float) -> dict[str, Any]:
        raw_level = str(chunk.get("hierarchy_level", "national")).upper()
        return {
            "chunk_type": chunk.get("chunk_type", "clause"),
            "asset_id": chunk.get("asset_id", chunk.get("clause_id", "")),
            "clause_id": chunk.get("clause_id", ""),
            "document_id": chunk.get("document_id", ""),
            "article_num": chunk.get("title", ""),
            "title": chunk.get("title", ""),
            "text": chunk.get("text", ""),
            "text_snippet": chunk.get("text", "")[:500],
            "confidence_score": round(score, 4),
            "citation_url": chunk.get("citation_url", ""),
            "status": chunk.get("status", "unknown"),
            "territory": chunk.get("territory", "VN"),
            "hierarchy_level": raw_level,
        }

    def query(
        self,
        query_text: str,
        domain: str | None = None,
        jurisdiction: str | None = None,
        as_of_date: str | None = None,
        top_k: int = 5,
        k_local_min: int | None = None,
        include_expired: bool = False,
        scope: str = "all",
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Query the ground-truth engine with Dual-Pool Partitioned Retrieval and Geofencing (ADR 0050)."""
        if not self._chunks:
            return []

        if "k" in kwargs and kwargs["k"] is not None:
            top_k = int(kwargs["k"])
        norm_scope = (scope or "all").strip().lower()
        scope_type_map = {
            "clauses": {"clause"},
            "clause": {"clause"},
            "templates": {"template"},
            "template": {"template"},
            "tables": {"table"},
            "table": {"table"},
        }
        allowed_types = scope_type_map.get(norm_scope)

        from ccba_legal.jurisdiction import expand_jurisdiction_queries, normalize_jurisdiction

        def _is_allowed_chunk(chk: dict[str, Any]) -> bool:
            if allowed_types is not None and chk.get("chunk_type", "clause") not in allowed_types:
                return False
            if as_of_date:
                eff = str(chk.get("effective_date", "")).strip()
                exp = str(chk.get("expiration_date", "")).strip()
                # If document has an effective date, it was not yet in force before that date
                if eff and as_of_date < eff:
                    return False
                # If document has an expiration date, it ceased to be in force from that date
                if exp and as_of_date >= exp:
                    return False
            elif not include_expired:
                chk_status = str(chk.get("status", "")).strip().lower()
                if chk_status in {"expired", "hết hiệu lực", "superseded", "bị thay thế"}:
                    return False
            if domain and chk.get("domain") != domain:
                return False
            return True

        is_wildcard = jurisdiction in ("*", "ALL", "all")
        target_territories: set[str] = set()
        if not is_wildcard and jurisdiction:
            if isinstance(jurisdiction, list):
                target_territories = {normalize_jurisdiction(j) for j in jurisdiction}
            else:
                target_territories = {normalize_jurisdiction(jurisdiction)}

        primary_jur = next(iter(target_territories)) if target_territories else None
        expanded_queries = expand_jurisdiction_queries(
            query_text, jurisdiction=primary_jur, as_of_date=as_of_date
        )
        effective_query = " ".join(expanded_queries[:2])

        candidate_multiplier = (
            max(top_k * 12, 60)
            if allowed_types in ({"template"}, {"table"})
            else max(top_k * 4, 20)
        )
        bm25_results = self._search_bm25(effective_query, candidate_multiplier)
        emb_results = self._search_embedding(effective_query, candidate_multiplier)

        raw_fused = self._rrf_fusion(bm25_results, emb_results)
        q_low = query_text.lower()
        has_asset_intent = any(kw in q_low for kw in _ASSET_INTENT_KEYWORDS)
        asset_factor = 1.05 if has_asset_intent else 0.78
        if norm_scope == "all":
            fused = sorted(
                (
                    (
                        idx,
                        sc
                        * (
                            asset_factor
                            if self._chunks[idx].get("chunk_type", "clause") != "clause"
                            else 1.0
                        ),
                    )
                    for idx, sc in raw_fused
                ),
                key=lambda x: (-round(x[1], 8), x[0]),
            )
        else:
            fused = raw_fused

        if is_wildcard:
            # Unconstrained search across all territories
            results: list[dict[str, Any]] = []
            for doc_id, score in fused:
                chunk = self._chunks[doc_id]
                if not _is_allowed_chunk(chunk):
                    continue
                results.append(self._format_chunk_result(chunk, score))
                if len(results) >= top_k:
                    break
            return results

        local_targets = {t for t in target_territories if t != "VN"}
        if not local_targets:
            # Strict National Isolation: Only return national documents
            results = []
            for doc_id, score in fused:
                chunk = self._chunks[doc_id]
                if not _is_allowed_chunk(chunk):
                    continue
                c_territory = str(chunk.get("territory", "VN"))
                if c_territory in {"VN", "national", ""}:
                    results.append(self._format_chunk_result(chunk, score))
                    if len(results) >= top_k:
                        break
            return results

        # 2. Dual-Pool Partitioned Retrieval (Local Pool vs National Pool)
        local_pool: list[dict[str, Any]] = []
        national_pool: list[dict[str, Any]] = []

        for doc_id, score in fused:
            chunk = self._chunks[doc_id]
            if not _is_allowed_chunk(chunk):
                continue

            c_territory = str(chunk.get("territory", "VN"))
            if c_territory in local_targets:
                local_pool.append(self._format_chunk_result(chunk, score))
            elif c_territory in {"VN", "national", ""}:
                national_pool.append(self._format_chunk_result(chunk, score))

        # Partition allocation: prioritize local results if available
        local_min = k_local_min if k_local_min is not None else max(1, top_k // 2)
        target_local_k = min(len(local_pool), local_min)
        final_results: list[dict[str, Any]] = local_pool[:target_local_k]
        needed_national = top_k - len(final_results)
        final_results.extend(national_pool[:needed_national])

        # If still short of top_k, fill with remaining local results
        if len(final_results) < top_k and len(local_pool) > target_local_k:
            remaining_slots = top_k - len(final_results)
            final_results.extend(local_pool[target_local_k : target_local_k + remaining_slots])

        return final_results

    def search(
        self,
        query_text: str,
        domain: str | None = None,
        jurisdiction: str | None = None,
        as_of_date: str | None = None,
        top_k: int = 5,
        k_local_min: int | None = None,
        include_expired: bool = False,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Search legal knowledge engine (alias for query)."""
        return self.query(
            query_text=query_text,
            domain=domain,
            jurisdiction=jurisdiction,
            as_of_date=as_of_date,
            top_k=top_k,
            k_local_min=k_local_min,
            include_expired=include_expired,
            **kwargs,
        )


_cached_engine: FederatedLegalEngine | None = None


def query_ground_truth(
    query: str,
    domain: str | None = None,
    jurisdiction: str | None = None,
    as_of_date: str | None = None,
    top_k: int = 5,
    include_expired: bool = False,
) -> list[dict[str, Any]]:
    """High-level API for federated legal ground-truth search.

    Uses a module-level cached engine to avoid rebuilding BM25 index
    on every call (Copilot review: latency optimization).

    Args:
        query: Query text.
        domain: Optional domain filter.
        jurisdiction: Optional territory code for Geofencing.
        as_of_date: Optional historical evaluation date.
        top_k: Max number of results.
        include_expired: Whether to include expired/superseded documents. Default False.

    Returns:
        List of result dictionaries.
    """
    global _cached_engine  # noqa: PLW0603
    if _cached_engine is None:
        _cached_engine = FederatedLegalEngine(embedding_enabled=False)
    return _cached_engine.query(
        query,
        domain=domain,
        jurisdiction=jurisdiction,
        as_of_date=as_of_date,
        top_k=top_k,
        include_expired=include_expired,
    )


__all__ = ["FederatedLegalEngine", "query_ground_truth"]
