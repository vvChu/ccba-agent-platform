# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Khép Kín Khai Thác MCP (`RAG_SERVICE_TOKEN`, `2` `SKILL.md`) & Vệ Sinh Đa Kho

> **Ngày chốt:** `2026-12-03`  
> **Baseline:** `main @ a32400fc` (sau `PR #983`–`#987` trên Hub & `Spark #332` `2013b75`)  
> **Báo cáo liên quan:** [research-mcp-architecture-hub-spoke-idop-ccba-way.md](../research_and_studies/research-mcp-architecture-hub-spoke-idop-ccba-way.md), [2026-12-03_mcp_architecture_hub_spoke_idop_grilling_resolution.md](2026-12-03_mcp_architecture_hub_spoke_idop_grilling_resolution.md)  
> **Biên lai ADR-0061:** `scripts/governance/compile_catalog.py --in legal_query --out legal_rag_results --json` → khớp `legal_rag.v1` (`ccba_legal.mcp_server:run_legal_mcp_cli,serve_legal_mcp`), `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` (`status: BLOCKED` / `reason: health_timeout` tại thời điểm lập kế hoạch trước khi cấp `RAG_SERVICE_TOKEN` cho `:8005`)  
> **Trạng thái:** `COMPLETED — PR #988 (e41a51ed) & PR-2 (docs/skills-mcp-integration-and-report)`  
> **Báo cáo Peer Audit:** Pass 1 (`006d90dd-6a4c-4443-970b-020e12807203`, `.md/peer_exchange/grok_mcp_followup_polish_plan.md`) · Post-Impl `PR #988` (`53b38401-d1dc-48f4-8532-dbefd0a41a28`, `APPROVE`, Risk `1`, `0` blocking)

---

## 1. Bước 0 — Tiền Khởi Động (`in-your-own-words`, `sharpen`, Outside Check)

- **Diễn giải lại bằng lời của Agent (`in-your-own-words`):** Các đề xuất còn lại sau đợt phát hành MCP Pha 0–1 nhằm khép kín vòng đời vận hành thực tế thay vì mở rộng thêm server mới: (`1`) cấp `RAG_SERVICE_TOKEN` an toàn đa tầng cho `ccba-legal-rag` để gọi được `:8005` online thay vì kẹt `HTTP 401`; (`2`) cập nhật `ccba-legal-intel` và `ccba-sharepoint-iac` để Agent tự động định tuyến sang 2 MCP mới; và (`3`) đưa tệp báo cáo untracked tại `.md/reports/` vào Git cùng việc fast-forward nhánh `master` của `dgx-spark-toolkit` lên `PR #332` trong khi giữ nguyên WIP khác.
- **Dữ kiện thực tế đã xác minh (`facts`):**
  - `RAG_SERVICE_TOKEN` (cùng `RAG_AUTH_REQUIRED`) đã có trong `/home/vvc/Codebase/dgx-spark-toolkit/.env`, nhưng vắng mặt trong `.env` của Hub và `os.environ` của tiến trình Antigravity Linux GUI (`mcp_config.json`), khiến `inspect_vector_stats` gặp `HTTP 401`.
  - [`ccba-legal-intel/SKILL.md`](../../../.agents/skills/ccba-legal-intel/SKILL.md#L7-L8) mới khai báo `seam_ids: [legal_ingest.v1]` (thiếu `legal_rag.v1` đã đăng ký ở [`seam-contracts.yaml#L256-L269`](../../../seam-contracts.yaml#L256-L269)).
  - [`m365-official-sources-and-capability-audit.md#L42-L43`](../../../.agents/skills/ccba-sharepoint-iac/references/m365-official-sources-and-capability-audit.md#L42-L43) vẫn đặt `search_web(domain="learn.microsoft.com", ...)` thay vì ưu tiên `microsoft-learn` MCP (`microsoft_docs_search` / `microsoft_docs_fetch`).
  - `.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md` (`0` `file:///`, `0` Maskara findings) là tệp phân tích đồng cấp với `*_analysis.md` đã track trong `.md/reports/`. Bên `dgx-spark-toolkit`, `origin/master @ 2013b75` chỉ chạm `scripts/mcp_server.py` và `tests/test_legal_mcp_shim.py`, tách biệt hoàn toàn với `42` thay đổi `.agents/` / `PEER_HANDSHAKE.md`.
- **Outside Check (`exit 0` & live MCP):**
  1. Khi cấu hình `RAG_SERVICE_TOKEN` trong `~/.config/ccba-mcp/rag.env` (`0600`) hoặc Hub `.env`, gọi live `call_mcp_tool("ccba-legal-rag", "inspect_vector_stats")` phải trả JSON số liệu Milvus/Neo4j thật từ `:8005` (hết `HTTP 401`).
  2. `validate_skills.py --enforce-gpi`, `compile_catalog.py --check`, `wiki_health_linter.py`, `validate_docs.py --changed`, và `verify-patch --preset skill` đều trả về `exit 0`.

### `ADR-0067` Tradeoff Card (`ONE_WAY_DOOR`: Frontmatter `seam_ids` / `SKILL.md` Portal Catalog + Env Token Resolution)
- **Core Invariant:** Nạp `RAG_SERVICE_TOKEN` / `RAG_SERVICE_URL` fallback trong `ccba_legal.mcp_server` luôn ưu tiên `os.environ` trước `cwd/.env` và `${XDG_CONFIG_HOME:-~/.config}/ccba-mcp/rag.env` (`0700`/`0600`), chỉ đọc khóa cho phép (`RAG_SERVICE_TOKEN`, `RAG_SERVICE_URL`), không làm rò host env sang unit tests cô lập; đồng thời `ccba-legal-intel/SKILL.md` (`legal_rag.v1`) và `ccba-sharepoint-iac` phải biên dịch đồng bộ qua `compile_catalog.py` & `compile_skills_docs.py --write`.
- **Invalidation Condition:** Nếu Antigravity IDE hỗ trợ nạp `.env` theo workspace cho server `stdio` MCP hoặc dịch vụ `:8005` chuyển sang mTLS / OAuth token exchange, helper đọc `.env` trong `ccba_legal.mcp_server` có thể thu gọn về `os.environ` thuần mà không đổi tool schema; nếu `microsoft-learn` remote MCP ngưng hoạt động, `ccba-sharepoint-iac` tự rơi về fallback `search_web(domain="learn.microsoft.com", ...)` vốn giữ nguyên.
- **Git Hunk Reference:** [`mcp_server.py#L102-L135`](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py#L102-L135), [`ccba-legal-intel/SKILL.md#L1-L20`](../../../.agents/skills/ccba-legal-intel/SKILL.md#L1-L20), [`ccba-sharepoint-iac/SKILL.md#L1-L15`](../../../.agents/skills/ccba-sharepoint-iac/SKILL.md#L1-L15).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3` — User xác nhận `"đồng ý"` 3/3)

### `Q1` — Nạp `RAG_SERVICE_TOKEN` An Toàn Đa Tầng Cho `ccba-legal-rag` (`Đồng ý`)
- Bổ sung helper chuẩn thư viện chuẩn trong [`ccba_legal/mcp_server.py`](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py#L102-L135) đọc fallback biến `RAG_SERVICE_URL` và `RAG_SERVICE_TOKEN` theo thứ tự ưu tiên:
  1. `os.environ.get(key)` *(ưu tiên tuyệt đối — CI, shell, `${VAR}`, remote Spoke override)*,
  2. Tệp `.env` của `cwd` hiện tại (`Path.cwd() / ".env"`, vốn đang được gitignore trên Hub),
  3. Tệp cấu hình XDG riêng từng user: `${XDG_CONFIG_HOME:-~/.config}/ccba-mcp/rag.env` *(thư mục `0o700`, tệp `0o600`, không bao giờ đọc trỏ sang thư mục repo Spoke)*.
- Chỉ chấp nhận đúng 2 khóa (`RAG_SERVICE_TOKEN`, `RAG_SERVICE_URL`), bỏ qua dòng comment `#`/trống, hỗ trợ tùy chọn tiền tố `export ` và bóc dấu ngoặc kép/đơn khớp cặp ở hai đầu; không sửa `os.environ` toàn cục để tránh side-effect giữa các lần gọi; giữ `ccba_legal/mcp_server.py <= 800` dòng và mỗi hàm `<= 50` dòng (`mypy --strict`).
- Unit tests trong [`test_legal_mcp_server.py`](../../../packages/ccba-legal-intel/tests/test_legal_mcp_server.py) cô lập `cwd` + `XDG_CONFIG_HOME` vào `tmp_path` để xác minh cả thứ tự ưu tiên (`os.environ > cwd/.env > XDG/ccba-mcp/rag.env`) lẫn bảo đảm test cũ không bị nhiễu bởi cấu hình host.

### `Q2` — Cập Nhật Đồng Bộ `2` `SKILL.md` (`ccba-legal-intel` & `ccba-sharepoint-iac`) + Recompilation Gate (`Đồng ý`)
1. [`ccba-legal-intel/SKILL.md`](../../../.agents/skills/ccba-legal-intel/SKILL.md) (`1.0.0 -> 1.1.0`): thêm `legal_rag.v1` vào `seam_ids` (thành `[legal_ingest.v1, legal_rag.v1]`) và bổ sung hướng dẫn ngắn tại Mục 3 ưu tiên `ccba-legal-rag` MCP (`search_legal_corpus`, `validate_legal_citation`, `inspect_vector_stats`, `inspect_document_preview`) khi truy vấn `:8005` từ Antigravity IDE (vốn bị `HTTP_PROXY` chặn nếu gọi HTTP trong `run_command`), giữ nguyên `ccba_legal query/get-clause/get-table` cho OKF cục bộ.
2. [`ccba-sharepoint-iac/SKILL.md`](../../../.agents/skills/ccba-sharepoint-iac/SKILL.md) (`1.4.2 -> 1.4.3`) & [`references/m365-official-sources-and-capability-audit.md#L42-L43`](../../../.agents/skills/ccba-sharepoint-iac/references/m365-official-sources-and-capability-audit.md#L42-L43): cập nhật bước 1 của *Live Lookup Playbook* và Mục 2 ưu tiên `microsoft-learn` MCP (`microsoft_docs_search`, `microsoft_docs_fetch`) cho cổng *M365 Native-First Gate*, giữ `search_web(domain="learn.microsoft.com", ...)` làm fallback.
3. Chạy trọn bộ **Recompilation Gate**: `compile_catalog.py` + `compile_skills_docs.py --write` (cùng `# APPROVED: recompilation gate` trên commit PR docs/skills nếu `simplify_gate` kiểm chạm portal diff) + `validate_skills.py --enforce-gpi` + `verify-patch --preset skill`.

### `Q3` — Vệ Sinh Đa Kho (`Hub .md/reports/` & `Spark PR #332`) + Khoanh Vùng Việc Lớn (`Đồng ý`)
1. Đưa nguyên trạng tệp `.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md` (`0` thay đổi nội dung gốc) vào Git trong PR docs/skills trên Hub, xóa sạch trạng thái untracked `??` trên `main`.
2. Trên Spoke `/home/vvc/Codebase/dgx-spark-toolkit`: chạy `git merge --ff-only origin/master` (`81b9d15` $\to$ `2013b75`) kéo `PR #332` về local để đồng bộ runtime shim, giữ nguyên `100%` `42` thay đổi `.agents/` và `.md/peer_exchange/PEER_HANDSHAKE.md` đang làm dở của phiên khác.
3. Giữ **ADR Sở hữu dữ liệu IDOP $\leftrightarrow$ ERP** và triển khai tiếp **`IDOP-CCBA-WAY WF13`** ở các phiên `/ccba-new-feature` độc lập sau khi đóng xong đợt hoàn thiện MCP này.

---

## 3. Kế Hoạch Tách Atomic Micro-PRs (`ADR-0067`)

| Hạng Mục / PR | Phạm Vi Tệp | Thay Đổi Chính | Cổng Kiểm Định |
|---|---|---|---|
| **PR-1 (`feat/legal-mcp-env-token`)** | [`packages/ccba-legal-intel/src/ccba_legal/mcp_server.py`](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py), [`packages/ccba-legal-intel/tests/test_legal_mcp_server.py`](../../../packages/ccba-legal-intel/tests/test_legal_mcp_server.py) | Thêm `_read_mcp_env_var(key)` (`os.environ > cwd/.env > XDG/ccba-mcp/rag.env`, `<= 45` LOC), nối vào `_resolve_rag_url` & `_rag_http` (`allow_redirects=False` giữ nguyên), bổ sung unit test cô lập `tmp_path` + `XDG_CONFIG_HOME`; giữ nguyên `ccba_legal/__init__.py` (`covered_sha256`). | `pytest packages/ccba-legal-intel/tests/test_legal_mcp_server.py -m fast`, `mypy packages/ccba-legal-intel/src --strict`, `verify-patch --preset code --target packages/ccba-legal-intel`, `8/8` CI PASS. |
| **PR-2 (`docs/skills-mcp-integration-and-report`)** | [`ccba-legal-intel/SKILL.md`](../../../.agents/skills/ccba-legal-intel/SKILL.md), [`ccba-sharepoint-iac/SKILL.md`](../../../.agents/skills/ccba-sharepoint-iac/SKILL.md), [`m365-official-sources-and-capability-audit.md`](../../../.agents/skills/ccba-sharepoint-iac/references/m365-official-sources-and-capability-audit.md), `catalog.yaml`, `docs/index.html`, `.md/reports/idop_airtable_oss_vs_hub_spoke_assessment.md`, decision log + `index.md` + `log.md` | Cập nhật 2 skills (`legal_rag.v1` + `microsoft-learn`), chạy `compile_catalog.py` + `compile_skills_docs.py --write`, đưa báo cáo `.md/reports/` & biên bản Grilling vào Git. | `validate_skills.py --enforce-gpi`, `wiki_health_linter.py`, `validate_docs.py --changed`, `verify-patch --preset skill`, `door-triage --enforce-tradeoff-card`, `8/8` CI PASS. |
| **Hậu Merge PR-1/2 (Local Config & Spark `ff-only`)** | `~/.config/ccba-mcp/rag.env` (`0600`, không commit), `/home/vvc/Codebase/dgx-spark-toolkit` | Copy riêng khóa `RAG_SERVICE_TOKEN` vào `~/.config/ccba-mcp/rag.env` (`0600`), smoke-test live `inspect_vector_stats` trên `ccba-legal-rag`, và chạy `git merge --ff-only origin/master` trên `dgx-spark-toolkit` (bảo toàn 42 diffs `.agents/`). | Live `call_mcp_tool(inspect_vector_stats)` trả số liệu `:8005`, `git status` trên Hub sạch `100%`. |

---

## 4. Nhật Ký Peer Plan Audit (Pre-Impl Gate — `ADR-0067`)

- **Pass 1 (`audit_plan`):** `session_id: 006d90dd-6a4c-4443-970b-020e12807203` · Model: `gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]` *(sau `grok-4.7` 24h quota & `claude-opus-5-5-high` cooldown)* · Verdict: **`APPROVE_PLAN`** · Risk Score: **`2`** · Blocking Conditions: **`0`** · Chi phí ước lượng: `$0.4433` (`314.63s`, `9` model calls).
- **Đối soát & Tiếp thu điều kiện (`100%` `[ADOPT_AS_IS]`):**

| ID | Nội dung trọng yếu | Trạng thái Triage | Neo `file:line` đã xác minh |
|---|---|---|---|
| **`COND-PLAN-01`** | Cô lập `XDG_CONFIG_HOME`, `cwd` (`tmp_path`) và `RAG_SERVICE_TOKEN`/`RAG_SERVICE_URL` trong fixture `autouse=True` (`_clear_engine_cache`); kiểm `cand.is_file()`, `Path(xdg).is_absolute()`, và cắt inline ` #...` cho value không bọc ngoặc | `[ADOPT_AS_IS]` (`blocking: false`) | [`test_legal_mcp_server.py#L31-L34`](../../../packages/ccba-legal-intel/tests/test_legal_mcp_server.py#L31-L34), [`mcp_server.py#L102-L135`](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py#L102-L135) |
| **`COND-PLAN-02`** | Stage đầy đủ output của `compile_catalog.py` & `compile_skills_docs.py --write` trên `catalog.yaml` & `docs/`; giữ nguyên `description`/`triggers` (`test_collision_cluster_stay_off_routing`), dưới trần `3500` LF tokens, không `RE_BASHISMS` | `[ADOPT_AS_IS]` (`blocking: false`) | [`ccba-legal-intel/SKILL.md#L1-L42`](../../../.agents/skills/ccba-legal-intel/SKILL.md#L1-L42), [`ccba-sharepoint-iac/SKILL.md#L72-L110`](../../../.agents/skills/ccba-sharepoint-iac/SKILL.md#L72-L110) |
| **`COND-PLAN-03`** | Chạy `python scripts/validate_docs.py . --changed` truyền tường minh `.`, kèm `test_telemetry_economy.py`, `test_skill_taxonomy_and_gates.py`, `test_skills_docs_integrity.py`; giữ chuẩn `LOG_HEADER_RE` ở `.md/knowledge/log.md` | `[ADOPT_AS_IS]` (`blocking: false`) | `scripts/governance/cli.py:34-38`, `scripts/governance/wiki_health_linter.py:29-31` |
| **`COND-SAME-FAMILY-REVIEW`** | Ghi nhận review chạy trên Gemini fallback cùng họ | `INFO` (`blocking: false`) | — |

- **Post-Impl Peer Audit (`PR #988` `e41a51ed`):** `audit_direct` session `53b38401-d1dc-48f4-8532-dbefd0a41a28` (`rag-core [FALLBACK]`) $\to$ Verdict: **`APPROVE`**, Risk Score: **`1`**, Blocking Conditions: **`0`** (`7/7` `test_legal_mcp_server.py`, `mypy --strict` `0` lỗi, `verify-patch --preset code` `4/4` PASS, `8/8` GitHub CI PASS).

---
*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
