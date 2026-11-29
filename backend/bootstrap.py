import json
import time
import psycopg2
from backend.config import BRANCH_NODES, CODE_TO_BRANCH_ID, PG_DB, PG_PASS, PG_USER, get_hq_dsn, get_branch_dsn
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
    sha256      VARCHAR(64) PRIMARY KEY,
    object_key  TEXT NOT NULL UNIQUE,
    mime_type   TEXT NOT NULL,
    size_bytes  BIGINT NOT NULL DEFAULT 0,
    ref_count   INT NOT NULL DEFAULT 1,
    entity_hint TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_media_sha256_hash ON media_registry USING HASH (sha256);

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
    branch_id        INT NOT NULL CHECK (branch_id = {branch_id}),
    order_id         VARCHAR(30) NOT NULL,
    customer_id      VARCHAR(20),
    customer_name    TEXT,
    phone            TEXT,
    address          TEXT,
    staff_id         VARCHAR(20),
    order_type       TEXT,
    payment_method   TEXT,
    order_date_label TEXT,
    status           TEXT NOT NULL,
    total            NUMERIC(15,0) NOT NULL DEFAULT 0,
    source           TEXT NOT NULL DEFAULT 'pos',
    order_metadata   JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    build_photos     JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (branch_id, order_id)
);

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
    branch_id        INT NOT NULL,
    order_id         VARCHAR(30) NOT NULL,
    customer_id      VARCHAR(20),
    customer_name    TEXT,
    phone            TEXT,
    address          TEXT,
    staff_id         VARCHAR(20),
    order_type       TEXT,
    payment_method   TEXT,
    order_date_label TEXT,
    status           TEXT NOT NULL,
    total            NUMERIC(15,0) NOT NULL DEFAULT 0,
    source           TEXT NOT NULL DEFAULT 'pos',
    order_metadata   JSONB NOT NULL DEFAULT '{}'::jsonb,
    build_photos     JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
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


def wait_for_nodes(timeout_sec: int = 45):
    deadline = time.time() + timeout_sec
    dsns = [("pg-hq", get_hq_dsn())] + [(n.service, get_branch_dsn(n.branch_id)) for n in BRANCH_NODES]
    for name, dsn in dsns:
        while True:
            try:
                c = psycopg2.connect(**dsn)
                c.close()
                break
            except Exception as exc:
                if time.time() > deadline:
                    raise RuntimeError(f"Timed out waiting for node {name}: {exc}") from exc
                time.sleep(1.0)


def seed_global_hq(conn, force: bool = False):
    meta = fetch_one(conn, "SELECT meta_val FROM cluster_meta WHERE meta_key = 'seeded_v1'")
    if meta and not force:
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
    if has_inv and not force:
        return

    if force:
        execute(conn, "TRUNCATE TABLE warranties, serials, purchase_orders, order_items, orders, staff, branch_inventory")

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
        execute(
            conn,
            f"""
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_foreign_server WHERE srvname = '{srv_name}') THEN
                CREATE SERVER {srv_name} FOREIGN DATA WRAPPER postgres_fdw
                  OPTIONS (host '{node.service}', port '5432', dbname '{PG_DB}');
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
                    "orders": "branch_id INT NOT NULL, order_id VARCHAR(30) NOT NULL, customer_id VARCHAR(20), customer_name TEXT, phone TEXT, address TEXT, staff_id VARCHAR(20), order_type TEXT, payment_method TEXT, order_date_label TEXT, status TEXT NOT NULL, total NUMERIC(15,0) NOT NULL, source TEXT NOT NULL, order_metadata JSONB NOT NULL, build_photos JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL",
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


def bootstrap_cluster(force_reseed: bool = False):
    wait_for_nodes()

    # 1. Initialize pg-hq global schema, seed, and Logical Replication Publication
    with connect_hq() as hq:
        execute(hq, GLOBAL_TABLES_SQL)
        execute(hq, HQ_COORDINATOR_SQL)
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

    # 2. Initialize each branch shard (pg-cn1..5), create Logical Replication Subscription, and seed local shards
    for node in BRANCH_NODES:
        with connect_branch(node.branch_id) as cn:
            execute(cn, GLOBAL_TABLES_SQL)
            execute(cn, shard_tables_sql(node.branch_id))
            seed_branch_shard(cn, node.branch_id, node.code_id, force=force_reseed)

        # CREATE SUBSCRIPTION requires autocommit=True (cannot run inside transaction block)
        with connect_branch(node.branch_id, autocommit=True) as cn_auto:
            sub = fetch_one(cn_auto, "SELECT 1 AS ok FROM pg_subscription WHERE subname = 'sub_global_catalog'")
            if not sub:
                for attempt in range(4):
                    try:
                        execute(
                            cn_auto,
                            f"""
                            CREATE SUBSCRIPTION sub_global_catalog
                            CONNECTION 'host=pg-hq port=5432 dbname={PG_DB} user={PG_USER} password={PG_PASS}'
                            PUBLICATION pub_global_catalog
                            WITH (slot_name = 'slot_cn{node.branch_id}_global', create_slot = true, enabled = true, copy_data = true);
                            """,
                        )
                        break
                    except psycopg2.OperationalError:
                        if attempt == 3:
                            raise
                        time.sleep(1.2)

    # 3. Configure postgres_fdw + Declarative LIST Partitioning on pg-hq pointing to pg-cn1..5
    with connect_hq() as hq:
        setup_fdw_on_hq(hq)


if __name__ == "__main__":
    bootstrap_cluster()
    print("TechCore 6-node PostgreSQL cluster bootstrapped successfully!")
