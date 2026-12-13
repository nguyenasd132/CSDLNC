# Kịch Bản Thuyết Trình 15 Phút Kèm Live Demo — Đồ Án CSDL Nâng Cao

- **Đề tài:** Hệ thống các cửa hàng thương mại thiết bị vi tính
- **Trọng tâm:** Thiết kế CSDL Phân tán & Hợp nhất Dữ liệu Cấu trúc · Bán cấu trúc · Phi cấu trúc
- **Giảng viên hướng dẫn:** TS. Văn Thế Thành — Trưởng bộ môn Công nghệ Giáo dục, Khoa CNTT (HCMUE)
- **Nhóm thực hiện (2 thành viên):**
  - **Thành viên 1:** Dương Trung Nguyên — `50.01.104.102` (**Trang 1 – 14** + Demo 1 & Demo 4)
  - **Thành viên 2:** Nguyễn Văn Tuấn — `50.01.104.175` (**Trang 15 – 28** + Demo 2 & Demo 3)
- **Tệp trình chiếu:** `docs/BaoCao_CSDLNC_HeThongViTinh_HCMUE.pptx` (**28 trang · 14 + 14**)

---

## 0. Checklist Chuẩn Bị 5 Phút Trước Khi Báo Cáo

```bash
# 1. Đảm bảo toàn bộ 6 container dịch vụ đang chạy khỏe mạnh
#    (3 nút PostgreSQL + 1 MongoDB + 1 MinIO + 1 Web/API)
docker compose up -d
docker ps --format "table {{.Names}}\t{{.Status}}"

# 2. Mở sẵn 3 tab trình duyệt (phóng to 110% để chữ trên máy chiếu rõ nét):
#    - Tab 1: http://localhost:8080/shop.html     (Kênh Bán hàng & Build PC)
#    - Tab 2: http://localhost:8080/index.html    (Trang Quản trị · Cụm DB · Tra cứu Hợp nhất)
#    - Tab 3: http://localhost:9001/              (MinIO Console — đăng nhập sẵn vào bucket techcore-media)

# 3. (Hoặc) Chạy kịch bản Live Demo Slow-Mo tự động nổi bật từng thao tác (12 bước):
python3 tests/demo_slowmo_live.py
# Chế độ dừng chờ nhấn Enter từng bước (để người thuyết trình làm chủ nhịp nói):
STEP_MODE=1 python3 tests/demo_slowmo_live.py

# 4. Nếu demo tay: Mở sẵn 1 cửa sổ Terminal chữ to, gõ sẵn lệnh chờ (chưa nhấn Enter):
#    docker stop techcore-pg-hq
```

> **Phối hợp 2 người mượt mà:**
> - Khi **Nguyên** trình bày (**Trang 1 – 14**, `00:00 – 05:50`), **Tuấn** đứng bên máy bấm chuyển slide đúng nhịp.
> - Khi **Tuấn** trình bày (**Trang 15 – 28**, `05:50 – 11:30`), **Nguyên** bấm chuyển slide và chuẩn bị sẵn Tab trình duyệt.
> - Khi **Live Demo** (`11:30 – 15:00`), người thao tác bấm gọn dứt khoát, người thuyết minh chỉ ngay điểm nhấn CSDL trên màn hình.

---

## PHẦN 1 — DƯƠNG TRUNG NGUYÊN (`00:00 – 05:50` · Trang 1 – 14)

### Trang 1 — Trang Bìa (`00:00 – 00:20`, 20s)
> *"Em xin kính chào TS. Văn Thế Thành và các bạn. Nhóm em gồm 2 thành viên là Dương Trung Nguyên và Nguyễn Văn Tuấn. Hôm nay nhóm xin trình bày báo cáo đồ án môn Cơ sở Dữ liệu Nâng cao với đề tài: Hệ thống các cửa hàng thương mại thiết bị vi tính — trọng tâm là thiết kế CSDL phân tán và hợp nhất dữ liệu cấu trúc, bán cấu trúc, phi cấu trúc. Báo cáo dài 15 phút gồm 28 trang chia đều 2 thành viên và 3 phút rưỡi trình diễn trực tiếp."*

### Trang 2 — Bài Toán Thực Tế & Định Hướng Giải Pháp (`00:20 – 00:50`, 30s)
> *"Xuất phát từ mô hình chuỗi cửa hàng vi tính vận hành tại TP.HCM và Hà Nội, hệ thống giải quyết 3 bài toán cốt lõi: (1) tránh ngưng bán khi đứt kết nối Trụ sở bằng cụm CSDL phân tán 3 nút kèm tự trị cục bộ; (2) tách và hợp nhất 3 loại dữ liệu cấu trúc – bán cấu trúc – phi cấu trúc tránh làm nặng SQL; và (3) tra cứu hợp nhất hậu mãi chỉ từ 1 ô tìm kiếm dưới 150 ms."*

### Trang 3–4 — 5 Công Nghệ Cốt Lõi & Lý Do Lựa Chọn (`00:50 – 01:45`, 55s)
> *(Trang 3 — 25s):* *"Hệ thống đóng gói thành **6 container dịch vụ độc lập** xoay quanh 5 công nghệ trọng tâm: tầng lưu trữ gồm **3 nút PostgreSQL 19** cho dữ liệu có cấu trúc, **MongoDB 9.0** cho dữ liệu bán cấu trúc và **MinIO S3** cho kho ảnh phi cấu trúc; tầng hạ tầng dùng **Docker Compose** và mạng riêng ảo **Tailscale VPN** kết nối 3 máy chủ khác mạng."*
>
> *(Trang 4 — 30s):* *"PostgreSQL 19 bảo đảm giao dịch ACID, phân mảnh, FDW, WAL và JSONB (0.36 ms), nhưng nhóm không lưu ảnh lớn vào SQL để tránh phình bảng và nghẽn đồng bộ WAL. Nhật ký kỹ thuật biến động tách sang MongoDB 9.0 (tìm toàn văn tiếng Việt có trọng số), còn ảnh tách sang MinIO S3 (khử trùng SHA-256 tiết kiệm 50%). Docker cô lập từng container và Tailscale mã hóa WireGuard xuyên NAT không cần mở cổng router."*

### Trang 5–7 — Ứng Dụng Thực Tế Gắn Kết Trực Tiếp Với CSDL (`01:45 – 02:45`, 60s)
> *(Trang 5 — 20s):* *"Trên kênh bán hàng: đổi showroom TP.HCM hay Hà Nội sẽ truy vấn tồn kho trực tiếp từ đúng nút CSDL chi nhánh đó; còn thông số kỹ thuật riêng của từng linh kiện đọc từ cột `JSONB`."*
>
> *(Trang 6 — 20s):* *"Trên công cụ Build PC 8 linh kiện: hệ thống đọc `JSONB` để đối chiếu tương thích phần cứng tự động; khách chọn nhận hàng ở miền nào thì đơn hàng và trừ tồn kho định tuyến ghi thẳng về nút CSDL miền đó."*
>
> *(Trang 7 — 20s):* *"Trên trang Quản trị chuỗi: báo cáo doanh thu gom tự động từ 2 chi nhánh qua `postgres_fdw`, hỗ trợ điều chuyển hàng 2 pha liên kho và quản lý 17 mã Serial nối trực tiếp sang MongoDB và MinIO."*

### Trang 8 — Kiến Trúc Tổng Thể 6 Container Dịch Vụ (`02:45 – 03:15`, 30s)
> *"Trên sơ đồ kiến trúc, 6 container dịch vụ được đánh số rõ ràng: Containers #1 đến #3 là cụm 3 nút PostgreSQL 19 phân tán (`pg-hq` :55400 phát đồng bộ WAL và gom báo cáo FDW; `pg-cn1` TP.HCM :55401 và `pg-cn2` Hà Nội :55402 tự ghi đơn và tự trị khi ngắt HQ). Containers #4 và #5 là MongoDB 9.0 và MinIO S3 hợp nhất với SQL qua Mã Đơn/Bảo hành và mã `SHA-256`; Container #6 là dịch vụ điều phối truy vấn và Web."*

### Trang 9 — Cơ Chế Định Tuyến Đọc/Ghi & 4 Tính Trong Suốt (`03:15 – 03:45`, 30s)
> *"Bộ định tuyến phân loại 3 luồng: giao dịch bán hàng ghi thẳng tại nút chi nhánh (`0.30 ms`); danh mục chung ghi 1 lần tại Trụ sở rồi nhân bản WAL; báo cáo toàn chuỗi gom qua FDW hoặc tự gom song song khi ngắt Trụ sở — đảm bảo đủ 4 tính chất chuẩn lý thuyết: Trong suốt phân mảnh, Trong suốt vị trí, Trong suốt nhân bản và Tự trị cục bộ."*

### Trang 10 — Chiến Lược Phân Bố Dữ Liệu (`03:45 – 04:10`, 25s)
> *"16 bảng PostgreSQL và 2 kho phi quan hệ chia thành 4 nhóm rõ ràng: 5 bảng danh mục chung nhân bản WAL xuống 2 chi nhánh; 7 bảng nghiệp vụ phân mảnh ngang tại từng nút chi nhánh; 4 bảng điều phối & bảo mật đặt riêng tại Trụ sở; cùng 2 tập tài liệu MongoDB và kho ảnh MinIO."*

### Trang 11 — Phân Mảnh Ngang Nguyên Thủy & 3 Quy Tắc (`04:10 – 04:35`, 25s)
> *"Hình bên trái minh họa trực tiếp bảng `orders` cắt ngang theo từng hàng: các dòng `branch_id = 1` đưa về nút TP.HCM, dòng `branch_id = 2` đưa về nút Hà Nội (áp dụng cho 6 bảng nghiệp vụ), thỏa mãn chặt chẽ 3 quy tắc đúng đắn: Đầy đủ, Tái tạo qua phép hợp `UNION ALL/FDW`, và Tách biệt bằng ràng buộc cứng `CHECK(branch_id)`."*

### Trang 12 — Phân Mảnh Ngang Dẫn Xuất (`orders` ➔ `order_items`) (`04:35 – 05:00`, 25s)
> *"Trang này đối chiếu rõ lợi ích của Phân mảnh Ngang Dẫn Xuất cho bảng con `order_items`: nếu không dùng dẫn xuất (bên trái), bảng cha nằm ở Hà Nội còn chi tiết đơn nằm nút khác khiến mỗi lần mở hóa đơn phải nối xuyên mạng chậm và không xem được khi đứt HQ. Khi dùng phân mảnh dẫn xuất (bên phải), bảng con mang khóa ngoại ghép `(branch_id, order_id)` đi cùng đơn hàng cha trên cùng nút ➔ Local Join 100% tại chỗ chỉ 0.30 ms."*

### Trang 13 — Phân Mảnh Dọc 2 Cấp (`05:00 – 05:25`, 25s)
> *"Ở cấp 1 trong PostgreSQL, bảng Nhân viên được cắt dọc theo cột: giữ `staff_id` và thông tin ca làm tại chi nhánh, còn cột Email & Mật khẩu mã hóa tách riêng về bảng `staff_accounts` tại Trụ sở và tái tạo không mất mát bằng Natural Join qua `staff_id`. Ở cấp 2, hồ sơ đơn hàng/bảo hành tách dọc sang 3 kho tương ứng 3 loại dữ liệu: Cấu trúc, Bán cấu trúc và Phi cấu trúc."*

### Trang 14 — Cơ Chế Nhân Bản Logic (WAL) & Chuyển Lời (`05:25 – 05:50`, 25s)
> *"Nhóm sử dụng Nhân bản Logic (Logical Replication) phát luồng nhật ký WAL cho đúng 5 bảng danh mục từ Trụ sở xuống 2 chi nhánh, thay vì Nhân bản Vật lý vốn khóa chi nhánh ở chế độ chỉ đọc và sao chép cả bảng mật khẩu nhân sự.*
> *Phần trình bày 14 trang đầu của em xin dừng tại đây, mời bạn Nguyễn Văn Tuấn tiếp tục từ trang 15 ạ!"*

---

## PHẦN 2 — NGUYỄN VĂN TUẤN (`05:50 – 11:30` · Trang 15 – 28)

### Trang 15 — Truy Vấn Liên Máy (`postgres_fdw`) & Lọc Phân Vùng (`05:50 – 06:20`, 30s)
> *"Em xin kính chào thầy và các bạn, em là Nguyễn Văn Tuấn xin tiếp nối 14 trang sau. Tại Trụ sở, `postgres_fdw` kết hợp `PARTITION BY LIST (branch_id)`: khi truy vấn lọc riêng Hà Nội (`branch_id = 2`), Partition Pruning loại bỏ hoàn toàn nút TP.HCM trước khi gửi gói tin qua mạng — giảm từ 2.92 ms xuống 1.14 ms, nhanh gấp 2.56 lần như ảnh `EXPLAIN` thực tế bên phải."*

### Trang 16 — Toàn Vẹn Kho Phân Tán: Điều Chuyển 2 Pha & Kiểm Soát Tranh Chấp (`06:20 – 06:50`, 30s)
> *"Điều chuyển hàng liên chi nhánh áp dụng 2 pha kèm hoàn trả bù trừ bảo toàn 100% tổng tồn. Khi 2 khách cùng đặt sản phẩm cuối cùng đồng thời, nút chi nhánh kết hợp khóa dòng tuần tự (Row Lock), ràng buộc `CHECK (qty >= 0)` và Trigger kiểm tra số dư — đảm bảo 1 đơn thành công và đơn còn lại từ chối an toàn, không bao giờ xuất vượt tồn thực tế."*

### Trang 17 — Kiểm Chứng Tự Trị Cục Bộ Khi Ngắt Trụ Sở (`06:50 – 07:15`, 25s)
> *"Ảnh trái là bằng chứng khi dừng thật container Trụ sở `pg-hq`: hệ thống tự bật chế độ Tự trị cục bộ. Như sơ đồ phải minh họa, dù kết nối HQ ngắt đỏ, cả 2 nút TP.HCM và Hà Nội vẫn xanh, đọc bản sao 33 sản phẩm tại chỗ để tiếp tục bán hàng và tự chuyển báo cáo sang gom trực tiếp (Scatter-Gather)."*

### Trang 18 — Phân Tích Định Lý CAP Trong Hệ Thống (`07:15 – 07:45`, 30s)
> *"Nhìn vào Tam giác CAP bên trái khi xảy ra phân vùng mạng (P), hệ thống áp dụng chiến lược cân bằng theo từng nhóm nghiệp vụ: ưu tiên **Sẵn sàng (AP)** cho bán hàng, xem tồn kho, tạo đơn và mở hóa đơn tại chỗ; đồng thời ưu tiên **Nhất quán (CP)** bằng cách tạm khóa sửa giá gốc, điều chuyển liên kho và cấp mật khẩu mới cho tới khi Trụ sở phục hồi — đúng mô hình thực tế của các chuỗi bán lẻ lớn."*

### Trang 19 — Hạ Tầng Triển Khai: 6 Container Trên 3 Máy Chủ & Tailscale VPN (`07:45 – 08:05`, 20s)
> *"Về hạ tầng, nhóm phân biệt rành mạch: hệ thống gồm **6 container dịch vụ** phân bổ triển khai trên **3 máy chủ** (máy Trụ sở giữ 4 container `pg-hq`, MongoDB, MinIO, Web/API; mỗi máy chi nhánh giữ 1 container PostgreSQL độc lập), kết nối bảo mật bằng mạng riêng ảo Tailscale mã hóa WireGuard (`100.x.y.z`) mà không cần mở cổng mạng công khai."*

### Trang 20 — Luồng Dữ Liệu Xuyên 3 Hệ CSDL (`08:05 – 08:25`, 20s)
> *"Sơ đồ 6 bước chuyển tiếp sang phần Hợp nhất dữ liệu: Giai đoạn 1 ghi nhận đơn Build PC có cấu trúc tại Hà Nội và nâng hạng ở Trụ sở; Giai đoạn 2 lưu ảnh bàn giao phi cấu trúc lên MinIO (`SHA-256`) và ghi nhật ký đo nhiệt bán cấu trúc vào MongoDB để sẵn sàng truy xuất gộp."*

### Trang 21 — Đồng Bộ Ảnh 3 Hệ CSDL, Khử Trùng SHA-256 & Đếm Tham Chiếu (`08:25 – 08:50`, 25s)
> *"Mỗi tệp ảnh tải lên đều được tạo vân tay số `SHA-256`. Nếu ảnh đã có trên MinIO, hệ thống không ghi bản sao thứ 2 mà chỉ tăng bộ đếm lượt tham chiếu trong sổ ảnh PostgreSQL và cập nhật liên kết ở MongoDB. Cơ chế đếm tham chiếu (Reference Counting) đảm bảo gỡ ảnh khỏi 1 đơn hàng sẽ chỉ giảm đếm `2 ➔ 1` mà giữ nguyên ảnh gốc cho sản phẩm mẫu; chỉ xóa trên MinIO khi đếm về 0."*

### Trang 22 — Tài Liệu Bán Cấu Trúc & 8 Chỉ Mục MongoDB 9.0 (`08:50 – 09:15`, 25s)
> *"Trên MongoDB 9.0, mỗi tài liệu lưu linh hoạt chỉ số nhiệt độ, ghi chú và mảng thẻ, được tối ưu bằng 8 chỉ mục: tìm toàn văn có trọng số đặt `default_language = "none"` để giữ nguyên dấu tiếng Việt; khóa nối 1-1 sang SQL & lọc thẻ; và chỉ mục băm Hashed `O(1)` tra ngược tức thì mã `SHA-256`."*

### Trang 23–25 — Truy Vấn Hợp Nhất 3 Loại Dữ Liệu & Kiểm Chứng Thực Tế (`09:15 – 10:15`, 60s)
> *(Trang 23 — 20s):* *"Từ 1 ô tìm kiếm duy nhất, hệ thống quét song song MongoDB 9.0, 3 nút PostgreSQL và kho MinIO rồi thực hiện Federated Join theo Mã Đơn/Bảo hành trả về 1 hồ sơ gộp cả 2 chiều trong ~142 ms."*
>
> *(Trang 24 — 20s):* *"Kiểm chứng 1: gõ `'FurMark'` (chỉ có ở MongoDB) tự truy ngược chính xác đơn `DH-2611-083` ở nút Hà Nội kèm ảnh bàn giao từ MinIO; nhập 8 ký tự đầu mã `SHA-256` cũng tìm ra ngay."*
>
> *(Trang 25 — 20s):* *"Kiểm chứng 2: gõ tiếng Việt có dấu `'rè quạt'` mở ngay phiếu bảo hành `RMA-2611-12` (TP.HCM), mã Serial và ảnh lỗi; đối chiếu MinIO Console xác nhận tệp ảnh vật lý phân cấp theo `SHA-256`."*

### Trang 26–27 — Đánh Giá Thực Nghiệm & Kiểm Chứng CSDL (`10:15 – 11:00`, 45s)
> *(Trang 26 — 20s):* *"Đo 15 lượt trên cụm thật: đọc trực tiếp tại chi nhánh chỉ `0.30 ms`, lọc `JSONB` `0.36 ms`, và lọc riêng 1 chi nhánh qua FDW đạt `1.14 ms` — nhanh gấp `2.56×` so với gom toàn chuỗi (`2.92 ms`)."*
>
> *(Trang 27 — 25s):* *"Các truy vấn hợp nhất 3 loại dữ liệu đều dưới `150 ms`, khử trùng `SHA-256` tiết kiệm `50%` dung lượng ảnh, và toàn bộ `38/38` bài kiểm chứng CSDL tự động (`25/25` phân tán & `13/13` hợp nhất) trên cụm 6 container đều đạt `100%`."*

### Trang 28 — Tổng Kết, Hướng Phát Triển & Mở Màn Live Demo (`11:00 – 11:30`, 30s)
> *"Tổng kết 4 kết quả đạt được và 3 hướng mở rộng: đồng bộ bù Outbox khi phục hồi Trụ sở, dự phòng tự động mở rộng N chi nhánh, và tìm ảnh lỗi tương đồng bằng vector AI. Xin chân thành cảm ơn TS. Văn Thế Thành và các bạn đã lắng nghe. Sau đây em và bạn Nguyên xin phép trình diễn trực tiếp 4 tình huống trên hệ thống đang chạy ạ!"*

---

## PHẦN 3 — LIVE DEMO TRỰC TIẾP (`11:30 – 15:00` · 3 Phút 30 Giây)

1. **Demo 1 (`11:30 – 12:20` · 50s — Dương Trung Nguyên · Tab 1):**
   - Đổi showroom TP.HCM ⟷ Hà Nội chỉ rõ tồn kho đọc trực tiếp từ từng nút CSDL; mở **Build PC** chứng minh đối chiếu tương thích `JSONB` và định tuyến đơn về chi nhánh nhận.
2. **Demo 2 (`12:20 – 13:20` · 60s — Nguyên gõ lệnh, Nguyễn Văn Tuấn thuyết minh · Tab 2 + Terminal):**
   - Chọn `branch_id = 2` bấm **EXPLAIN Partition Pruning** (chỉ quét `orders_cn2`, bỏ qua TP.HCM).
   - Gõ `docker stop techcore-pg-hq` ➔ bấm **Làm mới** chứng minh hệ thống tự bật **Tự trị cục bộ** (`pg-hq OFFLINE`, 2 nút chi nhánh `ONLINE` vẫn tải sản phẩm/tồn kho bình thường).
3. **Demo 3 (`13:20 – 14:20` · 60s — Nguyễn Văn Tuấn · Tab 2 + Tab 3 MinIO; Nguyên chạy ngầm `docker start techcore-pg-hq`):**
   - Tra cứu hợp nhất **`FurMark`** ➔ mở hồ sơ gộp đủ 3 nguồn (PostgreSQL `pg-cn2` + MongoDB + ảnh MinIO).
   - Tra cứu tiếng Việt **`rè quạt`** ➔ mở phiếu bảo hành `RMA-2611-12` (TP.HCM) & Serial; qua Tab 3 MinIO Console chỉ tệp gốc tại `objects/sha256/5e/`.
4. **Demo 4 (`14:20 – 15:00` · 40s — Dương Trung Nguyên):**
   - Dán 8 ký tự mã `SHA-256` (`5e21b8e4`) tra ngược `O(1)` ra đơn hàng dùng ảnh.
   - Quay lại mục **Cụm Phân tán DB** bấm **Làm mới** xác nhận cụm khôi phục **3/3 nút xanh** & kết thúc mời Thầy đặt câu hỏi!
