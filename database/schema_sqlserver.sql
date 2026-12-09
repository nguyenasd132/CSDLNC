-- =============================================================================
-- HỆ THỐNG QUẢN LÝ CHUỖI CỬA HÀNG THIẾT BỊ VI TÍNH (TECHCORE CHAIN ERP)
-- DBMS: Microsoft SQL Server (T-SQL 2019+)
-- Thiết kế chuẩn 3NF + Stored Procedures xử lý giao dịch & dữ liệu mẫu
-- =============================================================================

IF DB_ID('TechCoreChainDB') IS NULL
    CREATE DATABASE TechCoreChainDB;
GO
USE TechCoreChainDB;
GO

-- 1. Bảng Chi nhánh
CREATE TABLE dbo.ChiNhanh (
    MaCN        VARCHAR(10) NOT NULL PRIMARY KEY,
    Code        VARCHAR(15) NOT NULL UNIQUE,
    TenCN       NVARCHAR(100) NOT NULL,
    DiaChi      NVARCHAR(255) NOT NULL,
    QuanLy      NVARCHAR(100) NOT NULL,
    SoNhanVien  INT NOT NULL DEFAULT 0 CHECK (SoNhanVien >= 0),
    ChiTieuTuan DECIMAL(14, 2) NOT NULL DEFAULT 0,
    TrangThai   NVARCHAR(30) NOT NULL CHECK (TrangThai IN (N'Hoạt động', N'Bảo trì kho', N'Tạm đóng'))
);

-- 2. Bảng Nhân viên
CREATE TABLE dbo.NhanVien (
    MaNV        VARCHAR(10) NOT NULL PRIMARY KEY,
    HoTen       NVARCHAR(100) NOT NULL,
    ChucVu      NVARCHAR(80) NOT NULL,
    MaCN        VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    CaLamViec   NVARCHAR(30) NOT NULL,
    SoDienThoai VARCHAR(20) NULL,
    HieuSuatKPI NVARCHAR(20) NOT NULL DEFAULT N'100% KPI'
);

-- 3. Bảng Khách hàng
CREATE TABLE dbo.KhachHang (
    MaKH          VARCHAR(12) NOT NULL PRIMARY KEY,
    HoTen         NVARCHAR(120) NOT NULL,
    SoDienThoai   VARCHAR(20) NOT NULL UNIQUE,
    Email         VARCHAR(120) NULL,
    HangThanhVien NVARCHAR(30) NOT NULL DEFAULT N'Thành viên'
                  CHECK (HangThanhVien IN (N'Thành viên', N'Bạc', N'Vàng', N'VIP / Doanh nghiệp')),
    NgayTao       DATETIME2 NOT NULL DEFAULT SYSDATETIME()
);

-- 4. Bảng Nhà cung cấp
CREATE TABLE dbo.NhaCungCap (
    MaNCC       VARCHAR(12) NOT NULL PRIMARY KEY,
    TenNCC      NVARCHAR(150) NOT NULL,
    MaSoThue    VARCHAR(30) NOT NULL UNIQUE,
    SoDienThoai VARCHAR(20) NOT NULL,
    Email       VARCHAR(120) NULL,
    DiaChi      NVARCHAR(255) NULL
);

-- 5. Bảng Sản phẩm
CREATE TABLE dbo.SanPham (
    MaSKU           VARCHAR(20) NOT NULL PRIMARY KEY,
    TenSP           NVARCHAR(200) NOT NULL,
    DanhMuc         NVARCHAR(50) NOT NULL,
    HangSX          NVARCHAR(60) NOT NULL,
    DonGia          DECIMAL(14, 0) NOT NULL CHECK (DonGia > 0),
    ThoiGianBHThang INT NOT NULL DEFAULT 36 CHECK (ThoiGianBHThang >= 0),
    DinhMucToiThieu INT NOT NULL DEFAULT 3 CHECK (DinhMucToiThieu >= 0)
);

-- 6. Bảng Tồn kho theo chi nhánh
CREATE TABLE dbo.TonKhoChiNhanh (
    MaCN        VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaSKU       VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.SanPham(MaSKU),
    SoLuongTon  INT NOT NULL DEFAULT 0 CHECK (SoLuongTon >= 0),
    CONSTRAINT PK_TonKhoChiNhanh PRIMARY KEY (MaCN, MaSKU)
);

-- 7. Bảng Phiếu nhập kho
CREATE TABLE dbo.PhieuNhapKho (
    MaPN        VARCHAR(20) NOT NULL PRIMARY KEY,
    MaCN        VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaNCC       VARCHAR(12) NOT NULL FOREIGN KEY REFERENCES dbo.NhaCungCap(MaNCC),
    MaNV        VARCHAR(10) NULL FOREIGN KEY REFERENCES dbo.NhanVien(MaNV),
    NgayNhap    DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    TongTien    DECIMAL(15, 0) NOT NULL DEFAULT 0 CHECK (TongTien >= 0),
    GhiChu      NVARCHAR(255) NULL
);

CREATE TABLE dbo.ChiTietPhieuNhap (
    MaPN        VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.PhieuNhapKho(MaPN) ON DELETE CASCADE,
    MaSKU       VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    DonGiaNhap  DECIMAL(14, 0) NOT NULL CHECK (DonGiaNhap > 0),
    CONSTRAINT PK_ChiTietPhieuNhap PRIMARY KEY (MaPN, MaSKU)
);

-- 8. Bảng Đơn hàng & Chi tiết đơn hàng
CREATE TABLE dbo.DonHang (
    MaDH          VARCHAR(20) NOT NULL PRIMARY KEY,
    MaCN          VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaKH          VARCHAR(12) NOT NULL FOREIGN KEY REFERENCES dbo.KhachHang(MaKH),
    MaNV          VARCHAR(10) NULL FOREIGN KEY REFERENCES dbo.NhanVien(MaNV),
    LoaiDon       NVARCHAR(20) NOT NULL DEFAULT N'Bán lẻ' CHECK (LoaiDon IN (N'Bán lẻ', N'Build PC', N'Doanh nghiệp')),
    PhuongThucTT  NVARCHAR(30) NOT NULL DEFAULT N'Chuyển khoản' CHECK (PhuongThucTT IN (N'Tiền mặt', N'Chuyển khoản', N'Thẻ / Trả góp')),
    NgayLap       DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    TrangThai     NVARCHAR(30) NOT NULL DEFAULT N'Hoàn thành' CHECK (TrangThai IN (N'Hoàn thành', N'Đang lắp ráp', N'Chờ thanh toán', N'Đã hủy')),
    TongTien      DECIMAL(15, 0) NOT NULL DEFAULT 0 CHECK (TongTien >= 0)
);

CREATE TABLE dbo.ChiTietDonHang (
    MaDH        VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.DonHang(MaDH) ON DELETE CASCADE,
    MaSKU       VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    DonGiaBan   DECIMAL(14, 0) NOT NULL CHECK (DonGiaBan >= 0),
    CONSTRAINT PK_ChiTietDonHang PRIMARY KEY (MaDH, MaSKU)
);

-- 9. Bảng Thiết bị Serial
CREATE TABLE dbo.ThietBi_Serial (
    SerialNumber  VARCHAR(40) NOT NULL PRIMARY KEY,
    MaSKU         VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.SanPham(MaSKU),
    MaCN_HienTai  VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    TrangThaiKho  VARCHAR(25) NOT NULL DEFAULT 'TrongKho' CHECK (TrangThaiKho IN ('TrongKho', 'DaBan', 'DangDieuChuyen', 'BaoHanh')),
    MaPN          VARCHAR(20) NULL FOREIGN KEY REFERENCES dbo.PhieuNhapKho(MaPN),
    MaDH          VARCHAR(20) NULL FOREIGN KEY REFERENCES dbo.DonHang(MaDH),
    NgayBan       DATETIME2 NULL,
    HanBaoHanh    DATE NULL
);

-- 10. Bảng Phiếu điều chuyển kho liên chi nhánh
CREATE TABLE dbo.PhieuDieuChuyen (
    MaPhieu     VARCHAR(20) NOT NULL PRIMARY KEY,
    MaCN_Xuat   VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaCN_Nhan   VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaSKU       VARCHAR(20) NOT NULL FOREIGN KEY REFERENCES dbo.SanPham(MaSKU),
    SoLuong     INT NOT NULL CHECK (SoLuong > 0),
    NgayTao     DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    TrangThai   NVARCHAR(30) NOT NULL DEFAULT N'Đã nhập kho' CHECK (TrangThai IN (N'Đang vận chuyển', N'Đã nhập kho', N'Đã hủy')),
    CONSTRAINT CK_DieuChuyen_KhacCN CHECK (MaCN_Xuat <> MaCN_Nhan)
);

-- 11. Bảng Phiếu bảo hành (RMA)
CREATE TABLE dbo.PhieuBaoHanh (
    MaRMA         VARCHAR(20) NOT NULL PRIMARY KEY,
    SerialNumber  VARCHAR(40) NOT NULL FOREIGN KEY REFERENCES dbo.ThietBi_Serial(SerialNumber),
    MaCN_TiepNhan VARCHAR(10) NOT NULL FOREIGN KEY REFERENCES dbo.ChiNhanh(MaCN),
    MaKH          VARCHAR(12) NOT NULL FOREIGN KEY REFERENCES dbo.KhachHang(MaKH),
    MoTaLoi       NVARCHAR(255) NOT NULL,
    NgayTiepNhan  DATE NOT NULL DEFAULT CAST(GETDATE() AS DATE),
    TrangThai     NVARCHAR(30) NOT NULL DEFAULT N'Đang kiểm tra' CHECK (TrangThai IN (N'Đang kiểm tra', N'Gửi hãng', N'Đã đổi mới', N'Đã trả khách'))
);
GO

CREATE INDEX IX_ThietBiSerial_Lookup ON dbo.ThietBi_Serial(MaSKU, MaCN_HienTai, TrangThaiKho);
CREATE INDEX IX_DonHang_CN_Ngay ON dbo.DonHang(MaCN, NgayLap DESC);
CREATE INDEX IX_KhachHang_SDT ON dbo.KhachHang(SoDienThoai);
GO

-- =============================================================================
-- STORED PROCEDURES (TRANSACTION + UPDLOCK CHỐNG BÁN ÂM KHO)
-- =============================================================================

CREATE OR ALTER PROCEDURE dbo.sp_TaoDonBanHang
    @MaDH         VARCHAR(20),
    @MaCN         VARCHAR(10),
    @MaKH         VARCHAR(12),
    @MaNV         VARCHAR(10),
    @MaSKU        VARCHAR(20),
    @SoLuong      INT,
    @LoaiDon      NVARCHAR(20) = N'Bán lẻ',
    @PhuongThucTT NVARCHAR(30) = N'Chuyển khoản'
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @SoLuong <= 0
        THROW 50001, N'Số lượng bán phải lớn hơn 0.', 1;

    BEGIN TRAN;
        DECLARE @TonHienTai INT, @DonGia DECIMAL(14,0), @ThangBH INT;

        SELECT @TonHienTai = SoLuongTon
        FROM dbo.TonKhoChiNhanh WITH (UPDLOCK, ROWLOCK)
        WHERE MaCN = @MaCN AND MaSKU = @MaSKU;

        IF @TonHienTai IS NULL OR @TonHienTai < @SoLuong
        BEGIN
            ROLLBACK TRAN;
            THROW 50002, N'Tồn kho tại chi nhánh không đủ để xuất đơn.', 1;
        END

        SELECT @DonGia = DonGia, @ThangBH = ThoiGianBHThang
        FROM dbo.SanPham WHERE MaSKU = @MaSKU;

        DECLARE @PickedSerials TABLE (SerialNumber VARCHAR(40));
        INSERT INTO @PickedSerials (SerialNumber)
        SELECT TOP (@SoLuong) SerialNumber
        FROM dbo.ThietBi_Serial WITH (UPDLOCK, READPAST)
        WHERE MaSKU = @MaSKU AND MaCN_HienTai = @MaCN AND TrangThaiKho = 'TrongKho'
        ORDER BY SerialNumber;

        IF (SELECT COUNT(*) FROM @PickedSerials) < @SoLuong
        BEGIN
            ROLLBACK TRAN;
            THROW 50003, N'Không đủ Serial khả dụng trong kho chi nhánh.', 1;
        END

        INSERT INTO dbo.DonHang (MaDH, MaCN, MaKH, MaNV, LoaiDon, PhuongThucTT, TrangThai, TongTien)
        VALUES (@MaDH, @MaCN, @MaKH, @MaNV, @LoaiDon, @PhuongThucTT, N'Hoàn thành', @DonGia * @SoLuong);

        INSERT INTO dbo.ChiTietDonHang (MaDH, MaSKU, SoLuong, DonGiaBan)
        VALUES (@MaDH, @MaSKU, @SoLuong, @DonGia);

        UPDATE dbo.TonKhoChiNhanh
        SET SoLuongTon = SoLuongTon - @SoLuong
        WHERE MaCN = @MaCN AND MaSKU = @MaSKU;

        UPDATE s
        SET s.TrangThaiKho = 'DaBan',
            s.MaDH = @MaDH,
            s.NgayBan = SYSDATETIME(),
            s.HanBaoHanh = DATEADD(MONTH, @ThangBH, CAST(GETDATE() AS DATE))
        FROM dbo.ThietBi_Serial s
        INNER JOIN @PickedSerials p ON s.SerialNumber = p.SerialNumber;
    COMMIT TRAN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DieuChuyenKho
    @MaPhieu   VARCHAR(20),
    @MaCN_Xuat VARCHAR(10),
    @MaCN_Nhan VARCHAR(10),
    @MaSKU     VARCHAR(20),
    @SoLuong   INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @MaCN_Xuat = @MaCN_Nhan
        THROW 50010, N'Chi nhánh xuất và nhận phải khác nhau.', 1;

    BEGIN TRAN;
        DECLARE @TonXuat INT;
        SELECT @TonXuat = SoLuongTon
        FROM dbo.TonKhoChiNhanh WITH (UPDLOCK, ROWLOCK)
        WHERE MaCN = @MaCN_Xuat AND MaSKU = @MaSKU;

        IF @TonXuat IS NULL OR @TonXuat < @SoLuong
        BEGIN
            ROLLBACK TRAN;
            THROW 50011, N'Kho xuất không đủ hàng để điều chuyển.', 1;
        END

        UPDATE dbo.TonKhoChiNhanh
        SET SoLuongTon = SoLuongTon - @SoLuong
        WHERE MaCN = @MaCN_Xuat AND MaSKU = @MaSKU;

        IF EXISTS (SELECT 1 FROM dbo.TonKhoChiNhanh WHERE MaCN = @MaCN_Nhan AND MaSKU = @MaSKU)
            UPDATE dbo.TonKhoChiNhanh SET SoLuongTon = SoLuongTon + @SoLuong WHERE MaCN = @MaCN_Nhan AND MaSKU = @MaSKU;
        ELSE
            INSERT INTO dbo.TonKhoChiNhanh (MaCN, MaSKU, SoLuongTon) VALUES (@MaCN_Nhan, @MaSKU, @SoLuong);

        ;WITH TopSerials AS (
            SELECT TOP (@SoLuong) SerialNumber
            FROM dbo.ThietBi_Serial WITH (UPDLOCK, READPAST)
            WHERE MaSKU = @MaSKU AND MaCN_HienTai = @MaCN_Xuat AND TrangThaiKho = 'TrongKho'
        )
        UPDATE dbo.ThietBi_Serial
        SET MaCN_HienTai = @MaCN_Nhan
        WHERE SerialNumber IN (SELECT SerialNumber FROM TopSerials);

        INSERT INTO dbo.PhieuDieuChuyen (MaPhieu, MaCN_Xuat, MaCN_Nhan, MaSKU, SoLuong, TrangThai)
        VALUES (@MaPhieu, @MaCN_Xuat, @MaCN_Nhan, @MaSKU, @SoLuong, N'Đã nhập kho');
    COMMIT TRAN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TiepNhanBaoHanh
    @MaRMA         VARCHAR(20),
    @SerialNumber  VARCHAR(40),
    @MaCN_TiepNhan VARCHAR(10),
    @MoTaLoi       NVARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @MaKH VARCHAR(12), @HanBH DATE, @TrangThaiKho VARCHAR(25);

    SELECT @TrangThaiKho = s.TrangThaiKho, @HanBH = s.HanBaoHanh, @MaKH = d.MaKH
    FROM dbo.ThietBi_Serial s
    LEFT JOIN dbo.DonHang d ON s.MaDH = d.MaDH
    WHERE s.SerialNumber = @SerialNumber;

    IF @TrangThaiKho IS NULL
        THROW 50020, N'Không tìm thấy Serial Number trong hệ thống.', 1;
    IF @TrangThaiKho <> 'DaBan' OR @MaKH IS NULL
        THROW 50021, N'Thiết bị chưa được bán ra cho khách hàng.', 1;
    IF @HanBH < CAST(GETDATE() AS DATE)
        THROW 50022, N'Thiết bị đã hết hạn bảo hành.', 1;

    INSERT INTO dbo.PhieuBaoHanh (MaRMA, SerialNumber, MaCN_TiepNhan, MaKH, MoTaLoi, TrangThai)
    VALUES (@MaRMA, @SerialNumber, @MaCN_TiepNhan, @MaKH, @MoTaLoi, N'Đang kiểm tra');
END;
GO

-- =============================================================================
-- DỮ LIỆU MẪU
-- =============================================================================

INSERT INTO dbo.ChiNhanh VALUES
('HCM01', 'CN-HCM01', N'Quận 1, TP.HCM', N'128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', N'Trần Minh Khôi', 18, 4200, N'Hoạt động'),
('HCM02', 'CN-HCM02', N'Thủ Đức, TP.HCM', N'45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM', N'Lê Hoàng Nam', 14, 3100, N'Hoạt động'),
('HN01',  'CN-HN01',  N'Cầu Giấy, Hà Nội', N'215 Xuân Thủy, Cầu Giấy, Hà Nội', N'Phạm Thu Hà', 16, 3600, N'Hoạt động'),
('HN02',  'CN-HN02',  N'Hai Bà Trưng, HN', N'89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội', N'Đỗ Quang Dũng', 15, 3400, N'Hoạt động'),
('DN01',  'CN-DN01',  N'Hải Châu, Đà Nẵng', N'162 Hàm Nghi, Hải Châu, Đà Nẵng', N'Võ Thị Lan Anh', 11, 2200, N'Bảo trì kho');

INSERT INTO dbo.NhanVien VALUES
('NV-01', N'Trần Minh Khôi', N'Quản lý chi nhánh', 'HCM01', N'Full-time', '0901 234 111', N'112% KPI'),
('NV-02', N'Nguyễn Gia Bảo', N'Tư vấn Build PC', 'HCM01', N'Ca sáng', '0901 234 222', N'98% KPI'),
('NV-03', N'Lê Hoàng Nam', N'Quản lý chi nhánh', 'HCM02', N'Full-time', '0902 556 333', N'105% KPI'),
('NV-04', N'Trần Hữu Lộc', N'Kỹ thuật viên lắp ráp', 'HCM02', N'Ca chiều', '0902 556 444', N'108% KPI'),
('NV-05', N'Phạm Thu Hà', N'Quản lý chi nhánh', 'HN01', N'Full-time', '0913 789 555', N'118% KPI'),
('NV-06', N'Vũ Ngọc Ánh', N'Tư vấn bán hàng', 'HN01', N'Ca sáng', '0913 789 666', N'101% KPI'),
('NV-07', N'Đỗ Quang Dũng', N'Quản lý chi nhánh', 'HN02', N'Full-time', '0914 888 777', N'94% KPI'),
('NV-08', N'Võ Thị Lan Anh', N'Quản lý chi nhánh', 'DN01', N'Full-time', '0905 999 888', N'89% KPI');

INSERT INTO dbo.KhachHang (MaKH, HoTen, SoDienThoai, Email, HangThanhVien) VALUES
('KH-001', N'Lê Minh Quân', '0908 412 889', 'quan.le@gmail.com', N'Vàng'),
('KH-002', N'Phạm Đức Mạnh', '0912 773 204', 'manh.pham@outlook.com', N'Bạc'),
('KH-003', N'Công ty TNHH Studio Pixel', '028 3899 5511', 'procurement@studiopixel.vn', N'VIP / Doanh nghiệp'),
('KH-004', N'Hoàng Thảo Vy', '0987 601 334', 'thaovy.hoang@gmail.com', N'Thành viên'),
('KH-005', N'Ngô Tấn Phát', '0905 332 198', 'phat.ngo@gmail.com', N'Bạc'),
('KH-006', N'Nguyễn Văn Hùng', '0909 112 345', 'hung.nv@gmail.com', N'Vàng'),
('KH-007', N'Đinh Tuấn Anh', '0918 445 920', 'tuananh.dinh@gmail.com', N'Bạc');

INSERT INTO dbo.NhaCungCap VALUES
('NCC-FPT', N'Công ty Phân phối Synnex FPT', '0101234567', '028 7300 6688', 'b2b@synnexfpt.com', N'Khu chế xuất Tân Thuận, Q.7, TP.HCM'),
('NCC-VSP', N'Công ty TNHH Viễn Sơn', '0302345678', '028 3832 6085', 'sales@vienson.vn', N'175 Nguyễn Thị Minh Khai, Q.1, TP.HCM'),
('NCC-TLC', N'Công ty CP TM Tin học Thủy Linh', '0103456789', '024 3537 1525', 'kinhdoanh@thuylinh.vn', N'33 Thái Hà, Đống Đa, Hà Nội');

INSERT INTO dbo.SanPham VALUES
('GPU-NV4070S',   N'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', N'GPU / VGA', N'ASUS', 17990000, 36, 5),
('CPU-AMD7800X3D',N'AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz)', N'CPU', N'AMD', 10490000, 36, 6),
('CPU-INT14700K', N'Intel Core i7-14700K (20C/28T, 5.6GHz)', N'CPU', N'Intel', 10890000, 36, 5),
('MB-B650TOMA',   N'MSI MAG B650 TOMAHAWK WIFI DDR5', N'Mainboard', N'MSI', 5490000, 36, 4),
('RAM-COR32D5',   N'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000', N'RAM', N'Corsair', 3290000, 36, 8),
('SSD-SAM990P1T', N'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', N'SSD / HDD', N'Samsung', 2890000, 60, 10),
('MON-LG27GP850', N'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz', N'Màn hình', N'LG', 7990000, 24, 4),
('LAP-ROG16G',    N'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070', N'Laptop', N'ASUS', 52990000, 24, 2),
('PSU-RM850E',    N'Corsair RM850e 850W 80 Plus Gold ATX 3.0', N'Nguồn & Case', N'Corsair', 3190000, 84, 6);

INSERT INTO dbo.TonKhoChiNhanh VALUES
('HCM01','GPU-NV4070S',12),('HCM02','GPU-NV4070S',7),('HN01','GPU-NV4070S',9),('HN02','GPU-NV4070S',3),('DN01','GPU-NV4070S',4),
('HCM01','CPU-AMD7800X3D',15),('HCM02','CPU-AMD7800X3D',4),('HN01','CPU-AMD7800X3D',11),('HN02','CPU-AMD7800X3D',8),('DN01','CPU-AMD7800X3D',2),
('HCM01','CPU-INT14700K',9),('HCM02','CPU-INT14700K',6),('HN01','CPU-INT14700K',7),('HN02','CPU-INT14700K',5),('DN01','CPU-INT14700K',3),
('HCM01','MB-B650TOMA',8),('HCM02','MB-B650TOMA',5),('HN01','MB-B650TOMA',4),('HN02','MB-B650TOMA',6),('DN01','MB-B650TOMA',1),
('HCM01','RAM-COR32D5',22),('HCM02','RAM-COR32D5',14),('HN01','RAM-COR32D5',18),('HN02','RAM-COR32D5',9),('DN01','RAM-COR32D5',6),
('HCM01','SSD-SAM990P1T',26),('HCM02','SSD-SAM990P1T',11),('HN01','SSD-SAM990P1T',14),('HN02','SSD-SAM990P1T',7),('DN01','SSD-SAM990P1T',5),
('HCM01','MON-LG27GP850',7),('HCM02','MON-LG27GP850',3),('HN01','MON-LG27GP850',6),('HN02','MON-LG27GP850',2),('DN01','MON-LG27GP850',4),
('HCM01','LAP-ROG16G',4),('HCM02','LAP-ROG16G',2),('HN01','LAP-ROG16G',3),('HN02','LAP-ROG16G',1),('DN01','LAP-ROG16G',0),
('HCM01','PSU-RM850E',14),('HCM02','PSU-RM850E',9),('HN01','PSU-RM850E',10),('HN02','PSU-RM850E',4),('DN01','PSU-RM850E',5);

INSERT INTO dbo.PhieuNhapKho VALUES
('PN-2611-01', 'HCM01', 'NCC-FPT', 'NV-01', '2026-11-20 10:00:00', 215880000, N'Nhập lô RTX 4070 SUPER & Laptop ROG'),
('PN-2611-02', 'HN01',  'NCC-TLC', 'NV-05', '2026-11-22 14:15:00', 104900000, N'Nhập bổ sung CPU AMD Ryzen 7 7800X3D');

INSERT INTO dbo.ChiTietPhieuNhap VALUES
('PN-2611-01', 'GPU-NV4070S', 12, 16200000),
('PN-2611-02', 'CPU-AMD7800X3D', 10, 9500000);

INSERT INTO dbo.DonHang VALUES
('DH-2611-084', 'HCM01', 'KH-001', 'NV-02', N'Bán lẻ', N'Chuyển khoản', '2026-11-28 09:42:00', N'Hoàn thành', 21180000),
('DH-2611-083', 'HN01',  'KH-002', 'NV-06', N'Build PC', N'Chuyển khoản', '2026-11-28 09:15:00', N'Đang lắp ráp', 19270000),
('DH-2611-082', 'HCM02', 'KH-003', 'NV-04', N'Doanh nghiệp', N'Chuyển khoản', '2026-11-27 17:30:00', N'Hoàn thành', 105980000),
('DH-2611-081', 'HN02',  'KH-004', 'NV-07', N'Bán lẻ', N'Tiền mặt', '2026-11-27 15:10:00', N'Chờ thanh toán', 13770000),
('DH-2611-080', 'DN01',  'KH-005', 'NV-08', N'Bán lẻ', N'Thẻ / Trả góp', '2026-11-27 11:05:00', N'Hoàn thành', 10890000);

INSERT INTO dbo.ChiTietDonHang VALUES
('DH-2611-084', 'GPU-NV4070S', 1, 17990000),
('DH-2611-084', 'PSU-RM850E', 1, 3190000),
('DH-2611-083', 'CPU-AMD7800X3D', 1, 10490000),
('DH-2611-083', 'MB-B650TOMA', 1, 5490000),
('DH-2611-083', 'RAM-COR32D5', 1, 3290000),
('DH-2611-082', 'LAP-ROG16G', 2, 52990000),
('DH-2611-081', 'MON-LG27GP850', 1, 7990000),
('DH-2611-081', 'SSD-SAM990P1T', 2, 2890000),
('DH-2611-080', 'CPU-INT14700K', 1, 10890000);

INSERT INTO dbo.ThietBi_Serial VALUES
('SN-NV4070S-8821', 'GPU-NV4070S',    'HCM01', 'DaBan', 'PN-2611-01', 'DH-2611-084', '2026-11-28 09:42:00', '2029-11-28'),
('SN-RM850E-4102',  'PSU-RM850E',     'HCM01', 'DaBan', 'PN-2611-01', 'DH-2611-084', '2026-11-28 09:42:00', '2033-11-28'),
('SN-7800X3D-1190', 'CPU-AMD7800X3D', 'HN01',  'DaBan', 'PN-2611-02', 'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-B650-9033',    'MB-B650TOMA',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-DDR5-7741',    'RAM-COR32D5',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-11-28 09:15:00', '2029-11-28'),
('SN-ROG16-0041',   'LAP-ROG16G',     'HCM02', 'DaBan', 'PN-2611-01', 'DH-2611-082', '2026-11-27 17:30:00', '2028-11-27'),
('SN-ROG16-0042',   'LAP-ROG16G',     'HCM02', 'DaBan', 'PN-2611-01', 'DH-2611-082', '2026-11-27 17:30:00', '2028-11-27'),
('SN-NV4070S-7120', 'GPU-NV4070S',    'HCM01', 'DaBan', NULL,         'DH-2611-084', '2026-03-14 11:00:00', '2029-03-14'),
('SN-B650-4418',    'MB-B650TOMA',    'HN01',  'DaBan', NULL,         'DH-2611-083', '2026-08-02 15:00:00', '2029-08-02'),
('SN-NV4070S-9001', 'GPU-NV4070S',    'HCM01', 'TrongKho', 'PN-2611-01', NULL, NULL, NULL),
('SN-NV4070S-9002', 'GPU-NV4070S',    'HCM01', 'TrongKho', 'PN-2611-01', NULL, NULL, NULL),
('SN-7800X3D-2001', 'CPU-AMD7800X3D', 'HN01',  'TrongKho', 'PN-2611-02', NULL, NULL, NULL);

INSERT INTO dbo.PhieuDieuChuyen VALUES
('DC-1128-01', 'HCM01', 'HN02', 'GPU-NV4070S', 3, '2026-11-28 08:30:00', N'Đang vận chuyển'),
('DC-1127-04', 'HCM01', 'DN01', 'MB-B650TOMA', 2, '2026-11-27 14:20:00', N'Đã nhập kho');

INSERT INTO dbo.PhieuBaoHanh VALUES
('RMA-2611-12', 'SN-NV4070S-7120', 'HCM01', 'KH-006', N'Quạt kêu rè ở tải >75%', '2026-11-25', N'Gửi hãng'),
('RMA-2611-11', 'SN-B650-4418',    'HN01',  'KH-007', N'Không nhận khe RAM B2', '2026-11-24', N'Đang kiểm tra');
GO
