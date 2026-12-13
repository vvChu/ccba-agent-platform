# Công cụ Ghi Tri thức Tất định (`compact_session_learnings.py`)

Tài liệu tham chiếu này hướng dẫn cập nhật trực tiếp [session_learnings.md](../../../../.md/knowledge/session_learnings.md), [session_learnings_history.md](../../../../.md/knowledge/archive/session_learnings_history.md) và [log.md](../../../../.md/knowledge/log.md) qua [compact_session_learnings.py](../../../../scripts/governance/compact_session_learnings.py) để tránh lỗi lệch chuỗi khi sửa thủ công bằng `edit_file`.

---

## 1. Cập nhật hoặc Chèn Quy tắc (`--upsert-rule`)

Ghi nguyên tử 1 khối `RULE-X.Y` (bao gồm sub-bullets thụt lề nếu có), tự kiểm tra trần UTF-8 exact `10,240` bytes (`--max-size-kb 10.0` mặc định cho upsert), `REQUIRED_INVARIANTS` và `ZeroDeletionGuard` trước khi ghi.

```bash
# Lưu nội dung rule vào file tạm (dòng đầu bắt buộc dạng '- **RULE-X.Y ...')
python scripts/governance/compact_session_learnings.py \
  --upsert-rule RULE-2.5 \
  --domain 2 \
  --text-file .md/scratch/rule_2_5.md
```

- **Quy tắc neo & bảo vệ:**
  - Nếu `RULE-X.Y` đã tồn tại: thay trọn khối bullet của đúng ID đó (neo đuôi để `RULE-1.1` không đụng `RULE-1.10`).
  - Nếu `RULE-X.Y` chưa tồn tại: bắt buộc truyền `--domain <1..6>` (khớp cả `## Miền <N>.` lẫn `## <N>.`), chèn sau bullet cuối cùng của Miền tương ứng (hoặc trước dấu phân cách / heading tiếp theo / cuối tệp).
  - Nếu `RULE-X.Y` nằm trên dòng `[DEPRECATED]` hoặc `[OLD ...]`: từ chối mặc định (trừ khi truyền `--allow-deprecated-upsert`).
  - Nếu vượt trần `10,240` bytes: dừng an toàn (fail-closed) và in rõ số byte dư (`+N bytes`) để nén câu chữ trước khi ghi lại.
  - Tại Spoke: truyền thêm `--profile spoke` hoặc `--profile generic-spoke --file .md/knowledge/session_learnings.md`.

---

## 2. Ghi Nhật ký Lịch sử & Mutation Log (`--append-entry`)

```bash
# Trên Hub: ghi mục hồi cứu mới vào cuối archive/session_learnings_history.md
python scripts/governance/compact_session_learnings.py \
  --append-entry \
  --entry-target history \
  --text-file .md/scratch/history_entry.md

# Trên Spoke: truyền --profile generic-spoke --file để ghi đúng vào thư mục archive cùng cấp với --file
python "$CCBA_HUB_PATH/scripts/governance/compact_session_learnings.py" \
  --profile generic-spoke \
  --file .md/knowledge/session_learnings.md \
  --append-entry \
  --entry-target history \
  --text-file .md/scratch/history_entry.md

# Chèn nhật ký mới vào đầu danh sách sự kiện trong log.md (trước mục YYYY-MM-DD đầu tiên)
python scripts/governance/compact_session_learnings.py \
  --append-entry \
  --entry-target log \
  --text-file .md/scratch/log_entry.md
```

- **Quy tắc neo Archive:** Khi truyền `--file` mà bỏ qua `--archive-dir`, CLI tự suy diễn thư mục `archive` cùng cấp với `target_file.resolve().parent` (tránh ghi nhầm sang Hub nếu quên `--profile`); chỉ truyền `--archive-dir` khi muốn trỏ đích khác. Khi bỏ `--file`, archive giữ nguyên theo thư mục gốc của `--profile`.
- **Điều kiện đầu vào:** Dòng đầu của `--text-file` bắt buộc là heading Markdown `## ...`; nếu heading đã tồn tại trong tệp đích hoặc trong các tệp archive đóng băng (`session_learnings_history_archive_*.md`) thì từ chối ghi trùng.
- Mọi thao tác đọc/ghi giữ nguyên chuẩn kết thúc dòng gốc (LF hoặc CRLF) qua ghi tạm nguyên tử cùng thư mục.

---

## 3. Xoay vòng Lưu trữ Lịch sử (`--rotate-history`)

Khi `archive/session_learnings_history.md` vượt ngưỡng `200.0` KB (mặc định `--rotate-threshold-kb 200.0`), xoay vòng nguyên bản các mục `## ` cũ sang tệp đóng băng `session_learnings_history_archive_*.md` và giữ lại `N` mục mới nhất (mặc định `--keep-recent 20`) trong tệp cửa sổ hiện tại để tránh tràn ngân sách đọc/audit:

```bash
# Kiểm tra trước (không ghi đĩa) trên Hub:
python scripts/governance/compact_session_learnings.py --rotate-history --dry-run

# Thực thi xoay vòng trên Hub (mặc định ngưỡng 200 KB, giữ 20 mục mới nhất):
python scripts/governance/compact_session_learnings.py --rotate-history

# Thực thi xoay vòng trên Spoke:
python "$CCBA_HUB_PATH/scripts/governance/compact_session_learnings.py" \
  --profile generic-spoke \
  --file .md/knowledge/session_learnings.md \
  --rotate-history --dry-run
```

- **Bất biến an toàn (Fail-Closed & Zero-Data-Loss):**
  - Chuyển nguyên vẹn các mục `## ` cũ (nhận diện ngoài code fence) sang `session_learnings_history_archive_<entries_XXX_YYY|YYYY_QN>.md` (tự tránh đụng tên `_p02`..`_p99` nếu đã tồn tại).
  - Cập nhật đúng 1 dòng mục lục `> **Kho lưu trữ đóng băng (Rotated Archives):** ...` ở đầu `session_learnings_history.md` để tra cứu liền mạch và vẫn tương thích với `--append-entry --entry-target history`.
  - Chống trùng heading trên cả tệp hiện tại lẫn toàn bộ các tệp đóng băng trước khi ghi; ghi tệp đóng băng trước, kiểm tra tổng số mục `before == archived + kept`, rồi mới thay nguyên tử `session_learnings_history.md`.
  - Nếu dung lượng đã `<= --rotate-threshold-kb`, lệnh trả về Exit `0` (idempotent no-op).
