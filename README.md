# TechCore Chain ERP — Hệ thống Phân tán & Quản lý Dữ liệu Hợp nhất (CSDLNC)

Hệ thống Full-stack quản lý chuỗi cửa hàng thiết bị vi tính **TechToYou (2 Chi nhánh)** theo kiến trúc **Polyglot Persistence (PostgreSQL 16 phân tán + MongoDB 7 + MinIO S3)**:

## Kiến trúc 6 Container (`docker-compose.yml`)

1. **3 Node PostgreSQL 16 Phân tán (Có cấu trúc 3NF & `JSONB`)**:
   - `pg-hq` (port `55400`): Master Catalog + `PUBLICATION pub_global_catalog` + `postgres_fdw` Declarative List Partitioning + bảng `media_registry` (`USING HASH (sha256)`).
   - `pg-cn1` (`HCM01`, `55401`) và `pg-cn2` (`HN01`, `55402`): 2 shard vật lý độc lập với `SUBSCRIPTION sub_global_catalog`, `CHECK (branch_id = i)` và chế độ tự trị cục bộ **Local Autonomy** khi `pg-hq` ngoại tuyến.
2. **MongoDB 7 (`techcore-mongodb`, port `27017` — Bán cấu trúc & Văn bản linh hoạt)**:
   - Lưu nhật ký lắp ráp/stress test Build PC, lịch sử chẩn đoán RMA, tags kỹ thuật (`unstructured_records`) và metadata ảnh (`media_assets`).
   - Đánh chỉ mục Weighted `$text` (`unstructured_fts_idx`), Compound, Multikey (`tags`), và **Hashed** (`{ sha256: "hashed" }`).
3. **MinIO S3 (`techcore-minio`, API port `9000`, Console port `9001` — Phi cấu trúc nhị phân)**:
   - Lưu ảnh Build PC thực tế, ảnh linh kiện, ảnh lỗi RMA trong bucket `techcore-media`.
   - Áp dụng **SHA-256 Content-Addressable Hashing** (`objects/sha256/<prefix>/<sha256>.<ext>`) + **Reference Counting** để chống lưu trùng nội dung file.
4. **FastAPI Unified Backend (`techcore-backend`, port `8080`) + Web Storefront & Admin ERP**:
   - API hợp nhất: `/api/media/upload`, `/api/media/hash/{sha256}`, `/api/unstructured/record`, `/api/unified/search`, `/api/cluster/status`, `/api/cluster/query-demo`, `/api/bridge/*`.
   - Giao diện Admin ERP bổ sung tab **`Tra cứu Hợp nhất`** (tìm kiếm đồng thời MongoDB `$text` + MinIO `SHA-256` + PostgreSQL `pg_trgm`/3NF) và tab **`Cụm Phân tán DB`**.

## Khởi chạy & Kiểm thử

```bash
# Khởi chạy toàn bộ 6 container (3 PostgreSQL + MongoDB + MinIO + FastAPI Web)
docker compose up -d --build

# Chạy bộ kiểm thử tự động End-to-End (8 kịch bản)
python3 tests/e2e.py

# Chạy demo Slow-Mo phân tán & Local Autonomy
python3 tests/test_distributed_slowmo.py

# Chạy demo Slow-Mo hợp nhất 3 loại dữ liệu & tìm kiếm phi cấu trúc
python3 tests/test_polyglot_demo.py
```
