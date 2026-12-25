# Hướng dẫn Triển khai Phân tán Thật Nhiều Máy qua Tailscale (CSDLNC)

Với **Tailscale**, 3 máy tính vật lý khác nhau (dù ở khác mạng Wi-Fi / khác nhà / 4G) sẽ nằm chung 1 mạng VPN riêng (`100.x.y.z`), chạy **phân tán CSDL thật 100%**:

| Máy | Vai trò | File Compose | Cổng mở qua Tailscale |
|---|---|---|---|
| **Máy 1 (HQ)** | Trụ sở chính `pg-hq` + MongoDB 9.0 + MinIO S3 + Web Backend | `deploy/docker-compose.hq.yml` | `55400`, `8080`, `27017`, `9000`, `9001` |
| **Máy 2 (CN1)** | Shard Chi nhánh `HCM01` (`pg-cn1`, `branch_id = 1`) | `deploy/docker-compose.cn1.yml` | `55401` (+ tùy chọn `8080`) |
| **Máy 3 (CN2)** | Shard Chi nhánh `HN01` (`pg-cn2`, `branch_id = 2`) | `deploy/docker-compose.cn2.yml` | `55402` (+ tùy chọn `8080`) |

*(Nếu nhóm chỉ có **2 máy**, bạn chạy cả `deploy/docker-compose.hq.yml` và `deploy/docker-compose.cn1.yml` trên Máy 1, rồi chạy `deploy/docker-compose.cn2.yml` trên Máy 2 — đặt `TS_IP_CN1` trùng `TS_IP_HQ`.)*

---

## Bước 1: Cài Tailscale & lấy IP trên từng máy
1. Cài **Tailscale** tại https://tailscale.com/download trên cả 3 máy.
2. Đăng nhập **cùng 1 tài khoản Tailscale** (hoặc chia sẻ máy trong cùng Tailnet).
3. Chạy lệnh sau trên từng máy để lấy địa chỉ IPv4 Tailscale (`100.x.y.z`):
   ```powershell
   tailscale ip -4
   ```
   Kiểm tra các máy ping thấy nhau:
   ```powershell
   tailscale ping <IP_MAY_KHAC>
   ```

---

## Bước 2: Mở tường lửa Windows Firewall (trên các máy Windows)
Mở **PowerShell bằng quyền Administrator** trên từng máy tương ứng:

- **Trên Máy 1 (HQ):**
  ```powershell
  New-NetFirewallRule -DisplayName "TechCore HQ" -Direction Inbound -Protocol TCP -LocalPort 55400,8080,27017,9000,9001 -Action Allow
  ```
- **Trên Máy 2 (CN1 - HCM01):**
  ```powershell
  New-NetFirewallRule -DisplayName "TechCore CN1" -Direction Inbound -Protocol TCP -LocalPort 55401,8080 -Action Allow
  ```
- **Trên Máy 3 (CN2 - HN01):**
  ```powershell
  New-NetFirewallRule -DisplayName "TechCore CN2" -Direction Inbound -Protocol TCP -LocalPort 55402,8080 -Action Allow
  ```

---

## Bước 3: Khởi chạy Shard Chi nhánh trước (Máy 2 & Máy 3)
Clone/pull code về cả 3 máy (`git pull`), sau đó đứng tại thư mục gốc dự án khởi chạy 2 shard trước để `pg-hq` có thể kết nối tạo `postgres_fdw` và `Logical Replication`:

- **Trên Máy 2 (HCM01):**
  ```powershell
  docker compose -f deploy/docker-compose.cn1.yml up -d
  ```
- **Trên Máy 3 (HN01):**
  ```powershell
  docker compose -f deploy/docker-compose.cn2.yml up -d
  ```

---

## Bước 4: Cấu hình IP Tailscale & Khởi chạy Máy 1 (Trụ sở HQ)
1. Trên **Máy 1**, copy file mẫu và điền 3 IP Tailscale vừa lấy ở Bước 1:
   ```powershell
   copy deploy\.env.tailscale.example deploy\.env.tailscale
   notepad deploy\.env.tailscale
   ```
   Ví dụ nội dung `deploy/.env.tailscale`:
   ```env
   TS_IP_HQ=100.88.12.10
   TS_IP_CN1=100.88.12.11
   TS_IP_CN2=100.88.12.12
   ```
2. Khởi chạy Trụ sở HQ & Web Backend trên **Máy 1**:
   ```powershell
   docker compose --env-file deploy/.env.tailscale -f deploy/docker-compose.hq.yml up -d --build
   ```
   Khi khởi động, `backend` sẽ tự động:
   - Khởi tạo bảng & dữ liệu chuẩn trên `pg-hq`, `pg-cn1` (Máy 2), `pg-cn2` (Máy 3).
   - Thiết lập **Logical Replication** từ Máy 1 (`TS_IP_HQ:55400`) truyền WAL sang Máy 2 và Máy 3.
   - Thiết lập **`postgres_fdw`** trên Máy 1 trỏ thẳng sang `TS_IP_CN1:55401` và `TS_IP_CN2:55402`.

---

## Bước 5: Mở Web & Kiểm chứng phân tán thật qua Tailscale
- Từ **bất kỳ máy nào trong mạng Tailscale**, mở trình duyệt truy cập:
  - **Admin ERP (Tab Cụm Phân tán DB):** `http://<TS_IP_HQ>:8080/index.html`
  - **Storefront bán hàng:** `http://<TS_IP_HQ>:8080/shop.html`
- Trong tab **Cụm Phân tán DB**, bạn sẽ thấy cả 3 node hiện **ONLINE** kèm **IP Tailscale thật** (`100.x.y.z:55400`, `100.x.y.z:55401`, `100.x.y.z:55402`) và badge **`Tailscale / Remote`**.

### Kiểm chứng Local Autonomy (Tắt hẳn Máy 1)
Nếu muốn chứng minh **ngay cả khi tắt Máy 1 (HQ), chi nhánh ở Máy 2 vẫn bán hàng bình thường**, chạy thêm Web Backend cục bộ trên Máy 2 (có file `deploy/.env.tailscale` giống Máy 1):
```powershell
docker compose --env-file deploy/.env.tailscale -f deploy/docker-compose.cn1.yml --profile autonomy-web up -d --build
```
Khi tắt Máy 1 (`docker compose -f deploy/docker-compose.hq.yml down` hoặc ngắt mạng Máy 1), mở `http://127.0.0.1:8080/index.html` trên Máy 2 → hệ thống tự chuyển sang **`LOCAL_AUTONOMY`**, vẫn hiển thị danh mục từ bản sao cục bộ trên `pg-cn1`, vẫn cho đăng nhập khách hàng và tạo đơn hàng tại chi nhánh `HCM01`!

> **Phân quyền theo máy chủ chi nhánh (`NODE_BRANCH`):**
> - Máy 2 (`deploy/docker-compose.cn1.yml`) khóa sẵn `NODE_BRANCH=HCM01`: chỉ nhân viên chi nhánh `HCM01` mới đăng nhập được vào quầy POS và trang quản trị tại đây (tài khoản `ADMIN` tổng vẫn truy cập được trang quản trị ERP, bị chặn ở POS).
> - Máy 3 (`deploy/docker-compose.cn2.yml`) khóa sẵn `NODE_BRANCH=HN01`: chỉ nhân viên chi nhánh `HN01` mới đăng nhập được tại đây (tài khoản `ADMIN` tổng vẫn truy cập được trang quản trị ERP).
