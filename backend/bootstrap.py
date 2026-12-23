import json
import time
import psycopg2
from backend.config import (
    BRANCH_NODES,
    CODE_TO_BRANCH_ID,
    PG_DB,
    PG_PASS,
    PG_USER,
    get_branch_dsn,
    get_branch_fdw_target,
    get_hq_dsn,
    get_hq_replication_target,
)
from backend.db import connect_hq, connect_branch, execute, fetch_one
from backend import seed_data

GLOBAL_TABLES_SQL = """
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
    customer_id VARCHAR(20) PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    email       TEXT,
    province    TEXT,
    address     TEXT,
    password_hash TEXT,
    tier        TEXT NOT NULL DEFAULT 'Thành viên',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS address TEXT;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS province TEXT;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS password_hash TEXT;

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

CREATE INDEX IF NOT EXISTS idx_products_specs_gin ON products USING gin (specifications jsonb_path_ops);
CREATE INDEX IF NOT EXISTS idx_products_cat_price ON products (category, price);
CREATE INDEX IF NOT EXISTS idx_products_fts_gin ON products USING gin (to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(brand, '') || ' ' || coalesce(category, '')));
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers (phone);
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
CREATE INDEX IF NOT EXISTS idx_media_sha256_hash ON media_registry USING HASH (sha256);

-- Single Source of Truth for entity <-> media object references (replaces manual ref_count drift)
CREATE TABLE IF NOT EXISTS media_links (
    sha256      VARCHAR(64) NOT NULL REFERENCES media_registry(sha256) ON DELETE CASCADE,
    entity_type VARCHAR(30) NOT NULL,
    entity_id   VARCHAR(60) NOT NULL,
    branch_id   INT NOT NULL DEFAULT 1,
    branch_code VARCHAR(15) NOT NULL DEFAULT 'HCM01',
    filename    TEXT NOT NULL DEFAULT '',
    caption     TEXT NOT NULL DEFAULT '',
    tags        JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (sha256, entity_type, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_media_links_entity ON media_links (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_media_links_branch ON media_links (branch_id);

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
    transfer_id     VARCHAR(30) PRIMARY KEY,
    from_branch_id  INT NOT NULL,
    to_branch_id    INT NOT NULL,
    sku             VARCHAR(40) NOT NULL,
    qty             INT NOT NULL CHECK (qty > 0),
    time_label      TEXT,
    status          TEXT NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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

CREATE SEQUENCE IF NOT EXISTS seq_transfer_id START WITH 100 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_customer_id START WITH 100 INCREMENT BY 1;
CREATE SEQUENCE IF NOT EXISTS seq_pc_sku_id START WITH 1000 INCREMENT BY 1;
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
    customer_name     TEXT,
    phone             TEXT,
    address           TEXT,
    staff_id          VARCHAR(20),
    order_type        TEXT,
    payment_method    TEXT,
    order_date_label  TEXT,
    status            TEXT NOT NULL,
    total             NUMERIC(15,0) NOT NULL DEFAULT 0,
    source            TEXT NOT NULL DEFAULT 'pos',
    order_metadata    JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    build_photos      JSONB NOT NULL DEFAULT '[]'::jsonb,
    client_request_id VARCHAR(80),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id)
);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(80);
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

CREATE TABLE IF NOT EXISTS purchase_orders (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    po_id         VARCHAR(30) NOT NULL,
    supplier_id   VARCHAR(20),
    staff_id      VARCHAR(20),
    po_date_label TEXT,
    note          TEXT,
    items         JSONB NOT NULL DEFAULT '[]'::jsonb,
    PRIMARY KEY (branch_id, po_id)
);

CREATE TABLE IF NOT EXISTS serials (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    serial_number VARCHAR(60) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    status        VARCHAR(30) NOT NULL,
    purchase_id   VARCHAR(30),
    order_id      VARCHAR(30),
    sold_date     TEXT,
    warranty_end  TEXT,
    PRIMARY KEY (branch_id, serial_number)
);

CREATE TABLE IF NOT EXISTS warranties (
    branch_id     INT NOT NULL CHECK (branch_id = {branch_id}),
    warranty_id   VARCHAR(30) NOT NULL,
    serial_number VARCHAR(60),
    customer_id   VARCHAR(20),
    issue         TEXT,
    received_date TEXT,
    status        TEXT,
    service_log   JSONB NOT NULL DEFAULT '[]'::jsonb,
    PRIMARY KEY (branch_id, warranty_id)
);

CREATE INDEX IF NOT EXISTS idx_shard_orders_status ON orders (branch_id, status);
CREATE INDEX IF NOT EXISTS idx_shard_inv_qty ON branch_inventory (branch_id, qty);
CREATE INDEX IF NOT EXISTS idx_shard_serials_sku ON serials (sku, status);
CREATE INDEX IF NOT EXISTS idx_shard_warranties_sn ON warranties (serial_number);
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
    customer_name     TEXT,
    phone             TEXT,
    address           TEXT,
    staff_id          VARCHAR(20),
    order_type        TEXT,
    payment_method    TEXT,
    order_date_label  TEXT,
    status            TEXT NOT NULL,
    total             NUMERIC(15,0) NOT NULL DEFAULT 0,
    source            TEXT NOT NULL DEFAULT 'pos',
    order_metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    build_photos      JSONB NOT NULL DEFAULT '[]'::jsonb,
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

CREATE TABLE IF NOT EXISTS purchase_orders (
    branch_id     INT NOT NULL,
    po_id         VARCHAR(30) NOT NULL,
    supplier_id   VARCHAR(20),
    staff_id      VARCHAR(20),
    po_date_label TEXT,
    note          TEXT,
    items         JSONB NOT NULL DEFAULT '[]'::jsonb
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS serials (
    branch_id     INT NOT NULL,
    serial_number VARCHAR(60) NOT NULL,
    sku           VARCHAR(40) NOT NULL,
    status        VARCHAR(30) NOT NULL,
    purchase_id   VARCHAR(30),
    order_id      VARCHAR(30),
    sold_date     TEXT,
    warranty_end  TEXT
) PARTITION BY LIST (branch_id);

CREATE TABLE IF NOT EXISTS warranties (
    branch_id     INT NOT NULL,
    warranty_id   VARCHAR(30) NOT NULL,
    serial_number VARCHAR(60),
    customer_id   VARCHAR(20),
    issue         TEXT,
    received_date TEXT,
    status        TEXT,
    service_log   JSONB NOT NULL DEFAULT '[]'::jsonb
) PARTITION BY LIST (branch_id);
"""


def wait_for_nodes(timeout_sec: int = 12, allow_partial: bool = True):
    """Wait until pg-hq and branch shards are reachable.
    When allow_partial=True, unreachable remote shards (e.g. Machine B not started yet)
    are skipped after a short probe instead of blocking startup for 45 seconds."""
    dsns = [("pg-hq", get_hq_dsn())] + [(n.service, get_branch_dsn(n.branch_id)) for n in BRANCH_NODES]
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


def _backfill_product_specs_jsonb(conn):
    for sku, attrs in seed_data.PRODUCT_SPECS_JSONB.items():
        execute(
            conn,
            "UPDATE products SET specifications = COALESCE(specifications, '{}'::jsonb) || %s::jsonb WHERE sku = %s",
            (json.dumps(attrs), sku),
        )


def seed_global_hq(conn, force: bool = False):
    meta = fetch_one(conn, "SELECT meta_val FROM cluster_meta WHERE meta_key = 'seeded_v1'")
    if meta and not force:
        _backfill_product_specs_jsonb(conn)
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
        return

    if force:
        execute(conn, "TRUNCATE TABLE transfers, rbac_perms, products, customers, suppliers, branches")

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
        execute(
            conn,
            """
            INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, time_label, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (transfer_id) DO UPDATE SET status = EXCLUDED.status
            """,
            (t["id"], CODE_TO_BRANCH_ID[t["from"]], CODE_TO_BRANCH_ID[t["to"]], t["sku"], t["qty"], t["time"], t["status"]),
        )

    execute(
        conn,
        "INSERT INTO cluster_meta (meta_key, meta_val) VALUES ('seeded_v1', '1') ON CONFLICT (meta_key) DO UPDATE SET meta_val = '1', updated_at = NOW()",
    )


def seed_branch_shard(conn, branch_id: int, code_id: str, force: bool = False):
    has_inv = fetch_one(conn, "SELECT 1 AS ok FROM branch_inventory LIMIT 1")
    sentinel_order = "DH-2611-085" if code_id == "HCM01" else "DH-2611-086"
    has_v2 = fetch_one(conn, "SELECT 1 AS ok FROM orders WHERE order_id = %s LIMIT 1", (sentinel_order,))
    if has_inv and has_v2 and not force:
        return

    if force:
        execute(conn, "TRUNCATE TABLE warranties, serials, purchase_orders, order_items, orders, staff, branch_inventory")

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

    for o in seed_data.ORDERS:
        if o["branch"] == code_id:
            total = sum(it["qty"] * it["price"] for it in o["items"])
            meta = {"channel": o.get("channel") or "POS"}
            execute(
                conn,
                """
                INSERT INTO orders (branch_id, order_id, customer_id, staff_id, order_type, payment_method, order_date_label, status, total, source, order_metadata, build_photos)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pos', %s::jsonb, '[]'::jsonb)
                ON CONFLICT (branch_id, order_id) DO NOTHING
                """,
                (branch_id, o["id"], o["customerId"], o.get("staffId"), o["orderType"], o["paymentMethod"], o["date"], o["status"], total, json.dumps(meta)),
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

    for po in seed_data.PURCHASE_ORDERS:
        if po["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (branch_id, po_id) DO NOTHING
                """,
                (branch_id, po["id"], po["supplierId"], po.get("staffId"), po["date"], po.get("note", ""), json.dumps(po["items"])),
            )

    for sr in seed_data.SERIALS:
        if sr["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (branch_id, serial_number) DO NOTHING
                """,
                (branch_id, sr["serial"], sr["sku"], sr["status"], sr.get("purchaseId"), sr.get("orderId"), sr.get("soldDate"), sr.get("warrantyEnd")),
            )

    for w in seed_data.WARRANTIES:
        if w["branch"] == code_id:
            execute(
                conn,
                """
                INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
                VALUES (%s, %s, %s, %s, %s, %s, %s, '[]'::jsonb)
                ON CONFLICT (branch_id, warranty_id) DO NOTHING
                """,
                (branch_id, w["id"], w["serial"], w["customerId"], w["issue"], w["receivedDate"], w["status"]),
            )


def setup_fdw_on_hq(conn):
    execute(conn, FDW_PARENT_TABLES_SQL)
    partition_targets = [
        "branch_inventory",
        "staff",
        "orders",
        "order_items",
        "purchase_orders",
        "serials",
        "warranties",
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
        execute(
            conn,
            f"CREATE USER MAPPING IF NOT EXISTS FOR {PG_USER} SERVER {srv_name} OPTIONS (user '{PG_USER}', password '{PG_PASS}');",
        )
        for tbl in partition_targets:
            part_name = f"{tbl}_cn{node.branch_id}"
            exists = fetch_one(conn, "SELECT 1 AS ok FROM pg_class WHERE relname = %s", (part_name,))
            if not exists:
                # Fetch column list from parent partitioned table cleanly via LIKE
                cols_sql = {
                    "branch_inventory": "branch_id INT NOT NULL, sku VARCHAR(40) NOT NULL, qty INT NOT NULL, updated_at TIMESTAMPTZ NOT NULL",
                    "staff": "branch_id INT NOT NULL, staff_id VARCHAR(20) NOT NULL, name TEXT NOT NULL, email TEXT, role_title TEXT, rbac_role VARCHAR(20) NOT NULL, shift TEXT, performance TEXT",
                    "orders": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, customer_id VARCHAR(20), customer_name TEXT, phone TEXT, address TEXT, staff_id VARCHAR(20), order_type TEXT, payment_method TEXT, order_date_label TEXT, status TEXT NOT NULL, total NUMERIC(15,0) NOT NULL, source TEXT NOT NULL, order_metadata JSONB NOT NULL, build_photos JSONB NOT NULL, client_request_id VARCHAR(80), created_at TIMESTAMPTZ NOT NULL",
                    "order_items": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, sku VARCHAR(40) NOT NULL, qty INT NOT NULL, unit_price NUMERIC(14,0) NOT NULL, item_snapshot JSONB NOT NULL",
                    "purchase_orders": "branch_id INT NOT NULL, po_id VARCHAR(30) NOT NULL, supplier_id VARCHAR(20), staff_id VARCHAR(20), po_date_label TEXT, note TEXT, items JSONB NOT NULL",
                    "serials": "branch_id INT NOT NULL, serial_number VARCHAR(60) NOT NULL, sku VARCHAR(40) NOT NULL, status VARCHAR(30) NOT NULL, purchase_id VARCHAR(30), order_id VARCHAR(30), sold_date TEXT, warranty_end TEXT",
                    "warranties": "branch_id INT NOT NULL, warranty_id VARCHAR(30) NOT NULL, serial_number VARCHAR(60), customer_id VARCHAR(20), issue TEXT, received_date TEXT, status TEXT, service_log JSONB NOT NULL",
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


HQ_ROUTINES_SQL = """
CREATE TABLE IF NOT EXISTS hq_audit_logs (
    log_id       SERIAL PRIMARY KEY,
    target_table TEXT NOT NULL,
    entity_id    TEXT NOT NULL,
    action       TEXT NOT NULL,
    detail       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
    SET status = 'TrongKho', order_id = NULL, sold_date = NULL, warranty_end = NULL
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

CREATE OR REPLACE PROCEDURE sp_tiep_nhan_bao_hanh(
    p_branch_id INT,
    p_warranty_id VARCHAR,
    p_serial_number VARCHAR,
    p_customer_id VARCHAR,
    p_issue TEXT,
    p_received_date TEXT
) LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
    VALUES (p_branch_id, p_warranty_id, p_serial_number, p_customer_id, p_issue, p_received_date, 'Đang kiểm tra', '[]'::jsonb)
    ON CONFLICT (branch_id, warranty_id) DO UPDATE SET issue = EXCLUDED.issue, status = EXCLUDED.status;

    UPDATE serials SET status = 'BaoHanh' WHERE branch_id = p_branch_id AND serial_number = p_serial_number;

    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
    VALUES (p_branch_id, 'warranties', p_warranty_id, 'SP_CREATE_RMA', jsonb_build_object('serial', p_serial_number, 'customer_id', p_customer_id));
END;
$$;
"""


_bootstrapped_nodes = set()


def get_bootstrapped_nodes():
    return set(_bootstrapped_nodes)


def bootstrap_cluster(force_reseed: bool = False, timeout_sec: int = 12):
    global _bootstrapped_nodes
    if force_reseed:
        _bootstrapped_nodes = set()

    online = wait_for_nodes(timeout_sec=timeout_sec, allow_partial=True)
    if not online:
        raise RuntimeError("No PostgreSQL nodes are reachable (pg-hq and all branch shards offline)")

    # 1. Initialize pg-hq global schema, routines, seed, and Logical Replication Publication
    if "pg-hq" in online and (force_reseed or "pg-hq" not in _bootstrapped_nodes):
        with connect_hq() as hq:
            execute(hq, GLOBAL_TABLES_SQL)
            execute(hq, HQ_COORDINATOR_SQL)
            execute(hq, HQ_ROUTINES_SQL)
            seed_global_hq(hq, force=force_reseed)
            execute(
                hq,
                """
                DO $$
                BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'pub_global_catalog') THEN
                    CREATE PUBLICATION pub_global_catalog FOR TABLE branches, suppliers, customers, products, rbac_perms;
                  END IF;
                END $$;
                """,
            )
            setup_fdw_on_hq(hq)
        _bootstrapped_nodes.add("pg-hq")

    # 2. Initialize each online branch shard (pg-cn1..2), routines, Logical Replication Subscription, and seed local shards
    for node in BRANCH_NODES:
        if node.service not in online:
            continue
        if not force_reseed and node.service in _bootstrapped_nodes:
            continue
        try:
            with connect_branch(node.branch_id) as cn:
                execute(cn, GLOBAL_TABLES_SQL)
                execute(cn, shard_tables_sql(node.branch_id))
                execute(cn, SHARD_ROUTINES_SQL)
                seed_branch_shard(cn, node.branch_id, node.code_id, force=force_reseed)

            if "pg-hq" in online:
                # CREATE SUBSCRIPTION requires autocommit=True (cannot run inside transaction block)
                hq_repl_host, hq_repl_port = get_hq_replication_target()
                sub_conninfo = f"host={hq_repl_host} port={hq_repl_port} dbname={PG_DB} user={PG_USER} password={PG_PASS}"
                with connect_branch(node.branch_id, autocommit=True) as cn_auto:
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
                    elif sub.get("subconninfo") != sub_conninfo:
                        try:
                            execute(
                                cn_auto,
                                f"ALTER SUBSCRIPTION sub_global_catalog CONNECTION '{sub_conninfo}';",
                            )
                        except Exception:
                            pass
            _bootstrapped_nodes.add(node.service)
        except Exception as exc:
            print(f"[TechCore Bootstrap Warning] Shard {node.service} init skipped: {exc}")

    return len(online) == (1 + len(BRANCH_NODES))


if __name__ == "__main__":
    bootstrap_cluster()
    print(f"TechCore {1 + len(BRANCH_NODES)}-node PostgreSQL cluster bootstrapped successfully!")
