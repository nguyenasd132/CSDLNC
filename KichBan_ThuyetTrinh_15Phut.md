# Kịch Bản Thuyết Trình 15 Phút Kèm Live Demo — Đồ Án CSDL Nâng Cao

- **Đề tài:** Hệ thống các cửa hàng thương mại thiết bị vi tính
- **Trọng tâm:** Thiết kế CSDL Phân tán & Hợp nhất Dữ liệu Cấu trúc · Bán cấu trúc · Phi cấu trúc
- **Giảng viên hướng dẫn:** TS. Văn Thế Thành — Trưởng bộ môn Công nghệ Giáo dục, Khoa CNTT (HCMUE)
- **Nhóm thực hiện (2 thành viên):**
  - **Thành viên 1:** Dương Trung Nguyên — `50.01.104.102` (**Trang 1 – 13** + Demo 1 & Demo 4)
  - **Thành viên 2:** Nguyễn Văn Tuấn — `50.01.104.175` (**Trang 14 – 26** + Demo 2 & Demo 3)
- **Tệp trình chiếu:** `BaoCao_CSDLNC_HeThongViTinh_HCMUE.pptx` (**26 trang · 13 + 13**)

---

## 0. Checklist Chuẩn Bị 5 Phút Trước Khi Báo Cáo

```bash
# 1. Đảm bảo toàn bộ 6 container đang chạy khỏe mạnh
docker compose up -d
docker ps --format "table {{.Names}}\t{{.Status}}"

# 2. Mở sẵn 3 tab trình duyệt (phóng to 110% để chữ trên máy chiếu rõ nét):
#    - Tab 1: http://localhost:8080/              (Kênh Bán hàng & Build PC)
#    - Tab 2: http://localhost:8080/admin.html    (Trang Quản trị · Cụm DB · Tra cứu Hợp nhất)
#    - Tab 3: http://localhost:9001/              (MinIO Console — đăng nhập sẵn vào bucket techcore-media)

# 3. Mở sẵn 1 cửa sổ Terminal chữ to, gõ sẵn lệnh chờ (chưa nhấn Enter):
#    docker stop techcore-pg-hq
```

> **Phối hợp 2 người mượt mà:**
> - Khi **Nguyên** trình bày (**Trang 1 – 13**, `00:00 – 05:45`), **Tuấn** đứng bên máy bấm chuyển slide đúng nhịp.
> - Khi **Tuấn** trình bày (**Trang 14 – 26**, `05:45 – 11:30`), **Nguyên** bấm chuyển slide và chuẩn bị sẵn Tab trình duyệt.
> - Khi **Live Demo** (`11:30 – 15:00`), người thao tác bấm gọn dứt khoát, người thuyết minh chỉ ngay điểm nhấn CSDL trên màn hình.

---

## PHẦN 1 — DƯƠNG TRUNG NGUYÊN (`00:00 – 05:45` · Trang 1 – 13)

### Trang 1 — Trang Bìa (`00:00 – 00:20`, 20s)
> *"Em xin kính chào TS. Văn Thế Thành và các bạn. Nhóm em gồm 2 thành viên là Dương Trung Nguyên và Nguyễn Văn Tuấn. Hôm nay nhóm xin trình bày báo cáo đồ án môn Cơ sở Dữ liệu Nâng cao với đề tài: Hệ thống các cửa hàng thương mại thiết bị vi tính — tập trung vào thiết kế CSDL phân tán và hợp nhất dữ liệu cấu trúc, bán cấu trúc, phi cấu trúc. Bài báo cáo dài 15 phút gồm 26 trang chia đều cho 2 thành viên và 3 phút rưỡi trình diễn trực tiếp trên hệ thống."*

### Trang 2 — Bài Toán Thực Tế & Định Hướng Giải Pháp CSDL (`00:20 – 00:50`, 30s)
> *"Xuất phát từ mô hình chuỗi cửa hàng vi tính có 2 chi nhánh tại TP.HCM và Hà Nội, hệ thống giải quyết 3 bài toán cốt lõi:*
> *1. Giảm độ trễ truy cập liên miền và tránh ngưng bán khi đứt đường truyền về Trụ sở ➔ thiết kế CSDL phân tán 3 nút kèm tự trị cục bộ.*
> *2. Ba loại dữ liệu có bản chất rất khác nhau và tệp ảnh lớn dễ làm nặng SQL ➔ tách riêng và hợp nhất 3 loại dữ liệu: Cấu trúc, Bán cấu trúc và Phi cấu trúc.*
> *3. Hậu mãi, bảo hành rời rạc ➔ xây dựng cơ chế truy vấn hợp nhất cả 3 nguồn từ 1 ô tìm kiếm duy nhất phản hồi dưới 150 mili-giây."*

### Trang 3 — Tổng Hợp Công Nghệ Lưu Trữ & Hạ Tầng Phân Tán (`00:50 – 01:15`, 25s)
> *"Hệ thống sử dụng 5 công nghệ trọng tâm cho lưu trữ và phân tán:*
> *- Ở tầng lưu trữ là 3 hệ quản trị tương ứng 3 loại dữ liệu: **PostgreSQL 16** chạy 3 nút cho dữ liệu có cấu trúc, **MongoDB 7** cho dữ liệu bán cấu trúc và **MinIO S3** cho kho hình ảnh phi cấu trúc.*
> *- Ở tầng hạ tầng là **Docker Compose** cô lập 6 nút dịch vụ độc lập và mạng riêng ảo **Tailscale VPN** chuẩn WireGuard liên kết an toàn giữa các nút; phía dưới là tầng điều phối kết nối trực tiếp tới cả 3 hệ CSDL."*

### Trang 4 — Cơ Sở Lựa Chọn 3 Hệ CSDL & Hạ Tầng Mạng (`01:15 – 01:50`, 35s)
> *"Lý do nhóm kết hợp đúng bộ công cụ này:*
> *- **PostgreSQL 16** bảo đảm an toàn giao dịch ACID, hỗ trợ sẵn phân mảnh, nhân bản WAL, FDW và cột JSONB lọc cấu hình chỉ 0.36 ms; tuy nhiên nhóm không lưu tệp ảnh lớn trực tiếp vào SQL để tránh phình bảng và nghẽn luồng nhân bản WAL.*
> *- **MongoDB 7** lưu linh hoạt các chỉ số đo nhiệt độ, ghi chú lắp máy mà không cần sửa cấu trúc bảng, đồng thời tìm toàn văn tiếng Việt theo trọng số rất hiệu quả.*
> *- **MinIO S3** lưu đối tượng ảnh theo mã băm nội dung SHA-256 giúp tự động khử trùng, tiết kiệm 50% dung lượng và chống xóa nhầm ảnh dùng chung.*
> *- **Docker và Tailscale** giúp cô lập hoàn toàn tài nguyên từng nút CSDL và thiết lập kênh truyền đồng bộ mã hóa xuyên NAT mà không cần mở cổng mạng công khai."*

### Trang 5–7 — Ứng Dụng Thực Tế Gắn Kết Trực Tiếp Với CSDL (`01:50 – 02:50`, 60s)
> *(Trang 5 — 20s):* *"Điểm nhanh trên ứng dụng thực tế TechToYou để thấy rõ sự gắn kết với CSDL: trên kênh bán hàng, khi chuyển đổi showroom TP.HCM hay Hà Nội, tồn kho được đọc trực tiếp từ đúng nút CSDL chi nhánh đó; còn bộ thông số riêng của từng linh kiện đọc từ cột `JSONB`."*
>
> *(Trang 6 — 20s):* *"Trên công cụ Xây dựng cấu hình PC 8 linh kiện: hệ thống đọc thuộc tính `JSONB` để đối chiếu tương thích chân cắm CPU, Mainboard, chuẩn RAM và công suất nguồn tự động; khách chọn nhận hàng ở miền nào thì đơn hàng và trừ tồn kho được định tuyến ghi thẳng vào nút CSDL miền đó."*
>
> *(Trang 7 — 20s):* *"Trên trang Quản trị chuỗi: doanh thu và cảnh báo tồn kho được gom tự động từ cả 2 miền qua `postgres_fdw`, hỗ trợ điều chuyển hàng 2 pha liên kho và quản lý bảo hành 17 mã Serial kết nối trực tiếp sang biên bản MongoDB cùng ảnh lỗi MinIO."*

### Trang 8 — Kiến Trúc Tổng Thể Cụm Phân Tán & Hợp Nhất (`02:50 – 03:20`, 30s)
> *"Đi sâu vào thiết kế CSDL tổng thể: khối bên trái quản lý dữ liệu có cấu trúc trên cụm PostgreSQL 16 gồm 3 nút độc lập — Trụ sở `pg-hq` (:55400), chi nhánh TP.HCM `pg-cn1` (:55401) và Hà Nội `pg-cn2` (:55402). Trụ sở phát nhân bản WAL xuống 2 chi nhánh và gom báo cáo qua FDW; đường nét đứt màu vàng thể hiện cơ chế tự trị khi ngắt Trụ sở. Khối bên phải là MongoDB 7 và MinIO S3 hợp nhất với SQL qua khóa Mã Đơn/Bảo hành và mã băm `SHA-256`."*

### Trang 9 — Cơ Chế Định Tuyến Đọc/Ghi & 4 Tính Trong Suốt (`03:20 – 03:50`, 30s)
> *"Về cơ chế định tuyến, hệ thống phân loại tự động 3 luồng truy vấn: giao dịch bán hàng và tồn kho ghi thẳng tại nút chi nhánh chỉ mất 0.30 ms; cập nhật danh mục chung ghi 1 lần tại Trụ sở rồi nhân bản WAL xuống chi nhánh; báo cáo toàn chuỗi gom qua FDW hoặc tự gom trực tiếp khi gián đoạn Trụ sở.*
> *Thiết kế này đảm bảo trọn vẹn 4 tính trong suốt chuẩn lý thuyết CSDL phân tán: Trong suốt phân mảnh, Trong suốt vị trí, Trong suốt nhân bản và Tự trị cục bộ."*

### Trang 10 — Chiến Lược Phân Bố Dữ Liệu (`03:50 – 04:15`, 25s)
> *"16 bảng PostgreSQL cùng 2 kho phi quan hệ được phân bổ thành 4 nhóm chiến lược: 5 bảng danh mục chung nhân bản WAL xuống cả 2 chi nhánh; 7 bảng nghiệp vụ bán hàng phân mảnh ngang tại từng nút chi nhánh; 4 bảng điều phối và bảo mật giữ tập trung tại Trụ sở (như sổ ảnh và mật khẩu nhân sự); cùng 2 tập tài liệu MongoDB và kho ảnh MinIO."*

### Trang 11 — Phân Mảnh Ngang, Ngang Dẫn Xuất & 3 Quy Tắc (`04:15 – 04:45`, 30s)
> *"Nhóm kết hợp cả Phân mảnh ngang nguyên thủy (chia 6 bảng nghiệp vụ trực tiếp theo `branch_id = 1` cho TP.HCM và `2` cho Hà Nội) với Phân mảnh ngang dẫn xuất cho bảng con `order_items`: mỗi dòng chi tiết đơn kế thừa khóa phân mảnh từ bảng cha `orders` qua khóa ngoại ghép `(branch_id, order_id)` để luôn nằm cùng máy chủ, giúp mở hóa đơn nối dữ liệu 100% cục bộ không truyền qua mạng.*
> *Cả 3 quy tắc Đầy đủ, Tái tạo qua `UNION ALL/FDW` và Tách biệt bằng `CHECK(branch_id)` đều được kiểm chứng chặt chẽ."*

### Trang 12 — Phân Mảnh Dọc 2 Cấp (`04:45 – 05:15`, 30s)
> *"Song song với phân mảnh ngang, hệ thống triển khai phân mảnh dọc ở 2 cấp:*
> *- Cấp 1 trong PostgreSQL: tách thực thể Nhân viên theo cột thành bảng `staff` (hồ sơ ca trực tại chi nhánh) và `staff_accounts` (mật khẩu mã hóa cô lập tại Trụ sở), tái tạo không mất mát bằng Natural Join theo khóa chính `staff_id`.*
> *- Cấp 2 theo 3 loại dữ liệu: tách phần giao dịch có cấu trúc về PostgreSQL, nhật ký bán cấu trúc sang MongoDB và hình ảnh phi cấu trúc sang MinIO."*

### Trang 13 — Cơ Chế Nhân Bản Logic (WAL) & Chuyển Lời (`05:15 – 05:45`, 30s)
> *"Để chi nhánh luôn có đủ danh mục 33 sản phẩm, khách hàng và phân quyền thống nhất, nhóm sử dụng Nhân bản Logic (Logical Replication) qua nhật ký WAL từ Trụ sở xuống 2 chi nhánh.*
> *Nhóm không chọn Nhân bản Vật lý vì cơ chế đó khóa máy chi nhánh ở chế độ chỉ đọc nên không thể tự ghi đơn hàng, đồng thời sao chép nguyên khối cả bảng mật khẩu nhân sự. Nhân bản Logic giúp chọn lọc đúng 5 bảng danh mục và chi nhánh vẫn đọc-ghi độc lập.*
> *Phần trình bày 13 trang đầu của em xin dừng tại đây, mời bạn Nguyễn Văn Tuấn tiếp tục từ trang 14 ạ!"*

---

## PHẦN 2 — NGUYỄN VĂN TUẤN (`05:45 – 11:30` · Trang 14 – 26)

### Trang 14 — Truy Vấn Liên Máy (`postgres_fdw`) & Lọc Phân Vùng (`05:45 – 06:15`, 30s)
> *"Em xin kính chào thầy và các bạn, em là Nguyễn Văn Tuấn xin tiếp nối 13 trang sau về vận hành phân tán, hợp nhất dữ liệu và đánh giá thực nghiệm.*
> *Tại Trụ sở, nhóm gắn các bảng ngoại qua `postgres_fdw` kết hợp `PARTITION BY LIST (branch_id)`. Khi lọc đơn hàng riêng của Hà Nội (`branch_id = 2`), bộ tối ưu Partition Pruning loại bỏ hoàn toàn nút TP.HCM trước khi gửi truy vấn qua mạng — giảm thời gian từ 2.92 ms xuống 1.14 ms, nhanh gấp 2.56 lần như kế hoạch thực thi `EXPLAIN` thực tế bên phải."*

### Trang 15 — Toàn Vẹn Kho Phân Tán: Điều Chuyển 2 Pha & Kiểm Soát Tranh Chấp (`06:15 – 06:45`, 30s)
> *"Về toàn vẹn giao dịch kho phân tán:*
> *- Thứ nhất, điều chuyển hàng liên chi nhánh thực hiện qua 2 pha kèm hoàn trả bù trừ: trừ kho nguồn TP.HCM ➔ ghi nhận trạng thái Đang vận chuyển tại Trụ sở ➔ khi Hà Nội xác nhận nhận đủ mới cộng kho đích; nếu hủy hoặc gặp sự cố sẽ tự động hoàn lại kho nguồn, bảo toàn 100% tổng tồn.*
> *- Thứ hai, khi 2 khách cùng đặt sản phẩm cuối cùng đồng thời, nút chi nhánh kết hợp khóa dòng dữ liệu tuần tự, ràng buộc cứng `CHECK (qty >= 0)` và Trigger kiểm tra số dư — đảm bảo 1 giao dịch thành công và giao dịch còn lại từ chối an toàn, không bao giờ xuất vượt tồn thực tế."*

### Trang 16 — Tự Vận Hành Cục Bộ (Local Autonomy) & Định Lý CAP (`06:45 – 07:15`, 30s)
> *"Ảnh bên trái là kết quả kiểm chứng thực tế khi ngắt hoàn toàn máy chủ Trụ sở `pg-hq`: hệ thống tự động chuyển sang chế độ Tự trị cục bộ — cả 2 nút TP.HCM và Hà Nội vẫn bán hàng bình thường nhờ bản sao danh mục có sẵn tại chỗ.*
> *Theo định lý CAP khi xảy ra phân vùng mạng (P): hệ thống ưu tiên tính Sẵn sàng (AP) cho giao dịch bán hàng cục bộ và ưu tiên tính Nhất quán (CP) bằng cách tạm khóa sửa giá gốc hay điều chuyển liên kho cho tới khi Trụ sở phục hồi."*

### Trang 17 — Hạ Tầng Cụm Phân Tán: Docker & Tailscale VPN (`07:15 – 07:35`, 20s)
> *"Hạ tầng cụm được chuẩn hóa thành 3 nút độc lập về tiến trình, ổ đĩa lưu trữ và nhật ký WAL thông qua Docker, liên kết trên mạng nội bộ ảo Tailscale mã hóa WireGuard (`100.x.y.z`), sẵn sàng vận hành an toàn giữa các máy chủ khác mạng mà không mở cổng công khai."*

### Trang 18 — Luồng Dữ Liệu Xuyên 3 Hệ CSDL (`07:35 – 08:00`, 25s)
> *"Sơ đồ 6 bước này kết nối liền mạch cả 3 loại dữ liệu trên một đơn hàng Build PC: Giai đoạn 1 ghi nhận dữ liệu có cấu trúc trên nút Hà Nội và đồng bộ hạng thành viên từ Trụ sở; Giai đoạn 2 lưu ảnh bàn giao phi cấu trúc lên MinIO (băm `SHA-256`), ghi nhật ký đo nhiệt bán cấu trúc vào MongoDB và hợp nhất để sẵn sàng tra cứu tức thì."*

### Trang 19 — Đồng Bộ Ảnh 3 Hệ CSDL, Khử Trùng SHA-256 & Đếm Tham Chiếu (`08:00 – 08:30`, 30s)
> *"Ở luồng lưu trữ hình ảnh, mọi tệp tải lên đều được tính mã băm nội dung `SHA-256`. Nếu ảnh đã tồn tại trên MinIO, hệ thống không ghi bản sao thứ 2 mà chỉ tăng bộ đếm lượt tham chiếu trong sổ ảnh PostgreSQL và cập nhật liên kết ở MongoDB.*
> *Nhờ cơ chế đếm tham chiếu (Reference Counting), khi gỡ ảnh khỏi 1 đơn hàng mà ảnh đó vẫn đang gắn với sản phẩm mẫu, bộ đếm giảm từ 2 xuống 1 nên tệp gốc vẫn được giữ an toàn; chỉ khi bộ đếm về 0 mới xóa tệp vật lý trên MinIO."*

### Trang 20 — Tài Liệu Bán Cấu Trúc & 8 Chỉ Mục MongoDB 7 (`08:30 – 08:55`, 25s)
> *"Bên trái minh họa một tài liệu bán cấu trúc trên MongoDB 7 lưu linh hoạt nhiệt độ CPU/GPU, mô tả tự nhiên, mảng thẻ kỹ thuật và liên kết ảnh `SHA-256`.*
> *Bên phải là 3 nhóm trong 8 chỉ mục chuyên dụng: tìm toàn văn có trọng số (ưu tiên Tiêu đề 10, Thẻ 8, Triệu chứng 6) đặt `default_language = "none"` để giữ nguyên dấu tiếng Việt; khóa nối 1-1 sang PostgreSQL & lọc thẻ; và chỉ mục băm Hashed `O(1)` tra ngược mã ảnh."*

### Trang 21–23 — Truy Vấn Hợp Nhất 3 Loại Dữ Liệu & Kiểm Chứng Thực Tế (`08:55 – 10:00`, 65s)
> *(Trang 21 — 25s):* *"Khi nhập từ khóa bất kỳ vào 1 ô tìm kiếm duy nhất, hệ thống truy vấn song song dữ liệu bán cấu trúc (MongoDB), có cấu trúc (3 nút PostgreSQL) và phi cấu trúc (MinIO), sau đó thực hiện Federated Join theo Mã Đơn / Bảo hành để trả về 1 hồ sơ hợp nhất cả 2 chiều trong ~142 ms."*
>
> *(Trang 22 — 20s):* *"Kiểm chứng thực tế thứ nhất: gõ `'FurMark'` — từ khóa chỉ nằm trong nhật ký MongoDB — hệ thống tự nối ngược ra chính xác đơn `DH-2611-083` ở nút Hà Nội kèm ảnh bàn giao từ MinIO; gõ 8 ký tự đầu mã `SHA-256` cũng tra ngược ra ngay."*
>
> *(Trang 23 — 20s):* *"Kiểm chứng thực tế thứ hai: gõ cụm tiếng Việt có dấu `'rè quạt'` mở ngay phiếu bảo hành `RMA-2611-12` tại TP.HCM cùng số Serial và ảnh card lỗi; bên phải là MinIO Console xác nhận tệp ảnh gốc lưu phân cấp theo 2 ký tự đầu mã `SHA-256`."*

### Trang 24–25 — Đánh Giá Thực Nghiệm & Kiểm Chứng CSDL (`10:00 – 10:55`, 55s)
> *(Trang 24 — 25s):* *"Đo thực nghiệm 15 lượt trên bộ dữ liệu thử nghiệm: đọc trực tiếp tại nút chi nhánh chỉ mất 0.30 ms, lọc cấu hình `JSONB` 0.36 ms, và lọc riêng 1 chi nhánh qua FDW đạt 1.14 ms — nhanh gấp 2.56 lần so với gom toàn chuỗi (2.92 ms)."*
>
> *(Trang 25 — 30s):* *"Đối với hợp nhất 3 loại dữ liệu, mọi truy vấn đều phản hồi dưới 150 ms (dưới ngưỡng mượt 200 ms) và khử trùng `SHA-256` tiết kiệm ngay 50% dung lượng ảnh trùng. Toàn bộ 38 bài kiểm chứng CSDL tự động — gồm 25/25 bài kiểm chứng phân tán & ngắt Trụ sở và 13/13 bài kiểm chứng hợp nhất dữ liệu — đều đạt 100%."*

### Trang 26 — Tổng Kết, Hướng Phát Triển & Mở Màn Live Demo (`10:55 – 11:30`, 35s)
> *"Tổng kết lại, nhóm đã hoàn thiện mô hình CSDL phân tán 3 nút tự trị kết hợp hợp nhất dữ liệu cấu trúc, bán cấu trúc và phi cấu trúc, đồng thời đề xuất 3 hướng mở rộng: đồng bộ bù ngược bằng Outbox sau khi khôi phục Trụ sở, dự phòng tự động cho N chi nhánh, và tìm kiếm ảnh lỗi tương đồng bằng vector AI.*
> *Xin chân thành cảm ơn TS. Văn Thế Thành và các bạn đã lắng nghe. Ngay sau đây, trong 3 phút rưỡi còn lại, em và bạn Nguyên xin phép chuyển sang hệ thống đang chạy để trình diễn trực tiếp 4 tình huống thực tế ạ!"*

---

## PHẦN 3 — LIVE DEMO TRỰC TIẾP (`11:30 – 15:00` · 3 Phút 30 Giây)

### Demo 1 — Tồn Kho Theo Mảnh Chi Nhánh & Tương Thích JSONB (`11:30 – 12:20`, 50s)
- **Thực hiện:** **Dương Trung Nguyên** *(Tab 1: `http://localhost:8080/`)*
- **Thao tác:**
  1. Đổi showroom trên thanh đầu trang từ **TP.HCM** sang **Hà Nội** ➔ chỉ rõ số lượng tồn kho đọc trực tiếp từ từng nút chi nhánh.
  2. Mở mục **Build PC** ➔ chọn nhanh cấu hình mẫu ➔ chỉ vào khung đối chiếu tương thích tự động đọc từ cột `JSONB` và định tuyến đơn hàng về chi nhánh nhận.

### Demo 2 — Lọc Phân Vùng FDW & Ngắt Thật Máy Chủ Trụ Sở (`12:20 – 13:20`, 60s)
- **Thực hiện:** Nguyên chạy lệnh Terminal · **Nguyễn Văn Tuấn** thuyết minh *(Tab 2: `admin.html` ➔ **Cụm Phân tán DB**)*
- **Thao tác:**
  1. Chỉ trạng thái **3/3 nút xanh** (`pg-hq`, `pg-cn1`, `pg-cn2`), chọn `branch_id = 2 (Hà Nội)` và bấm **EXPLAIN Partition Pruning** ➔ chỉ rõ kết quả chỉ quét `orders_cn2`, bỏ qua hoàn toàn TP.HCM.
  2. Chuyển sang Terminal nhấn Enter lệnh:
     ```bash
     docker stop techcore-pg-hq
     ```
  3. Bấm **Làm mới trạng thái** trên Tab 2 ➔ hệ thống bật cảnh báo vàng **Tự trị cục bộ (`LOCAL_AUTONOMY`)**: `pg-hq` báo **OFFLINE**, nhưng `pg-cn1` và `pg-cn2` vẫn **ONLINE**; chuyển qua Tab 1 tải lại sản phẩm/tồn kho xác nhận chi nhánh vẫn bán bình thường.

### Demo 3 — Tra Cứu Hợp Nhất 3 Loại Dữ Liệu & Kho MinIO (`13:20 – 14:20`, 60s)
- **Thực hiện:** **Nguyễn Văn Tuấn** *(Tab 2 ➔ **Tra cứu Hợp nhất** & Tab 3: MinIO Console `:9001`)*
  *(Trong lúc đó Nguyên gõ ngầm `docker start techcore-pg-hq` ở Terminal).*
- **Thao tác:**
  1. Gõ **`FurMark`** ➔ mở 1 hồ sơ gộp đủ 3 nguồn: **PostgreSQL (`pg-cn2` · đơn `DH-2611-083`)**, **MongoDB (nhật ký đo nhiệt)** và **MinIO (ảnh bàn giao PC)**.
  2. Gõ tiếng Việt có dấu **`rè quạt`** ➔ mở ngay phiếu bảo hành `RMA-2611-12` (TP.HCM), số Serial `SN-NV4070S-7120` và ảnh chụp lỗi.
  3. Chuyển sang **Tab 3 (MinIO Console)** ➔ chỉ tệp ảnh thực tế lưu trong thư mục phân cấp `objects/sha256/5e/`.

### Demo 4 — Tra Ngược Mã Băm SHA-256 O(1) & Khôi Phục Cụm (`14:20 – 15:00`, 40s)
- **Thực hiện:** **Dương Trung Nguyên**
- **Thao tác:**
  1. Dán 8 ký tự đầu mã `SHA-256` (`5e21b8e4`) vào ô **Tra cứu Hợp nhất** ➔ tra ngược tức thì `O(1)` ra đơn hàng đang tham chiếu tấm ảnh đó.
  2. Mở lại mục **Cụm Phân tán DB** bấm **Làm mới** ➔ xác nhận `pg-hq` đã hoạt động trở lại, cụm khôi phục **3/3 nút xanh** và luồng nhân bản WAL tự nối lại.
- **Lời chào kết (`14:55 – 15:00`):**
  > *"Trên đây là toàn bộ phần báo cáo và trình diễn trực tiếp của nhóm. Nhóm em xin chân thành cảm ơn TS. Văn Thế Thành và rất mong nhận được câu hỏi, góp ý từ Thầy ạ!"*

---

## PHỤ LỤC — Bảng Tua Nhanh Slide Khi Trả Lời Câu Hỏi Của Thầy

| Câu hỏi trọng tâm của Thầy | Trang tua lại | Ý trả lời ngắn gọn, chuẩn xác |
| :--- | :---: | :--- |
| **1. Thiết kế phân tán tổng thể và 4 tính trong suốt ra sao?** | **Trang 8 – 9** | Cụm 3 nút PostgreSQL (`pg-hq`, `pg-cn1`, `pg-cn2`) định tuyến ghi cục bộ 0.30 ms, nhân bản WAL 5 bảng danh mục và gom báo cáo qua FDW — đảm bảo đủ Trong suốt phân mảnh, vị trí, nhân bản và Tự trị cục bộ. |
| **2. Phân mảnh ngang và ngang dẫn xuất khác nhau thế nào?** | **Trang 11** | Ngang nguyên thủy chia bảng trực tiếp theo cột `branch_id` của chính nó; Ngang dẫn xuất chia bảng con `order_items` đi theo bảng cha `orders` qua khóa ngoại ghép `(branch_id, order_id)` để nối hóa đơn 100% tại chỗ không truyền qua mạng. |
| **3. Phân mảnh dọc làm ở đâu và tái tạo thế nào?** | **Trang 12** | Tách thực thể nhân viên thành `staff` (ở chi nhánh) và `staff_accounts` (mật khẩu tại Trụ sở), tái tạo không mất mát bằng `Natural Join` qua `staff_id`; cấp 2 tách dọc theo 3 loại dữ liệu sang PG – Mongo – MinIO. |
| **4. Vì sao chọn Nhân bản Logic (WAL) thay vì Vật lý?** | **Trang 13** | Nhân bản vật lý khóa chi nhánh ở chế độ chỉ đọc và chép nguyên khối cả bảng mật khẩu. Nhân bản logic cho phép chọn lọc đúng 5 bảng danh mục và chi nhánh vẫn tự đọc-ghi đơn hàng độc lập. |
| **5. Hợp nhất dữ liệu cấu trúc, bán cấu trúc, phi cấu trúc thế nào?** | **Trang 18 – 21** | Liên kết qua cặp khóa chuẩn `(entity_type, entity_id)` nối SQL ⟷ MongoDB và mã băm `SHA-256` nối sang MinIO; khi tìm kiếm sẽ quét song song 3 nguồn và thực hiện `Federated Join` trong ~142 ms. |
| **6. Tra cứu tiếng Việt và chống xóa nhầm ảnh xử lý sao?** | **Trang 19 – 20** | MongoDB dùng Weighted `$text` với `default_language="none"` giữ nguyên dấu tiếng Việt + Hashed Index `O(1)` cho `SHA-256`. Bảng `media_registry` đếm `ref_count`, chỉ xóa ảnh trên MinIO khi `ref_count = 0`. |
