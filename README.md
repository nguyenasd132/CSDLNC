# TechCore Chain ERP — Hệ thống Phân tán & Quản lý Dữ liệu Hợp nhất (CSDLNC)

Hệ thống Full-stack quản lý chuỗi cửa hàng thiết bị vi tính **TechToYou (5 Chi nhánh)** theo kiến trúc **Polyglot Persistence (PostgreSQL 16 phân tán + MongoDB 7 + MinIO S3)**, tách biệt hoàn toàn **Trang bán hàng công khai (`:8080`)** và **Cổng quản trị nội bộ RBAC (`127.0.0.1:8081`)**.

## Kiến trúc 10 Container (`docker-compose.yml`)

1. **6 Node PostgreSQL 16 Phân tán (Có cấu trúc 3NF & `JSONB`)**:
   - `pg-hq` (port `55400`): Master Catalog + `PUBLICATION pub_global_catalog` + `postgres_fdw` Declarative List Partitioning + bảng `media_registry` (`USING HASH (sha256)`) + tài khoản nhân sự/RBAC (`staff_accounts`).
   - `pg-cn1` (`HCM01`, `55401`), `pg-cn2` (`HCM02`, `55402`), `pg-cn3` (`HN01`, `55403`), `pg-cn4` (`HN02`, `55404`), `pg-cn5` (`DN01`, `55405`): 5 shard vật lý độc lập theo miền Nam/Bắc/Trung với `SUBSCRIPTION sub_global_catalog` và `CHECK (branch_id = i)`.
2. **MongoDB 7 (`techcore-mongodb`, port `27017` — Bán cấu trúc & Văn bản linh hoạt)**:
   - Lưu thông số kỹ thuật động, nhật ký Build PC, chẩn đoán RMA (`unstructured_records`) với Weighted `$text` Index và metadata tệp (`media_assets`).
3. **MinIO S3 (`techcore-minio`, API `9000`, Console `9001` — Phi cấu trúc nhị phân)**:
   - Lưu ảnh sản phẩm/Build PC và tài liệu kỹ thuật/phiếu bảo hành trong bucket `techcore-media` theo cơ chế **SHA-256 Content-Addressable Hashing** & **Reference Counting**.
4. **Tách biệt 2 Service FastAPI (`storefront` & `admin`)**:
   - **Storefront công khai (`techcore-backend`, `http://localhost:8080/shop.html`)** (`TECHCORE_APP_MODE=storefront`): chỉ phục vụ các trang mua sắm & API `/api/storefront/*`, `/api/customer/*`; tắt `/docs`, `/openapi.json` và trả `404` cho mọi đường dẫn quản trị (`/index.html`, `/app.js`, `/api/staff/*`, `/api/cluster/*`).
   - **Admin ERP nội bộ (`techcore-admin`, `http://127.0.0.1:8081/index.html`)** (`TECHCORE_APP_MODE=admin`): bind loopback nội bộ, bảo vệ 2 lớp bởi `RBACMiddleware` (`401`/`403`) và Frontend Route & UI Guard cho 3 vai trò.

## Tài khoản RBAC mẫu (Cổng Admin `:8081`)

| Vai trò | Email | Mật khẩu | Phạm vi | Tab mặc định |
| :--- | :--- | :--- | :--- | :--- |
| `admin` | `admin@techtoyou.vn` | `Admin@123` | Toàn hệ thống (5 CN) | `overview` |
| `nhan_vien` | `nhanvien@techtoyou.vn` | `NhanVien@123` | Miền Bắc (`HN01`, `HN02`) | `orders` |
| `ky_thuat_vien` | `kythuat@techtoyou.vn` | `KyThuat@123` | Miền Nam (`HCM01`) | `inventory` |

## Khởi chạy & Kiểm thử

```bash
# Khởi chạy toàn bộ 10 container
docker compose up -d --build

# Kiểm thử RBAC Backend & tách cổng 404
python3 tests/test_rbac.py
```

Xem báo cáo kiểm thử Slow-Mo Playwright, 5 video minh chứng (`1280x720`) và benchmark hiệu năng thực tế tại [slowmo-test/index.html](slowmo-test/index.html) (chi tiết trong [slowmo-test/README.md](slowmo-test/README.md)).
