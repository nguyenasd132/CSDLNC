import os

BRANCHES = [
    {"id": "HCM01", "code": "CN-HCM01", "name": "Quận 1, TP.HCM", "address": "128 Nguyễn Thị Minh Khai, Q.1, TP.HCM", "manager": "Trần Minh Khôi", "staffCount": 18, "target": 4200, "status": "Hoạt động", "hotline": "028.3939.6868"},
    {"id": "HN01",  "code": "CN-HN01",  "name": "Cầu Giấy, Hà Nội", "address": "215 Xuân Thủy, Cầu Giấy, Hà Nội", "manager": "Phạm Thu Hà", "staffCount": 16, "target": 3600, "status": "Hoạt động", "hotline": "024.3838.6868"},
]

STAFF = [
    {"id": "NV-01", "name": "Trần Minh Khôi", "email": "khoi.tran@techtoyou.vn", "role": "Quản lý chi nhánh", "rbacRole": "admin", "branch": "HCM01", "shift": "Full-time", "performance": "112% KPI"},
    {"id": "NV-02", "name": "Nguyễn Gia Bảo", "email": "bao.nguyen@techtoyou.vn", "role": "Tư vấn Build PC", "rbacRole": "tech", "branch": "HCM01", "shift": "Ca sáng", "performance": "98% KPI"},
    {"id": "NV-03", "name": "Lê Phương Linh", "email": "linh.le@techtoyou.vn", "role": "Tư vấn bán hàng", "rbacRole": "sales", "branch": "HCM01", "shift": "Ca sáng", "performance": "105% KPI"},
    {"id": "NV-04", "name": "Trần Hữu Lộc", "email": "loc.tran@techtoyou.vn", "role": "Kỹ thuật viên lắp ráp", "rbacRole": "tech", "branch": "HCM01", "shift": "Ca chiều", "performance": "108% KPI"},
    {"id": "NV-05", "name": "Phạm Thu Hà", "email": "ha.pham@techtoyou.vn", "role": "Quản lý chi nhánh", "rbacRole": "sales", "branch": "HN01", "shift": "Full-time", "performance": "118% KPI"},
    {"id": "NV-06", "name": "Vũ Ngọc Ánh", "email": "anh.vu@techtoyou.vn", "role": "Tư vấn bán hàng", "rbacRole": "sales", "branch": "HN01", "shift": "Ca sáng", "performance": "101% KPI"},
]

# Seeded Admin ERP password (override via SEED_ADMIN_PASSWORD in .env; never display on sign-in screen).
DEMO_ADMIN_PASSWORD = (os.environ.get("SEED_ADMIN_PASSWORD") or "").strip() or "TechCore@Admin2026!"
DEMO_ADMIN_ACCOUNT = {
    "staffId": "ADMIN",
    "email": "admin@techtoyou.vn",
    "branch": "ALL",
}

# Seeded POS/branch staff password (override via SEED_STAFF_PASSWORD in .env; never display on sign-in screen).
DEMO_POS_STAFF_PASSWORD = (os.environ.get("SEED_STAFF_PASSWORD") or "").strip() or "TechCore@Pos2026!"

# Seeded branch staff accounts (sales + tech per branch) linked to STAFF above.
DEMO_POS_STAFF_ACCOUNTS = [
    {"staffId": "NV-02", "email": "bao.nguyen@techtoyou.vn", "branch": "HCM01"},
    {"staffId": "NV-03", "email": "linh.le@techtoyou.vn", "branch": "HCM01"},
    {"staffId": "NV-06", "email": "anh.vu@techtoyou.vn", "branch": "HN01"},
]

# Seeded password for demo customers without an existing password_hash (override via SEED_CUSTOMER_PASSWORD).
DEMO_CUSTOMER_PASSWORD = (os.environ.get("SEED_CUSTOMER_PASSWORD") or "").strip() or "TechCore@Cust2026!"

CUSTOMERS = [
    {"id": "KH-001", "name": "Lê Minh Quân", "phone": "0908 412 889", "email": "quan.le@gmail.com", "address": "42 Pasteur, Q.1, TP.HCM", "tier": "Vàng"},
    {"id": "KH-002", "name": "Phạm Đức Mạnh", "phone": "0912 773 204", "email": "manh.pham@outlook.com", "address": "18 Trần Thái Tông, Cầu Giấy, Hà Nội", "tier": "Bạc"},
    {"id": "KH-003", "name": "Công ty TNHH Studio Pixel", "phone": "028 3899 5511", "email": "procurement@studiopixel.vn", "address": "88 Đồng Khởi, Q.1, TP.HCM", "tier": "VIP / Doanh nghiệp"},
    {"id": "KH-004", "name": "Hoàng Thảo Vy", "phone": "0987 601 334", "email": "thaovy.hoang@gmail.com", "address": "65 Bạch Mai, Hai Bà Trưng, Hà Nội", "tier": "Thành viên"},
    {"id": "KH-005", "name": "Ngô Tấn Phát", "phone": "0905 332 198", "email": "phat.ngo@gmail.com", "address": "120 Lê Duẩn, Hải Châu, Đà Nẵng", "tier": "Bạc"},
    {"id": "KH-006", "name": "Nguyễn Văn Hùng", "phone": "0909 112 345", "email": "hung.nv@gmail.com", "address": "210 Cách Mạng Tháng 8, Q.3, TP.HCM", "tier": "Vàng"},
    {"id": "KH-007", "name": "Đinh Tuấn Anh", "phone": "0918 445 920", "email": "tuananh.dinh@gmail.com", "address": "15 Nguyễn Văn Linh, Hải Châu, Đà Nẵng", "tier": "Bạc"},
    {"id": "KH-008", "name": "Trần Khánh Linh", "phone": "0934 881 209", "email": "linh.tran@agency.vn", "address": "92 Điện Biên Phủ, Bình Thạnh, TP.HCM", "tier": "Vàng"},
    {"id": "KH-009", "name": "Vũ Hoàng Nam", "phone": "0971 224 560", "email": "nam.vu@gmail.com", "address": "48 Hoàng Quốc Việt, Cầu Giấy, Hà Nội", "tier": "VIP / Doanh nghiệp"},
    {"id": "KH-010", "name": "Công ty Kiến trúc V-Design", "phone": "024 3772 8899", "email": "it@vdesign.vn", "address": "Tầng 12 Keangnam, Nam Từ Liêm, Hà Nội", "tier": "VIP / Doanh nghiệp"},
    {"id": "KH-011", "name": "Bùi Nhật Minh", "phone": "0963 550 112", "email": "minh.bui@gmail.com", "address": "156 Võ Văn Tần, Q.3, TP.HCM", "tier": "Bạc"},
    {"id": "KH-012", "name": "Đỗ Hải Đăng", "phone": "0945 779 301", "email": "dang.do@gmail.com", "address": "77 Chùa Bộc, Đống Đa, Hà Nội", "tier": "Thành viên"},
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

# Semi-structured hardware attributes stored in PostgreSQL `products.specifications` JSONB (GIN jsonb_path_ops)
PRODUCT_SPECS_JSONB = {
    # PC Gaming
    "TTY-PC-7800X3D": {"socket": "AM5",     "ram_gb": 32, "ram_type": "DDR5", "vram_gb": 12, "storage_gb": 1000, "cooling_type": "AIO 360mm"},
    "TTY-PC-14400F":  {"socket": "LGA1700", "ram_gb": 16, "ram_type": "DDR4", "vram_gb": 6,  "storage_gb": 500,  "cooling_type": "Air"},
    "TTY-PC-W14400F": {"socket": "LGA1700", "ram_gb": 16, "ram_type": "DDR5", "vram_gb": 8,  "storage_gb": 1000, "cooling_type": "Air"},
    "TTY-PC-14700K":  {"socket": "LGA1700", "ram_gb": 32, "ram_type": "DDR5", "vram_gb": 16, "storage_gb": 1000, "cooling_type": "AIO 360mm"},
    "TTY-PC-9800X3D": {"socket": "AM5",     "ram_gb": 64, "ram_type": "DDR5", "vram_gb": 16, "storage_gb": 2000, "cooling_type": "AIO 360mm"},
    # Laptop
    "LAP-ROG16G":      {"ram_gb": 32, "ram_type": "DDR5", "vram_gb": 8, "storage_gb": 1000, "panel": "OLED", "refresh_hz": 240},
    "LAP-AC-ANV15":    {"ram_gb": 16, "ram_type": "DDR5", "vram_gb": 6, "storage_gb": 500,  "panel": "IPS",  "refresh_hz": 144},
    "LAP-LN-LOQ15":    {"ram_gb": 16, "ram_type": "DDR5", "vram_gb": 8, "storage_gb": 500,  "panel": "IPS",  "refresh_hz": 144},
    "LAP-AS-TUFA15":   {"ram_gb": 16, "ram_type": "DDR5", "vram_gb": 8, "storage_gb": 500,  "panel": "IPS",  "refresh_hz": 144},
    "LAP-MS-KATANA15": {"ram_gb": 16, "ram_type": "DDR5", "vram_gb": 8, "storage_gb": 1000, "panel": "IPS",  "refresh_hz": 144},
    # VGA
    "GPU-NV4070S":  {"vram_gb": 12, "memory_type": "GDDR6X", "tdp_w": 220},
    "VGA-AS-4060":  {"vram_gb": 8,  "memory_type": "GDDR6",  "tdp_w": 115},
    "VGA-MSI-5080": {"vram_gb": 16, "memory_type": "GDDR7",  "tdp_w": 320},
    # CPU
    "CPU-AMD7800X3D": {"socket": "AM5",     "tdp_w": 120},
    "CPU-INT14700K":  {"socket": "LGA1700", "tdp_w": 125},
    "CPU-IN-14400F":  {"socket": "LGA1700", "tdp_w": 65},
    # Mainboard
    "MB-B650TOMA":   {"socket": "AM5",     "ram_type": "DDR5", "form_factor": "ATX"},
    "MB-MSI-B760MA": {"socket": "LGA1700", "ram_type": "DDR5", "form_factor": "M-ATX"},
    "MB-GB-Z790AE":  {"socket": "LGA1700", "ram_type": "DDR5", "form_factor": "ATX"},
    # RAM
    "RAM-KF-16D5": {"ram_gb": 16, "ram_type": "DDR5", "bus_mhz": 5600},
    "RAM-COR32D5": {"ram_gb": 32, "ram_type": "DDR5", "bus_mhz": 6000},
    "RAM-KF-64D5": {"ram_gb": 64, "ram_type": "DDR5", "bus_mhz": 6000},
    # SSD
    "SSD-SS-500G":   {"storage_gb": 500,  "pcie_gen": "Gen3"},
    "SSD-SAM990P1T": {"storage_gb": 1000, "pcie_gen": "Gen4"},
    "SSD-SS-2TB":    {"storage_gb": 2000, "pcie_gen": "Gen4"},
    # Monitor
    "MON-LG27GP850": {"panel": "Nano IPS", "refresh_hz": 180, "resolution": "2K QHD"},
    # PSU
    "PSU-CM-650W":  {"wattage": 650,  "efficiency": "80+ Bronze"},
    "PSU-RM850E":   {"wattage": 850,  "efficiency": "80+ Gold"},
    "PSU-AS-1000W": {"wattage": 1000, "efficiency": "80+ Gold"},
    # Case
    "CASE-XM-AQM": {"form_factor": "M-ATX"},
    "CASE-NZ-H6W": {"form_factor": "ATX"},
    # Cooler
    "COOL-TR-PA120": {"cooling_type": "Air"},
    "COOL-DC-LS720": {"cooling_type": "AIO 360mm"},
}

INVENTORY = {
    "TTY-PC-7800X3D": {"HCM01": 9,  "HN01": 6},
    "TTY-PC-14400F":  {"HCM01": 12, "HN01": 10},
    "TTY-PC-W14400F": {"HCM01": 7,  "HN01": 6},
    "TTY-PC-14700K":  {"HCM01": 4,  "HN01": 5},
    "TTY-PC-9800X3D": {"HCM01": 3,  "HN01": 2},
    "LAP-ROG16G":     {"HCM01": 4,  "HN01": 3},
    "LAP-AC-ANV15":   {"HCM01": 18, "HN01": 12},
    "LAP-LN-LOQ15":   {"HCM01": 11, "HN01": 9},
    "LAP-AS-TUFA15":  {"HCM01": 9,  "HN01": 8},
    "LAP-MS-KATANA15":{"HCM01": 6,  "HN01": 7},
    "GPU-NV4070S":    {"HCM01": 12, "HN01": 9},
    "CPU-AMD7800X3D": {"HCM01": 15, "HN01": 11},
    "CPU-INT14700K":  {"HCM01": 9,  "HN01": 7},
    "MB-B650TOMA":    {"HCM01": 8,  "HN01": 4},
    "RAM-COR32D5":    {"HCM01": 22, "HN01": 18},
    "SSD-SAM990P1T":  {"HCM01": 26, "HN01": 14},
    "MON-LG27GP850":  {"HCM01": 7,  "HN01": 6},
    "PSU-RM850E":     {"HCM01": 14, "HN01": 10},
    "CPU-IN-14400F":  {"HCM01": 14, "HN01": 11},
    "MB-MSI-B760MA":  {"HCM01": 10, "HN01": 8},
    "MB-GB-Z790AE":   {"HCM01": 6,  "HN01": 5},
    "VGA-AS-4060":    {"HCM01": 16, "HN01": 12},
    "VGA-MSI-5080":   {"HCM01": 4,  "HN01": 3},
    "RAM-KF-16D5":    {"HCM01": 24, "HN01": 19},
    "RAM-KF-64D5":    {"HCM01": 8,  "HN01": 6},
    "SSD-SS-500G":    {"HCM01": 28, "HN01": 20},
    "SSD-SS-2TB":     {"HCM01": 9,  "HN01": 7},
    "PSU-CM-650W":    {"HCM01": 20, "HN01": 15},
    "PSU-AS-1000W":   {"HCM01": 6,  "HN01": 5},
    "CASE-XM-AQM":    {"HCM01": 18, "HN01": 14},
    "CASE-NZ-H6W":    {"HCM01": 9,  "HN01": 7},
    "COOL-TR-PA120":  {"HCM01": 21, "HN01": 16},
    "COOL-DC-LS720":  {"HCM01": 10, "HN01": 8},
}

PURCHASE_ORDERS = [
    {"id": "PN-2611-01", "branch": "HCM01", "supplierId": "NCC-FPT", "staffId": "NV-01", "date": "20/11/2026 10:00", "note": "Nhập lô RTX 4070 SUPER", "items": [{"sku": "GPU-NV4070S", "qty": 12, "cost": 16200000}]},
    {"id": "PN-2611-02", "branch": "HN01",  "supplierId": "NCC-TLC", "staffId": "NV-05", "date": "22/11/2026 14:15", "note": "Nhập bổ sung Ryzen 7 7800X3D", "items": [{"sku": "CPU-AMD7800X3D", "qty": 10, "cost": 9500000}]},
    {"id": "PN-2611-03", "branch": "HCM01", "supplierId": "NCC-VSP", "staffId": "NV-01", "date": "24/11/2026 09:30", "note": "Nhập lô RTX 5080 & Nguồn 1000W", "items": [{"sku": "VGA-MSI-5080", "qty": 5, "cost": 29800000}, {"sku": "PSU-AS-1000W", "qty": 6, "cost": 4950000}]},
    {"id": "PN-2611-04", "branch": "HN01",  "supplierId": "NCC-FPT", "staffId": "NV-05", "date": "26/11/2026 16:00", "note": "Nhập màn hình LG 2K 180Hz & SSD 990 PRO", "items": [{"sku": "MON-LG27GP850", "qty": 8, "cost": 7100000}, {"sku": "SSD-SS-2TB", "qty": 10, "cost": 4300000}]},
]

ORDERS = [
    {"id": "DH-2611-084", "branch": "HCM01", "customerId": "KH-001", "staffId": "NV-02", "orderType": "Bán lẻ", "paymentMethod": "Chuyển khoản", "date": "28/11/2026 09:42", "status": "Hoàn thành", "items": [{"sku": "GPU-NV4070S", "qty": 1, "price": 17990000}, {"sku": "PSU-RM850E", "qty": 1, "price": 3190000}]},
    {"id": "DH-2611-083", "branch": "HN01",  "customerId": "KH-002", "staffId": "NV-06", "orderType": "Build PC", "paymentMethod": "Chuyển khoản", "date": "28/11/2026 09:15", "status": "Đang lắp ráp", "items": [{"sku": "CPU-AMD7800X3D", "qty": 1, "price": 10490000}, {"sku": "MB-B650TOMA", "qty": 1, "price": 5490000}, {"sku": "RAM-COR32D5", "qty": 1, "price": 3290000}]},
    {"id": "DH-2611-082", "branch": "HCM01", "customerId": "KH-003", "staffId": "NV-04", "orderType": "Doanh nghiệp", "paymentMethod": "Chuyển khoản", "date": "27/11/2026 17:30", "status": "Hoàn thành", "items": [{"sku": "LAP-ROG16G", "qty": 2, "price": 52990000}]},
    {"id": "DH-2611-081", "branch": "HN01",  "customerId": "KH-004", "staffId": "NV-05", "orderType": "Bán lẻ", "paymentMethod": "Tiền mặt", "date": "27/11/2026 15:10", "status": "Đang giao 2h", "deliveryAddress": "Tòa nhà Discovery Complex, 302 Cầu Giấy, Hà Nội", "items": [{"sku": "MON-LG27GP850", "qty": 1, "price": 7990000}, {"sku": "SSD-SAM990P1T", "qty": 2, "price": 2890000}]},
    {"id": "DH-2611-080", "branch": "HN01",  "customerId": "KH-005", "staffId": "NV-06", "orderType": "Bán lẻ", "paymentMethod": "Thẻ / Trả góp", "date": "27/11/2026 11:05", "status": "Chờ xác nhận", "items": [{"sku": "CPU-INT14700K", "qty": 1, "price": 10890000}]},
    {"id": "DH-2611-085", "branch": "HCM01", "customerId": "KH-008", "staffId": "NV-04", "orderType": "Build PC", "paymentMethod": "Chuyển khoản", "date": "29/11/2026 10:20", "status": "Hoàn thành", "items": [{"sku": "TTY-PC-9800X3D", "qty": 1, "price": 67680000}, {"sku": "MON-LG27GP850", "qty": 1, "price": 7990000}]},
    {"id": "DH-2611-086", "branch": "HN01",  "customerId": "KH-010", "staffId": "NV-05", "orderType": "Doanh nghiệp", "paymentMethod": "Chuyển khoản", "date": "29/11/2026 11:45", "status": "Hoàn thành", "items": [{"sku": "TTY-PC-14700K", "qty": 2, "price": 51680000}, {"sku": "RAM-KF-64D5", "qty": 2, "price": 7490000}]},
    {"id": "DH-2611-087", "branch": "HCM01", "customerId": "KH-011", "staffId": "NV-02", "orderType": "Build PC", "paymentMethod": "Thẻ / Trả góp", "date": "29/11/2026 14:10", "status": "Đang lắp ráp", "items": [{"sku": "TTY-PC-W14400F", "qty": 1, "price": 21590000}, {"sku": "CASE-NZ-H6W", "qty": 1, "price": 2890000}, {"sku": "COOL-DC-LS720", "qty": 1, "price": 2990000}]},
    {"id": "DH-2611-088", "branch": "HN01",  "customerId": "KH-009", "staffId": "NV-06", "orderType": "Bán lẻ", "paymentMethod": "Chuyển khoản", "date": "30/11/2026 09:05", "status": "Đang giao 2h", "items": [{"sku": "VGA-MSI-5080", "qty": 1, "price": 32990000}, {"sku": "PSU-AS-1000W", "qty": 1, "price": 5490000}]},
    {"id": "DH-2611-089", "branch": "HCM01", "customerId": "KH-006", "staffId": "NV-01", "orderType": "Bán lẻ", "paymentMethod": "Tiền mặt", "date": "30/11/2026 13:30", "status": "Hoàn thành", "items": [{"sku": "LAP-LN-LOQ15", "qty": 1, "price": 26490000}, {"sku": "SSD-SS-2TB", "qty": 1, "price": 4890000}]},
    {"id": "DH-2611-090", "branch": "HN01",  "customerId": "KH-012", "staffId": "NV-06", "orderType": "Bán lẻ", "paymentMethod": "Tiền mặt", "date": "30/11/2026 15:40", "status": "Chờ xác nhận", "items": [{"sku": "LAP-AC-ANV15", "qty": 1, "price": 20990000}, {"sku": "COOL-TR-PA120", "qty": 1, "price": 890000}]},
    # Historical completed orders matching the seeded warranty (RMA) serials, customers, and purchase dates
    {"id": "DH-2603-001", "branch": "HCM01", "customerId": "KH-006", "staffId": "NV-02", "orderType": "Bán lẻ",       "paymentMethod": "Chuyển khoản", "date": "14/03/2026 10:15", "status": "Hoàn thành", "items": [{"sku": "GPU-NV4070S",   "qty": 1, "price": 17990000}]},
    {"id": "DH-2608-002", "branch": "HN01",  "customerId": "KH-007", "staffId": "NV-06", "orderType": "Bán lẻ",       "paymentMethod": "Chuyển khoản", "date": "02/08/2026 14:20", "status": "Hoàn thành", "items": [{"sku": "MB-B650TOMA",   "qty": 1, "price": 5490000}]},
    {"id": "DH-2606-003", "branch": "HCM01", "customerId": "KH-008", "staffId": "NV-04", "orderType": "Bán lẻ",       "paymentMethod": "Chuyển khoản", "date": "10/06/2026 11:30", "status": "Hoàn thành", "items": [{"sku": "PSU-RM850E",    "qty": 1, "price": 3190000}]},
    {"id": "DH-2609-004", "branch": "HN01",  "customerId": "KH-009", "staffId": "NV-05", "orderType": "Bán lẻ",       "paymentMethod": "Chuyển khoản", "date": "19/09/2026 16:05", "status": "Hoàn thành", "items": [{"sku": "MON-LG27GP850", "qty": 1, "price": 7990000}]},
    {"id": "DH-2605-005", "branch": "HCM01", "customerId": "KH-003", "staffId": "NV-01", "orderType": "Doanh nghiệp", "paymentMethod": "Chuyển khoản", "date": "12/05/2026 09:45", "status": "Hoàn thành", "items": [{"sku": "LAP-ROG16G",    "qty": 1, "price": 52990000}]},
    {"id": "DH-2607-006", "branch": "HN01",  "customerId": "KH-010", "staffId": "NV-05", "orderType": "Doanh nghiệp", "paymentMethod": "Chuyển khoản", "date": "04/07/2026 15:10", "status": "Hoàn thành", "items": [{"sku": "SSD-SAM990P1T", "qty": 1, "price": 2890000}]},
]

ORDER_BUILD_PHOTOS = [
    {"orderId": "DH-2611-085", "branch": "HCM01", "photoSeq": 1, "photoUrl": "assets/products/PC-BLACK.jpg"},
    {"orderId": "DH-2611-083", "branch": "HN01",  "photoSeq": 1, "photoUrl": "assets/products/PC-WHITE.jpg"},
]

SERIALS = [
    {"serial": "SN-NV4070S-8821", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "DaBan",    "purchaseId": "PN-2611-01", "orderId": "DH-2611-084"},
    {"serial": "SN-RM850E-4102",  "sku": "PSU-RM850E",     "branch": "HCM01", "status": "DaBan",    "purchaseId": "PN-2611-01", "orderId": "DH-2611-084"},
    {"serial": "SN-7800X3D-1190", "sku": "CPU-AMD7800X3D", "branch": "HN01",  "status": "DaBan",    "purchaseId": "PN-2611-02", "orderId": "DH-2611-083"},
    {"serial": "SN-B650-9033",    "sku": "MB-B650TOMA",    "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-083"},
    {"serial": "SN-DDR5-7741",    "sku": "RAM-COR32D5",    "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-083"},
    {"serial": "SN-ROG16-0041",   "sku": "LAP-ROG16G",     "branch": "HCM01", "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-082"},
    {"serial": "SN-ROG16-0042",   "sku": "LAP-ROG16G",     "branch": "HCM01", "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-082"},
    {"serial": "SN-LG27-5529",    "sku": "MON-LG27GP850",  "branch": "HN01",  "status": "DaBan",    "purchaseId": "PN-2611-04", "orderId": "DH-2611-081"},
    {"serial": "SN-990P-2281",    "sku": "SSD-SAM990P1T",  "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-081"},
    {"serial": "SN-990P-2282",    "sku": "SSD-SAM990P1T",  "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-081"},
    {"serial": "SN-14700K-6712",  "sku": "CPU-INT14700K",  "branch": "HN01",  "status": "DaBan",    "purchaseId": None,         "orderId": "DH-2611-080"},
    {"serial": "SN-5080-3301",    "sku": "VGA-MSI-5080",   "branch": "HN01",  "status": "DaBan",    "purchaseId": "PN-2611-03", "orderId": "DH-2611-088"},
    {"serial": "SN-1000W-4402",   "sku": "PSU-AS-1000W",   "branch": "HN01",  "status": "DaBan",    "purchaseId": "PN-2611-03", "orderId": "DH-2611-088"},
    {"serial": "SN-NV4070S-7120", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2603-001"},
    {"serial": "SN-B650-4418",    "sku": "MB-B650TOMA",    "branch": "HN01",  "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2608-002"},
    {"serial": "SN-RM850E-5510",  "sku": "PSU-RM850E",     "branch": "HCM01", "status": "BaoHanh",  "purchaseId": "PN-2611-01", "orderId": "DH-2606-003"},
    {"serial": "SN-LG27-6190",    "sku": "MON-LG27GP850",  "branch": "HN01",  "status": "BaoHanh",  "purchaseId": "PN-2611-04", "orderId": "DH-2609-004"},
    {"serial": "SN-ROG16-0099",   "sku": "LAP-ROG16G",     "branch": "HCM01", "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2605-005"},
    {"serial": "SN-990P-3105",    "sku": "SSD-SAM990P1T",  "branch": "HN01",  "status": "BaoHanh",  "purchaseId": None,         "orderId": "DH-2607-006"},
    {"serial": "SN-NV4070S-9001", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "TrongKho", "purchaseId": "PN-2611-01", "orderId": None},
    {"serial": "SN-NV4070S-9002", "sku": "GPU-NV4070S",    "branch": "HCM01", "status": "TrongKho", "purchaseId": "PN-2611-01", "orderId": None},
    {"serial": "SN-7800X3D-2001", "sku": "CPU-AMD7800X3D", "branch": "HN01",  "status": "TrongKho", "purchaseId": "PN-2611-02", "orderId": None},
    {"serial": "SN-DDR5-8001",    "sku": "RAM-COR32D5",    "branch": "HCM01", "status": "TrongKho", "purchaseId": None,         "orderId": None},
    {"serial": "SN-5080-9100",    "sku": "VGA-MSI-5080",   "branch": "HCM01", "status": "TrongKho", "purchaseId": "PN-2611-03", "orderId": None},
    {"serial": "SN-LG27-9200",    "sku": "MON-LG27GP850",  "branch": "HN01",  "status": "TrongKho", "purchaseId": "PN-2611-04", "orderId": None},
]

TRANSFERS = [
    {"id": "DC-1128-01", "from": "HCM01", "to": "HN01",  "sku": "GPU-NV4070S",   "qty": 3, "time": "Hôm nay, 08:30", "status": "Đang vận chuyển"},
    {"id": "DC-1127-04", "from": "HN01",  "to": "HCM01", "sku": "MB-B650TOMA",   "qty": 2, "time": "27/11/2026",     "status": "Đã nhập kho"},
    {"id": "DC-1129-02", "from": "HCM01", "to": "HN01",  "sku": "VGA-MSI-5080",  "qty": 2, "time": "29/11/2026",     "status": "Đang vận chuyển"},
    {"id": "DC-1130-03", "from": "HN01",  "to": "HCM01", "sku": "SSD-SS-2TB",    "qty": 4, "time": "30/11/2026",     "status": "Chờ duyệt"},
]

WARRANTIES = [
    {"id": "RMA-2611-12", "serial": "SN-NV4070S-7120", "branch": "HCM01", "customerId": "KH-006", "issue": "Quạt kêu rè ở tải >75%", "receivedDate": "25/11/2026", "status": "Gửi hãng"},
    {"id": "RMA-2611-11", "serial": "SN-B650-4418",    "branch": "HN01",  "customerId": "KH-007", "issue": "Không nhận khe RAM B2", "receivedDate": "24/11/2026", "status": "Đang kiểm tra"},
    {"id": "RMA-2611-13", "serial": "SN-RM850E-5510",  "branch": "HCM01", "customerId": "KH-008", "issue": "Sập nguồn đột ngột khi tải GPU 100%, phát tiếng coil whine", "receivedDate": "28/11/2026", "status": "Đang kiểm tra"},
    {"id": "RMA-2611-14", "serial": "SN-LG27-6190",    "branch": "HN01",  "customerId": "KH-009", "issue": "Xuất hiện 2 điểm chết (dead pixel) góc phải màn hình Nano IPS", "receivedDate": "28/11/2026", "status": "Gửi hãng"},
    {"id": "RMA-2611-15", "serial": "SN-ROG16-0099",   "branch": "HCM01", "customerId": "KH-003", "issue": "Laptop quá nhiệt 96°C khi render, cần vệ sinh và tra keo Liquid Metal", "receivedDate": "29/11/2026", "status": "Hoàn tất"},
    {"id": "RMA-2611-16", "serial": "SN-990P-3105",    "branch": "HN01",  "customerId": "KH-010", "issue": "SSD giảm tốc độ ghi xuống 900MB/s, cần cập nhật firmware Samsung", "receivedDate": "30/11/2026", "status": "Chờ linh kiện"},
]

WARRANTY_HISTORY = [
    {
        "warrantyId": "RMA-2611-12", "branch": "HCM01", "entrySeq": 1,
        "serviceId": "SRV-2611-12-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-04",
        "note": "Quạt kêu rè ở tải >75%",
        "diagnosis": "Kiểm tra ban đầu phát hiện bạc đạn quạt số 2 bị rơ",
        "costCharged": 0, "loggedAt": "25/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-12", "branch": "HCM01", "entrySeq": 2,
        "serviceId": "SRV-2611-12-02", "status": "Gửi hãng", "action": "SENT_TO_VENDOR", "actor": "NV-04",
        "note": "Chuyển trung tâm bảo hành hãng thay cụm quạt chính hãng",
        "diagnosis": "Cần thay quạt tản nhiệt GPU theo chính sách bảo hành",
        "costCharged": 0, "loggedAt": "26/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-11", "branch": "HN01", "entrySeq": 1,
        "serviceId": "SRV-2611-11-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-05",
        "note": "Không nhận khe RAM B2",
        "diagnosis": "Đang đo tín hiệu chân socket AM5 và khe DIMM B2",
        "costCharged": 0, "loggedAt": "24/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-13", "branch": "HCM01", "entrySeq": 1,
        "serviceId": "SRV-2611-13-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-04",
        "note": "Sập nguồn đột ngột khi tải GPU 100%, phát tiếng coil whine",
        "diagnosis": "Đang test tải 850W trên thiết bị đo nguồn chuyên dụng",
        "costCharged": 0, "loggedAt": "28/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-14", "branch": "HN01", "entrySeq": 1,
        "serviceId": "SRV-2611-14-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-05",
        "note": "Xuất hiện 2 điểm chết (dead pixel) góc phải màn hình Nano IPS",
        "diagnosis": "Xác nhận 2 điểm chết đủ điều kiện đổi tấm nền hãng",
        "costCharged": 0, "loggedAt": "28/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-14", "branch": "HN01", "entrySeq": 2,
        "serviceId": "SRV-2611-14-02", "status": "Gửi hãng", "action": "SENT_TO_VENDOR", "actor": "NV-05",
        "note": "Gửi màn hình về trung tâm bảo hành LG",
        "diagnosis": "Chờ hãng thay tấm nền Nano IPS chính hãng",
        "costCharged": 0, "loggedAt": "29/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-15", "branch": "HCM01", "entrySeq": 1,
        "serviceId": "SRV-2611-15-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-04",
        "note": "Laptop quá nhiệt 96°C khi render, cần vệ sinh và tra keo Liquid Metal",
        "diagnosis": "Keo tản nhiệt khô, bụi kín khe tản nhiệt GPU/CPU",
        "costCharged": 0, "loggedAt": "29/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-15", "branch": "HCM01", "entrySeq": 2,
        "serviceId": "SRV-2611-15-02", "status": "Hoàn tất", "action": "REPAIR_COMPLETED", "actor": "NV-04",
        "note": "Đã vệ sinh và tra lại Liquid Metal, stress test 78°C ổn định",
        "diagnosis": "Hoàn tất bảo dưỡng hệ thống tản nhiệt, sẵn sàng trả khách",
        "costCharged": 0, "loggedAt": "30/11/2026", "returnDate": "30/11/2026",
    },
    {
        "warrantyId": "RMA-2611-16", "branch": "HN01", "entrySeq": 1,
        "serviceId": "SRV-2611-16-01", "status": "Đang kiểm tra", "action": "RECEIVED", "actor": "NV-05",
        "note": "SSD giảm tốc độ ghi xuống 900MB/s, cần cập nhật firmware Samsung",
        "diagnosis": "Phát hiện lỗi controller NAND suy giảm tốc độ ghi tuần tự",
        "costCharged": 0, "loggedAt": "30/11/2026", "returnDate": None,
    },
    {
        "warrantyId": "RMA-2611-16", "branch": "HN01", "entrySeq": 2,
        "serviceId": "SRV-2611-16-02", "status": "Chờ linh kiện", "action": "AWAITING_PART", "actor": "NV-05",
        "note": "Đặt ổ SSD 990 PRO đổi bảo hành từ kho hãng",
        "diagnosis": "Cần đổi mới ổ SSD theo tiêu chuẩn bảo hành Samsung",
        "costCharged": 0, "loggedAt": "01/12/2026", "returnDate": None,
    },
]

RBAC_PERMS = [
    {"id": "overview",     "tab": "overview",     "title": "Xem báo cáo doanh thu & thống kê",     "desc": "Truy cập KPI doanh thu, biểu đồ và chỉ số tài chính", "admin": True, "sales": False, "tech": False},
    {"id": "inventory",    "tab": "inventory",    "title": "Quản lý CSDL sản phẩm & tồn kho",      "desc": "Xem tồn kho linh kiện, cập nhật giá và thêm SKU mới", "admin": True, "sales": True,  "tech": True},
    {"id": "orders",       "tab": "orders",       "title": "Xác nhận & Tạo đơn hàng tại quầy",     "desc": "Duyệt đơn đặt hàng online và lập hóa đơn POS trực tiếp", "admin": True, "sales": True,  "tech": False},
    {"id": "pc-templates", "tab": "pc-templates", "title": "Dựng & Đăng cấu hình PC mẫu",          "desc": "Lắp sẵn bộ PC mẫu và xuất bản lên Trang chủ bán hàng", "admin": True, "sales": False, "tech": True},
    {"id": "partners",     "tab": "partners",     "title": "Quản lý Khách hàng & Nhà cung cấp",    "desc": "Tra cứu khách hàng, tạo phiếu nhập kho từ NCC", "admin": True, "sales": True,  "tech": False},
    {"id": "branches",     "tab": "branches",     "title": "Quản lý Chi nhánh & Nhân sự",          "desc": "Theo dõi hiệu suất 2 Showroom và danh sách nhân sự", "admin": True, "sales": False, "tech": False},
    {"id": "warranty",     "tab": "warranty",     "title": "Tiếp nhận Bảo hành & Serial (RMA)",    "desc": "Tra cứu Serial tự động JOIN khách hàng & tiếp nhận RMA", "admin": True, "sales": True,  "tech": True},
    {"id": "rbac",         "tab": "rbac",         "title": "Quản lý nhân sự & Phân quyền",         "desc": "Chỉnh sửa ma trận quyền hạn và gán vai trò tài khoản", "admin": True, "sales": False, "tech": False},
]
