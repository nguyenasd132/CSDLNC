# Hệ thống các cửa hàng thương mại thiết bị vi tính (Đồ án CSDL Nâng Cao — HCMUE)

- **GVHD:** TS. Văn Thế Thành — Trưởng bộ môn Công nghệ Giáo dục, Khoa CNTT (Trường ĐH Sư phạm TP.HCM)
- **Nhóm thực hiện:** Dương Trung Nguyên (`50.01.104.102`) · Nguyễn Văn Tuấn (`50.01.104.175`)
- **Trọng tâm:** Thiết kế **CSDL Phân tán** (3 nút PostgreSQL 19 + Tự trị cục bộ) & **Hợp nhất 3 loại dữ liệu** (Cấu trúc · Bán cấu trúc · Phi cấu trúc).

---

## Cấu trúc thư mục dự án

```text
CSDLNC/
├── backend/                     # Dịch vụ điều phối API & CSDL (FastAPI, PostgreSQL, MongoDB, MinIO)
│   ├── bootstrap.py             # Khởi tạo cụm 3 nút PostgreSQL, FDW, Partitioning, Logical Replication
│   ├── config.py                # Cấu hình môi trường (Docker / Tailscale / Local)
│   ├── db.py                    # Kết nối PostgreSQL phân tán
│   ├── main.py                  # REST API & phục vụ giao diện từ frontend/
│   ├── seed_data.py             # Dữ liệu mẫu chuỗi 2 chi nhánh (HCM01, HN01)
│   ├── service.py               # Nghiệp vụ phân tán, định tuyến, Local Autonomy, điều chuyển 2 pha
│   ├── consistency.py           # Khách trùng số điện thoại, đơn website lấy hàng ở nhiều chi nhánh
│   ├── lookup.py                # Tra cứu theo số điện thoại, serial, mã đơn bằng chỉ mục
│   ├── maintenance.py           # Lệnh bảo trì
│   └── unstructured.py          # MongoDB 9.0 (8 chỉ mục) + MinIO S3 (SHA-256 & RefCount) + Unified Search
├── frontend/                    # Giao diện Web Storefront, Build PC & Quản trị ERP
│   ├── assets/                  # Hình ảnh sản phẩm & giao diện
│   ├── shop.html                # Kênh bán hàng trực tuyến (Trang chủ)
│   ├── product.html             # Chi tiết sản phẩm (tồn kho 2 chi nhánh + thông số JSONB)
│   ├── build-pc.html            # Xây dựng cấu hình PC 8 linh kiện (kiểm tra tương thích JSONB)
│   ├── cart.html                # Giỏ hàng & Thanh toán định tuyến chi nhánh
│   ├── account.html             # Tài khoản khách hàng & theo dõi đơn
│   ├── index.html               # Trang Quản trị chuỗi ERP (Cụm Phân tán DB & Tra cứu Hợp nhất)
│   └── *.js, *.css              # Logic & giao diện Frontend
├── database/                    # Kịch bản SQL thiết kế lược đồ & truy vấn tham chiếu
│   ├── database_setup.sql
│   ├── seed_data_and_queries.sql
│   ├── schema_postgresql.sql
│   └── schema_sqlserver.sql
├── deploy/                      # Cấu hình triển khai phân tán thật 3 máy qua Tailscale VPN
│   ├── docker-compose.hq.yml    # Máy 1: Trụ sở HQ (pg-hq + MongoDB + MinIO + Web/API)
│   ├── docker-compose.cn1.yml   # Máy 2: Chi nhánh TP.HCM (pg-cn1)
│   ├── docker-compose.cn2.yml   # Máy 3: Chi nhánh Hà Nội (pg-cn2)
│   ├── .env.tailscale.example   # Mẫu khai báo IP Tailscale 3 máy
│   └── TAILSCALE_SETUP.md       # Hướng dẫn chi tiết triển khai 3 máy qua Tailscale
├── docs/                        # Slide báo cáo & tài liệu thuyết trình
│   ├── BaoCao_CSDLNC_HeThongViTinh_HCMUE.pptx   # Slide chính thức 28 trang (14 + 14)
│   ├── KichBan_ThuyetTrinh_15Phut.md            # Kịch bản thuyết trình 2 người + Live Demo
│   ├── BAO_CAO_CSDLNC_HE_THONG_VI_TINH.md       # Báo cáo chi tiết đồ án
│   └── template_hcmue.pptx                      # Mẫu slide HCMUE
├── tests/                       # Bộ kiểm thử tự động & kịch bản Live Demo Slow-Mo
│   ├── demo_slowmo_live.py      # ★ Live Demo Slow-Mo 12 bước (HUD thuyết minh + Spotlight + Step Mode)
│   ├── test_distributed_slowmo.py               # Kiểm chứng CSDL phân tán & Tự trị cục bộ (25 checks)
│   ├── test_polyglot_demo.py                    # Kiểm chứng Hợp nhất 3 kho & SHA-256 (13 checks)
│   └── e2e.py                                   # Kiểm thử toàn diện End-to-End (8 kịch bản)
├── Dockerfile
├── docker-compose.yml           # Khởi chạy toàn bộ 6 container dịch vụ trên 1 máy
└── requirements.txt
```

---

## Kiến trúc 6 Container dịch vụ (`docker-compose.yml`)

1. **3 nút PostgreSQL 19 Phân tán (Dữ liệu có cấu trúc 3NF & `JSONB`):**
   - `techcore-pg-hq` (`:55400`): Danh mục gốc + `PUBLICATION pub_global_catalog` (WAL) + `postgres_fdw` Declarative List Partitioning + bảng `media_registry` (`USING HASH (sha256)`).
   - `techcore-pg-cn1` (`HCM01`, `:55401`) & `techcore-pg-cn2` (`HN01`, `:55402`): 2 nút chi nhánh phân mảnh ngang theo `branch_id`, nhận nhân bản Logic `SUBSCRIPTION` và tự vận hành **Tự trị cục bộ (Local Autonomy)** khi ngắt Trụ sở.
2. **MongoDB 9.0 (`techcore-mongodb`, `:27017` — Dữ liệu bán cấu trúc):**
   - Lưu nhật ký lắp ráp/stress test, chẩn đoán RMA, thẻ kỹ thuật (`unstructured_records`) và siêu dữ liệu ảnh (`media_assets`) với 8 chỉ mục (`$text` có trọng số giữ dấu tiếng Việt, Compound, Multikey, Hashed `O(1)`).
3. **MinIO S3 (`techcore-minio`, API `:9000`, Console `:9001` — Dữ liệu phi cấu trúc):**
   - Lưu ảnh Build PC, ảnh linh kiện, ảnh lỗi RMA trong bucket `techcore-media`, định địa chỉ theo vân tay `SHA-256` kèm **Đếm tham chiếu (Reference Counting)** chống lưu trùng.
4. **Dịch vụ điều phối & Web (`techcore-backend`, `:8080`):**
   - Kênh bán hàng: `http://localhost:8080/shop.html`
   - Trang Quản trị ERP (Cụm Phân tán DB & Tra cứu Hợp nhất): `http://localhost:8080/index.html`

---

## Hướng dẫn khởi chạy & Live Demo

### 1. Khởi chạy 6 container (Docker)
```bash
docker compose up -d --build
```
*(Triển khai phân tán thật trên 3 máy tính qua Tailscale VPN: xem hướng dẫn tại [`deploy/TAILSCALE_SETUP.md`](deploy/TAILSCALE_SETUP.md).)*

### 2. Chạy Live Demo Slow-Mo (12 bước trực quan cho báo cáo)
Chỉ cần cài `playwright` (`pip install playwright && playwright install chromium`):
```bash
# Chạy tự động chậm rãi, có bảng HUD thuyết minh & viền sáng từng thao tác:
python3 tests/demo_slowmo_live.py

# Chế độ dừng từng bước (nhấn Enter để sang bước tiếp theo khi thuyết trình):
STEP_MODE=1 python3 tests/demo_slowmo_live.py

# Tùy chỉnh trên Windows PowerShell:
$env:STEP_MODE="1"; python tests/demo_slowmo_live.py
```

### 3. Nút dự phòng, chạy riêng từng chi nhánh và lệnh bảo trì
```bash
# Nút dự phòng cho PostgreSQL trụ sở và MinIO (chỉ đọc, dùng khi nút chính mất liên lạc):
# bỏ dấu # ở PG_HOST_HQ_STANDBY và MINIO_STANDBY_ENDPOINT trong .env rồi chạy
docker compose --profile ha up -d

# Liệt kê, rồi gộp các hồ sơ khách trùng số điện thoại (dữ liệu tạo từ bản cũ)
docker compose exec backend python -m backend.maintenance khach-trung
docker compose exec backend python -m backend.maintenance khach-trung --gop

# Trả kho ngay cho đơn website bỏ dở (backend cũng tự làm mỗi 5 giây)
docker compose exec backend python -m backend.maintenance don-do-dang
```

Tài khoản quầy: `NV-03` bán hàng, `NV-02` là kỹ thuật viên nên chỉ thấy hóa đơn, kho và bảo hành.

### 4. Chạy các bộ kiểm thử chuyên sâu khác
```bash
# Kiểm chứng phân tán CSDL & Local Autonomy (25 checks — cần thêm psycopg2-binary)
python3 tests/test_distributed_slowmo.py

# Kiểm chứng hợp nhất 3 loại dữ liệu & khử trùng SHA-256 (13 checks)
python3 tests/test_polyglot_demo.py

# Kiểm thử End-to-End toàn bộ ứng dụng (8 kịch bản)
python3 tests/e2e.py
```
