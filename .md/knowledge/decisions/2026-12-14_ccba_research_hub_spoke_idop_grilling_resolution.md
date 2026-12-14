# Quyết Định `/ccba-grilling` (`Q1`–`Q4`) — Nâng Cấp `ccba-research`, Kiểm Định Tất Định Trên Hub & Phân Định Ranh Giới `verify-idop` / Playwright

> **Ngày chốt:** 2026-12-14  
> **Trạng thái:** `[COMPLETED — PR #1088 @ f13df24f]`  
> **Cổng bàn giao:** Multi-module Plan Audit (`5` tệp nguồn/kỹ năng/quy chuẩn trên Hub, vượt ngưỡng Fast-Path $\le 3$ tệp — `ADR-0067`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - `ccba-platform find-seam --in text --out redacted_text --json` $\rightarrow$ `MATCH` (`maskara_scanner.v1`, `ccba_maskara:MaskaraScanner`)
> - `ccba-platform find-seam --in markdown --out audit_report --json` $\rightarrow$ `NO_MATCH` (`scripts/governance/link_auditor.py` là SSOT của `scripts/validate_docs.py`)
> - `ccba-platform find-seam --in url --out browser --json` $\rightarrow$ `NO_MATCH` (giữ KISS, không mở Public Seam Playwright sớm khi mới có `1` Spoke consumer)

---

## 1. Bối cảnh & Bằng chứng thực đo trên Hub (`[đo thực tế]`)

Bài học rút ra từ đợt chạy Spoke `IDOP-CCBA-WAY` (`PR #319`, `ea187b0`) được đối chiếu trực tiếp với mã nguồn Hub:

- **Dung lượng & lặp dòng trong [ccba-research/SKILL.md](../../../.agents/skills/ccba-research/SKILL.md) (`v1.4.0`):** Đo thực tế ở **`3,834 / 4,000` tokens** (`dmi_ceiling=4000`, chỉ còn **166 tokens** headroom trước ngưỡng `token_economy.py check-ratchet`), đồng thời đang lặp `**Tiêu chí hoàn thành:**` ở `#L151` và `#L159`.
- **Phạm vi thực tế của [wiki_health_linter.py](../../../scripts/governance/wiki_health_linter.py) vs [link_auditor.py](../../../scripts/governance/link_auditor.py):** `WikiHealthLinter.check_broken_knowledge_links` (`#L212-L218`) chỉ quét `5` tệp cố định của lõi LLM-Wiki (`index.md`, `log.md`, `CONTEXT.md`, `session_learnings.md`, `domain_success_criteria_rubrics.md`), không quét thư mục `research_and_studies/`. Trong khi đó `LinkAuditor.validate_markdown_file` (`#L450-L469`) chỉ kiểm `target_path.exists()` mà chưa kiểm tra `git check-ignore` với tệp runtime tồn tại cục bộ. Quét thử trên toàn Hub (`docs/`, `.agents/skills/`, `.md/knowledge/`) cho kết quả **`0` liên kết trỏ tới tệp bị `.gitignore`**.
- **False positive trong `ccba-maskara` ([_rules.py](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py) & [_scanner.py](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py)):** Rule `env-secret` (`_rules.py#L79-L88`) khớp mọi biến chứa `CREDENTIAL` có giá trị $\ge 8$ ký tự (`certificate` = 11 ký tự). `_scanner.py#L150-L192` đã có cơ chế ngoại lệ ngữ nghĩa `is_safe_or_template` (`43` LOC, cần giữ `<= 50` LOC theo `RULE-2.20`), đang kiểm tra `_KNOWN_TOKEN_METRICS`.
- **Ràng buộc biên trên Hub:**
  - [session_learnings.md](../session_learnings.md) đang ở **`10,228 / 10,240` bytes** (còn **12 bytes**), đã có `RULE-3.5` và `RULE-5.12`.
  - [execution_runtime_guardrails.md](../../../docs/rules/execution_runtime_guardrails.md) đang ở **`13,272 / 24,576` bytes**, đã có **§15** (Chrome CDP `:9222`) và **§18.3** (cô lập `tmp_path` cho mọi test ghi đĩa kể cả `dry_run`).
  - [ccba-web-testing/SKILL.md](../../../.agents/skills/ccba-web-testing/SKILL.md) (`v3.1.0`) đang ở **`1,887 / 4,000` tokens**.
  - [verify-ccba-maskara/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md) khóa `covered_sha256` cho `_scanner.py` (`RULE-2.21`).

---

## 2. Bảng Quyết Định Đã Chốt (`Q1`–`Q4`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1** | Nâng cấp **2 cổng kiểm định tất định** trên Hub (`LinkAuditor` + `Maskara`), không sửa `wiki_health_linter.py` | `LinkAuditor` dùng `git check-ignore -z --stdin` theo lô/cache chặn liên kết tới tệp untracked bị `.gitignore` ngay từ workspace bẩn (giữ nguyên tệp đã `git add -f`; fail-open ngoài git repo). `Maskara` dùng bộ lọc **2 yếu tố chặt** (`_is_safe_auth_config_enum`): chỉ miễn trừ khi cả hậu tố key (`_type`, `_mode`, `_method`, `_provider`, `_scheme`, `_flow`, `_strategy`, `_backend`) **VÀ** giá trị thuộc enum phi bí mật tường minh (`certificate`, `managed_identity`, `workload_identity`, `device_code`, `interactive`, `client_secret`, `client_certificate`, `oauth2`, `oidc`, `saml`, `bearer`, `mtls`, `default`, `none`, `anonymous`, `kerberos`, `windows_integrated`, `service_principal`, `federated`) |
| **Q2** | Nâng cấp `ccba-research` (`v1.4.0` $\to$ `v1.5.0`) **nhúng cô đọng trực tiếp trong `SKILL.md`**, xóa dòng lặp `#L159`, giữ `< 4,000` tokens | Không tách thêm file `references/` mới để tránh bị bỏ qua; Pha 2 khóa path thật (`grep_search` trước `view_file`) & đọc phiên bản mới nhất (`vong1`/`vong2`, `v1`/`v2`); Pha 3 cấm Markdown link tới path `.gitignore`, dùng placeholder/enum an toàn cho env var, và đặt exit criteria đo bằng `validate_docs.py` + `maskara scan` |
| **Q3** | **Phân định Hub vs Spoke (KISS, chưa mở Public Seam Playwright mới):** Hub bổ sung quy chuẩn Antigravity Linux Sandbox Proxy + `--cdp-url`/`storageState` vào §15 `execution_runtime_guardrails.md` và dẫn chiếu `3`–`4` dòng trong `ccba-web-testing/SKILL.md` (`v3.1.0` $\to$ `v3.1.1`); không lặp rule `tmp_path` (§18.3) | `verify-idop` (`tier: application`) và `ui_evidence.py` đặc thù IDOP và mới có `1` Spoke consumer; tránh premature abstraction trên Hub |
| **Q4** | Dùng `git check-ignore` mặc định (chỉ chặn untracked ignored); giữ nguyên `session_learnings.md` (`<= 10,240` B); chạy `ccba-peer` `audit_plan` rồi chờ `proceed` | Bảo toàn ngân sách `session_learnings.md` (`10,228` B) và tuân thủ Cổng Bàn Giao đa module `ADR-0067` |

---

## 3. Phạm Vi Triển Khai Trên Hub vs Bàn Giao Sang Spoke `IDOP-CCBA-WAY`

### 3.1. Phạm vi Hub (`ccba-agent-platform` — triển khai trong `git worktree` cô lập sau `proceed`)
1. [scripts/governance/link_auditor.py](../../../scripts/governance/link_auditor.py) + unit tests trong [scripts/tests/test_validate_docs.py](../../../scripts/tests/test_validate_docs.py): phát hiện liên kết nội bộ trỏ vào tệp untracked bị `.gitignore`.
2. [packages/ccba-maskara/src/ccba_maskara/_scanner.py](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py) + [packages/ccba-maskara/tests/test_secret_patterns.py](../../../packages/ccba-maskara/tests/test_secret_patterns.py) + đồng bộ `covered_sha256` ở [verify-ccba-maskara/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md).
3. [ccba-research/SKILL.md](../../../.agents/skills/ccba-research/SKILL.md) (`v1.4.0` $\to$ `v1.5.0`) + [ccba-web-testing/SKILL.md](../../../.agents/skills/ccba-web-testing/SKILL.md) (`v3.1.0` $\to$ `v3.1.1`).
4. [docs/rules/execution_runtime_guardrails.md](../../../docs/rules/execution_runtime_guardrails.md) (§15 Playwright + Linux Sandbox Proxy).
5. Recompilation Gate: `compile_catalog.py` + `compile_skills_docs.py --write` (và kiểm định `validate_skills.py --enforce-gpi`, `token_economy.py check-ratchet`, scoped `pytest`, `verify-patch --preset skill`, `verify-patch --preset ci`, Post-Impl `code_review` + `door-triage --require-post-impl-review`).

### 3.2. Phạm vi PR riêng trên Spoke `IDOP-CCBA-WAY` (Ngoài phạm vi code Hub)
1. Nâng cấp `IDOP-CCBA-WAY/.agents/skills/verify-idop/SKILL.md` (`v1.2.5` $\to$ `v1.2.6`, `tier: application`) dẫn chiếu quy chuẩn sandbox proxy & `--cdp-url`/`storageState`.
2. Cập nhật `IDOP-CCBA-WAY/.agents/skills/verify-idop/harness/ui_evidence.py`: bổ sung pre-flight nhận diện `HTTP_PROXY`/`HTTPS_PROXY` + `SSL_CERT_FILE` khi chạy tới URL ngoài và chuyển chế độ `--cdp-url` / `storageState` thay vì headless Chromium tự động.
3. Rà sửa bộ test gọi hàm ghi checkpoint với `dry_run=False` trên `IDOP-CCBA-WAY` để cô lập hoàn toàn `tmp_path` thay vì ghi vào `resolve_state_dir()` dùng chung (tuân thủ Hub §18.3).

---

## 4. Nhật ký Thẩm định Kế hoạch Ngang Hàng (`ADR-0067`)
- **Pass 1 (`audit_plan`, `ab77a8fe-a046-4797-863a-bea421da3233`, `grok-4.7-build`, `\$0.6214`):** `APPROVE_WITH_CONDITIONS` (`risk_score: 3`, `2` blocking, `2` advisory).
  - `COND-LINK-GITIGNORE` *(blocking)* — **`[ADOPT_AS_IS]`** (`link_auditor.py:375,451,465-468,470-471`): khóa `git -C <project_root> check-ignore -z --stdin` (không `--no-index`), xử lý riêng exit `0` vs `1` vs non-worktree, truyền đường dẫn tuyệt đối từ vựng không giải symlink trong `project_root` (đã tách `#anchor`), giữ ngoại lệ `git add -f` và anchor-only `#...`.
  - `COND-MASKARA-EXACT` *(blocking)* — **`[ADOPT_AS_IS]`** (`_scanner.py:30,150-192,362-364`): chỉ miễn trừ khi giá trị group 1 khớp chính xác tuyệt đối với `_SAFE_AUTH_CONFIG_ENUMS` và `key_stem` tại `:182-183` kết thúc bằng hậu tố phi bí mật; bổ sung `4` negative test khẳng định `rule_id == "env-secret"` (`certificate_EXTRA`, khóa `..._TYPE_SECRET` với `"certificate"`, khóa `MS_AUTH_CREDENTIAL` với `"client_secret"`, và `super_secret_pw_99`).
  - `COND-SHA-SYNC` *(non-blocking)* — **`[ADOPT_AS_IS]`** (`verifier.py:655-690`, `verify-ccba-maskara/SKILL.md:20-36`): chỉ cập nhật `covered_sha256` của `_scanner.py`, giữ nguyên `sync_commit` `646cf2d79b382ba8e33bb2540676c272bfc99435` và hash `_rules.py`.
  - `COND-RESEARCH-HEADROOM` *(non-blocking)* — **`[ADOPT_AS_IS]`** (`ccba-research/SKILL.md:7,57-59,151,159`): giữ `< 4,000` tokens (`check-ratchet` không nâng baseline), xác nhận `vongN`/`vN` cao nhất bằng 1 `grep_search` trong budget 5 lượt rồi `view_file`; agent chính chạy `validate_docs.py` & `maskara scan` trước khi bàn giao.
- **Pass 2 (`signoff_diff`, `08570f40-f71d-4e28-975b-e357dcf4ad2e`, `grok-4.7-build`, `\$0.3303`, `94.27s`):** **`APPROVE_PLAN`** (`risk_score: 2`, `0` blocking, `0` advisory) — đóng toàn bộ `4/4` điều kiện từ Pass 1.
- **Post-Impl `code_review` (`7b7e85ce-c63b-48a0-927a-a544d6832529`, `grok-4.7-build`, `\$0.5311`, `369.42s`):** `APPROVE_WITH_CONDITIONS` (`risk_score: 2`, `0` blocking, `2` advisory) trên nhánh `feat/ccba-research-hub-deterministic-gates` (`438e87c4`, `b07366fe`):
  - `COND-LINK-GIT-ENV` *(non-blocking)* — **`[ADOPT_AS_IS]`** (`link_auditor.py`): lọc `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` trước khi gọi `git -C <root> check-ignore -z --stdin` và bổ sung `test_gitignored_check_ignores_polluted_git_env`.
  - `COND-MASKARA-LINE-ANCHOR` *(non-blocking)* — **`[ADOPT_AS_IS]`** (`verify-ccba-maskara/SKILL.md:52-53`): cập nhật neo dòng `_scanner.py:322-348` (`ask_llm_gateway`) và `_scanner.py:498-509` (`scan_file`).
- **Post-Impl `signoff_diff` (`6a749541` $\to$ `bd06d62c`, `grok-4.7-build`, `\$0.2097` + `\$0.3528`):** **`APPROVE`** (`risk_score: 1`, `0` blocking, `0` advisory); `door-triage --require-post-impl-review --enforce-tradeoff-card` `valid: true`, `8/8` CI PASS, TRIHT `12/12` targets PASS (`root-tests`: `681 passed`), merged vào `main` qua PR `#1088` (`f13df24f`).
