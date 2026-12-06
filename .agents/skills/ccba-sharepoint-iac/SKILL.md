---
name: ccba-sharepoint-iac
description: IaC SharePoint Online, Power Apps, Power Automate & M365 (List/View/Form
  JSON, .pa.yaml, Adaptive Cards, Dual-Zone, BFS) theo chuẩn M365 Native-First.
disable-model-invocation: false
metadata:
  version: "1.4.4"
  author: "CCBA Hub"
bundle: _software
scope: universal
posture: seam-exempt
tier: kernel
user-invocable: true
command: /ccba-sharepoint-iac
gpi:
  s: 3.0
  k: 2.0
  a: 1.0
  p: 1.0
keywords:
- sharepoint
- powerapps
- power-automate
- list-formatting
- adaptive-cards
- m365-iac
- pac-cli
triggers:
- ccba-sharepoint-iac
- sharepoint iac
- sharepoint schema
- pnp powershell
- m365 iac
- datamodel sharepoint
- power apps
- powerapps
- canvas app
- pa.yaml
- power fx
- code apps
- power automate
- flowagent
- list formatting
- view formatting
- adaptive cards
- pac cli
- viva connections
- adaptive card extension
- purview
- modern search
- spfx
- onedrive rbac
- satellite modules
- drift audit
---
# Kỹ Năng: SharePoint, Power Apps, Power Automate & M365 IaC (`sharepoint-iac`)

Chuẩn IaC thiết kế, kiểm định và triển khai SharePoint Online, Power Apps, Power Automate & M365 trên CCBA Platform theo nguyên tắc **M365 Native-First** (điển hình `IDOP-CCBA-WAY`).

## 🎯 1. Bốn Trụ Cột Thiết Kế & Kiểm Định Cốt Lõi (Core Invariants)

1. **Metadata-First (`<5GB`), `Core (62 Lists) × Satellite Modules` & Storage Offloading (`5TB`):**
   - **Tầng Lõi (`datamodel/sharepoint/lists/<domain>/*.json`):** Khóa `62` Lists (`710` Columns, `82` Views, `21` Term Sets); chỉ lưu metadata, cấm binary. Mở rộng (`satellites/<module>/*.json`) đăng ký vào `module_manifest.json`, liên kết về Core qua `Lookup`/`ManagedMetadata` không đổi `active_list_count: 62`.
   - **OneDrive (`ccba-storage` 5TB) & RBAC 2 Mặt Phẳng:** Tách `Documents/iOPS/` và `Documents/iCDE/` (ISO 19650 `S0..A1`; `DeliverableFolderPath` chỉ trỏ `iCDE/`); tách `idop_client` vs `mysite_client`, giữ quyền kế thừa (`if perm.get("inheritedFrom") is not None: continue` — xem `references/sharepoint_contracts_schema.md`).
2. **Bảo Mật Đa Phân Vùng (Zone 1, `/sites/iCDE`, Zone 2, App Catalog):**
   - Quản lý 4 Canonical Site Collections trong `tools.auth.site_preflight` (UUID/chi tiết tại `references/sharepoint_contracts_schema.md`): Zone 1 (`CCBA_VCNLD_All`, gỡ `'Everyone except external users'`, 0 `controlType=3`), `/sites/iCDE` (`_assert_safe_portal_canvas()`), Zone 2 (`/sites/idop`, `IDOP Members` `Read`, cấm `CCBA_VCNLD_All`, đồng bộ `Employees.SystemRoles`), App Catalog (`idop-cockpit-spfx.sppkg`, `ClientComponentManifest`, SHA-256).
3. **Rào Chắn Cột, Chỉ Mục (`<= 20`) & Lookup trên View (`<= 8`):**
   - `InternalName` PascalCase không dấu; `DisplayName <= 50` ký tự; tối đa `20` `"Indexed": true`/List và `8` Lookup/User/Taxonomy/View (`NON_INDEXABLE_COLUMN_TYPES`: `ManagedMetadata`, `Taxonomy`, `Note`, `MultiChoice`, `URL`, `Hyperlink`, multi-`Lookup`/`User`). Nạp hidden Note map trước khi ghi cột phức hợp và chạy `scan_required_column_null_blockers` trước khi bật `Required=True`.
4. **Kiểm Chứng Máy Trạng Thái Phê Duyệt Đa Cấp (`Submissions` & `ApprovalNodes`):**
   - Khi `RequiresIBSTSign = true`, mọi đường dẫn tới `Approved_Published` bắt buộc đi qua `IBST_Gateway_Review` (`ROLE_HEAD_ADMIN`).

```mermaid
stateDiagram-v2
    classDef breaks fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px
    classDef mayBreak fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px
    classDef bugPath fill:#dbeafe,stroke:#2563eb,color:#1e3a8a,stroke-width:2px
    classDef repeats fill:#f3e8ff,stroke:#7c3aed,color:#4c1d95,stroke-width:2px

    [*] --> Pending_Step1
    Pending_Step1 --> Pending_Step2: Step1 Approved
    Pending_Step1 --> Returned_Revision: Outcome=Returned
    Pending_Step1 --> Rejected_Closed: Outcome=Rejected
    Returned_Revision --> Pending_Step1: Resubmit Draft
    Pending_Step2 --> IBST_Gateway_Review: RequiresIBSTSign=true
    Pending_Step2 --> Approved_Published: RequiresIBSTSign=false
    Pending_Step2 --> Bypassed_IBST_Sign: Missing Gateway Guard
    Pending_Step2 --> Returned_Revision: Outcome=Returned
    IBST_Gateway_Review --> Approved_Published: IBST_Approved
    IBST_Gateway_Review --> Returned_Revision: IBST_Returned
    IBST_Gateway_Review --> Rejected_Closed: Outcome=Rejected
    Approved_Published --> [*]
    Rejected_Closed --> [*]
    Bypassed_IBST_Sign --> [*]

    class Bypassed_IBST_Sign breaks
    class IBST_Gateway_Review mayBreak
    class Pending_Step1,Pending_Step2 bugPath
    class Returned_Revision repeats
```

```yaml
bug_path:
  invariant: "RequiresIBSTSign=true => Mandatory IBST_Gateway_Review (ROLE_HEAD_ADMIN)"
  trigger: "Pending_Step2 transitions directly to Approved_Published when RequiresIBSTSign=true"
  trace:
    - "Pending_Step1"
    - "Pending_Step2"
    - "Bypassed_IBST_Sign"
  remediation: "Enforce evaluate_approval_nodes sequential guard and verify_ibst_gateway_invariant BFS gate"
```

---

## 📋 2. Cấu Trúc JSON Schema & Chuẩn M365 Native-First

- **Schema List:** Lưu tại `datamodel/sharepoint/lists/<domain>/<list_name>.json` theo `sp-list.schema.json` (`ListName`, `Columns`, `Lookup` `restrict`/`cascade`, `TermSet.Name`, `DisplayName <= 50`). Xem mẫu `Contracts`, 4 Site IDs và `W8-DLQ-MATCH-01` tại `references/sharepoint_contracts_schema.md`.
- **Thang Leo Thang & Receipt (`T0 -> T4`):** Mọi thiết kế M365 leo đúng thang `T0 OOB -> T1 JSON/Standard Low-Code -> T2 PnP/Graph IaC -> T3 Scoped SPFx/ACE -> T4 External/OSS`, ưu tiên tra cứu Tier-1 qua `microsoft-learn` MCP (`microsoft_docs_search` / `microsoft_docs_fetch`, fallback `search_web`) và đính kèm `### M365 Native Capability Receipt` (miễn Fast-Path bugfix Python nội bộ) theo `references/m365-official-sources-and-capability-audit.md`.

---

## 🛠️ 3. Quy Trình Kiểm Định & Triển Khai (Verification & Deployment Workflow)

1. **Bước 1: Kiểm Định Schema, SP v2 JSON & Hợp Đồng Liên Repo:**
   ```bash
   python tools/validator/schema_validator.py --verbose
   pytest tests/test_sp_v2_json_schema_validator.py -q
   ```
   * **Tiêu chí hoàn thành:** Schema Lists, SP v2 Formatting & BFS pass 100% (`exit code 0`), `<= 20` chỉ mục/List, không gãy khóa ngoại.

2. **Bước 2: Kiểm Toán Sức Khỏe Hạ Tầng & Phân Vùng Bảo Mật:**
   ```powershell
   .\idop.ps1 validate datamodel
   python tools/governance/system_health_auditor.py --dry-run
   ```
   * Phân hạng drift 3 bậc, `Pre-Deploy Role Verification`, DLQ 5 cổng (`PRAGMA busy_timeout = 5000`, cấm `--dlq-replay`).
   * **Tiêu chí hoàn thành:** Lists khớp Schema; `Zone 2` khóa `IDOP Members` `Read`, không rò `CCBA_VCNLD_All`; `Documents/iOPS/` + `Documents/iCDE/` nguyên vẹn.

3. **Bước 3: Triển Khai Thử Nghiệm (`DryRun`) & Triển Khai Thật (`Full`):**
   ```powershell
   .\idop.ps1 deploy lists -Environment IDOP -DryRun
   .\idop.ps1 deploy lists -Environment IDOP -Full
   ```
   * **Tiêu chí hoàn thành:** Provision thành công Lists và Managed Metadata trên SharePoint Online (`exit code 0`).

4. **Bước 4: Khóa Hoàn Tất Tự Động (`Hard Completion Lock`):**
   ```bash
   python -m ccba_harness verify-patch --preset skill
   ```
   * **Tiêu chí hoàn thành:** `verify-patch` và `validate_skills.py --enforce-gpi` trả về `exit code 0`.

---

## 🧩 4. Kiến Trúc 3 Tầng Bản Địa M365 & 🔍 5. Checklist Rà Soát

- **List/View/Form JSON:** `commandBarProps`, `customCardProps`, `customRowAction`; `bodyJSONFormatter` DisplayName + CSOM `SetShowIn*Form(false)`, `ClientValidationFormula` `=` thô qua REST `MERGE`, `NewForm` blank-state guard; kiểm định offline theo `datamodel/sharepoint/schemas/sp_v2/`.
- **Power Apps & Power Automate:** Standard connectors (`40.000 PPR/24h`), hàm delegable trên cột `"Indexed": true` (cấm `Search`/`Lower` trong `Filter`); Flow dùng `"type": "OpenApiConnection"` + Connection References + Trigger Condition (cấm `ApiConnection`/`Invoker` — `SLOP-09`); triển khai/bật tắt/chẩn đoán qua Dataverse Web API (`ImportSolutionAsync` `PublishWorkflows=false`, `workflows(id)` `statecode=1/0`) + Flow RP non-admin `runs` CLI (thay browser UI), và Forms `CreateFormWebhook` đọc mảng `@first(triggerOutputs()?['body/value'])?['resourceData']?['responseId']`.
- **Viva ACEs, SPFx, Purview & Search:** Đóng gói zero-Node/SHA-256, `Purview Retention Label` (`A1`), Modern Search v4.

**Quality Gate Checklist:**
- [ ] `### M365 Native Capability Receipt` đầy đủ (hoặc thuộc diện miễn Fast-Path Python nội bộ); không `SLOP-09`/`FORBIDDEN_SHARING_MARKERS`.
- [ ] Số cột `"Indexed": true` <= 20/List, không lập chỉ mục `NON_INDEXABLE_COLUMN_TYPES`, `TermSet.Name` hợp lệ.
- [ ] `Submissions`/`ApprovalNodes` pass BFS + `IBST_Gateway_Review`; Power Fx delegable 100%; JSON formatting pass offline `sp_v2`.
- [ ] `bodyJSONFormatter` không trùng DisplayName; plumbing ẩn bằng CSOM `SetShowIn*Form(false)` (`Hidden=false`); `OOB_FORM_READONLY_FIELDS` tách riêng.
- [ ] Forms `CreateFormWebhook` đọc `@first(triggerOutputs()?['body/value'])?['resourceData']?['responseId']` (cấm `body/resourceData/responseId` phẳng); triển khai/bật tắt/chẩn đoán Flow qua Dataverse Web API + Flow RP non-admin CLI thay vì browser UI.

---

## 🔗 6. Tích Hợp Hệ Sinh Thái & Progressive Disclosure (Level 3)

- **Thượng nguồn:** `/ccba-domain-modeling` + `/ccba-to-spec` + `/ccba-design` (`STK-07`, `STK-08`) | **Python IaC:** `/ccba-codebase-design` | **Hạ nguồn:** `/ccba-web-testing` + `/ccba-session-retrospective`.

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| `references/sharepoint_contracts_schema.md` | Schema `Contracts`, Storage `iOPS`/`iCDE`, OneDrive (`Slice P8.17`), 4 Site IDs, `W8-DLQ-MATCH-01`, Zone 1 Viva Learning (`Domain Group` `Read`), OOXML promotion & `SharePointTenantSettings.ReadWrite.All` |
| `references/m365-3tier-list-formatting-and-adaptive-cards.md` | List/View/Form JSON Formatting (§2.3 DisplayName, CSOM `SetShowIn*Form`, `ClientValidationFormula`, `NewForm`), Adaptive Cards |
| `references/powerapps-canvas-codeapps-and-power-automate.md` | Canvas (`.pa.yaml`/Delegation), Code Apps, Power Automate (`OpenApiConnection`, `40.000 PPR/24h`), Dataverse Web API `ImportSolutionAsync`, Flow RP non-admin `runs` & Forms `body.value[0]` |
| `references/m365-official-sources-and-capability-audit.md` | M365 Escalation Ladder (`T0→T4`), Allowlist Tier-1/Tier-2, Live Lookup Playbook (`learn.microsoft.com`, `context7`, `gh`), mẫu `### M365 Native Capability Receipt` |
