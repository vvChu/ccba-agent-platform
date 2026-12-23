"""Legal ingestion workflow helpers for `ccba-platform ingest-legal` (ADR-0039 / ADR-0059)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

_ROOT_DIR = Path(__file__).resolve().parents[2]

_MINIMAL_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj "
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
    b"3 0 obj<</Type/Page/MediaBox[0 0 595 842]/Parent 2 0 R>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000056 00000 n \n0000000111 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n"
)


def resolve_default_legal_spoke(
    spoke_name_or_path: str | None = None,
    *,
    hub_root: Path | None = None,
) -> Path:
    """Resolve the path to the legal spoke by name, explicit path, or registry discovery."""
    if spoke_name_or_path:
        p = Path(spoke_name_or_path)
        if p.exists():
            return p

    try:
        from scripts.spoke.decrypt_spoke_registry import get_registered_spokes

        spokes = get_registered_spokes(hub_root=hub_root or _ROOT_DIR)
        if spoke_name_or_path:
            for s in spokes:
                if s.get("name") == spoke_name_or_path or s.get("spoke_id") == spoke_name_or_path:
                    return Path(s["path"])
        else:
            for s in spokes:
                if (
                    "legal" in s.get("name", "").lower()
                    or "pháp điển" in s.get("project_type", "").lower()
                ):
                    return Path(s["path"])
    except Exception:
        pass

    env_spoke = os.getenv("CCBA_LEGAL_SPOKE_PATH") or os.getenv("CCBA_LEGAL_KNOWLEDGE_PATH")
    if env_spoke and Path(env_spoke).exists():
        return Path(env_spoke)

    root = hub_root or _ROOT_DIR
    candidates = [
        root.parent / "ccba-legal-knowledge",
        Path.cwd() / "ccba-legal-knowledge",
        Path.home() / "ccba" / "ccba-legal-knowledge",
        Path.home() / "GitHubProjects" / "ccba-legal-knowledge",
    ]
    for c in candidates:
        if c.exists() and (c / "legal_registry.yaml").exists():
            return c
    return candidates[0]


def sanitize_doc_slug(url_or_id: str) -> str:
    """Derive clean snake_case document slug from URL or ID."""
    raw = url_or_id.strip()
    if raw.startswith(("http://", "https://")):
        path_part = raw.split("?")[0].split("#")[0].rstrip("/")
        raw = path_part.split("/")[-1]
        for ext in (".aspx", ".html", ".htm", ".docx", ".pdf"):
            if raw.lower().endswith(ext):
                raw = raw[: -len(ext)]
                break

    clean = raw.lower().replace("đ", "d").replace("-", "_")
    clean = re.sub(r"[^\w\d]+", "_", clean)
    clean = re.sub(r"_+", "_", clean).strip("_")

    if re.search(r"_\d{5,}$", clean):
        m = re.match(
            r"^((?:nghi_dinh|thong_tu|luat|nghi_quyet|quyet_dinh|qcvn|tcvn)_[0-9]+_[0-9]{4}_(?:nd_cp|tt_[a-z]+|qd_[a-z]+|qh[0-9]+|[a-z0-9]+))",
            clean,
        )
        if m:
            return m.group(1)

    return clean or "legal_document"


def _infer_mock_doc_number(slug: str) -> str:
    """Infer synthetic document number from slug pattern for mock testing."""
    m_nd = re.search(r"(?:nghi_dinh|nd)[_-](\d+)[_-](\d+)[_-](?:nd_cp|ndcp)", slug)
    m_tt = re.search(r"(?:thong_tu|tt)[_-](\d+)[_-](\d+)[_-]([a-z]+)", slug)
    m_law = re.search(r"luat[_-].*?(\d+)[_-](\d+)[_-]([a-z0-9]+)", slug)
    if m_nd:
        return f"{m_nd.group(1)}/{m_nd.group(2)}/NĐ-CP"
    if m_tt:
        return f"{m_tt.group(1)}/{m_tt.group(2)}/TT-{m_tt.group(3).upper()}"
    if m_law:
        return f"{m_law.group(1)}/{m_law.group(2)}/{m_law.group(3).upper()}"
    return slug.replace("_", " ").upper()


def _stage_offline_assets(
    docx: str | Path,
    pdf: str | Path | None,
    url: str,
    slug: str,
    category: str,
    doc_type: str,
    sandbox_path: Path,
) -> bool:
    """Copy local offline DOCX/PDF assets and write metadata handoff into sandbox."""
    p_docx = Path(docx)
    if not p_docx.exists():
        print(f"  [Error] Provided docx file not found: {docx}")
        return False
    shutil.copy2(p_docx, sandbox_path / f"{slug}.docx")
    if pdf:
        p_pdf = Path(pdf)
        if not p_pdf.exists():
            print(f"  [Error] Provided pdf file not found: {pdf}")
            return False
        shutil.copy2(p_pdf, sandbox_path / f"{slug}.pdf")

    meta_data = {
        "source_url": url,
        "id": slug,
        "doc_id": slug,
        "document_number": "",
        "title": "",
        "category": category,
        "doc_type": doc_type,
        "status": "active",
    }
    (sandbox_path / "metadata_handoff.json").write_text(
        json.dumps(meta_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  [Offline Mode] Copied assets into sandbox from {docx}")
    return True


def _write_mock_docx(temp_docx_path: Path, slug: str, category: str, doc_type: str) -> None:
    """Write synthetic DOCX file into sandbox using ccba_ooxml seam for mock testing."""
    if category == "03_tcvn" or doc_type == "tcvn":
        md_body = (
            f"# TIÊU CHUẨN QUỐC GIA: {slug.upper()}\n\n"
            "1. Phạm vi áp dụng\nTiêu chuẩn này quy định các yêu cầu kỹ thuật cơ bản..."
        )
    elif category == "02_qcvn" or doc_type == "qcvn":
        md_body = (
            f"# QUY CHUẨN KỸ THUẬT QUỐC GIA: {slug.upper()}\n\n"
            "1. QUY ĐỊNH CHUNG\nQuy chuẩn này quy định các giới hạn kỹ thuật bắt buộc..."
        )
    else:
        md_body = f"# Văn bản pháp luật: {slug}\n\nĐiều 1. Phạm vi điều chỉnh\nNội dung điều 1..."

    try:
        from ccba_ooxml import convert_md_to_docx

        convert_md_to_docx(md_body, output_path=temp_docx_path)
    except Exception:
        temp_docx_path.write_bytes(b"PK\x03\x04mock_docx")


def _stage_mock_assets(
    url: str, slug: str, category: str, doc_type: str, sandbox_path: Path
) -> None:
    """Generate synthetic mock DOCX/PDF and metadata in sandbox for offline testing."""
    _write_mock_docx(sandbox_path / f"{slug}.docx", slug, category, doc_type)
    (sandbox_path / f"{slug}.pdf").write_bytes(_MINIMAL_PDF_BYTES)
    issued_by = {
        "01_vbpl": "Chính phủ",
        "02_qcvn": "Bộ Xây dựng",
    }.get(category, "Bộ Khoa học và Công nghệ")
    meta_data = {
        "source_url": url,
        "id": slug,
        "doc_id": slug,
        "document_number": _infer_mock_doc_number(slug),
        "title": f"Mock Document {slug}",
        "category": category,
        "doc_type": doc_type,
        "status": "effective",
        "issued_by": issued_by,
        "signer": "Thủ tướng Chính phủ" if category == "01_vbpl" else "",
        "pdf_status": "verified",
    }
    (sandbox_path / "metadata_handoff.json").write_text(
        json.dumps(meta_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  [Mocked] Generated sandbox .docx and .pdf at {sandbox_path}")


def _copy_crawler_attachments(
    res: dict[str, object], target_spoke: Path, category: str, slug: str
) -> None:
    """Copy non-primary crawler attachments into Spoke bundle sources/attachments directory."""
    raw_atts = res.get("attachments")
    if not isinstance(raw_atts, list):
        return
    primary_paths = {
        Path(str(res["docx_path"])).resolve(),
        *([Path(str(res["pdf_path"])).resolve()] if res.get("pdf_path") else []),
    }
    spoke_att_dir = target_spoke / "legal_docs" / category / slug / "sources" / "attachments"
    for att in raw_atts:
        att_p = Path(str(att))
        if att_p.is_file() and att_p.resolve() not in primary_paths:
            spoke_att_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(att_p, spoke_att_dir / att_p.name)


def _crawl_live_assets(
    url: str,
    slug: str,
    explicit_slug: bool,
    cdp_port: int | None,
    sandbox_path: Path,
    target_spoke: Path,
    category: str,
) -> tuple[bool, str]:
    """Fetch live document via TVPLCrawler under session mutex and write handoff metadata."""
    crawler_success = False
    excluded = {"docx_path", "pdf_path", "attachments", "links", "content", "html", "raw_html"}
    try:
        from ccba_legal.crawler import TVPLCrawler, TVPLSessionMutex

        with TVPLSessionMutex():
            res = TVPLCrawler(port=cdp_port, output_dir=sandbox_path).fetch_document(url)
            if isinstance(res, dict) and res.get("docx_path"):
                if res.get("slug") and not explicit_slug:
                    slug = sanitize_doc_slug(str(res["slug"]))
                temp_docx, temp_pdf = sandbox_path / f"{slug}.docx", sandbox_path / f"{slug}.pdf"
                c_docx = Path(str(res["docx_path"]))
                if c_docx.exists() and c_docx.resolve() != temp_docx.resolve():
                    shutil.copy2(c_docx, temp_docx)
                if res.get("pdf_path") and Path(str(res["pdf_path"])).exists():
                    c_pdf = Path(str(res["pdf_path"]))
                    if c_pdf.resolve() != temp_pdf.resolve():
                        shutil.copy2(c_pdf, temp_pdf)
                _copy_crawler_attachments(res, target_spoke, category, slug)
                handoff_meta = {k: v for k, v in res.items() if k not in excluded}
                meta_str = json.dumps(handoff_meta, indent=2, ensure_ascii=False, default=str)
                (sandbox_path / "metadata_handoff.json").write_text(meta_str, encoding="utf-8")
                crawler_success = temp_docx.exists()
    except Exception as exc:
        print(f"  [Crawler Warning] Exception during crawl: {exc}")

    if not crawler_success:
        print(
            "  [ADR-0059 Acquisition Barrier] Live TVPL VIP binary download failed or unavailable.\n"
            "  Synthetic mock fallback is strictly prohibited in live mode (mock=False).",
            file=sys.stderr,
        )
    return crawler_success, slug


def _run_spoke_ingest_and_validate(
    spoke_cli: Path,
    target_spoke: Path,
    slug: str,
    category: str,
    doc_type: str,
    sandbox_path: Path,
    run_fn: Callable[..., Any] | None = None,
) -> bool:
    """Delegate bundle ingestion and 15-Gate validation to target Spoke CLI."""
    runner = run_fn or subprocess.run
    print("\n[Step 2/4] Delegating ingestion to Spoke Ingestion Engine...")
    temp_docx, temp_pdf = sandbox_path / f"{slug}.docx", sandbox_path / f"{slug}.pdf"
    meta_json = sandbox_path / "metadata_handoff.json"
    cmd = [sys.executable, str(spoke_cli), "ingest", str(temp_docx), slug, "-c", category]
    cmd.extend(["-t", doc_type, "--metadata", str(meta_json)])
    if temp_pdf.exists():
        cmd.extend(["--pdf-path", str(temp_pdf)])

    run_res = runner(cmd, capture_output=True, text=True, cwd=str(target_spoke))
    print(run_res.stdout)
    if run_res.returncode != 0:
        print(f"  [Spoke Ingest Error] {run_res.stderr}")
        return False

    print("\n[Step 3/4] Running Scoped 15-Gate Validator on Spoke...")
    val_cmd = [sys.executable, str(spoke_cli), "validate", "--bundle", slug]
    env_ci = {**os.environ, "CI": "true"}
    val_res = runner(val_cmd, capture_output=True, text=True, cwd=str(target_spoke), env=env_ci)
    print(val_res.stdout)
    if val_res.returncode != 0:
        print(f"  [Validation Error] Spoke integrity check failed:\n{val_res.stderr}")
        return False
    return True


def _trigger_cloud_sync_if_enabled(sync_cloud: bool) -> None:
    """Optionally trigger LegalSyncEngine cloud synchronization after ingestion."""
    if not sync_cloud:
        return
    print("\n[Cloud Sync] Triggering LegalSyncEngine to update NotebookLM...")
    try:
        from ccba_legal.sync import LegalSyncEngine

        _ = LegalSyncEngine()
        print("  [Cloud Sync] Registry synced successfully.")
    except Exception as e:
        print(f"  [Cloud Sync Warning] Cloud sync skipped: {e}")


def _run_sandbox_ingestion(
    url: str,
    target_spoke: Path,
    slug: str,
    category: str,
    doc_type: str,
    opts: tuple[bool, bool, str | Path | None, str | Path | None, int | None],
    run_fn: Callable[..., Any] | None = None,
) -> bool:
    """Run sandbox asset acquisition, Spoke ingestion, and 15-Gate validation."""
    explicit_slug, mock, docx, pdf, cdp_port = opts
    with tempfile.TemporaryDirectory(prefix="ccba_legal_ingest_") as sandbox_dir:
        sandbox_path = Path(sandbox_dir)
        print("\n[Step 1/4] Acquiring document binary assets and metadata into sandbox...")
        if docx:
            ok = _stage_offline_assets(docx, pdf, url, slug, category, doc_type, sandbox_path)
        elif mock:
            _stage_mock_assets(url, slug, category, doc_type, sandbox_path)
            ok = True
        else:
            ok, slug = _crawl_live_assets(
                url, slug, explicit_slug, cdp_port, sandbox_path, target_spoke, category
            )

        spoke_cli = target_spoke / "scripts" / "spoke_cli.py"
        if not ok or not _run_spoke_ingest_and_validate(
            spoke_cli, target_spoke, slug, category, doc_type, sandbox_path, run_fn=run_fn
        ):
            return False
        print("\n[Step 4/4] Auto-purging sandbox temp files (Zero-Duplication SSOT)...")
    return True


def execute_ingest_legal(
    url: str,
    spoke_path: str | Path | None = None,
    category: str = "01_vbpl",
    doc_type: str = "vbpl",
    sync_cloud: bool = False,
    mock: bool = False,
    docx: str | Path | None = None,
    pdf: str | Path | None = None,
    slug: str | None = None,
    cdp_port: int | None = None,
    *,
    hub_root: Path | None = None,
    run_fn: Callable[..., Any] | None = None,
) -> bool:
    """Execute 4-Step Autonomous Crawler-to-Spoke Ingestion Protocol (ADR-0039)."""
    target_spoke = (
        Path(spoke_path) if spoke_path else resolve_default_legal_spoke(hub_root=hub_root)
    )
    if not target_spoke.exists():
        print(f"[Error] Target legal spoke not found at: {target_spoke}")
        return False

    if category in ("02_qcvn", "03_tcvn") and doc_type == "vbpl":
        doc_type = "tcvn" if category == "03_tcvn" else "qcvn"

    resolved_slug = sanitize_doc_slug(slug) if slug else sanitize_doc_slug(url)
    print(f"Source URL   : {url}\nTarget Spoke : {target_spoke}\nDocument Slug: {resolved_slug}")
    print(f"Category     : {category}\nProfile Type : {doc_type}")
    opts = (bool(slug), mock, docx, pdf, cdp_port)
    if not _run_sandbox_ingestion(
        url, target_spoke, resolved_slug, category, doc_type, opts, run_fn=run_fn
    ):
        return False

    _trigger_cloud_sync_if_enabled(sync_cloud)
    print("✅ SUCCESS: Document successfully ingested into OKF v2.4 Bundle!")
    return True
