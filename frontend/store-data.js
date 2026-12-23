// =============================================================================
// TechToYou Shared Catalog, 2-Branch Inventory & LocalStorage ERP Bridge
// =============================================================================

const BRANCHES = [
  { id: 'HCM01', code: 'CN-HCM01', name: 'Quận 1, TP.HCM', address: '128 Nguyễn Thị Minh Khai, Q.1, TP.HCM', hotline: '028.3939.6868' },
  { id: 'HN01',  code: 'CN-HN01',  name: 'Cầu Giấy, Hà Nội', address: '215 Xuân Thủy, Cầu Giấy, Hà Nội', hotline: '024.3838.6868' }
];

const PRODUCTS = [
  // PC Gaming Showcase (5 items)
  {
    sku: 'TTY-PC-7800X3D',
    name: 'PC TechToYou Ryzen 7 7800X3D / RTX 5070 12GB GDDR7',
    category: 'PC Gaming',
    brand: 'TechToYou',
    pcCat: 'ryzen',
    section: 'pc',
    image: 'assets/products/PC-WHITE.jpg',
    gallery: ['assets/products/PC-WHITE.jpg', 'assets/products/PC-BLACK.jpg', 'assets/products/GPU-NV4070S.webp', 'assets/products/RAM-COR32D5.webp'],
    price: 48680000,
    oldPrice: 53990000,
    warranty: 36,
    chipSpecs: ['R7 7800X3D', 'RTX 5070', '32GB DDR5', '1TB Gen4'],
    specs: [
      { label: 'CPU', val: 'AMD Ryzen 7 7800X3D (8 Nhân 16 Luồng, 5.0GHz, 104MB Cache)' },
      { label: 'Mainboard', val: 'ASUS TUF GAMING B650M-PLUS WIFI DDR5' },
      { label: 'VGA', val: 'ASUS TUF Gaming GeForce RTX 5070 12GB GDDR7' },
      { label: 'RAM', val: 'TeamGroup T-Force Delta RGB 32GB (2x16GB) DDR5 6000MHz' },
      { label: 'Ổ cứng SSD', val: 'Kingston KC3000 1TB M.2 NVMe PCIe Gen4 (Đọc 7000MB/s)' },
      { label: 'Nguồn PSU', val: 'Corsair RM750e 750W 80 Plus Gold Full Modular' },
      { label: 'Vỏ Case', val: 'NZXT H6 Flow White Panoramic Kính cường lực' },
      { label: 'Tản nhiệt', val: 'Tản nhiệt nước AIO DeepCool LS720 360mm ARGB' }
    ]
  },
  {
    sku: 'TTY-PC-14400F',
    name: 'PC TechToYou Intel i5-14400F / RTX 3050 6GB',
    category: 'PC Gaming',
    brand: 'TechToYou',
    pcCat: 'i5',
    section: 'pc',
    image: 'assets/products/PC-BLACK.jpg',
    gallery: ['assets/products/PC-BLACK.jpg', 'assets/products/PC-WHITE.jpg', 'assets/products/CPU-INT14700K.jpg', 'assets/products/RAM-COR32D5.webp'],
    price: 18290000,
    oldPrice: 19380000,
    warranty: 36,
    chipSpecs: ['i5-14400F', 'RTX 3050', '16GB DDR4', '512GB SSD'],
    specs: [
      { label: 'CPU', val: 'Intel Core i5-14400F (10 Nhân 16 Luồng, 4.7GHz)' },
      { label: 'Mainboard', val: 'MSI PRO B760M-E DDR4' },
      { label: 'VGA', val: 'ASUS Dual GeForce RTX 3050 OC 6GB GDDR6' },
      { label: 'RAM', val: 'Kingston FURY Beast 16GB (2x8GB) 3200MHz' },
      { label: 'Ổ cứng SSD', val: 'Kingston NV2 500GB M.2 NVMe PCIe Gen4' },
      { label: 'Nguồn PSU', val: 'Cooler Master MWE 550W Bronze V2' }
    ]
  },
  {
    sku: 'TTY-PC-W14400F',
    name: 'PC TechToYou White i5-14400F / RTX 4060 8GB',
    category: 'PC Gaming',
    brand: 'TechToYou',
    pcCat: 'i5',
    section: 'pc',
    image: 'assets/products/PC-WHITE.jpg',
    gallery: ['assets/products/PC-WHITE.jpg', 'assets/products/GPU-NV4070S.webp', 'assets/products/RAM-COR32D5.webp', 'assets/products/SSD-SAM990P1T.webp'],
    price: 21590000,
    oldPrice: 23490000,
    warranty: 36,
    chipSpecs: ['i5-14400F', 'RTX 4060', '16GB DDR5', '1TB NVMe'],
    specs: [
      { label: 'CPU', val: 'Intel Core i5-14400F (10 Nhân 16 Luồng)' },
      { label: 'Mainboard', val: 'MSI PRO B760M-A WIFI DDR5' },
      { label: 'VGA', val: 'ASUS Dual RTX 4060 White OC 8GB' },
      { label: 'RAM', val: '16GB DDR5 5600MHz' },
      { label: 'Ổ cứng SSD', val: '1TB NVMe PCIe Gen4' }
    ]
  },
  {
    sku: 'TTY-PC-14700K',
    name: 'PC TechToYou Intel i7-14700K / RTX 5070 Ti 16GB',
    category: 'PC Gaming',
    brand: 'TechToYou',
    pcCat: 'i7',
    section: 'pc',
    image: 'assets/products/PC-BLACK.jpg',
    gallery: ['assets/products/PC-BLACK.jpg', 'assets/products/CPU-INT14700K.jpg', 'assets/products/GPU-NV4070S.webp', 'assets/products/PSU-RM850E.webp'],
    price: 51680000,
    oldPrice: 55990000,
    warranty: 36,
    chipSpecs: ['i7-14700K', 'RTX 5070 Ti', '32GB DDR5', '1TB Gen4'],
    specs: [
      { label: 'CPU', val: 'Intel Core i7-14700K (20 Nhân 28 Luồng, 5.6GHz)' },
      { label: 'Mainboard', val: 'GIGABYTE Z790 AORUS ELITE AX DDR5' },
      { label: 'VGA', val: 'ASUS TUF RTX 5070 Ti 16GB GDDR7' },
      { label: 'RAM', val: 'Corsair Vengeance RGB 32GB DDR5 6000MHz' },
      { label: 'Ổ cứng SSD', val: 'Samsung 990 PRO 1TB NVMe PCIe 4.0' },
      { label: 'Nguồn PSU', val: 'Corsair RM850e 850W 80 Plus Gold' }
    ]
  },
  {
    sku: 'TTY-PC-9800X3D',
    name: 'PC TechToYou Ryzen 7 9800X3D / RTX 5080 16GB',
    category: 'PC Gaming',
    brand: 'TechToYou',
    pcCat: 'ryzen',
    section: 'pc',
    flashSale: true,
    flashRemaining: 5,
    image: 'assets/products/PC-BLACK.jpg',
    gallery: ['assets/products/PC-BLACK.jpg', 'assets/products/PC-WHITE.jpg', 'assets/products/CPU-AMD7800X3D.webp', 'assets/products/PSU-RM850E.webp'],
    price: 67680000,
    oldPrice: 72990000,
    warranty: 36,
    chipSpecs: ['R7 9800X3D', 'RTX 5080', '64GB DDR5', '2TB Gen5'],
    specs: [
      { label: 'CPU', val: 'AMD Ryzen 7 9800X3D (8 Nhân 16 Luồng, 5.2GHz)' },
      { label: 'Mainboard', val: 'MSI MAG X870 TOMAHAWK WIFI' },
      { label: 'VGA', val: 'MSI GeForce RTX 5080 Gaming Trio 16GB GDDR7' },
      { label: 'RAM', val: 'Kingston FURY Beast RGB 64GB DDR5 6000MHz' },
      { label: 'Ổ cứng SSD', val: 'Samsung 990 PRO 2TB NVMe PCIe Gen4' }
    ]
  },

  // Laptop Showcase (5 items)
  {
    sku: 'LAP-ROG16G',
    name: 'ASUS ROG Zephyrus G16 OLED Ultra 9 / RTX 4070',
    category: 'Laptop',
    brand: 'ASUS',
    section: 'laptop',
    flashSale: true,
    flashRemaining: 3,
    image: 'assets/products/LAP-ROG16G.webp',
    gallery: ['assets/products/LAP-ROG16G.webp', 'assets/banners/promo-laptop.jpg'],
    price: 52990000,
    oldPrice: 56990000,
    warranty: 24,
    specs: [
      { label: 'CPU', val: 'Intel Core Ultra 9 185H (16 Nhân 22 Luồng)' },
      { label: 'VGA', val: 'NVIDIA GeForce RTX 4070 8GB GDDR6' },
      { label: 'RAM', val: '32GB LPDDR5X 7467MHz' },
      { label: 'Màn hình', val: '16" 2.5K ROG Nebula OLED 240Hz 100% DCI-P3' },
      { label: 'SSD', val: '1TB PCIe 4.0 NVMe · Trọng lượng 1.85kg' }
    ]
  },
  {
    sku: 'LAP-AC-ANV15',
    name: 'Laptop Gaming Acer Nitro V 15 ANV15-51-58AN',
    category: 'Laptop',
    brand: 'ACER',
    section: 'laptop',
    image: 'assets/products/LAP-ROG16G.webp',
    price: 20990000,
    oldPrice: 23990000,
    warranty: 24,
    specs: [
      { label: 'CPU', val: 'Intel Core i5-13420H' },
      { label: 'RAM / SSD', val: '16GB DDR5 · 512GB NVMe' },
      { label: 'VGA', val: 'NVIDIA GeForce RTX 4050 6GB' },
      { label: 'Màn hình', val: '15.6" FHD IPS 144Hz' }
    ]
  },
  {
    sku: 'LAP-LN-LOQ15',
    name: 'Laptop Lenovo LOQ 15ARP9 Ryzen 7 7435HS / RTX 4060',
    category: 'Laptop',
    brand: 'LENOVO',
    section: 'laptop',
    image: 'assets/products/LAP-ROG16G.webp',
    price: 26490000,
    oldPrice: 29490000,
    warranty: 24,
    specs: [
      { label: 'CPU', val: 'AMD Ryzen 7 7435HS' },
      { label: 'RAM / SSD', val: '24GB DDR5 · 512GB NVMe' },
      { label: 'VGA', val: 'NVIDIA GeForce RTX 4060 8GB' },
      { label: 'Màn hình', val: '15.6" FHD IPS 144Hz 100% sRGB' }
    ]
  },
  {
    sku: 'LAP-AS-TUFA15',
    name: 'Laptop ASUS TUF Gaming A15 FA507NVR',
    category: 'Laptop',
    brand: 'ASUS',
    section: 'laptop',
    image: 'assets/products/LAP-ROG16G.webp',
    price: 25290000,
    oldPrice: 27990000,
    warranty: 24,
    specs: [
      { label: 'CPU', val: 'AMD Ryzen 7 7435HS' },
      { label: 'RAM / SSD', val: '16GB DDR5 · 512GB NVMe' },
      { label: 'VGA', val: 'RTX 4060 8GB · MUX Switch' },
      { label: 'Màn hình', val: '15.6" FHD 144Hz 100% sRGB' }
    ]
  },
  {
    sku: 'LAP-MS-KATANA15',
    name: 'Laptop Gaming MSI Katana 15 B13VFK i7 / RTX 4060',
    category: 'Laptop',
    brand: 'MSI',
    section: 'laptop',
    image: 'assets/products/LAP-ROG16G.webp',
    price: 28790000,
    oldPrice: 31990000,
    warranty: 24,
    specs: [
      { label: 'CPU', val: 'Intel Core i7-13620H' },
      { label: 'RAM / SSD', val: '16GB DDR5 · 1TB NVMe' },
      { label: 'VGA', val: 'NVIDIA GeForce RTX 4060 8GB' },
      { label: 'Màn hình', val: '15.6" FHD IPS 144Hz' }
    ]
  },

  // Components & Flash Sale Items (synced with 3NF SQL & CSDLNC)
  {
    sku: 'GPU-NV4070S',
    name: 'ASUS Dual GeForce RTX 4070 SUPER OC 12GB',
    category: 'VGA',
    brand: 'ASUS',
    section: 'component',
    flashSale: true,
    flashRemaining: 1,
    image: 'assets/products/GPU-NV4070S.webp',
    price: 17990000,
    oldPrice: 19490000,
    warranty: 36,
    specs: [
      { label: 'Dung lượng VRAM', val: '12GB GDDR6X 192-bit' },
      { label: 'Xung nhịp Boost', val: '2550 MHz (OC Mode)' },
      { label: 'Tản nhiệt', val: '2x Axial-tech Fan · Chuẩn PCIe 4.0' },
      { label: 'Nguồn đề xuất', val: '650W trở lên' }
    ]
  },
  {
    sku: 'CPU-AMD7800X3D',
    name: 'AMD Ryzen 7 7800X3D (8C/16T, 5.0GHz, 3D V-Cache)',
    category: 'CPU',
    brand: 'AMD',
    section: 'component',
    image: 'assets/products/CPU-AMD7800X3D.webp',
    price: 10490000,
    oldPrice: 11500000,
    warranty: 36,
    specs: [
      { label: 'Số nhân / luồng', val: '8 Nhân / 16 Luồng' },
      { label: 'Bộ nhớ đệm', val: '96MB L3 3D V-Cache' },
      { label: 'Socket / TDP', val: 'Socket AM5 · TDP 120W' },
      { label: 'RAM hỗ trợ', val: 'DDR5 Dual Channel' }
    ]
  },
  {
    sku: 'CPU-INT14700K',
    name: 'Intel Core i7-14700K (20C/28T, 5.6GHz)',
    category: 'CPU',
    brand: 'Intel',
    section: 'component',
    image: 'assets/products/CPU-INT14700K.jpg',
    price: 10890000,
    oldPrice: 11890000,
    warranty: 36,
    specs: [
      { label: 'Số nhân / luồng', val: '20 Nhân (8P+12E) / 28 Luồng' },
      { label: 'Xung nhịp tối đa', val: 'Turbo Boost 5.6GHz' },
      { label: 'Socket', val: 'LGA 1700' },
      { label: 'Đồ họa tích hợp', val: 'Intel UHD Graphics 770' }
    ]
  },
  {
    sku: 'MB-B650TOMA',
    name: 'MSI MAG B650 TOMAHAWK WIFI DDR5',
    category: 'Mainboard',
    brand: 'MSI',
    section: 'component',
    image: 'assets/products/MB-B650TOMA.webp',
    price: 5490000,
    oldPrice: 5990000,
    warranty: 36,
    specs: [
      { label: 'Form / Socket', val: 'ATX · Socket AM5' },
      { label: 'Khe RAM', val: '4 khe DDR5 (tối đa 192GB)' },
      { label: 'Kết nối', val: 'Wi-Fi 6E + LAN 2.5Gbps' },
      { label: 'Lưu trữ', val: '3 khe M.2 PCIe 4.0' }
    ]
  },
  {
    sku: 'RAM-COR32D5',
    name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz',
    category: 'RAM',
    brand: 'Corsair',
    section: 'component',
    flashSale: true,
    flashRemaining: 6,
    image: 'assets/products/RAM-COR32D5.webp',
    price: 3290000,
    oldPrice: 3690000,
    warranty: 36,
    specs: [
      { label: 'Dung lượng', val: '32GB (2x16GB) DDR5' },
      { label: 'Bus / Độ trễ', val: '6000MHz · CL30' },
      { label: 'Profile', val: 'Hỗ trợ Intel XMP 3.0 & AMD EXPO' },
      { label: 'LED / Tản nhiệt', val: 'Nhôm cao cấp + LED iCUE' }
    ]
  },
  {
    sku: 'SSD-SAM990P1T',
    name: 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2',
    category: 'SSD',
    brand: 'Samsung',
    section: 'component',
    flashSale: true,
    flashRemaining: 4,
    image: 'assets/products/SSD-SAM990P1T.webp',
    price: 2890000,
    oldPrice: 3390000,
    warranty: 60,
    specs: [
      { label: 'Chuẩn giao tiếp', val: 'M.2 2280 PCIe 4.0 x4' },
      { label: 'Tốc độ đọc / ghi', val: 'Đọc 7450 MB/s · Ghi 6900 MB/s' },
      { label: 'Độ bền', val: '600 TBW · NAND V-NAND' }
    ]
  },
  {
    sku: 'MON-LG27GP850',
    name: 'LG UltraGear 27GP850-B 27" 2K Nano IPS 180Hz',
    category: 'Màn hình',
    brand: 'LG',
    section: 'component',
    image: 'assets/products/MON-LG27GP850.jpg',
    price: 7990000,
    oldPrice: 9290000,
    warranty: 24,
    specs: [
      { label: 'Kích thước / Độ phân giải', val: '27 inch QHD (2560x1440)' },
      { label: 'Tấm nền / Phản hồi', val: 'Nano IPS 1ms GtG' },
      { label: 'Tần số quét', val: '165Hz (OC 180Hz)' },
      { label: 'Màu sắc', val: 'DCI-P3 98% · G-Sync Compatible' }
    ]
  },
  {
    sku: 'PSU-RM850E',
    name: 'Corsair RM850e 850W 80 Plus Gold ATX 3.0',
    category: 'Nguồn PSU',
    brand: 'Corsair',
    section: 'component',
    image: 'assets/products/PSU-RM850E.webp',
    price: 3190000,
    oldPrice: 3590000,
    warranty: 84,
    specs: [
      { label: 'Công suất thực', val: '850W ATX 3.0' },
      { label: 'Hiệu suất / Dây', val: '80 Plus Gold · Full Modular' },
      { label: 'Chuẩn PCIe 5.0', val: 'Có sẵn cáp 12VHPWR 16-pin' },
      { label: 'Quạt', val: '120mm Zero RPM êm ái' }
    ]
  },
  // Extra Build-PC SKUs synchronized with ERP SanPham & TonKhoChiNhanh
  { sku: 'CPU-IN-14400F', name: 'Intel Core i5-14400F (10 Nhân 16 Luồng, 4.7GHz)', category: 'CPU', brand: 'Intel', section: 'component', image: 'assets/products/CPU-INT14700K.jpg', price: 4890000, oldPrice: 5490000, warranty: 36, specs: [{ label: 'Socket', val: 'LGA 1700 · TDP 65W' }] },
  { sku: 'MB-MSI-B760MA', name: 'MSI PRO B760M-A WIFI DDR5', category: 'Mainboard', brand: 'MSI', section: 'component', image: 'assets/products/MB-B650TOMA.webp', price: 3790000, oldPrice: 4190000, warranty: 36, specs: [{ label: 'Socket', val: 'LGA 1700 · DDR5' }] },
  { sku: 'MB-GB-Z790AE', name: 'GIGABYTE Z790 AORUS ELITE AX DDR5', category: 'Mainboard', brand: 'GIGABYTE', section: 'component', image: 'assets/products/MB-B650TOMA.webp', price: 6990000, oldPrice: 7690000, warranty: 36, specs: [{ label: 'Socket', val: 'LGA 1700 · ATX' }] },
  { sku: 'VGA-AS-4060', name: 'ASUS Dual GeForce RTX 4060 OC 8GB GDDR6', category: 'VGA', brand: 'ASUS', section: 'component', image: 'assets/products/GPU-NV4070S.webp', price: 7890000, oldPrice: 8590000, warranty: 36, specs: [{ label: 'VRAM', val: '8GB GDDR6' }] },
  { sku: 'VGA-MSI-5080', name: 'MSI GeForce RTX 5080 Gaming Trio 16GB GDDR7', category: 'VGA', brand: 'MSI', section: 'component', image: 'assets/products/GPU-NV4070S.webp', price: 32990000, oldPrice: 35490000, warranty: 36, specs: [{ label: 'VRAM', val: '16GB GDDR7' }] },
  { sku: 'RAM-KF-16D5', name: 'Kingston FURY Beast 16GB (2x8GB) DDR5 5600MHz', category: 'RAM', brand: 'Kingston', section: 'component', image: 'assets/products/RAM-COR32D5.webp', price: 1690000, oldPrice: 1990000, warranty: 36, specs: [{ label: 'Dung lượng', val: '16GB DDR5' }] },
  { sku: 'RAM-KF-64D5', name: 'Kingston FURY Beast RGB 64GB (2x32GB) DDR5 6000MHz', category: 'RAM', brand: 'Kingston', section: 'component', image: 'assets/products/RAM-COR32D5.webp', price: 7490000, oldPrice: 8190000, warranty: 36, specs: [{ label: 'Dung lượng', val: '64GB DDR5 RGB' }] },
  { sku: 'SSD-SS-500G', name: 'SSD Samsung 980 500GB M.2 NVMe PCIe Gen3', category: 'SSD', brand: 'Samsung', section: 'component', image: 'assets/products/SSD-SAM990P1T.webp', price: 1290000, oldPrice: 1590000, warranty: 60, specs: [{ label: 'Dung lượng', val: '500GB NVMe' }] },
  { sku: 'SSD-SS-2TB', name: 'SSD Samsung 990 PRO 2TB M.2 NVMe PCIe Gen4', category: 'SSD', brand: 'Samsung', section: 'component', image: 'assets/products/SSD-SAM990P1T.webp', price: 4890000, oldPrice: 5490000, warranty: 60, specs: [{ label: 'Dung lượng', val: '2TB PCIe 4.0' }] },
  { sku: 'PSU-CM-650W', name: 'Nguồn Cooler Master MWE 650 Bronze V2 650W', category: 'Nguồn PSU', brand: 'Cooler Master', section: 'component', image: 'assets/products/PSU-RM850E.webp', price: 1490000, oldPrice: 1750000, warranty: 60, specs: [{ label: 'Công suất', val: '650W 80+ Bronze' }] },
  { sku: 'PSU-AS-1000W', name: 'Nguồn ASUS ROG Strix 1000W Gold Aura Edition', category: 'Nguồn PSU', brand: 'ASUS', section: 'component', image: 'assets/products/PSU-RM850E.webp', price: 5490000, oldPrice: 5990000, warranty: 120, specs: [{ label: 'Công suất', val: '1000W 80+ Gold' }] },
  { sku: 'CASE-XM-AQM', name: 'Vỏ Case Xigmatek Aqua M Black (Kính cường lực)', category: 'Vỏ Case', brand: 'Xigmatek', section: 'component', image: 'assets/products/PC-BLACK.jpg', price: 1190000, oldPrice: 1390000, warranty: 12, specs: [{ label: 'Form', val: 'M-ATX Panoramic' }] },
  { sku: 'CASE-NZ-H6W', name: 'Vỏ Case NZXT H6 Flow White Panoramic', category: 'Vỏ Case', brand: 'NZXT', section: 'component', image: 'assets/products/PC-WHITE.jpg', price: 2890000, oldPrice: 3190000, warranty: 24, specs: [{ label: 'Form', val: 'ATX Dual-Chamber' }] },
  { sku: 'COOL-TR-PA120', name: 'Tản nhiệt khí Thermalright Peerless Assassin 120 SE', category: 'Tản nhiệt', brand: 'Thermalright', section: 'component', image: 'assets/products/PC-BLACK.jpg', price: 890000, oldPrice: 1090000, warranty: 24, specs: [{ label: 'Loại', val: 'Dual Tower Air Cooler' }] },
  { sku: 'COOL-DC-LS720', name: 'Tản nhiệt nước AIO DeepCool LS720 360mm ARGB', category: 'Tản nhiệt', brand: 'DeepCool', section: 'component', image: 'assets/products/PC-WHITE.jpg', price: 2990000, oldPrice: 3390000, warranty: 60, specs: [{ label: 'Loại', val: 'AIO 360mm ARGB' }] }
];

const DEFAULT_INVENTORY = {
  'TTY-PC-7800X3D': { HCM01: 9,  HN01: 6 },
  'TTY-PC-14400F':  { HCM01: 12, HN01: 10 },
  'TTY-PC-W14400F': { HCM01: 7,  HN01: 6 },
  'TTY-PC-14700K':  { HCM01: 4,  HN01: 5 },
  'TTY-PC-9800X3D': { HCM01: 3,  HN01: 2 },
  'LAP-ROG16G':     { HCM01: 4,  HN01: 3 },
  'LAP-AC-ANV15':   { HCM01: 18, HN01: 12 },
  'LAP-LN-LOQ15':   { HCM01: 11, HN01: 9 },
  'LAP-AS-TUFA15':  { HCM01: 9,  HN01: 8 },
  'LAP-MS-KATANA15':{ HCM01: 6,  HN01: 7 },
  'GPU-NV4070S':    { HCM01: 12, HN01: 9 },
  'CPU-AMD7800X3D': { HCM01: 15, HN01: 11 },
  'CPU-INT14700K':  { HCM01: 9,  HN01: 7 },
  'MB-B650TOMA':    { HCM01: 8,  HN01: 4 },
  'RAM-COR32D5':    { HCM01: 22, HN01: 18 },
  'SSD-SAM990P1T':  { HCM01: 26, HN01: 14 },
  'MON-LG27GP850':  { HCM01: 7,  HN01: 6 },
  'PSU-RM850E':     { HCM01: 14, HN01: 10 },
  'CPU-IN-14400F':  { HCM01: 14, HN01: 11 },
  'MB-MSI-B760MA':  { HCM01: 10, HN01: 8 },
  'MB-GB-Z790AE':   { HCM01: 6,  HN01: 5 },
  'VGA-AS-4060':    { HCM01: 16, HN01: 12 },
  'VGA-MSI-5080':   { HCM01: 4,  HN01: 3 },
  'RAM-KF-16D5':    { HCM01: 24, HN01: 19 },
  'RAM-KF-64D5':    { HCM01: 8,  HN01: 6 },
  'SSD-SS-500G':    { HCM01: 28, HN01: 20 },
  'SSD-SS-2TB':     { HCM01: 9,  HN01: 7 },
  'PSU-CM-650W':    { HCM01: 20, HN01: 15 },
  'PSU-AS-1000W':   { HCM01: 6,  HN01: 5 },
  'CASE-XM-AQM':    { HCM01: 18, HN01: 14 },
  'CASE-NZ-H6W':    { HCM01: 9,  HN01: 7 },
  'COOL-TR-PA120':  { HCM01: 21, HN01: 16 },
  'COOL-DC-LS720':  { HCM01: 10, HN01: 8 }
};

const DEFAULT_CUSTOMERS = [
  { id: 'KH-001', name: 'Lê Minh Quân', phone: '0908 412 889', email: 'quan.le@gmail.com', address: '42 Pasteur, Q.1, TP.HCM', tier: 'Vàng' },
  { id: 'KH-002', name: 'Phạm Đức Mạnh', phone: '0912 773 204', email: 'manh.pham@outlook.com', address: '18 Trần Thái Tông, Cầu Giấy, Hà Nội', tier: 'Bạc' },
  { id: 'KH-004', name: 'Hoàng Thảo Vy', phone: '0987 601 334', email: 'thaovy.hoang@gmail.com', address: '65 Bạch Mai, Hai Bà Trưng, Hà Nội', tier: 'Thành viên' }
];

const DEFAULT_CART = [
  { sku: 'TTY-PC-7800X3D', name: 'PC TechToYou Ryzen 7 7800X3D / RTX 5070 12GB GDDR7', price: 48680000, image: 'assets/products/PC-WHITE.jpg', qty: 1 },
  { sku: 'RAM-COR32D5', name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz', price: 3290000, image: 'assets/products/RAM-COR32D5.webp', qty: 1 }
];

// Build PC 8-Slot Catalog & Compatibility Rules
const BUILD_SLOTS = [
  { key: 'cpu', label: '1. Vi xử lý (CPU)', icon: 'memory' },
  { key: 'main', label: '2. Bo mạch chủ (Mainboard)', icon: 'developer_board' },
  { key: 'vga', label: '3. Card màn hình (VGA)', icon: 'videogame_asset' },
  { key: 'ram', label: '4. Bộ nhớ (RAM)', icon: 'sd_card' },
  { key: 'ssd', label: '5. Ổ cứng (SSD)', icon: 'hard_drive' },
  { key: 'psu', label: '6. Nguồn máy tính (PSU)', icon: 'bolt' },
  { key: 'case', label: '7. Vỏ máy tính (Case)', icon: 'dns' },
  { key: 'cooler', label: '8. Tản nhiệt CPU', icon: 'mode_fan' }
];

const BUILD_CATALOG = {
  cpu: [
    { id: 'cpu1', sku: 'CPU-IN-14400F', name: 'Intel Core i5-14400F (10 Nhân 16 Luồng, 4.7GHz)', price: 4890000, watts: 65, socket: 'LGA1700', img: 'assets/products/CPU-INT14700K.jpg' },
    { id: 'cpu2', sku: 'CPU-AMD7800X3D', name: 'AMD Ryzen 7 7800X3D (8 Nhân 16 Luồng, 5.0GHz)', price: 10490000, watts: 120, socket: 'AM5', img: 'assets/products/CPU-AMD7800X3D.webp' },
    { id: 'cpu3', sku: 'CPU-INT14700K', name: 'Intel Core i7-14700K (20 Nhân 28 Luồng, 5.6GHz)', price: 10890000, watts: 125, socket: 'LGA1700', img: 'assets/products/CPU-INT14700K.jpg' }
  ],
  main: [
    { id: 'mb1', sku: 'MB-MSI-B760MA', name: 'MSI PRO B760M-A WIFI DDR5', price: 3790000, watts: 35, socket: 'LGA1700', img: 'assets/products/MB-B650TOMA.webp' },
    { id: 'mb2', sku: 'MB-B650TOMA', name: 'MSI MAG B650 TOMAHAWK WIFI DDR5', price: 5490000, watts: 40, socket: 'AM5', img: 'assets/products/MB-B650TOMA.webp' },
    { id: 'mb3', sku: 'MB-GB-Z790AE', name: 'GIGABYTE Z790 AORUS ELITE AX DDR5', price: 6990000, watts: 45, socket: 'LGA1700', img: 'assets/products/MB-B650TOMA.webp' }
  ],
  vga: [
    { id: 'vga1', sku: 'VGA-AS-4060', name: 'ASUS Dual GeForce RTX 4060 OC 8GB GDDR6', price: 7890000, watts: 115, img: 'assets/products/GPU-NV4070S.webp' },
    { id: 'vga2', sku: 'GPU-NV4070S', name: 'ASUS Dual GeForce RTX 4070 SUPER OC 12GB', price: 17990000, watts: 220, img: 'assets/products/GPU-NV4070S.webp' },
    { id: 'vga3', sku: 'VGA-MSI-5080', name: 'MSI GeForce RTX 5080 Gaming Trio 16GB GDDR7', price: 32990000, watts: 320, img: 'assets/products/GPU-NV4070S.webp' }
  ],
  ram: [
    { id: 'ram1', sku: 'RAM-KF-16D5', name: 'Kingston FURY Beast 16GB (2x8GB) DDR5 5600MHz', price: 1690000, watts: 10, img: 'assets/products/RAM-COR32D5.webp' },
    { id: 'ram2', sku: 'RAM-COR32D5', name: 'Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz', price: 3290000, watts: 15, img: 'assets/products/RAM-COR32D5.webp' },
    { id: 'ram3', sku: 'RAM-KF-64D5', name: 'Kingston FURY Beast RGB 64GB (2x32GB) DDR5 6000MHz', price: 7490000, watts: 20, img: 'assets/products/RAM-COR32D5.webp' }
  ],
  ssd: [
    { id: 'ssd1', sku: 'SSD-SS-500G', name: 'SSD Samsung 980 500GB M.2 NVMe PCIe Gen3', price: 1290000, watts: 5, img: 'assets/products/SSD-SAM990P1T.webp' },
    { id: 'ssd2', sku: 'SSD-SAM990P1T', name: 'Samsung 990 PRO 1TB PCIe 4.0 NVMe M.2', price: 2890000, watts: 8, img: 'assets/products/SSD-SAM990P1T.webp' },
    { id: 'ssd3', sku: 'SSD-SS-2TB', name: 'SSD Samsung 990 PRO 2TB M.2 NVMe PCIe Gen4', price: 4890000, watts: 10, img: 'assets/products/SSD-SAM990P1T.webp' }
  ],
  psu: [
    { id: 'psu1', sku: 'PSU-CM-650W', name: 'Nguồn Cooler Master MWE 650 Bronze V2 650W', price: 1490000, watts: 0, capacity: 650, img: 'assets/products/PSU-RM850E.webp' },
    { id: 'psu2', sku: 'PSU-RM850E', name: 'Corsair RM850e 850W 80 Plus Gold ATX 3.0', price: 3190000, watts: 0, capacity: 850, img: 'assets/products/PSU-RM850E.webp' },
    { id: 'psu3', sku: 'PSU-AS-1000W', name: 'Nguồn ASUS ROG Strix 1000W Gold Aura Edition', price: 5490000, watts: 0, capacity: 1000, img: 'assets/products/PSU-RM850E.webp' }
  ],
  case: [
    { id: 'case1', sku: 'CASE-XM-AQM', name: 'Vỏ Case Xigmatek Aqua M Black (Kính cường lực)', price: 1190000, watts: 10, img: 'assets/products/PC-BLACK.jpg' },
    { id: 'case2', sku: 'CASE-NZ-H6W', name: 'Vỏ Case NZXT H6 Flow White Panoramic', price: 2890000, watts: 15, img: 'assets/products/PC-WHITE.jpg' }
  ],
  cooler: [
    { id: 'cool1', sku: 'COOL-TR-PA120', name: 'Tản nhiệt khí Thermalright Peerless Assassin 120 SE', price: 890000, watts: 8, img: 'assets/products/PC-BLACK.jpg' },
    { id: 'cool2', sku: 'COOL-DC-LS720', name: 'Tản nhiệt nước AIO DeepCool LS720 360mm ARGB', price: 2990000, watts: 20, img: 'assets/products/PC-WHITE.jpg' }
  ]
};

const BUILD_PRESETS = {
  rtx5070: { cpu: 'cpu2', main: 'mb2', vga: 'vga2', ram: 'ram2', ssd: 'ssd2', psu: 'psu2', case: 'case2', cooler: 'cool2' },
  budget: { cpu: 'cpu1', main: 'mb1', vga: 'vga1', ram: 'ram1', ssd: 'ssd1', psu: 'psu1', case: 'case1', cooler: 'cool1' },
  workstation: { cpu: 'cpu3', main: 'mb3', vga: 'vga3', ram: 'ram3', ssd: 'ssd3', psu: 'psu3', case: 'case2', cooler: 'cool2' }
};

const STORAGE_KEY = 'techcore_web_bridge_v1';

function loadBridge() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        inventory: { ...structuredClone(DEFAULT_INVENTORY), ...(parsed.inventory || {}) },
        customers: Array.isArray(parsed.customers) ? parsed.customers : structuredClone(DEFAULT_CUSTOMERS),
        webOrders: Array.isArray(parsed.webOrders) ? parsed.webOrders : [],
        cart: Array.isArray(parsed.cart) ? parsed.cart : structuredClone(DEFAULT_CART),
        branch: parsed.branch || 'HCM01',
        promoCode: parsed.promoCode !== undefined ? parsed.promoCode : 'TECHTOYOU500',
        savedBuilds: Array.isArray(parsed.savedBuilds) ? parsed.savedBuilds : [],
        customProducts: Array.isArray(parsed.customProducts) ? parsed.customProducts : [],
        deletedSkus: Array.isArray(parsed.deletedSkus) ? parsed.deletedSkus : [],
        productMedia: parsed.productMedia && typeof parsed.productMedia === 'object' ? parsed.productMedia : {},
        productEdits: parsed.productEdits && typeof parsed.productEdits === 'object' ? parsed.productEdits : {},
        orderBuildPhotos: parsed.orderBuildPhotos && typeof parsed.orderBuildPhotos === 'object' ? parsed.orderBuildPhotos : {}
      };
    }
  } catch (_) {}
  return {
    inventory: structuredClone(DEFAULT_INVENTORY),
    customers: structuredClone(DEFAULT_CUSTOMERS),
    webOrders: [],
    cart: structuredClone(DEFAULT_CART),
    branch: 'HCM01',
    promoCode: 'TECHTOYOU500',
    savedBuilds: [],
    customProducts: [],
    deletedSkus: [],
    productMedia: {},
    productEdits: {},
    orderBuildPhotos: {}
  };
}

const _storeHydrateListeners = [];
let _storeSyncChain = Promise.resolve();
window.__techcoreBackendOnline = false;

function genStoreRequestId(prefix = 'web') {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function trackStorePendingOp(promise) {
  const prev = window.__techcorePendingSync || Promise.resolve();
  window.__techcorePendingSync = Promise.allSettled([prev, promise]);
  return promise;
}

async function callStoreBackendApi(url, options = {}) {
  if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
    return { offline: true };
  }
  try {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options
    });
    window.__techcoreBackendOnline = true;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return {
        ok: false,
        status: res.status,
        error: (Array.isArray(data.detail) ? 'Dữ liệu gửi lên không hợp lệ.' : data.detail) || data.message || `Lỗi máy chủ (HTTP ${res.status})`
      };
    }
    return { ok: true, data };
  } catch (_) {
    if (!window.__techcoreBackendOnline) {
      return { offline: true };
    }
    return { ok: false, status: 0, error: 'Không kết nối được tới máy chủ. Đơn hàng chưa được tạo!' };
  }
}

function onBridgeHydrated(fn) {
  if (typeof fn === 'function') _storeHydrateListeners.push(fn);
}

function syncStoreToBackend(snapshot) {
  if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
    return Promise.resolve();
  }
  const payload = {
    inventory: snapshot.inventory,
    customers: snapshot.customers,
    webOrders: snapshot.webOrders,
    customProducts: snapshot.customProducts,
    deletedSkus: snapshot.deletedSkus,
    productMedia: snapshot.productMedia,
    productEdits: snapshot.productEdits,
    orderBuildPhotos: snapshot.orderBuildPhotos
  };
  _storeSyncChain = _storeSyncChain.then(() =>
    fetch('/api/bridge/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).then(r => { if (r.ok) window.__techcoreBackendOnline = true; }).catch(() => {})
  );
  window.__techcorePendingSync = _storeSyncChain;
  return _storeSyncChain;
}

function saveBridge(data, options = {}) {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const existing = raw ? JSON.parse(raw) : {};
    const merged = { ...existing, ...data };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(merged));
    if (!options.skipRemote) {
      return syncStoreToBackend(merged);
    }
  } catch (_) {}
  return Promise.resolve();
}

function hydrateStoreFromBackend(forceRefresh = false) {
  if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
    return Promise.resolve(false);
  }
  const run = () => fetch('/api/bridge/state', { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(remote => {
      if (!remote || remote.clusterMode !== 'postgres_distributed') return false;
      window.__techcoreBackendOnline = true;
      let sessId = null;
      try { sessId = (JSON.parse(localStorage.getItem('techtoyou_session')) || {}).customerId || null; } catch (_) {}
      const merged = {
        ...bridge,
        inventory: remote.inventory && Object.keys(remote.inventory).length ? remote.inventory : bridge.inventory,
        customers: Array.isArray(remote.customers) && remote.customers.length
          ? [
              ...bridge.customers.filter(lc => !remote.customers.some(rc => rc.id === lc.id)),
              ...remote.customers.map(rc => {
                if (sessId && rc.id === sessId) {
                  const localMatch = bridge.customers.find(lc => lc.id === sessId);
                  if (localMatch) {
                    return { ...localMatch, ...rc, tier: rc.tier || localMatch.tier };
                  }
                }
                return rc;
              })
            ]
          : bridge.customers,
        webOrders: Array.isArray(remote.webOrders) ? remote.webOrders : bridge.webOrders,
        customProducts: Array.isArray(remote.customProducts) ? remote.customProducts : bridge.customProducts,
        deletedSkus: Array.isArray(remote.deletedSkus) ? remote.deletedSkus : bridge.deletedSkus,
        productMedia: remote.productMedia || bridge.productMedia,
        productEdits: remote.productEdits || bridge.productEdits,
        orderBuildPhotos: remote.orderBuildPhotos || bridge.orderBuildPhotos
      };
      bridge = merged;
      saveBridge(merged, { skipRemote: true });
      _storeHydrateListeners.forEach(fn => { try { fn(bridge); } catch (_) {} });
      return true;
    })
    .catch(() => false);

  if (forceRefresh) return run();
  if (!window.__techcoreHydratePromise) {
    window.__techcoreHydratePromise = run();
  }
  return window.__techcoreHydratePromise;
}

let bridge = loadBridge();
hydrateStoreFromBackend();

function getAllProducts() {
  const deletedSet = new Set(bridge.deletedSkus || []);
  const mediaMap = bridge.productMedia || {};
  const editsMap = bridge.productEdits || {};
  const applyOverrides = (p) => {
    const ed = editsMap[p.sku] || {};
    const m = mediaMap[p.sku] || {};
    return {
      ...p,
      ...ed,
      image: m.image || ed.image || p.image,
      gallery: (Array.isArray(m.gallery) && m.gallery.length) ? m.gallery : p.gallery
    };
  };
  const custom = (bridge.customProducts || []).filter(p => !deletedSet.has(p.sku)).map(p => applyOverrides({
    ...p,
    oldPrice: p.oldPrice || Math.round(p.price * 1.08),
    image: p.image || 'assets/products/PC-BLACK.jpg',
    specs: p.specs || [{ label: 'Hãng SX', val: p.brand || 'TechToYou' }]
  }));
  return [...custom, ...PRODUCTS.filter(p => !deletedSet.has(p.sku)).map(applyOverrides)];
}

function findProduct(sku) {
  return getAllProducts().find(p => p.sku === sku) || null;
}

function findBranch(id) {
  return BRANCHES.find(b => b.id === id) || BRANCHES[0];
}

function getStock(sku, branchId) {
  return (bridge.inventory[sku] && bridge.inventory[sku][branchId]) || 0;
}

function totalStock(sku) {
  return Object.values(bridge.inventory[sku] || {}).reduce((a, b) => a + b, 0);
}

function fmtVND(n) {
  return new Intl.NumberFormat('vi-VN').format(Math.max(0, Math.round(n || 0))) + '₫';
}

function showStoreToast(msg, type = 'success') {
  const el = document.getElementById('store-toast');
  const txt = document.getElementById('store-toast-msg');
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
  el._t = setTimeout(() => el.classList.add('hidden'), 2800);
}

function updateHeaderCartCount() {
  const count = bridge.cart.reduce((s, item) => s + (item.qty || 1), 0);
  const badge = document.getElementById('cart-count');
  if (badge) badge.textContent = String(count);
}

function openAuthModal(tab = 'login') {
  const authModal = document.getElementById('auth-modal');
  if (!authModal) return false;
  const tabLogin = document.getElementById('tab-login');
  const tabReg = document.getElementById('tab-register');
  const formLogin = document.getElementById('form-login');
  const formReg = document.getElementById('form-register');
  if (tab === 'register' && tabReg && tabLogin && formReg && formLogin) {
    tabReg.classList.add('active');
    tabLogin.classList.remove('active');
    formReg.classList.remove('hidden');
    formLogin.classList.add('hidden');
  } else if (tabLogin && tabReg && formLogin && formReg) {
    tabLogin.classList.add('active');
    tabReg.classList.remove('active');
    formLogin.classList.remove('hidden');
    formReg.classList.add('hidden');
  }
  authModal.classList.remove('hidden');
  const firstInput = authModal.querySelector('form:not(.hidden) input');
  if (firstInput) setTimeout(() => firstInput.focus(), 50);
  return true;
}

function requireCustomerLogin(message = 'Vui lòng đăng nhập để thêm sản phẩm vào giỏ hàng!') {
  if (getSessionCustomer()) return true;
  showStoreToast(message, 'error');
  openAuthModal('login');
  return false;
}

function addItemToCart(itemOrSku, qty = 1) {
  if (!requireCustomerLogin('Vui lòng đăng nhập để thêm sản phẩm vào giỏ hàng!')) {
    return false;
  }
  bridge = loadBridge();
  let entry;
  if (typeof itemOrSku === 'string') {
    const p = findProduct(itemOrSku);
    if (!p) return false;
    entry = { sku: p.sku, name: p.name, price: p.price, image: p.image, qty };
  } else {
    entry = { ...itemOrSku, qty: itemOrSku.qty || qty };
  }
  const hasInv = Boolean(bridge.inventory && bridge.inventory[entry.sku]);
  const maxAvail = hasInv ? totalStock(entry.sku) : 99;
  const existing = bridge.cart.find(c => c.sku === entry.sku);
  const currentInCart = existing ? (existing.qty || 1) : 0;
  if (hasInv && currentInCart + entry.qty > maxAvail) {
    showStoreToast(`"${entry.name || entry.sku}" chỉ còn tối đa ${maxAvail} sản phẩm trong kho toàn chuỗi!`, 'error');
    return false;
  }
  if (existing) existing.qty += entry.qty;
  else bridge.cart.push(entry);
  saveBridge(bridge);
  updateHeaderCartCount();
  showStoreToast(`Đã thêm "${entry.name || entry.sku}" vào giỏ hàng!`, 'success');
  return true;
}

function openStoreModal(title, html) {
  const root = document.getElementById('store-modal-root');
  if (!root) return;
  document.getElementById('store-modal-title').textContent = title;
  document.getElementById('store-modal-body').innerHTML = html;
  root.classList.remove('hidden');
}

function closeStoreModal() {
  const root = document.getElementById('store-modal-root');
  if (root) root.classList.add('hidden');
}

function openTrackOrdersModal() {
  bridge = loadBridge();
  openStoreModal('Tra cứu đơn hàng trực tuyến', `
    <div style="display:flex;gap:8px;">
      <input id="track-input" type="text" class="text-input" placeholder="Nhập mã đơn (DH-WEB-...) hoặc SĐT..." />
      <button id="track-search-btn" type="button" class="btn btn-primary">Tra cứu</button>
    </div>
    <div id="track-results" style="display:flex;flex-direction:column;gap:8px;max-height:360px;overflow-y:auto;"></div>
  `);
  const run = () => {
    const q = (document.getElementById('track-input').value || '').trim().toLowerCase().replace(/\s+/g, '');
    const list = bridge.webOrders.filter(o => !q || o.id.toLowerCase().includes(q) || (o.phone || '').replace(/\s+/g, '').includes(q));
    document.getElementById('track-results').innerHTML = list.length === 0
      ? `<div class="muted text-center" style="padding:20px;">Chưa có đơn hàng Website nào khớp từ khóa. Hãy đặt thử một đơn từ Giỏ hàng!</div>`
      : list.map(o => {
        const photos = (Array.isArray(o.buildPhotos) && o.buildPhotos.length)
          ? o.buildPhotos
          : ((bridge.orderBuildPhotos && bridge.orderBuildPhotos[o.id]) || []);
        const badgeCls = o.status === 'Hoàn thành' ? 'badge-success' : (o.status === 'Đã hủy' ? 'badge-error' : (o.status === 'Đang giao 2h' || o.status === 'Đang lắp ráp' ? 'badge-info' : 'badge-warning'));
        return `
        <div style="padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-low);display:flex;flex-direction:column;gap:6px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span class="mono fw-600" style="color:var(--tertiary);">${o.id}</span>
            <span class="badge ${badgeCls}">${o.status}</span>
          </div>
          <div class="muted">${o.customerName} (${o.phone}) · ${o.address}</div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <span style="font-size:12px;">${(o.items || []).map(i => `${i.name} x${i.qty}`).join(', ')}</span>
            <span class="fw-600 tabular" style="color:var(--primary);">${fmtVND(o.total)}</span>
          </div>
          ${photos.length ? `
            <div style="margin-top:4px;padding-top:6px;border-top:1px dashed var(--border);">
              <div class="muted" style="font-size:11.5px;margin-bottom:4px;">Ảnh lắp ráp thực tế từ kỹ thuật viên (${photos.length} ảnh):</div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;">
                ${photos.map((src, idx) => `<img src="${src}" alt="Ảnh build PC ${idx + 1}" style="width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid var(--border);background:#fff;" />`).join('')}
              </div>
            </div>
          ` : ''}
        </div>
      `;
      }).join('');
  };
  document.getElementById('track-search-btn').onclick = run;
  document.getElementById('track-input').oninput = run;
  run();
  hydrateStoreFromBackend(true).then(ok => {
    if (ok && document.getElementById('track-results')) run();
  });
}

/* ==========================================================================
   Customer account session (demo auth stored in localStorage)
   ========================================================================== */
const SESSION_KEY = 'techtoyou_session';
const ACCOUNTS_KEY = 'techtoyou_accounts';
const TIER_ORDER = ['Thành viên', 'Bạc', 'Vàng', 'Kim Cương'];
const TIER_MIN_SPEND = { 'Thành viên': 0, 'Bạc': 15000000, 'Vàng': 50000000, 'Kim Cương': 100000000 };

function calcTierBySpend(spend, currentTier) {
  const cur = currentTier || 'Thành viên';
  if (cur === 'VIP / Doanh nghiệp') return cur;
  let earned = 'Thành viên';
  if (spend >= 100000000) earned = 'Kim Cương';
  else if (spend >= 50000000) earned = 'Vàng';
  else if (spend >= 15000000) earned = 'Bạc';
  return TIER_ORDER.indexOf(earned) > TIER_ORDER.indexOf(cur) ? earned : cur;
}

function normPhone(v) { return String(v || '').replace(/\D+/g, ''); }
function pwHash(v) { try { return btoa(unescape(encodeURIComponent('tty$' + v))); } catch (_) { return String(v); } }
function loadAccounts() { try { return JSON.parse(localStorage.getItem(ACCOUNTS_KEY)) || {}; } catch (_) { return {}; } }
function saveAccounts(a) { localStorage.setItem(ACCOUNTS_KEY, JSON.stringify(a)); }

function getSessionCustomer() {
  try {
    const sess = JSON.parse(localStorage.getItem(SESSION_KEY));
    if (!sess || !sess.customerId) return null;
    const found = (bridge.customers || []).find(c => c.id === sess.customerId);
    const cust = found ? { ...found } : (sess.customer ? { ...sess.customer } : null);
    if (!cust) return null;
    const effTier = calcTierBySpend(customerSpend(customerOrders(cust)), cust.tier);
    if (effTier !== cust.tier) {
      cust.tier = effTier;
      if (found) found.tier = effTier;
      sess.customer = cust;
      localStorage.setItem(SESSION_KEY, JSON.stringify(sess));
    }
    return found || cust;
  } catch (_) { return null; }
}

function upsertCustomerInBridge(cust) {
  if (!cust || !cust.id) return;
  bridge = loadBridge();
  const idx = bridge.customers.findIndex(c => c.id === cust.id);
  if (idx >= 0) bridge.customers[idx] = { ...bridge.customers[idx], ...cust };
  else bridge.customers.unshift(cust);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(bridge));
  localStorage.setItem(SESSION_KEY, JSON.stringify({ customerId: cust.id, at: Date.now(), customer: { ...cust } }));
}

async function storeLogin(identifier, password) {
  try {
    const r = await fetch(`/api/customer/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ identifier, password })
    });
    if (r.ok) {
      const res = await r.json();
      if (!res.ok) return res;
      upsertCustomerInBridge(res.customer);
      return res;
    }
  } catch (_) {}

  try { await hydrateStoreFromBackend(); } catch (_) {}
  bridge = loadBridge();
  const raw = String(identifier || '').trim();
  const phone = normPhone(raw);
  const email = raw.toLowerCase();
  const cust = bridge.customers.find(c => (phone.length >= 8 && normPhone(c.phone) === phone) || (raw.includes('@') && String(c.email || '').toLowerCase() === email));
  if (!cust) return { ok: false, message: 'Không tìm thấy tài khoản. Vui lòng kiểm tra lại hoặc đăng ký mới.' };
  const acc = loadAccounts()[cust.id];
  if (acc && acc.pw !== pwHash(password)) return { ok: false, message: 'Mật khẩu không đúng.' };
  localStorage.setItem(SESSION_KEY, JSON.stringify({ customerId: cust.id, at: Date.now(), customer: { ...cust } }));
  return { ok: true, customer: cust };
}

async function storeRegister(name, phoneRaw, password) {
  try {
    const r = await fetch(`/api/customer/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, phone: phoneRaw, password })
    });
    if (r.ok) {
      const res = await r.json();
      if (!res.ok) return res;
      upsertCustomerInBridge(res.customer);
      return res;
    }
  } catch (_) {}

  try { await hydrateStoreFromBackend(); } catch (_) {}
  bridge = loadBridge();
  name = String(name || '').trim();
  const phone = normPhone(phoneRaw);
  if (!name) return { ok: false, message: 'Vui lòng nhập họ và tên.' };
  if (phone.length < 9 || phone.length > 11) return { ok: false, message: 'Số điện thoại không hợp lệ.' };
  if (String(password || '').length < 6) return { ok: false, message: 'Mật khẩu tối thiểu 6 ký tự.' };
  const accounts = loadAccounts();
  let cust = bridge.customers.find(c => normPhone(c.phone) === phone);
  if (cust && accounts[cust.id]) return { ok: false, message: 'Số điện thoại này đã có tài khoản. Vui lòng đăng nhập.' };
  if (!cust) {
    cust = { id: 'KH-' + String(Date.now()).slice(-6), name, phone: phoneRaw.trim(), email: '', province: '', address: '', tier: 'Thành viên' };
    bridge.customers.unshift(cust);
    saveBridge(bridge);
  }
  accounts[cust.id] = { pw: pwHash(password) };
  saveAccounts(accounts);
  localStorage.setItem(SESSION_KEY, JSON.stringify({ customerId: cust.id, at: Date.now(), customer: { ...cust } }));
  return { ok: true, customer: cust };
}

async function storeFetchProfile(customerId) {
  try {
    const r = await fetch(`/api/customer/${encodeURIComponent(customerId)}/profile`);
    if (!r.ok) return null;
    const data = await r.json();
    const activeSess = getSessionCustomer();
    if (data && data.ok && data.customer && activeSess && activeSess.id === customerId) {
      upsertCustomerInBridge(data.customer);
    }
    return data;
  } catch (_) { return null; }
}

async function storeUpdateProfile(customerId, payload) {
  try {
    const r = await fetch(`/api/customer/${encodeURIComponent(customerId)}/profile`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (r.ok) {
      const res = await r.json();
      if (!res.ok) return res;
      upsertCustomerInBridge(res.customer);
      return res;
    }
  } catch (_) {}

  bridge = loadBridge();
  const phone = String(payload.phone || '').trim();
  const dup = bridge.customers.find(c => c.id !== customerId && normPhone(c.phone) === normPhone(phone));
  if (normPhone(phone).length < 9) return { ok: false, message: 'Số điện thoại không hợp lệ.' };
  if (dup) return { ok: false, message: 'Số điện thoại đã thuộc về khách hàng khác.' };
  const target = bridge.customers.find(c => c.id === customerId);
  if (!target) return { ok: false, message: 'Không tìm thấy khách hàng.' };
  Object.assign(target, {
    name: String(payload.name || '').trim(),
    phone,
    email: String(payload.email || '').trim(),
    province: String(payload.province || ''),
    address: String(payload.address || '').trim()
  });
  saveBridge(bridge);
  upsertCustomerInBridge(target);
  return { ok: true, customer: target };
}

function storeLogout() { localStorage.removeItem(SESSION_KEY); renderAuthState(); }

function renderAuthState() {
  const btn = document.getElementById('open-auth-btn');
  if (!btn) return;
  const cust = getSessionCustomer();
  const label = btn.querySelector('span:not(.material-symbols-outlined)');
  const icon = btn.querySelector('.material-symbols-outlined');
  if (cust) {
    if (label) label.textContent = `${cust.name} • Hạng ${cust.tier || 'Thành viên'}`;
    if (icon) icon.style.fontVariationSettings = "'FILL' 1";
    btn.title = 'Mở hồ sơ khách hàng';
    btn.classList.add('highlight');
    btn.dataset.loggedIn = '1';
  } else {
    if (label) label.textContent = 'Đăng nhập / Đăng ký';
    if (icon) icon.style.fontVariationSettings = '';
    btn.title = '';
    btn.classList.remove('highlight');
    delete btn.dataset.loggedIn;
  }
}

function customerOrders(cust) {
  if (!cust) return [];
  const ph = normPhone(cust.phone);
  return (bridge.webOrders || []).filter(o => o.customerId === cust.id || (ph && normPhone(o.phone) === ph));
}

function customerSpend(orders) {
  return orders.filter(o => o.status !== 'Đã hủy').reduce((s, o) => s + Number(o.total || 0), 0);
}


function initStoreShell(options = {}) {
  updateHeaderCartCount();
  if (typeof options.onHydrated === 'function') {
    onBridgeHydrated(() => {
      updateHeaderCartCount();
      options.onHydrated(bridge);
    });
  }

  // Branch selector sync
  const branchSel = document.getElementById('utility-branch');
  if (branchSel) {
    branchSel.value = bridge.branch;
    branchSel.onchange = (e) => {
      bridge.branch = e.target.value;
      saveBridge(bridge);
      if (typeof options.onBranchChange === 'function') options.onBranchChange(bridge.branch);
      showStoreToast(`Đã chuyển chi nhánh ưu tiên: ${findBranch(bridge.branch).code}`);
    };
  }

  // Theme toggle
  const savedTheme = localStorage.getItem('techtoyou_theme');
  if (savedTheme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
  const themeBtn = document.getElementById('theme-toggle-btn');
  if (themeBtn) {
    themeBtn.onclick = () => {
      const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
      const next = isDark ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      localStorage.setItem('techtoyou_theme', next);
    };
  }

  // Auth modal
  const authModal = document.getElementById('auth-modal');
  const openAuthBtn = document.getElementById('open-auth-btn');
  const closeAuthBtn = document.getElementById('close-auth-btn');
  if (openAuthBtn && authModal) openAuthBtn.onclick = () => {
    if (getSessionCustomer()) window.location.href = 'account.html';
    else openAuthModal('login');
  };
  if (closeAuthBtn && authModal) closeAuthBtn.onclick = () => authModal.classList.add('hidden');
  if (authModal) authModal.onclick = (e) => { if (e.target === authModal) authModal.classList.add('hidden'); };

  const tabLogin = document.getElementById('tab-login');
  const tabReg = document.getElementById('tab-register');
  const formLogin = document.getElementById('form-login');
  const formReg = document.getElementById('form-register');
  if (tabLogin && tabReg) {
    tabLogin.onclick = () => {
      tabLogin.classList.add('active');
      tabReg.classList.remove('active');
      formLogin.classList.remove('hidden');
      formReg.classList.add('hidden');
    };
    tabReg.onclick = () => {
      tabReg.classList.add('active');
      tabLogin.classList.remove('active');
      formReg.classList.remove('hidden');
      formLogin.classList.add('hidden');
    };
  }
  if (formLogin) {
    formLogin.onsubmit = async (e) => {
      e.preventDefault();
      const [idInput, pwInput] = formLogin.querySelectorAll('input');
      const res = await storeLogin(idInput.value, pwInput.value);
      if (!res.ok) { showStoreToast(res.message, 'error'); return; }
      formLogin.reset();
      if (authModal) authModal.classList.add('hidden');
      renderAuthState();
      window.dispatchEvent(new Event('tty-auth-change'));
      showStoreToast(`Xin chào ${res.customer.name}, đăng nhập thành công!`);
    };
  }
  if (formReg) {
    formReg.onsubmit = async (e) => {
      e.preventDefault();
      const [nameInput, phoneInput, pwInput] = formReg.querySelectorAll('input');
      const res = await storeRegister(nameInput.value, phoneInput.value, pwInput.value);
      if (!res.ok) { showStoreToast(res.message, 'error'); return; }
      formReg.reset();
      if (authModal) authModal.classList.add('hidden');
      renderAuthState();
      window.dispatchEvent(new Event('tty-auth-change'));
      showStoreToast(`Tạo tài khoản thành công! Xin chào ${res.customer.name}.`);
    };
  }
  renderAuthState();
  onBridgeHydrated(renderAuthState);
  window.addEventListener('storage', (e) => { if (e.key === SESSION_KEY) renderAuthState(); });

  // Generic modal close
  const modalRoot = document.getElementById('store-modal-root');
  const modalClose = document.getElementById('store-modal-close');
  if (modalClose) modalClose.onclick = closeStoreModal;
  if (modalRoot) modalRoot.onclick = (e) => { if (e.target === modalRoot) closeStoreModal(); };

  // Order tracking triggers
  document.querySelectorAll('.open-track-trigger').forEach(btn => {
    btn.onclick = (e) => { e.preventDefault(); openTrackOrdersModal(); };
  });

  async function storeCustomerSearch(q, scope = 'public', customerId = '') {
    if (typeof window === 'undefined' || !window.location || !window.location.protocol.startsWith('http')) {
      return { ok: false, results: [] };
    }
    try {
      const params = new URLSearchParams({ q: q || '', scope: scope || 'public' });
      if (customerId) params.set('customer_id', customerId);
      const res = await fetch('/api/customer/search?' + params.toString(), { cache: 'no-store' });
      if (!res.ok) return { ok: false, results: [] };
      return await res.json();
    } catch (_) {
      return { ok: false, results: [] };
    }
  }
  window.storeCustomerSearch = storeCustomerSearch;

  // Global live search droplist (shared across shop.html, product.html, build-pc.html, cart.html)
  const searchForm = document.getElementById('header-search-form');
  const searchInput = document.getElementById('header-search-input');
  const searchCat = document.getElementById('header-search-cat');
  const searchDropdown = document.getElementById('search-dropdown');
  const searchResultsList = document.getElementById('search-results-list');
  let _pubSearchSeq = 0;
  let _pubSearchTimer = null;

  function renderSearchItemRow(p, unstructuredSnippet = '') {
    const qty = totalStock(p.sku);
    return `
      <a href="product.html?sku=${encodeURIComponent(p.sku)}" class="search-result-item">
        <div style="display:flex;align-items:center;gap:12px;min-width:0;">
          <img src="${p.image}" alt="${p.name}" class="search-result-thumb" />
          <div style="min-width:0;">
            <div class="fw-600" style="font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${p.name}</div>
            <div class="mono muted">${p.sku} · ${p.category}${unstructuredSnippet ? ' · <span style="color:#0369A1;font-weight:700;">MongoDB $text</span>' : ''}</div>
            ${unstructuredSnippet ? `<div class="muted" style="font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;">${unstructuredSnippet}</div>` : ''}
          </div>
        </div>
        <div style="text-align:right;flex-shrink:0;">
          <div class="fw-600 tabular" style="font-size:14px;color:var(--primary);">${fmtVND(p.price)}</div>
          <span style="font-size:11px;font-weight:600;color:${qty > 0 ? 'var(--success)' : 'var(--warning)'};">${qty > 0 ? 'Còn hàng' : 'Đặt trước'}</span>
        </div>
      </a>
    `;
  }

  function renderSearchDropdown(queryText) {
    if (!searchResultsList) return;
    const rawKw = (queryText || '').trim();
    const kw = rawKw.toLowerCase();
    const cat = searchCat ? searchCat.value : 'ALL';
    const hits = getAllProducts().filter(p => {
      const matchCat = cat === 'ALL' || p.category === cat;
      const chipText = Array.isArray(p.chipSpecs) ? p.chipSpecs.join(' ').toLowerCase() : '';
      const matchQ = !kw || p.name.toLowerCase().includes(kw) || p.sku.toLowerCase().includes(kw) || p.category.toLowerCase().includes(kw) || p.brand.toLowerCase().includes(kw) || chipText.includes(kw);
      return matchCat && matchQ;
    }).slice(0, 6);

    searchResultsList.innerHTML = hits.length === 0
      ? `<div class="muted text-center" style="padding:18px;">${kw.length >= 2 ? 'Đang tìm thêm trong mô tả & hồ sơ kỹ thuật sản phẩm...' : `Không tìm thấy sản phẩm phù hợp với "${queryText}".`}</div>`
      : hits.map(p => renderSearchItemRow(p)).join('');

    if (_pubSearchTimer) clearTimeout(_pubSearchTimer);
    const reqSeq = ++_pubSearchSeq;
    if (kw.length >= 2) {
      _pubSearchTimer = setTimeout(async () => {
        const res = await storeCustomerSearch(rawKw, 'public');
        if (reqSeq !== _pubSearchSeq || !searchResultsList) return;
        const remoteItems = (res && Array.isArray(res.results)) ? res.results : [];
        const existingSkus = new Set(hits.map(h => h.sku));
        const extraRows = [];
        for (const r of remoteItems) {
          if (r.entityType !== 'product') continue;
          const st = r.structured || {};
          const sku = st.sku || r.entityId;
          const localP = findProduct(sku) || {
            sku,
            name: st.name || r.title || sku,
            category: st.category || 'Sản phẩm',
            price: st.price || 0,
            image: st.image || 'assets/products/PC-BLACK.jpg'
          };
          if (cat !== 'ALL' && localP.category !== cat) continue;
          const snippet = (r.unstructured && (r.unstructured.summary || r.unstructured.notes)) || '';
          if (existingSkus.has(sku)) continue;
          existingSkus.add(sku);
          extraRows.push(renderSearchItemRow(localP, snippet));
        }

        const baseHtml = hits.map(p => {
          const matchedRemote = remoteItems.find(r => (r.structured?.sku || r.entityId) === p.sku && r.unstructured);
          const snippet = matchedRemote ? (matchedRemote.unstructured.summary || '') : '';
          return renderSearchItemRow(p, snippet);
        }).join('');

        if (!baseHtml && !extraRows.length) {
          searchResultsList.innerHTML = `<div class="muted text-center" style="padding:18px;">Không tìm thấy sản phẩm phù hợp với "${queryText}".</div>`;
        } else {
          const divider = extraRows.length
            ? `<div class="muted" style="font-size:11px;font-weight:700;padding:6px 12px;background:var(--surface-low);border-top:1px solid var(--border);border-bottom:1px solid var(--border);">KHỚP MÔ TẢ &amp; HỒ SƠ KỸ THUẬT CÔNG KHAI (MONGODB $TEXT)</div>`
            : '';
          searchResultsList.innerHTML = baseHtml + divider + extraRows.join('');
        }
      }, 150);
    }
  }

  if (searchInput && searchDropdown) {
    searchInput.addEventListener('focus', () => {
      renderSearchDropdown(searchInput.value);
      searchDropdown.classList.remove('hidden');
    });
    searchInput.addEventListener('input', () => {
      renderSearchDropdown(searchInput.value);
      searchDropdown.classList.remove('hidden');
      if (typeof options.onSearchChange === 'function') options.onSearchChange(searchInput.value, searchCat ? searchCat.value : 'ALL');
    });
    if (searchCat) {
      searchCat.addEventListener('change', () => {
        renderSearchDropdown(searchInput.value);
        if (typeof options.onSearchChange === 'function') options.onSearchChange(searchInput.value, searchCat.value);
      });
    }
    document.querySelectorAll('.search-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const kw = chip.dataset.q || chip.textContent.trim();
        searchInput.value = kw;
        renderSearchDropdown(kw);
        searchDropdown.classList.remove('hidden');
        searchInput.focus();
        if (typeof options.onSearchChange === 'function') options.onSearchChange(kw, searchCat ? searchCat.value : 'ALL');
      });
    });
    document.addEventListener('click', (e) => {
      const wrap = searchDropdown.closest('.store-search-wrap');
      if (wrap && !wrap.contains(e.target)) searchDropdown.classList.add('hidden');
    });
  }

  if (searchForm && !options.handleSearchLocally) {
    searchForm.onsubmit = (e) => {
      e.preventDefault();
      const q = (searchInput?.value || '').trim();
      const cat = searchCat?.value || 'ALL';
      const params = new URLSearchParams();
      if (q) params.set('q', q);
      if (cat && cat !== 'ALL') params.set('cat', cat);
      window.location.href = 'shop.html' + (params.toString() ? '?' + params.toString() : '') + '#catalog';
    };
  }
}
