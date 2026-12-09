# TechCore Chain ERP — Hệ thống Phân tán & Quản lý Dữ liệu Hợp nhất (CSDLNC)

Hệ thống Full-stack quản lý chuỗi cửa hàng thiết bị vi tính **TechToYou (5 Chi nhánh)** theo kiến trúc **Polyglot Persistence (PostgreSQL 16 phân tán + MongoDB 7 + MinIO S3)**:

## Kiến trúc 9 Container (`docker-compose.yml`)

1. **6 Node PostgreSQL 16 Phân tán (Có cấu trúc 3NF & `JSONB`)**:
   - `pg-hq` (port `55400`): Master Catalog + `PUBLICATION pub_global_catalog` + `postgres_fdw` Declarative List Partitioning + bảng `media_registry` (`USING HASH (sha256)`).
   - `pg-cn1` (`HCM01`, `55401`), `pg-cn2` (`HCM02`, `55402`), `pg-cn3` (`HN01`, `55403`), `pg-cn4` (`HN02`, `55404`), `pg-cn5` (`DN01`, `55405`): 5 shard vật lý độc lập với `SUBSCRIPTION sub_global_catalog` và `CHECK (branch_id = i)`.
2. **MongoDB 7 (`techcore-mongodb`, port `27017` — Bán cấu trúc & Văn bản linh hoạt)**:
   - Lưu nhật ký lắp ráp/stress test Build PC, lịch sử chẩn đoán RMA, tags kỹ thuật (`unstructured_records`) và metadata ảnh (`media_assets`).
   - Đánh chỉ mục Weighted `$text` (`unstructured_fts_idx`), Compound, Multikey (`tags`), và **Hashed** (`{ sha256: "hashed" }`).
3. **MinIO S3 (`techcore-minio`, API port `9000`, Console port `9001` — Phi cấu trúc nhị phân)**:
   - Lưu ảnh Build PC thực tế, ảnh linh kiện, ảnh lỗi RMA trong bucket `techcore-media`.
   - Áp dụng **SHA-256 Content-Addressable Hashing** (`objects/sha256/<prefix>/<sha256>.<ext>`) + **Reference Counting** để chống lưu trùng nội dung file.
4. **FastAPI Unified Backend (`techcore-backend`, port `8080`) + Web Storefront & Admin ERP**:
   - API hợp nhất: `/api/media/upload`, `/api/media/hash/{sha256}`, `/api/unstructured/record`, `/api/unified/search`, `/api/cluster/status`, `/api/cluster/query-demo`, `/api/bridge/*`.
   - Giao diện Admin ERP bổ sung tab **`Tra cứu Hợp nhất`** (tìm kiếm đồng thời MongoDB `$text` + MinIO `SHA-256` + PostgreSQL `pg_trgm`/3NF) và tab **`Cụm Phân tán DB`**.

## Cấu trúc Dự án

- `frontend/storefront/`: Cổng bán hàng khách hàng (`shop.html`, `product.html`, `build-pc.html`, `cart.html`, `account.html`, `shop.js`, `store-data.js`, `shop.css`)
- `frontend/admin/`: Cổng quản trị CSDL & ERP cho nhân viên/quản lý (`index.html`, `app.js`)
- `frontend/shared/` & `frontend/assets/`: CSS dùng chung (`styles.css`) và hình ảnh sản phẩm/banner
- `backend/`: FastAPI Unified API, cluster bootstrap, dịch vụ PostgreSQL 16 + MongoDB 7 + S3
- `database/`: Scripts SQL lược đồ và dữ liệu mẫu
- `scripts/`: Script bật/tắt hệ thống cục bộ trên Windows (`start_local_stack.ps1`, `stop_local_stack.ps1`)
- `tests/`: Bộ kiểm thử tự động E2E (`e2e.py`)
- `docs/`: Báo cáo, slide thuyết trình và tài liệu hướng dẫn (`TAI_LIEU_KIEN_TRUC_VA_HUONG_DAN_CHAY.md`)

## Khởi chạy & Kiểm thử

```bash
# Cách 1: Docker Compose (9 containers: 6 PostgreSQL + MongoDB + MinIO + FastAPI Web)
docker compose up -d --build

# Cách 2: Windows Native (không cần Docker)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_local_stack.ps1

# Chạy bộ kiểm thử tự động End-to-End (8 kịch bản)
python3 tests/e2e.py
```
