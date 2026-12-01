// =============================================================================
// TechToYou Admin & CSDL ERP (chuẩn 3NF, đồng bộ 5 chi nhánh & Storefront)
// =============================================================================

const BRANCHES = [
  { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM', region: 'NAM', address: '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', manager: 'Trần Minh Khôi', staffCount: 18, target: 4200, status: 'Hoạt động' },
  { id: 'HCM02', code: 'CN-HCM02', name: 'Thủ Đức, TP.HCM', region: 'NAM', address: '45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM', manager: 'Lê Hoàng Nam', staffCount: 14, target: 3100, status: 'Hoạt động' },
  { id: 'HN01',  code: 'CN-HN01',  name: 'Cầu Giấy, Hà Nội', region: 'BAC', address: '215 Xuân Thủy, Cầu Giấy, Hà Nội', manager: 'Phạm Thu Hà', staffCount: 16, target: 3600, status: 'Hoạt động' },
  { id: 'HN02',  code: 'CN-HN02',  name: 'Hai Bà Trưng, HN', region: 'BAC', address: '89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội', manager: 'Đỗ Quang Dũng', staffCount: 15, target: 3400, status: 'Hoạt động' },
  { id: 'DN01',  code: 'CN-DN01',  name: 'Hải Châu, Đà Nẵng', region: 'TRUNG', address: '162 Hàm Nghi, Hải Châu, Đà Nẵng', manager: 'Võ Thị Lan Anh', staffCount: 11, target: 2200, status: 'Bảo trì kho' }
];

const STAFF = [
  { id: 'NV-01', name: 'Trần Minh Khôi', email: 'khoi.tran@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'admin', region: 'ALL', branch: 'HCM01', shift: 'Full-time', performance: '112% KPI' },
  { id: 'NV-02', name: 'Nguyễn Gia Bảo', email: 'kythuat@techtoyou.vn', role: 'Kỹ thuật viên Build PC & RMA', rbacRole: 'ky_thuat_vien', region: 'NAM', branch: 'HCM01', shift: 'Ca sáng', performance: '98% KPI' },
  { id: 'NV-03', name: 'Lê Hoàng Nam', email: 'nam.le@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'admin', region: 'ALL', branch: 'HCM02', shift: 'Full-time', performance: '105% KPI' },
  { id: 'NV-04', name: 'Trần Hữu Lộc', email: 'loc.tran@techtoyou.vn', role: 'Kỹ thuật viên lắp ráp', rbacRole: 'ky_thuat_vien', region: 'NAM', branch: 'HCM02', shift: 'Ca chiều', performance: '108% KPI' },
  { id: 'NV-05', name: 'Phạm Thu Hà', email: 'nhanvien@techtoyou.vn', role: 'Nhân viên kinh doanh Miền Bắc', rbacRole: 'nhan_vien', region: 'BAC', branch: 'HN01', shift: 'Full-time', performance: '118% KPI' },
  { id: 'NV-06', name: 'Vũ Ngọc Ánh', email: 'anh.vu@techtoyou.vn', role: 'Tư vấn bán hàng', rbacRole: 'nhan_vien', region: 'BAC', branch: 'HN01', shift: 'Ca sáng', performance: '101% KPI' },
  { id: 'NV-07', name: 'Đỗ Quang Dũng', email: 'dung.do@techtoyou.vn', role: 'Nhân viên bán hàng', rbacRole: 'nhan_vien', region: 'BAC', branch: 'HN02', shift: 'Full-time', performance: '94% KPI' },
  { id: 'NV-08', name: 'Võ Thị Lan Anh', email: 'anh.vo@techtoyou.vn', role: 'Nhân viên bán hàng Miền Trung', rbacRole: 'nhan_vien', region: 'TRUNG', branch: 'DN01', shift: 'Full-time', performance: '89% KPI' }
];

const CUSTOMERS = [
  { id: 'KH-001', name: 'Lê Minh Quân', phone: '0908 412 889', email: 'quan.le@gmail.com', tier: 'Vàng' },
  { id: 'KH-002', name: 'Phạm Đức Mạnh', phone: '0912 773 204', email: 'manh.pham@outlook.com', tier: 'Bạc' },
  { id: 'KH-003', name: 'Công ty TNHH Studio Pixel', phone: '028 3899 5511', email: 'procurement@studiopixel.vn', tier: 'VIP / Doanh nghiệp' },
  { id: 'KH-004', name: 'Hoàng Thảo Vy', phone: '0987 601 334', email: 'thaovy.hoang@gmail.com', tier: 'Thành viên' },
  { id: 'KH-005', name: 'Ngô Tấn Phát', phone: '0905 332 198', email: 'phat.ngo@gmail.com', tier: 'Bạc' },
  { id: 'KH-006', name: 'Nguyễn Văn Hùng', phone: '0909 112 345', email: 'hung.nv@gmail.com', tier: 'Vàng' },
  { id: 'KH-007', name: 'Đinh Tuấn Anh', phone: '0918 445 920', email: 'tuananh.dinh@gmail.com', tier: 'Bạc' }
];

const SUPPLIERS = [
  { id: 'NCC-FPT', name: 'Công ty Phân phối Synnex FPT', taxCode: '0101234567', phone: '028 7300 6688', email: 'b2b@synnexfpt.com', address: 'Khu chế xuất Tân Thuận, Q.7, TP.HCM' },
  { id: 'NCC-VSP', name: 'Công ty TNHH Viễn Sơn', taxCode: '0302345678', phone: '028 3832 6085', email: 'sales@vienson.vn', address: '175 Nguyễn Thị Minh Khai, Q.1, TP.HCM' },
  { id: 'NCC-TLC', name: 'Công ty CP TM Tin học Thủy Linh', taxCode: '0103456789', phone: '024 3537 1525', email: 'kinhdoanh@thuylinh.vn', address: '33 Thái Hà, Đống Đa, Hà Nội' }
];

const PRODUCTS = [
  { sku: 'TTY-PC-7800X3D', name: 'PC TechToYou Ryzen 7 7800X3D / RTX 5070 12GB GDDR7', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'ryzen', brand: 'TechToYou', price: 48680000, oldPrice: 53990000, warranty: 36, minStock: 3, image: 'assets/products/PC-WHITE.jpg', chipSpecs: ['R7 7800X3D', 'RTX 5070', '32GB DDR5', '1TB Gen4'] },
  { sku: 'TTY-PC-14400F',  name: 'PC TechToYou Intel i5-14400F / RTX 3050 6GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'i5', brand: 'TechToYou', price: 18290000, oldPrice: 19380000, warranty: 36, minStock: 4, image: 'assets/products/PC-BLACK.jpg', chipSpecs: ['i5-14400F', 'RTX 3050', '16GB DDR4', '512GB SSD'] },
  { sku: 'TTY-PC-W14400F', name: 'PC TechToYou White i5-14400F / RTX 4060 8GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'i5', brand: 'TechToYou', price: 21590000, oldPrice: 23490000, warranty: 36, minStock: 3, image: 'assets/products/PC-WHITE.jpg', chipSpecs: ['i5-14400F', 'RTX 4060', '16GB DDR5', '1TB NVMe'] },
  { sku: 'TTY-PC-14700K',  name: 'PC TechToYou Intel i7-14700K / RTX 5070 Ti 16GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'i7', brand: 'TechToYou', price: 51680000, oldPrice: 55990000, warranty: 36, minStock: 2, image: 'assets/products/PC-BLACK.jpg', chipSpecs: ['i7-14700K', 'RTX 5070 Ti', '32GB DDR5', '1TB Gen4'] },
  { sku: 'TTY-PC-9800X3D', name: 'PC TechToYou Ryzen 7 9800X3D / RTX 5080 16GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'ryzen', brand: 'TechToYou', price: 67680000, oldPrice: 72990000, warranty: 36, minStock: 2, image: 'assets/products/PC-BLACK.jpg', chipSpecs: ['R7 9800X3D', 'RTX 5080', '64GB DDR5', '2TB Gen5'] },
  { sku: 'LAP-ROG16G',     name: 'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070', category: 'Laptop', brand: 'ASUS', price: 52990000, oldPrice: 56990000, warranty: 24, minStock: 4, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'LAP-AC-ANV15',   name: 'Laptop Gaming Acer Nitro V 15 ANV15-51-58AN', category: 'Laptop', brand: 'ACER', price: 20990000, oldPrice: 23990000, warranty: 24, minStock: 5, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'LAP-LN-LOQ15',   name: 'Laptop Lenovo LOQ 15ARP9 Ryzen 7 7435HS / RTX 4060', category: 'Laptop', brand: 'LENOVO', price: 26490000, oldPrice: 29490000, warranty: 24, minStock: 4, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'LAP-AS-TUFA15',  name: 'Laptop ASUS TUF Gaming A15 FA507NVR', category: 'Laptop', brand: 'ASUS', price: 25290000, oldPrice: 27990000, warranty: 24, minStock: 4, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'LAP-MS-KATANA15',name: 'Laptop Gaming MSI Katana 15 B13VFK i7 / RTX 4060', category: 'Laptop', brand: 'MSI', price: 28790000, oldPrice: 31990000, warranty: 24, minStock: 4, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'GPU-NV4070S',    name: 'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', category: 'VGA', brand: 'ASUS', price: 17990000, oldPrice: 19490000, warranty: 36, minStock: 5, image: 'assets/products/GPU-NV4070S.webp' },
  { sku: 'CPU-AMD7800X3D', name: 'AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz, 3D V-Cache)', category: 'CPU', brand: 'AMD', price: 10490000, oldPrice: 11500000, warranty: 36, minStock: 6, image: 'assets/products/CPU-AMD7800X3D.webp' },
  { sku: 'CPU-INT14700K',  name: 'Intel Core i7-14700K (20C/28T, 5.6GHz)', category: 'CPU', brand: 'Intel', price: 10890000, oldPrice: 11890000, warranty: 36, minStock: 5, image: 'assets/products/CPU-INT14700K.jpg' },
  { sku: 'MB-B650TOMA',    name: 'MSI MAG B650 TOMAHAWK WIFI DDR5', category: 'Mainboard', brand: 'MSI', price: 5490000, oldPrice: 5990000, warranty: 36, minStock: 9, image: 'assets/products/MB-B650TOMA.webp' },
  { sku: 'RAM-COR32D5',    name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz', category: 'RAM', brand: 'Corsair', price: 3290000, oldPrice: 3690000, warranty: 36, minStock: 8, image: 'assets/products/RAM-COR32D5.webp' },
  { sku: 'SSD-SAM990P1T',  name: 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', category: 'SSD', brand: 'Samsung', price: 2890000, oldPrice: 3390000, warranty: 60, minStock: 10, image: 'assets/products/SSD-SAM990P1T.webp' },
  { sku: 'MON-LG27GP850',  name: 'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz', category: 'Màn hình', brand: 'LG', price: 7990000, oldPrice: 9290000, warranty: 24, minStock: 8, image: 'assets/products/MON-LG27GP850.jpg' },
  { sku: 'PSU-RM850E',     name: 'Corsair RM850e 850W 80 Plus Gold ATX 3.0', category: 'Nguồn PSU', brand: 'Corsair', price: 3190000, oldPrice: 3590000, warranty: 84, minStock: 6, image: 'assets/products/PSU-RM850E.webp' },
  { sku: 'CPU-IN-14400F',  name: 'Intel Core i5-14400F (10 Nhân 16 Luồng, 4.7GHz)', category: 'CPU', brand: 'Intel', price: 4890000, oldPrice: 5490000, warranty: 36, minStock: 5, image: 'assets/products/CPU-INT14700K.jpg' },
  { sku: 'MB-MSI-B760MA',  name: 'MSI PRO B760M-A WIFI DDR5', category: 'Mainboard', brand: 'MSI', price: 3790000, oldPrice: 4190000, warranty: 36, minStock: 5, image: 'assets/products/MB-B650TOMA.webp' },
  { sku: 'MB-GB-Z790AE',   name: 'GIGABYTE Z790 AORUS ELITE AX DDR5', category: 'Mainboard', brand: 'GIGABYTE', price: 6990000, oldPrice: 7690000, warranty: 36, minStock: 3, image: 'assets/products/MB-B650TOMA.webp' },
  { sku: 'VGA-AS-4060',    name: 'ASUS Dual GeForce RTX 4060 OC 8GB GDDR6', category: 'VGA', brand: 'ASUS', price: 7890000, oldPrice: 8590000, warranty: 36, minStock: 5, image: 'assets/products/GPU-NV4070S.webp' },
  { sku: 'VGA-MSI-5080',   name: 'MSI GeForce RTX 5080 Gaming Trio 16GB GDDR7', category: 'VGA', brand: 'MSI', price: 32990000, oldPrice: 35490000, warranty: 36, minStock: 2, image: 'assets/products/GPU-NV4070S.webp' },
  { sku: 'RAM-KF-16D5',    name: 'Kingston FURY Beast 16GB (2x8GB) DDR5 5600MHz', category: 'RAM', brand: 'Kingston', price: 1690000, oldPrice: 1990000, warranty: 36, minStock: 8, image: 'assets/products/RAM-COR32D5.webp' },
  { sku: 'RAM-KF-64D5',    name: 'Kingston FURY Beast RGB 64GB (2x32GB) DDR5 6000MHz', category: 'RAM', brand: 'Kingston', price: 7490000, oldPrice: 8190000, warranty: 36, minStock: 3, image: 'assets/products/RAM-COR32D5.webp' },
  { sku: 'SSD-SS-500G',    name: 'SSD Samsung 980 500GB M.2 NVMe PCIe Gen3', category: 'SSD', brand: 'Samsung', price: 1290000, oldPrice: 1590000, warranty: 60, minStock: 8, image: 'assets/products/SSD-SAM990P1T.webp' },
  { sku: 'SSD-SS-2TB',     name: 'SSD Samsung 990 PRO 2TB M.2 NVMe PCIe Gen4', category: 'SSD', brand: 'Samsung', price: 4890000, oldPrice: 5490000, warranty: 60, minStock: 4, image: 'assets/products/SSD-SAM990P1T.webp' },
  { sku: 'PSU-CM-650W',    name: 'Nguồn Cooler Master MWE 650 Bronze V2 650W', category: 'Nguồn PSU', brand: 'Cooler Master', price: 1490000, oldPrice: 1750000, warranty: 60, minStock: 6, image: 'assets/products/PSU-RM850E.webp' },
  { sku: 'PSU-AS-1000W',   name: 'Nguồn ASUS ROG Strix 1000W Gold Aura Edition', category: 'Nguồn PSU', brand: 'ASUS', price: 5490000, oldPrice: 5990000, warranty: 120, minStock: 3, image: 'assets/products/PSU-RM850E.webp' },
  { sku: 'CASE-XM-AQM',    name: 'Vỏ Case Xigmatek Aqua M Black (Kính cường lực)', category: 'Vỏ Case', brand: 'Xigmatek', price: 1190000, oldPrice: 1390000, warranty: 12, minStock: 5, image: 'assets/products/PC-BLACK.jpg' },
  { sku: 'CASE-NZ-H6W',    name: 'Vỏ Case NZXT H6 Flow White Panoramic', category: 'Vỏ Case', brand: 'NZXT', price: 2890000, oldPrice: 3190000, warranty: 24, minStock: 4, image: 'assets/products/PC-WHITE.jpg' },
  { sku: 'COOL-TR-PA120',  name: 'Tản nhiệt khí Thermalright Peerless Assassin 120 SE', category: 'Tản nhiệt', brand: 'Thermalright', price: 890000, oldPrice: 1090000, warranty: 24, minStock: 6, image: 'assets/products/PC-BLACK.jpg' },
  { sku: 'COOL-DC-LS720',  name: 'Tản nhiệt nước AIO DeepCool LS720 360mm ARGB', category: 'Tản nhiệt', brand: 'DeepCool', price: 2990000, oldPrice: 3390000, warranty: 60, minStock: 4, image: 'assets/products/PC-WHITE.jpg' }
];

// Bảng TonKhoChiNhanh (MaCN, MaSKU, SoLuongTon)
const INVENTORY = {
  'TTY-PC-7800X3D': { HCM01: 9,  HCM02: 4,  HN01: 6,  HN02: 3, DN01: 2 },
  'TTY-PC-14400F':  { HCM01: 12, HCM02: 8,  HN01: 10, HN02: 6, DN01: 4 },
  'TTY-PC-W14400F': { HCM01: 7,  HCM02: 5,  HN01: 6,  HN02: 4, DN01: 2 },
  'TTY-PC-14700K':  { HCM01: 4,  HCM02: 3,  HN01: 5,  HN02: 2, DN01: 1 },
  'TTY-PC-9800X3D': { HCM01: 3,  HCM02: 1,  HN01: 2,  HN02: 1, DN01: 1 },
  'LAP-ROG16G':     { HCM01: 4,  HCM02: 2,  HN01: 3,  HN02: 1, DN01: 1 },
  'LAP-AC-ANV15':   { HCM01: 18, HCM02: 10, HN01: 12, HN02: 8, DN01: 5 },
  'LAP-LN-LOQ15':   { HCM01: 11, HCM02: 6,  HN01: 9,  HN02: 5, DN01: 3 },
  'LAP-AS-TUFA15':  { HCM01: 9,  HCM02: 5,  HN01: 8,  HN02: 4, DN01: 2 },
  'LAP-MS-KATANA15':{ HCM01: 6,  HCM02: 4,  HN01: 7,  HN02: 3, DN01: 2 },
  'GPU-NV4070S':    { HCM01: 12, HCM02: 7,  HN01: 9,  HN02: 3, DN01: 4 },
  'CPU-AMD7800X3D': { HCM01: 15, HCM02: 4,  HN01: 11, HN02: 8, DN01: 2 },
  'CPU-INT14700K':  { HCM01: 9,  HCM02: 6,  HN01: 7,  HN02: 5, DN01: 3 },
  'MB-B650TOMA':    { HCM01: 8,  HCM02: 5,  HN01: 4,  HN02: 6, DN01: 1 },
  'RAM-COR32D5':    { HCM01: 22, HCM02: 14, HN01: 18, HN02: 9, DN01: 6 },
  'SSD-SAM990P1T':  { HCM01: 26, HCM02: 11, HN01: 14, HN02: 7, DN01: 5 },
  'MON-LG27GP850':  { HCM01: 7,  HCM02: 3,  HN01: 6,  HN02: 2, DN01: 4 },
  'PSU-RM850E':     { HCM01: 14, HCM02: 9,  HN01: 10, HN02: 4, DN01: 5 },
  'CPU-IN-14400F':  { HCM01: 14, HCM02: 9,  HN01: 11, HN02: 7, DN01: 5 },
  'MB-MSI-B760MA':  { HCM01: 10, HCM02: 7,  HN01: 8,  HN02: 5, DN01: 4 },
  'MB-GB-Z790AE':   { HCM01: 6,  HCM02: 3,  HN01: 5,  HN02: 3, DN01: 2 },
  'VGA-AS-4060':    { HCM01: 16, HCM02: 10, HN01: 12, HN02: 8, DN01: 5 },
  'VGA-MSI-5080':   { HCM01: 4,  HCM02: 2,  HN01: 3,  HN02: 1, DN01: 1 },
  'RAM-KF-16D5':    { HCM01: 24, HCM02: 15, HN01: 19, HN02: 12, DN01: 8 },
  'RAM-KF-64D5':    { HCM01: 8,  HCM02: 4,  HN01: 6,  HN02: 3, DN01: 2 },
  'SSD-SS-500G':    { HCM01: 28, HCM02: 16, HN01: 20, HN02: 11, DN01: 9 },
  'SSD-SS-2TB':     { HCM01: 9,  HCM02: 5,  HN01: 7,  HN02: 4, DN01: 3 },
  'PSU-CM-650W':    { HCM01: 20, HCM02: 12, HN01: 15, HN02: 9, DN01: 6 },
  'PSU-AS-1000W':   { HCM01: 6,  HCM02: 3,  HN01: 5,  HN02: 2, DN01: 2 },
  'CASE-XM-AQM':    { HCM01: 18, HCM02: 11, HN01: 14, HN02: 8, DN01: 5 },
  'CASE-NZ-H6W':    { HCM01: 9,  HCM02: 5,  HN01: 7,  HN02: 4, DN01: 3 },
  'COOL-TR-PA120':  { HCM01: 21, HCM02: 12, HN01: 16, HN02: 10, DN01: 6 },
  'COOL-DC-LS720':  { HCM01: 10, HCM02: 6,  HN01: 8,  HN02: 4, DN01: 3 }
};

const PURCHASE_ORDERS = [
  { id: 'PN-2611-01', branch: 'HCM01', supplierId: 'NCC-FPT', staffId: 'NV-01', date: '20/11/2026 10:00', note: 'Nhập lô RTX 4070 SUPER', items: [{ sku: 'GPU-NV4070S', qty: 12, cost: 16200000 }] },
  { id: 'PN-2611-02', branch: 'HN01',  supplierId: 'NCC-TLC', staffId: 'NV-05', date: '22/11/2026 14:15', note: 'Nhập bổ sung Ryzen 7 7800X3D', items: [{ sku: 'CPU-AMD7800X3D', qty: 10, cost: 9500000 }] }
];

const ORDERS = [
  { id: 'DH-2611-084', branch: 'HCM01', customerId: 'KH-001', staffId: 'NV-02', orderType: 'Bán lẻ', paymentMethod: 'Chuyển khoản', date: '28/11/2026 09:42', status: 'Hoàn thành', items: [{ sku: 'GPU-NV4070S', qty: 1, price: 17990000 }, { sku: 'PSU-RM850E', qty: 1, price: 3190000 }] },
  { id: 'DH-2611-083', branch: 'HN01',  customerId: 'KH-002', staffId: 'NV-06', orderType: 'Build PC', paymentMethod: 'Chuyển khoản', date: '28/11/2026 09:15', status: 'Đang lắp ráp', items: [{ sku: 'CPU-AMD7800X3D', qty: 1, price: 10490000 }, { sku: 'MB-B650TOMA', qty: 1, price: 5490000 }, { sku: 'RAM-COR32D5', qty: 1, price: 3290000 }] },
  { id: 'DH-2611-082', branch: 'HCM02', customerId: 'KH-003', staffId: 'NV-04', orderType: 'Doanh nghiệp', paymentMethod: 'Chuyển khoản', date: '27/11/2026 17:30', status: 'Hoàn thành', items: [{ sku: 'LAP-ROG16G', qty: 2, price: 52990000 }] },
  { id: 'DH-2611-081', branch: 'HN02',  customerId: 'KH-004', staffId: 'NV-07', orderType: 'Bán lẻ', paymentMethod: 'Tiền mặt', date: '27/11/2026 15:10', status: 'Đang giao 2h', items: [{ sku: 'MON-LG27GP850', qty: 1, price: 7990000 }, { sku: 'SSD-SAM990P1T', qty: 2, price: 2890000 }] },
  { id: 'DH-2611-080', branch: 'DN01',  customerId: 'KH-005', staffId: 'NV-08', orderType: 'Bán lẻ', paymentMethod: 'Thẻ / Trả góp', date: '27/11/2026 11:05', status: 'Chờ xác nhận', items: [{ sku: 'CPU-INT14700K', qty: 1, price: 10890000 }] }
];

const SERIALS = [
  { serial: 'SN-NV4070S-8821', sku: 'GPU-NV4070S',    branch: 'HCM01', status: 'DaBan',    purchaseId: 'PN-2611-01', orderId: 'DH-2611-084', soldDate: '28/11/2026', warrantyEnd: '28/11/2029' },
  { serial: 'SN-RM850E-4102',  sku: 'PSU-RM850E',     branch: 'HCM01', status: 'DaBan',    purchaseId: 'PN-2611-01', orderId: 'DH-2611-084', soldDate: '28/11/2026', warrantyEnd: '28/11/2033' },
  { serial: 'SN-7800X3D-1190', sku: 'CPU-AMD7800X3D', branch: 'HN01',  status: 'DaBan',    purchaseId: 'PN-2611-02', orderId: 'DH-2611-083', soldDate: '28/11/2026', warrantyEnd: '28/11/2029' },
  { serial: 'SN-B650-9033',    sku: 'MB-B650TOMA',    branch: 'HN01',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-083', soldDate: '28/11/2026', warrantyEnd: '28/11/2029' },
  { serial: 'SN-DDR5-7741',    sku: 'RAM-COR32D5',    branch: 'HN01',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-083', soldDate: '28/11/2026', warrantyEnd: '28/11/2029' },
  { serial: 'SN-ROG16-0041',   sku: 'LAP-ROG16G',     branch: 'HCM02', status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-082', soldDate: '27/11/2026', warrantyEnd: '27/11/2028' },
  { serial: 'SN-ROG16-0042',   sku: 'LAP-ROG16G',     branch: 'HCM02', status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-082', soldDate: '27/11/2026', warrantyEnd: '27/11/2028' },
  { serial: 'SN-LG27-5529',    sku: 'MON-LG27GP850',  branch: 'HN02',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-081', soldDate: '27/11/2026', warrantyEnd: '27/11/2028' },
  { serial: 'SN-990P-2281',    sku: 'SSD-SAM990P1T',  branch: 'HN02',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-081', soldDate: '27/11/2026', warrantyEnd: '27/11/2031' },
  { serial: 'SN-990P-2282',    sku: 'SSD-SAM990P1T',  branch: 'HN02',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-081', soldDate: '27/11/2026', warrantyEnd: '27/11/2031' },
  { serial: 'SN-14700K-6712',  sku: 'CPU-INT14700K',  branch: 'DN01',  status: 'DaBan',    purchaseId: null,         orderId: 'DH-2611-080', soldDate: '27/11/2026', warrantyEnd: '27/11/2029' },
  { serial: 'SN-NV4070S-7120', sku: 'GPU-NV4070S',    branch: 'HCM01', status: 'BaoHanh',  purchaseId: null,         orderId: 'DH-2611-084', soldDate: '14/03/2026', warrantyEnd: '14/03/2029' },
  { serial: 'SN-B650-4418',    sku: 'MB-B650TOMA',    branch: 'HN01',  status: 'BaoHanh',  purchaseId: null,         orderId: 'DH-2611-083', soldDate: '02/08/2026', warrantyEnd: '02/08/2029' },
  { serial: 'SN-NV4070S-9001', sku: 'GPU-NV4070S',    branch: 'HCM01', status: 'TrongKho', purchaseId: 'PN-2611-01', orderId: null, soldDate: null, warrantyEnd: null },
  { serial: 'SN-NV4070S-9002', sku: 'GPU-NV4070S',    branch: 'HCM01', status: 'TrongKho', purchaseId: 'PN-2611-01', orderId: null, soldDate: null, warrantyEnd: null },
  { serial: 'SN-7800X3D-2001', sku: 'CPU-AMD7800X3D', branch: 'HN01',  status: 'TrongKho', purchaseId: 'PN-2611-02', orderId: null, soldDate: null, warrantyEnd: null },
  { serial: 'SN-DDR5-8001',    sku: 'RAM-COR32D5',    branch: 'HCM01', status: 'TrongKho', purchaseId: null,         orderId: null, soldDate: null, warrantyEnd: null }
];

const TRANSFERS = [
  { id: 'DC-1128-01', from: 'HCM01', to: 'HN02', sku: 'GPU-NV4070S', qty: 3, time: 'Hôm nay, 08:30', status: 'Đang vận chuyển' },
  { id: 'DC-1127-04', from: 'HCM01', to: 'DN01', sku: 'MB-B650TOMA', qty: 2, time: '27/11/2026', status: 'Đã nhập kho' }
];

const WARRANTIES = [
  { id: 'RMA-2611-12', serial: 'SN-NV4070S-7120', branch: 'HCM01', customerId: 'KH-006', issue: 'Quạt kêu rè ở tải >75%', receivedDate: '25/11/2026', status: 'Gửi hãng' },
  { id: 'RMA-2611-11', serial: 'SN-B650-4418',    branch: 'HN01',  customerId: 'KH-007', issue: 'Không nhận khe RAM B2', receivedDate: '24/11/2026', status: 'Đang kiểm tra' }
];

const REVENUE_SERIES = {
  ALL:   [1120, 1340, 1280, 1590, 1480, 1890, 2140],
  HCM01: [340, 410, 390, 480, 450, 560, 640],
  HCM02: [220, 270, 250, 310, 290, 380, 430],
  HN01:  [260, 310, 295, 360, 340, 440, 495],
  HN02:  [190, 220, 215, 280, 260, 330, 370],
  DN01:  [110, 130, 130, 160, 140, 180, 205]
};
const DAYS_LABELS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const SEED_ORDER_IDS = new Set(['DH-2611-084', 'DH-2611-083', 'DH-2611-082', 'DH-2611-081', 'DH-2611-080']);

function getLiveRevenueSeries(branchId) {
  const base = [...(REVENUE_SERIES[branchId] || REVENUE_SERIES.ALL)];
  const scoped = branchId === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === branchId);
  let deltaVnd = 0;
  scoped.forEach(o => {
    const isSeed = SEED_ORDER_IDS.has(o.id);
    if (!isSeed && o.status !== 'Đã hủy') deltaVnd += orderTotal(o);
    if (isSeed && o.status === 'Đã hủy') deltaVnd -= orderTotal(o);
  });
  base[6] = Math.max(0, base[6] + Math.round(deltaVnd / 1000000));
  return { series: base, totalTr: base.reduce((a, b) => a + b, 0), deltaVnd };
}

const CATEGORY_REVENUE = [
  { label: 'PC Gaming & Build PC', amount: 1320000000, pct: 46, color: 'var(--brand-crimson)' },
  { label: 'Laptop Gaming & Văn phòng', amount: 795000000, pct: 28, color: 'var(--brand-navy)' },
  { label: 'VGA & Linh kiện rời', amount: 485500000, pct: 17, color: 'var(--tertiary)' },
  { label: 'Màn hình & Gaming Gear', amount: 240000000, pct: 9, color: 'var(--success)' }
];

const STAFF_TOKEN_KEY = 'techcore_staff_token';

const ROLE_LABELS = {
  admin: 'Quản trị viên',
  nhan_vien: 'Nhân viên bán hàng',
  ky_thuat_vien: 'Kỹ thuật viên'
};

const ROLE_DEFAULT_TAB = {
  admin: 'overview',
  nhan_vien: 'orders',
  ky_thuat_vien: 'inventory'
};

const REGION_LABELS = {
  ALL: 'Toàn quốc (Bắc – Trung – Nam)',
  BAC: 'Miền Bắc',
  TRUNG: 'Miền Trung',
  NAM: 'Miền Nam'
};

function normalizeRole(role) {
  const r = String(role || '').trim().toLowerCase();
  if (r === 'admin') return 'admin';
  if (r === 'tech' || r === 'ky_thuat_vien' || r === 'kythuat') return 'ky_thuat_vien';
  return 'nhan_vien';
}

const RBAC_PERMS = [
  { id: 'overview', tab: 'overview', title: 'Xem báo cáo doanh thu & thống kê', desc: 'Truy cập KPI doanh thu toàn hệ thống, biểu đồ và chỉ số tài chính', admin: true, nhan_vien: false, ky_thuat_vien: false },
  { id: 'inventory', tab: 'inventory', title: 'Sản phẩm, Tồn kho & Thông số kỹ thuật', desc: 'Tra cứu sản phẩm/tồn kho; KTV sửa thông số MongoDB, ảnh/tài liệu MinIO & Serial', admin: true, nhan_vien: true, ky_thuat_vien: true },
  { id: 'orders', tab: 'orders', title: 'Tạo & Cập nhật Đơn hàng (Theo chi nhánh)', desc: 'Duyệt đơn online và lập hóa đơn POS trong phạm vi chi nhánh/khu vực', admin: true, nhan_vien: true, ky_thuat_vien: false },
  { id: 'pc-templates', tab: 'pc-templates', title: 'Cấu hình PC mẫu & Tài liệu Build PC', desc: 'Cập nhật thông số cấu hình kỹ thuật và hình ảnh PC mẫu (chỉ Admin sửa giá/xóa)', admin: true, nhan_vien: false, ky_thuat_vien: true },
  { id: 'partners', tab: 'partners', title: 'Quản lý Khách hàng (Theo khu vực)', desc: 'Tra cứu & cập nhật khách hàng thuộc khu vực; chỉ Admin quản lý NCC & nhập kho', admin: true, nhan_vien: true, ky_thuat_vien: false },
  { id: 'branches', tab: 'branches', title: 'Quản lý Chi nhánh & Nhân sự', desc: 'Theo dõi hiệu suất 5 Showroom và quản lý hồ sơ nhân sự', admin: true, nhan_vien: false, ky_thuat_vien: false },
  { id: 'warranty', tab: 'warranty', title: 'Bảo hành, Serial & Tài liệu RMA (MinIO)', desc: 'Tra cứu Serial, cập nhật trạng thái bảo hành và tải phiếu BH lên MinIO', admin: true, nhan_vien: false, ky_thuat_vien: true },
  { id: 'unified', tab: 'unified', title: 'Tra cứu Hợp nhất (PG + Mongo + MinIO)', desc: 'Tìm kiếm toàn văn phi cấu trúc, tags & SHA-256 ảnh gộp với dữ liệu 3NF', admin: true, nhan_vien: true, ky_thuat_vien: true },
  { id: 'rbac', tab: 'rbac', title: 'Quản lý Tài khoản & Phân quyền (RBAC)', desc: 'Tạo tài khoản nhân sự, gán vai trò/khu vực và chỉnh sửa ma trận quyền', admin: true, nhan_vien: false, ky_thuat_vien: false },
  { id: 'cluster', tab: 'cluster', title: 'Giám sát Hệ thống & Demo CSDL', desc: 'Theo dõi trạng thái node phân tán, sharding/replication và test chịu lỗi', admin: true, nhan_vien: false, ky_thuat_vien: false }
];

const state = {
  tab: 'overview',
  branch: 'ALL',
  activeRole: 'nhan_vien',
  currentUser: null,
  staffAccounts: [],
  searchProduct: '',
  categoryFilter: 'ALL',
  stockStatusFilter: 'ALL',
  orderStatusFilter: 'ALL',
  searchOrder: '',
  partnerSubTab: 'customers',
  searchPartner: '',
  searchWarranty: '',
  unifiedQuery: '',
  unifiedEntityType: 'ALL',
  unifiedResults: null,
  unifiedLoading: false,
  backendOnline: false,
  clusterStatus: null,
  clusterDemoResult: null,
  clusterDemoBranchId: 3,
  clusterRoutines: null,
  clusterRoutineResult: null,
  editingTplSku: null,
  tplDraft: {
    name: 'PC TechToYou White Ryzen 7 7800X3D / RTX 5070',
    segment: 'PC Gaming',
    cpu: 'R7 7800X3D',
    vga: 'RTX 5070',
    ram: '32GB DDR5',
    ssd: '1TB Gen4',
    oldPrice: 53990000,
    price: 48680000,
    image: 'assets/products/PC-WHITE.jpg',
    images: ['assets/products/PC-WHITE.jpg'],
    branch: 'HCM01',
    buildQty: 1,
    bom: [
      { sku: 'CPU-AMD7800X3D', qty: 1 },
      { sku: 'GPU-NV4070S', qty: 1 },
      { sku: 'RAM-COR32D5', qty: 1 },
      { sku: 'SSD-SAM990P1T', qty: 1 }
    ]
  }
};

// --- Helpers ---
const fmtVND = (n) => new Intl.NumberFormat('vi-VN').format(Math.round(n || 0)) + '₫';
const fmtTrieu = (m) => new Intl.NumberFormat('vi-VN').format(m) + ' Tr';
const branchCode = (id) => BRANCHES.find(b => b.id === id)?.code || id;
const branchName = (id) => id === 'ALL' ? 'Toàn chuỗi (5 CN)' : `${branchCode(id)} · ${BRANCHES.find(b => b.id === id)?.name || ''}`;
const findProduct = (sku) => PRODUCTS.find(p => p.sku === sku);
const findCustomer = (id) => CUSTOMERS.find(c => c.id === id);
const findSupplier = (id) => SUPPLIERS.find(s => s.id === id);
const findStaff = (id) => STAFF.find(s => s.id === id);

function getStock(sku, branchId) {
  const row = INVENTORY[sku] || {};
  return branchId === 'ALL' ? Object.values(row).reduce((a, b) => a + b, 0) : (row[branchId] || 0);
}

function getMinThreshold(p, branchId) {
  return branchId === 'ALL' ? (p.minStock || 4) * 3 : (p.minStock || 4);
}

function getStockBadge(qty, min) {
  if (qty === 0) return { label: 'Hết hàng', cls: 'badge-crimson' };
  if (qty <= min) return { label: 'Sắp hết', cls: 'badge-warning' };
  return { label: 'Còn hàng', cls: 'badge-success' };
}

function getOrderBadge(status) {
  if (status === 'Hoàn thành') return 'badge-success';
  if (status === 'Đang lắp ráp' || status === 'Đang giao 2h') return 'badge-info';
  if (status === 'Chờ thanh toán' || status === 'Chờ xác nhận') return 'badge-warning';
  return 'badge-crimson';
}

function orderTotal(order) {
  return order.items.reduce((s, it) => s + it.price * it.qty, 0);
}

function lookupSerialInfo(serialCode) {
  const s = SERIALS.find(x => x.serial.toUpperCase() === serialCode.trim().toUpperCase());
  if (!s) return null;
  const prod = findProduct(s.sku);
  const order = s.orderId ? ORDERS.find(o => o.id === s.orderId) : null;
  const cust = order ? findCustomer(order.customerId) : null;
  return { ...s, product: prod, order, customer: cust };
}

function showToast(msg, type = 'success') {
  const el = document.getElementById('toast');
  const txt = document.getElementById('toast-msg');
  if (!el) return;
  const icon = el.querySelector('.material-symbols-outlined');
  if (icon) {
    if (type === 'error') { icon.textContent = 'error'; icon.style.color = '#FCA5A5'; }
    else if (type === 'warning') { icon.textContent = 'warning'; icon.style.color = '#FCD34D'; }
    else { icon.textContent = 'check_circle'; icon.style.color = '#86EFAC'; }
  }
  if (txt) txt.textContent = msg;
  else el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 3200);
}

function openModal(title, html) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal-root').classList.remove('hidden');
}

function closeModal() {
  document.getElementById('modal-root').classList.add('hidden');
}

function getStaffToken() {
  try { return localStorage.getItem(STAFF_TOKEN_KEY) || ''; } catch (_) { return ''; }
}

function setStaffToken(token) {
  try {
    if (token) localStorage.setItem(STAFF_TOKEN_KEY, token);
    else localStorage.removeItem(STAFF_TOKEN_KEY);
  } catch (_) {}
}

function showAuthGate(errorMsg = '') {
  const gate = document.getElementById('auth-gate');
  const appEl = document.getElementById('app');
  const errEl = document.getElementById('auth-gate-error');
  if (gate) gate.classList.remove('hidden');
  if (appEl) appEl.classList.add('hidden');
  if (errEl) {
    if (errorMsg) {
      errEl.textContent = errorMsg;
      errEl.classList.remove('hidden');
    } else {
      errEl.textContent = '';
      errEl.classList.add('hidden');
    }
  }
}

function showAppShell() {
  const gate = document.getElementById('auth-gate');
  const appEl = document.getElementById('app');
  if (gate) gate.classList.add('hidden');
  if (appEl) appEl.classList.remove('hidden');
}

async function apiFetch(url, options = {}) {
  const tok = getStaffToken();
  const headers = { ...(options.headers || {}) };
  if (tok) headers.Authorization = `Bearer ${tok}`;
  const res = await fetch(url, { ...options, headers });
  if (res.status === 401) {
    setStaffToken('');
    state.currentUser = null;
    showAuthGate('Phiên đăng nhập đã hết hạn hoặc chưa đăng nhập.');
    showToast('Vui lòng đăng nhập lại để tiếp tục.', 'warning');
  } else if (res.status === 403) {
    const errData = await res.clone().json().catch(() => ({}));
    showToast(errData.detail || 'Tài khoản của bạn không có quyền thực hiện thao tác này.', 'error');
  }
  return res;
}

function isTabAllowed(tab, role) {
  const r = normalizeRole(role);
  if (r === 'admin') return true;
  const perm = RBAC_PERMS.find(p => p.tab === tab);
  return perm ? !!perm[r] : false;
}

function canPerform(action, role = state.activeRole) {
  const r = normalizeRole(role);
  if (r === 'admin') return true;
  if (action === 'create-pos' || action === 'manage-orders') return r === 'nhan_vien' && isTabAllowed('orders', r);
  if (action === 'cancel-order') return r === 'nhan_vien' && isTabAllowed('orders', r);
  if (action === 'manage-customers') return r === 'nhan_vien' && isTabAllowed('partners', r);
  if (action === 'upload-build-photos') return false;
  if (action === 'manage-pc-templates') return r === 'ky_thuat_vien' && isTabAllowed('pc-templates', r);
  if (action === 'edit-tech-specs' || action === 'upload-tech-media') return r === 'ky_thuat_vien' && isTabAllowed('inventory', r);
  if (action === 'manage-warranty' || action === 'manage-serials') return r === 'ky_thuat_vien' && isTabAllowed('warranty', r);
  return false;
}

function getRequestedTabFromUrl() {
  try {
    const u = new URL(window.location.href);
    const qTab = u.searchParams.get('tab');
    const hashTab = (window.location.hash || '').replace(/^#/, '').trim();
    const candidate = (qTab || hashTab || '').trim();
    if (candidate && RBAC_PERMS.some(p => p.tab === candidate)) return candidate;
  } catch (_) {}
  return null;
}

function enforceRouteGuard(requestedTab, { notify = true } = {}) {
  const role = normalizeRole(state.activeRole);
  const fallback = ROLE_DEFAULT_TAB[role] || 'inventory';
  let target = requestedTab || state.tab || fallback;
  if (!isTabAllowed(target, role)) {
    target = isTabAllowed(fallback, role) ? fallback : (RBAC_PERMS.find(p => isTabAllowed(p.tab, role))?.tab || 'inventory');
    if (notify) {
      showToast('Tài khoản của bạn không có quyền truy cập mục này.', 'warning');
    }
  }
  state.tab = target;
  try {
    const desiredHash = `#${target}`;
    if (window.location.hash !== desiredHash) {
      window.history.replaceState(null, '', `${window.location.pathname}${desiredHash}`);
    }
  } catch (_) {}
}

function getAllowedBranchesForUser() {
  if (!state.currentUser || state.activeRole !== 'nhan_vien') {
    return BRANCHES.map(b => b.id);
  }
  const list = state.currentUser.allowedBranches;
  return Array.isArray(list) && list.length ? list : [state.currentUser.branch || 'HN01'];
}

function getProductRefs(sku) {
  const refs = [];
  if (ORDERS.some(o => o.items.some(i => i.sku === sku))) refs.push('Đơn hàng');
  if (TRANSFERS.some(t => t.sku === sku)) refs.push('Điều chuyển kho');
  if (PURCHASE_ORDERS.some(po => po.items.some(i => i.sku === sku))) refs.push('Phiếu nhập NCC');
  if (SERIALS.some(s => s.sku === sku && (s.status !== 'TrongKho' || WARRANTIES.some(w => w.serial === s.serial)))) refs.push('Serial / Bảo hành');
  return refs;
}

function getCustomerRefs(cid) {
  const refs = [];
  if (ORDERS.some(o => o.customerId === cid)) refs.push('Đơn hàng');
  if (WARRANTIES.some(w => w.customerId === cid)) refs.push('Bảo hành RMA');
  return refs;
}

function getSupplierRefs(sid) {
  return PURCHASE_ORDERS.some(po => po.supplierId === sid) ? ['Phiếu nhập kho'] : [];
}

function applySidebarPermissions() {
  const role = normalizeRole(state.activeRole);
  const u = state.currentUser;
  const tag = document.getElementById('sidebar-role-tag');
  if (tag) {
    tag.textContent = role === 'admin' ? 'ADMIN & CSDL' : (ROLE_LABELS[role] || 'ERP').toUpperCase();
  }
  document.querySelectorAll('.nav-btn').forEach(btn => {
    const allowed = isTabAllowed(btn.dataset.tab, role);
    btn.classList.toggle('hidden', !allowed);
    btn.classList.remove('locked');
  });

  const dbPill = document.getElementById('db-status-pill');
  if (dbPill) dbPill.classList.toggle('hidden', role !== 'admin');

  const av = document.getElementById('user-avatar-initials');
  const uName = document.getElementById('topbar-user-name');
  const uMeta = document.getElementById('topbar-user-meta');
  if (uName && uMeta) {
    const displayName = (u && u.name) || ROLE_LABELS[role];
    const regText = role === 'nhan_vien' && u?.region ? ` · ${REGION_LABELS[u.region] || u.region}` : '';
    uName.textContent = displayName;
    uMeta.textContent = `${(u && u.email) || ''} · ${ROLE_LABELS[role]}${regText}`;
    if (av) {
      const parts = displayName.trim().split(/\s+/);
      av.textContent = parts.length >= 2 ? (parts[0][0] + parts[parts.length - 1][0]).toUpperCase() : displayName.slice(0, 2).toUpperCase();
    }
  }

  const branchSel = document.getElementById('branch-select');
  if (branchSel) {
    const allowedBrs = getAllowedBranchesForUser();
    if (role === 'nhan_vien') {
      branchSel.innerHTML = BRANCHES
        .filter(b => allowedBrs.includes(b.id))
        .map(b => `<option value="${b.id}">${b.code} · ${b.name} (${REGION_LABELS[b.region] || b.region})</option>`)
        .join('');
      if (!allowedBrs.includes(state.branch)) {
        state.branch = (u && allowedBrs.includes(u.branch)) ? u.branch : (allowedBrs[0] || 'HN01');
      }
      branchSel.value = state.branch;
    } else {
      branchSel.innerHTML = `<option value="ALL">Tất cả chi nhánh (${BRANCHES.length} CN)</option>` +
        BRANCHES.map(b => `<option value="${b.id}">${b.code} · ${b.name}</option>`).join('');
      branchSel.value = state.branch || 'ALL';
    }
  }

  const setHidden = (id, hide) => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle('hidden', hide);
  };
  setHidden('open-transfer-btn', !canPerform('transfer-stock'));
  setHidden('open-pos-btn', !canPerform('create-pos'));
  setHidden('mobile-pos-btn', !canPerform('create-pos'));
  setHidden('open-add-sku-btn', !canPerform('manage-inventory'));
}

function advanceOrderStatus(oid, nextStatus) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return;
  o.items.forEach(it => {
    const prod = findProduct(it.sku);
    const warrantyEnd = `29/11/${2026 + Math.floor((prod?.warranty || 36) / 12)}`;
    const already = SERIALS.filter(s => s.orderId === o.id && s.sku === it.sku && s.status !== 'TrongKho').length;
    let assigned = already;
    for (const s of SERIALS) {
      if (s.sku === it.sku && s.branch === o.branch && s.status === 'TrongKho' && assigned < it.qty) {
        s.status = 'DaBan'; s.orderId = o.id; s.soldDate = '29/11/2026'; s.warrantyEnd = warrantyEnd; assigned++;
      }
    }
    while (assigned < it.qty) {
      SERIALS.unshift({ serial: 'SN-' + it.sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000), sku: it.sku, branch: o.branch, status: 'DaBan', purchaseId: null, orderId: o.id, soldDate: '29/11/2026', warrantyEnd });
      assigned++;
    }
  });
  o.status = nextStatus;
  if (!o.staffId) o.staffId = 'NV-02';
  pushToBridge();
}

function cancelOrder(oid) {
  if (!canPerform('cancel-order')) {
    showToast('Vai trò hiện tại không có quyền hủy đơn hàng!', 'error');
    return;
  }
  const o = ORDERS.find(x => x.id === oid);
  if (!o || o.status === 'Đã hủy' || o.status === 'Hoàn thành') return;
  o.items.forEach(it => {
    if (!INVENTORY[it.sku]) INVENTORY[it.sku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
    INVENTORY[it.sku][o.branch] = (INVENTORY[it.sku][o.branch] || 0) + it.qty;
    SERIALS.forEach(s => {
      if (s.orderId === o.id && s.sku === it.sku && s.status === 'DaBan') {
        s.status = 'TrongKho';
        s.orderId = null;
        s.soldDate = null;
        s.warrantyEnd = null;
      }
    });
  });
  o.status = 'Đã hủy';
  pushToBridge();
}

function compressImageFiles(fileList, maxCount = 6) {
  const files = Array.from(fileList || []).filter(f => f && f.type && f.type.startsWith('image/')).slice(0, maxCount);
  return Promise.all(files.map(file => new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const rawUrl = reader.result;
      const img = new Image();
      img.onload = () => {
        try {
          const maxDim = 720;
          let w = img.width || maxDim;
          let h = img.height || maxDim;
          if (w > maxDim || h > maxDim) {
            if (w >= h) { h = Math.round((h * maxDim) / w); w = maxDim; }
            else { w = Math.round((w * maxDim) / h); h = maxDim; }
          }
          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0, w, h);
          resolve(canvas.toDataURL('image/jpeg', 0.82));
        } catch (_) {
          resolve(rawUrl);
        }
      };
      img.onerror = () => resolve(rawUrl);
      img.src = rawUrl;
    };
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(file);
  }))).then(arr => arr.filter(Boolean));
}

async function uploadMediaToMinio(fileList, meta = {}) {
  const files = Array.from(fileList || []).filter(f => f && f.type && f.type.startsWith('image/')).slice(0, 6);
  const dataUrls = await compressImageFiles(files, 6);
  if (!dataUrls.length) return { urls: [], items: [], dedupCount: 0 };

  if (!state.backendOnline || !window.location || !window.location.protocol.startsWith('http')) {
    return { urls: dataUrls, items: [], dedupCount: 0 };
  }

  const urls = [];
  const items = [];
  let dedupCount = 0;
  for (let i = 0; i < dataUrls.length; i++) {
    const dataUrl = dataUrls[i];
    const fname = (files[i] && files[i].name) || `upload-${Date.now()}-${i}.jpg`;
    try {
      const res = await apiFetch('/api/media/upload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataUrl,
          filename: fname,
          entityType: meta.entityType || 'general',
          entityId: meta.entityId || 'UNASSIGNED',
          branch: meta.branch || 'HCM01',
          tags: Array.isArray(meta.tags) ? meta.tags : [],
          caption: meta.caption || fname
        })
      });
      if (res.ok) {
        const d = await res.json();
        urls.push(d.url);
        items.push(d);
        if (d.deduplicated) dedupCount++;
      } else {
        urls.push(dataUrl);
      }
    } catch (_) {
      urls.push(dataUrl);
    }
  }
  state.unifiedResults = null;
  return { urls, items, dedupCount };
}

async function runUnifiedSearch() {
  if (!window.location || !window.location.protocol.startsWith('http')) return;
  state.unifiedLoading = true;
  if (state.tab === 'unified') render();
  try {
    const params = new URLSearchParams({
      q: state.unifiedQuery || '',
      branch: state.branch || 'ALL',
      entity_type: state.unifiedEntityType || 'ALL'
    });
    const res = await apiFetch('/api/unified/search?' + params.toString(), { cache: 'no-store' });
    if (res.ok) {
      state.unifiedResults = await res.json();
    }
  } catch (_) {}
  state.unifiedLoading = false;
  if (state.tab === 'unified') render();
}

function replaceArray(target, next) {
  target.splice(0, target.length, ...next);
}

const DEFAULT_PRODUCTS_SNAPSHOT = PRODUCTS.map(p => ({ ...p }));
const BRIDGE_KEY = 'techcore_web_bridge_v1';
let _erpSyncChain = Promise.resolve();

function updateDbStatusPill() {
  const txt = document.getElementById('db-status-text');
  const dot = document.getElementById('db-status-dot');
  const pill = document.getElementById('db-status-pill');
  if (!txt || !dot) return;
  if (state.backendOnline && state.clusterStatus) {
    const on = state.clusterStatus.onlineNodes || 0;
    const tot = state.clusterStatus.totalNodes || 6;
    txt.textContent = `PostgreSQL 16 Phân tán · ${on}/${tot} Nodes`;
    dot.style.background = on === tot ? '#22C55E' : '#F59E0B';
    if (pill) pill.title = `Kết nối trực tiếp tới cụm PostgreSQL 16 (${on}/${tot} node đang hoạt động). Bấm để xem chi tiết phân mảnh & replication.`;
  } else {
    txt.textContent = 'CSDL Trình duyệt (3NF)';
    dot.style.background = '#94A3B8';
    if (pill) pill.title = 'Chế độ trình duyệt (LocalStorage fallback)';
  }
}

function syncAdminToBackend(br) {
  if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
    return Promise.resolve();
  }
  _erpSyncChain = _erpSyncChain.then(() =>
    apiFetch('/api/bridge/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(br)
    }).then(r => {
      if (r.ok) {
        state.backendOnline = true;
        return r.json();
      }
      return null;
    }).catch(() => null)
  );
  window.__techcorePendingSync = _erpSyncChain;
  return _erpSyncChain;
}

function pushToBridge(customProduct, deletedSku, options = {}) {
  try {
    const raw = localStorage.getItem(BRIDGE_KEY);
    const br = raw ? JSON.parse(raw) : {};
    br.inventory = structuredClone(INVENTORY);
    br.customers = CUSTOMERS.map(c => ({ ...c }));
    br.suppliers = SUPPLIERS.map(s => ({ ...s }));
    br.branches = BRANCHES.map(b => ({ ...b }));
    br.staff = STAFF.map(s => ({ ...s }));
    br.orders = ORDERS.map(o => ({ ...o, items: o.items.map(i => ({ ...i })), buildPhotos: Array.isArray(o.buildPhotos) ? [...o.buildPhotos] : [] }));
    br.transfers = TRANSFERS.map(t => ({ ...t }));
    br.purchaseOrders = PURCHASE_ORDERS.map(p => ({ ...p, items: p.items.map(i => ({ ...i })) }));
    br.serials = SERIALS.map(s => ({ ...s }));
    br.warranties = WARRANTIES.map(w => ({ ...w }));
    br.customProducts = Array.isArray(br.customProducts) ? br.customProducts : [];
    br.deletedSkus = Array.isArray(br.deletedSkus) ? br.deletedSkus : [];
    br.productMedia = br.productMedia && typeof br.productMedia === 'object' ? br.productMedia : {};
    br.productEdits = br.productEdits && typeof br.productEdits === 'object' ? br.productEdits : {};
    br.orderBuildPhotos = br.orderBuildPhotos && typeof br.orderBuildPhotos === 'object' ? br.orderBuildPhotos : {};
    br.rbacPerms = RBAC_PERMS.map(p => ({ id: p.id, sales: !!p.nhan_vien, tech: !!p.ky_thuat_vien }));
    br.staffRoles = STAFF.reduce((acc, s) => { acc[s.id] = normalizeRole(s.rbacRole); return acc; }, {});
    br.activeRole = state.activeRole;

    PRODUCTS.forEach(p => {
      if (Array.isArray(p.gallery) && p.gallery.length) {
        br.productMedia[p.sku] = { image: p.image, gallery: p.gallery };
      }
      br.productEdits[p.sku] = {
        name: p.name, category: p.category, brand: p.brand, price: p.price,
        oldPrice: p.oldPrice || null, warranty: p.warranty, minStock: p.minStock || 4,
        segment: p.segment || p.category, chipSpecs: Array.isArray(p.chipSpecs) ? [...p.chipSpecs] : undefined,
        bom: Array.isArray(p.bom) ? p.bom : undefined,
        assemblyBranch: p.assemblyBranch || undefined
      };
      const ci = br.customProducts.findIndex(cp => cp.sku === p.sku);
      if (ci !== -1) br.customProducts[ci] = { ...br.customProducts[ci], ...p };
    });

    if (Array.isArray(br.webOrders)) {
      br.webOrders.forEach(wo => {
        const match = ORDERS.find(o => o.id === wo.id);
        if (match) {
          wo.status = match.status;
          if (Array.isArray(match.buildPhotos)) wo.buildPhotos = [...match.buildPhotos];
        }
      });
    }

    ORDERS.forEach(o => {
      if (Array.isArray(o.buildPhotos) && o.buildPhotos.length) {
        br.orderBuildPhotos[o.id] = [...o.buildPhotos];
      } else if (br.orderBuildPhotos[o.id]) {
        delete br.orderBuildPhotos[o.id];
      }
    });

    if (customProduct) {
      br.deletedSkus = br.deletedSkus.filter(s => s !== customProduct.sku);
      const idx = br.customProducts.findIndex(p => p.sku === customProduct.sku);
      if (idx === -1) br.customProducts.unshift(customProduct);
      else br.customProducts[idx] = customProduct;
    }
    if (deletedSku) {
      delete br.inventory[deletedSku];
      delete br.productMedia[deletedSku];
      delete br.productEdits[deletedSku];
      br.customProducts = br.customProducts.filter(p => p.sku !== deletedSku);
      if (!br.deletedSkus.includes(deletedSku)) br.deletedSkus.push(deletedSku);
    }
    localStorage.setItem(BRIDGE_KEY, JSON.stringify(br));
    if (!options.skipRemote) {
      syncAdminToBackend(br);
    }
  } catch (_) {}
}

function applyBridgeObject(br, { preserveActiveRole = false } = {}) {
  if (!br || typeof br !== 'object') return;
  const deletedSet = new Set(Array.isArray(br.deletedSkus) ? br.deletedSkus : []);
  if (deletedSet.size > 0) {
    for (let i = PRODUCTS.length - 1; i >= 0; i--) {
      if (deletedSet.has(PRODUCTS[i].sku)) {
        delete INVENTORY[PRODUCTS[i].sku];
        PRODUCTS.splice(i, 1);
      }
    }
  }
  if (br.inventory) {
    Object.keys(br.inventory).forEach(sku => {
      if (!deletedSet.has(sku)) {
        INVENTORY[sku] = { ...(INVENTORY[sku] || {}), ...br.inventory[sku] };
      }
    });
  }
  if (Array.isArray(br.customProducts)) {
    br.customProducts.forEach(p => {
      if (!deletedSet.has(p.sku)) {
        const exIdx = PRODUCTS.findIndex(x => x.sku === p.sku);
        if (exIdx === -1) PRODUCTS.unshift(p);
        else PRODUCTS[exIdx] = { ...PRODUCTS[exIdx], ...p };
      }
    });
  }
  if (br.productEdits && typeof br.productEdits === 'object') {
    PRODUCTS.forEach(p => {
      const ed = br.productEdits[p.sku];
      if (ed) Object.assign(p, ed);
    });
  }
  if (br.productMedia && typeof br.productMedia === 'object') {
    PRODUCTS.forEach(p => {
      const m = br.productMedia[p.sku];
      if (m) {
        if (m.image) p.image = m.image;
        if (Array.isArray(m.gallery) && m.gallery.length) p.gallery = m.gallery;
      }
    });
  }
  if (Array.isArray(br.customers)) replaceArray(CUSTOMERS, br.customers);
  if (Array.isArray(br.suppliers)) replaceArray(SUPPLIERS, br.suppliers);
  if (Array.isArray(br.branches)) replaceArray(BRANCHES, br.branches);
  if (Array.isArray(br.staff)) replaceArray(STAFF, br.staff);
  if (Array.isArray(br.orders)) replaceArray(ORDERS, br.orders);
  if (Array.isArray(br.transfers)) replaceArray(TRANSFERS, br.transfers);
  if (Array.isArray(br.purchaseOrders)) replaceArray(PURCHASE_ORDERS, br.purchaseOrders);
  if (Array.isArray(br.serials)) replaceArray(SERIALS, br.serials);
  if (Array.isArray(br.warranties)) replaceArray(WARRANTIES, br.warranties);

  if (Array.isArray(br.webOrders)) {
    br.webOrders.forEach(wo => {
      const ex = ORDERS.find(x => x.id === wo.id);
      if (!ex) {
        ORDERS.unshift({
          id: wo.id, branch: wo.branch, customerId: wo.customerId, staffId: null,
          channel: 'Website', orderType: 'Website', paymentMethod: wo.paymentMethod || 'COD',
          address: wo.address, date: wo.date, status: wo.status,
          buildPhotos: Array.isArray(wo.buildPhotos) ? wo.buildPhotos : [],
          items: wo.items.map(i => ({ sku: i.sku, qty: i.qty, price: i.price }))
        });
      } else {
        if (!Array.isArray(ex.buildPhotos) && Array.isArray(wo.buildPhotos)) ex.buildPhotos = wo.buildPhotos;
      }
    });
  }
  if (br.orderBuildPhotos && typeof br.orderBuildPhotos === 'object') {
    ORDERS.forEach(o => {
      if (Array.isArray(br.orderBuildPhotos[o.id]) && br.orderBuildPhotos[o.id].length) {
        o.buildPhotos = br.orderBuildPhotos[o.id];
      }
    });
  }
  if (Array.isArray(br.rbacPerms)) {
    br.rbacPerms.forEach(saved => {
      const perm = RBAC_PERMS.find(p => p.id === saved.id);
      if (perm) { perm.nhan_vien = !!saved.sales; perm.ky_thuat_vien = !!saved.tech; }
    });
  }
  if (br.staffRoles) {
    STAFF.forEach(s => { if (br.staffRoles[s.id]) s.rbacRole = normalizeRole(br.staffRoles[s.id]); });
  }
  if (!preserveActiveRole && br.activeRole && ROLE_LABELS[normalizeRole(br.activeRole)]) {
    state.activeRole = normalizeRole(br.activeRole);
  }
}

function syncFromStorefront() {
  try {
    const raw = localStorage.getItem(BRIDGE_KEY);
    if (!raw) return;
    applyBridgeObject(JSON.parse(raw), { preserveActiveRole: true });
  } catch (_) {}
}

async function refreshClusterStatus() {
  if (!window.location || !window.location.protocol.startsWith('http')) return null;
  if (state.activeRole !== 'admin') return null;
  try {
    const [res, rtRes] = await Promise.all([
      apiFetch('/api/cluster/status', { cache: 'no-store' }),
      apiFetch('/api/cluster/routines', { cache: 'no-store' }).catch(() => null)
    ]);
    if (!res.ok) return null;
    state.clusterStatus = await res.json();
    if (rtRes && rtRes.ok) state.clusterRoutines = await rtRes.json();
    state.backendOnline = true;
    updateDbStatusPill();
    if (state.tab === 'cluster') render();
    return state.clusterStatus;
  } catch (_) {
    return null;
  }
}

async function refreshStaffAccounts() {
  if (state.activeRole !== 'admin') return;
  try {
    const res = await apiFetch('/api/staff/accounts', { cache: 'no-store' });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data.accounts)) state.staffAccounts = data.accounts;
    }
  } catch (_) {}
}

async function hydrateAdminFromBackend() {
  if (!window.location || !window.location.protocol.startsWith('http')) return;
  if (!state.currentUser) return;
  try {
    const reqs = [apiFetch('/api/bridge/state', { cache: 'no-store' })];
    if (state.activeRole === 'admin') {
      reqs.push(apiFetch('/api/cluster/status', { cache: 'no-store' }));
      reqs.push(apiFetch('/api/staff/accounts', { cache: 'no-store' }));
    }
    const [bridgeRes, clusterRes, accRes] = await Promise.all(reqs);
    if (clusterRes && clusterRes.ok) {
      state.clusterStatus = await clusterRes.json();
      state.backendOnline = true;
    }
    if (accRes && accRes.ok) {
      const accData = await accRes.json();
      if (Array.isArray(accData.accounts)) state.staffAccounts = accData.accounts;
    }
    if (bridgeRes && bridgeRes.ok) {
      const remote = await bridgeRes.json();
      if (remote && remote.clusterMode === 'postgres_distributed') {
        state.backendOnline = true;
        applyBridgeObject(remote, { preserveActiveRole: true });
        pushToBridge(null, null, { skipRemote: true });
      }
    }
    updateDbStatusPill();
    render();
  } catch (_) {
    updateDbStatusPill();
  }
}

// =============================================================================
// Render Views
// =============================================================================

function render() {
  enforceRouteGuard(state.tab, { notify: false });

  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === state.tab);
  });
  applySidebarPermissions();

  const titles = {
    overview: ['Tổng quan & Thống kê hệ thống', `Đồng bộ dữ liệu thời gian thực chuẩn 3NF tại ${branchName(state.branch)} · 29/11/2026`],
    inventory: ['Quản lý Sản phẩm & Tồn kho linh kiện', `Bảng SanPham, TonKhoChiNhanh & ThietBi_Serial tại ${branchName(state.branch)}`],
    orders: ['Quản lý Đơn hàng & Tạo đơn trực tiếp', `Xác nhận đơn online, tạo đơn POS tại quầy & cấp Serial tại ${branchName(state.branch)}`],
    'pc-templates': ['Xây dựng & Cập nhật Cấu hình PC Mẫu', 'Cập nhật thông số kỹ thuật, hình ảnh MinIO và cấu hình PC mẫu trên Storefront'],
    partners: ['Quản lý Khách hàng & Đối tác', 'Bảng KhachHang, NhaCungCap & PhieuNhapKho theo phạm vi phân quyền'],
    branches: ['Quản lý Chi nhánh & Nhân sự', 'Hiệu suất 5 Showroom (ChiNhanh) và đội ngũ NhanVien'],
    warranty: ['Bảo hành, Serial & Tài liệu RMA', 'Tra cứu Serial tự động JOIN Sản phẩm, Khách hàng, phiếu bảo hành MinIO & nhật ký MongoDB'],
    unified: ['Tra cứu Hợp nhất (PostgreSQL + MongoDB + MinIO)', 'Tìm kiếm toàn văn phi cấu trúc ($text), tags & SHA-256 ảnh gộp với dữ liệu 3NF'],
    rbac: ['Phân quyền & Quản lý Tài khoản (RBAC)', 'Quản lý tài khoản nhân sự, gán vai trò/khu vực và cấu hình ma trận phân quyền'],
    cluster: ['Giám sát Hệ thống & Demo CSDL', 'Trạng thái 6 node PostgreSQL 16 phân tán, sharding/replication, MongoDB, MinIO & Test chịu lỗi']
  };
  document.getElementById('page-title').textContent = titles[state.tab][0];
  document.getElementById('page-subtitle').textContent = titles[state.tab][1];

  const container = document.getElementById('view-container');
  if (state.tab === 'overview') container.innerHTML = renderOverview();
  else if (state.tab === 'inventory') container.innerHTML = renderInventory();
  else if (state.tab === 'orders') container.innerHTML = renderOrders();
  else if (state.tab === 'pc-templates') container.innerHTML = renderPCTemplates();
  else if (state.tab === 'partners') container.innerHTML = renderPartners();
  else if (state.tab === 'branches') container.innerHTML = renderBranches();
  else if (state.tab === 'warranty') container.innerHTML = renderWarranty();
  else if (state.tab === 'unified') container.innerHTML = renderUnified();
  else if (state.tab === 'rbac') container.innerHTML = renderRBAC();
  else if (state.tab === 'cluster') container.innerHTML = renderCluster();

  bindViewEvents();
}

function renderOverview() {
  const scopedOrders = state.branch === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === state.branch);
  const completedOrders = scopedOrders.filter(o => o.status !== 'Đã hủy');
  const pendingWeb = scopedOrders.filter(o => o.status === 'Chờ xác nhận').length;
  const totalUnits = PRODUCTS.reduce((s, p) => s + getStock(p.sku, state.branch), 0);
  const lowStockProducts = PRODUCTS.filter(p => getStock(p.sku, state.branch) <= getMinThreshold(p, state.branch));
  const liveRev = getLiveRevenueSeries(state.branch);
  const series = liveRev.series;
  const weekRevenue = liveRev.totalTr;
  const deltaTr = Math.round(liveRev.deltaVnd / 1000000);
  const deltaBadge = deltaTr !== 0
    ? ` · Đơn mới: ${deltaTr > 0 ? '+' : ''}${fmtTrieu(deltaTr)}`
    : '';

  const maxVal = Math.max(...series) * 1.15;
  const barsSvg = series.map((val, idx) => {
    const barH = Math.round((val / maxVal) * 124);
    const x = 36 + idx * 62;
    const y = 146 - barH;
    return `
      <g>
        <rect x="${x}" y="${y}" width="34" height="${barH}" rx="6" fill="var(--brand-crimson)" opacity="0.92"></rect>
        <text x="${x + 17}" y="${y - 6}" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text-muted)">${val}</text>
        <text x="${x + 17}" y="168" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text-muted)">${DAYS_LABELS[idx]}</text>
      </g>
    `;
  }).join('');

  return `
    <!-- 4 KPI Cards -->
    <div class="kpi-grid">
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Doanh thu tuần này</span>
          <span class="material-symbols-outlined" style="color:var(--primary);" aria-hidden="true">payments</span>
        </div>
        <p class="kpi-value">${fmtTrieu(weekRevenue)} VNĐ</p>
        <span class="kpi-meta" style="color:var(--success);">+18.4% so với tuần trước · ${branchName(state.branch)}${deltaBadge}</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đơn hàng hoạt động</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">shopping_bag</span>
        </div>
        <p class="kpi-value">${completedOrders.length} đơn</p>
        <span class="kpi-meta" style="color:var(--text-muted);">${pendingWeb > 0 ? pendingWeb + ' đơn Website chờ duyệt' : 'Đồng bộ POS & Website'}</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Tổng sản phẩm tồn kho</span>
          <span class="material-symbols-outlined" style="color:var(--text);" aria-hidden="true">inventory</span>
        </div>
        <p class="kpi-value">${totalUnits} SP</p>
        <span class="kpi-meta" style="color:var(--warning);">${lowStockProducts.length} mã SKU dưới mức tối thiểu</span>
      </article>

      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Khách hàng thành viên</span>
          <span class="material-symbols-outlined" style="color:var(--success);" aria-hidden="true">group</span>
        </div>
        <p class="kpi-value">${CUSTOMERS.length}</p>
        <span class="kpi-meta" style="color:var(--success);">${SERIALS.filter(s => s.status === 'TrongKho').length} Serial sẵn sàng xuất kho</span>
      </article>
    </div>

    <!-- Category Revenue Breakdown + Low Stock Alerts -->
    <div class="grid-12">
      <div class="card" style="display:flex;flex-direction:column;gap:16px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Tỷ trọng doanh thu theo nhóm hàng</h2>
          <span class="mono muted">Tháng 11/2026</span>
        </div>
        <div class="progress-list">
          ${CATEGORY_REVENUE.map(cat => `
            <div>
              <div class="progress-row-head">
                <span class="fw-600">${cat.label}</span>
                <span class="fw-600 tabular" style="color:${cat.color};">${fmtVND(cat.amount)} (${cat.pct}%)</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${cat.pct}%;background:${cat.color};"></div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <div class="card" style="display:flex;flex-direction:column;gap:12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Cảnh báo tồn kho thấp</h2>
          <span class="badge badge-warning">Cần nhập thêm</span>
        </div>
        <div class="list-divide">
          ${lowStockProducts.length === 0 ? `<div class="muted">Tất cả linh kiện đều đạt định mức an toàn.</div>` : lowStockProducts.slice(0, 4).map(p => {
            const qty = getStock(p.sku, state.branch);
            const min = getMinThreshold(p, state.branch);
            const b = getStockBadge(qty, min);
            return `
              <div>
                <div>
                  <div class="fw-600" style="font-size:13.5px;">${p.name}</div>
                  <div class="mono muted">${p.sku} · Tối thiểu: ${min}</div>
                </div>
                <span class="badge badge-sq ${b.cls} tabular">Còn ${qty}</span>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    </div>

    <!-- 7-Day Revenue Chart + Recent Transfers -->
    <div class="grid-2">
      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
          <div>
            <h2 style="margin:0;font-size:16px;font-weight:600;">Biểu đồ doanh thu 7 ngày (Triệu VNĐ)</h2>
            <div class="muted">Tổng hợp bảng DonHang · ${branchName(state.branch)}</div>
          </div>
          <span class="badge badge-neutral">Tuần 4 · T11/2026</span>
        </div>
        <div style="width:100%;">
          <svg viewBox="0 0 490 180" style="width:100%;height:auto;max-height:190px;display:block;">
            <line x1="20" y1="146" x2="470" y2="146" stroke="var(--border)" stroke-width="1"/>
            <line x1="20" y1="84" x2="470" y2="84" stroke="var(--border)" stroke-dasharray="4 4" stroke-width="1"/>
            <line x1="20" y1="22" x2="470" y2="22" stroke="var(--border)" stroke-dasharray="4 4" stroke-width="1"/>
            ${barsSvg}
          </svg>
        </div>
      </div>

      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
          <h2 style="margin:0;font-size:16px;font-weight:600;">Phiếu điều chuyển kho gần đây</h2>
          ${canPerform('transfer-stock') ? `<button id="overview-transfer-btn" type="button" class="btn btn-outline btn-sm">+ Tạo phiếu mới</button>` : ''}
        </div>
        <div class="list-divide">
          ${TRANSFERS.map(t => {
            const prod = findProduct(t.sku);
            const badgeCls = t.status === 'Đã nhập kho' ? 'badge-success' : (t.status === 'Đã hủy' ? 'badge-crimson' : 'badge-info');
            return `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <div>
                  <div class="fw-600" style="font-size:13.5px;">${prod ? prod.name : t.sku} (SL: ${t.qty})</div>
                  <div class="muted">${t.id} · ${branchCode(t.from)} → ${branchCode(t.to)} · ${t.time}</div>
                </div>
                <div style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <span class="badge ${badgeCls}">${t.status}</span>
                  ${(t.status === 'Đang vận chuyển' && canPerform('transfer-stock')) ? `
                    <button type="button" data-tid="${t.id}" class="btn btn-primary btn-sm complete-transfer-btn">Nhận hàng</button>
                    <button type="button" data-tid="${t.id}" class="btn btn-outline btn-sm cancel-transfer-btn" style="color:var(--primary);">Hủy</button>
                  ` : ''}
                </div>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    </div>

    <!-- Database Preview Table -->
    <div class="card card-flush">
      <div class="card-head-subtle">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Bảng dữ liệu Sản phẩm &amp; Tồn kho mới nhất</h2>
        <button type="button" data-goto="inventory" class="link-btn quick-nav">Mở toàn bộ bảng CSDL →</button>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0;">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên sản phẩm</th>
              <th>Danh mục</th>
              <th>Giá niêm yết</th>
              <th>Kho HCM (Q1)</th>
              <th>Kho HN (CG)</th>
              <th>Trạng thái</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${PRODUCTS.slice(0, 5).map(p => {
              const total = getStock(p.sku, state.branch);
              const badge = getStockBadge(total, getMinThreshold(p, state.branch));
              return `
                <tr>
                  <td class="mono muted">${p.sku}</td>
                  <td class="fw-600">${p.name}</td>
                  <td>${p.category}</td>
                  <td class="fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td>${getStock(p.sku, 'HCM01')}</td>
                  <td>${getStock(p.sku, 'HN01')}</td>
                  <td><span class="badge ${badge.cls}">${badge.label}</span></td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderInventory() {
  const categories = ['ALL', ...new Set(PRODUCTS.map(p => p.category))];
  const canInvCrud = canPerform('manage-inventory');
  const filtered = PRODUCTS.filter(p => {
    const q = state.searchProduct.trim().toLowerCase();
    const matchSearch = !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.brand.toLowerCase().includes(q);
    const matchCat = state.categoryFilter === 'ALL' || p.category === state.categoryFilter;
    const qty = getStock(p.sku, state.branch);
    const min = getMinThreshold(p, state.branch);
    let matchStatus = true;
    if (state.stockStatusFilter === 'LOW') matchStatus = qty > 0 && qty <= min;
    else if (state.stockStatusFilter === 'OUT') matchStatus = qty === 0;
    else if (state.stockStatusFilter === 'OK') matchStatus = qty > min;
    return matchSearch && matchCat && matchStatus;
  });

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <input id="inv-search" type="search" class="text-input" style="max-width:260px;" value="${escHtml(state.searchProduct)}" placeholder="Tìm mã SKU hoặc tên linh kiện..." />
          <select id="inv-category" class="select-input" style="width:auto;">
            ${categories.map(c => `<option value="${c}" ${state.categoryFilter === c ? 'selected' : ''}>${c === 'ALL' ? 'Tất cả danh mục' : c}</option>`).join('')}
          </select>
          <select id="inv-status" class="select-input" style="width:auto;">
            <option value="ALL" ${state.stockStatusFilter === 'ALL' ? 'selected' : ''}>Tất cả trạng thái tồn</option>
            <option value="OK" ${state.stockStatusFilter === 'OK' ? 'selected' : ''}>Còn hàng</option>
            <option value="LOW" ${state.stockStatusFilter === 'LOW' ? 'selected' : ''}>Sắp hết</option>
            <option value="OUT" ${state.stockStatusFilter === 'OUT' ? 'selected' : ''}>Hết hàng</option>
          </select>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="muted tabular fw-600">${filtered.length} bản ghi trong bảng SanPham</span>
          ${canPerform('import-stock') ? `<button id="inv-import-btn" type="button" class="btn btn-outline btn-sm">+ Nhập kho NCC</button>` : ''}
          ${canInvCrud ? `<button id="add-product-btn" type="button" class="btn btn-primary btn-sm">+ Thêm sản phẩm</button>` : ''}
        </div>
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên sản phẩm</th>
              <th>Danh mục</th>
              <th class="text-right">Giá bán</th>
              <th class="text-center">Bảo hành</th>
              <th class="text-right">Tồn (${state.branch === 'ALL' ? 'Tổng' : branchCode(state.branch)})</th>
              <th>Trạng thái</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không tìm thấy sản phẩm phù hợp.</td></tr>` : filtered.map(p => {
              const qty = getStock(p.sku, state.branch);
              const min = getMinThreshold(p, state.branch);
              const badge = getStockBadge(qty, min);
              const imgSrc = p.image || 'assets/products/PC-BLACK.jpg';
              return `
                <tr>
                  <td class="mono muted">${p.sku}</td>
                  <td>
                    <div style="display:flex;align-items:center;gap:10px;">
                      <img src="${imgSrc}" alt="${escHtml(p.name)}" onerror="this.style.display='none'" style="width:40px;height:40px;object-fit:contain;background:#fff;border:1px solid var(--border);border-radius:6px;padding:3px;flex-shrink:0;" />
                      <div><div class="fw-600">${p.name}</div><div class="muted">Hãng: ${p.brand}</div></div>
                    </div>
                  </td>
                  <td>${p.category}</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td class="text-center">${p.warranty} tháng</td>
                  <td class="text-right fw-600">${qty}</td>
                  <td><span class="badge ${badge.cls}">${badge.label}</span></td>
                  <td class="text-right">
                    <div style="display:inline-flex;align-items:center;gap:6px;">
                      <button data-sku="${p.sku}" type="button" class="btn btn-outline btn-sm view-stock-btn">${(state.activeRole === 'ky_thuat_vien' || state.activeRole === 'admin') ? 'Thông số &amp; Kho' : 'Xem tồn kho'}</button>
                      ${canInvCrud ? `
                        <button data-edit-sku="${p.sku}" type="button" class="icon-btn edit-sku-btn" title="Sửa sản phẩm" aria-label="Sửa sản phẩm">
                          <span class="material-symbols-outlined" style="font-size:17px;">edit</span>
                        </button>
                        <button data-del-sku="${p.sku}" type="button" class="icon-btn del-sku-btn" title="Xóa bản ghi" aria-label="Xóa bản ghi" style="border-color:transparent;color:var(--outline);">
                          <span class="material-symbols-outlined" style="font-size:18px;">delete</span>
                        </button>
                      ` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

const escHtml = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

function renderOrders() {
  const statuses = ['ALL', 'Chờ xác nhận', 'Đang lắp ráp', 'Đang giao 2h', 'Hoàn thành', 'Đã hủy'];
  const allowedBrs = new Set(getAllowedBranchesForUser());
  const roleScoped = ORDERS.filter(o => allowedBrs.has(o.branch));
  const scoped = state.branch === 'ALL' ? roleScoped : roleScoped.filter(o => o.branch === state.branch);
  const cntPending = scoped.filter(o => o.status === 'Chờ xác nhận').length;
  const cntAssembling = scoped.filter(o => o.status === 'Đang lắp ráp').length;
  const cntShipping = scoped.filter(o => o.status === 'Đang giao 2h').length;
  const doneOrders = scoped.filter(o => o.status === 'Hoàn thành');
  const doneRev = doneOrders.reduce((s, o) => s + orderTotal(o), 0);

  const filtered = scoped.filter(o => {
    const cust = findCustomer(o.customerId);
    const matchStatus = state.orderStatusFilter === 'ALL' || o.status === state.orderStatusFilter;
    const q = state.searchOrder.trim().toLowerCase();
    const matchSearch = !q || o.id.toLowerCase().includes(q) || (cust && (cust.name.toLowerCase().includes(q) || cust.phone.includes(q)));
    return matchStatus && matchSearch;
  });

  return `
    <div class="kpi-grid">
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Chờ xác nhận</span>
          <span class="material-symbols-outlined" style="color:var(--warning);" aria-hidden="true">pending_actions</span>
        </div>
        <p class="kpi-value">${cntPending} đơn</p>
        <span class="kpi-meta" style="color:var(--warning);">Cần duyệt &amp; cấp Serial xuất kho</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đang lắp ráp PC</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">build</span>
        </div>
        <p class="kpi-value">${cntAssembling} đơn</p>
        <span class="kpi-meta" style="color:var(--text-muted);">Kỹ thuật viên đang test stress</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Đang giao 2h</span>
          <span class="material-symbols-outlined" style="color:var(--tertiary);" aria-hidden="true">local_shipping</span>
        </div>
        <p class="kpi-value">${cntShipping} đơn</p>
        <span class="kpi-meta" style="color:var(--tertiary);">Vận chuyển hỏa tốc nội thành</span>
      </article>
      <article class="card kpi-card">
        <div class="kpi-head">
          <span>Hoàn thành</span>
          <span class="material-symbols-outlined" style="color:var(--success);" aria-hidden="true">check_circle</span>
        </div>
        <p class="kpi-value">${doneOrders.length} đơn</p>
        <span class="kpi-meta" style="color:var(--success);">Doanh thu ${fmtVND(doneRev)}</span>
      </article>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          ${statuses.map(st => `
            <button data-ostatus="${st}" type="button" class="btn btn-sm order-filter-btn ${state.orderStatusFilter === st ? 'btn-primary' : 'btn-outline'}">
              ${st === 'ALL' ? 'Tất cả' : st}
            </button>
          `).join('')}
        </div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
          <input id="order-search" type="search" class="text-input" style="max-width:240px;" value="${escHtml(state.searchOrder)}" placeholder="Tìm mã đơn, khách hàng, SĐT..." />
          ${canPerform('create-pos') ? `<button id="orders-create-btn" type="button" class="btn btn-primary btn-sm">+ Tạo đơn hàng trực tiếp</button>` : ''}
        </div>
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã đơn</th>
              <th>Khách hàng (JOIN KH)</th>
              <th>Kênh / Loại</th>
              <th>Chi nhánh</th>
              <th>Số lượng</th>
              <th class="text-right">Tổng tiền</th>
              <th>Trạng thái</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không có đơn hàng nào khớp bộ lọc.</td></tr>` : filtered.map(o => {
              const cust = findCustomer(o.customerId);
              const canManageOrd = canPerform('cancel-order');
              const actionBtn = !canManageOrd ? '' : (o.status === 'Chờ xác nhận'
                ? `<button data-oid="${o.id}" type="button" class="btn btn-primary btn-sm quick-confirm-btn">Xác nhận đơn</button>`
                : (o.status === 'Đang lắp ráp' || o.status === 'Đang giao 2h')
                  ? `<button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm quick-complete-btn" style="border-color:var(--success);color:var(--success);">Hoàn tất</button>`
                  : '');
              const cancelBtn = (canManageOrd && o.status !== 'Hoàn thành' && o.status !== 'Đã hủy')
                ? `<button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm cancel-order-btn" style="color:var(--primary);">Hủy đơn</button>`
                : '';
              const delOrderBtn = state.activeRole === 'admin'
                ? `<button data-del-oid="${o.id}" data-del-branch="${o.branch}" type="button" class="icon-btn del-order-btn" title="Xóa đơn hàng" aria-label="Xóa đơn hàng" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>`
                : '';
              const photoBadge = Array.isArray(o.buildPhotos) && o.buildPhotos.length
                ? `<span class="badge badge-info" style="margin-left:4px;">📷 ${o.buildPhotos.length} ảnh</span>`
                : '';
              return `
                <tr>
                  <td><div class="mono fw-600" style="color:var(--tertiary);">${o.id}</div><div class="muted">${o.date}</div></td>
                  <td><div class="fw-600">${cust ? cust.name : o.customerId}</div><div class="muted">${cust ? cust.phone : ''}</div></td>
                  <td><div>${o.channel || 'POS'} · ${o.orderType}</div><div class="muted">${o.paymentMethod}</div></td>
                  <td>${branchCode(o.branch)}</td>
                  <td>${o.items.reduce((s, i) => s + i.qty, 0)} SP</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(orderTotal(o))}</td>
                  <td><span class="badge ${getOrderBadge(o.status)}">${o.status}</span>${photoBadge}</td>
                  <td class="text-right">
                    <div style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:flex-end;">
                      ${actionBtn}
                      ${cancelBtn}
                      <button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm view-order-btn">Chi tiết</button>
                      ${delOrderBtn}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderPCTemplates() {
  const d = state.tplDraft;
  const oldP = Number(d.oldPrice) || 0;
  const curP = Number(d.price) || 0;
  const discountPct = oldP > curP && oldP > 0 ? Math.round(((oldP - curP) / oldP) * 100) : 0;
  const pcList = PRODUCTS.filter(p => p.section === 'pc');
  const imgs = Array.isArray(d.images) && d.images.length ? d.images : [d.image];
  const isEditing = Boolean(state.editingTplSku);
  const isAdmin = state.activeRole === 'admin';
  const canSubmitTpl = isAdmin || isEditing;

  return `
    <div class="grid-12">
      <div class="card" style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">${isEditing ? `Chỉnh sửa PC mẫu (${escHtml(state.editingTplSku)})` : 'Thông số cấu hình PC mẫu'}</h2>
          <span class="badge ${isEditing ? 'badge-warning' : 'badge-info'}">${isEditing ? 'Đang chỉnh sửa' : (isAdmin ? 'Đồng bộ trực tiếp Storefront' : 'KTV chỉ sửa thông số & ảnh mẫu đã có')}</span>
        </div>
        ${!canSubmitTpl ? `<div style="padding:10px 12px;border-radius:8px;background:var(--warning-container);color:var(--on-warning-container);font-size:12.5px;">Vai trò Kỹ thuật viên không được tạo mới hoặc sửa giá SKU. Vui lòng bấm <strong>Sửa</strong> ở danh sách PC mẫu bên dưới để cập nhật thông số kỹ thuật &amp; ảnh.</div>` : ''}
        <form id="pc-tpl-form" style="display:flex;flex-direction:column;gap:12px;">
          <div class="field">
            <label for="tpl-name">Tên bộ PC hiển thị</label>
            <input id="tpl-name" name="name" class="text-input" value="${escHtml(d.name)}" required />
          </div>
          <div class="form-grid-2">
            <div class="field">
              <label for="tpl-cat">Phân khúc khách hàng</label>
              <select id="tpl-cat" name="segment" class="select-input">
                <option value="PC Gaming" ${d.segment === 'PC Gaming' ? 'selected' : ''}>PC Gaming</option>
                <option value="PC Đồ họa / AI" ${d.segment === 'PC Đồ họa / AI' ? 'selected' : ''}>PC Đồ họa / AI</option>
                <option value="PC Văn phòng" ${d.segment === 'PC Văn phòng' ? 'selected' : ''}>PC Văn phòng</option>
              </select>
            </div>
            <div class="field">
              <label for="tpl-img">Mẫu vỏ Case mặc định</label>
              <select id="tpl-img" name="image" class="select-input">
                <option value="assets/products/PC-WHITE.jpg" ${d.image === 'assets/products/PC-WHITE.jpg' ? 'selected' : ''}>Case Trắng Full ARGB (PC-WHITE)</option>
                <option value="assets/products/PC-BLACK.jpg" ${d.image === 'assets/products/PC-BLACK.jpg' ? 'selected' : ''}>Case Đen Gaming TUF (PC-BLACK)</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>Hình ảnh thực tế PC vừa lắp (Tải lên nhiều ảnh để khách xem trên Storefront)</label>
            <label id="tpl-upload-zone" class="img-upload-zone" for="tpl-upload-input">
              <span class="material-symbols-outlined" style="font-size:22px;color:var(--primary);" aria-hidden="true">add_a_photo</span>
              <span><strong>Nhấn chọn ảnh</strong> hoặc kéo thả ảnh PC, nội thất đi dây, test RGB (JPG/PNG/WebP)</span>
              <input id="tpl-upload-input" type="file" accept="image/*" multiple class="hidden" />
            </label>
            <div id="tpl-gallery-strip" class="img-thumb-grid" style="margin-top:6px;">
              ${imgs.map((src, idx) => `
                <div class="img-thumb-item ${src === d.image ? 'is-cover' : ''}" data-tpl-thumb="${idx}" title="Nhấn để đặt làm ảnh đại diện">
                  <img src="${escHtml(src)}" alt="Ảnh PC ${idx + 1}" />
                  ${imgs.length > 1 ? `<button type="button" class="img-thumb-remove" data-tpl-del-img="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
                </div>
              `).join('')}
            </div>
          </div>

          <div class="form-grid-2">
            <div class="field">
              <label for="tpl-cpu">CPU (Chip xử lý)</label>
              <input id="tpl-cpu" name="cpu" class="text-input" value="${escHtml(d.cpu)}" required />
            </div>
            <div class="field">
              <label for="tpl-vga">VGA (Card đồ họa)</label>
              <input id="tpl-vga" name="vga" class="text-input" value="${escHtml(d.vga)}" required />
            </div>
            <div class="field">
              <label for="tpl-ram">RAM (Bộ nhớ trong)</label>
              <input id="tpl-ram" name="ram" class="text-input" value="${escHtml(d.ram)}" required />
            </div>
            <div class="field">
              <label for="tpl-ssd">SSD (Ổ cứng NVMe)</label>
              <input id="tpl-ssd" name="ssd" class="text-input" value="${escHtml(d.ssd)}" required />
            </div>
            <div class="field">
              <label for="tpl-old-price">Giá niêm yết (VNĐ) ${!isAdmin ? '<span class="muted">(Chỉ Admin sửa)</span>' : ''}</label>
              <input id="tpl-old-price" name="oldPrice" type="number" min="0" step="10000" class="text-input tabular" value="${oldP}" ${!isAdmin ? 'disabled' : ''} />
            </div>
            <div class="field">
              <label for="tpl-price">Giá bán thực tế (VNĐ) ${!isAdmin ? '<span class="muted">(Chỉ Admin sửa)</span>' : ''}</label>
              <input id="tpl-price" name="price" type="number" min="1000000" step="10000" class="text-input tabular" value="${curP}" required ${!isAdmin ? 'disabled' : ''} />
            </div>
          </div>

          <!-- BOM: Xuất linh kiện từ kho để lắp ráp khi đăng lên Storefront -->
          ${(() => {
            const compList = PRODUCTS.filter(p => p.section !== 'pc' && p.category !== 'Laptop' && p.category !== 'PC Gaming');
            const brId = d.branch || (state.branch === 'ALL' ? 'HCM01' : state.branch);
            const qtyToBuild = isEditing ? (Number(d.extraQty) || 0) : Math.max(1, Number(d.buildQty) || 1);
            const bom = Array.isArray(d.bom) && d.bom.length ? d.bom : [{ sku: compList[0]?.sku || 'CPU-AMD7800X3D', qty: 1 }];
            const needMap = {};
            bom.forEach(item => { if (item.sku) needMap[item.sku] = (needMap[item.sku] || 0) + Math.max(1, Number(item.qty) || 1) * qtyToBuild; });
            const missing = Object.entries(needMap).filter(([s, need]) => need > getStock(s, brId));
            return `
              <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);display:flex;flex-direction:column;gap:10px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <span class="fw-600" style="font-size:13.5px;">Xuất linh kiện từ kho để lắp PC (Trừ kho khi đăng Storefront)</span>
                  <span id="tpl-bom-status" class="badge ${missing.length ? 'badge-error' : 'badge-success'}">${qtyToBuild === 0 ? 'Chỉ sửa thông tin (không trừ kho)' : (missing.length ? `Thiếu tồn kho ${missing.map(([s]) => s).join(', ')}` : `Đủ linh kiện lắp ${qtyToBuild} bộ tại ${branchCode(brId)}`)}</span>
                </div>
                <div class="form-grid-2">
                  <div class="field">
                    <label for="tpl-branch">Chi nhánh xuất linh kiện &amp; lưu PC</label>
                    <select id="tpl-branch" name="branch" class="select-input">
                      ${BRANCHES.map(b => `<option value="${b.id}" ${b.id === brId ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}
                    </select>
                  </div>
                  <div class="field">
                    <label for="tpl-build-qty">${isEditing ? 'Lắp thêm số bộ từ kho (0 = giữ nguyên)' : 'Số bộ PC lắp mở bán'}</label>
                    <input id="tpl-build-qty" name="buildQty" type="number" min="${isEditing ? 0 : 1}" max="20" class="text-input tabular" value="${qtyToBuild}" />
                  </div>
                </div>
                <div id="tpl-bom-rows" style="display:flex;flex-direction:column;gap:8px;">
                  ${bom.map((item, idx) => {
                    const avail = getStock(item.sku, brId);
                    const need = Math.max(1, Number(item.qty) || 1) * qtyToBuild;
                    const ok = avail >= need;
                    return `
                      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                        <select data-bom-idx="${idx}" class="select-input tpl-bom-sku" data-search="Gõ SKU hoặc tên linh kiện để tìm..." style="flex:1 1 220px;">
                          ${compList.map(p => `<option value="${p.sku}" ${p.sku === item.sku ? 'selected' : ''}>${p.sku} — ${p.name} (Tồn ${getStock(p.sku, brId)})</option>`).join('')}
                        </select>
                        <input data-bom-qty="${idx}" type="number" min="1" max="10" value="${Math.max(1, Number(item.qty) || 1)}" class="text-input tabular tpl-bom-qty" style="width:68px;" title="Số lượng/bộ" />
                        <span class="mono" style="font-size:11.5px;white-space:nowrap;color:${ok ? 'var(--success)' : 'var(--primary)'};">Tồn ${avail}${qtyToBuild > 0 ? ` / Cần ${need}` : ''}</span>
                        ${bom.length > 1 ? `<button type="button" data-bom-rm="${idx}" class="icon-btn tpl-bom-rm" aria-label="Xóa linh kiện" style="color:var(--primary);">&times;</button>` : ''}
                      </div>`;
                  }).join('')}
                </div>
                <div>
                  <button type="button" id="tpl-add-bom-btn" class="btn btn-outline btn-sm">+ Thêm linh kiện xuất kho</button>
                </div>
              </div>
            `;
          })()}

          <div class="modal-actions" style="justify-content:flex-start;">
            <button id="tpl-publish-btn" type="submit" class="btn btn-primary" ${!canSubmitTpl ? 'disabled' : ''}>
              <span class="material-symbols-outlined" aria-hidden="true">${isEditing ? 'save' : 'publish'}</span>
              ${isEditing ? 'Cập nhật cấu hình PC mẫu' : 'Đăng bán lên Trang chủ Storefront'}
            </button>
            ${isEditing ? `<button id="tpl-cancel-edit-btn" type="button" class="btn btn-outline">Hủy sửa</button>` : ''}
          </div>
        </form>
      </div>

      <div class="card" style="display:flex;flex-direction:column;gap:14px;align-items:center;">
        <div style="width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Xem trước thẻ hiển thị (Live)</h2>
          <div style="display:flex;align-items:center;gap:6px;">
            <span id="prev-photo-badge" class="badge badge-info">${imgs.length} ảnh</span>
            <span id="prev-segment" class="badge badge-crimson">${escHtml(d.segment)}</span>
          </div>
        </div>
        <article class="preview-pc-card">
          <div class="preview-pc-thumb">
            <img id="prev-img" src="${escHtml(d.image)}" alt="Xem trước cấu hình PC" />
          </div>
          <h3 id="prev-name" style="margin:0;font-size:14.5px;font-weight:700;line-height:1.35;">${escHtml(d.name)}</h3>
          <div class="preview-chip-grid">
            <span id="prev-cpu">${escHtml(d.cpu)}</span>
            <span id="prev-vga">${escHtml(d.vga)}</span>
            <span id="prev-ram">${escHtml(d.ram)}</span>
            <span id="prev-ssd">${escHtml(d.ssd)}</span>
          </div>
          <div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-top:auto;">
            <div>
              <div id="prev-old" class="muted tabular" style="font-size:12px;text-decoration:line-through;${discountPct > 0 ? '' : 'display:none;'}">${fmtVND(oldP)}</div>
              <div id="prev-price" class="fw-600 tabular" style="font-size:19px;color:var(--primary);">${fmtVND(curP)}</div>
            </div>
            <span id="prev-discount" class="badge badge-crimson" style="${discountPct > 0 ? '' : 'display:none;'}">-${discountPct}%</span>
          </div>
        </article>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Danh sách cấu hình PC mẫu đang mở bán (${pcList.length})</h2>
        <a href="shop.html#pc-grid" target="_blank" class="btn btn-outline btn-sm">Mở Storefront kiểm tra</a>
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã SKU</th>
              <th>Tên cấu hình PC</th>
              <th>Phân khúc</th>
              <th>Thông số tóm tắt</th>
              <th class="text-right">Giá niêm yết</th>
              <th class="text-right">Giá đăng bán</th>
              <th class="text-right">Tồn kho</th>
              <th class="text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${pcList.map(p => {
              const qty = getStock(p.sku, state.branch);
              const chips = Array.isArray(p.chipSpecs) ? p.chipSpecs.join(' · ') : (p.category || 'PC Gaming');
              return `
                <tr>
                  <td class="mono fw-600" style="color:var(--tertiary);">${p.sku}</td>
                  <td><div class="fw-600">${p.name}</div></td>
                  <td><span class="badge badge-info">${p.segment || p.category}</span></td>
                  <td class="muted">${chips}</td>
                  <td class="text-right muted">${p.oldPrice ? fmtVND(p.oldPrice) : '—'}</td>
                  <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(p.price)}</td>
                  <td class="text-right fw-600">${qty} bộ</td>
                  <td class="text-right">
                    <div style="display:inline-flex;gap:6px;">
                      <button data-sku="${p.sku}" type="button" class="btn btn-outline btn-sm view-stock-btn">Kho</button>
                      <button data-edit-tpl="${p.sku}" type="button" class="btn btn-outline btn-sm edit-tpl-btn">Sửa</button>
                      ${isAdmin ? `<button data-del-tpl="${p.sku}" type="button" class="btn btn-outline btn-sm del-tpl-btn" style="color:var(--primary);">Gỡ bán</button>` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderRBAC() {
  const isAdmin = state.activeRole === 'admin';
  const roleMeta = {
    admin: { badge: 'badge-crimson', tag: 'Toàn quyền Hệ thống', desc: 'Quản trị tài khoản & RBAC, CRUD sản phẩm hợp nhất, đơn hàng & kho toàn quốc (Bắc – Trung – Nam), giám sát cụm CSDL.' },
    nhan_vien: { badge: 'badge-info', tag: 'Khu vực Bắc / Trung / Nam', desc: 'Xem sản phẩm/tồn kho, tạo & cập nhật đơn hàng và quản lý khách hàng trong phạm vi chi nhánh/khu vực.' },
    ky_thuat_vien: { badge: 'badge-warning', tag: 'Kỹ thuật & Bảo hành', desc: 'Cập nhật thông số MongoDB, tải ảnh & tài liệu MinIO, tra cứu và cập nhật trạng thái bảo hành/serial.' }
  };
  const accounts = Array.isArray(state.staffAccounts) ? state.staffAccounts : [];

  return `
    <div class="role-cards-grid">
      ${['admin', 'nhan_vien', 'ky_thuat_vien'].map(r => {
        const meta = roleMeta[r];
        const allowedCnt = r === 'admin' ? RBAC_PERMS.length : RBAC_PERMS.filter(p => p[r]).length;
        const staffCnt = accounts.filter(a => a.rbacRole === r).length || STAFF.filter(s => normalizeRole(s.rbacRole) === r).length;
        return `
          <article class="card role-card ${state.activeRole === r ? 'active' : ''}" style="cursor:default;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <h3 style="margin:0;font-size:16px;font-weight:700;">${ROLE_LABELS[r]}</h3>
              <span class="badge ${meta.badge}">${meta.tag}</span>
            </div>
            <p class="muted" style="margin:8px 0 12px;font-size:12.5px;line-height:1.45;">${meta.desc}</p>
            <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:600;border-top:1px solid var(--border);padding-top:10px;">
              <span style="color:var(--primary);">${allowedCnt}/${RBAC_PERMS.length} module được phép</span>
              <span class="muted">${staffCnt} tài khoản</span>
            </div>
          </article>
        `;
      }).join('')}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div>
          <h2 style="margin:0;font-size:17px;font-weight:600;">Tài khoản đăng nhập Hệ thống (${accounts.length})</h2>
          <div class="muted" style="font-size:12px;">Quản lý tài khoản, vai trò RBAC và phạm vi khu vực (Bắc / Trung / Nam) lưu trực tiếp trên PostgreSQL</div>
        </div>
        ${isAdmin ? `<button id="open-create-staff-acc-btn" type="button" class="btn btn-primary btn-sm">+ Tạo / Cấp tài khoản</button>` : ''}
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã NV</th>
              <th>Họ tên &amp; Email đăng nhập</th>
              <th>Chi nhánh</th>
              <th>Khu vực</th>
              <th>Vai trò RBAC</th>
              ${isAdmin ? '<th class="text-right">Thao tác</th>' : ''}
            </tr>
          </thead>
          <tbody class="tabular">
            ${accounts.length === 0 ? `<tr><td colspan="${isAdmin ? 6 : 5}" class="text-center muted">Đang tải danh sách tài khoản...</td></tr>` : accounts.map(acc => `
              <tr>
                <td class="mono fw-600" style="color:var(--tertiary);">${escHtml(acc.staffId)}</td>
                <td><div class="fw-600">${escHtml(acc.name)}</div><div class="muted">${escHtml(acc.email)}</div></td>
                <td>${branchCode(acc.branch)}</td>
                <td><span class="badge badge-neutral">${REGION_LABELS[acc.region] || acc.region}</span></td>
                <td>
                  <select data-acc-sid="${escHtml(acc.staffId)}" data-acc-branch="${escHtml(acc.branch)}" class="select-input acc-role-sel" style="min-width:170px;" ${!isAdmin ? 'disabled' : ''}>
                    <option value="admin" ${acc.rbacRole === 'admin' ? 'selected' : ''}>Quản trị viên (admin)</option>
                    <option value="nhan_vien" ${acc.rbacRole === 'nhan_vien' ? 'selected' : ''}>Nhân viên (nhan_vien)</option>
                    <option value="ky_thuat_vien" ${acc.rbacRole === 'ky_thuat_vien' ? 'selected' : ''}>Kỹ thuật viên (ky_thuat_vien)</option>
                  </select>
                </td>
                ${isAdmin ? `
                  <td class="text-right">
                    ${acc.staffId !== 'ADMIN-01' ? `<button data-del-acc="${escHtml(acc.staffId)}" type="button" class="icon-btn del-acc-btn" title="Xóa tài khoản" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>` : '<span class="muted">Mặc định</span>'}
                  </td>
                ` : ''}
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Ma trận phân quyền hệ thống (RBAC Matrix)</h2>
        <span class="mono muted">${isAdmin ? 'Đồng bộ tức thời Backend &amp; Sidebar' : 'Chỉ đọc'}</span>
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Chức năng / Module ERP</th>
              <th class="text-center">Quản trị viên (admin)</th>
              <th class="text-center">Nhân viên (nhan_vien)</th>
              <th class="text-center">Kỹ thuật viên (ky_thuat_vien)</th>
            </tr>
          </thead>
          <tbody>
            ${RBAC_PERMS.map(p => `
              <tr>
                <td>
                  <div class="fw-600">${p.title}</div>
                  <div class="muted" style="font-size:12px;">${p.desc}</div>
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check" checked disabled aria-label="Admin ${p.title}" />
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="nhan_vien" ${p.nhan_vien ? 'checked' : ''} ${!isAdmin ? 'disabled' : ''} aria-label="Nhân viên ${p.title}" />
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="ky_thuat_vien" ${p.ky_thuat_vien ? 'checked' : ''} ${!isAdmin ? 'disabled' : ''} aria-label="Kỹ thuật viên ${p.title}" />
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <h2 style="margin:0;font-size:17px;font-weight:600;">Danh sách nhân sự chi nhánh (${STAFF.length})</h2>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Mã NV</th>
              <th>Họ tên &amp; Email</th>
              <th>Chi nhánh</th>
              <th>Chức danh</th>
              <th>Vai trò RBAC</th>
            </tr>
          </thead>
          <tbody class="tabular">
            ${STAFF.map(s => {
              const sRole = normalizeRole(s.rbacRole);
              return `
                <tr>
                  <td class="mono fw-600" style="color:var(--tertiary);">${s.id}</td>
                  <td><div class="fw-600">${s.name}</div><div class="muted">${s.email}</div></td>
                  <td>${branchCode(s.branch)}</td>
                  <td>${s.role}</td>
                  <td>
                    <select data-sid="${s.id}" class="select-input staff-role-sel" style="min-width:165px;" ${!isAdmin ? 'disabled' : ''}>
                      <option value="admin" ${sRole === 'admin' ? 'selected' : ''}>Quản trị viên</option>
                      <option value="nhan_vien" ${sRole === 'nhan_vien' ? 'selected' : ''}>Nhân viên bán hàng</option>
                      <option value="ky_thuat_vien" ${sRole === 'ky_thuat_vien' ? 'selected' : ''}>Kỹ thuật viên</option>
                    </select>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderCluster() {
  const cs = state.clusterStatus;
  if (!cs) {
    return `
      <div class="card" style="padding:24px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div>
          <h2 style="margin:0 0 6px;font-size:17px;">Chế độ ngoại tuyến (Chưa kết nối API cụm PostgreSQL)</h2>
          <p class="muted" style="margin:0;">Hãy khởi động cụm bằng <code>docker compose up -d</code> hoặc chạy Backend FastAPI tại cổng 8080 để xem trạng thái 6 node PostgreSQL 16.</p>
        </div>
        <button id="cluster-refresh-btn" type="button" class="btn btn-primary btn-sm">Thử kết nối lại</button>
      </div>
    `;
  }

  const demo = state.clusterDemoResult;
  const nodesHtml = (cs.nodes || []).map(n => {
    const isHQ = n.branchId === 0;
    const badge = n.online
      ? `<span class="badge badge-success">ONLINE · :${n.port}</span>`
      : `<span class="badge badge-crimson">OFFLINE</span>`;
    const c = n.counts || {};
    return `
      <article class="card cluster-node-card" data-node="${escHtml(n.node)}" style="display:flex;flex-direction:column;gap:8px;border-left:4px solid ${n.online ? (isHQ ? 'var(--brand-navy)' : 'var(--success)') : 'var(--error)'};">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="mono fw-700" style="font-size:14px;">${escHtml(n.node)}</span>
          ${badge}
        </div>
        <div class="fw-600" style="font-size:13px;">${escHtml(n.role)}</div>
        ${n.online ? (
          isHQ
            ? `<div class="muted" style="font-size:12px;">Master Catalog: <strong>${c.products ?? 0}</strong> SKU · <strong>${c.customers ?? 0}</strong> KH · <strong>${c.transfers ?? 0}</strong> Điều chuyển</div>
               <div class="mono muted" style="font-size:11.5px;">Publication: pub_global_catalog · FDW Partitions: ${cs.fdwPartitionsCount || 0}</div>`
            : `<div class="muted" style="font-size:12px;">Orders: <strong>${c.orders ?? 0}</strong> · Tồn kho: <strong>${c.inventoryUnits ?? 0}</strong> SP (${c.inventorySkus ?? 0} SKU) · Serial: <strong>${c.serials ?? 0}</strong> · RMA: <strong>${c.warranties ?? 0}</strong></div>
               <div class="mono muted" style="font-size:11.5px;">Replica SP từ HQ: ${c.replicatedProducts ?? 0} · Sub: ${escHtml(n.subscription || 'none')}</div>`
        ) : `<div style="color:var(--error);font-size:12px;">Mất kết nối tới node ${escHtml(n.node)}</div>`}
      </article>
    `;
  }).join('');

  return `
    <div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <div>
        <h2 style="margin:0 0 4px;font-size:17px;">Kiến trúc CSDL Phân tán Lai (PostgreSQL 16 + JSONB)</h2>
        <div class="muted" style="font-size:12.5px;">
          6 Containers độc lập · <strong>Logical Replication</strong> (HQ → 5 Chi nhánh) · <strong>Declarative List Partitioning + postgres_fdw</strong> (Sharding theo branch_id)
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:8px;">
        <span class="badge ${cs.onlineNodes === cs.totalNodes ? 'badge-success' : 'badge-warning'}">${cs.onlineNodes}/${cs.totalNodes} Nodes Hoạt động</span>
        <button id="cluster-refresh-btn" type="button" class="btn btn-outline btn-sm">Làm mới trạng thái</button>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:14px;">
      ${nodesHtml}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div>
          <h3 style="margin:0;font-size:15.5px;">Kiểm chứng Truy vấn Phân tán Trực tiếp (Live SQL Demo)</h3>
          <div class="muted" style="font-size:12px;">Chạy câu lệnh SQL thực tế lên cụm 6 node PostgreSQL 16 để chứng minh Partition Pruning, FDW &amp; Logical Replication</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <select id="cluster-demo-branch" class="select-input" style="width:auto;">
            <option value="1" ${state.clusterDemoBranchId === 1 ? 'selected' : ''}>branch_id = 1 (HCM01 · pg-cn1)</option>
            <option value="2" ${state.clusterDemoBranchId === 2 ? 'selected' : ''}>branch_id = 2 (HCM02 · pg-cn2)</option>
            <option value="3" ${state.clusterDemoBranchId === 3 ? 'selected' : ''}>branch_id = 3 (HN01 · pg-cn3)</option>
            <option value="4" ${state.clusterDemoBranchId === 4 ? 'selected' : ''}>branch_id = 4 (HN02 · pg-cn4)</option>
            <option value="5" ${state.clusterDemoBranchId === 5 ? 'selected' : ''}>branch_id = 5 (DN01 · pg-cn5)</option>
          </select>
          <button type="button" data-mode="partition_pruning" class="btn btn-primary btn-sm cluster-demo-btn">EXPLAIN Partition Pruning</button>
          <button type="button" data-mode="logical_replication" class="btn btn-navy btn-sm cluster-demo-btn">Kiểm tra Logical Replication</button>
          <button type="button" data-mode="fdw_global" class="btn btn-outline btn-sm cluster-demo-btn">Tổng hợp FDW Toàn chuỗi</button>
          <button type="button" data-mode="fault_tolerance" class="btn btn-outline btn-sm cluster-demo-btn">Test Chịu lỗi (Fault Tolerance)</button>
        </div>
      </div>

      ${demo ? `
        <div style="padding:12px;border-radius:10px;background:var(--surface-low);border:1px solid var(--border);display:flex;flex-direction:column;gap:8px;">
          <div class="mono" style="font-size:12px;color:var(--primary);white-space:pre-wrap;">${escHtml(demo.sql || '')}</div>
          ${Array.isArray(demo.plan) && demo.plan.length ? `
            <div class="mono" style="font-size:12px;background:#0F172A;color:#86EFAC;padding:10px 12px;border-radius:8px;white-space:pre-wrap;">${demo.plan.map(l => escHtml(l)).join('\n')}</div>
          ` : ''}
          ${demo.hqProductsCount !== undefined ? `
            <div style="font-size:12.5px;">HQ Master (` + '`pg-hq`' + `): <strong>${demo.hqProductsCount}</strong> SKU ↔ Replica tại <strong>${escHtml(demo.branchNode)}</strong>: <strong>${demo.branchProductsCount}</strong> SKU</div>
          ` : ''}
          ${demo.message ? `<div style="font-size:12.5px;font-weight:600;color:var(--success);">${escHtml(demo.message)}</div>` : ''}
          ${Array.isArray(demo.rows) ? `
            <div class="mono" style="font-size:11.5px;max-height:200px;overflow:auto;background:var(--surface-card);padding:8px;border-radius:6px;border:1px solid var(--border);">${escHtml(JSON.stringify(demo.rows, null, 2))}</div>
          ` : ''}
        </div>
      ` : `<div class="muted" style="font-size:12.5px;">Chọn một nút kiểm chứng ở trên để xem kế hoạch thực thi thực tế từ PostgreSQL 16.</div>`}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:10px;">
      <h3 style="margin:0;font-size:15.5px;">Trạng thái PostgreSQL Logical Replication (` + '`pg_stat_replication`' + `)</h3>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Subscriber</th>
              <th>Trạng thái</th>
              <th>Chế độ</th>
              <th>Sent LSN</th>
              <th>Replay LSN</th>
            </tr>
          </thead>
          <tbody class="mono">
            ${(cs.replication || []).length === 0
              ? `<tr><td colspan="5" class="text-center muted">Chưa có luồng replication đang hoạt động</td></tr>`
              : (cs.replication || []).map((r, i) => `
                <tr>
                  <td>${escHtml(r.application_name)} #${i + 1}</td>
                  <td><span class="badge badge-success">${escHtml(r.state)}</span></td>
                  <td>${escHtml(r.sync_state)}</td>
                  <td>${escHtml(r.sent_lsn || '')}</td>
                  <td>${escHtml(r.replay_lsn || '')}</td>
                </tr>
              `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    ${(() => {
      const pg = cs.polyglot || {};
      const mg = pg.mongodb || {};
      const mn = pg.minio || {};
      const dd = pg.dedup || {};
      return `
        <div class="card" style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <h3 style="margin:0;font-size:15.5px;">Tầng Dữ liệu Phi cấu trúc &amp; Hợp nhất (MongoDB 7 + MinIO S3 + SHA-256)</h3>
            <span class="badge ${mg.online && mn.online ? 'badge-success' : 'badge-warning'}">${mg.online && mn.online ? 'Polyglot Hợp nhất Sẵn sàng' : 'Chưa đầy đủ'}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;">
            <div class="polyglot-card" data-engine="mongodb" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid ${mg.online ? 'var(--success)' : 'var(--error)'};">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">MongoDB 7 · :27017</span>
                <span class="badge ${mg.online ? 'badge-success' : 'badge-crimson'}">${mg.online ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
              <div class="muted" style="font-size:12px;">DB: <strong>${escHtml(mg.database || 'techcore_docs')}</strong> · Hồ sơ nhật ký: <strong>${mg.recordCount ?? 0}</strong> · Media Meta: <strong>${mg.mediaAssetCount ?? 0}</strong></div>
              <div class="mono muted" style="font-size:11px;margin-top:4px;">Indexes: ${escHtml((mg.indexes || []).filter(x => x !== '_id_').slice(0, 6).join(', ') || 'unstructured_fts_idx')}</div>
            </div>
            <div class="polyglot-card" data-engine="minio" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid ${mn.online ? 'var(--success)' : 'var(--error)'};">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">MinIO S3 · :9000</span>
                <span class="badge ${mn.online ? 'badge-success' : 'badge-crimson'}">${mn.online ? 'ONLINE' : 'OFFLINE'}</span>
              </div>
              <div class="muted" style="font-size:12px;">Bucket: <strong>${escHtml(mn.bucket || 'techcore-media')}</strong> · Objects: <strong>${mn.objectCount ?? 0}</strong> · Dung lượng: <strong>${Math.round((mn.totalBytes || 0) / 1024)} KB</strong></div>
              <div class="mono muted" style="font-size:11px;margin-top:4px;">Console UI: :${mn.consolePort || 9001} · Hash Index: media_registry(sha256)</div>
            </div>
            <div class="polyglot-card" data-engine="hashing" style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);border-left:4px solid var(--brand-navy);">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span class="mono fw-700">SHA-256 Content Deduplication</span>
                <span class="badge badge-info">HASH INDEX</span>
              </div>
              <div class="muted" style="font-size:12px;">File vật lý duy nhất: <strong>${dd.uniqueObjects ?? 0}</strong> · Tổng liên kết: <strong>${dd.totalReferences ?? 0}</strong></div>
              <div class="muted" style="font-size:11.5px;margin-top:4px;">Đã chống lưu trùng: <strong>${dd.savedDuplicates ?? 0}</strong> lượt upload trùng nội dung</div>
            </div>
          </div>
        </div>
      `;
    })()}

    ${(() => {
      const rt = state.clusterRoutines;
      const rtRes = state.clusterRoutineResult;
      const trgs = (rt && Array.isArray(rt.triggers)) ? rt.triggers : [];
      const procs = (rt && Array.isArray(rt.procedures)) ? rt.procedures : [];
      const logs = (rt && Array.isArray(rt.auditLogs)) ? rt.auditLogs : [];
      return `
        <div class="card" id="cluster-routines-card" style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div>
              <h3 style="margin:0;font-size:15.5px;">Triggers &amp; Stored Procedures trực tiếp trên Cụm PostgreSQL 16</h3>
              <div class="muted" style="font-size:12px;">Truy vấn trực tiếp từ <code>pg_trigger</code> &amp; <code>pg_proc</code> trên <code>pg-hq</code> và 5 shard <code>pg-cn1..5</code></div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" data-routine="upgrade_tiers" class="btn btn-primary btn-sm cluster-routine-btn">Chạy SP Nâng hạng KH</button>
              <button type="button" data-routine="build_pc_bom" class="btn btn-navy btn-sm cluster-routine-btn">Chạy SP Build PC BOM</button>
              <button type="button" data-routine="guard_inventory" class="btn btn-outline btn-sm cluster-routine-btn">Test Trigger Tồn kho âm</button>
            </div>
          </div>

          ${rtRes ? `
            <div id="cluster-routine-output" style="padding:12px;border-radius:10px;background:var(--surface-low);border:1px solid var(--border);display:flex;flex-direction:column;gap:6px;">
              <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <strong style="font-size:13px;color:var(--primary);">${escHtml(rtRes.routine || '')}</strong>
                <span class="badge badge-info">${escHtml(rtRes.node || '')}</span>
              </div>
              <div class="mono" style="font-size:12px;color:var(--tertiary);">${escHtml(rtRes.sql || '')}</div>
              <div style="font-size:12.5px;">${escHtml(rtRes.message || '')}</div>
              <div class="mono" style="font-size:11.5px;max-height:140px;overflow:auto;background:var(--surface);padding:8px;border-radius:6px;border:1px solid var(--border);">${escHtml(JSON.stringify(rtRes.rows || [], null, 2))}</div>
            </div>
          ` : ''}

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;">
            <div style="min-width:0;">
              <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Stored Procedures đã cài (${procs.length})</div>
              <div class="table-wrap table-navy">
                <table>
                  <thead><tr><th>Node</th><th>Stored Procedure</th><th>Tham số</th></tr></thead>
                  <tbody>
                    ${procs.length ? procs.map(p => `<tr><td class="mono">${escHtml(p.node)}</td><td class="mono fw-600" style="color:var(--tertiary);">${escHtml(p.name)}</td><td class="mono muted" style="font-size:11.5px;white-space:normal;">${escHtml(p.args || '—')}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">Đang tải từ PostgreSQL...</td></tr>'}
                  </tbody>
                </table>
              </div>
            </div>
            <div style="min-width:0;">
              <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Database Triggers đang kích hoạt (${trgs.length})</div>
              <div class="table-wrap table-navy">
                <table>
                  <thead><tr><th>Node</th><th>Trigger</th><th>Bảng</th></tr></thead>
                  <tbody>
                    ${trgs.length ? trgs.map(t => `<tr><td class="mono">${escHtml(t.node)}</td><td class="mono fw-600" style="color:var(--primary);">${escHtml(t.name)}</td><td class="mono">${escHtml(t.table_name)}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">Đang tải từ PostgreSQL...</td></tr>'}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div>
            <div class="fw-600" style="font-size:13px;margin-bottom:6px;">Nhật ký Audit tự động từ Triggers (<code>hq_audit_logs</code> &amp; <code>shard_audit_logs</code>)</div>
            <div class="table-wrap table-navy">
              <table>
                <thead><tr><th>Node</th><th>Bảng</th><th>Mã thực thể</th><th>Sự kiện Trigger</th><th>Chi tiết JSONB</th></tr></thead>
                <tbody class="tabular">
                  ${logs.length ? logs.slice(0, 8).map(l => `<tr><td class="mono">${escHtml(l.node)}</td><td class="mono">${escHtml(l.table)}</td><td class="mono fw-600">${escHtml(l.entityId)}</td><td><span class="badge badge-info">${escHtml(l.action)}</span></td><td class="mono muted" style="font-size:11.5px;white-space:normal;">${escHtml(JSON.stringify(l.detail))}</td></tr>`).join('') : '<tr><td colspan="5" class="muted">Chưa có bản ghi audit.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    })()}
  `;
}

function renderUnified() {
  const data = state.unifiedResults;
  const rows = (data && Array.isArray(data.results)) ? data.results : [];
  const chips = ['FurMark', 'rè quạt', '3d-vcache', 'di-day-trang', 'ram-b2', 'RTX 5070'];

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <div>
          <h2 style="margin:0 0 4px;font-size:17px;">Tra cứu Hợp nhất Dữ liệu Cấu trúc &amp; Phi cấu trúc</h2>
          <div class="muted" style="font-size:12.5px;">
            Gõ từ khóa tự do trong nhật ký Build PC / chẩn đoán RMA, <strong>tag kỹ thuật</strong>, tên/SKU sản phẩm hoặc mã <strong>SHA-256</strong> của ảnh để truy vấn đồng thời <strong>MongoDB ($text)</strong> + <strong>MinIO (S3)</strong> + <strong>PostgreSQL (6 nodes)</strong>.
          </div>
        </div>
        <span class="badge badge-info">Federated Polyglot Search</span>
      </div>

      <form id="unified-search-form" style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="unified-search-input" type="search" class="text-input" style="flex:1 1 280px;" value="${escHtml(state.unifiedQuery)}" placeholder="VD: FurMark, rè quạt, đi dây trắng, ram-b2, hoặc prefix SHA-256..." />
        <select id="unified-type-sel" class="select-input" style="width:auto;">
          <option value="ALL" ${state.unifiedEntityType === 'ALL' ? 'selected' : ''}>Tất cả đối tượng</option>
          <option value="order" ${state.unifiedEntityType === 'order' ? 'selected' : ''}>Đơn hàng &amp; Build PC</option>
          <option value="warranty" ${state.unifiedEntityType === 'warranty' ? 'selected' : ''}>Bảo hành RMA</option>
          <option value="product" ${state.unifiedEntityType === 'product' ? 'selected' : ''}>Sản phẩm / Linh kiện</option>
        </select>
        <button id="unified-search-btn" type="submit" class="btn btn-primary btn-sm">Tra cứu hợp nhất</button>
      </form>

      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
        <span class="muted" style="font-size:12px;">Gợi ý nhanh:</span>
        ${chips.map(c => `<button type="button" data-uq="${escHtml(c)}" class="btn btn-outline btn-sm unified-chip" style="padding:3px 10px;font-size:12px;">${escHtml(c)}</button>`).join('')}
        <button type="button" data-uq="" class="btn btn-outline btn-sm unified-chip" style="padding:3px 10px;font-size:12px;">Tất cả hồ sơ</button>
      </div>
    </div>

    ${state.unifiedLoading ? `
      <div class="card muted text-center" style="padding:28px;">Đang truy vấn hợp nhất trên PostgreSQL 6 nodes, MongoDB và MinIO...</div>
    ` : !data ? `
      <div class="card muted text-center" style="padding:28px;">Đang tải dữ liệu hợp nhất từ Backend...</div>
    ` : rows.length === 0 ? `
      <div class="card muted text-center" style="padding:28px;">Không tìm thấy hồ sơ cấu trúc/phi cấu trúc nào khớp từ khóa "${escHtml(state.unifiedQuery)}".</div>
    ` : `
      <div style="display:flex;flex-direction:column;gap:12px;">
        ${rows.map(r => {
          const st = r.structured || {};
          const un = r.unstructured;
          const media = Array.isArray(r.media) ? r.media : [];
          const typeLabel = r.entityType === 'order' ? 'Đơn hàng' : (r.entityType === 'warranty' ? 'Bảo hành RMA' : 'Sản phẩm');
          const typeBadge = r.entityType === 'order' ? 'badge-navy' : (r.entityType === 'warranty' ? 'badge-warning' : 'badge-crimson');
          return `
            <article class="card unified-result-card" data-eid="${escHtml(r.entityId)}" style="display:flex;flex-direction:column;gap:10px;">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;">
                <div>
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span class="badge ${typeBadge}">${typeLabel}</span>
                    <span class="mono fw-700" style="color:var(--tertiary);">${escHtml(r.entityId)}</span>
                    <span class="badge badge-neutral">${branchCode(r.branch)}</span>
                  </div>
                  <h3 style="margin:6px 0 0;font-size:15.5px;">${escHtml(r.title)}</h3>
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  ${(r.matchSources || []).map(src => `<span class="badge badge-success" style="font-size:11px;">${escHtml(src)}</span>`).join('')}
                </div>
              </div>

              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;">
                <div style="padding:10px 12px;border-radius:8px;background:var(--surface-low);border:1px solid var(--border);font-size:12.5px;">
                  <div class="fw-600" style="margin-bottom:4px;color:var(--brand-navy);">Dữ liệu Có cấu trúc (PostgreSQL 3NF)</div>
                  ${r.entityType === 'order' ? `
                    <div>Khách: <strong>${escHtml(st.customerName || '-')}</strong> · Loại: ${escHtml(st.orderType || '-')}</div>
                    <div>Trạng thái: <span class="badge badge-info">${escHtml(st.status || '-')}</span> · Tổng: <strong style="color:var(--primary);">${fmtVND(st.total || 0)}</strong></div>
                    ${st.shardNode ? `<div class="mono muted" style="font-size:11px;margin-top:4px;">Shard: ${escHtml(st.shardNode)}</div>` : ''}
                  ` : r.entityType === 'warranty' ? `
                    <div>Serial: <span class="mono fw-600">${escHtml(st.serial || '-')}</span> · Khách: <strong>${escHtml(st.customerName || '-')}</strong></div>
                    <div>Lỗi: ${escHtml(st.issue || '-')} · <span class="badge badge-warning">${escHtml(st.status || '-')}</span></div>
                  ` : `
                    <div>SKU: <span class="mono fw-600">${escHtml(st.sku || r.entityId)}</span> · Hãng: ${escHtml(st.brand || '-')}</div>
                    <div>Giá: <strong style="color:var(--primary);">${fmtVND(st.price || 0)}</strong> · Tồn toàn chuỗi: <strong>${st.totalStock ?? 0} SP</strong></div>
                  `}
                </div>

                <div style="padding:10px 12px;border-radius:8px;background:var(--surface-low);border:1px solid var(--border);font-size:12.5px;">
                  <div class="fw-600" style="margin-bottom:4px;color:var(--success);">Tài liệu &amp; Nhật ký Phi cấu trúc (MongoDB)</div>
                  ${un ? `
                    <div><strong>${escHtml(un.summary || '')}</strong></div>
                    ${un.notes ? `<div class="muted" style="margin-top:3px;line-height:1.4;">${escHtml(un.notes)}</div>` : ''}
                    ${(un.tags && un.tags.length) ? `<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:6px;">${un.tags.map(t => `<span class="badge badge-neutral mono" style="font-size:10.5px;">#${escHtml(t)}</span>`).join('')}</div>` : ''}
                  ` : `<div class="muted">Chưa có ghi chú MongoDB cho bản ghi này.</div>`}
                </div>
              </div>

              ${media.length ? `
                <div style="padding:10px 12px;border-radius:8px;background:var(--surface-low);border:1px dashed var(--border);">
                  <div class="fw-600" style="font-size:12px;margin-bottom:6px;">Đối tượng Nhị phân MinIO S3 (${media.length} tệp · SHA-256)</div>
                  <div style="display:flex;flex-wrap:wrap;gap:10px;">
                    ${media.map(m => `
                      <div style="display:flex;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;background:var(--surface-card);">
                        <img src="${escHtml(m.url)}" alt="${escHtml(m.caption || m.objectKey)}" style="width:48px;height:48px;object-fit:cover;border-radius:6px;" />
                        <div style="font-size:11px;">
                          <div class="fw-600">${escHtml(m.caption || m.filename || 'Media Object')}</div>
                          <div class="mono muted">SHA256: ${escHtml((m.sha256 || '').slice(0, 16))}…</div>
                        </div>
                      </div>
                    `).join('')}
                  </div>
                </div>
              ` : ''}
            </article>
          `;
        }).join('')}
      </div>
    `}
  `;
}

function renderPartners() {
  const q = state.searchPartner.trim().toLowerCase();
  const canManageSup = canPerform('manage-suppliers');
  if (!canManageSup) state.partnerSubTab = 'customers';
  const isCust = state.partnerSubTab === 'customers';
  const custRows = CUSTOMERS.filter(c => !q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.phone.includes(q));
  const suppRows = SUPPLIERS.filter(s => !q || s.id.toLowerCase().includes(q) || s.name.toLowerCase().includes(q) || s.taxCode.includes(q));
  const scopedPOs = state.branch === 'ALL' ? PURCHASE_ORDERS : PURCHASE_ORDERS.filter(p => p.branch === state.branch);
  const canDelCust = canPerform('delete-customers');
  const canImport = canPerform('import-stock');

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <button data-sub="customers" type="button" class="btn btn-sm partner-sub-btn ${isCust ? 'btn-primary' : 'btn-outline'}">Khách hàng (${CUSTOMERS.length})</button>
          ${canManageSup ? `<button data-sub="suppliers" type="button" class="btn btn-sm partner-sub-btn ${!isCust ? 'btn-primary' : 'btn-outline'}">Nhà cung cấp &amp; Nhập kho (${SUPPLIERS.length})</button>` : ''}
          <input id="partner-search" type="search" class="text-input" style="max-width:260px;" value="${escHtml(state.searchPartner)}" placeholder="${isCust ? 'Tìm tên, SĐT, mã KH...' : 'Tìm tên NCC, mã số thuế...'}" />
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          ${isCust
            ? `<button id="add-customer-btn" type="button" class="btn btn-primary btn-sm">+ Thêm khách hàng</button>`
            : `${canManageSup ? `<button id="add-supplier-btn" type="button" class="btn btn-outline btn-sm">+ Thêm nhà cung cấp</button>` : ''}${canImport ? `<button id="open-import-btn" type="button" class="btn btn-primary btn-sm">+ Tạo phiếu nhập kho</button>` : ''}`
          }
        </div>
      </div>

      ${isCust ? `
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã KH</th><th>Họ tên khách hàng</th><th>Số điện thoại</th><th>Email</th><th>Hạng thành viên</th><th class="text-center">Số đơn</th><th class="text-right">Tổng chi tiêu</th><th class="text-right">Thao tác</th></tr>
            </thead>
            <tbody class="tabular">
              ${custRows.map(c => {
                const cOrders = ORDERS.filter(o => o.customerId === c.id && o.status !== 'Đã hủy');
                const spent = cOrders.reduce((sum, o) => sum + orderTotal(o), 0);
                return `
                  <tr>
                    <td class="mono muted">${c.id}</td>
                    <td class="fw-600">${c.name}</td>
                    <td>${c.phone}</td>
                    <td class="muted">${c.email}</td>
                    <td><span class="badge ${c.tier.includes('VIP') || c.tier === 'Vàng' || c.tier === 'Kim Cương' ? 'badge-crimson' : 'badge-neutral'}">${c.tier}</span></td>
                    <td class="text-center fw-600">${cOrders.length}</td>
                    <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(spent)}</td>
                    <td class="text-right">
                      <div style="display:inline-flex;gap:4px;">
                        <button data-edit-cust="${c.id}" type="button" class="icon-btn edit-cust-btn" title="Sửa khách hàng" aria-label="Sửa khách hàng"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                        ${canDelCust ? `<button data-del-cust="${c.id}" type="button" class="icon-btn del-cust-btn" title="Xóa khách hàng" aria-label="Xóa khách hàng" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>` : ''}
                      </div>
                    </td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      ` : `
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã NCC</th><th>Tên nhà cung cấp</th><th>Mã số thuế</th><th>SĐT &amp; Email</th><th>Địa chỉ kho</th>${canManageSup ? '<th class="text-right">Thao tác</th>' : ''}</tr>
            </thead>
            <tbody>
              ${suppRows.map(s => `
                <tr>
                  <td class="mono muted">${s.id}</td>
                  <td class="fw-600">${s.name}</td>
                  <td class="mono">${s.taxCode}</td>
                  <td><div>${s.phone}</div><div class="muted">${s.email}</div></td>
                  <td class="muted">${s.address}</td>
                  ${canManageSup ? `
                    <td class="text-right">
                      <div style="display:inline-flex;gap:4px;">
                        <button data-edit-sup="${s.id}" type="button" class="icon-btn edit-sup-btn" title="Sửa nhà cung cấp" aria-label="Sửa nhà cung cấp"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                        <button data-del-sup="${s.id}" type="button" class="icon-btn del-sup-btn" title="Xóa nhà cung cấp" aria-label="Xóa nhà cung cấp" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>
                      </div>
                    </td>
                  ` : ''}
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;padding-top:6px;">
          <h3 style="margin:0;font-size:15px;font-weight:600;">Lịch sử Phiếu nhập kho (PhieuNhapKho)</h3>
          <span class="muted">${scopedPOs.length} phiếu gần đây</span>
        </div>
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã PN</th><th>Chi nhánh nhập</th><th>Nhà cung cấp</th><th>Linh kiện nhập</th><th>Ngày nhập</th><th class="text-right">Tổng giá trị</th></tr>
            </thead>
            <tbody class="tabular">
              ${scopedPOs.map(po => {
                const sup = findSupplier(po.supplierId);
                const total = po.items.reduce((s, i) => s + i.qty * i.cost, 0);
                return `
                  <tr>
                    <td class="mono fw-600">${po.id}</td>
                    <td>${branchCode(po.branch)}</td>
                    <td class="fw-600">${sup ? sup.name : po.supplierId}</td>
                    <td>${po.items.map(i => `${findProduct(i.sku)?.name || i.sku} (x${i.qty})`).join(', ')}</td>
                    <td class="muted">${po.date}</td>
                    <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(total)}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      `}
    </div>
  `;
}

function renderBranches() {
  const scopedStaff = state.branch === 'ALL' ? STAFF : STAFF.filter(s => s.branch === state.branch);
  const canManageBr = canPerform('manage-branches');
  return `
    <div class="grid-2">
      ${BRANCHES.map(b => {
        const rev = getLiveRevenueSeries(b.id).totalTr;
        const liveStaffCnt = STAFF.filter(s => s.branch === b.id).length;
        return `
          <div class="card" style="${state.branch === b.id ? 'border-color: var(--brand-crimson);' : ''}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <span class="mono fw-600" style="color:var(--primary);">${b.code}</span>
              <div style="display:inline-flex;align-items:center;gap:6px;">
                <span class="badge ${b.status === 'Hoạt động' ? 'badge-success' : (b.status === 'Tạm đóng' ? 'badge-crimson' : 'badge-warning')}">${b.status}</span>
                ${canManageBr ? `<button data-edit-branch="${b.id}" type="button" class="btn btn-outline btn-sm edit-branch-btn">Sửa</button>` : ''}
              </div>
            </div>
            <div class="fw-600" style="font-size:16px;margin-top:6px;">Showroom ${b.name}</div>
            <div class="muted" style="margin-bottom:12px;">${b.address}</div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding-top:10px;border-top:1px solid var(--border);font-size:12.5px;">
              <div><div class="muted">Quản lý</div><div class="fw-600">${b.manager}</div></div>
              <div><div class="muted">Nhân sự</div><div class="fw-600 tabular">${Math.max(b.staffCount, liveStaffCnt)} người</div></div>
              <div><div class="muted">DT tuần</div><div class="fw-600 tabular" style="color:var(--primary);">${fmtTrieu(rev)}</div></div>
            </div>
          </div>
        `;
      }).join('')}
    </div>

    <div class="card card-flush">
      <div class="card-head-navy" style="gap:10px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:16px;font-weight:600;">Danh sách Nhân sự &amp; Kỹ thuật viên (${branchName(state.branch)})</h2>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="mono" style="font-size:12px;color:#CBD5E1;">${scopedStaff.length} nhân sự</span>
          ${canManageBr ? `<button id="add-staff-btn" type="button" class="btn btn-primary btn-sm">+ Thêm nhân sự</button>` : ''}
        </div>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0;">
        <table>
          <thead>
            <tr><th>Mã NV</th><th>Họ và tên</th><th>Chức vụ</th><th>Chi nhánh</th><th>Ca làm việc</th><th class="text-right">Hiệu suất</th>${canManageBr ? '<th class="text-right">Thao tác</th>' : ''}</tr>
          </thead>
          <tbody>
            ${scopedStaff.map(s => `
              <tr>
                <td class="mono muted">${s.id}</td>
                <td><div class="fw-600">${s.name} ${s.hasAccount ? '<span class="badge badge-success" style="font-size:10.5px;">Có TK</span>' : ''}</div><div class="muted" style="font-size:11.5px;">${s.email || ''}</div></td>
                <td>${s.role}</td>
                <td>${branchCode(s.branch)}</td>
                <td class="muted">${s.shift}</td>
                <td class="text-right fw-600" style="color:var(--success);">${s.performance}</td>
                ${canManageBr ? `
                  <td class="text-right">
                    <div style="display:inline-flex;gap:4px;">
                      <button data-edit-staff="${s.id}" type="button" class="icon-btn edit-staff-btn" title="Sửa nhân sự" aria-label="Sửa nhân sự"><span class="material-symbols-outlined" style="font-size:17px;">edit</span></button>
                      <button data-del-staff="${s.id}" type="button" class="icon-btn del-staff-btn" title="Xóa nhân sự" aria-label="Xóa nhân sự" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>
                    </div>
                  </td>
                ` : ''}
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderWarranty() {
  const q = state.searchWarranty.trim().toLowerCase();
  const filtered = WARRANTIES.filter(w => {
    const info = lookupSerialInfo(w.serial);
    const cust = findCustomer(w.customerId);
    const matchBranch = state.branch === 'ALL' || w.branch === state.branch;
    const matchQ = !q || w.serial.toLowerCase().includes(q) || w.id.toLowerCase().includes(q) ||
      (cust && (cust.name.toLowerCase().includes(q) || cust.phone.includes(q))) ||
      (info && info.product && info.product.name.toLowerCase().includes(q));
    return matchBranch && matchQ;
  });

  const soldSerials = SERIALS.filter(s => s.status === 'DaBan' || s.status === 'BaoHanh');
  const canDelRma = canPerform('delete-warranty');
  const rmaStatuses = ['Đang kiểm tra', 'Gửi hãng', 'Đã đổi mới', 'Đã trả khách'];

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <input id="rma-search" type="search" class="text-input" style="max-width:340px;" value="${escHtml(state.searchWarranty)}" placeholder="Tra cứu mã RMA, Serial, SĐT khách, linh kiện..." />
        </div>
        <button id="new-rma-btn" type="button" class="btn btn-primary btn-sm">+ Tiếp nhận bảo hành (Tra cứu Serial)</button>
      </div>

      <div class="muted">
        Serial đã xuất bán có thể thử tra cứu ngay: ${soldSerials.slice(0, 4).map(s => `<span class="mono fw-600" style="color:var(--tertiary);">${s.serial}</span>`).join(' · ')}
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr><th>Mã RMA</th><th>Serial Number</th><th>Linh kiện (JOIN SP) &amp; Lỗi</th><th>Khách hàng (JOIN KH)</th><th>CN tiếp nhận</th><th>Hạn BH</th><th>Tiến độ</th><th class="text-right">Hồ sơ &amp; Thao tác</th></tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="8" class="text-center muted" style="padding:28px;">Không tìm thấy phiếu bảo hành khớp từ khóa.</td></tr>` : filtered.map(w => {
              const sInfo = lookupSerialInfo(w.serial);
              const cust = findCustomer(w.customerId);
              return `
                <tr>
                  <td class="mono fw-600">${w.id}</td>
                  <td class="mono">${w.serial}</td>
                  <td><div class="fw-600">${sInfo?.product?.name || w.serial}</div><div class="muted">${w.issue}</div></td>
                  <td><div class="fw-600">${cust ? cust.name : w.customerId}</div><div class="muted">${cust ? cust.phone : ''}</div></td>
                  <td>${branchCode(w.branch)}</td>
                  <td>${sInfo?.warrantyEnd || '-'}</td>
                  <td>
                    <select data-rma-id="${w.id}" class="select-input rma-status-sel" style="min-width:140px;padding:4px 8px;font-size:12px;">
                      ${rmaStatuses.map(st => `<option value="${st}" ${w.status === st ? 'selected' : ''}>${st}</option>`).join('')}
                    </select>
                  </td>
                  <td class="text-right">
                    <div style="display:inline-flex;align-items:center;gap:6px;">
                      <button data-rma-detail="${w.id}" type="button" class="btn btn-outline btn-sm view-rma-detail-btn">Hồ sơ &amp; Phiếu BH</button>
                      ${canDelRma ? `<button data-del-rma="${w.id}" type="button" class="icon-btn del-rma-btn" title="Xóa phiếu RMA" aria-label="Xóa phiếu RMA" style="border-color:transparent;color:var(--outline);"><span class="material-symbols-outlined" style="font-size:18px;">delete</span></button>` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

// =============================================================================
// Modals (Transfer, POS, Import, Add Customer, Add Product, Stock/Serial, Order, RMA)
// =============================================================================

function openTransferModal() {
  if (!canPerform('transfer-stock')) {
    showToast('Vai trò hiện tại không có quyền điều chuyển kho!', 'error');
    return;
  }
  openModal('Điều chuyển kho liên chi nhánh (sp_DieuChuyenKho)', `
    <form id="transfer-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh xuất kho</label><select name="from" class="select-input">${BRANCHES.map(b => `<option value="${b.id}">${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Chi nhánh nhận hàng</label><select name="to" class="select-input">${BRANCHES.map((b, i) => `<option value="${b.id}" ${i === 3 ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Linh kiện điều chuyển</label><select name="sku" class="select-input" data-search="Gõ mã SKU hoặc tên linh kiện để tìm...">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Số lượng</label><input name="qty" type="number" min="1" max="50" value="2" class="text-input" /></div>
      </div>
      <div class="field-group">
        <label class="field-label">Trạng thái ban đầu</label>
        <select name="initStatus" class="select-input">
          <option value="Đang vận chuyển">Đang vận chuyển (Xuất kho đi, chờ chi nhánh nhận bấm Nhận hàng)</option>
          <option value="Đã nhập kho">Đã nhập kho ngay (Hoàn tất 2 đầu)</option>
        </select>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xác nhận điều chuyển</button>
      </div>
    </form>
  `);
  document.getElementById('transfer-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const from = fd.get('from'), to = fd.get('to'), sku = fd.get('sku');
    const initStatus = fd.get('initStatus') || 'Đang vận chuyển';
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    if (from === to) { showToast('Chi nhánh xuất và nhận phải khác nhau!', 'error'); return; }
    if (getStock(sku, from) < qty) { showToast(`Kho ${branchCode(from)} chỉ còn ${getStock(sku, from)} SP!`, 'error'); return; }
    INVENTORY[sku][from] -= qty;
    if (initStatus === 'Đã nhập kho') {
      INVENTORY[sku][to] = (INVENTORY[sku][to] || 0) + qty;
    }
    let moved = 0;
    for (const s of SERIALS) {
      if (s.sku === sku && s.branch === from && s.status === 'TrongKho' && moved < qty) {
        if (initStatus === 'Đã nhập kho') s.branch = to;
        else s.status = 'DangChuyen';
        moved++;
      }
    }
    TRANSFERS.unshift({ id: 'DC-1128-' + (TRANSFERS.length + 10), from, to, sku, qty, time: 'Vừa xong', status: initStatus });
    pushToBridge();
    closeModal(); render(); showToast(`Đã điều chuyển ${qty} ${sku} từ ${branchCode(from)} → ${branchCode(to)} (${initStatus})`);
  };
}

function openPOSModal() {
  if (!canPerform('create-pos')) {
    showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền tạo đơn POS!`, 'error');
    return;
  }
  const allowedBrs = getAllowedBranchesForUser();
  const branchOpts = BRANCHES.filter(b => allowedBrs.includes(b.id));
  const defaultBranch = allowedBrs.includes(state.branch) ? state.branch : (branchOpts[0]?.id || 'HCM01');
  const posLines = [{ sku: PRODUCTS[0]?.sku || 'GPU-NV4070S', qty: 1 }];

  openModal('Tạo đơn bán hàng / Build PC (sp_TaoDonBanHang)', `
    <form id="pos-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh bán (MaCN)</label><select id="pos-branch-sel" name="branch" class="select-input">${branchOpts.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Loại đơn</label><select name="orderType" class="select-input"><option>Bán lẻ</option><option>Build PC</option><option>Doanh nghiệp</option></select></div>
      </div>

      <div style="padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);display:flex;flex-direction:column;gap:10px;">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="fw-600" style="font-size:13px;">Thông tin khách hàng</span>
            <span id="pos-cust-badge" class="badge badge-neutral">Khách mới (mặc định)</span>
            <button id="pos-reset-cust-btn" type="button" class="btn btn-outline btn-sm hidden">Nhập khách mới</button>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex:1;justify-content:flex-end;min-width:220px;">
            <input id="pos-cust-query" type="text" class="text-input" style="max-width:190px;padding:6px 8px;font-size:12px;" placeholder="SĐT, tên hoặc mã KH..." />
            <button id="pos-find-cust-btn" type="button" class="btn btn-outline btn-sm">Tìm khách hàng</button>
          </div>
        </div>
        <div id="pos-cust-results" class="hidden" style="display:flex;flex-direction:column;gap:6px;"></div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Họ tên khách hàng *</label><input id="pos-cust-name" name="custName" required placeholder="VD: Trần Anh Khoa" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Số điện thoại *</label><input id="pos-cust-phone" name="custPhone" required placeholder="09xx xxx xxx" class="text-input" /></div>
        </div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Email</label><input id="pos-cust-email" name="custEmail" type="email" placeholder="email@domain.com" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Hạng thành viên</label><select id="pos-cust-tier" name="custTier" class="select-input"><option>Thành viên</option><option>Bạc</option><option>Vàng</option><option>VIP / Doanh nghiệp</option></select></div>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface-low);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span class="fw-600" style="font-size:13px;">Danh sách linh kiện xuất bán</span>
          <button id="pos-add-line-btn" type="button" class="btn btn-outline btn-sm">+ Thêm sản phẩm</button>
        </div>
        <div id="pos-lines-wrap" style="display:flex;flex-direction:column;gap:8px;"></div>
        <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--border);padding-top:8px;">
          <span class="muted">Tạm tính hóa đơn POS</span>
          <span id="pos-live-total" class="fw-600 tabular" style="font-size:16px;color:var(--primary);">0₫</span>
        </div>
      </div>

      <div class="field-group"><label class="field-label">Thanh toán</label><select name="paymentMethod" class="select-input"><option>Chuyển khoản</option><option>Tiền mặt</option><option>Thẻ / Trả góp</option></select></div>

      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xuất hóa đơn &amp; Cấp Serial</button>
      </div>
    </form>
  `);

  const branchSel = document.getElementById('pos-branch-sel');
  const linesWrap = document.getElementById('pos-lines-wrap');
  const liveTotalEl = document.getElementById('pos-live-total');

  const renderPosLines = () => {
    const brId = branchSel.value;
    linesWrap.innerHTML = posLines.map((ln, idx) => {
      const avail = getStock(ln.sku, brId);
      return `
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <select data-pos-sku="${idx}" class="select-input pos-line-sku" data-search="Gõ tên sản phẩm để tìm..." style="flex:1 1 220px;">
            ${PRODUCTS.map(p => `<option value="${p.sku}" ${p.sku === ln.sku ? 'selected' : ''}>${p.name} (${fmtVND(p.price)} · Tồn ${getStock(p.sku, brId)})</option>`).join('')}
          </select>
          <input data-pos-qty="${idx}" type="number" min="1" max="${Math.max(1, avail)}" value="${ln.qty}" class="text-input tabular pos-line-qty" style="width:72px;" />
          ${posLines.length > 1 ? `<button type="button" data-pos-rm="${idx}" class="icon-btn pos-rm-line" aria-label="Xóa dòng" style="color:var(--primary);">&times;</button>` : ''}
        </div>
      `;
    }).join('');
    const total = posLines.reduce((s, ln) => s + (findProduct(ln.sku)?.price || 0) * (ln.qty || 1), 0);
    liveTotalEl.textContent = fmtVND(total);

    linesWrap.querySelectorAll('.pos-line-sku').forEach(el => {
      el.onchange = () => { posLines[Number(el.dataset.posSku)].sku = el.value; renderPosLines(); };
    });
    linesWrap.querySelectorAll('.pos-line-qty').forEach(el => {
      el.oninput = () => { posLines[Number(el.dataset.posQty)].qty = Math.max(1, parseInt(el.value, 10) || 1); liveTotalEl.textContent = fmtVND(posLines.reduce((s, ln) => s + (findProduct(ln.sku)?.price || 0) * ln.qty, 0)); };
    });
    linesWrap.querySelectorAll('.pos-rm-line').forEach(btn => {
      btn.onclick = () => { posLines.splice(Number(btn.dataset.posRm), 1); renderPosLines(); };
    });
  };
  branchSel.onchange = renderPosLines;
  document.getElementById('pos-add-line-btn').onclick = () => {
    const unused = PRODUCTS.find(p => !posLines.some(l => l.sku === p.sku)) || PRODUCTS[0];
    posLines.push({ sku: unused.sku, qty: 1 });
    renderPosLines();
  };
  renderPosLines();

  let selectedCustomerId = null;
  const queryEl = document.getElementById('pos-cust-query');
  const resultsEl = document.getElementById('pos-cust-results');
  const badgeEl = document.getElementById('pos-cust-badge');
  const resetBtn = document.getElementById('pos-reset-cust-btn');
  const nameEl = document.getElementById('pos-cust-name');
  const phoneEl = document.getElementById('pos-cust-phone');
  const emailEl = document.getElementById('pos-cust-email');
  const tierEl = document.getElementById('pos-cust-tier');

  const applyCustomer = (c) => {
    selectedCustomerId = c.id;
    nameEl.value = c.name;
    phoneEl.value = c.phone;
    emailEl.value = c.email === '-' ? '' : (c.email || '');
    tierEl.value = c.tier;
    badgeEl.textContent = `Khách hàng cũ · ${c.id}`;
    badgeEl.className = 'badge badge-success';
    resetBtn.classList.remove('hidden');
    resultsEl.classList.add('hidden');
    resultsEl.innerHTML = '';
  };

  resetBtn.onclick = () => {
    selectedCustomerId = null;
    nameEl.value = ''; phoneEl.value = ''; emailEl.value = ''; tierEl.value = 'Thành viên';
    badgeEl.textContent = 'Khách mới (mặc định)';
    badgeEl.className = 'badge badge-neutral';
    resetBtn.classList.add('hidden');
  };

  const runCustomerSearch = () => {
    const q = queryEl.value.trim().toLowerCase();
    const normQ = q.replace(/\s+/g, '');
    const matches = CUSTOMERS.filter(c =>
      !q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.phone.replace(/\s+/g, '').includes(normQ)
    );
    resultsEl.classList.remove('hidden');
    if (matches.length === 0) {
      resultsEl.innerHTML = `<div class="muted" style="padding:6px 8px;background:var(--surface);border:1px solid var(--border);border-radius:6px;">Không tìm thấy khách cũ — vui lòng nhập mới bên dưới.</div>`;
      return;
    }
    if (matches.length === 1 && q) {
      applyCustomer(matches[0]);
      showToast(`Đã chọn khách hàng cũ ${matches[0].name} (${matches[0].id})`);
      return;
    }
    resultsEl.innerHTML = matches.slice(0, 5).map(c => `
      <button type="button" data-cid="${c.id}" class="pos-pick-cust btn btn-outline btn-sm" style="justify-content:space-between;width:100%;">
        <span><span class="fw-600">${c.name}</span> · <span class="muted">${c.phone}</span></span>
        <span class="badge badge-info">${c.id} · ${c.tier}</span>
      </button>
    `).join('');
    resultsEl.querySelectorAll('.pos-pick-cust').forEach(btn => {
      btn.onclick = () => { const picked = findCustomer(btn.dataset.cid); if (picked) applyCustomer(picked); };
    });
  };

  document.getElementById('pos-find-cust-btn').onclick = runCustomerSearch;
  queryEl.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); runCustomerSearch(); } };

  document.getElementById('pos-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const branch = fd.get('branch');

    const groupedQty = {};
    for (const ln of posLines) {
      groupedQty[ln.sku] = (groupedQty[ln.sku] || 0) + Math.max(1, parseInt(ln.qty, 10) || 1);
    }
    for (const [sku, qty] of Object.entries(groupedQty)) {
      const avail = getStock(sku, branch);
      if (avail < qty) {
        showToast(`Kho ${branchCode(branch)} chỉ còn ${avail} ${sku} (không đủ ${qty})!`, 'error');
        return;
      }
    }

    let customerId = selectedCustomerId;
    const custName = fd.get('custName').trim();
    const custPhone = fd.get('custPhone').trim();
    const custEmail = fd.get('custEmail').trim() || '-';
    const custTier = fd.get('custTier');

    if (!customerId) {
      const ex = CUSTOMERS.find(c => c.phone.replace(/\s+/g, '') === custPhone.replace(/\s+/g, ''));
      if (ex) customerId = ex.id;
      else {
        customerId = 'KH-' + String(CUSTOMERS.length + 1).padStart(3, '0');
        const brObj = BRANCHES.find(b => b.id === branch);
        CUSTOMERS.unshift({ id: customerId, name: custName, phone: custPhone, email: custEmail, region: brObj?.region || 'NAM', branch, tier: custTier });
      }
    }

    const newId = 'DH-2611-' + (85 + ORDERS.length);
    const orderItems = Object.entries(groupedQty).map(([sku, qty]) => {
      const prod = findProduct(sku);
      INVENTORY[sku][branch] -= qty;
      const warrantyEnd = `29/11/${2026 + Math.floor((prod?.warranty || 36) / 12)}`;
      let assigned = 0;
      for (const s of SERIALS) {
        if (s.sku === sku && s.branch === branch && s.status === 'TrongKho' && assigned < qty) {
          s.status = 'DaBan'; s.orderId = newId; s.soldDate = '29/11/2026'; s.warrantyEnd = warrantyEnd; assigned++;
        }
      }
      while (assigned < qty) {
        SERIALS.unshift({
          serial: 'SN-' + sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000),
          sku, branch, status: 'DaBan', purchaseId: null, orderId: newId, soldDate: '29/11/2026', warrantyEnd
        });
        assigned++;
      }
      return { sku, qty, price: prod.price };
    });

    ORDERS.unshift({
      id: newId, branch, customerId, staffId: state.currentUser?.id || 'NV-05',
      orderType: fd.get('orderType'), paymentMethod: fd.get('paymentMethod'),
      date: 'Vừa xong', status: 'Hoàn thành',
      items: orderItems
    });
    const custObj = findCustomer(customerId);
    if (custObj && custObj.tier !== 'VIP / Doanh nghiệp') {
      const totalSpent = ORDERS.filter(o => o.customerId === customerId && o.status !== 'Đã hủy').reduce((s, o) => s + orderTotal(o), 0);
      const rank = { 'Thành viên': 0, 'Bạc': 1, 'Vàng': 2, 'Kim Cương': 3 };
      const earned = totalSpent >= 100000000 ? 'Kim Cương' : (totalSpent >= 50000000 ? 'Vàng' : (totalSpent >= 15000000 ? 'Bạc' : 'Thành viên'));
      if ((rank[earned] || 0) > (rank[custObj.tier] || 0)) custObj.tier = earned;
    }
    pushToBridge();
    closeModal(); state.tab = 'orders'; render(); showToast(`Đã tạo đơn ${newId} (${orderItems.length} dòng SP) cho ${custName}!`);
  };
}

function openImportModal() {
  if (!canPerform('import-stock')) {
    showToast('Chỉ Quản trị viên mới có quyền nhập kho từ NCC!', 'error');
    return;
  }
  const defaultBranch = state.branch === 'ALL' ? 'HCM01' : state.branch;
  openModal('Nhập kho từ Nhà cung cấp (PhieuNhapKho)', `
    <form id="import-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh nhập</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Nhà cung cấp</label><select name="supplierId" class="select-input" data-search="Gõ tên nhà cung cấp để tìm...">${SUPPLIERS.map(s => `<option value="${s.id}">${s.name}</option>`).join('')}</select></div>
      </div>
      <div class="field-group"><label class="field-label">Linh kiện nhập</label><select name="sku" class="select-input" data-search="Gõ mã SKU hoặc tên linh kiện để tìm...">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số lượng nhập</label><input name="qty" type="number" min="1" max="50" value="5" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Đơn giá nhập (VNĐ)</label><input name="cost" type="number" min="100000" step="10000" value="15500000" class="text-input" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xác nhận nhập kho &amp; Sinh Serial</button>
      </div>
    </form>
  `);
  document.getElementById('import-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const branch = fd.get('branch'), supplierId = fd.get('supplierId'), sku = fd.get('sku');
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    const cost = Number(fd.get('cost'));
    const pnId = 'PN-2611-' + String(PURCHASE_ORDERS.length + 10);

    if (!INVENTORY[sku]) INVENTORY[sku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
    INVENTORY[sku][branch] = (INVENTORY[sku][branch] || 0) + qty;
    for (let i = 0; i < qty; i++) {
      SERIALS.unshift({
        serial: 'SN-' + sku.slice(0, 6) + '-' + Math.floor(1000 + Math.random() * 9000),
        sku, branch, status: 'TrongKho', purchaseId: pnId, orderId: null, soldDate: null, warrantyEnd: null
      });
    }
    PURCHASE_ORDERS.unshift({ id: pnId, branch, supplierId, staffId: 'NV-01', date: 'Vừa xong', note: 'Nhập bổ sung kho', items: [{ sku, qty, cost }] });
    pushToBridge();
    closeModal(); render(); showToast(`Đã nhập ${qty} ${sku} (${pnId}) & sinh ${qty} Serial mới!`);
  };
}

function openAddCustomerModal() {
  openModal('Thêm khách hàng mới (KhachHang)', `
    <form id="add-cust-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ tên / Công ty</label><input name="name" required placeholder="VD: Trần Minh Nhật" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Số điện thoại</label><input name="phone" required placeholder="09xx xxx xxx" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" placeholder="email@domain.com" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Hạng thành viên</label><select name="tier" class="select-input"><option>Thành viên</option><option>Bạc</option><option>Vàng</option><option>Kim Cương</option><option>VIP / Doanh nghiệp</option></select></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu khách hàng</button>
      </div>
    </form>
  `);
  document.getElementById('add-cust-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const id = 'KH-' + String(CUSTOMERS.length + 10).padStart(3, '0');
    const br = state.branch !== 'ALL' ? state.branch : (state.currentUser?.branch || 'HCM01');
    const reg = state.activeRole === 'nhan_vien' ? (state.currentUser?.region || 'NAM') : (BRANCHES.find(b => b.id === br)?.region || 'NAM');
    CUSTOMERS.unshift({ id, name: fd.get('name').trim(), phone: fd.get('phone').trim(), email: fd.get('email').trim() || '-', region: reg, branch: br, tier: fd.get('tier') });
    pushToBridge();
    closeModal(); render(); showToast(`Đã thêm khách hàng ${id}`);
  };
}

function openEditCustomerModal(cid) {
  const c = findCustomer(cid);
  if (!c) return;
  openModal(`Sửa thông tin khách hàng · ${c.id}`, `
    <form id="edit-cust-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ tên / Công ty</label><input name="name" required value="${escHtml(c.name)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Số điện thoại</label><input name="phone" required value="${escHtml(c.phone)}" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" value="${c.email === '-' ? '' : escHtml(c.email)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Hạng thành viên</label><select name="tier" class="select-input">${['Thành viên', 'Bạc', 'Vàng', 'Kim Cương', 'VIP / Doanh nghiệp'].map(t => `<option ${c.tier === t ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Cập nhật khách hàng</button>
      </div>
    </form>
  `);
  document.getElementById('edit-cust-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    c.name = fd.get('name').trim();
    c.phone = fd.get('phone').trim();
    c.email = fd.get('email').trim() || '-';
    c.tier = fd.get('tier');
    pushToBridge();
    closeModal(); render(); showToast(`Đã cập nhật khách hàng ${c.id}`);
  };
}

function openSupplierModal(sid) {
  if (!canPerform('manage-suppliers')) {
    showToast('Chỉ Quản trị viên được quản lý Nhà cung cấp!', 'error');
    return;
  }
  const s = sid ? findSupplier(sid) : null;
  openModal(s ? `Sửa Nhà cung cấp · ${s.id}` : 'Thêm Nhà cung cấp mới (NhaCungCap)', `
    <form id="sup-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã NCC</label><input name="id" required value="${escHtml(s ? s.id : 'NCC-' + (SUPPLIERS.length + 10))}" ${s ? 'readonly' : ''} class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Mã số thuế *</label><input name="taxCode" required value="${escHtml(s ? s.taxCode : '')}" placeholder="0101234567" class="text-input mono" /></div>
      </div>
      <div class="field-group"><label class="field-label">Tên Nhà cung cấp *</label><input name="name" required value="${escHtml(s ? s.name : '')}" placeholder="Công ty TNHH..." class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số điện thoại *</label><input name="phone" required value="${escHtml(s ? s.phone : '')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Email</label><input name="email" type="email" value="${escHtml(s ? s.email : '')}" class="text-input" /></div>
      </div>
      <div class="field-group"><label class="field-label">Địa chỉ kho</label><input name="address" value="${escHtml(s ? s.address : '')}" class="text-input" /></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">${s ? 'Cập nhật NCC' : 'Lưu Nhà cung cấp'}</button>
      </div>
    </form>
  `);
  document.getElementById('sup-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const id = fd.get('id').trim().toUpperCase();
    if (s) {
      s.name = fd.get('name').trim(); s.taxCode = fd.get('taxCode').trim();
      s.phone = fd.get('phone').trim(); s.email = fd.get('email').trim() || '-'; s.address = fd.get('address').trim() || '-';
      showToast(`Đã cập nhật Nhà cung cấp ${id}`);
    } else {
      if (SUPPLIERS.some(x => x.id === id)) { showToast(`Mã ${id} đã tồn tại!`, 'error'); return; }
      SUPPLIERS.unshift({ id, name: fd.get('name').trim(), taxCode: fd.get('taxCode').trim(), phone: fd.get('phone').trim(), email: fd.get('email').trim() || '-', address: fd.get('address').trim() || '-' });
      showToast(`Đã thêm Nhà cung cấp ${id}`);
    }
    pushToBridge(); closeModal(); render();
  };
}

function openEditBranchModal(bid) {
  if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được sửa chi nhánh!', 'error'); return; }
  const b = BRANCHES.find(x => x.id === bid);
  if (!b) return;
  openModal(`Cập nhật Showroom · ${b.code}`, `
    <form id="branch-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Quản lý chi nhánh</label><input name="manager" required value="${escHtml(b.manager)}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Trạng thái hoạt động</label><select name="status" class="select-input">${['Hoạt động', 'Bảo trì kho', 'Tạm đóng'].map(st => `<option ${b.status === st ? 'selected' : ''}>${st}</option>`).join('')}</select></div>
      </div>
      <div class="field-group"><label class="field-label">Địa chỉ showroom</label><input name="address" required value="${escHtml(b.address)}" class="text-input" /></div>
      <div class="field-group"><label class="field-label">Định biên nhân sự</label><input name="staffCount" type="number" min="1" value="${b.staffCount}" class="text-input tabular" /></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu thay đổi</button>
      </div>
    </form>
  `);
  document.getElementById('branch-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    b.manager = fd.get('manager').trim();
    b.status = fd.get('status');
    b.address = fd.get('address').trim();
    b.staffCount = Math.max(1, parseInt(fd.get('staffCount'), 10) || b.staffCount);
    pushToBridge(); closeModal(); render(); showToast(`Đã cập nhật thông tin ${b.code}`);
  };
}

function openStaffModal(sid) {
  if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được quản lý nhân sự!', 'error'); return; }
  const st = sid ? findStaff(sid) : null;
  const curRole = normalizeRole(st?.rbacRole || 'nhan_vien');
  openModal(st ? `Sửa nhân sự · ${st.id}` : 'Thêm nhân sự mới (NhanVien)', `
    <form id="staff-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Họ và tên *</label><input name="name" required value="${escHtml(st ? st.name : '')}" placeholder="VD: Lê Minh Hoàng" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Email công ty</label><input name="email" type="email" value="${escHtml(st ? st.email : '')}" placeholder="hoang.le@techtoyou.vn" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chức danh *</label><input name="role" required value="${escHtml(st ? st.role : 'Nhân viên bán hàng')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Vai trò RBAC</label><select name="rbacRole" class="select-input"><option value="nhan_vien" ${curRole === 'nhan_vien' ? 'selected' : ''}>Nhân viên bán hàng (nhan_vien)</option><option value="ky_thuat_vien" ${curRole === 'ky_thuat_vien' ? 'selected' : ''}>Kỹ thuật viên (ky_thuat_vien)</option><option value="admin" ${curRole === 'admin' ? 'selected' : ''}>Quản trị viên (admin)</option></select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${st?.branch === b.id ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Ca làm việc</label><select name="shift" class="select-input">${['Full-time', 'Ca sáng', 'Ca chiều'].map(sh => `<option ${st?.shift === sh ? 'selected' : ''}>${sh}</option>`).join('')}</select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Hiệu suất KPI</label><input name="performance" value="${escHtml(st ? st.performance : '100% KPI')}" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Mật khẩu đăng nhập ERP ${st?.hasAccount ? '<span class="pill pill-green">Đã có TK</span>' : '(tùy chọn)'}</label><input name="password" type="password" placeholder="${st?.hasAccount ? 'Nhập để đổi mật khẩu mới...' : 'Tối thiểu 4 ký tự để cấp TK...'}" class="text-input" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">${st ? 'Cập nhật nhân sự' : 'Thêm nhân sự'}</button>
      </div>
    </form>
  `);
  document.getElementById('staff-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const pwd = (fd.get('password') || '').toString().trim();
    if (pwd && pwd.length < 4) {
      showToast('Mật khẩu tài khoản nhân viên phải có ít nhất 4 ký tự!', 'error');
      return;
    }
    const targetId = st ? st.id : ('NV-' + String(STAFF.length + 10).padStart(2, '0'));
    const nextRole = normalizeRole(fd.get('rbacRole'));
    const nextBranch = fd.get('branch');
    const nextName = fd.get('name').trim();
    let targetEmail = '';
    if (st) {
      st.name = nextName;
      st.email = fd.get('email').trim() || st.email;
      st.role = fd.get('role').trim();
      st.rbacRole = nextRole;
      st.branch = nextBranch;
      st.shift = fd.get('shift');
      st.performance = fd.get('performance').trim() || '100% KPI';
      targetEmail = st.email;
      if (pwd) st.hasAccount = true;
      showToast(`Đã cập nhật nhân sự ${st.id}`);
    } else {
      targetEmail = fd.get('email').trim() || `${targetId.toLowerCase()}@techtoyou.vn`;
      STAFF.unshift({
        id: targetId, name: nextName,
        email: targetEmail,
        role: fd.get('role').trim(), rbacRole: nextRole,
        branch: nextBranch, shift: fd.get('shift'),
        performance: fd.get('performance').trim() || '100% KPI',
        hasAccount: Boolean(pwd)
      });
      showToast(`Đã thêm nhân sự ${targetId}`);
    }
    pushToBridge();
    if (pwd) {
      try {
        const res = await apiFetch('/api/staff/account', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            staffId: targetId,
            name: nextName,
            email: targetEmail,
            password: pwd,
            rbacRole: nextRole,
            branch: nextBranch
          })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok && data.ok) {
          await refreshStaffAccounts();
          showToast(`Đã cấp tài khoản đăng nhập ERP cho ${targetEmail}`, 'success');
        }
      } catch {}
    }
    closeModal(); render();
  };
}

function openAddProductModal() {
  if (!canPerform('manage-inventory')) {
    showToast('Chỉ Quản trị viên được thêm sản phẩm mới vào bảng SanPham!', 'error');
    return;
  }
  let uploadedGallery = [];
  openModal('Thêm bản ghi sản phẩm mới (SanPham)', `
    <form id="add-prod-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã SKU *</label><input name="sku" required placeholder="VGA-GB-5080" class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Danh mục</label><select name="category" class="select-input"><option>PC Gaming</option><option>Laptop</option><option>CPU</option><option>VGA</option><option>Mainboard</option><option>RAM</option><option>SSD</option><option>Màn hình</option><option>Nguồn PSU</option><option>Vỏ Case</option><option>Tản nhiệt</option></select></div>
      </div>
      <div class="field-group"><label class="field-label">Tên sản phẩm *</label><input name="name" required placeholder="Card màn hình Gigabyte RTX 5080 Gaming OC" class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Hãng SX</label><input name="brand" required value="TechToYou" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Giá bán (VNĐ)</label><input name="price" type="number" required min="100000" step="10000" value="31990000" class="text-input tabular" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Số lượng tồn ban đầu (CN-HCM01)</label><input name="stock" type="number" required min="0" value="10" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Bảo hành (tháng)</label><input name="warranty" type="number" min="1" value="36" class="text-input tabular" /></div>
      </div>
      <div class="field-group">
        <label class="field-label">Hình ảnh sản phẩm / linh kiện (tùy chọn)</label>
        <label class="img-upload-zone" for="add-prod-img-input" style="padding:10px;">
          <span class="material-symbols-outlined" style="font-size:20px;color:var(--primary);" aria-hidden="true">add_photo_alternate</span>
          <span>Tải lên ảnh linh kiện / sản phẩm thực tế (chọn nhiều ảnh)</span>
          <input id="add-prod-img-input" type="file" accept="image/*" multiple class="hidden" />
        </label>
        <div id="add-prod-img-preview" class="img-thumb-grid"></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu vào Cơ sở dữ liệu</button>
      </div>
    </form>
  `);
  const renderPreview = () => {
    const wrap = document.getElementById('add-prod-img-preview');
    if (!wrap) return;
    wrap.innerHTML = uploadedGallery.map((src, idx) => `
      <div class="img-thumb-item ${idx === 0 ? 'is-cover' : ''}">
        <img src="${escHtml(src)}" alt="Ảnh sản phẩm ${idx + 1}" />
        <button type="button" class="img-thumb-remove" data-rm-new-img="${idx}">&times;</button>
      </div>
    `).join('');
    wrap.querySelectorAll('[data-rm-new-img]').forEach(btn => {
      btn.onclick = () => { uploadedGallery.splice(Number(btn.dataset.rmNewImg), 1); renderPreview(); };
    });
  };
  const fileInp = document.getElementById('add-prod-img-input');
  if (fileInp) {
    fileInp.onchange = async (e) => {
      const imgs = await compressImageFiles(e.target.files, 6);
      if (imgs.length) {
        uploadedGallery = [...uploadedGallery, ...imgs].slice(0, 6);
        renderPreview();
      }
    };
  }
  document.getElementById('add-prod-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const sku = fd.get('sku').trim().toUpperCase();
    if (PRODUCTS.some(p => p.sku === sku)) {
      showToast(`Mã SKU ${sku} đã tồn tại trong bảng SanPham!`, 'error');
      return;
    }
    const initQty = Math.max(0, Number(fd.get('stock')) || 0);
    const mainImage = uploadedGallery[0] || 'assets/products/PC-BLACK.jpg';
    const prod = {
      sku,
      name: fd.get('name').trim(),
      category: fd.get('category'),
      brand: fd.get('brand').trim(),
      price: Number(fd.get('price')),
      warranty: Math.max(1, Number(fd.get('warranty')) || 36),
      minStock: 4,
      image: mainImage,
      gallery: uploadedGallery.length ? [...uploadedGallery] : undefined
    };
    PRODUCTS.unshift(prod);
    INVENTORY[sku] = { HCM01: initQty, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
    pushToBridge(prod);
    closeModal(); state.tab = 'inventory'; render(); showToast(`Đã lưu ${sku} vào bảng SanPham & đồng bộ Storefront!`);
  };
}

function openEditProductModal(sku) {
  if (!canPerform('manage-inventory')) {
    showToast('Chỉ Quản trị viên được sửa thông tin sản phẩm!', 'error');
    return;
  }
  const p = findProduct(sku);
  if (!p) return;
  const cats = ['PC Gaming', 'Laptop', 'CPU', 'VGA', 'Mainboard', 'RAM', 'SSD', 'Màn hình', 'Nguồn PSU', 'Vỏ Case', 'Tản nhiệt'];
  openModal(`Sửa sản phẩm · ${p.sku}`, `
    <form id="edit-prod-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Danh mục</label><select name="category" class="select-input">${cats.map(c => `<option ${p.category === c ? 'selected' : ''}>${c}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Hãng SX</label><input name="brand" required value="${escHtml(p.brand)}" class="text-input" /></div>
      </div>
      <div class="field-group"><label class="field-label">Tên sản phẩm *</label><input name="name" required value="${escHtml(p.name)}" class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Giá bán (VNĐ)</label><input name="price" type="number" required min="10000" step="10000" value="${p.price}" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Giá niêm yết cũ (VNĐ)</label><input name="oldPrice" type="number" min="0" step="10000" value="${p.oldPrice || 0}" class="text-input tabular" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Bảo hành (tháng)</label><input name="warranty" type="number" min="1" value="${p.warranty || 36}" class="text-input tabular" /></div>
        <div class="field-group"><label class="field-label">Định mức tồn tối thiểu</label><input name="minStock" type="number" min="1" value="${p.minStock || 4}" class="text-input tabular" /></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu cập nhật &amp; Đồng bộ Storefront</button>
      </div>
    </form>
  `);
  document.getElementById('edit-prod-form').onsubmit = (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    p.category = fd.get('category');
    p.brand = fd.get('brand').trim();
    p.name = fd.get('name').trim();
    p.price = Math.max(10000, Number(fd.get('price')) || p.price);
    const op = Number(fd.get('oldPrice')) || 0;
    p.oldPrice = op > p.price ? op : null;
    p.warranty = Math.max(1, Number(fd.get('warranty')) || 36);
    p.minStock = Math.max(1, Number(fd.get('minStock')) || 4);
    pushToBridge();
    closeModal(); render(); showToast(`Đã cập nhật ${p.sku} và đồng bộ giá sang Storefront!`);
  };
}

function openProductStockModal(sku) {
  const p = findProduct(sku);
  if (!p) return;
  const serialRows = SERIALS.filter(s => s.sku === sku && (state.branch === 'ALL' || s.branch === state.branch));
  const gallery = (Array.isArray(p.gallery) && p.gallery.length) ? p.gallery : [p.image];
  const canEditMedia = state.activeRole === 'admin' || state.activeRole === 'ky_thuat_vien';
  const canSerialCrud = canPerform('manage-serials');
  const serialStatuses = ['TrongKho', 'DaBan', 'BaoHanh', 'DangChuyen'];

  openModal(`Kho, Serial, Thông số & Tài liệu · ${p.sku}`, `
    <div><div class="fw-600" style="font-size:15px;">${p.name}</div><div class="muted">${p.category} · ${p.brand} · ${fmtVND(p.price)} · BH ${p.warranty} tháng</div></div>
    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span class="fw-600" style="font-size:13px;">Hình ảnh thực tế sản phẩm / linh kiện (${gallery.length})</span>
        ${canEditMedia ? `
          <label class="btn btn-outline btn-sm" for="sku-img-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
            Tải thêm ảnh (MinIO)
            <input id="sku-img-upload" type="file" accept="image/*" multiple class="hidden" />
          </label>
        ` : ''}
      </div>
      <div id="sku-gallery-grid" class="img-thumb-grid">
        ${gallery.map((src, idx) => `
          <div class="img-thumb-item ${src === p.image ? 'is-cover' : ''}" data-sku-cover="${idx}" title="Nhấn để đặt làm ảnh chính">
            <img src="${escHtml(src)}" alt="${escHtml(p.name)} ${idx + 1}" />
            ${(canEditMedia && gallery.length > 1) ? `<button type="button" class="img-thumb-remove" data-sku-del="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
          </div>
        `).join('')}
      </div>
    </div>

    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span class="fw-600" style="font-size:13px;">Tài liệu kỹ thuật / Datasheet (MinIO S3)</span>
        ${canEditMedia ? `
          <label class="btn btn-outline btn-sm" for="sku-doc-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">upload_file</span>
            Tải tài liệu kỹ thuật
            <input id="sku-doc-upload" type="file" accept=".pdf,.doc,.docx,.txt,image/*" class="hidden" />
          </label>
        ` : ''}
      </div>
      <div id="sku-doc-list" class="muted" style="font-size:12px;">Đang tải danh sách tài liệu từ MinIO...</div>
    </div>

    ${canEditMedia ? `
      <form id="sku-mongo-form" style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="fw-600" style="font-size:13px;">Thông số kỹ thuật chi tiết (MongoDB Phi cấu trúc)</span>
          <span class="mono muted" style="font-size:11px;">unstructured_records</span>
        </div>
        <input id="sku-mongo-summary" class="text-input" placeholder="Tóm tắt kỹ thuật (VD: Xung nhịp, TDP, tản nhiệt, chuẩn PCIe...)" />
        <textarea id="sku-mongo-notes" rows="3" class="text-input" placeholder="Chi tiết thông số kỹ thuật, kết quả test, lưu ý tương thích phần cứng..."></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <input id="sku-mongo-tags" class="text-input mono" style="flex:1 1 200px;" placeholder="Tags (cách nhau dấu phẩy): am5, ddr5, pcie4" />
          <button type="submit" class="btn btn-primary btn-sm">Lưu thông số MongoDB</button>
        </div>
      </form>
    ` : `
      <div id="sku-mongo-readonly" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);font-size:12.5px;">
        <div class="fw-600" style="margin-bottom:4px;">Thông số kỹ thuật chi tiết (MongoDB)</div>
        <div id="sku-mongo-readonly-body" class="muted">Đang tải thông số...</div>
      </div>
    `}

    <div class="list-divide">
      ${BRANCHES.map(b => {
        const qty = getStock(sku, b.id);
        const badge = getStockBadge(qty, p.minStock || 4);
        return `<div><div><div class="fw-600">${b.code} · ${b.name}</div><div class="muted">${b.address}</div></div><div style="display:flex;align-items:center;gap:8px;"><span class="fw-600 tabular">${qty} SP</span><span class="badge ${badge.cls}">${badge.label}</span></div></div>`;
      }).join('')}
    </div>
    <div class="fw-600" style="font-size:13px;">Serial đang theo dõi trong ThietBi_Serial (${serialRows.length})</div>
    <div style="display:flex;flex-direction:column;gap:6px;">
      ${serialRows.length === 0 ? `<span class="muted">Chưa có Serial chi tiết cho mã này.</span>` : serialRows.map(s => `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:6px;background:var(--surface-low);">
          <span class="mono fw-600" style="font-size:12px;">${escHtml(s.serial)} <span class="muted">(${branchCode(s.branch)})</span></span>
          <div style="display:inline-flex;align-items:center;gap:6px;">
            ${canSerialCrud ? `
              <select data-serial-code="${escHtml(s.serial)}" data-serial-branch="${escHtml(s.branch)}" class="select-input serial-status-sel" style="width:auto;padding:3px 8px;font-size:11.5px;">
                ${serialStatuses.map(st => `<option value="${st}" ${s.status === st ? 'selected' : ''}>${st}</option>`).join('')}
              </select>
              ${s.status === 'TrongKho' ? `<button type="button" data-del-serial="${escHtml(s.serial)}" class="icon-btn" style="color:var(--primary);padding:2px 6px;" title="Xóa Serial TrongKho">&times;</button>` : ''}
            ` : `<span class="badge ${s.status === 'TrongKho' ? 'badge-success' : (s.status === 'DaBan' ? 'badge-neutral' : 'badge-warning')} mono">${escHtml(s.status)}</span>`}
          </div>
        </div>
      `).join('')}
    </div>
    ${canSerialCrud ? `
      <form id="add-serial-form" style="display:flex;gap:8px;flex-wrap:wrap;padding-top:6px;border-top:1px dashed var(--border);">
        <input id="new-serial-code" required placeholder="Nhập mã Serial mới (VD: SN-${p.sku.slice(0,5)}-9999)" class="text-input mono" style="flex:1 1 180px;" />
        <select name="branch" class="select-input" style="width:auto;">${BRANCHES.map(b => `<option value="${b.id}">${b.code}</option>`).join('')}</select>
        <button type="submit" class="btn btn-primary btn-sm">+ Thêm Serial</button>
      </form>
    ` : ''}
  `);

  const loadDocList = () => {
    const docListEl = document.getElementById('sku-doc-list');
    if (!docListEl || !state.backendOnline) {
      if (docListEl) docListEl.textContent = 'Chưa có tài liệu kỹ thuật đính kèm.';
      return;
    }
    apiFetch(`/api/media/entity/product/${encodeURIComponent(p.sku)}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        const items = (d && Array.isArray(d.items)) ? d.items : [];
        if (!items.length) {
          docListEl.textContent = 'Chưa có tài liệu kỹ thuật nào trên MinIO.';
          return;
        }
        docListEl.innerHTML = items.map(it => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px dashed var(--border);">
            <span><a href="${escHtml(it.url)}" target="_blank" class="link-btn fw-600">${escHtml(it.filename || it.caption || 'Tài liệu')}</a> <span class="mono muted">(${escHtml((it.sha256 || '').slice(0, 12))}…)</span></span>
            <span class="muted">${Math.max(1, Math.round((it.sizeBytes || 0) / 1024))} KB</span>
          </div>
        `).join('');
      }).catch(() => {});
  };
  loadDocList();

  if (state.backendOnline) {
    apiFetch(`/api/unstructured/record/product/${encodeURIComponent(p.sku)}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (d && d.found && d.record) {
          const sumEl = document.getElementById('sku-mongo-summary');
          const nEl = document.getElementById('sku-mongo-notes');
          const tEl = document.getElementById('sku-mongo-tags');
          const roEl = document.getElementById('sku-mongo-readonly-body');
          if (sumEl) sumEl.value = d.record.summary || '';
          if (nEl) nEl.value = d.record.notes || '';
          if (tEl) tEl.value = (d.record.tags || []).join(', ');
          if (roEl) roEl.innerHTML = `<div><strong>${escHtml(d.record.summary || '')}</strong></div><div style="margin-top:4px;">${escHtml(d.record.notes || 'Chưa có ghi chú chi tiết.')}</div>`;
        } else {
          const roEl = document.getElementById('sku-mongo-readonly-body');
          if (roEl) roEl.textContent = 'Chưa có hồ sơ kỹ thuật chi tiết trên MongoDB.';
        }
      }).catch(() => {});
  }

  const skuMongoForm = document.getElementById('sku-mongo-form');
  if (skuMongoForm) {
    skuMongoForm.onsubmit = async (e) => {
      e.preventDefault();
      const summary = (document.getElementById('sku-mongo-summary')?.value || '').trim();
      const notes = (document.getElementById('sku-mongo-notes')?.value || '').trim();
      const tags = (document.getElementById('sku-mongo-tags')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
      const res = await apiFetch('/api/unstructured/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          entityType: 'product',
          entityId: p.sku,
          branch: state.branch === 'ALL' ? 'HCM01' : state.branch,
          title: `Hồ sơ kỹ thuật ${p.name}`,
          summary: summary || `Thông số kỹ thuật ${p.sku}`,
          notes,
          tags,
          author: state.currentUser?.id || 'NV-02'
        })
      });
      if (res.ok) {
        state.unifiedResults = null;
        showToast(`Đã lưu thông số kỹ thuật ${p.sku} lên MongoDB!`);
      }
    };
  }

  const docUpload = document.getElementById('sku-doc-upload');
  if (docUpload) {
    docUpload.onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      fd.append('entityType', 'product');
      fd.append('entityId', p.sku);
      fd.append('branch', state.branch === 'ALL' ? 'HCM01' : state.branch);
      fd.append('tags', `${p.category.toLowerCase()},datasheet,tai-lieu`);
      fd.append('caption', f.name);
      const res = await apiFetch('/api/media/upload-file', { method: 'POST', body: fd });
      if (res.ok) {
        showToast(`Đã tải lên tài liệu "${f.name}" lên MinIO S3!`);
        loadDocList();
      }
    };
  }

  document.querySelectorAll('.serial-status-sel').forEach(sel => {
    sel.onchange = async () => {
      const code = sel.dataset.serialCode;
      const br = sel.dataset.serialBranch;
      const nextSt = sel.value;
      const srObj = SERIALS.find(x => x.serial === code);
      if (srObj) srObj.status = nextSt;
      if (state.backendOnline) {
        await apiFetch(`/api/serials/${encodeURIComponent(code)}/status`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status: nextSt, branch: br })
        });
      }
      pushToBridge();
      showToast(`Đã cập nhật Serial ${code} → ${nextSt}`);
    };
  });

  const addSerialForm = document.getElementById('add-serial-form');
  if (addSerialForm) {
    addSerialForm.onsubmit = (e) => {
      e.preventDefault();
      const serialCode = document.getElementById('new-serial-code').value.trim().toUpperCase();
      const branch = new FormData(addSerialForm).get('branch');
      if (SERIALS.some(x => x.serial.toUpperCase() === serialCode)) {
        showToast(`Mã Serial ${serialCode} đã tồn tại!`, 'error');
        return;
      }
      SERIALS.unshift({ serial: serialCode, sku, branch, status: 'TrongKho', purchaseId: null, orderId: null, soldDate: null, warrantyEnd: null });
      pushToBridge();
      openProductStockModal(sku);
      showToast(`Đã thêm Serial ${serialCode} vào kho ${branchCode(branch)}`);
    };
  }
  document.querySelectorAll('[data-del-serial]').forEach(btn => {
    btn.onclick = () => {
      const code = btn.dataset.delSerial;
      const idx = SERIALS.findIndex(x => x.serial === code && x.status === 'TrongKho');
      if (idx !== -1) {
        SERIALS.splice(idx, 1);
        pushToBridge();
        openProductStockModal(sku);
        showToast(`Đã xóa Serial ${code}`);
      }
    };
  });

  const skuUpload = document.getElementById('sku-img-upload');
  if (skuUpload) {
    skuUpload.onchange = async (e) => {
      const uploaded = await uploadMediaToMinio(e.target.files, {
        entityType: 'product',
        entityId: p.sku,
        branch: state.branch === 'ALL' ? 'HCM01' : state.branch,
        tags: [p.category.toLowerCase(), p.brand.toLowerCase(), 'linh-kien'],
        caption: p.name
      });
      if (!uploaded.urls.length) return;
      p.gallery = [...gallery, ...uploaded.urls].slice(0, 6);
      p.image = uploaded.urls[0];
      pushToBridge();
      render();
      openProductStockModal(sku);
      loadDocList();
      showToast(`Đã lưu ${uploaded.urls.length} ảnh lên MinIO S3 cho ${p.sku}!`);
    };
  }
  if (canEditMedia) {
    document.querySelectorAll('[data-sku-cover]').forEach(el => {
      el.onclick = (ev) => {
        if (ev.target.closest('[data-sku-del]')) return;
        const idx = Number(el.dataset.skuCover);
        if (gallery[idx]) {
          p.image = gallery[idx];
          p.gallery = [...gallery];
          pushToBridge();
          render();
          openProductStockModal(sku);
        }
      };
    });
    document.querySelectorAll('[data-sku-del]').forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.dataset.skuDel);
        const next = gallery.filter((_, i) => i !== idx);
        if (next.length) {
          p.gallery = next;
          if (!next.includes(p.image)) p.image = next[0];
          pushToBridge();
          render();
          openProductStockModal(sku);
        }
      };
    });
  }
}

function openOrderDetailModal(oid) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return;
  const cust = findCustomer(o.customerId);
  const staff = findStaff(o.staffId);
  const orderSerials = SERIALS.filter(s => s.orderId === o.id);
  const buildPhotos = Array.isArray(o.buildPhotos) ? o.buildPhotos : [];
  const canManageOrd = canPerform('cancel-order');
  const canUploadBuild = canPerform('upload-build-photos');

  openModal(`Chi tiết đơn hàng ${o.id}`, `
    <div class="form-grid-2" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div><span class="muted">Khách hàng:</span> <span class="fw-600">${cust ? cust.name : o.customerId}</span></div>
      <div><span class="muted">SĐT:</span> <span class="fw-600">${cust ? cust.phone : ''}</span></div>
      <div><span class="muted">Chi nhánh:</span> <span class="fw-600">${branchName(o.branch)}</span></div>
      <div><span class="muted">Nhân viên:</span> <span class="fw-600">${staff ? staff.name : (o.staffId || 'Chờ tiếp nhận')}</span></div>
      <div><span class="muted">Kênh / Loại:</span> <span class="fw-600">${o.channel || 'POS'} · ${o.orderType}</span></div>
      <div><span class="muted">Thanh toán:</span> <span class="fw-600">${o.paymentMethod}</span></div>
      ${o.address ? `<div style="grid-column:1/-1;"><span class="muted">Giao hàng:</span> <span class="fw-600">${o.address}</span></div>` : ''}
    </div>
    <div class="table-wrap table-navy">
      <table style="min-width:460px;">
        <thead><tr><th>Sản phẩm</th><th>Serial đã gán</th><th class="text-center">SL</th><th class="text-right">Thành tiền</th></tr></thead>
        <tbody class="tabular">
          ${o.items.map(it => {
            const p = findProduct(it.sku);
            const sns = orderSerials.filter(s => s.sku === it.sku).map(s => s.serial).join(', ') || 'Chờ xuất kho';
            return `<tr><td class="fw-600">${p ? p.name : it.sku}</td><td class="mono muted">${sns}</td><td class="text-center">${it.qty}</td><td class="text-right fw-600">${fmtVND(it.price * it.qty)}</td></tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>
    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div>
          <div class="fw-600" style="font-size:13px;">Hình ảnh lắp ráp / Build PC thực tế (${buildPhotos.length})</div>
          <div class="muted" style="font-size:11.5px;">Kỹ thuật viên đăng ảnh máy hoàn thiện, đi dây, test benchmark để khách hàng theo dõi.</div>
        </div>
        ${canUploadBuild ? `
          <label class="btn btn-outline btn-sm" for="order-build-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
            Đăng ảnh Build PC
            <input id="order-build-upload" type="file" accept="image/*" multiple class="hidden" />
          </label>
        ` : ''}
      </div>
      ${buildPhotos.length ? `
        <div id="order-build-gallery" class="img-thumb-grid">
          ${buildPhotos.map((src, idx) => `
            <div class="img-thumb-item">
              <img src="${escHtml(src)}" alt="Ảnh build PC ${idx + 1}" />
              ${canUploadBuild ? `<button type="button" class="img-thumb-remove" data-del-build-photo="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
            </div>
          `).join('')}
        </div>
      ` : `<div class="muted" style="font-size:12px;">Chưa có ảnh chụp thực tế cho đơn hàng này.</div>`}
    </div>
    ${canUploadBuild ? `
      <form id="order-unstructured-form" style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="fw-600" style="font-size:13px;">Nhật ký kỹ thuật &amp; Tags phi cấu trúc (MongoDB)</span>
          <span class="mono muted" style="font-size:11px;">$text Full-Text Index</span>
        </div>
        <textarea id="order-mongo-notes" name="notes" rows="2" class="text-input" placeholder="VD: Đã stress test FurMark 68°C, đi dây gọn, pass MemTest DDR5..."></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <input id="order-mongo-tags" name="tags" class="text-input mono" style="flex:1 1 200px;" placeholder="Tags (cách nhau dấu phẩy): build-pc, furmark, di-day-trang" />
          <button type="submit" class="btn btn-outline btn-sm">Lưu nhật ký MongoDB</button>
        </div>
      </form>
    ` : ''}
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="muted">Tổng thanh toán (gồm VAT)</span>
      <span class="fw-600 tabular" style="font-size:18px;color:var(--primary);">${fmtVND(orderTotal(o))}</span>
    </div>
    ${(canManageOrd && (o.status === 'Chờ xác nhận' || o.status === 'Đang giao 2h' || o.status === 'Đang lắp ráp')) ? `
      <div class="modal-actions">
        <button id="cancel-web-order-btn" type="button" class="btn btn-outline" style="color:var(--primary);">Hủy đơn &amp; Hoàn kho</button>
        ${o.status === 'Chờ xác nhận' ? `<button id="ship-web-order-btn" type="button" class="btn btn-outline">Xác nhận → Đang giao 2h</button>` : ''}
        <button id="approve-web-order-btn" type="button" class="btn btn-primary">${o.status === 'Chờ xác nhận' ? 'Xác nhận đơn &amp; Cấp Serial xuất kho' : 'Hoàn tất giao hàng'}</button>
      </div>
    ` : ''}
  `);
  if (state.backendOnline) {
    apiFetch(`/api/unstructured/record/order/${encodeURIComponent(o.id)}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (d && d.found && d.record) {
          const nEl = document.getElementById('order-mongo-notes');
          const tEl = document.getElementById('order-mongo-tags');
          if (nEl) nEl.value = d.record.notes || '';
          if (tEl) tEl.value = (d.record.tags || []).join(', ');
        }
      }).catch(() => {});
  }
  const mongoForm = document.getElementById('order-unstructured-form');
  if (mongoForm) {
    mongoForm.onsubmit = async (e) => {
      e.preventDefault();
      const notes = (document.getElementById('order-mongo-notes')?.value || '').trim();
      const tags = (document.getElementById('order-mongo-tags')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
      if (state.backendOnline) {
        const res = await apiFetch('/api/unstructured/record', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            entityType: 'order',
            entityId: o.id,
            branch: o.branch,
            title: `Đơn ${o.orderType} · ${o.id}`,
            summary: notes.slice(0, 120) || `Ghi chú kỹ thuật đơn ${o.id}`,
            notes,
            tags,
            author: state.currentUser?.id || o.staffId || 'NV-02'
          })
        });
        if (res.ok) {
          state.unifiedResults = null;
          showToast(`Đã lưu nhật ký kỹ thuật đơn ${o.id} vào MongoDB!`);
        }
      } else {
        showToast('Đang ở chế độ ngoại tuyến (cần Backend MongoDB)', 'warning');
      }
    };
  }
  const buildUpload = document.getElementById('order-build-upload');
  if (buildUpload) {
    buildUpload.onchange = async (e) => {
      const uploaded = await uploadMediaToMinio(e.target.files, {
        entityType: 'order',
        entityId: o.id,
        branch: o.branch,
        tags: ['build-pc', 'ban-giao'],
        caption: `Ảnh Build PC đơn ${o.id}`
      });
      if (!uploaded.urls.length) return;
      o.buildPhotos = [...buildPhotos, ...uploaded.urls].slice(0, 6);
      pushToBridge();
      render();
      openOrderDetailModal(oid);
      showToast(uploaded.dedupCount > 0
        ? `Đã gắn ${uploaded.urls.length} ảnh Build PC (SHA-256 chống trùng lặp ${uploaded.dedupCount} ảnh trên MinIO)!`
        : `Đã lưu ${uploaded.urls.length} ảnh Build PC lên MinIO S3 cho đơn ${o.id}!`);
    };
  }
  document.querySelectorAll('[data-del-build-photo]').forEach(btn => {
    btn.onclick = () => {
      const idx = Number(btn.dataset.delBuildPhoto);
      o.buildPhotos = buildPhotos.filter((_, i) => i !== idx);
      pushToBridge();
      render();
      openOrderDetailModal(oid);
    };
  });
  const cancelBtn = document.getElementById('cancel-web-order-btn');
  if (cancelBtn) {
    cancelBtn.onclick = () => {
      cancelOrder(o.id);
      closeModal(); render(); showToast(`Đã hủy đơn ${o.id} và hoàn trả tồn kho chi nhánh!`, 'warning');
    };
  }
  const shipBtn = document.getElementById('ship-web-order-btn');
  if (shipBtn) {
    shipBtn.onclick = () => {
      advanceOrderStatus(o.id, 'Đang giao 2h');
      closeModal(); render(); showToast(`Đã xác nhận đơn ${o.id} — đang giao hỏa tốc 2h!`);
    };
  }
  const approveBtn = document.getElementById('approve-web-order-btn');
  if (approveBtn) {
    approveBtn.onclick = () => {
      advanceOrderStatus(o.id, 'Hoàn thành');
      closeModal(); render(); showToast(`Đã duyệt đơn ${o.id} và xuất Serial bảo hành!`);
    };
  }
}

function openNewRMAModal() {
  const defaultBranch = state.branch === 'ALL' ? 'HCM01' : state.branch;
  const soldSerials = SERIALS.filter(s => s.status === 'DaBan');

  openModal('Tiếp nhận bảo hành — Tra cứu Serial tự động', `
    <form id="rma-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group">
          <label class="field-label">Nhập / Chọn Serial Number</label>
          <input id="rma-serial-input" name="serial" list="sold-serial-list" required placeholder="VD: SN-NV4070S-8821" class="text-input mono" />
          <datalist id="sold-serial-list">
            ${soldSerials.map(s => `<option value="${s.serial}">${findProduct(s.sku)?.name || s.sku}</option>`).join('')}
          </datalist>
        </div>
        <div class="field-group">
          <label class="field-label">Chi nhánh tiếp nhận</label>
          <select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select>
        </div>
      </div>

      <div id="rma-lookup-card" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
        <div class="muted">Nhập Serial Number đã bán (VD: <span class="mono">SN-NV4070S-8821</span>) để hệ thống tự JOIN sản phẩm, khách hàng &amp; hạn bảo hành.</div>
      </div>

      <div class="field-group">
        <label class="field-label">Tình trạng lỗi ghi nhận</label>
        <input name="issue" required placeholder="VD: Quạt kêu lớn / không lên hình khi chạy tải nặng..." class="text-input" />
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Tạo phiếu RMA</button>
      </div>
    </form>
  `);

  const serialInput = document.getElementById('rma-serial-input');
  const lookupCard = document.getElementById('rma-lookup-card');
  let resolvedInfo = null;

  serialInput.oninput = () => {
    const info = lookupSerialInfo(serialInput.value);
    resolvedInfo = info;
    if (!serialInput.value.trim()) {
      lookupCard.innerHTML = `<div class="muted">Nhập Serial Number đã bán để tự động tra cứu...</div>`;
      return;
    }
    if (!info) {
      lookupCard.innerHTML = `<span class="badge badge-crimson">Không tìm thấy Serial trong bảng ThietBi_Serial</span>`;
      return;
    }
    if (info.status === 'TrongKho') {
      lookupCard.innerHTML = `<span class="badge badge-warning">Serial này đang ở trạng thái TrongKho (chưa bán cho khách)</span>`;
      return;
    }
    lookupCard.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <span class="fw-600">${info.product ? info.product.name : info.sku}</span>
        <span class="badge badge-success">Còn hạn BH đến ${info.warrantyEnd}</span>
      </div>
      <div class="form-grid-2" style="font-size:12.5px;">
        <div><span class="muted">Khách hàng:</span> <span class="fw-600">${info.customer ? info.customer.name : '-'}</span></div>
        <div><span class="muted">SĐT:</span> <span class="fw-600">${info.customer ? info.customer.phone : '-'}</span></div>
        <div><span class="muted">Đơn hàng gốc:</span> <span class="mono">${info.orderId || '-'}</span></div>
        <div><span class="muted">Ngày mua:</span> <span>${info.soldDate || '-'}</span></div>
      </div>
    `;
  };

  document.getElementById('rma-form').onsubmit = (e) => {
    e.preventDefault();
    if (!resolvedInfo || !resolvedInfo.customer || resolvedInfo.status === 'TrongKho') {
      showToast('Vui lòng nhập Serial hợp lệ đã xuất bán cho khách hàng!', 'error');
      return;
    }
    const fd = new FormData(e.target);
    const id = 'RMA-2611-' + (13 + WARRANTIES.length);
    const realSerial = SERIALS.find(x => x.serial === resolvedInfo.serial);
    if (realSerial) realSerial.status = 'BaoHanh';
    WARRANTIES.unshift({
      id, serial: resolvedInfo.serial, branch: fd.get('branch'),
      customerId: resolvedInfo.customer.id, issue: fd.get('issue'),
      receivedDate: '29/11/2026', status: 'Đang kiểm tra'
    });
    pushToBridge();
    closeModal(); render(); showToast(`Đã tạo phiếu ${id} cho khách ${resolvedInfo.customer.name}`);
  };
}

function openWarrantyDetailModal(wid) {
  const w = WARRANTIES.find(x => x.id === wid);
  if (!w) return;
  const sInfo = lookupSerialInfo(w.serial);
  const cust = findCustomer(w.customerId);
  const canEdit = state.activeRole === 'admin' || state.activeRole === 'ky_thuat_vien';

  openModal(`Hồ sơ Bảo hành & Phiếu RMA · ${w.id}`, `
    <div class="form-grid-2" style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div><span class="muted">Serial:</span> <span class="mono fw-600">${escHtml(w.serial)}</span></div>
      <div><span class="muted">Sản phẩm:</span> <span class="fw-600">${escHtml(sInfo?.product?.name || '-')}</span></div>
      <div><span class="muted">Khách hàng:</span> <span class="fw-600">${escHtml(cust ? cust.name : (w.customerId || '-'))}</span></div>
      <div><span class="muted">SĐT:</span> <span class="fw-600">${escHtml(cust ? cust.phone : '-')}</span></div>
      <div><span class="muted">Chi nhánh:</span> <span class="fw-600">${branchName(w.branch)}</span></div>
      <div><span class="muted">Hạn BH:</span> <span class="fw-600">${escHtml(sInfo?.warrantyEnd || '-')}</span></div>
      <div style="grid-column:1/-1;"><span class="muted">Lỗi ghi nhận:</span> <span class="fw-600">${escHtml(w.issue)}</span></div>
    </div>

    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span class="fw-600" style="font-size:13px;">Phiếu bảo hành, Ảnh lỗi &amp; Tài liệu (MinIO S3)</span>
        ${canEdit ? `
          <label class="btn btn-outline btn-sm" for="rma-doc-upload" style="cursor:pointer;">
            <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">upload_file</span>
            Tải phiếu BH / Ảnh lỗi
            <input id="rma-doc-upload" type="file" accept=".pdf,.doc,.docx,.txt,image/*" class="hidden" />
          </label>
        ` : ''}
      </div>
      <div id="rma-doc-list" class="muted" style="font-size:12px;">Đang tải tài liệu từ MinIO...</div>
    </div>

    <form id="rma-mongo-form" style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <span class="fw-600" style="font-size:13px;">Nhật ký chẩn đoán kỹ thuật (MongoDB)</span>
        <span class="mono muted" style="font-size:11px;">unstructured_records</span>
      </div>
      <input id="rma-mongo-summary" class="text-input" placeholder="Tóm tắt chẩn đoán (VD: Xác nhận lỗi quạt / khe RAM)" ${!canEdit ? 'disabled' : ''} />
      <textarea id="rma-mongo-notes" rows="2" class="text-input" placeholder="Kết quả test kỹ thuật, linh kiện thay thế..." ${!canEdit ? 'disabled' : ''}></textarea>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="rma-mongo-tags" class="text-input mono" style="flex:1 1 200px;" placeholder="Tags: rma, fan-noise, vga" ${!canEdit ? 'disabled' : ''} />
        ${canEdit ? `<button type="submit" class="btn btn-primary btn-sm">Lưu chẩn đoán MongoDB</button>` : ''}
      </div>
    </form>
  `);

  const loadRmaDocs = () => {
    const el = document.getElementById('rma-doc-list');
    if (!el || !state.backendOnline) {
      if (el) el.textContent = 'Chưa có tệp đính kèm.';
      return;
    }
    apiFetch(`/api/media/entity/warranty/${encodeURIComponent(w.id)}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        const items = (d && Array.isArray(d.items)) ? d.items : [];
        if (!items.length) {
          el.textContent = 'Chưa có phiếu bảo hành hoặc ảnh lỗi nào trên MinIO.';
          return;
        }
        el.innerHTML = items.map(it => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px dashed var(--border);">
            <span><a href="${escHtml(it.url)}" target="_blank" class="link-btn fw-600">${escHtml(it.filename || it.caption || 'Tệp đính kèm')}</a> <span class="mono muted">(${escHtml((it.sha256 || '').slice(0, 12))}…)</span></span>
            <span class="muted">${Math.max(1, Math.round((it.sizeBytes || 0) / 1024))} KB</span>
          </div>
        `).join('');
      }).catch(() => {});
  };
  loadRmaDocs();

  if (state.backendOnline) {
    apiFetch(`/api/unstructured/record/warranty/${encodeURIComponent(w.id)}`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (d && d.found && d.record) {
          const sumEl = document.getElementById('rma-mongo-summary');
          const nEl = document.getElementById('rma-mongo-notes');
          const tEl = document.getElementById('rma-mongo-tags');
          if (sumEl) sumEl.value = d.record.summary || '';
          if (nEl) nEl.value = d.record.notes || '';
          if (tEl) tEl.value = (d.record.tags || []).join(', ');
        }
      }).catch(() => {});
  }

  const rmaDocInp = document.getElementById('rma-doc-upload');
  if (rmaDocInp) {
    rmaDocInp.onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      fd.append('entityType', 'warranty');
      fd.append('entityId', w.id);
      fd.append('branch', w.branch || 'HCM01');
      fd.append('tags', 'rma,phieu-bao-hanh');
      fd.append('caption', f.name);
      const res = await apiFetch('/api/media/upload-file', { method: 'POST', body: fd });
      if (res.ok) {
        showToast(`Đã tải phiếu/tài liệu "${f.name}" lên MinIO S3!`);
        loadRmaDocs();
      }
    };
  }

  const rmaMongoForm = document.getElementById('rma-mongo-form');
  if (rmaMongoForm) {
    rmaMongoForm.onsubmit = async (e) => {
      e.preventDefault();
      const summary = (document.getElementById('rma-mongo-summary')?.value || '').trim();
      const notes = (document.getElementById('rma-mongo-notes')?.value || '').trim();
      const tags = (document.getElementById('rma-mongo-tags')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
      const res = await apiFetch('/api/unstructured/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          entityType: 'warranty',
          entityId: w.id,
          branch: w.branch || 'HCM01',
          title: `Phiếu ${w.id} · ${w.serial}`,
          summary: summary || w.issue,
          notes,
          tags,
          author: state.currentUser?.id || 'NV-02'
        })
      });
      if (res.ok) {
        state.unifiedResults = null;
        showToast(`Đã lưu nhật ký chẩn đoán ${w.id} vào MongoDB!`);
      }
    };
  }
}

function openCreateStaffAccountModal() {
  if (state.activeRole !== 'admin') {
    showToast('Chỉ Quản trị viên được tạo tài khoản nhân sự!', 'error');
    return;
  }
  openModal('Tạo / Cấp tài khoản đăng nhập ERP', `
    <form id="create-staff-acc-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã nhân viên *</label><input name="staffId" required placeholder="VD: NV-09" class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Họ và tên *</label><input name="name" required placeholder="VD: Trần Văn An" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Email đăng nhập *</label><input name="email" type="email" required placeholder="an.tran@techtoyou.vn" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Mật khẩu *</label><input name="password" type="password" required minlength="4" placeholder="Tối thiểu 4 ký tự" class="text-input" /></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group">
          <label class="field-label">Vai trò RBAC</label>
          <select name="rbacRole" class="select-input">
            <option value="nhan_vien">Nhân viên bán hàng (nhan_vien)</option>
            <option value="ky_thuat_vien">Kỹ thuật viên (ky_thuat_vien)</option>
            <option value="admin">Quản trị viên (admin)</option>
          </select>
        </div>
        <div class="field-group">
          <label class="field-label">Chi nhánh / Khu vực</label>
          <select name="branch" class="select-input">
            ${BRANCHES.map(b => `<option value="${b.id}">${b.code} · ${b.name} (${REGION_LABELS[b.region] || b.region})</option>`).join('')}
          </select>
        </div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Lưu tài khoản</button>
      </div>
    </form>
  `);
  document.getElementById('create-staff-acc-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const res = await apiFetch('/api/staff/account', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        staffId: fd.get('staffId').trim(),
        name: fd.get('name').trim(),
        email: fd.get('email').trim(),
        password: fd.get('password').trim(),
        rbacRole: fd.get('rbacRole'),
        branch: fd.get('branch')
      })
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.ok) {
      await refreshStaffAccounts();
      await hydrateAdminFromBackend();
      closeModal();
      render();
      showToast(`Đã tạo tài khoản ${data.email} (${ROLE_LABELS[data.rbacRole] || data.rbacRole})!`);
    } else {
      showToast(data.detail || data.message || 'Không thể tạo tài khoản!', 'error');
    }
  };
}

// =============================================================================
// Event Bindings
// =============================================================================

function openConfirmModal(title, message, onConfirm) {
  openModal(title, `
    <p style="margin:0;line-height:1.5;">${message}</p>
    <div class="modal-actions">
      <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy bỏ</button>
      <button id="confirm-ok-btn" type="button" class="btn btn-primary">Xác nhận thực hiện</button>
    </div>
  `);
  document.getElementById('confirm-ok-btn').onclick = () => {
    closeModal();
    onConfirm();
  };
}

function bindViewEvents() {
  document.querySelectorAll('.quick-nav').forEach(btn => {
    btn.onclick = () => {
      if (!isTabAllowed(btn.dataset.goto, state.activeRole)) {
        showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền truy cập mục này!`, 'error');
        return;
      }
      state.tab = btn.dataset.goto; render();
    };
  });
  const ovTrans = document.getElementById('overview-transfer-btn');
  if (ovTrans) ovTrans.onclick = openTransferModal;

  document.querySelectorAll('.complete-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền xác nhận điều chuyển!', 'error'); return; }
      const t = TRANSFERS.find(x => x.id === btn.dataset.tid);
      if (!t || t.status !== 'Đang vận chuyển') return;
      if (!INVENTORY[t.sku]) INVENTORY[t.sku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
      INVENTORY[t.sku][t.to] = (INVENTORY[t.sku][t.to] || 0) + t.qty;
      let moved = 0;
      for (const s of SERIALS) {
        if (s.sku === t.sku && s.branch === t.from && s.status === 'DangChuyen' && moved < t.qty) {
          s.status = 'TrongKho'; s.branch = t.to; moved++;
        }
      }
      t.status = 'Đã nhập kho';
      pushToBridge(); render();
      showToast(`Đã xác nhận nhập kho ${t.qty} ${t.sku} tại ${branchCode(t.to)} (${t.id})!`);
    };
  });
  document.querySelectorAll('.cancel-transfer-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('transfer-stock')) { showToast('Không có quyền hủy điều chuyển!', 'error'); return; }
      const t = TRANSFERS.find(x => x.id === btn.dataset.tid);
      if (!t || t.status !== 'Đang vận chuyển') return;
      INVENTORY[t.sku][t.from] = (INVENTORY[t.sku][t.from] || 0) + t.qty;
      let restored = 0;
      for (const s of SERIALS) {
        if (s.sku === t.sku && s.branch === t.from && s.status === 'DangChuyen' && restored < t.qty) {
          s.status = 'TrongKho'; restored++;
        }
      }
      t.status = 'Đã hủy';
      pushToBridge(); render();
      showToast(`Đã hủy phiếu ${t.id} và hoàn kho ${branchCode(t.from)}!`, 'warning');
    };
  });

  const bindSearch = (id, key) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.oninput = (e) => {
      const pos = e.target.selectionStart;
      state[key] = e.target.value;
      render();
      const next = document.getElementById(id);
      if (next) { next.focus(); if (pos !== null) next.setSelectionRange(pos, pos); }
    };
  };

  bindSearch('inv-search', 'searchProduct');
  const invCat = document.getElementById('inv-category');
  if (invCat) invCat.onchange = (e) => { state.categoryFilter = e.target.value; render(); };
  const invStatus = document.getElementById('inv-status');
  if (invStatus) invStatus.onchange = (e) => { state.stockStatusFilter = e.target.value; render(); };
  const addProdBtn = document.getElementById('add-product-btn');
  if (addProdBtn) addProdBtn.onclick = openAddProductModal;
  const invImpBtn = document.getElementById('inv-import-btn');
  if (invImpBtn) invImpBtn.onclick = openImportModal;

  document.querySelectorAll('.view-stock-btn').forEach(btn => {
    btn.onclick = () => openProductStockModal(btn.dataset.sku);
  });
  document.querySelectorAll('.edit-sku-btn').forEach(btn => {
    btn.onclick = () => openEditProductModal(btn.dataset.editSku);
  });
  document.querySelectorAll('.del-sku-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-inventory')) {
        showToast('Chỉ Quản trị viên được xóa sản phẩm khỏi CSDL!', 'error');
        return;
      }
      const sku = btn.dataset.delSku;
      const refs = getProductRefs(sku);
      if (refs.length > 0) {
        showToast(`Vi phạm khóa ngoại 3NF: không thể xóa ${sku} vì đang tham chiếu tại ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xác nhận xóa sản phẩm (SanPham)', `Bạn có chắc muốn xóa vĩnh viễn mã <strong>${escHtml(sku)}</strong> khỏi danh mục &amp; tồn kho?`, () => {
        const idx = PRODUCTS.findIndex(p => p.sku === sku);
        if (idx !== -1) {
          PRODUCTS.splice(idx, 1);
          delete INVENTORY[sku];
          pushToBridge(null, sku);
          render();
          showToast(`Đã xóa bản ghi ${sku} khỏi bảng SanPham.`);
        }
      });
    };
  });

  document.querySelectorAll('.order-filter-btn').forEach(btn => {
    btn.onclick = () => { state.orderStatusFilter = btn.dataset.ostatus; render(); };
  });
  bindSearch('order-search', 'searchOrder');
  const ordersCreateBtn = document.getElementById('orders-create-btn');
  if (ordersCreateBtn) ordersCreateBtn.onclick = openPOSModal;
  document.querySelectorAll('.quick-confirm-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('cancel-order')) { showToast('Không có quyền xác nhận đơn hàng!', 'error'); return; }
      advanceOrderStatus(btn.dataset.oid, 'Đang giao 2h');
      render();
      showToast(`Đã xác nhận đơn ${btn.dataset.oid} — chuyển sang Đang giao 2h!`);
    };
  });
  document.querySelectorAll('.quick-complete-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('cancel-order')) { showToast('Không có quyền hoàn tất đơn hàng!', 'error'); return; }
      advanceOrderStatus(btn.dataset.oid, 'Hoàn thành');
      render();
      showToast(`Đã hoàn tất đơn hàng ${btn.dataset.oid}!`);
    };
  });
  document.querySelectorAll('.cancel-order-btn').forEach(btn => {
    btn.onclick = () => {
      const oid = btn.dataset.oid;
      cancelOrder(oid);
      render();
      showToast(`Đã hủy đơn ${oid} và hoàn trả tồn kho chi nhánh!`, 'warning');
    };
  });
  document.querySelectorAll('.view-order-btn').forEach(btn => {
    btn.onclick = () => openOrderDetailModal(btn.dataset.oid);
  });
  document.querySelectorAll('.del-order-btn').forEach(btn => {
    btn.onclick = () => {
      if (state.activeRole !== 'admin') {
        showToast('Chỉ Quản trị viên được xóa đơn hàng!', 'error');
        return;
      }
      const oid = btn.dataset.delOid;
      const br = btn.dataset.delBranch || '';
      openConfirmModal('Xóa đơn hàng', `Xóa vĩnh viễn đơn hàng <strong>${escHtml(oid)}</strong> khỏi chi nhánh ${escHtml(br)}?`, async () => {
        const res = await apiFetch(`/api/orders/${encodeURIComponent(oid)}?branch=${encodeURIComponent(br)}`, { method: 'DELETE' });
        if (res.ok) {
          const idx = ORDERS.findIndex(o => o.id === oid);
          if (idx !== -1) ORDERS.splice(idx, 1);
          pushToBridge(null, null, { skipRemote: true });
          render();
          showToast(`Đã xóa đơn hàng ${oid}`);
        }
      });
    };
  });

  const pcTplForm = document.getElementById('pc-tpl-form');
  if (pcTplForm) {
    const syncDraftPreview = () => {
      const prevImages = Array.isArray(state.tplDraft.images) && state.tplDraft.images.length
        ? state.tplDraft.images
        : [state.tplDraft.image];
      state.tplDraft = {
        ...state.tplDraft,
        name: document.getElementById('tpl-name').value.trim() || 'PC TechToYou Custom',
        segment: document.getElementById('tpl-cat').value,
        cpu: document.getElementById('tpl-cpu').value.trim() || 'CPU',
        vga: document.getElementById('tpl-vga').value.trim() || 'VGA',
        ram: document.getElementById('tpl-ram').value.trim() || 'RAM',
        ssd: document.getElementById('tpl-ssd').value.trim() || 'SSD',
        oldPrice: Number(document.getElementById('tpl-old-price').value) || 0,
        price: Number(document.getElementById('tpl-price').value) || 0,
        images: prevImages
      };
      const d = state.tplDraft;
      const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
      setTxt('prev-segment', d.segment);
      const prevImg = document.getElementById('prev-img');
      if (prevImg) prevImg.src = d.image;
      setTxt('prev-name', d.name);
      setTxt('prev-cpu', d.cpu);
      setTxt('prev-vga', d.vga);
      setTxt('prev-ram', d.ram);
      setTxt('prev-ssd', d.ssd);
      setTxt('prev-price', fmtVND(d.price));
      setTxt('prev-photo-badge', `${d.images.length} ảnh`);
      const pct = d.oldPrice > d.price && d.oldPrice > 0 ? Math.round(((d.oldPrice - d.price) / d.oldPrice) * 100) : 0;
      const oldEl = document.getElementById('prev-old');
      const discEl = document.getElementById('prev-discount');
      if (oldEl) { oldEl.textContent = fmtVND(d.oldPrice); oldEl.style.display = pct > 0 ? '' : 'none'; }
      if (discEl) { discEl.textContent = `-${pct}%`; discEl.style.display = pct > 0 ? '' : 'none'; }
    };
    ['tpl-name', 'tpl-cat', 'tpl-cpu', 'tpl-vga', 'tpl-ram', 'tpl-ssd', 'tpl-old-price', 'tpl-price'].forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.oninput = syncDraftPreview;
        el.onchange = syncDraftPreview;
      }
    });
    const tplImgSel = document.getElementById('tpl-img');
    if (tplImgSel) {
      tplImgSel.onchange = (e) => {
        const val = e.target.value;
        state.tplDraft.image = val;
        if (!Array.isArray(state.tplDraft.images)) state.tplDraft.images = [];
        if (!state.tplDraft.images.includes(val)) state.tplDraft.images.unshift(val);
        render();
      };
    }
    const handleTplFiles = async (files) => {
      const uploaded = await uploadMediaToMinio(files, {
        entityType: 'product',
        entityId: state.editingTplSku || 'PC-TEMPLATE',
        branch: state.branch === 'ALL' ? 'HCM01' : state.branch,
        tags: ['pc-template', 'build-pc'],
        caption: state.tplDraft.name || 'Cấu hình PC mẫu'
      });
      if (!uploaded.urls.length) return;
      const existing = Array.isArray(state.tplDraft.images) ? state.tplDraft.images : [];
      state.tplDraft.images = [...uploaded.urls, ...existing].slice(0, 6);
      state.tplDraft.image = uploaded.urls[0];
      render();
      showToast(uploaded.dedupCount > 0
        ? `Đã tải lên ${uploaded.urls.length} ảnh (chống trùng lặp SHA-256: ${uploaded.dedupCount} ảnh tái dùng trên MinIO)!`
        : `Đã lưu ${uploaded.urls.length} ảnh lên MinIO S3!`);
    };
    const tplUploadInp = document.getElementById('tpl-upload-input');
    if (tplUploadInp) tplUploadInp.onchange = (e) => handleTplFiles(e.target.files);
    const tplUploadZone = document.getElementById('tpl-upload-zone');
    if (tplUploadZone) {
      tplUploadZone.ondragover = (e) => { e.preventDefault(); tplUploadZone.classList.add('drag-over'); };
      tplUploadZone.ondragleave = () => tplUploadZone.classList.remove('drag-over');
      tplUploadZone.ondrop = (e) => {
        e.preventDefault();
        tplUploadZone.classList.remove('drag-over');
        if (e.dataTransfer && e.dataTransfer.files) handleTplFiles(e.dataTransfer.files);
      };
    }
    document.querySelectorAll('[data-tpl-thumb]').forEach(el => {
      el.onclick = (ev) => {
        if (ev.target.closest('[data-tpl-del-img]')) return;
        const idx = Number(el.dataset.tplThumb);
        if (state.tplDraft.images && state.tplDraft.images[idx]) {
          state.tplDraft.image = state.tplDraft.images[idx];
          render();
        }
      };
    });
    document.querySelectorAll('[data-tpl-del-img]').forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const idx = Number(btn.dataset.tplDelImg);
        const next = (state.tplDraft.images || []).filter((_, i) => i !== idx);
        if (next.length) {
          state.tplDraft.images = next;
          if (!next.includes(state.tplDraft.image)) state.tplDraft.image = next[0];
          render();
        }
      };
    });
    const compList = PRODUCTS.filter(p => p.section !== 'pc' && p.category !== 'Laptop' && p.category !== 'PC Gaming');
    const bomBranchEl = document.getElementById('tpl-branch');
    const bomQtyEl = document.getElementById('tpl-build-qty');
    if (bomBranchEl) bomBranchEl.onchange = () => { state.tplDraft.branch = bomBranchEl.value; render(); };
    if (bomQtyEl) bomQtyEl.onchange = () => {
      const val = Math.max(state.editingTplSku ? 0 : 1, parseInt(bomQtyEl.value, 10) || 0);
      if (state.editingTplSku) state.tplDraft.extraQty = val;
      else state.tplDraft.buildQty = val;
      render();
    };
    document.querySelectorAll('.tpl-bom-sku').forEach(sel => {
      sel.onchange = () => {
        const idx = Number(sel.dataset.bomIdx);
        if (state.tplDraft.bom && state.tplDraft.bom[idx]) state.tplDraft.bom[idx].sku = sel.value;
        render();
      };
    });
    document.querySelectorAll('.tpl-bom-qty').forEach(inp => {
      inp.onchange = () => {
        const idx = Number(inp.dataset.bomQty);
        if (state.tplDraft.bom && state.tplDraft.bom[idx]) state.tplDraft.bom[idx].qty = Math.max(1, parseInt(inp.value, 10) || 1);
        render();
      };
    });
    document.querySelectorAll('.tpl-bom-rm').forEach(btn => {
      btn.onclick = () => {
        const idx = Number(btn.dataset.bomRm);
        if (state.tplDraft.bom && state.tplDraft.bom.length > 1) {
          state.tplDraft.bom.splice(idx, 1);
          render();
        }
      };
    });
    const addBomBtn = document.getElementById('tpl-add-bom-btn');
    if (addBomBtn) {
      addBomBtn.onclick = () => {
        if (!Array.isArray(state.tplDraft.bom)) state.tplDraft.bom = [];
        const unused = compList.find(p => !state.tplDraft.bom.some(b => b.sku === p.sku)) || compList[0];
        if (unused) state.tplDraft.bom.push({ sku: unused.sku, qty: 1 });
        render();
      };
    }

    const cancelEditBtn = document.getElementById('tpl-cancel-edit-btn');
    if (cancelEditBtn) {
      cancelEditBtn.onclick = () => {
        state.editingTplSku = null;
        state.tplDraft.extraQty = 0;
        render();
      };
    }

    const deductBomInventory = (bom, brId, pcUnits) => {
      if (!pcUnits || pcUnits <= 0) return { ok: true };
      const needMap = {};
      (bom || []).forEach(it => {
        if (it.sku) needMap[it.sku] = (needMap[it.sku] || 0) + Math.max(1, Number(it.qty) || 1) * pcUnits;
      });
      for (const [compSku, need] of Object.entries(needMap)) {
        const avail = getStock(compSku, brId);
        if (avail < need) {
          const pName = findProduct(compSku)?.name || compSku;
          return { ok: false, message: `Kho ${branchCode(brId)} không đủ linh kiện "${pName}" (Cần ${need}, còn ${avail})!` };
        }
      }
      for (const [compSku, need] of Object.entries(needMap)) {
        if (!INVENTORY[compSku]) INVENTORY[compSku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
        INVENTORY[compSku][brId] = Math.max(0, (INVENTORY[compSku][brId] || 0) - need);
      }
      return { ok: true, deducted: Object.keys(needMap).length };
    };

    pcTplForm.onsubmit = (e) => {
      e.preventDefault();
      syncDraftPreview();
      const isAdmin = state.activeRole === 'admin';
      if (!isAdmin && !state.editingTplSku) {
        showToast('Kỹ thuật viên chỉ được chỉnh sửa thông số & ảnh của cấu hình PC mẫu đã có!', 'error');
        return;
      }
      const d = state.tplDraft;
      const brId = d.branch || (state.branch === 'ALL' ? 'HCM01' : state.branch);
      const bom = (Array.isArray(d.bom) ? d.bom : []).filter(it => it && it.sku).map(it => ({ sku: it.sku, qty: Math.max(1, Number(it.qty) || 1) }));
      const cpuL = d.cpu.toLowerCase();
      const pcCat = (cpuL.includes('ryzen') || cpuL.includes('amd') || /^r[579]\b/i.test(d.cpu)) ? 'ryzen'
        : (cpuL.includes('i7') || cpuL.includes('i9') || cpuL.includes('ultra')) ? 'i7' : 'i5';

      if (state.editingTplSku) {
        const existing = findProduct(state.editingTplSku);
        if (existing) {
          const extraUnits = Math.max(0, parseInt(d.extraQty, 10) || 0);
          if (extraUnits > 0) {
            const checkBom = deductBomInventory(bom.length ? bom : existing.bom, brId, extraUnits);
            if (!checkBom.ok) { showToast(checkBom.message, 'error'); return; }
            if (!INVENTORY[existing.sku]) INVENTORY[existing.sku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
            INVENTORY[existing.sku][brId] = (INVENTORY[existing.sku][brId] || 0) + extraUnits;
          }
          existing.name = d.name;
          existing.segment = d.segment;
          existing.pcCat = pcCat;
          if (isAdmin) {
            existing.price = d.price;
            existing.oldPrice = d.oldPrice > d.price ? d.oldPrice : null;
          }
          existing.image = d.image;
          existing.gallery = Array.isArray(d.images) && d.images.length ? [...d.images] : [d.image];
          existing.chipSpecs = [d.cpu, d.vga, d.ram, d.ssd];
          if (bom.length) existing.bom = bom;
          existing.assemblyBranch = brId;
          const editSku = state.editingTplSku;
          state.editingTplSku = null;
          state.tplDraft.extraQty = 0;
          pushToBridge();
          render();
          showToast(extraUnits > 0
            ? `Đã lắp thêm ${extraUnits} bộ ${editSku} (trừ linh kiện kho ${branchCode(brId)}) & cập nhật Storefront!`
            : `Đã cập nhật cấu hình ${editSku} lên Storefront!`);
          return;
        }
        state.editingTplSku = null;
      }

      const buildQty = Math.max(1, parseInt(d.buildQty, 10) || 1);
      const resBom = deductBomInventory(bom, brId, buildQty);
      if (!resBom.ok) {
        showToast(resBom.message, 'error');
        return;
      }

      let sku = 'TTY-PC-' + Math.floor(1000 + Math.random() * 9000);
      while (findProduct(sku)) sku = 'TTY-PC-' + Math.floor(1000 + Math.random() * 9000);
      const prod = {
        sku,
        name: d.name,
        category: 'PC Gaming',
        segment: d.segment,
        section: 'pc',
        pcCat,
        brand: 'TechToYou',
        price: d.price,
        oldPrice: d.oldPrice > d.price ? d.oldPrice : null,
        warranty: 36,
        minStock: 3,
        image: d.image,
        gallery: Array.isArray(d.images) && d.images.length ? [...d.images] : [d.image],
        chipSpecs: [d.cpu, d.vga, d.ram, d.ssd],
        bom,
        assemblyBranch: brId
      };
      PRODUCTS.unshift(prod);
      INVENTORY[sku] = { HCM01: 0, HCM02: 0, HN01: 0, HN02: 0, DN01: 0 };
      INVENTORY[sku][brId] = buildQty;
      pushToBridge(prod);
      render();
      showToast(`Đã lắp ${buildQty} bộ ${d.name} (${sku}) tại ${branchCode(brId)} — đã trừ ${bom.length} loại linh kiện tương ứng & đăng lên Storefront!`);
    };
  }
  document.querySelectorAll('.edit-tpl-btn').forEach(btn => {
    btn.onclick = () => {
      const p = findProduct(btn.dataset.editTpl);
      if (!p) return;
      const chips = Array.isArray(p.chipSpecs) ? p.chipSpecs : ['CPU', 'VGA', 'RAM', 'SSD'];
      state.editingTplSku = p.sku;
      state.tplDraft = {
        name: p.name,
        segment: p.segment || 'PC Gaming',
        cpu: chips[0] || 'CPU',
        vga: chips[1] || 'VGA',
        ram: chips[2] || 'RAM',
        ssd: chips[3] || 'SSD',
        oldPrice: p.oldPrice || 0,
        price: p.price,
        image: p.image || 'assets/products/PC-WHITE.jpg',
        images: (Array.isArray(p.gallery) && p.gallery.length) ? [...p.gallery] : [p.image || 'assets/products/PC-WHITE.jpg'],
        branch: p.assemblyBranch || (state.branch === 'ALL' ? 'HCM01' : state.branch),
        buildQty: 1,
        extraQty: 0,
        bom: Array.isArray(p.bom) && p.bom.length ? p.bom.map(b => ({ ...b })) : [
          { sku: 'CPU-AMD7800X3D', qty: 1 },
          { sku: 'GPU-NV4070S', qty: 1 },
          { sku: 'RAM-COR32D5', qty: 1 },
          { sku: 'SSD-SAM990P1T', qty: 1 }
        ]
      };
      render();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    };
  });
  document.querySelectorAll('.del-tpl-btn').forEach(btn => {
    btn.onclick = () => {
      const sku = btn.dataset.delTpl;
      const refs = getProductRefs(sku);
      if (refs.length > 0) {
        showToast(`Không thể gỡ ${sku} vì đang nằm trong ${refs.join(', ')}!`, 'error');
        return;
      }
      const idx = PRODUCTS.findIndex(p => p.sku === sku);
      if (idx !== -1) {
        const prod = PRODUCTS[idx];
        // Restore unsold BOM components back into branch inventory when unpublishing
        if (Array.isArray(prod.bom) && INVENTORY[sku]) {
          BRANCHES.forEach(b => {
            const rem = INVENTORY[sku][b.id] || 0;
            if (rem > 0) {
              prod.bom.forEach(it => {
                if (it.sku && INVENTORY[it.sku]) {
                  INVENTORY[it.sku][b.id] = (INVENTORY[it.sku][b.id] || 0) + rem * Math.max(1, Number(it.qty) || 1);
                }
              });
            }
          });
        }
        PRODUCTS.splice(idx, 1);
        delete INVENTORY[sku];
        if (state.editingTplSku === sku) state.editingTplSku = null;
        pushToBridge(null, sku);
        render();
        showToast(`Đã gỡ cấu hình PC ${sku} & hoàn trả linh kiện chưa bán về kho.`);
      }
    };
  });

  const createAccBtn = document.getElementById('open-create-staff-acc-btn');
  if (createAccBtn) createAccBtn.onclick = openCreateStaffAccountModal;

  document.querySelectorAll('.acc-role-sel').forEach(sel => {
    sel.onchange = async () => {
      if (state.activeRole !== 'admin') {
        showToast('Chỉ Quản trị viên được đổi vai trò tài khoản!', 'error');
        render();
        return;
      }
      const sid = sel.dataset.accSid;
      const br = sel.dataset.accBranch || 'HCM01';
      const nextRole = normalizeRole(sel.value);
      const res = await apiFetch(`/api/staff/${encodeURIComponent(sid)}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rbacRole: nextRole, branch: br })
      });
      if (res.ok) {
        const st = findStaff(sid);
        if (st) st.rbacRole = nextRole;
        await refreshStaffAccounts();
        render();
        showToast(`Đã cập nhật vai trò ${sid} → ${ROLE_LABELS[nextRole]}`);
      }
    };
  });

  document.querySelectorAll('.del-acc-btn').forEach(btn => {
    btn.onclick = () => {
      if (state.activeRole !== 'admin') return;
      const sid = btn.dataset.delAcc;
      openConfirmModal('Xóa tài khoản nhân sự', `Xóa tài khoản đăng nhập của <strong>${escHtml(sid)}</strong>?`, async () => {
        const res = await apiFetch(`/api/staff/${encodeURIComponent(sid)}`, { method: 'DELETE' });
        if (res.ok) {
          await refreshStaffAccounts();
          render();
          showToast(`Đã xóa tài khoản ${sid}`);
        }
      });
    };
  });

  document.querySelectorAll('.perm-toggle').forEach(chk => {
    chk.onchange = () => {
      if (state.activeRole !== 'admin') {
        chk.checked = !chk.checked;
        showToast('Chỉ Quản trị viên được sửa ma trận phân quyền!', 'error');
        return;
      }
      const perm = RBAC_PERMS.find(p => p.id === chk.dataset.pid);
      if (perm) {
        perm[chk.dataset.role] = chk.checked;
        pushToBridge();
        render();
        showToast(`Đã cập nhật quyền "${perm.title}" cho ${ROLE_LABELS[chk.dataset.role]}`);
      }
    };
  });
  document.querySelectorAll('.staff-role-sel').forEach(sel => {
    sel.onchange = async () => {
      if (state.activeRole !== 'admin') {
        showToast('Chỉ Quản trị viên được đổi vai trò nhân sự!', 'error');
        render();
        return;
      }
      const st = findStaff(sel.dataset.sid);
      if (st) {
        st.rbacRole = normalizeRole(sel.value);
        pushToBridge();
        await refreshStaffAccounts();
        render();
        showToast(`Đã đổi vai trò ${st.name} sang ${ROLE_LABELS[st.rbacRole]}`);
      }
    };
  });

  document.querySelectorAll('.partner-sub-btn').forEach(btn => {
    btn.onclick = () => { state.partnerSubTab = btn.dataset.sub; state.searchPartner = ''; render(); };
  });
  bindSearch('partner-search', 'searchPartner');
  const addCustBtn = document.getElementById('add-customer-btn');
  if (addCustBtn) addCustBtn.onclick = openAddCustomerModal;
  document.querySelectorAll('.edit-cust-btn').forEach(btn => {
    btn.onclick = () => openEditCustomerModal(btn.dataset.editCust);
  });
  document.querySelectorAll('.del-cust-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('delete-customers')) { showToast('Chỉ Quản trị viên được xóa khách hàng!', 'error'); return; }
      const cid = btn.dataset.delCust;
      const refs = getCustomerRefs(cid);
      if (refs.length > 0) {
        showToast(`Không thể xóa ${cid} vì đang liên kết với ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xóa khách hàng', `Xóa khách hàng <strong>${escHtml(cid)}</strong>?`, () => {
        const idx = CUSTOMERS.findIndex(c => c.id === cid);
        if (idx !== -1) { CUSTOMERS.splice(idx, 1); pushToBridge(); render(); showToast(`Đã xóa khách hàng ${cid}`); }
      });
    };
  });

  const addSupBtn = document.getElementById('add-supplier-btn');
  if (addSupBtn) addSupBtn.onclick = () => openSupplierModal(null);
  document.querySelectorAll('.edit-sup-btn').forEach(btn => {
    btn.onclick = () => openSupplierModal(btn.dataset.editSup);
  });
  document.querySelectorAll('.del-sup-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-suppliers')) { showToast('Chỉ Quản trị viên được xóa Nhà cung cấp!', 'error'); return; }
      const sid = btn.dataset.delSup;
      const refs = getSupplierRefs(sid);
      if (refs.length > 0) {
        showToast(`Không thể xóa ${sid} vì đã có ${refs.join(', ')}!`, 'error');
        return;
      }
      openConfirmModal('Xóa nhà cung cấp', `Xóa nhà cung cấp <strong>${escHtml(sid)}</strong>?`, () => {
        const idx = SUPPLIERS.findIndex(s => s.id === sid);
        if (idx !== -1) { SUPPLIERS.splice(idx, 1); pushToBridge(); render(); showToast(`Đã xóa Nhà cung cấp ${sid}`); }
      });
    };
  });
  const openImpBtn = document.getElementById('open-import-btn');
  if (openImpBtn) openImpBtn.onclick = openImportModal;

  document.querySelectorAll('.edit-branch-btn').forEach(btn => {
    btn.onclick = () => openEditBranchModal(btn.dataset.editBranch);
  });
  const addStaffBtn = document.getElementById('add-staff-btn');
  if (addStaffBtn) addStaffBtn.onclick = () => openStaffModal(null);
  document.querySelectorAll('.edit-staff-btn').forEach(btn => {
    btn.onclick = () => openStaffModal(btn.dataset.editStaff);
  });
  document.querySelectorAll('.del-staff-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('manage-branches')) { showToast('Chỉ Quản trị viên được xóa nhân sự!', 'error'); return; }
      const sid = btn.dataset.delStaff;
      openConfirmModal('Xóa nhân sự', `Xóa nhân sự <strong>${escHtml(sid)}</strong> khỏi chi nhánh?`, () => {
        const idx = STAFF.findIndex(s => s.id === sid);
        if (idx !== -1) { STAFF.splice(idx, 1); pushToBridge(); render(); showToast(`Đã xóa nhân sự ${sid}`); }
      });
    };
  });

  bindSearch('rma-search', 'searchWarranty');
  const newRmaBtn = document.getElementById('new-rma-btn');
  if (newRmaBtn) newRmaBtn.onclick = openNewRMAModal;
  document.querySelectorAll('.rma-status-sel').forEach(sel => {
    sel.onchange = () => {
      const w = WARRANTIES.find(x => x.id === sel.dataset.rmaId);
      if (!w) return;
      w.status = sel.value;
      const realSerial = SERIALS.find(s => s.serial === w.serial);
      if (realSerial) {
        realSerial.status = (sel.value === 'Đã trả khách' || sel.value === 'Đã đổi mới') ? 'DaBan' : 'BaoHanh';
      }
      pushToBridge();
      render();
      showToast(`Đã cập nhật tiến độ ${w.id} → ${sel.value}`);
    };
  });
  document.querySelectorAll('.view-rma-detail-btn').forEach(btn => {
    btn.onclick = () => openWarrantyDetailModal(btn.dataset.rmaDetail);
  });
  document.querySelectorAll('.del-rma-btn').forEach(btn => {
    btn.onclick = () => {
      if (!canPerform('delete-warranty')) { showToast('Chỉ Quản trị viên được xóa phiếu RMA!', 'error'); return; }
      const wid = btn.dataset.delRma;
      openConfirmModal('Xóa phiếu bảo hành', `Xóa phiếu RMA <strong>${escHtml(wid)}</strong>?`, () => {
        const idx = WARRANTIES.findIndex(w => w.id === wid);
        if (idx !== -1) { WARRANTIES.splice(idx, 1); pushToBridge(); render(); showToast(`Đã xóa phiếu ${wid}`); }
      });
    };
  });

  const refreshClusterBtn = document.getElementById('cluster-refresh-btn');
  if (refreshClusterBtn) {
    refreshClusterBtn.onclick = async () => {
      const res = await refreshClusterStatus();
      showToast(res ? `Đã cập nhật trạng thái ${res.onlineNodes}/${res.totalNodes} nodes PostgreSQL & MongoDB/MinIO` : 'Không kết nối được Backend cụm DB', res ? 'success' : 'error');
    };
  }
  const branchPick = document.getElementById('cluster-demo-branch');
  if (branchPick) {
    branchPick.onchange = () => { state.clusterDemoBranchId = Number(branchPick.value) || 3; };
  }
  document.querySelectorAll('.cluster-demo-btn').forEach(btn => {
    btn.onclick = async () => {
      const mode = btn.dataset.mode;
      const bSel = document.getElementById('cluster-demo-branch');
      const branchId = Number(bSel ? bSel.value : state.clusterDemoBranchId) || 3;
      state.clusterDemoBranchId = branchId;
      try {
        const r = await apiFetch('/api/cluster/query-demo', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode, branch_id: branchId })
        });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        state.clusterDemoResult = await r.json();
        render();
        showToast('Đã thực thi truy vấn phân tán trực tiếp trên PostgreSQL 16!');
      } catch (err) {
        showToast('Lỗi truy vấn cụm PostgreSQL: ' + (err.message || err), 'error');
      }
    };
  });

  document.querySelectorAll('.cluster-routine-btn').forEach(btn => {
    btn.onclick = async () => {
      const routine = btn.dataset.routine;
      const bSel = document.getElementById('cluster-demo-branch');
      const branchId = Number(bSel ? bSel.value : state.clusterDemoBranchId) || 1;
      try {
        const r = await apiFetch('/api/cluster/run-routine', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ routine, branch_id: branchId })
        });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        state.clusterRoutineResult = await r.json();
        await refreshClusterStatus();
        render();
        showToast(state.clusterRoutineResult.message || 'Đã chạy Stored Procedure / Trigger trên PostgreSQL!');
      } catch (err) {
        showToast('Lỗi thực thi routine: ' + (err.message || err), 'error');
      }
    };
  });

  const uniForm = document.getElementById('unified-search-form');
  if (uniForm) {
    uniForm.onsubmit = (e) => {
      e.preventDefault();
      state.unifiedQuery = (document.getElementById('unified-search-input')?.value || '').trim();
      state.unifiedEntityType = document.getElementById('unified-type-sel')?.value || 'ALL';
      runUnifiedSearch();
    };
  }
  const uniTypeSel = document.getElementById('unified-type-sel');
  if (uniTypeSel) {
    uniTypeSel.onchange = (e) => {
      state.unifiedEntityType = e.target.value;
      state.unifiedQuery = (document.getElementById('unified-search-input')?.value || '').trim();
      runUnifiedSearch();
    };
  }
  document.querySelectorAll('.unified-chip').forEach(btn => {
    btn.onclick = () => {
      state.unifiedQuery = btn.dataset.uq || '';
      runUnifiedSearch();
    };
  });
}

const sidebar = document.getElementById('sidebar');
const backdrop = document.getElementById('sidebar-backdrop');
const toggleSidebar = (open) => {
  sidebar.classList.toggle('open', open);
  backdrop.classList.toggle('hidden', !open);
};

document.getElementById('mobile-menu-btn').onclick = () => toggleSidebar(true);
document.getElementById('close-sidebar-btn').onclick = () => toggleSidebar(false);
backdrop.onclick = () => toggleSidebar(false);

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.onclick = () => {
    const targetTab = btn.dataset.tab;
    if (!isTabAllowed(targetTab, state.activeRole)) {
      enforceRouteGuard(targetTab, { notify: true });
      render();
      return;
    }
    state.tab = targetTab;
    try { window.history.replaceState(null, '', `${window.location.pathname}#${targetTab}`); } catch (_) {}
    toggleSidebar(false);
    render();
    if (targetTab === 'unified' && state.unifiedResults === null) {
      runUnifiedSearch();
    } else if (targetTab === 'cluster') {
      refreshClusterStatus();
    } else if (targetTab === 'rbac') {
      refreshStaffAccounts().then(render);
    }
  };
});

const dbPillEl = document.getElementById('db-status-pill');
if (dbPillEl) {
  dbPillEl.onclick = () => {
    if (!isTabAllowed('cluster', state.activeRole)) {
      showToast('Tài khoản của bạn không có quyền truy cập mục này.', 'warning');
      return;
    }
    state.tab = 'cluster';
    try { window.history.replaceState(null, '', `${window.location.pathname}#cluster`); } catch (_) {}
    render();
    refreshClusterStatus();
  };
}

document.getElementById('branch-select').onchange = (e) => { state.branch = e.target.value; render(); };
document.getElementById('open-transfer-btn').onclick = openTransferModal;
document.getElementById('open-pos-btn').onclick = openPOSModal;
document.getElementById('mobile-pos-btn').onclick = openPOSModal;
document.getElementById('open-add-sku-btn').onclick = openAddProductModal;
document.getElementById('modal-close').onclick = closeModal;
document.getElementById('modal-root').onclick = (e) => { if (e.target.id === 'modal-root') closeModal(); };

const savedTheme = localStorage.getItem('techtoyou_theme');
if (savedTheme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
document.getElementById('theme-toggle-btn').onclick = () => {
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const next = isDark ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('techtoyou_theme', next);
};

async function applyAuthenticatedSession(staff) {
  state.currentUser = staff;
  state.activeRole = normalizeRole(staff.rbacRole || staff.role);
  if (state.activeRole === 'nhan_vien') {
    const allowed = Array.isArray(staff.allowedBranches) && staff.allowedBranches.length ? staff.allowedBranches : [staff.branch || 'HN01'];
    state.branch = allowed.includes(staff.branch) ? staff.branch : allowed[0];
  } else {
    state.branch = 'ALL';
  }
  showAppShell();
  const reqTab = getRequestedTabFromUrl();
  enforceRouteGuard(reqTab || staff.defaultTab || ROLE_DEFAULT_TAB[state.activeRole], { notify: Boolean(reqTab && !isTabAllowed(reqTab, state.activeRole)) });
  render();
  await hydrateAdminFromBackend();
  if (state.tab === 'unified' && state.unifiedResults === null) {
    runUnifiedSearch();
  }
}

const gateForm = document.getElementById('auth-gate-form');
if (gateForm) {
  gateForm.onsubmit = async (e) => {
    e.preventDefault();
    const idInp = document.getElementById('gate-identifier');
    const pwInp = document.getElementById('gate-password');
    const errEl = document.getElementById('auth-gate-error');
    if (errEl) errEl.classList.add('hidden');
    const identifier = (idInp?.value || '').trim();
    const password = (pwInp?.value || '').trim();
    try {
      const res = await fetch('/api/staff/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier, password })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok || !data.token || !data.staff) {
        showAuthGate(data.detail || data.message || 'Sai email/mã nhân viên hoặc mật khẩu.');
        return;
      }
      setStaffToken(data.token);
      if (pwInp) pwInp.value = '';
      await applyAuthenticatedSession(data.staff);
      showToast(`Xin chào ${data.staff.name} (${ROLE_LABELS[state.activeRole]})`);
    } catch (_) {
      showAuthGate('Không thể kết nối tới máy chủ xác thực Backend.');
    }
  };
}

const logoutBtn = document.getElementById('staff-logout-btn');
if (logoutBtn) {
  logoutBtn.onclick = async () => {
    try { await apiFetch('/api/staff/logout', { method: 'POST' }); } catch (_) {}
    setStaffToken('');
    state.currentUser = null;
    state.clusterStatus = null;
    state.staffAccounts = [];
    showAuthGate('');
    showToast('Đã đăng xuất khỏi hệ thống.');
  };
}

window.addEventListener('hashchange', () => {
  if (!state.currentUser) return;
  const reqTab = getRequestedTabFromUrl();
  if (reqTab) {
    const blocked = !isTabAllowed(reqTab, state.activeRole);
    enforceRouteGuard(reqTab, { notify: blocked });
    render();
    if (!blocked && state.tab === 'unified' && state.unifiedResults === null) runUnifiedSearch();
    if (!blocked && state.tab === 'cluster') refreshClusterStatus();
  }
});

(async function initApp() {
  const tok = getStaffToken();
  if (!tok) {
    showAuthGate('');
    return;
  }
  try {
    const res = await fetch('/api/staff/me', {
      headers: { Authorization: `Bearer ${tok}` },
      cache: 'no-store'
    });
    if (res.ok) {
      const data = await res.json();
      if (data && data.ok && data.staff) {
        await applyAuthenticatedSession(data.staff);
        return;
      }
    }
  } catch (_) {}
  setStaffToken('');
  showAuthGate('');
})();

/* ---- UX: searchable combobox (type-to-filter dropdown) for long <select data-search> lists ---- */
(function () {
  const norm = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  function enhance(sel) {
    if (sel.dataset.enhanced) return;
    sel.dataset.enhanced = '1';
    const wrap = document.createElement('div');
    wrap.className = 'combo';
    wrap.style.cssText = sel.getAttribute('style') || '';
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'text-input combo-input';
    input.autocomplete = 'off';
    input.placeholder = sel.dataset.search || 'Gõ để tìm...';
    input.setAttribute('role', 'combobox');
    const list = document.createElement('ul');
    list.className = 'combo-list hidden';
    list.setAttribute('role', 'listbox');
    sel.style.display = 'none';
    sel.parentNode.insertBefore(wrap, sel);
    wrap.append(input, list, sel);
    let active = -1, shown = [];
    const label = () => sel.options[sel.selectedIndex]?.textContent.trim() || '';
    const place = () => {
      const r = input.getBoundingClientRect();
      const below = window.innerHeight - r.bottom;
      list.style.left = r.left + 'px';
      list.style.width = r.width + 'px';
      if (below < 200 && r.top > below) { list.style.top = 'auto'; list.style.bottom = (window.innerHeight - r.top + 2) + 'px'; }
      else { list.style.bottom = 'auto'; list.style.top = (r.bottom + 2) + 'px'; }
    };
    const render = q => {
      const toks = norm(q).split(/\s+/).filter(Boolean);
      shown = [...sel.options].filter(o => { const t = norm(o.textContent + ' ' + o.value); return toks.every(k => t.includes(k)); });
      active = Math.max(0, shown.findIndex(o => o.value === sel.value));
      list.innerHTML = shown.length
        ? shown.slice(0, 80).map((o, i) => `<li role="option" data-i="${i}" class="combo-opt${i === active ? ' active' : ''}${o.value === sel.value ? ' selected' : ''}">${o.textContent}</li>`).join('') + (shown.length > 80 ? `<li class="combo-empty">… còn ${shown.length - 80} kết quả, gõ thêm để lọc</li>` : '')
        : '<li class="combo-empty">Không tìm thấy kết quả phù hợp</li>';
    };
    const open = filter => { render(filter); place(); list.classList.remove('hidden'); list.querySelector('.active')?.scrollIntoView({ block: 'nearest' }); };
    const close = () => { list.classList.add('hidden'); input.value = label(); };
    const choose = o => {
      if (!o) return;
      const changed = sel.value !== o.value;
      sel.value = o.value;
      input.value = label();
      list.classList.add('hidden');
      if (changed) sel.dispatchEvent(new Event('change', { bubbles: true }));
    };
    input.value = label();
    input.addEventListener('focus', () => { input.select(); open(''); });
    input.addEventListener('click', () => { if (list.classList.contains('hidden')) { input.select(); open(''); } });
    input.addEventListener('input', () => open(input.value));
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (list.classList.contains('hidden')) return open('');
        active = Math.min(Math.max(active + (e.key === 'ArrowDown' ? 1 : -1), 0), Math.min(shown.length, 80) - 1);
        list.querySelectorAll('.combo-opt').forEach((li, i) => li.classList.toggle('active', i === active));
        list.querySelector('.active')?.scrollIntoView({ block: 'nearest' });
      } else if (e.key === 'Enter') {
        if (!list.classList.contains('hidden')) { e.preventDefault(); choose(shown[active]); }
      } else if (e.key === 'Escape') {
        if (!list.classList.contains('hidden')) { e.stopPropagation(); close(); }
      } else if (e.key === 'Tab') close();
    });
    list.addEventListener('mousedown', e => {
      e.preventDefault();
      const li = e.target.closest('.combo-opt');
      if (li) choose(shown[Number(li.dataset.i)]);
    });
    input.addEventListener('blur', () => setTimeout(close, 120));
    window.addEventListener('scroll', () => { if (!list.classList.contains('hidden')) place(); }, true);
  }
  const scan = () => document.querySelectorAll('select[data-search]:not([data-enhanced])').forEach(enhance);
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  scan();
})();
