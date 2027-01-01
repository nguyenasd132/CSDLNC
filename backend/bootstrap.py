import calendar
from contextlib import contextmanager
from datetime import date, datetime
import hashlib
import json
import os
import re
import time
from typing import Optional, Tuple
import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json, execute_values
from backend.config import (
    BRANCH_NODES,
    CODE_TO_BRANCH_ID,
    PG_ADMIN_PASS,
    PG_ADMIN_USER,
    PG_APP_PASS,
    PG_APP_USER,
    PG_DB,
    get_branch_admin_dsn,
    get_branch_fdw_target,
    get_hq_admin_dsn,
    get_hq_replication_target,
)
from backend.db import connect_branch_admin, connect_hq_admin, execute, fetch_all, fetch_one
from backend import seed_data


def extract_sold_date(order_date_label: Optional[str], created_at=None) -> Optional[str]:
    """
    Extract canonical `DD/MM/YYYY` sold date from an order's `order_date_label`
    (e.g. `'28/11/2026 09:42'` -> `'28/11/2026'`), falling back to `created_at`
    formatted as `DD/MM/YYYY` when no date can be parsed from the label.
    """
    raw = str(order_date_label or "").strip()
    if raw:
        m_dmy = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", raw)
        if m_dmy:
            day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
            try:
                date(year, month, day)
                return f"{day:02d}/{month:02d}/{year}"
            except ValueError:
                pass
        m_iso = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", raw)
        if m_iso:
            year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
            try:
                date(year, month, day)
                return f"{day:02d}/{month:02d}/{year}"
            except ValueError:
                pass

    if isinstance(created_at, datetime):
        return created_at.strftime("%d/%m/%Y")
    if isinstance(created_at, date):
        return created_at.strftime("%d/%m/%Y")
    if created_at:
        m_iso = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(created_at).strip())
        if m_iso:
            year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
            try:
                date(year, month, day)
                return f"{day:02d}/{month:02d}/{year}"
            except ValueError:
                pass
    return None


def compute_warranty_end(sold_date: Optional[str], warranty_months: Optional[int] = 36) -> Optional[str]:
    """
    Derive `warranty_end` (`DD/MM/YYYY`) by adding `max(1, int(warranty_months or 36))`
    months to `sold_date` (`DD/MM/YYYY`), clamping the day to the target month's last day.
    """
    if not sold_date:
        return None
    m_dmy = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(sold_date).strip())
    if not m_dmy:
        return None
    day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
    try:
        date(year, month, day)
    except ValueError:
        return None
    try:
        months = max(1, int(warranty_months or 36))
    except (TypeError, ValueError):
        months = 36
    total_m = (month - 1) + months
    end_year = year + (total_m // 12)
    end_month = (total_m % 12) + 1
    end_day = min(day, calendar.monthrange(end_year, end_month)[1])
    return f"{end_day:02d}/{end_month:02d}/{end_year}"


def derive_serial_warranty_dates(
    order_id: Optional[str],
    order_date_label: Optional[str],
    order_created_at=None,
    warranty_months: Optional[int] = 36,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Derive `(sold_date, warranty_end)` for a serial from its order and product warranty
    duration (in months). Unsold serials (`order_id` empty/None) yield `(None, None)`.
    """
    if not str(order_id or "").strip():
        return None, None
    sold_date = extract_sold_date(order_date_label, order_created_at)
    if not sold_date:
        return None, None
    return sold_date, compute_warranty_end(sold_date, warranty_months)

# Biểu thức chuẩn hóa số điện thoại dùng chung cho chỉ mục và câu truy vấn (phải khớp từng ký tự
# thì PostgreSQL mới dùng được chỉ mục biểu thức).
PHONE_NORM_SQL = r"regexp_replace(phone, '\D', '', 'g')"
PHONE_NORM_VALID_SQL = f"{PHONE_NORM_SQL} <> ''"

COMMON_FUNCTIONS_SQL = r"""
-- Đổi nhãn ngày 'dd/mm/yyyy ...' hoặc 'yyyy-mm-dd ...' sang kiểu DATE; ngày không hợp lệ trả về NULL.
CREATE OR REPLACE FUNCTION fn_ngay_vn(p_label TEXT) RETURNS DATE AS $$
DECLARE
    m TEXT[];
BEGIN
    m := regexp_match(COALESCE(p_label, ''), '(\d{1,2})/(\d{1,2})/(\d{4})');
    IF m IS NOT NULL THEN
        RETURN make_date(m[3]::INT, m[2]::INT, m[1]::INT);
    END IF;
    m := regexp_match(COALESCE(p_label, ''), '(\d{4})-(\d{1,2})-(\d{1,2})');
    IF m IS NOT NULL THEN
        RETURN make_date(m[1]::INT, m[2]::INT, m[3]::INT);
    END IF;
    RETURN NULL;
EXCEPTION WHEN datetime_field_overflow THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE;
"""

GLOBAL_TABLES_SQL = COMMON_FUNCTIONS_SQL + """
CREATE TABLE IF NOT EXISTS branches (
    branch_id   INT PRIMARY KEY,
    branch_code VARCHAR(15) NOT NULL UNIQUE,
    code_id     VARCHAR(15) NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    address     TEXT NOT NULL,
    manager     TEXT NOT NULL,
    staff_count INT NOT NULL DEFAULT 0,
    target      NUMERIC(14,2) NOT NULL DEFAULT 0,
    status      TEXT NOT NULL,
    hotline     TEXT
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id VARCHAR(20) PRIMARY KEY,
    name        TEXT NOT NULL,
    tax_code    TEXT NOT NULL,
    phone       TEXT NOT NULL,
    email       TEXT,
    address     TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id      VARCHAR(20) PRIMARY KEY,
    name             TEXT NOT NULL,
    phone            TEXT NOT NULL,
    email            TEXT,
    province         TEXT,
    address          TEXT,
    password_hash    TEXT,
    tier             TEXT NOT NULL DEFAULT 'Thành viên',
    current_revision INT NOT NULL DEFAULT 1 CHECK (current_revision > 0),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS address TEXT;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS province TEXT;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS password_hash TEXT;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS current_revision INT NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS customer_history (
    customer_id VARCHAR(20) NOT NULL,
    revision    INT NOT NULL CHECK (revision > 0),
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    email       TEXT,
    province    TEXT,
    address     TEXT,
    tier        TEXT NOT NULL DEFAULT 'Thành viên',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (customer_id, revision)
);
CREATE INDEX IF NOT EXISTS idx_customer_history_phone ON customer_history (phone);

CREATE TABLE IF NOT EXISTS products (
    sku             VARCHAR(40) PRIMARY KEY,
    name            TEXT NOT NULL,
    category        TEXT NOT NULL,
    brand           TEXT NOT NULL,
    price           NUMERIC(14,0) NOT NULL,
    old_price       NUMERIC(14,0),
    warranty        INT NOT NULL DEFAULT 36,
    min_stock       INT NOT NULL DEFAULT 4,
    image           TEXT,
    media           JSONB NOT NULL DEFAULT '{}'::jsonb,
    specifications  JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rbac_perms (
    perm_id       VARCHAR(40) PRIMARY KEY,
    tab           VARCHAR(40) NOT NULL,
    title         TEXT NOT NULL,
    description   TEXT,
    admin_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    sales_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    tech_allowed  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS product_media_blobs (
    sha256      VARCHAR(64) PRIMARY KEY,
    mime_type   TEXT NOT NULL,
    size_bytes  BIGINT NOT NULL DEFAULT 0,
    media_blob  BYTEA NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_products_specs_gin ON products USING gin (specifications jsonb_path_ops);
CREATE INDEX IF NOT EXISTS idx_products_cat_price ON products (category, price);
CREATE INDEX IF NOT EXISTS idx_products_fts_gin ON products USING gin (to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(brand, '') || ' ' || coalesce(category, '')));
-- Khóa duy nhất theo số điện thoại và mã số thuế. Nếu dữ liệu cũ còn dòng trùng thì chỉ cảnh báo, tạo chỉ mục
-- thường để tra cứu, và thử lại ở lần khởi động sau (gộp khách trùng: python -m backend.maintenance khach-trung --gop).
DO $$
BEGIN
    BEGIN
        CREATE UNIQUE INDEX IF NOT EXISTS uq_customers_phone_digits
            ON customers ((regexp_replace(phone, '\\D', '', 'g')))
            WHERE regexp_replace(phone, '\\D', '', 'g') <> '';
        DROP INDEX IF EXISTS idx_customers_phone_digits;
    EXCEPTION WHEN unique_violation THEN
        RAISE WARNING 'customers: con so dien thoai trung, chua tao uq_customers_phone_digits';
        CREATE INDEX IF NOT EXISTS idx_customers_phone_digits
            ON customers ((regexp_replace(phone, '\\D', '', 'g')))
            WHERE regexp_replace(phone, '\\D', '', 'g') <> '';
    END;
    BEGIN
        CREATE UNIQUE INDEX IF NOT EXISTS uq_suppliers_tax_code
            ON suppliers ((BTRIM(tax_code)))
            WHERE BTRIM(tax_code) <> '';
    EXCEPTION WHEN unique_violation THEN
        RAISE WARNING 'suppliers: con ma so thue trung, chua tao uq_suppliers_tax_code';
    END;
END $$;
DROP INDEX IF EXISTS idx_customers_phone;

-- Phiên đăng nhập (chỉ lưu mã băm của token). Phiên quầy nằm ở nút chi nhánh, phiên quản trị và
-- khách hàng nằm ở trụ sở, nên API khởi động lại không làm mất phiên.
CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash VARCHAR(64) PRIMARY KEY,
    kind       VARCHAR(20) NOT NULL CHECK (kind IN ('pos', 'admin', 'customer')),
    payload    JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_expires ON auth_sessions (expires_at);
"""

HQ_COORDINATOR_SQL = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS idx_products_name_trgm ON products USING gin (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_products_sku_trgm ON products USING gin (sku gin_trgm_ops);

CREATE TABLE IF NOT EXISTS media_registry (
    sha256         VARCHAR(64) PRIMARY KEY,
    object_key     TEXT NOT NULL UNIQUE,
    mime_type      TEXT NOT NULL,
    size_bytes     BIGINT NOT NULL DEFAULT 0,
    ref_count      INT NOT NULL DEFAULT 0 CHECK (ref_count >= 0),
    entity_hint    TEXT,
    pending_delete BOOLEAN NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE media_registry ADD COLUMN IF NOT EXISTS pending_delete BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE media_registry ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
-- Drop redundant HASH index on media_registry(sha256): already covered by PRIMARY KEY (sha256)
DROP INDEX IF EXISTS idx_media_sha256_hash;

-- Single Source of Truth for entity <-> media object references (replaces manual ref_count drift)
CREATE TABLE IF NOT EXISTS media_links (
    sha256      VARCHAR(64) NOT NULL REFERENCES media_registry(sha256) ON DELETE CASCADE,
    entity_type VARCHAR(30) NOT NULL,
    entity_id   VARCHAR(60) NOT NULL,
    branch_id   INT NOT NULL DEFAULT 1 REFERENCES branches(branch_id),
    filename    TEXT NOT NULL DEFAULT '',
    caption     TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (sha256, entity_type, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_media_links_entity ON media_links (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_media_links_branch ON media_links (branch_id);

CREATE TABLE IF NOT EXISTS media_link_tags (
    sha256      VARCHAR(64) NOT NULL,
    entity_type VARCHAR(30) NOT NULL,
    entity_id   VARCHAR(60) NOT NULL,
    tag         TEXT NOT NULL CHECK (BTRIM(tag) <> '' AND tag = BTRIM(tag)),
    PRIMARY KEY (sha256, entity_type, entity_id, tag),
    FOREIGN KEY (sha256, entity_type, entity_id)
        REFERENCES media_links (sha256, entity_type, entity_id)
        ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_media_link_tags_tag ON media_link_tags (tag);

-- Transactional Outbox for reliable, idempotent PostgreSQL -> MongoDB / MinIO synchronization
CREATE TABLE IF NOT EXISTS media_sync_outbox (
    event_id     BIGSERIAL PRIMARY KEY,
    event_type   VARCHAR(40) NOT NULL,
    sha256       VARCHAR(64) NOT NULL,
    payload      JSONB NOT NULL DEFAULT '{}'::jsonb,
    status       VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    attempts     INT NOT NULL DEFAULT 0,
    last_error   TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_media_outbox_status ON media_sync_outbox (status, event_id);

CREATE TABLE IF NOT EXISTS transfers (
    transfer_id        VARCHAR(30) PRIMARY KEY,
    from_branch_id     INT NOT NULL,
    to_branch_id       INT NOT NULL,
    sku                VARCHAR(40) NOT NULL,
    qty                INT NOT NULL CHECK (qty > 0),
    time_label         TEXT,
    status             TEXT NOT NULL,
    note               TEXT,
    client_request_id  VARCHAR(80),
    source_debited     BOOLEAN NOT NULL DEFAULT FALSE,
    dest_credited      BOOLEAN NOT NULL DEFAULT FALSE,
    source_cleaned     BOOLEAN NOT NULL DEFAULT FALSE,
    last_error         TEXT,
    stuck_since        TIMESTAMPTZ,
    retry_count        INT NOT NULL DEFAULT 0,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS note TEXT;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(80);
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS source_debited BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS dest_credited BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS source_cleaned BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS last_error TEXT;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS stuck_since TIMESTAMPTZ;
ALTER TABLE transfers ADD COLUMN IF NOT EXISTS retry_count INT NOT NULL DEFAULT 0;

-- 1NF child table for serials attached to a stock transfer (replaces transfers.dispatched_serials JSONB array)
CREATE TABLE IF NOT EXISTS transfer_serials (
    transfer_id   VARCHAR(30) NOT NULL REFERENCES transfers (transfer_id) ON DELETE CASCADE,
    serial_number VARCHAR(60) NOT NULL,
    sku           VARCHAR(40) NOT NULL DEFAULT '',
    purchase_id   VARCHAR(30),
    PRIMARY KEY (transfer_id, serial_number)
);
CREATE INDEX IF NOT EXISTS idx_transfer_serials_sn ON transfer_serials (serial_number);
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'transfers' AND column_name = 'dispatched_serials'
    ) THEN
        INSERT INTO transfer_serials (transfer_id, serial_number, sku, purchase_id)
        SELECT
            t.transfer_id,
            BTRIM(COALESCE(elem->>'serial_number', elem #>> '{}', '')),
            COALESCE(NULLIF(BTRIM(elem->>'sku'), ''), t.sku),
            NULLIF(BTRIM(COALESCE(elem->>'purchase_id', '')), '')
        FROM transfers t,
             LATERAL jsonb_array_elements(COALESCE(t.dispatched_serials, '[]'::jsonb)) AS elem
        WHERE BTRIM(COALESCE(elem->>'serial_number', elem #>> '{}', '')) <> ''
        ON CONFLICT (transfer_id, serial_number) DO NOTHING;

        ALTER TABLE transfers DROP COLUMN dispatched_serials;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS idx_transfers_client_req_id
    ON transfers (client_request_id)
    WHERE client_request_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_transfers_status_updated
    ON transfers (status, updated_at DESC);

-- Global chain-wide uniqueness registries for sharded staff_id and serial_number
CREATE TABLE IF NOT EXISTS staff_registry (
    staff_id   VARCHAR(20) PRIMARY KEY,
    branch_id  INT NOT NULL REFERENCES branches (branch_id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_staff_registry_branch ON staff_registry (branch_id);

CREATE TABLE IF NOT EXISTS serial_registry (
    serial_number VARCHAR(60) PRIMARY KEY,
    branch_id     INT NOT NULL REFERENCES branches (branch_id),
    sku           VARCHAR(40) NOT NULL,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_serial_registry_branch_sku ON serial_registry (branch_id, sku);

-- Durable compensation/restock journal for website multi-branch orders (resumes automatically after API crash)
CREATE TABLE IF NOT EXISTS order_restock_journal (
    journal_id    BIGSERIAL PRIMARY KEY,
    order_id      VARCHAR(30) NOT NULL,
    branch_id     INT NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    qty           INT NOT NULL CHECK (qty > 0),
    reason        VARCHAR(40) NOT NULL,
    status        VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'DONE', 'FAILED')),
    attempts      INT NOT NULL DEFAULT 0,
    last_error    TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at  TIMESTAMPTZ,
    UNIQUE (order_id, branch_id, sku, reason)
);
CREATE INDEX IF NOT EXISTS idx_order_restock_journal_status
    ON order_restock_journal (status, journal_id);

CREATE TABLE IF NOT EXISTS cluster_meta (
    meta_key   TEXT PRIMARY KEY,
    meta_val   TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS staff_accounts (
    staff_id      VARCHAR(20) PRIMARY KEY,
    email         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Exactly-once receipt log for branch-to-HQ deferred synchronization (orders & warranty photos)
CREATE TABLE IF NOT EXISTS hq_branch_sync_receipts (
    idempotency_key VARCHAR(128) PRIMARY KEY,
    branch_id       INT NOT NULL,
    event_type      VARCHAR(40) NOT NULL,
    entity_id       VARCHAR(80) NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    received_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_hq_branch_sync_branch
    ON hq_branch_sync_receipts (branch_id, received_at DESC);

-- HQ read-only replica of branch warranty tickets so other branches can still look up
-- tickets (and their photos) via GET /api/warranty-lookup while the originating branch is offline.
CREATE TABLE IF NOT EXISTS hq_warranties (
    warranty_id   VARCHAR(30) PRIMARY KEY,
    branch_id     INT NOT NULL,
    branch_code   VARCHAR(15) NOT NULL,
    serial_number VARCHAR(60),
    sku           VARCHAR(40),
    order_id      VARCHAR(30),
    sold_date     TEXT,
    warranty_end  TEXT,
    customer_id   VARCHAR(20),
    issue         TEXT,
    received_date TEXT,
    status        TEXT,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE hq_warranties ADD COLUMN IF NOT EXISTS sold_on DATE GENERATED ALWAYS AS (fn_ngay_vn(sold_date)) STORED;
ALTER TABLE hq_warranties ADD COLUMN IF NOT EXISTS warranty_end_on DATE GENERATED ALWAYS AS (fn_ngay_vn(warranty_end)) STORED;
ALTER TABLE hq_warranties ADD COLUMN IF NOT EXISTS received_on DATE GENERATED ALWAYS AS (fn_ngay_vn(received_date)) STORED;
CREATE INDEX IF NOT EXISTS idx_hq_warranties_serial ON hq_warranties (UPPER(serial_number));
CREATE INDEX IF NOT EXISTS idx_hq_warranties_customer ON hq_warranties (customer_id);
CREATE INDEX IF NOT EXISTS idx_hq_warranties_branch ON hq_warranties (branch_id);

-- HQ read-only replica of branch warranty service history (mirrors shard warranty_history)
CREATE TABLE IF NOT EXISTS hq_warranty_history (
    warranty_id        VARCHAR(30) NOT NULL,
    entry_seq          INT NOT NULL CHECK (entry_seq > 0),
    branch_id          INT NOT NULL,
    service_id         VARCHAR(60),
    received_branch_id INT,
    status             TEXT NOT NULL,
    action             TEXT NOT NULL DEFAULT '',
    actor              TEXT NOT NULL DEFAULT '',
    note               TEXT NOT NULL DEFAULT '',
    diagnosis          TEXT NOT NULL DEFAULT '',
    cost_charged       NUMERIC(14,0) NOT NULL DEFAULT 0 CHECK (cost_charged >= 0),
    logged_at          TEXT NOT NULL DEFAULT '',
    return_date        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (warranty_id, entry_seq),
    FOREIGN KEY (warranty_id) REFERENCES hq_warranties (warranty_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_hq_warranty_history_branch
    ON hq_warranty_history (branch_id, warranty_id, entry_seq DESC);

CREATE SEQUENCE IF NOT EXISTS seq_transfer_id START WITH 100 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_customer_id START WITH 100 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_pc_sku_id START WITH 1000 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_warranty_id START WITH 100 INCREMENT BY 1;
"""


def shard_tables_sql(branch_id: int) -> str:
    return f"""
CREATE TABLE IF NOT EXISTS branch_inventory (
    branch_id   INT NOT NULL CHECK (branch_id = {branch_id}),
    sku         VARCHAR(40) NOT NULL,
    qty         INT NOT NULL DEFAULT 0 CHECK (qty >= 0),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, sku)
);

CREATE TABLE IF NOT EXISTS staff (
    branch_id   INT NOT NULL CHECK (branch_id = {branch_id}),
    staff_id    VARCHAR(20) NOT NULL,
    name        TEXT NOT NULL,
    email       TEXT,
    role_title  TEXT,
    rbac_role   VARCHAR(20) NOT NULL DEFAULT 'sales',
    shift       TEXT,
    performance TEXT,
    PRIMARY KEY (branch_id, staff_id)
);

CREATE TABLE IF NOT EXISTS orders (
    branch_id         INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id          VARCHAR(30) NOT NULL,
    customer_id       VARCHAR(20),
    customer_revision INT,
    delivery_address  TEXT,
    staff_id          VARCHAR(20),
    order_type        TEXT,
    payment_method    TEXT,
    order_date_label  TEXT,
    status            TEXT NOT NULL,
    total             NUMERIC(15,0) NOT NULL DEFAULT 0,
    source            TEXT NOT NULL DEFAULT 'pos',
    order_metadata    JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    client_request_id VARCHAR(80),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id),
    CONSTRAINT chk_orders_customer_rev CHECK (
        (customer_id IS NULL AND customer_revision IS NULL)
        OR (customer_id IS NOT NULL AND customer_revision IS NOT NULL AND customer_revision > 0)
    )
);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS customer_revision INT;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_address TEXT;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(80);
UPDATE orders SET customer_revision = 1 WHERE customer_id IS NOT NULL AND customer_revision IS NULL;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_orders_customer_rev' AND conrelid = 'orders'::regclass
    ) THEN
        ALTER TABLE orders ADD CONSTRAINT chk_orders_customer_rev CHECK (
            (customer_id IS NULL AND customer_revision IS NULL)
            OR (customer_id IS NOT NULL AND customer_revision IS NOT NULL AND customer_revision > 0)
        );
    END IF;
END $$;
ALTER TABLE orders DROP COLUMN IF EXISTS customer_name;
ALTER TABLE orders DROP COLUMN IF EXISTS phone;
ALTER TABLE orders DROP COLUMN IF EXISTS address;
ALTER TABLE orders DROP COLUMN IF EXISTS build_photos;
CREATE UNIQUE INDEX IF NOT EXISTS idx_shard_orders_client_req_id
    ON orders (branch_id, client_request_id)
    WHERE client_request_id IS NOT NULL;

CREATE SEQUENCE IF NOT EXISTS seq_order_id START WITH 1000 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_po_id START WITH 100 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_serial_id START WITH 1000 INCREMENT BY 1;

CREATE TABLE IF NOT EXISTS order_items (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id      VARCHAR(30) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    qty           INT NOT NULL CHECK (qty > 0),
    unit_price    NUMERIC(14,0) NOT NULL DEFAULT 0,
    item_snapshot JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    PRIMARY KEY (branch_id, order_id, sku),
    FOREIGN KEY (branch_id, order_id) REFERENCES orders (branch_id, order_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS order_build_photos (
    branch_id   INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id    VARCHAR(30) NOT NULL,
    photo_seq   INT NOT NULL CHECK (photo_seq > 0),
    photo_url   TEXT NOT NULL CHECK (BTRIM(photo_url) <> ''),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id, photo_seq),
    FOREIGN KEY (branch_id, order_id) REFERENCES orders (branch_id, order_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    po_id         VARCHAR(30) NOT NULL,
    supplier_id   VARCHAR(20),
    staff_id      VARCHAR(20),
    po_date_label TEXT,
    note          TEXT,
    PRIMARY KEY (branch_id, po_id)
);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    po_id         VARCHAR(30) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    qty           INT NOT NULL CHECK (qty > 0),
    unit_cost     NUMERIC(14,0) NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
    PRIMARY KEY (branch_id, po_id, sku),
    FOREIGN KEY (branch_id, po_id) REFERENCES purchase_orders (branch_id, po_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS serials (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    serial_number VARCHAR(60) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    status        VARCHAR(30) NOT NULL,
    purchase_id   VARCHAR(30),
    order_id      VARCHAR(30),
    PRIMARY KEY (branch_id, serial_number)
);
ALTER TABLE serials DROP COLUMN IF EXISTS sold_date;
ALTER TABLE serials DROP COLUMN IF EXISTS warranty_end;

CREATE TABLE IF NOT EXISTS warranties (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    warranty_id   VARCHAR(30) NOT NULL,
    serial_number VARCHAR(60),
    customer_id   VARCHAR(20),
    issue         TEXT,
    received_date TEXT,
    status        TEXT,
    PRIMARY KEY (branch_id, warranty_id)
);

CREATE TABLE IF NOT EXISTS warranty_history (
    branch_id          INT NOT NULL CHECK (branch_id = {branch_id}),
    warranty_id        VARCHAR(30) NOT NULL,
    entry_seq          INT NOT NULL CHECK (entry_seq > 0),
    service_id         VARCHAR(60),
    received_branch_id INT,
    status             TEXT NOT NULL,
    action             TEXT NOT NULL DEFAULT '',
    actor              TEXT NOT NULL DEFAULT '',
    note               TEXT NOT NULL DEFAULT '',
    diagnosis          TEXT NOT NULL DEFAULT '',
    cost_charged       NUMERIC(14,0) NOT NULL DEFAULT 0 CHECK (cost_charged >= 0),
    logged_at          TEXT NOT NULL DEFAULT '',
    return_date        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, warranty_id, entry_seq),
    FOREIGN KEY (branch_id, warranty_id) REFERENCES warranties (branch_id, warranty_id) ON DELETE CASCADE
);

-- Durable branch-side outbox for forwarding sales & warranty photos to HQ when HQ is unreachable
CREATE TABLE IF NOT EXISTS branch_hq_outbox (
    event_id        BIGSERIAL PRIMARY KEY,
    branch_id       INT NOT NULL CHECK (branch_id = {branch_id}),
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    event_type      VARCHAR(40) NOT NULL,
    entity_id       VARCHAR(80) NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    media_blob      BYTEA,
    status          VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    attempts        INT NOT NULL DEFAULT 0,
    last_error      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    synced_at       TIMESTAMPTZ
);

-- Exactly-once idempotency ledger for two-step stock transfers on this branch shard
CREATE TABLE IF NOT EXISTS branch_transfer_ops (
    branch_id      INT NOT NULL CHECK (branch_id = {branch_id}),
    transfer_id    VARCHAR(30) NOT NULL,
    op_type        VARCHAR(20) NOT NULL CHECK (op_type IN ('DISPATCH', 'RECEIVE', 'CANCEL_REFUND', 'DETACH_SERIALS')),
    sku            VARCHAR(40) NOT NULL,
    qty            INT NOT NULL CHECK (qty > 0),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, transfer_id, op_type)
);

-- 1NF child table for serials in branch_transfer_ops (replaces branch_transfer_ops.serials_json)
CREATE TABLE IF NOT EXISTS branch_transfer_op_serials (
    branch_id      INT NOT NULL CHECK (branch_id = {branch_id}),
    transfer_id    VARCHAR(30) NOT NULL,
    op_type        VARCHAR(20) NOT NULL,
    serial_number  VARCHAR(60) NOT NULL,
    sku            VARCHAR(40) NOT NULL DEFAULT '',
    purchase_id    VARCHAR(30),
    PRIMARY KEY (branch_id, transfer_id, op_type, serial_number),
    FOREIGN KEY (branch_id, transfer_id, op_type)
        REFERENCES branch_transfer_ops (branch_id, transfer_id, op_type)
        ON DELETE CASCADE
);
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'branch_transfer_ops' AND column_name = 'serials_json'
    ) THEN
        INSERT INTO branch_transfer_op_serials (branch_id, transfer_id, op_type, serial_number, sku, purchase_id)
        SELECT
            op.branch_id,
            op.transfer_id,
            op.op_type,
            BTRIM(COALESCE(elem->>'serial_number', elem #>> '{{}}', '')),
            COALESCE(NULLIF(BTRIM(elem->>'sku'), ''), op.sku),
            NULLIF(BTRIM(COALESCE(elem->>'purchase_id', '')), '')
        FROM branch_transfer_ops op,
             LATERAL jsonb_array_elements(COALESCE(op.serials_json, '[]'::jsonb)) AS elem
        WHERE BTRIM(COALESCE(elem->>'serial_number', elem #>> '{{}}', '')) <> ''
        ON CONFLICT (branch_id, transfer_id, op_type, serial_number) DO NOTHING;

        ALTER TABLE branch_transfer_ops DROP COLUMN serials_json;
    END IF;
END $$;

-- Branch-local staff credential cache (only this branch's staff) for Local Autonomy login when pg-hq is offline
CREATE TABLE IF NOT EXISTS branch_staff_accounts (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    staff_id      VARCHAR(20) NOT NULL,
    email         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, staff_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_branch_staff_accounts_email
    ON branch_staff_accounts (LOWER(email));

-- Drop redundant index on order_build_photos: already covered by PRIMARY KEY (branch_id, order_id, photo_seq)
DROP INDEX IF EXISTS idx_shard_order_build_photos_order;

CREATE UNIQUE INDEX IF NOT EXISTS uq_shard_staff_id ON staff (staff_id);

-- Cột kiểu DATE sinh từ nhãn ngày hiển thị, dùng để lọc và sắp xếp theo thời gian
ALTER TABLE orders ADD COLUMN IF NOT EXISTS ordered_on DATE GENERATED ALWAYS AS (fn_ngay_vn(order_date_label)) STORED;
ALTER TABLE purchase_orders ADD COLUMN IF NOT EXISTS ordered_on DATE GENERATED ALWAYS AS (fn_ngay_vn(po_date_label)) STORED;
ALTER TABLE warranties ADD COLUMN IF NOT EXISTS received_on DATE GENERATED ALWAYS AS (fn_ngay_vn(received_date)) STORED;

-- Nhật ký đơn website lấy hàng ở nhiều chi nhánh.
-- web_order_sagas nằm ở chi nhánh chính của đơn, web_order_holds nằm ở từng chi nhánh đã trừ kho.
-- Nhờ hai bảng này, API tắt giữa chừng thì lần chạy sau vẫn biết phải trả kho hay đã xong.
CREATE TABLE IF NOT EXISTS web_order_sagas (
    branch_id  INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id   VARCHAR(30) NOT NULL,
    state      VARCHAR(20) NOT NULL CHECK (state IN ('OPEN', 'COMMITTED', 'ABORTED', 'CANCELLED')),
    settled    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id)
);
CREATE INDEX IF NOT EXISTS idx_web_order_sagas_open ON web_order_sagas (updated_at) WHERE NOT settled;

CREATE TABLE IF NOT EXISTS web_order_holds (
    branch_id  INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id   VARCHAR(30) NOT NULL,
    sku        VARCHAR(40) NOT NULL,
    qty        INT NOT NULL CHECK (qty > 0),
    released   BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id, sku)
);

CREATE INDEX IF NOT EXISTS idx_shard_orders_status ON orders (branch_id, status);
CREATE INDEX IF NOT EXISTS idx_shard_orders_customer ON orders (customer_id, customer_revision);
-- Tra đơn của khách vãng lai theo số điện thoại
CREATE INDEX IF NOT EXISTS idx_shard_orders_guest_phone
    ON orders ((regexp_replace(order_metadata->>'guestPhone', '\\D', '', 'g')))
    WHERE order_metadata ? 'guestPhone';
CREATE INDEX IF NOT EXISTS idx_shard_inv_qty ON branch_inventory (branch_id, qty);
CREATE INDEX IF NOT EXISTS idx_shard_po_items_sku ON purchase_order_items (branch_id, sku);
CREATE INDEX IF NOT EXISTS idx_shard_serials_sku ON serials (sku, status);
CREATE INDEX IF NOT EXISTS idx_shard_serials_upper_sn ON serials (UPPER(serial_number));
CREATE INDEX IF NOT EXISTS idx_shard_serials_order ON serials (branch_id, order_id) WHERE order_id IS NOT NULL;
DROP INDEX IF EXISTS idx_shard_warranties_sn; -- mọi truy vấn đều so sánh UPPER(serial_number)
CREATE INDEX IF NOT EXISTS idx_shard_warranties_upper_sn ON warranties (UPPER(serial_number));
CREATE INDEX IF NOT EXISTS idx_shard_warranties_customer ON warranties (customer_id);
CREATE INDEX IF NOT EXISTS idx_shard_warranty_history_status ON warranty_history (branch_id, status);
CREATE INDEX IF NOT EXISTS idx_branch_hq_outbox_status ON branch_hq_outbox (status, event_id);
CREATE INDEX IF NOT EXISTS idx_branch_transfer_ops_tid ON branch_transfer_ops (transfer_id);
"""


FDW_PARENT_TABLES_SQL = """
CREATE EXTENSION IF NOT EXISTS postgres_fdw;

CREATE TABLE IF NOT EXISTS branch_inventory (
    branch_id   INT NOT NULL,
    sku         VARCHAR(40) NOT NULL,
    qty         INT NOT NULL DEFAULT 0,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS staff (
    branch_id   INT NOT NULL,
    staff_id    VARCHAR(20) NOT NULL,
    name        TEXT NOT NULL,
    email       TEXT,
    role_title  TEXT,
    rbac_role   VARCHAR(20) NOT NULL DEFAULT 'sales',
    shift       TEXT,
    performance TEXT
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS orders (
    branch_id         INT NOT NULL,
    order_id          VARCHAR(30) NOT NULL,
    customer_id       VARCHAR(20),
    customer_revision INT,
    delivery_address  TEXT,
    staff_id          VARCHAR(20),
    order_type        TEXT,
    payment_method    TEXT,
    order_date_label  TEXT,
    status            TEXT NOT NULL,
    total             NUMERIC(15,0) NOT NULL DEFAULT 0,
    source            TEXT NOT NULL DEFAULT 'pos',
    order_metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    client_request_id VARCHAR(80),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS order_items (
    branch_id     INT NOT NULL,
    order_id      VARCHAR(30) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    qty           INT NOT NULL,
    unit_price    NUMERIC(14,0) NOT NULL DEFAULT 0,
    item_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS order_build_photos (
    branch_id   INT NOT NULL,
    order_id    VARCHAR(30) NOT NULL,
    photo_seq   INT NOT NULL,
    photo_url   TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS purchase_orders (
    branch_id     INT NOT NULL,
    po_id         VARCHAR(30) NOT NULL,
    supplier_id   VARCHAR(20),
    staff_id      VARCHAR(20),
    po_date_label TEXT,
    note          TEXT
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    branch_id     INT NOT NULL,
    po_id         VARCHAR(30) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    qty           INT NOT NULL,
    unit_cost     NUMERIC(14,0) NOT NULL DEFAULT 0
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS serials (
    branch_id     INT NOT NULL,
    serial_number VARCHAR(60) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    status        VARCHAR(30) NOT NULL,
    purchase_id   VARCHAR(30),
    order_id      VARCHAR(30)
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS warranties (
    branch_id     INT NOT NULL,
    warranty_id   VARCHAR(30) NOT NULL,
    serial_number VARCHAR(60),
    customer_id   VARCHAR(20),
    issue         TEXT,
    received_date TEXT,
    status        TEXT
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS warranty_history (
    branch_id          INT NOT NULL,
    warranty_id        VARCHAR(30) NOT NULL,
    entry_seq          INT NOT NULL,
    service_id         VARCHAR(60),
    received_branch_id INT,
    status             TEXT NOT NULL,
    action             TEXT NOT NULL DEFAULT '',
    actor              TEXT NOT NULL DEFAULT '',
    note               TEXT NOT NULL DEFAULT '',
    diagnosis          TEXT NOT NULL DEFAULT '',
    cost_charged       NUMERIC(14,0) NOT NULL DEFAULT 0,
    logged_at          TEXT NOT NULL DEFAULT '',
    return_date        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY LIST (branch_id);
"""


def wait_for_nodes(timeout_sec: int = 12, allow_partial: bool = True):
    """Wait until pg-hq and branch shards are reachable using admin credentials.
    When allow_partial=True, unreachable remote shards (e.g. Machine B not started yet)
    are skipped after a short probe instead of blocking startup for 45 seconds."""
    dsns = [("pg-hq", get_hq_admin_dsn())] + [(n.service, get_branch_admin_dsn(n.branch_id)) for n in BRANCH_NODES]
    online = set()
    for name, dsn in dsns:
        per_node_deadline = time.time() + (timeout_sec if name == "pg-hq" else min(4, timeout_sec))
        while True:
            try:
                probe_dsn = {**dsn, "connect_timeout": 2}
                c = psycopg2.connect(**probe_dsn)
                c.close()
                online.add(name)
                break
            except Exception as exc:
                if time.time() > per_node_deadline:
                    if allow_partial:
                        print(f"[TechCore Bootstrap] Node {name} currently unreachable (partial startup): {exc}")
                        break
                    raise RuntimeError(f"Timed out waiting for node {name}: {exc}") from exc
                time.sleep(0.6)
    return online


def _hash_demo_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, 100_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def ensure_app_role(conn) -> None:
    """Idempotently create the least-privilege application role without changing existing passwords."""
    if not PG_APP_USER or PG_APP_USER == PG_ADMIN_USER:
        return
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (PG_APP_USER,))
        if not cur.fetchone():
            cur.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD %s "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(PG_APP_USER)),
                (PG_APP_PASS,),
            )
        else:
            # Ensure least-privilege flags without touching the existing password
            cur.execute(
                sql.SQL(
                    "ALTER ROLE {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(PG_APP_USER))
            )


def grant_hq_app_privileges(conn) -> None:
    """Idempotently apply least-privilege GRANTs on pg-hq for PG_APP_USER."""
    if not PG_APP_USER or PG_APP_USER == PG_ADMIN_USER:
        return
    role_id = sql.Identifier(PG_APP_USER)
    db_id = sql.Identifier(PG_DB)
    with conn.cursor() as cur:
        cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db_id, role_id))
        cur.execute(sql.SQL("REVOKE CREATE ON SCHEMA public FROM {}").format(role_id))
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role_id))

        # Reset table grants so any over-broad previous grants are tightened cleanly
        cur.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(role_id))
        cur.execute(sql.SQL("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}").format(role_id))

        table_grants = {
            "branches": "SELECT, INSERT, UPDATE",
            "suppliers": "SELECT, INSERT, UPDATE, DELETE",
            "customers": "SELECT, INSERT, UPDATE, DELETE",
            "customer_history": "SELECT, INSERT",
            "products": "SELECT, INSERT, UPDATE",
            "product_media_blobs": "SELECT, INSERT, UPDATE, DELETE",
            "rbac_perms": "SELECT, UPDATE",
            "transfers": "SELECT, INSERT, UPDATE",
            "transfer_serials": "SELECT, INSERT, UPDATE, DELETE",
            "staff_registry": "SELECT, INSERT, UPDATE, DELETE",
            "serial_registry": "SELECT, INSERT, UPDATE, DELETE",
            "order_restock_journal": "SELECT, INSERT, UPDATE",
            "auth_sessions": "SELECT, INSERT, UPDATE, DELETE",
            "staff_accounts": "SELECT, INSERT, UPDATE",
            "media_registry": "SELECT, INSERT, UPDATE, DELETE",
            "media_links": "SELECT, INSERT, UPDATE, DELETE",
            "media_link_tags": "SELECT, INSERT, DELETE",
            "media_sync_outbox": "SELECT, INSERT, UPDATE",
            "hq_branch_sync_receipts": "SELECT, INSERT",
            "hq_warranties": "SELECT, INSERT, UPDATE, DELETE",
            "hq_warranty_history": "SELECT, INSERT",
            "hq_audit_logs": "SELECT, INSERT",
            "cluster_meta": "SELECT",
            # Partitioned FDW parent tables (read-only analytics & EXPLAIN from pg-hq)
            "branch_inventory": "SELECT",
            "staff": "SELECT",
            "orders": "SELECT",
            "order_items": "SELECT",
            "order_build_photos": "SELECT",
            "purchase_orders": "SELECT",
            "purchase_order_items": "SELECT",
            "serials": "SELECT",
            "warranties": "SELECT",
            "warranty_history": "SELECT",
        }
        for tbl, privs in table_grants.items():
            cur.execute(
                sql.SQL(f"GRANT {privs} ON TABLE {{}} TO {{}}").format(
                    sql.Identifier(tbl), role_id
                )
            )

        for node in BRANCH_NODES:
            srv_name = f"srv_cn{node.branch_id}"
            cur.execute(
                sql.SQL("GRANT USAGE ON FOREIGN SERVER {} TO {}").format(
                    sql.Identifier(srv_name), role_id
                )
            )
            for tbl in (
                "branch_inventory",
                "staff",
                "orders",
                "order_items",
                "order_build_photos",
                "purchase_orders",
                "purchase_order_items",
                "serials",
                "warranties",
                "warranty_history",
            ):
                part_name = f"{tbl}_cn{node.branch_id}"
                cur.execute(
                    sql.SQL("GRANT SELECT ON TABLE {} TO {}").format(
                        sql.Identifier(part_name), role_id
                    )
                )

        cur.execute(sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(role_id))
        cur.execute(sql.SQL("GRANT EXECUTE ON ALL PROCEDURES IN SCHEMA public TO {}").format(role_id))
        cur.execute(sql.SQL("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO {}").format(role_id))


def grant_shard_app_privileges(conn) -> None:
    """Idempotently apply least-privilege GRANTs on a branch shard for PG_APP_USER."""
    if not PG_APP_USER or PG_APP_USER == PG_ADMIN_USER:
        return
    role_id = sql.Identifier(PG_APP_USER)
    db_id = sql.Identifier(PG_DB)
    with conn.cursor() as cur:
        cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db_id, role_id))
        cur.execute(sql.SQL("REVOKE CREATE ON SCHEMA public FROM {}").format(role_id))
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role_id))

        cur.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(role_id))
        cur.execute(sql.SQL("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}").format(role_id))

        table_grants = {
            # Replicated global catalogs are read-only on shards
            "branches": "SELECT",
            "suppliers": "SELECT",
            "customers": "SELECT",
            "customer_history": "SELECT",
            "products": "SELECT",
            "product_media_blobs": "SELECT",
            "rbac_perms": "SELECT",
            # Branch-local operational tables
            "branch_inventory": "SELECT, INSERT, UPDATE, DELETE",
            "staff": "SELECT, INSERT, UPDATE, DELETE",
            "branch_staff_accounts": "SELECT, INSERT, UPDATE, DELETE",
            "orders": "SELECT, INSERT, UPDATE",
            "order_items": "SELECT, INSERT, UPDATE",
            "order_build_photos": "SELECT, INSERT, DELETE",
            "purchase_orders": "SELECT, INSERT",
            "purchase_order_items": "SELECT, INSERT",
            "serials": "SELECT, INSERT, UPDATE, DELETE",
            "warranties": "SELECT, INSERT, UPDATE, DELETE",
            "warranty_history": "SELECT, INSERT",
            "branch_hq_outbox": "SELECT, INSERT, UPDATE",
            "branch_transfer_ops": "SELECT, INSERT, UPDATE",
            "branch_transfer_op_serials": "SELECT, INSERT, UPDATE, DELETE",
            "web_order_sagas": "SELECT, INSERT, UPDATE",
            "web_order_holds": "SELECT, INSERT, UPDATE",
            "auth_sessions": "SELECT, INSERT, UPDATE, DELETE",
            "shard_audit_logs": "SELECT, INSERT",
        }
        for tbl, privs in table_grants.items():
            cur.execute(
                sql.SQL(f"GRANT {privs} ON TABLE {{}} TO {{}}").format(
                    sql.Identifier(tbl), role_id
                )
            )

        cur.execute(sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(role_id))
        cur.execute(sql.SQL("GRANT EXECUTE ON ALL PROCEDURES IN SCHEMA public TO {}").format(role_id))
        cur.execute(sql.SQL("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO {}").format(role_id))


def seed_demo_pos_accounts(conn, force: bool = False):
    """Idempotently seed demo admin & POS staff accounts without overwriting existing passwords."""
    if force:
        execute(conn, "TRUNCATE TABLE staff_accounts")

    accounts_to_seed = [
        (
            str(seed_data.DEMO_ADMIN_ACCOUNT["staffId"]).strip(),
            str(seed_data.DEMO_ADMIN_ACCOUNT["email"]).strip().lower(),
            seed_data.DEMO_ADMIN_PASSWORD,
        ),
        *[
            (
                str(acc["staffId"]).strip(),
                str(acc["email"]).strip().lower(),
                seed_data.DEMO_POS_STAFF_PASSWORD,
            )
            for acc in seed_data.DEMO_POS_STAFF_ACCOUNTS
        ],
    ]
    for staff_id, email, pw in accounts_to_seed:
        existing = fetch_one(conn, "SELECT 1 AS ok FROM staff_accounts WHERE staff_id = %s", (staff_id,))
        if existing:
            continue
        pw_hash = _hash_demo_password(pw)
        execute(
            conn,
            """
            INSERT INTO staff_accounts (staff_id, email, password_hash, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT DO NOTHING
            """,
            (staff_id, email, pw_hash),
        )


def seed_demo_customer_passwords(conn):
    """Idempotently seed a demo password hash for seeded customers that have no password_hash yet."""
    seeded_ids = [c["id"] for c in seed_data.CUSTOMERS]
    pw = seed_data.DEMO_CUSTOMER_PASSWORD
    for cid in seeded_ids:
        row = fetch_one(conn, "SELECT password_hash FROM customers WHERE customer_id = %s", (cid,))
        if not row or (row.get("password_hash") or "").strip():
            continue
        execute(
            conn,
            """
            UPDATE customers
            SET password_hash = %s
            WHERE customer_id = %s AND COALESCE(TRIM(password_hash), '') = ''
            """,
            (_hash_demo_password(pw), cid),
        )


def _backfill_product_specs_jsonb(conn):
    for sku, attrs in seed_data.PRODUCT_SPECS_JSONB.items():
        execute(
            conn,
            "UPDATE products SET specifications = COALESCE(specifications, '{}'::jsonb) || %s::jsonb WHERE sku = %s",
            (json.dumps(attrs), sku),
        )


def _seed_hq_warranties(conn):
    serial_meta = {
        str(s.get("serial") or "").strip().upper(): s
        for s in seed_data.SERIALS
        if s.get("serial")
    }
    orders_meta = {
        str(o.get("id") or "").strip(): o
        for o in seed_data.ORDERS
        if o.get("id")
    }
    prod_warranty_meta = {
        str(p.get("sku") or "").strip(): int(p.get("warranty") or 36)
        for p in seed_data.PRODUCTS
        if p.get("sku")
    }
    for w in seed_data.WARRANTIES:
        bcode = str(w.get("branch") or "HCM01").strip().upper()
        bid = CODE_TO_BRANCH_ID.get(bcode, 1)
        sn = str(w.get("serial") or "").strip()
        sinfo = serial_meta.get(sn.upper()) or {}
        oid = sinfo.get("orderId")
        oinfo = orders_meta.get(str(oid).strip()) or {} if oid else {}
        sku = sinfo.get("sku")
        w_months = prod_warranty_meta.get(str(sku or "").strip(), 36)
        sold_date, warranty_end = derive_serial_warranty_dates(
            oid,
            oinfo.get("date"),
            None,
            w_months,
        )
        execute(
            conn,
            """
            INSERT INTO hq_warranties (
                warranty_id, branch_id, branch_code, serial_number, sku, order_id,
                sold_date, warranty_end, customer_id, issue, received_date, status, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (warranty_id) DO UPDATE SET
              sku = EXCLUDED.sku,
              order_id = EXCLUDED.order_id,
              sold_date = EXCLUDED.sold_date,
              warranty_end = EXCLUDED.warranty_end,
              updated_at = NOW()
            """,
            (
                w["id"],
                bid,
                bcode,
                sn,
                sku,
                oid,
                sold_date,
                warranty_end,
                w.get("customerId"),
                w.get("issue") or "",
                w.get("receivedDate") or "",
                w.get("status") or "Đang kiểm tra",
            ),
        )
    seeded_wids = {w["id"] for w in seed_data.WARRANTIES}
    for wid in seeded_wids:
        has_hist = fetch_one(conn, "SELECT 1 AS ok FROM hq_warranty_history WHERE warranty_id = %s LIMIT 1", (wid,))
        if has_hist:
            continue
        for h in seed_data.WARRANTY_HISTORY:
            if h["warrantyId"] != wid:
                continue
            bcode = str(h.get("branch") or "HCM01").strip().upper()
            bid = CODE_TO_BRANCH_ID.get(bcode, 1)
            execute(
                conn,
                """
                INSERT INTO hq_warranty_history (
                    warranty_id, entry_seq, branch_id, service_id, received_branch_id,
                    status, action, actor, note, diagnosis, cost_charged, logged_at, return_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (warranty_id, entry_seq) DO NOTHING
                """,
                (
                    wid,
                    int(h["entrySeq"]),
                    bid,
                    h.get("serviceId"),
                    bid,
                    h.get("status") or "Đang kiểm tra",
                    h.get("action") or "",
                    h.get("actor") or "",
                    h.get("note") or "",
                    h.get("diagnosis") or "",
                    int(h.get("costCharged") or 0),
                    h.get("loggedAt") or "",
                    h.get("returnDate"),
                ),
            )


def _ensure_customer_history_seeded(conn):
    """Idempotently ensure every row in `customers` has a matching snapshot in `customer_history`."""
    execute(
        conn,
        """
        INSERT INTO customer_history (
            customer_id, revision, name, phone, email, province, address, tier, recorded_at
        )
        SELECT
            c.customer_id,
            GREATEST(1, COALESCE(c.current_revision, 1)),
            c.name,
            c.phone,
            COALESCE(c.email, ''),
            COALESCE(c.province, ''),
            COALESCE(c.address, ''),
            COALESCE(c.tier, 'Thành viên'),
            COALESCE(c.created_at, NOW())
        FROM customers c
        ON CONFLICT (customer_id, revision) DO NOTHING
        """,
    )


def seed_global_hq(conn, force: bool = False):
    meta = fetch_one(conn, "SELECT meta_val FROM cluster_meta WHERE meta_key = 'seeded_v1'")
    if meta and not force:
        _backfill_product_specs_jsonb(conn)
        _seed_hq_warranties(conn)
        meta_v2 = fetch_one(conn, "SELECT meta_val FROM cluster_meta WHERE meta_key = 'seeded_v2_demo'")
        if not meta_v2:
            for c in seed_data.CUSTOMERS:
                execute(
                    conn,
                    """
                    INSERT INTO customers (customer_id, name, phone, email, address, tier)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (customer_id) DO NOTHING
                    """,
                    (c["id"], c["name"], c["phone"], c.get("email"), c.get("address", ""), c.get("tier", "Thành viên")),
                )
            for t in seed_data.TRANSFERS:
                execute(
                    conn,
                    """
                    INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, time_label, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (transfer_id) DO NOTHING
                    """,
                    (t["id"], CODE_TO_BRANCH_ID[t["from"]], CODE_TO_BRANCH_ID[t["to"]], t["sku"], t["qty"], t["time"], t["status"]),
                )
            execute(
                conn,
                "INSERT INTO cluster_meta (meta_key, meta_val) VALUES ('seeded_v2_demo', '1') ON CONFLICT (meta_key) DO UPDATE SET meta_val = '1', updated_at = NOW()",
            )
        _ensure_customer_history_seeded(conn)
        execute(
            conn,
            "UPDATE transfers SET source_debited = TRUE WHERE status IN ('Đang vận chuyển', 'Đã nhập kho') AND NOT source_debited",
        )
        execute(
            conn,
            "UPDATE transfers SET dest_credited = TRUE, source_cleaned = TRUE WHERE status = 'Đã nhập kho' AND (NOT dest_credited OR NOT source_cleaned)",
        )
        return

    if force:
        execute(
            conn,
            "TRUNCATE TABLE media_sync_outbox, media_link_tags, media_links, media_registry, "
            "hq_warranty_history, hq_warranties, hq_branch_sync_receipts, transfer_serials, transfers, staff_registry, serial_registry, rbac_perms, products, customer_history, customers, suppliers, branches "
            "RESTART IDENTITY",
        )

    for idx, b in enumerate(seed_data.BRANCHES, start=1):
        execute(
            conn,
            """
            INSERT INTO branches (branch_id, branch_code, code_id, name, address, manager, staff_count, target, status, hotline)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (branch_id) DO UPDATE SET
              name = EXCLUDED.name, address = EXCLUDED.address, manager = EXCLUDED.manager,
              staff_count = EXCLUDED.staff_count, target = EXCLUDED.target, status = EXCLUDED.status, hotline = EXCLUDED.hotline
            """,
            (idx, b["code"], b["id"], b["name"], b["address"], b["manager"], b["staffCount"], b["target"], b["status"], b.get("hotline")),
        )

    for s in seed_data.SUPPLIERS:
        execute(
            conn,
            """
            INSERT INTO suppliers (supplier_id, name, tax_code, phone, email, address)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (supplier_id) DO UPDATE SET
              name = EXCLUDED.name, tax_code = EXCLUDED.tax_code, phone = EXCLUDED.phone,
              email = EXCLUDED.email, address = EXCLUDED.address
            """,
            (s["id"], s["name"], s["taxCode"], s["phone"], s.get("email"), s.get("address")),
        )

    for c in seed_data.CUSTOMERS:
        execute(
            conn,
            """
            INSERT INTO customers (customer_id, name, phone, email, address, tier)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (customer_id) DO UPDATE SET
              name = EXCLUDED.name, phone = EXCLUDED.phone, email = EXCLUDED.email,
              address = EXCLUDED.address, tier = EXCLUDED.tier
            """,
            (c["id"], c["name"], c["phone"], c.get("email"), c.get("address", ""), c.get("tier", "Thành viên")),
        )

    for p in seed_data.PRODUCTS:
        media = {"image": p.get("image"), "gallery": p.get("gallery") or []}
        specs = {
            "segment": p.get("segment", p["category"]),
            "section": p.get("section", "component"),
            "pcCat": p.get("pcCat"),
            "chipSpecs": p.get("chipSpecs"),
            "isCustom": bool(p.get("isCustom", False)),
            **(seed_data.PRODUCT_SPECS_JSONB.get(p["sku"]) or {}),
        }
        execute(
            conn,
            """
            INSERT INTO products (sku, name, category, brand, price, old_price, warranty, min_stock, image, media, specifications, is_deleted)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, FALSE)
            ON CONFLICT (sku) DO UPDATE SET
              name = EXCLUDED.name, category = EXCLUDED.category, brand = EXCLUDED.brand,
              price = EXCLUDED.price, old_price = EXCLUDED.old_price, warranty = EXCLUDED.warranty,
              min_stock = EXCLUDED.min_stock, image = EXCLUDED.image, media = EXCLUDED.media,
              specifications = EXCLUDED.specifications, is_deleted = FALSE
            """,
            (
                p["sku"], p["name"], p["category"], p["brand"], p["price"],
                p.get("oldPrice"), p.get("warranty", 36), p.get("minStock", 4),
                p.get("image"), json.dumps(media), json.dumps(specs),
            ),
        )

    for r in seed_data.RBAC_PERMS:
        execute(
            conn,
            """
            INSERT INTO rbac_perms (perm_id, tab, title, description, admin_allowed, sales_allowed, tech_allowed)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (perm_id) DO UPDATE SET
              sales_allowed = EXCLUDED.sales_allowed, tech_allowed = EXCLUDED.tech_allowed
            """,
            (r["id"], r["tab"], r["title"], r["desc"], r["admin"], r["sales"], r["tech"]),
        )

    for t in seed_data.TRANSFERS:
        src_debited = t["status"] in ("Đang vận chuyển", "Đã nhập kho")
        dst_credited = t["status"] == "Đã nhập kho"
        execute(
            conn,
            """
            INSERT INTO transfers (
                transfer_id, from_branch_id, to_branch_id, sku, qty, time_label, status,
                source_debited, dest_credited, source_cleaned
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (transfer_id) DO UPDATE SET
              status = EXCLUDED.status,
              source_debited = EXCLUDED.source_debited,
              dest_credited = EXCLUDED.dest_credited,
              source_cleaned = EXCLUDED.source_cleaned
            """,
            (
                t["id"], CODE_TO_BRANCH_ID[t["from"]], CODE_TO_BRANCH_ID[t["to"]],
                t["sku"], t["qty"], t["time"], t["status"],
                src_debited, dst_credited, dst_credited,
            ),
        )

    _seed_hq_warranties(conn)

    execute(
        conn,
        "INSERT INTO cluster_meta (meta_key, meta_val) VALUES ('seeded_v1', '1') ON CONFLICT (meta_key) DO UPDATE SET meta_val = '1', updated_at = NOW()",
    )


def _ensure_media_links_branch_fk(conn) -> bool:
    """Idempotently attach FK media_links(branch_id) -> branches(branch_id) when all rows reference valid branches."""
    has_fk = fetch_one(
        conn,
        """
        SELECT 1 AS ok
        FROM pg_constraint c
        JOIN pg_class rel ON rel.oid = c.conrelid
        JOIN pg_class frel ON frel.oid = c.confrelid
        WHERE c.contype = 'f'
          AND rel.relname = 'media_links'
          AND frel.relname = 'branches'
        """,
    )
    if has_fk:
        return True

    orphan_row = fetch_one(
        conn,
        """
        SELECT COUNT(*) AS cnt
        FROM media_links ml
        LEFT JOIN branches b ON b.branch_id = ml.branch_id
        WHERE b.branch_id IS NULL
        """,
    )
    if int((orphan_row or {}).get("cnt") or 0) > 0:
        return False

    execute(
        conn,
        """
        ALTER TABLE media_links
        ADD CONSTRAINT fk_media_links_branch
        FOREIGN KEY (branch_id) REFERENCES branches (branch_id)
        """,
    )
    return True


def migrate_media_links_hq(conn) -> dict:
    """
    Idempotently normalize `media_links` on pg-hq:
    1. Remove redundant `media_links.branch_code` (derived from `branch_id` -> `branches.code_id`),
       backfilling `branch_id` from `branch_code` where possible and only dropping `branch_code`
       after verifying every row maps cleanly to `branches`.
    2. Copy legacy `media_links.tags` (JSONB array) into `media_link_tags` and only drop `tags`
       after verifying every tag copied accurately with zero mismatches or unparseable rows.
    """
    col_rows = fetch_one(
        conn,
        """
        SELECT
            EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'media_links' AND column_name = 'branch_code'
            ) AS has_branch_code,
            EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'media_links' AND column_name = 'tags'
            ) AS has_tags
        """,
    ) or {}
    has_branch_code = bool(col_rows.get("has_branch_code"))
    has_tags = bool(col_rows.get("has_tags"))

    if not has_branch_code and not has_tags:
        _ensure_media_links_branch_fk(conn)
        return {
            "alreadyMigrated": True,
            "branchRepaired": 0,
            "branchMismatched": 0,
            "branchVerified": True,
            "droppedBranchCode": False,
            "copiedTags": 0,
            "expectedTags": 0,
            "tagMismatched": 0,
            "tagUnparseable": 0,
            "tagsVerified": True,
            "droppedTags": False,
            "verified": True,
            "dropped": False,
        }

    branch_repaired = 0
    branch_mismatched = 0
    branch_verified = True
    dropped_branch_code = False

    if has_branch_code:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE media_links ml
                SET branch_id = b.branch_id
                FROM branches b
                WHERE (
                    UPPER(BTRIM(COALESCE(ml.branch_code, ''))) = UPPER(b.code_id)
                    OR UPPER(BTRIM(COALESCE(ml.branch_code, ''))) = UPPER(b.branch_code)
                )
                  AND ml.branch_id IS DISTINCT FROM b.branch_id
                """
            )
            branch_repaired = max(0, int(cur.rowcount or 0))

        b_verify = fetch_one(
            conn,
            """
            SELECT COUNT(*) AS mismatched
            FROM media_links ml
            LEFT JOIN branches b ON b.branch_id = ml.branch_id
            WHERE b.branch_id IS NULL
               OR (
                   BTRIM(COALESCE(ml.branch_code, '')) <> ''
                   AND UPPER(BTRIM(ml.branch_code)) <> UPPER(b.code_id)
                   AND UPPER(BTRIM(ml.branch_code)) <> UPPER(b.branch_code)
               )
            """,
        )
        branch_mismatched = int((b_verify or {}).get("mismatched") or 0)
        branch_verified = branch_mismatched == 0
        if branch_verified:
            _ensure_media_links_branch_fk(conn)
            execute(conn, "ALTER TABLE media_links DROP COLUMN branch_code")
            dropped_branch_code = True
        else:
            print(
                f"[TechCore Migration Warning] Keeping media_links.branch_code on pg-hq: "
                f"verification failed (branch_mismatched={branch_mismatched})"
            )
    else:
        _ensure_media_links_branch_fk(conn)

    copied_tags = 0
    expected_tags = 0
    tag_mismatched = 0
    tag_unparseable = 0
    tags_verified = True
    dropped_tags = False

    if has_tags:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag)
                SELECT DISTINCT
                    ml.sha256,
                    ml.entity_type,
                    ml.entity_id,
                    LOWER(BTRIM(elem #>> '{}')) AS tag
                FROM media_links ml
                CROSS JOIN LATERAL jsonb_array_elements(
                    CASE WHEN jsonb_typeof(ml.tags) = 'array' THEN ml.tags ELSE '[]'::jsonb END
                ) AS elem
                WHERE jsonb_typeof(elem) = 'string'
                  AND BTRIM(elem #>> '{}') <> ''
                ON CONFLICT (sha256, entity_type, entity_id, tag) DO NOTHING
                """
            )
            copied_tags = max(0, int(cur.rowcount or 0))

        unparseable_row = fetch_one(
            conn,
            """
            SELECT COUNT(*) AS unparseable
            FROM media_links ml
            WHERE ml.tags IS NOT NULL
              AND ml.tags <> '[]'::jsonb
              AND (
                  jsonb_typeof(ml.tags) <> 'array'
                  OR EXISTS (
                      SELECT 1
                      FROM jsonb_array_elements(ml.tags) AS elem
                      WHERE jsonb_typeof(elem) <> 'string'
                  )
              )
            """,
        )
        tag_unparseable = int((unparseable_row or {}).get("unparseable") or 0)

        t_verify = fetch_one(
            conn,
            """
            WITH expected AS (
                SELECT DISTINCT
                    ml.sha256,
                    ml.entity_type,
                    ml.entity_id,
                    LOWER(BTRIM(elem #>> '{}')) AS tag
                FROM media_links ml
                CROSS JOIN LATERAL jsonb_array_elements(
                    CASE WHEN jsonb_typeof(ml.tags) = 'array' THEN ml.tags ELSE '[]'::jsonb END
                ) AS elem
                WHERE jsonb_typeof(elem) = 'string'
                  AND BTRIM(elem #>> '{}') <> ''
            )
            SELECT
                (SELECT COUNT(*) FROM expected) AS expected_rows,
                COUNT(*) AS mismatched
            FROM expected e
            FULL OUTER JOIN media_link_tags mlt
              ON mlt.sha256 = e.sha256
             AND mlt.entity_type = e.entity_type
             AND mlt.entity_id = e.entity_id
             AND mlt.tag = e.tag
            WHERE e.tag IS NULL OR mlt.tag IS NULL
            """,
        )
        expected_tags = int((t_verify or {}).get("expected_rows") or 0)
        tag_mismatched = int((t_verify or {}).get("mismatched") or 0)
        tags_verified = (tag_mismatched == 0) and (tag_unparseable == 0)

        if tags_verified:
            execute(conn, "ALTER TABLE media_links DROP COLUMN tags")
            dropped_tags = True
        else:
            print(
                f"[TechCore Migration Warning] Keeping media_links.tags on pg-hq: "
                f"verification failed (tag_mismatched={tag_mismatched}, tag_unparseable={tag_unparseable})"
            )

    return {
        "alreadyMigrated": False,
        "branchRepaired": branch_repaired,
        "branchMismatched": branch_mismatched,
        "branchVerified": branch_verified,
        "droppedBranchCode": dropped_branch_code,
        "copiedTags": copied_tags,
        "expectedTags": expected_tags,
        "tagMismatched": tag_mismatched,
        "tagUnparseable": tag_unparseable,
        "tagsVerified": tags_verified,
        "droppedTags": dropped_tags,
        "verified": branch_verified and tags_verified,
        "dropped": (dropped_branch_code or not has_branch_code) and (dropped_tags or not has_tags),
    }


def ensure_unique_index(conn, table: str, index_name: str, expr: str, where: str = "") -> bool:
    """
    Tạo chỉ mục duy nhất nếu dữ liệu hiện có không trùng. Nếu còn dòng trùng thì giữ nguyên dữ liệu,
    in cảnh báo và thử lại ở lần khởi động sau (gộp khách trùng: python -m backend.maintenance).
    """
    if fetch_one(conn, "SELECT 1 AS ok FROM pg_indexes WHERE indexname = %s", (index_name,)):
        return True
    where_sql = f"WHERE {where}" if where else ""
    dup = fetch_one(
        conn,
        f"SELECT COUNT(*) AS c FROM (SELECT 1 FROM {table} {where_sql} GROUP BY {expr} HAVING COUNT(*) > 1) d",
    )
    dup_groups = int((dup or {}).get("c") or 0)
    if dup_groups:
        print(f"[TechToYou Bootstrap] Chưa tạo được {index_name}: bảng {table} còn {dup_groups} nhóm giá trị trùng.")
        return False
    execute(conn, f"CREATE UNIQUE INDEX {index_name} ON {table} ({expr}) {where_sql}")
    return True


def ensure_hq_unique_constraints(conn) -> dict:
    """Ràng buộc duy nhất trên toàn chuỗi, đặt tại bảng gốc ở trụ sở."""
    return {
        "customerPhone": ensure_unique_index(
            conn, "customers", "uq_customers_phone_digits", PHONE_NORM_SQL, PHONE_NORM_VALID_SQL
        ),
        "supplierTax": ensure_unique_index(
            conn, "suppliers", "uq_suppliers_tax_code", "(BTRIM(tax_code))", "BTRIM(tax_code) <> ''"
        ),
        "staffAccountEmail": ensure_unique_index(
            conn, "staff_accounts", "uq_staff_accounts_email", "LOWER(email)", "email <> ''"
        ),
        "serial": ensure_unique_index(conn, "serial_registry", "uq_serial_registry_upper", "UPPER(serial_number)"),
    }


def _subscription_conninfo() -> str:
    hq_repl_host, hq_repl_port = get_hq_replication_target()
    return f"host={hq_repl_host} port={hq_repl_port} dbname={PG_DB} user={PG_ADMIN_USER} password={PG_ADMIN_PASS}"


def recover_lost_subscriptions() -> int:
    """Kiểm tra mọi chi nhánh, gọi định kỳ từ luồng nền. Chi nhánh đang mất liên lạc thì bỏ qua, lần sau làm tiếp."""
    fixed = 0
    for node in BRANCH_NODES:
        try:
            fixed += recover_lost_subscription(node, _subscription_conninfo())
        except psycopg2.Error as exc:
            print(f"[TechToYou] Chưa chép lại được danh mục cho {node.service}: {exc}")
    return fixed


def recover_lost_subscription(node, sub_conninfo: str) -> bool:
    """
    max_slot_wal_keep_size giới hạn dung lượng WAL trụ sở giữ cho mỗi chi nhánh. Chi nhánh ngừng quá lâu
    thì slot bị hủy; hàm này tạo lại đăng ký và chép lại danh mục. Danh mục cũ chỉ bị thay sau khi
    slot mới đã sẵn sàng, trong cùng một giao dịch, nên việc bán hàng không bị ngắt.
    """
    slot = f"slot_cn{node.branch_id}_global"
    with connect_hq_admin() as hq:
        # Khóa tới hết hàm: backend trụ sở và backend chi nhánh không cùng sửa một slot
        if not fetch_one(hq, "SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS ok", (slot,))["ok"]:
            return False
        return _recover_lost_subscription_locked(hq, node, slot, sub_conninfo)


def _recover_lost_subscription_locked(lock_conn, node, slot: str, sub_conninfo: str) -> bool:
    st = fetch_one(lock_conn, "SELECT wal_status FROM pg_replication_slots WHERE slot_name = %s", (slot,))
    with connect_branch_admin(node.branch_id) as cn:
        has_sub = fetch_one(cn, "SELECT 1 AS ok FROM pg_subscription WHERE subname = 'sub_global_catalog'")
        has_data = bool(
            fetch_one(cn, "SELECT to_regclass('public.products') IS NOT NULL AS ok")["ok"]
            and fetch_one(cn, "SELECT 1 AS ok FROM products LIMIT 1")
        )
    lost = bool(st and st.get("wal_status") == "lost")
    # Đã có danh mục mà không còn đăng ký: lần chép lại trước bị ngắt giữa chừng
    interrupted = not has_sub and has_data
    if not lost and not interrupted:
        return False
    print(f"[TechToYou Bootstrap] {slot} đã bị hủy do quá hạn mức WAL, đang chép lại danh mục cho {node.service}.")
    if has_sub:
        with connect_branch_admin(node.branch_id, autocommit=True) as cn:
            execute(cn, "ALTER SUBSCRIPTION sub_global_catalog DISABLE")
            execute(cn, "ALTER SUBSCRIPTION sub_global_catalog SET (slot_name = NONE)")
            execute(cn, "DROP SUBSCRIPTION sub_global_catalog")
    with connect_hq_admin(autocommit=True) as hq:
        execute(
            hq,
            "SELECT pg_drop_replication_slot(slot_name) FROM pg_replication_slots WHERE slot_name = %s AND NOT active",
            (slot,),
        )
    copy_columns = {
        "branches": "*",
        "suppliers": "*",
        "customers": "customer_id, name, phone, email, province, address, tier, current_revision, created_at",
        "customer_history": "*",
        "products": "*",
        "product_media_blobs": "*",
        "rbac_perms": "*",
    }
    with connect_hq_admin() as hq, connect_branch_admin(node.branch_id) as cn:
        with hq.cursor() as hcur, cn.cursor() as ccur:
            # Khóa ghi danh mục trong lúc tạo slot và chép, nên không thay đổi nào bị sót hoặc phát lại hai lần
            hcur.execute(f"LOCK TABLE {', '.join(copy_columns)} IN SHARE MODE")
            with connect_hq_admin(autocommit=True) as hq_slot:
                execute(hq_slot, "SELECT pg_create_logical_replication_slot(%s, 'pgoutput')", (slot,))
            for tbl, cols in copy_columns.items():
                hcur.execute(f"SELECT {cols} FROM {tbl}")
                names = [d[0] for d in hcur.description]
                rows = [
                    tuple(Json(v) if isinstance(v, (dict, list)) else v for v in r) for r in hcur.fetchall()
                ]
                ccur.execute(f"DELETE FROM {tbl}")
                if rows:
                    execute_values(ccur, f"INSERT INTO {tbl} ({', '.join(names)}) VALUES %s", rows, page_size=500)
    with connect_branch_admin(node.branch_id, autocommit=True) as cn:
        execute(
            cn,
            f"""
            CREATE SUBSCRIPTION sub_global_catalog CONNECTION '{sub_conninfo}'
            PUBLICATION pub_global_catalog
            WITH (slot_name = '{slot}', create_slot = false, enabled = true, copy_data = false)
            """,
        )
    return True


def migrate_purchase_order_items_shard(conn, branch_id: int) -> dict:
    """
    Idempotently migrate legacy `purchase_orders.items` (JSONB) into normalized
    `purchase_order_items` on a branch shard. Only drops the old `items` column
    after verifying every legacy item copied accurately with zero unparseable rows.
    """
    has_old_col = fetch_one(
        conn,
        """
        SELECT 1 AS ok
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'purchase_orders'
          AND column_name = 'items'
        """,
    )
    if not has_old_col:
        return {
            "alreadyMigrated": True,
            "copiedRows": 0,
            "expectedRows": 0,
            "mismatched": 0,
            "unparseable": 0,
            "verified": True,
            "dropped": False,
        }

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO purchase_order_items (branch_id, po_id, sku, qty, unit_cost)
            SELECT
                po.branch_id,
                po.po_id,
                TRIM(elem->>'sku') AS sku,
                SUM((TRIM(elem->>'qty'))::INT) AS qty,
                MAX(ROUND(COALESCE(
                    NULLIF(TRIM(COALESCE(elem->>'cost', elem->>'unit_cost')), ''),
                    '0'
                )::NUMERIC))::NUMERIC(14,0) AS unit_cost
            FROM purchase_orders po
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(po.items) = 'array' THEN po.items ELSE '[]'::jsonb END
            ) AS elem
            WHERE po.branch_id = %s
              AND jsonb_typeof(elem) = 'object'
              AND COALESCE(TRIM(elem->>'sku'), '') <> ''
              AND COALESCE(TRIM(elem->>'qty'), '') ~ '^[1-9][0-9]*$'
              AND COALESCE(NULLIF(TRIM(COALESCE(elem->>'cost', elem->>'unit_cost')), ''), '0') ~ '^[0-9]+(\\.[0-9]+)?$'
            GROUP BY po.branch_id, po.po_id, TRIM(elem->>'sku')
            ON CONFLICT (branch_id, po_id, sku) DO NOTHING
            """,
            (branch_id,),
        )
        copied_rows = max(0, int(cur.rowcount or 0))

    unparseable_row = fetch_one(
        conn,
        """
        SELECT COUNT(*) AS unparseable
        FROM purchase_orders po
        WHERE po.branch_id = %s
          AND po.items IS NOT NULL
          AND po.items <> '[]'::jsonb
          AND (
              jsonb_typeof(po.items) <> 'array'
              OR EXISTS (
                  SELECT 1
                  FROM jsonb_array_elements(po.items) AS elem
                  WHERE jsonb_typeof(elem) <> 'object'
                     OR COALESCE(TRIM(elem->>'sku'), '') = ''
                     OR NOT (COALESCE(TRIM(elem->>'qty'), '') ~ '^[1-9][0-9]*$')
                     OR NOT (
                         COALESCE(NULLIF(TRIM(COALESCE(elem->>'cost', elem->>'unit_cost')), ''), '0')
                         ~ '^[0-9]+(\\.[0-9]+)?$'
                     )
              )
          )
        """,
        (branch_id,),
    )
    unparseable = int((unparseable_row or {}).get("unparseable") or 0)

    verify_row = fetch_one(
        conn,
        """
        WITH expected AS (
            SELECT
                po.branch_id,
                po.po_id,
                TRIM(elem->>'sku') AS sku,
                SUM((TRIM(elem->>'qty'))::INT) AS qty,
                MAX(ROUND(COALESCE(
                    NULLIF(TRIM(COALESCE(elem->>'cost', elem->>'unit_cost')), ''),
                    '0'
                )::NUMERIC))::NUMERIC(14,0) AS unit_cost
            FROM purchase_orders po
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(po.items) = 'array' THEN po.items ELSE '[]'::jsonb END
            ) AS elem
            WHERE po.branch_id = %s
              AND jsonb_typeof(elem) = 'object'
              AND COALESCE(TRIM(elem->>'sku'), '') <> ''
              AND COALESCE(TRIM(elem->>'qty'), '') ~ '^[1-9][0-9]*$'
              AND COALESCE(NULLIF(TRIM(COALESCE(elem->>'cost', elem->>'unit_cost')), ''), '0') ~ '^[0-9]+(\\.[0-9]+)?$'
            GROUP BY po.branch_id, po.po_id, TRIM(elem->>'sku')
        )
        SELECT
            (SELECT COUNT(*) FROM expected) AS expected_rows,
            COUNT(*) AS mismatched
        FROM expected e
        LEFT JOIN purchase_order_items poi
          ON poi.branch_id = e.branch_id
         AND poi.po_id = e.po_id
         AND poi.sku = e.sku
        WHERE poi.sku IS NULL
           OR poi.qty <> e.qty
           OR poi.unit_cost <> e.unit_cost
        """,
        (branch_id,),
    )
    expected_rows = int((verify_row or {}).get("expected_rows") or 0)
    mismatched = int((verify_row or {}).get("mismatched") or 0)
    verified = (mismatched == 0) and (unparseable == 0)
    dropped = False

    if verified:
        execute(conn, "ALTER TABLE purchase_orders DROP COLUMN items")
        dropped = True
    else:
        print(
            f"[TechCore Migration Warning] Keeping purchase_orders.items on branch {branch_id}: "
            f"verification failed (mismatched={mismatched}, unparseable={unparseable})"
        )

    return {
        "alreadyMigrated": False,
        "copiedRows": copied_rows,
        "expectedRows": expected_rows,
        "mismatched": mismatched,
        "unparseable": unparseable,
        "verified": verified,
        "dropped": dropped,
    }


def _warranty_log_elem_valid_sql(alias: str) -> str:
    return f"""
(
    jsonb_typeof({alias}) = 'object'
    AND (
        COALESCE(BTRIM({alias}->>'status'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'note'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'customer_complaint'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'diagnosis'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'action'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'service_id'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'serviceId'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'technician'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'actor'), '') <> ''
        OR COALESCE(BTRIM({alias}->>'message'), '') <> ''
        OR (
            CASE
                WHEN jsonb_typeof({alias}->'actions_taken') = 'array'
                    THEN jsonb_array_length({alias}->'actions_taken')
                ELSE 0
            END > 0
        )
    )
    AND COALESCE(NULLIF(BTRIM({alias}->>'received_branch_id'), ''), '1') ~ '^[1-9][0-9]*$'
    AND COALESCE(NULLIF(BTRIM(COALESCE({alias}->>'cost_charged', {alias}->>'cost')), ''), '0') ~ '^[0-9]+(\\.[0-9]+)?$'
    AND (
        {alias}->'actions_taken' IS NULL
        OR {alias}->'actions_taken' = 'null'::jsonb
        OR (
            jsonb_typeof({alias}->'actions_taken') = 'array'
            AND NOT EXISTS (
                SELECT 1
                FROM jsonb_array_elements(
                    CASE WHEN jsonb_typeof({alias}->'actions_taken') = 'array' THEN {alias}->'actions_taken' ELSE '[]'::jsonb END
                ) AS act_el
                WHERE jsonb_typeof(act_el) <> 'object'
                   OR NOT (COALESCE(NULLIF(BTRIM(act_el->>'cost_charged'), ''), '0') ~ '^[0-9]+(\\.[0-9]+)?$')
            )
        )
    )
)
"""


_WARRANTY_HISTORY_EXPECTED_CTE_SQL = f"""
expected AS (
    SELECT
        w.branch_id,
        w.warranty_id,
        arr.ord::INT AS entry_seq,
        NULLIF(BTRIM(COALESCE(arr.elem->>'service_id', arr.elem->>'serviceId', '')), '') AS service_id,
        CASE
            WHEN COALESCE(BTRIM(arr.elem->>'received_branch_id'), '') ~ '^[1-9][0-9]*$'
                THEN (BTRIM(arr.elem->>'received_branch_id'))::INT
            ELSE NULL
        END AS received_branch_id,
        COALESCE(
            NULLIF(BTRIM(arr.elem->>'status'), ''),
            NULLIF(BTRIM(w.status), ''),
            'Đang kiểm tra'
        ) AS status,
        COALESCE(
            NULLIF(BTRIM(arr.elem->>'action'), ''),
            (
                SELECT NULLIF(
                    string_agg(
                        BTRIM(
                            CONCAT_WS(
                                ': ',
                                NULLIF(BTRIM(act_el->>'action'), ''),
                                NULLIF(
                                    BTRIM(
                                        CONCAT_WS(
                                            ' ',
                                            NULLIF(BTRIM(act_el->>'part_name'), ''),
                                            CASE
                                                WHEN NULLIF(BTRIM(act_el->>'part_sku'), '') IS NOT NULL
                                                    THEN '(' || BTRIM(act_el->>'part_sku') || ')'
                                                ELSE NULL
                                            END
                                        )
                                    ),
                                    ''
                                )
                            )
                        ),
                        '; '
                    ),
                    ''
                )
                FROM jsonb_array_elements(
                    CASE WHEN jsonb_typeof(arr.elem->'actions_taken') = 'array' THEN arr.elem->'actions_taken' ELSE '[]'::jsonb END
                ) AS act_el
                WHERE jsonb_typeof(act_el) = 'object'
            ),
            'SERVICE_LOG'
        ) AS action,
        COALESCE(
            NULLIF(BTRIM(arr.elem->>'actor'), ''),
            NULLIF(BTRIM(arr.elem->>'technician'), ''),
            NULLIF(BTRIM(arr.elem->>'staff_id'), ''),
            NULLIF(BTRIM(arr.elem->>'staffId'), ''),
            ''
        ) AS actor,
        COALESCE(
            NULLIF(BTRIM(arr.elem->>'note'), ''),
            NULLIF(BTRIM(arr.elem->>'customer_complaint'), ''),
            NULLIF(BTRIM(arr.elem->>'message'), ''),
            NULLIF(BTRIM(arr.elem->>'issue'), ''),
            ''
        ) AS note,
        COALESCE(NULLIF(BTRIM(arr.elem->>'diagnosis'), ''), '') AS diagnosis,
        CASE
            WHEN COALESCE(BTRIM(COALESCE(arr.elem->>'cost_charged', arr.elem->>'cost')), '') ~ '^[0-9]+(\\.[0-9]+)?$'
                THEN ROUND(BTRIM(COALESCE(arr.elem->>'cost_charged', arr.elem->>'cost'))::NUMERIC)::NUMERIC(14,0)
            WHEN jsonb_typeof(arr.elem->'actions_taken') = 'array'
                THEN COALESCE(
                    (
                        SELECT ROUND(
                            SUM(
                                CASE
                                    WHEN COALESCE(BTRIM(act_el->>'cost_charged'), '') ~ '^[0-9]+(\\.[0-9]+)?$'
                                        THEN BTRIM(act_el->>'cost_charged')::NUMERIC
                                    ELSE 0::NUMERIC
                                END
                            )
                        )::NUMERIC(14,0)
                        FROM jsonb_array_elements(
                            CASE WHEN jsonb_typeof(arr.elem->'actions_taken') = 'array' THEN arr.elem->'actions_taken' ELSE '[]'::jsonb END
                        ) AS act_el
                        WHERE jsonb_typeof(act_el) = 'object'
                    ),
                    0::NUMERIC(14,0)
                )
            ELSE 0::NUMERIC(14,0)
        END AS cost_charged,
        COALESCE(
            NULLIF(BTRIM(arr.elem->>'logged_at'), ''),
            NULLIF(BTRIM(arr.elem->>'loggedAt'), ''),
            NULLIF(BTRIM(arr.elem->>'received_date'), ''),
            NULLIF(BTRIM(arr.elem->>'receivedDate'), ''),
            NULLIF(BTRIM(arr.elem->>'date'), ''),
            NULLIF(BTRIM(w.received_date), ''),
            ''
        ) AS logged_at,
        NULLIF(BTRIM(COALESCE(arr.elem->>'return_date', arr.elem->>'returnDate', '')), '') AS return_date
    FROM warranties w
    CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(w.service_log) = 'array' THEN w.service_log ELSE '[]'::jsonb END
    ) WITH ORDINALITY AS arr(elem, ord)
    WHERE w.branch_id = %s
      AND {_warranty_log_elem_valid_sql("arr.elem")}
)
"""


def migrate_warranty_history_shard(conn, branch_id: int) -> dict:
    """
    Idempotently migrate legacy `warranties.service_log` (JSONB array) into normalized
    `warranty_history` on a branch shard. Only drops the old `service_log` column after
    verifying every legacy entry copied accurately with zero mismatches or unparseable rows.
    """
    has_old_col = fetch_one(
        conn,
        """
        SELECT 1 AS ok
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'warranties'
          AND column_name = 'service_log'
        """,
    )
    if not has_old_col:
        return {
            "alreadyMigrated": True,
            "copiedRows": 0,
            "expectedRows": 0,
            "mismatched": 0,
            "unparseable": 0,
            "verified": True,
            "dropped": False,
        }

    with conn.cursor() as cur:
        cur.execute(
            f"""
            WITH {_WARRANTY_HISTORY_EXPECTED_CTE_SQL}
            INSERT INTO warranty_history (
                branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                status, action, actor, note, diagnosis, cost_charged, logged_at, return_date
            )
            SELECT
                branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                status, action, actor, note, diagnosis, cost_charged, logged_at, return_date
            FROM expected
            ON CONFLICT (branch_id, warranty_id, entry_seq) DO NOTHING
            """,
            (branch_id,),
        )
        copied_rows = max(0, int(cur.rowcount or 0))

    unparseable_row = fetch_one(
        conn,
        f"""
        SELECT COUNT(*) AS unparseable
        FROM warranties w
        WHERE w.branch_id = %s
          AND w.service_log IS NOT NULL
          AND w.service_log <> '[]'::jsonb
          AND (
              jsonb_typeof(w.service_log) <> 'array'
              OR EXISTS (
                  SELECT 1
                  FROM jsonb_array_elements(
                      CASE WHEN jsonb_typeof(w.service_log) = 'array' THEN w.service_log ELSE '[]'::jsonb END
                  ) AS elem
                  WHERE NOT {_warranty_log_elem_valid_sql("elem")}
              )
          )
        """,
        (branch_id,),
    )
    unparseable = int((unparseable_row or {}).get("unparseable") or 0)

    verify_row = fetch_one(
        conn,
        f"""
        WITH {_WARRANTY_HISTORY_EXPECTED_CTE_SQL}
        SELECT
            (SELECT COUNT(*) FROM expected) AS expected_rows,
            COUNT(*) AS mismatched
        FROM expected e
        LEFT JOIN warranty_history wh
          ON wh.branch_id = e.branch_id
         AND wh.warranty_id = e.warranty_id
         AND wh.entry_seq = e.entry_seq
        WHERE wh.entry_seq IS NULL
           OR wh.service_id IS DISTINCT FROM e.service_id
           OR wh.received_branch_id IS DISTINCT FROM e.received_branch_id
           OR wh.status IS DISTINCT FROM e.status
           OR wh.action IS DISTINCT FROM e.action
           OR wh.actor IS DISTINCT FROM e.actor
           OR wh.note IS DISTINCT FROM e.note
           OR wh.diagnosis IS DISTINCT FROM e.diagnosis
           OR wh.cost_charged IS DISTINCT FROM e.cost_charged
           OR wh.logged_at IS DISTINCT FROM e.logged_at
           OR wh.return_date IS DISTINCT FROM e.return_date
        """,
        (branch_id,),
    )
    expected_rows = int((verify_row or {}).get("expected_rows") or 0)
    mismatched = int((verify_row or {}).get("mismatched") or 0)
    verified = (mismatched == 0) and (unparseable == 0)
    dropped = False

    if verified:
        execute(conn, "ALTER TABLE warranties DROP COLUMN service_log")
        dropped = True
    else:
        print(
            f"[TechCore Migration Warning] Keeping warranties.service_log on branch {branch_id}: "
            f"verification failed (mismatched={mismatched}, unparseable={unparseable})"
        )

    return {
        "alreadyMigrated": False,
        "copiedRows": copied_rows,
        "expectedRows": expected_rows,
        "mismatched": mismatched,
        "unparseable": unparseable,
        "verified": verified,
        "dropped": dropped,
    }


def _seed_shard_warranty_history(conn, branch_id: int, code_id: str) -> None:
    """Idempotently seed initial warranty_history rows for seeded warranties that have no history yet."""
    branch_wids = [w["id"] for w in seed_data.WARRANTIES if w["branch"] == code_id]
    for wid in branch_wids:
        exists_w = fetch_one(
            conn,
            "SELECT 1 AS ok FROM warranties WHERE branch_id = %s AND warranty_id = %s LIMIT 1",
            (branch_id, wid),
        )
        if not exists_w:
            continue
        has_hist = fetch_one(
            conn,
            "SELECT 1 AS ok FROM warranty_history WHERE branch_id = %s AND warranty_id = %s LIMIT 1",
            (branch_id, wid),
        )
        if has_hist:
            continue
        for h in seed_data.WARRANTY_HISTORY:
            if h["warrantyId"] != wid or h["branch"] != code_id:
                continue
            execute(
                conn,
                """
                INSERT INTO warranty_history (
                    branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                    status, action, actor, note, diagnosis, cost_charged, logged_at, return_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (branch_id, warranty_id, entry_seq) DO NOTHING
                """,
                (
                    branch_id,
                    wid,
                    int(h["entrySeq"]),
                    h.get("serviceId"),
                    branch_id,
                    h.get("status") or "Đang kiểm tra",
                    h.get("action") or "",
                    h.get("actor") or "",
                    h.get("note") or "",
                    h.get("diagnosis") or "",
                    int(h.get("costCharged") or 0),
                    h.get("loggedAt") or "",
                    h.get("returnDate"),
                ),
            )


def _sync_shard_warranty_history_to_hq(shard_conn, hq_conn, branch_id: int) -> None:
    """Mirror migrated/seeded branch warranty_history rows into HQ `hq_warranty_history` (best-effort)."""
    rows = fetch_all(
        shard_conn,
        """
        SELECT branch_id, warranty_id, entry_seq, service_id, received_branch_id,
               status, action, actor, note, diagnosis, cost_charged, logged_at, return_date, created_at
        FROM warranty_history
        WHERE branch_id = %s
        ORDER BY warranty_id, entry_seq
        """,
        (branch_id,),
    )
    for r in rows:
        parent_ok = fetch_one(
            hq_conn,
            "SELECT 1 AS ok FROM hq_warranties WHERE warranty_id = %s LIMIT 1",
            (r["warranty_id"],),
        )
        if not parent_ok:
            continue
        execute(
            hq_conn,
            """
            INSERT INTO hq_warranty_history (
                warranty_id, entry_seq, branch_id, service_id, received_branch_id,
                status, action, actor, note, diagnosis, cost_charged, logged_at, return_date, created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()))
            ON CONFLICT (warranty_id, entry_seq) DO NOTHING
            """,
            (
                r["warranty_id"],
                int(r["entry_seq"]),
                int(r["branch_id"]),
                r.get("service_id"),
                r.get("received_branch_id"),
                r.get("status") or "Đang kiểm tra",
                r.get("action") or "",
                r.get("actor") or "",
                r.get("note") or "",
                r.get("diagnosis") or "",
                int(float(r.get("cost_charged") or 0)),
                r.get("logged_at") or "",
                r.get("return_date"),
                r.get("created_at"),
            ),
        )


def _seed_shard_order_build_photos(conn, branch_id: int, code_id: str) -> None:
    """Idempotently seed initial order_build_photos rows for seeded orders that have no photos yet."""
    branch_oids = sorted({p["orderId"] for p in seed_data.ORDER_BUILD_PHOTOS if p["branch"] == code_id})
    for oid in branch_oids:
        exists_o = fetch_one(
            conn,
            "SELECT 1 AS ok FROM orders WHERE branch_id = %s AND order_id = %s LIMIT 1",
            (branch_id, oid),
        )
        if not exists_o:
            continue
        has_photos = fetch_one(
            conn,
            "SELECT 1 AS ok FROM order_build_photos WHERE branch_id = %s AND order_id = %s LIMIT 1",
            (branch_id, oid),
        )
        if has_photos:
            continue
        for p in seed_data.ORDER_BUILD_PHOTOS:
            if p["orderId"] != oid or p["branch"] != code_id:
                continue
            execute(
                conn,
                """
                INSERT INTO order_build_photos (branch_id, order_id, photo_seq, photo_url)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (branch_id, order_id, photo_seq) DO NOTHING
                """,
                (branch_id, oid, int(p["photoSeq"]), p["photoUrl"]),
            )


def _seed_staff_row(conn, branch_id: int, st: dict) -> None:
    execute(
        conn,
        """
        INSERT INTO staff (branch_id, staff_id, name, email, role_title, rbac_role, shift, performance)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (branch_id, staff_id) DO UPDATE SET
          name = EXCLUDED.name, role_title = EXCLUDED.role_title, rbac_role = EXCLUDED.rbac_role
        """,
        (branch_id, st["id"], st["name"], st.get("email"), st["role"], st["rbacRole"], st["shift"], st["performance"]),
    )


def _ensure_branch_seller(conn, branch_id: int, code_id: str) -> None:
    """
    Kỹ thuật viên không còn bán hàng tại quầy. Chi nhánh có dữ liệu từ bản cũ mà chưa có nhân viên bán hàng nào
    thì thêm nhân viên bán hàng mẫu, để quầy vẫn có người đăng nhập bán được.
    """
    if fetch_one(conn, "SELECT 1 AS ok FROM staff WHERE branch_id = %s AND rbac_role = 'sales' LIMIT 1", (branch_id,)):
        return
    accounts = {a["staffId"] for a in seed_data.DEMO_POS_STAFF_ACCOUNTS}
    for st in seed_data.STAFF:
        if st["branch"] == code_id and st["rbacRole"] == "sales" and st["id"] in accounts:
            _seed_staff_row(conn, branch_id, st)
            return


def seed_branch_shard(conn, branch_id: int, code_id: str, force: bool = False):
    has_inv = fetch_one(conn, "SELECT 1 AS ok FROM branch_inventory LIMIT 1")
    sentinel_order = "DH-2611-085" if code_id == "HCM01" else "DH-2611-086"
    has_v2 = fetch_one(conn, "SELECT 1 AS ok FROM orders WHERE order_id = %s LIMIT 1", (sentinel_order,))
    sentinel_warranty_order = "DH-2603-001" if code_id == "HCM01" else "DH-2608-002"
    has_v3 = fetch_one(conn, "SELECT 1 AS ok FROM orders WHERE order_id = %s LIMIT 1", (sentinel_warranty_order,))
    if has_inv and not force:
        _ensure_branch_seller(conn, branch_id, code_id)
    if has_inv and has_v2 and has_v3 and not force:
        _seed_shard_order_build_photos(conn, branch_id, code_id)
        _seed_shard_warranty_history(conn, branch_id, code_id)
        return

    if force:
        execute(conn, "TRUNCATE TABLE web_order_sagas, web_order_holds, branch_transfer_op_serials, branch_transfer_ops, branch_hq_outbox, warranty_history, warranties, serials, purchase_order_items, purchase_orders, order_build_photos, order_items, orders, staff, branch_inventory")

    if not has_inv or force:
        for sku, row in seed_data.INVENTORY.items():
            qty = int(row.get(code_id, 0))
            execute(
                conn,
                "INSERT INTO branch_inventory (branch_id, sku, qty) VALUES (%s, %s, %s) ON CONFLICT (branch_id, sku) DO UPDATE SET qty = EXCLUDED.qty",
                (branch_id, sku, qty),
            )

        for st in seed_data.STAFF:
            if st["branch"] == code_id:
                _seed_staff_row(conn, branch_id, st)

    for o in seed_data.ORDERS:
        if o["branch"] == code_id:
            total = sum(it["qty"] * it["price"] for it in o["items"])
            meta = {"channel": o.get("channel") or "POS"}
            cid = o.get("customerId")
            crev = int(o.get("customerRevision") or 1) if cid else None
            deliv = o.get("deliveryAddress") or None
            execute(
                conn,
                """
                INSERT INTO orders (branch_id, order_id, customer_id, customer_revision, delivery_address, staff_id, order_type, payment_method, order_date_label, status, total, source, order_metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pos', %s::jsonb)
                ON CONFLICT (branch_id, order_id) DO NOTHING
                """,
                (branch_id, o["id"], cid, crev, deliv, o.get("staffId"), o["orderType"], o["paymentMethod"], o["date"], o["status"], total, json.dumps(meta)),
            )
            for it in o["items"]:
                execute(
                    conn,
                    """
                    INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (branch_id, order_id, sku) DO NOTHING
                    """,
                    (branch_id, o["id"], it["sku"], it["qty"], it["price"], json.dumps({"sku": it["sku"], "unit_price": it["price"]})),
                )
    _seed_shard_order_build_photos(conn, branch_id, code_id)

    for po in seed_data.PURCHASE_ORDERS:
        if po["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (branch_id, po_id) DO NOTHING
                """,
                (branch_id, po["id"], po["supplierId"], po.get("staffId"), po["date"], po.get("note", "")),
            )
            for it in po["items"]:
                execute(
                    conn,
                    """
                    INSERT INTO purchase_order_items (branch_id, po_id, sku, qty, unit_cost)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (branch_id, po_id, sku) DO NOTHING
                    """,
                    (branch_id, po["id"], it["sku"], int(it["qty"]), int(it["cost"])),
                )

    for sr in seed_data.SERIALS:
        if sr["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (branch_id, serial_number) DO UPDATE SET
                  order_id = EXCLUDED.order_id
                WHERE serials.status = 'BaoHanh' AND EXCLUDED.status = 'BaoHanh'
                """,
                (branch_id, sr["serial"], sr["sku"], sr["status"], sr.get("purchaseId"), sr.get("orderId")),
            )

    for w in seed_data.WARRANTIES:
        if w["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (branch_id, warranty_id) DO NOTHING
                """,
                (branch_id, w["id"], w["serial"], w["customerId"], w["issue"], w["receivedDate"], w["status"]),
            )
    _seed_shard_warranty_history(conn, branch_id, code_id)


def setup_fdw_on_hq(conn):
    execute(conn, FDW_PARENT_TABLES_SQL)
    execute(conn, "ALTER TABLE purchase_orders DROP COLUMN IF EXISTS items;")
    execute(conn, "ALTER TABLE warranties DROP COLUMN IF EXISTS service_log;")
    execute(conn, "ALTER TABLE orders ADD COLUMN IF NOT EXISTS customer_revision INT;")
    execute(conn, "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_address TEXT;")
    execute(conn, "ALTER TABLE orders ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(80);")
    execute(conn, "ALTER TABLE orders DROP COLUMN IF EXISTS customer_name;")
    execute(conn, "ALTER TABLE orders DROP COLUMN IF EXISTS phone;")
    execute(conn, "ALTER TABLE orders DROP COLUMN IF EXISTS address;")
    execute(conn, "ALTER TABLE orders DROP COLUMN IF EXISTS build_photos;")
    execute(conn, "ALTER TABLE serials DROP COLUMN IF EXISTS sold_date;")
    execute(conn, "ALTER TABLE serials DROP COLUMN IF EXISTS warranty_end;")
    partition_targets = [
        "branch_inventory",
        "staff",
        "orders",
        "order_items",
        "order_build_photos",
        "purchase_orders",
        "purchase_order_items",
        "serials",
        "warranties",
        "warranty_history",
    ]
    for node in BRANCH_NODES:
        srv_name = f"srv_cn{node.branch_id}"
        fdw_host, fdw_port = get_branch_fdw_target(node.branch_id)
        execute(
            conn,
            f"""
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_foreign_server WHERE srvname = '{srv_name}') THEN
                CREATE SERVER {srv_name} FOREIGN DATA WRAPPER postgres_fdw
                  OPTIONS (host '{fdw_host}', port '{fdw_port}', dbname '{PG_DB}');
              ELSE
                ALTER SERVER {srv_name} OPTIONS (SET host '{fdw_host}', SET port '{fdw_port}', SET dbname '{PG_DB}');
              END IF;
            END $$;
            """,
        )
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "CREATE USER MAPPING IF NOT EXISTS FOR {} SERVER {} OPTIONS (user {}, password {})"
                ).format(
                    sql.Identifier(PG_ADMIN_USER),
                    sql.Identifier(srv_name),
                    sql.Literal(PG_ADMIN_USER),
                    sql.Literal(PG_ADMIN_PASS),
                )
            )
            if PG_APP_USER and PG_APP_USER != PG_ADMIN_USER:
                cur.execute(
                    sql.SQL(
                        "CREATE USER MAPPING IF NOT EXISTS FOR {} SERVER {} OPTIONS (user {}, password {})"
                    ).format(
                        sql.Identifier(PG_APP_USER),
                        sql.Identifier(srv_name),
                        sql.Literal(PG_APP_USER),
                        sql.Literal(PG_APP_PASS),
                    )
                )
        for tbl in partition_targets:
            part_name = f"{tbl}_cn{node.branch_id}"
            exists = fetch_one(conn, "SELECT 1 AS ok FROM pg_class WHERE relname = %s", (part_name,))
            if not exists:
                # Fetch column list from parent partitioned table cleanly via LIKE
                cols_sql = {
                    "branch_inventory": "branch_id INT NOT NULL, sku VARCHAR(40) NOT NULL, qty INT NOT NULL, updated_at TIMESTAMPTZ NOT NULL",
                    "staff": "branch_id INT NOT NULL, staff_id VARCHAR(20) NOT NULL, name TEXT NOT NULL, email TEXT, role_title TEXT, rbac_role VARCHAR(20) NOT NULL, shift TEXT, performance TEXT",
                    "orders": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, customer_id VARCHAR(20), customer_revision INT, delivery_address TEXT, staff_id VARCHAR(20), order_type TEXT, payment_method TEXT, order_date_label TEXT, status TEXT NOT NULL, total NUMERIC(15,0) NOT NULL, source TEXT NOT NULL, order_metadata JSONB NOT NULL, client_request_id VARCHAR(80), created_at TIMESTAMPTZ NOT NULL",
                    "order_items": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, sku VARCHAR(40) NOT NULL, qty INT NOT NULL, unit_price NUMERIC(14,0) NOT NULL, item_snapshot JSONB NOT NULL",
                    "order_build_photos": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, photo_seq INT NOT NULL, photo_url TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL",
                    "purchase_orders": "branch_id INT NOT NULL, po_id VARCHAR(30) NOT NULL, supplier_id VARCHAR(20), staff_id VARCHAR(20), po_date_label TEXT, note TEXT",
                    "purchase_order_items": "branch_id INT NOT NULL, po_id VARCHAR(30) NOT NULL, sku VARCHAR(40) NOT NULL, qty INT NOT NULL, unit_cost NUMERIC(14,0) NOT NULL",
                    "serials": "branch_id INT NOT NULL, serial_number VARCHAR(60) NOT NULL, sku VARCHAR(40) NOT NULL, status VARCHAR(30) NOT NULL, purchase_id VARCHAR(30), order_id VARCHAR(30)",
                    "warranties": "branch_id INT NOT NULL, warranty_id VARCHAR(30) NOT NULL, serial_number VARCHAR(60), customer_id VARCHAR(20), issue TEXT, received_date TEXT, status TEXT",
                    "warranty_history": "branch_id INT NOT NULL, warranty_id VARCHAR(30) NOT NULL, entry_seq INT NOT NULL, service_id VARCHAR(60), received_branch_id INT, status TEXT NOT NULL, action TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL, diagnosis TEXT NOT NULL, cost_charged NUMERIC(14,0) NOT NULL, logged_at TEXT NOT NULL, return_date TEXT, created_at TIMESTAMPTZ NOT NULL",
                }[tbl]
                execute(
                    conn,
                    f"""
                    CREATE FOREIGN TABLE {part_name} PARTITION OF {tbl}
                    FOR VALUES IN ({node.branch_id})
                    SERVER {srv_name} OPTIONS (schema_name 'public', table_name '{tbl}');
                    """,
                )
    execute(conn, "ALTER TABLE orders ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(80);")
    # Đẩy phép đếm, cộng, nhóm và phép nối theo branch_id xuống từng chi nhánh, đọc hai chi nhánh song song
    with conn.cursor() as cur:
        for setting in ("enable_partitionwise_aggregate", "enable_partitionwise_join"):
            cur.execute(sql.SQL("ALTER DATABASE {} SET {} = on").format(sql.Identifier(PG_DB), sql.Identifier(setting)))
        for node in BRANCH_NODES:
            for opt, val in (("use_remote_estimate", "true"), ("async_capable", "true"), ("fetch_size", "1000")):
                cur.execute(
                    "SELECT 1 FROM pg_foreign_server WHERE srvname = %s AND srvoptions::text LIKE %s",
                    (f"srv_cn{node.branch_id}", f"%{opt}=%"),
                )
                verb = "SET" if cur.fetchone() else "ADD"
                cur.execute(
                    sql.SQL("ALTER SERVER {} OPTIONS (" + verb + " " + opt + " {})").format(
                        sql.Identifier(f"srv_cn{node.branch_id}"), sql.Literal(val)
                    )
                )


HQ_ROUTINES_SQL = """
CREATE TABLE IF NOT EXISTS hq_audit_logs (
    log_id       SERIAL PRIMARY KEY,
    target_table TEXT NOT NULL,
    entity_id    TEXT NOT NULL,
    action       TEXT NOT NULL,
    detail       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE OR REPLACE FUNCTION fn_hq_customer_history_before() RETURNS TRIGGER AS $$
DECLARE
    v_next_rev INT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT COALESCE(MAX(revision), 0) + 1 INTO v_next_rev
        FROM customer_history
        WHERE customer_id = NEW.customer_id;
        NEW.current_revision := GREATEST(1, v_next_rev);
        RETURN NEW;
    END IF;

    IF NEW.name IS DISTINCT FROM OLD.name
       OR NEW.phone IS DISTINCT FROM OLD.phone
       OR COALESCE(NEW.email, '') IS DISTINCT FROM COALESCE(OLD.email, '')
       OR COALESCE(NEW.province, '') IS DISTINCT FROM COALESCE(OLD.province, '')
       OR COALESCE(NEW.address, '') IS DISTINCT FROM COALESCE(OLD.address, '')
       OR COALESCE(NEW.tier, 'Thành viên') IS DISTINCT FROM COALESCE(OLD.tier, 'Thành viên')
    THEN
        NEW.current_revision := COALESCE(OLD.current_revision, 1) + 1;
    ELSE
        NEW.current_revision := COALESCE(OLD.current_revision, 1);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_hq_customer_history_before ON customers;
CREATE TRIGGER trg_hq_customer_history_before
BEFORE INSERT OR UPDATE ON customers
FOR EACH ROW EXECUTE FUNCTION fn_hq_customer_history_before();

CREATE OR REPLACE FUNCTION fn_hq_customer_history_after() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.current_revision IS DISTINCT FROM OLD.current_revision THEN
        INSERT INTO customer_history (
            customer_id, revision, name, phone, email, province, address, tier, recorded_at
        )
        VALUES (
            NEW.customer_id,
            NEW.current_revision,
            NEW.name,
            NEW.phone,
            COALESCE(NEW.email, ''),
            COALESCE(NEW.province, ''),
            COALESCE(NEW.address, ''),
            COALESCE(NEW.tier, 'Thành viên'),
            NOW()
        )
        ON CONFLICT (customer_id, revision) DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_hq_customer_history_after ON customers;
CREATE TRIGGER trg_hq_customer_history_after
AFTER INSERT OR UPDATE ON customers
FOR EACH ROW EXECUTE FUNCTION fn_hq_customer_history_after();

CREATE OR REPLACE FUNCTION fn_hq_audit_customer_tier() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.tier IS DISTINCT FROM OLD.tier THEN
        INSERT INTO hq_audit_logs (target_table, entity_id, action, detail)
        VALUES (
            'customers', NEW.customer_id,
            CASE WHEN TG_OP = 'INSERT' THEN 'CREATE_CUSTOMER' ELSE 'TIER_CHANGE' END,
            jsonb_build_object('name', NEW.name, 'old_tier', CASE WHEN TG_OP='UPDATE' THEN OLD.tier ELSE NULL END, 'new_tier', NEW.tier)
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_hq_customer_tier_audit ON customers;
CREATE TRIGGER trg_hq_customer_tier_audit
AFTER INSERT OR UPDATE OF tier ON customers
FOR EACH ROW EXECUTE FUNCTION fn_hq_audit_customer_tier();

CREATE OR REPLACE FUNCTION fn_hq_audit_transfer() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO hq_audit_logs (target_table, entity_id, action, detail)
        VALUES (
            'transfers', NEW.transfer_id,
            CASE WHEN TG_OP = 'INSERT' THEN 'CREATE_TRANSFER' ELSE 'TRANSFER_STATUS' END,
            jsonb_build_object('sku', NEW.sku, 'qty', NEW.qty, 'from', NEW.from_branch_id, 'to', NEW.to_branch_id, 'status', NEW.status)
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_hq_transfer_audit ON transfers;
CREATE TRIGGER trg_hq_transfer_audit
AFTER INSERT OR UPDATE OF status ON transfers
FOR EACH ROW EXECUTE FUNCTION fn_hq_audit_transfer();

CREATE OR REPLACE FUNCTION fn_hq_audit_product() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.price IS DISTINCT FROM OLD.price OR NEW.is_deleted IS DISTINCT FROM OLD.is_deleted THEN
        INSERT INTO hq_audit_logs (target_table, entity_id, action, detail)
        VALUES (
            'products', NEW.sku,
            CASE WHEN NEW.is_deleted THEN 'UNPUBLISH_SKU' WHEN TG_OP = 'INSERT' THEN 'PUBLISH_SKU' ELSE 'UPDATE_SKU' END,
            jsonb_build_object('name', NEW.name, 'price', NEW.price, 'has_bom', jsonb_typeof(NEW.specifications->'bom') = 'array')
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_hq_product_audit ON products;
CREATE TRIGGER trg_hq_product_audit
AFTER INSERT OR UPDATE ON products
FOR EACH ROW EXECUTE FUNCTION fn_hq_audit_product();

CREATE OR REPLACE PROCEDURE sp_cap_nhat_hang_khach_hang(
    p_customer_id VARCHAR,
    p_total_spend NUMERIC
) LANGUAGE plpgsql AS $$
DECLARE
    v_cur TEXT;
    v_earned TEXT;
    v_cur_rank INT;
    v_earned_rank INT;
BEGIN
    SELECT COALESCE(tier, 'Thành viên') INTO v_cur FROM customers WHERE customer_id = p_customer_id;
    IF NOT FOUND OR v_cur = 'VIP / Doanh nghiệp' THEN
        RETURN;
    END IF;

    IF p_total_spend >= 100000000 THEN v_earned := 'Kim Cương'; v_earned_rank := 3;
    ELSIF p_total_spend >= 50000000 THEN v_earned := 'Vàng'; v_earned_rank := 2;
    ELSIF p_total_spend >= 15000000 THEN v_earned := 'Bạc'; v_earned_rank := 1;
    ELSE v_earned := 'Thành viên'; v_earned_rank := 0;
    END IF;

    v_cur_rank := CASE v_cur
        WHEN 'Kim Cương' THEN 3
        WHEN 'Vàng' THEN 2
        WHEN 'Bạc' THEN 1
        ELSE 0 END;

    IF v_earned_rank > v_cur_rank THEN
        UPDATE customers SET tier = v_earned WHERE customer_id = p_customer_id;
    END IF;
END;
$$;

CREATE OR REPLACE PROCEDURE sp_dieu_chuyen_kho(
    p_transfer_id VARCHAR,
    p_from_branch INT,
    p_to_branch INT,
    p_sku VARCHAR,
    p_qty INT,
    p_time_label TEXT DEFAULT 'Vừa xong',
    p_status TEXT DEFAULT 'Đang vận chuyển'
) LANGUAGE plpgsql AS $$
BEGIN
    IF p_from_branch = p_to_branch THEN
        RAISE EXCEPTION 'Chi nhánh xuất và nhận không được trùng nhau (%)', p_from_branch;
    END IF;
    IF p_qty <= 0 THEN
        RAISE EXCEPTION 'Số lượng điều chuyển phải > 0';
    END IF;
    INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, time_label, status, updated_at)
    VALUES (p_transfer_id, p_from_branch, p_to_branch, p_sku, p_qty, p_time_label, p_status, NOW())
    ON CONFLICT (transfer_id) DO UPDATE SET status = EXCLUDED.status, updated_at = NOW();
END;
$$;
"""


SHARD_ROUTINES_SQL = """
CREATE TABLE IF NOT EXISTS shard_audit_logs (
    log_id       SERIAL PRIMARY KEY,
    branch_id    INT NOT NULL,
    target_table TEXT NOT NULL,
    entity_id    TEXT NOT NULL,
    action       TEXT NOT NULL,
    detail       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE OR REPLACE FUNCTION fn_shard_guard_inventory() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.qty < 0 THEN
        RAISE EXCEPTION 'Không đủ tồn kho SKU % tại chi nhánh CN% (qty=%)', NEW.sku, NEW.branch_id, NEW.qty;
    END IF;
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_shard_guard_inventory ON branch_inventory;
CREATE TRIGGER trg_shard_guard_inventory
BEFORE INSERT OR UPDATE ON branch_inventory
FOR EACH ROW EXECUTE FUNCTION fn_shard_guard_inventory();

CREATE OR REPLACE FUNCTION fn_shard_recalc_order_total() RETURNS TRIGGER AS $$
DECLARE
    v_bid INT := COALESCE(NEW.branch_id, OLD.branch_id);
    v_oid VARCHAR := COALESCE(NEW.order_id, OLD.order_id);
    v_sum NUMERIC(15,0);
BEGIN
    SELECT COALESCE(SUM(qty * unit_price), 0) INTO v_sum
    FROM order_items WHERE branch_id = v_bid AND order_id = v_oid;

    UPDATE orders
    SET order_metadata = jsonb_set(COALESCE(order_metadata, '{}'::jsonb), '{items_subtotal}', to_jsonb(v_sum)),
        total = CASE
            WHEN total = 0 OR COALESCE(order_metadata->>'autoRecalc', 'false') = 'true' THEN v_sum
            ELSE total
        END
    WHERE branch_id = v_bid AND order_id = v_oid;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_shard_recalc_order_total ON order_items;
CREATE TRIGGER trg_shard_recalc_order_total
AFTER INSERT OR UPDATE OR DELETE ON order_items
FOR EACH ROW EXECUTE FUNCTION fn_shard_recalc_order_total();

CREATE OR REPLACE FUNCTION fn_shard_order_audit() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
        VALUES (
            NEW.branch_id, 'orders', NEW.order_id,
            CASE WHEN TG_OP = 'INSERT' THEN 'ORDER_CREATED' ELSE 'ORDER_STATUS' END,
            jsonb_build_object('customer_id', NEW.customer_id, 'status', NEW.status, 'total', NEW.total, 'source', NEW.source)
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_shard_order_audit ON orders;
CREATE TRIGGER trg_shard_order_audit
AFTER INSERT OR UPDATE OF status ON orders
FOR EACH ROW EXECUTE FUNCTION fn_shard_order_audit();

CREATE OR REPLACE FUNCTION fn_shard_serial_warranty_audit() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
        VALUES (
            NEW.branch_id, 'serials', NEW.serial_number,
            'SERIAL_' || UPPER(NEW.status),
            jsonb_build_object('sku', NEW.sku, 'old_status', CASE WHEN TG_OP='UPDATE' THEN OLD.status ELSE NULL END, 'new_status', NEW.status, 'order_id', NEW.order_id)
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_shard_serial_warranty_audit ON serials;
CREATE TRIGGER trg_shard_serial_warranty_audit
AFTER INSERT OR UPDATE OF status ON serials
FOR EACH ROW EXECUTE FUNCTION fn_shard_serial_warranty_audit();

CREATE OR REPLACE PROCEDURE sp_xuat_kho_ban_hang(
    p_branch_id INT,
    p_sku VARCHAR,
    p_qty INT,
    p_order_id VARCHAR DEFAULT NULL
) LANGUAGE plpgsql AS $$
DECLARE
    v_avail INT := 0;
BEGIN
    IF p_qty <= 0 THEN RAISE EXCEPTION 'Số lượng xuất phải > 0'; END IF;
    SELECT qty INTO v_avail FROM branch_inventory WHERE branch_id = p_branch_id AND sku = p_sku FOR UPDATE;
    IF NOT FOUND OR v_avail < p_qty THEN
        RAISE EXCEPTION 'Không đủ tồn kho SKU % tại chi nhánh % (cần %, còn %)', p_sku, p_branch_id, p_qty, COALESCE(v_avail, 0);
    END IF;
    UPDATE branch_inventory SET qty = qty - p_qty WHERE branch_id = p_branch_id AND sku = p_sku;
    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
    VALUES (p_branch_id, 'branch_inventory', p_sku, 'SP_EXPORT_SALE', jsonb_build_object('qty', p_qty, 'order_id', p_order_id));
END;
$$;

CREATE OR REPLACE PROCEDURE sp_hoan_kho_huy_don(
    p_branch_id INT,
    p_order_id VARCHAR
) LANGUAGE plpgsql AS $$
DECLARE
    v_status TEXT;
    v_restore_qty INT;
    r RECORD;
BEGIN
    SELECT status INTO v_status FROM orders WHERE branch_id = p_branch_id AND order_id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Không tìm thấy đơn % tại CN%', p_order_id, p_branch_id; END IF;
    IF v_status IN ('Đã hủy', 'Hoàn thành') THEN
        RAISE EXCEPTION 'Không thể hủy đơn % ở trạng thái %', p_order_id, v_status;
    END IF;

    FOR r IN
        SELECT sku, qty, item_snapshot
        FROM order_items
        WHERE branch_id = p_branch_id AND order_id = p_order_id
        ORDER BY sku ASC
    LOOP
        IF jsonb_typeof(r.item_snapshot->'allocations') = 'array' THEN
            SELECT COALESCE(SUM((a->>'qty')::INT), 0) INTO v_restore_qty
            FROM jsonb_array_elements(r.item_snapshot->'allocations') AS a
            WHERE (a->>'branch_id')::INT = p_branch_id;
        ELSE
            v_restore_qty := r.qty;
        END IF;

        IF v_restore_qty > 0 THEN
            INSERT INTO branch_inventory (branch_id, sku, qty)
            VALUES (p_branch_id, r.sku, v_restore_qty)
            ON CONFLICT (branch_id, sku) DO UPDATE SET qty = branch_inventory.qty + EXCLUDED.qty;
        END IF;
    END LOOP;

    UPDATE serials
    SET status = 'TrongKho', order_id = NULL
    WHERE branch_id = p_branch_id AND order_id = p_order_id AND status = 'DaBan';

    UPDATE orders SET status = 'Đã hủy' WHERE branch_id = p_branch_id AND order_id = p_order_id;

    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
    VALUES (p_branch_id, 'orders', p_order_id, 'SP_CANCEL_ORDER', jsonb_build_object('prev_status', v_status));
END;
$$;

CREATE OR REPLACE PROCEDURE sp_build_pc_bom(
    p_branch_id INT,
    p_pc_sku VARCHAR,
    p_build_qty INT,
    p_bom JSONB
) LANGUAGE plpgsql AS $$
DECLARE
    r RECORD;
    v_avail INT;
BEGIN
    IF p_build_qty <= 0 THEN RAISE EXCEPTION 'Số bộ PC lắp phải > 0'; END IF;
    FOR r IN
        SELECT elem->>'sku' AS sku,
               SUM(GREATEST(1, COALESCE((elem->>'qty')::INT, 1))) * p_build_qty AS need
        FROM jsonb_array_elements(p_bom) AS elem
        WHERE COALESCE(elem->>'sku', '') <> ''
        GROUP BY elem->>'sku'
        ORDER BY elem->>'sku' ASC
    LOOP
        SELECT qty INTO v_avail FROM branch_inventory WHERE branch_id = p_branch_id AND sku = r.sku FOR UPDATE;
        IF NOT FOUND OR v_avail < r.need THEN
            RAISE EXCEPTION 'Thiếu linh kiện % tại CN% (cần %, còn %)', r.sku, p_branch_id, r.need, COALESCE(v_avail, 0);
        END IF;
        UPDATE branch_inventory SET qty = qty - r.need WHERE branch_id = p_branch_id AND sku = r.sku;
    END LOOP;

    INSERT INTO branch_inventory (branch_id, sku, qty)
    VALUES (p_branch_id, p_pc_sku, p_build_qty)
    ON CONFLICT (branch_id, sku) DO UPDATE SET qty = branch_inventory.qty + EXCLUDED.qty;

    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
    VALUES (p_branch_id, 'branch_inventory', p_pc_sku, 'SP_BUILD_PC_BOM', jsonb_build_object('build_qty', p_build_qty, 'bom', p_bom));
END;
$$;

DROP PROCEDURE IF EXISTS sp_tiep_nhan_bao_hanh(INT, VARCHAR, VARCHAR, VARCHAR, TEXT, TEXT);
CREATE OR REPLACE PROCEDURE sp_tiep_nhan_bao_hanh(
    p_branch_id INT,
    p_warranty_id VARCHAR,
    p_serial_number VARCHAR,
    p_customer_id VARCHAR,
    p_issue TEXT,
    p_received_date TEXT,
    p_status TEXT DEFAULT 'Đang kiểm tra',
    p_actor TEXT DEFAULT 'SYSTEM'
) LANGUAGE plpgsql AS $$
DECLARE
    v_next_seq INT;
BEGIN
    INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status)
    VALUES (p_branch_id, p_warranty_id, p_serial_number, p_customer_id, p_issue, p_received_date, p_status)
    ON CONFLICT (branch_id, warranty_id) DO UPDATE SET issue = EXCLUDED.issue, status = EXCLUDED.status;

    SELECT COALESCE(MAX(entry_seq), 0) + 1
    INTO v_next_seq
    FROM warranty_history
    WHERE branch_id = p_branch_id AND warranty_id = p_warranty_id;

    INSERT INTO warranty_history (
        branch_id, warranty_id, entry_seq, received_branch_id, status, action, actor, note, logged_at
    )
    VALUES (
        p_branch_id,
        p_warranty_id,
        v_next_seq,
        p_branch_id,
        p_status,
        CASE WHEN v_next_seq = 1 THEN 'RECEIVED' ELSE 'UPDATED' END,
        COALESCE(p_actor, ''),
        COALESCE(p_issue, ''),
        COALESCE(p_received_date, '')
    );

    UPDATE serials
    SET status = CASE WHEN p_status IN ('Đã trả khách', 'Đã đổi mới') THEN 'DaBan' ELSE 'BaoHanh' END
    WHERE branch_id = p_branch_id
      AND UPPER(serial_number) = UPPER(p_serial_number)
      AND status <> 'TrongKho';

    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
    VALUES (p_branch_id, 'warranties', p_warranty_id, 'SP_CREATE_RMA', jsonb_build_object('serial', p_serial_number, 'customer_id', p_customer_id));
END;
$$;
"""


_bootstrapped_nodes = set()


def get_bootstrapped_nodes():
    return set(_bootstrapped_nodes)


def _sync_shard_registries_and_accounts(cn_conn, hq_conn, branch_id: int) -> None:
    """
    Populate HQ chain-wide uniqueness registries (`staff_registry`, `serial_registry`)
    from this branch shard and mirror ONLY this branch's staff credential hashes into
    shard-local `branch_staff_accounts` so branch staff can still sign in when pg-hq is offline.
    """
    with cn_conn.cursor() as cur:
        cur.execute("SELECT staff_id FROM staff WHERE branch_id = %s", (branch_id,))
        staff_ids = [r[0] for r in cur.fetchall() if r and r[0]]
        cur.execute("SELECT serial_number, sku FROM serials WHERE branch_id = %s", (branch_id,))
        serial_rows = [(r[0], r[1]) for r in cur.fetchall() if r and r[0]]

    for sid in staff_ids:
        execute(
            hq_conn,
            """
            INSERT INTO staff_registry (staff_id, branch_id, updated_at)
            VALUES (%s, %s, NOW())
            ON CONFLICT (staff_id) DO UPDATE SET branch_id = EXCLUDED.branch_id, updated_at = NOW()
            """,
            (sid, branch_id),
        )

    for sn, sku in serial_rows:
        execute(
            hq_conn,
            """
            INSERT INTO serial_registry (serial_number, branch_id, sku, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (serial_number) DO UPDATE
            SET branch_id = EXCLUDED.branch_id, sku = EXCLUDED.sku, updated_at = NOW()
            """,
            (sn, branch_id, sku or ""),
        )

    if staff_ids:
        with hq_conn.cursor() as cur:
            cur.execute(
                """
                SELECT staff_id, email, password_hash
                FROM staff_accounts
                WHERE staff_id = ANY(%s)
                """,
                (staff_ids,),
            )
            acc_rows = cur.fetchall()
        for sid, email, pw_hash in acc_rows:
            if not sid or not email or not pw_hash:
                continue
            execute(
                cn_conn,
                """
                INSERT INTO branch_staff_accounts (branch_id, staff_id, email, password_hash, updated_at)
                VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (branch_id, staff_id) DO UPDATE
                SET email = EXCLUDED.email, password_hash = EXCLUDED.password_hash, updated_at = NOW()
                """,
                (branch_id, sid, str(email).strip().lower(), pw_hash),
            )


@contextmanager
def _single_bootstrap(online):
    """
    Ba máy có thể khởi động cùng lúc. Khóa này để từng backend lần lượt tạo bảng, hàm và đăng ký nhân bản,
    tránh lỗi trùng khi cùng tạo một đối tượng. Khóa đặt ở trụ sở, hoặc ở chi nhánh khi trụ sở chưa chạy.
    """
    if "pg-hq" in online:
        holder = connect_hq_admin(autocommit=True)
    else:
        node = next(n for n in BRANCH_NODES if n.service in online)
        holder = connect_branch_admin(node.branch_id, autocommit=True)
    with holder as conn:
        try:
            execute(conn, "SET lock_timeout = '120s'")
            execute(conn, "SELECT pg_advisory_lock(hashtext('techcore_bootstrap'))")
        except psycopg2.errors.LockNotAvailable:
            print("[TechToYou Bootstrap] Chờ máy khác khởi tạo quá 120 giây, tiếp tục không chờ.")
        yield


def bootstrap_cluster(force_reseed: bool = False, timeout_sec: int = 12):
    global _bootstrapped_nodes
    if force_reseed:
        _bootstrapped_nodes = set()

    online = wait_for_nodes(timeout_sec=timeout_sec, allow_partial=True)
    if not online:
        raise RuntimeError("No PostgreSQL nodes are reachable (pg-hq and all branch shards offline)")
    with _single_bootstrap(online):
        return _bootstrap_online_nodes(online, force_reseed)


def _bootstrap_online_nodes(online, force_reseed: bool):
    global _bootstrapped_nodes
    # 1. Initialize pg-hq global schema, routines, app role, seed, and Logical Replication Publication
    if "pg-hq" in online and (force_reseed or "pg-hq" not in _bootstrapped_nodes):
        with connect_hq_admin() as hq:
            execute(hq, GLOBAL_TABLES_SQL)
            execute(hq, HQ_COORDINATOR_SQL)
            execute(hq, HQ_ROUTINES_SQL)
            try:
                execute(hq, sql.SQL("ALTER DATABASE {} SET enable_partitionwise_aggregate = on").format(sql.Identifier(PG_DB)))
                execute(hq, sql.SQL("ALTER DATABASE {} SET enable_partitionwise_join = on").format(sql.Identifier(PG_DB)))
            except Exception:
                pass
            ensure_app_role(hq)
            seed_global_hq(hq, force=force_reseed)
            migrate_media_links_hq(hq)
            seed_demo_pos_accounts(hq, force=force_reseed)
            seed_demo_customer_passwords(hq)

            # Publication excludes customers.password_hash via column list (idempotent, no rows deleted)
            pub = fetch_one(hq, "SELECT 1 AS ok FROM pg_publication WHERE pubname = 'pub_global_catalog'")
            if not pub:
                execute(
                    hq,
                    """
                    CREATE PUBLICATION pub_global_catalog FOR TABLE
                        branches,
                        suppliers,
                        customers (customer_id, name, phone, email, province, address, tier, current_revision, created_at),
                        customer_history,
                        products,
                        product_media_blobs,
                        rbac_perms;
                    """,
                )
            else:
                pub_cust = fetch_one(
                    hq,
                    """
                    SELECT attnames FROM pg_publication_tables
                    WHERE pubname = 'pub_global_catalog' AND tablename = 'customers'
                    """,
                )
                pub_ch = fetch_one(
                    hq,
                    """
                    SELECT 1 AS ok FROM pg_publication_tables
                    WHERE pubname = 'pub_global_catalog' AND tablename = 'customer_history'
                    """,
                )
                pub_pmb = fetch_one(
                    hq,
                    """
                    SELECT 1 AS ok FROM pg_publication_tables
                    WHERE pubname = 'pub_global_catalog' AND tablename = 'product_media_blobs'
                    """,
                )
                attnames = list(pub_cust["attnames"]) if (pub_cust and pub_cust.get("attnames")) else []
                if (
                    not pub_cust
                    or not pub_ch
                    or not pub_pmb
                    or "password_hash" in attnames
                    or "current_revision" not in attnames
                    or not attnames
                ):
                    execute(
                        hq,
                        """
                        ALTER PUBLICATION pub_global_catalog SET TABLE
                            branches,
                            suppliers,
                            customers (customer_id, name, phone, email, province, address, tier, current_revision, created_at),
                            customer_history,
                            products,
                            product_media_blobs,
                            rbac_perms;
                        """,
                    )

            ensure_hq_unique_constraints(hq)
            setup_fdw_on_hq(hq)
            grant_hq_app_privileges(hq)
        _bootstrapped_nodes.add("pg-hq")

    # 2. Initialize each online branch shard (pg-cn1..2), routines, app role, Logical Replication Subscription, and seed local shards
    for node in BRANCH_NODES:
        if node.service not in online:
            continue
        if not force_reseed and node.service in _bootstrapped_nodes:
            continue
        try:
            with connect_branch_admin(node.branch_id) as cn:
                execute(cn, GLOBAL_TABLES_SQL)
                execute(cn, shard_tables_sql(node.branch_id))
                migrate_purchase_order_items_shard(cn, node.branch_id)
                migrate_warranty_history_shard(cn, node.branch_id)
                ensure_unique_index(cn, "serials", "uq_shard_serials_upper", "UPPER(serial_number)")
                execute(cn, SHARD_ROUTINES_SQL)
                ensure_app_role(cn)
                seed_branch_shard(cn, node.branch_id, node.code_id, force=force_reseed)
                grant_shard_app_privileges(cn)
                if "pg-hq" in online:
                    import logging as _logging
                    for _step in (_sync_shard_registries_and_accounts, _sync_shard_warranty_history_to_hq):
                        try:
                            with connect_hq_admin() as hq_hist:
                                _step(cn, hq_hist, node.branch_id)
                            cn.commit()
                        except Exception as exc:
                            try:
                                cn.rollback()
                            except Exception:
                                pass
                            _logging.getLogger(__name__).warning(
                                "%s failed for branch %s: %s", _step.__name__, node.branch_id, exc
                            )

            if "pg-hq" in online:
                # CREATE SUBSCRIPTION requires autocommit=True (cannot run inside transaction block)
                sub_conninfo = _subscription_conninfo()
                recover_lost_subscription(node, sub_conninfo)
                with connect_branch_admin(node.branch_id, autocommit=True) as cn_auto:
                    sub = fetch_one(cn_auto, "SELECT subconninfo FROM pg_subscription WHERE subname = 'sub_global_catalog'")
                    if not sub:
                        for attempt in range(4):
                            try:
                                execute(
                                    cn_auto,
                                    f"""
                                    CREATE SUBSCRIPTION sub_global_catalog
                                    CONNECTION '{sub_conninfo}'
                                    PUBLICATION pub_global_catalog
                                    WITH (slot_name = 'slot_cn{node.branch_id}_global', create_slot = true, enabled = true, copy_data = true);
                                    """,
                                )
                                break
                            except psycopg2.OperationalError:
                                if attempt == 3:
                                    raise
                                time.sleep(1.2)
                    else:
                        if sub.get("subconninfo") != sub_conninfo:
                            try:
                                execute(
                                    cn_auto,
                                    f"ALTER SUBSCRIPTION sub_global_catalog CONNECTION '{sub_conninfo}';",
                                )
                            except Exception:
                                pass
                        # Refresh publication metadata; copy_data=true only when customer_history or product_media_blobs is newly added
                        try:
                            has_ch_rel = fetch_one(
                                cn_auto,
                                """
                                SELECT 1 AS ok
                                FROM pg_subscription s
                                JOIN pg_subscription_rel sr ON sr.srsubid = s.oid
                                JOIN pg_class c ON c.oid = sr.srrelid
                                WHERE s.subname = 'sub_global_catalog'
                                  AND c.relname = 'customer_history'
                                """,
                            )
                            has_pmb_rel = fetch_one(
                                cn_auto,
                                """
                                SELECT 1 AS ok
                                FROM pg_subscription s
                                JOIN pg_subscription_rel sr ON sr.srsubid = s.oid
                                JOIN pg_class c ON c.oid = sr.srrelid
                                WHERE s.subname = 'sub_global_catalog'
                                  AND c.relname = 'product_media_blobs'
                                """,
                            )
                            copy_flag = "false" if (has_ch_rel and has_pmb_rel) else "true"
                            execute(
                                cn_auto,
                                f"ALTER SUBSCRIPTION sub_global_catalog REFRESH PUBLICATION WITH (copy_data = {copy_flag});",
                            )
                        except Exception:
                            pass

            # Idempotently clear any previously replicated customer password hashes on the shard without deleting rows
            with connect_branch_admin(node.branch_id) as cn_scrub:
                execute(cn_scrub, "UPDATE customers SET password_hash = NULL WHERE password_hash IS NOT NULL")

            _bootstrapped_nodes.add(node.service)
        except Exception as exc:
            print(f"[TechCore Bootstrap Warning] Shard {node.service} init skipped: {exc}")

    return len(online) == (1 + len(BRANCH_NODES))


if __name__ == "__main__":
    bootstrap_cluster()
    print(f"TechCore {1 + len(BRANCH_NODES)}-node PostgreSQL cluster bootstrapped successfully!")
