# TÀI LIỆU KIẾN TRÚC HỆ THỐNG & HƯỚNG DẪN VẬN HÀNH
## TechCore Chain ERP — Hệ thống Chuỗi Cửa hàng Thiết bị Vi tính TechToYou (5 Chi nhánh)

Tài liệu này mô tả đầy đủ kiến trúc kỹ thuật của đồ án **Cơ sở dữ liệu Nâng cao (CSDLNC)** theo mô hình **Polyglot Persistence (Đa cơ sở dữ liệu hợp nhất)**, bao gồm: **Frontend (2 cổng tách biệt)**, **Backend (FastAPI Unified API)**, **Quản lý Cơ sở dữ liệu (PostgreSQL 16 Phân tán + MongoDB 7 + Object Storage S3)**, **toàn bộ công nghệ sử dụng** và **hướng dẫn chạy chương trình**.

---

## MỤC LỤC
1. [Tổng quan Kiến trúc & Công nghệ Sử dụng](#1-tổng-quan-kiến-trúc--công-nghệ-sử-dụng)
2. [Cấu trúc Thư mục & Mã nguồn](#2-cấu-trúc-thư-mục--mã-nguồn)
3. [Phần 1: Frontend (Tách biệt 2 Cổng Web Độc lập)](#3-phần-1-frontend-tách-biệt-2-cổng-web-độc-lập)
4. [Phần 2: Backend (FastAPI Unified API)](#4-phần-2-backend-fastapi-unified-api)
5. [Phần 3: Quản lý Cơ sở dữ liệu (Polyglot Persistence)](#5-phần-3-quản-lý-cơ-sở-dữ-liệu-polyglot-persistence)
6. [Phần 4: Hướng dẫn Cài đặt & Chạy Chương trình](#6-phần-4-hướng-dẫn-cài-đặt--chạy-chương-trình)

---

## 1. Tổng quan Kiến trúc & Công nghệ Sử dụng

### 1.1. Sơ đồ Kiến trúc Tổng thể

Hệ thống gồm **2 ứng dụng Frontend tách biệt hoàn toàn** (không dùng chung phần hiển thị hay liên kết chéo), giao tiếp qua một lớp **FastAPI Unified Backend (`:8080`)** để điều phối đồng thời **3 hệ lưu trữ dữ liệu** (tổng cộng **9 dịch vụ**):

```mermaid
flowchart TD
    subgraph FE1["CỔNG 1: WEB BÁN HÀNG KHÁCH HÀNG (Độc lập)"]
        SHOP["shop.html · product.html · build-pc.html · cart.html · account.html"]
    end

    subgraph FE2["CỔNG 2: WEB QUẢN LÝ CSDL - NHÂN VIÊN & QUẢN LÝ (Độc lập)"]
        ERP["index.html + app.js (Bắt buộc Đăng nhập, RBAC 10 Phân hệ)"]
    end

    API["FastAPI Unified Backend (:8080)<br/>backend/main.py · service.py · unstructured.py"]

    SHOP --> API
    ERP --> API

    subgraph PG["CỤM 6 NODE POSTGRESQL 16 PHÂN TÁN (Dữ liệu Có cấu trúc 3NF & JSONB)"]
        HQ["pg-hq (:55400)<br/>Master Catalog + Publication + postgres_fdw + media_registry"]
        CN1["pg-cn1 HCM01 (:55401)"]
        CN2["pg-cn2 HCM02 (:55402)"]
        CN3["pg-cn3 HN01 (:55403)"]
        CN4["pg-cn4 HN02 (:55404)"]
        CN5["pg-cn5 DN01 (:55405)"]
        HQ -->|"Logical Replication & postgres_fdw"| CN1
        HQ -->|"Logical Replication & postgres_fdw"| CN2
        HQ -->|"Logical Replication & postgres_fdw"| CN3
        HQ -->|"Logical Replication & postgres_fdw"| CN4
        HQ -->|"Logical Replication & postgres_fdw"| CN5
    end

    MONGO["MongoDB 7 (:27017 · techcore_docs)<br/>unstructured_records + media_assets<br/>Weighted $text FTS · Multikey · Hashed"]
    S3["S3 Object Storage (:9000 API / :9001 Console)<br/>MinIO (Docker) / RustFS (Windows Native)<br/>Bucket: techcore-media (SHA-256 + Ref Counting)"]

    API --> HQ
    API --> CN1
    API --> CN3
    API --> MONGO
    API --> S3
```

### 1.2. Bảng Tổng hợp Toàn bộ Công nghệ Đã Sử dụng

| Tầng hệ thống | Công nghệ / Thư viện | Phiên bản / Cấu hình | Vai trò & Ý nghĩa trong đồ án |
|---|---|---|---|
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (ES6+) | `styles.css`, `shop.css`, `store-data.js`, `shop.js`, `app.js` | Giao diện nhẹ, tốc độ tải tức thời, không phụ thuộc build tool; hỗ trợ Responsive & Sáng/Tối. |
| **Giao diện & Icon** | Google Fonts (`Afacad Flux`, `Instrument Sans`, `Source Code Pro`) & Material Symbols Outlined | CDN | Đồng bộ nhận diện thương hiệu TechToYou và hiển thị dữ liệu dạng bảng/mã SKU rõ nét. |
| **Lưu trữ Trình duyệt** | `localStorage` (`techcore_web_bridge_v1`, `techtoyou_session`, `techtoyou_admin_session`) | Web Storage API | Lưu phiên đăng nhập khách hàng/quản trị và làm lớp đệm đồng bộ mượt với Backend. |
| **Backend Web API** | Python + FastAPI + Uvicorn + Pydantic v2 | Python `3.11+`, `fastapi>=0.115`, `uvicorn>=0.30` | Xây dựng REST API bất đồng bộ tốc độ cao, tự động kiểm tra kiểu dữ liệu request/response và phục vụ tệp tĩnh. |
| **Driver CSDL Python** | `psycopg2-binary`, `pymongo`, `minio`, `python-multipart` | `requirements.txt` | Kết nối trực tiếp cụm 6 node PostgreSQL, MongoDB 7, Object Storage S3 và xử lý upload file nhị phân. |
| **CSDL Quan hệ Phân tán** | PostgreSQL 16 (6 Nodes: `pg-hq` + `pg-cn1..5`) | `postgres:16-alpine` (Docker) / `16.8` (Windows) | Lưu dữ liệu lõi chuẩn 3NF (đơn hàng, tồn kho, khách hàng, serial, bảo hành, kiểm toán). |
| **Kỹ thuật Phân tán PG16** | Logical Replication (`PUBLICATION`/`SUBSCRIPTION`), `postgres_fdw`, Declarative `LIST` Partitioning | Tích hợp sẵn trong PostgreSQL 16 | Nhân bản danh mục dùng chung từ HQ xuống 5 chi nhánh; phân mảnh ngang theo `branch_id` hỗ trợ **Partition Pruning**. |
| **Dữ liệu Lai & Indexing PG16** | `JSONB`, `GIN (jsonb_path_ops)`, `pg_trgm`, `to_tsvector`, `HASH`, `Composite B-Tree`, `UNIQUE` Expression Index | Tích hợp sẵn trong PostgreSQL 16 | Lưu thông số linh kiện đa hình, snapshot hóa đơn bất biến, tra cứu mờ và khóa duy nhất SĐT (`uq_customers_phone_norm`). |
| **Tự động hóa tầng DB** | PL/pgSQL **7 Triggers** & **6 Stored Procedures** | PostgreSQL 16 | Cưỡng chế toàn vẹn nghiệp vụ (chặn bán âm kho, tự động tính tổng hóa đơn, ghi log audit, trừ kho BOM). |
| **CSDL Tài liệu (NoSQL)** | MongoDB 7 (`mongo:7` / `7.0.16`) | Port `27017`, DB `techcore_docs` | Lưu nhật ký lắp ráp Build PC, chẩn đoán lỗi RMA (`unstructured_records`) và metadata ảnh (`media_assets`), hỗ trợ tìm kiếm `$text`. |
| **Object Storage (Phi cấu trúc)** | MinIO S3 (Docker) / RustFS S3 (Windows Native) | Port `9000` (S3 API) / `9001` (Console) | Lưu tệp ảnh nhị phân theo địa chỉ băm **SHA-256** (`objects/sha256/...`) và chống trùng file bằng **Reference Counting**. |
| **Đóng gói & Kiểm thử** | Docker Compose (9 containers), PowerShell (`start_local_stack.ps1`), Playwright (`tests/e2e.py`) | `docker-compose.yml`, Playwright E2E | Chạy trọn bộ hệ thống bằng 1 lệnh trên Docker hoặc chạy trực tiếp trên Windows; kiểm thử tự động 8 kịch bản E2E. |

---

## 2. Cấu trúc Thư mục & Mã nguồn

```text
CSDLNC-main/
├── frontend/
│   ├── storefront/            # [Web 1 - Khách hàng] shop.html, product.html, build-pc.html, cart.html, account.html, shop.js, store-data.js, shop.css
│   ├── admin/                 # [Web 2 - Nhân viên/Quản lý] index.html, app.js (tách biệt hoàn toàn Web 1)
│   ├── shared/                # styles.css dùng chung giao diện
│   └── assets/                # Hình ảnh banner & sản phẩm phục vụ hiển thị và seed S3
│
├── backend/
│   ├── __init__.py
│   ├── config.py              # Cấu hình 5 chi nhánh, DSN 6 node PostgreSQL, MongoDB URI, MinIO/S3
│   ├── db.py                  # Context manager kết nối pg-hq và pg-cn1..5 (RealDictCursor)
│   ├── bootstrap.py           # Khởi tạo schema 3NF, JSONB, Index, Triggers, Stored Procedures, Replication & FDW
│   ├── seed_data.py           # Dữ liệu mẫu (33 sản phẩm, 5 chi nhánh, nhân sự, khách hàng, đơn hàng, RMA)
│   ├── service.py             # Nghiệp vụ ERP, Cluster Status, Query Demo, Routines, Customer/Staff Auth
│   ├── unstructured.py        # Kết nối MongoDB 7 & MinIO/S3, SHA-256 Deduplication, Unified Search
│   └── main.py                # FastAPI App, 20 REST endpoints & ánh xạ tệp tĩnh trong frontend/
│
├── database/
│   ├── database_setup.sql
│   ├── seed_data_and_queries.sql
│   ├── schema_postgresql.sql  # Lược đồ tham khảo thuần PostgreSQL
│   └── schema_sqlserver.sql   # Lược đồ tham khảo SQL Server
├── scripts/
│   ├── start_local_stack.ps1  # Script chạy toàn bộ 9 dịch vụ trực tiếp trên Windows (không cần Docker)
│   └── stop_local_stack.ps1   # Script dừng toàn bộ 9 dịch vụ trên Windows
├── tests/
│   └── e2e.py                 # Bộ kiểm thử tự động End-to-End 8 kịch bản (Playwright)
├── docs/                      # Tài liệu báo cáo, slide thuyết trình & hướng dẫn kỹ thuật
├── docker-compose.yml         # Cấu hình 9 container (6 PG16 + MongoDB 7 + MinIO + FastAPI)
├── Dockerfile                 # Đóng gói Backend Python FastAPI
├── README.md
└── requirements.txt           # Thư viện Python cần thiết
```

---

## 3. Phần 1: Frontend (Tách biệt 2 Cổng Web Độc lập)

Hệ thống được thiết kế **tách biệt hoàn toàn 2 cổng giao diện** để phân rõ vai trò người dùng cuối và nhân sự vận hành nội bộ: **không có nút chuyển trang hay thanh điều hướng chéo** giữa Web Bán hàng và Web Quản lý CSDL.

### 3.1. Cổng 1: Web Bán hàng Khách hàng (`http://localhost:8080/shop.html`)

- **Phạm vi các trang:** `shop.html`, `product.html`, `build-pc.html`, `cart.html`, `account.html`.
- **Chức năng chính:**
  1. **Chọn chi nhánh giao hàng:** Chuyển đổi giữa 5 chi nhánh (`HCM01`, `HCM02`, `HN01`, `HN02`, `DN01`) để xem tồn kho và thời gian giao thực tế.
  2. **Tìm kiếm & Lọc sản phẩm (`shop.html`, `shop.js`):** Tìm kiếm trực tiếp trên thanh tiêu đề, lọc theo ngành hàng (PC Gaming, Laptop, CPU, VGA, RAM, Mainboard, Màn hình, SSD, PSU) và mức giá.
  3. **Chi tiết sản phẩm (`product.html`):** Hiển thị thông số kỹ thuật đa hình (từ cột `JSONB specifications`), thư viện ảnh và bảng tồn kho tại cả 5 showroom.
  4. **Build PC Configurator (`build-pc.html`):** Chọn cấu hình 8 linh kiện (CPU, Mainboard, VGA, RAM, SSD, PSU, Case, Tản nhiệt), tự động cảnh báo lệch Socket (ví dụ LGA1700 vs AM5) và quá tải công suất nguồn PSU.
  5. **Giỏ hàng & Thanh toán 3 bước (`cart.html`):** Kiểm tra giới hạn tồn kho, áp dụng mã giảm giá (ví dụ `TECHTOYOU500`), tạo đơn hàng website (`DH-WEB-...`) đồng bộ thẳng về shard chi nhánh qua `/api/bridge/sync`.
  6. **Tài khoản Khách hàng (`store-data.js`, `account.html`):**
     - **Đăng ký (`POST /api/customer/register`):** Bắt buộc họ tên, số điện thoại hợp lệ (9–11 chữ số) và mật khẩu tối thiểu 6 ký tự. **Chặn tuyệt đối đăng ký trùng số điện thoại** (kể cả khác khoảng trắng như `0908 412 889` và `0908412889`), hiển thị thông báo lỗi ngay trong form.
     - **Đăng nhập (`POST /api/customer/login`):** Hỗ trợ đăng nhập bằng số điện thoại hoặc email.
     - **Đăng xuất:** Nút **`Đăng xuất`** (`#header-logout-btn`) hiển thị ngay cạnh tên khách hàng trên thanh đầu trang của toàn bộ 5 trang storefront, cùng nút `#acc-logout-btn` trong `account.html`, xóa phiên `techtoyou_session` và cập nhật giao diện tức thì.
     - **Hồ sơ & Bảo hành (`account.html`):** Xem hạng thành viên (`Thành viên`, `Bạc`, `Vàng`, `Kim Cương`), cập nhật thông tin cá nhân (`PUT /api/customer/{id}/profile`), tra cứu đơn hàng và thiết bị theo Serial.

### 3.2. Cổng 2: Web Quản lý CSDL Nhân viên & Quản lý (`http://localhost:8080/index.html`)

- **Kiểm soát truy cập (Login/Logout Gate):**
  - Khi chưa đăng nhập, toàn bộ không gian làm việc (`#app`) bị ẩn và hiển thị màn hình đăng nhập `#admin-login-screen`.
  - Hỗ trợ đăng nhập **Quản trị viên / Quản lý** (`admin@techtoyou.vn` / `admin123`) hoặc **Nhân viên** bằng Email / Mã nhân viên và mật khẩu qua `POST /api/staff/login`.
  - Nút **`Đăng xuất`** được đặt ở cả cuối thanh menu trái (`#admin-logout-btn`) và góc trên bên phải (`#topbar-logout-btn`) để thoát phiên (`techtoyou_admin_session`) về ngay màn hình đăng nhập.
- **Phân quyền theo vai trò (RBAC — 3 vai trò):**
  - `admin` (Quản trị viên / Quản lý): Toàn quyền 10 phân hệ và chỉnh sửa ma trận quyền.
  - `sales` (Nhân viên bán hàng): Quản lý tồn kho, xác nhận/tạo đơn POS, khách hàng, bảo hành RMA, tra cứu hợp nhất.
  - `tech` (Kỹ thuật viên): Quản lý kho, dựng PC mẫu, bảo hành RMA, tra cứu hợp nhất.
- **10 Phân hệ Nghiệp vụ trong `index.html` & `app.js`:**
  1. `overview`: Thống kê doanh thu toàn chuỗi / từng chi nhánh, cảnh báo tồn kho thấp, điều chuyển kho liên chi nhánh.
  2. `inventory`: Quản lý sản phẩm SKU, chỉnh sửa giá/tồn kho chi nhánh, upload ảnh lên S3 (SHA-256) và quản lý mã Serial vật lý.
  3. `orders`: Duyệt đơn website, tạo hóa đơn POS nhiều dòng, upload ảnh lắp ráp Build PC thực tế (S3) và lưu nhật ký kiểm thử (MongoDB).
  4. `pc-templates`: Dựng cấu hình PC mẫu theo BOM (trừ tồn kho linh kiện thành phần khi xuất bản).
  5. `partners`: Quản lý danh sách Khách hàng (có kiểm tra chống trùng SĐT), Nhà cung cấp và Phiếu nhập kho.
  6. `branches`: Quản lý 5 showroom (`HCM01`, `HCM02`, `HN01`, `HN02`, `DN01`) và nhân sự chi nhánh.
  7. `warranty`: Tiếp nhận & xử lý phiếu bảo hành RMA theo Serial, lưu nhật ký chẩn đoán & ảnh lỗi.
  8. `unified`: **Tra cứu Hợp nhất** đồng thời trên PostgreSQL + MongoDB (`$text`) + S3 (`SHA-256`).
  9. `rbac`: Cấu hình ma trận quyền hạn và cấp tài khoản đăng nhập cho nhân viên (`POST /api/staff/account`).
  10. `cluster`: **Giám sát Cụm Phân tán DB** (hiển thị trạng thái sống 6 node PG16 + MongoDB 7 + S3, chạy demo `EXPLAIN` Partition Pruning, kiểm tra Logical Replication và thực thi trực tiếp Triggers/Stored Procedures).

---

## 4. Phần 2: Backend (FastAPI Unified API)

### 4.1. Kiến trúc các Module (`backend/`)

- `backend/config.py`: Định nghĩa 5 `BranchNode` (`HCM01`..`DN01`), đọc biến môi trường `TECHCORE_IN_DOCKER` (`1` trong Docker dùng hostname nội bộ `pg-hq`, `pg-cn1..5`, `mongodb`, `minio`; `0` trên Windows dùng `127.0.0.1` và cổng `55400–55405`, `27017`, `9000`).
- `backend/db.py`: Cung cấp `connect_hq()` và `connect_branch(branch_id)` tự động commit/rollback, trả về dữ liệu dạng dict qua `RealDictCursor`.
- `backend/bootstrap.py`: Tự động chờ các node sẵn sàng, tạo toàn bộ bảng, chỉ mục, trigger, stored procedure, `PUBLICATION pub_global_catalog` trên `pg-hq`, `SUBSCRIPTION sub_global_catalog` trên 5 shard và cấu hình `postgres_fdw` + bảng phân vùng trên `pg-hq`.
- `backend/seed_data.py`: Nạp dữ liệu khởi tạo chuẩn (33 SKU, 5 chi nhánh, tồn kho theo chi nhánh, nhân sự, khách hàng, đơn hàng, serial, bảo hành RMA).
- `backend/service.py`: Xử lý toàn bộ logic nghiệp vụ cụm phân tán, đồng bộ trạng thái `get_bridge_state()` / `sync_bridge_state()`, chạy `EXPLAIN` demo, thực thi Stored Procedure demo, đăng ký/đăng nhập khách hàng và nhân viên.
- `backend/unstructured.py`: Khởi tạo MongoDB indexes & bucket S3 `techcore-media`, xử lý upload tệp kèm tính toán `SHA-256` & `Reference Counting`, lưu/truy vấn `unstructured_records` và thực hiện `unified_search()`.
- `backend/main.py`: Khởi chạy vòng đời FastAPI (`on_startup` tự động gọi `bootstrap_cluster()` và `ensure_unstructured_ready()`), cung cấp REST API và phục vụ các trang HTML/CSS/JS/assets.

### 4.2. Danh sách API Endpoints (`backend/main.py`)

| Nhóm | Phương thức & Đường dẫn | Chức năng |
|---|---|---|
| **Hệ thống & Cụm DB** | `GET /api/health` | Kiểm tra backend sống và trạng thái bootstrap cụm DB |
| | `GET /api/cluster/status` | Trạng thái 6 node PG16, `pg_stat_replication`, `postgres_fdw` partitions, MongoDB & S3 |
| | `POST /api/cluster/query-demo` | Chạy demo `partition_pruning`, `logical_replication`, `fdw_global` |
| | `GET /api/cluster/routines` | Danh sách Triggers, Stored Procedures và bảng `hq_audit_logs` / `shard_audit_logs` |
| | `POST /api/cluster/run-routine` | Thực thi thử nghiệm Stored Procedure / Trigger (`upgrade_tiers`, `build_pc_bom`, `guard_inventory`, ...) |
| | `POST /api/cluster/reset` | Khôi phục dữ liệu mẫu mặc định trên cụm |
| **Đồng bộ ERP** | `GET /api/bridge/state` | Đọc toàn bộ trạng thái hợp nhất từ `pg-hq` và 5 shard `pg-cn1..5` |
| | `POST /api/bridge/sync` | Ghi đồng bộ danh mục lên `pg-hq` và dữ liệu chi nhánh xuống đúng shard `pg-cn{i}` |
| **Phi cấu trúc & Hợp nhất** | `POST /api/media/upload` | Upload ảnh dạng Base64 Data URL lên S3 + chống trùng `SHA-256` |
| | `POST /api/media/upload-file` | Upload ảnh multipart binary lên S3 + chống trùng `SHA-256` |
| | `GET /api/media/hash/{sha256}` | Trả về luồng ảnh trực tiếp từ S3 theo mã băm `SHA-256` kèm ETag |
| | `POST /api/unstructured/record` | Tạo/cập nhật nhật ký kỹ thuật hoặc chẩn đoán RMA trong MongoDB 7 |
| | `GET /api/unstructured/record/{type}/{id}` | Lấy tài liệu phi cấu trúc theo đối tượng |
| | `GET /api/unified/search` | Tìm kiếm hợp nhất đồng thời MongoDB `$text` + S3 `SHA-256` + PostgreSQL 3NF/`pg_trgm` |
| **Khách hàng** | `POST /api/customer/register` | Đăng ký khách hàng mới (kiểm tra trùng SĐT chuẩn hóa + bắt `UniqueViolation`) |
| | `POST /api/customer/login` | Đăng nhập khách hàng bằng SĐT hoặc Email |
| | `GET /api/customer/{id}/profile` | Lấy hồ sơ, đơn hàng và bảo hành của khách từ cụm DB |
| | `PUT /api/customer/{id}/profile` | Cập nhật hồ sơ (có kiểm tra chống trùng SĐT với khách khác) |
| **Nhân viên ERP** | `POST /api/staff/account` | Cấp/cập nhật email & mật khẩu đăng nhập cho nhân viên |
| | `POST /api/staff/login` | Xác thực nhân viên qua email hoặc mã NV (`NV-01`, ...) |

---

## 5. Phần 3: Quản lý Cơ sở dữ liệu (Polyglot Persistence)

### 5.1. Cụm 6 Node PostgreSQL 16 Phân tán

#### a) Bảng Topology các Node
| Node | Cổng Docker | Cổng Host (Local) | Chi nhánh quản lý | Vai trò |
|---|---|---|---|---|
| `pg-hq` | `5432` | `55400` | Trụ sở chính (HQ) | Master Catalog, `PUBLICATION pub_global_catalog`, `postgres_fdw`, bảng `media_registry`, `transfers`, `hq_audit_logs`, `staff_accounts` |
| `pg-cn1` | `5432` | `55401` | `HCM01` — Quận 1, TP.HCM | Shard độc lập (`CHECK (branch_id = 1)`) + `SUBSCRIPTION sub_global_catalog` |
| `pg-cn2` | `5432` | `55402` | `HCM02` — Thủ Đức, TP.HCM | Shard độc lập (`CHECK (branch_id = 2)`) + `SUBSCRIPTION sub_global_catalog` |
| `pg-cn3` | `5432` | `55403` | `HN01` — Cầu Giấy, Hà Nội | Shard độc lập (`CHECK (branch_id = 3)`) + `SUBSCRIPTION sub_global_catalog` |
| `pg-cn4` | `5432` | `55404` | `HN02` — Hai Bà Trưng, HN | Shard độc lập (`CHECK (branch_id = 4)`) + `SUBSCRIPTION sub_global_catalog` |
| `pg-cn5` | `5432` | `55405` | `DN01` — Hải Châu, Đà Nẵng | Shard độc lập (`CHECK (branch_id = 5)`) + `SUBSCRIPTION sub_global_catalog` |

#### b) Chiến lược Phân mảnh & Nhân bản
1. **Nhân bản Logic (Logical Replication):**
   - `pg-hq` xuất bản `pub_global_catalog` cho 5 bảng dùng chung: `branches`, `suppliers`, `customers`, `products`, `rbac_perms`.
   - 5 shard `pg-cn1..5` đăng ký `sub_global_catalog` để nhận cập nhật sản phẩm, khách hàng, phân quyền gần như tức thời.
2. **Phân mảnh Ngang + `postgres_fdw` Declarative List Partitioning:**
   - 7 bảng giao dịch & vận hành (`branch_inventory`, `staff`, `orders`, `order_items`, `purchase_orders`, `serials`, `warranties`) được lưu vật lý tại từng shard với ràng buộc `CHECK (branch_id = i)`.
   - Tại `pg-hq`, mỗi bảng trên được khai báo `PARTITION BY LIST (branch_id)` và gắn 5 phân vùng ngoại (`FOREIGN TABLE <tbl>_cn1..5 PARTITION OF <tbl> FOR VALUES IN (1..5) SERVER srv_cn1..5`).
   - Khi truy vấn kèm `WHERE branch_id = 3`, PostgreSQL kích hoạt **Partition Pruning** (`Foreign Scan on orders_cn3`), chỉ truy cập đúng 1 shard duy nhất.

#### c) Dữ liệu Lai `JSONB`, Indexing & Ràng buộc Toàn vẹn
- **Cột `JSONB`:** `products.specifications`, `products.media`, `orders.order_metadata`, `orders.build_photos`, `order_items.item_snapshot`, `purchase_orders.items`, `warranties.service_log`.
- **Hệ thống Index & Ràng buộc:**
  - `idx_products_specs_gin`: `GIN (specifications jsonb_path_ops)` — lọc thông số kỹ thuật JSONB bằng toán tử `@>`.
  - `idx_products_name_trgm`, `idx_products_sku_trgm`: `GIN (... gin_trgm_ops)` — tìm kiếm mờ tên và mã SKU.
  - `idx_products_fts_gin`: `GIN (to_tsvector('simple', name || ' ' || brand || ' ' || category))`.
  - `idx_products_cat_price`: B-Tree composite `(category, price)`.
  - `idx_media_sha256_hash`: **`USING HASH (sha256)`** trên `media_registry` — kiểm tra trùng tệp S3 với độ phức tạp $O(1)$.
  - `uq_customers_phone_norm`: **`CREATE UNIQUE INDEX`** trên `regexp_replace(coalesce(phone, ''), '[^0-9]', '', 'g')` — bảo đảm 1 số điện thoại chỉ thuộc 1 khách hàng duy nhất trên toàn cụm.
  - Index trên từng shard: `idx_shard_orders_status (branch_id, status)`, `idx_shard_inv_qty (branch_id, qty)`, `idx_shard_serials_sku (sku, status)`, `idx_shard_warranties_sn (serial_number)`.

#### d) 7 Triggers & 6 Stored Procedures (PL/pgSQL)
- **Tại `pg-hq` (3 Triggers, 2 Procedures):**
  - Triggers kiểm toán: `trg_hq_customer_tier_audit`, `trg_hq_transfer_audit`, `trg_hq_product_audit` (ghi vào `hq_audit_logs`).
  - Procedures: `sp_cap_nhat_hang_khach_hang` (tự động nâng hạng `Thành viên` / `Bạc` / `Vàng` / `Kim Cương`), `sp_dieu_chuyen_kho` (cập nhật điều chuyển kho liên chi nhánh).
- **Tại mỗi shard `pg-cn1..5` (4 Triggers, 4 Procedures):**
  - Triggers: `trg_shard_guard_inventory` (chặn cập nhật tồn kho âm), `trg_shard_recalc_order_total` (tự động tính lại `orders.total` từ `order_items`), `trg_shard_order_audit`, `trg_shard_serial_warranty_audit` (ghi vào `shard_audit_logs`).
  - Procedures: `sp_xuat_kho_ban_hang`, `sp_hoan_kho_huy_don`, `sp_build_pc_bom`, `sp_tiep_nhan_bao_hanh`.

### 5.2. MongoDB 7 (Bán cấu trúc & Văn bản linh hoạt)
- **Database:** `techcore_docs` (cổng `27017`).
- **Collection `unstructured_records`:** Lưu nhật ký lắp ráp Build PC, kết quả stress test (`Cinebench`, `FurMark`), lịch sử chẩn đoán RMA (`diagnostics.symptom`, `diagnostics.solution`), `tags`, `author`.
  - Indexes: Weighted Text Index `unstructured_fts_idx` (`title`: 10, `tags`: 8, `diagnostics.symptom`: 6, `summary`: 5, `notes`: 4, `diagnostics.solution`: 3), Unique `(entity_type, entity_id)`, Compound `(branch_id, updated_at)`, Multikey `tags_multikey_idx`.
- **Collection `media_assets`:** Lưu metadata ảnh (`sha256`, `object_key`, `tags`, `linked_entities`, `caption`).
  - Indexes: Unique `media_sha256_unique`, **Hashed Index** `media_sha256_hashed` (`{ sha256: "hashed" }`), Multikey `media_entity_multikey`, `media_tags_multikey`.

### 5.3. MinIO / RustFS S3 (Phi cấu trúc Nhị phân & SHA-256 Deduplication)
- **Bucket:** `techcore-media` (API `:9000`, Web Console `:9001`).
- **Cơ chế chống trùng lặp nội dung (Content-Addressable Storage):**
  1. Khi nhận tệp ảnh tải lên, backend tính mã băm **SHA-256** của luồng byte.
  2. Định danh đường dẫn duy nhất: `objects/sha256/<2-ký-tự-đầu>/<sha256>.<ext>`.
  3. Kiểm tra song song trên S3 (`stat_object`) và bảng `media_registry` trên `pg-hq`: nếu tệp đã tồn tại, hệ thống **không ghi bản sao mới** mà chỉ tăng `ref_count = ref_count + 1` và gắn thêm liên kết vào `media_assets` (MongoDB).

---

## 6. Phần 4: Hướng dẫn Cài đặt & Chạy Chương trình

Hệ thống hỗ trợ **2 cách chạy**: chạy trực tiếp trên Windows không cần Docker (đã cài sẵn cục bộ tại `C:\Users\PC\techcore_local`) hoặc chạy bằng Docker Compose.

### Cách 1: Chạy trực tiếp trên Windows (Không cần Docker)

Các thành phần đã được chuẩn bị sẵn trong `C:\Users\PC\techcore_local`:
- Python `3.11.9` (`python311\python.exe`) cùng thư viện trong `requirements.txt`
- PostgreSQL `16.8` (`pgsql\pgsql\bin\`) với 6 cụm dữ liệu `data\pg-hq`, `data\pg-cn1..5`
- MongoDB `7.0.16` (`mongodb\...\mongod.exe`) với `data\mongo`
- RustFS S3 `v1.0.7` (`s3\rustfs.exe`, tương thích hoàn toàn SDK MinIO) với `data\s3`

**Khởi chạy toàn bộ 9 dịch vụ:**
```powershell
cd c:\Users\PC\Downloads\CSDLNC-main
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_local_stack.ps1
```

**Dừng toàn bộ dịch vụ:**
```powershell
cd c:\Users\PC\Downloads\CSDLNC-main
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\stop_local_stack.ps1
```

> **Lưu ý khi chạy API FastAPI thủ công (nếu dùng `-SkipUvicorn`):**
> ```powershell
> powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_local_stack.ps1 -SkipUvicorn
> C:\Users\PC\techcore_local\python311\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8080
> ```

---

### Cách 2: Chạy bằng Docker Compose (9 Containers)

Yêu cầu máy đã cài **Docker Desktop** (WSL2) và giải phóng các cổng `55400–55405`, `27017`, `9000`, `9001`, `8080`.

```powershell
cd c:\Users\PC\Downloads\CSDLNC-main

# Khởi chạy toàn bộ 9 container (6 PostgreSQL + MongoDB + MinIO + FastAPI)
docker compose up -d --build

# Kiểm tra trạng thái các container
docker compose ps

# Xem log backend (nếu cần)
docker compose logs -f backend

# Dừng hệ thống
docker compose down
```

---

### 6.1. Địa chỉ Truy cập & Tài khoản Mặc định

| Thành phần / Trang | Địa chỉ truy cập | Tài khoản / Thông tin kết nối |
|---|---|---|
| **Web Bán hàng (Khách hàng)** | `http://localhost:8080/shop.html` | Khách mẫu: SĐT `0908 412 889` / Mật khẩu `123456` (hoặc tự đăng ký mới) |
| **Web Quản lý CSDL (Nhân viên & Quản lý)** | `http://localhost:8080/index.html` | Quản trị viên: `admin@techtoyou.vn` / `admin123` |
| **S3 Storage Web Console** | `http://localhost:9001` | Access Key: `techcore_minio` / Secret Key: `techcore_minio_pass` |
| **PostgreSQL 16 (6 Nodes)** | `127.0.0.1:55400` (`pg-hq`), `55401–55405` (`pg-cn1..5`) | DB: `techcore` · User: `postgres` · Pass: `techcore_pass` |
| **MongoDB 7** | `mongodb://127.0.0.1:27017` | Database: `techcore_docs` |

### 6.2. Kiểm tra Trạng thái & Chạy Kiểm thử Tự động (E2E)

1. **Kiểm tra nhanh Backend & Cụm DB:**
   - Mở `http://localhost:8080/api/health` → trả về `{"ok": true, "clusterBootstrapped": true}`.
   - Mở `http://localhost:8080/api/cluster/status` → xác nhận đủ 6 node PostgreSQL, `pg_stat_replication`, `postgres_fdw`, MongoDB và S3 đều online.
2. **Chạy bộ kiểm thử tự động (`tests/e2e.py`):**
   ```powershell
   cd c:\Users\PC\Downloads\CSDLNC-main
   C:\Users\PC\techcore_local\python311\python.exe tests/e2e.py
   ```
   *(Lưu ý: Nếu chạy `tests/e2e.py` sau khi tách giao diện đăng nhập ở `index.html`, đảm bảo dùng tài khoản demo `admin@techtoyou.vn` / `admin123` hoặc đăng nhập trước khi thao tác trên trang quản trị).*
