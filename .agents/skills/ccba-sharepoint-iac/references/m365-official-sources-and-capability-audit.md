# M365 Official Sources & Native Capability Audit Playbook (Level 3)

Tài liệu tham chiếu Level 3 cho `ccba-sharepoint-iac`, khóa quy trình **M365 Native-First** trước khi thiết kế, viết OpenSpec `proposal.md`, lập Implementation Plan hoặc đề xuất mở rộng SPFx / công cụ bên ngoài.

---

## 1. M365 Native-First Escalation Ladder (Tầng 0 → Tầng 4)

Mọi giải pháp trên Microsoft 365 / SharePoint Online / Power Platform bắt buộc thẩm định từ thấp lên cao; chỉ được leo tầng khi tầng dưới có giới hạn kỹ thuật được chứng minh bằng nguồn chính thức:

| Tầng | Phạm Vi Công Nghệ Bản Địa | Điều Kiện & Ranh Giới Áp Dụng |
| :--- | :--- | :--- |
| **Tầng 0 — OOB M365 / SharePoint Native** | Lists, Columns, Views, Content Types, Column/List Validation, Conditional Formatting, Modern Site Pages, Teams, Viva, Purview Retention. | Mặc định ưu tiên số 1 (`$0` bản quyền, `0` mã tùy biến). |
| **Tầng 1 — Declarative JSON & Standard Low-Code** | SharePoint Column/View/Form JSON Formatting (đối chiếu offline schema `sp_v2`), Adaptive Cards, Power Automate `OpenApiConnection` + Connection References, Power Apps Canvas (`.pa.yaml`) Standard connectors. | Bảo vệ quota `40,000 PPR/24h`; không dùng `ApiConnection`/`Invoker` hoặc `Search()`/`Lower()` trong `Filter()`. |
| **Tầng 2 — Official First-Party / PnP Extensions & Graph/SPO IaC** | `PnP Modern Search v4`, `pnp/List-Formatting`, `pnp/cli-microsoft365`, Microsoft Search Bookmarks/Acronyms, Python IaC qua `tools.auth.graph_auth` (Graph / SPO REST & CSOM). | Dùng cho tự động hóa idempotent, batch ETL, RBAC Sync, hoặc cấu hình vượt phạm vi giao diện declarative. |
| **Tầng 3 — Scoped SPFx / Viva ACE** | Tenant-Scoped SPFx (`idop-cockpit-spfx.sppkg` kèm `ClientComponentManifest` & SHA-256) và Viva Connections ACEs. | Chỉ kích hoạt khi Tầng 0–2 không đáp ứng được (ví dụ: tìm kiếm liên list vượt ngưỡng 5.000 items hoặc Customizer dùng chung toàn tenant). |
| **Tầng 4 — External App / Third-Party OSS** | Dịch vụ ngoài M365 hoặc thư viện OSS bổ sung. | Yêu cầu bằng chứng Tầng 0–3 bất khả thi, đánh giá chi phí/vận hành/bảo mật, vượt qua `scan_dependencies` và có phê duyệt kiến trúc. |

---

## 2. Allowlist Nguồn Chính Thức 2 Tầng (Official Sources Allowlist)

### Tier-1 (Ưu tiên tuyệt đối — Official Microsoft & First-Party PnP)
1. `learn.microsoft.com` — Tài liệu chính thức về SharePoint Online, Microsoft Graph, Power Platform, Viva, Purview, giới hạn tenant & schema.
2. `developer.microsoft.com/json-schemas/sp/v2/` — Bộ JSON Schema chính thức (`column-formatting`, `row-formatting`, `command-bar-formatting`).
3. GitHub Organizations được phép tra cứu trực tiếp:
   - `pnp/*` (đặc biệt `pnp/List-Formatting`, `pnp/modern-search`, `pnp/cli-microsoft365`, `pnp/powershell`)
   - `SharePoint/*` (đặc biệt `SharePoint/sp-dev-docs`, `SharePoint/sp-dev-fx-webparts`)
   - `microsoft/*` (đặc biệt `microsoft/AdaptiveCards`, `microsoft/power-platform-skills`, `microsoft/powerplatform-build-tools`)
   - `microsoft-search/*`

### Tier-2 (Fallback có điều kiện)
- Chỉ xét giải pháp hoặc mẫu **declarative** mã nguồn mở dưới giấy phép `MIT` hoặc `Apache-2.0` khi **Tier-1 chưa có năng lực tương đương** và đã ghi rõ khoảng trống Tier-1 trong Receipt.
- **Cấm tuyệt đối** thêm bất kỳ runtime package mới nào nếu chưa chạy `scan_dependencies` (và phải tuân thủ ADR-0061 Seam Gate cùng quy tắc `banned-api` của repo).

---

## 3. Live Lookup Playbook (Tra Cứu Trước Khi Thiết Kế)

Trước khi chốt kiến trúc hoặc sửa đổi bề mặt M365, thực hiện đúng chuỗi tra cứu sau:

1. **Tài liệu & giới hạn chính thức (ưu tiên `microsoft-learn` MCP):**
   - Ưu tiên gọi `microsoft-learn` MCP (`microsoft_docs_search` $\to$ `microsoft_docs_fetch`) để lấy hướng dẫn mới nhất, hạn mức chính thức (threshold, quota, REST/CSOM properties) ngoài proxy shell.
   - Fallback khi MCP chưa kết nối: gọi `search_web(domain="learn.microsoft.com", query="<m365 capability / limit / schema>")`.
2. **Tài liệu SDK / JSON Schema đã lập chỉ mục:**
   - Gọi `context7` MCP (`resolve-library-id` $\to$ `query-docs`) khi cần tra cứu cú pháp API/SDK được lập chỉ mục.
3. **Mẫu chuẩn & Schema trong tổ chức Tier-1 (`pnp/*`, `SharePoint/*`, `microsoft/*`, `microsoft-search/*`):**
   - Dùng CLI `gh search code` và `gh api` đã xác thực trên máy:
     ```bash
     gh search code "commandBarProps" --owner pnp --limit 10
     gh api repos/pnp/List-Formatting/contents/view-samples
     ```
   - **Lưu ý môi trường:** Tránh gọi `github` MCP trong sandbox khi thiếu env token; luôn ưu tiên `gh search code` / `gh api`.
4. **Kiểm chứng JSON Formatting Offline (Spoke `IDOP-CCBA-WAY`):**
   - Mọi JSON trong `list-formatting/*.json`, `list-formatting/views/*.json`, và `headerJSONFormatter`/`footerJSONFormatter` trong `list-formatting/forms/form-*.json` bắt buộc đối chiếu offline với bộ schema chính thức đã vendor tại `datamodel/sharepoint/schemas/sp_v2/` qua `tools/validator/sp_json_schema_validator.py`.

---

## 4. Mẫu Chuẩn `### M365 Native Capability Receipt`

Bắt buộc nhúng mục này vào OpenSpec `proposal.md`, Implementation Plan, và prompt `audit_plan` cho mọi thay đổi chạm SharePoint, Power Platform, Teams, Viva, Purview hoặc Microsoft Search (**miễn trừ cho Fast-Path bugfix Python nội bộ** không thay đổi bề mặt, giao diện, workflow hay schema M365):

```markdown
### M365 Native Capability Receipt
- **Surface / Scope:** `<Ví dụ: View Formatting Submissions / Form JSON Contracts / PA-02>`
- **Escalation Tier:** `<T0 | T1 | T2 | T3 | T4>`
- **Official Sources Verified (Tier-1 / Tier-2):**
  - `<URL learn.microsoft.com hoặc developer.microsoft.com/json-schemas/sp/v2/...>`
  - `<Repo Tier-1: pnp/... hoặc SharePoint/... hoặc microsoft/...>`
- **Native Capability Findings & Constraints:** `<Tóm tắt hành vi/giới hạn bản địa đã xác minh>`
- **Escalation Justification:** `<N/A nếu T0-T1; hoặc nêu rõ giới hạn T0..T(n-1) kèm nguồn nếu >= T2>`
- **Offline Verification Gate:** `<sp_v2 schema validator | cross_stack_contracts | verify-idop>`
```
