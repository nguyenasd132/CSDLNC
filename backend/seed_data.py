import os

BRANCHES = [
    {"id": "HCM01", "code": "CN-HCM01", "name": "Quận 1, TP.HCM", "region": "NAM", "address": "128 Nguyễn Thị Minh Khai, Q.1, TP.HCM", "manager": "Trần Minh Khôi", "staffCount": 18, "target": 4200, "status": "Hoạt động", "hotline": "028.3939.6868"},
    {"id": "HCM02", "code": "CN-HCM02", "name": "Thủ Đức, TP.HCM", "region": "NAM", "address": "45 Võ Văn Ngân, TP. Thủ Đức, TP.HCM", "manager": "Lê Hoàng Nam", "staffCount": 14, "target": 3100, "status": "Hoạt động", "hotline": "028.3897.6868"},
    {"id": "HN01",  "code": "CN-HN01",  "name": "Cầu Giấy, Hà Nội", "region": "BAC", "address": "215 Xuân Thủy, Cầu Giấy, Hà Nội", "manager": "Phạm Thu Hà", "staffCount": 16, "target": 3600, "status": "Hoạt động", "hotline": "024.3838.6868"},
    {"id": "HN02",  "code": "CN-HN02",  "name": "Hai Bà Trưng, HN", "region": "BAC", "address": "89 Lê Thanh Nghị, Hai Bà Trưng, Hà Nội", "manager": "Đỗ Quang Dũng", "staffCount": 15, "target": 3400, "status": "Hoạt động", "hotline": "024.3623.6868"},
    {"id": "DN01",  "code": "CN-DN01",  "name": "Hải Châu, Đà Nẵng", "region": "TRUNG", "address": "162 Hàm Nghi, Hải Châu, Đà Nẵng", "manager": "Võ Thị Lan Anh", "staffCount": 11, "target": 2200, "status": "Bảo trì kho", "hotline": "0236.388.6868"},
]

STAFF = [
    {"id": "NV-01", "name": "Trần Minh Khôi", "email": "khoi.tran@techtoyou.vn", "role": "Quản lý chi nhánh", "rbacRole": "admin", "region": "ALL", "branch": "HCM01", "shift": "Full-time", "performance": "112% KPI"},
    {"id": "NV-02", "name": "Nguyễn Gia Bảo", "email": "kythuat@techtoyou.vn", "role": "Kỹ thuật viên Build PC & RMA", "rbacRole": "ky_thuat_vien", "region": "NAM", "branch": "HCM01", "shift": "Ca sáng", "performance": "98% KPI"},
    {"id": "NV-03", "name": "Lê Hoàng Nam", "email": "nam.le@techtoyou.vn", "role": "Quản lý chi nhánh", "rbacRole": "admin", "region": "ALL", "branch": "HCM02", "shift": "Full-time", "performance": "105% KPI"},
    {"id": "NV-04", "name": "Trần Hữu Lộc", "email": "loc.tran@techtoyou.vn", "role": "Kỹ thuật viên lắp ráp", "rbacRole": "ky_thuat_vien", "region": "NAM", "branch": "HCM02", "shift": "Ca chiều", "performance": "108% KPI"},
    {"id": "NV-05", "name": "Phạm Thu Hà", "email": "nhanvien@techtoyou.vn", "role": "Nhân viên kinh doanh Miền Bắc", "rbacRole": "nhan_vien", "region": "BAC", "branch": "HN01", "shift": "Full-time", "performance": "118% KPI"},
    {"id": "NV-06", "name": "Vũ Ngọc Ánh", "email": "anh.vu@techtoyou.vn", "role": "Tư vấn bán hàng", "rbacRole": "nhan_vien", "region": "BAC", "branch": "HN01", "shift": "Ca sáng", "performance": "101% KPI"},
    {"id": "NV-07", "name": "Đỗ Quang Dũng", "email": "dung.do@techtoyou.vn", "role": "Nhân viên bán hàng", "rbacRole": "nhan_vien", "region": "BAC", "branch": "HN02", "shift": "Full-time", "performance": "94% KPI"},
    {"id": "NV-08", "name": "Võ Thị Lan Anh", "email": "anh.vo@techtoyou.vn", "role": "Nhân viên bán hàng Miền Trung", "rbacRole": "nhan_vien", "region": "TRUNG", "branch": "DN01", "shift": "Full-time", "performance": "89% KPI"},
]

SEED_STAFF_ACCOUNTS = [
    {
        "staffId": "ADMIN-01",
        "name": "Quản trị viên Hệ thống",
        "email": "admin@techtoyou.vn",
        "password": os.environ.get("SEED_ADMIN_PW", "Admin@123"),
        "role": "Quản trị viên hệ thống",
        "rbacRole": "admin",
        "region": "ALL",
        "branch": "HCM01",
    },
    {
        "staffId": "NV-05",
        "name": "Phạm Thu Hà",
        "email": "nhanvien@techtoyou.vn",
        "password": os.environ.get("SEED_NV_PW", "NhanVien@123"),
        "role": "Nhân viên kinh doanh Miền Bắc",
        "rbacRole": "nhan_vien",
        "region": "BAC",
        "branch": "HN01",
    },
    {
        "staffId": "NV-02",
        "name": "Nguyễn Gia Bảo",
        "email": "kythuat@techtoyou.vn",
        "password": os.environ.get("SEED_KTV_PW", "KyThuat@123"),
        "role": "Kỹ thuật viên Build PC & RMA",
        "rbacRole": "ky_thuat_vien",
        "region": "NAM",
        "branch": "HCM01",
    },
]

CUSTOMERS = [
    {"id": "KH-001", "name": "Lê Minh Quân", "phone": "0908 412 889", "email": "quan.le@gmail.com", "address": "42 Pasteur, Q.1, TP.HCM", "region": "NAM", "branch": "HCM01", "tier": "Vàng"},
    {"id": "KH-002", "name": "Phạm Đức Mạnh", "phone": "0912 773 204", "email": "manh.pham@outlook.com", "address": "18 Trần Thái Tông, Cầu Giấy, Hà Nội", "region": "BAC", "branch": "HN01", "tier": "Bạc"},
    {"id": "KH-003", "name": "Công ty TNHH Studio Pixel", "phone": "028 3899 5511", "email": "procurement@studiopixel.vn", "address": "88 Đồng Khởi, Q.1, TP.HCM", "region": "NAM", "branch": "HCM02", "tier": "VIP / Doanh nghiệp"},
    {"id": "KH-004", "name": "Hoàng Thảo Vy", "phone": "0987 601 334", "email": "thaovy.hoang@gmail.com", "address": "65 Bạch Mai, Hai Bà Trưng, Hà Nội", "region": "BAC", "branch": "HN02", "tier": "Thành viên"},
    {"id": "KH-005", "name": "Ngô Tấn Phát", "phone": "0905 332 198", "email": "phat.ngo@gmail.com", "address": "120 Lê Duẩn, Hải Châu, Đà Nẵng", "region": "TRUNG", "branch": "DN01", "tier": "Bạc"},
    {"id": "KH-006", "name": "Nguyễn Văn Hùng", "phone": "0909 112 345", "email": "hung.nv@gmail.com", "address": "210 Cách Mạng Tháng 8, Q.3, TP.HCM", "region": "NAM", "branch": "HCM01", "tier": "Vàng"},
    {"id": "KH-007", "name": "Đinh Tuấn Anh", "phone": "0918 445 920", "email": "tuananh.dinh@gmail.com", "address": "15 Nguyễn Văn Linh, Hải Châu, Đà Nẵng", "region": "TRUNG", "branch": "DN01", "tier": "Bạc"},
]

SUPPLIERS = [
    {"id": "NCC-FPT", "name": "Công ty Phân phối Synnex FPT", "taxCode": "0101234567", "phone": "028 7300 6688", "email": "b2b@synnexfpt.com", "address": "Khu chế xuất Tân Thuận, Q.7, TP.HCM"},
    {"id": "NCC-VSP", "name": "Công ty TNHH Viễn Sơn", "taxCode": "0302345678", "phone": "028 3832 6085", "email": "sales@vienson.vn", "address": "175 Nguyễn Thị Minh Khai, Q.1, TP.HCM"},
    {"id": "NCC-TLC", "name": "Công ty CP TM Tin học Thủy Linh", "taxCode": "0103456789", "phone": "024 3537 1525", "email": "kinhdoanh@thuylinh.vn", "address": "33 Thái Hà, Đống Đa, Hà Nội"},
]

PRODUCTS = [
    {"sku": "TTY-PC-7800X3D", "name": "PC TechToYou Ryzen 7 7800X3D / RTX 5070 12GB GDDR7", "category": "PC Gaming", "segment": "PC Gaming", "section": "pc", "pcCat": "ryzen", "brand": "TechToYou", "price": 48680000, "oldPrice": 53990000, "warranty": 36, "minStock": 3, "image": "assets/products/PC-WHITE.jpg", "gallery": ["assets/products/PC-WHITE.jpg", "assets/products/PC-BLACK.jpg", "assets/products/GPU-NV4070S.webp", "assets/products/RAM-COR32D5.webp"], "chipSpecs": ["R7 7800X3D", "RTX 5070", "32GB DDR5", "1TB Gen4"]},
    {"sku": "TTY-PC-14400F",  "name": "PC TechToYou Intel i5-14400F / RTX 3050 6GB", "category": "PC Gaming", "segment": "PC Gaming", "section": "pc", "pcCat": "i5", "brand": "TechToYou", "price": 18290000, "oldPrice": 19380000, "warranty": 36, "minStock": 4, "image": "assets/products/PC-BLACK.jpg", "gallery": ["assets/products/PC-BLACK.jpg", "assets/products/PC-WHITE.jpg", "assets/products/CPU-INT14700K.jpg", "assets/products/RAM-COR32D5.webp"], "chipSpecs": ["i5-14400F", "RTX 3050", "16GB DDR4", "512GB SSD"]},
    {"sku": "TTY-PC-W14400F", "name": "PC TechToYou White i5-14400F / RTX 4060 8GB", "category": "PC Gaming", "segment": "PC Gaming", "section": "pc", "pcCat": "i5", "brand": "TechToYou", "price": 21590000, "oldPrice": 23490000, "warranty": 36, "minStock": 3, "image": "assets/products/PC-WHITE.jpg", "gallery": ["assets/products/PC-WHITE.jpg", "assets/products/GPU-NV4070S.webp", "assets/products/RAM-COR32D5.webp", "assets/products/SSD-SAM990P1T.webp"], "chipSpecs": ["i5-14400F", "RTX 4060", "16GB DDR5", "1TB NVMe"]},
    {"sku": "TTY-PC-14700K",  "name": "PC TechToYou Intel i7-14700K / RTX 5070 Ti 16GB", "category": "PC Gaming", "segment": "PC Gaming", "section": "pc", "pcCat": "i7", "brand": "TechToYou", "price": 51680000, "oldPrice": 55990000, "warranty": 36, "minStock": 2, "image": "assets/products/PC-BLACK.jpg", "gallery": ["assets/products/PC-BLACK.jpg", "assets/products/CPU-INT14700K.jpg", "assets/products/GPU-NV4070S.webp", "assets/products/PSU-RM850E.webp"], "chipSpecs": ["i7-14700K", "RTX 5070 Ti", "32GB DDR5", "1TB Gen4"]},
    {"sku": "TTY-PC-9800X3D", "name": "PC TechToYou Ryzen 7 9800X3D / RTX 5080 16GB", "category": "PC Gaming", "segment": "PC Gaming", "section": "pc", "pcCat": "ryzen", "brand": "TechToYou", "price": 67680000, "oldPrice": 72990000, "warranty": 36, "minStock": 2, "image": "assets/products/PC-BLACK.jpg", "gallery": ["assets/products/PC-BLACK.jpg", "assets/products/PC-WHITE.jpg", "assets/products/CPU-AMD7800X3D.webp", "assets/products/PSU-RM850E.webp"], "chipSpecs": ["R7 9800X3D", "RTX 5080", "64GB DDR5", "2TB Gen5"]},
    {"sku": "LAP-ROG16G",     "name": "ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070", "category": "Laptop", "brand": "ASUS", "section": "laptop", "price": 52990000, "oldPrice": 56990000, "warranty": 24, "minStock": 4, "image": "assets/products/LAP-ROG16G.webp"},
    {"sku": "LAP-AC-ANV15",   "name": "Laptop Gaming Acer Nitro V 15 ANV15-51-58AN", "category": "Laptop", "brand": "ACER", "section": "laptop", "price": 20990000, "oldPrice": 23990000, "warranty": 24, "minStock": 5, "image": "assets/products/LAP-ROG16G.webp"},
    {"sku": "LAP-LN-LOQ15",   "name": "Laptop Lenovo LOQ 15ARP9 Ryzen 7 7435HS / RTX 4060", "category": "Laptop", "brand": "LENOVO", "section": "laptop", "price": 26490000, "oldPrice": 29490000, "warranty": 24, "minStock": 4, "image": "assets/products/LAP-ROG16G.webp"},
    {"sku": "LAP-AS-TUFA15",  "name": "Laptop ASUS TUF Gaming A15 FA507NVR", "category": "Laptop", "brand": "ASUS", "section": "laptop", "price": 25290000, "oldPrice": 27990000, "warranty": 24, "minStock": 4, "image": "assets/products/LAP-ROG16G.webp"},
    {"sku": "LAP-MS-KATANA15","name": "Laptop Gaming MSI Katana 15 B13VFK i7 / RTX 4060", "category": "Laptop", "brand": "MSI", "section": "laptop", "price": 28790000, "oldPrice": 31990000, "warranty": 24, "minStock": 4, "image": "assets/products/LAP-ROG16G.webp"},
    {"sku": "GPU-NV4070S",    "name": "ASUS Dual GeForce RTX 4070 SUPER OC 12GB", "category": "VGA", "brand": "ASUS", "section": "component", "price": 17990000, "oldPrice": 19490000, "warranty": 36, "minStock": 5, "image": "assets/products/GPU-NV4070S.webp"},
    {"sku": "CPU-AMD7800X3D", "name": "AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz, 3D V-Cache)", "category": "CPU", "brand": "AMD", "section": "component", "price": 10490000, "oldPrice": 11500000, "warranty": 36, "minStock": 6, "image": "assets/products/CPU-AMD7800X3D.webp"},
    {"sku": "CPU-INT14700K",  "name": "Intel Core i7-14700K (20C/28T, 5.6GHz)", "category": "CPU", "brand": "Intel", "section": "component", "price": 10890000, "oldPrice": 11890000, "warranty": 36, "minStock": 5, "image": "assets/products/CPU-INT14700K.jpg"},
    {"sku": "MB-B650TOMA",    "name": "MSI MAG B650 TOMAHAWK WIFI DDR5", "category": "Mainboard", "brand": "MSI", "section": "component", "price": 5490000, "oldPrice": 5990000, "warranty": 36, "minStock": 9, "image": "assets/products/MB-B650TOMA.webp"},
    {"sku": "RAM-COR32D5",    "name": "Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz", "category": "RAM", "brand": "Corsair", "section": "component", "price": 3290000, "oldPrice": 3690000, "warranty": 36, "minStock": 8, "image": "assets/products/RAM-COR32D5.webp"},
    {"sku": "SSD-SAM990P1T",  "name": "Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2", "category": "SSD", "brand": "Samsung", "section": "component", "price": 2890000, "oldPrice": 3390000, "warranty": 60, "minStock": 10, "image": "assets/products/SSD-SAM990P1T.webp"},
    {"sku": "MON-LG27GP850",  "name": "LG UltraGear 27GP850-B 27\" 2K Nano IPS 180Hz", "category": "Màn hình", "brand": "LG", "section": "component", "price": 7990000, "oldPrice": 9290000, "warranty": 24, "minStock": 8, "image": "assets/products/MON-LG27GP850.jpg"},
    {"sku": "PSU-RM850E",     "name": "Corsair RM850e 850W 80 Plus Gold ATX 3.0", "category": "Nguồn PSU", "brand": "Corsair", "section": "component", "price": 3190000, "oldPrice": 3590000, "warranty": 84, "minStock": 6, "image": "assets/products/PSU-RM850E.webp"},
    {"sku": "CPU-IN-14400F",  "name": "Intel Core i5-14400F (10 Nhân 16 Luồng, 4.7GHz)", "category": "CPU", "brand": "Intel", "section": "component", "price": 4890000, "oldPrice": 5490000, "warranty": 36, "minStock": 5, "image": "assets/products/CPU-INT14700K.jpg"},
    {"sku": "MB-MSI-B760MA",  "name": "MSI PRO B760M-A WIFI DDR5", "category": "Mainboard", "brand": "MSI", "section": "component", "price": 3790000, "oldPrice": 4190000, "warranty": 36, "minStock": 5, "image": "assets/products/MB-B650TOMA.webp"},
    {"sku": "MB-GB-Z790AE",   "name": "GIGABYTE Z790 AORUS ELITE AX DDR5", "category": "Mainboard", "brand": "GIGABYTE", "section": "component", "price": 6990000, "oldPrice": 7690000, "warranty": 36, "minStock": 3, "image": "assets/products/MB-B650TOMA.webp"},
    {"sku": "VGA-AS-4060",    "name": "ASUS Dual GeForce RTX 4060 OC 8GB GDDR6", "category": "VGA", "brand": "ASUS", "section": "component", "price": 7890000, "oldPrice": 8590000, "warranty": 36, "minStock": 5, "image": "assets/products/GPU-NV4070S.webp"},
    {"sku": "VGA-MSI-5080",   "name": "MSI GeForce RTX 5080 Gaming Trio 16GB GDDR7", "category": "VGA", "brand": "MSI", "section": "component", "price": 32990000, "oldPrice": 35490000, "warranty": 36, "minStock": 2, "image": "assets/products/GPU-NV4070S.webp"},
    {"sku": "RAM-KF-16D5",    "name": "Kingston FURY Beast 16GB (2x8GB) DDR5 5600MHz", "category": "RAM", "brand": "Kingston", "section": "component", "price": 1690000, "oldPrice": 1990000, "warranty": 36, "minStock": 8, "image": "assets/products/RAM-COR32D5.webp"},
    {"sku": "RAM-KF-64D5",    "name": "Kingston FURY Beast RGB 64GB (2x32GB) DDR5 6000MHz", "category": "RAM", "brand": "Kingston", "section": "component", "price": 7490000, "oldPrice": 8190000, "warranty": 36, "minStock": 3, "image": "assets/products/RAM-COR32D5.webp"},
    {"sku": "SSD-SS-500G",    "name": "SSD Samsung 980 500GB M.2 NVMe PCIe Gen3", "category": "SSD", "brand": "Samsung", "section": "component", "price": 1290000, "oldPrice": 1590000, "warranty": 60, "minStock": 8, "image": "assets/products/SSD-SAM990P1T.webp"},
    {"sku": "SSD-SS-2TB",     "name": "SSD Samsung 990 PRO 2TB M.2 NVMe PCIe Gen4", "category": "SSD", "brand": "Samsung", "section": "component", "price": 4890000, "oldPrice": 5490000, "warranty": 60, "minStock": 4, "image": "assets/products/SSD-SAM990P1T.webp"},
    {"sku": "PSU-CM-650W",    "name": "Nguồn Cooler Master MWE 650 Bronze V2 650W", "category": "Nguồn PSU", "brand": "Cooler Master", "section": "component", "price": 1490000, "oldPrice": 1750000, "warranty": 60, "minStock": 6, "image": "assets/products/PSU-RM850E.webp"},
    {"sku": "PSU-AS-1000W",   "name": "Nguồn ASUS ROG Strix 1000W Gold Aura Edition", "category": "Nguồn PSU", "brand": "ASUS", "section": "component", "price": 5490000, "oldPrice": 5990000, "warranty": 120, "minStock": 3, "image": "assets/products/PSU-RM850E.webp"},
    {"sku": "CASE-XM-AQM",    "name": "Vỏ Case Xigmatek Aqua M Black (Kính cường lực)", "category": "Vỏ Case", "brand": "Xigmatek", "section": "component", "price": 1190000, "oldPrice": 1390000, "warranty": 12, "minStock": 5, "image": "assets/products/PC-BLACK.jpg"},
    {"sku": "CASE-NZ-H6W",    "name": "Vỏ Case NZXT H6 Flow White Panoramic", "category": "Vỏ Case", "brand": "NZXT", "section": "component", "price": 2890000, "oldPrice": 3190000, "warranty": 24, "minStock": 4, "image": "assets/products/PC-WHITE.jpg"},
    {"sku": "COOL-TR-PA120",  "name": "Tản nhiệt khí Thermalright Peerless Assassin 120 SE", "category": "Tản nhiệt", "brand": "Thermalright", "section": "component", "price": 890000, "oldPrice": 1090000, "warranty": 24, "minStock": 6, "image": "assets/products/PC-BLACK.jpg"},
    {"sku": "COOL-DC-LS720",  "name": "Tản nhiệt nước AIO DeepCool LS720 360mm ARGB", "category": "Tản nhiệt", "brand": "DeepCool", "section": "component", "price": 2990000, "oldPrice": 3390000, "warranty": 60, "minStock": 4, "image": "assets/products/PC-WHITE.jpg"},
]

INVENTORY = {
    "TTY-PC-7800X3D": {"HCM01": 9,  "HCM02": 4,  "HN01": 6,  "HN02": 3,  "DN01": 2},
    "TTY-PC-14400F":  {"HCM01": 12, "HCM02": 8,  "HN01": 10, "HN02": 6,  "DN01": 4},
    "TTY-PC-W14400F": {"HCM01": 7,  "HCM02": 5,  "HN01": 6,  "HN02": 4,  "DN01": 2},
    "TTY-PC-14700K":  {"HCM01": 4,  "HCM02": 3,  "HN01": 5,  "HN02": 2,  "DN01": 1},
    "TTY-PC-9800X3D": {"HCM01": 3,  "HCM02": 1,  "HN01": 2,  "HN02": 1,  "DN01": 1},
    "LAP-ROG16G":     {"HCM01": 4,  "HCM02": 2,  "HN01": 3,  "HN02": 1,  "DN01": 1},
    "LAP-AC-ANV15":   {"HCM01": 18, "HCM02": 10, "HN01": 12, "HN02": 8,  "DN01": 5},
    "LAP-LN-LOQ15":   {"HCM01": 11, "HCM02": 6,  "HN01": 9,  "HN02": 5,  "DN01": 3},
    "LAP-AS-TUFA15":  {"HCM01": 9,  "HCM02": 5,  "HN01": 8,  "HN02": 4,  "DN01": 2},
    "LAP-MS-KATANA15":{"HCM01": 6,  "HCM02": 4,  "HN01": 7,  "HN02": 3,  "DN01": 2},
    "GPU-NV4070S":    {"HCM01": 12, "HCM02": 7,  "HN01": 9,  "HN02": 3,  "DN01": 4},
    "CPU-AMD7800X3D": {"HCM01": 15, "HCM02": 4,  "HN01": 11, "HN02": 8,  "DN01": 2},
    "CPU-INT14700K":  {"HCM01": 9,  "HCM02": 6,  "HN01": 7,  "HN02": 5,  "DN01": 3},
    "MB-B650TOMA":    {"HCM01": 8,  "HCM02": 5,  "HN01": 4,  "HN02": 6,  "DN01": 1},
    "RAM-COR32D5":    {"HCM01": 22, "HCM02": 14, "HN01": 18, "HN02": 9,  "DN01": 6},
    "SSD-SAM990P1T":  {"HCM01": 26, "HCM02": 11, "HN01": 14, "HN02": 7,  "DN01": 5},
    "MON-LG27GP850":  {"HCM01": 7,  "HCM02": 3,  "HN01": 6,  "HN02": 2,  "DN01": 4},
    "PSU-RM850E":     {"HCM01": 14, "HCM02": 9,  "HN01": 10, "HN02": 4,  "DN01": 5},
    "CPU-IN-14400F":  {"HCM01": 14, "HCM02": 9,  "HN01": 11, "HN02": 7,  "DN01": 5},
    "MB-MSI-B760MA":  {"HCM01": 10, "HCM02": 7,  "HN01": 8,  "HN02": 5,  "DN01": 4},
    "MB-GB-Z790AE":   {"HCM01": 6,  "HCM02": 3,  "HN01": 5,  "HN02": 3,  "DN01": 2},
    "VGA-AS-4060":    {"HCM01": 16, "HCM02": 10, "HN01": 12, "HN02": 8,  "DN01": 5},
    "VGA-MSI-5080":   {"HCM01": 4,  "HCM02": 2,  "HN01": 3,  "HN02": 1,  "DN01": 1},
    "RAM-KF-16D5":    {"HCM01": 24, "HCM02": 15, "HN01": 19, "HN02": 12, "DN01": 8},
    "RAM-KF-64D5":    {"HCM01": 8,  "HCM02": 4,  "HN01": 6,  "HN02": 3,  "DN01": 2},
    "SSD-SS-500G":    {"HCM01": 28, "HCM02": 16, "HN01": 20, "HN02": 11, "DN01": 9},
    "SSD-SS-2TB":     {"HCM01": 9,  "HCM02": 5,  "HN01": 7,  "HN02": 4,  "DN01": 3},
    "PSU-CM-650W":    {"HCM01": 20, "HCM02": 12, "HN01": 15, "HN02": 9,  "DN01": 6},
    "PSU-AS-1000W":   {"HCM01": 6,  "HCM02": 3,  "HN01": 5,  "HN02": 2,  "DN01": 2},
    "CASE-XM-AQM":    {"HCM01": 18, "HCM02": 11, "HN01": 14, "HN02": 8,  "DN01": 5},
    "CASE-NZ-H6W":    {"HCM01": 9,  "HCM02": 5,  "HN01": 7,  "HN02": 4,  "DN01": 3},
    "COOL-TR-PA120":  {"HCM01": 21, "HCM02": 12, "HN01": 16, "HN02": 10, "DN01": 6},
    "COOL-DC-LS720":  {"HCM01": 10, "HCM02": 6,  "HN01": 8,  "HN02": 4,  "DN01": 3},
}

PURCHASE_ORDERS = [
    {"id": "PN-2611-01", "branch": "HCM01", "supplierId": "NCC-FPT", "staffId": "NV-01", "date": "20/11/2026 10:00", "note": "Nhập lô RTX 4070 SUPER", "items": [{"sku": "GPU-NV4070S", "qty": 12, "cost": 16200000}]},
    {"id": "PN-2611-02", "branch": "HN01",  "supplierId": "NCC-TLC", "staffId": "NV-05", "date": "22/11/2026 14:15", "note": "Nhập bổ sung Ryzen 7 7800X3D", "items": [{"sku": "CPU-AMD7800X3D", "qty": 10, "cost": 9500000}]},
]

ORDERS = [
    {"id": "DH-2611-084", "branch": "HCM01", "customerId": "KH-001", "staffId": "NV-02", "orderType": "Bán lẻ", "paymentMethod": "Chuyển khoản", "date": "28/11/2026 09:42", "status": "Hoàn thành", "items": [{"sku": "GPU-NV4070S", "qty": 1, "price": 17990000}, {"sku": "PSU-RM850E", "qty": 1, "price": 3190000}]},
    {"id": "DH-2611-083", "branch": "HN01",  "customerId": "KH-002", "staffId": "NV-06", "orderType": "Build PC", "paymentMethod": "Chuyển khoản", "date": "28/11/2026 09:15", "status": "Đang lắp ráp", "items": [{"sku": "CPU-AMD7800X3D", "qty": 1, "price": 10490000}, {"sku": "MB-B650TOMA", "qty": 1, "price": 5490000}, {"sku": "RAM-COR32D5", "qty": 1, "price": 3290000}]},
    {"id": "DH-2611-082", "branch": "HCM02", "customerId": "KH-003", "staffId": "NV-04", "orderType": "Doanh nghiệp", "paymentMethod": "Chuyển khoản", "date": "27/11/2026 17:30", "status": "Hoàn thành", "items": [{"sku": "LAP-ROG16G", "qty": 2, "price": 52990000}]},
    {"id": "DH-2611-081", "branch": "HN02",  "customerId": "KH-004", "staffId": "NV-07", "orderType": "Bán lẻ", "paymentMethod": "Tiền mặt", "date": "27/11/2026 15:10", "status": "Đang giao 2h", "items": [{"sku": "MON-LG27GP850", "qty": 1, "price": 7990000}, {"sku": "SSD-SAM990P1T", "qty": 2, "price": 2890000}]},
    {"id": "DH-2611-080", "branch": "DN01",  "customerId": "KH-005", "staffId": "NV-08", "orderType": "Bán lẻ", "paymentMethod": "Thẻ / Trả góp", "date": "27/11/2026 11:05", "status": "Chờ xác nhận", "items": [{"sku": "CPU-INT14700K", "qty": 1, "price": 10890000}]},
]

SERIALS = [
    {"serial": "SN-NV4070S-8821", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "DaBan",    "purchaseId": "PN-2611-01", "orderId": "DH-2611-084", "soldDate": "28/11/2026", "warrantyEnd": "28/11/2029"},
    {"serial": "SN-RM850E-4102",  "sku": "PSU-RM850E",     "branch": "HCM01", "status": "DaBan",    "purchaseId": "PN-2611-01", "orderId": "DH-2611-084", "soldDate": "28/11/2026", "warrantyEnd": "28/11/2033"},
    {"serial": "SN-7800X3D-1190", "sku": "CPU-AMD7800X3D", "branch": "HN01",  "status": "DaBan",    "purchaseId": "PN-2611-02", "orderId": "DH-2611-083", "soldDate": "28/11/2026", "warrantyEnd": "28/11/2029"},
    {"serial": "SN-B650-9033",    "sku": "MB-B650TOMA",    "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-083", "soldDate": "28/11/2026", "warrantyEnd": "28/11/2029"},
    {"serial": "SN-DDR5-7741",    "sku": "RAM-COR32D5",    "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-083", "soldDate": "28/11/2026", "warrantyEnd": "28/11/2029"},
    {"serial": "SN-ROG16-0041",   "sku": "LAP-ROG16G",     "branch": "HCM02", "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-082", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2028"},
    {"serial": "SN-ROG16-0042",   "sku": "LAP-ROG16G",     "branch": "HCM02", "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-082", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2028"},
    {"serial": "SN-LG27-5529",    "sku": "MON-LG27GP850",  "branch": "HN02",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-081", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2028"},
    {"serial": "SN-990P-2281",    "sku": "SSD-SAM990P1T",  "branch": "HN02",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-081", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2031"},
    {"serial": "SN-990P-2282",    "sku": "SSD-SAM990P1T",  "branch": "HN02",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-081", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2031"},
    {"serial": "SN-14700K-6712",  "sku": "CPU-INT14700K",  "branch": "DN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-080", "soldDate": "27/11/2026", "warrantyEnd": "27/11/2029"},
    {"serial": "SN-NV4070S-7120", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2611-084", "soldDate": "14/03/2026", "warrantyEnd": "14/03/2029"},
    {"serial": "SN-B650-4418",    "sku": "MB-B650TOMA",    "branch": "HN01",  "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2611-083", "soldDate": "02/08/2026", "warrantyEnd": "02/08/2029"},
    {"serial": "SN-NV4070S-9001", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "TrongKho", "purchaseId": "PN-2611-01", "orderId": None, "soldDate": None, "warrantyEnd": None},
    {"serial": "SN-NV4070S-9002", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "TrongKho", "purchaseId": "PN-2611-01", "orderId": None, "soldDate": None, "warrantyEnd": None},
    {"serial": "SN-7800X3D-2001", "sku": "CPU-AMD7800X3D", "branch": "HN01",  "status": "TrongKho", "purchaseId": "PN-2611-02", "orderId": None, "soldDate": None, "warrantyEnd": None},
    {"serial": "SN-DDR5-8001",    "sku": "RAM-COR32D5",    "branch": "HCM01", "status": "TrongKho", "purchaseId": None,         "orderId": None, "soldDate": None, "warrantyEnd": None},
]

TRANSFERS = [
    {"id": "DC-1128-01", "from": "HCM01", "to": "HN02", "sku": "GPU-NV4070S", "qty": 3, "time": "Hôm nay, 08:30", "status": "Đang vận chuyển"},
    {"id": "DC-1127-04", "from": "HCM01", "to": "DN01", "sku": "MB-B650TOMA", "qty": 2, "time": "27/11/2026", "status": "Đã nhập kho"},
]

WARRANTIES = [
    {"id": "RMA-2611-12", "serial": "SN-NV4070S-7120", "branch": "HCM01", "customerId": "KH-006", "issue": "Quạt kêu rè ở tải >75%", "receivedDate": "25/11/2026", "status": "Gửi hãng"},
    {"id": "RMA-2611-11", "serial": "SN-B650-4418",    "branch": "HN01",  "customerId": "KH-007", "issue": "Không nhận khe RAM B2", "receivedDate": "24/11/2026", "status": "Đang kiểm tra"},
]

RBAC_PERMS = [
    {"id": "overview",     "tab": "overview",     "title": "Xem báo cáo doanh thu & thống kê",         "desc": "Truy cập KPI doanh thu toàn hệ thống, biểu đồ và chỉ số tài chính", "admin": True, "sales": False, "tech": False},
    {"id": "inventory",    "tab": "inventory",    "title": "Sản phẩm, Tồn kho & Thông số kỹ thuật",   "desc": "Tra cứu sản phẩm/tồn kho; KTV sửa thông số MongoDB, ảnh/tài liệu MinIO & Serial", "admin": True, "sales": True,  "tech": True},
    {"id": "orders",       "tab": "orders",       "title": "Tạo & Cập nhật Đơn hàng (Theo chi nhánh)", "desc": "Duyệt đơn online và lập hóa đơn POS trong phạm vi chi nhánh/khu vực", "admin": True, "sales": True,  "tech": False},
    {"id": "pc-templates", "tab": "pc-templates", "title": "Cấu hình PC mẫu & Tài liệu Build PC",      "desc": "Cập nhật thông số cấu hình kỹ thuật và hình ảnh PC mẫu (chỉ Admin sửa giá/xóa)", "admin": True, "sales": False, "tech": True},
    {"id": "partners",     "tab": "partners",     "title": "Quản lý Khách hàng (Theo khu vực)",        "desc": "Tra cứu & cập nhật khách hàng thuộc khu vực; chỉ Admin quản lý NCC & nhập kho", "admin": True, "sales": True,  "tech": False},
    {"id": "branches",     "tab": "branches",     "title": "Quản lý Chi nhánh & Nhân sự",              "desc": "Theo dõi hiệu suất 5 Showroom và quản lý hồ sơ nhân sự", "admin": True, "sales": False, "tech": False},
    {"id": "warranty",     "tab": "warranty",     "title": "Bảo hành, Serial & Tài liệu RMA (MinIO)",  "desc": "Tra cứu Serial, cập nhật trạng thái bảo hành và tải phiếu BH lên MinIO", "admin": True, "sales": False, "tech": True},
    {"id": "unified",      "tab": "unified",      "title": "Tra cứu Hợp nhất (PG + Mongo + MinIO)",     "desc": "Tìm kiếm toàn văn phi cấu trúc, tags & SHA-256 ảnh gộp với dữ liệu 3NF", "admin": True, "sales": True,  "tech": True},
    {"id": "rbac",         "tab": "rbac",         "title": "Quản lý Tài khoản & Phân quyền (RBAC)",    "desc": "Tạo tài khoản nhân sự, gán vai trò/khu vực và chỉnh sửa ma trận quyền", "admin": True, "sales": False, "tech": False},
    {"id": "cluster",      "tab": "cluster",      "title": "Giám sát Hệ thống & Demo CSDL",            "desc": "Theo dõi trạng thái node phân tán, sharding/replication và test chịu lỗi", "admin": True, "sales": False, "tech": False},
]
