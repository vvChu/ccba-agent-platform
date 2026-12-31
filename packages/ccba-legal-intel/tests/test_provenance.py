# Unit tests for Ingestion Provenance & Cross-Verification (Gate 0)
from __future__ import annotations

import unicodedata
import unittest

from ccba_legal.provenance import (
    check_structure_alignment,
    compute_docx_to_markdown_parity,
    compute_text_parity,
    normalize_text,
)


class TestProvenanceEngine(unittest.TestCase):
    def test_normalize_text(self) -> None:
        raw = "Điều 1.   Phạm vi điều chỉnh: (Áp dụng cho mọi công trình)!"
        norm = normalize_text(raw)
        self.assertEqual(norm, "điều 1 phạm vi điều chỉnh áp dụng cho mọi công trình")

    def test_structure_alignment_matching(self) -> None:
        pdf_text = "Điều 1. Phạm vi\nĐiều 2. Đối tượng áp dụng\nChương I. Quy định chung"
        docx_paras = ["Điều 1. Phạm vi điều chỉnh", "Điều 2. Đối tượng", "Chương I. QUY ĐỊNH CHUNG"]
        res = check_structure_alignment(pdf_text, docx_paras)
        self.assertEqual(res["docx_dieu_count"], 2)
        self.assertEqual(res["pdf_dieu_count"], 2)
        self.assertEqual(res["missing_in_docx"], [])
        self.assertEqual(res["chapters_pdf"], ["I"])

    def test_structure_alignment_missing_article(self) -> None:
        pdf_text = "Điều 1. Phạm vi\nĐiều 2. Đối tượng\nĐiều 3. Giải thích từ ngữ"
        docx_paras = ["Điều 1. Phạm vi", "Điều 2. Đối tượng"]
        res = check_structure_alignment(pdf_text, docx_paras)
        self.assertEqual(res["missing_in_docx"], [3])

    def test_compute_text_parity_scanned(self) -> None:
        # Raster scan PDFs (< 200 chars text layer) return None instead of fake 100.0%
        res = compute_text_parity(
            "short text", ["some long docx paragraph with more than 40 chars for testing"]
        )
        self.assertIsNone(res)

    def test_classify_pdf_origin_4_tiers(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from ccba_legal.provenance import classify_pdf_origin

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            signed_pdf = root / "signed.pdf"
            signed_pdf.write_bytes(b"%PDF-1.7\n<< /Type /Sig /ByteRange [0 100 200 300] >>")
            vector_pdf = root / "vector.pdf"
            vector_pdf.write_bytes(b"%PDF-1.7\n<< /Type /Page >>")
            raw_scan = root / "doc_raw_scan.pdf"

            long_text = "Nghị định quy định chi tiết thi hành Luật Xây dựng năm 2025. " * 10
            self.assertEqual(
                classify_pdf_origin(signed_pdf, preloaded_pdf_text=long_text),
                "born_digital_signed_pdf",
            )
            self.assertEqual(
                classify_pdf_origin(vector_pdf, preloaded_pdf_text=long_text),
                "born_digital_vector_pdf",
            )
            self.assertEqual(
                classify_pdf_origin(vector_pdf, preloaded_pdf_text="   "),
                "gazette_scan_pdf",
            )
            raw_scan.write_bytes(b"%PDF-1.4")
            with patch("ccba_legal.provenance.extract_pdf_data", return_value=(5, long_text)):
                self.assertEqual(
                    classify_pdf_origin(vector_pdf, raw_scan_path=raw_scan),
                    "docx_vector_rendered",
                )

    def test_compute_text_parity_digital(self) -> None:
        pdf_text = (
            "Nghị định này quy định chi tiết thi hành một số điều của Luật Xây dựng năm 2025." * 10
        )
        docx_paras = [
            "Nghị định này quy định chi tiết thi hành một số điều của Luật Xây dựng năm 2025."
        ]
        res = compute_text_parity(pdf_text, docx_paras)
        self.assertEqual(res, 100.0)

    def test_compute_docx_to_markdown_parity_nfd_docx_matches_nfc_markdown(self) -> None:
        nfc_preamble = "Căn cứ Luật Xây dựng số 135/2025/QH15 ngày 10 tháng 12 năm 2025;"
        nfc_body_1 = (
            "Điều 14. Sửa đổi, bổ sung một số điều của Nghị định quy định chi tiết Luật Xây dựng."
        )
        nfc_body_2 = (
            "Khoản 4 quy định về điều kiện năng lực hoạt động xây dựng của tổ chức, cá nhân."
        )
        docx_paras = [
            unicodedata.normalize("NFD", p) for p in (nfc_preamble, nfc_body_1, nfc_body_2)
        ]
        combined_md = f"{nfc_body_1}\n\n{nfc_body_2}"

        res = compute_docx_to_markdown_parity(docx_paras, combined_md)
        self.assertEqual(res.parity_rate, 100.0)
        self.assertEqual(res.missing_paras, [])
        self.assertEqual(res.effective_paras, 2)

        # Preamble-only or empty DOCX (0 effective normative paragraphs) must score 0.0, never vacuous 100.0
        vacuous = compute_docx_to_markdown_parity([nfc_preamble], "# Empty")
        self.assertEqual(vacuous.effective_paras, 0)
        self.assertEqual(vacuous.parity_rate, 0.0)
        empty_res = compute_docx_to_markdown_parity([], "# Empty")
        self.assertEqual(empty_res.effective_paras, 0)
        self.assertEqual(empty_res.parity_rate, 0.0)

    def test_normalize_text_nfd_equals_nfc(self) -> None:
        sample = "Điều 14. Quản lý chất lượng, thi công xây dựng và bảo trì công trình!"
        self.assertEqual(
            normalize_text(unicodedata.normalize("NFD", sample)),
            normalize_text(unicodedata.normalize("NFC", sample)),
        )

    def test_structure_alignment_nfd_uppercase_alphanumeric_and_no_prose_fp(self) -> None:
        pdf_nfc = (
            "CHƯƠNG I. QUY ĐỊNH CHUNG\n"
            "Chương mới quy định chi tiết không phải tiêu đề chương.\n"
            "ĐIỀU 1. PHẠM VI ĐIỀU CHỈNH\n"
            "ĐIỀU 16a. BỔ SUNG QUY ĐỊNH\n"
            "ĐIỀU 16đ. QUY ĐỊNH CHUYỂN TIẾP\n"
            "Phụ lục chi tiết kèm theo không phải tiêu đề phụ lục.\n"
            "PHỤ LỤC I. DANH MỤC\n"
        )
        pdf_nfd = unicodedata.normalize("NFD", pdf_nfc)
        docx_paras = [
            unicodedata.normalize("NFD", p)
            for p in (
                "Chương I. Quy định chung",
                "Điều 1. Phạm vi điều chỉnh",
                "Điều 16a. Bổ sung quy định",
                "Điều 16đ. Quy định chuyển tiếp",
                "Phụ lục I. Danh mục",
            )
        ]
        res = check_structure_alignment(pdf_nfd, docx_paras)
        self.assertEqual(res["docx_dieu_count"], 3)
        self.assertEqual(res["pdf_dieu_count"], 3)
        self.assertEqual(res["missing_in_docx"], [])
        self.assertEqual(res["missing_in_pdf"], [])
        self.assertEqual(res["chapters_pdf"], ["I"])
        self.assertEqual(res["chapters_docx"], ["I"])
        self.assertEqual(res["appendices_pdf"], ["I"])
        self.assertEqual(res["appendices_docx"], ["I"])

    def test_verify_bundle_docx_vs_markdown_nfd_toc_exit_not_bypassed(self) -> None:
        import tempfile
        from pathlib import Path

        from docx import Document

        from ccba_legal.provenance import verify_bundle_docx_vs_markdown

        with tempfile.TemporaryDirectory() as tmpdir:
            bundle = Path(tmpdir) / "bundle_nfd"
            (bundle / "sources").mkdir(parents=True)
            doc = Document()
            doc.add_paragraph("TABLE OF CONTENTS")
            doc.add_paragraph(unicodedata.normalize("NFD", "Điều 1. Phạm vi điều chỉnh"))
            doc.add_paragraph(
                unicodedata.normalize(
                    "NFD",
                    "Nghị định này quy định chi tiết thi hành một số điều của Luật Xây dựng.",
                )
            )
            doc.save(str(bundle / "sources" / "sample.docx"))
            # Markdown is intentionally empty/mismatched; Gate 11 MUST detect missing NFD paragraphs!
            (bundle / "bundle_nfd.md").write_text("# Nội dung hoàn toàn khác\n", encoding="utf-8")

            res = verify_bundle_docx_vs_markdown(bundle)
            self.assertEqual(res["status"], "success")
            self.assertGreater(res["docx_paras"], 0)
            self.assertGreater(res["missing_count"], 0)
            self.assertFalse(res["pass"])

    def test_compute_text_parity_nfd_slice_does_not_split_combining_marks(self) -> None:
        from ccba_legal.provenance import compute_text_parity

        sentence_nfc = (
            "Nghị định này quy định chi tiết thi hành một số điều của Luật Xây dựng Việt Nam."
        )
        # Ensure clean_pdf >= 200 chars so compute_text_parity does not short-circuit
        pdf_nfc = " ".join([sentence_nfc] * 4)
        para_nfd = unicodedata.normalize("NFD", sentence_nfc)
        self.assertEqual(compute_text_parity(pdf_nfc, [para_nfd]), 100.0)

    def test_find_bundle_assets_sorts_glob_candidates_deterministically(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from ccba_legal.provenance import find_bundle_assets

        with tempfile.TemporaryDirectory() as tmpdir:
            root_dir = Path(tmpdir)
            slug = "doc-x"
            bundle_dir = root_dir / "bundles" / slug
            sources_dir = bundle_dir / "sources"
            extracted_dir = root_dir / ".md" / "extracted_docs" / slug
            sources_dir.mkdir(parents=True)
            extracted_dir.mkdir(parents=True)

            (bundle_dir / "z.pdf").write_bytes(b"%PDF-1.4")
            (bundle_dir / "a.pdf").write_bytes(b"%PDF-1.4")
            (extracted_dir / "z.docx").write_bytes(b"PK")
            (extracted_dir / "a.docx").write_bytes(b"PK")

            orig_glob = Path.glob

            def reversed_glob(self_path: Path, pattern: str):  # type: ignore[no-untyped-def]
                return iter(sorted(orig_glob(self_path, pattern), reverse=True))

            with patch.object(Path, "glob", reversed_glob):
                pdf_p, docx_p = find_bundle_assets(root_dir, bundle_dir)
                self.assertEqual(pdf_p, bundle_dir / "a.pdf")
                self.assertEqual(docx_p, extracted_dir / "a.docx")

                # Remove primary-dir assets so fallback to sources/ is also verified sorted
                (bundle_dir / "a.pdf").unlink()
                (bundle_dir / "z.pdf").unlink()
                (extracted_dir / "a.docx").unlink()
                (extracted_dir / "z.docx").unlink()
                (sources_dir / "z.pdf").write_bytes(b"%PDF-1.4")
                (sources_dir / "a.pdf").write_bytes(b"%PDF-1.4")
                (sources_dir / "z.docx").write_bytes(b"PK")
                (sources_dir / "a.docx").write_bytes(b"PK")

                pdf_fb, docx_fb = find_bundle_assets(root_dir, bundle_dir)
                self.assertEqual(pdf_fb, sources_dir / "a.pdf")
                self.assertEqual(docx_fb, sources_dir / "a.docx")

    def test_extract_pdf_data_uses_ccba_pdf_prep_seam_with_parity(self) -> None:
        from pathlib import Path
        from unittest.mock import patch

        from ccba_legal.provenance import extract_pdf_data

        with patch(
            "ccba_legal.provenance.extract_pdf_page_texts",
            return_value=["Trang 1", "Trang 2"],
        ) as mock_extract:
            pages, text = extract_pdf_data(Path("sample.pdf"))
            mock_extract.assert_called_once_with(Path("sample.pdf"), suppress_errors=True)
            self.assertEqual(pages, 2)
            self.assertEqual(text, "Trang 1\nTrang 2\n")

    def test_viterbi_pdf_page_locator_skips_toc_and_form_dirs_and_matches_ascii_ocr(
        self,
    ) -> None:
        import tempfile
        from pathlib import Path

        from ccba_legal._pdf_span_locator import (
            PdfPageIndex,
            locate_clause_spans_v25,
            locate_template_spans_v25,
        )

        mock_pages = [
            "TIÊU CHUẨN QUỐC GIA TCVN 9999:2026\nLời nói đầu tiêu chuẩn thiết kế kết cấu xây dựng công trình dân dụng.",
            "MỤC LỤC\n1 Phạm vi áp dụng ........ 3\n2 Tài liệu viện dẫn ........ 3\n8.1 Yêu cầu chung ........ 4\n8.2 Tính toán độ bền ........ 4",
            "1 Phạm vi áp dụng\nTiêu chuẩn này áp dụng để thiết kế kết cấu thép công trình xây dựng.\n2 Tài liệu viện dẫn\nCác tài liệu viện dẫn sau rất cần thiết.",
            "8.1 Yêu cầu chung\nKhi tính toán cấu kiện chịu uốn phải kiểm tra độ bền và ổn định tổng thể.\n8.2 Tính toán độ bền\nỨng suất pháp lớn nhất không vượt quá cường độ tính toán.",
            "CHƯƠNG III. BIỂU MẪU\n1. Mẫu số 01: Văn bản đăng ký\n2. Mẫu số 02: Giấy ủy quyền\n3. Mẫu số 03: Thỏa thuận liên danh\n4. Mẫu số 04: Thông tin nhà đầu tư",
            "CÔNG BÁO/Số 435\nMẫu số 01\nVĂN BẢN ĐĂNG KÝ THỰC HIỆN DỰ ÁN\nKính gửi bên mời quan tâm dự án đầu tư có sử dụng đất tại địa phương.",
            "Nội dung tiếp theo của Mẫu số 01 cam kết chịu mọi trách nhiệm trước pháp luật về tính chính xác của hồ sơ.",
            "CÔNG BÁO/Số 435\nMẫu số 02\nGIẤY ỦY QUYỀN\nHôm nay tại trụ sở công ty chúng tôi lập giấy ủy quyền cho người đại diện hợp pháp.",
            "Dieu 15. Quy dinh chuyen tiep doi voi ho so thiet ke co so da trinh co quan chuyen mon ve xay dung.",
        ]
        idx = PdfPageIndex.from_pdf(None, preloaded_pages=mock_pages)
        self.assertIsNotNone(idx)

        clauses = [
            {"clause_id": "muc-1", "title": "1 Phạm vi áp dụng", "source_file": "doc.md"},
            {"clause_id": "muc-8-1", "title": "8.1 Yêu cầu chung", "source_file": "doc.md"},
            {
                "clause_id": "dieu-15",
                "title": "Điều 15. Quy định chuyển tiếp",
                "source_file": "doc.md",
            },
        ]
        slices = [
            "1 Phạm vi áp dụng\nTiêu chuẩn này áp dụng để thiết kế kết cấu thép công trình xây dựng.",
            "8.1 Yêu cầu chung\nKhi tính toán cấu kiện chịu uốn phải kiểm tra độ bền và ổn định tổng thể.",
            "Điều 15. Quy định chuyển tiếp đối với hồ sơ thiết kế cơ sở đã trình cơ quan chuyên môn về xây dựng.",
        ]
        c_spans = locate_clause_spans_v25(idx, clauses, slices)
        self.assertEqual(c_spans[0], (3, 3))
        self.assertEqual(c_spans[1], (4, 4))  # Must NOT match TOC on page 2!
        self.assertEqual(c_spans[2], (9, 9))  # Must match ASCII OCR text layer on page 9!

        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td)
            (bdir / "templates").mkdir()
            (bdir / "templates" / "m1.md").write_text(
                "Mẫu số 01\nVĂN BẢN ĐĂNG KÝ THỰC HIỆN DỰ ÁN\nKính gửi bên mời quan tâm dự án đầu tư có sử dụng đất.\nNội dung tiếp theo của Mẫu số 01 cam kết chịu mọi trách nhiệm trước pháp luật.",
                encoding="utf-8",
            )
            (bdir / "templates" / "m2.md").write_text(
                "Mẫu số 02\nGIẤY ỦY QUYỀN\nHôm nay tại trụ sở công ty chúng tôi lập giấy ủy quyền cho người đại diện hợp pháp.",
                encoding="utf-8",
            )
            tpls = [
                {
                    "template_id": "m1",
                    "code": "Mẫu số 01",
                    "title": "Văn bản đăng ký",
                    "rel_path": "templates/m1.md",
                },
                {
                    "template_id": "m2",
                    "code": "Mẫu số 02",
                    "title": "Giấy ủy quyền",
                    "rel_path": "templates/m2.md",
                },
            ]
            t_spans = locate_template_spans_v25(idx, bdir, tpls)
            # Must skip directory page 5, give m1 exact pages (6, 7) without bleeding onto m2 on page 8!
            self.assertEqual(t_spans, [(6, 7), (8, 8)])
