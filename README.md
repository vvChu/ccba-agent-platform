# CCBA Agent Services Platform (Hub)

> **Bộ Não Trung Tâm & Nền Tảng Dịch Vụ AI Agent** cho Hệ Sinh Thái CCBA và Ngành Xây Dựng / BIM Việt Nam.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Architecture: Hub-and-Spoke](https://img.shields.io/badge/Architecture-Hub--and--Spoke-teal.svg)](#kien-truc-hub-and-spoke)
[![AI Gateway: 50+ Models](https://img.shields.io/badge/AI%20Gateway-50+%20Models-orange.svg)](#ccba-ai--ai-gateway-client)
[![Skills Portal: Live](https://img.shields.io/badge/Skills%20Portal-Live-10b981.svg)](https://vvchu.github.io/ccba-agent-platform/)

---

## 🏛️ Kiến Trúc Hub-and-Spoke (Hub & Spoke Ecosystem)

CCBA Agent Services Platform vận hành theo kiến trúc **Hub-and-Spoke**:

```
                              ┌─────────────────────────────────────────┐
                              │            CCBA HUB (Bộ Não)             │
                              │  ├── Hiến pháp AGENTS.md (Layer 1)      │
                              │  ├── Kho Kỹ năng (Skills) & Workflows   │
                              │  ├── Các Gói Dịch Vụ Lõi (ccba-*)       │
                              │  └── Spoke Synchronizer Engine          │
                              └────────────────────┬────────────────────┘
                                                   │
                   ┌───────────────────────────────┼───────────────────────────────┐
                   │ sync_spoke.py                 │ sync_spoke.py                 │ sync_spoke.py
                   ▼                               ▼                               ▼
       ┌───────────────────────┐       ┌───────────────────────┐       ┌───────────────────────┐
       │   SPOKE: SOFTWARE     │       │   SPOKE: DELIVERY     │       │    SPOKE: HYBRID      │
       │ (Phần mềm & Tooling)  │       │ (Kho Tri thức Pháp lý)│       │ (Nghiên cứu & Hub Ext)│
       │ mode: software        │       │ mode: delivery        │       │ mode: hybrid          │
       └───────────────────────┘       └───────────────────────┘       └───────────────────────┘
```

- **CCBA Hub (`ccba-agent-platform`)**: Repository trung tâm lưu trữ toàn bộ tài sản trí tuệ chung, bao gồm Hiến pháp tối cao [`AGENTS.md`](.agents/AGENTS.md), <!-- SKILL_COUNT_START -->72<!-- SKILL_COUNT_END --> kỹ năng AI (và <!-- ARCHIVED_WORKFLOW_COUNT_START -->0<!-- ARCHIVED_WORKFLOW_COUNT_END --> workflows được lưu trữ/hợp nhất theo ADR-0056), các gói thư viện lõi và công cụ điều phối đồng bộ.
- **Dự Án Con (Spokes)**: Các repositories chuyên biệt (như `ccba-legal-knowledge`, `ccba-qc-web-app`, các dự án thẩm tra công trình cụ thể). Spoke kế thừa toàn bộ năng lực AI của Hub thông qua cơ chế **Reuse-First Gate** và công cụ đồng bộ **`sync_spoke.py`**.

---

## 🧭 Cổng Tra Cứu Kỹ Năng & Hợp Đồng Năng Lực (Public Skills Portal & Agent Endpoints)

Toàn bộ danh mục kỹ năng, lộ trình tác nghiệp và hợp đồng năng lực của Hub được biên dịch tự động sang cả giao diện web tĩnh lẫn các điểm cuối chuẩn mở cho AI Agent:

### 1. Giao Diện Web Tương Tác ([`https://vvchu.github.io/ccba-agent-platform/`](https://vvchu.github.io/ccba-agent-platform/) — [`docs/index.html`](docs/index.html))
- **01. The Map (Bản đồ Lộ trình `01` $\to$ `05`)**: Định hướng theo câu hỏi tình huống (*"Grouped by when you reach for them"*), kỹ năng khởi đầu khuyến nghị (`Start with /<skill>`) và chuỗi xương sống quy trình (**Pipeline Spine**).
- **02. Skills Spine & Catalog**: Bố cục lưới `minmax(0, 0.9fr) minmax(0, 1.1fr)` từ `768px` (một cột dưới mức đó), nối dọc các nút **Pipeline Spine** ở cột trái với **Supporting Skills Grid** ở cột phải và hỗ trợ đọc trực tiếp tài liệu chuẩn hóa qua Modal.
- **03. Deep Seams & Contracts (Reuse-First Gate — ADR-0061)**: Tra cứu trực tiếp `<!-- PACKAGE_COUNT_START -->10<!-- PACKAGE_COUNT_END --> packages` từ [`.agents/skills/platform-loader/catalog.yaml`](.agents/skills/platform-loader/catalog.yaml) và `<!-- SEAM_CARD_COUNT_START -->20<!-- SEAM_CARD_COUNT_END --> capability cards` từ [`seam-contracts.yaml`](seam-contracts.yaml), kèm cú pháp tra cứu hợp đồng:
  ```bash
  ccba-platform find-seam --in <types> --out <types>
  ```

### 2. Điểm Cuối Chuẩn Mở Cho Terminal, IDE & AI Coding Agents
- **Mục lục & Giải đáp Markdown**: [`docs/skills/INDEX.md`](docs/skills/INDEX.md) và [`docs/skills/FAQ.md`](docs/skills/FAQ.md) phục vụ tra cứu nhanh trực tiếp trong Terminal hoặc IDE.
- **Chuẩn mở `llms.txt`**: [`docs/llms.txt`](docs/llms.txt) (tóm tắt điều hướng) và [`docs/llms-full.txt`](docs/llms-full.txt) (toàn văn hợp nhất của toàn bộ kỹ năng cho AI Agents và bộ lập chỉ mục RAG).
- **Trình biên dịch & Kiểm chứng đồng bộ (ADR-0058)**:
  ```bash
  python scripts/governance/compile_skills_docs.py --check
  ```

---

## 📁 Cấu Trúc Thư Mục Repository

```
ccba-agent-platform/                    ← Hub Repository
├── AGENTS.md                          ← Minimal Root Constitution (Layer 1 Anchor)
├── CLAUDE.md                          ← Claude Code Cross-Agent Parity Bridge
├── seam-contracts.yaml                ← Capability Contract Cards (ADR-0061)
├── docs/
│   ├── index.html                     ← Static Web Portal (The Map, Spine & Deep Seams)
│   ├── llms.txt                       ← Open Standard AI Agent Summary Endpoint
│   ├── llms-full.txt                  ← Full Consolidated Skills Specification
│   ├── adr/                           ← Architectural Decision Records (ADRs)
│   ├── governance/                    ← Hub-Spoke Governance & Proposal Guides
│   ├── rules/                         ← Progressive Disclosure Rules (Guardrails, Git, Code Quality)
│   ├── skills/                        ← Standardized Skill Docs, INDEX.md, FAQ.md & portals.yaml
│   └── sop/                           ← Standard Operating Procedures (Sync, Delivery, Repo Protection)
├── .agents/
│   ├── AGENTS.md                      ← Layer 1 Constitution Mirror
│   ├── skills/                        ← AI Agent skills catalog
│   │   ├── ccba-ai-gateway-sdk/       ←   Kết nối AI Gateway (50+ models)
│   │   ├── ccba-spoke-adopter/        ←   Tiếp nhận Brownfield Spoke an toàn
│   │   ├── ccba-sharepoint-iac/       ←   SharePoint Lists Schema & IaC
│   │   ├── ccba-legal-document-tracker/ ← Theo dõi & rà soát VBPL
│   │   ├── ccba-completion-checklist/ ←   Quản lý HSHT công trình
│   │   ├── ccba-ai-qc-pccc-audit/     ←   Thẩm tra thiết kế PCCC AI
│   │   ├── ccba-codebase-design/      ←   Nguyên lý thiết kế Deep Modules
│   │   └── ...                        ←   Và các kỹ năng chuyên dụng khác
│   └── templates/                     ← Biểu mẫu hành chính & kỹ thuật dùng chung (legacy workflows đã hợp nhất vào skills theo ADR-0056 & dọn sạch ở Wave 1)
├── .md/                               ← Central Knowledge Base
│   ├── knowledge/                     ←   Tài liệu nghiên cứu, ADRs, Session Learnings
│   ├── seminars/                      ←   Agenda & biên bản thảo luận
│   └── extracted_docs/                ←   Văn bản pháp luật trích xuất thô
├── packages/                          ← Internal Service Modules (pip installable)
│   ├── ccba-harness/                  ←   Testing harness, Core Kernel (`32`) + Domain Facades (`evals`/`peer`/`governance`, shims sunset `2027-06-30`), TraceRegressionHarness & auto-context peer review
│   ├── ccba-ai/                       ←   AI Gateway SDK (v1.2.0), Multi-Tier Failover (Tier 4 Ollama opt-in), streaming token floor & timeout scaling
│   ├── ccba-diagram/                  ←   Deterministic layout engines, topology analysis & visual ergonomics for Excalidraw diagrams
│   ├── ccba-maskara/                  ←   Secret detection, Vietnamese PII redaction & hardened backup/offset guards
│   ├── ccba-ooxml/                    ←   OOXML Core Kernel (`22`) + Domain Facades (shims sunset `2027-06-30`), Word Form Filler, DeckBuilder & Excel recalc
│   ├── ccba-pdf-prep/                 ←   PDF Vision Preprocessor & PyMuPDF reader seams (`PDFDocumentReader`, tiling, title-block, chunks)
│   ├── ccba-notebooklm/               ←   Google NotebookLM wrapper & Mock client
│   ├── ccba-legal-intel/              ←   Legal intelligence connectors, OKF v2.4 GoldStandardProcessor & VisualParityAuditor
│   ├── ccba-qc-core/                  ←   Multi-disciplinary design audit engine (PCCC, MEP, Architectural compliance)
│   └── mdconverter/                   ←   Document-to-Markdown converter (PDF/DOCX/HTML)
├── scripts/                           ← CLI Tooling & Governance Engines
│   ├── platform_cli/                  ←   Modular subcommand package cho `ccba-platform` (Wave 3C)
│   ├── spoke/                         ←   Spoke governance, adoption & synchronization engines
│   ├── governance/                    ←   Unified Governance & Cross-Reference validation
│   │   └── compile_skills_docs.py     ←   Skills Documentation & Static Portal Compiler
│   ├── hooks/                         ←   Git hooks & guards (privacy, naming, simplify)
│   ├── shell/                         ←   Developer PowerShell & Bash productivity aliases
│   ├── tests/                         ←   Unit test suites cho Hub tools
│   ├── validation/                    ←   Release cleanliness & hermetic verification CLI
│   ├── ccba_platform_cli.py           ←   Unified `ccba-platform` CLI Thin Compatibility Facade
│   ├── adopt_spoke.py                 ←   Brownfield Spoke Adoption CLI Delegate
│   ├── init_spoke.py                  ←   Deterministic Greenfield Spoke Initialization CLI Delegate
│   ├── validate_cross_references.py   ←   Constitution Cross-Reference Matrix Validator
│   ├── session_cleanup.py             ←   Workspace & Session Cleanup CLI Delegate
│   ├── sync_spoke.py                  ←   Spoke Synchronizer CLI Delegate
│   ├── safe_pytest.py                 ←   Safe Scoped Pytest Execution Wrapper
│   ├── safe_runner.py                 ←   Detached Background Command Runner
│   ├── validate_skills.py             ←   Skill Integrity & Schema Validator
│   └── validate_docs.py               ←   Documentation Accuracy & Drift Validator
├── conftest.py                        ← Pytest Scoped Guardrail Hook
└── pyproject.toml                     ← Workspace config
```

---

## 📦 Service Modules (Gói Dịch Vụ Cốt Lõi)

Toàn bộ <!-- PACKAGE_COUNT_START -->10<!-- PACKAGE_COUNT_END --> gói dịch vụ nằm trong thư mục `packages/` được thiết kế dưới dạng Deep Modules độc lập, có thể cài đặt trực tiếp vào môi trường Python của kỹ sư:

| Package | Mô tả Chức năng | Lệnh Cài Đặt (Editable Mode) |
| :--- | :--- | :--- |
| **`ccba-harness`** | Testing harness, Two-Stage Granularity Decision Framework & GPI Calculator (ADR 0057), Multi-Disciplinary Evals Engine v2/v3 (SSOT Domain Archetypes `archetypes.py` with dedicated `bim_governance` and `bim_rase` subdomains, Nightly Ratchet Tuner token budget & cooldown penalty, Legal Verbatim Provenance ADR 0059, PCCC Parametric, Uniclass 200 BIM, Three-Tier Slicing & Docker Ephemeral Sandbox), Singleton Process Locks, giám sát tệp tin và tiến trình an toàn. | `pip install -e "packages/ccba-harness"` |
| **`ccba-ai`** | AI Gateway SDK (v1.2.0) — Kết nối 50+ models qua 1 endpoint, hỗ trợ Adaptive Reasoning Timeout Clamp (>=90s), URL Sanitizer (:8045 -> :8090), bóc tách ChatResult.thinking, streaming ceiling 16k tokens và Circuit Breaker. | `pip install -e "packages/ccba-ai"` |
| **`ccba-diagram`** | Động cơ bố cục tất định cho sơ đồ Excalidraw (Sugiyama, Wheel, Matrix, Tree, Radial, Concentric, Value Chain, Cycle), phân tích tô-pô và kiểm chuẩn thị giác khung 16:9 (`apply_smart_layout`, `DiagramTheme`, `generate_markdown_spec_table`). | `pip install -e "packages/ccba-diagram"` |
| **`ccba-maskara`** | Quét và che giấu (redact) thông tin nhạy cảm (API Keys, PII) trong log/tệp trước khi commit. | `pip install -e "packages/ccba-maskara"` |
| **`ccba-ooxml`** | Thao tác DOM file Office (.docx, .pptx, .doc), chuyển đổi DOCX sang vector PDF độc lập chuẩn Dual-Engine (`convert_to_pdf` / `docx_to_pdf`), điền form biểu mẫu tự động bảo toàn bố cục (`WordFormFiller.auto_map_fields` & `FormLayoutGuard`), bảo vệ file mẫu bất biến (`TemplateProtectionError`), sinh slide PowerPoint tự động chuẩn Swiss Minimalist & Storytelling With You (`DeckBuilder`), bóc tách và tái dựng cấu trúc bảng phức tạp (`TableReconstructor`), kiểm định tính toàn vẹn XML và tính toán công thức Excel (`recalc_xlsx`). | `pip install -e "packages/ccba-ooxml"` |
| **`ccba-pdf-prep`** | Tiền xử lý PDF cho AI Vision: In-memory streaming (Zero Storage Bloat), phân mảnh thông minh (Tiling), bóc tách khung tên bản vẽ, chia nhỏ chunks. | `pip install -e "packages/ccba-pdf-prep"` |
| **`ccba-notebooklm`** | Tích hợp Google NotebookLM Cloud RAG, sinh Audio Overview, hỗ trợ Mock Client chạy test offline. | `pip install -e "packages/ccba-notebooklm"` |
| **`ccba-legal-intel`** | Pipeline tự động hóa TVPL VIP, Sharded Legal Registry Compiler (`compile-registry`), đóng gói bộ chuẩn OKF Bundle v2.4 (`OKFBundlePackager`, `GoldStandardProcessor`), chuẩn hóa văn bản OCR đa tầng (`TextNormalizer`, `Cleaners`), giải mã nhị phân công thức MathType MTEF (ADR 0040), kiểm định Visual Parity Gate 4, bóc tách phụ lục, AST diffing và hợp nhất Văn Bản Hợp Nhất (VBHN). | `pip install -e "packages/ccba-legal-intel"` |
| **`ccba-qc-core`** | Động cơ thẩm tra thiết kế đa bộ môn (PCCC, MEP, Kiến trúc), phân tích sai lệch quy chuẩn và xuất báo cáo đối soát. | `pip install -e "packages/ccba-qc-core"` |
| **`mdconverter`** | Chuyển đổi PDF/DOCX/HTML sang Markdown chuẩn, phục hồi bảng biểu vỡ và tiêm anchor điều khoản. | `pip install -e "packages/mdconverter[dev,llm]"` |

---

## 🚀 Hướng Dẫn Cài Đặt & Khởi Chạy Trên Máy Client (Quick Start)

Dành cho Kỹ sư khi clone `ccba-agent-platform` về máy cá nhân để sử dụng hoặc phát triển tính năng mới:

### 1. Điều Kiện Tiên Quyết (Prerequisites)
- **Python**: Phiên bản `>= 3.10` (Khuyến nghị **Python 3.11**).
- **Tailscale VPN**: Kết nối vào mạng Server Spark (`<AI_GATEWAY_HOST>`) để truy cập AI Gateway nội bộ và các models GPU không tốn chi phí.
- **LibreOffice** *(Tùy chọn)*: Cài đặt nếu cần sử dụng tính năng chuyển đổi vector PDF headless (`convert_to_pdf`) hoặc tính toán công thức Excel headless (`recalc_xlsx`) trong `ccba-ooxml` trên Linux/WSL/CI.

---

### 2. Cài Đặt Môi Trường Ảo & Toàn Bộ Internal Packages

Mở terminal tại thư mục gốc dự án và thực hiện tuần tự:

```bash
# 1. Khởi tạo môi trường ảo Python
python -m venv .venv

# 2. Kích hoạt môi trường ảo
# Trên Windows (PowerShell / Command Prompt):
.venv\Scripts\activate
# Trên Linux / macOS:
source .venv/bin/activate

# 3. Cài đặt toàn bộ internal packages ở chế độ Editable (-e)
pip install -e "packages/ccba-harness" \
            -e "packages/ccba-ai" \
            -e "packages/ccba-diagram" \
            -e "packages/ccba-maskara" \
            -e "packages/ccba-ooxml" \
            -e "packages/ccba-pdf-prep" \
            -e "packages/ccba-notebooklm" \
            -e "packages/ccba-legal-intel" \
            -e "packages/ccba-qc-core" \
            -e "packages/mdconverter[dev,llm]"
```

---

### 3. Thiết Lập Biến Môi Trường (.env)

Khởi tạo tệp `.env` từ mẫu chuẩn:

```bash
# Trên Windows:
copy .env.example .env

# Trên Linux / macOS:
cp .env.example .env
```

Kiểm tra tệp `.env` cục bộ đã trỏ đúng vào AI Gateway Server:
```env
AI_GATEWAY_URL=http://<AI_GATEWAY_HOST>:8090/v1
AI_GATEWAY_KEY=your-spark-gateway-key
AI_MODEL=qwen-local-primary
```

---

### 4. Kiểm Tra & Xác Thực Hệ Thống (Verification)

Chạy các lệnh kiểm thử nhanh sau để bảo đảm toàn bộ hệ thống hoạt động hoàn hảo:

```bash
# 1. Thăm dò kết nối AI Gateway (Lấy danh sách 50+ models online thời gian thực)
python -c "from ccba_ai import ai; print('✅ AI Gateway Models:', len(ai.models()), 'models available!')"

# 2. Chạy toàn bộ Fast Test Suite (< 2.0s per test, loại trừ test mạng nặng)
pytest -m "not slow"

# 3. Chạy Governance Gate (Kiểm định toàn bộ Skills & Tài liệu Markdown)
python scripts/validate_skills.py
python scripts/validate_docs.py

# 4. Kiểm tra Linting Codebase
ruff check packages/ scripts/
```

---

## 🌐 Quy Trình Phát Triển Dự Án Con (From Hub to Spokes)

Sau khi thiết lập Hub trên máy, Kỹ sư có thể phát triển các dự án con (Spokes) độc lập:

### 1. Khởi Tạo Dự Án Spoke Mới (`/ccba-init-spoke`)
Tại thư mục Spoke mới, tạo tệp `.md/workspace_context.yaml` để khai báo ngữ cảnh:
```yaml
project:
  name: my-bim-audit-spoke
  mode: software  # Chọn: software | delivery | hybrid
  type: Thẩm tra thiết kế
  hub_path: <CCBA_HUB_PATH>  # ưu tiên biến môi trường CCBA_HUB_PATH thay vì đường dẫn cứng
```

> **Quy ước Workspace Mode (`project.mode`):**
> - **`software`**: Dành cho các dự án ứng dụng web, CLI, tooling (.md tối giản, output $\rightarrow$ `docs/`).
> - **`delivery`**: Dành cho kho tri thức văn bản pháp luật, tài sản tri thức OKF Bundles (.md đầy đủ 10 thư mục con).
> - **`hybrid`**: Dành cho các Hub mở rộng hoặc Spoke R&D cần cả domain knowledge lẫn tooling.

---

### 2. Kế Thừa Dịch Vụ Hub (Reuse-First Gate)
Trong mã nguồn Python tại Spoke, Kỹ sư chỉ cần cài đặt `ccba-ai` từ Hub và import sử dụng trực tiếp:
```python
from ccba_ai import ai, ModelArchetype

# Gọi LLM với tự động định tuyến Archetype & Circuit Breaker
reply = ai.chat("Soát xét sự phù hợp giữa bản vẽ PCCC và QCVN 06:2022/BXD", model=ModelArchetype.REASONING)
print(reply)
```

---

### 3. Đồng Bộ Hóa Kỹ Năng & Workflows (Hub ➔ Spoke)
Khi Hub cập nhật kỹ năng mới hoặc muốn nạp thêm workflow vào Spoke:
```bash
# Chạy từ thư mục Hub trỏ đến Spoke:
python scripts/sync_spoke.py --spoke "<path-to-spoke>"

# Hoặc đồng bộ một kỹ năng cụ thể:
python scripts/sync_spoke.py --spoke "<path-to-spoke>" --sync-item "ccba-ai-qc-pccc-audit"
```

---

### 4. Đóng Góp Tính Năng Ngược Lên Hub (`/ccba-issue-to-hub` & `/ccba-contribute-to-hub`)
Hệ thống chuẩn hóa chu trình đóng góp 2 chiều:
- **Đề xuất Ý tưởng / RFC:** Kích hoạt `/ccba-issue-to-hub` để tự động tổng hợp bối cảnh, soạn RFC và tạo GitHub Issue lên Hub repo.
- **Đóng góp Mã nguồn & Tests:** Kích hoạt `/ccba-contribute-to-hub` để đóng gói code, package, tests và mở Pull Request lên Hub kèm Self-Healing CI Gate.

---

### 5. CLI Điều Phối Hợp Nhất (`ccba-platform`)

Entrypoint `ccba-platform` (module `scripts/ccba_platform_cli.py`, triển khai tại `scripts/platform_cli/`) hợp nhất toàn bộ thao tác vận hành Hub–Spoke và quản trị; các thin shims `scripts/{sync_spoke,validate_docs,validate_skills}.py` vẫn được giữ nguyên để tương thích CI và Spokes:

| Subcommand | Chức năng chính | Tương đương Script Shim |
| :--- | :--- | :--- |
| `ccba-platform init-spoke` | Khởi tạo dự án Spoke greenfield chuẩn | `scripts/init_spoke.py` |
| `ccba-platform adopt-spoke` | Tiếp nhận dự án brownfield thành Spoke | `scripts/adopt_spoke.py` |
| `ccba-platform sync-spoke` | Đồng bộ kỹ năng Hub $\to$ Spoke (`--spoke`, `--rollback`, `--list-backups`, `--prune-unscoped`) | `scripts/sync_spoke.py` |
| `ccba-platform bootstrap-spoke` | Liên kết editable Hub packages vào `.venv` Spoke | — |
| `ccba-platform spoke-status` | Bảng sức khỏe & trạng thái đồng bộ Spokes | — |
| `ccba-platform ingest-legal` | Nạp văn bản pháp luật TVPL VIP vào Spoke (`ADR-0039` / `ADR-0059`) | — |
| `ccba-platform validate-docs` | Kiểm định tài liệu, liên kết & ngân sách `AGENTS.md` | `scripts/validate_docs.py` |
| `ccba-platform doc-audit` | Alias tương thích ngược của `validate-docs` | `scripts/validate_docs.py` |
| `ccba-platform validate-skills` | Kiểm định 4 cổng Skill, Catalog, Docs & Hygiene (`--enforce-gpi`) | `scripts/validate_skills.py` |
| `ccba-platform compile-catalog` | Biên dịch / kiểm tra đồng bộ `catalog.yaml` & seam contracts | `scripts/governance/compile_catalog.py` |
| `ccba-platform validate-cross-ref` | Kiểm định ma trận tham chiếu chéo Hiến pháp | `scripts/validate_cross_references.py` |
| `ccba-platform protect-repo` | Thiết lập GitHub rulesets, Dependabot & secret scanning | `scripts/governance/protect_repo.py` |
| `ccba-platform find-seam` | Tra cứu Public Deep Seams & biên lai hợp đồng (`ADR-0061`) | `scripts/governance/compile_catalog.py` |

---

## ⚡ Kỹ Năng & Slash Commands Thường Dùng

| Lệnh Slash | Mô tả Nghiệp vụ |
| :--- | :--- |
| **`/ccba-init-spoke`** | Khởi tạo dự án Spoke mới đạt chuẩn kiến trúc CCBA Hub-and-Spoke. |
| **`/ccba-update-spoke`** | Cập nhật các kỹ năng và test guardrails mới nhất từ Hub về Spoke. |
| **`/ccba-issue-to-hub`** | Soạn thảo RFC và tạo GitHub Issue đề xuất ý tưởng/tính năng mới lên Hub. |
| **`/ccba-create-pr`** | Tự động phân giải base branch, đóng gói kiểm thử và mở Pull Request đa Spoke. |
| **`/ccba-contribute-to-hub`** | Đóng gói mã nguồn, tests và mở Pull Request lên Hub kèm Self-Healing CI. |
| **`/ccba-issue-tree`** | Phân rã bài toán phức tạp theo cây vấn đề McKinsey MECE (Why, What, How) và quản trị vòng đời. |
| **`/ccba-legal-advisor`** | Tư vấn & giải đáp pháp lý xây dựng: Phỏng vấn thích ứng và xuất Phiếu Ý kiến Pháp lý. |
| **`/ccba-ai-qc-pccc-audit`** | Thẩm tra lỗi thiết kế đa bộ môn (PCCC, MEP, Kiến trúc) qua Semantic Map-Reduce. |
| **`/ccba-markdown-document-processing`** | Chuyển đổi PDF/Word sang Markdown cấu trúc cao bằng `mdconverter`. |
| **`/ccba-codebase-design`** | Quét module nông, sinh sơ đồ Mermaid trực quan và làm sâu module. |
| **`/ccba-legal-document-tracker`** | Theo dõi, so sánh và phân tích các văn bản pháp luật xây dựng Việt Nam với VBHNEngine. |
| **`/ccba-notebooklm-connector`** | Kết nối Google NotebookLM để thực hiện RAG query và tạo Audio Overview podcast. |
| **`/ccba-session-retrospective`** | Tổng kết tri thức cuối phiên làm việc, tiến hóa kỹ năng và kích hoạt Governance Gate. |
| **`/ccba-implement`** | Triển khai lập trình khép kín: TDD $\rightarrow$ Eval Gate $\rightarrow$ Code Review $\rightarrow$ Commit. |
| **`/ccba-to-spec`** | Soạn thảo Đặc tả Kỹ thuật Spec và phân rã tác vụ độc lập từ ý tưởng ban đầu. |

---

## 🛡️ Rào Chắn Quản Trị & Đóng Góp (Governance & Quality Standards)

- **Hiến pháp Tối cao**: Tuân thủ 100% các quy định trong [`.agents/AGENTS.md`](.agents/AGENTS.md).
- **Bảo Vệ Repository Đa Tầng**: Áp dụng quy chuẩn [`CCBA-SOP-SEC-001`](docs/sop/github_repo_protection_guide.md); tự động cấu hình client hooks qua `init-spoke` / `adopt-spoke` và áp dụng GitHub Ruleset qua `scripts/governance/protect_repo.py` (hoặc `ccba_platform_cli.py protect-repo`).
- **Nguyên lý KISS (Keep It Simple, Stupid)**: Luôn ưu tiên giải pháp đơn giản, giao diện nhỏ (Small Interface) sau đó mới triển khai sâu (Deep Implementation).
- **Kỷ Luật Kiểm Thử 2 Tầng (2-Tier Test Discipline)**: Toàn bộ Unit Tests thông thường bắt buộc chạy dưới **2.0 giây**. Các test nặng/mạng phải gắn `@pytest.mark.slow`.
- **An Toàn Đa Nền Tảng (P2.2)**: Tuyệt đối không can thiệp stream `sys.stdout.reconfigure()` ở root scope module để bảo vệ luồng bắt test của Pytest trên Windows.
- **Bảo Mật Tuyệt Đối**: Nghiêm cấm hardcode API Keys; toàn bộ mã nguồn phải pass qua `ccba-maskara` trước khi commit.

---

## 📜 License

Phát triển bởi **CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng** (IBST BIM Team) phục vụ sự phát triển của ngành Xây dựng & Tư vấn số hóa Việt Nam.  
Phát hành theo giấy phép **MIT License**.
