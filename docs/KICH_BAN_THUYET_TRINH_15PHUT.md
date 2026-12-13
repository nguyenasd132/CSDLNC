# KỊCH BẢN THUYẾT TRÌNH & DEMO TRỰC TIẾP (15 PHÚT — 2 NGƯỜI)

- **Môn học:** Cơ sở dữ liệu Nâng cao (HCMUE)
- **Giảng viên hướng dẫn:** TS. Văn Thế Thành
- **Đề tài:** Hệ thống các cửa hàng thương mại thiết bị vi tính (**TechToYou**)
- **Slide sử dụng:** `docs/BaoCao_CSDLNC_HeThongViTinh_HCMUE.pptx` (19 trang)
- **Nhóm thực hiện:**
  - **Người 1 — Dương Trung Nguyên** (`50.01.104.102`): Trang 1 → 10 (~5 phút) + Demo phần 1 (Web, lọc JSONB, cụm 3 máy Tailscale)
  - **Người 2 — Nguyễn Văn Tuấn** (`50.01.104.175`): Trang 11 → 19 (~5 phút) + Demo phần 2 (Phân mảnh, Nhân bản, Tra cứu hợp nhất & Tự trị chi nhánh)

> **Nguyên tắc nói cho tự nhiên (tránh giọng đọc bài):**
> - Không đọc nguyên văn chữ trên slide, chỉ nói ý chính và chỉ tay vào sơ đồ/ảnh.
> - Giữ tổng thời gian trình bày slide đúng **10 phút**, dành **5 phút** chạy demo trực tiếp trên 3 laptop kết nối Tailscale để gây ấn tượng mạnh nhất.

---

## PHẦN 0: HƯỚNG DẪN KẾT NỐI 3 MÁY QUA TAILSCALE (LÀM TRƯỚC KHI LÊN BẢNG ~5 PHÚT)

### Sơ đồ phân vai 3 máy tính (tách riêng HQ, Máy 1, Máy 2)

| Máy | Vai trò | IP Tailscale | Container chạy | Cổng mở |
| :--- | :--- | :--- | :--- | :--- |
| **Máy HQ** | Trụ sở chính + Web | `100.115.111.126` | `pg-hq`, `mongodb`, `minio`, `backend` | `55400`, `8080`, `27017`, `9000` |
| **Máy 1 (CN1 · HCM01)** | Chi nhánh TP.HCM | `100.78.213.70` | Chỉ `pg-cn1` | `55401` |
| **Máy 2 (CN2 · HN01)** | Chi nhánh Hà Nội | `<IP_TAILSCALE_MAY_2>` | Chỉ `pg-cn2` | `55402` |

### Bước 0.1 — Kiểm tra Tailscale & mở Windows Firewall trên cả 3 máy
1. Bật **Tailscale** trên các máy (cùng đăng nhập chung 1 mạng Tailnet).
2. Mở cổng Windows Firewall trên **TỪNG MÁY** (chạy PowerShell bằng **Run as Administrator** — chỉ cần làm 1 lần):
   ```powershell
   New-NetFirewallRule -DisplayName "TechCore PostgreSQL Tailscale" -Direction Inbound -Protocol TCP -LocalPort 55400-55402,8080 -Action Allow
   ```

### Bước 0.2 — Khởi chạy trên **Máy 1 (`100.78.213.70` · Chi nhánh HCM01)**
```powershell
git pull origin main
docker rm -f techcore-pg-cn1 2>$null
docker compose -p techcore-cn1 -f deploy/docker-compose.cn1.yml up -d
```

### Bước 0.3 — Khởi chạy trên **Máy 2 (Chi nhánh HN01 — khi có Máy 2)**
```powershell
git pull origin main
docker rm -f techcore-pg-cn2 2>$null
docker compose -p techcore-cn2 -f deploy/docker-compose.cn2.yml up -d
```

### Bước 0.4 — Cấu hình `.env.tailscale` & khởi chạy trên **Máy HQ (`100.115.111.126`)**
1. Sửa file `deploy/.env.tailscale` trên Máy HQ:
   ```env
   TS_IP_HQ=100.115.111.126
   TS_IP_CN1=100.78.213.70
   TS_IP_CN2=100.64.0.2
   ```
   *(Khi có Máy 2 thì thay `100.64.0.2` bằng IP Tailscale thật của Máy 2.)*
2. Kéo code mới, xóa container cũ (nếu có) và khởi chạy **chỉ HQ**:
   ```powershell
   git pull origin main
   docker rm -f techcore-pg-hq techcore-pg-cn1 techcore-pg-cn2 techcore-mongodb techcore-minio techcore-backend 2>$null
   docker compose -p techcore-hq --env-file deploy/.env.tailscale -f deploy/docker-compose.hq.yml up -d --build
   ```

### Bước 0.5 — Kiểm tra sẵn sàng trước giờ báo cáo
1. Mở sẵn 2 tab trình duyệt trên Máy HQ:
   - Tab 1: `http://localhost:8080/shop.html` (Trang bán hàng)
   - Tab 2: `http://localhost:8080/admin.html` (Đăng nhập sẵn `admin@techtoyou.vn` → mở tab **Giám sát cụm** → xác nhận `pg-hq` & `pg-cn1` màu xanh; khi bật Máy 2 sẽ lên **3/3 Nodes Hoạt động**).
2. *(Nếu 1 máy chi nhánh bị đỏ OFFLINE)*:
   - Kiểm tra máy đó đã chạy `docker ps` thấy `healthy` chưa.
   - Kiểm tra lại Bước 0.1 (Windows Firewall đã mở cổng `55400-55402` chưa) và ping thử `ping 100.78.213.70` từ Máy HQ.
   - Nếu mới bật 2 máy (HQ + Máy 1) thì hệ thống vẫn chạy bình thường ở chế độ **2/3 Nodes**, lát bật Máy 2 lên bấm **Làm mới trạng thái** là tự lên **3/3**.

---

## PHẦN 1: DƯƠNG TRUNG NGUYÊN (Trang 1 – 10 | ~5 phút)

### Trang 1 — Bìa đề tài (0:00 – 0:25)
> "Em chào thầy Thành và các bạn. Hôm nay nhóm em gồm em là **Dương Trung Nguyên** và bạn **Nguyễn Văn Tuấn** xin trình bày đồ án môn Cơ sở dữ liệu Nâng cao với đề tài: **Hệ thống các cửa hàng thương mại thiết bị vi tính**."

### Trang 2 — Bài toán thực tế & Định hướng giải pháp (0:25 – 1:00)
> "Xuất phát từ thực tế các chuỗi bán lẻ máy tính lớn như GearVN hay CellphoneS có nhiều chi nhánh ở các tỉnh thành khác nhau, nếu dồn toàn bộ dữ liệu vào một máy chủ duy nhất thì khi mạng liên tỉnh gặp sự cố, các cửa hàng sẽ bị gián đoạn bán hàng. Ngoài ra, dữ liệu ngành máy tính rất đa dạng: có dữ liệu bảng chuẩn như đơn hàng, tồn kho; dữ liệu thông số linh kiện thay đổi liên tục theo từng loại sản phẩm; và dữ liệu phi cấu trúc như nhật ký lắp ráp PC, ảnh bảo hành.
> Vì vậy nhóm em xây dựng hệ thống theo mô hình **CSDL phân tán kết hợp hợp nhất đa mô hình** gồm 3 nút PostgreSQL 19 (1 trụ sở HQ + 2 chi nhánh TP.HCM và Hà Nội), kết hợp MongoDB 9.0 và MinIO S3."

### Trang 3 — Tổng hợp công nghệ & công cụ sử dụng (1:00 – 1:35)
> "Về công nghệ cốt lõi, nhóm sử dụng **PostgreSQL 19** cho dữ liệu có cấu trúc và bán cấu trúc (`JSONB`) nhờ hỗ trợ mạnh cả nhân bản logic (`Logical Replication`) lẫn truy vấn liên kết phân mảnh (`postgres_fdw`). **MongoDB 9.0** dùng lưu nhật ký kỹ thuật và chẩn đoán bảo hành với tìm kiếm toàn văn `$text`. **MinIO S3** dùng lưu ảnh nhị phân có khử trùng bằng mã băm `SHA-256`. Toàn bộ được đóng gói bằng **Docker** và kết nối thật giữa 3 laptop qua mạng riêng ảo **Tailscale**."

### Trang 4 – 5 — Sản phẩm Web: Bán hàng, lọc thông số & Xây dựng cấu hình PC (1:35 – 2:30)
> *(Lướt nhanh, tự nhiên, tập trung vào trải nghiệm người dùng)*
> - **Trang 4:** "Trước khi đi sâu vào thiết kế CSDL, em xin điểm nhanh giao diện ứng dụng thực tế. Đây là trang bán hàng trực tuyến: khách hàng có thể xem sản phẩm, lọc theo giá, hãng và đặc biệt là **lọc theo thông số kỹ thuật** như dung lượng RAM, công suất nguồn, loại Socket — phía sau truy vấn trực tiếp vào cột `JSONB` có chỉ mục GIN của PostgreSQL."
> - **Trang 5:** "Tiếp theo là công cụ **Xây dựng cấu hình PC**: người dùng chọn từng linh kiện như CPU, Mainboard, RAM, VGA, nguồn... hệ thống tự kiểm tra tương thích chân cắm, chuẩn RAM và ước tính công suất nguồn cần thiết."

### Trang 6 – 7 — Trang quản trị chuỗi & Phân quyền RBAC (2:30 – 3:15)
> - **Trang 6:** "Ở phía quản trị, nhân viên và quản lý có thể theo dõi doanh thu, tồn kho theo từng chi nhánh, tạo đơn POS và tra cứu bảo hành theo mã Serial."
> - **Trang 7:** "Hệ thống có phân quyền theo 3 vai trò: Quản trị viên, Nhân viên bán hàng và Kỹ thuật viên. Đáng chú ý là thông tin đăng nhập mật khẩu được tách riêng ở trụ sở HQ để đảm bảo bảo mật — phần này bạn Tuấn sẽ phân tích kỹ ở slide phân mảnh dọc."

### Trang 8 — Kiến trúc tổng thể 6 container dịch vụ (3:15 – 3:55)
> *(Chỉ vào sơ đồ 3 nút)*
> "Đi vào trọng tâm thiết kế CSDL phân tán: hệ thống gồm **3 nút PostgreSQL 19 độc lập** triển khai trên 3 máy qua Tailscale:
> - **Máy HQ** giữ danh mục sản phẩm gốc, khách hàng, nhà cung cấp, điều chuyển kho, đồng thời chạy MongoDB và MinIO.
> - **Máy 1 (`pg-cn1` · HCM01)** và **Máy 2 (`pg-cn2` · HN01)** là 2 shard chi nhánh, mỗi nơi tự giữ tồn kho, đơn hàng, serial và bảo hành của riêng mình. Hai chi nhánh này có tính **tự trị cục bộ** — kể cả khi máy HQ mất kết nối, chi nhánh vẫn đọc được danh mục nhân bản và tiếp tục bán hàng."

### Trang 9 — Định tuyến đọc/ghi & 4 tính trong suốt phân tán (3:55 – 4:30)
> "Về cơ chế vận hành: ghi dữ liệu danh mục đi qua HQ rồi tự động nhân bản xuống các chi nhánh; ghi đơn hàng hay bảo hành đi thẳng vào shard của chi nhánh đó; còn khi HQ cần xem báo cáo tổng toàn chuỗi thì dùng `postgres_fdw` gắn các phân mảnh từ xa vào bảng cha theo `PARTITION BY LIST (branch_id)`. Nhờ vậy ứng dụng đạt được 4 tính trong suốt: phân mảnh, vị trí, nhân bản và lỗi cục bộ."

### Trang 10 — Chiến lược phân bố 16 bảng SQL, MongoDB & MinIO (4:30 – 5:00)
> "Tổng kết chiến lược phân bố dữ liệu: nhóm chia làm 4 nhóm rõ ràng — 5 bảng danh mục chung được nhân bản từ HQ xuống 2 chi nhánh; 7 bảng nghiệp vụ phát sinh hàng ngày được phân mảnh ngang về đúng chi nhánh; 4 bảng điều phối/bảo mật giữ tại HQ; và phần tài liệu/ảnh phi cấu trúc đặt ở MongoDB + MinIO.
> Sau đây em xin mời bạn **Tuấn** trình bày chi tiết về phân mảnh, nhân bản và cơ chế hợp nhất dữ liệu."

---

## PHẦN 2: NGUYỄN VĂN TUẤN (Trang 11 – 19 | ~5 phút)

### Trang 11 — Phân mảnh ngang, ngang dẫn xuất & 3 quy tắc đúng đắn (5:00 – 5:55)
> "Em chào thầy và các bạn, em là **Tuấn**, em xin tiếp tục phần thiết kế phân mảnh.
> Về **phân mảnh ngang**, bảng `orders`, `branch_inventory`, `staff`, `purchase_orders`, `serials` và `warranties` được tách trực tiếp theo khóa `branch_id` (`1` cho TP.HCM, `2` cho Hà Nội) bằng điều kiện `CHECK` trên từng shard và `PARTITION BY LIST` trên HQ.
> Riêng bảng chi tiết đơn hàng `order_items` áp dụng **phân mảnh ngang dẫn xuất** — tức là đi theo `branch_id` của đơn hàng cha `orders`, giúp khi JOIN đơn hàng với chi tiết đơn hàng thì 100% xử lý cục bộ trên cùng 1 máy, không tốn chi phí mạng.
> Cách chia này thỏa đủ 3 quy tắc đúng đắn: **đầy đủ** (mọi bản ghi đều thuộc 1 shard), **tái tạo** (gộp bằng UNION qua FDW ra đúng bảng gốc) và **tách rời** (không có đơn hàng nào bị trùng giữa 2 chi nhánh)."

### Trang 12 — Phân mảnh dọc 2 cấp (5:55 – 6:40)
> "Về **phân mảnh dọc**, nhóm thiết kế ở 2 cấp độ:
> - **Cấp 1 (bảo mật bảng SQL):** Tách bảng nhân sự thành `staff` (thông tin công việc đặt tại chi nhánh) và `staff_accounts` (mật khẩu băm `scrypt`, quyền hạn đặt tập trung tại HQ) liên kết qua `staff_id`.
> - **Cấp 2 (tách theo bản chất dữ liệu):** Tách riêng dữ liệu chuẩn 3NF vào PostgreSQL, thông số linh kiện bán cấu trúc vào cột `JSONB`, nhật ký tự do vào MongoDB và tệp ảnh nhị phân vào MinIO."

### Trang 13 — Nhân bản logic (WAL) & Vì sao chọn nhân bản (6:40 – 7:25)
> "Nhóm chỉ nhân bản **5 bảng ít thay đổi nhưng đọc rất nhiều** (`products`, `branches`, `customers`, `suppliers`, `rbac_perms`) theo cơ chế **Logical Replication** của PostgreSQL (`PUBLICATION` tại HQ → `SUBSCRIPTION` tại CN1, CN2).
> Lý do không dùng Physical Replication là vì Physical sao chép nguyên toàn bộ đĩa nên chi nhánh sẽ bị ở chế độ chỉ-đọc, không thể tự ghi đơn hàng. Còn Logical Replication cho phép đồng bộ đúng 5 bảng danh mục, trong khi mỗi chi nhánh vẫn tự do đọc/ghi các bảng nghiệp vụ riêng."

### Trang 14 — Lưu ảnh đồng bộ 3 hệ CSDL, khử trùng SHA-256 & chống xóa nhầm (7:25 – 8:05)
> "Chuyển sang phần **hợp nhất và dữ liệu phi cấu trúc**. Khi nhân viên tải lên một ảnh Build PC hoặc ảnh lỗi bảo hành, Backend tính mã băm `SHA-256` của tệp ảnh:
> - Nếu ảnh đã tồn tại trong bảng `media_registry` trên PostgreSQL thì **không lưu trùng** trên MinIO mà chỉ tăng bộ đếm tham chiếu `ref_count`.
> - Đồng thời gắn metadata và khóa logic `(entity_type, entity_id)` vào MongoDB để liên kết ngược về đúng đơn hàng hoặc phiếu bảo hành trên PostgreSQL."

### Trang 15 — Hồ sơ kỹ thuật & Chỉ mục trên MongoDB 9.0 (8:05 – 8:40)
> "Trên MongoDB 9.0, mỗi đơn Build PC, phiếu RMA hay sản phẩm có thể lưu ghi chú tự do, danh sách `tags` và kết quả chẩn đoán kỹ thuật. Nhóm tạo chỉ mục toàn văn `$text` có trọng số (ưu tiên `tags` và `title`), kết hợp tìm kiếm biểu thức chính quy cho tiếng Việt có dấu và chỉ mục `hashed` trên mã `sha256`."

### Trang 16 — Cơ chế tìm kiếm song song & Hợp nhất từ 3 nguồn (8:40 – 9:15)
> *(Chỉ vào luồng hợp nhất)*
> "Khi người dùng nhập một từ khóa tự do — ví dụ `FurMark`, `rè quạt` hay `coil-whine` — hệ thống truy vấn đồng thời **MongoDB** (tìm trong nhật ký/tag), **PostgreSQL** (tìm sản phẩm/đơn hàng/RMA) và **MinIO** (tìm theo mã ảnh SHA-256), sau đó gộp lại theo cặp khóa `(entity_type, entity_id)` để hiển thị thành một hồ sơ hoàn chỉnh duy nhất."

### Trang 17 – 18 — Kết quả tra cứu thực tế (9:15 – 9:45)
> "Trang 17 và 18 minh họa 2 kết quả thực tế khi tra cứu từ khóa `FurMark` và triệu chứng `rè quạt`: cùng một màn hình trả về đồng thời tổng tiền/trạng thái đơn hàng từ PostgreSQL, ghi chú kỹ thuật từ MongoDB và ảnh chụp thực tế từ MinIO."

### Trang 19 — Tổng kết & Chuyển sang Demo trực tiếp (9:45 – 10:00)
> "Tóm lại, nhóm đã hoàn thiện hệ thống thương mại thiết bị vi tính đáp ứng đầy đủ kiến trúc phân tán 3 nút trên mạng thật Tailscale và hợp nhất 3 loại dữ liệu cấu trúc – bán cấu trúc – phi cấu trúc.
> Sau đây nhóm em xin phép **Demo trực tiếp** hệ thống đang chạy trên 3 máy tính ạ."

---

## PHẦN 3: KỊCH BẢN DEMO TRỰC TIẾP TRÊN 3 MÁY TAILSCALE (10:00 – 15:00 | 5 phút)

> **Chuẩn bị trước khi lên bảng:**
> - Máy HQ, Máy 1 (CN1), Máy 2 (CN2) đều đã bật Tailscale và chạy Docker (`3/3 Nodes ONLINE`).
> - Mở sẵn 2 tab trình duyệt trên Máy HQ:
>   - Tab 1: `http://localhost:8080/shop.html` (Trang bán hàng)
>   - Tab 2: `http://localhost:8080/admin.html` (Trang quản trị — đăng nhập sẵn `admin@techtoyou.vn`)

### Bước 1 — Nguyên demo Bán hàng & Lọc bán cấu trúc JSONB (10:00 – 11:00)
1. Mở **Tab 1 (`shop.html`)**.
2. Chọn bộ lọc thông số kỹ thuật: VD chọn **RAM `32 GB`** hoặc **Nguồn `850W`** / **Socket `AM5`**.
3. Chỉ vào kết quả lọc và thanh SQL hiển thị câu truy vấn `specifications @> '{"socket":"AM5"}'::jsonb` dùng chỉ mục GIN.
   > **Lời nói:** *"Đây là phần tra cứu dữ liệu bán cấu trúc: thay vì tạo hàng chục cột rỗng cho từng loại linh kiện, thông số được lưu trong JSONB và lọc trực tiếp bằng toán tử `@>` dùng chỉ mục GIN."*

### Bước 2 — Nguyên demo Cụm 3 máy thật trên Tailscale (11:00 – 12:00)
1. Chuyển sang **Tab 2 (`admin.html`)** → mục **Giám sát cụm**.
2. Chỉ rõ **3/3 Nodes ONLINE** với 3 IP Tailscale thật khác nhau (`pg-hq :55400`, `pg-cn1 :55401`, `pg-cn2 :55402`), trạng thái `streaming` của Logical Replication và `6 FDW Partitions`.
3. Chạy thử **1 nút Query Demo** (`Partition Pruning` cho CN1 hoặc CN2) để cho thầy thấy `EXPLAIN ANALYZE` chỉ quét đúng 1 shard duy nhất, không quét shard còn lại.
   > **Lời nói:** *"Thưa thầy, trên màn hình là 3 máy thật kết nối qua Tailscale. Khi em lọc đơn hàng của chi nhánh 1, kế hoạch thực thi `EXPLAIN` của PostgreSQL tự động cắt tỉa phân mảnh, chỉ đẩy truy vấn xuống đúng máy CN1."*

### Bước 3 — Tuấn demo Nhân bản & Phân mảnh trực tiếp (12:00 – 13:15)
1. **Kiểm chứng Nhân bản (HQ → CN1 & CN2):**
   - Sang tab **Sản phẩm & Tồn kho**, sửa giá 1 sản phẩm (hoặc thêm 1 SKU demo nhanh) → quay lại tab **Giám sát cụm** bấm **Làm mới**, chỉ số `Replicated Products` ở cả `pg-cn1` và `pg-cn2` tự động cập nhật theo HQ qua WAL.
2. **Kiểm chứng Phân mảnh ngang (Tạo đơn POS):**
   - Bấm **Tạo đơn POS**, chọn chi nhánh **CN-HCM01** (hoặc **CN-HN01**), tạo 1 đơn hàng.
   - Quay lại tab **Giám sát cụm** → số lượng đơn hàng (`orders`) **chỉ tăng đúng ở shard chi nhánh đó**, shard kia giữ nguyên.

### Bước 4 — Tuấn demo Tra cứu Hợp nhất Phi cấu trúc (13:15 – 14:15)
1. Vào mục **Tra cứu hợp nhất** trên `admin.html`.
2. Bấm lần lượt 2 chip gợi ý: **`FurMark`** và **`rè quạt`** (hoặc **`coil-whine`**, **`liquid-metal`**).
3. Chỉ rõ tốc độ phản hồi (~25–30 ms) và 3 khung dữ liệu gộp chung trên 1 thẻ kết quả:
   - Khung trái: Dữ liệu có cấu trúc từ **PostgreSQL 3NF** (Khách hàng, tổng tiền, trạng thái, shard lưu trữ).
   - Khung phải: Nhật ký & tag kỹ thuật từ **MongoDB 9.0**.
   - Khung dưới: Ảnh hiện trường từ **MinIO S3** kèm mã băm **SHA-256**.

### Bước 5 — Tuấn demo Chịu lỗi / Ngắt kết nối 1 máy thật (14:15 – 15:00) *(Điểm ăn tiền nhất!)*
1. Trên **Máy 2 (`pg-cn2`)**, chạy `docker stop techcore-pg-cn2` (hoặc tắt mạng máy 2).
2. Trên Máy HQ bấm **Làm mới trạng thái** ở tab **Giám sát cụm**:
   - Giao diện lập tức báo **2/3 Nodes Hoạt động** (`pg-hq` & `pg-cn1` xanh, `pg-cn2` đỏ).
   - Mở tab **Đơn hàng** / **Tra cứu hợp nhất** → toàn bộ hệ thống & chi nhánh 1 **vẫn hoạt động bình thường**, không bị sập web.
3. Bật lại `docker start techcore-pg-cn2` trên Máy 2 → bấm **Làm mới** → tự động phục hồi **3/3 Nodes ONLINE**.
   > **Lời kết:** *"Phần trình bày và demo thực tế của nhóm em xin kết thúc tại đây. Em cảm ơn thầy và các bạn đã lắng nghe, nhóm em rất mong nhận được góp ý và câu hỏi từ thầy ạ."*

---

## PHỤ LỤC: 11 CÂU HỎI VẤN ĐÁP XÁC SUẤT CAO & CÁCH TRẢ LỜI LIỀN MẠCH

### 1. Tra cứu dữ liệu bán cấu trúc và phi cấu trúc khác nhau thế nào trong hệ thống em?
Thưa thầy, dữ liệu bán cấu trúc trong hệ thống em là các thông số kỹ thuật linh hoạt của từng loại linh kiện như socket CPU, dung lượng RAM hay công suất nguồn, được lưu trong cột `JSONB` của PostgreSQL và tra cứu trực tiếp bằng toán tử `@>` kết hợp chỉ mục GIN (`jsonb_path_ops`). Còn dữ liệu phi cấu trúc là các văn bản nhật ký lắp ráp, biên bản chẩn đoán lỗi bảo hành lưu trên MongoDB và các tệp ảnh nhị phân lưu trên MinIO; khi tra cứu thì hệ thống dùng chỉ mục toàn văn `$text` của MongoDB kết hợp đối chiếu mã băm `SHA-256` để lấy ảnh từ MinIO.

### 2. Em hợp nhất dữ liệu cấu trúc, bán cấu trúc và phi cấu trúc lại bằng cách nào?
Thưa thầy, nhóm em hợp nhất 3 loại dữ liệu thông qua khóa liên kết logic gồm cặp `(entity_type, entity_id)` — ví dụ như mã đơn hàng `DH-2611-083` hay mã bảo hành `RMA-2611-12` — kết hợp với mã băm `sha256` của tệp ảnh. Khi người dùng nhập từ khóa tìm kiếm, Backend sẽ truy vấn song song vào PostgreSQL để lấy thông tin 3NF và JSONB, vào MongoDB để lấy nhật ký kỹ thuật, và vào MinIO để lấy ảnh đính kèm, sau đó gộp tất cả lại theo đúng khóa định danh thành một hồ sơ hoàn chỉnh duy nhất trả về giao diện.

### 3. Hệ thống em phân mảnh ngang, ngang dẫn xuất và phân mảnh dọc ở đâu?
Thưa thầy, nhóm em áp dụng phân mảnh ngang cho 6 bảng nghiệp vụ phát sinh hàng ngày là đơn hàng, tồn kho, nhân sự, phiếu nhập, serial và bảo hành, tách theo khóa `branch_id` với giá trị 1 cho chi nhánh TP.HCM và 2 cho chi nhánh Hà Nội. Riêng bảng chi tiết đơn hàng `order_items` được phân mảnh ngang dẫn xuất đi theo `branch_id` của đơn hàng cha `orders`, giúp khi JOIN đơn hàng với chi tiết đơn hàng thì xử lý hoàn toàn cục bộ tại chi nhánh mà không tốn băng thông mạng. Còn về phân mảnh dọc, nhóm tách bảng nhân sự thành `staff` lưu tại chi nhánh và `staff_accounts` chứa mật khẩu băm `scrypt` với quyền hạn lưu tập trung tại trụ sở HQ nối qua `staff_id`, đồng thời tách riêng dữ liệu 3NF, JSONB, tài liệu và ảnh ra đúng hệ quản trị chuyên biệt.

### 4. Cách phân mảnh của em có thỏa 3 quy tắc đúng đắn không?
Thưa thầy, cách phân mảnh của nhóm em đảm bảo đủ cả 3 quy tắc đúng đắn. Thứ nhất là tính đầy đủ vì mọi bản ghi nghiệp vụ đều có `branch_id` thuộc tập `{1, 2}` nên chắc chắn rơi vào đúng một phân mảnh. Thứ hai là tính tái tạo vì trên máy HQ nhóm dùng bảng cha `PARTITION BY LIST (branch_id)` gắn các phân mảnh từ xa qua `postgres_fdw`, nên khi truy vấn trên bảng cha sẽ tự động gộp lại đủ dữ liệu gốc. Thứ ba là tính tách rời vì trên từng shard chi nhánh đều đặt ràng buộc `CHECK (branch_id = 1)` hoặc `CHECK (branch_id = 2)` nên không thể xảy ra trùng lặp dữ liệu giữa hai chi nhánh.

### 5. Em nhân bản những bảng nào? Vì sao không nhân bản hết?
Thưa thầy, nhóm chỉ nhân bản đúng 5 bảng danh mục có đặc điểm đọc nhiều nhưng ít thay đổi là `products`, `branches`, `customers`, `suppliers` và `rbac_perms` từ trụ sở HQ xuống hai chi nhánh. Việc nhân bản 5 bảng này giúp chi nhánh đọc danh mục nhanh ngay tại chỗ và vẫn tiếp tục bán hàng được nếu máy HQ mất kết nối. Nhóm không nhân bản các bảng giao dịch như đơn hàng, tồn kho hay serial vì các bảng này phát sinh ghi liên tục, nếu nhân bản toàn bộ sẽ dễ gây xung đột dữ liệu giữa các chi nhánh và tốn băng thông mạng không cần thiết.

### 6. Cơ chế nhân bản trong hệ thống em hoạt động như thế nào?
Thưa thầy, hệ thống dùng cơ chế nhân bản logic (Logical Replication) theo mô hình Publisher – Subscriber trên PostgreSQL 19 với cấu hình `wal_level = logical`. Trụ sở HQ tạo `PUBLICATION pub_global_catalog` cho 5 bảng danh mục, còn mỗi chi nhánh tạo `SUBSCRIPTION sub_global_catalog` kết nối qua IP Tailscale của HQ kèm một replication slot riêng. Khi HQ thêm, sửa hoặc xóa dữ liệu, PostgreSQL ghi vào nhật ký WAL rồi tiến trình `walsender` giải mã thành từng dòng thay đổi và đẩy theo luồng streaming bất đồng bộ sang tiến trình `apply worker` ở từng chi nhánh để cập nhật ngay; nếu chi nhánh tạm rớt mạng, slot trên HQ sẽ giữ lại thay đổi trong WAL và tự động đồng bộ bù khi chi nhánh kết nối lại.

### 7. Vì sao em dùng Logical Replication mà không dùng Physical Replication?
Thưa thầy, nếu dùng Physical Replication thì PostgreSQL sẽ sao chép nguyên toàn bộ ổ đĩa ở mức vật lý nên các máy chi nhánh sẽ bị ở chế độ chỉ-đọc, không thể tự tạo đơn hàng hay ghi nhận phiếu bảo hành mới. Trong khi đó, Logical Replication hoạt động qua cơ chế `PUBLICATION` và `SUBSCRIPTION` dựa trên nhật ký WAL, cho phép đồng bộ chọn lọc đúng 5 bảng danh mục từ HQ xuống, còn các bảng nghiệp vụ riêng của chi nhánh thì từng chi nhánh vẫn toàn quyền đọc ghi độc lập.

### 8. Nếu máy HQ bị tắt hoặc rớt mạng, chi nhánh có bán hàng được không?
Thưa thầy là vẫn bán hàng được bình thường nhờ cơ chế tự trị cục bộ. Do mỗi chi nhánh đã có sẵn bản sao 5 bảng danh mục được nhân bản từ trước cùng toàn bộ tồn kho và đơn hàng của riêng mình, nên khi máy HQ bị tắt, Backend sẽ tự động chuyển sang đọc danh mục từ shard chi nhánh đang hoạt động và ghi trực tiếp đơn hàng mới xuống shard đó; đến khi máy HQ bật lại thì hệ thống tự kết nối và đồng bộ lại bình thường.

### 9. Nếu 1 chi nhánh bị tắt (ví dụ Máy 2 HN01 tắt), toàn hệ thống có bị sập không?
Thưa thầy là không, vì Backend kiểm tra trạng thái từng nút CSDL một cách độc lập. Khi Máy 2 bị tắt, màn hình giám sát sẽ lập tức báo cụm đang ở chế độ 2/3 nút hoạt động, còn trụ sở HQ và Chi nhánh 1 vẫn bán hàng, lọc thông số sản phẩm và tra cứu hợp nhất bình thường; ngay khi Máy 2 được bật lại, hệ thống tự phát hiện và phục hồi trạng thái 3/3 nút hoạt động mà không cần khởi động lại máy HQ.

### 10. Em lưu ảnh thế nào để không bị trùng lặp và không bị xóa nhầm ảnh đang dùng chung?
Thưa thầy, mỗi khi có ảnh tải lên, hệ thống sẽ tính mã băm `SHA-256` từ nội dung tệp và kiểm tra trong bảng `media_registry` trên PostgreSQL. Nếu mã băm này đã tồn tại thì hệ thống không lưu thêm bản sao thứ hai trên MinIO mà chỉ tăng bộ đếm tham chiếu `ref_count` lên 1. Ngược lại, khi xóa một đơn hàng hay phiếu bảo hành có gắn ảnh, hệ thống chỉ giảm `ref_count` và chỉ xóa tệp thật trên MinIO khi `ref_count` về 0, nhờ vậy vừa tiết kiệm dung lượng vừa tránh xóa nhầm ảnh mà hồ sơ khác đang dùng chung.

### 11. Khi khách hàng tìm kiếm dữ liệu phi cấu trúc trên trang bán hàng, có bị lộ ghi chú nội bộ không?
Thưa thầy là không, vì API tìm kiếm dành cho khách hàng được tách phạm vi bảo mật rõ ràng. Ở trang bán hàng công khai, chế độ tìm kiếm chỉ trả về hồ sơ kỹ thuật của sản phẩm và chặn hoàn toàn các đơn hàng hay phiếu bảo hành của người khác. Còn muốn xem nhật ký lắp ráp hay ảnh bảo hành cá nhân thì khách phải đăng nhập vào trang tài khoản, khi đó hệ thống lọc chặt theo đúng mã `customer_id` của chính khách hàng đó.


