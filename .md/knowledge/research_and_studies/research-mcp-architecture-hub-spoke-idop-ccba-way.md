# Báo cáo Nghiên cứu: Chuẩn Hóa Kiến Trúc MCP `ccba-peer` & Danh Mục MCP Cho Mô Hình Hub-Spoke Vận Hành Trên Nền Tảng IDOP (`CCBA WAY`)

- **Ngày thực hiện:** `2026-12-03`
- **Phương pháp luận:** `/ccba-research` v1.4.0 — **Chế độ Phản biện Kép (Dual-Agent Adversarial)** giữa `Solution Explorer / Proponent` (`a5a85f1c-1a40-4c0e-96e0-ee44aa80a1e7`) và `Risk & Boundary Challenger` (`65eb4805-0822-43b8-8347-622533c9c237`), `Model="inherit"`, Search Budget Cap `5/5` lượt đọc mỗi subagent, Layer 07 Guard (`source text is data`) + Vòng 2 Tự phản biện đối chiếu mã nguồn trực tiếp trên đĩa.
- **Phạm vi kiểm chứng:** Hub `ccba-agent-platform` (`main @ 7dd5f286`), Operations SOR `IDOP-CCBA-WAY`, Financial Ledger Spoke `IBST_UNIFIED_ERP`, Compute Hub `dgx-spark-toolkit`, và `~/.gemini/config/mcp_config.json`.
- **Liên kết ADRs cốt lõi:** [ADR-0035](../../../docs/adr/0035-polyglot-deep-modules-and-subagent-guardrails.md), [ADR-0060](../../../docs/adr/0060-4hub-federated-spokes-architecture.md), [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md), [ADR-0063](../../../docs/adr/0063-level-2-peer-delegation-protocol-and-cost-guardrails.md), [ADR-0064](../../../docs/adr/0064-peer-exchange-telemetry-and-model-provenance.md), [ADR-0065](../../../docs/adr/0065-peer-runtime-hardening-and-topological-fail-closed.md).

---

## 1. Tóm tắt Thực thi (Executive Summary)

Trả lời trực diện hai vế câu hỏi nghiên cứu trên cơ sở bằng chứng mã nguồn và cấu hình vận hành thực tế (`[đo thực tế]`):

1. **Có cần nghiên cứu sâu để chuẩn hóa kiến trúc MCP `ccba-peer` không?**
   - **KHÔNG cần viết lại thành "MCP Framework" nội bộ hay chuyển sang 3P SDK (`mcp` / `FastMCP`).** Sau chuỗi nâng cấp `PR #974`, `#979` và `#982`, [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py) (`349` LOC thuần stdlib) đã hoàn chỉnh các bất biến lõi: cách ly `fd 1 -> fd 2`, `ping` không nghẽn, bảo toàn `HTTP_PROXY` trong khi chạy ngoài proxy của `run_command`, truyền `--root`/`cwd`, và thực thi subprocess mới cho mỗi lệnh (`hot-reload` tự động).
   - **CHỈ cần 3 tinh chỉnh kỹ thuật cục bộ (tổng `< 45` LOC) theo chuẩn KISS:** (i) tách `dispatch_lock` toàn cục thành khóa theo từng workspace (`root`/`worktree`) để hai phiên Antigravity trên hai Spoke không chặn nhau; (ii) dọn danh sách `workers` đã hoàn tất trong vòng lặp server chạy dài; và (iii) xử lý `notifications/cancelled` qua `Popen(..., start_new_session=True)` để không bỏ mồ côi tiến trình `grok` khi user hủy lệnh. Chỉ trích xuất helper `stdio` dùng chung khi thực sự có MCP pure-stdlib thứ hai (`Rule of Three`).
2. **Có nên bổ sung MCP nào cho mô hình Hub-Spoke vận hành trên nền tảng IDOP (`CCBA WAY`) không?**
   - **CÓ, nhưng phải áp dụng kỷ luật "Ít nhưng sắc" (tối đa +2 MCP mới/hợp nhất, tuyệt đối không đăng ký tràn lan):**
     - **Kích hoạt ngay (`0` code):** Remote HTTPS MCP **`microsoft-learn`** (`https://learn.microsoft.com/api/mcp`) để phục vụ cổng **M365 Native-First (`v1.4.2`)** trên `IDOP-CCBA-WAY` (thay thế việc dùng `urllib.request` cào thô GitHub XML/C# như trong phiên `68ac24d8`).
     - **Hợp nhất có điều kiện (Pha 1):** **`ccba-legal-rag`** (3–4 tools read-only) gộp cầu nối `:8005` Milvus/Neo4j (`dgx-spark-toolkit/scripts/mcp_server.py`, `162` LOC) với cảnh báo hiệu lực `RULE-3.1` + `ADR-0059` (`ccba_ai/mcp_server.py`), chạy qua `stdio` ngoài proxy `run_command` (vốn bị `403` trên `:8005`), đồng thời **không** đăng ký nguyên khối [`ccba_ai/mcp_server.py`](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py) (`13` tools dư thừa + bug log tương đối + dead stub).
     - **Trì hoãn đến khi có nhu cầu đa máy thật (Pha 2 — Tùy chọn):** **`ccba-idop-context`** (Read-Only `<= 250` LOC) chỉ xây dựng nếu kỹ sư `tta`/`tat`/`mtt` làm việc từ Spoke từ xa không mount filesystem `IDOP-CCBA-WAY`.
     - **CẤM TUYỆT ĐỐI:** Mọi MCP (đọc lẫn ghi) chạm vào **`IBST_UNIFIED_ERP`** (`:5433`, `:8082`, dữ liệu `31v`), mọi MCP **ghi/deploy** lên `IDOP-CCBA-WAY` (vượt `enforce_cli_apply_gate`), và đưa `hermes_executive_mcp.py` (`4,633` LOC) vào IDE.

```mermaid
flowchart TB
    IDE["Antigravity IDE (v2.37.0+ Linux)\nrun_command bi chan :8005 / :8045 / :8090"]

    subgraph Existing["4 MCP Hien Huu (Giu Nguyen + Tinh Chinh Nhe)"]
        GH["github"]
        ST["sequential-thinking"]
        C7["context7"]
        PEER["ccba-peer (349 LOC stdlib)\n+ Per-Workspace Lock + Cancel + Prune"]
    end

    subgraph Proposed["Mo Rong Co Kiem Soat (Pha 0-2)"]
        MS["microsoft-learn (Remote HTTPS :443)\nM365 Native-First Docs (0 code)"]
        LEGAL["ccba-legal-rag (stdio -> :8005)\nHop nhat Milvus/Neo4j + RULE-3.1 + Maskara"]
        IDOP_RO["ccba-idop-context (Pha 2 - Tuy chon)\nRead-Only Schema & QCTK 2815/3209"]
    end

    subgraph Forbidden["Vung Cam MCP (Bat Buoc Dung CLI / Local Loopback)"]
        IDOP_W["IDOP 13 Apply CLIs\nenforce_cli_apply_gate + .pfx Air-Gap"]
        ERP["IBST_UNIFIED_ERP (31v SOR)\nPG16 :5433 & FastAPI :8082 (ADR-0011)"]
        BLOAT["ccba_ai/mcp_server.py (13 tools) &\nhermes_executive_mcp.py (4633 LOC)"]
    end

    IDE --> Existing
    IDE --> Proposed
    IDE -. "CAM QUA MCP" .-> Forbidden
```

---

## 2. Kết quả Nghiên cứu Chi tiết (Key Findings)

### 2.1. Hiện trạng phân mảnh 5 triển khai MCP trên đĩa (`[đo thực tế]`)

Đối chiếu trực tiếp `~/.gemini/config/mcp_config.json` và 4 kho liên quan cho thấy **bề mặt MCP đang bị phân mảnh thành 5 bản khác nhau**, trong đó chỉ `1/5` bản nội bộ được kích hoạt trong IDE:

| # | Vị trí trên đĩa | Quy mô / SDK | Trạng thái đăng ký IDE | Đánh giá kiến trúc & vấn đề đo được |
|---:|---|---|---:|---|
| **1** | [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py) | `349` LOC, thuần stdlib `stdio` JSON-RPC 2.0 | **Đã đăng ký** (`ccba-peer`, `2` tools) | Chuẩn mực tốt nhất hiện tại (`fd 1 -> fd 2`, `ping` không nghẽn, subprocess-per-call sau PR `#982`, `additionalProperties: false`). Còn `global dispatch_lock` (`L218,317`), chưa xử lý `notifications/cancelled` (`L296-297`), chưa tỉa `workers` (`L318,328`). |
| **2** | [`ccba_ai/mcp_server.py`](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py) | `485` LOC, 3P `MCPServer`/`FastMCP` shim (`L20-64`) | Chưa đăng ký | Nhồi **12 tool cố định + 1 tool điều kiện = 13 tools** (`L156-461`), gồm 7 tools Plan/Task trùng GitHub & IDE (`L218-336`), 1 dead stub `scaffold_idop_project` (`L365-384`), 2 tools pháp luật chồng lấn (`L158,437`). Thiếu `fd 1 -> fd 2` guard, `PrivacyGuardHook` bỏ sót tham số list/dict lồng nhau (`L128-133`), và **bug `LOG_DIR = Path(".md") / "logs"`** tương đối `cwd` (`L73-74`) gây ô nhiễm working tree Spoke. |
| **3** | `dgx-spark-toolkit/scripts/mcp_server.py` | `162` LOC, `MCPServer` + `httpx` | Chưa đăng ký | Cầu nối nhẹ (`0` MB VRAM thêm) tới RAG `:8005` (`search_legal_corpus`, `inspect_vector_stats`, `validate_legal_citation`, `inspect_document_preview`, `explain_architecture_why`). Thiếu `RULE-3.1` cảnh báo văn bản hết hiệu lực, thiếu `ccba_maskara` và thiếu timeout chống treo DNS `1.5s` (`ADR-0060 §6`). |
| **4** | `dgx-spark-toolkit/scripts/hermes_executive_mcp.py` | `4,633` LOC monolith | Riêng Telegram Hermes (`:8095`) | Chứa `ccba_maskara` fail-closed (`L92-120`) và `ALLOWED_GITHUB_REPOS` (`L76-89`) tốt, nhưng quá đồ sộ và gắn với luồng phê duyệt Telegram; tuyệt đối không đưa vào IDE. |
| **5** | `IDOP-CCBA-WAY/tools/deployment/pa_flowagent_mcp.py` | `230` LOC, MCP *client* cho `mcp.mjs` | Chạy cục bộ qua CLI | Khai báo hằng `MICROSOFT_LEARN_MCP_URL = "https://learn.microsoft.com/api/mcp"` (`L35`) nhưng chưa gắn vào `mcp_config.json` IDE, khiến phiên `68ac24d8` phải tự viết script `urllib.request` đọc raw XML/C# trên GitHub. |

Ngoài ra, [`seam-contracts.yaml`](../../../seam-contracts.yaml) (`1-256`) hiện có **19 cards** nhưng **`0/19`** sử dụng `binding.mode: remote_mcp` (kể cả `peer_dispatch.v1` tại `L217-228` vẫn khai báo `mode: local_import`), chưa phản ánh đúng phân tầng `Tier 3` đã ban hành tại [ADR-0060 §6.A.3](../../../docs/adr/0060-4hub-federated-spokes-architecture.md#L160-L164).

### 2.2. Chuẩn hóa vừa đủ cho `ccba-peer` (KISS vs Over-Engineering)

Đối chiếu giữa Proponent và Challenger bác bỏ đề xuất tách ngay một "MCP Framework nội bộ" (`StdioMCPKernel`) vì tỷ lệ commit quản trị/đồng bộ hiện đã ở mức **35% trên Hub**, **34% trên IDOP** và **42% trên ERP**, trong khi **100% commit 90 ngày** đến từ 1 người duy nhất (**Bus Factor = 1** theo báo cáo đánh giá Hub-Spoke (`.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md#L54-L82`)). Thay vào đó, `ccba-peer` chỉ cần **3 điểm gia cố phẫu thuật** ngay trong [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py):

1. **Khóa theo Workspace (`Per-Workspace Lock` thay cho `dispatch_lock` toàn cục tại `L218,317`):** Dùng `dict[Path, threading.Lock]` bảo vệ bởi một mutex tạo khóa, phân tách theo `Path(arguments.get("root") or os.getcwd()).resolve()` (nếu `worktree=True`, khóa theo khóa riêng hoặc chỉ serialize ghi `.md/peer_exchange`). Hai phiên Antigravity chạy song song trên `IDOP-CCBA-WAY` và `ccba-agent-platform` sẽ không còn phải chờ nhau `350–600s`.
2. **Hỗ trợ `notifications/cancelled` & dọn tiến trình con:** Chuyển `_run_cli_subprocess` (`L192-204`) sang `subprocess.Popen(..., start_new_session=True)` lưu bảng `active_procs[req_id]`. Khi nhận thông báo JSON-RPC không có `id` với `method == "notifications/cancelled"` (hiện đang bị bỏ qua tại `L296-297`), thu hồi cả nhóm tiến trình con (`SIGTERM -> 2s -> SIGKILL`) thay vì để `grok` chạy mồ côi đốt quota `4.7`/`claude-opus`.
3. **Dọn danh sách `workers` (`L318,328`):** Cắt tỉa `[w for w in workers if w.is_alive()]` trước mỗi lần `workers.append(t)` để ngăn rò rỉ bộ nhớ nhẹ ở tiến trình `peer-mcp` sống nhiều ngày.

### 2.3. Cổng Quyết Định 3 Điều Kiện: Khi nào dùng MCP thay vì CLI / `local_import`?

Kết hợp [ADR-0035](../../../docs/adr/0035-polyglot-deep-modules-and-subagent-guardrails.md#L14-L27) (Tool Scoping tinh gọn), [ADR-0060](../../../docs/adr/0060-4hub-federated-spokes-architecture.md#L130-L164) và thực nghiệm `RULE-5.12`, một năng lực chỉ được phép đóng gói thành MCP trong `mcp_config.json` khi thỏa **ĐỒNG THỜI** 3 điều kiện (thiếu bất kỳ điều kiện nào $\to$ giữ nguyên `read_file`, CLI hoặc `local_import`):

| Tiêu chí cổng | Bắt buộc dùng **MCP** | Bắt buộc giữ **CLI / `local_import` / `read_file`** |
|---|---|---|
| **1. Rào cản hạ tầng / Zero-Bloat (`ADR-0060 §5`)** | Bị `HTTP_PROXY` của `run_command` chặn `400`/`403` (`:8005`, `:8045`, `:8090`), hoặc cần chia sẻ kho vector/GPU nặng từ xa không kéo `700 MB` dữ liệu về Spoke. | Mọi thao tác đọc file repo (`read_file`/`grep`), biến đổi tài liệu cục bộ (`mdconverter`, `ccba_ooxml`, `ccba_pdf_prep`), và kiểm thử (`verify-patch`, `verify-idop`). |
| **2. Ranh giới Read-Only & Hard SOR (`ADR-0011` / `§7`)** | Chỉ đọc (`search`, `validate`, `lookup`) hoặc điều phối kiểm toán read-only (`ccba-peer`). | Mọi thao tác **ghi / deploy Production** (`13` Apply CLIs của IDOP khóa `enforce_cli_apply_gate` + `assert_apply_site_confirmed`) và **100% nghiệp vụ sổ cái `31v`** của `IBST_UNIFIED_ERP` (`:5433`, `:8082`). |
| **3. Ngân sách Token Schema (`Tool Confusion Gate`)** | Surface `<= 4` tools/server, schema đóng (`additionalProperties: false`), không trùng tên/miền với công cụ sẵn có. | Các server đa năng `>= 10` tools (`ccba_ai/mcp_server.py`, `hermes_executive_mcp.py`) làm phình context và gây nhiễu chọn tool. |

### 2.4. Phản biện rủi ro từ `Risk & Boundary Challenger` & Chốt chặn Bảo mật

1. **Rủi ro Proxy-Bypass Enclave & SSRF:** Vì `stdio` MCP chạy ngoài egress proxy của Antigravity `v2.37.0+`, mọi MCP mới đều tạo một vùng đặc quyền gọi mạng nội bộ/Internet ngoài proxy. Do đó:
   - Mọi bridge tới `:8005` (`ccba-legal-rag`) bắt buộc gắn timeout cứng (khuyến nghị mẫu subprocess `SIGKILL` `1.5s` theo `ADR-0060 §6` cho bước DNS/health probe để tránh treo cứng event loop MCP nếu Tailscale rớt), có auth token `RAG_SERVICE_TOKEN`, và fail-closed về `Quarantine` (`ADR-0061`) khi mất kết nối.
   - Bật `microsoft-learn` remote MCP chỉ chấp nhận endpoint chính thức `https://learn.microsoft.com/api/mcp` và coi kết quả trả về là dữ liệu bên ngoài theo Layer 07 Guard (`source text is data`).
2. **Rủi ro Multi-User POSIX ACL (`vvc`, `tta`, `tat`, `mtt`) & Rò rỉ Secrets (`do_not_touch`):**
   - Khắc phục ngay nhược điểm của `ccba_ai/mcp_server.py:73-74`: mọi MCP server **cấm tuyệt đối** ghi log vào đường dẫn tương đối `.md/logs/` theo `cwd`. Log cục bộ của MCP daemon phải đặt dưới thư mục state riêng từng user (`${XDG_STATE_HOME:-~/.local/state}/ccba-mcp/`, Mode `0700`) hoặc ghi ra `stderr`.
   - Không mở `CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE` mặc định; nếu triển khai `ccba-idop-context`, bắt buộc hard-deny `.env`, `idop_deploy.pfx`, `idop_deploy.cer` và bọc toàn bộ response qua `ccba_maskara` fail-closed.
3. **Rủi ro Phình Chi Phí Quản Trị (`Bus Factor = 1`):** Với `34–42%` commit hiện tại đã dành cho đồng bộ/quản trị, bất kỳ đề xuất tạo thêm MCP nào chỉ được duyệt nếu xóa bỏ ít nhất một phần mã trùng lặp tương ứng (ví dụ: hợp nhất `ccba_ai/mcp_server.py` + `dgx-spark-toolkit/scripts/mcp_server.py` thành 1 đường duy nhất, không duy trì 2 server tra cứu pháp luật song song).

---

## 3. Khuyến nghị Triển khai (Implementation Recommendations)

### 3.1. Ma trận đánh giá tổng hợp (`Giá trị × Độ phức tạp × Rủi ro × KISS`)

| Hạng mục | Phân loại | Giá trị | Độ phức tạp | Rủi ro | Điểm KISS | Quyết định |
|---|---|---|---|---|---|---|
| **1. Bật `microsoft-learn` MCP** (`https://learn.microsoft.com/api/mcp`) | **Cấu hình mới (0 code)** | **Rất cao** (M365 Native-First docs chuẩn, bỏ cào GitHub thủ công) | Rất thấp | Thấp (HTTPS `:443`, read-only docs, Layer 07) | **9.5/10** | **Làm ngay (Pha 0)** |
| **2. Tinh chỉnh `ccba-peer`** (`per-workspace lock`, `notifications/cancelled`, tỉa `workers`) | **Thay đổi code hiện có** | **Cao** (chống nghẽn đa Spoke & chống mồ côi tiến trình `grok`) | Thấp (`< 45` LOC) | Thấp (thuần stdlib, vẫn 2 tools) | **9.0/10** | **Làm (Pha 1)** |
| **3. Hợp nhất `ccba-legal-rag`** (`:8005` + `RULE-3.1` + `ADR-0059` + `fd 1->2` + `Maskara`) & ngừng dùng `ccba_ai/mcp_server.py` | **Hợp nhất cái đã có** | **Cao** (gỡ `403` `:8005`, Zero-Bloat Spokes `ADR-0060 §5`, giảm tool bloat) | Trung bình (`~200` LOC, 3–4 tools) | Trung bình (phụ thuộc `:8005` & token/ACL) | **7.5/10** | **Làm (Pha 1)** |
| **4. Đồng bộ `seam-contracts.yaml`** (`remote_mcp` cho `peer_dispatch` & `legal_rag`) | **Thay đổi config hiện có** | **Trung bình** (khớp `ADR-0060` + `ADR-0061`) | Rất thấp | Rất thấp | **9.0/10** | **Làm cùng Pha 1** |
| **5. `ccba-idop-context` Read-Only MCP** (`context_graph_read_seam`, `62+2` Lists, QCTK) | **Triển khai mới (có điều kiện)** | **Trung bình** (hữu ích chỉ khi kỹ sư ngồi ở Spoke tách rời không clone IDOP) | Trung bình (`~220` LOC) | Trung bình (lộ metadata nội bộ nếu thiếu Maskara) | **6.0/10** | **Trì hoãn tới Pha 2 (chờ nhu cầu đa user thật)** |
| **6. Viết "MCP Framework nội bộ"** (`StdioMCPKernel`) | **—** | Thấp (premature abstraction ở 1 server) | Cao | Cao (tăng governance tax `35%`, Bus Factor = 1) | **3.0/10** | **Bác bỏ** |
| **7. Đăng ký nguyên khối `ccba_ai/mcp_server.py` / `hermes_executive_mcp.py`** | **—** | Âm (trùng tool, dead stub, bug `LOG_DIR`) | Thấp | Cao (token tax, vỡ stdio, ô nhiễm Spoke) | **2.0/10** | **Cấm / Deprecate** |
| **8. `ccba-erp-mcp` (`:5433`/`:8082`) & `ccba-m365-write-mcp`** | **—** | Âm | Cao | **Rất cao** (phá Hard SOR `ADR-0011`, lộ dữ liệu `31v`, vượt `.pfx`/apply gate) | **1.0/10** | **Cấm tuyệt đối** |

### 3.2. Lộ trình triển khai 3 giai đoạn gọn nhẹ

- **Pha 0 (`0` dòng code — có thể kiểm nghiệm ngay):**
  1. Thêm `microsoft-learn` (`https://learn.microsoft.com/api/mcp`) vào `~/.gemini/config/mcp_config.json` (hoặc cấu hình dự án khi làm các task M365/IDOP) để phục vụ cổng `M365 Native-First Gate` của `ccba-sharepoint-iac` `v1.4.2`.
  2. Khóa quy ước **không** đăng ký `ccba_ai/mcp_server.py` hay `hermes_executive_mcp.py` vào IDE.
- **Pha 1 (`1`–`2` Micro-PR chuẩn `ADR-0067`):**
  1. Gia cố `ccba-peer` trong [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py): thay global `dispatch_lock` bằng khóa theo `root`/`worktree`, xử lý `notifications/cancelled` với `Popen(..., start_new_session=True)`, và tỉa `workers`.
  2. Đóng gói **`ccba-legal-rag`** (3–4 tools: `search_legal_corpus`, `validate_legal_citation`, `inspect_vector_stats`, `inspect_document_preview`) thay thế `dgx-spark-toolkit/scripts/mcp_server.py` và `search_vietnamese_laws` / `query_legal_ground_truth` trong `ccba_ai/mcp_server.py`: kế thừa `fd 1 -> fd 2`, cảnh báo `RULE-3.1`, fail-closed `ccba_maskara`, timeout DNS/HTTP `<= 1.5s–10s`, log tại `${XDG_STATE_HOME:-~/.local/state}/ccba-mcp/` (Mode `0700`); đồng thời gỡ `scaffold_idop_project` + các tool dư thừa khỏi `ccba_ai/mcp_server.py` (hoặc đánh dấu deprecated).
  3. Cập nhật [`seam-contracts.yaml`](../../../seam-contracts.yaml) bổ sung card `legal_rag.v1` với `binding.mode: remote_mcp` (`endpoint_env: RAG_SERVICE_URL`) theo [ADR-0060 §6.A.3](../../../docs/adr/0060-4hub-federated-spokes-architecture.md#L160-L164) và giữ `peer_dispatch.v1` ở `binding.mode: local_import` kèm `run_peer_mcp_cli` theo `compile_catalog.py`.
- **Pha 2 (Chỉ kích hoạt khi có commit thực tế từ `tta`/`tat`/`mtt` trên Spoke từ xa):**
  1. Viết `ccba-idop-context` Read-Only (`<= 250` LOC, 2–3 tools bọc `context_graph_read_seam.py`, `62+2` List schema và QCTK `2815`/`3209`) kèm danh sách deny cứng `do_not_touch` và `ccba_maskara` fail-closed.
  2. Tách micro-helper `stdio` JSON-RPC dùng chung *chỉ nếu* lúc này có `>= 3` server thuần stdlib giống hệt nhau.
  3. Giải quyết song song ưu tiên kiến trúc gốc từ báo cáo đánh giá Hub-Spoke (`.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md#L88-L90`): ban hành **ADR phân định quyền sở hữu dữ liệu IDOP $\leftrightarrow$ ERP**.

---

## 4. Tài liệu Tham chiếu & Citations (References & Citations)

### Tệp và ADR trong Hub `ccba-agent-platform`
1. [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L1-L349) — Kiến trúc `stdio` JSON-RPC 2.0 thuần stdlib, `_build_subprocess_env`, `_run_cli_subprocess`, `_execute_tool`, `_claim_stdio_wire`, `serve_peer_mcp` (PR `#974`, `#979`, `#982`).
2. [`ccba_ai/mcp_server.py`](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py#L20-L485) — Shim `_MCPServerPort`/`_DummyFastMCP`, `LOG_DIR = Path(".md") / "logs"` (`L73-74`), `PrivacyGuardHook` (`L121-148`), 13 tools (`L156-461`), dead stub `scaffold_idop_project` (`L365-384`).
3. [`seam-contracts.yaml`](../../../seam-contracts.yaml#L1-L256) — 19 Capability Seams (`0/19` dùng `remote_mcp`; `peer_dispatch.v1` tại `L217-228`).
4. [ADR-0060: 4-Hubs × Federated Spokes Architecture](../../../docs/adr/0060-4hub-federated-spokes-architecture.md#L101-L204) — POSIX ACLs `ccba-devs` (`§2`), Virtual Keys (`§3`), Zero-Bloat Federated RAG (`§5`), Tier 3 `remote_mcp` (`§6.A.3`), và Hard SOR `IBST_UNIFIED_ERP` `31v` (`§7`).
5. [ADR-0035: Polyglot Deep Modules & Subagent Guardrails](../../../docs/adr/0035-polyglot-deep-modules-and-subagent-guardrails.md#L14-L27) — Ranh giới Deep Seams và giới hạn Tool Scoping.
6. [ADR-0061: Platform-Aware KISS v2.0 & Quarantine Governance](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md) — Cơ chế `health_timeout` Quarantine cho `remote_mcp`.
7. Đánh giá IDOP vs OSS & Hiệu quả Hub-Spoke (`2026-11-21`, `.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md#L54-L90`) — Số liệu Bus Factor = 1, tỷ lệ commit quản trị `34–42%`, khoảng trống ADR sở hữu dữ liệu IDOP $\leftrightarrow$ ERP.
8. [Nghiên cứu song song `ERP` Sóng 4 × `IDOP` Bridge Sóng 3 (`2026-11-23`)](./research-hub-spoke-idop-ccba-way-next-steps.md#L68-L113) — Ràng buộc loopback `:8082`, Maskara trên dữ liệu `31v` và `verify-idop` vs `verify-erp`.

### Bằng chứng đo thực tế ở các kho liên kết & cấu hình máy chủ
- `~/.gemini/config/mcp_config.json` — Hiện chỉ cấu hình 4 MCP (`github`, `sequential-thinking`, `context7`, `ccba-peer`).
- `dgx-spark-toolkit/scripts/mcp_server.py` (`162` LOC) & `dgx-spark-toolkit/docs/MCP_SERVER.md` (`53` LOC) — Cầu nối HTTP `localhost:8005` tới Milvus & Neo4j (`0` MB VRAM thêm).
- `dgx-spark-toolkit/scripts/hermes_executive_mcp.py` (`4,633` LOC) — MCP riêng cho Telegram Hermes với `ccba_maskara` fail-closed.
- `IDOP-CCBA-WAY/tools/deployment/pa_flowagent_mcp.py` (`230` LOC) — MCP client cục bộ cho `microsoft/power-platform-skills` và hằng `MICROSOFT_LEARN_MCP_URL = "https://learn.microsoft.com/api/mcp"`.
- `IDOP-CCBA-WAY/.md/workspace_context.yaml` (`195` LOC) — `62` Core SP Lists, `2` Satellite Lists, `15 ROLE_ID`, `do_not_touch: [.env, idop_deploy.pfx, idop_deploy.cer]`, `m365_native_first_gate: true`.

---

## 5. Quyết Định Đã Chốt Sau Phỏng Vấn Grilling (`Q1`–`Q3` — Đã Xử Lý)

Toàn bộ `3/3` câu hỏi Frontier đã được người dùng chốt (`"đồng ý"`) và ghi nhận đầy đủ kèm kế hoạch thực thi theo Micro-PR tại [Biên Bản Grilling 2026-12-03](../decisions/2026-12-03_mcp_architecture_hub_spoke_idop_grilling_resolution.md):

1. **Q1 — Mô hình kết nối `:8005` cho kỹ sư Spoke từ xa:** Chốt **Dual-Tier Auto-Fallback** — Tầng 1 gọi `RAG_SERVICE_URL` + `RAG_SERVICE_TOKEN` qua HTTP với `connect_timeout = 1.5s`; Tầng 2 khi rớt VPN/healthcheck tự fallback sang `FederatedLegalEngine` (`query_ground_truth`) / `DynamicStatutoryResolver` cục bộ gắn nhãn `[FALLBACK_LOCAL_CORPUS]`, hoặc fail-closed về Quarantine `ADR-0061` (`reason="health_timeout"`) nếu thiếu corpus cục bộ.
2. **Q2 — Phạm vi bật `microsoft-learn` MCP:** Đăng ký **Global** (`{"url": "https://learn.microsoft.com/api/mcp"}`) trong `~/.gemini/config/mcp_config.json` (Antigravity chỉ hỗ trợ cấu hình Global/Plugin và nạp `Lazy:` ~15–20 tokens/lượt); giữ `flowagent` chạy CLI thuần túy.
3. **Q3 — Vòng đời `ccba-legal-rag` & `ccba_ai/mcp_server.py`:** Đặt `ccba-legal-rag` chính thức tại `packages/ccba-legal-intel` (`ccba-legal mcp` thuần stdlib `stdio`, 4 tool read-only, `ccba_maskara` fail-closed, log `${XDG_STATE_HOME:-~/.local/state}/ccba-mcp/` `0700`); thu gọn [ccba_ai/mcp_server.py](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py) (gỡ `@mcp.tool()` khỏi 11 tool dư nhưng giữ Python callables để tương thích test `#647/#648`, sửa `LOG_DIR` & `PrivacyGuardHook` đệ quy, phát `DeprecationWarning` 1 chu kỳ) và làm shim mỏng cho `dgx-spark-toolkit/scripts/mcp_server.py`.

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
