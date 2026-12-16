"""Pipeline & Batch Orchestrator — End-to-end multi-discipline coordination matrix runner."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd
from PIL import Image

from ccba_ai import AuditReport
from ccba_ai.pipeline import QCAuditPipeline as _BaseQCAuditPipeline
from ccba_ai.routing import ModelArchetype
from ccba_pdf_prep import render_page_to_image
from ccba_qc_core.discovery import DiscoveryEngine
from ccba_qc_core.pccc import PcccMapReduceEngine
from ccba_qc_core.quadview import QuadViewAuditEngine
from ccba_qc_core.reporter import ReporterEngine

if TYPE_CHECKING:
    from ccba_ai.client import AIClient
    from ccba_ai.protocols import QCAuditEngine, QCDiscoveryEngine, QCReporterEngine

logger = logging.getLogger(__name__)


def _get_fitz() -> Any:
    """Configure PYMUPDF_MESSAGE=fd:2 and lazily load pymupdf."""
    os.environ.setdefault("PYMUPDF_MESSAGE", "fd:2")
    import pymupdf as fitz  # ccba:quarantine seam_id=pdf_preprocessor.v1 reason=seam_capability_gap until=2027-03-31 issue=https://github.com/vvChu/ccba-agent-platform/issues/1096  # noqa: TID251

    return fitz


class QCBatchOrchestrator:
    """Batch Orchestrator điều phối thẩm tra toàn bộ ma trận phối hợp (Coordination Matrix)."""

    def __init__(
        self, project_dir: str | Path, matrix_csv: str | Path, out_dir: str | Path
    ) -> None:
        self.project_dir = Path(project_dir)
        self.matrix_csv = Path(matrix_csv)
        self.out_dir = Path(out_dir)
        self.renders_dir = self.out_dir / "renders"
        self.renders_dir.mkdir(parents=True, exist_ok=True)

        self.blank_img = self.renders_dir / "blank.png"
        self._generate_blank_image()
        self.pdf_cache: dict[Path, Any] = {}

    def _generate_blank_image(self) -> None:
        if not self.blank_img.exists():
            img = Image.new("RGB", (1000, 1000), "white")
            img.save(str(self.blank_img))

    def _get_doc(self, pdf_path: Path) -> Any:
        if not pdf_path.exists():
            return None
        if pdf_path not in self.pdf_cache:
            fitz = _get_fitz()
            try:
                self.pdf_cache[pdf_path] = fitz.open(str(pdf_path))
            except Exception as e:
                logger.error("Error opening %s: %s", pdf_path, e)
                return None
        return self.pdf_cache[pdf_path]

    def find_page_in_dir(self, directory: Path, sheet_code: str) -> tuple[Path, int]:
        """Scans all PDFs in a directory to find the page containing the exact sheet_code."""
        if not directory.exists() or not sheet_code or pd.isna(sheet_code):
            return Path(""), -1

        target_code = str(sheet_code).split("|")[0].strip().upper()

        for pdf_path in sorted(directory.rglob("*.pdf"), key=lambda p: (p.stem, str(p))):
            doc = self._get_doc(pdf_path)
            if not doc:
                continue
            for i, page in enumerate(doc):
                text = page.get_text().upper()
                if target_code in text:
                    return pdf_path, i
        return Path(""), -1

    def render_page(self, pdf_path: Path, page_num: int, out_path: Path, dpi: int = 150) -> Path:
        if not pdf_path.exists() or page_num < 0:
            return self.blank_img

        try:
            render_page_to_image(
                pdf_path=pdf_path,
                page_num=page_num,
                output_path=out_path,
                dpi=dpi,
            )
            return out_path
        except Exception as e:
            logger.error("Error rendering %s page %d: %s", pdf_path, page_num, e)
            return self.blank_img

    async def prepare_level(self, row: dict[str, Any], hstk_dir: Path) -> tuple[str, list[Path]]:
        """Gather images for one level from standard discipline folders."""
        level = str(row.get("NormalizedLevel", "Unknown"))
        logger.info("[%s] Gathering discipline images...", level)
        images: list[Path] = []

        disciplines = [
            ("Arch", hstk_dir / "Kien Truc", row.get("Arch_Sheet", "")),
            ("Struct", hstk_dir / "K Cau", row.get("Struct_Sheet", "")),
            ("MEP", hstk_dir / "M&E", row.get("MEP_Sheet", "")),
            ("PCCC", hstk_dir / "PCCC", row.get("PCCC_Sheet", "")),
        ]

        for disc_name, disc_dir, sheet_code in disciplines:
            target_dir = disc_dir if disc_dir.exists() else hstk_dir
            pdf_path, pnum = self.find_page_in_dir(target_dir, str(sheet_code))
            out_img = self.renders_dir / f"{level}_{disc_name}.png"
            final_img = self.render_page(pdf_path, pnum, out_img)
            images.append(final_img)

        return level, images

    async def run_batch(
        self,
        ai_model: str = ModelArchetype.REASONING,
    ) -> list[AuditReport]:
        """Execute full batch audit across all matrix levels."""
        if not self.matrix_csv.exists():
            raise FileNotFoundError(f"Matrix file not found: {self.matrix_csv}")

        df = pd.read_csv(self.matrix_csv)
        engine = QuadViewAuditEngine(output_dir=self.out_dir, ai_model=ai_model, tile_dpi=150)
        hstk_dir = self.project_dir / "HSTK BVTC"

        level_images: dict[str, list[Path]] = {}
        for _, row in df.iterrows():
            level, images = await self.prepare_level(row.to_dict(), hstk_dir)
            level_images[level] = images

        logger.info("Starting concurrent AI audit for %d levels...", len(level_images))
        results = await engine.run_multi_level_audit(level_images)

        reporter = ReporterEngine(
            project_name=self.project_dir.name, author="CCBA Batch Orchestrator"
        )
        report_path = self.out_dir / "BATCH_QC_Report_Auto.md"
        reporter.synthesize(backbone=None, audit_results=results, output_path=report_path)
        logger.info("Batch Report saved to: %s", report_path)

        for doc in self.pdf_cache.values():
            doc.close()
        self.pdf_cache.clear()

        return results


class QCAuditPipeline(_BaseQCAuditPipeline):
    """Unified Orchestrator Deep Seam for Multi-Discipline QC Audits.

    Orchestrates Discovery -> Quad-View Alignment -> Vision Audit -> Technical Reporter.
    """

    _fault_tolerant: bool = True

    def __init__(
        self,
        discovery_engine: DiscoveryEngine | None = None,
        audit_engine: QuadViewAuditEngine | None = None,
        reporter_engine: ReporterEngine | None = None,
        pccc_engine: PcccMapReduceEngine | None = None,
        ai_model: str = ModelArchetype.REASONING,
        ai_client: AIClient | None = None,
    ) -> None:
        super().__init__(
            discovery_engine=discovery_engine,
            audit_engine=audit_engine,
            reporter_engine=reporter_engine,
            ai_client=ai_client,
            ai_model=ai_model,
        )
        self.pccc_engine = pccc_engine

    def _resolve_discovery_engine(self, p_dir: Path, out_dir: Path) -> QCDiscoveryEngine:
        return self.discovery_engine or DiscoveryEngine(
            project_name=p_dir.name,
            output_dir=out_dir / "discovery",
            ai_model=self.ai_model,
        )

    def _resolve_audit_engine(self, out_dir: Path) -> QCAuditEngine:
        return self.audit_engine or QuadViewAuditEngine(
            output_dir=out_dir, ai_model=self.ai_model, tile_dpi=150
        )

    def _resolve_reporter_engine(self, p_dir: Path) -> QCReporterEngine:
        return self.reporter_engine or ReporterEngine(
            project_name=p_dir.name, author="CCBA QCAuditPipeline"
        )

    async def _invoke_discovery(self, disc_engine: QCDiscoveryEngine, pdf_files: list[Path]) -> Any:
        if not pdf_files:
            return None
        return await disc_engine.discover(pdf_files, extract_titleblocks=False, run_ai=False)

    async def run_batch(
        self,
        matrix_csv: str | Path,
        output_dir: str | Path,
        project_dir: str | Path | None = None,
    ) -> list[AuditReport]:
        """Delegate batch matrix audit to QCBatchOrchestrator."""
        p_dir = project_dir or Path(matrix_csv).parent
        orchestrator = QCBatchOrchestrator(
            project_dir=p_dir,
            matrix_csv=matrix_csv,
            out_dir=output_dir,
        )
        return await orchestrator.run_batch(ai_model=self.ai_model)
