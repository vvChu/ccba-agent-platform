---
name: ccba-ask
description: Tư vấn định hướng kỹ năng theo trạng thái phiên, điều phối động não và giải thích đơn giản hóa.
disable-model-invocation: true
bundle: _core
scope: universal
posture: seam-exempt
tier: kernel
user-invocable: true
command: /ccba-ask
gpi:
  s: 3.0
  k: 3.0
  a: 1.0
  p: 1.0
triggers:
- ccba-ask
- tư vấn
- định hướng
- luồng công việc
- bản đồ kỹ năng
- ccba-wait-what
- wait-what
- ccba-brainstorm
- brainstorm
metadata:
  author: CCBA
  version: "1.5.0"
---

# Bản Đồ Định Hướng Kỹ Năng & Tư Vấn Trạng Thái Nền Tảng (CCBA Ask v1.5.0)

Kỹ năng này hoạt động như **Copilot Định hướng Trạng thái**, **Huấn luyện viên Động não** và **Bộ Giải thích & Tóm lược** cho hệ sinh thái Hub–Spoke CCBA.

> [!IMPORTANT]
> **Khóa Cứng Chỉ Đọc (`Read-Only Consultation — Mention ≠ Invoke`):**
> Khi `/ccba-ask` nhắc lệnh khác (lệnh host như `plan`, `/grill-me`, `/learn`, `teamwork`, `swarm` hoặc `/ccba-*`), Agent **CHỈ TƯ VẤN — CẤM tự thực thi lệnh bị nhắc và CẤM ghi/sửa tệp hay biến đổi trạng thái**. Ngoại lệ ghi duy nhất: *Session Document* tại Bước 5 Chế độ B sau khi user xác nhận rõ.
>
> **Nguồn tin cậy & Ranh giới Hub–Spoke (`ADR-0066`):** Đối chiếu bản đồ dưới; chỉ đọc [catalog.yaml](../platform-loader/catalog.yaml) cho kỹ năng chuyên ngành ngoài bản đồ hoặc kiểm tra lệnh hợp lệ tại repo hiện tại. Trên Spoke, kiểm tra tồn tại cục bộ trước: lệnh `[Hub]` chỉ chạy tại Hub; lệnh ngoài `_core` (`[_software]`, `[_consulting]`) nếu chưa cài chỉ đọc qua `$CCBA_HUB_PATH` hoặc chạy [`/ccba-update-spoke`](../ccba-update-spoke/SKILL.md).

## 🧭 Phân Tuyến 3 Chế Độ (`3-Mode Intent Dispatch`)

| Chế độ | Tín hiệu kích hoạt | Hành động bắt buộc |
| :--- | :--- | :--- |
| **Chế độ A: Định hướng (`State-Aware Router`)** | Gọi trơn `/ccba-ask`, *"tiếp theo?"*, *"ở đây hay mở phiên mới?"*, so sánh built-in vs `/ccba-*`, *"dùng skill nào?"* | Kiểm tra trạng thái tối thiểu làm đổi câu trả lời (`git status` và nhánh, `tickets.md` hoặc `map.md`, `verify-*`), đối chiếu **Idea $\to$ Ship**, nạp [`references/phase_boundaries.md`](references/phase_boundaries.md) hoặc [`references/builtin_vs_ccba.md`](references/builtin_vs_ccba.md) khi cần, xuất **4 Khối chuẩn**. |
| **Chế độ B: Động não (`Brainstorm Coach`)** | `/ccba-ask brainstorm [chủ đề]`, `-- <topic_id>`, URL YouTube / ghi chú ngoài kèm yêu cầu *brainstorm / party mode* | **Nạp ngay** [`references/brainstorm_templates.md`](references/brainstorm_templates.md), [`references/brainstorm_techniques.md`](references/brainstorm_techniques.md), [`resources/brainstorm_topics.yaml`](resources/brainstorm_topics.yaml). Điều phối YouTube qua `/ccba-youtube-learn` `[_consulting]`, đọc note `.md`/`.txt` tại chỗ, chạy **Hybrid Rhythm 4 nhịp**, **Party Mode**, **Problem-First** hoặc **Reframe**. |
| **Chế độ C: Giải thích (`Clarify & Explain`)** | `/ccba-ask wait-what`, `/ccba-ask khoan đã, chưa hiểu`, `/ccba-ask giải thích skill X`, `/ccba-ask ý nghĩa phiên/PR?` | **Dừng thực thi ngay**, nạp [`references/clarification_patterns.md`](references/clarification_patterns.md). Giải thích skill: **bắt buộc đọc `SKILL.md` đích trước**. Tóm lược phiên/PR: ưu tiên *Waiting Calls + 1 khuyến nghị chính + rủi ro*. |

---

## Luồng Công Việc Chính: Ý Tưởng $\to$ Phát Hành (`Idea → Ship`)

1. **Khơi nguồn, Bản đồ & Phản biện (Ideation & Convergence):**
   - Phát tán ý tưởng 1 phiên / đa góc nhìn: **Chế độ B của `/ccba-ask`** ([`brainstorm_templates.md`](references/brainstorm_templates.md)); nghiên cứu đa nguồn & nuôi wiki dài hạn: [`/ccba-knowledge-loop`](../ccba-knowledge-loop/SKILL.md).
   - Bài toán lớn, mơ hồ trải nhiều sóng/kho: lập bản đồ quyết định bằng [`/ccba-wayfinder`](../ccba-wayfinder/SKILL.md); phỏng vấn xoáy & stress-test lát cắt/UI: `/ccba-grilling` `[_software]`.
2. **Khởi tạo nhánh & Quản lý ranh giới phiên (Branch & Context Hygiene):**
   - Tạo nhánh, khóa nhận việc (`Claim Lock`) và kiểm toán kế hoạch: [`/ccba-new-feature`](../ccba-new-feature/SKILL.md).
   - Đóng gói bàn giao sang phiên/kho/công cụ khác: [`/ccba-handoff`](../ccba-handoff/SKILL.md) (xem cây quyết định tại [`references/phase_boundaries.md`](references/phase_boundaries.md)).
3. **Đặc tả, Tra Seam & Phân rã lát cắt dọc (Spec & Slicing):**
   - Kiểm tra Reuse-First Gate (`ADR-0061`) trước khi viết mới: `ccba-platform find-seam --in <t> --out <t> --json` (dán `index_sha256` vào kế hoạch hoặc time-box `# ccba:quarantine` + issue).
   - Tổng hợp Spec và bẻ ticket độc lập (**Atomic Micro-PR $\le 200$ LOC**): [`/ccba-to-spec`](../ccba-to-spec/SKILL.md).
4. **Triển khai & Ủy quyền Tác nhân (Coding & Delegation):**
   - Thực thi từng ticket trên phiên sạch: [`/ccba-implement`](../ccba-implement/SKILL.md); thực thi song song đa seam: [`/ccba-teamwork`](../ccba-teamwork/SKILL.md).
   - **Chỉ thị nạp bắt buộc về ủy quyền:** Trước mọi lời gọi `invoke_subagent`, `run_workflow`, hoặc [`/ccba-teamwork`](../ccba-teamwork/SKILL.md), Agent **BẮT BUỘC** nạp [`references/delegation_matrix.md`](references/delegation_matrix.md) và tuân thủ nguyên vẹn các khóa an toàn (`ADR-0035`, `type_name="research"`, `workspace="inherit"`, 3 công cụ đọc, `parallel <= 3`, `finish`).
5. **Kiểm định, Đánh giá Chất lượng & Cổng Post-Impl (Review & Verification):**
   - Soát diff 2 trục: `/ccba-code-review` `[_software]`; bảo trì bộ kiểm chứng `verify-*`: [`/ccba-create-verification-skill`](../ccba-create-verification-skill/SKILL.md); cổng tất định: `python -m ccba_harness verify-patch` (`/ccba-eval-gate` `[_software]`).
   - Với thay đổi `ONE_WAY_DOOR`/`pre-live` (`ADR-0067`): bắt buộc chạy `ccba-harness door-triage --require-post-impl-review` + Post-Impl `ccba-peer` (`code_review`/`arch_audit`, `blocking == 0`; `Plan != Post-Impl`).
6. **Mở PR, Phát hành & Đúc kết (Ship & Retro):**
   - Mở PR và làm xanh CI/Review cho repo hiện tại (Hub/nội bộ Spoke) qua [`/ccba-create-pr`](../ccba-create-pr/SKILL.md); chỉ đóng góp ngược Spoke → Hub qua [`/ccba-contribute-to-hub`](../ccba-contribute-to-hub/SKILL.md).
   - Hợp nhất PR, dọn nhánh và chốt walkthrough: [`/ccba-release-feature`](../ccba-release-feature/SKILL.md).
   - Đúc kết bài học vào `session_learnings.md` và vệ sinh phiên: [`/ccba-session-retrospective`](../ccba-session-retrospective/SKILL.md).

## Luồng Bổ Trợ & Vận Hành Hub–Spoke (On-ramps & Upkeep)

* **Đồng bộ Spoke & Vận hành Hub:** Cập nhật Spoke từ Hub qua [`/ccba-update-spoke`](../ccba-update-spoke/SKILL.md); sàng lọc backlog/issue thô qua [`/ccba-issue-to-hub`](../ccba-issue-to-hub/SKILL.md); điều phối kiến trúc/Seam trên Hub qua `/ccba-platform` `[Hub]`; thẩm định đề xuất từ Spoke qua `/ccba-review-proposal` `[Hub]`; so sánh/chuyển hóa kho thượng nguồn qua `/ccba-xia` `[_software]`.
* **Nghiên cứu & Cải tiến Kiến trúc:** Nghiên cứu sâu nguồn gốc/tài liệu qua `/ccba-research` `[_software]`; làm sâu module và tối ưu kiến trúc codebase qua `/ccba-codebase-design` `[_software]`.
* **Kỹ năng chuyên ngành khác** (PCCC, BIM, Pháp lý, TDD, Issue Tree, Văn phòng, Seminar): tra trực tiếp trong [catalog.yaml](../platform-loader/catalog.yaml) khi yêu cầu thuộc đúng chuyên ngành đó.

---

## Quy Trình Tư Vấn & Điều Phối (Process)

1. **Nhận diện Chế độ & Kiểm tra Trạng thái tối thiểu (`State-Check`):**
   - Phân loại vào **Chế độ A / B / C** dưới khóa **Read-Only (`Mention ≠ Invoke`)**.
   - **Chế độ B / C:** nạp ngay tệp L3 tương ứng và thực thi quy trình chuyên biệt.
   - **Chế độ A:** chỉ kiểm tra trạng thái thật làm đổi khuyến nghị (git/nhánh, `tickets.md`/`map.md`, Spoke/Hub); nếu so sánh built-in hoặc lệch luồng, nạp [`references/builtin_vs_ccba.md`](references/builtin_vs_ccba.md).
   - **Tiêu chí hoàn thành:** Phân loại đúng chế độ, giữ nguyên chỉ đọc, chỉ nạp đúng ngữ cảnh cần thiết.

2. **Kết xuất Đầu ra Chuẩn hóa (`Output Contract`):**
   - **Chế độ A (đủ 4 khối):**
     - **(1) Khuyến nghị chính (1 lựa chọn mặc định):** Chốt rõ việc nên làm nhất + lý do 1–2 dòng (kèm *Waiting Calls* & rủi ro nếu giữa phiên dài).
     - **(2) Ranh giới phiên (`Continue` vs `Mở phiên mới`):** Chọn dứt khoát tiếp tục, `/compact`, `/ccba-handoff`, hay phiên mới theo [`references/phase_boundaries.md`](references/phase_boundaries.md).
     - **(3) Khối lệnh/Prompt 1-Click ($\le 1$ khối):** Xuất 1 lệnh/prompt copy-paste sẵn (`Goal + Done Check`).
     - **(4) Mermaid có điều kiện:** Chỉ vẽ khi có rẽ nhánh hoặc $\ge 3$ bước ($\le 6$ nút, $\le 8$ từ/nút; **CẤM** vẽ danh sách trạng thái).
   - **Chế độ B:** hiển thị chủ đề từ [`resources/brainstorm_topics.yaml`](resources/brainstorm_topics.yaml), gợi ý kỹ thuật từ [`references/brainstorm_techniques.md`](references/brainstorm_techniques.md) và đặt đúng **1 câu hỏi mở đầu tiên**.
   - **Chế độ C:** trả lời bằng ngôn ngữ đời thường (sau khi đọc `SKILL.md` đích nếu giải thích skill) và hỏi xác nhận trước khi bước tiếp.
   - **Tiêu chí hoàn thành:** Xuất đủ 4 khối Chế độ A (1 phương án mặc định + 1 lệnh mẫu) hoặc mở đúng vòng đầu Chế độ B/C mà không ghi tệp trái phép.

---

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| `references/phase_boundaries.md` | Cây quyết định ranh giới pha: Continue, `/clear`, `/ccba-handoff`, Subagent, `/compact` |
| `references/builtin_vs_ccba.md` | So sánh Built-in Host vs `/ccba-*`, *Close Calls*, *Symptom $\to$ Fix* và *Prompt Recipes 1-Click* |
| `references/delegation_matrix.md` | Ma trận Định tuyến Ủy quyền 3 Cấp (`invoke_subagent`, `run_workflow`, `/ccba-teamwork`) kèm khóa an toàn bắt buộc |
| `references/clarification_patterns.md` | Mẫu Chế độ C: *Wait-What* đời thường, *Explain Skill* (đọc đích trước) và *Catch-Up Phiên/PR* |
| `references/brainstorm_templates.md` | Quy trình 6 bước Brainstorming (nạp URL YouTube / note ngoài, Hybrid Rhythm 4 nhịp, Party Mode, Pre-Flight Conviction) |
| `references/brainstorm_techniques.md` | Thư viện 15 kỹ thuật động não (gồm SCAMPER, 6 Hats, Reversal, 5 Whys, Problem-First, Reframe) |
| `resources/brainstorm_topics.yaml` | Danh mục chủ đề, từ khóa nhận diện và kỹ năng đi kèm cho phiên Brainstorming |

---
*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*
