# Kịch Bản Thuyết Trình 15 Phút Kèm Live Demo — Đồ Án CSDL Nâng Cao (TechToYou)

- **Đề tài:** Hệ thống Phân tán & Quản lý Dữ liệu Đa mô hình — Chuỗi Cửa hàng Vi tính TechToYou
- **Giảng viên hướng dẫn:** TS. Văn Thế Thành — Trưởng bộ môn Công nghệ Giáo dục, Khoa CNTT (HCMUE)
- **Nhóm thực hiện (2 thành viên):**
  - **Thành viên 1:** Dương Trung Nguyên — `50.01.104.102` (Trang 1 – 14 + Demo 1 & Demo 4)
  - **Thành viên 2:** Nguyễn Văn Tuấn — `50.01.104.175` (Trang 15 – 28 + Demo 2 & Demo 3)
- **Tệp trình chiếu:** `BaoCao_CSDLNC_HeThongViTinh_HCMUE.pptx` (**28 trang · 14 + 14**)

---

## 0. Checklist Chuẩn Bị 5 Phút Trước Khi Báo Cáo

Chạy trước các lệnh sau để toàn bộ hệ thống sẵn sàng chuyển cảnh trong 1 giây:

```bash
# 1. Đảm bảo toàn bộ 6 container đang chạy khỏe mạnh
docker compose up -d
docker ps --format "table {{.Names}}\t{{.Status}}"

# 2. Mở sẵn 3 tab trình duyệt (phóng to chữ 110% để máy chiếu rõ nét):
#    - Tab 1: http://localhost:8080/              (Kênh Bán hàng & Build PC)
#    - Tab 2: http://localhost:8080/admin.html    (Trang Quản trị · Cụm DB · Tra cứu Hợp nhất)
#    - Tab 3: http://localhost:9001/              (MinIO Console — đăng nhập sẵn vào bucket techcore-media)

# 3. Mở sẵn 1 cửa sổ Terminal chữ to, gõ sẵn lệnh chờ (chưa nhấn Enter):
#    docker stop techcore-pg-hq
```

> **Quy tắc phối hợp 2 người:**
> - Khi **Nguyên** nói (Slides 1–14), **Tuấn** đứng bên máy hỗ trợ chuyển slide đúng nhịp.
> - Khi **Tuấn** nói (Slides 15–28), **Nguyên** hỗ trợ chuyển slide và chuẩn bị sẵn Tab trình duyệt cho Demo.
> - Khi **Live Demo**, một người thao tác chuột/lệnh thật gọn, người kia thuyết minh điểm nhấn CSDL (tránh im lặng chết khi chờ tải trang).

---

## PHẦN 1 — DƯƠNG TRUNG NGUYÊN (`00:00 – 06:05` · 14 Trang)

### Slide 1 — Trang Bìa (`00:00 – 00:25`, 25s)
> *"Em xin kính chào TS. Văn Thế Thành và các bạn. Nhóm em gồm 2 thành viên là Dương Trung Nguyên và Nguyễn Văn Tuấn. Hôm nay nhóm xin trình bày báo cáo đồ án môn Cơ sở Dữ liệu Nâng cao với đề tài: Hệ thống phân tán và quản lý dữ liệu đa mô hình cho chuỗi cửa hàng vi tính TechToYou. Bài trình bày dài 15 phút gồm 28 trang chia đều cho 2 thành viên và 3 phút rưỡi trình diễn trực tiếp trên hệ thống."*

### Slide 2 — Bài Toán Thực Tế & Tổng Quan Giải Pháp (`00:25 – 00:55`, 30s)
> *"Xuất phát từ thực tế vận hành chuỗi cửa hàng vi tính có 2 chi nhánh TP.HCM và Hà Nội, hệ thống tập trung giải quyết 3 bài toán cốt lõi:*
> *1. Tránh độ trễ và nguy cơ ngưng bán khi phụ thuộc một máy chủ tập trung ➔ nhóm xây dựng cụm CSDL phân tán 3 nút kèm tự trị cục bộ.*
> *2. Nhật ký lắp máy, bảo hành thay đổi cấu trúc liên tục và tệp ảnh lớn dễ làm nặng SQL ➔ nhóm tách lưu trữ đa mô hình PostgreSQL – MongoDB – MinIO.*
> *3. Tra cứu hậu mãi rời rạc ➔ nhóm xây dựng 1 ô tra cứu hợp nhất văn bản tiếng Việt và hình ảnh phản hồi dưới 150 mili-giây."*

### Slide 3 — Tổng Hợp Công Nghệ & Công Cụ Sử Dụng (`00:55 – 01:25`, 30s)
> *"Về công nghệ, toàn bộ hệ thống tổ chức gọn trong 3 tầng với 6 công cụ nòng cốt:*
> *- Tầng Dữ liệu gồm PostgreSQL 16 chạy 3 nút phân tán, MongoDB 7 lưu hồ sơ kỹ thuật bán cấu trúc và MinIO S3 làm kho ảnh chuẩn S3.*
> *- Tầng Ứng dụng dùng Python FastAPI kết nối trực tiếp qua driver gốc để điều hướng chi nhánh và gộp dữ liệu 3 nguồn, kèm giao diện Web và bộ kiểm thử tự động Playwright.*
> *- Tầng Hạ tầng & Mạng dùng Docker Compose cô lập 6 máy chủ dịch vụ và mạng riêng ảo Tailscale VPN để liên kết an toàn giữa các nút."*

### Slide 4 — Lý Do Lựa Chọn Từng Công Nghệ (`01:25 – 02:05`, 40s)
> *"Lý do nhóm chọn đúng 6 công cụ này:*
> *- **PostgreSQL 16** mạnh về an toàn giao dịch ACID, hỗ trợ sẵn phân mảnh, nhân bản WAL, FDW và JSONB lọc cấu hình chỉ 0.36 ms; tuy nhiên nhóm chủ động không lưu tệp ảnh lớn vào SQL để tránh tăng dung lượng bảng và nghẽn luồng đồng bộ.*
> *- **MongoDB 7** cho phép thêm chỉ số đo nhiệt độ, ghi chú lắp máy mà không cần sửa cấu trúc bảng, đồng thời tìm toàn văn tiếng Việt theo trọng số rất tốt.*
> *- **MinIO S3** định danh ảnh theo mã băm SHA-256 giúp tự động khử trùng, tiết kiệm 50% dung lượng và truy cập tập trung xuyên nhiều nút.*
> *- **FastAPI, Docker và Tailscale** giúp tách biệt tiến trình/ổ đĩa từng nút, triển khai nhất quán 1 lệnh và nối mạng mã hóa WireGuard xuyên NAT mà không cần mở cổng router."*

### Slides 5–6 — Sản Phẩm Web: Kênh Bán Hàng & Build PC (`02:05 – 02:45`, 40s)
> *(Slide 5 — 20s):* *"Minh họa nhanh sản phẩm web để thầy thấy rõ cách giao diện gắn trực tiếp với CSDL phân tán: khi khách chọn chi nhánh TP.HCM hoặc Hà Nội trên thanh đầu trang, tồn kho được đọc trực tiếp từ đúng nút chi nhánh đó; còn thông số kỹ thuật riêng của từng loại linh kiện được đọc từ cột JSONB."*
>
> *(Slide 6 — 20s):* *"Tính năng đặc trưng là công cụ Xây dựng cấu hình PC 8 linh kiện: hệ thống đọc JSONB để kiểm tra tương thích CPU, Mainboard, RAM và công suất nguồn tự động; khi khách đặt hàng, đơn được định tuyến ghi thẳng về nút chi nhánh nhận hàng và gọi Stored Procedure tự động nâng hạng thành viên."*

### Slides 7–8 — Sản Phẩm Web: Quản Trị Chuỗi & Phân Quyền (`02:45 – 03:20`, 35s)
> *(Slide 7 — 20s):* *"Trên trang Quản trị chuỗi, quản lý theo dõi doanh thu và tồn kho tổng hợp cả 2 miền (399 sản phẩm ở TP.HCM và 303 ở Hà Nội), thực hiện điều chuyển kho liên miền, và quản lý bảo hành theo 17 mã Serial gắn trực tiếp biên bản chẩn đoán cùng ảnh lỗi."*
>
> *(Slide 8 — 15s):* *"Hệ thống chia 3 vai trò Quản trị viên, Nhân viên bán hàng và Kỹ thuật viên; điểm nối trực tiếp sang thiết kế CSDL là toàn bộ mật khẩu nhân sự được tách dọc cô lập tại Trụ sở, không lưu ở máy chủ chi nhánh."*

### Slide 9 — Kiến Trúc Tổng Thể 3 Tầng (`03:20 – 03:50`, 30s)
> *"Bước sang phần trọng tâm về Thiết kế và Cơ chế phân tán. Kiến trúc gồm 6 nút dịch vụ độc lập: máy chủ ứng dụng FastAPI giao tiếp với cụm PostgreSQL 3 nút gồm Trụ sở `pg-hq` (:55400), chi nhánh TP.HCM `pg-cn1` (:55401) và Hà Nội `pg-cn2` (:55402). Trụ sở phát đồng bộ WAL xuống chi nhánh và gom báo cáo qua FDW; đường nét đứt màu vàng thể hiện cơ chế tự trị khi gián đoạn kết nối Trụ sở. Bên phải là MongoDB 7 và MinIO S3 nối với SQL qua mã đơn/bảo hành và mã SHA-256."*

### Slide 10 — Cơ Chế Định Tuyến & 4 Tính Trong Suốt (`03:50 – 04:20`, 30s)
> *"Về cơ chế định tuyến, hệ thống phân chia rành mạch 3 luồng truy vấn: giao dịch bán hàng ghi thẳng tại nút chi nhánh chỉ mất 0.30 ms; cập nhật danh mục chung ghi 1 lần tại Trụ sở rồi nhân bản WAL; báo cáo toàn chuỗi gom qua FDW hoặc tự gom song song khi ngắt Trụ sở.*
> *Thiết kế này đảm bảo đủ 4 tính trong suốt chuẩn lý thuyết: Trong suốt phân mảnh, Trong suốt vị trí, Trong suốt nhân bản và Tự trị cục bộ."*

### Slide 11 — Chiến Lược Phân Bố Dữ Liệu (`04:20 – 04:45`, 25s)
> *"16 bảng PostgreSQL cùng tầng đa mô hình được phân bổ thành 4 nhóm rõ ràng: 5 bảng danh mục chung nhân bản WAL xuống 2 chi nhánh; 7 bảng nghiệp vụ bán hàng phân mảnh ngang tại từng chi nhánh; 4 bảng điều phối và bảo mật giữ tập trung tại Trụ sở (như sổ ảnh và mật khẩu nhân sự); cùng 2 bộ sưu tập MongoDB và kho ảnh MinIO."*

### Slide 12 — Phân Mảnh Ngang, Ngang Dẫn Xuất & 3 Quy Tắc (`04:45 – 05:15`, 30s)
> *"Nhóm triển khai cả phân mảnh ngang nguyên thủy (chia 6 bảng nghiệp vụ trực tiếp theo `branch_id = 1` cho TP.HCM và `2` cho Hà Nội) lẫn phân mảnh ngang dẫn xuất cho bảng con `order_items`: mỗi dòng chi tiết đơn mang theo khóa ngoại ghép `(branch_id, order_id)` đi theo đơn hàng cha để luôn nằm cùng máy chủ, giúp mở hóa đơn nối dữ liệu 100% tại chỗ không truyền qua mạng.*
> *Cả 3 quy tắc Đầy đủ, Tái tạo qua phép hợp `UNION ALL/FDW`, và Tách biệt bằng ràng buộc `CHECK(branch_id)` đều được kiểm soát chặt ở tầng CSDL."*

### Slide 13 — Phân Mảnh Dọc 2 Cấp (`05:15 – 05:40`, 25s)
> *"Song song đó, nhóm thực hiện phân mảnh dọc ở 2 cấp:*
> *- Cấp 1 trong PostgreSQL: tách thực thể Nhân viên thành bảng `staff` (hồ sơ ca làm tại chi nhánh) và `staff_accounts` (mật khẩu mã hóa cô lập tại Trụ sở), tái tạo không mất mát bằng Natural Join theo `staff_id`.*
> *- Cấp 2 đa mô hình: tách thuộc tính giao dịch chuẩn về SQL, nhật ký kỹ thuật động sang MongoDB và tệp ảnh gốc sang MinIO."*

### Slide 14 — Cơ Chế Nhân Bản Logic (WAL) & Chuyển Lời (`05:40 – 06:05`, 25s)
> *"Để chi nhánh luôn có đủ 33 sản phẩm và thông tin khách hàng, nhóm sử dụng Nhân bản Logic (Logical Replication) qua nhật ký WAL từ Trụ sở xuống 2 chi nhánh.*
> *Nhóm không chọn Nhân bản Vật lý vì cơ chế đó khóa máy chi nhánh ở chế độ chỉ đọc nên không thể tự ghi đơn hàng, lại sao chép cả bảng mật khẩu nhân sự. Nhân bản Logic giúp chọn đúng 5 bảng cần thiết và chi nhánh vừa đồng bộ vừa đọc-ghi độc lập.*
> *Phần trình bày của em xin dừng tại đây, mời bạn Nguyễn Văn Tuấn tiếp tục từ trang 15 ạ!"*

---

## PHẦN 2 — NGUYỄN VĂN TUẤN (`06:05 – 11:30` · 14 Trang)

### Slide 15 — Truy Vấn Liên Máy (FDW) & Lọc Phân Vùng (`06:05 – 06:35`, 30s)
> *"Em xin kính chào thầy và các bạn, em là Nguyễn Văn Tuấn xin tiếp tục phần vận hành phân tán, hợp nhất dữ liệu và đánh giá thực nghiệm.*
> *Tại Trụ sở, nhóm cấu hình `postgres_fdw` kết hợp `PARTITION BY LIST (branch_id)`. Khi lọc đơn hàng riêng của Hà Nội (`branch_id = 2`), bộ tối ưu Partition Pruning loại bỏ hoàn toàn máy chủ TP.HCM ngay trước khi gửi gói tin qua mạng — giảm thời gian từ 2.92 ms xuống còn 1.14 ms, nhanh gấp 2.56 lần như kế hoạch thực thi `EXPLAIN` thực tế bên phải."*

### Slide 16 — Điều Chuyển Kho 2 Pha & Kiểm Soát Tranh Chấp (`06:35 – 07:05`, 30s)
> *"Về an toàn kho phân tán trong 2 tình huống thực tế:*
> *- Thứ nhất, điều chuyển hàng liên miền áp dụng quy trình 2 pha kèm hoàn trả bù trừ: trừ kho nguồn TP.HCM ➔ giữ trạng thái Đang vận chuyển tại Trụ sở ➔ khi Hà Nội xác nhận nhận đủ mới cộng kho đích; nếu hủy hoặc gặp sự cố sẽ tự động hoàn lại kho nguồn, bảo toàn 100% tổng tồn.*
> *- Thứ hai, khi 2 khách cùng đặt sản phẩm cuối cùng tại cùng thời điểm, máy chủ chi nhánh kết hợp khóa dòng dữ liệu tuần tự, ràng buộc `CHECK (qty >= 0)` và Trigger kiểm tra số dư — đảm bảo 1 đơn thành công và đơn còn lại từ chối an toàn, không bao giờ xuất vượt số lượng tồn thực tế."*

### Slide 17 — Tự Trị Cục Bộ (Local Autonomy) & Định Lý CAP (`07:05 – 07:35`, 30s)
> *"Ảnh bên trái là kết quả kiểm chứng thực tế khi ngắt hoàn toàn máy chủ Trụ sở `pg-hq`: hệ thống tự động phát hiện và chuyển sang chế độ Tự trị cục bộ — 2 nút TP.HCM và Hà Nội vẫn bán hàng bình thường bằng bản sao danh mục có sẵn tại chỗ.*
> *Theo định lý CAP khi xảy ra phân vùng mạng (P): nhóm ưu tiên tính Sẵn sàng (AP) cho bán hàng cục bộ và tính Nhất quán (CP) bằng cách tạm khóa sửa giá gốc hay điều chuyển liên kho cho tới khi khôi phục Trụ sở."*

### Slide 18 — Hạ Tầng Docker & Mạng Riêng Ảo Tailscale (`07:35 – 08:00`, 25s)
> *"Về hạ tầng triển khai, toàn bộ hệ thống được chuẩn hóa thành 3 nút máy chủ cô lập tài nguyên bằng Docker — tách biệt tiến trình, ổ đĩa lưu trữ và tệp WAL. Các nút kết nối thành mạng nội bộ ảo thông qua Tailscale VPN sử dụng giao thức mã hóa WireGuard trên dải IP `100.x.y.z`, giúp luồng đồng bộ WAL và truy vấn FDW vận hành bảo mật xuyên NAT mà không cần mở cổng mạng công khai."*

### Slide 19 — Luồng Nghiệp Vụ Xuyên 3 Tầng (`08:00 – 08:25`, 25s)
> *"Sơ đồ 6 bước này nối trực tiếp sang phần hợp nhất đa mô hình: khách đặt đơn Build PC ➔ nút Hà Nội lưu đơn, trừ kho cục bộ ➔ Trụ sở cộng tích lũy nâng hạng và đồng bộ WAL ➔ kỹ thuật viên lắp máy gửi ảnh bàn giao lên MinIO (tạo mã SHA-256), ghi nhật ký kiểm thử FurMark vào MongoDB ➔ toàn bộ hồ sơ sẵn sàng tra cứu gộp chỉ trong ~142 ms."*

### Slide 20 — Lưu Ảnh 3 Tầng, Khử Trùng SHA-256 & Đếm Lượt Dùng (`08:25 – 08:55`, 30s)
> *"Ở luồng lưu ảnh phi cấu trúc, mọi tệp ảnh đều được tính mã băm nội dung SHA-256 trước khi ghi. Nếu ảnh đã tồn tại trên MinIO, hệ thống không lưu bản sao thứ 2 mà chỉ tăng bộ đếm lượt dùng chung trong sổ ảnh PostgreSQL và thêm liên kết ở MongoDB.*
> *Nhờ cơ chế đếm lượt dùng chung (Reference Counting), khi gỡ ảnh khỏi 1 đơn hàng mà ảnh đó vẫn đang hiển thị ở sản phẩm mẫu, bộ đếm giảm từ 2 xuống 1 nên ảnh gốc được giữ nguyên; chỉ xóa vật lý trên MinIO khi bộ đếm về 0."*

### Slide 21 — Hồ Sơ Kỹ Thuật & 8 Chỉ Mục MongoDB 7 (`08:55 – 09:20`, 25s)
> *"Bên trái minh họa trực quan một hồ sơ kỹ thuật trên MongoDB 7: lưu linh hoạt nhiệt độ CPU/GPU, mô tả tự nhiên, danh sách thẻ gắn và mã ảnh SHA-256.*
> *Bên phải là 3 nhóm trong tổng số 8 chỉ mục nhóm đã xây dựng: chỉ mục tìm toàn văn có trọng số (ưu tiên Tiêu đề 10, Thẻ 8, Triệu chứng 6) và đặt `default_language = "none"` để tìm chuẩn tiếng Việt có dấu; chỉ mục khóa nối 1-1 sang PostgreSQL & lọc thẻ; và chỉ mục băm (Hashed Index) tra ngược mã SHA-256 với độ phức tạp O(1)."*

### Slides 22–24 — Tìm Kiếm Song Song & Kết Quả Thực Tế (`09:20 – 10:15`, 55s)
> *(Slide 22 — 20s):* *"Khi nhập từ khóa bất kỳ vào 1 ô tìm kiếm duy nhất, hệ thống quét song song MongoDB 7, 3 nút PostgreSQL và ánh xạ MinIO rồi dùng bộ Federated Join gộp theo mã đơn/bảo hành thành 1 thẻ kết quả duy nhất, hỗ trợ tra cứu cả 2 chiều."*
>
> *(Slide 23 — 20s):* *"Kết quả thực tế thứ nhất: gõ `'FurMark'` — từ khóa vốn không hề có trong SQL — hệ thống tự truy ngược ra đúng đơn hàng `DH-2611-083` ở Hà Nội kèm ảnh bàn giao từ MinIO; gõ 8 ký tự đầu mã SHA-256 cũng tìm ra ngay."*
>
> *(Slide 24 — 15s):* *"Kết quả thực tế thứ hai: gõ cụm tiếng Việt có dấu `'rè quạt'` mở ngay phiếu bảo hành TP.HCM cùng số Serial và ảnh card lỗi; bên phải là MinIO Console xác nhận tệp ảnh lưu thật theo thư mục phân cấp SHA-256."*

### Slides 25–26 — Đánh Giá Thực Nghiệm & Kiểm Thử Tự Động (`10:15 – 10:55`, 40s)
> *(Slide 25 — 20s):* *"Đo thực nghiệm 15 lượt trên bộ dữ liệu 33 sản phẩm, 702 tồn kho và 17 Serial: đọc trực tiếp tại chi nhánh chỉ 0.30 ms, lọc JSONB 0.36 ms, và lọc đúng 1 chi nhánh qua FDW đạt 1.14 ms — nhanh gấp 2.56 lần so với gom toàn chuỗi (2.92 ms)."*
>
> *(Slide 26 — 20s):* *"Trên tầng đa mô hình, toàn bộ truy vấn gộp đều dưới 150 ms (dưới ngưỡng mượt 200 ms), khử trùng SHA-256 tiết kiệm ngay 50% dung lượng ảnh. Cả 3 bộ kiểm thử tự động gồm 25 ca phân tán & ngắt Trụ sở, 13 ca hợp nhất 3 tầng và 8 kịch bản trình duyệt đều đạt 100%."*

### Slides 27–28 — Tổng Kết, Hướng Phát Triển & Mở Màn Demo (`10:55 – 11:30`, 35s)
> *(Slide 27 — 20s):* *"Tổng kết lại, nhóm đã hoàn thành trọn vẹn 4 trụ cột: phân tán thực thụ 3 nút, tự trị và kiểm soát kho trên Docker/Tailscale, hợp nhất 3 tầng tiết kiệm 50% ảnh, cùng ứng dụng web đạt 100% kiểm thử. Nhóm cũng xác định 3 hướng mở rộng: đồng bộ ngược bằng CDC Outbox sau gián đoạn Trụ sở, dự phòng tự động cho N chi nhánh, và tìm kiếm ảnh lỗi tương đồng bằng AI."*
>
> *(Slide 28 — 15s):* *"Xin chân thành cảm ơn TS. Văn Thế Thành và các bạn đã lắng nghe. Ngay sau đây, trong khoảng 3 phút rưỡi còn lại, em và bạn Nguyên xin phép chuyển sang màn hình hệ thống thực tế để demo 4 tình huống cốt lõi ạ!"*

---

## PHẦN 3 — LIVE DEMO TRỰC TIẾP PHỐI HỢP 2 NGƯỜI (`11:30 – 15:00` · 3 Phút 30 Giây)

### Demo 1 — Web Bán Hàng & Phân Mảnh Theo Chi Nhánh (`11:30 – 12:20`, 50s)
- **Người thao tác & nói:** **Dương Trung Nguyên** *(Chuyển sang Tab 1: `http://localhost:8080/`)*
- **Các bước thao tác:**
  1. Trên thanh đầu trang, chuyển chi nhánh từ **TP.HCM** sang **Hà Nội** ➔ chỉ rõ số tồn kho thay đổi trực tiếp theo từng nút chi nhánh.
  2. Mở mục **Build PC** ➔ chọn nhanh 1 bộ mẫu sẵn (hoặc chọn CPU + Mainboard) ➔ chỉ vào hộp **Kiểm tra tương thích JSONB** và tồn kho từng chi nhánh.
  3. Tạo nhanh 1 đơn nhận tại chi nhánh Hà Nội (nếu đang đăng nhập sẵn) hoặc mở nhanh danh sách đơn ở Tab Quản trị để chỉ đơn được ghi trực tiếp về nút `pg-cn2`.
- **Câu chốt:** *"Mọi giao dịch tại cửa hàng đều đi thẳng về đúng nút chi nhánh TP.HCM hoặc Hà Nội, đảm bảo phân mảnh ngang nguyên thủy và dẫn xuất."*

### Demo 2 — Lọc Phân Vùng FDW & Ngắt Thật Máy Chủ Trụ Sở (`12:20 – 13:20`, 60s)
- **Người thao tác:** Nguyên gõ lệnh Terminal · **Người thuyết minh:** **Nguyễn Văn Tuấn** *(Chuyển sang Tab 2: `admin.html` ➔ mục **Cụm Phân tán DB**)*
- **Các bước thao tác:**
  1. Chỉ trạng thái **3/3 máy chủ xanh** (`pg-hq`, `pg-cn1`, `pg-cn2`) và thông số nhân bản WAL (`pub_global_catalog` ➔ 2 chi nhánh).
  2. Chọn `branch_id = 2 (Hà Nội)` và bấm **EXPLAIN Partition Pruning** ➔ chỉ rõ kết quả chỉ xuất hiện `Foreign Scan on orders_cn2`, bỏ qua hoàn toàn TP.HCM.
  3. Chuyển sang Terminal chạy lệnh ngắt thật máy chủ Trụ sở:
     ```bash
     docker stop techcore-pg-hq
     ```
  4. Quay lại Tab 2 bấm **Làm mới trạng thái** ➔ màn hình chuyển màu vàng **Chế độ Tự trị cục bộ (`LOCAL_AUTONOMY`)**: `pg-hq` báo **OFFLINE**, nhưng `pg-cn1` và `pg-cn2` vẫn **ONLINE**; chuyển sang Tab 1 bấm tải lại trang sản phẩm hoặc xem đơn hàng để chứng minh cửa hàng vẫn hoạt động bình thường!
- **Câu chốt:** *"Dù Trụ sở đã dừng hoàn toàn, cả 2 chi nhánh TP.HCM và Hà Nội vẫn đọc danh mục và bán hàng bình thường không gián đoạn."*

### Demo 3 — Tra Cứu Hợp Nhất 3 Tầng & MinIO Console (`13:20 – 14:20`, 60s)
- **Người thao tác & nói:** **Nguyễn Văn Tuấn** *(Đang ở Tab 2 ➔ mục **Tra cứu Hợp nhất** & Tab 3: MinIO Console)*
- **Các bước thao tác:**
  1. Trong lúc chờ/hoặc sau khi bật lại HQ (`docker start techcore-pg-hq`), gõ từ khóa **`FurMark`** ➔ bấm **Tra cứu hợp nhất** ➔ chỉ vào 1 thẻ kết quả duy nhất hiển thị đủ 3 nhãn: **PostgreSQL (`pg-cn2`)**, **MongoDB (nhật ký test)** và **MinIO (ảnh bàn giao PC)**.
  2. Xóa ô tìm kiếm, gõ cụm tiếng Việt có dấu **`rè quạt`** ➔ mở ngay phiếu bảo hành `RMA-2611-12` (TP.HCM), số Serial `SN-NV4070S-7120` và ảnh cận cảnh card lỗi.
  3. Chuyển sang **Tab 3 (MinIO Console `:9001`)** ➔ mở thư mục `techcore-media/objects/sha256/5e/` để thầy thấy tệp ảnh vật lý được đặt tên theo mã băm SHA-256.
- **Câu chốt:** *"Chỉ từ 1 triệu chứng tiếng Việt hay từ khóa nhật ký, hệ thống tự động nối ngược từ MongoDB sang đúng nút PostgreSQL chi nhánh và kéo ảnh gốc từ MinIO trong khoảng 140 ms."*

### Demo 4 — Kiểm Chứng Khử Trùng SHA-256 & Khôi Phục Cụm (`14:20 – 15:00`, 40s)
- **Người thao tác & nói:** **Dương Trung Nguyên**
- **Các bước thao tác:**
  1. Copy 8 ký tự đầu mã SHA-256 (`5e21b8e4`) dán thẳng vào ô **Tra cứu Hợp nhất** ➔ hệ thống tra ngược tức thì bằng Hashed Index O(1) ra mọi đối tượng đang dùng chung tấm ảnh đó (đồng thời nhắc lại cơ chế tăng bộ đếm `ref_count` mà không lưu tệp trùng).
  2. Quay lại mục **Cụm Phân tán DB** bấm **Làm mới** (sau khi `docker start techcore-pg-hq` đã chạy xong) ➔ xác nhận toàn cụm trở lại **3/3 nút XANH** và luồng đồng bộ WAL nối lại tự động.
- **Câu kết thúc (`14:55 – 15:00`):**
  > *"Trên đây là toàn bộ phần báo cáo và trình diễn trực tiếp của nhóm. Nhóm em xin chân thành cảm ơn TS. Văn Thế Thành đã theo dõi và kính mong nhận được câu hỏi cùng góp ý từ Thầy ạ!"*

---

## PHỤ LỤC — Mẹo Trả Lời Nhanh Khi TS. Văn Thế Thành Đặt Câu Hỏi

| Câu hỏi thường gặp của Thầy | Slide tua lại | Ý trả lời ngắn gọn, trúng trọng tâm |
| :--- | :---: | :--- |
| **1. Phân mảnh ngang và ngang dẫn xuất khác nhau sao?** | **Trang 12** | Ngang nguyên thủy chia dòng của bảng dựa trên cột của chính nó (`orders` theo `branch_id`); Ngang dẫn xuất chia bảng con (`order_items`) đi theo bảng cha qua khóa ngoại ghép `(branch_id, order_id)` để luôn nằm cùng máy chủ, nối hóa đơn 100% cục bộ không tốn mạng. |
| **2. Có phân mảnh dọc chưa? Tái tạo kiểu gì?** | **Trang 13** | Có 2 cấp: trong SQL tách `staff` (ở chi nhánh) và `staff_accounts` (mật khẩu tại HQ), tái tạo không mất mát bằng `Natural Join` theo `staff_id`; cấp đa mô hình tách giao dịch (PG) – nhật ký (Mongo) – ảnh (MinIO). |
| **3. Sao chọn Logical Replication mà không dùng Physical?** | **Trang 14** | Physical khóa chi nhánh ở chế độ Read-Only nên chi nhánh không tự tạo đơn/trừ kho được và bị sao chép cả bảng mật khẩu. Logical cho phép chọn đúng 5 bảng danh mục và chi nhánh vẫn đọc-ghi độc lập. |
| **4. Khi ngắt HQ, khách đăng ký mới hoặc sửa giá thì sao?** | **Trang 17 & 27** | Theo định lý CAP: tạm khóa các thao tác toàn chuỗi (sửa giá, điều chuyển, đăng ký toàn chuỗi) để giữ nhất quán (CP), trong khi bán hàng cục bộ vẫn hoạt động bình thường (AP). Hướng mở rộng là thêm hàng đợi Outbox đồng bộ ngược khi HQ phục hồi. |
| **5. Làm sao tránh 2 khách mua cùng lúc sản phẩm cuối?** | **Trang 16** | Kết hợp 3 lớp ngay tại nút chi nhánh: khóa dòng dữ liệu tuần tự (Row Lock), ràng buộc cứng `CHECK (qty >= 0)` và Trigger `trg_shard_guard_inventory` kiểm tra số dư trước khi trừ kho. |
| **6. Tra cứu tiếng Việt có dấu trên MongoDB xử lý thế nào?** | **Trang 21** | Đặt `default_language = "none"` trên chỉ mục `$text` để tắt cơ chế cắt đuôi từ tiếng Anh, kết hợp trọng số (Tiêu đề 10, Thẻ 8, Triệu chứng 6) và chỉ mục băm Hashed O(1) cho SHA-256. |
| **7. Xóa 1 đơn hàng có làm mất ảnh đang dùng ở chỗ khác không?** | **Trang 20** | Không. Nhờ bảng `media_registry` đếm `ref_count`: gỡ khỏi đơn chỉ giảm đếm (2 ➔ 1) và giữ nguyên tệp trên MinIO; chỉ xóa tệp vật lý khi `ref_count = 0`. |
