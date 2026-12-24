# ccba-notebooklm

Client thống nhất và Deep Service Seam kết nối Google NotebookLM (RAG query, quản lý nguồn với cache SHA-256, artifacts và Mock Client chạy offline).

## Cài đặt

```bash
pip install -e "packages/ccba-notebooklm"
```

## Ví dụ sử dụng

```python
from ccba_notebooklm import get_client, query_rag

client = get_client()
```

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams & hợp đồng (SSOT):** [AGENTS.md](AGENTS.md)
- **Invariants:** Sử dụng flat deep seam API, deduplication qua SHA-256 registry caching và override Notebook ID qua biến môi trường.
- **Tests:** `pytest packages/ccba-notebooklm/tests`
