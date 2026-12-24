# LLM API Integration Guide

Toàn bộ truy cập LLM trong hệ sinh thái CCBA đi qua **AI Gateway (LiteLLM `:8090`)** thông qua SDK chuẩn [`ccba-ai`](../../packages/ccba-ai/README.md) — **không ghi cứng bảng model tĩnh tại đây** để tránh lạc hậu khi backend cập nhật danh mục model.

---

## 1. Endpoints & Biến Môi Trường

```env
AI_GATEWAY_URL=http://<AI_GATEWAY_HOST>:8090/v1
AI_GATEWAY_KEY=<YOUR_AI_GATEWAY_KEY>
```

> **Lưu ý định tuyến (`:8045` vs `:8090`):** Chỉ định tuyến Gemini/local aliases qua LiteLLM `:8090`; không ghi cứng IP máy chủ Tailscale hoặc khóa bí mật vào mã nguồn/tài liệu.

---

## 2. Cách Dùng Chuẩn Với `ccba-ai` & `ModelArchetype`

```python
from ccba_ai import ai, ModelArchetype

# 1. Lấy danh sách model thật đang online từ Gateway (SSOT thời gian thực)
available_models = ai.models()
print(f"Online models: {len(available_models)}")

# 2. Định tuyến động theo Archetype thay vì hardcode tên phiên bản model
reply = ai.chat("Tóm tắt yêu cầu kỹ thuật", model=ModelArchetype.REASONING)
print(reply)
```

---

## 3. Ranh Giới & Chuỗi Chuyển Vùng Dự Phòng

- Xem chi tiết **5 tầng failover** (Tier 1 Spark `:8090` → Tier 2 Cloud Direct → Tier 3 Dual-CLI → Tier 4 Local Ollama opt-in → Tier 5 Deterministic Mock) tại [`packages/ccba-ai/README.md`](../../packages/ccba-ai/README.md).
- Danh sách Public Deep Seams & hợp đồng timeout (`>= 30.0s`) xem tại [`packages/ccba-ai/AGENTS.md`](../../packages/ccba-ai/AGENTS.md).
- Với mô hình có reasoning budget chung (`maxOutputTokens`), không đặt `max_tokens` quá thấp và tránh giá trị thinking mức tối thiểu không tương thích.

---

## 4. Kiểm Tra Nhanh Từ Terminal

```bash
python -c "from ccba_ai import ai; print(len(ai.models()), 'models online')"
```
