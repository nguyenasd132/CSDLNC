# TechCore Chain ERP — Quản lý chuỗi cửa hàng thiết bị vi tính (CSDLNC)

Giao diện web và lược đồ cơ sở dữ liệu chuẩn **3NF** cho bài toán quản lý chuỗi cửa hàng bán lẻ & lắp ráp thiết bị vi tính đa chi nhánh.

## Cấu trúc thư mục

- `index.html`, `styles.css`, `app.js`: Giao diện quản lý chuỗi (Vanilla HTML/CSS/JS, hỗ trợ Sáng/Tối và Responsive).
- `database/schema_postgresql.sql`: Lược đồ 11 bảng chuẩn 3NF, khóa ngoại, index, Stored Procedures (`sp_TaoDonBanHang`, `sp_DieuChuyenKho`, `sp_TiepNhanBaoHanh`) và dữ liệu mẫu cho **PostgreSQL 14+**.
- `database/schema_sqlserver.sql`: Phiên bản **Microsoft SQL Server (T-SQL 2019+)** tương đương với `UPDLOCK, ROWLOCK`.

## Các phân hệ chính

1. **Tổng quan chuỗi**: Theo dõi KPI doanh thu, giá trị tồn kho, cảnh báo dưới định mức theo từng chi nhánh hoặc toàn chuỗi.
2. **Sản phẩm, Kho & Serial**: Quản lý `TonKhoChiNhanh`, danh sách `ThietBi_Serial`, nhập kho từ NCC và điều chuyển kho liên chi nhánh.
3. **Đơn hàng & POS**: Tạo đơn bán lẻ / Build PC / doanh nghiệp, tự động trừ tồn kho chi nhánh và gán Serial khả dụng.
4. **Khách hàng & NCC**: Quản lý thông tin khách hàng, hạng thành viên, nhà cung cấp và lịch sử `PhieuNhapKho`.
5. **Chi nhánh & Nhân sự**: Theo dõi hiệu suất 5 chi nhánh (`CN-HCM01`, `CN-HCM02`, `CN-HN01`, `CN-HN02`, `CN-DN01`) và nhân viên.
6. **Bảo hành & Serial (RMA)**: Tra cứu `SerialNumber` tự động JOIN ra sản phẩm, khách hàng và hạn bảo hành.

## Chạy nhanh giao diện

Mở trực tiếp `index.html` trên trình duyệt hoặc chạy server tĩnh:

```bash
python3 -m http.server 8080
```
