# TechCore Chain ERP — Hệ thống Phân tán Dữ liệu & Thương mại Điện tử (CSDLNC)

Hệ thống Full-stack quản lý chuỗi cửa hàng thiết bị vi tính **TechToYou (5 Chi nhánh)** sử dụng cụm **6 node PostgreSQL 16 phân tán** (Docker Compose), **FastAPI Backend**, và giao diện **Storefront + Admin ERP**.

## Kiến trúc Phân tán Dữ liệu (PostgreSQL 16 + JSONB)

1. **6 Node PostgreSQL 16 độc lập (`docker-compose.yml`)**:
   - `pg-hq` (port `55400`): Master Catalog + Coordinator điều phối **`postgres_fdw`** & **Declarative List Partitioning**.
   - `pg-cn1` (`HCM01`, port `55401`), `pg-cn2` (`HCM02`, port `55402`), `pg-cn3` (`HN01`, port `55403`), `pg-cn4` (`HN02`, port `55404`), `pg-cn5` (`DN01`, port `55405`): 5 node dữ liệu vật lý cho 5 chi nhánh.
2. **Nhân bản toàn phần (Logical Replication)**:
   - `pg-hq` mở `PUBLICATION pub_global_catalog` cho `branches`, `suppliers`, `customers`, `products` (kèm `JSONB specifications` & `GIN Index`), `rbac_perms`.
   - 5 node chi nhánh đăng ký `SUBSCRIPTION sub_global_catalog` tự động nhận cập nhật danh mục sản phẩm/giá/khách hàng theo thời gian thực.
3. **Phân mảnh ngang & `postgres_fdw` Partition Pruning**:
   - Các bảng giao dịch & kho (`orders`, `order_items`, `branch_inventory`, `serials`, `warranties`, `staff`, `purchase_orders`) lưu phân mảnh vật lý tại từng node `pg-cn1`…`pg-cn5` với ràng buộc `CHECK (branch_id = i)`.
   - Trên `pg-hq`, các bảng cha `PARTITION BY LIST (branch_id)` liên kết trực tiếp qua **Foreign Table (`postgres_fdw`)** — truy vấn lọc `branch_id` tự động kích hoạt **Partition Pruning**.

## Cấu trúc thư mục

- `docker-compose.yml`, `Dockerfile`, `requirements.txt`: Hạ tầng 6 node PostgreSQL 16 + FastAPI Backend.
- `backend/`:
  - `backend/config.py`: Định tuyến 5 chi nhánh (`HCM01`…`DN01`) ↔ 5 shard PostgreSQL.
  - `backend/bootstrap.py`: Khởi tạo schema, `PUBLICATION`/`SUBSCRIPTION` Logical Replication, `postgres_fdw` và dữ liệu mẫu 33 SKU.
  - `backend/service.py` & `backend/main.py`: API đồng bộ trạng thái đa node (`/api/bridge/state`, `/api/bridge/sync`), giám sát cụm (`/api/cluster/status`), và kiểm chứng `EXPLAIN` trực tiếp (`/api/cluster/query-demo`).
- `shop.html`, `product.html`, `build-pc.html`, `cart.html`, `store-data.js`, `shop.js`: Trang bán hàng trực tuyến đồng bộ thời gian thực với cụm PostgreSQL.
- `index.html`, `app.js`, `styles.css`: Bảng điều khiển Admin ERP & tab **Cụm Phân tán DB (6 Nodes)**.
- `database/`, `database_setup.sql`, `seed_data_and_queries.sql`: Lược đồ SQL tham chiếu & kịch bản kiểm chứng hiệu năng.
- `tests/e2e.py`: Bộ kiểm thử tự động Playwright E2E (7 kịch bản, bao gồm kiểm chứng cụm 6 node PostgreSQL).

## Cách khởi chạy hệ thống Full-stack

### Chạy toàn bộ bằng Docker Compose (PostgreSQL 6 nodes + Backend Web)
```bash
docker compose up -d --build
```
Sau khi khởi động xong:
- **Trang bán hàng (Storefront)**: `http://localhost:8080/shop.html`
- **Trang quản trị ERP & Cụm Phân tán DB**: `http://localhost:8080/index.html`

### Chạy kiểm thử tự động End-to-End
```bash
docker compose up -d pg-hq pg-cn1 pg-cn2 pg-cn3 pg-cn4 pg-cn5
python3 tests/e2e.py
```
