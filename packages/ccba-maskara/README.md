# ccba-maskara

Deep Module quét bí mật (API keys, credentials, private keys) và che giấu PII Việt Nam (email, SĐT, CCCD/CMND, private IP) cho CCBA Agent Platform.

## Cài đặt

```bash
pip install -e "packages/ccba-maskara"
```

## Ví dụ sử dụng

```python
from ccba_maskara import (
    detect_secrets_in_text,
    redact_secrets_and_pii,
    redact_secrets_in_text,
)

findings = detect_secrets_in_text("api_key = ...")
clean_text = redact_secrets_in_text("api_key = ...")
sanitized = redact_secrets_and_pii("Email: user@example.com, SĐT: 0912345678")
```

## Hardening (Wave 3)

- Xử lý an toàn byte offsets (UTF-8 `surrogateescape`), hợp nhất các vùng khớp chồng lấn (*covering-span union*).
- Bảo vệ backup/log với quyền chặt (`0700`/`0600`), từ chối symlink `backup_dir` và `fchmod` nguyên tử.

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams & hợp đồng (SSOT):** [AGENTS.md](AGENTS.md)
- **Tests:** `pytest packages/ccba-maskara/tests`
