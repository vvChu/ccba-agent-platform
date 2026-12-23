---
name: ccba-session-retrospective
description: Tự động tổng hợp tri thức cuối phiên làm việc (Retrospective), tiến hóa
  kỹ năng trực tiếp, đồng bộ ADR Matrix, tái biên dịch tài liệu, kích hoạt Governance
  Gate và dọn dẹp workspace.
disable-model-invocation: true
category: workflow
user-invocable: true
command: /ccba-session-retrospective
gpi:
  s: 3.0
  k: 2.0
  a: 1.0
  p: 1.0
keywords:
- retrospective
- session learnings
- skill evolution
- governance gate
- tổng kết phiên
- bài học kinh nghiệm
- kiểm định quản trị
metadata:
  author: CCBA
  version: "1.7.9"
bundle: _core
scope: universal
posture: seam-exempt
tier: kernel
triggers:
- retrospective
- session learnings
- skill evolution
- governance gate
- tổng kết phiên
- bài học kinh nghiệm
- kiểm định quản trị
- ccba-session-retrospective
---
# Quy trình Tổng kết Phiên làm việc (Session Retrospective)

Kỹ năng kích hoạt cuối phiên để:
- Chắt lọc tri thức thực chiến (Evidence-Backed Learnings) vào Knowledge Base trung tâm.
- **Tiến hóa Kỹ năng Trực tiếp (Skill Evolution Loop):** Nâng cấp & bump version `SKILL.md` khi phát hiện khiếm khuyết.
- **Đồng bộ ADR Matrix & Tài liệu:** Duy trì Traceability Matrix và tái biên dịch Service Catalog/Portal.
- Kích hoạt **Governance Gate** & **ADR-0058 Hard Completion Lock** bảo đảm đồng bộ trước khi đóng phiên.
- Dọn dẹp workspace và commit an toàn qua Bypass Protocol.

---

## Quy trình Thực hiện (Process)

### Bước 1: Thu thập & Chắt lọc Tri thức (Evidence-Backed Learnings)
- Đọc [`.md/knowledge/session_learnings.md`](../../../.md/knowledge/session_learnings.md) đối chiếu 6 Miền Kiến Trúc (ADR-0057, ADR-0060) chống trùng lặp: **1. Architecture & Governance**, **2. Code Quality & Testing**, **3. Legal & Data Standards**, **4. Workflows & Review**, **5. Windows & Tooling**, **6. Context Graph & Institutional Identity**.
- **Quy chuẩn Tiered Memory Model (ADR-0030, ADR-0057):**
  * Ngân sách trần cứng của `session_learnings.md` là $\le 10.0\text{ KB}$ (10,240 bytes).
  * Chỉ ghi nhận các quy tắc cô đọng dạng `RULE-X.Y` (ngắn gọn, tập trung vào Invariants).
  * Mọi bug narrative chi tiết, nhật ký phân tích dài dòng phải định tuyến lưu vào [`.md/knowledge/archive/session_learnings_history.md`](../../../.md/knowledge/archive/session_learnings_history.md).
- Phân tích toàn bộ diễn biến phiên làm việc hiện tại để nhận diện:
  * **Vấn đề & Điểm nghẽn:** Những giả định sai lầm, hiểu lầm về SDK/Transport, hoặc các vòng lặp phản biện/sửa lỗi kéo dài.
  * **Giải pháp & Deep Seams:** Các mẫu thiết kế thành công giúp đơn giản hóa hệ thống (High Leverage & Locality).
  * **Độ Chuẩn xác Định danh (Naming Precision):** Đặt tên Core Patterns / Anti-Patterns phản ánh đúng bản chất kỹ thuật (ví dụ: *Embedded Domain Logic* thay vì *Undocumented Domain Logic*).
  * **Kiểm toán Phản biện Đánh giá Đồng đẳng (Adversarial Audit of Peer Reviewer Claims):** Khi trích xuất bài học hoặc nhận điều kiện `CONDITIONAL_ACCEPT`/`REJECT` từ Peer Reviewer (Grok, Codex, Copilot), **bắt buộc** đối chiếu ngược với mã nguồn thực thi và lịch sử trong `session_learnings_history.md` trước khi kết tinh thành quy tắc; tuyệt đối không mù quáng luật hóa các yêu cầu sai ngữ cảnh của Reviewer.
- **Chẩn đoán Môi trường & Rào chắn (Agent Environment Diagnostics):**
  * Nếu phiên làm việc gặp ma sát công cụ (tool friction), lỗi lặp lại kéo dài hoặc tốn nhiều lượt tìm kiếm tệp tin:
    Agent đọc tệp tham chiếu [`references/agent_environment_diagnostics.md`](references/agent_environment_diagnostics.md) để rà soát môi trường theo 7 tiêu chí tối ưu hóa của Matt Pocock (Navigation, Automated Checks over Rules, Role Decoupling, Tool Economy...).
  * Các phát hiện về công cụ và môi trường được phân loại chuẩn vào **Miền 5 (Windows & Tooling)** hoặc **Miền 2 (Code Quality & Testing)** trong `session_learnings.md`.

#### Khai phá Dấu vết Thực thi Tất định (Trajectory & Transcript Error Mining — ADR-0061)
Trước khi đúc kết `RULE-X.Y`, sử dụng đúng vai trò 3 nguồn bằng chứng sẵn có và **cấm viết mới bộ phân tích JSONL** trùng lặp với `ccba_harness.telemetry` hoặc `ccba_harness.evals.miner`:
1. **Đường lọc chính cho lỗi bước công cụ (`status == "ERROR"`):** Đọc trực tiếp `transcript.jsonl` của phiên hiện tại (chỉ tra dòng tương ứng trong `transcript_full.jsonl` khi bước đó có `truncated_fields`, đồng thời đối chiếu cả các bước mang `status == "CLEARED"`).
2. **Tổng quan định lượng phiên (`tokens`, `tool_counts`, `turns_summary`):** Chạy CLI `python -m ccba_harness telemetry inspect <conversation_id_or_transcript_path> --json` (xuất `SubagentSessionMetrics`, không chứa trường `status` theo từng bước).
3. **Khai phá lỗi công cụ theo phạm vi phiên:** Khi gọi `scripts/eval/log_eval_miner.py`, **bắt buộc truyền đủ `--log-dir <session_log_dir>`** trỏ tới thư mục log của đúng phiên cùng `--taxonomy TOOL_EXCEPTION --dry-run` để tránh `resolve_log_dir(None)` quét toàn bộ `~/.gemini/antigravity/brain` (lưu ý miner bỏ qua `*_full.jsonl`, còn `--dry-run` ghi nháp an toàn vào `.md/scratch/eval_runs/` thay vì ghi đè `.agents/skills/ccba-eval-gate/test_cases`):
   ```powershell
   python scripts/eval/log_eval_miner.py --log-dir <session_log_dir> --taxonomy TOOL_EXCEPTION --dry-run
   ```
- *Ghi chú tùy chọn:* Khi đang thực thi sẵn bên trong `run_workflow`, có thể gọi `await trajectory(tools=["run_command"], last=20)` để lọc nhanh trong bộ nhớ; các bước cũ mang `status == "CLEARED"` (`output == None`) vẫn phải đối chiếu qua `transcript.jsonl`.

- **Tiêu chí hoàn thành:** Lập danh sách tri thức mới kèm dẫn chứng cụ thể từ codebase (tên class, tên module, mã lỗi) và phân loại chuẩn vào đúng Miền Kiến Trúc, tuân thủ nghiêm ngặt Tiered Memory Model.

### Bước 2: Cập nhật Knowledge Base, Mutation Log & Ma Trận ADR
- Ghi quy tắc cô đọng `RULE-X.Y` vào [`.md/knowledge/session_learnings.md`](../../../.md/knowledge/session_learnings.md) theo đúng Miền; ưu tiên công cụ `--upsert-rule` / `--append-entry` trong [`references/knowledge_mutation_cli.md`](references/knowledge_mutation_cli.md) thay cho `edit_file` trực tiếp lên `session_learnings.md`, `session_learnings_history.md` và `log.md`.
- **Kiểm tra Kích thước Bộ nhớ Làm việc & Chống Nén Mất Ngữ Cảnh (Anti-Lossy-Compression Guardrail):**
  ```bash
  # Tại Hub:
  python scripts/governance/compact_session_learnings.py --stats
  # Tại Spoke:
  python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/governance/compact_session_learnings.py" --file .md/knowledge/session_learnings.md --stats
  ```
  Nếu kích thước tiệm cận/vượt $10.0\text{ KB}$ (10,240 bytes) hoặc 115 dòng (Spoke), nén tại chỗ trong `session_learnings.md` và lưu bug narratives chi tiết vào [`.md/knowledge/archive/session_learnings_history.md`](../../../.md/knowledge/archive/session_learnings_history.md). Khi `session_learnings_history.md` > 200 KB, chạy `--rotate-history` (xem `references/knowledge_mutation_cli.md`).
  * **Cấm Ghi đè Mù quáng (`RULE-2.22`):** Không chạy `compact_session_learnings.py --compact` ghi đè bằng khuôn mẫu tĩnh khi tệp đã có `RULE-\d+\.\d+` mới hơn (`find_dropped_rules` chặn mã `1` nếu thiếu `--allow-rule-drop-ids`); nén tại chỗ để giữ 100% định danh cho `ZeroDeletionGuard`.
  * **Bảo toàn Điều kiện Biên (Scope Qualifier Preservation):** Khi rút gọn `RULE-X.Y`, giữ nguyên phạm vi áp dụng (tên cờ CLI như `--deny`, module, OS) và đối chiếu `session_learnings_history.md`, tránh khái quát quá mức xung đột ADR nền tảng (ADR-0060).
- Ghi nhật ký vào [`.md/knowledge/log.md`](../../../.md/knowledge/log.md) (`## [YYYY-MM-DD] [operation] | Title`) và đăng ký tệp mới vào [`.md/knowledge/index.md`](../../../.md/knowledge/index.md) (nếu có).
- **Đồng bộ ADR Traceability Matrix:**
  ```bash
  # Hub:
  python scripts/sync_hub_adr_matrix.py
  # Spoke có scripts/sync_adr_matrix.py (SSOT cục bộ; cấm chạy sync_hub_adr_matrix.py --spoke-dir .):
  python scripts/sync_adr_matrix.py
  # Spoke khác (auto-detect docs/adr -> .md/adr):
  python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/sync_hub_adr_matrix.py" --spoke-dir .
  ```
- Giữ nguyên phân loại 6 Miền Kiến Trúc, dùng bộ từ vựng Deep Modules (`/ccba-codebase-design`).
- **Tiêu chí hoàn thành:** `session_learnings.md` $\le 10.0\text{ KB}$ giữ nguyên điều kiện biên `RULE-X.Y`; `log.md` và `TRACEABILITY_MATRIX.md` (`docs/adr/` hoặc `.md/adr/`) đồng bộ, không tạo orphan notes/thư mục mồ côi.

### Bước 3: Tiến hóa Kỹ năng Trực tiếp (Direct Skill Evolution Loop) & Recompilation Gate
- **Nguyên tắc "Học đi đôi với Hành":** Không dừng lại ở việc ghi nhận thụ động vào `session_learnings.md`. Nếu bài học ở Bước 2 chỉ ra một quy trình trong `SKILL.md` (như `ccba-improve-codebase-architecture`, `ccba-code-review`, `ccba-tvpl-vip-crawler`...) còn thiếu rào chắn hoặc gây sai lệch:
  * **Bộ lọc `skill-not-used`:** Chỉ đề xuất sửa **thân `SKILL.md`** khi phiên này đã **kích hoạt trực tiếp** kỹ năng đó (qua `/ccba-*` command hoặc `invoke_subagent`). Kỹ năng có sẵn mà không kích hoạt: chỉ đề xuất chỉnh `description`/`triggers` (không sửa logic).
  * **Bộ lọc `already-covered`:** Đọc tệp đích trước khi thêm dòng. Quy tắc đã viết rõ mà Agent vẫn làm sai: chuyển thành kiểm tra tất định (AST / linter / test) hoặc đưa câu lệnh sát bước kích hoạt.
  * **Bổ sung bước rà soát cụ thể:** Đưa các câu hỏi tự phản biện (Pre-Proposal Self-Check) hoặc rào chắn kỹ thuật vào quy trình của Skill tương ứng.
  * **Bắt buộc có Tiêu chí hoàn thành (Exit Criteria):** Mọi bước rà soát mới thêm vào Skill phải có tiêu chí đo lường rõ ràng (ví dụ: bảng xác nhận ✅/❌ 4 dòng, tỷ lệ phục hồi, mã thoát CLI).
  * **Bump Version:** Cập nhật version trong frontmatter của tệp `SKILL.md` được sửa đổi (ví dụ: `1.1.0` $\rightarrow$ `1.2.0`).
- **Rào chắn Phạm vi (Scope Creep Guard):** Agent **KHÔNG** tự ý sửa tất cả các SKILL.md phát hiện có khiếm khuyết. Thay vào đó, Agent phải **đề xuất danh sách các Skill cần sửa** kèm lý do cụ thể (1-2 dòng mỗi Skill) rồi **chờ người dùng quyết định** Skill nào sẽ được sửa trong phiên hiện tại.
- **Nguyên tắc "Ưu tiên Kiểm tra Tất định hơn viết Prompt Rule":**
  * Khi phát hiện sai sót lặp lại, Agent **ưu tiên tạo mã kiểm tra tự động** (linter, AST visitor, pre-commit hook hoặc kiểm tra quản trị trong `ccba-harness verify-patch`) trước khi đề xuất viết thêm quy tắc văn bản vào `AGENTS.md`.
  * Chỉ ghi nhận quy tắc văn bản cho các trường hợp đòi hỏi phán đoán ngữ cảnh phức tạp (genuine judgement calls) nhằm bảo vệ ngân sách bộ nhớ ADR-0030 và triệt tiêu hiện tượng Attention Dilution của LLM.
- **Rào Chắn Tái Biên Dịch Bắt Buộc (Recompilation Gate):**
  Ngay sau khi tạo mới hoặc sửa đổi bất kỳ tệp `SKILL.md` nào, Agent **bắt buộc** phải kích hoạt quy trình tái biên dịch kép để đồng bộ hóa Service Catalog và Web Documentation Portal:
  ```bash
  python scripts/governance/compile_catalog.py
  python scripts/governance/compile_skills_docs.py --write
  ```
- **Tiêu chí hoàn thành:** Danh sách đề xuất được hiển thị cho người dùng; các `SKILL.md` được người dùng phê duyệt đã được cập nhật hoàn chỉnh, bump version, và vượt qua Recompilation Gate (`catalog.yaml` và `docs/skills/` được biên dịch đồng bộ).

### Bước 4: Rào chắn Kiểm định Quản trị & ADR-0058 Hard Completion Lock
Trước khi kết thúc phiên, Agent **bắt buộc** phải thực hiện quy trình kiểm định quản trị đa tầng:

1. **Cập nhật số liệu kiến trúc (`# Chỉ chạy trên Hub`):**
   ```bash
   python scripts/update_arch_stats.py  # Chỉ chạy trên Hub
   ```
2. **Bộ 4 lệnh kiểm tra cốt lõi:**
   - Kiểm tra tính hợp lệ & chỉ số GPI của Skills:
     ```bash
     # Trên Hub:
     python scripts/validate_skills.py --enforce-gpi
     # Trên Spoke (nếu còn legacy/custom skill ngoài ccba-*, truyền đường dẫn tuyệt đối từng skill chuẩn CCBA thay vì cả .agents/skills):
     python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validate_skills.py" --enforce-gpi "$PWD/.agents/skills/ccba-session-retrospective/SKILL.md"
     ```
   - Kiểm tra sức khỏe LLM-Wiki Knowledge Hub:
     ```bash
     # Trên Hub:
     python scripts/governance/wiki_health_linter.py
     # Trên Spoke:
     python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/governance/wiki_health_linter.py"
     ```
   - Kiểm tra ngân sách bộ nhớ `session_learnings.md` ($\le 10.0\text{ KB}$):
     ```bash
     # Trên Hub:
     python scripts/governance/compact_session_learnings.py --profile hub --file .md/knowledge/session_learnings.md --max-size-kb 10.0 --check
     # Trên Spoke (--profile spoke cho ccba-legal-knowledge; Spoke khác dùng --profile generic-spoke kiểm tra <= 10.0 KB & <= 115 dòng):
     python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/governance/compact_session_learnings.py" --profile generic-spoke --file .md/knowledge/session_learnings.md --max-size-kb 10.0 --check
     ```
   - Kiểm tra tài liệu, biến môi trường & Architecture Drift (khớp cờ `.github/workflows/validate-docs.yml`):
     ```bash
     # Trên Hub:
     python scripts/validate_docs.py . --src scripts,packages --changed
     # Trên Spoke (truyền [docs_dir]: docs hoặc .md):
     python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validate_docs.py" .md --changed
     ```
     *Nếu phát hiện cảnh báo Structural Drift hoặc thiếu biến môi trường, Agent phải cập nhật ngay `README.md`, `PLATFORM.md`, và `.env.example` trước khi tiếp tục.*
3. **Bộ test quản trị scoped nhanh (< 20s):**
   ```bash
   # Trên Hub:
   python -m pytest packages/ccba-harness/tests/test_telemetry.py packages/ccba-harness/tests/test_verify_patch.py tests/governance/ -q
   # Trên Spoke (nếu có scripts/_guardrails/ cục bộ thì dùng, mặc định trỏ Hub):
   HUB="${CCBA_HUB_PATH:-../ccba-agent-platform}"
   python "$HUB/scripts/spoke/check_spoke_cleanliness.py" --path . && python "$HUB/scripts/spoke/check_hub_import_depth.py" --path .
   ```
4. **Khóa cứng hoàn tất tất định (ADR-0058 Hard Completion Lock):**
   ```bash
   # Trên Hub (hoặc worktree Hub qua --cwd <worktree_path>):
   python -m ccba_harness verify-patch --preset skill
   # Trên Spoke (do --preset skill giả định scripts/* tại gốc Hub, dùng --preset doc và chỉ truyền ĐÚNG 1 tệp hoặc 1 thư mục sau --target ở mỗi lệnh; tham số phụ đi sau bị argparse nhận thành pos_commands):
   python -m ccba_harness verify-patch --preset doc --target .md/knowledge/session_learnings.md
   python -m ccba_harness verify-patch --preset doc --target .md/knowledge/archive/session_learnings_history.md
   ```
- **Tiêu chí hoàn thành:** Cả 4 lệnh kiểm tra cốt lõi, scoped test suite/guardrails và khóa cứng `verify-patch` đều trả về Exit code 0 (100% PASS). Cấm báo cáo hoàn thành nếu có kiểm định fail. `validate_docs.py` trả Exit 0 kèm `[WARN]` là hợp lệ; chỉ Exit 1 (`[ERROR]`) mới chặn.

### Bước 5: Dọn dẹp Tự động & Commit Bypass (Workspace & Git Clean)
- **Dọn dẹp tự động qua công cụ nền tảng (`# Chỉ chạy trên Hub`):**
  ```bash
  python scripts/session_cleanup.py --execute  # Chỉ chạy trên Hub (Spoke dùng git status & guardrails tương ứng)
  ```
- **Bảo tồn `.agents/teams/`:** `session_cleanup.py` luôn giữ `.agents/teams/` (`*_team_sheet.md`, ADR-0053/0060).
- **Phân phối tài liệu thô (nếu có):** Chuyển file đã xử lý từ `input_documents/` sang `.md/extracted_docs/`.
- **Vượt cổng `simplify_gate` (`RULE-2.10`):**
  * `scripts/hooks/simplify.py` chặn commit lớn (> 400 LOC, > 8 files) hoặc chứa động từ nhạy cảm.
  * Khi diff lớn do tái biên dịch portal (`docs/skills/`, `catalog.yaml`), thêm `# APPROVED: <lý do>` vào message/chú thích (`git commit -m "docs(skills): update portal # APPROVED: recompilation gate"`) để bật `context.is_approved = True`.
- **Commit & Nộp PR tuân thủ Rào chắn Nhánh Bảo vệ (`RULE-4.21`):**
  * Tại Spoke **non-git** (như thư mục `project_delivery` trên OneDrive chưa có `.git`): bỏ qua `git`, kiểm tra Root sạch, dọn `.md/scratch/eval_runs/` và đạt Exit `0` cho `wiki_health_linter.py`, `compact_session_learnings.py --check`, `verify-patch`.
  * Tại Spoke dùng Git không khóa nhánh mặc định: tạo commit trực tiếp với message chuẩn `docs(knowledge): session retrospective ...`.
  * Tại Hub (`ccba-agent-platform`) hoặc Protected Spoke có `.githooks/pre-push` chặn đẩy thẳng lên `main`/`master` (như `dgx-spark-toolkit`): thực thi trên `git worktree` cô lập tách từ `origin/<default_branch>` với nhánh PR riêng (`docs/session-retrospective-...` hoặc `chore/session-retrospective-...`), đẩy nhánh và mở PR qua `gh pr create --body-file <body_file>` (nếu `gh pr edit`/`merge` gặp lỗi GraphQL `projectCards` thì chuyển sang REST `gh api repos/<owner>/<repo>/issues/<id>/assignees` và `PUT /pulls/<id>/merge`; bỏ `git push origin --delete` nếu repo tự xóa nhánh sau merge). Nếu nhánh gốc cục bộ đang chứa commit chưa đẩy của phiên đồng đẳng, tuyệt đối không chạy `session_cleanup.py --execute` hoặc `git checkout` trên thư mục gốc đang bận.
- **Đăng tải nội dung Markdown phức tạp qua `gh` (`# Tránh bash substitution`):**
  * Cấm truyền chuỗi chứa backticks qua `--body "..."` — bash sẽ cố escape/substitute.
  * **Quy chuẩn an toàn:** Ghi vào file tạm qua `<<'EOF'` (quoted heredoc, vô hiệu hóa `$`/`` ` `` substitution) rồi dùng `-F`:
    ```bash
    cat > .md/scratch/comment_<id>.md <<'EOF'
    ## Nội dung
    ```python
    code block
    ```
    EOF
    gh issue comment <id> -F .md/scratch/comment_<id>.md
    ```
- **Tiêu chí hoàn thành:** Workspace sạch sẽ (`git status --short --branch` chỉ còn `## <default_branch>...origin/<default_branch>`, `0` tệp untracked/dirty, tài nguyên canonical `.agents/teams/` và `.env` nguyên vẹn), toàn bộ CI checks trên PR đạt `SUCCESS` (Exit Code `0`), và commit/PR hoàn tất tuân thủ `simplify_gate` cùng `pre-push`.

### Bước 6: Xuất Báo cáo Tóm tắt (Session Retrospective Summary)
Xuất báo cáo tổng kết ra màn hình chat theo định dạng:
- **Mục tiêu & Kết quả:** Tóm tắt 2-4 dòng kết quả đã hoàn thành.
- **Tri thức & Kỹ năng Tiến hóa:** Bảng liệt kê các Patterns/Anti-patterns/RULEs mới (thuộc 6 Miền Kiến Trúc) và các `SKILL.md` đã được nâng cấp.
- **Trạng thái Kiểm định Quản trị & ADR-0058:** Kết quả chạy bộ 4 Governance Gate và `ccba-harness verify-patch`.
- **Mã Commit & Bypass:** Hash commit cuối cùng của phiên (kèm ghi chú `# APPROVED:` nếu áp dụng).
- **Tiêu chí hoàn thành:** Báo cáo tổng kết hiển thị đầy đủ 4 mục trên trong cửa sổ chat, kèm liên kết Markdown dẫn đến các tệp tri thức vừa cập nhật.

---

## Progressive Disclosure & Reference Index (Level 3)

Khi thực thi các tác vụ chuyên sâu hoặc gặp ma sát công cụ, Agent sử dụng công cụ `view_file` để nạp hướng dẫn chi tiết theo nhu cầu:

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| `references/agent_environment_diagnostics.md` | Hướng dẫn 7 tiêu chí chẩn đoán và tối ưu hóa môi trường làm việc của Agent (Navigation, Guardrails, Context Pressure, Tool Economy) |
| `references/knowledge_mutation_cli.md` | Cú pháp `--upsert-rule`, `--append-entry`, `--rotate-history` cho KB |

---
*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
