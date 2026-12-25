---
name: ccba-platform
description: Cổng điều phối toàn cục (Global Router) và kiểm tra môi trường cho CCBA Agent Services Platform. Tự động kiểm tra Hub/Spoke, Gateway/VPN, cấu trúc Spoke và điều hướng đúng kỹ năng.
bundle: _core
scope: hub
posture: package-bound
seam_ids:
  - harness_verify.v1
tier: orchestrator
is-orchestrated: true
user-invocable: true
disable-model-invocation: true
command: /ccba-platform
triggers:
  - platform
  - ccba
  - ccba-platform
  - hub
  - spoke
  - bootstrap
metadata:
  version: v4.1
  author: "CCBA Hub"
---

# CCBA Platform — Global Entry Point & Orchestrator

> Global Skill cho mọi dự án CCBA: nạp kỹ năng tương ứng và lưu thành phẩm về dự án hiện tại. Đường dẫn Hub phân giải động qua **`CCBA_HUB_PATH`**, `.md/workspace_context.yaml`, hoặc duyệt ngược từ CWD tới thư mục chứa `.agents`.

---

## 🛡️ Pha 1: Kiểm Định Môi Trường & Tô Pô (Topology Audit)

1. **Nhận diện Hub vs. Spoke:** Chạy `git remote get-url origin`. Chứa `ccba-agent-platform` $\rightarrow$ **Hub**; ngược lại $\rightarrow$ **Spoke**.
   - **Tiêu chí hoàn thành:** Xác định đúng vai trò ngữ cảnh (Hub hay Spoke).
2. **Kiểm tra AI Gateway (RULE-4.5):** Kiểm tra `${AI_GATEWAY_URL}` (mặc định `:8090`, header `Authorization: Bearer <YOUR_AI_GATEWAY_KEY>`). Lỗi kết nối $\rightarrow$ nhắc kích hoạt Tailscale VPN hoặc kiểm tra `${CCBA_AI_GATEWAY_HOST}`.
   - **Tiêu chí hoàn thành:** Xác nhận kết nối Gateway hoặc xuất hướng dẫn Tailscale VPN rõ ràng.
3. **Phân loại 5 Bối Cảnh Tô Pô:** Nạp chi tiết điều kiện & danh sách lệnh lọc tại [`references/context_dispatch_matrix.md`](references/context_dispatch_matrix.md):
   | Bối cảnh | Dấu hiệu | Điều phối chính |
   | :--- | :--- | :--- |
   | **1. Hub Monorepo** | Origin chứa `ccba-agent-platform` | Ẩn onboarding Spoke; hiện `_core`, `_software`, Governance, Verify |
   | **2. Greenfield Spoke** | Trống / chưa `.md/` | Chỉ `/ccba-init-spoke` |
   | **3. Brownfield Spoke** | Có code, chưa `workspace_context.yaml` | Chỉ `/ccba-spoke-adopter` |
   | **4. Multi-Device Clone** | Có `workspace_context.yaml`, thiếu `.venv` | `bootstrap-spoke --create-venv` (ẩn init/adopter) |
   | **5. Healthy Ready Spoke** | Đủ `workspace_context.yaml` & `.venv` | Skill nghiệp vụ theo `archetype`, `/ccba-update-spoke`, `verify-patch` |
   | **Bối cảnh 5 & Hub Monorepo** | `/ccba-create-pr` | Mở PR repo hiện tại (Hub hoặc nội bộ Spoke) |
   | **Bối cảnh 5 (Spoke → Hub)** | `/ccba-contribute-to-hub` | Đóng góp ngược từ Spoke lên Hub |
   - **Tiêu chí hoàn thành:** Phân loại chính xác bối cảnh 1–5 và lọc thực đơn tương ứng.
4. **OS Topology Audit (HUB-ADR-0049 / HUB-ADR-0051):** Ưu tiên biến `CCBA_HUB_PATH` cô lập máy; đường dẫn tương đối trong `workspace_context.yaml` luôn dùng định dạng POSIX (`../ccba-agent-platform`).
   - **Tiêu chí hoàn thành:** Đường dẫn Hub tương thích hệ điều hành, không rò rỉ đường dẫn tuyệt đối máy trạm.

---

## 🔄 Pha 2: Quy Trình Điều Phối & Cổng Kiểm Định Bất Biến

1. **Dispatch Resolution & Reuse-First Gate (ADR-0061):** Ánh xạ yêu cầu theo ma trận L3; trước khi thiết kế/viết module mới, chạy `ccba-platform find-seam --in <t> --out <t> --json`, dán `index_sha256` vào kế hoạch, và bắt buộc time-box `# ccba:quarantine` kèm issue.
   - **Tiêu chí hoàn thành:** Xác định đúng kỹ năng/CLI đích và có receipt Seam (`find-seam`) nếu thêm code mới.
2. **Spoke-First & Virtual Hub Fallback:** Kiểm tra cục bộ `.agents/skills/<tên>/SKILL.md` trước; nếu thiếu $\rightarrow$ đọc từ `$CCBA_HUB_PATH/.agents/skills/<tên>/SKILL.md` (Windows: `$env:CCBA_HUB_PATH`).
   - **Tiêu chí hoàn thành:** Nạp đầy đủ chỉ dẫn kỹ năng mục tiêu vào ngữ cảnh.
3. **Single-Writer Protocol (HUB-ADR-0053):** Duy nhất Lead Orchestrator ghi vào codebase; subagents chỉ đọc hoặc xuất nháp vào sandbox scratch. Đồng bộ artifacts đã kiểm định sang `.md/` theo **HUB-ADR-0058**.
   - **Tiêu chí hoàn thành:** Không phát sinh xung đột ghi đa tiến trình.
4. **Hard Completion Lock & Post-Impl Gate (ADR-0058 / ADR-0067):**
   - Chạy bắt buộc: `python -m ccba_harness verify-patch` (Exit Code `0`).
   - Với thay đổi `ONE_WAY_DOOR` / `pre-live`: chạy `ccba-harness door-triage --require-post-impl-review` kèm Post-Impl `ccba-peer` (`code_review` / `arch_audit`, `blocking == 0`; nguyên tắc **`Plan != Post-Impl`**).
   - **Tiêu chí hoàn thành:** `verify-patch` đạt `ALL PASSED` (Exit Code `0`) và đạt cổng `door-triage` khi chạm `ONE_WAY_DOOR` / `pre-live`.

---

## 📚 Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| [`references/context_dispatch_matrix.md`](references/context_dispatch_matrix.md) | Chi tiết 5 bối cảnh tô pô và bảng ma trận điều phối đầy đủ 24 lệnh/kỹ năng |
| [`catalog.yaml`](../platform-loader/catalog.yaml) | Danh mục SSOT toàn bộ kỹ năng, bundle và Seams (`python scripts/governance/compile_catalog.py --list`) |
