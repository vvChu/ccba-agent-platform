# ccba-legal-intel

Deep Module xử lý trí tuệ pháp lý xây dựng Việt Nam: điều phối TVPL crawler, đóng gói chuẩn OKF v2.4, từ điển chuẩn hóa và server `stdio` MCP `ccba-legal-rag`.

## Cài đặt

```bash
pip install -e "packages/ccba-legal-intel"
```

## Ví dụ sử dụng

```python
from ccba_legal import LegalIntelPipeline, LegalRegistryManager

registry = LegalRegistryManager()
```

CLI MCP server:

```bash
ccba-legal mcp
```

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams & hợp đồng (SSOT):** [AGENTS.md](AGENTS.md)
- **Invariants:** Chrome CDP bắt buộc qua `TVPLSessionMutex` + `CookieVault`; Google Drive đi qua factory `ccba_legal.sync.drive_client.get_drive_service`.
- **Tests:** `pytest packages/ccba-legal-intel/tests`
