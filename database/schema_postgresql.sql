-- =============================================================================
-- HỆ THỐNG QUẢN LÝ CHUỖI CỬA HÀNG THIẾT BỊ VI TÍNH (TECHCORE CHAIN ERP)
-- DBMS: PostgreSQL 14+
-- Thiết kế chuẩn 3NF + Stored Procedures xử lý giao dịch & dữ liệu mẫu
-- =============================================================================

DROP SCHEMA IF EXISTS techcore CASCADE;
CREATE SCHEMA techcore;
SET search_path TO techcore, public;

-- 1. Bảng Chi nhánh (Khóa phân mảnh ngang cho mô hình CSDL phân tán)
CREATE TABLE ChiNhanh (
    MaCN        VARCHAR(10) PRIMARY KEY,
    Code        VARCHAR(15) NOT NULL UNIQUE,
    TenCN       VARCHAR(100) NOT NULL,
    DiaChi      VARCHAR(255) NOT NULL,
    QuanLy      VARCHAR(100) NOT NULL,
    SoNhanVien  INT NOT NULL DEFAULT 0 CHECK (SoNhanVien >= 0),
    ChiTieuTuan NUMERIC(14, 2) NOT NULL DEFAULT 0, -- Triệu VNĐ
    TrangThai   VARCHAR(30) NOT NULL CHECK (TrangThai IN ('Hoạt động', 'Bảo trì kho', 'Tạm đóng'))
);

-- 2. Bảng Nhân viên
CREATE TABLE NhanVien (
    MaNV        VARCHAR(10) PRIMARY KEY,
    HoTen       VARCHAR(100) NOT NULL,
    ChucVu      VARCHAR(80) NOT NULL,
    MaCN        VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN) ON UPDATE CASCADE,
    CaLamViec   VARCHAR(30) NOT NULL,
    SoDienThoai VARCHAR(20),
    HieuSuatKPI VARCHAR(20) NOT NULL DEFAULT '100% KPI'
);

-- 3. Bảng Khách hàng (Chuẩn hóa, dùng chung toàn chuỗi)
CREATE TABLE KhachHang (
    MaKH          VARCHAR(12) PRIMARY KEY,
    HoTen         VARCHAR(120) NOT NULL,
    SoDienThoai   VARCHAR(20) NOT NULL UNIQUE,
    Email         VARCHAR(120),
    HangThanhVien VARCHAR(30) NOT NULL DEFAULT 'Thành viên' CHECK (HangThanhVien IN ('Thành viên', 'Bạc', 'Vàng', 'VIP / Doanh nghiệp')),
    NgayTao       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. Bảng Nhà cung cấp
CREATE TABLE NhaCungCap (
    MaNCC       VARCHAR(12) PRIMARY KEY,
    TenNCC      VARCHAR(150) NOT NULL,
    MaSoThue    VARCHAR(30) NOT NULL UNIQUE,
    SoDienThoai VARCHAR(20) NOT NULL,
    Email       VARCHAR(120),
    DiaChi      VARCHAR(255)
);

-- 5. Bảng Sản phẩm (Danh mục linh kiện chuẩn dùng chung toàn chuỗi)
CREATE TABLE SanPham (
    MaSKU           VARCHAR(20) PRIMARY KEY,
    TenSP           VARCHAR(200) NOT NULL,
    DanhMuc         VARCHAR(50) NOT NULL,
    HangSX          VARCHAR(60) NOT NULL,
    DonGia          NUMERIC(14, 0) NOT NULL CHECK (DonGia > 0),
    ThoiGianBHThang INT NOT NULL DEFAULT 36 CHECK (ThoiGianBHThang >= 0),
    DinhMucToiThieu INT NOT NULL DEFAULT 3 CHECK (DinhMucToiThieu >= 0)
);

-- 6. Bảng Tồn kho theo chi nhánh (Quan hệ N-N giữa ChiNhanh và SanPham)
CREATE TABLE TonKhoChiNhanh (
    MaCN        VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN) ON DELETE CASCADE,
    MaSKU       VARCHAR(20) NOT NULL REFERENCES SanPham(MaSKU) ON DELETE CASCADE,
    SoLuongTon  INT NOT NULL DEFAULT 0 CHECK (SoLuongTon >= 0),
    PRIMARY KEY (MaCN, MaSKU)
);

-- 7. Bảng Phiếu nhập kho từ Nhà cung cấp
CREATE TABLE PhieuNhapKho (
    MaPN        VARCHAR(20) PRIMARY KEY,
    MaCN        VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    MaNCC       VARCHAR(12) NOT NULL REFERENCES NhaCungCap(MaNCC),
    MaNV        VARCHAR(10) REFERENCES NhanVien(MaNV),
    NgayNhap    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    TongTien    NUMERIC(15, 0) NOT NULL DEFAULT 0 CHECK (TongTien >= 0),
    GhiChu      VARCHAR(255)
);

CREATE TABLE ChiTietPhieuNhap (
    MaPN        VARCHAR(20) NOT NULL REFERENCES PhieuNhapKho(MaPN) ON DELETE CASCADE,
    MaSKU       VARCHAR(20) NOT NULL REFERENCES SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    DonGiaNhap  NUMERIC(14, 0) NOT NULL CHECK (DonGiaNhap > 0),
    PRIMARY KEY (MaPN, MaSKU)
);

-- 8. Bảng Đơn hàng & Chi tiết đơn hàng
CREATE TABLE DonHang (
    MaDH          VARCHAR(20) PRIMARY KEY,
    MaCN          VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    MaKH          VARCHAR(12) NOT NULL REFERENCES KhachHang(MaKH),
    MaNV          VARCHAR(10) REFERENCES NhanVien(MaNV),
    LoaiDon       VARCHAR(20) NOT NULL DEFAULT 'Bán lẻ' CHECK (LoaiDon IN ('Bán lẻ', 'Build PC', 'Doanh nghiệp')),
    PhuongThucTT  VARCHAR(30) NOT NULL DEFAULT 'Chuyển khoản' CHECK (PhuongThucTT IN ('Tiền mặt', 'Chuyển khoản', 'Thẻ / Trả góp')),
    NgayLap       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    TrangThai     VARCHAR(30) NOT NULL DEFAULT 'Hoàn thành' CHECK (TrangThai IN ('Hoàn thành', 'Đang lắp ráp', 'Chờ thanh toán', 'Đã hủy')),
    TongTien      NUMERIC(15, 0) NOT NULL DEFAULT 0 CHECK (TongTien >= 0)
);

CREATE TABLE ChiTietDonHang (
    MaDH        VARCHAR(20) NOT NULL REFERENCES DonHang(MaDH) ON DELETE CASCADE,
    MaSKU       VARCHAR(20) NOT NULL REFERENCES SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    DonGiaBan   NUMERIC(14, 0) NOT NULL CHECK (DonGiaBan >= 0),
    PRIMARY KEY (MaDH, MaSKU)
);

-- 9. Bảng Thiết bị Serial (1-1 với từng sản phẩm vật lý - Chuẩn hóa tra cứu bảo hành)
CREATE TABLE ThietBi_Serial (
    SerialNumber  VARCHAR(40) PRIMARY KEY,
    MaSKU         VARCHAR(20) NOT NULL REFERENCES SanPham(MaSKU),
    MaCN_HienTai  VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    TrangThaiKho  VARCHAR(25) NOT NULL DEFAULT 'TrongKho' CHECK (TrangThaiKho IN ('TrongKho', 'DaBan', 'DangDieuChuyen', 'BaoHanh')),
    MaPN          VARCHAR(20) REFERENCES PhieuNhapKho(MaPN),
    MaDH          VARCHAR(20) REFERENCES DonHang(MaDH),
    NgayBan       TIMESTAMP,
    HanBaoHanh    DATE
);

-- 10. Bảng Phiếu điều chuyển kho liên chi nhánh
CREATE TABLE PhieuDieuChuyen (
    MaPhieu     VARCHAR(20) PRIMARY KEY,
    MaCN_Xuat   VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    MaCN_Nhan   VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    MaSKU       VARCHAR(20) NOT NULL REFERENCES SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    NgayTao     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    TrangThai   VARCHAR(30) NOT NULL DEFAULT 'Đã nhập kho' CHECK (TrangThai IN ('Đang vận chuyển', 'Đã nhập kho', 'Đã hủy')),
    CHECK (MaCN_Xuat <> MaCN_Nhan)
);

-- 11. Bảng Phiếu bảo hành (RMA) - Tham chiếu SerialNumber, không lưu trùng thông tin khách/SP
CREATE TABLE PhieuBaoHanh (
    MaRMA         VARCHAR(20) PRIMARY KEY,
    SerialNumber  VARCHAR(40) NOT NULL REFERENCES ThietBi_Serial(SerialNumber),
    MaCN_TiepNhan VARCHAR(10) NOT NULL REFERENCES ChiNhanh(MaCN),
    MaKH          VARCHAR(12) NOT NULL REFERENCES KhachHang(MaKH),
    MoTaLoi       VARCHAR(255) NOT NULL,
    NgayTiepNhan  DATE NOT NULL DEFAULT CURRENT_DATE,
    TrangThai     VARCHAR(30) NOT NULL DEFAULT 'Đang kiểm tra' CHECK (TrangThai IN ('Đang kiểm tra', 'Gửi hãng', 'Đã đổi mới', 'Đã trả khách'))
);

-- Chỉ mục tối ưu truy vấn chuỗi lớn
CREATE INDEX idx_serial_lookup ON ThietBi_Serial(MaSKU, MaCN_HienTai, TrangThaiKho);
CREATE INDEX idx_donhang_cn_ngay ON DonHang(MaCN, NgayLap DESC);
CREATE INDEX idx_khachhang_sdt ON KhachHang(SoDienThoai);
CREATE INDEX idx_baohanh_serial ON PhieuBaoHanh(SerialNumber);

-- =============================================================================
-- STORED PROCEDURES XỬ LÝ NGHIỆP VỤ (TRANSACTION + ROW LOCKING)
-- =============================================================================

-- SP 1: Bán hàng POS / Build PC (Kiểm tra tồn, trừ kho, gán SerialNumber cụ thể)
CREATE OR REPLACE PROCEDURE sp_TaoDonBanHang(
    p_MaDH         VARCHAR(20),
    p_MaCN         VARCHAR(10),
    p_MaKH         VARCHAR(12),
    p_MaNV         VARCHAR(10),
    p_MaSKU        VARCHAR(20),
    p_SoLuong      INT,
    p_LoaiDon      VARCHAR(20) DEFAULT 'Bán lẻ',
    p_PhuongThucTT VARCHAR(30) DEFAULT 'Chuyển khoản'
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_TonHienTai INT;
    v_DonGia     NUMERIC(14, 0);
    v_ThangBH    INT;
    v_SerialList TEXT[];
BEGIN
    IF p_SoLuong <= 0 THEN
        RAISE EXCEPTION 'Số lượng bán phải lớn hơn 0';
    END IF;

    -- Khóa dòng tồn kho để chống Race Condition / bán âm kho
    SELECT SoLuongTon INTO v_TonHienTai
    FROM TonKhoChiNhanh
    WHERE MaCN = p_MaCN AND MaSKU = p_MaSKU
    FOR UPDATE;

    IF v_TonHienTai IS NULL OR v_TonHienTai < p_SoLuong THEN
        RAISE EXCEPTION 'Kho chi nhánh % không đủ hàng cho mã % (còn %)', p_MaCN, p_MaSKU, COALESCE(v_TonHienTai, 0);
    END IF;

    SELECT DonGia, ThoiGianBHThang INTO v_DonGia, v_ThangBH
    FROM SanPham WHERE MaSKU = p_MaSKU;

    -- Lấy đúng p_SoLuong Serial đang có sẵn trong kho chi nhánh
    SELECT ARRAY(
        SELECT SerialNumber
        FROM ThietBi_Serial
        WHERE MaSKU = p_MaSKU AND MaCN_HienTai = p_MaCN AND TrangThaiKho = 'TrongKho'
        ORDER BY SerialNumber
        LIMIT p_SoLuong
        FOR UPDATE SKIP LOCKED
    ) INTO v_SerialList;

    IF COALESCE(array_length(v_SerialList, 1), 0) < p_SoLuong THEN
        RAISE EXCEPTION 'Không đủ Serial khả dụng trong kho % cho %', p_MaCN, p_MaSKU;
    END IF;

    -- Tạo đơn hàng
    INSERT INTO DonHang (MaDH, MaCN, MaKH, MaNV, LoaiDon, PhuongThucTT, TrangThai, TongTien)
    VALUES (p_MaDH, p_MaCN, p_MaKH, p_MaNV, p_LoaiDon, p_PhuongThucTT, 'Hoàn thành', v_DonGia * p_SoLuong);

    INSERT INTO ChiTietDonHang (MaDH, MaSKU, SoLuong, DonGiaBan)
    VALUES (p_MaDH, p_MaSKU, p_SoLuong, v_DonGia);

    -- Trừ tồn kho
    UPDATE TonKhoChiNhanh
    SET SoLuongTon = SoLuongTon - p_SoLuong
    WHERE MaCN = p_MaCN AND MaSKU = p_MaSKU;

    -- Cập nhật trạng thái Serial và tính ngày hết hạn bảo hành
    UPDATE ThietBi_Serial
    SET TrangThaiKho = 'DaBan',
        MaDH = p_MaDH,
        NgayBan = CURRENT_TIMESTAMP,
        HanBaoHanh = (CURRENT_DATE + (v_ThangBH || ' months')::INTERVAL)::DATE
    WHERE SerialNumber = ANY(v_SerialList);
END;
$$;

-- SP 2: Điều chuyển kho liên chi nhánh (Nguyên tử: Trừ kho xuất + Cộng kho nhận + Chuyển Serial)
CREATE OR REPLACE PROCEDURE sp_DieuChuyenKho(
    p_MaPhieu VARCHAR(20),
    p_MaCN_Xuat VARCHAR(10),
    p_MaCN_Nhan VARCHAR(10),
    p_MaSKU VARCHAR(20),
    p_SoLuong INT
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_TonXuat INT;
    v_SerialList TEXT[];
BEGIN
    IF p_MaCN_Xuat = p_MaCN_Nhan THEN
        RAISE EXCEPTION 'Chi nhánh xuất và chi nhánh nhận phải khác nhau';
    END IF;

    SELECT SoLuongTon INTO v_TonXuat
    FROM TonKhoChiNhanh
    WHERE MaCN = p_MaCN_Xuat AND MaSKU = p_MaSKU
    FOR UPDATE;

    IF v_TonXuat IS NULL OR v_TonXuat < p_SoLuong THEN
        RAISE EXCEPTION 'Kho xuất % không đủ số lượng điều chuyển (%)', p_MaCN_Xuat, p_MaSKU;
    END IF;

    SELECT ARRAY(
        SELECT SerialNumber
        FROM ThietBi_Serial
        WHERE MaSKU = p_MaSKU AND MaCN_HienTai = p_MaCN_Xuat AND TrangThaiKho = 'TrongKho'
        LIMIT p_SoLuong
        FOR UPDATE SKIP LOCKED
    ) INTO v_SerialList;

    UPDATE TonKhoChiNhanh
    SET SoLuongTon = SoLuongTon - p_SoLuong
    WHERE MaCN = p_MaCN_Xuat AND MaSKU = p_MaSKU;

    INSERT INTO TonKhoChiNhanh (MaCN, MaSKU, SoLuongTon)
    VALUES (p_MaCN_Nhan, p_MaSKU, p_SoLuong)
    ON CONFLICT (MaCN, MaSKU) DO UPDATE
    SET SoLuongTon = TonKhoChiNhanh.SoLuongTon + EXCLUDED.SoLuongTon;

    UPDATE ThietBi_Serial
    SET MaCN_HienTai = p_MaCN_Nhan
    WHERE SerialNumber = ANY(v_SerialList);

    INSERT INTO PhieuDieuChuyen (MaPhieu, MaCN_Xuat, MaCN_Nhan, MaSKU, SoLuong, TrangThai)
    VALUES (p_MaPhieu, p_MaCN_Xuat, p_MaCN_Nhan, p_MaSKU, p_SoLuong, 'Đã nhập kho');
END;
$$;

-- SP 3: Tiếp nhận bảo hành RMA tự động tra cứu Serial -> Khách hàng -> Hạn bảo hành
CREATE OR REPLACE PROCEDURE sp_TiepNhanBaoHanh(
    p_MaRMA VARCHAR(20),
    p_SerialNumber VARCHAR(40),
    p_MaCN_TiepNhan VARCHAR(10),
    p_MoTaLoi VARCHAR(255)
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_MaKH VARCHAR(12);
    v_HanBH DATE;
    v_TrangThaiKho VARCHAR(25);
BEGIN
    SELECT s.TrangThaiKho, s.HanBaoHanh, d.MaKH
    INTO v_TrangThaiKho, v_HanBH, v_MaKH
    FROM ThietBi_Serial s
    LEFT JOIN DonHang d ON s.MaDH = d.MaDH
    WHERE s.SerialNumber = p_SerialNumber;

    IF v_TrangThaiKho IS NULL THEN
        RAISE EXCEPTION 'Không tìm thấy Serial Number % trong hệ thống', p_SerialNumber;
    END IF;
    IF v_TrangThaiKho <> 'DaBan' OR v_MaKH IS NULL THEN
        RAISE EXCEPTION 'Thiết bị % chưa ghi nhận xuất bán cho khách hàng', p_SerialNumber;
    END IF;
    IF v_HanBH < CURRENT_DATE THEN
        RAISE EXCEPTION 'Thiết bị % đã hết hạn bảo hành từ ngày %', p_SerialNumber, v_HanBH;
    END IF;

    INSERT INTO PhieuBaoHanh (MaRMA, SerialNumber, MaCN_TiepNhan, MaKH, MoTaLoi, TrangThai)
    VALUES (p_MaRMA, p_SerialNumber, p_MaCN_TiepNhan, v_MaKH, p_MoTaLoi, 'Đang kiểm tra');
END;
$$;

-- =============================================================================
-- DỮ LIỆU MẪU ĐỒNG BỘ 100% VỚI GIAO DIỆN WEB
-- =============================================================================

INSERT INTO ChiNhanh VALUES
('HCM01', 'CN-HCM01', 'Quận 1, TP.HCM', '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', 'Trần Minh Khôi', 18, 4200, 'Hoạt động'),
('HCM02', 'CN-HCM02', 'Thủ Đức, TP.HCM', '45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM', 'Lê Hoàng Nam', 14, 3100, 'Hoạt động'),
('HN01',  'CN-HN01',  'Cầu Giấy, Hà Nội', '215 Xuân Thủy, Cầu Giấy, Hà Nội', 'Phạm Thu Hà', 16, 3600, 'Hoạt động'),
('HN02',  'CN-HN02',  'Hai Bà Trưng, HN', '89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội', 'Đỗ Quang Dũng', 15, 3400, 'Hoạt động'),
('DN01',  'CN-DN01',  'Hải Châu, Đà Nẵng', '162 Hàm Nghi, Hải Châu, Đà Nẵng', 'Võ Thị Lan Anh', 11, 2200, 'Bảo trì kho');

INSERT INTO NhanVien VALUES
('NV-01', 'Trần Minh Khôi', 'Quản lý chi nhánh', 'HCM01', 'Full-time', '0901 234 111', '112% KPI'),
('NV-02', 'Nguyễn Gia Bảo', 'Tư vấn Build PC', 'HCM01', 'Ca sáng', '0901 234 222', '98% KPI'),
('NV-03', 'Lê Hoàng Nam', 'Quản lý chi nhánh', 'HCM02', 'Full-time', '0902 556 333', '105% KPI'),
('NV-04', 'Trần Hữu Lộc', 'Kỹ thuật viên lắp ráp', 'HCM02', 'Ca chiều', '0902 556 444', '108% KPI'),
('NV-05', 'Phạm Thu Hà', 'Quản lý chi nhánh', 'HN01', 'Full-time', '0913 789 555', '118% KPI'),
('NV-06', 'Vũ Ngọc Ánh', 'Tư vấn bán hàng', 'HN01', 'Ca sáng', '0913 789 666', '101% KPI'),
('NV-07', 'Đỗ Quang Dũng', 'Quản lý chi nhánh', 'HN02', 'Full-time', '0914 888 777', '94% KPI'),
('NV-08', 'Võ Thị Lan Anh', 'Quản lý chi nhánh', 'DN01', 'Full-time', '0905 999 888', '89% KPI');

INSERT INTO KhachHang (MaKH, HoTen, SoDienThoai, Email, HangThanhVien) VALUES
('KH-001', 'Lê Minh Quân', '0908 412 889', 'quan.le@gmail.com', 'Vàng'),
('KH-002', 'Phạm Đức Mạnh', '0912 773 204', 'manh.pham@outlook.com', 'Bạc'),
('KH-003', 'Công ty TNHH Studio Pixel', '028 3899 5511', 'procurement@studiopixel.vn', 'VIP / Doanh nghiệp'),
('KH-004', 'Hoàng Thảo Vy', '0987 601 334', 'thaovy.hoang@gmail.com', 'Thành viên'),
('KH-005', 'Ngô Tấn Phát', '0905 332 198', 'phat.ngo@gmail.com', 'Bạc'),
('KH-006', 'Nguyễn Văn Hùng', '0909 112 345', 'hung.nv@gmail.com', 'Vàng'),
('KH-007', 'Đinh Tuấn Anh', '0918 445 920', 'tuananh.dinh@gmail.com', 'Bạc');

INSERT INTO NhaCungCap VALUES
('NCC-FPT', 'Công ty Phân phối Synnex FPT', '0101234567', '028 7300 6688', 'b2b@synnexfpt.com', 'Khu chế xuất Tân Thuận, Q.7, TP.HCM'),
('NCC-VSP', 'Công ty TNHH Viễn Sơn', '0302345678', '028 3832 6085', 'sales@vienson.vn', '175 Nguyễn Thị Minh Khai, Q.1, TP.HCM'),
('NCC-TLC', 'Công ty CP TM Tin học Thủy Linh', '0103456789', '024 3537 1525', 'kinhdoanh@thuylinh.vn', '33 Thái Hà, Đống Đa, Hà Nội');

INSERT INTO SanPham VALUES
('GPU-NV4070S',   'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', 'GPU / VGA', 'ASUS', 17990000, 36, 5),
('CPU-AMD7800X3D','AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz)', 'CPU', 'AMD', 10490000, 36, 6),
('CPU-INT14700K', 'Intel Core i7-14700K (20C/28T, 5.6GHz)', 'CPU', 'Intel', 10890000, 36, 5),
('MB-B650TOMA',   'MSI MAG B650 TOMAHAWK WIFI DDR5', 'Mainboard', 'MSI', 5490000, 36, 4),
('RAM-COR32D5',   'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000', 'RAM', 'Corsair', 3290000, 36, 8),
('SSD-SAM990P1T', 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', 'SSD / HDD', 'Samsung', 2890000, 60, 10),
('MON-LG27GP850', 'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz', 'Màn hình', 'LG', 7990000, 24, 4),
('LAP-ROG16G',    'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070', 'Laptop', 'ASUS', 52990000, 24, 2),
('PSU-RM850E',    'Corsair RM850e 850W 80 Plus Gold ATX 3.0', 'Nguồn & Case', 'Corsair', 3190000, 84, 6);

INSERT INTO TonKhoChiNhanh (MaCN, MaSKU, SoLuongTon) VALUES
('HCM01','GPU-NV4070S',12),('HCM02','GPU-NV4070S',7),('HN01','GPU-NV4070S',9),('HN02','GPU-NV4070S',3),('DN01','GPU-NV4070S',4),
('HCM01','CPU-AMD7800X3D',15),('HCM02','CPU-AMD7800X3D',4),('HN01','CPU-AMD7800X3D',11),('HN02','CPU-AMD7800X3D',8),('DN01','CPU-AMD7800X3D',2),
('HCM01','CPU-INT14700K',9),('HCM02','CPU-INT14700K',6),('HN01','CPU-INT14700K',7),('HN02','CPU-INT14700K',5),('DN01','CPU-INT14700K',3),
('HCM01','MB-B650TOMA',8),('HCM02','MB-B650TOMA',5),('HN01','MB-B650TOMA',4),('HN02','MB-B650TOMA',6),('DN01','MB-B650TOMA',1),
('HCM01','RAM-COR32D5',22),('HCM02','RAM-COR32D5',14),('HN01','RAM-COR32D5',18),('HN02','RAM-COR32D5',9),('DN01','RAM-COR32D5',6),
('HCM01','SSD-SAM990P1T',26),('HCM02','SSD-SAM990P1T',11),('HN01','SSD-SAM990P1T',14),('HN02','SSD-SAM990P1T',7),('DN01','SSD-SAM990P1T',5),
('HCM01','MON-LG27GP850',7),('HCM02','MON-LG27GP850',3),('HN01','MON-LG27GP850',6),('HN02','MON-LG27GP850',2),('DN01','MON-LG27GP850',4),
('HCM01','LAP-ROG16G',4),('HCM02','LAP-ROG16G',2),('HN01','LAP-ROG16G',3),('HN02','LAP-ROG16G',1),('DN01','LAP-ROG16G',0),
('HCM01','PSU-RM850E',14),('HCM02','PSU-RM850E',9),('HN01','PSU-RM850E',10),('HN02','PSU-RM850E',4),('DN01','PSU-RM850E',5);

INSERT INTO PhieuNhapKho VALUES
('PN-2611-01', 'HCM01', 'NCC-FPT', 'NV-01', '2026-11-20 10:00:00', 215880000, 'Nhập lô RTX 4070 SUPER & Laptop ROG'),
('PN-2611-02', 'HN01',  'NCC-TLC', 'NV-05', '2026-11-22 14:15:00', 104900000, 'Nhập bổ sung CPU AMD Ryzen 7 7800X3D');

INSERT INTO ChiTietPhieuNhap VALUES
('PN-2611-01', 'GPU-NV4070S', 12, 16200000),
('PN-2611-02', 'CPU-AMD7800X3D', 10, 9500000);

INSERT INTO DonHang VALUES
('DH-2611-084', 'HCM01', 'KH-001', 'NV-02', 'Bán lẻ', 'Chuyển khoản', '2026-11-28 09:42:00', 'Hoàn thành', 21180000),
('DH-2611-083', 'HN01',  'KH-002', 'NV-06', 'Build PC', 'Chuyển khoản', '2026-11-28 09:15:00', 'Đang lắp ráp', 19270000),
('DH-2611-082', 'HCM02', 'KH-003', 'NV-04', 'Doanh nghiệp', 'Chuyển khoản', '2026-11-27 17:30:00', 'Hoàn thành', 105980000),
('DH-2611-081', 'HN02',  'KH-004', 'NV-07', 'Bán lẻ', 'Tiền mặt', '2026-11-27 15:10:00', 'Chờ thanh toán', 13770000),
('DH-2611-080', 'DN01',  'KH-005', 'NV-08', 'Bán lẻ', 'Thẻ / Trả góp', '2026-11-27 11:05:00', 'Hoàn thành', 10890000);

INSERT INTO ChiTietDonHang VALUES
('DH-2611-084', 'GPU-NV4070S', 1, 17990000),
('DH-2611-084', 'PSU-RM850E', 1, 3190000),
('DH-2611-083', 'CPU-AMD7800X3D', 1, 10490000),
('DH-2611-083', 'MB-B650TOMA', 1, 5490000),
('DH-2611-083', 'RAM-COR32D5', 1, 3290000),
('DH-2611-082', 'LAP-ROG16G', 2, 52990000),
('DH-2611-081', 'MON-LG27GP850', 1, 7990000),
('DH-2611-081', 'SSD-SAM990P1T', 2, 2890000),
('DH-2611-080', 'CPU-INT14700K', 1, 10890000);

INSERT INTO ThietBi_Serial VALUES
-- Serial đã bán (gắn đơn hàng + hạn BH)
('SN-NV4070S-8821', 'GPU-NV4070S',    'HCM01', 'DaBan', 'PN-2611-01', 'DH-2611-084', '2026-11-28 09:42:00', '2029-11-28'),
('SN-RM850E-4102',  'PSU-RM850E',     'HCM01', 'DaBan', 'PN-2611-01', 'DH-2611-084', '2026-11-28 09:42:00', '2033-11-28'),
('SN-7800X3D-1190', 'CPU-AMD7800X3D', 'HN01',  'DaBan', 'PN-2611-02', 'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-B650-9033',    'MB-B650TOMA',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-DDR5-7741',    'RAM-COR32D5',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-ROG16-0041',   'LAP-ROG16G',     'HCM02', 'DaBan', 'PN-2611-01', 'DH-2611-082', '2026-11-27 17:30:00', '2028-11-27'),
('SN-ROG16-0042',   'LAP-ROG16G',     'HCM02', 'DaBan', 'PN-2611-01', 'DH-2611-082', '2026-11-27 17:30:00', '2028-11-27'),
('SN-NV4070S-7120', 'GPU-NV4070S',    'HCM01', 'DaBan', NULL,         'DH-2611-084', '2026-03-14 11:00:00', '2029-03-14'),
('SN-B650-4418',    'MB-B650TOMA',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-08-02 15:00:00', '2029-08-02'),
-- Serial đang tồn trong kho để test sp_TaoDonBanHang & sp_DieuChuyenKho
('SN-NV4070S-9001', 'GPU-NV4070S',    'HCM01', 'TrongKho', 'PN-2611-01', NULL, NULL, NULL),
('SN-NV4070S-9002', 'GPU-NV4070S',    'HCM01', 'TrongKho', 'PN-2611-01', NULL, NULL, NULL),
('SN-7800X3D-2001', 'CPU-AMD7800X3D', 'HN01',  'TrongKho', 'PN-2611-02', NULL, NULL, NULL);

INSERT INTO PhieuDieuChuyen VALUES
('DC-1128-01', 'HCM01', 'HN02', 'GPU-NV4070S', 3, '2026-11-28 08:30:00', 'Đang vận chuyển'),
('DC-1127-04', 'HCM01', 'DN01', 'MB-B650TOMA', 2, '2026-11-27 14:20:00', 'Đã nhập kho');

INSERT INTO PhieuBaoHanh VALUES
('RMA-2611-12', 'SN-NV4070S-7120', 'HCM01', 'KH-006', 'Quạt kêu rè ở tải >75%', '2026-11-25', 'Gửi hãng'),
('RMA-2611-11', 'SN-B650-4418',    'HN01',  'KH-007', 'Không nhận khe RAM B2', '2026-11-24', 'Đang kiểm tra');
