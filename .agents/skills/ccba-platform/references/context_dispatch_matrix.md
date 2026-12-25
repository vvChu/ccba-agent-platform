# Ma Trận Ngữ Cảnh Tô Pô & Điều Phối Kỹ Năng (`ccba-platform` — L3)

Tài liệu tham chiếu chi tiết (Level 3) cho [SKILL.md](../SKILL.md) của cổng điều phối `/ccba-platform`.

## 1. Phân Loại Chi Tiết 5 Bối Cảnh Tô Pô

- **Bối cảnh 1 — Hub Monorepo Context:**
  - Dấu hiệu: `git remote get-url origin` chứa `ccba-agent-platform`.
  - Hành vi: **ẨN TOÀN BỘ** lệnh onboarding Spoke (`/ccba-init-spoke`, `/ccba-spoke-adopter`, `bootstrap-spoke`). Chỉ hiển thị kỹ năng phát triển nền tảng (`_core`, `_software`, Governance, Verify).
- **Bối cảnh 2 — Greenfield Spoke Context (Thư mục trống / Dự án mới):**
  - Dấu hiệu: Chưa có mã nguồn hoặc chưa có `.git`, chưa có `.md/`.
  - Hành vi: **CHỈ HIỂN THỊ DUY NHẤT** `/ccba-init-spoke`.
- **Bối cảnh 3 — Brownfield Spoke Context (Codebase hiện hữu chưa cấu hình):**
  - Dấu hiệu: Đã có mã nguồn nhưng chưa có `.md/workspace_context.yaml`.
  - Hành vi: **CHỈ HIỂN THỊ** `/ccba-spoke-adopter`.
- **Bối cảnh 4 — Multi-Device Cloned Spoke Context (Clone sang máy mới):**
  - Dấu hiệu: Đã có `.md/workspace_context.yaml` (hoặc `.agents/workspace_context.yaml`) nhưng chưa có `.venv` hoặc chưa liên kết editable packages với Hub.
  - Hành vi: **ẨN HOÀN TOÀN** `/ccba-init-spoke` và `/ccba-spoke-adopter`. Ưu tiên chạy:
    - Linux / macOS / WSL: `python3 "$CCBA_HUB_PATH/scripts/ccba_platform_cli.py" bootstrap-spoke --create-venv`
    - Windows PowerShell: `python "$env:CCBA_HUB_PATH/scripts/ccba_platform_cli.py" bootstrap-spoke --create-venv`
- **Bối cảnh 5 — Healthy Ready Spoke Context:**
  - Dấu hiệu: Đã có `.md/workspace_context.yaml` và `.venv` sẵn sàng.
  - Hành vi: Chỉ hiển thị kỹ năng nghiệp vụ theo `archetype` (`_qc`, `_consulting`, `_bim`, `_software`), `/ccba-update-spoke`, và `verify-patch`.

## 2. Ma Trận Điều Phối Kỹ Năng Theo Bối Cảnh

| Nhóm Bối Cảnh | Lệnh / Slash Command | Vai Trò & Mô Tả Tác Vụ | Phương Thức Kích Hoạt |
| :--- | :--- | :--- | :--- |
| **Bối cảnh 2 (Greenfield)** | `/ccba-init-spoke` | Khởi tạo Spoke dự án mới chuẩn cấu trúc `.md/` | `$CCBA_HUB_PATH/.agents/skills/ccba-init-spoke/SKILL.md` |
| **Bối cảnh 3 (Brownfield)** | `/ccba-spoke-adopter` | Tiếp nhận codebase hiện hữu không phá hủy | `scripts/adopt_spoke.py` |
| **Bối cảnh 4 (Multi-Device)** | `bootstrap-spoke` | Tạo `.venv` và liên kết editable packages | `python3 "$CCBA_HUB_PATH/scripts/ccba_platform_cli.py" bootstrap-spoke --create-venv` |
| **Bối cảnh 5 & Hub** | `/ccba-update-spoke` | Đồng bộ kỹ năng, kiểm tra drift phiên bản | `scripts/sync_spoke.py` |
| **Bối cảnh 5 & Hub** | `/ccba-new-feature` | Tạo feature branch & lập kế hoạch Factory Model | `$CCBA_HUB_PATH/.agents/skills/ccba-new-feature/SKILL.md` |
| **Bối cảnh 5 & Hub** | `/ccba-implement` | Hiện thực hóa theo TDD & scoped tests | `$CCBA_HUB_PATH/.agents/skills/ccba-implement/SKILL.md` |
| **Bối cảnh 5 & Hub** | `/ccba-code-review` | Rà soát chất lượng code 2 trục (Standards & Spec) | `$CCBA_HUB_PATH/.agents/skills/ccba-code-review/SKILL.md` |
| **Bối cảnh 5 & Hub** | `/ccba-create-pr` | Kiểm chuẩn Shift-Left, mở PR & Dual-Gate CI | `$CCBA_HUB_PATH/.agents/skills/ccba-create-pr/SKILL.md` |
| **Bối cảnh 5 (Spoke → Hub)** | `/ccba-contribute-to-hub` | Đóng gói đề xuất & PR đóng góp ngược lên Hub | `$CCBA_HUB_PATH/.agents/skills/ccba-contribute-to-hub/SKILL.md` |
| **Bối cảnh 5 & Hub** | `/ccba-release-feature` | Chạy slow integration tests, merge PR & đóng issue | `$CCBA_HUB_PATH/.agents/skills/ccba-release-feature/SKILL.md` |
| **Thẩm Tra (`_qc`)** | `/ccba-ai-qc` | Thẩm tra thiết kế đa bộ môn (Quad-View, Heat Map) | `$CCBA_HUB_PATH/.agents/skills/ccba-ai-qc/SKILL.md` |
| **Thẩm Tra (`_qc`)** | `/ccba-ai-qc-pccc-audit` | Thẩm tra an toàn PCCC, MEP theo QCVN 06:2022 | `$CCBA_HUB_PATH/.agents/skills/ccba-ai-qc-pccc-audit/SKILL.md` |
| **Pháp Lý (`_consulting`)** | `/ccba-legal-advisor` | Xuất Phiếu Ý kiến Pháp lý chuẩn OKF v2.4 | `$CCBA_HUB_PATH/.agents/skills/ccba-legal-advisor/SKILL.md` |
| **Pháp Lý (`_consulting`)** | `/ccba-legal-ingest` | Thu nạp VBPL từ TVPL vào Spoke tri thức | `$CCBA_HUB_PATH/.agents/skills/ccba-legal-ingest/SKILL.md` |
| **Pháp Lý (`_consulting`)** | `/ccba-legal-document-tracker` | Tra cứu hiệu lực, AST diff & VBHN | `$CCBA_HUB_PATH/.agents/skills/ccba-legal-document-tracker/SKILL.md` |
| **BIGBIM (`_bim`)** | `/bigbim-classification` | Bảng thực thể Uniclass 200 & ISO 12006-2 | `$CCBA_HUB_PATH/.agents/skills/bigbim-classification/SKILL.md` |
| **BIGBIM (`_bim`)** | `/bigbim-governance` | Sợi Chỉ Vàng, Sợi Chỉ Đỏ & Unique ID | `$CCBA_HUB_PATH/.agents/skills/bigbim-governance/SKILL.md` |
| **Thể Chế (`_core`)** | `/ccba-adr-lifecycle` | Khởi tạo ADR, cascade status, ma trận sống | `$CCBA_HUB_PATH/.agents/skills/ccba-adr-lifecycle/SKILL.md` |
| **Thể Chế (`_core`)** | `/ccba-docs-manager` | Quản trị tài liệu, kiểm toán 5 trục | `$CCBA_HUB_PATH/.agents/skills/ccba-docs-manager/SKILL.md` |
| **Thể Chế (`_core`)** | `/ccba-markdown-document-processing` | Chuyển đổi Word/PDF sang Markdown | `$CCBA_HUB_PATH/.agents/skills/ccba-markdown-document-processing/SKILL.md` |
| **Thể Chế (`_core`)** | `/ccba-session-retrospective` | Tổng kết tri thức cuối phiên | `$CCBA_HUB_PATH/.agents/skills/ccba-session-retrospective/SKILL.md` |
| **Reuse-First (`ADR-0061`)** | `ccba-platform find-seam` | Tra cứu Seam dùng lại, lấy `index_sha256` & kiểm `# ccba:quarantine` | CLI: `ccba-platform find-seam --in <t> --out <t> --json` |
| **Cổng Rủi Ro (`ADR-0067`)** | `door-triage` / `ccba-peer` | Phân loại `ONE_WAY_DOOR`, TradeoffCard & Post-Impl review (`Plan != Post-Impl`) | CLI: `ccba-harness door-triage --require-post-impl-review` |
| **Chốt Kiểm Định (`_core`)** | `verify-patch` | Khóa hoàn tất tất định (`ADR-0058`) | CLI: `.venv/bin/python -m ccba_harness verify-patch` |
