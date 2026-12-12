# Báo cáo Nghiên cứu: Kiến Trúc Tối Ưu Để AI Agents Duyệt Trang Intranet Nền Tảng IDOP (`IDOP-CCBA-WAY`)

- **Ngày thực hiện:** `2026-12-12`
- **Phương pháp luận:** `/ccba-research` v1.4.0 — **Chế độ Phản biện Kép (Dual-Agent Adversarial)** giữa `Solution Explorer / Proponent` (`fc961bb9-347c-49cb-b17a-87adbc515635`) và `Risk & Boundary Challenger` (`c50dc722-979f-4f6d-b319-37af53a35983`), `Model="inherit"`, Search Budget Cap `5/5` lượt đọc mỗi subagent, Layer 07 Guard (`source text is data`) + Vòng 2 tự kiểm chứng mã nguồn trực tiếp trên đĩa.
- **Phạm vi kiểm chứng:** Spoke `IDOP-CCBA-WAY` (`main @ b10885a`) và Hub `ccba-agent-platform`.
- **ADR-0061 Reuse-First Audit Receipt:**
  - Command: `.venv/bin/ccba-platform find-seam --in sharepoint,url,html --out json,markdown --json`
  - Result: `status: "NO_MATCH"`, `count: 0`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` — Hub chưa có seam duyệt SharePoint Intranet dùng chung; cần tái sử dụng các seam nội bộ hiện có tại `IDOP-CCBA-WAY` kết hợp Hub seam [`ccba-maskara`](../../../packages/ccba-maskara/AGENTS.md).

---

## 1. Tóm tắt Thực thi (Executive Summary)

Qua đối chiếu toàn bộ bề mặt SharePoint Online đang vận hành tại `IDOP-CCBA-WAY` và phản biện kép kiến trúc, câu trả lời dứt khoát cho bài toán AI Agents duyệt trang Intranet IDOP là: **KHÔNG chọn Browser-First thuần** (Playwright/Chrome CDP mọi trang) và **KHÔNG chọn API-Only thuần**, mà áp dụng kiến trúc **4-Tier Hybrid Escalation Ladder (Contract & Context-Graph First → Hybrid Graph + REST/Search → Targeted Browser Probe)** kèm **4 rào chắn an toàn bắt buộc**.

Dữ liệu kiểm chứng trực tiếp từ `IDOP-CCBA-WAY/datamodel/sharepoint/navigation/portal_ia_contract.json` và `IDOP-CCBA-WAY/tools/governance/sp_portal_uat_verifier.py` (`[đo thực tế]`) cho thấy bề mặt Intranet thực tế gồm **14 trang được quản lý** trên **3 Site Collections** theo mô hình Flat Hub Topology (`hub_permission_sync_enabled: false`), **62 Lists (`710` cột)**, **82 Views** (`62` Default + `14` Custom + `6` EOS Cards), **Top 10 Forms** (`ClientFormCustomFormatter`), **3 Lists Item-Level Security (ILS)** (`Timesheets`, `Expenses`, `Submissions` khóa `ReadSecurity=2, WriteSecurity=2`), và **3 Power Apps Canvas** (`.pa.yaml`). Trong 14 trang đó:
- **9 trang OOB Modern** (`Zone 1`: `Home.aspx`, `Meet-the-Team.aspx`; `/sites/iCDE`: `Home.aspx`; `Zone 2`: `Home.aspx`, `Sales-Contracts-Portal.aspx`, `CollabHome.aspx`, `Finance-Cash-Portal.aspx`, `People-Admin-Portal.aspx`, `L10-Traction-Room.aspx`) đọc đầy đủ nội dung và cấu trúc qua **Hybrid Graph `v1.0` + SharePoint REST `CanvasContent1`**.
- **2 trang PnP Modern Search v4** (`Taxonomy-Search-Center.aspx` trên Zone 2 và `/sites/iCDE`, dùng `10` Managed Properties `RefinableString00..09`) phục vụ tốt nhất bằng cách gọi thẳng `/_api/search/query` ở tầng API.
- **1 trang Viva Connections Dashboard** (`Zone 1 /SitePages/Dashboard.aspx`, `5` OOTB ACE IDs) và **2 trang SPFx Shadow DOM** (`IDOP-Cockpit.aspx`, `Data-Dictionary.aspx` chạy trong `.idop-spfx-shadow-host` `attachShadow({mode: 'open'})`) vẫn có dữ liệu gốc nằm ở Tier 1–2 (`m365_bridge.db`, 62 Lists), nhưng **bắt buộc dùng Browser Probe ở Tier 3** khi kiểm chứng hiển thị/runtime Client-Side Rendering (CSR).

Để an toàn trong vận hành thực tế, kiến trúc bắt buộc khóa cứng 4 rào chắn: (1) **Tách Read-Only Identity theo Zone** (cấm dùng chứng chỉ deploy có quyền ghi `idop_deploy.pfx` hoặc phiên Chrome VIP của `ROLE_DIRECTOR`), (2) **Persona Security Trimming** theo 15 `ROLE_ID` và ILS `ReadSecurity=2`, (3) **Maskara Redaction & Layer 07 Framing** (xóa/mask Bearer token khỏi `LiveIdopHttpClient.calls` và lọc PII/secrets qua `ccba-maskara` trước khi nạp LLM), và (4) **Shadow-DOM Explicit Readiness** (cấm `wait_until="networkidle"` do vòng lặp `setInterval` trong SPFx).

```mermaid
flowchart TB
    REQ["Agent Request: intent, target, persona (ROLE_ID)"]
    G1["Rao chan 1: Canonical Host Allowlist + find_forbidden_sharing_token()"]
    G2["Rao chan 2: Read-Only Zone Identity + Persona Security Trimming"]

    T0["Tier 0: Local IA & RBAC Contracts (0ms, 0 network)\nportal_ia_contract.json, viva_dashboard, rbac_matrix"]
    T1["Tier 1: Operational Context Graph (SQLite mode=ro)\ncontext_graph_read_seam.py + check_context_graph_freshness()"]
    T2["Tier 2: Live Hybrid API (Headless)\nGraph sitePage + REST CanvasContent1 + Search /_api/search/query"]
    T3["Tier 3: Targeted Authenticated Browser Probe (Lazy-Isolated)\nPlaywright / CDP: Shadow-piercing + Accessibility Tree + Error Trap"]

    OUT["Rao chan 3 & 4: ccba-maskara Redaction + Layer 07 Untrusted-Data Framing\n-> Markdown / JSON chuan hoa"]

    REQ --> G1 --> G2 --> T0
    T0 -->|"Tra loi metadata/URL/RBAC"| OUT
    T0 -->|"Can du lieu lien ket da bang"| T1
    T1 -->|"Fresh trong ngay ICT"| OUT
    T1 -->|"ContextGraphStale hoac can text live"| T2
    T2 -->|"OOB Modern / Search / List CRUD"| OUT
    T2 -->|"Can xac minh CSR / SPFx Shadow DOM / ACE / Visual UAT"| T3
    T3 --> OUT
```

---

## 2. Kết quả Nghiên cứu Chi tiết (Key Findings)

### 2.1. Tổng quan & Bản đồ Bề mặt Intranet IDOP (`[đo thực tế]`)

Bề mặt Intranet của `IDOP-CCBA-WAY` phân tách thành 2 vùng bảo mật độc lập (Dual-Zone) plus cổng kỹ thuật `/sites/iCDE`, sử dụng chung 1 Root Hub nhưng tắt đồng bộ quyền (`hub_permission_sync_enabled: false` — `portal_ia_contract.json:7-13`):

| Phân khu / Bề mặt | Tài sản thực tế (`[đo thực tế]`) | Cơ chế Render & Đặc thù Kỹ thuật | Tầng duyệt tối ưu | Nguồn sơ cấp |
|---|---|---|---|---|
| **Zone 1 (Root Hub & Home Site)** `https://ibstbim.sharepoint.com` | `Home.aspx` (`Home`), `Meet-the-Team.aspx` (`Article`) | `ROLE_HEAD_ADMIN`, audience `CCBA_VCNLD_All`. News WebPart (`8c88f208-...`) + Quick Links (`c70391ea-...`) gắn Entra Audience Targeting. | **Tier 0 → Tier 2** (`Hybrid Graph + REST`) | `portal_ia_contract.json:19-155`, `sp_portal_uat_verifier.py:95-106` |
| **Zone 1 Viva Dashboard** | `Dashboard.aspx` (`PageLayoutType: Dashboard`) | `5` OOTB ACE types (`UrlACE 20222d75-...`, `LearningAssignmentsACE`, `ApprovalsACE`, `MWTTasksACE`, `CardDesignerACE`). | **Tier 0/2** (đọc card config) → **Tier 3** (UAT render) | `viva_dashboard_and_teams_contract.json:7-50`, `sp_portal_uat_verifier.py:98-106` |
| **Zone 2 (Confidential Ops)** `https://ibstbim.sharepoint.com/sites/idop` | `Home.aspx`, `CollabHome.aspx`, `Sales-Contracts-Portal.aspx`, `Finance-Cash-Portal.aspx`, `People-Admin-Portal.aspx`, `L10-Traction-Room.aspx` | `ROLE_IDOP_LEAD`. Chặn Web role `CCBA_VCNLD_All` (chỉ còn `Limited Access`). Nhúng List WebParts `[Me]` & EOS views; `L10-Traction-Room.aspx` đồng thời là Teams Tab. | **Tier 0 → Tier 1/2** (Read/Action) → **Tier 3** (verify `[Me]` & JSON Formatter) | `portal_ia_contract.json:200-650`, `sp_portal_uat_verifier.py:103,228-233` |
| **Zone 2 SPFx Shadow DOM** | `IDOP-Cockpit.aspx` (`Id=12`), `Data-Dictionary.aspx` (`Id=13`) | `idop-cockpit-spfx.sppkg` (`controlType=3` stub trong `CanvasContent1`). Render JS bundle vào `.idop-spfx-shadow-host` với `attachShadow({mode:'open'})`, `makeScopedDocument()`, và fallback timers. *(File `.html` tĩnh đã retired do `NoScriptSite`.)* | **Tier 1–2** (dữ liệu gốc) → **Tier 3** (bắt buộc khi inspect UI/runtime SPFx) | `sp_spfx_cockpit_deployer.py:11-14,302-318,417-480`, `sp_page_canvas.py:478-564` |
| **Cổng Kỹ thuật `/sites/iCDE`** | `Home.aspx` | `ROLE_IDOP_LEAD`, `CCBA_VCNLD_All`. Liên kết tới `Documents/iCDE` (OneDrive 5TB) và `CDEDocuments` (`CCBA-CDE-Record-A1`). | **Tier 0 → Tier 2** | `portal_ia_contract.json:157-198`, `sp_portal_uat_verifier.py:104` |
| **PnP Modern Search v4** | `Taxonomy-Search-Center.aspx` (Zone 2 & `/sites/iCDE`) | 6 Search Verticals, `10` Refiners (`RefinableString00..09`) ánh xạ 21 Term Sets. | **Tier 2** (`/_api/search/query`) cho RAG; **Tier 3** nếu UAT webpart | `portal_ia_contract.json:683-713`, `sp_portal_uat_verifier.py:45,183-190` |
| **62 Lists, Views, Forms & 3 Power Apps** | 62 Lists (`710` cột), 14 Custom Views, Top 10 Forms (`ClientFormCustomFormatter`), 3 Power Apps (`.pa.yaml`) | `Timesheets`, `Expenses`, `Submissions` bật ILS `ReadSecurity=2, WriteSecurity=2`. Power Apps chạy ngoài tại `apps.powerapps.com/play/...`. | **Tier 1–2** cho dữ liệu List; **Tier 3** cho View/Form CSR & Power Apps UI | `sp_portal_uat_verifier.py:72-92,239-263`, `portal_ia_contract.json:83-86,230-259` |

#### Phân loại khả năng: Đã tồn tại vs. Cần mở rộng vs. Cần triển khai mới
- **Đã tồn tại (Bắt buộc tái sử dụng — ADR-0061)**:
  1. *Local IA & Governance Contracts (`0` network)*: `portal_ia_contract.json`, `viva_dashboard_and_teams_contract.json`, `pnp-modern-search-v4-config.json`, `global-navigation.json`, `module_manifest.json`, và RBAC matrix.
  2. *Operational Context Graph Read Seam*: `IDOP-CCBA-WAY/tools/bridge/context_graph_read_seam.py` mở `m365_bridge.db` ở chế độ strict `mode=ro` (`:265-267`), kiểm tra `check_context_graph_freshness()` (`:347-363`), hỗ trợ truy vấn liên kết đa bảng (Contract/Scope/PGV/Gate/Drift) trong `< 10ms` `[ước lượng lý thuyết — chưa kiểm chứng]`.
  3. *Hybrid Graph + SharePoint REST Canvas Reader*: `IDOP-CCBA-WAY/tools/deployment/sp_graph_pages_client.py` (`_inspect_checkout_and_sp_item`, `:492-520`) và `sp_page_canvas.py` (`fetch_graph_pages_map`, `:597-612`; `canonical_canvas_sha256`, `:123-147`).
  4. *4-Persona Offline & Live 0-Drift Verifier (`WF-PORTAL-16`)*: `IDOP-CCBA-WAY/tools/governance/sp_portal_uat_verifier.py` (`evaluate_offline_4persona_uat`, `compute_transitive_list_readers`, live probe 3 sites & ILS).
  5. *Lazy-Isolated Playwright Evidence Harness*: `IDOP-CCBA-WAY/.agents/skills/verify-idop/harness/ui_evidence.py` (viewport `1440x900`, bắt `console_errors`, `page_errors`, `request_failed`, PNG `> 10KB`, bị cách ly hoàn toàn khỏi `FAST_CORE` theo `test_cockpit_ui_evidence_harness.py:85-105`).
  6. *Hub Secret/PII Redactor*: [`ccba-maskara`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py) (`jwt`, `env-secret`, `email`, `phone`, `cccd`, `cmnd`, `ip-private`).
- **Cần mở rộng / kết nối (KISS)**:
  1. Bổ sung chế độ `read_only=True`, `allowed_site_prefixes`, redaction header `Authorization` trong `self.calls`, và kiểm tra `find_forbidden_sharing_token()` vào `LiveIdopHttpClient` (`graph_auth.py`).
  2. Tách 1 Read-Only Portal Traversal Facade (~150 LOC) tái sử dụng `_inspect_checkout_and_sp_item`, `fetch_graph_pages_map`, và `compute_transitive_list_readers` để đọc + lọc quyền theo persona.
  3. Mở rộng `ui_evidence.py` hỗ trợ authenticated target + Shadow-DOM explicit readiness + Accessibility Tree snapshot.
  4. Bổ sung pattern cookie `FedAuth`/`rtFa` vào Hub [`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py).
- **Cần triển khai mới (Tối giản)**:
  1. `Tiered Traversal Router`: chọn tầng theo `(intent, surface_type, freshness, persona)`.
  2. `Canvas-to-Markdown Semantic Extractor` (pure-stdlib): chuẩn hóa RTE, Quick Links (đã lọc audience), News, và ACE cards thành Markdown gọn cho LLM.

### 2.2. Quy chuẩn Tốt nhất (Best Practices — 4-Tier Escalation & Intent Routing)

1. **Tại sao ngay cả ở Tier 2 cũng KHÔNG thể chỉ dùng Microsoft Graph API**:
   - Bằng chứng từ `sp_graph_pages_client.py:6-7,593-600` (`[đo thực tế]`) cho thấy Microsoft Graph `sitePage` API **làm rụng (strip)** `collapsible sections`, `componentDependencies`, `Quick Links audiences`, và `page_layout_type`.
   - Do đó, tầng API chuẩn mực phải là **Hybrid Graph `v1.0` (`$expand=canvasLayout`) + SharePoint REST (`CanvasContent1` + `LayoutWebpartsContent` + `CheckOutType`)**.
2. **Tuân thủ thang M365 Native-First (`T0 → T4`)**:
   - Dùng `T0–T2` (Contracts, SQLite Context Graph, Graph/SP REST/Search API) cho mọi tác vụ đọc cấu trúc, tìm kiếm liên bảng và kiểm tra drift (`canonical_canvas_sha256`).
   - Ước lượng khoảng `85–90%` `[ước lượng lý thuyết — chưa kiểm chứng]` tác vụ Read/RAG và Data Action hoàn tất ở Tier 0–2 dưới `1s` mà không cần mở trình duyệt.
   - Chỉ leo lên Tier 3 (`T4` Playwright/CDP) đối với bề mặt CSR/SPFx/JSON Formatter/Visual UAT.
3. **Ma trận Định tuyến theo Mục đích Agent (Intent Routing Matrix)**:

| Mục đích Agent | Lộ trình leo thang | Điểm dừng chuẩn | Điều kiện / Rào chắn bắt buộc |
|---|---|---|---|
| **Read / RAG / Research** | `Tier 0` → `Tier 1 (nếu fresh)` → `Tier 2 (Hybrid Graph+REST / Search)` | Dừng ở **Tier 1–2** (Markdown rút gọn) | Kiểm tra `ContextGraphStale`; lọc `audience_groups` + ILS `ReadSecurity=2` theo persona; qua `ccba-maskara` + Layer 07. |
| **Operational Action (CRUD / Sync / Approve)** | `Tier 0 (Single-Writer & RBAC)` → `Tier 1 (Guardrails)` → `Tier 2 (REST/Graph + ETag)` | Dừng ở **Tier 2**; chỉ lên **Tier 3** nếu hành động khóa trong Power Apps không có API | Check `CheckOutType` + ETag (`sp_graph_pages_client.py:685-688`); human confirm trước mutation; không dùng identity đọc để ghi. |
| **Visual UAT / QA / Drift Audit** | `Tier 0 (4-persona offline)` → `Tier 2 (WF-PORTAL-16 0-drift + SHA-256)` → `Tier 3 (Targeted Browser Probe)` | Chạy đủ **Tier 0 → 2 → 3** theo cổng fail-closed | Giữ Playwright ngoài `FAST_CORE`; **cấm `networkidle`**; bắt 0 `console_errors`/`page_errors`/`request_failed`; kiểm tra bằng account test `ROLE_STAFF`. |

### 2.3. Bẫy thường gặp & Rủi ro Phản biện (Adversarial Risks & Common Pitfalls)

Phản biện từ `Risk & Boundary Challenger` kết hợp dữ liệu UAT thực tế tại `IDOP-CCBA-WAY/.md/reports/visual_uat_5_live_spaces_sharepoint_online.md` chỉ ra **5 cái bẫy chí mạng**:

1. **Bẫy 1 — API-Only mù hoàn toàn với lỗi Client-Side Rendering (CSR) & Sanitizer**:
   - Báo cáo Visual UAT (`visual_uat_5_live_spaces_sharepoint_online.md:23-45`, `[đo thực tế]`) đã ghi nhận **5 lỗi hiển thị thực tế lọt qua mọi bài kiểm tra HTTP 200 của Graph/REST**: (i) JSON Row Formatter dùng `split()` trong `forEach` làm trắng toàn bộ bảng `ScorecardData` và `Submissions`, (ii) Column Formatter dùng `!Boolean(@currentField)` in ra chuỗi công thức thô trên `100+` cột, (iii) lệch tên class CSS `.action-pill` khiến nút trắng trên nền trắng, (iv) thẻ `<code>` làm tách dấu tiếng Việt trên `CollabHome.aspx` và `L10-Traction-Room.aspx`, (v) SharePoint `NoScriptSite` gắn `Content-Disposition: attachment` ép tải file `.html`.
   - Ngoài ra, trên SPFx (`sp_spfx_cockpit_deployer.py:448`), lỗi runtime hiển thị qua chữ `'Something went wrong'` trong Shadow DOM, và SharePoint Sanitizer từng tự biến đổi `spc_links` thành relative URL gây lỗi `"Invalid URL"` trên UrlACE `20222d75` (`session_learnings.md:51`).
2. **Bẫy 2 — Browser-Only gãy vì Shadow DOM, `setInterval` (`networkidle` deadlock), Virtualization & MFA/CA**:
   - `sp_spfx_cockpit_deployer.py:305,352-361,418-424,472` đặt UI Cockpit/Dictionary/Pulse ACE trong `.idop-spfx-shadow-host` với `makeTrackedSetInterval` và fallback timers `[50, 350, 1000]` / `[100, 500, 1500]` ms. Dùng selector thông thường sẽ không xuyên qua Shadow Root; dùng `wait_until="networkidle"` có nguy cơ **treo vô hạn** hoặc chụp quá sớm trước khi SPFx hydrate xong.
   - Fluent UI / React list virtualization làm biến mất các hàng ngoài viewport, tiêu tốn rất nhiều token cho DOM tree, và dễ gãy khi Microsoft thay đổi `data-automation-id`.
   - Chrome VIP CDP `:9222` phụ thuộc phiên đăng nhập cục bộ, không chạy ổn định trong CI headless Linux do Entra ID MFA / Conditional Access.
3. **Bẫy 3 — Over-Privileged Identity ở cả hai thái cực Auth**:
   - *Thái cực App-Only Deploy Cert (`c055c7a4-...` / `idop_deploy.pfx`)*: `LiveIdopHttpClient._get_token_for_url()` (`graph_auth.py:390-399`, `[đo thực tế]`) cấp token `.default` cho **bất kỳ URL nào chứa `"sharepoint.com"` hoặc `"graph.microsoft.com"`** mà không khóa `site_url`, đồng thời `verify_live_site_identity()` mặc định đặt `verify_graph_by_default=False` cho Zone 1, `/sites/iCDE`, và App Catalog (`site_preflight.py:134,143,152`). Đây lại là identity có quyền deploy `.sppkg` và publish `Site Pages`. Nếu dùng để agent duyệt trang, agent có thể đọc xuyên Zone 2 sang Zone 1 và hoàn toàn mù `[Me]`, Audience Targeting, lẫn lỗi `403` của `ROLE_STAFF`.
   - *Thái cực Chrome VIP CDP `:9222` đăng nhập bằng tài khoản `ROLE_DIRECTOR` / Admin*: Gây **Over-Privileged Blindspot** (agent thấy cả draft, nút Admin, dữ liệu Vùng 2 nên không phát hiện lỗi chặn quyền của `ROLE_STAFF`) và tạo bán kính nổ lớn nếu agent bấm nhầm nút UI hoặc dính check-out trang (`CheckOutType != 2`, `sp_page_canvas.py:200-218`).
4. **Bẫy 4 — Rò rỉ Bearer Token trong bộ nhớ `LiveIdopHttpClient.calls`**:
   - `graph_auth.py:462-476` (`[đo thực tế]`) lưu nguyên `headers: dict(req_headers)` — bao gồm `Authorization: Bearer <token>` dạng plaintext — vào `self.calls`. Bất kỳ log/trace nào dump `client.calls` đều làm lộ token sống.
5. **Bẫy 5 — Intra-day Staleness của `m365_bridge.db`**:
   - `check_context_graph_freshness()` (`context_graph_read_seam.py:331-334`, `[đo thực tế]`) chỉ so sánh ngày ICT hiện tại; dữ liệu vừa thay đổi trong ngày trên SharePoint có thể chưa đồng bộ vào SQLite.

### 2.4. Bảo mật, Maskara, Layer 07 & Ma trận Đánh giá

1. **Chặn Lethal Trifecta & Indirect Prompt Injection (Layer 07)**:
   - SharePoint RTE (`serverProcessedContent.htmlStrings` — lưu ý `sp_page_canvas.py:319-320` nội suy `{v or ""}` trực tiếp), Viva Engage CoPs (`COP-00..05`), News, và List items là nguồn dữ liệu do người dùng tạo (**Untrusted Input**).
   - Bắt buộc cắt đứt 1 trong 3 chân của Lethal Trifecta: **Agent duyệt trang chỉ có công cụ Read-Only**, chạy dưới **Read-Only Identity**, tuyệt đối không dùng chung cert ghi hay phiên trình duyệt có quyền admin; mọi nội dung trích xuất phải bọc thẻ dữ liệu thụ động trước khi đưa vào prompt LLM.
2. **Kiểm chứng thực tế độ phủ của `ccba-maskara` ([`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py))**:
   - Đã đọc trực tiếp toàn bộ `REGEX_PATTERNS` và `PII_REGEX_PATTERNS` (`[đo thực tế]`): `ccba-maskara` **đã có** `jwt` (`eyJ...`), `env-secret`, `email`, `phone` VN (`0...` / `+84...`), `cccd` (12 số), `cmnd` (9 số), và `ip-private`.
   - **Khoảng trống cần bổ sung ngay tại Hub seam**: chưa có pattern cho cookie phiên SharePoint (`FedAuth=...`, `rtFa=...`) và chuỗi sharing link `:f:/g/`. Ngoài ra cần xóa/mask `Authorization` ngay tại `LiveIdopHttpClient.calls` thay vì đợi tới bước output.
3. **Sharing-Token & Canonical Host Allowlist Gate**:
   - Mọi URL phát hiện từ trang/list/Viva card phải qua `find_forbidden_sharing_token()` (`graph_auth.py:37,51-52`) và đối chiếu allowlist 4 canonical sites (`site_preflight.py:117-154`) **trước khi** fetch/navigate để ngăn agent nhảy xuyên ranh giới `Zone 1 ↔ Zone 2 ↔ iOPS ↔ iCDE`.
4. **Ma trận Đánh giá 4 Phương án (Giá trị × Độ phức tạp × Rủi ro × KISS)**:

| Phương án | Giá trị (Tốc độ & Độ phủ) | Độ phức tạp | Rủi ro Bảo mật & Vận hành | Điểm KISS & Reuse-First |
|---|---|---|---|---|
| **A. Browser-First thuần** (Playwright/CDP mọi trang) | Trung bình (chậm `[ước lượng: 3–15s/trang]`, tốn nhiều token vì DOM React/Fluent UI) | **Cao** (MFA/CA, Shadow DOM, `setInterval`, virtualization) | **Rất cao** (rò rỉ session Director `:9222`, dễ vỡ selector, lỗi trong CI Linux) | **Thấp** (bỏ phí 4 seam API/SQLite sẵn có) |
| **B. API-Only thuần** (Contracts + SQLite + Graph/REST) | Cao cho Read/RAG & Data CRUD; **Kém** cho Visual UAT/SPFx | **Thấp** (đa số seam đã có) | **Trung bình-Cao** (mù hoàn toàn 5 nhóm lỗi CSR, Shadow DOM, `NoScriptSite`, RBAC `[Me]` thực tế) | **Cao**, nhưng thiếu khả năng kiểm chứng UI |
| **C. Dựng MCP SharePoint/Browser riêng ngay trong IDE** | Trung bình (thêm tầng IPC không cần thiết khi code chạy cùng máy cục bộ) | **Cao** (duy trì server + auth state + schema) | **Cao** (dễ vượt `enforce_cli_apply_gate` hoặc trùng `ui_evidence.py`, vi phạm 3-Condition MCP Gate) | **Thấp** (Over-engineering) |
| **D. 4-Tier Hybrid Escalation Ladder + Read-Only Guardrails (Khuyến nghị)** | **Rất cao** (`<1s` `[ước lượng]` cho ~85–90% tác vụ ở Tier 0–2 + phủ 100% CSR/SPFx ở Tier 3) | **Trung bình-Thấp** (tái sử dụng 5 thành phần hiện có + ~200 LOC glue) | **Thấp** (tách Read-Only Identity theo Zone, khóa Host/Sharing Token, `ccba-maskara` + Layer 07) | **Rất cao** (tối đa hóa Reuse-First ADR-0061) |

---

## 3. Khuyến nghị Triển khai (Implementation Recommendations)

Đề xuất lộ trình 4 pha tinh gọn theo thứ tự ưu tiên **An toàn trước — Tính năng sau**:

1. **Pha 0 — Khóa vệ sinh bảo mật & danh tính (Bắt buộc trước khi bật agent duyệt live)**:
   - Tại `IDOP-CCBA-WAY/tools/auth/graph_auth.py`: mask `Authorization` trong `self.calls` (`:462-476`); thêm tùy chọn `read_only=True` (chỉ cho phép `GET`/`HEAD` và `POST /_api/search/query` hoặc `RenderListDataAsStream` trong allowlist), khóa `allowed_site_prefixes` thay vì cấp token cho mọi `"sharepoint.com"`, và chặn pre-fetch URL vi phạm `find_forbidden_sharing_token()`.
   - Tách App Registration **Read-Only theo từng Zone (`Sites.Selected` Read)** cho agent API; tuyệt đối không cấp `idop_deploy.pfx` cho luồng duyệt trang. Cấp 1 tài khoản kiểm thử `ROLE_STAFF` chuẩn (không phải Director) cho Browser UAT.
   - Tại Hub [`ccba_maskara/_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py): bổ sung pattern redaction cho cookie `FedAuth` / `rtFa`.

2. **Pha 1 — Dựng Read-Only Portal Traversal Facade & Canvas-to-Markdown (Tier 0–2)**:
   - Viết module/CLI pure-stdlib mỏng (`~150–200` LOC) trong `IDOP-CCBA-WAY/tools/governance/` tái sử dụng:
     - `portal_ia_contract.json` (Tier 0 routing & `page_key` lookup),
     - `context_graph_read_seam.py` (Tier 1 SQLite `mode=ro` + freshness check),
     - `sp_graph_pages_client.py` nhánh read-only (Tier 2 Hybrid Graph `canvasLayout` + REST `CanvasContent1` + `Search API`),
     - `compute_transitive_list_readers` + ILS metadata check để thực thi Persona Security Trimming.
   - Chuẩn hóa output qua `Canvas-to-Markdown` + `ccba_maskara.redact_secrets_and_pii` + Layer 07 framing trước khi trả cho LLM.

3. **Pha 2 — Mở rộng Targeted Browser Probe có Shadow-Piercing (Tier 3)**:
   - Mở rộng `.agents/skills/verify-idop/harness/ui_evidence.py` cho tập bề mặt API bị mù (`IDOP-Cockpit.aspx`, `Data-Dictionary.aspx`, `Dashboard.aspx`, Top 10 Forms, `6` EOS Card Views).
   - **Cấm `wait_until="networkidle"`**: đợi explicit readiness trên `.idop-spfx-shadow-host` (kiểm tra shadow root đã mount, nội dung có nghĩa, và không chứa `'Something went wrong'`).
   - Ưu tiên trích xuất **Accessibility Tree** + targeted Shadow DOM locator; chỉ chụp PNG khi thực hiện Visual QA/UAT; giữ lazy-isolation tuyệt đối ngoài `FAST_CORE`.

4. **Pha 3 — Trì hoãn đóng gói MCP riêng (`Rule of Three` & 3-Condition Gate)**:
   - Không tạo MCP Server SharePoint/Browser mới khi agent đang chạy trên máy có filesystem `IDOP-CCBA-WAY` (dùng trực tiếp CLI/module ở Pha 1–2 đơn giản hơn và không nhân bản auth state). Chỉ cân nhắc Read-Only MCP (`ccba-idop-intranet`) nếu phát sinh nhu cầu truy cập từ máy trạm từ xa không mount repo.

---

## 4. Tài liệu Tham chiếu & Citations (References & Citations)

### Báo cáo Subagents & Nghiên cứu Nền tảng (Hub)
- `Solution Explorer / Proponent` (`fc961bb9-347c-49cb-b17a-87adbc515635`) — Phân tích 4-Tier Hybrid Escalation Ladder trên `IDOP-CCBA-WAY`.
- `Risk & Boundary Challenger` (`c50dc722-979f-4f6d-b319-37af53a35983`) — Phản biện Auth/Dual-Zone, Shadow DOM, Maskara, và Layer 07.
- [Kỹ năng `ccba-sharepoint-iac`](../../../.agents/skills/ccba-sharepoint-iac/SKILL.md) — Chuẩn M365 Native-First (`T0 → T4`), Dual-Zone & SP v2 JSON validation.
- [Báo cáo Nghiên cứu Kiến trúc MCP Hub-Spoke & IDOP](research-mcp-architecture-hub-spoke-idop-ccba-way.md) — Cổng 3 điều kiện khi quyết định tạo MCP mới vs. CLI/local import.
- [Cấu hình Maskara Rules](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py) — `REGEX_PATTERNS` và `PII_REGEX_PATTERNS`.

### Nguồn Sơ cấp tại Codebase `IDOP-CCBA-WAY` (`main @ b10885a`)
- `IDOP-CCBA-WAY/datamodel/sharepoint/navigation/portal_ia_contract.json` (`:7-715`) — Single-Writer IA contract cho 14 trang trên Zone 1, Zone 2 và `/sites/iCDE`.
- `IDOP-CCBA-WAY/datamodel/sharepoint/navigation/viva_dashboard_and_teams_contract.json` (`:7-120`) — OOTB ACE IDs và các thẻ Viva Connections Dashboard.
- `IDOP-CCBA-WAY/tools/governance/sp_portal_uat_verifier.py` (`:49-263`) — 4-Persona UAT (`WF-PORTAL-16`), `LIVE_14_VIEW_PATHS`, `TOP_10_FORM_LISTS`, ILS `ReadSecurity=2, WriteSecurity=2`, `RETIRED_STATIC_SITEPAGES`.
- `IDOP-CCBA-WAY/tools/bridge/context_graph_read_seam.py` (`:265-267,331-363,549-657`) — Operational Context Graph SQLite `mode=ro` & `check_context_graph_freshness()`.
- `IDOP-CCBA-WAY/tools/deployment/sp_graph_pages_client.py` (`:6-7,399-422,492-520,593-689`) — Hybrid Graph `sitePage` + REST `CanvasContent1` & giới hạn strip thuộc tính của Graph API.
- `IDOP-CCBA-WAY/tools/deployment/sp_page_canvas.py` (`:34-43,123-147,200-218,319-320,478-612,728-749`) — `canonical_canvas_sha256`, checkout guard, và `htmlStrings` interpolation.
- `IDOP-CCBA-WAY/tools/deployment/sp_spfx_cockpit_deployer.py` (`:11-14,246-275,302-361,417-500,752-786`) — Shadow DOM `.idop-spfx-shadow-host`, `makeTrackedSetInterval`, fallback timers, `'Something went wrong'` self-heal.
- `IDOP-CCBA-WAY/tools/auth/graph_auth.py` (`:37,51-52,114-116,281-494,503-568`) — App-Only `c055c7a4-...`, `LiveIdopHttpClient._get_token_for_url()`, `self.calls` plaintext header, `find_forbidden_sharing_token()`.
- `IDOP-CCBA-WAY/tools/auth/site_preflight.py` (`:81-154`) — 4 canonical sites & `verify_graph_by_default=False`.
- `IDOP-CCBA-WAY/tests/test_cockpit_ui_evidence_harness.py` (`:12-105`) — Playwright UI evidence harness fail-closed & lazy isolation khỏi `FAST_CORE`.
- `IDOP-CCBA-WAY/.md/reports/visual_uat_5_live_spaces_sharepoint_online.md` (`:10-59`) — Bằng chứng 5 lỗi CSR thực tế từng lọt HTTP 200.

---

## 5. Câu hỏi chưa làm rõ (Unresolved Questions)

1. **Quyền JWT thực tế của App Registration `c055c7a4-...` & khả năng cấp `Sites.Selected` Read-Only**: Chưa decode trực tiếp `roles` claim trong token live từ `acquire_graph_token()` để xác nhận mức độ đặc quyền tenant-wide và khả năng tách riêng một App Registration chỉ có quyền `Sites.Selected` (`Read`) độc lập cho từng Zone.
2. **Chính sách Entra ID MFA / Conditional Access đối với tài khoản test `ROLE_STAFF`**: Chưa xác minh liệu tenant `ibstbim.sharepoint.com` có cho phép tài khoản test least-privilege (`ROLE_STAFF`) chạy Playwright headless trên Linux CI hay bắt buộc chạy qua phiên tương tác cục bộ (Chrome VIP CDP `:9222`).
3. **Ngưỡng chấp nhận Intra-day Staleness của `m365_bridge.db`**: `check_context_graph_freshness()` hiện chỉ kiểm tra cùng ngày ICT; cần chốt SLA (ví dụ TTL 5–15 phút vs. fallback thẳng Tier 2 khi agent cần dữ liệu thời gian thực sau thao tác vừa nhập).
4. **Benchmark thực tế của Shadow DOM Explicit Readiness Signal**: Chưa chạy đo thực nghiệm tốc độ (latency), token footprint, và tỷ lệ pass trên live `IDOP-Cockpit.aspx` / `Data-Dictionary.aspx` khi thay `networkidle` bằng explicit readiness check trên `.idop-spfx-shadow-host`.

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
