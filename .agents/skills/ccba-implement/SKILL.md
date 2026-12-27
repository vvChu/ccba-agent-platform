---
name: ccba-implement
description: Implement a piece of work based on a spec or set of tickets.
tier: orchestrator
is-orchestrated: true
user-invocable: true
command: /ccba-implement
disable-model-invocation: true
bundle: _core
scope: universal
posture: seam-exempt
seam_ids:
  - harness_verify.v1
metadata:
  version: "1.2.5"
  author: "CCBA Hub"
triggers:
- ccba-implement
- ccba-implement spec
- ccba-implement ticket
- ccba-discard-feature
- discard-feature
- ccba-prototype
- prototype
---

# Quy Trình Hiện Thực Hóa Tính Năng & Mã Nguồn (/ccba-implement)

Quy trình chuẩn hóa triển khai mã nguồn dựa trên đặc tả kỹ thuật (spec) hoặc danh sách công việc (tickets), kết hợp phương pháp Test-Driven Development (TDD) và kiểm soát nghiêm ngặt ngân sách ngữ cảnh (Context Budget).

---

## Quản trị ngân sách ngữ cảnh & Bậc thang leo thang (Context Budget & Escalation)
1. **Chỉ chạy Scoped Tests:** Luôn chạy pytest trên từng tệp kiểm thử riêng lẻ (`python scripts/safe_pytest.py -f tests/test_specific.py` tại Hub, hoặc `scripts/_guardrails/safe_pytest.py -f ...` tại Spoke), không chạy toàn bộ thư mục trong chu kỳ phát triển.
2. **Hạn mức chu kỳ (Loop Budget):** Tối đa 5 chu kỳ chỉnh sửa $\rightarrow$ kiểm thử cho mỗi seam.
   - **Leo thang sớm (Chu kỳ 3):** Nếu test vẫn thất bại sau 3 lần do lỗi logic sâu, hãy dừng đoán mò và tổng hợp **Deep Problem Brief**.
   - **Dừng cứng (Chu kỳ 5):** Dừng ngay lập tức, commit WIP và kích hoạt **Boost Escalation Gate** (`/boost [brief]`).
3. **Bộ kiểm thử toàn diện:** Chỉ chạy toàn bộ test suite một lần duy nhất tại bước kết thúc công việc.

---

## Các bước thực hiện

### Bước 1: Phân tích đặc tả và thiết kế Deep Seams (Spec Breakdown)
1. Đọc kỹ đặc tả hoặc danh sách ticket do người dùng cung cấp. Nếu người dùng truyền mã tham chiếu ticket/issue, bắt buộc truy xuất ticket từ Issue Tracker và nêu rõ tiêu đề ticket trước khi bắt đầu; nếu tham chiếu mơ hồ thì hỏi lại người dùng ngay (`v1.3.2 #1196`). Khi đọc ticket/biên bản trong `.md/wayfinder/<slug>/tickets/` hoặc `.md/peer_exchange/`, luôn liệt kê thư mục/`find` trước khi `read_file` tên tệp cụ thể (`TICK-*.md`, `prompt_*.md`). Khi triển khai toàn bộ một Spec gồm đồ thị nhiều tickets phụ thuộc nhau (Task Graph), đọc và áp dụng quy trình tại [`references/implement-spec.md`](references/implement-spec.md).
2. Kiểm tra `.agents/skills/platform-loader/catalog.yaml` để áp dụng nguyên tắc Reuse-First, tránh viết lại các tiện ích đã tồn tại.
3. Xác định các Deep Seams cần sửa đổi hoặc tạo mới, vạch rõ phạm vi thay đổi (blast radius). Trước khi mở rộng module hiện có, bắt buộc đọc `packages/<pkg>/AGENTS.md` (nếu có) và kiểm tra mọi trần LOC riêng cấp module/test (ngoài trần 800 LOC toàn repo) để chủ động tách leaf module ngay từ đầu.
- **Tiêu chí hoàn thành:** Bản tóm tắt yêu cầu, danh sách module bị tác động và các interfaces cần tuân thủ được xác lập rõ ràng.

### Bước 2: Thiết lập kiểm thử dẫn dắt (TDD Seam Definition)
1. Tạo hoặc cập nhật tệp kiểm thử chuyên biệt phản ánh đúng các tiêu chí nghiệm thu của spec.
2. Viết các ca kiểm thử cho cả trường hợp bình thường (happy path) và các điều kiện biên (edge cases).
3. Khi bổ sung middleware hoặc rate limiter chia sẻ trạng thái cấp module (như HTTP `429` bucket theo IP mặc định `"testclient"` của `TestClient`), bắt buộc đăng ký fixture `autouse=True` trong `conftest.py` xóa sạch `_buckets` giữa các test để ngăn rò rỉ trạng thái chéo.
   - Khi Spoke tạo mới `tests/conftest.py`, bắt buộc kiểm tra `extend-exclude` trong `.ruff.toml` dùng đường dẫn neo gốc `"./conftest.py"` thay vì `"conftest.py"` để không âm thầm loại trừ `tests/conftest.py` khỏi `ruff check` / `ruff format` trong `verify-patch`.
   - Khi viết test kiểm thử phân tích DSN (`DATABASE_URL`), dựng URL động qua `urllib.parse.urlunparse()` thay vì nhúng chuỗi DSN tĩnh (scheme `postgresql`) để tránh cảnh báo giả từ `ccba-maskara` pre-commit hook.
4. Chạy kiểm thử ban đầu để xác nhận test thất bại đúng lý do mong đợi (Red phase).
- **Tiêu chí hoàn thành:** Scoped unit test được viết hoàn tất và ghi nhận trạng thái Red ban đầu.

### Bước 3: Triển khai mã nguồn tối thiểu (KISS Implementation)
1. Hiện thực hóa mã nguồn trong các file liên quan để làm các test case chuyển sang trạng thái Green.
2. Tuân thủ chuẩn mực mã nguồn: Type hints đầy đủ, docstrings phong cách Google, hàm không vượt quá 50 dòng.
3. Không tự ý thêm abstraction hoặc lớp trung gian nếu bài toán giải quyết được bằng 10-15 dòng code.
4. Đối với các hàm chuẩn hóa định danh hoặc khóa tra cứu có thể được gọi lặp (Dual-Read / re-entry), bắt buộc kiểm thử tính lũy đẳng `f(f(x)) == f(x)` trên cả dữ liệu thô lẫn dữ liệu đã chuẩn hóa.
- **Tiêu chí hoàn thành:** Toàn bộ scoped unit test (gồm kiểm chứng lũy đẳng `f(f(x)) == f(x)` nếu có bộ chuẩn hóa định danh) chuyển sang trạng thái Green với mã nguồn đơn giản, mạch lạc.

### Bước 4: Kiểm tra tĩnh và kiểm thử hồi quy (Deterministic Gate & Regression)
1. Kích hoạt cổng kiểm định máy tính một chạm:
   ```bash
   python -m ccba_harness verify-patch --preset code --target <package_or_dir>
   ```
   *Lệnh này tự động thực thi chuỗi: `ruff check`, `mypy --follow-imports=silent`, và `pytest -q`. Trên Spoke chỉ có `.flake8` dọc ancestor (không có `pyproject.toml`/`.ruff.toml`), `--preset code` tự chuyển sang `flake8 --config=...` + `pytest`; nếu cần biến môi trường hoặc lệnh riêng, truyền qua `--cmd "env ..."` (ví dụ: `--cmd "env PYTHONPATH=services/rag-service pytest ..."`). Lưu ý: `verify-patch` phân tách `--cmd` bằng `shlex.split` (`shell=False`), nên mọi biến môi trường nội tuyến bắt buộc đi sau tiền tố `env`. Với Spoke có `tests/conftest.py`, xác minh cổng lint bao phủ tệp này qua `ruff check --show-files --force-exclude tests/conftest.py` (đảm bảo `.ruff.toml` neo `"./conftest.py"`).*
2. Chạy kiểm thử hồi quy cho các module lân cận nếu có ảnh hưởng liên vùng. Lưu ý: khi thao tác trên `git worktree` mới tách (chưa có thư mục untracked `node_modules`), các lệnh kiểm thử/build frontend (`npm test`, `npm run build`, `esbuild`) bắt buộc chạy từ workspace gốc đã cài dependencies hoặc sau khi chạy `npm ci`.
3. Nếu phát hiện lỗi (Exit Code $\ne 0$), kích hoạt vòng lặp Fix Loop để giải quyết triệt để lỗi kiểu và linter.
- **Tiêu chí hoàn thành:** Lệnh `python -m ccba_harness verify-patch --preset code --target <package_or_dir>` và các cổng kiểm thử frontend/regression liên quan đều trả về **Exit Code 0** (Overall Status: PASS, `0` lỗi `ENOENT node_modules` trên worktree, `0` lỗi rò rỉ HTTP `429` qua `TestClient`). Theo quy tắc Khóa Cứng (HUB-ADR-0058): Cấm tuyệt đối Agent tuyên bố hoàn thành hoặc chuyển sang Bước 5 nếu có bất kỳ lệnh nào fail.

### Bước 5: Kiểm toán kiến trúc và đóng gói (Architecture Audit & Handover)
1. Kiểm tra xem có thay đổi cấu trúc monorepo hay không (thêm/xóa/đổi tên thư mục, packages, scripts).
2. Nếu có thay đổi cấu trúc tại Hub, chạy `python scripts/update_arch_stats.py` để cập nhật số liệu kiến trúc tự động.
3. Chạy lệnh `/ccba-code-review` để thực hiện phản biện đa chiều trước khi commit; với PR đơn lẻ `ONE_WAY_DOOR` trên Spoke `PRIVATE` hoặc cuối sóng trước `--apply` / rollout live, bắt buộc chạy thêm Trục 3 Post-Impl `code_review` (`resume_session_id: "new"`) và kiểm chứng cục bộ qua `ccba-harness door-triage <changed_files...> --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref <wave_base>` (bắt buộc truyền tường minh danh sách tệp từ `git diff --name-only <wave_base>..HEAD` — bỏ trống sẽ rơi về `touched_modules=[]` và miễn trừ nhầm `PAVED_ROAD`).
4. Tạo git commit theo chuẩn Conventional Commits cục bộ; với mọi commit `fix:` vá lỗi từ PR tiền nhiệm, bắt buộc gắn trailer `Escaped-From-PR: #<id>` và `Prior-Reviewed-By: <grok|coderabbit|copilot|grok+coderabbit|none>`.
- **Tiêu chí hoàn thành:** Báo cáo kiểm toán kiến trúc cập nhật đầy đủ, cổng Post-Impl hợp lệ (nếu chạm `ONE_WAY_DOOR` / `pre-live`), mã nguồn được commit tại local và sẵn sàng bàn giao.

## Progressive Disclosure & Reference Index (Level 3)

Khi thực thi các tác vụ chuyên sâu, Agent sử dụng công cụ `view_file` để nạp hướng dẫn chi tiết theo nhu cầu:

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| `references/implement-spec.md` | Quy trình điều phối Task Graph Frontier trên nhánh tích hợp với First-Unit Canary & Single-Writer Protocol |
| `references/discard_feature_sop.md` | Quy trình chuẩn thao tác Git hủy bỏ tính năng an toàn |
| `references/prototyping_patterns.md` | Mẫu hình tạo spike / prototype nhanh để kiểm chứng giải pháp kỹ thuật |
| `references/prototype_logic.md` | Hướng dẫn tạo prototype logic dòng lệnh và thuật toán kiểm chứng nhanh |
| `references/prototype_ui.md` | Hướng dẫn tạo prototype giao diện người dùng tương tác trực quan |
| `references/append_only_logger_pattern.md` | Mẫu ghi log thread-safe append-only (`threading.Lock`), JSON self-healing và tương thích PowerShell |
| `references/file_stability_guard_pattern.md` | Mẫu `is_file_stable()` chống Cloud Sync Race Condition cho `watchdog` / OneDrive / Google Drive / SharePoint |

## Kỷ Luật Rà Soát Hai Vòng (Double-Pass Adversarial Review)
* **Vòng 1 (Code-First Research):** Luôn đọc implementation thực tế và kiểm tra data flow end-to-end trước khi sửa đổi. Không suy đoán hành vi từ tên hàm hay docstring.
* **Vòng 2 (Self-Adversarial Review):** Tự đặt câu hỏi: *Đề xuất này có thể SAI ở đâu?* Kiểm chứng tối thiểu 3 giả định cốt lõi bằng dữ liệu và kiểm thử thực tế trước khi bàn giao.
* **Bảo tồn Invariants:** Không bao giờ xóa hoặc nới lỏng (weaken) các bài test hiện có để làm cho bài test vượt qua.
