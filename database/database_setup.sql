-- ============================================================================
-- ĐỒ ÁN CƠ SỞ DỮ LIỆU NÂNG CAO
-- ĐỀ TÀI: HỆ THỐNG CHUỖI CỬA HÀNG THIẾT BỊ VI TÍNH (5 CHI NHÁNH)
-- FILE: database_setup.sql
-- MỤC ĐÍCH: KHỞI TẠO BẢNG, PHÂN MẢNH (PARTITIONING), JSONB VÀ CHIẾN LƯỢC INDEXING
-- ============================================================================

-- Kích hoạt tiện ích mở rộng phục vụ tìm kiếm mờ (Fuzzy Search)
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Xóa bảng cũ nếu tồn tại (để chạy lại script thuận tiện)
DROP TABLE IF EXISTS warranty_history CASCADE;
DROP TABLE IF EXISTS warranties CASCADE;
DROP TABLE IF EXISTS order_build_photos CASCADE;
DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS stock_transfer_items CASCADE;
DROP TABLE IF EXISTS stock_transfers CASCADE;
DROP TABLE IF EXISTS branch_inventory CASCADE;
DROP TABLE IF EXISTS employees CASCADE;
DROP TABLE IF EXISTS customer_history CASCADE;
DROP TABLE IF EXISTS customers CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS brands CASCADE;
DROP TABLE IF EXISTS categories CASCADE;
DROP TABLE IF EXISTS branches CASCADE;

-- ============================================================================
-- 1. CÁC BẢNG DANH MỤC DÙNG CHUNG (GLOBAL CATALOGS - NHÂN BẢN TOÀN PHẦN)
-- ============================================================================

-- Bảng Chi nhánh (5 chi nhánh trên toàn quốc)
CREATE TABLE branches (
    branch_id       INT PRIMARY KEY,
    location_code   VARCHAR(20) NOT NULL UNIQUE,
    branch_name     VARCHAR(150) NOT NULL,
    address         VARCHAR(255) NOT NULL,
    phone           VARCHAR(20) NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Bảng Loại hàng (Category)
CREATE TABLE categories (
    category_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_code   VARCHAR(50) NOT NULL UNIQUE,
    category_name   VARCHAR(100) NOT NULL,
    description     TEXT
);

-- Bảng Thương hiệu (Brand)
CREATE TABLE brands (
    brand_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand_code      VARCHAR(50) NOT NULL UNIQUE,
    brand_name      VARCHAR(100) NOT NULL,
    country_origin  VARCHAR(50)
);

-- Bảng Sản phẩm (Kết hợp Quan hệ và JSONB)
CREATE TABLE products (
    product_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku                 VARCHAR(50) NOT NULL UNIQUE,
    product_name        VARCHAR(255) NOT NULL,
    category_id         INT NOT NULL REFERENCES categories(category_id),
    brand_id            INT NOT NULL REFERENCES brands(brand_id),
    base_price          NUMERIC(15,2) NOT NULL CHECK (base_price >= 0),
    warranty_months     INT NOT NULL DEFAULT 12 CHECK (warranty_months >= 0),
    specifications      JSONB NOT NULL DEFAULT '{}'::jsonb, -- Toàn bộ thông số kỹ thuật đa hình
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 2. CÁC BẢNG TỔ CHỨC VÀ KHÁCH HÀNG
-- ============================================================================

-- Bảng Khách hàng
CREATE TABLE customers (
    customer_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_code    VARCHAR(50) UNIQUE,
    full_name        VARCHAR(100) NOT NULL,
    phone            VARCHAR(20) NOT NULL UNIQUE,
    email            VARCHAR(100),
    address          VARCHAR(255),
    current_revision INT NOT NULL DEFAULT 1 CHECK (current_revision > 0),
    created_at       TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Lịch sử phiên bản thông tin khách hàng (Customer History - tham chiếu bởi orders)
CREATE TABLE customer_history (
    customer_id BIGINT NOT NULL,
    revision    INT NOT NULL CHECK (revision > 0),
    full_name   VARCHAR(100) NOT NULL,
    phone       VARCHAR(20) NOT NULL,
    email       VARCHAR(100),
    address     VARCHAR(255),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (customer_id, revision)
);

-- Bảng Nhân viên (Phân bổ theo chi nhánh)
CREATE TABLE employees (
    employee_id     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    branch_id       INT NOT NULL REFERENCES branches(branch_id),
    employee_code   VARCHAR(50) NOT NULL UNIQUE,
    full_name       VARCHAR(100) NOT NULL,
    role_name       VARCHAR(50) NOT NULL DEFAULT 'SALES', -- 'MANAGER', 'SALES', 'TECHNICIAN'
    phone           VARCHAR(20) NOT NULL,
    email           VARCHAR(100),
    is_active       BOOLEAN DEFAULT TRUE
);

-- ============================================================================
-- 3. CÁC BẢNG TỒN KHO VÀ ĐIỀU CHUYỂN KHO
-- ============================================================================

-- Bảng Tồn kho vật lý theo chi nhánh (Phân mảnh theo branch_id)
CREATE TABLE branch_inventory (
    branch_id           INT NOT NULL REFERENCES branches(branch_id),
    product_id          BIGINT NOT NULL REFERENCES products(product_id),
    quantity_on_hand    INT NOT NULL DEFAULT 0 CHECK (quantity_on_hand >= 0),
    min_threshold       INT NOT NULL DEFAULT 5, -- Ngưỡng cảnh báo sắp hết hàng
    last_updated        TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (branch_id, product_id)
);

-- Bảng Phiếu điều chuyển kho giữa các chi nhánh
CREATE TABLE stock_transfers (
    transfer_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    from_branch_id      INT NOT NULL REFERENCES branches(branch_id),
    to_branch_id        INT NOT NULL REFERENCES branches(branch_id),
    status              VARCHAR(30) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SHIPPED', 'RECEIVED', 'CANCELLED')),
    notes               TEXT,
    created_by          INT REFERENCES employees(employee_id),
    created_at          TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    completed_at        TIMESTAMPTZ,
    CHECK (from_branch_id <> to_branch_id)
);

-- Chi tiết phiếu điều chuyển kho
CREATE TABLE stock_transfer_items (
    transfer_item_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id         BIGINT NOT NULL REFERENCES stock_transfers(transfer_id) ON DELETE CASCADE,
    product_id          BIGINT NOT NULL REFERENCES products(product_id),
    quantity            INT NOT NULL CHECK (quantity > 0)
);

-- ============================================================================
-- 4. BẢNG PHÂN MẢNH GIAO DỊCH (ORDERS, ORDER_ITEMS, WARRANTIES)
-- SỬ DỤNG POSTGRESQL DECLARATIVE LIST PARTITIONING THEO branch_id
-- ============================================================================

-- Bảng Hóa đơn cha (ORDERS)
CREATE TABLE orders (
    order_id          BIGINT GENERATED ALWAYS AS IDENTITY,
    branch_id         INT NOT NULL REFERENCES branches(branch_id),
    customer_id       BIGINT REFERENCES customers(customer_id),
    customer_revision INT DEFAULT 1 CHECK (customer_revision IS NULL OR customer_revision > 0),
    delivery_address  VARCHAR(255),
    employee_id       INT NOT NULL REFERENCES employees(employee_id),
    order_date        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount      NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    order_status      VARCHAR(30) NOT NULL DEFAULT 'COMPLETED' CHECK (order_status IN ('PENDING', 'COMPLETED', 'CANCELLED', 'REFUNDED')),
    order_metadata    JSONB DEFAULT '{}'::jsonb, -- Cổng thanh toán, voucher
    PRIMARY KEY (order_id, branch_id)
) PARTITION BY LIST (branch_id);

-- Tạo 5 phân vùng vật lý cho 5 chi nhánh
CREATE TABLE orders_branch_1 PARTITION OF orders FOR VALUES IN (1); -- CN1: Hà Nội
CREATE TABLE orders_branch_2 PARTITION OF orders FOR VALUES IN (2); -- CN2: Đà Nẵng
CREATE TABLE orders_branch_3 PARTITION OF orders FOR VALUES IN (3); -- CN3: TP.HCM Q1
CREATE TABLE orders_branch_4 PARTITION OF orders FOR VALUES IN (4); -- CN4: TP.HCM Q10
CREATE TABLE orders_branch_5 PARTITION OF orders FOR VALUES IN (5); -- CN5: Cần Thơ

-- Bảng Chi tiết hóa đơn (ORDER_ITEMS) - Phân mảnh dẫn xuất theo branch_id
CREATE TABLE order_items (
    order_item_id   BIGINT GENERATED ALWAYS AS IDENTITY,
    order_id        BIGINT NOT NULL,
    branch_id       INT NOT NULL,
    product_id      BIGINT NOT NULL REFERENCES products(product_id),
    quantity        INT NOT NULL CHECK (quantity > 0),
    unit_price      NUMERIC(15,2) NOT NULL CHECK (unit_price >= 0),
    discount_amount NUMERIC(15,2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    item_snapshot   JSONB NOT NULL, -- Đóng băng tên & thông số tại thời điểm xuất hóa đơn
    PRIMARY KEY (order_item_id, branch_id),
    FOREIGN KEY (order_id, branch_id) REFERENCES orders(order_id, branch_id) ON DELETE CASCADE
) PARTITION BY LIST (branch_id);

-- 5 phân vùng vật lý cho Chi tiết hóa đơn
CREATE TABLE order_items_branch_1 PARTITION OF order_items FOR VALUES IN (1);
CREATE TABLE order_items_branch_2 PARTITION OF order_items FOR VALUES IN (2);
CREATE TABLE order_items_branch_3 PARTITION OF order_items FOR VALUES IN (3);
CREATE TABLE order_items_branch_4 PARTITION OF order_items FOR VALUES IN (4);
CREATE TABLE order_items_branch_5 PARTITION OF order_items FOR VALUES IN (5);

-- Bảng Ảnh lắp ráp đơn hàng (ORDER_BUILD_PHOTOS) - Phân mảnh dẫn xuất theo branch_id
CREATE TABLE order_build_photos (
    order_id    BIGINT NOT NULL,
    branch_id   INT NOT NULL,
    photo_seq   INT NOT NULL CHECK (photo_seq > 0),
    photo_url   TEXT NOT NULL CHECK (BTRIM(photo_url) <> ''),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (order_id, branch_id, photo_seq),
    FOREIGN KEY (order_id, branch_id) REFERENCES orders(order_id, branch_id) ON DELETE CASCADE
) PARTITION BY LIST (branch_id);

CREATE TABLE order_build_photos_branch_1 PARTITION OF order_build_photos FOR VALUES IN (1);
CREATE TABLE order_build_photos_branch_2 PARTITION OF order_build_photos FOR VALUES IN (2);
CREATE TABLE order_build_photos_branch_3 PARTITION OF order_build_photos FOR VALUES IN (3);
CREATE TABLE order_build_photos_branch_4 PARTITION OF order_build_photos FOR VALUES IN (4);
CREATE TABLE order_build_photos_branch_5 PARTITION OF order_build_photos FOR VALUES IN (5);

-- Bảng Bảo hành thiết bị (WARRANTIES) - Phân mảnh theo branch_id gốc
CREATE TABLE warranties (
    warranty_id     BIGINT GENERATED ALWAYS AS IDENTITY,
    serial_number   VARCHAR(100) NOT NULL,
    order_item_id   BIGINT NOT NULL,
    branch_id       INT NOT NULL,
    start_date      DATE NOT NULL DEFAULT CURRENT_DATE,
    end_date        DATE NOT NULL,
    warranty_status VARCHAR(30) NOT NULL DEFAULT 'ACTIVE' CHECK (warranty_status IN ('ACTIVE', 'EXPIRED', 'VOID')),
    PRIMARY KEY (warranty_id, branch_id)
) PARTITION BY LIST (branch_id);

-- 5 phân vùng vật lý cho Bảo hành
CREATE TABLE warranties_branch_1 PARTITION OF warranties FOR VALUES IN (1);
CREATE TABLE warranties_branch_2 PARTITION OF warranties FOR VALUES IN (2);
CREATE TABLE warranties_branch_3 PARTITION OF warranties FOR VALUES IN (3);
CREATE TABLE warranties_branch_4 PARTITION OF warranties FOR VALUES IN (4);
CREATE TABLE warranties_branch_5 PARTITION OF warranties FOR VALUES IN (5);

-- Bảng Lịch sử tiếp nhận & sửa chữa bảo hành (WARRANTY_HISTORY) - Phân mảnh dẫn xuất theo branch_id
CREATE TABLE warranty_history (
    warranty_id        BIGINT NOT NULL,
    branch_id          INT NOT NULL,
    entry_seq          INT NOT NULL CHECK (entry_seq > 0),
    service_id         VARCHAR(60),
    received_branch_id INT,
    status             VARCHAR(40) NOT NULL,
    action             TEXT NOT NULL DEFAULT '',
    actor              TEXT NOT NULL DEFAULT '',
    note               TEXT NOT NULL DEFAULT '',
    diagnosis          TEXT NOT NULL DEFAULT '',
    cost_charged       NUMERIC(14,0) NOT NULL DEFAULT 0 CHECK (cost_charged >= 0),
    logged_at          TEXT NOT NULL DEFAULT '',
    return_date        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (warranty_id, branch_id, entry_seq),
    FOREIGN KEY (warranty_id, branch_id) REFERENCES warranties(warranty_id, branch_id) ON DELETE CASCADE
) PARTITION BY LIST (branch_id);

-- 5 phân vùng vật lý cho Lịch sử bảo hành
CREATE TABLE warranty_history_branch_1 PARTITION OF warranty_history FOR VALUES IN (1);
CREATE TABLE warranty_history_branch_2 PARTITION OF warranty_history FOR VALUES IN (2);
CREATE TABLE warranty_history_branch_3 PARTITION OF warranty_history FOR VALUES IN (3);
CREATE TABLE warranty_history_branch_4 PARTITION OF warranty_history FOR VALUES IN (4);
CREATE TABLE warranty_history_branch_5 PARTITION OF warranty_history FOR VALUES IN (5);

-- ============================================================================
-- 5. THIẾT KẾ INDEXING VÀ TỐI ƯU HÓA TRUY VẤN
-- ============================================================================

-- [INDEX 1] GIN Index trên toàn bộ tài liệu JSONB sản phẩm (Tối ưu cho toán tử @>)
CREATE INDEX idx_products_specs_path_gin 
ON products USING gin (specifications jsonb_path_ops);

-- [INDEX 2] GIN Trigram Index phục vụ tìm kiếm mờ (Fuzzy Text Search) trên tên và SKU
CREATE INDEX idx_products_name_trgm 
ON products USING gin (product_name gin_trgm_ops);

CREATE INDEX idx_products_sku_trgm 
ON products USING gin (sku gin_trgm_ops);

-- [INDEX 3] B-Tree trên Expression: Lọc loại sản phẩm (laptop, cpu, vga, ram...) và giá tiền
CREATE INDEX idx_products_type_price 
ON products ((specifications->>'product_type'), base_price);

-- [INDEX 4] B-Tree trên Expression: Lọc theo hãng CPU (Intel, AMD) bên trong JSONB
CREATE INDEX idx_products_cpu_brand 
ON products ((specifications->'cpu'->>'brand'));

-- [INDEX 5] Composite B-Tree Index trên bảng Hóa đơn: Định tuyến chi nhánh và ngày tạo
CREATE INDEX idx_orders_branch_date 
ON orders (branch_id, order_date DESC);

-- [INDEX 6] Partial Index (Chỉ mục bán phần): Các đơn hàng chờ duyệt tại chi nhánh
CREATE INDEX idx_orders_pending 
ON orders (branch_id, order_id) 
WHERE order_status = 'PENDING';

-- [INDEX 7] B-Tree trên Expression: Tra cứu đơn hàng theo mã vận đơn chuyển phát nhanh
CREATE INDEX idx_orders_tracking_code 
ON orders ((order_metadata->'shipping'->>'tracking_code'));

-- [INDEX 8] Partial Index trên Tồn kho: Cảnh báo các mặt hàng sắp cạn kho
CREATE INDEX idx_inventory_low_stock 
ON branch_inventory (branch_id, product_id) 
WHERE quantity_on_hand <= min_threshold;

-- [INDEX 9] Chỉ mục tìm kiếm nhanh số Serial máy tính trên các bảng bảo hành
CREATE INDEX idx_warranties_serial_b1 ON warranties_branch_1 (serial_number);
CREATE INDEX idx_warranties_serial_b2 ON warranties_branch_2 (serial_number);
CREATE INDEX idx_warranties_serial_b3 ON warranties_branch_3 (serial_number);
CREATE INDEX idx_warranties_serial_b4 ON warranties_branch_4 (serial_number);
CREATE INDEX idx_warranties_serial_b5 ON warranties_branch_5 (serial_number);

-- ============================================================================
-- 6. THIẾT KẾ CÁC TRIGGER QUAN TRỌNG ĐẢM BẢO TÍNH TOÀN VẸN VÀ TỰ ĐỘNG HÓA
-- ============================================================================

-- ----------------------------------------------------------------------------
-- TRIGGER 1: TỰ ĐỘNG CẬP NHẬT TỒN KHO KHI ĐIỀU CHUYỂN HÀNG GIỮA CÁC CHI NHÁNH
-- Quy trình nghiệp vụ:
--   - Khi status -> 'SHIPPED': Trừ kho xuất (from_branch_id), kiểm tra đủ hàng.
--   - Khi status -> 'RECEIVED': Cộng kho đích (to_branch_id), tự động nạp mặt hàng.
--   - Khi status -> 'CANCELLED' (sau khi đã xuất): Hoàn trả lại hàng cho kho xuất.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_process_stock_transfer()
RETURNS TRIGGER AS $$
DECLARE
    item RECORD;
    v_curr_qty INT;
BEGIN
    -- [1] Hàng bắt đầu xuất kho vận chuyển (PENDING -> SHIPPED)
    IF NEW.status = 'SHIPPED' AND OLD.status = 'PENDING' THEN
        FOR item IN 
            SELECT product_id, quantity 
            FROM stock_transfer_items 
            WHERE transfer_id = NEW.transfer_id
        LOOP
            -- Khóa dòng tồn kho để kiểm tra và tránh xung đột đồng thời (Concurrency)
            SELECT quantity_on_hand INTO v_curr_qty
            FROM branch_inventory
            WHERE branch_id = NEW.from_branch_id AND product_id = item.product_id
            FOR UPDATE;

            IF v_curr_qty IS NULL OR v_curr_qty < item.quantity THEN
                RAISE EXCEPTION 'Chi nhánh xuất (ID: %) không đủ tồn kho cho sản phẩm ID: % (Hiện có: %, Cần chuyển: %)',
                    NEW.from_branch_id, item.product_id, COALESCE(v_curr_qty, 0), item.quantity;
            END IF;

            -- Trừ kho tại chi nhánh xuất
            UPDATE branch_inventory
            SET quantity_on_hand = quantity_on_hand - item.quantity,
                last_updated = CURRENT_TIMESTAMP
            WHERE branch_id = NEW.from_branch_id AND product_id = item.product_id;
        END LOOP;

    -- [2] Hàng đã tới nơi và nhập kho thành công (SHIPPED -> RECEIVED)
    ELSIF NEW.status = 'RECEIVED' AND OLD.status = 'SHIPPED' THEN
        NEW.completed_at = CURRENT_TIMESTAMP;
        FOR item IN 
            SELECT product_id, quantity 
            FROM stock_transfer_items 
            WHERE transfer_id = NEW.transfer_id
        LOOP
            -- Cộng kho tại chi nhánh đích (UPSERT nếu chi nhánh này chưa từng có sản phẩm)
            INSERT INTO branch_inventory (branch_id, product_id, quantity_on_hand, last_updated)
            VALUES (NEW.to_branch_id, item.product_id, item.quantity, CURRENT_TIMESTAMP)
            ON CONFLICT (branch_id, product_id)
            DO UPDATE SET 
                quantity_on_hand = branch_inventory.quantity_on_hand + EXCLUDED.quantity_on_hand,
                last_updated = CURRENT_TIMESTAMP;
        END LOOP;

    -- [3] Hủy phiếu điều chuyển sau khi hàng đã rời kho (SHIPPED -> CANCELLED): Hoàn trả kho xuất
    ELSIF NEW.status = 'CANCELLED' AND OLD.status = 'SHIPPED' THEN
        FOR item IN 
            SELECT product_id, quantity 
            FROM stock_transfer_items 
            WHERE transfer_id = NEW.transfer_id
        LOOP
            UPDATE branch_inventory
            SET quantity_on_hand = quantity_on_hand + item.quantity,
                last_updated = CURRENT_TIMESTAMP
            WHERE branch_id = NEW.from_branch_id AND product_id = item.product_id;
        END LOOP;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stock_transfer_status
BEFORE UPDATE OF status ON stock_transfers
FOR EACH ROW
EXECUTE FUNCTION fn_process_stock_transfer();

-- ----------------------------------------------------------------------------
-- TRIGGER 2: TỰ ĐỘNG TRỪ TỒN KHO KHI BÁN HÀNG & CHẶN BÁN VƯỢT TỒN KHO
-- Khi tạo chi tiết hóa đơn (order_items), kiểm tra tồn kho tại chi nhánh đó.
-- Nếu không đủ hàng -> Chặn giao dịch (Rollback). Nếu đủ -> Tự động trừ tồn kho.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_order_items_deduct_inventory()
RETURNS TRIGGER AS $$
DECLARE
    v_stock INT;
BEGIN
    -- Khóa và lấy tồn kho thực tế tại chi nhánh
    SELECT quantity_on_hand INTO v_stock
    FROM branch_inventory
    WHERE branch_id = NEW.branch_id AND product_id = NEW.product_id
    FOR UPDATE;

    IF v_stock IS NULL OR v_stock < NEW.quantity THEN
        RAISE EXCEPTION 'Chi nhánh ID: % không đủ hàng tồn kho cho sản phẩm ID: % (Tồn kho: %, Yêu cầu mua: %)',
            NEW.branch_id, NEW.product_id, COALESCE(v_stock, 0), NEW.quantity;
    END IF;

    -- Trừ số lượng tồn kho thực tế
    UPDATE branch_inventory
    SET quantity_on_hand = quantity_on_hand - NEW.quantity,
        last_updated = CURRENT_TIMESTAMP
    WHERE branch_id = NEW.branch_id AND product_id = NEW.product_id;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_deduct_inventory_on_sale
AFTER INSERT ON order_items
FOR EACH ROW
EXECUTE FUNCTION fn_order_items_deduct_inventory();

-- ----------------------------------------------------------------------------
-- TRIGGER 3: TỰ ĐỘNG HOÀN TRẢ TỒN KHO KHI HỦY ĐƠN HÀNG (CANCELLED / REFUNDED)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_restore_inventory_on_order_cancel()
RETURNS TRIGGER AS $$
DECLARE
    item RECORD;
BEGIN
    IF (NEW.order_status IN ('CANCELLED', 'REFUNDED')) AND (OLD.order_status NOT IN ('CANCELLED', 'REFUNDED')) THEN
        FOR item IN
            SELECT product_id, quantity
            FROM order_items
            WHERE order_id = NEW.order_id AND branch_id = NEW.branch_id
        LOOP
            UPDATE branch_inventory
            SET quantity_on_hand = quantity_on_hand + item.quantity,
                last_updated = CURRENT_TIMESTAMP
            WHERE branch_id = NEW.branch_id AND product_id = item.product_id;
        END LOOP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_restore_inventory_on_cancel
AFTER UPDATE OF order_status ON orders
FOR EACH ROW
EXECUTE FUNCTION fn_restore_inventory_on_order_cancel();

-- ----------------------------------------------------------------------------
-- TRIGGER 4: TỰ ĐỘNG ĐỒNG BỘ TỔNG TIỀN HÓA ĐƠN (orders.total_amount)
-- Khi thêm, sửa, xóa order_items -> Tự động tính lại tổng tiền chính xác
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_sync_order_total_amount()
RETURNS TRIGGER AS $$
DECLARE
    v_order_id BIGINT;
    v_branch_id INT;
    v_total NUMERIC(15,2);
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_order_id := OLD.order_id;
        v_branch_id := OLD.branch_id;
    ELSE
        v_order_id := NEW.order_id;
        v_branch_id := NEW.branch_id;
    END IF;

    SELECT COALESCE(SUM((quantity * unit_price) - discount_amount), 0)
    INTO v_total
    FROM order_items
    WHERE order_id = v_order_id AND branch_id = v_branch_id;

    UPDATE orders
    SET total_amount = v_total
    WHERE order_id = v_order_id AND branch_id = v_branch_id;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_recalc_order_total
AFTER INSERT OR UPDATE OR DELETE ON order_items
FOR EACH ROW
EXECUTE FUNCTION fn_sync_order_total_amount();

-- ----------------------------------------------------------------------------
-- TRIGGER 5: TỰ ĐỘNG TẠO PHIẾU BẢO HÀNH CHO SẢN PHẨM CÓ CHÍNH SÁCH BẢO HÀNH
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_auto_create_warranty_on_sale()
RETURNS TRIGGER AS $$
DECLARE
    v_warranty_months INT;
    v_serial VARCHAR(100);
BEGIN
    SELECT warranty_months INTO v_warranty_months
    FROM products
    WHERE product_id = NEW.product_id;

    IF v_warranty_months > 0 THEN
        -- Sinh mã Serial độc nhất theo thời gian và ID chi nhánh
        v_serial := 'SN-B' || NEW.branch_id || '-P' || NEW.product_id || '-' || to_char(CURRENT_TIMESTAMP, 'YYMMDDHH24MISS') || '-' || NEW.order_item_id;
        
        INSERT INTO warranties (serial_number, order_item_id, branch_id, start_date, end_date, warranty_status)
        VALUES (
            v_serial,
            NEW.order_item_id,
            NEW.branch_id,
            CURRENT_DATE,
            CURRENT_DATE + (v_warranty_months || ' months')::interval,
            'ACTIVE'
        );
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_auto_warranty
AFTER INSERT ON order_items
FOR EACH ROW
EXECUTE FUNCTION fn_auto_create_warranty_on_sale();

-- Hoàn tất DDL và Triggers
