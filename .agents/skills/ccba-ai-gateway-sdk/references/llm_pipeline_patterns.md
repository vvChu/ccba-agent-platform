# LLM Pipeline Patterns & Routing Guide (Tier 2A Reference)

> **Owning Master Skill:** `ccba-ai-gateway-sdk` (hạ cấp từ standalone skill `ccba-llm-pipeline-patterns` theo ADR-0057 / Wave 2 `#1120`).
> **Nguồn:** Đúc rút từ vận hành thực tế **VvC LLM OS** (v5.1 $\to$ v8.15). Mỗi pattern đều gắn với ít nhất 1 sự cố vận hành thực tế.

---

## 1. Danh Mục 17 Pipeline Patterns

| Pattern | Tên Pattern | Cơ Chế & Ngưỡng Quyết Định Cốt Lõi | Tài Liệu Chi Tiết |
| :---: | :--- | :--- | :--- |
| `P1` | **2-Pass Architecture** | Pass 1 fast draft; Pass 2 reasoning chỉ sửa **1 section cụ thể** + ground truth | [core](core_pipeline_patterns_1_to_9.md) |
| `P2` | **Ground Truth Scoping** | Lọc theo chapter + ~500 chars opening text (`BM25` score tăng `60 -> 1193`) | [core](core_pipeline_patterns_1_to_9.md) |
| `P3` | **Min Content Threshold** | `< 50 chars` skip early; `50-200` `confidence: low`; `> 200` chạy chuẩn | [core](core_pipeline_patterns_1_to_9.md) |
| `P4` | **Idempotent Stages** | Kiểm tra tồn tại + upsert YAML (`safe_load -> merge -> safe_dump`) | [core](core_pipeline_patterns_1_to_9.md) |
| `P5` | **Error String Detection** | Chặn string lỗi (`"Error connecting"`, `"Rate limit..."`, `"I cannot"`) | [core](core_pipeline_patterns_1_to_9.md) |
| `P6` | **Semantic Dedup Gate** | Hook `>= 4` hoặc size `> P95*1.3` $\to$ `SEPARATE`; sim `>= 0.88` $\to$ LLM arbitrator | [core](core_pipeline_patterns_1_to_9.md) |
| `P7` | **Context File Hierarchy** | Layer 1 (`AGENTS.md`) SSOT; Layer 2/3 pointer-only, không duplicate schema | [core](core_pipeline_patterns_1_to_9.md) |
| `P8` | **PowerShell Exit Code** | `sys.stdout.reconfigure(encoding="utf-8")` + `logging(..., stream=sys.stdout)` | [core](core_pipeline_patterns_1_to_9.md) |
| `P9` | **Async Poller Drainage** | Vòng lặp vét cạn (`max_queries=10`) + `extract_sections()` test assertion | [core](core_pipeline_patterns_1_to_9.md) |
| `P10` | **Dual-Scope Visual Ctx** | Ngữ cảnh 2 lớp (`TARGET SECTION` + `FULL ARTICLE` tối đa 12,000 chars) | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P11` | **Conditional Artifacts** | Chỉ nhúng Mermaid/Excalidraw/D2/DOCX khi yêu cầu hoặc có quy trình đa bước | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P12` | **Zero-Broken-Link Diagrams** | Sinh warning placeholder hợp lệ + vệ sinh ký tự cấm Windows `[<>:"/\\|?*]` | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P13` | **2-Phase Map-Reduce** | Tài liệu `> 200k chars`: chia chunk heading-aware `40k` overlap `1k` $\to$ reduce | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P14` | **Conditional Memory** | Chỉ inject `N=1` lượt gần nhất (`<= 4k chars`) khi khớp continuity regex | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P15` | **2-Tier Noise Defense** | Tầng 1 `is_live` + DOM + `pHash < 2`; Tầng 2 Vision judge (`KEY_FRAMES: []`) | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P16` | **Thinking Starvation** | Ép `enable_thinking: False` / alias `local-instruct` khi `max_tokens <= 512` | [adv](advanced_pipeline_patterns_10_to_17.md) |
| `P17` | **Tier Fallback Matrix** | Ánh xạ `TIER_FALLBACK_MATRIX` + chuẩn hóa hậu tố (`-high`/`-medium`/`-low`) | [adv](advanced_pipeline_patterns_10_to_17.md) |

---

## 2. Quick Reference — Model Routing Qua `choose_model()` (`RULE-1.13` / Seam `model_routing.v1`)

Mọi tác vụ pipeline **BẮT BUỘC** định tuyến qua `ccba_ai.routing.choose_model()` / `ModelArchetype` thay vì hardcode tên model thô:

| Tác vụ trong pipeline | Định tuyến chuẩn (`ccba_ai.routing`) | Archetype / Virtual Tier | Ràng buộc vận hành |
| :--- | :--- | :--- | :--- |
| Deep reasoning, Audit & Topic Essay | `choose_model("reasoning")` / `choose_model("audit")` | `ModelArchetype.REASONING` (`tier-reasoning`) | Tự nâng `resolve_max_tokens()` (`>= 16384`) để chống thinking starvation |
| Concept Synthesis & Interactive Chat | `choose_model("general")` / `choose_model("coding")` | `ModelArchetype.STANDARD` (`tier-fast`) | Cân bằng tốc độ và chất lượng, hỗ trợ auto-downgrade qua `:8090` |
| Self-Correction & Ground Truth Verify | `choose_model("general")` (`max_tokens` đủ đệm) | `ModelArchetype.STANDARD` (`tier-fast`) | Đối soát trích dẫn tất định, tắt thinking nếu chỉ cần diff ngắn |
| Extraction / JSON / HyDE (`max_tokens <= 512`) | `choose_model("local")` (`enable_thinking=False`) | `ModelArchetype.LOCAL` (`tier-local` / `local-instruct`) | Chống thinking starvation (`RULE-5.8`) |
| OCR / Vision / Bản vẽ & Tài liệu scan | `choose_model("ocr")` | `ModelArchetype.OCR` (`tier-ocr`) | Ưu tiên ảnh đã tiling qua `ccba-ai-pdf-preprocessor` |
| Draft Synthesis & Offline Private Audit | `choose_model("private")` / `choose_model("rag")` | `ModelArchetype.LOCAL` / `ModelArchetype.RAG` (`tier-local`) | Chạy GPU nội bộ trên Server Spark, không đẩy dữ liệu mật ra cloud |
| Semantic Vector Embedding | `choose_model("embedding")` | Seam `ai_embedding.v1` (`embedding-default`) | Dùng cùng chuẩn L2 normalization với `ai.embed()` |

---

## 3. Tài Liệu Chi Tiết Liên Kết
- [`core_pipeline_patterns_1_to_9.md`](core_pipeline_patterns_1_to_9.md) — Chi tiết Patterns 1–9 (2-Pass, BM25 Chapter Scoping, Idempotency, Error Strings, Dedup Gate, Poller Drainage).
- [`advanced_pipeline_patterns_10_to_17.md`](advanced_pipeline_patterns_10_to_17.md) — Chi tiết Patterns 10–17 (Dual-Scope Context, Conditional Diagrams, Map-Reduce `> 200k`, Conditional Memory, pHash Multimodal Filter, Thinking Starvation & Tier Fallback Matrix).
