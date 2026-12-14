# Power Apps (Canvas `.pa.yaml` & Code Apps) and Power Automate Architecture for M365 / IDOP

Distilled from `microsoft/power-platform-skills` (`canvas-apps`, `code-apps`, `power-automate`, `pcf`), `microsoft/powerplatform-build-tools`, and CCBA WAY operational invariants. This reference governs how AI Agents design, author, validate, and package **Power Apps** and **Power Automate** solutions atop SharePoint Online and Microsoft 365.

---

## 1. Licensing-Aware Architecture & Workload Routing (Cost & Quota Optimization)

In the CCBA WAY / IDOP operational model, Microsoft 365 licensing is strictly partitioned to maximize reliability without incurring unnecessary per-seat Premium costs:

| Workload Tier | Target Technology | Connector & License Posture | Primary Use Cases in IDOP |
| :--- | :--- | :--- | :--- |
| **Broad Workforce UI (Zero Extra License)** | **SharePoint List/View JSON Formatting** + **SPFx** + **Site Pages Cockpit (`.html`)** + **Standard Canvas Apps** | `O365_BUSINESS_ESSENTIALS` / Standard M365 Licenses (`shared_sharepointonline`, `shared_office365users`, `shared_office365`, `shared_onedriveforbusiness`, `shared_teams`). | Daily project execution, WBS tracking, PGV forms, CDE document metadata, L10 meeting cockpit. |
| **Targeted Executive / Gateway Apps** | **Power Apps Canvas Apps (`.pa.yaml`)** or **Power Apps Code Apps (`@microsoft/power-apps`)** | Scoped to designated seats or standard connectors where applicable. | 4-Tier PGV allocation matrix (`ContractRoles`, `ContractUnitAllocations`, `ContractTargetCosts`), DynamicForms validation before invoking `Power Automate Main`. |
| **Event-Driven Real-Time Workflows** | **Power Automate Cloud Flows (`PA-01..PA-05`)** | Executed under the dedicated **Managed Workflow Service Account** (`POWERAPPS_PER_USER` quota: `40,000` Power Platform Requests / 24h). | Polymorphic multi-stage approvals (`Submissions`, `ApprovalNodes`), `IBST_Gateway_Review` routing, Teams Adaptive Card notifications, AI Gateway webhook bridges. |
| **Heavy Scheduled / Batch ETL & RBAC Sync** | **Python App-Only Certificate Daemons (`msgraph-sdk-python` / SharePoint REST)** | Entra ID App-Only Certificate (`Zero` consumption of the workflow service account's `40,000 PPR/24h` quota). | Nightly EOS scorecard aggregation, Friday L10 closeout, Entra ID RBAC group provisioning, subledger cutover, and historical reconciliation. |

> [!IMPORTANT]
> **Quota Guardrail:** Never route bulk batch loops (e.g., iterating over thousands of SharePoint rows daily) through Power Automate flows owned by the `POWERAPPS_PER_USER` service account. Offload batch scans to Python App-Only Certificate scripts and reserve Power Automate strictly for event-driven triggers.

---

## 2. Power Apps Canvas Apps (`.pa.yaml`) & 3-Tier Progressive Disclosure

When building or editing a Power Apps Canvas App (via `pac canvas unpack/pack`, `.pa.yaml` source files, or `Canvas Authoring MCP` tools `sync_canvas` / `compile_canvas`):

### 2.1. Workspace & `.pa.yaml` Source Hygiene (`microsoft/power-platform-skills/canvas-apps`)
- Keep `.pa.yaml` source files in a dedicated kebab-case directory containing `App.pa.yaml` and screen `.pa.yaml` files; never mix markdown planning notes or build debris inside the unpacked `.pa.yaml` folder.
- Always run `pac canvas pack` or `compile_canvas` to verify zero Power Fx formula compilation errors before committing.
- **Studio Coauthoring Pre-Condition (`?action=edit`):** Before calling `Canvas Authoring MCP` `sync_canvas` or `compile_canvas`, verify the live Power Apps Studio browser tab is open in edit mode (`?action=edit` URL, not play/read-only view); otherwise coauthoring sync/compile fails or attaches to a stale session.
- **Power Apps Player Consent Modal (`exact=True`):** On Power Apps Player connector consent dialogs, `"Don't allow"` precedes `"Allow"` in DOM order, so substring matching (`get_by_role("button", name="Allow")`) clicks `"Don't allow"` and breaks connector auth; always match strictly with `get_by_role("button", name="Allow", exact=True)`.

### 2.2. Three-Tier UI Layout in Canvas Apps
1. **Tier 1 — Compact App Header & Declarative Action Bar (`Height <= 64px`):**
   - Display app title, current user role badge (`User().Email` matched against `Employees.SystemRoles`), and at most **3 primary status filters**.
   - **Declarative Validation Over Blocking Loops:** Never create circular error-popup loops on text inputs. Set the submit button's `DisplayMode` declaratively:
     ```powerfx
     If(
         IsBlank(txtContractCode.Text) || IsBlank(cmbCustomer.Selected) || locIsSubmitting,
         DisplayMode.Disabled,
         DisplayMode.Edit
     )
     ```
2. **Tier 2 — Responsive Auto-Layout Containers & Delegation-Safe Galleries:**
   - Use responsive Horizontal and Vertical **Auto-Layout Containers** (`LayoutDirection`, `LayoutAlignItems`, `LayoutJustifyContent`, `FillPortions`) instead of hardcoded absolute `X/Y` coordinates.
   - Split master list (`0.55fr` / `WidthPortion: 6`) and contextual summary (`1.45fr` / `WidthPortion: 14`) on desktop screens (`Parent.Width >= 960`).
3. **Tier 3 — Slide-Over Context Drawer & Flow Invocation:**
   - Implement a slide-over detail/approval drawer using a right-docked overlay container (`Visible: locShowDetailDrawer`) with keyboard/backdrop close (`UpdateContext({locShowDetailDrawer: false})`).
   - Trigger backend workflows cleanly via `PowerAutomateFlowName.Run(...)` wrapped in `UpdateContext({locIsSubmitting: true})` and `Notify(...)` error handling (`IfError(...)`).

### 2.3. Mandatory Power Fx SharePoint Delegation Guardrails
SharePoint Online connectors (`shared_sharepointonline`) enforce strict **Delegation Rules**. Non-delegable formulas silently truncate queries to the first `500` (or `2,000`) rows, corrupting enterprise financial and contract views:

| Power Fx Operation | Delegable on SharePoint? | Mandatory Pattern on Provisioned SharePoint Lists |
| :--- | :---: | :--- |
| `Filter(List, Column = Value)` | ✅ **Yes** (if indexed) | Ensure `Column` has `"Indexed": true` in `datamodel/sharepoint/lists/*.json` ($\le 20$ indexed columns per list). |
| `StartsWith(Column, Text)` | ✅ **Yes** | Use `StartsWith(ContractCode, txtSearch.Text)` for prefix search on indexed Text columns. |
| `Sort(List, Column, SortOrder)` | ✅ **Yes** | Only sort on single-value indexed columns (`Text`, `Number`, `DateTime`). |
| `Search(List, Text, "Column")` | ❌ **NO** | **BANNED** on lists that can exceed 500 rows. Use `StartsWith` or pre-filtered `Filter()` + client-side search on the small resulting subset. |
| `Lower()` / `Upper()` inside `Filter()` | ❌ **NO** | **BANNED** inside `Filter()`. SharePoint `=` and `StartsWith` are already case-insensitive by default. |
| `CountRows(Filter(...))` | ⚠️ **Limited** | Cache summary counts in a dedicated scorecard/summary list or use indexed status columns rather than calling `CountRows` repeatedly across large lists on `App.OnStart`. |

---

## 3. Power Apps Code Apps (`@microsoft/power-apps` — React + TypeScript + Fluent UI v9, Reference Pattern)

> **Scope Posture:** In `IDOP-CCBA-WAY`, active frontline apps and Standard flows ship via Canvas `.pa.yaml` (`powerapps/src/IdopFieldApprovalApp.pa.yaml`) and `PA-01..PA-05` (`tools/deployment/pa_solution_packager.py`). Use **Code Apps** as a reference expansion pattern when a bespoke React/TypeScript SPA hosted inside Power Apps is explicitly required.

When building a custom Code App (distilled from `microsoft/power-platform-skills/plugins/code-apps`):
1. **Scaffold & Tooling:** Initialize with `pac code init` (Vite + React + TypeScript + `@fluentui/react-components`), mapping Fluent v9 tokens (`colorBrandBackground`, `colorNeutralStroke1`) to CCBA brand colors (`#363883`, `#005A9C`, `#DA251C`).
2. **Standard M365 Data Sources:** Register connectors declaratively via `add-sharepoint`, `add-office365`, `add-onedrive`, and `add-teams`, ensuring all queries respect SharePoint Native RBAC Security Trimming.
3. **3-Tier Operate Mode Compliance:** Enforce all `ccba-design` Operate Mode rules (`tabular-nums`, `< 650px` fold budget, bidirectional URL hash/query state, and zero `SLOP-01..09` findings).

---

## 4. Power Automate Cloud Flows (`OpenApiConnection`, WDL AST & Flow RP Governance)

Distilled from `microsoft/power-platform-skills/plugins/power-automate` (`build-flow`, `diagnose-flow`, `route-environments`) and `pa_solution_packager.py`:

1. **Mandatory `OpenApiConnection` & `OpenApiConnectionWebhook` Binding (`SLOP-09`):**
   - Every connector action in a Power Automate flow definition (`workflow.json`) MUST use `"type": "OpenApiConnection"` (or `"type": "OpenApiConnectionWebhook"` with `operationId: "StartAndWaitForAnApproval"` for Teams/Approvals — never legacy `CreateAndWaitForAnApproval` which fails with `HTTP 404`) paired with `"connectionName"` referencing a Solution **Connection Reference** (`connectionreferences`).
   - **Strictly Ban:** Legacy `"type": "ApiConnection"`, hardcoded `"Invoker"` bindings, or embedding raw credentials/tokens inside connector action parameters.
2. **WDL Integer `empty()` Trap & JSON Expression AST Rules:**
   - **Never call `empty()` directly on Integer Lookup IDs** (e.g., `empty(triggerOutputs()?['body/ProjectId/Id'])`), as Azure Logic Apps / Workflow Definition Language throws `InvalidTemplate` at runtime on integer values; always coerce safely via `@empty(string(coalesce(triggerOutputs()?['body/ProjectId/Id'], '')))`.
   - Inside `If` condition expression objects (`equals`, `empty`, `and`, `or`, `greater`, `less`), operands MUST always be serialized as a JSON `list` (`["@..."]`), and every SharePoint `PostItem` / `PatchItem` `"item/*"` parameter MUST match the target List JSON Schema (never pass bare strings into `ManagedMetadata` columns).
3. **Environment Variables & Infinite Trigger Loop Prevention:**
   - Bind SharePoint `"dataset"` and `"table"` targets to Power Platform **Environment Variables** (`environmentvariabledefinitions`) rather than hardcoding tenant-specific List GUIDs.
   - When a flow triggers on `When_an_item_is_created_or_modified` (`Submissions` or `Contracts`) and updates the same item's status (`IBSTSubmissionStatus`), ALWAYS configure a **Trigger Condition** (`@not(equals(triggerOutputs()?['body/Editor/Email'], 'ibstpm@ibst-bim.vn'))` or status-transition guard) to prevent infinite self-triggering loops that exhaust the `40,000 PPR/24h` quota in minutes.
4. **Offline Solution Verification & Flow RP Co-Owner Provisioning (`pa_solution_packager.py`):**
   - Package flows, connection references, environment variables, and Canvas Apps into a structured Solution archive (`Solution.xml`, `customizations.xml`, `Workflows/*.json`) and run offline static checks via `pa_solution_packager.py`, `pac solution check`, or `flowagent-mcp` invoked through Python `subprocess.run(..., env={**os.environ, "FLOWAGENT_TELEMETRY_OPT_OUT": "1"})`.
   - When granting flow co-ownership programmatically via `.../providers/Microsoft.ProcessSimple/environments/{env_id}/flows/{flow_rp_id}/modifyPermissions`, address the flow by its **Flow RP ID (`name`)** rather than Dataverse `workflowid`, and assign `"roleName": "CanEdit"` (passing `"Owner"` is rejected with `400 InvalidPermissionRoleName`).
5. **Dataverse Web API Solution Lifecycle & Non-Admin Flow RP Diagnostics (CLI-First over Browser UI):**
   - Prefer programmatic **Dataverse Web API v9.2 + Flow RP CLI** over brittle browser portal UI for Solution import, activation, and run diagnostics (reference implementation on IDOP: `tools/deployment/pa_dataverse_ops.py`).
   - **Solution Import & Snapshot/Restore:** Validate `SolutionManifest/UniqueName` pre-import, call `ImportSolutionAsync` with `"PublishWorkflows": false`, and poll `asyncoperations({id})` until terminal completion (`statuscode == 30`). Capture an atomic pre-import snapshot of `workflows` (`statecode`, `ownerid`, `connectionreferences`) before mutating so any drift supports deterministic `restore`, and verify post-import solution version and active flow count match the imported package.
   - **Flow Discovery & Toggle (Dual-Token `--owner-cache` Pattern):** Resolve solution flows via `solutioncomponents` (`componenttype eq 29`). **CallerObjectId Trap:** Dataverse's Flow plugin rejects `PATCH workflows({id})` (`statecode=1`) with `HTTP 400 ConnectionAuthorizationFailed` when called under a delegated admin token even with `CallerObjectId` impersonation if the flow's embedded connections belong to a dedicated workflow service account (`ibstpm@ibst-bim.vn`). Use the Dual-Token `--owner-cache <path>` pattern: keep the admin token for `ImportSolutionAsync` and new-flow ownership reassignment, verify `WhoAmI` on both tokens, use the flow owner's own delegated token **without** `CallerObjectId` for `PATCH workflows` activation/restore, and persist rotated MSAL tokens atomically (`0600`).
   - **Run History & Action Diagnostics (Non-Admin Endpoint):** Query Flow RP **non-admin** endpoint `.../providers/Microsoft.ProcessSimple/environments/{env_id}/flows/{resourceid}/runs` (and `.../flows/{resourceid}/runs/{run_id}?$expand=properties/actionsSummary` or the run's `actions` sub-resource) using Dataverse `resourceid` (Flow RP ID). **Never** call `scopes/admin/.../runs` (returns `404`) or `scopes/admin/.../flows?$filter` (returns `403` for non-Power-Platform-Admin callers).
6. **Microsoft Forms `OpenApiConnectionWebhook` (`CreateFormWebhook`) & Flat `r<hex>` Question IDs:**
   - `CreateFormWebhook` delivers an **array envelope** `{"value": [{"resourceData": {"responseId": N}}]}`. Always extract response ID via `@first(triggerOutputs()?['body/value'])?['resourceData']?['responseId']`. **Never** use flat `triggerOutputs()?['body/resourceData/responseId']` or `triggerBody()?['resourceData']?['responseId']` (evaluates empty and causes `GetFormResponseById` `HTTP 400`).
   - `GetFormResponseById` returns flat `r<hex>` question ID keys (`body/r...`, NOT nested `answers`). Discover real Question IDs programmatically via Forms FormAPI (`forms.office.com/formapi/api/{tenantId}/groups/{groupId}/forms` + `'{formId}'` + `questions` endpoint with a delegated Forms token) rather than guessing or scraping DOM.

---

## 5. Three-Tier Environment Drift Comparison & Zero-Secret Packaging

Distilled from `microsoft/power-platform-skills` (`compare-site-configurations` & `route-environments`):

1. **Zero-Secret Export & Pre-Deploy Role Gate:**
   - Never export client secrets, certificate private keys, or user-bound connection tokens into unpacked Solution or portal configuration folders; verify target administrative security roles (`System Customizer` / SharePoint Site Collection Admin) before executing mutating deployment commands.
2. **Three-Tier Drift Severity Ranking & Cross-Site Noise Filtering:**
   - Structure every environment or site configuration diff report in strict priority order: **(1) Access, Authentication & RBAC Isolation** $\to$ **(2) Schema, State Transitions & Flow Behavior** $\to$ **(3) Content, Styling & Navigation**.
   - Strip expected cross-environment GUID differences and unresolved dry-run placeholders (`bindings_path=None`) into a separate informational summary so operators focus exclusively on true behavioral or security drift.
