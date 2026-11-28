-- ============================================================================
-- ĐỒ ÁN CƠ SỞ DỮ LIỆU NÂNG CAO
-- ĐỀ TÀI: HỆ THỐNG CHUỖI CỬA HÀNG THIẾT BỊ VI TÍNH (5 CHI NHÁNH)
-- FILE: seed_data_and_queries.sql
-- MỤC ĐÍCH: DỮ LIỆU MẪU THỰC TẾ & BỘ TRUY VẤN DEMO (EXPLAIN ANALYZE)
-- ============================================================================

-- ============================================================================
-- 1. CHÈN DỮ LIỆU MẪU: 5 CHI NHÁNH
-- ============================================================================
INSERT INTO branches (branch_id, location_code, branch_name, address, phone) VALUES
(1, 'HN-HK', 'Chi nhánh Hoàn Kiếm - Hà Nội', '12 Tràng Thi, P. Hàng Trống, Q. Hoàn Kiếm, Hà Nội', '0243.888.1111'),
(2, 'DN-HC', 'Chi nhánh Hải Châu - Đà Nẵng', '45 Nguyễn Văn Linh, P. Nam Dương, Q. Hải Châu, Đà Nẵng', '0236.888.2222'),
(3, 'HCM-Q1', 'Chi nhánh Quận 1 - TP.HCM', '98 Nguyễn Thị Minh Khai, P. Bến Thành, Quận 1, TP.HCM', '0283.888.3333'),
(4, 'HCM-Q10', 'Chi nhánh Quận 10 - TP.HCM', '256 Lý Thường Kiệt, Phường 14, Quận 10, TP.HCM', '0283.888.4444'),
(5, 'CT-NK', 'Chi nhánh Ninh Kiều - Cần Thơ', '189 Đường 30 Tháng 4, P. Xuân Khánh, Q. Ninh Kiều, Cần Thơ', '0292.888.5555');

-- ============================================================================
-- 2. CHÈN DỮ LIỆU MẪU: DANH MỤC & THƯƠNG HIỆU
-- ============================================================================
INSERT INTO categories (category_code, category_name, description) VALUES
('LAPTOP', 'Máy tính xách tay', 'Laptop gaming, văn phòng, đồ họa cao cấp'),
('CPU', 'Bộ vi xử lý', 'Vi xử lý Intel Core thế hệ mới và AMD Ryzen'),
('GPU', 'Card màn hình', 'Card đồ họa rời NVIDIA GeForce RTX và AMD Radeon'),
('RAM', 'Bộ nhớ trong', 'Bộ nhớ RAM DDR4 và DDR5 chính hãng'),
('SSD', 'Ổ cứng thể rắn', 'SSD chuẩn M.2 NVMe PCIe 4.0 và 5.0'),
('MONITOR', 'Màn hình máy tính', 'Màn hình đồ họa IPS và gaming tần số quét cao');

INSERT INTO brands (brand_code, brand_name, country_origin) VALUES
('ASUS', 'ASUS ROG & TUF', 'Đài Loan'),
('INTEL', 'Intel Corporation', 'Hoa Kỳ'),
('AMD', 'Advanced Micro Devices', 'Hoa Kỳ'),
('NVIDIA', 'NVIDIA Corporation', 'Hoa Kỳ'),
('CORSAIR', 'Corsair Gaming', 'Hoa Kỳ'),
('KINGSTON', 'Kingston Technology', 'Hoa Kỳ'),
('DELL', 'Dell Technologies', 'Hoa Kỳ'),
('LG', 'LG Electronics', 'Hàn Quốc'),
('SAMSUNG', 'Samsung Electronics', 'Hàn Quốc');

-- ============================================================================
-- 3. CHÈN DỮ LIỆU MẪU: SẢN PHẨM VỚI THÔNG SỐ KỸ THUẬT JSONB PHONG PHÚ
-- ============================================================================
INSERT INTO products (sku, product_name, category_id, brand_id, base_price, warranty_months, specifications) VALUES
-- Sản phẩm 1: Laptop ASUS Gaming
(
    'LAP-ASUS-G16',
    'Laptop ASUS ROG Strix G16 G614JVR',
    (SELECT category_id FROM categories WHERE category_code = 'LAPTOP'),
    (SELECT brand_id FROM brands WHERE brand_code = 'ASUS'),
    38990000.00,
    24,
    '{
        "product_type": "laptop",
        "color": "Eclipse Gray",
        "weight_kg": 2.50,
        "cpu": {
            "brand": "Intel",
            "model": "Core i7-13650HX",
            "cores": 14,
            "threads": 20,
            "base_clock_ghz": 2.6,
            "boost_clock_ghz": 4.9
        },
        "ram": {
            "capacity_gb": 16,
            "type": "DDR5",
            "bus_mhz": 4800,
            "slots_total": 2,
            "slots_available": 1
        },
        "storage": {
            "type": "NVMe SSD",
            "capacity_gb": 512,
            "interface": "PCIe 4.0"
        },
        "gpu": {
            "brand": "NVIDIA",
            "model": "GeForce RTX 4060",
            "vram_gb": 8,
            "tdp_watt": 140
        },
        "display": {
            "size_inches": 16.0,
            "resolution": "1920x1200",
            "panel": "IPS",
            "refresh_rate_hz": 165,
            "color_gamut": "100% sRGB"
        }
    }'::jsonb
),
-- Sản phẩm 2: Laptop Dell XPS Doanh nhân
(
    'LAP-DELL-XPS13',
    'Laptop Dell XPS 13 9340 (2024)',
    (SELECT category_id FROM categories WHERE category_code = 'LAPTOP'),
    (SELECT brand_id FROM brands WHERE brand_code = 'DELL'),
    45500000.00,
    24,
    '{
        "product_type": "laptop",
        "color": "Platinum Silver",
        "weight_kg": 1.19,
        "cpu": {
            "brand": "Intel",
            "model": "Core Ultra 7 155H",
            "cores": 16,
            "threads": 22,
            "base_clock_ghz": 1.4,
            "boost_clock_ghz": 4.8
        },
        "ram": {
            "capacity_gb": 32,
            "type": "LPDDR5X",
            "bus_mhz": 7467,
            "is_soldered": true
        },
        "storage": {
            "type": "NVMe SSD",
            "capacity_gb": 1024,
            "interface": "PCIe 4.0"
        },
        "gpu": {
            "brand": "Intel",
            "model": "Intel Arc Graphics",
            "type": "Integrated"
        },
        "display": {
            "size_inches": 13.4,
            "resolution": "2880x1800",
            "panel": "OLED",
            "refresh_rate_hz": 60,
            "color_gamut": "100% DCI-P3"
        }
    }'::jsonb
),
-- Sản phẩm 3: CPU Intel i7
(
    'CPU-INTEL-14700K',
    'Bộ vi xử lý Intel Core i7-14700K',
    (SELECT category_id FROM categories WHERE category_code = 'CPU'),
    (SELECT brand_id FROM brands WHERE brand_code = 'INTEL'),
    10890000.00,
    36,
    '{
        "product_type": "cpu",
        "brand": "Intel",
        "series": "Core i7",
        "generation": "14th Gen",
        "socket": "LGA1700",
        "cores": {
            "p_cores": 8,
            "e_cores": 12,
            "total_threads": 28
        },
        "base_clock_ghz": 3.4,
        "boost_clock_ghz": 5.6,
        "cache_l3_mb": 33,
        "tdp_watt": 125,
        "integrated_graphics": "Intel UHD 770",
        "pcie_version": "5.0"
    }'::jsonb
),
-- Sản phẩm 4: CPU AMD Ryzen 7
(
    'CPU-AMD-7800X3D',
    'Bộ vi xử lý AMD Ryzen 7 7800X3D (3D V-Cache)',
    (SELECT category_id FROM categories WHERE category_code = 'CPU'),
    (SELECT brand_id FROM brands WHERE brand_code = 'AMD'),
    11500000.00,
    36,
    '{
        "product_type": "cpu",
        "brand": "AMD",
        "series": "Ryzen 7",
        "generation": "Zen 4",
        "socket": "AM5",
        "cores": {
            "total_cores": 8,
            "total_threads": 16
        },
        "base_clock_ghz": 4.2,
        "boost_clock_ghz": 5.0,
        "cache_l3_mb": 96,
        "tdp_watt": 120,
        "integrated_graphics": "AMD Radeon Graphics",
        "pcie_version": "5.0"
    }'::jsonb
),
-- Sản phẩm 5: Card đồ họa NVIDIA RTX 4070 Super
(
    'VGA-ASUS-4070S',
    'Card màn hình ASUS Dual GeForce RTX 4070 SUPER EVO OC 12GB',
    (SELECT category_id FROM categories WHERE category_code = 'GPU'),
    (SELECT brand_id FROM brands WHERE brand_code = 'ASUS'),
    18490000.00,
    36,
    '{
        "product_type": "gpu",
        "chipset": "NVIDIA GeForce RTX 4070 Super",
        "cuda_cores": 7168,
        "boost_clock_mhz": 2550,
        "vram": {
            "capacity_gb": 12,
            "type": "GDDR6X",
            "bus_width_bit": 192
        },
        "power": {
            "recommended_psu_watt": 750,
            "connectors": ["1x 16-pin 12VHPWR"]
        },
        "outputs": ["1x HDMI 2.1a", "3x DisplayPort 1.4a"],
        "slot_width": 2.5
    }'::jsonb
),
-- Sản phẩm 6: RAM Corsair Vengeance 32GB DDR5
(
    'RAM-COR-32G-DDR5',
    'Bộ nhớ RAM Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz',
    (SELECT category_id FROM categories WHERE category_code = 'RAM'),
    (SELECT brand_id FROM brands WHERE brand_code = 'CORSAIR'),
    3250000.00,
    36,
    '{
        "product_type": "ram",
        "memory_type": "DDR5",
        "capacity_gb": 32,
        "kit_config": "2x16GB",
        "bus_speed_mhz": 6000,
        "timing_cl": 30,
        "voltage_v": 1.4,
        "rgb": true,
        "profile": ["Intel XMP 3.0", "AMD EXPO"]
    }'::jsonb
),
-- Sản phẩm 7: Màn hình LG Gaming
(
    'MON-LG-27GP850',
    'Màn hình LG UltraGear 27GP850-B 27 inch 2K Nano IPS 165Hz',
    (SELECT category_id FROM categories WHERE category_code = 'MONITOR'),
    (SELECT brand_id FROM brands WHERE brand_code = 'LG'),
    7990000.00,
    24,
    '{
        "product_type": "monitor",
        "screen_size_inches": 27.0,
        "resolution": "2560x1440",
        "panel_type": "Nano IPS",
        "refresh_rate_hz": 165,
        "response_time_ms": 1.0,
        "hdr": "HDR400",
        "sync_tech": ["NVIDIA G-Sync Compatible", "AMD FreeSync Premium"]
    }'::jsonb
);

-- ============================================================================
-- 4. CHÈN DỮ LIỆU MẪU: NHÂN VIÊN & KHÁCH HÀNG
-- ============================================================================
INSERT INTO employees (branch_id, employee_code, full_name, role_name, phone, email) VALUES
(1, 'EMP-HN-01', 'Nguyễn Hoàng Long', 'MANAGER', '0901111222', 'long.nh@chain.vn'),
(1, 'EMP-HN-02', 'Lê Thị Thu', 'SALES', '0901111333', 'thu.lt@chain.vn'),
(2, 'EMP-DN-01', 'Phạm Quốc Bảo', 'MANAGER', '0902222111', 'bao.pq@chain.vn'),
(3, 'EMP-SG1-01', 'Trần Văn Hưng', 'SALES', '0903333111', 'hung.tv@chain.vn'),
(4, 'EMP-SG10-01', 'Đặng Thùy Dung', 'SALES', '0904444111', 'dung.dt@chain.vn'),
(4, 'EMP-SG10-02', 'Vũ Minh Tuấn', 'TECHNICIAN', '0904444222', 'tuan.vm@chain.vn'),
(5, 'EMP-CT-01', 'Võ Hoàng Quân', 'MANAGER', '0905555111', 'quan.vh@chain.vn');

INSERT INTO customers (customer_code, full_name, phone, email, address) VALUES
('CUST-001', 'Đỗ Minh Trí', '0918123456', 'tri.dm@gmail.com', '123 Hai Bà Trưng, Hoàn Kiếm, Hà Nội'),
('CUST-002', 'Nguyễn Thị Cẩm Tú', '0987654321', 'camtu@yahoo.com', '45 Lê Duẩn, Hải Châu, Đà Nẵng'),
('CUST-003', 'Công ty Cổ phần Công Nghệ X', '0909999888', 'contact@xtech.com.vn', 'Tầng 12 Bitexco, Quận 1, TP.HCM');

-- ============================================================================
-- 5. CHÈN TỒN KHO TẠI 5 CHI NHÁNH (branch_inventory)
-- ============================================================================
INSERT INTO branch_inventory (branch_id, product_id, quantity_on_hand, min_threshold) VALUES
-- Chi nhánh 1 (Hà Nội)
(1, 1, 15, 3), -- Laptop ASUS
(1, 3, 20, 5), -- CPU Intel i7
(1, 5, 10, 2), -- VGA 4070S
(1, 6, 30, 5), -- RAM Corsair 32G
-- Chi nhánh 2 (Đà Nẵng)
(2, 1, 5, 2),
(2, 4, 8, 3),  -- CPU Ryzen 7
(2, 7, 12, 3), -- Monitor LG
-- Chi nhánh 3 (TP.HCM Q1)
(3, 1, 25, 5),
(3, 2, 10, 2), -- Laptop Dell XPS
(3, 5, 18, 4),
(3, 6, 40, 8),
-- Chi nhánh 4 (TP.HCM Q10)
(4, 1, 12, 3),
(4, 3, 15, 3),
(4, 4, 14, 3),
(4, 5, 8, 2),
(4, 7, 2, 5),  -- Monitor LG (Dưới ngưỡng cảnh báo: 2 <= 5)
-- Chi nhánh 5 (Cần Thơ)
(5, 1, 4, 2),
(5, 6, 15, 3),
(5, 7, 6, 2);

-- ============================================================================
-- 6. CHÈN DỮ LIỆU ĐƠN HÀNG (ORDERS & ORDER_ITEMS) VÀO CÁC PHÂN VÙNG
-- ============================================================================

-- Đơn hàng tại Chi nhánh 1 (Hà Nội)
INSERT INTO orders (branch_id, customer_id, employee_id, order_date, total_amount, order_status, order_metadata)
VALUES (
    1, 1, 2, '2026-11-10 10:15:00+07', 38990000.00, 'COMPLETED',
    '{
        "payment": {"method": "BANK_TRANSFER", "reference": "VCB-883921", "status": "SUCCESS"},
        "shipping": {"type": "PICKUP_IN_STORE"}
    }'::jsonb
);

INSERT INTO order_items (order_id, branch_id, product_id, quantity, unit_price, discount_amount, item_snapshot)
VALUES (
    1, 1, 1, 1, 38990000.00, 0,
    '{
        "sku": "LAP-ASUS-G16",
        "name": "Laptop ASUS ROG Strix G16 G614JVR",
        "specs_brief": "i7-13650HX / 16GB / 512GB / RTX 4060 8GB / 165Hz"
    }'::jsonb
);

-- Bảo hành cho đơn hàng 1 tại Chi nhánh 1
INSERT INTO warranties (serial_number, order_item_id, branch_id, start_date, end_date, warranty_status, service_log)
VALUES (
    'SN-ASUS-2026-99881', 1, 1, '2026-11-10', '2028-11-10', 'ACTIVE',
    '[]'::jsonb
);

-- Đơn hàng tại Chi nhánh 3 (TP.HCM Q1)
INSERT INTO orders (branch_id, customer_id, employee_id, order_date, total_amount, order_status, order_metadata)
VALUES (
    3, 3, 4, '2026-11-12 14:20:00+07', 72230000.00, 'COMPLETED',
    '{
        "payment": {"method": "VNPAY_QR", "reference": "VNPAY-992144", "status": "SUCCESS"},
        "shipping": {
            "type": "HOME_DELIVERY",
            "carrier": "Ahamove",
            "tracking_code": "AHA-SG-993810",
            "recipient_phone": "0909999888",
            "address": "Tầng 12 Bitexco, P. Bến Nghé, Quận 1, TP.HCM"
        },
        "invoice": {
            "tax_code": "0318889999",
            "company_name": "Công ty Cổ phần Công Nghệ X",
            "einvoice_email": "accounting@xtech.com.vn"
        }
    }'::jsonb
);

INSERT INTO order_items (order_id, branch_id, product_id, quantity, unit_price, discount_amount, item_snapshot)
VALUES 
(
    2, 3, 2, 1, 45500000.00, 0,
    '{"sku": "LAP-DELL-XPS13", "name": "Laptop Dell XPS 13 9340", "specs_brief": "Ultra 7 155H / 32GB / 1TB / 3K OLED"}'::jsonb
),
(
    2, 3, 5, 1, 18490000.00, 0,
    '{"sku": "VGA-ASUS-4070S", "name": "ASUS Dual RTX 4070 SUPER EVO OC 12GB", "specs_brief": "12GB GDDR6X 192-bit"}'::jsonb
),
(
    2, 3, 7, 1, 7990000.00, 0,
    '{"sku": "MON-LG-27GP850", "name": "LG UltraGear 27GP850-B 27 inch", "specs_brief": "2K Nano IPS 165Hz"}'::jsonb
);

-- Đơn hàng PENDING tại Chi nhánh 4 (TP.HCM Q10) đang chờ thanh toán
INSERT INTO orders (branch_id, customer_id, employee_id, order_date, total_amount, order_status, order_metadata)
VALUES (
    4, 2, 5, CURRENT_TIMESTAMP, 11500000.00, 'PENDING',
    '{
        "payment": {"method": "COD", "status": "WAITING_CONFIRMATION"}
    }'::jsonb
);

-- ============================================================================
-- 7. BỘ TRUY VẤN DEMO & KIỂM CHỨNG HIỆU NĂNG (INDEX & PARTITION VERIFICATION)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- TRUY VẤN 1: TÌM KIẾM LINH KIỆN ĐA TIÊU CHÍ QUA JSONB GIN INDEX
-- Yêu cầu: Tìm các sản phẩm Laptop trang bị card đồ họa "GeForce RTX 4060" và CPU "Intel"
-- ----------------------------------------------------------------------------
EXPLAIN ANALYZE
SELECT 
    product_id, 
    sku, 
    product_name, 
    base_price,
    specifications->'cpu'->>'model' AS cpu_model,
    specifications->'gpu'->>'model' AS gpu_model,
    specifications->'ram'->>'capacity_gb' AS ram_gb
FROM products
WHERE specifications @> '{
    "product_type": "laptop",
    "cpu": {"brand": "Intel"},
    "gpu": {"model": "GeForce RTX 4060"}
}'::jsonb;

-- ----------------------------------------------------------------------------
-- TRUY VẤN 2: LỌC NÂNG CAO VỚI B-TREE EXPRESSION & ĐIỀU KIỆN SỐ TRONG JSONB
-- Yêu cầu: Tìm tất cả Laptop có dung lượng RAM >= 16GB và giá dưới 40 triệu đồng
-- ----------------------------------------------------------------------------
EXPLAIN ANALYZE
SELECT 
    sku,
    product_name,
    base_price,
    specifications->'ram'->>'capacity_gb' AS ram_size,
    specifications->'display'->>'resolution' AS resolution
FROM products
WHERE specifications->>'product_type' = 'laptop'
  AND CAST(specifications->'ram'->>'capacity_gb' AS INT) >= 16
  AND base_price <= 40000000.00
ORDER BY base_price ASC;

-- ----------------------------------------------------------------------------
-- TRUY VẤN 3: KIỂM CHỨNG TÍNH NĂNG LOẠI TRỪ PHÂN MẢNH (PARTITION PRUNING)
-- Yêu cầu: Trích xuất danh sách hóa đơn và mã vận đơn của Chi nhánh 3
-- Quan sát: PostgreSQL CHỈ quét trên phân vùng "orders_branch_3"
-- ----------------------------------------------------------------------------
EXPLAIN ANALYZE
SELECT 
    order_id,
    branch_id,
    order_date,
    total_amount,
    order_status,
    order_metadata->'shipping'->>'carrier' AS carrier,
    order_metadata->'shipping'->>'tracking_code' AS tracking_code
FROM orders
WHERE branch_id = 3
  AND order_date >= '2026-11-01'
ORDER BY order_date DESC;

-- ----------------------------------------------------------------------------
-- TRUY VẤN 4: SỬ DỤNG PARTIAL INDEX ĐỂ TRUY VẤN CÁC ĐƠN HÀNG "PENDING"
-- ----------------------------------------------------------------------------
EXPLAIN ANALYZE
SELECT 
    order_id, 
    branch_id, 
    order_date, 
    total_amount, 
    order_metadata->'payment'->>'method' AS payment_method
FROM orders
WHERE order_status = 'PENDING';

-- ----------------------------------------------------------------------------
-- TRUY VẤN 5: BÁO CÁO TỔNG QUAN TOÀN HỆ THỐNG TẠI MÁY CHỦ TRUNG TÂM (HQ)
-- Yêu cầu: Tính tổng doanh thu và số đơn hàng theo từng chi nhánh
-- ----------------------------------------------------------------------------
SELECT 
    b.branch_id,
    b.location_code,
    b.branch_name,
    COUNT(o.order_id) AS total_orders,
    COALESCE(SUM(o.total_amount), 0) AS total_revenue_vnd
FROM branches b
LEFT JOIN orders o ON b.branch_id = o.branch_id AND o.order_status = 'COMPLETED'
GROUP BY b.branch_id, b.location_code, b.branch_name
ORDER BY total_revenue_vnd DESC;

-- ----------------------------------------------------------------------------
-- TRUY VẤN 6: CẢNH BÁO TỒN KHO DƯỚI NGƯỠNG AN TOÀN (SỬ DỤNG PARTIAL INDEX)
-- ----------------------------------------------------------------------------
SELECT 
    b.branch_name,
    p.sku,
    p.product_name,
    inv.quantity_on_hand,
    inv.min_threshold,
    (inv.min_threshold - inv.quantity_on_hand) AS shortage_qty
FROM branch_inventory inv
JOIN branches b ON inv.branch_id = b.branch_id
JOIN products p ON inv.product_id = p.product_id
WHERE inv.quantity_on_hand <= inv.min_threshold
ORDER BY shortage_qty DESC;

-- ----------------------------------------------------------------------------
-- TRUY VẤN 7: TÌM KIẾM MỜ SẢN PHẨM (FUZZY SEARCH BẰNG PG_TRGM)
-- Yêu cầu: Khách hàng gõ từ khóa ngắn "rtx 4070" hoặc tìm kiếm gần đúng
-- GHI CHÚ KỸ THUẬT:
--   Toán tử '%' so khớp toàn chuỗi (ngưỡng mặc định 0.3). Vì tên sản phẩm
--   rất dài (chứa nhiều từ khác) nên dùng toán tử '<%' (Word Similarity)
--   hoặc ILIKE kết hợp GIN Trigram để tìm kiếm chính xác và tối ưu nhất!
-- ----------------------------------------------------------------------------
-- Cách A: Sử dụng Word Similarity (<%) của pg_trgm (Khuyến nghị cho Search Box)
SELECT 
    sku,
    product_name,
    base_price,
    ROUND(word_similarity('rtx 4070 asus', product_name)::numeric, 3) AS word_score
FROM products
WHERE 'rtx 4070 asus' <% product_name OR sku ILIKE '%4070%'
ORDER BY word_score DESC;

-- Cách B: Tìm kiếm ILIKE tận dụng chỉ mục GIN pg_trgm đã tạo (idx_products_name_trgm)
EXPLAIN ANALYZE
SELECT 
    sku, 
    product_name, 
    base_price
FROM products
WHERE product_name ILIKE '%rtx 4070%' OR sku ILIKE '%4070%';

-- ============================================================================
-- 8. KỊCH BẢN THỰC NGHIỆM KIỂM CHỨNG HOẠT ĐỘNG CỦA CÁC TRIGGER
-- ============================================================================

-- ----------------------------------------------------------------------------
-- KỊCH BẢN 1: KIỂM CHỨNG TRIGGER ĐIỀU CHUYỂN KHO LIÊN CHI NHÁNH (TRIGGER 1)
-- Mục tiêu: Chuyển 2 Laptop ASUS ROG (product_id = 1) từ CN1 (Hà Nội) sang CN2 (Đà Nẵng)
-- Ban đầu: CN1 có 15 cái, CN2 có 5 cái.
-- ----------------------------------------------------------------------------

-- Bước 1.1: Xem tồn kho trước khi chuyển
SELECT branch_id, product_id, quantity_on_hand, last_updated 
FROM branch_inventory 
WHERE product_id = 1 AND branch_id IN (1, 2)
ORDER BY branch_id;

-- Bước 1.2: Tạo phiếu điều chuyển ở trạng thái 'PENDING'
INSERT INTO stock_transfers (from_branch_id, to_branch_id, status, notes, created_by)
VALUES (1, 2, 'PENDING', 'Điều chuyển gấp đáp ứng khách đặt hàng tại Đà Nẵng', 1)
RETURNING transfer_id;

-- Giả sử transfer_id vừa sinh là 1, thêm mặt hàng cần chuyển
INSERT INTO stock_transfer_items (transfer_id, product_id, quantity)
VALUES (1, 1, 2);

-- Bước 1.3: Xuất kho vận chuyển (Cập nhật status -> 'SHIPPED')
-- TRIGGER 1 SẼ KÍCH HOẠT: Tự động trừ 2 cái tại CN1 (15 - 2 = 13)
UPDATE stock_transfers SET status = 'SHIPPED' WHERE transfer_id = 1;

-- Kiểm tra lại kho CN1 (đã giảm còn 13 cái, kho CN2 chưa nhận vẫn là 5)
SELECT branch_id, product_id, quantity_on_hand, last_updated 
FROM branch_inventory 
WHERE product_id = 1 AND branch_id IN (1, 2)
ORDER BY branch_id;

-- Bước 1.4: Chi nhánh 2 nhận hàng và nghiệm thu (status -> 'RECEIVED')
-- TRIGGER 1 SẼ KÍCH HOẠT: Tự động cộng 2 cái vào CN2 (5 + 2 = 7) và ghi nhận completed_at
UPDATE stock_transfers SET status = 'RECEIVED' WHERE transfer_id = 1;

-- Kiểm tra lại kho CN2 (đã tăng lên 7 cái thành công!)
SELECT branch_id, product_id, quantity_on_hand, last_updated 
FROM branch_inventory 
WHERE product_id = 1 AND branch_id IN (1, 2)
ORDER BY branch_id;

-- ----------------------------------------------------------------------------
-- KỊCH BẢN 2: KIỂM CHỨNG TRIGGER BÁN HÀNG, TỰ ĐỘNG ĐỒNG BỘ TIỀN VÀ SINH BẢO HÀNH
-- TRIGGER 2, 4, 5 SẼ CÙNG PHỐI HỢP KÍCH HOẠT
-- ----------------------------------------------------------------------------

-- Tạo đơn hàng mới tại Chi nhánh 2 (Đà Nẵng)
INSERT INTO orders (branch_id, customer_id, employee_id, order_date, total_amount, order_status, order_metadata)
VALUES (2, 2, 3, CURRENT_TIMESTAMP, 0, 'COMPLETED', '{"payment": {"method": "CASH"}}'::jsonb);

-- Bán 1 chiếc Laptop ASUS (product_id = 1) tại CN2
-- Khi Insert vào order_items:
--   - Trigger 2: Trừ tồn kho CN2 từ 7 xuống còn 6.
--   - Trigger 4: Tự động tính lại orders.total_amount thành 38,990,000 VND.
--   - Trigger 5: Tự động tạo mã bảo hành 24 tháng vào bảng warranties_branch_2.
INSERT INTO order_items (order_id, branch_id, product_id, quantity, unit_price, discount_amount, item_snapshot)
VALUES (
    (SELECT MAX(order_id) FROM orders WHERE branch_id = 2), 
    2, 1, 1, 38990000.00, 0,
    '{"sku": "LAP-ASUS-G16", "name": "Laptop ASUS ROG Strix G16"}'::jsonb
);

-- Kiểm tra kết quả tự động:
-- 1. Xem tồn kho CN2 đã bị trừ còn 6:
SELECT * FROM branch_inventory WHERE branch_id = 2 AND product_id = 1;

-- 2. Xem orders.total_amount đã tự động cập nhật:
SELECT order_id, branch_id, total_amount, order_status FROM orders WHERE branch_id = 2 ORDER BY order_id DESC LIMIT 1;

-- 3. Xem phiếu bảo hành đã tự động sinh:
SELECT * FROM warranties WHERE branch_id = 2 ORDER BY warranty_id DESC LIMIT 1;

-- ----------------------------------------------------------------------------
-- KỊCH BẢN 3: KIỂM CHỨNG TÍNH NĂNG CHẶN BÁN VƯỢT TỒN KHO (OUT-OF-STOCK EXCEPTION)
-- Thử mua 100 chiếc Laptop tại CN2 (trong khi kho chỉ còn 6 cái)
-- KẾT QUẢ MONG ĐỢI: PostgreSQL báo lỗi EXCEPTION và ROLLBACK giao dịch an toàn!
-- ----------------------------------------------------------------------------
-- Chạy thử lệnh sau (sẽ thấy báo lỗi nghiệp vụ rõ ràng):
/*
INSERT INTO order_items (order_id, branch_id, product_id, quantity, unit_price, discount_amount, item_snapshot)
VALUES (
    (SELECT MAX(order_id) FROM orders WHERE branch_id = 2), 
    2, 1, 100, 38990000.00, 0,
    '{"sku": "LAP-ASUS-G16", "name": "Mua vượt tồn kho"}'::jsonb
);
*/

-- ----------------------------------------------------------------------------
-- KỊCH BẢN 4: KIỂM CHỨNG TRIGGER HOÀN TRẢ TỒN KHO KHI HỦY ĐƠN HÀNG (TRIGGER 3)
-- Nếu khách hàng trả lại hàng hoặc hủy đơn, kho CN2 phải tự động tăng lại từ 6 lên 7!
-- ----------------------------------------------------------------------------
UPDATE orders 
SET order_status = 'CANCELLED' 
WHERE order_id = (SELECT MAX(order_id) FROM orders WHERE branch_id = 2) AND branch_id = 2;

-- Kiểm tra lại kho CN2 (đã được hoàn trả đầy đủ về 7 cái):
SELECT * FROM branch_inventory WHERE branch_id = 2 AND product_id = 1;

