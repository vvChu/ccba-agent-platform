# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) & Kế Hoạch Chuẩn Hóa Kiến Trúc MCP (`ccba-peer`, `ccba-legal-rag`, `microsoft-learn`) Cho Mô Hình Hub-Spoke IDOP (`CCBA WAY`)

> **Ngày chốt:** `2026-12-03`  
> **Baseline:** `main @ 7dd5f286` (sau PR `#982` hardening `ccba-peer` `stdio` MCP)  
> **Báo cáo nguồn:** [research-mcp-architecture-hub-spoke-idop-ccba-way.md](../research_and_studies/research-mcp-architecture-hub-spoke-idop-ccba-way.md)  
> **Biên lai ADR-0061:** `scripts/governance/compile_catalog.py --in legal_query --out legal_opinion_markdown --json` → `status: MATCH` (`legal_advisor.v1`), `index_sha256: "29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49"` (kèm `peer_dispatch.v1`, `statutory_currency.v1`, `maskara_scanner.v1`; hiện `0/19` card dùng `binding.mode: remote_mcp`)  
> **Trạng thái:** `COMPLETED — PR #983, PR #984, PR #985 (Hub) & Spark #332 (Spoke) merged`  
> **Báo cáo Peer Audit:** Pass 1 (`efd224ef-b7a3-45f9-99cc-8aff3db6403c`, `.md/peer_exchange/grok_mcp_hub_spoke_idop_phase0_1_plan.md`)

---

## 1. Bước 0 — Tiền Khởi Động (`in-your-own-words`, `sharpen`, Outside Check)

- **Diễn giải lại bằng lời của Agent (`in-your-own-words`):** Chuẩn hóa tối giản ("Ít nhưng sắc") hạ tầng MCP vận hành Hub-Spoke trên nền tảng IDOP (`CCBA WAY`): không viết thêm framework MCP nội bộ, chỉ gia cố phẫu thuật 3 điểm cho `ccba-peer` (`per-workspace lock`, `notifications/cancelled`, tỉa `workers`), bật ngay Remote HTTPS MCP `microsoft-learn` phục vụ cổng M365 Native-First, hợp nhất tra cứu pháp lý `:8005` + fallback cục bộ + `RULE-3.1` + `ccba_maskara` thành một máy chủ `stdio` duy nhất `ccba-legal mcp` (`ccba-legal-rag`), cắt bỏ tool bloat ở [ccba_ai/mcp_server.py](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py), và khóa ranh giới cấm MCP chạm vào `IBST_UNIFIED_ERP` (`31v`) hay 13 Apply CLIs của IDOP.
- **Điểm sắc bén hóa (`sharpen`):** Khai thác đúng bản chất Antigravity `v2.37.0+` Linux (`stdio` MCP chạy ngoài `HTTP_PROXY` chặn `:8005`/`:8045`/`:8090` của `run_command`), nhưng đồng thời tuân thủ ràng buộc `Bus Factor = 1` từ báo cáo đánh giá Hub-Spoke (`.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md#L54-L90`) và `compile_catalog.py` (`binding.mode` hợp lệ chỉ gồm `local_import`, `remote_mcp`, `skill`, trong đó `remote_mcp` bắt buộc có `endpoint_env` và `import_path` trỏ vào symbol xuất khẩu thực tế).
- **Outside Check (tiêu chuẩn kiểm chứng đầu-cuối sau khi triển khai ở pha tiếp theo):**
  1. Hai cuộc gọi `peer_dispatch` trên 2 `root` khác nhau chạy song song không khóa chéo nhau; `notifications/cancelled` thu hồi nhóm tiến trình con `grok` và không gửi response mồ côi.
  2. `ccba-legal mcp` khởi động `stdio`, bảo vệ `fd 1 -> fd 2`, trả về `4` tool read-only sạch token bloat, tự fallback sang `FederatedLegalEngine` / `DynamicStatutoryResolver` gắn nhãn `[FALLBACK_LOCAL_CORPUS]` trong `<= 1.5s` nếu `:8005` rớt, và điền `ccba_maskara` fail-closed.
  3. `compile_catalog.py`, `check_dependency_contracts.py`, `test_cli_doc_parity.py`, và `packages/ccba-ai/tests/test_mcp_security.py` đều đạt `exit 0`.

### `ADR-0067` Tradeoff Card (`ONE_WAY_DOOR`: `PUBLIC_API_SEAM` / `CROSS_SPOKE_CONTRACT`)
- **Core Invariant:** Mọi bề mặt Seam MCP công khai trong [seam-contracts.yaml](../../../seam-contracts.yaml) (`peer_dispatch.v1`, `legal_rag.v1`) phải ánh xạ `1:1` tới symbol xuất khẩu thực tế được liệt kê trong `AGENTS.md` của package tương ứng (`ccba_harness`, `ccba_legal`), không làm gãy hợp đồng nhập của `ccba_ai.mcp_server` (`test_mcp_security.py` `#647/#648`) và không để tiến trình `stdio` MCP ghi log tương đối `.md/logs/` theo `cwd`.
- **Invalidation Condition:** Nếu Antigravity ngừng hỗ trợ Remote Streamable HTTP `url` hoặc bỏ chặn `:8005` trong `run_command`, cấu hình `microsoft-learn` hoặc transport `ccba-legal mcp` có thể thu gọn lại không chạm chữ ký Python nội bộ; nếu `ccba-legal-intel` tách thành dịch vụ độc lập khỏi Hub, `legal_rag.v1` đổi `import_path` sang package mới kèm re-compile `catalog.yaml`.
- **Git Hunk Reference:** [seam-contracts.yaml#L217-L229](../../../seam-contracts.yaml#L217-L229) (`<= 30` dòng, thêm `run_peer_mcp_cli` vào `peer_dispatch.v1` và đăng ký mới `legal_rag.v1`).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3` — User xác nhận `"đồng ý"` 3/3)

### `Q1` — Mô Hình Kết Nối `:8005` & Fallback Cho Kỹ Sư Spoke Từ Xa (`Đồng ý`)
- **Chế độ Dual-Tier Auto-Fallback (`RAG_SERVICE_URL` $\to$ Local `FederatedLegalEngine` $\to$ Quarantine):**
  - **Tầng 1 (Online RAG Service `:8005`):** Gọi HTTP qua `requests.request(..., timeout=(1.5, read_timeout))` tới `RAG_SERVICE_URL` (mặc định `http://localhost:8005` trên DGX Spark, hoặc URL Tailscale cho kỹ sư từ xa `tta`/`tat`/`mtt`) kèm header `Authorization: Bearer <RAG_SERVICE_TOKEN>` nếu có; chỉ chấp nhận scheme `http`/`https` và giữ nguyên proxy hệ thống (`HTTP_PROXY`/`NO_PROXY`). Giới hạn connect-timeout cứng **`1.5s`**, read-timeout `30.0s` cho `POST /search` và `10.0s` cho `GET /stats`, `/graph/neighbors/{id}`, `/preview`.
  - **Tầng 2 (Offline / VPN Timeout Auto-Fallback):** Khi gặp lỗi kết nối, timeout `1.5s` hoặc HTTP `5xx` từ `:8005`:
    - `search_legal_corpus` tự động chuyển sang `FederatedLegalEngine(embedding_enabled=False)` đọc `.md/legal_docs` cục bộ hoặc corpus của `ccba-legal-knowledge` (kiểm tra `engine._chunks` để phân biệt rõ corpus rỗng $\to$ Quarantine với kết quả BM25 điểm `0.0`, tham chiếu [federated_rag.py](../../../packages/ccba-legal-intel/src/ccba_legal/federated_rag.py)) và gắn rõ nhãn **`[FALLBACK_LOCAL_CORPUS]`** (`COND-03`).
    - `validate_legal_citation` tự động fallback sang `LegalRegistryManager().get_lifecycle(so_hieu)` kết hợp `ROLE_SPEC_TABLE` gắn nhãn **`[FALLBACK_LOCAL_CORPUS]`** + cảnh báo hiệu lực `RULE-3.1` (`COND-03`).
    - Nếu không tìm thấy corpus cục bộ hoặc với tool bắt buộc hạ tầng Spark (`inspect_vector_stats`, `inspect_document_preview`), trả lỗi có cấu trúc theo Quarantine [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md) (`seam_id="legal_rag.v1"`, `reason="health_timeout"`), tuyệt đối không treo event loop hoặc bịa dữ liệu (`ADR-0059`).

### `Q2` — Phạm Vi Bật `microsoft-learn` MCP & Ranh Giới `flowagent` (`Đồng ý`)
- **Đăng ký Global `microsoft-learn` trong `~/.gemini/config/mcp_config.json`:** Dùng entry chuẩn Streamable HTTP `{"url": "https://learn.microsoft.com/api/mcp"}`. Lý do xác minh trực tiếp tài liệu cấu hình Antigravity: Antigravity chỉ đọc `mcp_config.json` toàn cục (`~/.gemini/config/mcp_config.json`) hoặc cấu hình plugin, không hỗ trợ `.mcp.json` cấp repo; đồng thời Antigravity nạp tool theo cơ chế `Lazy:` (chỉ tốn `~15–20` tokens/lượt).
- **Giữ `flowagent` chạy CLI thuần túy:** Không đưa `IDOP-CCBA-WAY/tools/deployment/pa_flowagent_mcp.py` vào `mcp_config.json`.
- **Rào chắn bảo mật:** Chỉ chấp nhận endpoint chính thức `https://learn.microsoft.com/api/mcp`; mọi kết quả trả về tuân thủ Layer 07 Guard (`source text is data`).

### `Q3` — Nơi Đặt `ccba-legal-rag` & Vòng Đời `ccba_ai/mcp_server.py` (`Đồng ý`)
- **Đặt `ccba-legal-rag` chính thức trong `packages/ccba-legal-intel` qua subcommand `ccba-legal mcp`:**
  - Module mới `packages/ccba-legal-intel/src/ccba_legal/mcp_server.py` dùng thuần stdlib `stdio` JSON-RPC 2.0 (cùng mô hình [peer_mcp.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py): cách ly `fd 1 -> fd 2`, `ping` không nghẽn, schema đóng `additionalProperties: false`, hàm `<= 50` dòng, file `<= 800` dòng, đạt `mypy --strict`).
  - Xuất **4 tools chỉ đọc:** `search_legal_corpus`, `validate_legal_citation`, `inspect_vector_stats`, `inspect_document_preview`, tích hợp cảnh báo `RULE-3.1` + `ADR-0059`, bảo vệ I/O MCP fail-closed qua [ccba_maskara](../../../packages/ccba-maskara/src/ccba_maskara/__init__.py) `detect_secrets_in_text` (`include_pii=False` nhằm bảo toàn nguyên văn số hiệu điều khoản 4 cấp `10.x.y.z` của QCVN/TCVN theo `ADR-0059` — `COND-02`), chỉ dùng `redact_secrets_and_pii` cho log chẩn đoán trong `${XDG_STATE_HOME:-~/.local/state}/ccba-mcp/legal_mcp.log` (thư mục `0o700`, tệp `0o600`).
  - Trong `dgx-spark-toolkit` (`/home/vvc/Codebase/dgx-spark-toolkit/scripts/mcp_server.py`), chuyển thành lớp shim mỏng gọi sang `ccba_legal.mcp_server` ở một PR Spoke riêng, giữ nguyên `explain_architecture_why` cục bộ.
- **Thu gọn & Deprecate `packages/ccba-ai/src/ccba_ai/mcp_server.py` trong 1 chu kỳ:**
  - Gỡ decorator `@mcp.tool()` khỏi 11 hàm dư thừa (`get_gateway_status`, nhóm Plan/Task `create_plan`/`get_plan_status`/`update_phase_status`/`add_plan_tasks`/`update_task_status`/`list_plans`/`save_task_report`, `run_seo_audit`, dead stub `scaffold_idop_project`, `convert_document`), **nhưng giữ nguyên định nghĩa hàm Python và `_resolve_workspace_path`** để toàn bộ test hiện hữu (`packages/ccba-ai/tests/test_mcp_security.py` `#647/#648`, `tests/test_federated_rag.py:167`, `test_antigravity_provider.py:326`) tiếp tục xanh.
  - Giữ tạm 2 tool pháp luật (`search_vietnamese_laws`, `query_legal_ground_truth`) ở trạng thái deprecated và phát `DeprecationWarning` trong `main()` hướng về `ccba-legal mcp`.
  - Vá triệt để 2 lỗ hổng đã phát hiện: sửa `LOG_DIR` (`L73-74`) từ `Path(".md") / "logs"` sang `${XDG_STATE_HOME:-~/.local/state}/ccba-mcp` (`0700`) và quét đệ quy `dict`/`list`/`tuple` trong `privacy_protected`.

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Chỉ Chạy Sau Khi User Xác Nhận `proceed`)

> **Kỷ luật tách Micro-PR (`ADR-0067`):** Chia thành **Pha 0 (cấu hình)** + **3 Atomic Micro-PRs** độc lập trên Hub (mỗi PR `< 200` logic LOC) + **1 PR Spoke mỏng** trên `dgx-spark-toolkit`.

| Pha / PR | Phạm vi tệp tác động | Thay đổi cốt lõi | Cổng kiểm định bắt buộc |
| :--- | :--- | :--- | :--- |
| **Pha 0 (Config-only)** | `~/.gemini/config/mcp_config.json` | Thêm `"microsoft-learn": {"url": "https://learn.microsoft.com/api/mcp"}` bằng `open("w")` giữ nguyên inode cho `fsnotify`. | Xác nhận JSON hợp lệ, có tool `microsoft-learn` `Lazy:`. |
| **Micro-PR 1 (`ccba-harness`)** | [peer_mcp.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py), [seam-contracts.yaml](../../../seam-contracts.yaml#L217-L228), [test_peer_mcp.py](../../../packages/ccba-harness/tests/test_peer_mcp.py) | (`1`) Khóa `dict[Path, threading.Lock]` chuẩn hóa qua `resolve_peer_cli_paths` / `infer_workspace_root_from_prompt` + `resolve_main_worktree_root(eff_root) or eff_root` (`COND-01`) thay cho global `dispatch_lock` (`L218,317`) để worktree dùng chung khóa với repo mẹ; (`2`) kiểm `cancelled_ids` atomically trong `_proc_lock` trước `Popen(..., start_new_session=(os.name != "nt"))`, xóa `active_procs.pop(req_id, None)` ngay khi thoát, xử lý `notifications/cancelled` (`SIGTERM` + daemon `threading.Timer(2.0, ...)` `SIGKILL` không chặn luồng đọc stdio — `COND-01`); (`3`) tỉa `[w for w in workers if w.is_alive()]`; (`4`) bổ sung `run_peer_mcp_cli` vào `peer_dispatch.v1` + re-compile catalog. | `pytest packages/ccba-harness/tests/test_peer_mcp.py -m fast` (`< 2.0s`), `verify-patch --preset ci`, `compile_catalog.py`. |
| **Micro-PR 2 (`ccba-legal-intel`)** | [pyproject.toml](../../../packages/ccba-legal-intel/pyproject.toml), `src/ccba_legal/mcp_server.py` *(mới, `<= 320` LOC)*, [cli.py](../../../packages/ccba-legal-intel/src/ccba_legal/cli.py), [_cli_parser.py](../../../packages/ccba-legal-intel/src/ccba_legal/_cli_parser.py), [AGENTS.md](../../../packages/ccba-legal-intel/AGENTS.md), [SKILL.md](../../../.agents/skills/ccba-legal-intel/SKILL.md), [seam-contracts.yaml](../../../seam-contracts.yaml), `tests/test_legal_mcp_server.py` *(mới)* | (`1`) Thêm dependency `ccba-maskara` và thêm `"../ccba-maskara/src"` vào `[tool.pytest.ini_options].pythonpath` + `[tool.mypy].mypy_path` (`COND-03`); (`2`) tạo `ccba_legal/mcp_server.py` thuần stdlib `stdio` + `requests` đạt `mypy --strict`, 4 tool read-only theo Q1 Dual-Tier fallback (`FederatedLegalEngine._chunks` + `LegalRegistryManager.get_lifecycle` + `ROLE_SPEC_TABLE`), `detect_secrets_in_text` (`REGEX_PATTERNS`) fail-closed trên I/O, `redact_secrets_and_pii` trong `legal_mcp.log` (`0o700`/`0o600` — `COND-02`); (`3`) nối subcommand `mcp` vào `cli.py`/`_cli_parser.py` + `SKILL.md`; (`4`) khai báo Deep Seam `ccba_legal.mcp_server` trong `AGENTS.md` (giữ nguyên `ccba_legal/__init__.py`) và card `legal_rag.v1` đủ `hardware`, `failure_modes`, `owner`, `implementation_packages` (`COND-03`). | `pytest packages/ccba-legal-intel/tests/test_legal_mcp_server.py packages/ccba-legal-intel/tests/test_cli_doc_parity.py -m fast`, `mypy packages/ccba-legal-intel/src --strict`, `check_dependency_contracts.py`, `compile_catalog.py`, `validate_skills.py --enforce-gpi`, `verify-patch --preset ci`. |
| **Micro-PR 3 (`ccba-ai` + Spoke shim)** | [ccba_ai/mcp_server.py](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py), [test_mcp_security.py](../../../packages/ccba-ai/tests/test_mcp_security.py), `dgx-spark-toolkit/scripts/mcp_server.py` *(PR Spoke riêng)* | (`1`) Gỡ `@mcp.tool()` khỏi đúng 11 hàm non-legal (`get_gateway_status`, `create_plan`, `update_phase_status`, `get_plan_status`, `list_tasks`, `add_task`, `claim_task`, `complete_task`, `run_seo_audit`, `scaffold_idop_project`, `convert_document` — `COND-04`) giữ Python callables cho `#647/#648`; (`2`) tính động `${XDG_STATE_HOME:-~/.local/state}/ccba-mcp/mcp_server.log` bên trong `log()` (`0o700`/`0o600` — `COND-04`); (`3`) bỏ `try/except` nuốt `ValueError` ở `_scan_output` (`L115-118`) khi nâng cấp quét đệ quy `dict`/`list`/`tuple`/`set` (`COND-04`); (`4`) phát `DeprecationWarning` ở `main()`; (`5`) làm shim Spoke tại `dgx-spark-toolkit`. | `pytest packages/ccba-ai/tests/test_mcp_security.py packages/ccba-ai/tests/test_mcp_legal_search.py packages/ccba-ai/tests/test_antigravity_provider.py tests/test_federated_rag.py -m fast`, `verify-patch --preset ci`. |
| **Pha 2 *(Trì hoãn)*** | `ccba-idop-context` Read-Only | Chỉ mở khi có commit thực tế từ `tta`/`tat`/`mtt` trên Spoke từ xa + sau khi ban hành ADR phân định quyền sở hữu dữ liệu IDOP $\leftrightarrow$ ERP. | — |
| **Vùng cấm vĩnh viễn** | `IBST_UNIFIED_ERP` (`31v`, `:5433`, `:8082`), 13 Apply CLIs IDOP, `hermes_executive_mcp.py` | Tuyệt đối **không** mở MCP IDE cho các vùng này. | Kiểm tra quy tắc kiến trúc trong review PR. |

---

## 4. Nhật Ký Peer Plan Audit (Pre-Impl Gate — `ADR-0067`)

- **Pass 1 (`audit_plan`):** `session_id: efd224ef-b7a3-45f9-99cc-8aff3db6403c` · Model: `gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]` *(sau failover `grok-4.7` 24h quota & `claude-opus-5-5-high` gateway cooldown)* · Verdict: **`APPROVE_PLAN`** · Risk Score: **`2`** · Blocking Conditions: **`0`** · Chi phí ước lượng: `$0.3659` (`374.59s`, `7` model calls, `404,011` cached read tokens).
- **Đối soát & Tiếp thu điều kiện (`100%` `[ADOPT_AS_IS]`):**

| ID | Nội dung trọng yếu | Trạng thái Triage | Neo `file:line` đã xác minh |
| :--- | :--- | :--- | :--- |
| **`COND-01`** | Chuẩn hóa `lock_root` qua `resolve_peer_cli_paths` + `resolve_main_worktree_root`, kiểm `cancelled_ids` dưới `_proc_lock` trước `Popen`, `active_procs.pop`, daemon `threading.Timer(2.0)` `SIGKILL` | `[ADOPT_AS_IS]` (`blocking: false`) | [_peer_sync.py#L293-L337](../../../packages/ccba-harness/src/ccba_harness/_peer_sync.py#L293-L337) |
| **`COND-02`** | Tách `detect_secrets_in_text` (`REGEX_PATTERNS` only) cho I/O MCP để bảo toàn `10.x.y.z` QCVN/TCVN (`ADR-0059`), chỉ dùng `redact_secrets_and_pii` trong `legal_mcp.log` (`0o700`/`0o600`) | `[ADOPT_AS_IS]` (`blocking: false`) | [_rules.py#L92-L120](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py#L92-L120) |
| **`COND-03`** | Thêm `"../ccba-maskara/src"` vào `pythonpath`/`mypy_path`; điền đủ trường card `legal_rag.v1`; kiểm `engine._chunks` tách rỗng vs BM25 `0.0`; dùng `LegalRegistryManager().get_lifecycle(so_hieu)` + `ROLE_SPEC_TABLE` | `[ADOPT_AS_IS]` (`blocking: false`) | [pyproject.toml#L49-L75](../../../packages/ccba-legal-intel/pyproject.toml#L49-L75), [registry.py#L145-L149](../../../packages/ccba-legal-intel/src/ccba_legal/registry.py#L145-L149) |
| **`COND-04`** | Đúng 11 hàm cần gỡ `@mcp.tool()`; xóa `try/except` nuốt `ValueError` ở `_scan_output`; giải quyết động `XDG_STATE_HOME/ccba-mcp` bên trong `log()` (`0o700`/`0o600`) | `[ADOPT_AS_IS]` (`blocking: false`) | [mcp_server.py#L73-L118](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py#L73-L118) |
| **`COND-SAME-FAMILY-REVIEW`** | Ghi nhận review thực hiện trên `gemini-4-carbon-high [FALLBACK]` (tự động gắn từ failover engine) | `INFO` (`blocking: false`) | — |

- **Post-Impl Peer Audits & Merge Receipts (`0` blocking):**
  - `PR #983` (`b0e4828e`): `f41e095f` (`gemini-4-hydrogen-xhigh`, `APPROVE_WITH_CONDITIONS`, Risk `2`, tiếp thu `COND-01..03`).
  - `PR #984` (`bf76f9d0`): `5719bef4` (`gemini-4-carbon-high`, `APPROVE_WITH_CONDITIONS`, Risk `2`, tiếp thu `COND-PR2-01..03`).
  - `PR #985` (`3a37b059`): `e333e7f7` (`gemini-4-hydrogen-xhigh`, `APPROVE_WITH_CONDITIONS`, Risk `2`, tiếp thu `COND-PR3-01..02`).
  - `Spark #332` (`2013b75`): `593aa507` (`gemini-3.8-flash-high`, `APPROVE`, Risk `1`, `0` điều kiện).

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
