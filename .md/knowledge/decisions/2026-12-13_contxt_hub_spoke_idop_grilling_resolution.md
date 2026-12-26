# Biên Bản Phỏng Vấn Grilling (`F1`–`F5`) — Đóng Góp Từ Bài Báo CONTXT (`arXiv:2604.04364`) Cho Kiến Trúc Hub/Spoke Trên Nền Tảng IDOP (`CCBA WAY`)

> **Ngày chốt:** `2026-12-13`  
> **Trạng thái:** `AWAITING_WAVE1_SPEC` *(đã chốt `/ccba-grilling` `F1`–`F5`; chờ mở `/ccba-to-spec` & `audit_plan` cho Wave 1)*  
> **Nguồn nghiên cứu:** *"Context is All You Need"* — Jean Erik Delanois, Shruti Joshi, Ryan Golden, Teresa Nick, Maxim Bazhenov (UCSD & Microsoft, `2026-04-07`, `arXiv:2604.04364`, DOI `10.48550/arXiv.2604.04364`; bản PDF lưu cục bộ tại `` `.md/extracted_docs/papers/2604.04364/main.pdf` ``)  
> **Kiến trúc tham chiếu:** [CONTEXT.md](../../../CONTEXT.md), [ADR-0018](../../../docs/adr/0018-remove-idop-scaffolder-from-hub.md), [ADR-0041](../../../docs/adr/0041-hub-spoke-ecosystem-taxonomy-and-archetypes.md), [ADR-0042](../../../docs/adr/0042-tiered-ai-pre-submission-gate-and-tri-repo-sync.md), [ADR-0043](../../../docs/adr/0043-idop-active-dev-resilience-and-fallback.md), [ADR-0046](../../../docs/adr/0046-personal-sandbox-lifecycle-and-charter-2026-alignment.md), [ADR-0060](../../../docs/adr/0060-4hub-federated-spokes-architecture.md), [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)

---

## 1. Mục Tiêu & Bối Cảnh (Bước 0 — `in-your-own-words` & `sharpen`)

1. **Mục tiêu cốt lõi:** Sàng lọc từ bài báo **CONTXT** (*Contextual augmentatiOn for Neural feaTure X Transforms*) các ý tưởng có thể đóng góp trực tiếp, đo kiểm được cho kiến trúc **4-Hubs × Federated Spokes** ([ADR-0060](../../../docs/adr/0060-4hub-federated-spokes-architecture.md)) trên nền tảng **IDOP** vận hành theo **CCBA WAY**, tôn trọng ranh giới giữa các kho và các bất biến vận hành hiện hữu.
2. **Phân tách 2 tầng đóng góp (Expert Framing):**
   - **Tầng toán học (`CONTXT` vector steering):** Chỉ khả thi trên mô hình white-box / embedding thuộc Compute Hub DGX Spark (như BGE-M3 thường trực trên GPU với độ trễ nhúng `< 50ms` theo [ADR-0060](../../../docs/adr/0060-4hub-federated-spokes-architecture.md)); **không** áp dụng được trực tiếp lên Cloud LLM API qua LiteLLM.
   - **Tầng kiến trúc (*Dual-Process Theory*: Hippocampus ↔ PFC + Cộng hưởng `+α / -α`):** Tách tri thức lõi đóng băng khỏi cơ chế nhận diện ranh giới ngữ cảnh (*Hippocampus*) và điều phối **bơm ngữ cảnh đích (`+α`) đồng thời khử ngữ cảnh nhiễu (`-α`)** (*PFC*).
3. **Cơ chế kiểm chứng độc lập (*Outside Check*) & Bất biến bảo toàn:**
   - Tuyệt đối **không thay thế** các cổng tất định **Tier 1 Hard-Floor** ([ADR-0042](../../../docs/adr/0042-tiered-ai-pre-submission-gate-and-tri-repo-sync.md)), bộ lọc metadata `LegalDocStatus`, hay **5 Non-Negotiables** trong `IDOP-CCBA-WAY/AGENTS.md`.
   - Mọi nhánh triển khai đều phải có thước đo định lượng ngoài cảm tính (giảm *Context Poisoning* / *Prompt Drift* trên Smart Zone hoặc A/B benchmark `Recall@5` / `MRR` cho truy vấn RAG).

---

## 2. Dữ Kiện Codebase Đã Đối Soát (Verified Facts)

Trước khi chốt thiết kế, phiên Grilling đã đối chiếu trạng thái thực tế trên 3 kho liên quan:
- **`IDOP-CCBA-WAY` đã có sẵn nguồn tín hiệu trạng thái sống:**
  - *Operational Context Graph* (`m365_bridge.db`: `1,616` nodes, `2,159` edges ghi nhận trong `IDOP-CCBA-WAY/tools/output/state/operational_context_graph_report.json`) truy xuất qua pure-stdlib seam `IDOP-CCBA-WAY/tools/bridge/context_graph_read_seam.py`.
  - *Governance Drift Report Contract v1.1* (`IDOP-CCBA-WAY/tools/output/state/governance_drift_report.json`) liệt kê sẵn từng cặp `superseded_statutes` ↔ `replacement_statutes` + `guided_by`, `impacted_metrics`, và `authority_signoff_role`, khớp với `drift_priority_order` (`3209/QĐ-VKH::phu-luc-11-muc-2`, `2815/QĐ-VKH::dieu-11`, `2815/QĐ-VKH::dieu-7-10`) trong `IDOP-CCBA-WAY/governance_manifest.yaml`.
- **`dgx-spark-toolkit/services/rag-service` khóa bất biến Zero-Regression:**
  - Theo `dgx-spark-toolkit/services/rag-service/AGENTS.md`, `SearchPipeline.execute` (`dgx-spark-toolkit/services/rag-service/retrieval/search_pipeline.py`) dùng Milvus collection `legal_docs_v12_okf` và **cấm đổi schema Milvus** nếu không có ADR migration riêng $\rightarrow$ mọi steering embedding phải thực hiện ở **query-time**.
- **`ccba-agent-platform` (Hub) có sẵn Lifecycle Hooks:**
  - `SessionInitHook` trong [`scripts/hooks/session.py`](../../../scripts/hooks/session.py) hiện mới khởi tạo `.md/` và kiểm tra sync, chưa thực hiện nạp/triệt tiêu ngữ cảnh theo pha vận hành IDOP hoặc drift quy chế.

---

## 3. Bảng Đánh Giá 4 Ứng Viên (Giá Trị × Độ Phức Tạp × Rủi Ro × KISS)

| # | Ý tưởng từ CONTXT | Tầng Hub/Spoke & IDOP | Tình trạng | Giá trị | Độ phức tạp | Rủi ro | KISS | Kết luận |
| :-: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **1** | **Dual-Vector CONTXT trên Embedding BGE-M3 (`+α` hiện hành / `-α` hết hiệu lực & miền nhiễu)** ở query-time | Legal Data / RAG (`dgx-spark-toolkit/services/rag-service`) | Cần triển khai mới (tận dụng GPU BGE-M3 sẵn có) | Cao | Thấp | Thấp | Cao | **CHỌN (Wave 2)** |
| **2** | **Contrastive Context Gating (Hippocampus–PFC) cho Hub–Spoke Hydration & Pha IDOP** (`+α` đúng pha/quy chế mới, `-α` ngoài pha/hết hiệu lực) | Governance Hub ([`scripts/hooks/session.py`](../../../scripts/hooks/session.py)) ↔ `IDOP-CCBA-WAY` & Delivery Spokes | Nâng cấp cơ chế hiện có | Rất cao | Trung bình | Thấp–TB | Cao | **CHỌN (Wave 1)** |
| **3** | **CONTXT OOD Adaptation cho phân loại bản vẽ / ảnh hiện trường** (PACS/CCT 6–8 mẫu) | Hub Package `ccba-qc-core` / `ccba-pdf-prep` | Cần kiểm chứng thêm | TB | TB | TB | TB | **R&D Watchlist** |
| **4** | **Activation Steering trong vLLM (`qwen-local-primary` `:8004`)** lên mọi token sinh | Compute Hub (`dgx-spark-toolkit` vLLM) | Cần triển khai mới | Thấp–TB | Cao | Cao (rủi ro vỡ AOT Inductor cache `RULE-5.9` & nhiễm chéo Spoke) | Thấp | **R&D Watchlist** |

---

## 4. Các Quyết Định Đã Chốt Qua `/ccba-grilling` (`F1`–`F5`)

### `F1` — Phạm Vi Ưu Tiên (Frontier #1)
- Tập trung toàn lực vào **Ý tưởng 2 (Contrastive Context Gating — Hippocampus–PFC)** và **Ý tưởng 1 (Query-Time Dual-Vector CONTXT trên BGE-M3)**.
- Tạm gác **Ý tưởng 3** (Vision OOD) và **Ý tưởng 4** (vLLM hidden-layer hook) sang *R&D Watchlist* để bảo toàn ổn định hạ tầng DGX Spark và tránh phân tán nguồn lực.

### `F2` — Kiến Trúc Liên Kết `Coupled Dual-Process` (Frontier #2)
- Sử dụng **1 tầng Hippocampus chung** đọc trực tiếp từ 3 nguồn SSOT sẵn có (`Operational Context Graph` qua `context_graph_read_seam.py`, `governance_drift_report.json` Contract v1.1, và `workspace_context.yaml` của Spoke) — không tạo database hay cơ chế phát hiện drift thứ hai (*chống Dual-SSOT*).
- Tín hiệu này cấp cho cả 2 nhánh PFC:
  1. **PFC #1 (Hub/Spoke Context Gating):** Tạo gói ngữ cảnh tương phản (`inject [+α]` và `suppress [-α]`) điều phối Smart Zone và danh mục kỹ năng theo pha dự án IDOP (`Bidding` $\to$ `Execution` $\to$ `Acceptance`, `Sandbox` $\to$ `Project`).
  2. **PFC #2 (Query-Time BGE-M3 Steering):** Áp công thức CONTXT $\tilde{q} = q + \alpha_+ (c_+ - q) - \alpha_- (c_- - q)$ ngay trên **vector truy vấn BGE-M3** sau bộ lọc cứng `LegalDocStatus`, **không thay đổi schema Milvus `legal_docs_v12_okf`**.

### `F3` — Phân Quyền 3 Kho Theo `Contract-First Inversion of Control` (Frontier #3)
Để bảo toàn [ADR-0018](../../../docs/adr/0018-remove-idop-scaffolder-from-hub.md) (không kéo logic IDOP vào Hub) và [ADR-0060 Mục 6](../../../docs/adr/0060-4hub-federated-spokes-architecture.md) (Spoke chạy offline độc lập trên máy kỹ sư), 3 kho giao tiếp qua hợp đồng JSON bất biến `ContrastiveContextEnvelope v1`:

| Kho | Vai trò | Trách nhiệm cụ thể | Ràng buộc cách ly |
| :--- | :--- | :--- | :--- |
| **`ccba-agent-platform` (Hub)** | **Schema Owner & Fail-Safe Consumer** | Định nghĩa schema `ContrastiveContextEnvelope v1` (`context_scope`, `active_phase`, `inject_items`, `suppress_items`, `source_sha256`, `expires_at_utc`) và consumer đọc fail-safe trong Hook/Harness. | Tự động **no-op an toàn** nếu Spoke không có envelope; tuyệt đối không import SQLite/seam của IDOP. |
| **`IDOP-CCBA-WAY` (Spoke OS)** | **Producer (Hippocampus Adapter)** | Sinh tệp envelope cục bộ từ `context_graph_read_seam.py` + `governance_drift_report.json` trong nhịp đồng bộ/kiểm định. | Giữ toàn bộ logic `m365_bridge.db` và 15 `ROLE_ID` nội bộ trong Spoke. |
| **`dgx-spark-toolkit/services/rag-service`** | **Opt-in Steering Consumer** | Nhận tham số tùy chọn (`boost_contexts`, `suppress_contexts`, `alpha_pos`, `alpha_neg`) trong API `SearchPipeline.execute` và cache centroid vector BGE-M3. | Không đọc trực tiếp DB của IDOP; giữ mặc định `enabled=false` đến khi vượt Kill-Switch. |

### `F4` — Rào Chắn Chống Điểm Gãy & Kill-Switch Định Lượng (Frontier #4)
- **Rào chắn cho PFC #1 (chống hiệu ứng *Pink Elephant* & phình *Instruction Budget*):**
  1. Ưu tiên **Triệt tiêu cấu trúc (*Structural Eviction*)** tại tầng lọc `catalog` / `find_skills` (ẩn hoặc hạ bậc skill/tài liệu ngoài pha) thay vì nhồi câu phủ định dài dòng vào prompt.
  2. Khối tóm tắt bơm vào Smart Zone bị **trần cứng $\le 300$ tokens**, tối đa **3–5 cặp thay thế ưu tiên cao nhất** (khớp `drift_priority_order` hiện hành trong `governance_manifest.yaml`) theo bảng ánh xạ `Cũ → Mới`.
  3. Chỉ mang tính điều hướng ngữ cảnh — **không** thay thế Tier 1 Hard-Floor ([ADR-0042](../../../docs/adr/0042-tiered-ai-pre-submission-gate-and-tri-repo-sync.md)).
- **Rào chắn cho PFC #2 (chống overshoot & kiểm định thực nghiệm):**
  1. Chuẩn hóa L2 sau dịch chuyển và khóa cứng ngưỡng lệch tối đa `cosine_sim(q_steered, q_orig) >= 0.85` (tự động co $\alpha$ nếu vượt ngưỡng).
  2. **Kill-Switch A/B Offline:** Chạy sweep `Baseline` vs `+α` vs `-α` vs `+α/-α` trên tập benchmark của `rag-service`. Chỉ được bật opt-in nếu **tăng `Recall@5` hoặc `MRR` $\ge +3\%$** trên truy vấn nhiễu/drift **VÀ không tụt $> 0.5\%$** trên truy vấn chuẩn (*in-domain preservation*); nếu không đạt $\rightarrow$ **loại bỏ nhánh BGE-M3 steering theo nguyên tắc KISS**.

### `F5` — Lộ Trình 2 Sóng & Cổng Bàn Giao (Frontier #5)
- **Wave 1 (Hub + IDOP — Giá trị ngay, 0 rủi ro ML):**
  - Thực hiện bằng các **Atomic Micro-PR tách riêng cho từng kho**: (i) Hub định nghĩa `ContrastiveContextEnvelope v1` + fail-safe consumer + tests; (ii) `IDOP-CCBA-WAY` mở OpenSpec change + triển khai Producer adapter xuất envelope từ `context_graph_read_seam.py` & `governance_drift_report.json`.
  - Vì chạm Public Contract/Seam, kế hoạch Wave 1 bắt buộc qua cổng thẩm định ngang hàng `audit_plan` (`ccba-peer` / [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)) trước khi triển khai mã nguồn.
- **Wave 2 (`rag-service` — Kiểm chứng thực nghiệm trước khi sửa production):**
  - Chạy **offline A/B sweep script** dùng cặp tín hiệu `+α / -α` từ Wave 1 để kiểm tra Kill-Switch BGE-M3 trên `dgx-spark-toolkit/services/rag-service`. Chỉ mở PR tích hợp vào `SearchPipeline.execute` nếu vượt ngưỡng Go/No-Go ở `F4`.

---

## 5. Trạng Thái Bàn Giao & Bước Tiếp Theo (`ADR-0067`)

- Phiên `/ccba-grilling` chỉ xuất Decision Log và đăng ký vào [index.md](../index.md) / [log.md](../log.md); **chưa chỉnh sửa bất kỳ mã sản xuất nào** ở cả 3 kho.
- Đối chiếu [session_learnings.md](../session_learnings.md) (`RULE-1.23`, `RULE-2.22`, `RULE-3.5`) trước khi chuyển sang bước kế tiếp.
- **Bước kế tiếp đề xuất khi người dùng xác nhận:**
  1. Chạy `/ccba-to-spec` để đặc tả chi tiết **Wave 1** (`ContrastiveContextEnvelope v1` trên Hub + Producer trên `IDOP-CCBA-WAY`), kèm `find-seam` receipt (`ADR-0061`) và phân rã Atomic Micro-PR (`<= 200` LOC).
  2. Thẩm định kế hoạch Wave 1 qua `audit_plan` (`ccba-peer`) và chờ xác nhận `proceed` trước khi bắt đầu viết code.
