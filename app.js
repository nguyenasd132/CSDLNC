// =============================================================================
// TechToYou Admin & CSDL ERP (chuẩn 3NF, đồng bộ 5 chi nhánh & Storefront)
// =============================================================================

const BRANCHES = [
  { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM', address: '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', manager: 'Trần Minh Khôi', staffCount: 18, target: 4200, status: 'Hoạt động' },
  { id: 'HCM02', code: 'CN-HCM02', name: 'Thủ Đức, TP.HCM', address: '45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM', manager: 'Lê Hoàng Nam', staffCount: 14, target: 3100, status: 'Hoạt động' },
  { id: 'HN01',  code: 'CN-HN01',  name: 'Cầu Giấy, Hà Nội', address: '215 Xuân Thủy, Cầu Giấy, Hà Nội', manager: 'Phạm Thu Hà', staffCount: 16, target: 3600, status: 'Hoạt động' },
  { id: 'HN02',  code: 'CN-HN02',  name: 'Hai Bà Trưng, HN', address: '89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội', manager: 'Đỗ Quang Dũng', staffCount: 15, target: 3400, status: 'Hoạt động' },
  { id: 'DN01',  code: 'CN-DN01',  name: 'Hải Châu, Đà Nẵng', address: '162 Hàm Nghi, Hải Châu, Đà Nẵng', manager: 'Võ Thị Lan Anh', staffCount: 11, target: 2200, status: 'Bảo trì kho' }
];

const STAFF = [
  { id: 'NV-01', name: 'Trần Minh Khôi', email: 'khoi.tran@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'admin', branch: 'HCM01', shift: 'Full-time', performance: '112% KPI' },
  { id: 'NV-02', name: 'Nguyễn Gia Bảo', email: 'bao.nguyen@techtoyou.vn', role: 'Tư vấn Build PC', rbacRole: 'tech', branch: 'HCM01', shift: 'Ca sáng', performance: '98% KPI' },
  { id: 'NV-03', name: 'Lê Hoàng Nam', email: 'nam.le@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'admin', branch: 'HCM02', shift: 'Full-time', performance: '105% KPI' },
  { id: 'NV-04', name: 'Trần Hữu Lộc', email: 'loc.tran@techtoyou.vn', role: 'Kỹ thuật viên lắp ráp', rbacRole: 'tech', branch: 'HCM02', shift: 'Ca chiều', performance: '108% KPI' },
  { id: 'NV-05', name: 'Phạm Thu Hà', email: 'ha.pham@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'sales', branch: 'HN01', shift: 'Full-time', performance: '118% KPI' },
  { id: 'NV-06', name: 'Vũ Ngọc Ánh', email: 'anh.vu@techtoyou.vn', role: 'Tư vấn bán hàng', rbacRole: 'sales', branch: 'HN01', shift: 'Ca sáng', performance: '101% KPI' },
  { id: 'NV-07', name: 'Đỗ Quang Dũng', email: 'dung.do@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'sales', branch: 'HN02', shift: 'Full-time', performance: '94% KPI' },
  { id: 'NV-08', name: 'Võ Thị Lan Anh', email: 'anh.vo@techtoyou.vn', role: 'Quản lý chi nhánh', rbacRole: 'sales', branch: 'DN01', shift: 'Full-time', performance: '89% KPI' }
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
  { sku: 'TTY-PC-7800X3D', name: 'PC TechToYou Ryzen 7 7800X3D / RTX 5070 12GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'ryzen', brand: 'TechToYou', price: 48680000, oldPrice: 53990000, warranty: 36, minStock: 3, image: 'assets/products/PC-WHITE.jpg', chipSpecs: ['R7 7800X3D', 'RTX 5070', '32GB DDR5', '1TB Gen4'] },
  { sku: 'TTY-PC-14400F',  name: 'PC TechToYou Intel i5-14400F / RTX 3050 6GB', category: 'PC Gaming', segment: 'PC Gaming', section: 'pc', pcCat: 'i5', brand: 'TechToYou', price: 18290000, oldPrice: 19380000, warranty: 36, minStock: 4, image: 'assets/products/PC-BLACK.jpg', chipSpecs: ['i5-14400F', 'RTX 3050', '16GB DDR4', '512GB SSD'] },
  { sku: 'GPU-NV4070S',    name: 'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', category: 'VGA', brand: 'ASUS', price: 17990000, warranty: 36, minStock: 5, image: 'assets/products/GPU-NV4070S.webp' },
  { sku: 'CPU-AMD7800X3D', name: 'AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz)', category: 'CPU', brand: 'AMD', price: 10490000, warranty: 36, minStock: 6, image: 'assets/products/CPU-AMD7800X3D.webp' },
  { sku: 'CPU-INT14700K',  name: 'Intel Core i7-14700K (20C/28T, 5.6GHz)', category: 'CPU', brand: 'Intel', price: 10890000, warranty: 36, minStock: 5, image: 'assets/products/CPU-INT14700K.jpg' },
  { sku: 'MB-B650TOMA',    name: 'MSI MAG B650 TOMAHAWK WIFI DDR5', category: 'Mainboard', brand: 'MSI', price: 5490000, warranty: 36, minStock: 9, image: 'assets/products/MB-B650TOMA.webp' },
  { sku: 'RAM-COR32D5',    name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000', category: 'RAM', brand: 'Corsair', price: 3290000, warranty: 36, minStock: 8, image: 'assets/products/RAM-COR32D5.webp' },
  { sku: 'SSD-SAM990P1T',  name: 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', category: 'SSD', brand: 'Samsung', price: 2890000, warranty: 60, minStock: 10, image: 'assets/products/SSD-SAM990P1T.webp' },
  { sku: 'MON-LG27GP850',  name: 'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz', category: 'Màn hình', brand: 'LG', price: 7990000, warranty: 24, minStock: 8, image: 'assets/products/MON-LG27GP850.jpg' },
  { sku: 'LAP-ROG16G',     name: 'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070', category: 'Laptop', brand: 'ASUS', price: 52990000, warranty: 24, minStock: 4, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'LAP-AC-ANV15',   name: 'Laptop Gaming Acer Nitro V 15 ANV15-51-58AN', category: 'Laptop', brand: 'ACER', price: 20990000, warranty: 24, minStock: 5, image: 'assets/products/LAP-ROG16G.webp' },
  { sku: 'PSU-RM850E',     name: 'Corsair RM850e 850W 80 Plus Gold ATX 3.0', category: 'Nguồn PSU', brand: 'Corsair', price: 3190000, warranty: 84, minStock: 6, image: 'assets/products/PSU-RM850E.webp' }
];

// Bảng TonKhoChiNhanh (MaCN, MaSKU, SoLuongTon)
const INVENTORY = {
  'TTY-PC-7800X3D': { HCM01: 9,  HCM02: 4,  HN01: 6,  HN02: 3, DN01: 2 },
  'TTY-PC-14400F':  { HCM01: 12, HCM02: 8,  HN01: 10, HN02: 6, DN01: 4 },
  'GPU-NV4070S':    { HCM01: 12, HCM02: 7,  HN01: 9,  HN02: 3, DN01: 4 },
  'CPU-AMD7800X3D': { HCM01: 15, HCM02: 4,  HN01: 11, HN02: 8, DN01: 2 },
  'CPU-INT14700K':  { HCM01: 9,  HCM02: 6,  HN01: 7,  HN02: 5, DN01: 3 },
  'MB-B650TOMA':    { HCM01: 8,  HCM02: 5,  HN01: 4,  HN02: 6, DN01: 1 },
  'RAM-COR32D5':    { HCM01: 22, HCM02: 14, HN01: 18, HN02: 9, DN01: 6 },
  'SSD-SAM990P1T':  { HCM01: 26, HCM02: 11, HN01: 14, HN02: 7, DN01: 5 },
  'MON-LG27GP850':  { HCM01: 7,  HCM02: 3,  HN01: 6,  HN02: 2, DN01: 4 },
  'LAP-ROG16G':     { HCM01: 4,  HCM02: 2,  HN01: 3,  HN02: 1, DN01: 0 },
  'LAP-AC-ANV15':   { HCM01: 18, HCM02: 10, HN01: 12, HN02: 8, DN01: 5 },
  'PSU-RM850E':     { HCM01: 14, HCM02: 9,  HN01: 10, HN02: 4, DN01: 5 }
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

const CATEGORY_REVENUE = [
  { label: 'PC Gaming & Build PC', amount: 1320000000, pct: 46, color: 'var(--brand-crimson)' },
  { label: 'Laptop Gaming & Văn phòng', amount: 795000000, pct: 28, color: 'var(--brand-navy)' },
  { label: 'VGA & Linh kiện rời', amount: 485500000, pct: 17, color: 'var(--tertiary)' },
  { label: 'Màn hình & Gaming Gear', amount: 240000000, pct: 9, color: 'var(--success)' }
];

const ROLE_LABELS = {
  admin: 'Quản trị viên',
  sales: 'Nhân viên bán hàng',
  tech: 'Kỹ thuật viên PC'
};

const RBAC_PERMS = [
  { id: 'overview', tab: 'overview', title: 'Xem báo cáo doanh thu & thống kê', desc: 'Truy cập KPI doanh thu, biểu đồ và chỉ số tài chính', admin: true, sales: false, tech: false },
  { id: 'inventory', tab: 'inventory', title: 'Quản lý CSDL sản phẩm & tồn kho', desc: 'Xem tồn kho linh kiện, cập nhật giá và thêm SKU mới', admin: true, sales: true, tech: true },
  { id: 'orders', tab: 'orders', title: 'Xác nhận & Tạo đơn hàng tại quầy', desc: 'Duyệt đơn đặt hàng online và lập hóa đơn POS trực tiếp', admin: true, sales: true, tech: false },
  { id: 'pc-templates', tab: 'pc-templates', title: 'Dựng & Đăng cấu hình PC mẫu', desc: 'Lắp sẵn bộ PC mẫu và xuất bản lên Trang chủ bán hàng', admin: true, sales: false, tech: true },
  { id: 'partners', tab: 'partners', title: 'Quản lý Khách hàng & Nhà cung cấp', desc: 'Tra cứu khách hàng, tạo phiếu nhập kho từ NCC', admin: true, sales: true, tech: false },
  { id: 'branches', tab: 'branches', title: 'Quản lý Chi nhánh & Nhân sự', desc: 'Theo dõi hiệu suất 5 Showroom và danh sách nhân sự', admin: true, sales: false, tech: false },
  { id: 'warranty', tab: 'warranty', title: 'Tiếp nhận Bảo hành & Serial (RMA)', desc: 'Tra cứu Serial tự động JOIN khách hàng & tiếp nhận RMA', admin: true, sales: true, tech: true },
  { id: 'rbac', tab: 'rbac', title: 'Quản lý nhân sự & Phân quyền', desc: 'Chỉnh sửa ma trận quyền hạn và gán vai trò tài khoản', admin: true, sales: false, tech: false }
];

const state = {
  tab: 'overview',
  branch: 'ALL',
  activeRole: 'admin',
  searchProduct: '',
  categoryFilter: 'ALL',
  stockStatusFilter: 'ALL',
  orderStatusFilter: 'ALL',
  searchOrder: '',
  partnerSubTab: 'customers',
  searchPartner: '',
  searchWarranty: '',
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
    images: ['assets/products/PC-WHITE.jpg']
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

function showToast(msg) {
  const el = document.getElementById('toast');
  const txt = document.getElementById('toast-msg');
  if (!el) return;
  if (txt) txt.textContent = msg;
  else el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add('hidden'), 3000);
}

function openModal(title, html) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal-root').classList.remove('hidden');
}

function closeModal() {
  document.getElementById('modal-root').classList.add('hidden');
}

function isTabAllowed(tab, role) {
  if (role === 'admin') return true;
  const perm = RBAC_PERMS.find(p => p.tab === tab);
  return perm ? !!perm[role] : true;
}

function applySidebarPermissions() {
  const tag = document.getElementById('sidebar-role-tag');
  if (tag) {
    tag.textContent = state.activeRole === 'admin' ? 'ADMIN & CSDL' : ROLE_LABELS[state.activeRole].toUpperCase();
  }
  document.querySelectorAll('.nav-btn').forEach(btn => {
    const allowed = isTabAllowed(btn.dataset.tab, state.activeRole);
    btn.classList.toggle('locked', !allowed);
    const lock = btn.querySelector('.nav-lock');
    if (lock) lock.classList.toggle('hidden', allowed);
  });
  const roleDesc = document.querySelector('.admin-profile .user-name');
  const roleMail = document.querySelector('.admin-profile .user-role');
  if (roleDesc && roleMail) {
    roleDesc.textContent = ROLE_LABELS[state.activeRole];
    roleMail.textContent = state.activeRole === 'admin' ? 'admin@techtoyou.vn' : (state.activeRole === 'sales' ? 'sales@techtoyou.vn · Xem trước' : 'tech@techtoyou.vn · Xem trước');
  }
}

function advanceOrderStatus(oid, nextStatus) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return;
  o.items.forEach(it => {
    const prod = findProduct(it.sku);
    const warrantyEnd = `29/11/${2026 + Math.floor((prod?.warranty || 36) / 12)}`;
    const already = SERIALS.filter(s => s.orderId === o.id && s.sku === it.sku).length;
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
  try {
    const raw = localStorage.getItem(BRIDGE_KEY);
    if (raw) {
      const br = JSON.parse(raw);
      const wo = br.webOrders?.find(x => x.id === o.id);
      if (wo) wo.status = nextStatus;
      localStorage.setItem(BRIDGE_KEY, JSON.stringify(br));
    }
  } catch (_) {}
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

// Sync bridge persistence
const BRIDGE_KEY = 'techcore_web_bridge_v1';
function pushToBridge(customProduct, deletedSku) {
  try {
    const raw = localStorage.getItem(BRIDGE_KEY);
    const br = raw ? JSON.parse(raw) : {};
    br.inventory = { ...INVENTORY };
    br.customers = CUSTOMERS.map(c => ({ ...c }));
    br.customProducts = Array.isArray(br.customProducts) ? br.customProducts : [];
    br.deletedSkus = Array.isArray(br.deletedSkus) ? br.deletedSkus : [];
    br.productMedia = br.productMedia && typeof br.productMedia === 'object' ? br.productMedia : {};
    br.orderBuildPhotos = br.orderBuildPhotos && typeof br.orderBuildPhotos === 'object' ? br.orderBuildPhotos : {};
    br.rbacPerms = RBAC_PERMS.map(p => ({ id: p.id, sales: p.sales, tech: p.tech }));
    br.staffRoles = STAFF.reduce((acc, s) => { acc[s.id] = s.rbacRole; return acc; }, {});
    br.activeRole = state.activeRole;

    PRODUCTS.forEach(p => {
      if (Array.isArray(p.gallery) && p.gallery.length) {
        br.productMedia[p.sku] = { image: p.image, gallery: p.gallery };
      }
    });
    ORDERS.forEach(o => {
      if (Array.isArray(o.buildPhotos) && o.buildPhotos.length) {
        br.orderBuildPhotos[o.id] = o.buildPhotos;
        const wo = br.webOrders?.find(x => x.id === o.id);
        if (wo) wo.buildPhotos = o.buildPhotos;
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
      br.customProducts = br.customProducts.filter(p => p.sku !== deletedSku);
      if (!br.deletedSkus.includes(deletedSku)) br.deletedSkus.push(deletedSku);
    }
    localStorage.setItem(BRIDGE_KEY, JSON.stringify(br));
  } catch (_) {}
}

function syncFromStorefront() {
  try {
    const raw = localStorage.getItem(BRIDGE_KEY);
    if (!raw) return;
    const br = JSON.parse(raw);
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
        if (!deletedSet.has(p.sku) && !PRODUCTS.some(x => x.sku === p.sku)) PRODUCTS.unshift(p);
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
    if (Array.isArray(br.customers)) {
      br.customers.forEach(c => {
        if (!CUSTOMERS.some(x => x.id === c.id)) CUSTOMERS.unshift(c);
      });
    }
    if (Array.isArray(br.webOrders)) {
      br.webOrders.forEach(wo => {
        if (!ORDERS.some(x => x.id === wo.id)) {
          ORDERS.unshift({
            id: wo.id, branch: wo.branch, customerId: wo.customerId, staffId: null,
            channel: 'Website', orderType: 'Website', paymentMethod: wo.paymentMethod || 'COD',
            address: wo.address, date: wo.date, status: wo.status,
            buildPhotos: Array.isArray(wo.buildPhotos) ? wo.buildPhotos : [],
            items: wo.items.map(i => ({ sku: i.sku, qty: i.qty, price: i.price }))
          });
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
        if (perm) { perm.sales = !!saved.sales; perm.tech = !!saved.tech; }
      });
    }
    if (br.staffRoles) {
      STAFF.forEach(s => { if (br.staffRoles[s.id]) s.rbacRole = br.staffRoles[s.id]; });
    }
  } catch (_) {}
}

// =============================================================================
// Render Views
// =============================================================================

function render() {
  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === state.tab);
  });
  applySidebarPermissions();

  const titles = {
    overview: ['Tổng quan & Thống kê hệ thống', `Đồng bộ dữ liệu thời gian thực chuẩn 3NF tại ${branchName(state.branch)} · 29/11/2026`],
    inventory: ['Quản lý Sản phẩm & Tồn kho linh kiện', `Bảng SanPham, TonKhoChiNhanh & ThietBi_Serial tại ${branchName(state.branch)}`],
    orders: ['Quản lý Đơn hàng & Tạo đơn trực tiếp', `Xác nhận đơn online, tạo đơn POS tại quầy & cấp Serial tại ${branchName(state.branch)}`],
    'pc-templates': ['Xây dựng Cấu hình PC Mẫu đăng trang bán hàng', 'Nhân viên kỹ thuật lắp sẵn cấu hình, định giá combo và xuất bản trực tiếp lên Trang Chủ TechToYou'],
    partners: ['Khách hàng & Nhà cung cấp', 'Bảng KhachHang, NhaCungCap & PhieuNhapKho toàn chuỗi'],
    branches: ['Quản lý Chi nhánh & Nhân sự', 'Hiệu suất 5 Showroom (ChiNhanh) và đội ngũ NhanVien'],
    warranty: ['Bảo hành & Tra cứu Serial (RMA)', 'Tra cứu Serial tự động JOIN Sản phẩm, Khách hàng & Hạn bảo hành'],
    rbac: ['Phân quyền & Quản lý Vai trò (RBAC)', 'Thiết lập quyền truy cập theo vai trò và xem trước giao diện hiển thị của từng nhóm nhân sự']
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
  else if (state.tab === 'rbac') container.innerHTML = renderRBAC();

  bindViewEvents();
}

function renderOverview() {
  const scopedOrders = state.branch === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === state.branch);
  const completedOrders = scopedOrders.filter(o => o.status !== 'Đã hủy');
  const pendingWeb = scopedOrders.filter(o => o.status === 'Chờ xác nhận').length;
  const totalUnits = PRODUCTS.reduce((s, p) => s + getStock(p.sku, state.branch), 0);
  const lowStockProducts = PRODUCTS.filter(p => getStock(p.sku, state.branch) <= getMinThreshold(p, state.branch));
  const series = REVENUE_SERIES[state.branch] || REVENUE_SERIES.ALL;
  const weekRevenue = series.reduce((a, b) => a + b, 0);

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
        <span class="kpi-meta" style="color:var(--success);">+18.4% so với tuần trước · ${branchName(state.branch)}</span>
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
          <button id="overview-transfer-btn" type="button" class="btn btn-outline btn-sm">+ Tạo phiếu mới</button>
        </div>
        <div class="list-divide">
          ${TRANSFERS.map(t => {
            const prod = findProduct(t.sku);
            return `
              <div>
                <div>
                  <div class="fw-600" style="font-size:13.5px;">${prod ? prod.name : t.sku} (SL: ${t.qty})</div>
                  <div class="muted">${t.id} · ${branchCode(t.from)} → ${branchCode(t.to)} · ${t.time}</div>
                </div>
                <span class="badge ${t.status === 'Đã nhập kho' ? 'badge-success' : 'badge-info'}">${t.status}</span>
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
          <input id="inv-search" type="search" class="text-input" style="max-width:260px;" value="${state.searchProduct}" placeholder="Tìm mã SKU hoặc tên linh kiện..." />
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
          <button id="inv-import-btn" type="button" class="btn btn-outline btn-sm">+ Nhập kho NCC</button>
          <button id="add-product-btn" type="button" class="btn btn-primary btn-sm">+ Thêm sản phẩm</button>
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
                      <img src="${imgSrc}" alt="${p.name}" onerror="this.style.display='none'" style="width:40px;height:40px;object-fit:contain;background:#fff;border:1px solid var(--border);border-radius:6px;padding:3px;flex-shrink:0;" />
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
                      <button data-sku="${p.sku}" type="button" class="btn btn-outline btn-sm view-stock-btn">Kho &amp; Serial</button>
                      <button data-del-sku="${p.sku}" type="button" class="icon-btn del-sku-btn" title="Xóa bản ghi" aria-label="Xóa bản ghi" style="border-color:transparent;color:var(--outline);">
                        <span class="material-symbols-outlined" style="font-size:18px;">delete</span>
                      </button>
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
  const scoped = state.branch === 'ALL' ? ORDERS : ORDERS.filter(o => o.branch === state.branch);
  const cntPending = scoped.filter(o => o.status === 'Chờ xác nhận').length;
  const cntAssembling = scoped.filter(o => o.status === 'Đang lắp ráp').length;
  const cntShipping = scoped.filter(o => o.status === 'Đang giao 2h').length;
  const doneOrders = scoped.filter(o => o.status === 'Hoàn thành');
  const doneRev = doneOrders.reduce((s, o) => s + orderTotal(o), 0);

  const filtered = ORDERS.filter(o => {
    const cust = findCustomer(o.customerId);
    const matchBranch = state.branch === 'ALL' || o.branch === state.branch;
    const matchStatus = state.orderStatusFilter === 'ALL' || o.status === state.orderStatusFilter;
    const q = state.searchOrder.trim().toLowerCase();
    const matchSearch = !q || o.id.toLowerCase().includes(q) || (cust && (cust.name.toLowerCase().includes(q) || cust.phone.includes(q)));
    return matchBranch && matchStatus && matchSearch;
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
          <button id="orders-create-btn" type="button" class="btn btn-primary btn-sm">+ Tạo đơn hàng trực tiếp</button>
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
              const actionBtn = o.status === 'Chờ xác nhận'
                ? `<button data-oid="${o.id}" type="button" class="btn btn-primary btn-sm quick-confirm-btn">Xác nhận đơn</button>`
                : (o.status === 'Đang lắp ráp' || o.status === 'Đang giao 2h')
                  ? `<button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm quick-complete-btn" style="border-color:var(--success);color:var(--success);">Hoàn tất</button>`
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
                    <div style="display:inline-flex;align-items:center;gap:6px;">
                      ${actionBtn}
                      <button data-oid="${o.id}" type="button" class="btn btn-outline btn-sm view-order-btn">Chi tiết</button>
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

  return `
    <div class="grid-12">
      <div class="card" style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <h2 style="margin:0;font-size:17px;font-weight:600;">Thông số cấu hình PC mẫu</h2>
          <span class="badge badge-info">Đồng bộ trực tiếp Storefront</span>
        </div>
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
              <label for="tpl-old-price">Giá niêm yết (VNĐ)</label>
              <input id="tpl-old-price" name="oldPrice" type="number" min="0" step="10000" class="text-input tabular" value="${oldP}" />
            </div>
            <div class="field">
              <label for="tpl-price">Giá bán thực tế (VNĐ)</label>
              <input id="tpl-price" name="price" type="number" min="1000000" step="10000" class="text-input tabular" value="${curP}" required />
            </div>
          </div>
          <div class="modal-actions" style="justify-content:flex-start;">
            <button id="tpl-publish-btn" type="submit" class="btn btn-primary">
              <span class="material-symbols-outlined" aria-hidden="true">publish</span>
              Đăng bán lên Trang chủ Storefront
            </button>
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
                      <button data-del-tpl="${p.sku}" type="button" class="btn btn-outline btn-sm del-tpl-btn" style="color:var(--primary);">Gỡ bán</button>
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
  const roleMeta = {
    admin: { badge: 'badge-crimson', tag: 'Toàn quyền CSDL', desc: 'Quản trị toàn bộ 5 chi nhánh, cấu hình phân quyền RBAC và báo cáo tài chính.' },
    sales: { badge: 'badge-info', tag: 'Bán hàng & POS', desc: 'Tạo đơn POS tại quầy, xác nhận đơn online, CSKH và tra cứu bảo hành.' },
    tech: { badge: 'badge-warning', tag: 'Kỹ thuật & Build PC', desc: 'Dựng cấu hình PC mẫu, xem tồn linh kiện và tiếp nhận kiểm tra RMA.' }
  };

  return `
    <div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <div>
        <div class="fw-600" style="font-size:15px;">Xem trước giao diện theo vai trò (Role Preview)</div>
        <div class="muted" style="font-size:12.5px;">Chọn vai trò để kiểm tra các tab bị khóa trên thanh điều hướng bên trái theo thời gian thực.</div>
      </div>
      <div class="role-switcher-bar">
        ${['admin', 'sales', 'tech'].map(r => `
          <button data-role-switch="${r}" type="button" class="role-switch-btn ${state.activeRole === r ? 'active' : ''}">${ROLE_LABELS[r]}</button>
        `).join('')}
      </div>
    </div>

    <div class="role-cards-grid">
      ${['admin', 'sales', 'tech'].map(r => {
        const meta = roleMeta[r];
        const allowedCnt = r === 'admin' ? RBAC_PERMS.length : RBAC_PERMS.filter(p => p[r]).length;
        const staffCnt = STAFF.filter(s => s.rbacRole === r).length;
        return `
          <article data-role-card="${r}" class="card role-card ${state.activeRole === r ? 'active' : ''}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <h3 style="margin:0;font-size:16px;font-weight:700;">${ROLE_LABELS[r]}</h3>
              <span class="badge ${meta.badge}">${meta.tag}</span>
            </div>
            <p class="muted" style="margin:8px 0 12px;font-size:12.5px;line-height:1.45;">${meta.desc}</p>
            <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:600;border-top:1px solid var(--border);padding-top:10px;">
              <span style="color:var(--primary);">${allowedCnt}/${RBAC_PERMS.length} module được phép</span>
              <span class="muted">${staffCnt} nhân sự</span>
            </div>
          </article>
        `;
      }).join('')}
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <h2 style="margin:0;font-size:17px;font-weight:600;">Ma trận phân quyền hệ thống (RBAC Matrix)</h2>
        <span class="mono muted">Đồng bộ tức thời Sidebar &amp; LocalStorage</span>
      </div>
      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr>
              <th>Chức năng / Module ERP</th>
              <th class="text-center">Quản trị viên</th>
              <th class="text-center">Nhân viên bán hàng</th>
              <th class="text-center">Kỹ thuật viên PC</th>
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
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="sales" ${p.sales ? 'checked' : ''} aria-label="Sales ${p.title}" />
                </td>
                <td class="text-center">
                  <input type="checkbox" class="perm-check perm-toggle" data-pid="${p.id}" data-role="tech" ${p.tech ? 'checked' : ''} aria-label="Tech ${p.title}" />
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <h2 style="margin:0;font-size:17px;font-weight:600;">Phân công vai trò nhân sự chi nhánh (${STAFF.length})</h2>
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
            ${STAFF.map(s => `
              <tr>
                <td class="mono fw-600" style="color:var(--tertiary);">${s.id}</td>
                <td><div class="fw-600">${s.name}</div><div class="muted">${s.email}</div></td>
                <td>${branchCode(s.branch)}</td>
                <td>${s.role}</td>
                <td>
                  <select data-sid="${s.id}" class="select-input staff-role-sel" style="min-width:165px;">
                    <option value="admin" ${s.rbacRole === 'admin' ? 'selected' : ''}>Quản trị viên</option>
                    <option value="sales" ${s.rbacRole === 'sales' ? 'selected' : ''}>Nhân viên bán hàng</option>
                    <option value="tech" ${s.rbacRole === 'tech' ? 'selected' : ''}>Kỹ thuật viên PC</option>
                  </select>
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderPartners() {
  const q = state.searchPartner.trim().toLowerCase();
  const isCust = state.partnerSubTab === 'customers';
  const custRows = CUSTOMERS.filter(c => !q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.phone.includes(q));
  const suppRows = SUPPLIERS.filter(s => !q || s.id.toLowerCase().includes(q) || s.name.toLowerCase().includes(q) || s.taxCode.includes(q));
  const scopedPOs = state.branch === 'ALL' ? PURCHASE_ORDERS : PURCHASE_ORDERS.filter(p => p.branch === state.branch);

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:14px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <button data-sub="customers" type="button" class="btn btn-sm partner-sub-btn ${isCust ? 'btn-primary' : 'btn-outline'}">Khách hàng (${CUSTOMERS.length})</button>
          <button data-sub="suppliers" type="button" class="btn btn-sm partner-sub-btn ${!isCust ? 'btn-primary' : 'btn-outline'}">Nhà cung cấp &amp; Nhập kho (${SUPPLIERS.length})</button>
          <input id="partner-search" type="search" class="text-input" style="max-width:260px;" value="${state.searchPartner}" placeholder="${isCust ? 'Tìm tên, SĐT, mã KH...' : 'Tìm tên NCC, mã số thuế...'}" />
        </div>
        ${isCust
          ? `<button id="add-customer-btn" type="button" class="btn btn-primary btn-sm">+ Thêm khách hàng</button>`
          : `<button id="open-import-btn" type="button" class="btn btn-primary btn-sm">+ Tạo phiếu nhập kho</button>`
        }
      </div>

      ${isCust ? `
        <div class="table-wrap table-navy">
          <table>
            <thead>
              <tr><th>Mã KH</th><th>Họ tên khách hàng</th><th>Số điện thoại</th><th>Email</th><th>Hạng thành viên</th><th class="text-center">Số đơn</th><th class="text-right">Tổng chi tiêu</th></tr>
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
                    <td><span class="badge ${c.tier.includes('VIP') || c.tier === 'Vàng' ? 'badge-crimson' : 'badge-neutral'}">${c.tier}</span></td>
                    <td class="text-center fw-600">${cOrders.length}</td>
                    <td class="text-right fw-600" style="color:var(--primary);">${fmtVND(spent)}</td>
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
              <tr><th>Mã NCC</th><th>Tên nhà cung cấp</th><th>Mã số thuế</th><th>SĐT &amp; Email</th><th>Địa chỉ kho</th></tr>
            </thead>
            <tbody>
              ${suppRows.map(s => `
                <tr>
                  <td class="mono muted">${s.id}</td>
                  <td class="fw-600">${s.name}</td>
                  <td class="mono">${s.taxCode}</td>
                  <td><div>${s.phone}</div><div class="muted">${s.email}</div></td>
                  <td class="muted">${s.address}</td>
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
  return `
    <div class="grid-2">
      ${BRANCHES.map(b => {
        const rev = REVENUE_SERIES[b.id].reduce((a, c) => a + c, 0);
        return `
          <div class="card" style="${state.branch === b.id ? 'border-color: var(--brand-crimson);' : ''}">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span class="mono fw-600" style="color:var(--primary);">${b.code}</span>
              <span class="badge ${b.status === 'Hoạt động' ? 'badge-success' : 'badge-warning'}">${b.status}</span>
            </div>
            <div class="fw-600" style="font-size:16px;margin-top:6px;">Showroom ${b.name}</div>
            <div class="muted" style="margin-bottom:12px;">${b.address}</div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding-top:10px;border-top:1px solid var(--border);font-size:12.5px;">
              <div><div class="muted">Quản lý</div><div class="fw-600">${b.manager}</div></div>
              <div><div class="muted">Nhân sự</div><div class="fw-600 tabular">${b.staffCount} người</div></div>
              <div><div class="muted">DT tuần</div><div class="fw-600 tabular" style="color:var(--primary);">${fmtTrieu(rev)}</div></div>
            </div>
          </div>
        `;
      }).join('')}
    </div>

    <div class="card card-flush">
      <div class="card-head-navy">
        <h2 style="margin:0;font-size:16px;font-weight:600;">Danh sách Nhân sự &amp; Kỹ thuật viên (${branchName(state.branch)})</h2>
        <span class="mono" style="font-size:12px;color:#CBD5E1;">${scopedStaff.length} nhân sự</span>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0;">
        <table>
          <thead>
            <tr><th>Mã NV</th><th>Họ và tên</th><th>Chức vụ</th><th>Chi nhánh</th><th>Ca làm việc</th><th class="text-right">Hiệu suất</th></tr>
          </thead>
          <tbody>
            ${scopedStaff.map(s => `
              <tr>
                <td class="mono muted">${s.id}</td>
                <td class="fw-600">${s.name}</td>
                <td>${s.role}</td>
                <td>${branchCode(s.branch)}</td>
                <td class="muted">${s.shift}</td>
                <td class="text-right fw-600" style="color:var(--success);">${s.performance}</td>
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

  return `
    <div class="card" style="display:flex;flex-direction:column;gap:12px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-filters">
          <input id="rma-search" type="search" class="text-input" style="max-width:340px;" value="${state.searchWarranty}" placeholder="Tra cứu mã RMA, Serial, SĐT khách, linh kiện..." />
        </div>
        <button id="new-rma-btn" type="button" class="btn btn-primary btn-sm">+ Tiếp nhận bảo hành (Tra cứu Serial)</button>
      </div>

      <div class="muted">
        Serial đã xuất bán có thể thử tra cứu ngay: ${soldSerials.slice(0, 4).map(s => `<span class="mono fw-600" style="color:var(--tertiary);">${s.serial}</span>`).join(' · ')}
      </div>

      <div class="table-wrap table-navy">
        <table>
          <thead>
            <tr><th>Mã RMA</th><th>Serial Number</th><th>Linh kiện (JOIN SP) &amp; Lỗi</th><th>Khách hàng (JOIN KH)</th><th>CN tiếp nhận</th><th>Hạn BH</th><th>Tiến độ</th></tr>
          </thead>
          <tbody class="tabular">
            ${filtered.length === 0 ? `<tr><td colspan="7" class="text-center muted" style="padding:28px;">Không tìm thấy phiếu bảo hành khớp từ khóa.</td></tr>` : filtered.map(w => {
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
                  <td><span class="badge ${w.status.includes('Đã') ? 'badge-success' : 'badge-warning'}">${w.status}</span></td>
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
  openModal('Điều chuyển kho liên chi nhánh (sp_DieuChuyenKho)', `
    <form id="transfer-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh xuất kho</label><select name="from" class="select-input">${BRANCHES.map(b => `<option value="${b.id}">${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Chi nhánh nhận hàng</label><select name="to" class="select-input">${BRANCHES.map((b, i) => `<option value="${b.id}" ${i === 3 ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Linh kiện điều chuyển</label><select name="sku" class="select-input">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Số lượng</label><input name="qty" type="number" min="1" max="50" value="2" class="text-input" /></div>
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
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    if (from === to) { showToast('Chi nhánh xuất và nhận phải khác nhau!'); return; }
    if (getStock(sku, from) < qty) { showToast(`Kho ${branchCode(from)} chỉ còn ${getStock(sku, from)} SP!`); return; }
    INVENTORY[sku][from] -= qty;
    INVENTORY[sku][to] = (INVENTORY[sku][to] || 0) + qty;
    let moved = 0;
    for (const s of SERIALS) {
      if (s.sku === sku && s.branch === from && s.status === 'TrongKho' && moved < qty) {
        s.branch = to;
        moved++;
      }
    }
    TRANSFERS.unshift({ id: 'DC-1128-' + (TRANSFERS.length + 10), from, to, sku, qty, time: 'Vừa xong', status: 'Đã nhập kho' });
    pushToBridge();
    closeModal(); render(); showToast(`Đã điều chuyển ${qty} ${sku} từ ${branchCode(from)} → ${branchCode(to)}`);
  };
}

function openPOSModal() {
  const defaultBranch = state.branch === 'ALL' ? 'HCM01' : state.branch;
  openModal('Tạo đơn bán hàng / Build PC (sp_TaoDonBanHang)', `
    <form id="pos-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh bán (MaCN)</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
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

      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chọn linh kiện (MaSKU)</label><select name="sku" class="select-input">${PRODUCTS.map(p => `<option value="${p.sku}">${p.name} (${fmtVND(p.price)})</option>`).join('')}</select></div>
        <div class="form-grid-2">
          <div class="field-group"><label class="field-label">Số lượng</label><input name="qty" type="number" min="1" max="10" value="1" class="text-input" /></div>
          <div class="field-group"><label class="field-label">Thanh toán</label><select name="paymentMethod" class="select-input"><option>Chuyển khoản</option><option>Tiền mặt</option><option>Thẻ / Trả góp</option></select></div>
        </div>
      </div>

      <div class="modal-actions">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Hủy</button>
        <button type="submit" class="btn btn-primary">Xuất hóa đơn &amp; Cấp Serial</button>
      </div>
    </form>
  `);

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
    const branch = fd.get('branch'), sku = fd.get('sku');
    const qty = Math.max(1, parseInt(fd.get('qty'), 10) || 1);
    const prod = findProduct(sku);
    if (getStock(sku, branch) < qty) { showToast(`Kho ${branchCode(branch)} không đủ hàng!`); return; }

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
        CUSTOMERS.unshift({ id: customerId, name: custName, phone: custPhone, email: custEmail, tier: custTier });
      }
    }

    INVENTORY[sku][branch] -= qty;
    const newId = 'DH-2611-' + (85 + ORDERS.length);
    const warrantyEnd = `29/11/${2026 + Math.floor(prod.warranty / 12)}`;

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

    ORDERS.unshift({
      id: newId, branch, customerId, staffId: 'NV-02',
      orderType: fd.get('orderType'), paymentMethod: fd.get('paymentMethod'),
      date: 'Vừa xong', status: 'Hoàn thành',
      items: [{ sku, qty, price: prod.price }]
    });
    pushToBridge();
    closeModal(); state.tab = 'orders'; render(); showToast(`Đã tạo đơn ${newId} cho ${custName} (${customerId})!`);
  };
}

function openImportModal() {
  const defaultBranch = state.branch === 'ALL' ? 'HCM01' : state.branch;
  openModal('Nhập kho từ Nhà cung cấp (PhieuNhapKho)', `
    <form id="import-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Chi nhánh nhập</label><select name="branch" class="select-input">${BRANCHES.map(b => `<option value="${b.id}" ${b.id === defaultBranch ? 'selected' : ''}>${b.code} · ${b.name}</option>`).join('')}</select></div>
        <div class="field-group"><label class="field-label">Nhà cung cấp</label><select name="supplierId" class="select-input">${SUPPLIERS.map(s => `<option value="${s.id}">${s.name}</option>`).join('')}</select></div>
      </div>
      <div class="field-group"><label class="field-label">Linh kiện nhập</label><select name="sku" class="select-input">${PRODUCTS.map(p => `<option value="${p.sku}">${p.sku} — ${p.name}</option>`).join('')}</select></div>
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
        <div class="field-group"><label class="field-label">Hạng thành viên</label><select name="tier" class="select-input"><option>Thành viên</option><option>Bạc</option><option>Vàng</option><option>VIP / Doanh nghiệp</option></select></div>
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
    const id = 'KH-' + String(CUSTOMERS.length + 1).padStart(3, '0');
    CUSTOMERS.unshift({ id, name: fd.get('name'), phone: fd.get('phone'), email: fd.get('email') || '-', tier: fd.get('tier') });
    pushToBridge();
    closeModal(); render(); showToast(`Đã thêm khách hàng ${id}`);
  };
}

function openAddProductModal() {
  let uploadedGallery = [];
  openModal('Thêm bản ghi sản phẩm mới (SanPham)', `
    <form id="add-prod-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Mã SKU *</label><input name="sku" required placeholder="VGA-GB-5080" class="text-input mono" /></div>
        <div class="field-group"><label class="field-label">Danh mục</label><select name="category" class="select-input"><option>PC Gaming</option><option>Laptop</option><option>CPU</option><option>VGA</option><option>Mainboard</option><option>RAM</option><option>SSD</option><option>Màn hình</option><option>Nguồn PSU</option></select></div>
      </div>
      <div class="field-group"><label class="field-label">Tên sản phẩm *</label><input name="name" required placeholder="Card màn hình Gigabyte RTX 5080 Gaming OC" class="text-input" /></div>
      <div class="form-grid-2">
        <div class="field-group"><label class="field-label">Hãng SX</label><input name="brand" required value="TechToYou" class="text-input" /></div>
        <div class="field-group"><label class="field-label">Giá bán (VNĐ)</label><input name="price" type="number" required min="100000" step="10000" value="31990000" class="text-input tabular" /></div>
      </div>
      <div class="field-group"><label class="field-label">Số lượng tồn ban đầu (CN-HCM01)</label><input name="stock" type="number" required min="0" value="10" class="text-input tabular" /></div>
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
      showToast(`Mã SKU ${sku} đã tồn tại trong bảng SanPham!`);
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
      warranty: 36,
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

function openProductStockModal(sku) {
  const p = findProduct(sku);
  if (!p) return;
  const serialRows = SERIALS.filter(s => s.sku === sku && (state.branch === 'ALL' || s.branch === state.branch));
  const gallery = (Array.isArray(p.gallery) && p.gallery.length) ? p.gallery : [p.image];

  openModal(`Kho & Hình ảnh · ${p.sku}`, `
    <div><div class="fw-600" style="font-size:15px;">${p.name}</div><div class="muted">${p.category} · ${p.brand} · ${fmtVND(p.price)} · BH ${p.warranty} tháng</div></div>
    <div style="display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span class="fw-600" style="font-size:13px;">Hình ảnh thực tế sản phẩm / linh kiện (${gallery.length})</span>
        <label class="btn btn-outline btn-sm" for="sku-img-upload" style="cursor:pointer;">
          <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
          Tải thêm ảnh
          <input id="sku-img-upload" type="file" accept="image/*" multiple class="hidden" />
        </label>
      </div>
      <div id="sku-gallery-grid" class="img-thumb-grid">
        ${gallery.map((src, idx) => `
          <div class="img-thumb-item ${src === p.image ? 'is-cover' : ''}" data-sku-cover="${idx}" title="Nhấn để đặt làm ảnh chính">
            <img src="${escHtml(src)}" alt="${escHtml(p.name)} ${idx + 1}" />
            ${gallery.length > 1 ? `<button type="button" class="img-thumb-remove" data-sku-del="${idx}" aria-label="Xóa ảnh">&times;</button>` : ''}
          </div>
        `).join('')}
      </div>
    </div>
    <div class="list-divide">
      ${BRANCHES.map(b => {
        const qty = getStock(sku, b.id);
        const badge = getStockBadge(qty, p.minStock || 4);
        return `<div><div><div class="fw-600">${b.code} · ${b.name}</div><div class="muted">${b.address}</div></div><div style="display:flex;align-items:center;gap:8px;"><span class="fw-600 tabular">${qty} SP</span><span class="badge ${badge.cls}">${badge.label}</span></div></div>`;
      }).join('')}
    </div>
    <div class="fw-600" style="font-size:13px;">Serial đang theo dõi trong ThietBi_Serial (${serialRows.length})</div>
    <div style="display:flex;flex-wrap:wrap;gap:6px;">
      ${serialRows.length === 0 ? `<span class="muted">Chưa có Serial chi tiết cho mã này.</span>` : serialRows.map(s => `
        <span class="badge ${s.status === 'TrongKho' ? 'badge-success' : (s.status === 'DaBan' ? 'badge-neutral' : 'badge-warning')} mono">${s.serial} (${branchCode(s.branch)} · ${s.status})</span>
      `).join('')}
    </div>
  `);

  const skuUpload = document.getElementById('sku-img-upload');
  if (skuUpload) {
    skuUpload.onchange = async (e) => {
      const imgs = await compressImageFiles(e.target.files, 6);
      if (!imgs.length) return;
      p.gallery = [...gallery, ...imgs].slice(0, 6);
      p.image = imgs[0];
      pushToBridge();
      render();
      openProductStockModal(sku);
      showToast(`Đã cập nhật ${imgs.length} ảnh mới cho ${p.sku} lên Storefront!`);
    };
  }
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

function openOrderDetailModal(oid) {
  const o = ORDERS.find(x => x.id === oid);
  if (!o) return;
  const cust = findCustomer(o.customerId);
  const staff = findStaff(o.staffId);
  const orderSerials = SERIALS.filter(s => s.orderId === o.id);
  const buildPhotos = Array.isArray(o.buildPhotos) ? o.buildPhotos : [];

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
        <label class="btn btn-outline btn-sm" for="order-build-upload" style="cursor:pointer;">
          <span class="material-symbols-outlined" style="font-size:15px;" aria-hidden="true">add_a_photo</span>
          Đăng ảnh Build PC
          <input id="order-build-upload" type="file" accept="image/*" multiple class="hidden" />
        </label>
      </div>
      ${buildPhotos.length ? `
        <div id="order-build-gallery" class="img-thumb-grid">
          ${buildPhotos.map((src, idx) => `
            <div class="img-thumb-item">
              <img src="${escHtml(src)}" alt="Ảnh build PC ${idx + 1}" />
              <button type="button" class="img-thumb-remove" data-del-build-photo="${idx}" aria-label="Xóa ảnh">&times;</button>
            </div>
          `).join('')}
        </div>
      ` : `<div class="muted" style="font-size:12px;">Chưa có ảnh chụp thực tế cho đơn hàng này.</div>`}
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="muted">Tổng thanh toán (gồm VAT)</span>
      <span class="fw-600 tabular" style="font-size:18px;color:var(--primary);">${fmtVND(orderTotal(o))}</span>
    </div>
    ${(o.status === 'Chờ xác nhận' || o.status === 'Đang giao 2h' || o.status === 'Đang lắp ráp') ? `
      <div class="modal-actions">
        ${o.status === 'Chờ xác nhận' ? `<button id="ship-web-order-btn" type="button" class="btn btn-outline">Xác nhận → Đang giao 2h</button>` : ''}
        <button id="approve-web-order-btn" type="button" class="btn btn-primary">${o.status === 'Chờ xác nhận' ? 'Xác nhận đơn &amp; Cấp Serial xuất kho' : 'Hoàn tất giao hàng'}</button>
      </div>
    ` : ''}
  `);
  const buildUpload = document.getElementById('order-build-upload');
  if (buildUpload) {
    buildUpload.onchange = async (e) => {
      const imgs = await compressImageFiles(e.target.files, 6);
      if (!imgs.length) return;
      o.buildPhotos = [...buildPhotos, ...imgs].slice(0, 6);
      pushToBridge();
      render();
      openOrderDetailModal(oid);
      showToast(`Đã lưu ${imgs.length} ảnh Build PC cho đơn ${o.id}!`);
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
      showToast('Vui lòng nhập Serial hợp lệ đã xuất bán cho khách hàng!');
      return;
    }
    const fd = new FormData(e.target);
    const id = 'RMA-2611-' + (13 + WARRANTIES.length);
    resolvedInfo.status = 'BaoHanh';
    WARRANTIES.unshift({
      id, serial: resolvedInfo.serial, branch: fd.get('branch'),
      customerId: resolvedInfo.customer.id, issue: fd.get('issue'),
      receivedDate: '29/11/2026', status: 'Đang kiểm tra'
    });
    closeModal(); render(); showToast(`Đã tạo phiếu ${id} cho khách ${resolvedInfo.customer.name}`);
  };
}

// =============================================================================
// Event Bindings
// =============================================================================

function bindViewEvents() {
  document.querySelectorAll('.quick-nav').forEach(btn => {
    btn.onclick = () => { state.tab = btn.dataset.goto; render(); };
  });
  const ovTrans = document.getElementById('overview-transfer-btn');
  if (ovTrans) ovTrans.onclick = openTransferModal;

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
  document.querySelectorAll('.del-sku-btn').forEach(btn => {
    btn.onclick = () => {
      const sku = btn.dataset.delSku;
      const idx = PRODUCTS.findIndex(p => p.sku === sku);
      if (idx !== -1) {
        PRODUCTS.splice(idx, 1);
        delete INVENTORY[sku];
        pushToBridge(null, sku);
        render();
        showToast(`Đã xóa bản ghi ${sku} khỏi bảng SanPham.`);
      }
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
      advanceOrderStatus(btn.dataset.oid, 'Đang giao 2h');
      render();
      showToast(`Đã xác nhận đơn ${btn.dataset.oid} — chuyển sang Đang giao 2h!`);
    };
  });
  document.querySelectorAll('.quick-complete-btn').forEach(btn => {
    btn.onclick = () => {
      advanceOrderStatus(btn.dataset.oid, 'Hoàn thành');
      render();
      showToast(`Đã hoàn tất đơn hàng ${btn.dataset.oid}!`);
    };
  });
  document.querySelectorAll('.view-order-btn').forEach(btn => {
    btn.onclick = () => openOrderDetailModal(btn.dataset.oid);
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
      const imgs = await compressImageFiles(files, 6);
      if (!imgs.length) return;
      const existing = Array.isArray(state.tplDraft.images) ? state.tplDraft.images : [];
      state.tplDraft.images = [...imgs, ...existing].slice(0, 6);
      state.tplDraft.image = imgs[0];
      render();
      showToast(`Đã tải lên ${imgs.length} ảnh PC thực tế!`);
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
    pcTplForm.onsubmit = (e) => {
      e.preventDefault();
      syncDraftPreview();
      const d = state.tplDraft;
      const cpuL = d.cpu.toLowerCase();
      const pcCat = (cpuL.includes('ryzen') || cpuL.includes('amd') || /^r[579]\b/i.test(d.cpu)) ? 'ryzen'
        : (cpuL.includes('i7') || cpuL.includes('i9') || cpuL.includes('ultra')) ? 'i7' : 'i5';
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
        chipSpecs: [d.cpu, d.vga, d.ram, d.ssd]
      };
      PRODUCTS.unshift(prod);
      INVENTORY[sku] = { HCM01: 6, HCM02: 4, HN01: 5, HN02: 3, DN01: 2 };
      pushToBridge(prod);
      render();
      showToast(`Đã đăng bán ${d.name} (${sku}) lên Storefront!`);
    };
  }
  document.querySelectorAll('.del-tpl-btn').forEach(btn => {
    btn.onclick = () => {
      const sku = btn.dataset.delTpl;
      const idx = PRODUCTS.findIndex(p => p.sku === sku);
      if (idx !== -1) {
        PRODUCTS.splice(idx, 1);
        delete INVENTORY[sku];
        pushToBridge(null, sku);
        render();
        showToast(`Đã gỡ cấu hình PC ${sku} khỏi trang bán hàng.`);
      }
    };
  });

  const setPreviewRole = (role) => {
    state.activeRole = role;
    pushToBridge();
    render();
    showToast(`Đang xem trước giao diện quyền: ${ROLE_LABELS[role]}`);
  };
  document.querySelectorAll('.role-switch-btn').forEach(btn => {
    btn.onclick = () => setPreviewRole(btn.dataset.roleSwitch);
  });
  document.querySelectorAll('[data-role-card]').forEach(card => {
    card.onclick = () => setPreviewRole(card.dataset.roleCard);
  });
  document.querySelectorAll('.perm-toggle').forEach(chk => {
    chk.onchange = () => {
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
    sel.onchange = () => {
      const st = findStaff(sel.dataset.sid);
      if (st) {
        st.rbacRole = sel.value;
        pushToBridge();
        render();
        showToast(`Đã đổi vai trò ${st.name} sang ${ROLE_LABELS[sel.value]}`);
      }
    };
  });

  document.querySelectorAll('.partner-sub-btn').forEach(btn => {
    btn.onclick = () => { state.partnerSubTab = btn.dataset.sub; state.searchPartner = ''; render(); };
  });
  bindSearch('partner-search', 'searchPartner');
  const addCustBtn = document.getElementById('add-customer-btn');
  if (addCustBtn) addCustBtn.onclick = openAddCustomerModal;
  const openImpBtn = document.getElementById('open-import-btn');
  if (openImpBtn) openImpBtn.onclick = openImportModal;

  bindSearch('rma-search', 'searchWarranty');
  const newRmaBtn = document.getElementById('new-rma-btn');
  if (newRmaBtn) newRmaBtn.onclick = openNewRMAModal;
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
      showToast(`Vai trò "${ROLE_LABELS[state.activeRole]}" không có quyền truy cập mục này!`);
      return;
    }
    state.tab = targetTab;
    toggleSidebar(false);
    render();
  };
});

const adminProfileEl = document.querySelector('.admin-profile');
if (adminProfileEl) {
  adminProfileEl.style.cursor = 'pointer';
  adminProfileEl.title = 'Nhấn để mở Phân quyền / quay về Quản trị viên';
  adminProfileEl.onclick = () => {
    if (state.activeRole !== 'admin') {
      state.activeRole = 'admin';
      state.tab = 'rbac';
      pushToBridge();
      render();
      showToast('Đã khôi phục quyền Quản trị viên (Admin).');
    } else {
      state.tab = 'rbac';
      render();
    }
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

syncFromStorefront();
render();
