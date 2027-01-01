from datetime import datetime
import hashlib
import hmac
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import psycopg2
from backend.config import (
    BRANCH_NODES,
    BRANCH_ID_TO_CODE,
    BRANCH_ID_TO_NODE,
    CODE_TO_BRANCH_ID,
    get_branch_dsn,
    get_hq_dsn,
    get_hq_replication_target,
)
from backend.db import (
    connect_branch,
    connect_branch_admin,
    connect_hq,
    connect_hq_admin,
    execute,
    fetch_all,
    fetch_one,
    get_circuit_breaker_status,
)
from backend import seed_data
from backend.consistency import (
    abort_web_saga,
    cancel_web_saga,
    claim_staff,
    commit_web_saga,
    ensure_hq_customer,
    find_customer_by_phone,
    find_customers_by_phone,
    open_web_saga,
    record_web_hold,
    recover_web_sagas,
    relink_customer_on_shard,
    settle_web_saga,
)
from backend.bootstrap import (
    bootstrap_cluster,
    compute_warranty_end,
    derive_serial_warranty_dates,
    extract_sold_date,
)

BASE_SKU_SET = {p["sku"] for p in seed_data.PRODUCTS}


class ServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400, headers: Optional[Dict[str, str]] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.headers = headers


_req_locks_guard = threading.Lock()
_req_locks: Dict[str, threading.Lock] = {}


def _get_request_lock(key: str) -> threading.Lock:
    with _req_locks_guard:
        if len(_req_locks) > 4096:
            # Prune unheld locks to bound memory
            for k in list(_req_locks.keys()):
                lk = _req_locks[k]
                if not lk.locked():
                    del _req_locks[k]
        lk = _req_locks.get(key)
        if lk is None:
            lk = threading.Lock()
            _req_locks[key] = lk
        return lk


def _pg_err_msg(exc: Exception) -> str:
    msg = getattr(getattr(exc, "diag", None), "message_primary", None)
    if msg:
        return str(msg).strip()
    raw = str(exc or "").strip()
    return raw.splitlines()[0] if raw else "Lỗi cơ sở dữ liệu."


def _resolve_branch_id(branch_code: str) -> int:
    code = str(branch_code or "").strip().upper()
    bid = CODE_TO_BRANCH_ID.get(code)
    if not bid:
        raise ServiceError(f"Chi nhánh không hợp lệ: {branch_code}", 400)
    return bid


def _now_label() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


def _today_label() -> str:
    return datetime.now().strftime("%d/%m/%Y")


def _calc_warranty_end(months: int) -> str:
    return compute_warranty_end(_today_label(), months) or ""


def _resolve_warranty_months(item_snapshot: Any, product_warranty: Any) -> int:
    snap = _safe_json(item_snapshot, {})
    if isinstance(snap, dict) and snap.get("warranty") is not None:
        try:
            w_val = int(snap["warranty"])
            if w_val > 0:
                return w_val
        except (TypeError, ValueError):
            pass
    if product_warranty is not None:
        try:
            w_val = int(product_warranty)
            if w_val > 0:
                return w_val
        except (TypeError, ValueError):
            pass
    return 36


def _fetch_serial_meta_with_dates(
    cn,
    branch_id: int,
    serial_numbers_upper: List[str],
) -> Dict[str, Dict[str, Any]]:
    """
    Fetch serial metadata on a branch shard and derive `sold_date` and `warranty_end`
    from the linked `orders` row + `order_items.item_snapshot` / `products.warranty`.
    """
    clean_sns = [str(s or "").strip().upper() for s in serial_numbers_upper if str(s or "").strip()]
    if not clean_sns:
        return {}
    rows = fetch_all(
        cn,
        """
        SELECT
            s.serial_number,
            s.sku,
            s.status,
            s.order_id,
            o.customer_id AS order_customer_id,
            o.order_date_label,
            o.created_at AS order_created_at,
            oi.item_snapshot AS order_item_snapshot,
            p.warranty AS product_warranty
        FROM serials s
        LEFT JOIN orders o
          ON o.branch_id = s.branch_id AND o.order_id = s.order_id
        LEFT JOIN order_items oi
          ON oi.branch_id = s.branch_id AND oi.order_id = s.order_id AND oi.sku = s.sku
        LEFT JOIN products p
          ON p.sku = s.sku
        WHERE s.branch_id = %s AND UPPER(s.serial_number) = ANY(%s)
        """,
        (branch_id, clean_sns),
    )
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        w_months = _resolve_warranty_months(r.get("order_item_snapshot"), r.get("product_warranty"))
        sold_date, warranty_end = derive_serial_warranty_dates(
            r.get("order_id"),
            r.get("order_date_label"),
            r.get("order_created_at"),
            w_months,
        )
        out[str(r["serial_number"]).strip().upper()] = {
            "serial_number": r["serial_number"],
            "sku": r["sku"],
            "status": r["status"],
            "order_id": r.get("order_id"),
            "order_customer_id": r.get("order_customer_id"),
            "sold_date": sold_date,
            "warranty_end": warranty_end,
        }
    return out


def _safe_json(val, default):
    if val is None:
        return default
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(val)
    except Exception:
        return default


def _is_static_asset_path(val: Optional[str]) -> bool:
    s = str(val or "").strip()
    return s.startswith("assets/") or s.startswith("/assets/")


def _is_media_hash_url(val: Optional[str]) -> bool:
    return str(val or "").strip().startswith("/api/media/hash/")


def _norm_address(val: Optional[str]) -> str:
    return " ".join(str(val or "").strip().lower().split())


def _extract_delivery_address(address: str, raw_address: str, customer_address: str) -> Optional[str]:
    """
    Keep a delivery address on `orders.delivery_address` ONLY when it differs from the
    customer's recorded address at the order's customer_revision (or for pickup/guest orders).
    """
    addr_clean = str(address or "").strip()
    raw_clean = str(raw_address or "").strip()
    cust_norm = _norm_address(customer_address)
    if not addr_clean:
        if raw_clean and (not cust_norm or _norm_address(raw_clean) != cust_norm):
            return raw_clean
        return None
    if cust_norm:
        if _norm_address(addr_clean) == cust_norm:
            return None
        if raw_clean and _norm_address(raw_clean) == cust_norm:
            if addr_clean.lower().startswith("giao tận nơi:"):
                return None
    return addr_clean


def _fetch_customer_history_for_orders(
    cn,
    order_rows: List[Dict[str, Any]],
) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """
    Fetch `(customer_id, revision)` snapshots for the given order rows from the shard's
    replicated `customer_history` table, falling back best-effort to `pg-hq` only for
    any keys not yet replicated (e.g. immediately after customer creation/update).
    """
    needed: set[Tuple[str, int]] = set()
    for o in order_rows:
        cid = o.get("customer_id")
        crev = o.get("customer_revision")
        if cid and crev is not None:
            needed.add((str(cid), int(crev)))
    if not needed:
        return {}

    history_map: Dict[Tuple[str, int], Dict[str, Any]] = {}
    cids = sorted({k[0] for k in needed})
    try:
        rows = fetch_all(
            cn,
            """
            SELECT customer_id, revision, name, phone, email, province, address, tier
            FROM customer_history
            WHERE customer_id = ANY(%s)
            """,
            (cids,),
        )
        for r in rows:
            key = (str(r["customer_id"]), int(r["revision"]))
            if key in needed:
                history_map[key] = r
    except Exception:
        pass

    missing = needed - set(history_map.keys())
    if missing:
        missing_cids = sorted({k[0] for k in missing})
        try:
            with connect_hq() as hq:
                hq_rows = fetch_all(
                    hq,
                    """
                    SELECT customer_id, revision, name, phone, email, province, address, tier
                    FROM customer_history
                    WHERE customer_id = ANY(%s)
                    """,
                    (missing_cids,),
                )
                for r in hq_rows:
                    key = (str(r["customer_id"]), int(r["revision"]))
                    if key in missing:
                        history_map[key] = r
        except Exception:
            pass
    return history_map


def _fetch_order_build_photos_map(
    cn,
    branch_id: int,
    order_ids: Optional[List[str]] = None,
) -> Dict[str, List[str]]:
    if order_ids is not None and not order_ids:
        return {}
    if order_ids is None:
        rows = fetch_all(
            cn,
            """
            SELECT order_id, photo_url
            FROM order_build_photos
            WHERE branch_id = %s
            ORDER BY order_id, photo_seq ASC
            """,
            (branch_id,),
        )
    else:
        rows = fetch_all(
            cn,
            """
            SELECT order_id, photo_url
            FROM order_build_photos
            WHERE branch_id = %s AND order_id = ANY(%s)
            ORDER BY order_id, photo_seq ASC
            """,
            (branch_id, order_ids),
        )
    out: Dict[str, List[str]] = {}
    for r in rows:
        url = str(r.get("photo_url") or "").strip()
        if url:
            out.setdefault(r["order_id"], []).append(url)
    return out


def _resolve_order_customer_info(
    order_row: Dict[str, Any],
    history_map: Dict[Tuple[str, int], Dict[str, Any]],
    customers_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[str, str, str, str]:
    """
    Resolve `(customer_name, phone, effective_address, history_address)` for an order row
    from `(customer_id, customer_revision)` -> `customer_history` + `orders.delivery_address`.
    Guest orders (`customer_id IS NULL`) read their contact info from `order_metadata`.
    """
    cid = order_row.get("customer_id")
    crev = order_row.get("customer_revision")
    meta = _safe_json(order_row.get("order_metadata"), {})

    if cid:
        hist = history_map.get((str(cid), int(crev))) if crev is not None else None
        if hist:
            c_name = hist.get("name") or ""
            c_phone = hist.get("phone") or ""
            hist_addr = hist.get("address") or ""
        else:
            pending = meta.get("pendingCustomer") if isinstance(meta.get("pendingCustomer"), dict) else {}
            cur_c = (customers_by_id or {}).get(str(cid)) or {}
            c_name = pending.get("name") or cur_c.get("name") or ""
            c_phone = pending.get("phone") or cur_c.get("phone") or ""
            hist_addr = pending.get("address") or cur_c.get("address") or ""
    else:
        c_name = str(meta.get("guestName") or "")
        c_phone = str(meta.get("guestPhone") or "")
        hist_addr = ""

    deliv = str(order_row.get("delivery_address") or "").strip()
    if deliv:
        eff_addr = deliv
    elif (order_row.get("source") or "") == "web" or str(order_row.get("order_id") or "").startswith("DH-WEB"):
        eff_addr = hist_addr
    else:
        eff_addr = ""
    return c_name, c_phone, eff_addr, hist_addr


def get_cluster_status() -> Dict[str, Any]:
    nodes = []
    replication = []
    fdw_partitions = []

    hq_online = False
    hq_products = 0
    hq_customers = 0
    hq_transfers = 0
    hq_err = ""
    try:
        with connect_hq() as hq:
            hq_online = True
            hq_products = (fetch_one(hq, "SELECT COUNT(*) AS c FROM products WHERE NOT is_deleted") or {}).get("c", 0)
            hq_customers = (fetch_one(hq, "SELECT COUNT(*) AS c FROM customers") or {}).get("c", 0)
            hq_transfers = (fetch_one(hq, "SELECT COUNT(*) AS c FROM transfers") or {}).get("c", 0)
            fdw_partitions = fetch_all(
                hq,
                """
                SELECT p.relname AS parent_table, c.relname AS foreign_partition,
                       fs.srvname AS remote_server
                FROM pg_inherits i
                JOIN pg_class p ON p.oid = i.inhparent
                JOIN pg_class c ON c.oid = i.inhrelid
                JOIN pg_foreign_table ft ON ft.ftrelid = c.oid
                JOIN pg_foreign_server fs ON fs.oid = ft.ftserver
                WHERE p.relname IN ('orders', 'branch_inventory', 'warranties')
                ORDER BY p.relname, c.relname
                """,
            )
        try:
            with connect_hq_admin() as hq_adm:
                replication = fetch_all(
                    hq_adm,
                    """
                    SELECT application_name, state, sync_state,
                           sent_lsn::text, write_lsn::text, replay_lsn::text
                    FROM pg_stat_replication
                    ORDER BY application_name
                    """,
                )
        except Exception:
            replication = []
    except Exception as exc:
        hq_err = str(exc)

    hq_dsn = get_hq_dsn()
    hq_repl_host, hq_repl_port = get_hq_replication_target()
    hq_display_host = hq_repl_host if hq_repl_host != "pg-hq" else hq_dsn["host"]
    hq_display_port = hq_repl_port if hq_repl_host != "pg-hq" else 55400

    if not hq_online:
        nodes.append({
            "node": "pg-hq",
            "role": "HQ Coordinator (Master & FDW)",
            "branchId": 0,
            "host": hq_display_host,
            "port": hq_display_port,
            "online": False,
            "error": hq_err,
        })

    if hq_online:
        nodes.append({
            "node": "pg-hq",
            "role": "HQ Master + postgres_fdw",
            "branchId": 0,
            "branchCode": "HQ-MASTER",
            "host": hq_display_host,
            "port": hq_display_port,
            "online": True,
            "counts": {"products": hq_products, "customers": hq_customers, "transfers": hq_transfers},
        })

    online_count = 1 if hq_online else 0
    for bn in BRANCH_NODES:
        b_dsn = get_branch_dsn(bn.branch_id)
        b_host = b_dsn["host"]
        b_port = b_dsn["port"] if b_host not in ("127.0.0.1", "localhost", bn.service) else bn.host_port
        try:
            with connect_branch(bn.branch_id) as cn:
                orders_cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM orders") or {}).get("c", 0)
                inv_cnt = (fetch_one(cn, "SELECT COALESCE(SUM(qty), 0) AS s, COUNT(*) AS c FROM branch_inventory") or {})
                serial_cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM serials") or {}).get("c", 0)
                rma_cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM warranties") or {}).get("c", 0)
                prod_rep_cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM products WHERE NOT is_deleted") or {}).get("c", 0)
                sub = None
                try:
                    with connect_branch_admin(bn.branch_id) as cn_adm:
                        sub = fetch_one(cn_adm, "SELECT subname, subenabled FROM pg_subscription WHERE subname = 'sub_global_catalog'")
                except Exception:
                    sub = None
                online_count += 1
                nodes.append({
                    "node": bn.service,
                    "role": f"Shard CN{bn.branch_id} ({bn.code_id})",
                    "branchId": bn.branch_id,
                    "branchCode": bn.branch_code,
                    "codeId": bn.code_id,
                    "name": bn.name,
                    "host": b_host,
                    "port": b_port,
                    "online": True,
                    "subscription": sub["subname"] if sub else None,
                    "counts": {
                        "orders": orders_cnt,
                        "inventorySkus": inv_cnt.get("c", 0),
                        "inventoryUnits": int(inv_cnt.get("s", 0)),
                        "serials": serial_cnt,
                        "warranties": rma_cnt,
                        "replicatedProducts": prod_rep_cnt,
                    },
                })
        except Exception as exc:
            nodes.append({
                "node": bn.service,
                "role": f"Shard CN{bn.branch_id} ({bn.code_id})",
                "branchId": bn.branch_id,
                "branchCode": bn.branch_code,
                "codeId": bn.code_id,
                "name": bn.name,
                "host": b_host,
                "port": b_port,
                "online": False,
                "error": str(exc),
            })

    try:
        from backend.unstructured import get_unstructured_cluster_stats
        polyglot = get_unstructured_cluster_stats()
    except Exception:
        polyglot = {"mongodb": {"online": False}, "minio": {"online": False}, "dedup": {"uniqueObjects": 0, "totalReferences": 0, "savedDuplicates": 0}}

    extra_on = (1 if polyglot.get("mongodb", {}).get("online") else 0) + (1 if polyglot.get("minio", {}).get("online") else 0)
    total_shards = len(BRANCH_NODES)
    total_pg_nodes = 1 + total_shards
    shard_online_count = online_count - (1 if hq_online else 0)
    autonomy_mode = "NORMAL" if hq_online else ("LOCAL_AUTONOMY" if shard_online_count > 0 else "OFFLINE")
    autonomy_notice = (
        f"pg-hq đang ngoại tuyến — {shard_online_count}/{total_shards} shard chi nhánh vẫn hoạt động tự trị cục bộ (Local Autonomy) bằng bản sao danh mục & dữ liệu kho/đơn hàng tại chỗ."
        if autonomy_mode == "LOCAL_AUTONOMY"
        else ""
    )
    return {
        "totalNodes": total_pg_nodes,
        "onlineNodes": online_count,
        "hqOnline": hq_online,
        "totalShards": total_shards,
        "onlineShards": shard_online_count,
        "autonomyMode": autonomy_mode,
        "autonomyNotice": autonomy_notice,
        "allEnginesTotal": total_pg_nodes + 2,
        "allEnginesOnline": online_count + extra_on,
        "nodes": nodes,
        "replication": replication,
        "fdwPartitionsCount": len(fdw_partitions),
        "fdwPartitions": fdw_partitions,
        "polyglot": polyglot,
        "circuitBreakers": get_circuit_breaker_status(),
    }


def run_query_demo(mode: str, branch_id: int = 2) -> Dict[str, Any]:
    total_shards = len(BRANCH_NODES)
    branch_id = max(1, min(total_shards, int(branch_id or total_shards)))
    if mode == "local_autonomy":
        hq_online = False
        try:
            with connect_hq() as hq:
                fetch_one(hq, "SELECT 1 AS ok")
                hq_online = True
        except Exception:
            hq_online = False

        bn = BRANCH_ID_TO_NODE[branch_id]
        with connect_branch(branch_id) as cn:
            local_prods = (fetch_one(cn, "SELECT COUNT(*) AS c FROM products WHERE NOT is_deleted") or {}).get("c", 0)
            local_custs = (fetch_one(cn, "SELECT COUNT(*) AS c FROM customers") or {}).get("c", 0)
            inv_stats = fetch_one(cn, "SELECT COUNT(*) AS skus, COALESCE(SUM(qty), 0) AS units FROM branch_inventory") or {}
            local_orders = fetch_all(
                cn,
                """
                SELECT o.order_id, o.branch_id,
                       COALESCE(ch.name, o.order_metadata->>'guestName', 'Khách lẻ') AS customer_name,
                       o.customer_id, o.customer_revision,
                       o.total, o.status
                FROM orders o
                LEFT JOIN customer_history ch
                  ON ch.customer_id = o.customer_id
                 AND ch.revision = o.customer_revision
                ORDER BY o.created_at DESC
                LIMIT 5
                """,
            )
        return {
            "mode": mode,
            "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
            "hqOnline": hq_online,
            "branchNode": bn.service,
            "branchCode": bn.code_id,
            "sql": (
                f"-- Truy vấn trực tiếp shard {bn.service} ({bn.code_id}) KHÔNG đi qua pg-hq (Local Autonomy)\n"
                "SELECT o.order_id, o.branch_id, COALESCE(ch.name, o.order_metadata->>'guestName', 'Khách lẻ') AS customer_name, o.total, o.status\n"
                "FROM orders o LEFT JOIN customer_history ch ON ch.customer_id = o.customer_id AND ch.revision = o.customer_revision\n"
                "ORDER BY o.created_at DESC LIMIT 5;"
            ),
            "plan": [
                f"Direct Shard Connection -> {bn.service} (port {bn.host_port}) [Bypass pg-hq]",
                f"  HQ Status: {'ONLINE' if hq_online else 'OFFLINE -> LOCAL AUTONOMY ACTIVE'}",
                f"  Local Catalog Replica: {local_prods} SKU, {local_custs} Khách hàng",
                f"  Local Branch Inventory: {inv_stats.get('skus', 0)} SKU ({int(inv_stats.get('units', 0))} SP)",
                f"  Local Orders Read: {len(local_orders)} đơn gần nhất tại chi nhánh {bn.code_id}",
            ],
            "rows": _convert_decimals(local_orders),
        }

    if mode == "partition_pruning":
        with connect_hq() as hq:
            plan_rows = fetch_all(
                hq,
                f"EXPLAIN (COSTS OFF) SELECT order_id, branch_id, total, status FROM orders WHERE branch_id = {branch_id}",
            )
            data_rows = fetch_all(
                hq,
                "SELECT order_id, branch_id, order_type, total, status FROM orders WHERE branch_id = %s ORDER BY created_at DESC",
                (branch_id,),
            )
        return {
            "mode": mode,
            "sql": f"EXPLAIN (COSTS OFF) SELECT order_id, branch_id, total, status FROM orders WHERE branch_id = {branch_id};",
            "plan": [next(iter(r.values())) for r in plan_rows],
            "rows": _convert_decimals(data_rows),
        }

    if mode == "fdw_global":
        try:
            with connect_hq() as hq:
                execute(hq, "SET LOCAL enable_partitionwise_aggregate = on")
                execute(hq, "SET LOCAL enable_partitionwise_join = on")
                agg_sql = """
                    SELECT branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue
                    FROM orders
                    GROUP BY branch_id
                    ORDER BY branch_id
                """
                plan_rows = fetch_all(hq, f"EXPLAIN (COSTS OFF, VERBOSE) {agg_sql}")
                agg_rows = fetch_all(hq, agg_sql)
            return {
                "mode": mode,
                "sql": "SET enable_partitionwise_aggregate = on;\nSELECT branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue FROM orders GROUP BY branch_id ORDER BY branch_id;",
                "plan": [next(iter(r.values())) for r in plan_rows],
                "rows": _convert_decimals(agg_rows),
            }
        except Exception:
            # Local Autonomy fallback: scatter-gather directly across online branch shards
            agg_rows = []
            for bn in BRANCH_NODES:
                try:
                    with connect_branch(bn.branch_id) as cn:
                        r = fetch_one(
                            cn,
                            "SELECT %s AS branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue FROM orders",
                            (bn.branch_id,),
                        )
                        if r:
                            agg_rows.append(r)
                except Exception:
                    pass
            return {
                "mode": mode,
                "autonomyMode": "LOCAL_AUTONOMY",
                "sql": f"-- pg-hq ngoại tuyến: Tự động chuyển sang Scatter-Gather trực tiếp trên {total_shards} shard chi nhánh\nSELECT branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue FROM orders;",
                "plan": [
                    "HQ Offline -> Local Autonomy Scatter-Gather",
                    f"  Aggregated directly from {len(agg_rows)}/{total_shards} online branch shards",
                ],
                "rows": _convert_decimals(agg_rows),
            }

    if mode == "logical_replication":
        with connect_hq() as hq:
            hq_cnt = (fetch_one(hq, "SELECT COUNT(*) AS c FROM products WHERE NOT is_deleted") or {}).get("c", 0)
        try:
            with connect_hq_admin() as hq_adm:
                rep_rows = fetch_all(hq_adm, "SELECT application_name, state, sync_state, sent_lsn::text, replay_lsn::text FROM pg_stat_replication ORDER BY application_name")
        except Exception:
            rep_rows = []
        with connect_branch(branch_id) as cn:
            cn_cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM products WHERE NOT is_deleted") or {}).get("c", 0)
            sample = fetch_all(cn, "SELECT sku, name, price FROM products WHERE NOT is_deleted ORDER BY updated_at DESC LIMIT 5")
        return {
            "mode": mode,
            "sql": f"-- Kiểm tra Logical Replication trên node pg-cn{branch_id}\nSELECT sku, name, price FROM products WHERE NOT is_deleted ORDER BY updated_at DESC LIMIT 5;",
            "hqProductsCount": hq_cnt,
            "branchProductsCount": cn_cnt,
            "branchNode": f"pg-cn{branch_id}",
            "replication": rep_rows,
            "rows": _convert_decimals(sample),
        }

    # jsonb_gin default
    with connect_hq() as hq:
        plan_rows = fetch_all(
            hq,
            """EXPLAIN (COSTS OFF) SELECT sku, name, price FROM products WHERE specifications @> '{"section":"pc"}'::jsonb""",
        )
        rows = fetch_all(
            hq,
            """SELECT sku, name, price, specifications->>'segment' AS segment FROM products WHERE NOT is_deleted AND specifications @> '{"section":"pc"}'::jsonb ORDER BY price DESC""",
        )
    return {
        "mode": "jsonb_gin",
        "sql": """SELECT sku, name, price, specifications->>'segment' AS segment FROM products WHERE NOT is_deleted AND specifications @> '{"section":"pc"}'::jsonb;""",
        "plan": [next(iter(r.values())) for r in plan_rows],
        "rows": _convert_decimals(rows),
    }


def _convert_decimals(obj):
    if isinstance(obj, list):
        return [_convert_decimals(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _convert_decimals(v) for k, v in obj.items()}
    if hasattr(obj, "as_tuple"):  # Decimal
        val = float(obj)
        return int(val) if val.is_integer() else val
    return obj


def _first_online_shard_conn():
    """Return (conn_ctx, node_service) for the first reachable branch shard (Local Autonomy fallback)."""
    last_exc = None
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as probe:
                fetch_one(probe, "SELECT 1 AS ok")
            return connect_branch(bn.branch_id), bn.service
        except Exception as exc:
            last_exc = exc
    raise RuntimeError(f"Không có node PostgreSQL nào hoạt động (pg-hq và các chi nhánh đều ngoại tuyến): {last_exc}")


STUCK_TRANSFER_STATUSES = ("Đang xuất kho", "Đang nhập kho", "Đang hủy")


def _get_transfer_serials(hq_conn, transfer_id: str) -> List[Dict[str, Any]]:
    rows = fetch_all(
        hq_conn,
        """
        SELECT serial_number, sku, purchase_id
        FROM transfer_serials
        WHERE transfer_id = %s
        ORDER BY serial_number ASC
        """,
        (transfer_id,),
    )
    return [
        {
            "serial_number": r["serial_number"],
            "sku": r.get("sku") or "",
            "purchase_id": r.get("purchase_id"),
        }
        for r in rows
    ]


def _set_transfer_serials(hq_conn, transfer_id: str, serials: List[Dict[str, Any]], default_sku: str = "") -> None:
    execute(hq_conn, "DELETE FROM transfer_serials WHERE transfer_id = %s", (transfer_id,))
    for sr in (serials or []):
        sn = str((sr or {}).get("serial_number") or "").strip()
        if not sn:
            continue
        execute(
            hq_conn,
            """
            INSERT INTO transfer_serials (transfer_id, serial_number, sku, purchase_id)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (transfer_id, serial_number) DO UPDATE
            SET sku = EXCLUDED.sku, purchase_id = EXCLUDED.purchase_id
            """,
            (transfer_id, sn, (sr or {}).get("sku") or default_sku, (sr or {}).get("purchase_id")),
        )


def _get_branch_transfer_op_serials(cn_conn, branch_id: int, transfer_id: str, op_type: str) -> List[Dict[str, Any]]:
    rows = fetch_all(
        cn_conn,
        """
        SELECT serial_number, sku, purchase_id
        FROM branch_transfer_op_serials
        WHERE branch_id = %s AND transfer_id = %s AND op_type = %s
        ORDER BY serial_number ASC
        """,
        (branch_id, transfer_id, op_type),
    )
    return [
        {
            "serial_number": r["serial_number"],
            "sku": r.get("sku") or "",
            "purchase_id": r.get("purchase_id"),
        }
        for r in rows
    ]


def _save_branch_transfer_op_serials(
    cn_conn,
    branch_id: int,
    transfer_id: str,
    op_type: str,
    serials: List[Dict[str, Any]],
    default_sku: str = "",
) -> None:
    for sr in (serials or []):
        sn = str((sr or {}).get("serial_number") or "").strip()
        if not sn:
            continue
        execute(
            cn_conn,
            """
            INSERT INTO branch_transfer_op_serials (branch_id, transfer_id, op_type, serial_number, sku, purchase_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (branch_id, transfer_id, op_type, serial_number) DO NOTHING
            """,
            (branch_id, transfer_id, op_type, sn, (sr or {}).get("sku") or default_sku, (sr or {}).get("purchase_id")),
        )


def _format_transfer_dict(r: Dict[str, Any], dispatched_serial_count: Optional[int] = None) -> Dict[str, Any]:
    status = str(r.get("status") or "")
    is_stuck = status in STUCK_TRANSFER_STATUSES
    stuck_since_raw = r.get("stuck_since")
    stuck_since = (
        stuck_since_raw.isoformat()
        if hasattr(stuck_since_raw, "isoformat")
        else (str(stuck_since_raw) if stuck_since_raw else None)
    )
    updated_raw = r.get("updated_at")
    updated_at = (
        updated_raw.isoformat()
        if hasattr(updated_raw, "isoformat")
        else (str(updated_raw) if updated_raw else None)
    )
    if dispatched_serial_count is not None:
        serial_cnt = int(dispatched_serial_count)
    elif r.get("dispatched_serial_count") is not None:
        serial_cnt = int(r["dispatched_serial_count"])
    else:
        serial_cnt = 0

    stuck_stage = ""
    if status == "Đang xuất kho":
        stuck_stage = "dispatch"
    elif status == "Đang nhập kho":
        stuck_stage = "receive"
    elif status == "Đang hủy":
        stuck_stage = "cancel"

    return {
        "id": r["transfer_id"],
        "from": BRANCH_ID_TO_CODE[int(r["from_branch_id"])],
        "to": BRANCH_ID_TO_CODE[int(r["to_branch_id"])],
        "sku": r["sku"],
        "qty": int(r["qty"]),
        "time": r.get("time_label") or "",
        "status": status,
        "note": r.get("note") or "",
        "clientRequestId": r.get("client_request_id"),
        "isStuck": is_stuck,
        "stuckStage": stuck_stage,
        "stuckReason": (r.get("last_error") or "") if is_stuck else "",
        "stuckSince": stuck_since if is_stuck else None,
        "retryCount": int(r.get("retry_count") or 0),
        "sourceDebited": bool(r.get("source_debited")),
        "destCredited": bool(r.get("dest_credited")),
        "sourceCleaned": bool(r.get("source_cleaned")),
        "dispatchedSerialCount": serial_cnt,
        "updatedAt": updated_at,
    }


def get_bridge_state() -> Dict[str, Any]:
    hq_online = True
    catalog_source = "pg-hq"
    staff_acc_ids = set()
    try:
        with connect_hq(read_only=True) as hq:
            if fetch_one(hq, "SELECT pg_is_in_recovery() AS r")["r"]:
                hq_online, catalog_source = False, "pg-hq-standby"  # Nút dự phòng chỉ đọc được, chưa ghi được
            branches_rows = fetch_all(hq, "SELECT * FROM branches ORDER BY branch_id")
            suppliers_rows = fetch_all(hq, "SELECT * FROM suppliers ORDER BY supplier_id")
            customers_rows = fetch_all(hq, "SELECT * FROM customers ORDER BY created_at DESC, customer_id")
            cust_history_rows = fetch_all(
                hq,
                "SELECT customer_id, revision, name, phone, email, province, address, tier FROM customer_history",
            )
            products_rows = fetch_all(hq, "SELECT * FROM products ORDER BY updated_at DESC")
            rbac_rows = fetch_all(hq, "SELECT * FROM rbac_perms ORDER BY perm_id")
            transfers_rows = fetch_all(
                hq,
                """
                SELECT t.*, COALESCE(ts.cnt, 0) AS dispatched_serial_count
                FROM transfers t
                LEFT JOIN (
                    SELECT transfer_id, COUNT(*) AS cnt
                    FROM transfer_serials
                    GROUP BY transfer_id
                ) ts ON ts.transfer_id = t.transfer_id
                ORDER BY t.updated_at DESC, t.transfer_id DESC
                """,
            )
            staff_acc_ids = {r["staff_id"] for r in fetch_all(hq, "SELECT staff_id FROM staff_accounts")}
    except Exception:
        # Local Autonomy fallback: read replicated global catalog from the first online branch shard
        hq_online = False
        transfers_rows = []
        cn_ctx, catalog_source = _first_online_shard_conn()
        with cn_ctx as cn:
            branches_rows = fetch_all(cn, "SELECT * FROM branches ORDER BY branch_id")
            suppliers_rows = fetch_all(cn, "SELECT * FROM suppliers ORDER BY supplier_id")
            customers_rows = fetch_all(cn, "SELECT * FROM customers ORDER BY created_at DESC, customer_id")
            cust_history_rows = fetch_all(
                cn,
                "SELECT customer_id, revision, name, phone, email, province, address, tier FROM customer_history",
            )
            products_rows = fetch_all(cn, "SELECT * FROM products ORDER BY updated_at DESC")
            rbac_rows = fetch_all(cn, "SELECT * FROM rbac_perms ORDER BY perm_id")

    cust_history_map: Dict[Tuple[str, int], Dict[str, Any]] = {
        (str(r["customer_id"]), int(r["revision"])): r for r in cust_history_rows
    }
    customers_by_id: Dict[str, Dict[str, Any]] = {
        str(r["customer_id"]): r for r in customers_rows
    }

    branches = [
        {
            "id": r["code_id"],
            "code": r["branch_code"],
            "name": r["name"],
            "address": r["address"],
            "manager": r["manager"],
            "staffCount": int(r["staff_count"]),
            "target": int(float(r["target"])),
            "status": r["status"],
            "hotline": r.get("hotline") or "028.3939.6868",
        }
        for r in branches_rows
    ]
    suppliers = [
        {
            "id": r["supplier_id"],
            "name": r["name"],
            "taxCode": r["tax_code"],
            "phone": r["phone"],
            "email": r.get("email") or "",
            "address": r.get("address") or "",
        }
        for r in suppliers_rows
    ]
    customers = [
        {
            "id": r["customer_id"],
            "name": r["name"],
            "phone": r["phone"],
            "email": r.get("email") or "",
            "province": r.get("province") or "",
            "address": r.get("address") or "",
            "tier": r["tier"],
        }
        for r in customers_rows
    ]
    rbac_perms = [
        {
            "id": r["perm_id"],
            "tab": r["tab"],
            "title": r["title"],
            "desc": r.get("description") or "",
            "admin": bool(r["admin_allowed"]),
            "sales": bool(r["sales_allowed"]),
            "tech": bool(r["tech_allowed"]),
        }
        for r in rbac_rows
    ]
    transfers = [_format_transfer_dict(r) for r in transfers_rows]

    deleted_skus = []
    all_products = []
    custom_products = []
    product_edits = {}
    product_media = {}
    prod_warranty_by_sku = {p["sku"]: int(p.get("warranty") or 36) for p in products_rows}

    for p in products_rows:
        sku = p["sku"]
        if p["is_deleted"]:
            deleted_skus.append(sku)
            continue
        specs = _safe_json(p.get("specifications"), {})
        media = _safe_json(p.get("media"), {})
        prod_obj = {
            "sku": sku,
            "name": p["name"],
            "category": p["category"],
            "brand": p["brand"],
            "price": int(float(p["price"])),
            "oldPrice": int(float(p["old_price"])) if p.get("old_price") is not None else None,
            "warranty": int(p["warranty"]),
            "minStock": int(p["min_stock"]),
            "image": p.get("image") or media.get("image") or "assets/products/PC-BLACK.jpg",
            "segment": specs.get("segment") or p["category"],
            "section": specs.get("section") or "component",
        }
        if specs.get("pcCat"):
            prod_obj["pcCat"] = specs["pcCat"]
        if specs.get("chipSpecs"):
            prod_obj["chipSpecs"] = specs["chipSpecs"]
        if specs.get("isCustom"):
            prod_obj["isCustom"] = True
        if isinstance(specs.get("bom"), list):
            prod_obj["bom"] = specs["bom"]
        if specs.get("assemblyBranch"):
            prod_obj["assemblyBranch"] = specs["assemblyBranch"]
        if media.get("gallery"):
            prod_obj["gallery"] = media["gallery"]
            product_media[sku] = {"image": prod_obj["image"], "gallery": media["gallery"]}
        elif _is_media_hash_url(prod_obj["image"]):
            product_media[sku] = {"image": prod_obj["image"], "gallery": []}

        product_edits[sku] = {
            "name": prod_obj["name"],
            "category": prod_obj["category"],
            "brand": prod_obj["brand"],
            "price": prod_obj["price"],
            "oldPrice": prod_obj["oldPrice"],
            "warranty": prod_obj["warranty"],
            "minStock": prod_obj["minStock"],
            "segment": prod_obj["segment"],
            "section": prod_obj["section"],
            "image": prod_obj["image"],
        }
        if "pcCat" in prod_obj:
            product_edits[sku]["pcCat"] = prod_obj["pcCat"]
        if "chipSpecs" in prod_obj:
            product_edits[sku]["chipSpecs"] = prod_obj["chipSpecs"]
        if "bom" in prod_obj:
            product_edits[sku]["bom"] = prod_obj["bom"]
        if "assemblyBranch" in prod_obj:
            product_edits[sku]["assemblyBranch"] = prod_obj["assemblyBranch"]
        all_products.append(prod_obj)
        if sku not in BASE_SKU_SET or specs.get("isCustom"):
            custom_products.append(prod_obj)

    inventory: Dict[str, Dict[str, int]] = {}
    staff: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []
    web_orders: List[Dict[str, Any]] = []
    purchase_orders: List[Dict[str, Any]] = []
    serials: List[Dict[str, Any]] = []
    warranties: List[Dict[str, Any]] = []
    order_build_photos: Dict[str, List[str]] = {}
    offline_branches: List[str] = []

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                for row in fetch_all(cn, "SELECT sku, qty FROM branch_inventory"):
                    inv_row = inventory.setdefault(row["sku"], {n.code_id: 0 for n in BRANCH_NODES})
                    inv_row[bn.code_id] = int(row["qty"])

                for r in fetch_all(cn, "SELECT * FROM staff ORDER BY staff_id"):
                    staff.append({
                        "id": r["staff_id"],
                        "name": r["name"],
                        "email": r.get("email") or "",
                        "role": r.get("role_title") or "",
                        "rbacRole": r["rbac_role"],
                        "branch": bn.code_id,
                        "shift": r.get("shift") or "Full-time",
                        "performance": r.get("performance") or "100% KPI",
                        "hasAccount": r["staff_id"] in staff_acc_ids,
                    })

                items_by_order: Dict[str, List[Dict[str, Any]]] = {}
                for it in fetch_all(cn, "SELECT * FROM order_items"):
                    snap = _safe_json(it.get("item_snapshot"), {})
                    item_entry: Dict[str, Any] = {
                        "sku": it["sku"],
                        "qty": int(it["qty"]),
                        "price": int(float(it["unit_price"])),
                        "name": snap.get("name"),
                    }
                    if isinstance(snap.get("allocations"), list):
                        item_entry["allocations"] = snap["allocations"]
                    items_by_order.setdefault(it["order_id"], []).append(item_entry)

                photos_by_order = _fetch_order_build_photos_map(cn, bn.branch_id)

                for o in fetch_all(cn, "SELECT * FROM orders ORDER BY created_at DESC, order_id DESC"):
                    meta = _safe_json(o.get("order_metadata"), {})
                    photos = photos_by_order.get(o["order_id"], [])
                    o_items = items_by_order.get(o["order_id"], [])
                    c_name, c_phone, c_addr, _hist_addr = _resolve_order_customer_info(
                        o, cust_history_map, customers_by_id
                    )
                    if photos:
                        order_build_photos[o["order_id"]] = photos
                    order_obj = {
                        "id": o["order_id"],
                        "branch": bn.code_id,
                        "customerId": o.get("customer_id"),
                        "customerName": c_name,
                        "phone": c_phone,
                        "staffId": o.get("staff_id"),
                        "source": o.get("source") or ("web" if str(o["order_id"]).startswith("DH-WEB") else "pos"),
                        "channel": meta.get("channel") or ("Website" if o["source"] == "web" else "POS"),
                        "orderType": o.get("order_type") or "Bán lẻ",
                        "paymentMethod": o.get("payment_method") or "Chuyển khoản",
                        "address": c_addr,
                        "date": o.get("order_date_label") or "",
                        "status": o["status"],
                        "total": int(float(o.get("total") or 0)),
                        "buildPhotos": photos,
                        "items": [
                            {
                                "sku": it["sku"],
                                "qty": it["qty"],
                                "price": it["price"],
                                **({"name": it["name"]} if it.get("name") else {}),
                                **({"allocations": it["allocations"]} if it.get("allocations") else {}),
                            }
                            for it in o_items
                        ],
                        "_shardNode": bn.service,
                    }
                    orders.append(order_obj)
                    if o["source"] == "web" or str(o["order_id"]).startswith("DH-WEB"):
                        web_orders.append({
                            "id": o["order_id"],
                            "branch": bn.code_id,
                            "customerId": o.get("customer_id"),
                            "customerName": c_name,
                            "phone": c_phone,
                            "address": c_addr,
                            "paymentMethod": o.get("payment_method") or "COD",
                            "date": o.get("order_date_label") or "",
                            "status": o["status"],
                            "total": int(float(o["total"])),
                            "buildPhotos": photos,
                            "items": [
                                {
                                    "sku": it["sku"],
                                    "qty": it["qty"],
                                    "price": it["price"],
                                    "name": it.get("name") or it["sku"],
                                    **({"allocations": it["allocations"]} if it.get("allocations") else {}),
                                }
                                for it in o_items
                            ],
                        })

                items_by_po: Dict[str, List[Dict[str, Any]]] = {}
                for pit in fetch_all(
                    cn,
                    "SELECT po_id, sku, qty, unit_cost FROM purchase_order_items ORDER BY po_id DESC, sku ASC",
                ):
                    items_by_po.setdefault(pit["po_id"], []).append({
                        "sku": pit["sku"],
                        "qty": int(pit["qty"]),
                        "cost": int(float(pit["unit_cost"])),
                    })

                for po in fetch_all(
                    cn,
                    "SELECT branch_id, po_id, supplier_id, staff_id, po_date_label, note FROM purchase_orders ORDER BY po_id DESC",
                ):
                    purchase_orders.append({
                        "id": po["po_id"],
                        "branch": bn.code_id,
                        "supplierId": po.get("supplier_id"),
                        "staffId": po.get("staff_id"),
                        "date": po.get("po_date_label") or "",
                        "note": po.get("note") or "",
                        "items": items_by_po.get(po["po_id"], []),
                    })

                for sr in fetch_all(
                    cn,
                    """
                    SELECT
                        s.branch_id,
                        s.serial_number,
                        s.sku,
                        s.status,
                        s.purchase_id,
                        s.order_id,
                        o.order_date_label,
                        o.created_at AS order_created_at,
                        oi.item_snapshot AS order_item_snapshot,
                        p.warranty AS product_warranty
                    FROM serials s
                    LEFT JOIN orders o
                      ON o.branch_id = s.branch_id AND o.order_id = s.order_id
                    LEFT JOIN order_items oi
                      ON oi.branch_id = s.branch_id AND oi.order_id = s.order_id AND oi.sku = s.sku
                    LEFT JOIN products p
                      ON p.sku = s.sku
                    WHERE s.branch_id = %s
                    ORDER BY s.serial_number DESC
                    """,
                    (bn.branch_id,),
                ):
                    w_months = _resolve_warranty_months(
                        sr.get("order_item_snapshot"),
                        sr.get("product_warranty") if sr.get("product_warranty") is not None else prod_warranty_by_sku.get(sr["sku"]),
                    )
                    sold_date, warranty_end = derive_serial_warranty_dates(
                        sr.get("order_id"),
                        sr.get("order_date_label"),
                        sr.get("order_created_at"),
                        w_months,
                    )
                    serials.append({
                        "serial": sr["serial_number"],
                        "sku": sr["sku"],
                        "branch": bn.code_id,
                        "status": sr["status"],
                        "purchaseId": sr.get("purchase_id"),
                        "orderId": sr.get("order_id"),
                        "soldDate": sold_date,
                        "warrantyEnd": warranty_end,
                    })

                for w in fetch_all(cn, "SELECT * FROM warranties ORDER BY warranty_id DESC"):
                    warranties.append({
                        "id": w["warranty_id"],
                        "serial": w.get("serial_number") or "",
                        "branch": bn.code_id,
                        "customerId": w.get("customer_id"),
                        "issue": w.get("issue") or "",
                        "receivedDate": w.get("received_date") or "",
                        "status": w.get("status") or "Đang kiểm tra",
                    })
        except Exception:
            offline_branches.append(bn.code_id)

    # Cross-shard fallback in case a serial references an order on another online shard
    orders_by_id_all = {o["id"]: o for o in orders if o.get("id")}
    for s_obj in serials:
        oid = s_obj.get("orderId")
        if oid and not s_obj.get("soldDate") and oid in orders_by_id_all:
            o_ref = orders_by_id_all[oid]
            sd, we = derive_serial_warranty_dates(
                oid,
                o_ref.get("date"),
                None,
                prod_warranty_by_sku.get(s_obj.get("sku"), 36),
            )
            s_obj["soldDate"] = sd
            s_obj["warrantyEnd"] = we

    try:
        from backend.unstructured import get_warranty_photos_map
        warranty_photos_map = get_warranty_photos_map()
    except Exception:
        warranty_photos_map = {}

    for w in warranties:
        w["photos"] = warranty_photos_map.get(w["id"], [])

    hq_pending_by_branch: Dict[str, int] = {}
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                cnt_row = fetch_one(cn, "SELECT COUNT(*) AS c FROM branch_hq_outbox WHERE status = 'PENDING'")
                hq_pending_by_branch[bn.code_id] = int(cnt_row["c"]) if cnt_row else 0
        except Exception:
            hq_pending_by_branch[bn.code_id] = 0

    staff.sort(key=lambda x: x["id"])
    staff_roles = {s["id"]: s["rbacRole"] for s in staff}

    return {
        "clusterMode": "postgres_distributed",
        "offlineBranches": offline_branches,
        "branches": branches,
        "suppliers": suppliers,
        "customers": customers,
        "staff": staff,
        "staffRoles": staff_roles,
        "rbacPerms": rbac_perms,
        "inventory": inventory,
        "orders": orders,
        "webOrders": web_orders,
        "transfers": transfers,
        "stuckTransferCount": sum(1 for t in transfers if t.get("isStuck")),
        "purchaseOrders": purchase_orders,
        "serials": serials,
        "warranties": warranties,
        "products": all_products,
        "customProducts": custom_products,
        "deletedSkus": deleted_skus,
        "productMedia": product_media,
        "productEdits": product_edits,
        "orderBuildPhotos": order_build_photos,
        "hqOnline": hq_online,
        "hqPendingCount": sum(hq_pending_by_branch.values()),
        "hqPendingByBranch": hq_pending_by_branch,
        "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
        "catalogSource": catalog_source,
    }


def get_storefront_state() -> Dict[str, Any]:
    """Return ONLY public product catalog, branch showroom info, and inventory stock needed by the storefront."""
    hq_online = True
    catalog_source = "pg-hq"
    try:
        with connect_hq() as hq:
            branches_rows = fetch_all(hq, "SELECT branch_id, branch_code, code_id, name, address, status, hotline FROM branches ORDER BY branch_id")
            products_rows = fetch_all(hq, "SELECT * FROM products ORDER BY updated_at DESC")
    except Exception:
        hq_online = False
        cn_ctx, catalog_source = _first_online_shard_conn()
        with cn_ctx as cn:
            branches_rows = fetch_all(cn, "SELECT branch_id, branch_code, code_id, name, address, status, hotline FROM branches ORDER BY branch_id")
            products_rows = fetch_all(cn, "SELECT * FROM products ORDER BY updated_at DESC")

    branches = [
        {
            "id": r["code_id"],
            "code": r["branch_code"],
            "name": r["name"],
            "address": r["address"],
            "status": r["status"],
            "hotline": r.get("hotline") or "028.3939.6868",
        }
        for r in branches_rows
    ]

    deleted_skus = []
    all_products = []
    custom_products = []
    product_edits = {}
    product_media = {}

    for p in products_rows:
        sku = p["sku"]
        if p["is_deleted"]:
            deleted_skus.append(sku)
            continue
        specs = _safe_json(p.get("specifications"), {})
        media = _safe_json(p.get("media"), {})
        prod_obj = {
            "sku": sku,
            "name": p["name"],
            "category": p["category"],
            "brand": p["brand"],
            "price": int(float(p["price"])),
            "oldPrice": int(float(p["old_price"])) if p.get("old_price") is not None else None,
            "warranty": int(p["warranty"]),
            "minStock": int(p["min_stock"]),
            "image": p.get("image") or media.get("image") or "assets/products/PC-BLACK.jpg",
            "segment": specs.get("segment") or p["category"],
            "section": specs.get("section") or "component",
        }
        if specs.get("pcCat"):
            prod_obj["pcCat"] = specs["pcCat"]
        if specs.get("chipSpecs"):
            prod_obj["chipSpecs"] = specs["chipSpecs"]
        if specs.get("isCustom"):
            prod_obj["isCustom"] = True
        if media.get("gallery"):
            prod_obj["gallery"] = media["gallery"]
            product_media[sku] = {"image": prod_obj["image"], "gallery": media["gallery"]}
        elif _is_media_hash_url(prod_obj["image"]):
            product_media[sku] = {"image": prod_obj["image"], "gallery": []}

        product_edits[sku] = {
            "name": prod_obj["name"],
            "category": prod_obj["category"],
            "brand": prod_obj["brand"],
            "price": prod_obj["price"],
            "oldPrice": prod_obj["oldPrice"],
            "warranty": prod_obj["warranty"],
            "minStock": prod_obj["minStock"],
            "segment": prod_obj["segment"],
            "section": prod_obj["section"],
            "image": prod_obj["image"],
        }
        if "pcCat" in prod_obj:
            product_edits[sku]["pcCat"] = prod_obj["pcCat"]
        if "chipSpecs" in prod_obj:
            product_edits[sku]["chipSpecs"] = prod_obj["chipSpecs"]
        all_products.append(prod_obj)
        if sku not in BASE_SKU_SET or specs.get("isCustom"):
            custom_products.append(prod_obj)

    inventory: Dict[str, Dict[str, int]] = {}
    offline_branches: List[str] = []
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                for row in fetch_all(cn, "SELECT sku, qty FROM branch_inventory"):
                    inv_row = inventory.setdefault(row["sku"], {n.code_id: 0 for n in BRANCH_NODES})
                    inv_row[bn.code_id] = int(row["qty"])
        except Exception:
            offline_branches.append(bn.code_id)

    return {
        "clusterMode": "postgres_distributed",
        "offlineBranches": offline_branches,
        "branches": branches,
        "products": all_products,
        "customProducts": custom_products,
        "deletedSkus": deleted_skus,
        "productMedia": product_media,
        "productEdits": product_edits,
        "inventory": inventory,
        "hqOnline": hq_online,
        "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
        "catalogSource": catalog_source,
    }


def get_scoped_bridge_state(
    session_staff: Dict[str, Any],
    permissions: Optional[Dict[str, bool]] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return bridge state filtered strictly by the authenticated staff member's role, permissions, and branch."""
    state = get_bridge_state() if state is None else state
    role = str((session_staff or {}).get("rbacRole") or "sales").strip().lower()
    branch_scope = str((session_staff or {}).get("branch") or "").strip().upper()
    is_admin = role == "admin"
    is_all = branch_scope == "ALL"
    perms = permissions or {}

    orders = state.get("orders") or []
    web_orders = state.get("webOrders") or []
    purchase_orders = state.get("purchaseOrders") or []
    serials = state.get("serials") or []
    warranties = state.get("warranties") or []
    transfers = state.get("transfers") or []
    staff_list = state.get("staff") or []
    suppliers = state.get("suppliers") or []
    customers = state.get("customers") or []
    order_build_photos = state.get("orderBuildPhotos") or {}

    if not is_all:
        orders = [o for o in orders if o.get("branch") == branch_scope]
        web_orders = [o for o in web_orders if o.get("branch") == branch_scope]
        purchase_orders = [po for po in purchase_orders if po.get("branch") == branch_scope]
        serials = [s for s in serials if s.get("branch") == branch_scope]
        warranties = [w for w in warranties if w.get("branch") == branch_scope]
        transfers = [t for t in transfers if t.get("from") == branch_scope or t.get("to") == branch_scope]
        staff_list = [s for s in staff_list if s.get("branch") == branch_scope]
        allowed_oids = {o.get("id") for o in orders}
        order_build_photos = {k: v for k, v in order_build_photos.items() if k in allowed_oids}

    if not is_admin:
        if not perms.get("orders"):
            orders = []
            web_orders = []
            order_build_photos = {}
        if not perms.get("warranty"):
            warranties = []
        if not perms.get("partners"):
            suppliers = []
            purchase_orders = []
            # Only keep customers referenced by this caller's accessible orders or warranties
            ref_cids = {o.get("customerId") for o in orders if o.get("customerId")} | {
                w.get("customerId") for w in warranties if w.get("customerId")
            }
            customers = [c for c in customers if c.get("id") in ref_cids]
        if not perms.get("branches"):
            my_id = str(session_staff.get("id") or "")
            staff_list = [s for s in staff_list if s.get("id") == my_id]
        if not perms.get("overview") and not perms.get("inventory"):
            transfers = []

    staff_roles = {s["id"]: s["rbacRole"] for s in staff_list if s.get("id")}
    return {
        **state,
        "sessionStaff": dict(session_staff),
        "permissions": dict(perms),
        "suppliers": suppliers,
        "customers": customers,
        "staff": staff_list,
        "staffRoles": staff_roles,
        "orders": orders,
        "webOrders": web_orders,
        "transfers": transfers,
        "stuckTransferCount": sum(1 for t in transfers if t.get("isStuck")),
        "purchaseOrders": purchase_orders,
        "serials": serials,
        "warranties": warranties,
        "orderBuildPhotos": order_build_photos,
    }


def get_pos_state(session_staff: Dict[str, Any]) -> Dict[str, Any]:
    """Return POS operational state scoped to the authenticated staff member's branch."""
    branch_code = str((session_staff or {}).get("branch") or "").strip().upper()
    _resolve_branch_id(branch_code)
    state = get_bridge_state()

    branch_orders = [o for o in (state.get("orders") or []) if o.get("branch") == branch_code]
    branch_web_orders = [o for o in (state.get("webOrders") or []) if o.get("branch") == branch_code]
    branch_serials = [s for s in (state.get("serials") or []) if s.get("branch") == branch_code]
    branch_warranties = [w for w in (state.get("warranties") or []) if w.get("branch") == branch_code]
    branch_transfers = [
        t for t in (state.get("transfers") or [])
        if t.get("from") == branch_code or t.get("to") == branch_code
    ]
    public_staff = [
        {
            "id": s.get("id"),
            "name": s.get("name"),
            "role": s.get("role") or "",
            "branch": s.get("branch"),
        }
        for s in (state.get("staff") or [])
        if s.get("branch") == branch_code
    ]
    public_branches = [
        {
            "id": b.get("id"),
            "code": b.get("code"),
            "name": b.get("name"),
            "address": b.get("address"),
            "status": b.get("status"),
            "hotline": b.get("hotline"),
        }
        for b in (state.get("branches") or [])
    ]

    return {
        "sessionStaff": dict(session_staff),
        "currentBranch": branch_code,
        "branches": public_branches,
        "staff": public_staff,
        "products": state.get("products") or [],
        "inventory": state.get("inventory") or {},
        "customers": state.get("customers") or [],
        "orders": branch_orders,
        "webOrders": branch_web_orders,
        "transfers": branch_transfers,
        "stuckTransferCount": sum(1 for t in branch_transfers if t.get("isStuck")),
        "serials": branch_serials,
        "warranties": branch_warranties,
        "hqOnline": bool(state.get("hqOnline", True)),
        "hqPendingCount": int((state.get("hqPendingByBranch") or {}).get(branch_code, 0)),
    }


def _sync_hq_catalogs(payload: Dict[str, Any], allow_admin_writes: bool = True) -> None:
    with connect_hq() as hq:
        # 1. Branches (admin only)
        if allow_admin_writes and isinstance(payload.get("branches"), list):
            for idx, b in enumerate(payload["branches"], start=1):
                bid = CODE_TO_BRANCH_ID.get(b.get("id"), idx)
                execute(
                    hq,
                    """
                    INSERT INTO branches (branch_id, branch_code, code_id, name, address, manager, staff_count, target, status, hotline)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (branch_id) DO UPDATE SET
                      name = EXCLUDED.name, address = EXCLUDED.address, manager = EXCLUDED.manager,
                      staff_count = EXCLUDED.staff_count, target = EXCLUDED.target, status = EXCLUDED.status
                    """,
                    (bid, b.get("code", f"CN-{b.get('id')}"), b.get("id"), b.get("name", ""), b.get("address", ""), b.get("manager", ""), int(b.get("staffCount", 0)), float(b.get("target", 0)), b.get("status", "Hoạt động"), b.get("hotline")),
                )

        # 2. Customers
        if isinstance(payload.get("customers"), list):
            cust_list = payload["customers"]
            keep_ids = [c["id"] for c in cust_list if c.get("id")]
            for c in cust_list:
                if allow_admin_writes:
                    execute(
                        hq,
                        """
                        INSERT INTO customers (customer_id, name, phone, email, province, address, tier)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (customer_id) DO UPDATE SET
                          name = EXCLUDED.name, phone = EXCLUDED.phone, email = EXCLUDED.email,
                          province = CASE WHEN COALESCE(EXCLUDED.province, '') <> '' THEN EXCLUDED.province ELSE customers.province END,
                          address = CASE WHEN COALESCE(EXCLUDED.address, '') <> '' THEN EXCLUDED.address ELSE customers.address END,
                          tier = EXCLUDED.tier
                        """,
                        (c["id"], c["name"], c["phone"], c.get("email", ""), c.get("province", ""), c.get("address", ""), c.get("tier", "Thành viên")),
                    )
                else:
                    # Non-admin staff cannot elevate customer tier or delete customers
                    execute(
                        hq,
                        """
                        INSERT INTO customers (customer_id, name, phone, email, province, address, tier)
                        VALUES (%s, %s, %s, %s, %s, %s, 'Thành viên')
                        ON CONFLICT (customer_id) DO UPDATE SET
                          name = EXCLUDED.name, phone = EXCLUDED.phone, email = EXCLUDED.email,
                          province = CASE WHEN COALESCE(EXCLUDED.province, '') <> '' THEN EXCLUDED.province ELSE customers.province END,
                          address = CASE WHEN COALESCE(EXCLUDED.address, '') <> '' THEN EXCLUDED.address ELSE customers.address END
                        """,
                        (c["id"], c["name"], c["phone"], c.get("email", ""), c.get("province", ""), c.get("address", "")),
                    )
            if allow_admin_writes and payload.get("allowCustomerDelete") and keep_ids:
                execute(hq, "DELETE FROM customers WHERE NOT (customer_id = ANY(%s))", (keep_ids,))

        # 3. Suppliers (admin only)
        if allow_admin_writes and isinstance(payload.get("suppliers"), list):
            sup_list = payload["suppliers"]
            keep_ids = [s["id"] for s in sup_list if s.get("id")]
            for s in sup_list:
                execute(
                    hq,
                    """
                    INSERT INTO suppliers (supplier_id, name, tax_code, phone, email, address)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (supplier_id) DO UPDATE SET
                      name = EXCLUDED.name, tax_code = EXCLUDED.tax_code, phone = EXCLUDED.phone,
                      email = EXCLUDED.email, address = EXCLUDED.address
                    """,
                    (s["id"], s["name"], s["taxCode"], s["phone"], s.get("email", ""), s.get("address", "")),
                )
            if keep_ids:
                execute(hq, "DELETE FROM suppliers WHERE NOT (supplier_id = ANY(%s))", (keep_ids,))

        # 4. Products (admin for full edits; tech for productMedia only)
        deleted_skus = set(payload.get("deletedSkus") or []) if allow_admin_writes else set()
        edits = (payload.get("productEdits") or {}) if allow_admin_writes else {}
        media_map = payload.get("productMedia") or {}
        custom_map = {p["sku"]: p for p in (payload.get("customProducts") or []) if p.get("sku")} if allow_admin_writes else {}

        for sku in deleted_skus:
            execute(hq, "UPDATE products SET is_deleted = TRUE, updated_at = NOW() WHERE sku = %s", (sku,))

        touched_skus = (set(custom_map.keys()) | set(edits.keys()) | set(media_map.keys())) - deleted_skus
        if touched_skus:
            existing_rows = {r["sku"]: r for r in fetch_all(hq, "SELECT * FROM products")}
            for sku in touched_skus:
                base = existing_rows.get(sku) or {}
                if not allow_admin_writes and not base:
                    continue
                cp = custom_map.get(sku) or {}
                ed = edits.get(sku) or {}
                md = media_map.get(sku) or {}
                old_specs = _safe_json(base.get("specifications"), {})
                old_media = _safe_json(base.get("media"), {})

                name = ed.get("name") or cp.get("name") or base.get("name") or sku
                category = ed.get("category") or cp.get("category") or base.get("category") or "Linh kiện"
                brand = ed.get("brand") or cp.get("brand") or base.get("brand") or "TechToYou"
                price = ed.get("price") if ed.get("price") is not None else (cp.get("price") if cp.get("price") is not None else float(base.get("price") or 0))
                old_price = ed.get("oldPrice") if "oldPrice" in ed else (cp.get("oldPrice") if "oldPrice" in cp else base.get("old_price"))
                warranty = ed.get("warranty") if ed.get("warranty") is not None else (cp.get("warranty") if cp.get("warranty") is not None else int(base.get("warranty") or 36))
                min_stock = ed.get("minStock") if ed.get("minStock") is not None else (cp.get("minStock") if cp.get("minStock") is not None else int(base.get("min_stock") or 4))
                base_img = str(base.get("image") or "").strip()
                cand_img = str(md.get("image") or ed.get("image") or cp.get("image") or "").strip()
                if _is_media_hash_url(base_img) and (not cand_img or _is_static_asset_path(cand_img)):
                    image = base_img
                else:
                    image = cand_img or base_img or "assets/products/PC-BLACK.jpg"

                old_gallery = old_media.get("gallery") if isinstance(old_media.get("gallery"), list) else []
                cand_gallery = (
                    md.get("gallery")
                    if isinstance(md.get("gallery"), list) and md.get("gallery")
                    else (cp.get("gallery") if isinstance(cp.get("gallery"), list) and cp.get("gallery") else [])
                )
                if not cand_gallery:
                    gallery = old_gallery
                elif any(_is_media_hash_url(u) for u in old_gallery) and all(_is_static_asset_path(u) for u in cand_gallery):
                    gallery = old_gallery
                else:
                    gallery = cand_gallery

                new_specs = {
                    **old_specs,
                    "segment": ed.get("segment") or cp.get("segment") or old_specs.get("segment") or category,
                    "section": ed.get("section") or cp.get("section") or old_specs.get("section") or ("pc" if category == "PC Gaming" else "component"),
                    "pcCat": ed.get("pcCat") or cp.get("pcCat") or old_specs.get("pcCat"),
                    "chipSpecs": ed.get("chipSpecs") or cp.get("chipSpecs") or old_specs.get("chipSpecs"),
                    "bom": ed.get("bom") if isinstance(ed.get("bom"), list) else (cp.get("bom") if isinstance(cp.get("bom"), list) else old_specs.get("bom")),
                    "assemblyBranch": ed.get("assemblyBranch") or cp.get("assemblyBranch") or old_specs.get("assemblyBranch"),
                    "isCustom": bool(cp.get("isCustom") or old_specs.get("isCustom") or (sku not in BASE_SKU_SET)),
                }
                new_media = {"image": image, "gallery": gallery}

                execute(
                    hq,
                    """
                    INSERT INTO products (sku, name, category, brand, price, old_price, warranty, min_stock, image, media, specifications, is_deleted, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, FALSE, NOW())
                    ON CONFLICT (sku) DO UPDATE SET
                      name = EXCLUDED.name, category = EXCLUDED.category, brand = EXCLUDED.brand,
                      price = EXCLUDED.price, old_price = EXCLUDED.old_price, warranty = EXCLUDED.warranty,
                      min_stock = EXCLUDED.min_stock, image = EXCLUDED.image, media = EXCLUDED.media,
                      specifications = EXCLUDED.specifications, is_deleted = FALSE, updated_at = NOW()
                    """,
                    (sku, name, category, brand, price, old_price, warranty, min_stock, image, json.dumps(new_media), json.dumps(new_specs)),
                )

        # 5. RBAC Matrix (admin only)
        if allow_admin_writes and isinstance(payload.get("rbacPerms"), list):
            for rp in payload["rbacPerms"]:
                execute(
                    hq,
                    "UPDATE rbac_perms SET sales_allowed = %s, tech_allowed = %s WHERE perm_id = %s",
                    (bool(rp.get("sales")), bool(rp.get("tech")), rp["id"]),
                )


def _claim_payload_staff(staff_list: List[Dict[str, Any]], allow_move: bool) -> None:
    """Mỗi mã nhân viên chỉ thuộc một chi nhánh. Chỉ quản trị toàn hệ thống được chuyển chi nhánh."""
    seen: Dict[str, str] = {}
    for s in staff_list:
        sid, code = str(s.get("id") or "").strip(), str(s.get("branch") or "").strip().upper()
        if not sid or code not in CODE_TO_BRANCH_ID:
            continue
        if seen.setdefault(sid, code) != code:
            raise ServiceError(f"Mã nhân viên {sid} đang được gán cho hai chi nhánh.", 409)
    with connect_hq() as hq:
        for sid, code in seen.items():
            other = claim_staff(hq, sid, CODE_TO_BRANCH_ID[code], allow_move=allow_move)
            if other is not None:
                raise ServiceError(f"Mã nhân viên {sid} đã thuộc chi nhánh {BRANCH_ID_TO_CODE.get(other, other)}.", 409)


def sync_bridge_state(
    payload: Dict[str, Any],
    session_staff: Optional[Dict[str, Any]] = None,
    permissions: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """
    Synchronizes non-sales frontend state changes into the PostgreSQL cluster with strict server RBAC & branch checks.
    """
    role = str((session_staff or {}).get("rbacRole") or "admin").strip().lower()
    branch_scope = str((session_staff or {}).get("branch") or "ALL").strip().upper()
    is_admin = role == "admin"
    is_all_branches = branch_scope == "ALL"
    perms = permissions or {}

    if session_staff is not None and not is_admin:
        admin_only_keys = ("rbacPerms", "branches", "staff", "staffRoles", "suppliers", "customProducts", "productEdits", "deletedSkus", "inventory")
        for key in admin_only_keys:
            if key in payload and payload.get(key) is not None:
                raise ServiceError("Bạn không có quyền thay đổi dữ liệu quản trị này.", 403)
        if "productMedia" in payload and payload.get("productMedia") is not None and role != "tech":
            raise ServiceError("Bạn không có quyền cập nhật hình ảnh sản phẩm.", 403)
        if "customers" in payload and payload.get("customers") is not None and not perms.get("partners"):
            raise ServiceError("Bạn không có quyền chỉnh sửa danh sách khách hàng.", 403)
        if "warranties" in payload and payload.get("warranties") is not None:
            if not perms.get("warranty"):
                raise ServiceError("Bạn không có quyền chỉnh sửa phiếu bảo hành.", 403)
            if not is_all_branches:
                for w in (payload.get("warranties") or []):
                    if str((w or {}).get("branch") or "").strip().upper() != branch_scope:
                        raise ServiceError("Bạn không có quyền chỉnh sửa phiếu bảo hành của chi nhánh khác.", 403)

    offline_branches: List[str] = []
    hq_online = True
    try:
        if is_admin and isinstance(payload.get("staff"), list):
            _claim_payload_staff(payload["staff"], allow_move=is_all_branches)
        _sync_hq_catalogs(payload, allow_admin_writes=is_admin)
    except ServiceError:
        raise
    except psycopg2.errors.UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        label = {
            "uq_customers_phone_digits": "Số điện thoại khách hàng",
            "uq_suppliers_tax_code": "Mã số thuế nhà cung cấp",
        }.get(constraint, "Dữ liệu")
        raise ServiceError(f"{label} đã có trong hệ thống. Vui lòng kiểm tra lại.", 409) from exc
    except Exception:
        hq_online = False

    # 7. Distribute Sharded Non-Sales Tables to each Branch Node pg-cn1..pg-cn2
    deleted_skus = set(payload.get("deletedSkus") or []) if is_admin else set()
    inv_map = (payload.get("inventory") or {}) if is_admin else {}
    staff_list = (payload.get("staff") if isinstance(payload.get("staff"), list) else None) if is_admin else None
    staff_roles = (payload.get("staffRoles") or {}) if is_admin else {}
    warranties_list = payload.get("warranties") if isinstance(payload.get("warranties"), list) else None

    target_nodes = BRANCH_NODES if is_all_branches else [n for n in BRANCH_NODES if n.code_id == branch_scope]
    for bn in target_nodes:
        try:
            with connect_branch(bn.branch_id) as cn:
                # 7a. Inventory shard: ONLY seed brand-new SKU rows; NEVER overwrite existing quantities!
                if is_admin and isinstance(payload.get("inventory"), dict):
                    for sku, row in inv_map.items():
                        if sku in deleted_skus:
                            continue
                        if isinstance(row, dict) and bn.code_id in row:
                            qty = max(0, int(row[bn.code_id]))
                            execute(
                                cn,
                                """
                                INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                                VALUES (%s, %s, %s, NOW())
                                ON CONFLICT (branch_id, sku) DO NOTHING
                                """,
                                (bn.branch_id, sku, qty),
                            )
                    for d_sku in deleted_skus:
                        has_ord = fetch_one(
                            cn,
                            "SELECT 1 AS ok FROM order_items WHERE branch_id = %s AND sku = %s LIMIT 1",
                            (bn.branch_id, d_sku),
                        )
                        has_po = fetch_one(
                            cn,
                            "SELECT 1 AS ok FROM purchase_order_items WHERE branch_id = %s AND sku = %s LIMIT 1",
                            (bn.branch_id, d_sku),
                        )
                        if not has_ord and not has_po:
                            execute(cn, "DELETE FROM branch_inventory WHERE branch_id = %s AND sku = %s", (bn.branch_id, d_sku))

                # 7b. Staff shard (admin only)
                if is_admin and staff_list is not None:
                    branch_staff = [s for s in staff_list if s.get("branch") == bn.code_id]
                    keep_s = [s["id"] for s in branch_staff if s.get("id")]
                    for s in branch_staff:
                        role_val = staff_roles.get(s["id"], s.get("rbacRole", "sales"))
                        execute(
                            cn,
                            """
                            INSERT INTO staff (branch_id, staff_id, name, email, role_title, rbac_role, shift, performance)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (branch_id, staff_id) DO UPDATE SET
                              name = EXCLUDED.name, email = EXCLUDED.email, role_title = EXCLUDED.role_title,
                              rbac_role = EXCLUDED.rbac_role, shift = EXCLUDED.shift, performance = EXCLUDED.performance
                            """,
                            (bn.branch_id, s["id"], s["name"], s.get("email", ""), s.get("role", ""), role_val, s.get("shift", "Full-time"), s.get("performance", "100% KPI")),
                        )
                    if keep_s:
                        execute(cn, "DELETE FROM staff WHERE branch_id = %s AND NOT (staff_id = ANY(%s))", (bn.branch_id, keep_s))
                    else:
                        execute(cn, "DELETE FROM staff WHERE branch_id = %s", (bn.branch_id,))

                # 7f. Warranties shard (+ warranty_history + copy to HQ hq_warranties / hq_warranty_history for offline-branch read-only lookup)
                if warranties_list is not None:
                    branch_w = [w for w in warranties_list if w.get("branch") == bn.code_id]
                    keep_w = [w["id"] for w in branch_w if w.get("id")]
                    serial_meta_map: Dict[str, Dict[str, Any]] = {}
                    sn_list = [str(w.get("serial") or "").strip().upper() for w in branch_w if w.get("serial")]
                    if sn_list:
                        serial_meta_map = _fetch_serial_meta_with_dates(cn, bn.branch_id, sn_list)
                    existing_w_map: Dict[str, Dict[str, Any]] = {
                        ew["warranty_id"]: ew
                        for ew in fetch_all(
                            cn,
                            "SELECT warranty_id, status, issue FROM warranties WHERE branch_id = %s",
                            (bn.branch_id,),
                        )
                    }
                    sync_actor = str((session_staff or {}).get("id") or "SYSTEM").strip() or "SYSTEM"
                    appended_history_rows: List[Dict[str, Any]] = []
                    for w in branch_w:
                        w_id = w["id"]
                        w_issue = w.get("issue", "")
                        w_rec_date = w.get("receivedDate", "")
                        w_status = w.get("status", "Đang kiểm tra")
                        prev_w = existing_w_map.get(w_id)
                        execute(
                            cn,
                            """
                            INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (branch_id, warranty_id) DO UPDATE SET
                              status = EXCLUDED.status, issue = EXCLUDED.issue
                            """,
                            (bn.branch_id, w_id, w.get("serial"), w.get("customerId"), w_issue, w_rec_date, w_status),
                        )
                        if prev_w is None:
                            hrow = _append_warranty_history_row(
                                cn,
                                branch_id=bn.branch_id,
                                warranty_id=w_id,
                                status=w_status,
                                action="RECEIVED",
                                actor=sync_actor,
                                note=w_issue,
                                logged_at=w_rec_date or _today_label(),
                                received_branch_id=bn.branch_id,
                            )
                            appended_history_rows.append(hrow)
                        elif (prev_w.get("status") or "") != w_status or (prev_w.get("issue") or "") != w_issue:
                            act = "STATUS_CHANGED" if (prev_w.get("status") or "") != w_status else "UPDATED"
                            hrow = _append_warranty_history_row(
                                cn,
                                branch_id=bn.branch_id,
                                warranty_id=w_id,
                                status=w_status,
                                action=act,
                                actor=sync_actor,
                                note=w_issue,
                                logged_at=_today_label(),
                                received_branch_id=bn.branch_id,
                            )
                            appended_history_rows.append(hrow)
                    if is_admin:
                        if keep_w:
                            execute(cn, "DELETE FROM warranties WHERE branch_id = %s AND NOT (warranty_id = ANY(%s))", (bn.branch_id, keep_w))
                        else:
                            execute(cn, "DELETE FROM warranties WHERE branch_id = %s", (bn.branch_id,))
                    if hq_online:
                        try:
                            with connect_hq() as hq_w:
                                for w in branch_w:
                                    sn_up = str(w.get("serial") or "").strip().upper()
                                    _upsert_hq_warranty_row(
                                        hq_w,
                                        warranty_id=w["id"],
                                        branch_id=bn.branch_id,
                                        branch_code=bn.code_id,
                                        serial_number=w.get("serial") or "",
                                        customer_id=w.get("customerId"),
                                        issue=w.get("issue", ""),
                                        received_date=w.get("receivedDate", ""),
                                        status=w.get("status", "Đang kiểm tra"),
                                        serial_meta=serial_meta_map.get(sn_up),
                                    )
                                for hrow in appended_history_rows:
                                    _upsert_hq_warranty_history_row(hq_w, hrow, bn.branch_id)
                                if is_admin:
                                    if keep_w:
                                        execute(hq_w, "DELETE FROM hq_warranties WHERE branch_id = %s AND NOT (warranty_id = ANY(%s))", (bn.branch_id, keep_w))
                                    else:
                                        execute(hq_w, "DELETE FROM hq_warranties WHERE branch_id = %s", (bn.branch_id,))
                        except Exception:
                            pass

        except Exception:
            offline_branches.append(bn.code_id)

    return {
        "ok": True,
        "hqOnline": hq_online,
        "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
        "offlineBranches": offline_branches,
    }


def reset_cluster_data() -> Dict[str, Any]:
    bootstrap_cluster(force_reseed=True)
    try:
        from backend.unstructured import ensure_unstructured_ready
        ensure_unstructured_ready(force_reseed=True)
    except Exception as exc:
        print(f"[TechCore Reset Warning] Unstructured reset issue: {exc}")
    return {"ok": True, "message": f"Đã đặt lại dữ liệu chuẩn trên {1 + len(BRANCH_NODES)} node PostgreSQL, MongoDB và MinIO"}


TIER_RANK = {"Thành viên": 0, "Bạc": 1, "Vàng": 2, "Kim Cương": 3, "VIP / Doanh nghiệp": 4}


def _calc_tier(spend: int, current_tier: str = "Thành viên") -> str:
    cur = (current_tier or "Thành viên").strip()
    if cur == "VIP / Doanh nghiệp":
        return cur
    if spend >= 100_000_000:
        earned = "Kim Cương"
    elif spend >= 50_000_000:
        earned = "Vàng"
    elif spend >= 15_000_000:
        earned = "Bạc"
    else:
        earned = "Thành viên"
    return earned if TIER_RANK.get(earned, 0) > TIER_RANK.get(cur, 0) else cur


def _sync_customer_tiers_from_shards() -> None:
    try:
        with connect_hq() as hq:
            custs = fetch_all(hq, "SELECT customer_id, tier FROM customers")
            if not custs:
                return
            by_id = {c["customer_id"]: 0 for c in custs}
            for bn in BRANCH_NODES:
                try:
                    with connect_branch(bn.branch_id) as cn:
                        for o in fetch_all(
                            cn,
                            """
                            SELECT customer_id, SUM(total) AS spend FROM orders
                            WHERE status <> 'Đã hủy' AND customer_id IS NOT NULL
                            GROUP BY customer_id
                            """,
                        ):
                            cid = o.get("customer_id")
                            if cid in by_id:
                                by_id[cid] += int(float(o.get("spend") or 0))
                except Exception:
                    pass
            for c in custs:
                cid = c["customer_id"]
                spend_val = by_id.get(cid, 0)
                new_tier = _calc_tier(spend_val, c.get("tier") or "Thành viên")
                if new_tier != (c.get("tier") or "Thành viên"):
                    execute(hq, "CALL sp_cap_nhat_hang_khach_hang(%s, %s)", (cid, spend_val))
    except Exception:
        pass


def _norm_phone(v: str) -> str:
    return re.sub(r"\D+", "", str(v or ""))


def _hash_password(password: str, salt_hex: Optional[str] = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, 100_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    parts = str(stored or "").split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    expected = _hash_password(password, parts[1])
    return hmac.compare_digest(expected, stored)


def _cust_dict(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": r["customer_id"],
        "name": r["name"],
        "phone": r["phone"],
        "email": r.get("email") or "",
        "province": r.get("province") or "",
        "address": r.get("address") or "",
        "tier": r.get("tier") or "Thành viên",
    }


def customer_register(name: str, phone: str, password: str, email: str = "", province: str = "", address: str = "") -> Dict[str, Any]:
    name = str(name or "").strip()
    phone = str(phone or "").strip()
    norm = _norm_phone(phone)
    if not name:
        return {"ok": False, "message": "Vui lòng nhập họ và tên."}
    if len(norm) < 9 or len(norm) > 11:
        return {"ok": False, "message": "Số điện thoại không hợp lệ."}
    if len(str(password or "")) < 6:
        return {"ok": False, "message": "Mật khẩu tối thiểu 6 ký tự."}

    pw_hash = _hash_password(password)
    with connect_hq() as hq:
        existing = find_customer_by_phone(hq, norm)
        if existing and (existing.get("password_hash") or "").strip():
            return {"ok": False, "message": "Số điện thoại này đã có tài khoản. Vui lòng đăng nhập."}

        if existing:
            execute(
                hq,
                """
                UPDATE customers
                SET name = %s, phone = %s,
                    email = CASE WHEN %s <> '' THEN %s ELSE email END,
                    province = CASE WHEN %s <> '' THEN %s ELSE province END,
                    address = CASE WHEN %s <> '' THEN %s ELSE address END,
                    password_hash = %s
                WHERE customer_id = %s
                """,
                (name, phone, email.strip(), email.strip(), province.strip(), province.strip(), address.strip(), address.strip(), pw_hash, existing["customer_id"]),
            )
            row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (existing["customer_id"],))
        else:
            seq = fetch_one(hq, "SELECT nextval('seq_customer_id') AS v")["v"]
            cid = f"KH-{int(seq):05d}"
            execute(
                hq,
                """
                INSERT INTO customers (customer_id, name, phone, email, province, address, password_hash, tier)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Thành viên')
                ON CONFLICT DO NOTHING
                """,
                (cid, name, phone, email.strip(), province.strip(), address.strip(), pw_hash),
            )
            row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (cid,))
            if not row:
                return {"ok": False, "message": "Số điện thoại này vừa được đăng ký. Vui lòng đăng nhập."}
    return {"ok": True, "customer": _cust_dict(row)}


def customer_login(identifier: str, password: str) -> Dict[str, Any]:
    raw = str(identifier or "").strip()
    pw = str(password or "")
    norm = _norm_phone(raw)
    email_l = raw.lower()
    if not raw or not pw:
        return {"ok": False, "message": "Vui lòng nhập đầy đủ số điện thoại/email và mật khẩu."}
    # Password hashes exist ONLY on pg-hq (never replicated to branch shards)
    with connect_hq() as hq:
        if "@" in raw:
            rows = fetch_all(hq, "SELECT * FROM customers WHERE LOWER(email) = %s ORDER BY created_at", (email_l,))
        else:
            rows = find_customers_by_phone(hq, norm) if len(norm) >= 8 else []
    # Dữ liệu cũ có thể còn hồ sơ trùng: ưu tiên hồ sơ đã có mật khẩu
    cust = next((r for r in rows if (r.get("password_hash") or "").strip()), rows[0] if rows else None)
    if not cust:
        return {"ok": False, "message": "Không tìm thấy tài khoản. Vui lòng kiểm tra lại hoặc đăng ký mới."}
    stored_pw = (cust.get("password_hash") or "").strip()
    if not stored_pw or not _verify_password(pw, stored_pw):
        return {"ok": False, "message": "Mật khẩu không đúng."}
    return {"ok": True, "customer": _cust_dict(cust)}


def get_customer_orders(customer_id: str) -> List[Dict[str, Any]]:
    """Return ONLY orders (including buildPhotos) belonging to the authenticated customer_id."""
    prof = get_customer_profile(customer_id)
    if not prof:
        return []
    return prof.get("orders") or []


def get_customer_profile(customer_id: str) -> Optional[Dict[str, Any]]:
    try:
        with connect_hq() as hq:
            cust = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
            if not cust:
                return None
            prod_rows = fetch_all(hq, "SELECT sku, name, warranty FROM products")
            sku_names = {r["sku"]: r["name"] for r in prod_rows}
            sku_warranties = {r["sku"]: int(r.get("warranty") or 36) for r in prod_rows}
    except Exception:
        cn_ctx, _ = _first_online_shard_conn()
        with cn_ctx as cn:
            cust = fetch_one(cn, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
            if not cust:
                return None
            prod_rows = fetch_all(cn, "SELECT sku, name, warranty FROM products")
            sku_names = {r["sku"]: r["name"] for r in prod_rows}
            sku_warranties = {r["sku"]: int(r.get("warranty") or 36) for r in prod_rows}

    orders_out: List[Dict[str, Any]] = []
    serials_list: List[Dict[str, Any]] = []

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                my_orders = fetch_all(
                    cn,
                    "SELECT * FROM orders WHERE branch_id = %s AND customer_id = %s ORDER BY created_at DESC, order_id DESC",
                    (bn.branch_id, customer_id),
                )
                if not my_orders:
                    continue
                order_ids = [o["order_id"] for o in my_orders]
                history_map = _fetch_customer_history_for_orders(cn, my_orders)
                photos_by_order = _fetch_order_build_photos_map(cn, bn.branch_id, order_ids)
                items_by_order: Dict[str, List[Dict[str, Any]]] = {}
                item_snap_by_key: Dict[Tuple[str, str], Any] = {}
                for it in fetch_all(cn, "SELECT * FROM order_items WHERE order_id = ANY(%s)", (order_ids,)):
                    snap = _safe_json(it.get("item_snapshot"), {})
                    item_snap_by_key[(it["order_id"], it["sku"])] = snap
                    items_by_order.setdefault(it["order_id"], []).append({
                        "sku": it["sku"],
                        "name": snap.get("name") or sku_names.get(it["sku"], it["sku"]),
                        "qty": int(it["qty"]),
                        "price": int(float(it["unit_price"])),
                    })
                orders_by_id = {o["order_id"]: o for o in my_orders}
                for sr in fetch_all(
                    cn,
                    "SELECT branch_id, serial_number, sku, status, purchase_id, order_id FROM serials WHERE order_id = ANY(%s) AND status IN ('DaBan', 'BaoHanh')",
                    (order_ids,),
                ):
                    oid = sr.get("order_id") or ""
                    orow = orders_by_id.get(oid) or {}
                    w_months = _resolve_warranty_months(
                        item_snap_by_key.get((oid, sr["sku"])),
                        sku_warranties.get(sr["sku"]),
                    )
                    sold_date, warranty_end = derive_serial_warranty_dates(
                        oid,
                        orow.get("order_date_label"),
                        orow.get("created_at"),
                        w_months,
                    )
                    serials_list.append({
                        "serial": sr["serial_number"],
                        "sku": sr["sku"],
                        "branch": bn.code_id,
                        "status": sr["status"],
                        "orderId": oid,
                        "soldDate": sold_date or "",
                        "warrantyEnd": warranty_end or "",
                    })
                for o in my_orders:
                    o_items = items_by_order.get(o["order_id"], [])
                    total_val = int(float(o.get("total") or 0)) or sum(i["price"] * i["qty"] for i in o_items)
                    c_name, c_phone, _c_addr, hist_addr = _resolve_order_customer_info(
                        o, history_map, {customer_id: cust}
                    )
                    deliv = str(o.get("delivery_address") or "").strip()
                    orders_out.append({
                        "id": o["order_id"],
                        "branch": bn.code_id,
                        "date": o.get("order_date_label") or "",
                        "customerId": o.get("customer_id") or customer_id,
                        "customerName": c_name or cust["name"],
                        "phone": c_phone or cust["phone"],
                        "address": deliv or hist_addr or cust.get("address") or "",
                        "paymentMethod": o.get("payment_method") or "",
                        "status": o["status"],
                        "total": total_val,
                        "buildPhotos": photos_by_order.get(o["order_id"], []),
                        "items": o_items,
                    })
        except Exception:
            pass

    spend = sum(o["total"] for o in orders_out if o["status"] != "Đã hủy")
    new_tier = _calc_tier(spend, cust.get("tier") or "Thành viên")
    if new_tier != (cust.get("tier") or "Thành viên"):
        try:
            with connect_hq() as hq:
                execute(hq, "CALL sp_cap_nhat_hang_khach_hang(%s, %s)", (customer_id, spend))
            cust["tier"] = new_tier
        except Exception:
            pass

    return {"ok": True, "customer": _cust_dict(cust), "orders": orders_out, "serials": serials_list}


def update_customer_profile(customer_id: str, name: str, phone: str, email: str = "", province: str = "", address: str = "") -> Dict[str, Any]:
    name = str(name or "").strip()
    phone = str(phone or "").strip()
    norm = _norm_phone(phone)
    if not name:
        return {"ok": False, "message": "Họ và tên không được để trống."}
    if len(norm) < 9 or len(norm) > 11:
        return {"ok": False, "message": "Số điện thoại không hợp lệ."}
    with connect_hq() as hq:
        if any(r["customer_id"] != customer_id for r in find_customers_by_phone(hq, norm, "customer_id")):
            return {"ok": False, "message": "Số điện thoại đã thuộc về khách hàng khác."}
        execute(
            hq,
            """
            UPDATE customers
            SET name = %s, phone = %s, email = %s, province = %s, address = %s
            WHERE customer_id = %s
            """,
            (name, phone, str(email or "").strip(), str(province or "").strip(), str(address or "").strip(), customer_id),
        )
        row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
        if not row:
            return {"ok": False, "message": "Không tìm thấy khách hàng."}
    return {"ok": True, "customer": _cust_dict(row)}


def get_db_routines_status() -> Dict[str, Any]:
    triggers: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []
    audit_logs: List[Dict[str, Any]] = []

    with connect_hq() as hq:
        for r in fetch_all(
            hq,
            """
            SELECT t.tgname AS name, c.relname AS table_name, p.proname AS func_name
            FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_proc p ON p.oid = t.tgfoid
            WHERE NOT t.tgisinternal AND c.relnamespace = 'public'::regnamespace
            ORDER BY t.tgname
            """,
        ):
            triggers.append({"node": "pg-hq", **r})
        for r in fetch_all(
            hq,
            """
            SELECT p.proname AS name, CASE p.prokind WHEN 'p' THEN 'PROCEDURE' ELSE 'FUNCTION' END AS kind,
                   pg_get_function_identity_arguments(p.oid) AS args
            FROM pg_proc p
            WHERE p.pronamespace = 'public'::regnamespace
              AND (p.proname LIKE 'sp_%' OR p.proname LIKE 'fn_%')
            ORDER BY kind DESC, p.proname
            """,
        ):
            procedures.append({"node": "pg-hq", **r})
        for r in fetch_all(
            hq,
            "SELECT log_id, target_table, entity_id, action, detail, created_at FROM hq_audit_logs ORDER BY log_id DESC LIMIT 12",
        ):
            audit_logs.append({
                "node": "pg-hq",
                "logId": r["log_id"],
                "table": r["target_table"],
                "entityId": r["entity_id"],
                "action": r["action"],
                "detail": _safe_json(r.get("detail"), {}),
                "createdAt": str(r["created_at"])[:19],
            })

    # Query branch shard routines from pg-cn1 (representative) and aggregate shard_audit_logs across all 5 shards
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                if bn.branch_id == 1:
                    for r in fetch_all(
                        cn,
                        """
                        SELECT t.tgname AS name, c.relname AS table_name, p.proname AS func_name
                        FROM pg_trigger t
                        JOIN pg_class c ON c.oid = t.tgrelid
                        JOIN pg_proc p ON p.oid = t.tgfoid
                        WHERE NOT t.tgisinternal AND c.relnamespace = 'public'::regnamespace
                        ORDER BY t.tgname
                        """,
                    ):
                        triggers.append({"node": "pg-cn1..5", **r})
                    for r in fetch_all(
                        cn,
                        """
                        SELECT p.proname AS name, CASE p.prokind WHEN 'p' THEN 'PROCEDURE' ELSE 'FUNCTION' END AS kind,
                               pg_get_function_identity_arguments(p.oid) AS args
                        FROM pg_proc p
                        WHERE p.pronamespace = 'public'::regnamespace
                          AND (p.proname LIKE 'sp_%' OR p.proname LIKE 'fn_%')
                        ORDER BY kind DESC, p.proname
                        """,
                    ):
                        procedures.append({"node": "pg-cn1..5", **r})
                for r in fetch_all(
                    cn,
                    "SELECT log_id, branch_id, target_table, entity_id, action, detail, created_at FROM shard_audit_logs ORDER BY log_id DESC LIMIT 4",
                ):
                    audit_logs.append({
                        "node": bn.service,
                        "logId": r["log_id"],
                        "table": r["target_table"],
                        "entityId": r["entity_id"],
                        "action": r["action"],
                        "detail": _safe_json(r.get("detail"), {}),
                        "createdAt": str(r["created_at"])[:19],
                    })
        except Exception:
            pass

    audit_logs.sort(key=lambda x: x["createdAt"], reverse=True)
    return {
        "triggers": triggers,
        "procedures": [p for p in procedures if p["kind"] == "PROCEDURE"],
        "functions": [p for p in procedures if p["kind"] == "FUNCTION"],
        "auditLogs": audit_logs[:20],
    }


def run_db_routine_demo(routine: str, branch_id: int = 1) -> Dict[str, Any]:
    branch_id = max(1, min(len(BRANCH_NODES), int(branch_id or 1)))
    if routine == "upgrade_tiers":
        _sync_customer_tiers_from_shards()
        with connect_hq() as hq:
            rows = fetch_all(hq, "SELECT customer_id, name, tier FROM customers ORDER BY customer_id")
            logs = fetch_all(hq, "SELECT log_id, entity_id, action, detail FROM hq_audit_logs ORDER BY log_id DESC LIMIT 5")
        return {
            "ok": True,
            "routine": "CALL sp_cap_nhat_hang_khach_hang(customer_id, total_spend)",
            "node": "pg-hq (Master -> Logical Replication)",
            "sql": "CALL sp_cap_nhat_hang_khach_hang(p_customer_id, p_total_spend);",
            "message": f"Đã thực thi Stored Procedure kiểm tra & nâng hạng cho {len(rows)} khách hàng trên pg-hq.",
            "rows": rows[:6],
            "logs": logs,
        }

    if routine == "guard_inventory":
        caught_error = ""
        with connect_branch(branch_id) as cn:
            cur = cn.cursor()
            cur.execute("SAVEPOINT sp_guard_test")
            try:
                cur.execute("UPDATE branch_inventory SET qty = -5 WHERE branch_id = %s AND sku = 'CPU-AMD7800X3D'", (branch_id,))
            except Exception as exc:
                caught_error = str(exc).strip().splitlines()[0]
                cur.execute("ROLLBACK TO SAVEPOINT sp_guard_test")
            cur.close()
        return {
            "ok": True,
            "routine": "BEFORE UPDATE ON branch_inventory -> trg_shard_guard_inventory",
            "node": f"pg-cn{branch_id}",
            "sql": f"UPDATE branch_inventory SET qty = -5 WHERE branch_id = {branch_id} AND sku = 'CPU-AMD7800X3D';",
            "message": f"Trigger đã chặn thành công thao tác ghi âm tồn kho: \"{caught_error}\"",
            "rows": [{"blockedError": caught_error}],
        }

    if routine == "build_pc_bom":
        bom_json = json.dumps([{"sku": "CPU-AMD7800X3D", "qty": 1}, {"sku": "GPU-NV4070S", "qty": 1}])
        with connect_branch(branch_id) as cn:
            before = fetch_all(cn, "SELECT sku, qty FROM branch_inventory WHERE branch_id = %s AND sku IN ('CPU-AMD7800X3D', 'GPU-NV4070S') ORDER BY sku", (branch_id,))
            cur = cn.cursor()
            cur.execute("SAVEPOINT sp_bom_demo")
            cur.execute("CALL sp_build_pc_bom(%s, %s, %s, %s::jsonb)", (branch_id, "TTY-PC-SP-TEST", 1, bom_json))
            cur.execute("SELECT sku, qty FROM branch_inventory WHERE branch_id = %s AND sku IN ('CPU-AMD7800X3D', 'GPU-NV4070S', 'TTY-PC-SP-TEST') ORDER BY sku", (branch_id,))
            after_cols = [d[0] for d in cur.description]
            during = [dict(zip(after_cols, r)) for r in cur.fetchall()]
            cur.execute("ROLLBACK TO SAVEPOINT sp_bom_demo")
            cur.close()
        return {
            "ok": True,
            "routine": "CALL sp_build_pc_bom(branch_id, pc_sku, build_qty, bom_jsonb)",
            "node": f"pg-cn{branch_id}",
            "sql": f"CALL sp_build_pc_bom({branch_id}, 'TTY-PC-SP-TEST', 1, '{bom_json}'::jsonb);",
            "message": f"Đã kiểm chứng trừ kho BOM nguyên tử trên pg-cn{branch_id} (CPU & VGA giảm 1, PC tăng 1; rollback savepoint giữ nguyên tồn kho mẫu).",
            "rows": [{"before": before, "afterInsideTx": during}],
        }

    raise ValueError(f"Unsupported routine: {routine}")


def staff_set_account(staff_id: str, email: str, password: str) -> Dict[str, Any]:
    staff_id = str(staff_id or "").strip()
    email = str(email or "").strip().lower()
    password = str(password or "")
    if not staff_id:
        return {"ok": False, "message": "Thiếu mã nhân viên."}
    if len(password) < 4:
        return {"ok": False, "message": "Mật khẩu nhân viên tối thiểu 4 ký tự."}
    pw_hash = _hash_password(password)
    with connect_hq() as hq:
        if email and fetch_one(
            hq, "SELECT 1 AS ok FROM staff_accounts WHERE LOWER(email) = %s AND staff_id <> %s", (email, staff_id)
        ):
            return {"ok": False, "message": "Email này đã dùng cho tài khoản nhân viên khác."}
        execute(
            hq,
            """
            INSERT INTO staff_accounts (staff_id, email, password_hash, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (staff_id) DO UPDATE SET
              email = EXCLUDED.email, password_hash = EXCLUDED.password_hash, updated_at = NOW()
            """,
            (staff_id, email, pw_hash),
        )
    # Mirror credential hash to the staff member's own branch shard for HQ-offline Local Autonomy login
    if staff_id.upper() != "ADMIN":
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    sr = fetch_one(cn, "SELECT 1 AS ok FROM staff WHERE branch_id = %s AND staff_id = %s", (bn.branch_id, staff_id))
                    if sr:
                        execute(
                            cn,
                            """
                            INSERT INTO branch_staff_accounts (branch_id, staff_id, email, password_hash, updated_at)
                            VALUES (%s, %s, %s, %s, NOW())
                            ON CONFLICT (branch_id, staff_id) DO UPDATE SET
                              email = EXCLUDED.email, password_hash = EXCLUDED.password_hash, updated_at = NOW()
                            """,
                            (bn.branch_id, staff_id, email, pw_hash),
                        )
                        break
            except Exception:
                pass
    return {"ok": True, "staffId": staff_id, "email": email}


def staff_login(identifier: str, password: str) -> Dict[str, Any]:
    raw = str(identifier or "").strip()
    pw = str(password or "")
    if not raw or not pw:
        return {"ok": False, "message": "Vui lòng nhập đầy đủ mã nhân viên/email và mật khẩu."}
    low = raw.lower()
    acc = None
    hq_error = None
    try:
        with connect_hq(read_only=True) as hq:
            acc = fetch_one(
                hq,
                "SELECT * FROM staff_accounts WHERE LOWER(email) = %s OR LOWER(staff_id) = %s",
                (low, low),
            )
    except psycopg2.OperationalError as exc:
        hq_error = exc

    if hq_error is not None:
        # Local Autonomy fallback: authenticate branch staff directly against shard-local branch_staff_accounts
        any_shard_online = False
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    any_shard_online = True
                    b_acc = fetch_one(
                        cn,
                        """
                        SELECT staff_id, email, password_hash
                        FROM branch_staff_accounts
                        WHERE branch_id = %s AND (LOWER(email) = %s OR LOWER(staff_id) = %s)
                        """,
                        (bn.branch_id, low, low),
                    )
                    if b_acc:
                        if not _verify_password(pw, b_acc["password_hash"]):
                            return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}
                        sr = fetch_one(cn, "SELECT * FROM staff WHERE branch_id = %s AND staff_id = %s", (bn.branch_id, b_acc["staff_id"]))
                        if sr:
                            return {
                                "ok": True,
                                "autonomyAuth": True,
                                "staff": {
                                    "id": sr["staff_id"],
                                    "name": sr["name"],
                                    "email": sr.get("email") or b_acc["email"],
                                    "role": sr.get("role_title") or "Nhân viên",
                                    "rbacRole": sr.get("rbac_role") or "sales",
                                    "branch": bn.code_id,
                                },
                            }
            except Exception:
                continue
        if not any_shard_online:
            raise hq_error
        return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}

    if not acc or not _verify_password(pw, acc["password_hash"]):
        return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}

    if str(acc["staff_id"]).strip().upper() == "ADMIN":
        return {
            "ok": True,
            "staff": {
                "id": "ADMIN",
                "name": "Quản trị viên Hệ thống",
                "email": acc.get("email") or "admin@techtoyou.vn",
                "role": "Quản trị viên",
                "rbacRole": "admin",
                "branch": "ALL",
            },
        }

    # Locate staff details from branch shards
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                sr = fetch_one(cn, "SELECT * FROM staff WHERE staff_id = %s", (acc["staff_id"],))
                if sr:
                    return {
                        "ok": True,
                        "staff": {
                            "id": sr["staff_id"],
                            "name": sr["name"],
                            "email": sr.get("email") or acc["email"],
                            "role": sr.get("role_title") or "Nhân viên",
                            "rbacRole": sr.get("rbac_role") or "sales",
                            "branch": bn.code_id,
                        },
                    }
        except Exception:
            pass
    return {"ok": False, "message": "Không tìm thấy hồ sơ nhân sự trên chi nhánh."}


def filter_products_by_specs(
    category: str = "ALL",
    brand: str = "ALL",
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    q: str = "",
    sort: str = "featured",
    ram_gb: Optional[int] = None,
    ram_type: str = "",
    socket: str = "",
    vram_gb: Optional[int] = None,
    storage_gb: Optional[int] = None,
    wattage: Optional[int] = None,
    efficiency: str = "",
    form_factor: str = "",
    cooling_type: str = "",
    refresh_hz: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Filters catalog directly in PostgreSQL combining:
    - Structured 3NF columns (category, brand, price range) via B-Tree index
    - Semi-structured hardware attributes (`specifications @> ...::jsonb`) via GIN jsonb_path_ops index
    Supports Local Autonomy fallback to online branch replicas if pg-hq is offline.
    """
    where_clauses: List[str] = ["NOT is_deleted"]
    params: List[Any] = []
    preview_parts: List[str] = []

    cat = (category or "").strip()
    if cat and cat.upper() != "ALL":
        where_clauses.append("category = %s")
        params.append(cat)
        preview_parts.append(f"category = '{cat}'")

    br = (brand or "").strip()
    if br and br.upper() != "ALL":
        where_clauses.append("LOWER(brand) = LOWER(%s)")
        params.append(br)
        preview_parts.append(f"brand = '{br}'")

    if min_price is not None and min_price > 0:
        where_clauses.append("price >= %s")
        params.append(int(min_price))
        preview_parts.append(f"price >= {int(min_price)}")

    if max_price is not None and max_price > 0:
        where_clauses.append("price <= %s")
        params.append(int(max_price))
        preview_parts.append(f"price <= {int(max_price)}")

    kw = (q or "").strip()
    if kw:
        like = f"%{kw}%"
        where_clauses.append("(name ILIKE %s OR sku ILIKE %s OR brand ILIKE %s OR category ILIKE %s)")
        params.extend([like, like, like, like])
        preview_parts.append(f"name ILIKE '%{kw}%'")

    # Semi-structured JSONB containment object (hits GIN idx_products_specs_gin!)
    jsonb_cond: Dict[str, Any] = {}
    if ram_gb is not None and ram_gb > 0:
        jsonb_cond["ram_gb"] = int(ram_gb)
    if (ram_type or "").strip():
        jsonb_cond["ram_type"] = ram_type.strip()
    if (socket or "").strip():
        jsonb_cond["socket"] = socket.strip()
    if vram_gb is not None and vram_gb > 0:
        jsonb_cond["vram_gb"] = int(vram_gb)
    if storage_gb is not None and storage_gb > 0:
        jsonb_cond["storage_gb"] = int(storage_gb)
    if wattage is not None and wattage > 0:
        jsonb_cond["wattage"] = int(wattage)
    if (efficiency or "").strip():
        jsonb_cond["efficiency"] = efficiency.strip()
    if (form_factor or "").strip():
        jsonb_cond["form_factor"] = form_factor.strip()
    if (cooling_type or "").strip():
        jsonb_cond["cooling_type"] = cooling_type.strip()
    if refresh_hz is not None and refresh_hz > 0:
        jsonb_cond["refresh_hz"] = int(refresh_hz)

    if jsonb_cond:
        jsonb_str = json.dumps(jsonb_cond, ensure_ascii=False)
        where_clauses.append("specifications @> %s::jsonb")
        params.append(jsonb_str)
        preview_parts.append(f"specifications @> '{jsonb_str}'::jsonb")

    order_sql = "ORDER BY price ASC" if sort == "price-asc" else ("ORDER BY price DESC" if sort == "price-desc" else "ORDER BY updated_at DESC, sku ASC")
    sql = f"SELECT sku, name, category, brand, price, specifications FROM products WHERE {' AND '.join(where_clauses)} {order_sql}"

    t0 = time.perf_counter()
    rows: List[Dict[str, Any]] = []
    used_node = "pg-hq"
    try:
        with connect_hq() as hq:
            rows = fetch_all(hq, sql, tuple(params))
    except Exception:
        # Local Autonomy fallback: query replicated products table on any online shard
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    rows = fetch_all(cn, sql, tuple(params))
                    used_node = f"{bn.name} (Replica)"
                    break
            except Exception:
                continue

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    has_struct = bool((cat and cat.upper() != "ALL") or (br and br.upper() != "ALL") or min_price or max_price or kw)
    if jsonb_cond and has_struct:
        mode = "Bán cấu trúc JSONB (GIN) + Có cấu trúc 3NF (B-Tree)"
    elif jsonb_cond:
        mode = "Bán cấu trúc JSONB (GIN Index)"
    else:
        mode = "Có cấu trúc 3NF (B-Tree Index)"

    return {
        "ok": True,
        "count": len(rows),
        "skus": [r["sku"] for r in rows],
        "node": used_node,
        "elapsedMs": elapsed_ms,
        "queryMode": mode,
        "appliedSpecs": jsonb_cond,
        "sqlPreview": "WHERE " + " AND ".join(preview_parts) if preview_parts else "WHERE NOT is_deleted",
    }


# =============================================================================
# Concurrency-Safe Server-Owned Sales, Orders & Inventory Operations
# =============================================================================


def _normalize_sale_items(items: List[Dict[str, Any]]) -> Tuple[List[str], Dict[str, int], Dict[str, int], Dict[str, str]]:
    if not items or not isinstance(items, list):
        raise ServiceError("Đơn hàng phải có ít nhất 1 sản phẩm.", 400)
    grouped: Dict[str, int] = {}
    fallback_prices: Dict[str, int] = {}
    fallback_names: Dict[str, str] = {}
    for raw in items:
        sku = str((raw or {}).get("sku") or "").strip()
        if not sku:
            raise ServiceError("Thiếu mã SKU sản phẩm.", 400)
        try:
            qty = int((raw or {}).get("qty", 0))
        except (TypeError, ValueError):
            qty = 0
        if qty <= 0:
            raise ServiceError(f"Số lượng sản phẩm {sku} phải lớn hơn 0.", 400)
        grouped[sku] = grouped.get(sku, 0) + qty
        if (raw or {}).get("price") is not None:
            try:
                fallback_prices[sku] = max(0, int(float(raw["price"])))
            except (TypeError, ValueError):
                pass
        if (raw or {}).get("name"):
            fallback_names[sku] = str(raw["name"]).strip()
    sorted_skus = sorted(grouped.keys())
    return sorted_skus, grouped, fallback_prices, fallback_names


def _normalize_requested_serials(
    items: List[Dict[str, Any]],
    grouped_qty: Dict[str, int],
) -> Dict[str, List[str]]:
    requested_by_sku: Dict[str, List[str]] = {}
    seen_upper: set[str] = set()
    for raw in items:
        sku = str((raw or {}).get("sku") or "").strip()
        raw_serials = (raw or {}).get("serials")
        if raw_serials is None:
            continue
        if not isinstance(raw_serials, list):
            raise ServiceError("Danh sách mã Serial không hợp lệ.", 400)
        for s in raw_serials:
            sn = str(s or "").strip()
            if not sn:
                continue
            sn_up = sn.upper()
            if sn_up in seen_upper:
                raise ServiceError(f"Mã Serial {sn} bị chọn trùng lặp trong cùng đơn hàng.", 400)
            seen_upper.add(sn_up)
            requested_by_sku.setdefault(sku, []).append(sn)
    for sku, sn_list in requested_by_sku.items():
        max_qty = grouped_qty.get(sku, 0)
        if len(sn_list) > max_qty:
            raise ServiceError(
                f"Số lượng Serial đã chọn cho {sku} ({len(sn_list)}) vượt quá số lượng mua ({max_qty}).",
                400,
            )
    return requested_by_sku


def create_customer(
    name: str,
    phone: str,
    email: str = "",
    address: str = "",
    tier: str = "Thành viên",
) -> Dict[str, Any]:
    name_clean = str(name or "").strip()
    phone_clean = str(phone or "").strip()
    email_clean = str(email or "").strip()
    address_clean = str(address or "").strip()
    tier_clean = str(tier or "Thành viên").strip() or "Thành viên"
    norm = _norm_phone(phone_clean)

    if not name_clean:
        raise ServiceError("Vui lòng nhập họ tên khách hàng.", 400)
    if len(norm) < 9 or len(norm) > 11:
        raise ServiceError("Số điện thoại không hợp lệ (cần 9–11 chữ số).", 400)

    try:
        with connect_hq() as hq:
            if find_customer_by_phone(hq, norm, "customer_id"):
                raise ServiceError("Số điện thoại này đã tồn tại trong danh sách khách hàng.", 409)
            seq = fetch_one(hq, "SELECT nextval('seq_customer_id') AS v")["v"]
            cid = f"KH-{int(seq):05d}"
            execute(
                hq,
                """
                INSERT INTO customers (customer_id, name, phone, email, address, tier)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (cid, name_clean, phone_clean, email_clean, address_clean, tier_clean),
            )
            row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (cid,))
            return {"ok": True, "customer": _cust_dict(row)}
    except ServiceError:
        raise
    except psycopg2.errors.UniqueViolation as exc:
        raise ServiceError("Số điện thoại này đã tồn tại trong danh sách khách hàng.", 409) from exc
    except psycopg2.OperationalError as exc:
        raise ServiceError("Không kết nối được tới máy chủ để thêm khách hàng mới.", 503) from exc
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc


def _resolve_or_create_customer(
    branch_id: int,
    customer_id: Optional[str],
    customer_name: str,
    customer_phone: str,
    customer_email: str = "",
    customer_address: str = "",
    customer_tier: str = "Thành viên",
) -> Dict[str, Any]:
    cid = str(customer_id or "").strip() or None
    name = str(customer_name or "").strip()
    phone = str(customer_phone or "").strip()
    email = str(customer_email or "").strip()
    address = str(customer_address or "").strip()
    tier = str(customer_tier or "Thành viên").strip() or "Thành viên"

    if cid:
        try:
            with connect_hq() as hq:
                row = fetch_one(
                    hq,
                    "SELECT customer_id, name, phone, address, current_revision FROM customers WHERE customer_id = %s",
                    (cid,),
                )
                if row:
                    return {
                        "customer_id": row["customer_id"],
                        "customer_revision": max(1, int(row.get("current_revision") or 1)),
                        "name": row["name"],
                        "phone": row["phone"],
                        "address": row.get("address") or "",
                        "hq_synced": True,
                    }
        except Exception:
            try:
                with connect_branch(branch_id) as cn:
                    row = fetch_one(
                        cn,
                        "SELECT customer_id, name, phone, address, current_revision FROM customers WHERE customer_id = %s",
                        (cid,),
                    )
                    if row:
                        return {
                            "customer_id": row["customer_id"],
                            "customer_revision": max(1, int(row.get("current_revision") or 1)),
                            "name": row["name"],
                            "phone": row["phone"],
                            "address": row.get("address") or "",
                            "hq_synced": True,
                        }
            except Exception:
                pass
        return {
            "customer_id": cid,
            "customer_revision": 1,
            "name": name,
            "phone": phone,
            "address": address,
            "hq_synced": False,
        }

    norm = _norm_phone(phone)
    if not norm and (not name or name.lower() in ("khách lẻ", "khách lẻ tại quầy", "khách vãng lai")):
        return {
            "customer_id": None,
            "customer_revision": None,
            "name": name or "Khách lẻ",
            "phone": "",
            "address": "",
            "hq_synced": True,
        }
    try:
        with connect_hq() as hq:
            if norm:
                existing = find_customer_by_phone(
                    hq, norm, "customer_id, name, phone, address, current_revision"
                )
                if existing:
                    return {
                        "customer_id": existing["customer_id"],
                        "customer_revision": max(1, int(existing.get("current_revision") or 1)),
                        "name": existing["name"],
                        "phone": existing["phone"],
                        "address": existing.get("address") or "",
                        "hq_synced": True,
                    }
            if name or phone:
                seq = fetch_one(hq, "SELECT nextval('seq_customer_id') AS v")["v"]
                new_cid = f"KH-{int(seq):05d}"
                inserted = fetch_one(
                    hq,
                    """
                    INSERT INTO customers (customer_id, name, phone, email, address, tier)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    RETURNING customer_id, name, phone, address, current_revision
                    """,
                    (new_cid, name or "Khách lẻ", phone or "-", email or "-", address, tier),
                )
                if not inserted and norm:  # Quầy khác vừa tạo cùng số điện thoại
                    inserted = find_customer_by_phone(
                        hq, norm, "customer_id, name, phone, address, current_revision"
                    )
                    new_cid = (inserted or {}).get("customer_id") or new_cid
                rev = max(1, int((inserted or {}).get("current_revision") or 1))
                return {
                    "customer_id": new_cid,
                    "customer_revision": rev,
                    "name": (inserted or {}).get("name") or name or "Khách lẻ",
                    "phone": (inserted or {}).get("phone") or phone or "-",
                    "address": (inserted or {}).get("address") or address,
                    "hq_synced": True,
                }
    except Exception:
        # Local Autonomy fallback when pg-hq is offline: look up replicated customer or assign shard-local ID
        try:
            with connect_branch(branch_id) as cn:
                if norm:
                    existing = find_customer_by_phone(
                        cn, norm, "customer_id, name, phone, address, current_revision"
                    )
                    if existing:
                        return {
                            "customer_id": existing["customer_id"],
                            "customer_revision": max(1, int(existing.get("current_revision") or 1)),
                            "name": existing["name"],
                            "phone": existing["phone"],
                            "address": existing.get("address") or "",
                            "hq_synced": True,
                        }
                if name or phone:
                    seq = fetch_one(cn, "SELECT nextval('seq_order_id') AS v")["v"]
                    return {
                        "customer_id": f"KH-CN{branch_id}-{int(seq):05d}",
                        "customer_revision": 1,
                        "name": name or "Khách lẻ",
                        "phone": phone,
                        "address": address,
                        "hq_synced": False,
                    }
        except Exception:
            pass
    return {
        "customer_id": None,
        "customer_revision": None,
        "name": name,
        "phone": phone,
        "address": address,
        "hq_synced": True,
    }


def _format_order_dict(
    order_row: Dict[str, Any],
    items_rows: List[Dict[str, Any]],
    branch_id: int,
    photos: Optional[List[str]] = None,
    history_map: Optional[Dict[Tuple[str, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    bn = BRANCH_ID_TO_NODE[branch_id]
    meta = _safe_json(order_row.get("order_metadata"), {})
    c_name, c_phone, c_addr, _hist_addr = _resolve_order_customer_info(
        order_row, history_map or {}
    )
    formatted_items = []
    for it in items_rows:
        snap = _safe_json(it.get("item_snapshot"), {})
        entry: Dict[str, Any] = {
            "sku": it["sku"],
            "name": snap.get("name") or it["sku"],
            "qty": int(it["qty"]),
            "price": int(float(it["unit_price"])),
        }
        if isinstance(snap.get("allocations"), list):
            entry["allocations"] = snap["allocations"]
        formatted_items.append(entry)
    return {
        "id": order_row["order_id"],
        "branch": bn.code_id,
        "customerId": order_row.get("customer_id"),
        "customerName": c_name,
        "phone": c_phone,
        "address": c_addr,
        "staffId": order_row.get("staff_id"),
        "channel": meta.get("channel") or ("Website" if order_row.get("source") == "web" else "POS"),
        "orderType": order_row.get("order_type") or "Bán lẻ",
        "paymentMethod": order_row.get("payment_method") or "Chuyển khoản",
        "date": order_row.get("order_date_label") or "",
        "status": order_row["status"],
        "total": int(float(order_row.get("total") or 0)),
        "buildPhotos": list(photos or []),
        "items": formatted_items,
        "clientRequestId": order_row.get("client_request_id"),
        "_shardNode": bn.service,
    }


def _load_order_with_details(cn, branch_id: int, order_row: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    oid = order_row["order_id"]
    items_rows = fetch_all(
        cn,
        "SELECT * FROM order_items WHERE branch_id = %s AND order_id = %s ORDER BY sku ASC",
        (branch_id, oid),
    )
    photos_map = _fetch_order_build_photos_map(cn, branch_id, [oid])
    history_map = _fetch_customer_history_for_orders(cn, [order_row])
    serial_rows = fetch_all(
        cn,
        "SELECT serial_number FROM serials WHERE branch_id = %s AND order_id = %s ORDER BY serial_number ASC",
        (branch_id, oid),
    )
    return (
        _format_order_dict(
            order_row,
            items_rows,
            branch_id,
            photos=photos_map.get(oid, []),
            history_map=history_map,
        ),
        [r["serial_number"] for r in serial_rows],
    )


def _assign_serials_in_tx(
    cn,
    branch_id: int,
    order_id: str,
    sku_qty: List[Tuple[str, int]],
    requested_serials_by_sku: Optional[Dict[str, List[str]]] = None,
) -> List[str]:
    assigned_all: List[str] = []
    req_map = requested_serials_by_sku or {}
    for sku, qty in sku_qty:
        existing_rows = fetch_all(
            cn,
            "SELECT serial_number FROM serials WHERE branch_id = %s AND order_id = %s AND sku = %s AND status <> 'TrongKho' ORDER BY serial_number ASC",
            (branch_id, order_id, sku),
        )
        assigned_all.extend(r["serial_number"] for r in existing_rows)
        assigned_count = len(existing_rows)

        # Validate & assign explicitly requested serials first inside the same transaction
        req_serials = sorted(req_map.get(sku) or [], key=lambda s: s.upper())
        for req_sn in req_serials:
            row = fetch_one(
                cn,
                """
                SELECT serial_number, sku, status FROM serials
                WHERE branch_id = %s AND UPPER(serial_number) = UPPER(%s)
                FOR UPDATE
                """,
                (branch_id, req_sn),
            )
            if not row:
                raise ServiceError(f"Mã Serial {req_sn} không có trong kho chi nhánh này.", 409)
            if row["sku"] != sku:
                raise ServiceError(f"Mã Serial {row['serial_number']} không thuộc sản phẩm {sku}.", 409)
            if row["status"] != "TrongKho":
                raise ServiceError(
                    f"Mã Serial {row['serial_number']} không còn trong kho để xuất bán.",
                    409,
                )
            execute(
                cn,
                """
                UPDATE serials
                SET status = 'DaBan', order_id = %s
                WHERE branch_id = %s AND serial_number = %s
                """,
                (order_id, branch_id, row["serial_number"]),
            )
            assigned_all.append(row["serial_number"])
            assigned_count += 1

        needed = max(0, int(qty) - assigned_count)
        if needed <= 0:
            continue
        avail_rows = fetch_all(
            cn,
            """
            SELECT serial_number FROM serials
            WHERE branch_id = %s AND sku = %s AND status = 'TrongKho'
            ORDER BY serial_number ASC
            LIMIT %s
            FOR UPDATE SKIP LOCKED
            """,
            (branch_id, sku, needed),
        )
        for r in avail_rows:
            sn = r["serial_number"]
            execute(
                cn,
                """
                UPDATE serials
                SET status = 'DaBan', order_id = %s
                WHERE branch_id = %s AND serial_number = %s
                """,
                (order_id, branch_id, sn),
            )
            assigned_all.append(sn)
        remaining = needed - len(avail_rows)
        prefix = re.sub(r"[^A-Za-z0-9]", "", sku)[:6].upper() or "SKU"
        for _ in range(remaining):
            sn_seq = fetch_one(cn, "SELECT nextval('seq_serial_id') AS v")["v"]
            sn = f"SN-{prefix}-CN{branch_id}-{int(sn_seq):06d}"
            execute(
                cn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                VALUES (%s, %s, %s, 'DaBan', NULL, %s)
                """,
                (branch_id, sn, sku, order_id),
            )
            assigned_all.append(sn)
    return assigned_all


def _fetch_products_map(cn, skus: List[str]) -> Dict[str, Dict[str, Any]]:
    if not skus:
        return {}
    rows = fetch_all(
        cn,
        "SELECT sku, name, price, warranty FROM products WHERE NOT is_deleted AND sku = ANY(%s)",
        (skus,),
    )
    return {r["sku"]: r for r in rows}


def _require_catalog_products(cn, sorted_skus: List[str]) -> Dict[str, Dict[str, Any]]:
    """Load catalog products from DB (falling back to pg-hq if replica hasn't caught up yet) and reject unknown SKUs."""
    prod_map = _fetch_products_map(cn, sorted_skus)
    missing = [s for s in sorted_skus if s not in prod_map]
    if missing:
        try:
            with connect_hq() as hq:
                hq_map = _fetch_products_map(hq, missing)
                prod_map.update(hq_map)
        except Exception:
            pass
    still_missing = [s for s in sorted_skus if s not in prod_map]
    if still_missing:
        raise ServiceError(f"Sản phẩm {still_missing[0]} không tồn tại hoặc đã ngừng kinh doanh.", 400)
    return prod_map


def get_entity_branch_and_owner(entity_type: str, entity_id: str) -> Optional[Dict[str, Any]]:
    """Resolve branch code and customer owner (if any) for an order or warranty across shards."""
    et = str(entity_type or "").strip().lower()
    eid = str(entity_id or "").strip()
    if not eid:
        return None
    if et == "order":
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    row = fetch_one(
                        cn,
                        "SELECT customer_id FROM orders WHERE branch_id = %s AND order_id = %s",
                        (bn.branch_id, eid),
                    )
                    if row is not None:
                        return {"branch": bn.code_id, "customerId": row.get("customer_id")}
            except Exception:
                continue
        return None
    if et == "warranty":
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    row = fetch_one(
                        cn,
                        "SELECT customer_id FROM warranties WHERE branch_id = %s AND warranty_id = %s",
                        (bn.branch_id, eid),
                    )
                    if row is not None:
                        return {"branch": bn.code_id, "customerId": row.get("customer_id")}
            except Exception:
                continue
        # Fallback to HQ read-only warranty replica if originating branch shard is offline
        try:
            with connect_hq() as hq:
                hrow = fetch_one(
                    hq,
                    "SELECT branch_code, customer_id FROM hq_warranties WHERE warranty_id = %s",
                    (eid,),
                )
                if hrow is not None:
                    return {
                        "branch": str(hrow.get("branch_code") or "").strip().upper(),
                        "customerId": hrow.get("customer_id"),
                    }
        except Exception:
            pass
        return None
    return None


def _apply_single_restock_entry(
    branch_id: int,
    sku: str,
    qty: int,
    order_id: str,
    reason: str,
    release_serials: bool = False,
) -> bool:
    """Cộng trả kho một dòng nhật ký. Trả về False nếu dòng này đã được cộng trước đó."""
    with connect_branch(branch_id) as ccn:
        # Dòng ghi vết nằm chung giao dịch với lệnh cộng kho nên dùng được làm dấu "đã trả": API tắt ngay sau khi
        # cộng kho, hoặc hai luồng cùng chạy, thì kho vẫn chỉ được cộng một lần.
        execute(ccn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"restock:{order_id}:{branch_id}:{sku}:{reason}",))
        if fetch_one(
            ccn,
            """
            SELECT 1 AS ok FROM shard_audit_logs
            WHERE branch_id = %s AND target_table = 'branch_inventory' AND entity_id = %s
              AND detail->>'order_id' = %s AND detail->>'reason' = %s
            """,
            (branch_id, sku, order_id, reason),
        ):
            return False
        execute(
            ccn,
            """
            INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (branch_id, sku) DO UPDATE SET
              qty = branch_inventory.qty + EXCLUDED.qty,
              updated_at = NOW()
            """,
            (branch_id, sku, qty),
        )
        action_name = "SP_CANCEL_ORDER_REMOTE" if release_serials else "SP_COMPENSATE_STOCK"
        execute(
            ccn,
            """
            INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
            VALUES (%s, 'branch_inventory', %s, %s, %s::jsonb)
            """,
            (branch_id, sku, action_name, json.dumps({"qty": qty, "order_id": order_id, "reason": reason})),
        )
        if release_serials:
            execute(
                ccn,
                """
                UPDATE serials
                SET status = 'TrongKho', order_id = NULL
                WHERE branch_id = %s AND order_id = %s AND status = 'DaBan'
                """,
                (branch_id, order_id),
            )
    return True


def reconcile_order_restock_journal(limit: int = 50) -> Dict[str, Any]:
    """
    Làm nốt các dòng còn lại trong `order_restock_journal`. Đơn mới dùng nhật ký đặt tại chi nhánh
    (`web_order_sagas`, `web_order_holds`), bảng này chỉ còn các dòng ghi từ phiên bản trước.
    Chi nhánh mất liên lạc bao lâu cũng được trả kho khi nối lại, nên không có giới hạn số lần thử.
    """
    processed = 0
    failed = 0
    try:
        with connect_hq() as hq:
            rows = fetch_all(
                hq,
                """
                SELECT journal_id, order_id, branch_id, sku, qty, reason, attempts
                FROM order_restock_journal
                WHERE status IN ('PENDING', 'FAILED')
                ORDER BY attempts ASC, journal_id ASC
                LIMIT %s
                """,
                (limit,),
            )
    except Exception as exc:
        return {"ok": False, "processed": 0, "failed": 0, "error": str(exc)}

    for row in rows:
        jid = int(row["journal_id"])
        release_serials = str(row.get("reason") or "").startswith("CANCEL_ORDER")
        try:
            _apply_single_restock_entry(
                int(row["branch_id"]),
                str(row["sku"]),
                int(row["qty"]),
                str(row["order_id"]),
                str(row["reason"]),
                release_serials=release_serials,
            )
            with connect_hq() as hq:
                execute(
                    hq,
                    """
                    UPDATE order_restock_journal
                    SET status = 'DONE', attempts = attempts + 1, last_error = NULL, processed_at = NOW()
                    WHERE journal_id = %s
                    """,
                    (jid,),
                )
            processed += 1
        except Exception as exc:
            try:
                with connect_hq() as hq:
                    execute(
                        hq,
                        """
                        UPDATE order_restock_journal
                        SET status = 'PENDING', attempts = attempts + 1, last_error = %s
                        WHERE journal_id = %s
                        """,
                        (str(exc)[:500], jid),
                    )
            except Exception:
                pass
            failed += 1
    return {"ok": failed == 0, "processed": processed, "failed": failed}


def get_order_restock_journal_status(limit: int = 20) -> Dict[str, Any]:
    """Tình trạng trả kho của đơn website lấy hàng ở nhiều chi nhánh, đọc từ nhật ký tại từng chi nhánh."""
    counts = {"pending": 0, "done": 0, "failed": 0}
    recent: List[Dict[str, Any]] = []
    offline: List[str] = []
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                row = fetch_one(
                    cn,
                    """
                    SELECT COUNT(*) FILTER (WHERE NOT settled) AS pending, COUNT(*) FILTER (WHERE settled) AS done
                    FROM web_order_sagas WHERE branch_id = %s AND state IN ('ABORTED', 'CANCELLED')
                    """,
                    (bn.branch_id,),
                )
                counts["pending"] += int(row["pending"] or 0)
                counts["done"] += int(row["done"] or 0)
                for r in fetch_all(
                    cn,
                    """
                    SELECT order_id, branch_id, state, settled, created_at, updated_at
                    FROM web_order_sagas WHERE branch_id = %s ORDER BY updated_at DESC LIMIT %s
                    """,
                    (bn.branch_id, limit),
                ):
                    r["created_at"] = r["created_at"].isoformat()
                    r["updated_at"] = r["updated_at"].isoformat()
                    recent.append(r)
        except psycopg2.Error:
            offline.append(bn.code_id)
    try:
        with connect_hq(read_only=True) as hq:
            old = fetch_one(hq, "SELECT COUNT(*) AS c FROM order_restock_journal WHERE status <> 'DONE'")
            counts["pending"] += int(old["c"] or 0)
    except psycopg2.Error:
        offline.append("HQ")
    recent.sort(key=lambda r: r["updated_at"], reverse=True)
    return {"ok": not offline, "counts": counts, "recent": recent[:limit], "offlineNodes": offline}


def _locate_order_shard(order_id: str, branch_hint: Optional[str] = None) -> int:
    candidates: List[int] = []
    if branch_hint and str(branch_hint).strip().upper() in CODE_TO_BRANCH_ID:
        candidates.append(CODE_TO_BRANCH_ID[str(branch_hint).strip().upper()])
    for bn in BRANCH_NODES:
        if bn.branch_id not in candidates:
            candidates.append(bn.branch_id)
    for bid in candidates:
        try:
            with connect_branch(bid) as cn:
                row = fetch_one(cn, "SELECT 1 AS ok FROM orders WHERE branch_id = %s AND order_id = %s", (bid, order_id))
                if row:
                    return bid
        except Exception:
            continue
    raise ServiceError(f"Không tìm thấy đơn hàng {order_id}.", 404)


def create_pos_order(
    branch: str,
    items: List[Dict[str, Any]],
    customer_id: Optional[str] = None,
    customer_name: str = "",
    customer_phone: str = "",
    customer_email: str = "",
    customer_tier: str = "Thành viên",
    staff_id: str = "NV-02",
    order_type: str = "Bán lẻ",
    payment_method: str = "Chuyển khoản",
    status: str = "Hoàn thành",
    client_request_id: Optional[str] = None,
    allow_tier_override: bool = False,
) -> Dict[str, Any]:
    branch_id = _resolve_branch_id(branch)
    branch_code = BRANCH_ID_TO_CODE[branch_id]
    sorted_skus, grouped_qty, _ignored_prices, _ignored_names = _normalize_sale_items(items)
    requested_serials_by_sku = _normalize_requested_serials(items, grouped_qty)
    allowed_statuses = {"Hoàn thành", "Chờ xác nhận", "Đang lắp ráp", "Đang giao 2h"}
    order_status = status if status in allowed_statuses else "Hoàn thành"
    req_id = str(client_request_id or "").strip() or None
    if req_id and len(req_id) > 80:
        raise ServiceError("Mã yêu cầu (clientRequestId) quá dài (tối đa 80 ký tự).", 400)

    effective_tier = customer_tier if allow_tier_override else "Thành viên"
    cust_info = _resolve_or_create_customer(
        branch_id=branch_id,
        customer_id=customer_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_email=customer_email,
        customer_tier=effective_tier,
    )
    resolved_cid = cust_info["customer_id"]
    resolved_rev = cust_info["customer_revision"]
    resolved_name = cust_info["name"]
    resolved_phone = cust_info["phone"]
    hq_synced_customer = bool(cust_info["hq_synced"])

    order_meta: Dict[str, Any] = {"channel": "POS"}
    if resolved_cid is None:
        if resolved_name:
            order_meta["guestName"] = resolved_name
        if resolved_phone:
            order_meta["guestPhone"] = resolved_phone
    elif not hq_synced_customer:
        order_meta["pendingCustomer"] = {"name": resolved_name, "phone": resolved_phone}

    now_lbl = _now_label()

    try:
        with connect_branch(branch_id) as cn:
            if req_id:
                execute(cn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"pos:{branch_id}:{req_id}",))
                existing = fetch_one(
                    cn,
                    "SELECT * FROM orders WHERE branch_id = %s AND client_request_id = %s",
                    (branch_id, req_id),
                )
                if existing:
                    ord_dict, sns = _load_order_with_details(cn, branch_id, existing)
                    idem_key = f"pos_order:{branch_id}:{req_id}"
                    ob = fetch_one(
                        cn,
                        "SELECT status FROM branch_hq_outbox WHERE idempotency_key = %s",
                        (idem_key,),
                    )
                    hq_synced = True if (not ob or ob.get("status") == "SYNCED") else False
                    return {
                        "ok": True,
                        "idempotent": True,
                        "order": ord_dict,
                        "serials": sns,
                        "hqSynced": hq_synced,
                        "queuedForHq": not hq_synced,
                    }

            prod_map = _require_catalog_products(cn, sorted_skus)
            seq_val = fetch_one(cn, "SELECT nextval('seq_order_id') AS v")["v"]
            order_id = f"DH-CN{branch_id}-{int(seq_val):06d}"

            # Lock & decrement in stable sorted SKU order via sp_xuat_kho_ban_hang
            for sku in sorted_skus:
                execute(cn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (branch_id, sku, grouped_qty[sku], order_id))

            item_rows_data = []
            total = 0
            sku_qty_list: List[Tuple[str, int]] = []
            for sku in sorted_skus:
                qty = grouped_qty[sku]
                p = prod_map[sku]
                # Server always computes unit price and product name from DB catalog; client values are ignored
                unit_price = int(float(p["price"]))
                prod_name = p["name"]
                warranty_m = int(p.get("warranty") or 36)
                total += unit_price * qty
                snap = {
                    "sku": sku,
                    "name": prod_name,
                    "unit_price": unit_price,
                    "warranty": warranty_m,
                    "allocations": [{"branch": branch_code, "branch_id": branch_id, "qty": qty}],
                }
                item_rows_data.append((sku, qty, unit_price, snap))
                sku_qty_list.append((sku, qty))

            execute(
                cn,
                """
                INSERT INTO orders (
                    branch_id, order_id, customer_id, customer_revision, delivery_address,
                    staff_id, order_type, payment_method, order_date_label, status,
                    total, source, order_metadata, client_request_id
                )
                VALUES (%s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s, 'pos', %s::jsonb, %s)
                """,
                (
                    branch_id, order_id, resolved_cid, resolved_rev,
                    staff_id or "NV-02", order_type or "Bán lẻ", payment_method or "Chuyển khoản",
                    now_lbl, order_status, total, json.dumps(order_meta), req_id,
                ),
            )
            for sku, qty, unit_price, snap in item_rows_data:
                execute(
                    cn,
                    """
                    INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (branch_id, order_id, sku, qty, unit_price, json.dumps(snap)),
                )

            assigned_serials = _assign_serials_in_tx(
                cn,
                branch_id,
                order_id,
                sku_qty_list,
                requested_serials_by_sku=requested_serials_by_sku,
            )

            # Durable branch-to-HQ forwarding event in the same ACID transaction (Case b)
            idem_key = f"pos_order:{branch_id}:{req_id or order_id}"
            hq_outbox_payload = {
                "order_id": order_id,
                "branch_id": branch_id,
                "branch_code": branch_code,
                "client_request_id": req_id,
                "customer_id": resolved_cid,
                "customer_name": resolved_name,
                "customer_phone": resolved_phone,
                "customer_email": str(customer_email or "").strip(),
                "staff_id": staff_id or "NV-02",
                "payment_method": payment_method or "Chuyển khoản",
                "status": order_status,
                "total": total,
            }
            execute(
                cn,
                """
                INSERT INTO branch_hq_outbox (
                    branch_id, idempotency_key, event_type, entity_id, payload, status
                )
                VALUES (%s, %s, 'POS_ORDER_SYNC', %s, %s::jsonb, 'PENDING')
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                (branch_id, idem_key, order_id, json.dumps(hq_outbox_payload)),
            )

            created_row = fetch_one(cn, "SELECT * FROM orders WHERE branch_id = %s AND order_id = %s", (branch_id, order_id))
            order_dict, _ = _load_order_with_details(cn, branch_id, created_row)
    except ServiceError:
        raise
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {branch_code} đang ngoại tuyến, không thể tạo đơn hàng.", 503) from exc
    except psycopg2.Error as exc:
        msg = _pg_err_msg(exc)
        status_code = 409 if ("tồn kho" in msg.lower() or exc.pgcode in ("23505", "P0001")) else 500
        raise ServiceError(msg, status_code) from exc

    hq_synced = False
    try:
        flush_res = flush_branch_hq_outbox(branch_id=branch_id, limit=20)
        if flush_res.get("hqOnline"):
            with connect_branch(branch_id) as cn_chk:
                ob = fetch_one(
                    cn_chk,
                    "SELECT status FROM branch_hq_outbox WHERE idempotency_key = %s",
                    (idem_key,),
                )
                hq_synced = bool(ob and ob.get("status") == "SYNCED")
    except Exception:
        hq_synced = False

    return {
        "ok": True,
        "idempotent": False,
        "order": order_dict,
        "serials": assigned_serials,
        "hqSynced": hq_synced,
        "queuedForHq": not hq_synced,
    }


def create_web_order(
    branch: str,
    items: List[Dict[str, Any]],
    customer_id: Optional[str] = None,
    customer_name: str = "",
    phone: str = "",
    email: str = "",
    address: str = "",
    raw_address: str = "",
    payment_method: str = "Thanh toán khi nhận hàng (COD)",
    promo_code: str = "",
    client_request_id: Optional[str] = None,
    authenticated_customer_id: Optional[str] = None,
) -> Dict[str, Any]:
    primary_branch_id = _resolve_branch_id(branch)
    primary_code = BRANCH_ID_TO_CODE[primary_branch_id]
    sorted_skus, grouped_qty, _ignored_prices, _ignored_names = _normalize_sale_items(items)
    req_id = str(client_request_id or "").strip() or None
    if req_id and len(req_id) > 80:
        raise ServiceError("Mã yêu cầu (clientRequestId) quá dài (tối đa 80 ký tự).", 400)

    # Identity is strictly server-owned: authenticated customer binds to their session ID + current revision;
    # guest checkout NEVER attaches to or leaks another customer's account.
    if authenticated_customer_id:
        cust_info = _resolve_or_create_customer(
            branch_id=primary_branch_id,
            customer_id=authenticated_customer_id,
            customer_name=customer_name,
            customer_phone=phone,
            customer_email=email,
            customer_address=raw_address or address,
            customer_tier="Thành viên",
        )
        resolved_cid = cust_info["customer_id"]
        resolved_rev = cust_info["customer_revision"]
        resolved_name = cust_info["name"]
        resolved_phone = cust_info["phone"]
        delivery_addr_to_store = _extract_delivery_address(address, raw_address, cust_info.get("address") or "")
        guest_meta_extra: Dict[str, Any] = {}
        if not cust_info.get("hq_synced"):
            guest_meta_extra["pendingCustomer"] = {
                "name": resolved_name,
                "phone": resolved_phone,
                "address": cust_info.get("address") or "",
            }
    else:
        resolved_cid = None
        resolved_rev = None
        resolved_name = str(customer_name or "").strip() or "Khách vãng lai"
        resolved_phone = str(phone or "").strip()
        delivery_addr_to_store = str(address or "").strip() or str(raw_address or "").strip() or None
        guest_meta_extra = {"guestName": resolved_name, "guestPhone": resolved_phone}

    now_lbl = _now_label()
    promo_norm = str(promo_code or "").strip().upper()
    inproc_lock = _get_request_lock(f"web:{primary_branch_id}:{req_id}") if req_id else None

    def _run_web_checkout() -> Dict[str, Any]:
        allocations: Dict[str, List[Dict[str, Any]]] = {sku: [] for sku in sorted_skus}
        remaining: Dict[str, int] = dict(grouped_qty)
        order_id = ""
        prod_map: Dict[str, Dict[str, Any]] = {}
        subtotal = 0
        shipping = 0
        discount = 0
        total = 0
        need_cross_branch = False
        duplicate_result: Optional[Dict[str, Any]] = None
        created_result: Dict[str, Any] = {}

        # Phase 1: check idempotency & lock primary branch
        try:
            with connect_branch(primary_branch_id) as cn:
                if req_id:
                    execute(cn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"web:{primary_branch_id}:{req_id}",))
                    existing = fetch_one(
                        cn,
                        "SELECT * FROM orders WHERE branch_id = %s AND client_request_id = %s",
                        (primary_branch_id, req_id),
                    )
                    if existing:
                        ord_dict, _ = _load_order_with_details(cn, primary_branch_id, existing)
                        return {"ok": True, "idempotent": True, "order": ord_dict}

                prod_map = _require_catalog_products(cn, sorted_skus)
                for sku in sorted_skus:
                    p = prod_map[sku]
                    up = int(float(p["price"]))
                    subtotal += up * grouped_qty[sku]
                shipping = 0 if (subtotal == 0 or subtotal >= 5_000_000) else 35_000
                discount = min(500_000, subtotal) if (subtotal > 0 and promo_norm == "TECHTOYOU500") else 0
                total = max(0, subtotal + shipping - discount)

                seq_val = fetch_one(cn, "SELECT nextval('seq_order_id') AS v")["v"]
                order_id = f"DH-WEB-CN{primary_branch_id}-{int(seq_val):06d}"

                # Lock primary branch rows in stable sorted SKU order
                avail_primary: Dict[str, int] = {}
                for sku in sorted_skus:
                    row = fetch_one(
                        cn,
                        "SELECT qty FROM branch_inventory WHERE branch_id = %s AND sku = %s FOR UPDATE",
                        (primary_branch_id, sku),
                    )
                    avail_primary[sku] = int(row["qty"]) if row else 0

                if all(avail_primary[sku] >= grouped_qty[sku] for sku in sorted_skus):
                    # Fast path: single-branch ACID transaction on primary shard
                    for sku in sorted_skus:
                        qty = grouped_qty[sku]
                        execute(cn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (primary_branch_id, sku, qty, order_id))
                        allocations[sku].append({"branch": primary_code, "branch_id": primary_branch_id, "qty": qty})
                        remaining[sku] = 0

                    meta = {
                        "channel": "Website",
                        "promoCode": promo_norm,
                        "discount": discount,
                        "shipping": shipping,
                        **guest_meta_extra,
                    }
                    execute(
                        cn,
                        """
                        INSERT INTO orders (
                            branch_id, order_id, customer_id, customer_revision, delivery_address,
                            staff_id, order_type, payment_method, order_date_label, status,
                            total, source, order_metadata, client_request_id
                        )
                        VALUES (%s, %s, %s, %s, %s, NULL, 'Website', %s, %s, 'Chờ xác nhận', %s, 'web', %s::jsonb, %s)
                        """,
                        (
                            primary_branch_id, order_id, resolved_cid, resolved_rev, delivery_addr_to_store,
                            payment_method or "COD", now_lbl, total, json.dumps(meta), req_id,
                        ),
                    )
                    for sku in sorted_skus:
                        p = prod_map[sku]
                        up = int(float(p["price"]))
                        pname = p["name"]
                        snap = {
                            "sku": sku,
                            "name": pname,
                            "unit_price": up,
                            "warranty": int(p.get("warranty") or 36),
                            "allocations": allocations[sku],
                        }
                        execute(
                            cn,
                            """
                            INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                            """,
                            (primary_branch_id, order_id, sku, grouped_qty[sku], up, json.dumps(snap)),
                        )
                    created_row = fetch_one(cn, "SELECT * FROM orders WHERE branch_id = %s AND order_id = %s", (primary_branch_id, order_id))
                    order_dict, _ = _load_order_with_details(cn, primary_branch_id, created_row)
                    return {"ok": True, "idempotent": False, "order": order_dict}
                else:
                    # Cross-branch path: take what primary has and release locks before touching other shards
                    need_cross_branch = True
                    primary_takes: List[Tuple[str, int]] = []
                    open_web_saga(cn, primary_branch_id, order_id)
                    for sku in sorted_skus:
                        take = min(avail_primary[sku], remaining[sku])
                        if take > 0:
                            execute(cn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (primary_branch_id, sku, take, order_id))
                            record_web_hold(cn, primary_branch_id, order_id, sku, take)
                            primary_takes.append((sku, take))
            if need_cross_branch:
                for sku, take in primary_takes:
                    allocations[sku].append({"branch": primary_code, "branch_id": primary_branch_id, "qty": take})
                    remaining[sku] -= take
        except ServiceError:
            raise
        except psycopg2.OperationalError as exc:
            raise ServiceError(f"Chi nhánh {primary_code} đang ngoại tuyến, không thể tạo đơn hàng.", 503) from exc
        except psycopg2.Error as exc:
            msg = _pg_err_msg(exc)
            raise ServiceError(msg, 409) from exc

        # Phase 2 (cross-branch saga): take remaining stock from other branches in deterministic order
        try:
            other_nodes = [bn for bn in BRANCH_NODES if bn.branch_id != primary_branch_id]
            for ob in other_nodes:
                need_skus = [s for s in sorted_skus if remaining[s] > 0]
                if not need_skus:
                    break
                branch_takes: List[Tuple[str, int]] = []
                try:
                    with connect_branch(ob.branch_id) as ocn:
                        for sku in need_skus:
                            row = fetch_one(
                                ocn,
                                "SELECT qty FROM branch_inventory WHERE branch_id = %s AND sku = %s FOR UPDATE",
                                (ob.branch_id, sku),
                            )
                            avail = int(row["qty"]) if row else 0
                            take = min(avail, remaining[sku])
                            if take > 0:
                                execute(ocn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (ob.branch_id, sku, take, order_id))
                                record_web_hold(ocn, ob.branch_id, order_id, sku, take)
                                branch_takes.append((sku, take))
                except psycopg2.OperationalError:
                    # Secondary branch offline; check if remaining branches can cover or fail & compensate below
                    continue
                for sku, take in branch_takes:
                    allocations[sku].append({"branch": ob.code_id, "branch_id": ob.branch_id, "qty": take})
                    remaining[sku] -= take

            short_skus = [s for s in sorted_skus if remaining[s] > 0]
            if short_skus:
                s0 = short_skus[0]
                pname = prod_map[s0]["name"]
                avail_taken = grouped_qty[s0] - remaining[s0]
                raise ServiceError(
                    f'"{pname}" chỉ còn {avail_taken} sản phẩm trong kho toàn chuỗi (không đủ {grouped_qty[s0]})!',
                    409,
                )

            # Phase 3: persist order + per-branch allocation snapshots on primary shard
            with connect_branch(primary_branch_id) as cn:
                if req_id:
                    execute(cn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"web:{primary_branch_id}:{req_id}",))
                    existing = fetch_one(
                        cn,
                        "SELECT * FROM orders WHERE branch_id = %s AND client_request_id = %s",
                        (primary_branch_id, req_id),
                    )
                    if existing:
                        abort_web_saga(cn, primary_branch_id, order_id)
                        ord_dict, _ = _load_order_with_details(cn, primary_branch_id, existing)
                        duplicate_result = {"ok": True, "idempotent": True, "order": ord_dict}
                if duplicate_result is None and not commit_web_saga(cn, primary_branch_id, order_id):
                    raise ServiceError("Yêu cầu đặt hàng đã quá thời gian xử lý. Vui lòng đặt lại.", 409)

                if duplicate_result is None:
                    meta = {
                        "channel": "Website",
                        "promoCode": promo_norm,
                        "discount": discount,
                        "shipping": shipping,
                        "crossBranch": True,
                        **guest_meta_extra,
                    }
                    execute(
                        cn,
                        """
                        INSERT INTO orders (
                            branch_id, order_id, customer_id, customer_revision, delivery_address,
                            staff_id, order_type, payment_method, order_date_label, status,
                            total, source, order_metadata, client_request_id
                        )
                        VALUES (%s, %s, %s, %s, %s, NULL, 'Website', %s, %s, 'Chờ xác nhận', %s, 'web', %s::jsonb, %s)
                        """,
                        (
                            primary_branch_id, order_id, resolved_cid, resolved_rev, delivery_addr_to_store,
                            payment_method or "COD", now_lbl, total, json.dumps(meta), req_id,
                        ),
                    )
                    for sku in sorted_skus:
                        p = prod_map[sku]
                        up = int(float(p["price"]))
                        pname = p["name"]
                        snap = {
                            "sku": sku,
                            "name": pname,
                            "unit_price": up,
                            "warranty": int(p.get("warranty") or 36),
                            "allocations": allocations[sku],
                        }
                        execute(
                            cn,
                            """
                            INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                            """,
                            (primary_branch_id, order_id, sku, grouped_qty[sku], up, json.dumps(snap)),
                        )
                    created_row = fetch_one(cn, "SELECT * FROM orders WHERE branch_id = %s AND order_id = %s", (primary_branch_id, order_id))
                    order_dict, _ = _load_order_with_details(cn, primary_branch_id, created_row)
                    created_result = {"ok": True, "idempotent": False, "order": order_dict}
            if duplicate_result is not None:
                settle_web_saga(primary_branch_id, order_id, "duplicate_client_request_id")
                return duplicate_result
            return created_result
        except Exception as exc:
            # Trả kho ngay nếu được. Nếu mất liên lạc hoặc API tắt tại đây, recover_web_sagas làm tiếp.
            try:
                with connect_branch(primary_branch_id) as acn:
                    abort_web_saga(acn, primary_branch_id, order_id)
                settle_web_saga(primary_branch_id, order_id, str(exc))
            except psycopg2.Error as comp_exc:
                print(f"[TechToYou] Đơn {order_id} chờ trả kho: {comp_exc}")
            if isinstance(exc, ServiceError):
                raise
            if isinstance(exc, psycopg2.Error):
                raise ServiceError(_pg_err_msg(exc), 409) from exc
            raise

    if inproc_lock is not None:
        with inproc_lock:
            result = _run_web_checkout()
    else:
        result = _run_web_checkout()

    if authenticated_customer_id and resolved_cid:
        _sync_customer_tiers_from_shards()
        updated_customer = None
        try:
            with connect_hq() as hq:
                crow = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (resolved_cid,))
                if crow:
                    updated_customer = _cust_dict(crow)
        except Exception:
            pass
        if updated_customer:
            result["customer"] = updated_customer
    return result


def update_order_status(
    order_id: str,
    next_status: str,
    staff_id: Optional[str] = None,
    branch: Optional[str] = None,
    restrict_to_branch: bool = False,
) -> Dict[str, Any]:
    allowed = {"Chờ xác nhận", "Đang lắp ráp", "Đang giao 2h", "Hoàn thành"}
    if next_status not in allowed:
        raise ServiceError(f"Trạng thái đơn hàng không hợp lệ: {next_status}", 400)
    branch_id = _locate_order_shard(order_id, branch)
    if restrict_to_branch:
        expected_branch_id = _resolve_branch_id(branch or "")
        if branch_id != expected_branch_id:
            raise ServiceError("Đơn hàng này không thuộc chi nhánh bạn đang trực.", 403)

    with connect_branch(branch_id) as cn:
        order_row = fetch_one(
            cn,
            "SELECT * FROM orders WHERE branch_id = %s AND order_id = %s FOR UPDATE",
            (branch_id, order_id),
        )
        if not order_row:
            raise ServiceError(f"Không tìm thấy đơn hàng {order_id}.", 404)
        if order_row["status"] == "Đã hủy":
            raise ServiceError(f"Đơn hàng {order_id} đã hủy, không thể cập nhật trạng thái.", 409)

        items_rows = fetch_all(
            cn,
            "SELECT * FROM order_items WHERE branch_id = %s AND order_id = %s ORDER BY sku ASC",
            (branch_id, order_id),
        )
        sku_qty_list = [(r["sku"], int(r["qty"])) for r in items_rows]
        assigned_serials = _assign_serials_in_tx(cn, branch_id, order_id, sku_qty_list)

        execute(
            cn,
            """
            UPDATE orders
            SET status = %s, staff_id = COALESCE(staff_id, %s)
            WHERE branch_id = %s AND order_id = %s
            """,
            (next_status, staff_id or "NV-02", branch_id, order_id),
        )
        updated_row = fetch_one(cn, "SELECT * FROM orders WHERE branch_id = %s AND order_id = %s", (branch_id, order_id))
        order_dict, _ = _load_order_with_details(cn, branch_id, updated_row)

    _sync_customer_tiers_from_shards()
    return {"ok": True, "order": order_dict, "serials": assigned_serials}


def cancel_order(order_id: str, branch: Optional[str] = None, restrict_to_branch: bool = False) -> Dict[str, Any]:
    primary_branch_id = _locate_order_shard(order_id, branch)
    if restrict_to_branch:
        expected_branch_id = _resolve_branch_id(branch or "")
        if primary_branch_id != expected_branch_id:
            raise ServiceError("Đơn hàng này không thuộc chi nhánh bạn đang trực.", 403)
    has_remote = False

    try:
        with connect_branch(primary_branch_id) as cn:
            items_rows = fetch_all(
                cn,
                "SELECT sku, qty, item_snapshot FROM order_items WHERE branch_id = %s AND order_id = %s ORDER BY sku ASC",
                (primary_branch_id, order_id),
            )
            for it in items_rows:
                snap = _safe_json(it.get("item_snapshot"), {})
                allocs = snap.get("allocations")
                if isinstance(allocs, list):
                    for a in allocs:
                        abid = int(a.get("branch_id") or CODE_TO_BRANCH_ID.get(str(a.get("branch") or ""), 0))
                        aqty = int(a.get("qty") or 0)
                        if abid and abid != primary_branch_id and aqty > 0:
                            has_remote = True

            # sp_hoan_kho_huy_don locks the order row FOR UPDATE, rejects already-cancelled or completed orders,
            # restores primary_branch_id's recorded allocation, frees DaBan serials, and marks status = 'Đã hủy'.
            execute(cn, "CALL sp_hoan_kho_huy_don(%s, %s)", (primary_branch_id, order_id))
            if has_remote:
                cancel_web_saga(cn, primary_branch_id, order_id)
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    # Trả phần hàng đã lấy ở chi nhánh khác. Chi nhánh nào đang mất liên lạc thì luồng nền trả sau.
    restock_pending = False
    if has_remote:
        try:
            restock_pending = not settle_web_saga(primary_branch_id, order_id, "cancel_order")
        except psycopg2.Error:
            restock_pending = True

    _sync_customer_tiers_from_shards()
    return {
        "ok": True,
        "orderId": order_id,
        "branch": BRANCH_ID_TO_CODE[primary_branch_id],
        "status": "Đã hủy",
        "restockPending": restock_pending,
    }


def update_order_photos(
    order_id: str,
    build_photos: List[str],
    branch: Optional[str] = None,
    restrict_to_branch: bool = False,
) -> Dict[str, Any]:
    branch_id = _locate_order_shard(order_id, branch)
    if restrict_to_branch:
        expected_branch_id = _resolve_branch_id(branch or "")
        if branch_id != expected_branch_id:
            raise ServiceError("Đơn hàng này không thuộc chi nhánh bạn đang phụ trách.", 403)
    photos: List[str] = []
    seen_urls: set[str] = set()
    for u in (build_photos or []):
        clean_u = str(u or "").strip()
        if clean_u.startswith(("/api/media/hash/", "assets/", "/assets/")) and clean_u not in seen_urls:
            seen_urls.add(clean_u)
            photos.append(clean_u)
            if len(photos) >= 6:
                break
    with connect_branch(branch_id) as cn:
        order_row = fetch_one(
            cn,
            "SELECT 1 AS ok FROM orders WHERE branch_id = %s AND order_id = %s FOR UPDATE",
            (branch_id, order_id),
        )
        if not order_row:
            raise ServiceError(f"Không tìm thấy đơn hàng {order_id}.", 404)
        execute(
            cn,
            "DELETE FROM order_build_photos WHERE branch_id = %s AND order_id = %s",
            (branch_id, order_id),
        )
        for seq, url in enumerate(photos, start=1):
            execute(
                cn,
                """
                INSERT INTO order_build_photos (branch_id, order_id, photo_seq, photo_url)
                VALUES (%s, %s, %s, %s)
                """,
                (branch_id, order_id, seq, url),
            )
    return {"ok": True, "orderId": order_id, "buildPhotos": photos}


def import_stock_from_supplier(
    branch: str,
    supplier_id: str,
    sku: str,
    qty: int,
    cost: float,
    staff_id: str = "NV-01",
    note: str = "Nhập bổ sung kho",
) -> Dict[str, Any]:
    branch_id = _resolve_branch_id(branch)
    sku_clean = str(sku or "").strip()
    if not sku_clean:
        raise ServiceError("Thiếu mã SKU cần nhập kho.", 400)
    qty_int = int(qty or 0)
    if qty_int <= 0:
        raise ServiceError("Số lượng nhập kho phải lớn hơn 0.", 400)
    cost_val = max(0, int(float(cost or 0)))
    now_lbl = _now_label()

    with connect_branch(branch_id) as cn:
        po_seq = fetch_one(cn, "SELECT nextval('seq_po_id') AS v")["v"]
        po_id = f"PN-2611-CN{branch_id}-{int(po_seq):04d}"

        execute(
            cn,
            """
            INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (branch_id, sku) DO UPDATE SET
              qty = branch_inventory.qty + EXCLUDED.qty,
              updated_at = NOW()
            """,
            (branch_id, sku_clean, qty_int),
        )

        prefix = re.sub(r"[^A-Za-z0-9]", "", sku_clean)[:6].upper() or "SKU"
        created_serials: List[str] = []
        for _ in range(qty_int):
            sn_seq = fetch_one(cn, "SELECT nextval('seq_serial_id') AS v")["v"]
            sn = f"SN-{prefix}-CN{branch_id}-{int(sn_seq):06d}"
            execute(
                cn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                VALUES (%s, %s, %s, 'TrongKho', %s, NULL)
                """,
                (branch_id, sn, sku_clean, po_id),
            )
            created_serials.append(sn)

        po_items = [{"sku": sku_clean, "qty": qty_int, "cost": cost_val}]
        execute(
            cn,
            """
            INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (branch_id, po_id, supplier_id, staff_id or "NV-01", now_lbl, note or "Nhập bổ sung kho"),
        )
        execute(
            cn,
            """
            INSERT INTO purchase_order_items (branch_id, po_id, sku, qty, unit_cost)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (branch_id, po_id, sku_clean, qty_int, cost_val),
        )
        execute(
            cn,
            """
            INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
            VALUES (%s, 'branch_inventory', %s, 'SP_IMPORT_STOCK', %s::jsonb)
            """,
            (branch_id, sku_clean, json.dumps({"po_id": po_id, "qty": qty_int, "supplier_id": supplier_id})),
        )

    return {
        "ok": True,
        "purchaseOrder": {
            "id": po_id,
            "branch": BRANCH_ID_TO_CODE[branch_id],
            "supplierId": supplier_id,
            "staffId": staff_id or "NV-01",
            "date": now_lbl,
            "note": note or "Nhập bổ sung kho",
            "items": po_items,
        },
        "serials": created_serials,
    }


def _record_transfer_stuck_error(
    transfer_id: str,
    error_message: str,
    *,
    dest_credited: Optional[bool] = None,
    source_cleaned: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """Best-effort persist a plain-Vietnamese stuck reason on `pg-hq` without failing if HQ is unreachable."""
    try:
        with connect_hq() as hq:
            sets = [
                "last_error = %s",
                "stuck_since = COALESCE(stuck_since, NOW())",
                "updated_at = NOW()",
            ]
            params: List[Any] = [str(error_message or "").strip()[:400]]
            if dest_credited is not None:
                sets.append("dest_credited = %s")
                params.append(bool(dest_credited))
            if source_cleaned is not None:
                sets.append("source_cleaned = %s")
                params.append(bool(source_cleaned))
            params.extend([transfer_id, list(STUCK_TRANSFER_STATUSES)])
            return fetch_one(
                hq,
                f"UPDATE transfers SET {', '.join(sets)} WHERE transfer_id = %s AND status = ANY(%s) RETURNING *",
                tuple(params),
            )
    except Exception:
        return None


def _apply_shard_dispatch(
    from_id: int,
    transfer_id: str,
    sku: str,
    qty: int,
) -> Tuple[List[Dict[str, Any]], bool]:
    """
    Atomically and idempotently deduct `qty` of `sku` on `from_id` and mark up to `qty`
    in-stock serials as 'DangChuyen', recording the operation in `branch_transfer_ops`.
    Returns `(serial_rows, already_applied)`.
    """
    with connect_branch(from_id) as fcn:
        execute(fcn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"transfer:{from_id}:{transfer_id}",))

        cancelled = fetch_one(
            fcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'CANCEL_REFUND'
            """,
            (from_id, transfer_id),
        )
        if cancelled:
            raise ServiceError(f"Phiếu điều chuyển {transfer_id} đã được hủy trước đó.", 409)

        existing = fetch_one(
            fcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'DISPATCH'
            """,
            (from_id, transfer_id),
        )
        if existing:
            prev_serials = _get_branch_transfer_op_serials(fcn, from_id, transfer_id, "DISPATCH")
            return prev_serials, True

        execute(fcn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (from_id, sku, qty, transfer_id))
        sr_rows = fetch_all(
            fcn,
            """
            SELECT serial_number, sku, purchase_id FROM serials
            WHERE branch_id = %s AND sku = %s AND status = 'TrongKho'
            ORDER BY serial_number ASC
            LIMIT %s
            FOR UPDATE SKIP LOCKED
            """,
            (from_id, sku, qty),
        )
        serial_payload = [
            {
                "serial_number": r["serial_number"],
                "sku": r["sku"],
                "purchase_id": r.get("purchase_id"),
            }
            for r in sr_rows
        ]
        if serial_payload:
            execute(
                fcn,
                "UPDATE serials SET status = 'DangChuyen' WHERE branch_id = %s AND serial_number = ANY(%s)",
                (from_id, [r["serial_number"] for r in serial_payload]),
            )

        execute(
            fcn,
            """
            INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
            VALUES (%s, %s, 'DISPATCH', %s, %s)
            """,
            (from_id, transfer_id, sku, qty),
        )
        _save_branch_transfer_op_serials(fcn, from_id, transfer_id, "DISPATCH", serial_payload, default_sku=sku)
        return serial_payload, False


def _apply_shard_receive(
    to_id: int,
    transfer_id: str,
    sku: str,
    qty: int,
    dispatched_serials: List[Dict[str, Any]],
) -> bool:
    """
    Atomically and idempotently credit `qty` of `sku` on `to_id` and activate any
    transferred serials as 'TrongKho', recording the operation in `branch_transfer_ops`.
    Returns `already_applied`.
    """
    with connect_branch(to_id) as tcn:
        execute(tcn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"transfer:{to_id}:{transfer_id}",))

        existing = fetch_one(
            tcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'RECEIVE'
            """,
            (to_id, transfer_id),
        )
        if existing:
            return True

        execute(
            tcn,
            """
            INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (branch_id, sku) DO UPDATE SET
              qty = branch_inventory.qty + EXCLUDED.qty,
              updated_at = NOW()
            """,
            (to_id, sku, qty),
        )
        for sr in dispatched_serials:
            sn = str((sr or {}).get("serial_number") or "").strip()
            if not sn:
                continue
            execute(
                tcn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                VALUES (%s, %s, %s, 'TrongKho', %s, NULL)
                ON CONFLICT (branch_id, serial_number) DO UPDATE SET status = 'TrongKho', order_id = NULL
                """,
                (to_id, sn, sr.get("sku") or sku, sr.get("purchase_id")),
            )
        execute(
            tcn,
            """
            INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
            VALUES (%s, 'branch_inventory', %s, 'SP_TRANSFER_RECEIVE', %s::jsonb)
            """,
            (to_id, sku, json.dumps({"transfer_id": transfer_id, "qty": qty})),
        )
        execute(
            tcn,
            """
            INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
            VALUES (%s, %s, 'RECEIVE', %s, %s)
            """,
            (to_id, transfer_id, sku, qty),
        )
        _save_branch_transfer_op_serials(tcn, to_id, transfer_id, "RECEIVE", dispatched_serials, default_sku=sku)
        return False


def _apply_shard_detach_serials(
    from_id: int,
    transfer_id: str,
    sku: str,
    qty: int,
    dispatched_serials: List[Dict[str, Any]],
) -> bool:
    """
    Idempotently delete transferred 'DangChuyen' serials from `from_id` once `to_id`
    has credited the transfer. Returns `already_applied`.
    """
    sns = [
        str((sr or {}).get("serial_number") or "").strip()
        for sr in (dispatched_serials or [])
        if isinstance(sr, dict) and (sr or {}).get("serial_number")
    ]
    with connect_branch(from_id) as fcn:
        execute(fcn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"transfer:{from_id}:{transfer_id}",))

        existing = fetch_one(
            fcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'DETACH_SERIALS'
            """,
            (from_id, transfer_id),
        )
        if existing:
            return True

        if sns:
            execute(
                fcn,
                "DELETE FROM serials WHERE branch_id = %s AND serial_number = ANY(%s) AND status = 'DangChuyen'",
                (from_id, sns),
            )
        execute(
            fcn,
            """
            INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
            VALUES (%s, %s, 'DETACH_SERIALS', %s, %s)
            """,
            (from_id, transfer_id, sku, qty),
        )
        _save_branch_transfer_op_serials(fcn, from_id, transfer_id, "DETACH_SERIALS", dispatched_serials or [], default_sku=sku)
        return False


def _apply_shard_cancel_refund(
    from_id: int,
    transfer_id: str,
    sku: str,
    qty: int,
    source_debited_known: bool = False,
    dispatched_serials: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[bool, bool]:
    """
    Atomically and idempotently cancel a transfer on `from_id`.
    - If 'CANCEL_REFUND' already exists: no-op (never refunds twice).
    - If 'DISPATCH' exists (or `source_debited_known` for pre-seeded rows): restores `qty`
      and restores serials to 'TrongKho', then records 'CANCEL_REFUND'.
    - If 'DISPATCH' never happened and not `source_debited_known`: records a 'CANCEL_REFUND'
      tombstone WITHOUT adding phantom stock, blocking any late dispatch retry.
    Returns `(refunded_stock, already_applied)`.
    """
    with connect_branch(from_id) as fcn:
        execute(fcn, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"transfer:{from_id}:{transfer_id}",))

        existing_cancel = fetch_one(
            fcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'CANCEL_REFUND'
            """,
            (from_id, transfer_id),
        )
        if existing_cancel:
            return False, True

        dispatch_op = fetch_one(
            fcn,
            """
            SELECT 1 AS ok FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s AND op_type = 'DISPATCH'
            """,
            (from_id, transfer_id),
        )
        should_refund = bool(dispatch_op) or bool(source_debited_known)
        restored_serials: List[str] = []

        if should_refund:
            execute(
                fcn,
                """
                INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (branch_id, sku) DO UPDATE SET
                  qty = branch_inventory.qty + EXCLUDED.qty,
                  updated_at = NOW()
                """,
                (from_id, sku, qty),
            )
            op_serials = (
                _get_branch_transfer_op_serials(fcn, from_id, transfer_id, "DISPATCH")
                if dispatch_op
                else (dispatched_serials or [])
            )
            target_sns = [
                str(sr.get("serial_number") or "").strip()
                for sr in (op_serials if isinstance(op_serials, list) else [])
                if isinstance(sr, dict) and sr.get("serial_number")
            ]
            if target_sns:
                execute(
                    fcn,
                    "UPDATE serials SET status = 'TrongKho' WHERE branch_id = %s AND serial_number = ANY(%s) AND status = 'DangChuyen'",
                    (from_id, target_sns),
                )
                restored_serials = target_sns
            elif not dispatch_op and source_debited_known:
                sr_rows = fetch_all(
                    fcn,
                    """
                    SELECT serial_number FROM serials
                    WHERE branch_id = %s AND sku = %s AND status = 'DangChuyen'
                    ORDER BY serial_number ASC
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                    """,
                    (from_id, sku, qty),
                )
                if sr_rows:
                    restored_serials = [r["serial_number"] for r in sr_rows]
                    execute(
                        fcn,
                        "UPDATE serials SET status = 'TrongKho' WHERE branch_id = %s AND serial_number = ANY(%s)",
                        (from_id, restored_serials),
                    )
            execute(
                fcn,
                """
                INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                VALUES (%s, 'branch_inventory', %s, 'SP_TRANSFER_CANCEL', %s::jsonb)
                """,
                (from_id, sku, json.dumps({"transfer_id": transfer_id, "qty": qty})),
            )

        execute(
            fcn,
            """
            INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
            VALUES (%s, %s, 'CANCEL_REFUND', %s, %s)
            """,
            (from_id, transfer_id, sku, qty),
        )
        _save_branch_transfer_op_serials(
            fcn,
            from_id,
            transfer_id,
            "CANCEL_REFUND",
            [{"serial_number": sn, "sku": sku, "purchase_id": None} for sn in restored_serials],
            default_sku=sku,
        )
        return should_refund, False


def create_stock_transfer(
    from_branch: str,
    to_branch: str,
    sku: str,
    qty: int,
    init_status: str = "Đang vận chuyển",
    actor_branch: Optional[str] = None,
    note: str = "",
    client_request_id: Optional[str] = None,
) -> Dict[str, Any]:
    from_id = _resolve_branch_id(from_branch)
    to_id = _resolve_branch_id(to_branch)
    if from_id == to_id:
        raise ServiceError("Chi nhánh xuất và nhận phải khác nhau!", 400)
    sku_clean = str(sku or "").strip()
    if not sku_clean:
        raise ServiceError("Thiếu mã hàng điều chuyển.", 400)
    qty_int = int(qty or 0)
    if qty_int <= 0:
        raise ServiceError("Số lượng điều chuyển phải lớn hơn 0.", 400)
    note_clean = str(note or "").strip()
    req_id = str(client_request_id or "").strip() or None
    if req_id and len(req_id) > 80:
        raise ServiceError("Mã yêu cầu điều chuyển không hợp lệ.", 400)

    if init_status == "Chờ duyệt":
        status_val = "Chờ duyệt"
    elif init_status == "Đã nhập kho":
        status_val = "Đã nhập kho"
    else:
        status_val = "Đang vận chuyển"

    if status_val == "Chờ duyệt" and actor_branch is not None:
        actor_id = _resolve_branch_id(actor_branch)
        if actor_id != to_id:
            raise ServiceError(
                "Chỉ chi nhánh nhận hàng mới được tạo yêu cầu điều chuyển về chi nhánh mình.",
                403,
            )

    time_lbl = _now_label() if status_val == "Chờ duyệt" else "Vừa xong"
    created_new = False
    existing_row: Optional[Dict[str, Any]] = None

    try:
        with connect_hq() as hq:
            if req_id:
                execute(hq, "SELECT pg_advisory_xact_lock(hashtext(%s))", (f"transfer_req:{req_id}",))
                existing_row = fetch_one(
                    hq,
                    "SELECT * FROM transfers WHERE client_request_id = %s",
                    (req_id,),
                )
            if existing_row:
                transfer_id = existing_row["transfer_id"]
                ex_status = existing_row["status"]
                if status_val == "Chờ duyệt" or ex_status in ("Đã nhập kho", "Đã hủy"):
                    return {"ok": True, "idempotent": True, "transfer": _format_transfer_dict(existing_row)}
                if status_val == "Đang vận chuyển" and ex_status == "Đang vận chuyển":
                    return {"ok": True, "idempotent": True, "transfer": _format_transfer_dict(existing_row)}
            else:
                prod = fetch_one(hq, "SELECT sku FROM products WHERE sku = %s AND NOT is_deleted", (sku_clean,))
                if not prod:
                    raise ServiceError(f"Không tìm thấy sản phẩm {sku_clean}.", 404)
                seq_val = fetch_one(hq, "SELECT nextval('seq_transfer_id') AS v")["v"]
                transfer_id = f"DC-CN{from_id}-{int(seq_val):06d}"
                execute(
                    hq,
                    "CALL sp_dieu_chuyen_kho(%s, %s, %s, %s, %s, %s, %s)",
                    (transfer_id, from_id, to_id, sku_clean, qty_int, time_lbl, "Chờ duyệt"),
                )
                existing_row = fetch_one(
                    hq,
                    """
                    UPDATE transfers
                    SET note = %s, client_request_id = %s, updated_at = NOW()
                    WHERE transfer_id = %s
                    RETURNING *
                    """,
                    (note_clean or None, req_id, transfer_id),
                )
                created_new = True
    except ServiceError:
        raise
    except psycopg2.OperationalError as exc:
        raise ServiceError("Không kết nối được tới trung tâm để tạo phiếu điều chuyển. Vui lòng thử lại.", 503) from exc
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    if status_val == "Chờ duyệt":
        return {"ok": True, "idempotent": False, "transfer": _format_transfer_dict(existing_row)}

    # Route immediate Admin dispatch / immediate receive through the exact same
    # write-ahead + shard-idempotent state machine so network drops midway are safe.
    cur_status = existing_row["status"] if existing_row else "Chờ duyệt"
    if cur_status in ("Chờ duyệt", "Đang xuất kho"):
        try:
            dispatch_res = dispatch_stock_transfer(
                transfer_id=transfer_id,
                actor_branch=BRANCH_ID_TO_CODE[from_id],
            )
        except ServiceError as exc:
            # If a brand-new 1-step transfer failed cleanly with insufficient stock (409, zero debit),
            # mark the newly created request cancelled so no stray pending request remains.
            if created_new and exc.status_code == 409:
                try:
                    with connect_hq() as hq_clean:
                        execute(
                            hq_clean,
                            """
                            UPDATE transfers
                            SET status = 'Đã hủy', stuck_since = NULL, last_error = NULL, updated_at = NOW()
                            WHERE transfer_id = %s AND status = 'Chờ duyệt' AND NOT source_debited
                            """,
                            (transfer_id,),
                        )
                except Exception:
                    pass
            raise
    else:
        dispatch_res = {"ok": True, "idempotent": True, "transfer": _format_transfer_dict(existing_row)}

    if status_val == "Đang vận chuyển":
        return dispatch_res

    return receive_stock_transfer(
        transfer_id=transfer_id,
        actor_branch=BRANCH_ID_TO_CODE[to_id],
    )


def dispatch_stock_transfer(
    transfer_id: str,
    actor_branch: Optional[str] = None,
    *,
    allow_finished_idempotent: bool = False,
) -> Dict[str, Any]:
    actor_id = _resolve_branch_id(actor_branch) if actor_branch is not None else None
    lock = _get_request_lock(f"transfer:{transfer_id}")

    with lock:
        # Phase 1: lock transfer row on pg-hq, validate state & permissions, write-ahead 'Đang xuất kho'
        try:
            with connect_hq() as hq:
                tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s FOR UPDATE", (transfer_id,))
                if not tr:
                    raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)

                from_id = int(tr["from_branch_id"])
                sku = tr["sku"]
                qty = int(tr["qty"])
                prev_status = tr["status"]

                if actor_id is not None and actor_id != from_id:
                    raise ServiceError(
                        "Chỉ chi nhánh xuất hàng mới được xác nhận gửi phiếu điều chuyển này.",
                        403,
                    )

                if prev_status == "Đang vận chuyển" and allow_finished_idempotent:
                    return {"ok": True, "idempotent": True, "transfer": _format_transfer_dict(tr)}

                if prev_status not in ("Chờ duyệt", "Đang xuất kho"):
                    raise ServiceError(
                        f"Phiếu điều chuyển {transfer_id} đang ở trạng thái '{prev_status}', không thể xác nhận gửi.",
                        409,
                    )

                execute(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đang xuất kho',
                        stuck_since = COALESCE(stuck_since, NOW()),
                        retry_count = CASE WHEN status = 'Đang xuất kho' THEN retry_count + 1 ELSE retry_count END,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    """,
                    (transfer_id,),
                )
        except ServiceError:
            raise
        except psycopg2.OperationalError as exc:
            raise ServiceError("Không kết nối được tới trung tâm để xác nhận gửi điều chuyển. Vui lòng thử lại.", 503) from exc

        # Phase 2: idempotently debit source branch shard (guarded by branch_transfer_ops PK)
        try:
            serial_payload, already_applied = _apply_shard_dispatch(from_id, transfer_id, sku, qty)
        except ServiceError:
            raise
        except psycopg2.OperationalError as exc:
            err_msg = "Chi nhánh gửi tạm mất kết nối khi xuất kho. Bấm thử lại khi có mạng."
            _record_transfer_stuck_error(transfer_id, err_msg)
            raise ServiceError(err_msg, 503) from exc
        except psycopg2.Error as exc:
            # Clean DB error (e.g., insufficient stock): shard transaction rolled back, so zero stock was deducted.
            if not bool(tr.get("source_debited")):
                try:
                    with connect_hq() as hq_rev:
                        execute(
                            hq_rev,
                            """
                            UPDATE transfers
                            SET status = 'Chờ duyệt', stuck_since = NULL, last_error = NULL, updated_at = NOW()
                            WHERE transfer_id = %s AND status = 'Đang xuất kho' AND NOT source_debited
                            """,
                            (transfer_id,),
                        )
                except Exception:
                    pass
            raise ServiceError(_pg_err_msg(exc), 409) from exc

        # Phase 3: advance pg-hq to 'Đang vận chuyển' with captured serials in transfer_serials
        try:
            with connect_hq() as hq:
                updated = fetch_one(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đang vận chuyển',
                        source_debited = TRUE,
                        stuck_since = NULL,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    RETURNING *
                    """,
                    (transfer_id,),
                )
                _set_transfer_serials(hq, transfer_id, serial_payload, default_sku=sku)
        except psycopg2.OperationalError as exc:
            # Source shard already recorded DISPATCH in branch_transfer_ops, and pg-hq already has
            # 'Đang xuất kho'. Next retry will detect DISPATCH and advance to 'Đang vận chuyển' without double debit.
            raise ServiceError(
                "Đã trừ kho gửi nhưng tạm mất kết nối về trung tâm. Bấm thử lại để hoàn tất trạng thái.",
                503,
            ) from exc

        return {
            "ok": True,
            "idempotent": already_applied,
            "resumed": prev_status == "Đang xuất kho",
            "transfer": _format_transfer_dict(updated, dispatched_serial_count=len(serial_payload)),
        }


def receive_stock_transfer(
    transfer_id: str,
    actor_branch: Optional[str] = None,
    *,
    allow_finished_idempotent: bool = False,
) -> Dict[str, Any]:
    actor_id = _resolve_branch_id(actor_branch) if actor_branch is not None else None
    lock = _get_request_lock(f"transfer:{transfer_id}")

    with lock:
        # Phase 1: lock transfer row on pg-hq, validate state & permissions, write-ahead 'Đang nhập kho'
        try:
            with connect_hq() as hq:
                tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s FOR UPDATE", (transfer_id,))
                if not tr:
                    raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)

                from_id = int(tr["from_branch_id"])
                to_id = int(tr["to_branch_id"])
                sku = tr["sku"]
                qty = int(tr["qty"])
                prev_status = tr["status"]
                dest_credited = bool(tr.get("dest_credited"))
                source_cleaned = bool(tr.get("source_cleaned"))
                dispatched_serials = _get_transfer_serials(hq, transfer_id)

                if actor_id is not None:
                    if prev_status == "Đang nhập kho" and dest_credited and not source_cleaned:
                        if actor_id not in (from_id, to_id):
                            raise ServiceError(
                                "Chỉ chi nhánh liên quan mới được hoàn tất phiếu điều chuyển này.",
                                403,
                            )
                    elif actor_id != to_id:
                        raise ServiceError(
                            "Chỉ chi nhánh nhận hàng mới được xác nhận đã nhận hàng.",
                            403,
                        )

                if prev_status == "Đã nhập kho" and allow_finished_idempotent:
                    return {
                        "ok": True,
                        "idempotent": True,
                        "transfer": _format_transfer_dict(tr, dispatched_serial_count=len(dispatched_serials)),
                    }

                if prev_status not in ("Đang vận chuyển", "Đang nhập kho"):
                    raise ServiceError(
                        f"Phiếu điều chuyển {transfer_id} đang ở trạng thái '{prev_status}', không thể xác nhận nhận hàng.",
                        409,
                    )

                execute(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đang nhập kho',
                        stuck_since = COALESCE(stuck_since, NOW()),
                        retry_count = CASE WHEN status = 'Đang nhập kho' THEN retry_count + 1 ELSE retry_count END,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    """,
                    (transfer_id,),
                )
        except ServiceError:
            raise
        except psycopg2.OperationalError as exc:
            raise ServiceError("Không kết nối được tới trung tâm để xác nhận nhận hàng. Vui lòng thử lại.", 503) from exc

        # Optional legacy serial discovery for pre-seeded transfers that started in 'Đang vận chuyển'
        # without transfer_serials recorded on pg-hq (best-effort: never blocks receive if source is offline).
        if not dispatched_serials and not dest_credited:
            try:
                with connect_branch(from_id) as fcn:
                    op_row = fetch_one(
                        fcn,
                        """
                        SELECT 1 AS ok FROM branch_transfer_ops
                        WHERE branch_id = %s AND transfer_id = %s AND op_type = 'DISPATCH'
                        """,
                        (from_id, transfer_id),
                    )
                    if op_row:
                        dispatched_serials = _get_branch_transfer_op_serials(fcn, from_id, transfer_id, "DISPATCH")
                    else:
                        sr_rows = fetch_all(
                            fcn,
                            """
                            SELECT serial_number, sku, purchase_id FROM serials
                            WHERE branch_id = %s AND sku = %s AND status = 'DangChuyen'
                            ORDER BY serial_number ASC
                            LIMIT %s
                            """,
                            (from_id, sku, qty),
                        )
                        dispatched_serials = [
                            {
                                "serial_number": r["serial_number"],
                                "sku": r["sku"],
                                "purchase_id": r.get("purchase_id"),
                            }
                            for r in sr_rows
                        ]
                if dispatched_serials:
                    with connect_hq() as hq_sn:
                        _set_transfer_serials(hq_sn, transfer_id, dispatched_serials, default_sku=sku)
                        execute(hq_sn, "UPDATE transfers SET updated_at = NOW() WHERE transfer_id = %s", (transfer_id,))
            except Exception:
                pass

        # Phase 2: idempotently credit destination branch shard (guarded by branch_transfer_ops PK)
        already_credited = dest_credited
        if not dest_credited:
            try:
                already_credited = _apply_shard_receive(to_id, transfer_id, sku, qty, dispatched_serials)
            except psycopg2.OperationalError as exc:
                err_msg = "Chi nhánh nhận tạm mất kết nối khi nhập kho. Bấm thử lại khi có mạng."
                _record_transfer_stuck_error(transfer_id, err_msg)
                raise ServiceError(err_msg, 503) from exc
            except psycopg2.Error as exc:
                err_msg = f"Không thể nhập kho đích: {_pg_err_msg(exc)}"
                _record_transfer_stuck_error(transfer_id, err_msg)
                raise ServiceError(err_msg, 500) from exc

            # Persist dest_credited immediately so even if source cleanup fails next,
            # destination stock is known to be credited and will never be duplicated.
            try:
                with connect_hq() as hq_mid:
                    execute(
                        hq_mid,
                        """
                        UPDATE transfers
                        SET dest_credited = TRUE,
                            updated_at = NOW()
                        WHERE transfer_id = %s
                        """,
                        (transfer_id,),
                    )
                    if dispatched_serials:
                        _set_transfer_serials(hq_mid, transfer_id, dispatched_serials, default_sku=sku)
                        for sr in dispatched_serials:
                            sn = str((sr or {}).get("serial_number") or "").strip()
                            if sn:
                                execute(
                                    hq_mid,
                                    """
                                    INSERT INTO serial_registry (serial_number, branch_id, sku, updated_at)
                                    VALUES (%s, %s, %s, NOW())
                                    ON CONFLICT (serial_number) DO UPDATE
                                    SET branch_id = EXCLUDED.branch_id, sku = EXCLUDED.sku, updated_at = NOW()
                                    """,
                                    (sn, to_id, (sr or {}).get("sku") or sku),
                                )
            except psycopg2.OperationalError as exc:
                raise ServiceError(
                    "Kho nhận đã cộng hàng nhưng tạm mất kết nối về trung tâm. Bấm thử lại để hoàn tất phiếu.",
                    503,
                ) from exc
            dest_credited = True

        # Phase 3: detach transferred 'DangChuyen' serials from source branch shard
        if not source_cleaned:
            if dispatched_serials:
                try:
                    _apply_shard_detach_serials(from_id, transfer_id, sku, qty, dispatched_serials)
                except psycopg2.OperationalError:
                    partial_msg = "Kho nhận đã cộng hàng, đang chờ chi nhánh gửi kết nối lại để hoàn tất phiếu."
                    partial_row = _record_transfer_stuck_error(
                        transfer_id,
                        partial_msg,
                        dest_credited=True,
                        source_cleaned=False,
                    )
                    if partial_row:
                        return {
                            "ok": True,
                            "partial": True,
                            "stuck": True,
                            "idempotent": already_credited,
                            "transfer": _format_transfer_dict(partial_row, dispatched_serial_count=len(dispatched_serials)),
                        }
                    raise ServiceError(partial_msg, 503)
            else:
                try:
                    _apply_shard_detach_serials(from_id, transfer_id, sku, qty, [])
                except Exception:
                    pass

        # Phase 4: finalize transfer on pg-hq
        try:
            with connect_hq() as hq:
                updated = fetch_one(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đã nhập kho',
                        dest_credited = TRUE,
                        source_cleaned = TRUE,
                        stuck_since = NULL,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    RETURNING *
                    """,
                    (transfer_id,),
                )
        except psycopg2.OperationalError as exc:
            raise ServiceError(
                "Kho nhận đã cộng hàng nhưng tạm mất kết nối về trung tâm. Bấm thử lại để hoàn tất phiếu.",
                503,
            ) from exc

        return {
            "ok": True,
            "idempotent": already_credited,
            "resumed": prev_status == "Đang nhập kho",
            "transfer": _format_transfer_dict(updated, dispatched_serial_count=len(dispatched_serials)),
        }


def cancel_stock_transfer(
    transfer_id: str,
    actor_branch: Optional[str] = None,
    *,
    allow_finished_idempotent: bool = False,
) -> Dict[str, Any]:
    actor_id = _resolve_branch_id(actor_branch) if actor_branch is not None else None
    lock = _get_request_lock(f"transfer:{transfer_id}")

    with lock:
        # Phase 1: lock transfer row on pg-hq, validate state & permissions
        try:
            with connect_hq() as hq:
                tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s FOR UPDATE", (transfer_id,))
                if not tr:
                    raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)

                from_id = int(tr["from_branch_id"])
                to_id = int(tr["to_branch_id"])
                sku = tr["sku"]
                qty = int(tr["qty"])
                prev_status = tr["status"]
                source_debited_known = bool(tr.get("source_debited"))
                dispatched_serials = _get_transfer_serials(hq, transfer_id)

                if prev_status == "Đã hủy" and allow_finished_idempotent:
                    return {
                        "ok": True,
                        "idempotent": True,
                        "transfer": _format_transfer_dict(tr, dispatched_serial_count=len(dispatched_serials)),
                    }

                if prev_status == "Chờ duyệt":
                    if actor_id is not None and actor_id not in (from_id, to_id):
                        raise ServiceError("Chỉ chi nhánh gửi hoặc chi nhánh nhận mới được hủy yêu cầu này.", 403)
                    updated = fetch_one(
                        hq,
                        """
                        UPDATE transfers
                        SET status = 'Đã hủy', stuck_since = NULL, last_error = NULL, updated_at = NOW()
                        WHERE transfer_id = %s
                        RETURNING *
                        """,
                        (transfer_id,),
                    )
                    return {"ok": True, "idempotent": False, "transfer": _format_transfer_dict(updated)}

                if prev_status in ("Đang nhập kho", "Đã nhập kho"):
                    raise ServiceError(
                        f"Phiếu điều chuyển {transfer_id} đang hoặc đã nhập kho, không thể hủy.",
                        409,
                    )

                if prev_status == "Đang vận chuyển":
                    if actor_id is not None:
                        raise ServiceError("Phiếu đang vận chuyển không thể hủy từ quầy chi nhánh.", 409)
                elif prev_status in ("Đang xuất kho", "Đang hủy"):
                    if actor_id is not None and actor_id != from_id:
                        raise ServiceError("Chỉ chi nhánh gửi hàng mới được hủy phiếu đang tạm dừng này.", 403)
                else:
                    raise ServiceError(
                        f"Phiếu điều chuyển {transfer_id} đang ở trạng thái '{prev_status}', không thể hủy.",
                        409,
                    )

                execute(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đang hủy',
                        stuck_since = COALESCE(stuck_since, NOW()),
                        retry_count = CASE WHEN status = 'Đang hủy' THEN retry_count + 1 ELSE retry_count END,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    """,
                    (transfer_id,),
                )
        except ServiceError:
            raise
        except psycopg2.OperationalError as exc:
            raise ServiceError("Không kết nối được tới trung tâm để hủy phiếu điều chuyển. Vui lòng thử lại.", 503) from exc

        # Phase 2: idempotently verify & refund source branch shard (only if DISPATCH actually ran)
        try:
            _refunded, already_cancelled = _apply_shard_cancel_refund(
                from_id=from_id,
                transfer_id=transfer_id,
                sku=sku,
                qty=qty,
                source_debited_known=source_debited_known,
                dispatched_serials=dispatched_serials,
            )
        except psycopg2.OperationalError as exc:
            err_msg = "Chi nhánh gửi tạm mất kết nối khi hủy phiếu. Bấm thử lại khi có mạng."
            _record_transfer_stuck_error(transfer_id, err_msg)
            raise ServiceError(err_msg, 503) from exc
        except psycopg2.Error as exc:
            err_msg = f"Không thể hoàn kho khi hủy phiếu: {_pg_err_msg(exc)}"
            _record_transfer_stuck_error(transfer_id, err_msg)
            raise ServiceError(err_msg, 500) from exc

        # Phase 3: finalize cancel on pg-hq
        try:
            with connect_hq() as hq:
                updated = fetch_one(
                    hq,
                    """
                    UPDATE transfers
                    SET status = 'Đã hủy',
                        stuck_since = NULL,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE transfer_id = %s
                    RETURNING *
                    """,
                    (transfer_id,),
                )
        except psycopg2.OperationalError as exc:
            raise ServiceError(
                "Đã kiểm tra hoàn kho tại chi nhánh gửi nhưng tạm mất kết nối về trung tâm. Bấm thử lại để hoàn tất hủy.",
                503,
            ) from exc

        return {
            "ok": True,
            "idempotent": already_cancelled,
            "resumed": prev_status == "Đang hủy",
            "transfer": _format_transfer_dict(updated, dispatched_serial_count=len(dispatched_serials)),
        }


def retry_stock_transfer(transfer_id: str, actor_branch: Optional[str] = None) -> Dict[str, Any]:
    """Safely retry/resume a stuck stock transfer from whichever stage was interrupted."""
    actor_id = _resolve_branch_id(actor_branch) if actor_branch is not None else None
    try:
        with connect_hq() as hq:
            tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s", (transfer_id,))
    except psycopg2.OperationalError as exc:
        raise ServiceError("Không kết nối được tới trung tâm để thử lại phiếu điều chuyển.", 503) from exc

    if not tr:
        raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)

    status = tr["status"]
    if status == "Đang xuất kho":
        return dispatch_stock_transfer(transfer_id, actor_branch=actor_branch, allow_finished_idempotent=True)
    if status == "Đang nhập kho":
        return receive_stock_transfer(transfer_id, actor_branch=actor_branch, allow_finished_idempotent=True)
    if status == "Đang hủy":
        return cancel_stock_transfer(transfer_id, actor_branch=actor_branch, allow_finished_idempotent=True)
    if status in ("Đang vận chuyển", "Đã nhập kho", "Đã hủy"):
        if actor_id is not None and actor_id not in (int(tr["from_branch_id"]), int(tr["to_branch_id"])):
            raise ServiceError("Bạn không có quyền thao tác trên phiếu điều chuyển này.", 403)
        return {"ok": True, "idempotent": True, "transfer": _format_transfer_dict(tr)}
    raise ServiceError("Phiếu đang chờ chi nhánh gửi duyệt, chưa bị gián đoạn.", 409)


def get_stuck_transfers(branch_code: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return all currently stuck transfers (optionally filtered to one branch)."""
    clean_branch = str(branch_code or "").strip().upper()
    filter_bid = CODE_TO_BRANCH_ID.get(clean_branch) if (clean_branch and clean_branch != "ALL") else None
    try:
        with connect_hq() as hq:
            if filter_bid is not None:
                rows = fetch_all(
                    hq,
                    """
                    SELECT * FROM transfers
                    WHERE status = ANY(%s) AND (from_branch_id = %s OR to_branch_id = %s)
                    ORDER BY COALESCE(stuck_since, updated_at) ASC, transfer_id ASC
                    """,
                    (list(STUCK_TRANSFER_STATUSES), filter_bid, filter_bid),
                )
            else:
                rows = fetch_all(
                    hq,
                    """
                    SELECT * FROM transfers
                    WHERE status = ANY(%s)
                    ORDER BY COALESCE(stuck_since, updated_at) ASC, transfer_id ASC
                    """,
                    (list(STUCK_TRANSFER_STATUSES),),
                )
        return [_format_transfer_dict(r) for r in rows]
    except Exception:
        return []


def reconcile_stuck_transfers(limit: int = 20, min_age_seconds: float = 0.0) -> Dict[str, Any]:
    """
    Attempt to automatically finish stuck transfers ('Đang xuất kho', 'Đang nhập kho', 'Đang hủy')
    once the disconnected branch reconnects. Safe to run repeatedly.
    Pass `min_age_seconds > 0` from background workers so in-flight transfers are not raced.
    """
    recovered = 0
    still_stuck = 0
    age_sec = max(0.0, float(min_age_seconds or 0.0))
    try:
        with connect_hq() as hq:
            if age_sec > 0:
                rows = fetch_all(
                    hq,
                    """
                    SELECT transfer_id, status FROM transfers
                    WHERE status = ANY(%s)
                      AND COALESCE(stuck_since, updated_at) <= NOW() - (%s * INTERVAL '1 second')
                    ORDER BY COALESCE(stuck_since, updated_at) ASC
                    LIMIT %s
                    """,
                    (list(STUCK_TRANSFER_STATUSES), age_sec, int(limit)),
                )
            else:
                rows = fetch_all(
                    hq,
                    """
                    SELECT transfer_id, status FROM transfers
                    WHERE status = ANY(%s)
                    ORDER BY COALESCE(stuck_since, updated_at) ASC
                    LIMIT %s
                    """,
                    (list(STUCK_TRANSFER_STATUSES), int(limit)),
                )
    except Exception:
        return {"ok": False, "recovered": 0, "stillStuck": 0}

    for row in rows:
        tid = row["transfer_id"]
        try:
            res = retry_stock_transfer(tid, actor_branch=None)
            tr_out = (res or {}).get("transfer") or {}
            if tr_out.get("isStuck"):
                still_stuck += 1
            else:
                recovered += 1
        except ServiceError:
            still_stuck += 1
        except Exception:
            still_stuck += 1
    return {"ok": True, "recovered": recovered, "stillStuck": still_stuck}


def build_pc_template(
    name: str,
    segment: str,
    pc_cat: str,
    price: int,
    old_price: Optional[int],
    image: str,
    gallery: List[str],
    chip_specs: List[str],
    branch: str,
    build_qty: int,
    bom: List[Dict[str, Any]],
    sku: Optional[str] = None,
) -> Dict[str, Any]:
    branch_id = _resolve_branch_id(branch)
    is_editing = bool(sku and str(sku).strip())
    qty_int = max(0 if is_editing else 1, int(build_qty or 0))
    clean_bom = [
        {"sku": str(it.get("sku") or "").strip(), "qty": max(1, int(it.get("qty") or 1))}
        for it in (bom or [])
        if it and str(it.get("sku") or "").strip()
    ]

    if is_editing:
        pc_sku = str(sku).strip()
    else:
        with connect_hq() as hq:
            seq_val = fetch_one(hq, "SELECT nextval('seq_pc_sku_id') AS v")["v"]
            pc_sku = f"TTY-PC-{int(seq_val):04d}"

    bom_deducted = False
    if qty_int > 0:
        if not clean_bom:
            raise ServiceError("Vui lòng chọn ít nhất 1 linh kiện BOM để lắp PC.", 400)
        try:
            with connect_branch(branch_id) as cn:
                execute(
                    cn,
                    "CALL sp_build_pc_bom(%s, %s, %s, %s::jsonb)",
                    (branch_id, pc_sku, qty_int, json.dumps(clean_bom)),
                )
            bom_deducted = True
        except psycopg2.Error as exc:
            raise ServiceError(_pg_err_msg(exc), 409) from exc

        if not is_editing:
            for ob in BRANCH_NODES:
                if ob.branch_id != branch_id:
                    try:
                        with connect_branch(ob.branch_id) as ocn:
                            execute(
                                ocn,
                                "INSERT INTO branch_inventory (branch_id, sku, qty) VALUES (%s, %s, 0) ON CONFLICT (branch_id, sku) DO NOTHING",
                                (ob.branch_id, pc_sku),
                            )
                    except Exception:
                        pass

    norm_gallery = [str(u) for u in (gallery or []) if u] or [image or "assets/products/PC-WHITE.jpg"]
    main_img = image or norm_gallery[0]
    norm_old_price = int(old_price) if (old_price and int(old_price) > int(price)) else None

    try:
        with connect_hq() as hq:
            existing = fetch_one(hq, "SELECT specifications FROM products WHERE sku = %s", (pc_sku,))
            old_specs = _safe_json((existing or {}).get("specifications"), {})
            new_specs = {
                **old_specs,
                "segment": segment or "PC Gaming",
                "section": "pc",
                "pcCat": pc_cat or "i5",
                "chipSpecs": chip_specs or [],
                "bom": clean_bom or old_specs.get("bom") or [],
                "assemblyBranch": BRANCH_ID_TO_CODE[branch_id],
                "isCustom": True if not is_editing else bool(old_specs.get("isCustom", pc_sku not in BASE_SKU_SET)),
            }
            new_media = {"image": main_img, "gallery": norm_gallery}
            execute(
                hq,
                """
                INSERT INTO products (sku, name, category, brand, price, old_price, warranty, min_stock, image, media, specifications, is_deleted, updated_at)
                VALUES (%s, %s, 'PC Gaming', 'TechToYou', %s, %s, 36, 3, %s, %s::jsonb, %s::jsonb, FALSE, NOW())
                ON CONFLICT (sku) DO UPDATE SET
                  name = EXCLUDED.name, price = EXCLUDED.price, old_price = EXCLUDED.old_price,
                  image = EXCLUDED.image, media = EXCLUDED.media, specifications = EXCLUDED.specifications,
                  is_deleted = FALSE, updated_at = NOW()
                """,
                (pc_sku, name, int(price), norm_old_price, main_img, json.dumps(new_media), json.dumps(new_specs)),
            )
    except Exception as exc:
        if bom_deducted:
            # Compensate BOM deduction on branch shard
            try:
                with connect_branch(branch_id) as cn:
                    execute(
                        cn,
                        "UPDATE branch_inventory SET qty = GREATEST(0, qty - %s), updated_at = NOW() WHERE branch_id = %s AND sku = %s",
                        (qty_int, branch_id, pc_sku),
                    )
                    for item in sorted(clean_bom, key=lambda x: x["sku"]):
                        execute(
                            cn,
                            """
                            INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                            VALUES (%s, %s, %s, NOW())
                            ON CONFLICT (branch_id, sku) DO UPDATE SET qty = branch_inventory.qty + EXCLUDED.qty, updated_at = NOW()
                            """,
                            (branch_id, item["sku"], item["qty"] * qty_int),
                        )
            except Exception:
                pass
        raise ServiceError(f"Không thể lưu cấu hình PC lên pg-hq: {_pg_err_msg(exc)}", 500) from exc

    return {
        "ok": True,
        "product": {
            "sku": pc_sku,
            "name": name,
            "category": "PC Gaming",
            "segment": segment or "PC Gaming",
            "section": "pc",
            "pcCat": pc_cat or "i5",
            "brand": "TechToYou",
            "price": int(price),
            "oldPrice": norm_old_price,
            "warranty": 36,
            "minStock": 3,
            "image": main_img,
            "gallery": norm_gallery,
            "chipSpecs": chip_specs or [],
            "bom": clean_bom,
            "assemblyBranch": BRANCH_ID_TO_CODE[branch_id],
        },
        "builtQty": qty_int,
    }


def unpublish_pc_template(sku: str) -> Dict[str, Any]:
    pc_sku = str(sku or "").strip()
    if not pc_sku:
        raise ServiceError("Thiếu mã SKU cấu hình PC.", 400)

    # Check FK references across shards and HQ
    refs: List[str] = []
    with connect_hq() as hq:
        prod = fetch_one(hq, "SELECT sku, specifications FROM products WHERE sku = %s", (pc_sku,))
        if not prod:
            raise ServiceError(f"Không tìm thấy cấu hình {pc_sku}.", 404)
        specs = _safe_json(prod.get("specifications"), {})
        bom = specs.get("bom") if isinstance(specs.get("bom"), list) else []
        if fetch_one(hq, "SELECT 1 AS ok FROM transfers WHERE sku = %s LIMIT 1", (pc_sku,)):
            refs.append("Điều chuyển kho")

    for bn in BRANCH_NODES:
        with connect_branch(bn.branch_id) as cn:
            if "Đơn hàng" not in refs and fetch_one(cn, "SELECT 1 AS ok FROM order_items WHERE branch_id = %s AND sku = %s LIMIT 1", (bn.branch_id, pc_sku)):
                refs.append("Đơn hàng")
            if "Phiếu nhập NCC" not in refs and fetch_one(cn, "SELECT 1 AS ok FROM purchase_order_items WHERE branch_id = %s AND sku = %s LIMIT 1", (bn.branch_id, pc_sku)):
                refs.append("Phiếu nhập NCC")
            if "Serial / Bảo hành" not in refs and fetch_one(cn, "SELECT 1 AS ok FROM serials WHERE branch_id = %s AND sku = %s AND status <> 'TrongKho' LIMIT 1", (bn.branch_id, pc_sku)):
                refs.append("Serial / Bảo hành")

    if refs:
        raise ServiceError(f"Không thể gỡ {pc_sku} vì đang nằm trong {', '.join(refs)}!", 409)

    # Restore unsold BOM components on every branch shard
    clean_bom: Dict[str, int] = {}
    for it in bom:
        if isinstance(it, dict) and it.get("sku"):
            csku = str(it["sku"]).strip()
            clean_bom[csku] = clean_bom.get(csku, 0) + max(1, int(it.get("qty") or 1))

    for bn in BRANCH_NODES:
        with connect_branch(bn.branch_id) as cn:
            row = fetch_one(
                cn,
                "SELECT qty FROM branch_inventory WHERE branch_id = %s AND sku = %s FOR UPDATE",
                (bn.branch_id, pc_sku),
            )
            rem = int(row["qty"]) if row else 0
            if rem > 0 and clean_bom:
                for csku in sorted(clean_bom.keys()):
                    restore_qty = rem * clean_bom[csku]
                    execute(
                        cn,
                        """
                        INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                        VALUES (%s, %s, %s, NOW())
                        ON CONFLICT (branch_id, sku) DO UPDATE SET
                          qty = branch_inventory.qty + EXCLUDED.qty,
                          updated_at = NOW()
                        """,
                        (bn.branch_id, csku, restore_qty),
                    )
            execute(cn, "DELETE FROM branch_inventory WHERE branch_id = %s AND sku = %s", (bn.branch_id, pc_sku))

    with connect_hq() as hq:
        execute(hq, "UPDATE products SET is_deleted = TRUE, updated_at = NOW() WHERE sku = %s", (pc_sku,))

    return {"ok": True, "sku": pc_sku}


def add_manual_serial(serial_number: str, sku: str, branch: str) -> Dict[str, Any]:
    sn = str(serial_number or "").strip().upper()
    sku_clean = str(sku or "").strip()
    branch_id = _resolve_branch_id(branch)
    if not sn or not sku_clean:
        raise ServiceError("Vui lòng nhập đầy đủ mã Serial và mã SKU.", 400)

    # Serial sinh tự động khi bán hoặc nhập kho chỉ vào sổ đăng ký ở lần khởi động sau, nên hỏi các chi nhánh trước.
    offline_shards = 0
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                if fetch_one(cn, "SELECT 1 AS ok FROM serials WHERE UPPER(serial_number) = %s", (sn,)):
                    raise ServiceError(f"Mã Serial {sn} đã tồn tại trên toàn hệ thống!", 409)
        except psycopg2.OperationalError:
            offline_shards += 1

    # Khóa chính của serial_registry ở trụ sở chặn trùng khi hai chi nhánh nhập cùng lúc.
    hq_registered = False
    try:
        with connect_hq() as hq:
            claimed = fetch_one(
                hq,
                """
                INSERT INTO serial_registry (serial_number, branch_id, sku, updated_at)
                VALUES (%s, %s, %s, NOW()) ON CONFLICT DO NOTHING RETURNING serial_number
                """,
                (sn, branch_id, sku_clean),
            )
            if claimed is None:
                # Còn dòng đăng ký nhưng không chi nhánh nào giữ serial: serial đã bị xóa lúc trụ sở mất liên lạc.
                # Dòng vừa được giữ chỗ trong vài giây trước thì coi là đang nhập ở nơi khác.
                claimed = None if offline_shards else fetch_one(
                    hq,
                    """
                    UPDATE serial_registry SET branch_id = %s, sku = %s, updated_at = NOW()
                    WHERE UPPER(serial_number) = %s AND updated_at < NOW() - INTERVAL '1 minute'
                    RETURNING serial_number
                    """,
                    (branch_id, sku_clean, sn),
                )
            if claimed is None:
                raise ServiceError(f"Mã Serial {sn} đã tồn tại trên toàn hệ thống!", 409)
            hq_registered = True
    except psycopg2.OperationalError:
        pass  # Trụ sở mất liên lạc: chi nhánh vẫn nhập được, sổ đăng ký được bổ sung khi khởi động lại

    try:
        with connect_branch(branch_id) as cn:
            execute(
                cn,
                """
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                VALUES (%s, %s, %s, 'TrongKho', NULL, NULL)
                """,
                (branch_id, sn, sku_clean),
            )
    except Exception:
        if hq_registered:
            try:
                with connect_hq() as hq_clean:
                    execute(hq_clean, "DELETE FROM serial_registry WHERE serial_number = %s", (sn,))
            except Exception:
                pass
        raise
    return {
        "ok": True,
        "serial": {
            "serial": sn,
            "sku": sku_clean,
            "branch": BRANCH_ID_TO_CODE[branch_id],
            "status": "TrongKho",
            "purchaseId": None,
            "orderId": None,
            "soldDate": None,
            "warrantyEnd": None,
        },
    }


def delete_manual_serial(
    serial_number: str,
    branch: Optional[str] = None,
    restrict_to_branch: bool = False,
) -> Dict[str, Any]:
    sn = str(serial_number or "").strip().upper()
    candidates: List[int] = []
    if branch and str(branch).strip().upper() in CODE_TO_BRANCH_ID:
        candidates.append(CODE_TO_BRANCH_ID[str(branch).strip().upper()])
    for bn in BRANCH_NODES:
        if bn.branch_id not in candidates:
            candidates.append(bn.branch_id)

    expected_bid = _resolve_branch_id(branch or "") if restrict_to_branch else None
    for bid in candidates:
        with connect_branch(bid) as cn:
            row = fetch_one(cn, "SELECT serial_number, status FROM serials WHERE branch_id = %s AND UPPER(serial_number) = %s FOR UPDATE", (bid, sn))
            if row:
                if expected_bid is not None and bid != expected_bid:
                    raise ServiceError("Serial này không thuộc chi nhánh bạn đang phụ trách.", 403)
                if row["status"] != "TrongKho":
                    raise ServiceError(f"Chỉ có thể xóa Serial đang ở trạng thái TrongKho (hiện tại: {row['status']}).", 409)
                execute(cn, "DELETE FROM serials WHERE branch_id = %s AND serial_number = %s", (bid, row["serial_number"]))
                try:
                    with connect_hq() as hq:
                        execute(hq, "DELETE FROM serial_registry WHERE UPPER(serial_number) = %s", (sn,))
                except Exception:
                    pass
                return {"ok": True, "serial": row["serial_number"]}

    raise ServiceError(f"Không tìm thấy Serial {sn}.", 404)


# =============================================================================
# Branch Warranty Lookup & Branch-to-HQ Exactly-Once Forwarding (Case b)
# =============================================================================

_branch_hq_sync_lock = threading.Lock()
_branch_hq_worker_started = False


def _upsert_hq_warranty_row(
    hq_conn,
    warranty_id: str,
    branch_id: int,
    branch_code: str,
    serial_number: str,
    customer_id: Optional[str],
    issue: str,
    received_date: str,
    status: str,
    serial_meta: Optional[Dict[str, Any]] = None,
) -> None:
    smeta = serial_meta or {}
    execute(
        hq_conn,
        """
        INSERT INTO hq_warranties (
            warranty_id, branch_id, branch_code, serial_number, sku, order_id,
            sold_date, warranty_end, customer_id, issue, received_date, status, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (warranty_id) DO UPDATE SET
            branch_id = EXCLUDED.branch_id,
            branch_code = EXCLUDED.branch_code,
            serial_number = COALESCE(NULLIF(EXCLUDED.serial_number, ''), hq_warranties.serial_number),
            sku = COALESCE(EXCLUDED.sku, hq_warranties.sku),
            order_id = COALESCE(EXCLUDED.order_id, hq_warranties.order_id),
            sold_date = COALESCE(EXCLUDED.sold_date, hq_warranties.sold_date),
            warranty_end = COALESCE(EXCLUDED.warranty_end, hq_warranties.warranty_end),
            customer_id = COALESCE(EXCLUDED.customer_id, hq_warranties.customer_id),
            issue = EXCLUDED.issue,
            received_date = COALESCE(NULLIF(EXCLUDED.received_date, ''), hq_warranties.received_date),
            status = EXCLUDED.status,
            updated_at = NOW()
        """,
        (
            warranty_id,
            branch_id,
            branch_code,
            serial_number,
            smeta.get("sku"),
            smeta.get("order_id") or smeta.get("orderId"),
            smeta.get("sold_date") or smeta.get("soldDate"),
            smeta.get("warranty_end") or smeta.get("warrantyEnd"),
            customer_id,
            issue,
            received_date,
            status,
        ),
    )


def _format_warranty_history_row(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "entrySeq": int(r["entry_seq"]),
        "serviceId": r.get("service_id"),
        "receivedBranchId": int(r["received_branch_id"]) if r.get("received_branch_id") is not None else None,
        "status": r.get("status") or "",
        "action": r.get("action") or "",
        "actor": r.get("actor") or "",
        "note": r.get("note") or "",
        "diagnosis": r.get("diagnosis") or "",
        "costCharged": int(float(r.get("cost_charged") or 0)),
        "loggedAt": r.get("logged_at") or "",
        "returnDate": r.get("return_date"),
        "createdAt": str(r["created_at"])[:19] if r.get("created_at") is not None else None,
    }


def _append_warranty_history_row(
    cn,
    branch_id: int,
    warranty_id: str,
    status: str,
    action: str = "SERVICE_UPDATE",
    actor: str = "",
    note: str = "",
    diagnosis: str = "",
    cost_charged: float = 0,
    logged_at: str = "",
    service_id: Optional[str] = None,
    received_branch_id: Optional[int] = None,
    return_date: Optional[str] = None,
) -> Dict[str, Any]:
    # Lock parent warranty row on this shard so entry_seq allocation is race-free
    fetch_one(
        cn,
        "SELECT 1 AS ok FROM warranties WHERE branch_id = %s AND warranty_id = %s FOR UPDATE",
        (branch_id, warranty_id),
    )
    seq_row = fetch_one(
        cn,
        "SELECT COALESCE(MAX(entry_seq), 0) + 1 AS next_seq FROM warranty_history WHERE branch_id = %s AND warranty_id = %s",
        (branch_id, warranty_id),
    )
    next_seq = int((seq_row or {}).get("next_seq") or 1)
    clean_sid = str(service_id or "").strip() or None
    clean_ret = str(return_date or "").strip() or None
    clean_cost = max(0, int(round(float(cost_charged or 0))))
    rec_bid = int(received_branch_id) if received_branch_id is not None else int(branch_id)
    row = fetch_one(
        cn,
        """
        INSERT INTO warranty_history (
            branch_id, warranty_id, entry_seq, service_id, received_branch_id,
            status, action, actor, note, diagnosis, cost_charged, logged_at, return_date
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                  status, action, actor, note, diagnosis, cost_charged, logged_at, return_date, created_at
        """,
        (
            branch_id,
            warranty_id,
            next_seq,
            clean_sid,
            rec_bid,
            str(status or "Đang kiểm tra").strip() or "Đang kiểm tra",
            str(action or "").strip(),
            str(actor or "").strip(),
            str(note or "").strip(),
            str(diagnosis or "").strip(),
            clean_cost,
            str(logged_at or "").strip(),
            clean_ret,
        ),
    )
    return dict(row) if row else {}


def _upsert_hq_warranty_history_row(hq_conn, row: Dict[str, Any], branch_id: int) -> None:
    if not row or not row.get("warranty_id") or not row.get("entry_seq"):
        return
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
            row["warranty_id"],
            int(row["entry_seq"]),
            int(branch_id),
            row.get("service_id"),
            row.get("received_branch_id"),
            row.get("status") or "Đang kiểm tra",
            row.get("action") or "",
            row.get("actor") or "",
            row.get("note") or "",
            row.get("diagnosis") or "",
            int(float(row.get("cost_charged") or 0)),
            row.get("logged_at") or "",
            row.get("return_date"),
            row.get("created_at"),
        ),
    )


def create_warranty_ticket(
    branch: str,
    serial: str,
    issue: str,
    customer_id: Optional[str] = None,
    warranty_id: Optional[str] = None,
    received_date: Optional[str] = None,
    status: str = "Đang kiểm tra",
    actor: str = "",
) -> Dict[str, Any]:
    """
    Create or update a warranty ticket on the branch shard (recording normalized
    `warranty_history` rows) AND copy it to headquarters (`hq_warranties` &
    `hq_warranty_history`) so another branch can still look it up read-only via
    GET /api/warranty-lookup even while the originating branch is offline.
    """
    bid = _resolve_branch_id(branch)
    bcode = BRANCH_ID_TO_CODE[bid]
    sn_clean = str(serial or "").strip()
    issue_clean = str(issue or "").strip()
    if not sn_clean:
        raise ServiceError("Vui lòng nhập số Serial thiết bị cần bảo hành.", 400)
    if not issue_clean:
        raise ServiceError("Vui lòng mô tả tình trạng lỗi của thiết bị.", 400)
    rec_date = str(received_date or "").strip() or _today_label()
    st_val = str(status or "Đang kiểm tra").strip() or "Đang kiểm tra"
    wid = str(warranty_id or "").strip()
    actor_clean = str(actor or "").strip()

    serial_meta: Optional[Dict[str, Any]] = None
    resolved_cid = str(customer_id or "").strip() or None

    # Look up serial metadata on this branch shard (or other shards if bought elsewhere),
    # deriving sold_date and warranty_end from the linked order + product warranty
    try:
        with connect_branch(bid) as cn:
            sr_map = _fetch_serial_meta_with_dates(cn, bid, [sn_clean.upper()])
            sr = sr_map.get(sn_clean.upper())
            if sr:
                sn_clean = sr["serial_number"]
                serial_meta = dict(sr)
                if not resolved_cid and sr.get("order_customer_id"):
                    resolved_cid = sr["order_customer_id"]
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {bcode} đang ngoại tuyến, không thể tạo phiếu bảo hành.", 503) from exc

    if serial_meta is None:
        for bn in BRANCH_NODES:
            if bn.branch_id == bid:
                continue
            try:
                with connect_branch(bn.branch_id) as ocn:
                    sr_map = _fetch_serial_meta_with_dates(ocn, bn.branch_id, [sn_clean.upper()])
                    sr = sr_map.get(sn_clean.upper())
                    if sr:
                        sn_clean = sr["serial_number"]
                        serial_meta = dict(sr)
                        if not resolved_cid and sr.get("order_customer_id"):
                            resolved_cid = sr["order_customer_id"]
                        break
            except Exception:
                continue

    if not wid:
        try:
            with connect_hq() as hq_seq:
                seq_v = fetch_one(hq_seq, "SELECT nextval('seq_warranty_id') AS v")["v"]
                wid = f"RMA-CN{bid}-{int(seq_v):05d}"
        except Exception:
            with connect_branch(bid) as cn_seq:
                seq_v = fetch_one(cn_seq, "SELECT nextval('seq_order_id') AS v")["v"]
                wid = f"RMA-CN{bid}-{int(seq_v):05d}"

    appended_hist: Optional[Dict[str, Any]] = None
    try:
        with connect_branch(bid) as cn:
            prev_row = fetch_one(
                cn,
                "SELECT status, issue FROM warranties WHERE branch_id = %s AND warranty_id = %s FOR UPDATE",
                (bid, wid),
            )
            if prev_row is None:
                # Phiếu mới: thủ tục ghi phiếu, dòng lịch sử đầu tiên và trạng thái serial trong một giao dịch
                execute(
                    cn,
                    "CALL sp_tiep_nhan_bao_hanh(%s, %s, %s, %s, %s, %s, %s, %s)",
                    (bid, wid, sn_clean, resolved_cid, issue_clean, rec_date, st_val, actor_clean),
                )
                appended_hist = fetch_one(
                    cn,
                    """
                    SELECT branch_id, warranty_id, entry_seq, service_id, received_branch_id, status, action, actor,
                           note, diagnosis, cost_charged, logged_at, return_date, created_at
                    FROM warranty_history
                    WHERE branch_id = %s AND warranty_id = %s ORDER BY entry_seq DESC LIMIT 1
                    """,
                    (bid, wid),
                )
            else:
                execute(
                    cn,
                    """
                    UPDATE warranties
                    SET serial_number = %s, customer_id = COALESCE(%s, customer_id), issue = %s, status = %s
                    WHERE branch_id = %s AND warranty_id = %s
                    """,
                    (sn_clean, resolved_cid, issue_clean, st_val, bid, wid),
                )
                if (prev_row.get("status") or "") != st_val or (prev_row.get("issue") or "") != issue_clean:
                    act = "STATUS_CHANGED" if (prev_row.get("status") or "") != st_val else "UPDATED"
                    appended_hist = _append_warranty_history_row(
                        cn,
                        branch_id=bid,
                        warranty_id=wid,
                        status=st_val,
                        action=act,
                        actor=actor_clean,
                        note=issue_clean,
                        logged_at=_today_label(),
                        received_branch_id=bid,
                    )
                next_sn_status = "DaBan" if st_val in ("Đã trả khách", "Đã đổi mới") else "BaoHanh"
                execute(
                    cn,
                    "UPDATE serials SET status = %s WHERE branch_id = %s AND UPPER(serial_number) = UPPER(%s) AND status <> 'TrongKho'",
                    (next_sn_status, bid, sn_clean),
                )
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {bcode} đang ngoại tuyến, không thể lưu phiếu bảo hành.", 503) from exc
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    hq_copied = False
    try:
        with connect_hq() as hq:
            _upsert_hq_warranty_row(
                hq,
                warranty_id=wid,
                branch_id=bid,
                branch_code=bcode,
                serial_number=sn_clean,
                customer_id=resolved_cid,
                issue=issue_clean,
                received_date=rec_date,
                status=st_val,
                serial_meta=serial_meta,
            )
            if appended_hist:
                _upsert_hq_warranty_history_row(hq, appended_hist, bid)
        hq_copied = True
    except Exception:
        hq_copied = False

    return {
        "ok": True,
        "hqCopied": hq_copied,
        "warranty": {
            "id": wid,
            "serial": sn_clean,
            "branch": bcode,
            "customerId": resolved_cid,
            "issue": issue_clean,
            "receivedDate": rec_date,
            "status": st_val,
            "photos": [],
        },
    }


def get_warranty_history(warranty_id: str, branch: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Read normalized service history entries for a warranty ticket ordered by `entry_seq ASC`.
    Reads directly from the owning branch shard when online, falling back read-only to HQ
    `hq_warranty_history` if the originating branch shard is offline.
    """
    wid = str(warranty_id or "").strip()
    if not wid:
        return []

    target_nodes: List[Any] = []
    if branch and str(branch).strip().upper() in CODE_TO_BRANCH_ID:
        bid = CODE_TO_BRANCH_ID[str(branch).strip().upper()]
        target_nodes = [BRANCH_ID_TO_NODE[bid]]
    else:
        target_nodes = list(BRANCH_NODES)

    shard_unreachable = False
    for bn in target_nodes:
        try:
            with connect_branch(bn.branch_id) as cn:
                exists_w = fetch_one(
                    cn,
                    "SELECT 1 AS ok FROM warranties WHERE branch_id = %s AND warranty_id = %s",
                    (bn.branch_id, wid),
                )
                if not exists_w:
                    continue
                rows = fetch_all(
                    cn,
                    """
                    SELECT branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                           status, action, actor, note, diagnosis, cost_charged, logged_at, return_date, created_at
                    FROM warranty_history
                    WHERE branch_id = %s AND warranty_id = %s
                    ORDER BY entry_seq ASC
                    """,
                    (bn.branch_id, wid),
                )
                return [_format_warranty_history_row(r) for r in rows]
        except Exception:
            shard_unreachable = True
            continue

    if shard_unreachable or not branch:
        try:
            with connect_hq() as hq:
                rows = fetch_all(
                    hq,
                    """
                    SELECT branch_id, warranty_id, entry_seq, service_id, received_branch_id,
                           status, action, actor, note, diagnosis, cost_charged, logged_at, return_date, created_at
                    FROM hq_warranty_history
                    WHERE warranty_id = %s
                    ORDER BY entry_seq ASC
                    """,
                    (wid,),
                )
                return [_format_warranty_history_row(r) for r in rows]
        except Exception:
            pass
    return []


def add_warranty_history_entry(
    branch: str,
    warranty_id: str,
    status: Optional[str] = None,
    action: str = "SERVICE_UPDATE",
    actor: str = "",
    note: str = "",
    diagnosis: str = "",
    cost_charged: float = 0,
    logged_at: Optional[str] = None,
    service_id: Optional[str] = None,
    return_date: Optional[str] = None,
    update_ticket_status: bool = False,
) -> Dict[str, Any]:
    """
    Append an immutable service history entry to a branch shard's `warranty_history` table
    (enforcing branch ownership), optionally updating the parent ticket's status, and
    mirroring the new entry to HQ `hq_warranty_history`.
    """
    bid = _resolve_branch_id(branch)
    bcode = BRANCH_ID_TO_CODE[bid]
    wid = str(warranty_id or "").strip()
    if not wid:
        raise ServiceError("Thiếu mã phiếu bảo hành.", 400)

    # Enforces branch ownership: 403 if ticket belongs to another branch, 404 if not found
    ticket = ensure_warranty_in_branch(wid, bcode)

    try:
        cost_num = float(cost_charged or 0)
    except (TypeError, ValueError) as exc:
        raise ServiceError("Chi phí sửa chữa không hợp lệ.", 400) from exc
    if cost_num < 0:
        raise ServiceError("Chi phí sửa chữa không được âm.", 400)

    st_clean = str(status or "").strip()
    act_clean = str(action or "").strip()
    note_clean = str(note or "").strip()
    diag_clean = str(diagnosis or "").strip()
    if not (st_clean or act_clean or note_clean or diag_clean):
        raise ServiceError("Vui lòng nhập nội dung nhật ký bảo hành.", 400)

    effective_status = st_clean or (ticket.get("status") or "Đang kiểm tra")
    effective_action = act_clean or "SERVICE_UPDATE"
    log_time = str(logged_at or "").strip() or _today_label()

    try:
        with connect_branch(bid) as cn:
            w_row = fetch_one(
                cn,
                "SELECT warranty_id, serial_number, customer_id, issue, received_date, status FROM warranties WHERE branch_id = %s AND warranty_id = %s FOR UPDATE",
                (bid, wid),
            )
            if not w_row:
                raise ServiceError(f"Không tìm thấy phiếu bảo hành {wid}.", 404)
            inserted = _append_warranty_history_row(
                cn,
                branch_id=bid,
                warranty_id=wid,
                status=effective_status,
                action=effective_action,
                actor=str(actor or "").strip(),
                note=note_clean,
                diagnosis=diag_clean,
                cost_charged=cost_num,
                logged_at=log_time,
                service_id=service_id,
                received_branch_id=bid,
                return_date=return_date,
            )
            if update_ticket_status and effective_status != (w_row.get("status") or ""):
                execute(
                    cn,
                    "UPDATE warranties SET status = %s WHERE branch_id = %s AND warranty_id = %s",
                    (effective_status, bid, wid),
                )
                sn_val = w_row.get("serial_number")
                if sn_val:
                    next_sn_status = "DaBan" if effective_status in ("Đã trả khách", "Đã đổi mới") else "BaoHanh"
                    execute(
                        cn,
                        "UPDATE serials SET status = %s WHERE branch_id = %s AND UPPER(serial_number) = UPPER(%s) AND status <> 'TrongKho'",
                        (next_sn_status, bid, sn_val),
                    )
    except ServiceError:
        raise
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {bcode} đang ngoại tuyến, không thể ghi nhật ký bảo hành.", 503) from exc
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    hq_copied = False
    try:
        with connect_hq() as hq:
            _upsert_hq_warranty_row(
                hq,
                warranty_id=wid,
                branch_id=bid,
                branch_code=bcode,
                serial_number=w_row.get("serial_number") or "",
                customer_id=w_row.get("customer_id"),
                issue=w_row.get("issue") or "",
                received_date=w_row.get("received_date") or "",
                status=effective_status if update_ticket_status else (w_row.get("status") or effective_status),
            )
            _upsert_hq_warranty_history_row(hq, inserted, bid)
        hq_copied = True
    except Exception:
        hq_copied = False

    return {
        "ok": True,
        "hqCopied": hq_copied,
        "warrantyId": wid,
        "branch": bcode,
        "entry": _format_warranty_history_row(inserted),
    }


def delete_warranty_ticket(warranty_id: str, branch: Optional[str] = None) -> Dict[str, Any]:
    """Delete a warranty ticket from its branch shard and HQ replica (admin cleanup)."""
    wid = str(warranty_id or "").strip()
    if not wid:
        raise ServiceError("Thiếu mã phiếu bảo hành.", 400)
    target_nodes = [
        bn for bn in BRANCH_NODES
        if not branch or bn.code_id == str(branch).strip().upper()
    ]
    deleted = False
    for bn in target_nodes:
        try:
            with connect_branch(bn.branch_id) as cn:
                row = fetch_one(cn, "SELECT warranty_id, serial_number FROM warranties WHERE branch_id = %s AND warranty_id = %s", (bn.branch_id, wid))
                if row:
                    sn = row.get("serial_number")
                    execute(cn, "DELETE FROM warranties WHERE branch_id = %s AND warranty_id = %s", (bn.branch_id, wid))
                    if sn:
                        still_rma = fetch_one(
                            cn,
                            "SELECT 1 AS ok FROM warranties WHERE branch_id = %s AND UPPER(serial_number) = UPPER(%s) LIMIT 1",
                            (bn.branch_id, sn),
                        )
                        if not still_rma:
                            execute(
                                cn,
                                "UPDATE serials SET status = 'DaBan' WHERE branch_id = %s AND UPPER(serial_number) = UPPER(%s) AND status = 'BaoHanh'",
                                (bn.branch_id, sn),
                            )
                    deleted = True
        except Exception:
            continue
    try:
        with connect_hq() as hq:
            execute(hq, "DELETE FROM hq_warranties WHERE warranty_id = %s", (wid,))
    except Exception:
        pass
    if not deleted:
        raise ServiceError(f"Không tìm thấy phiếu bảo hành {wid}.", 404)
    return {"ok": True, "warrantyId": wid}


def get_hq_warranties(
    serials: Optional[List[str]] = None,
    customer_ids: Optional[List[str]] = None,
    warranty_id: str = "",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Read warranty tickets (and cached device serial info) replicated to headquarters (`hq_warranties`)
    so cross-branch read-only lookup continues working even when the originating branch is offline.
    When any filter is given, only matching tickets are read (by index).
    """
    filtered = serials is not None or customer_ids is not None or bool(warranty_id)
    where = (
        "WHERE UPPER(hw.serial_number) = ANY(%s) OR hw.customer_id = ANY(%s) OR hw.warranty_id = %s" if filtered else ""
    )
    params = (list(serials or []), list(customer_ids or []), warranty_id) if filtered else None
    tickets: List[Dict[str, Any]] = []
    devices: List[Dict[str, Any]] = []
    try:
        with connect_hq() as hq:
            rows = fetch_all(
                hq,
                f"""
                SELECT hw.*, p.warranty AS product_warranty
                FROM hq_warranties hw
                LEFT JOIN products p ON p.sku = hw.sku
                {where}
                ORDER BY hw.updated_at DESC, hw.warranty_id DESC
                """,
                params,
            )
        for r in rows:
            bcode = str(r.get("branch_code") or BRANCH_ID_TO_CODE.get(int(r.get("branch_id") or 1), "HCM01")).strip().upper()
            tickets.append({
                "id": r["warranty_id"],
                "serial": r.get("serial_number") or "",
                "branch": bcode,
                "customerId": r.get("customer_id"),
                "issue": r.get("issue") or "",
                "receivedDate": r.get("received_date") or "",
                "status": r.get("status") or "Đang kiểm tra",
            })
            if r.get("serial_number") and r.get("order_id"):
                sd = r.get("sold_date") or ""
                we = r.get("warranty_end") or (compute_warranty_end(sd, r.get("product_warranty")) or "")
                devices.append({
                    "serial": r["serial_number"],
                    "sku": r.get("sku") or "",
                    "orderId": r.get("order_id"),
                    "soldDate": sd,
                    "warrantyEnd": we,
                    "branch": bcode,
                    "customerId": r.get("customer_id"),
                })
    except Exception:
        pass
    return tickets, devices


def ensure_warranty_in_branch(warranty_id: str, branch_code: str) -> Dict[str, Any]:
    """Verify warranty ticket exists and belongs to `branch_code` using branch shards only (works when pg-hq is down)."""
    wid = str(warranty_id or "").strip()
    if not wid:
        raise ServiceError("Thiếu mã phiếu bảo hành.", 400)
    target_bid = _resolve_branch_id(branch_code)
    target_code = BRANCH_ID_TO_CODE[target_bid]

    try:
        with connect_branch(target_bid) as cn:
            row = fetch_one(
                cn,
                "SELECT * FROM warranties WHERE branch_id = %s AND warranty_id = %s",
                (target_bid, wid),
            )
            if row:
                return {
                    "id": row["warranty_id"],
                    "serial": row.get("serial_number") or "",
                    "branch": target_code,
                    "customerId": row.get("customer_id"),
                    "issue": row.get("issue") or "",
                    "receivedDate": row.get("received_date") or "",
                    "status": row.get("status") or "Đang kiểm tra",
                }
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {target_code} đang ngoại tuyến, không thể kiểm tra phiếu bảo hành.", 503) from exc

    # Check if the ticket belongs to another branch -> 403 instead of 404
    for bn in BRANCH_NODES:
        if bn.branch_id == target_bid:
            continue
        try:
            with connect_branch(bn.branch_id) as ocn:
                other = fetch_one(
                    ocn,
                    "SELECT 1 AS ok FROM warranties WHERE branch_id = %s AND warranty_id = %s",
                    (bn.branch_id, wid),
                )
                if other:
                    raise ServiceError("Phiếu bảo hành này thuộc chi nhánh khác.", 403)
        except ServiceError:
            raise
        except Exception:
            continue

    raise ServiceError(f"Không tìm thấy phiếu bảo hành {wid}.", 404)


def get_branch_warranties(branch_code: str) -> List[Dict[str, Any]]:
    """Return all warranty tickets for a branch along with attached & branch-queued photos (works when pg-hq is down)."""
    bid = _resolve_branch_id(branch_code)
    bcode = BRANCH_ID_TO_CODE[bid]
    rows: List[Dict[str, Any]] = []
    try:
        with connect_branch(bid) as cn:
            rows = fetch_all(
                cn,
                "SELECT * FROM warranties WHERE branch_id = %s ORDER BY warranty_id DESC",
                (bid,),
            )
    except psycopg2.OperationalError as exc:
        raise ServiceError(f"Chi nhánh {bcode} đang ngoại tuyến.", 503) from exc

    try:
        from backend.unstructured import get_warranty_photos_map
        photos_map = get_warranty_photos_map(branch_code=bcode)
    except Exception:
        photos_map = {}

    return [
        {
            "id": w["warranty_id"],
            "serial": w.get("serial_number") or "",
            "branch": bcode,
            "customerId": w.get("customer_id"),
            "issue": w.get("issue") or "",
            "receivedDate": w.get("received_date") or "",
            "status": w.get("status") or "Đang kiểm tra",
            "photos": photos_map.get(w["warranty_id"], []),
        }
        for w in rows
    ]


def _is_hq_reachable() -> bool:
    try:
        with connect_hq() as hq:
            fetch_one(hq, "SELECT 1 AS ok")
        return True
    except Exception:
        return False


def get_branch_hq_outbox_status(branch_code: Optional[str] = None, limit: int = 30) -> Dict[str, Any]:
    """Inspect durable branch-to-HQ forwarding queue across one or all branches."""
    clean_branch = str(branch_code or "").strip().upper()
    if clean_branch == "ALL":
        clean_branch = ""
    target_nodes = [bn for bn in BRANCH_NODES if not clean_branch or bn.code_id == clean_branch]

    hq_online = _is_hq_reachable()
    totals = {"pending": 0, "synced": 0, "failed": 0}
    by_branch: Dict[str, Dict[str, int]] = {}
    recent: List[Dict[str, Any]] = []

    for bn in target_nodes:
        b_counts = {"pending": 0, "synced": 0, "failed": 0}
        try:
            with connect_branch(bn.branch_id) as cn:
                for r in fetch_all(cn, "SELECT status, COUNT(*) AS cnt FROM branch_hq_outbox GROUP BY status"):
                    st = str(r.get("status") or "").lower()
                    if st in b_counts:
                        b_counts[st] = int(r["cnt"])
                        totals[st] += int(r["cnt"])
                for r in fetch_all(
                    cn,
                    """
                    SELECT event_id, branch_id, idempotency_key, event_type, entity_id,
                           payload, status, attempts, last_error, created_at, synced_at
                    FROM branch_hq_outbox
                    ORDER BY event_id DESC
                    LIMIT %s
                    """,
                    (limit,),
                ):
                    p = _safe_json(r.get("payload"), {})
                    recent.append({
                        "eventId": int(r["event_id"]),
                        "branch": bn.code_id,
                        "idempotencyKey": r["idempotency_key"],
                        "eventType": r["event_type"],
                        "entityId": r["entity_id"],
                        "status": r["status"],
                        "attempts": int(r.get("attempts") or 0),
                        "lastError": r.get("last_error") or "",
                        "sha256": p.get("sha256") if isinstance(p, dict) else None,
                        "createdAt": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else str(r.get("created_at") or ""),
                        "syncedAt": r["synced_at"].isoformat() if hasattr(r.get("synced_at"), "isoformat") else (str(r["synced_at"]) if r.get("synced_at") else None),
                    })
        except Exception:
            pass
        by_branch[bn.code_id] = b_counts

    recent.sort(key=lambda x: x.get("createdAt") or "", reverse=True)
    return {
        "ok": True,
        "hqOnline": hq_online,
        "counts": totals,
        "byBranch": by_branch,
        "recent": recent[:limit],
    }


def flush_branch_hq_outbox(
    branch_id: Optional[int] = None,
    limit: int = 50,
    max_attempts: int = 25,
) -> Dict[str, Any]:
    """
    Forward pending branch-side sales and warranty photos from `branch_hq_outbox`
    to HQ (`pg-hq` + MinIO/MongoDB) in FIFO order, guaranteed exactly-once via
    `hq_branch_sync_receipts (idempotency_key PRIMARY KEY)`.
    """
    with _branch_hq_sync_lock:
        if not _is_hq_reachable():
            return {
                "ok": False,
                "hqOnline": False,
                "forwarded": 0,
                "skippedDuplicate": 0,
                "deferred": 0,
                "failed": 0,
            }

        target_nodes = [
            bn for bn in BRANCH_NODES
            if branch_id is None or bn.branch_id == int(branch_id)
        ]

        forwarded = 0
        skipped_duplicate = 0
        deferred = 0
        failed = 0
        need_tier_sync = False

        for bn in target_nodes:
            try:
                with connect_branch(bn.branch_id) as cn:
                    events = fetch_all(
                        cn,
                        """
                        SELECT event_id, branch_id, idempotency_key, event_type, entity_id,
                               payload, media_blob, attempts
                        FROM branch_hq_outbox
                        WHERE status = 'PENDING' AND attempts < %s
                        ORDER BY event_id ASC
                        LIMIT %s
                        """,
                        (max_attempts, limit),
                    )
            except Exception:
                continue

            for ev in events:
                ev_id = int(ev["event_id"])
                idem_key = str(ev["idempotency_key"])
                ev_type = str(ev["event_type"])
                entity_id = str(ev["entity_id"])
                payload = _safe_json(ev.get("payload"), {})
                attempts = int(ev.get("attempts") or 0)

                try:
                    if ev_type == "POS_ORDER_SYNC":
                        cid = str(payload.get("customer_id") or "").strip()
                        cname = str(payload.get("customer_name") or "").strip()
                        cphone = str(payload.get("customer_phone") or "").strip()
                        cemail = str(payload.get("customer_email") or "").strip()
                        official_cid, official_rev = cid, 1
                        with connect_hq() as hq:
                            # Khách tạo lúc mất mạng: gộp vào hồ sơ đã có cùng số điện thoại (nếu có).
                            # Chạy cả khi tin đã nhận trước đó, để lần gửi lại vẫn sửa được mã khách trên đơn.
                            if cid and (cname or cphone):
                                official_cid, official_rev = ensure_hq_customer(hq, cid, cname, cphone, cemail)
                            inserted = fetch_one(
                                hq,
                                """
                                INSERT INTO hq_branch_sync_receipts (
                                    idempotency_key, branch_id, event_type, entity_id, payload
                                )
                                VALUES (%s, %s, %s, %s, %s::jsonb)
                                ON CONFLICT (idempotency_key) DO NOTHING
                                RETURNING idempotency_key
                                """,
                                (idem_key, bn.branch_id, ev_type, entity_id, json.dumps(payload)),
                            )
                            if inserted:
                                execute(
                                    hq,
                                    """
                                    INSERT INTO hq_audit_logs (target_table, entity_id, action, detail)
                                    VALUES ('orders', %s, 'BRANCH_ORDER_SYNCED', %s::jsonb)
                                    """,
                                    (entity_id, json.dumps({"branch": bn.code_id, "idempotency_key": idem_key, "total": payload.get("total", 0)})),
                                )
                                need_tier_sync = True
                                forwarded += 1
                            else:
                                skipped_duplicate += 1

                        with connect_branch(bn.branch_id) as cn_done:
                            relink_customer_on_shard(cn_done, bn.branch_id, cid, official_cid, official_rev)
                            execute(
                                cn_done,
                                """
                                UPDATE branch_hq_outbox
                                SET status = 'SYNCED', attempts = attempts + 1, last_error = NULL, synced_at = NOW()
                                WHERE event_id = %s
                                """,
                                (ev_id,),
                            )

                    elif ev_type in ("WARRANTY_PHOTO_SYNC", "MEDIA_UPLOAD_SYNC"):
                        from backend.unstructured import _is_minio_reachable, upload_media_object

                        # Check if HQ already recorded this exact delivery
                        with connect_hq() as hq_chk:
                            already = fetch_one(
                                hq_chk,
                                "SELECT 1 AS ok FROM hq_branch_sync_receipts WHERE idempotency_key = %s",
                                (idem_key,),
                            )
                        if already:
                            skipped_duplicate += 1
                            with connect_branch(bn.branch_id) as cn_done:
                                execute(
                                    cn_done,
                                    """
                                    UPDATE branch_hq_outbox
                                    SET status = 'SYNCED', media_blob = NULL, attempts = attempts + 1,
                                        last_error = NULL, synced_at = NOW()
                                    WHERE event_id = %s
                                    """,
                                    (ev_id,),
                                )
                            continue

                        if not _is_minio_reachable(timeout=1.5):
                            deferred += 1
                            continue

                        blob = ev.get("media_blob")
                        if blob is None:
                            raise ValueError("Thiếu dữ liệu ảnh trong hàng đợi chi nhánh.")

                        upload_media_object(
                            raw_bytes=bytes(blob),
                            filename=str(payload.get("filename") or "anh-bao-hanh.jpg"),
                            entity_type=str(payload.get("entity_type") or "warranty"),
                            entity_id=entity_id,
                            branch_code=str(payload.get("branch_code") or bn.code_id),
                            tags=payload.get("tags") if isinstance(payload.get("tags"), list) else [],
                            caption=str(payload.get("caption") or ""),
                            flush_outbox=True,
                        )
                        with connect_hq() as hq_rec:
                            execute(
                                hq_rec,
                                """
                                INSERT INTO hq_branch_sync_receipts (
                                    idempotency_key, branch_id, event_type, entity_id, payload
                                )
                                VALUES (%s, %s, %s, %s, %s::jsonb)
                                ON CONFLICT (idempotency_key) DO NOTHING
                                """,
                                (idem_key, bn.branch_id, ev_type, entity_id, json.dumps(payload)),
                            )
                        with connect_branch(bn.branch_id) as cn_done:
                            execute(
                                cn_done,
                                """
                                UPDATE branch_hq_outbox
                                SET status = 'SYNCED', media_blob = NULL, attempts = attempts + 1,
                                    last_error = NULL, synced_at = NOW()
                                WHERE event_id = %s
                                """,
                                (ev_id,),
                            )
                        forwarded += 1
                    else:
                        # Unknown event type -> mark synced to avoid blocking queue
                        with connect_branch(bn.branch_id) as cn_done:
                            execute(
                                cn_done,
                                "UPDATE branch_hq_outbox SET status = 'SYNCED', synced_at = NOW() WHERE event_id = %s",
                                (ev_id,),
                            )

                except psycopg2.OperationalError:
                    # Transient DB connectivity loss while draining: stop cleanly and keep PENDING
                    deferred += 1
                    return {
                        "ok": False,
                        "hqOnline": False,
                        "forwarded": forwarded,
                        "skippedDuplicate": skipped_duplicate,
                        "deferred": deferred,
                        "failed": failed,
                    }
                except Exception as exc:
                    from backend.unstructured import is_connectivity_error

                    if is_connectivity_error(exc):
                        deferred += 1
                        continue
                    next_attempts = attempts + 1
                    next_status = "FAILED" if next_attempts >= max_attempts else "PENDING"
                    try:
                        with connect_branch(bn.branch_id) as cn_err:
                            execute(
                                cn_err,
                                """
                                UPDATE branch_hq_outbox
                                SET status = %s, attempts = %s, last_error = %s
                                WHERE event_id = %s
                                """,
                                (next_status, next_attempts, str(exc)[:500], ev_id),
                            )
                    except Exception:
                        pass
                    failed += 1

        if need_tier_sync:
            _sync_customer_tiers_from_shards()

        return {
            "ok": failed == 0,
            "hqOnline": True,
            "forwarded": forwarded,
            "skippedDuplicate": skipped_duplicate,
            "deferred": deferred,
            "failed": failed,
        }


def lookup_warranty_indexed(q: str, photos_map_fn=None) -> Dict[str, Any]:
    """
    Indexed cross-branch read-only warranty/serial/phone lookup.
    Executes targeted SQL queries using database indexes (`uq_customers_phone_digits`,
    `idx_shard_serials_upper_sn`, `idx_shard_warranties_upper_sn`, `idx_shard_orders_customer`,
    `idx_hq_warranties_serial`, `idx_hq_warranties_customer`) instead of scanning full bridge state.
    """
    term = (q or "").strip().upper()
    digits = "".join(c for c in term if c.isdigit())
    is_phone = len(digits) >= 9 and all(c.isdigit() or c in " .-" for c in term)
    empty = {"ok": True, "tickets": [], "devices": [], "offlineBranches": [], "lookupMode": "indexed_sql"}
    if len(term) < 4:
        return empty

    customers_by_id: Dict[str, Dict[str, Any]] = {}
    phone_ids: List[str] = []

    def _query_customers(sql_str: str, params) -> List[Dict[str, Any]]:
        try:
            with connect_hq(read_only=True) as hq:
                return fetch_all(hq, sql_str, params)
        except Exception:
            for bn in BRANCH_NODES:
                try:
                    with connect_branch(bn.branch_id) as cn:
                        return fetch_all(cn, sql_str, params)
                except Exception:
                    continue
            return []

    if is_phone:
        c_rows = _query_customers(
            """
            SELECT customer_id, name, phone
            FROM customers
            WHERE regexp_replace(phone, '\\D', '', 'g') = %s
            """,
            (digits,),
        )
        for c in c_rows:
            cid = str(c["customer_id"])
            customers_by_id[cid] = {"name": c.get("name") or "", "phone": c.get("phone") or ""}
            phone_ids.append(cid)

    warranties_by_id: Dict[str, Dict[str, Any]] = {}
    devices: List[Dict[str, Any]] = []
    seen_device_serials = set()
    offline_branches: List[str] = []
    needed_customer_ids = set(phone_ids)
    hit_serials = {term} if not is_phone else set()

    # 1. Query each online branch shard directly via indexed predicates
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                matched_orders: Dict[str, Dict[str, Any]] = {}
                if phone_ids:
                    o_rows = fetch_all(
                        cn,
                        """
                        SELECT order_id, customer_id, order_date_label, created_at
                        FROM orders
                        WHERE branch_id = %s AND customer_id = ANY(%s)
                        """,
                        (bn.branch_id, phone_ids),
                    )
                    for o in o_rows:
                        matched_orders[o["order_id"]] = o

                # Indexed serial lookup by order_id (for phone) or UPPER(serial_number)
                s_rows: List[Dict[str, Any]] = []
                if is_phone:
                    if matched_orders:
                        s_rows = fetch_all(
                            cn,
                            """
                            SELECT s.serial_number, s.sku, s.order_id,
                                   o.customer_id, o.order_date_label, o.created_at,
                                   oi.item_snapshot, p.warranty AS product_warranty
                            FROM serials s
                            JOIN orders o ON o.branch_id = s.branch_id AND o.order_id = s.order_id
                            LEFT JOIN order_items oi ON oi.branch_id = s.branch_id AND oi.order_id = s.order_id AND oi.sku = s.sku
                            LEFT JOIN products p ON p.sku = s.sku
                            WHERE s.branch_id = %s AND s.order_id = ANY(%s)
                            """,
                            (bn.branch_id, list(matched_orders.keys())),
                        )
                else:
                    # Also check if term is a warranty_id first to discover its serial
                    w_direct = fetch_all(
                        cn,
                        """
                        SELECT warranty_id, serial_number, customer_id, issue, received_date, status
                        FROM warranties
                        WHERE branch_id = %s AND (UPPER(warranty_id) = %s OR UPPER(serial_number) = %s)
                        """,
                        (bn.branch_id, term, term),
                    )
                    for w in w_direct:
                        wid = str(w["warranty_id"])
                        sn_u = str(w.get("serial_number") or "").strip().upper()
                        if sn_u:
                            hit_serials.add(sn_u)
                        if w.get("customer_id"):
                            needed_customer_ids.add(str(w["customer_id"]))
                        warranties_by_id[wid] = {
                            "id": wid,
                            "serial": w.get("serial_number"),
                            "branch": bn.code_id,
                            "customerId": w.get("customer_id"),
                            "issue": w.get("issue"),
                            "status": w.get("status"),
                            "receivedDate": w.get("received_date"),
                        }
                    if hit_serials:
                        s_rows = fetch_all(
                            cn,
                            """
                            SELECT s.serial_number, s.sku, s.order_id,
                                   o.customer_id, o.order_date_label, o.created_at,
                                   oi.item_snapshot, p.warranty AS product_warranty
                            FROM serials s
                            LEFT JOIN orders o ON o.branch_id = s.branch_id AND o.order_id = s.order_id
                            LEFT JOIN order_items oi ON oi.branch_id = s.branch_id AND oi.order_id = s.order_id AND oi.sku = s.sku
                            LEFT JOIN products p ON p.sku = s.sku
                            WHERE s.branch_id = %s AND UPPER(s.serial_number) = ANY(%s)
                            """,
                            (bn.branch_id, list(hit_serials)),
                        )

                for sr in s_rows:
                    sn_u = str(sr.get("serial_number") or "").strip().upper()
                    if sn_u:
                        hit_serials.add(sn_u)
                    if sr.get("customer_id"):
                        needed_customer_ids.add(str(sr["customer_id"]))
                    if sr.get("order_id") and sn_u and sn_u not in seen_device_serials:
                        seen_device_serials.add(sn_u)
                        w_months = _resolve_warranty_months(sr.get("item_snapshot"), sr.get("product_warranty"))
                        sold_d, w_end = derive_serial_warranty_dates(
                            sr.get("order_id"), sr.get("order_date_label"), sr.get("created_at"), w_months
                        )
                        devices.append({
                            "serial": sr["serial_number"],
                            "sku": sr["sku"],
                            "orderId": sr["order_id"],
                            "soldDate": sold_d,
                            "warrantyEnd": w_end,
                            "branch": bn.code_id,
                            "customerId": sr.get("customer_id"),
                        })

                # Fetch warranties matching phone_ids or discovered hit_serials
                if phone_ids or hit_serials:
                    w_rows = fetch_all(
                        cn,
                        """
                        SELECT warranty_id, serial_number, customer_id, issue, received_date, status
                        FROM warranties
                        WHERE branch_id = %s
                          AND (
                              (cardinality(%s::text[]) > 0 AND customer_id = ANY(%s::text[]))
                              OR (cardinality(%s::text[]) > 0 AND UPPER(serial_number) = ANY(%s::text[]))
                          )
                        """,
                        (bn.branch_id, phone_ids, phone_ids, list(hit_serials), list(hit_serials)),
                    )
                    for w in w_rows:
                        wid = str(w["warranty_id"])
                        if wid not in warranties_by_id:
                            if w.get("customer_id"):
                                needed_customer_ids.add(str(w["customer_id"]))
                            warranties_by_id[wid] = {
                                "id": wid,
                                "serial": w.get("serial_number"),
                                "branch": bn.code_id,
                                "customerId": w.get("customer_id"),
                                "issue": w.get("issue"),
                                "status": w.get("status"),
                                "receivedDate": w.get("received_date"),
                            }
        except Exception:
            offline_branches.append(bn.code_id)

    # 2. Merge HQ warranty replica via indexed lookup (covers tickets/devices from offline branches)
    try:
        with connect_hq(read_only=True) as hq:
            hq_rows = fetch_all(
                hq,
                """
                SELECT warranty_id, branch_code, serial_number, sku, order_id,
                       sold_date, warranty_end, customer_id, issue, received_date, status
                FROM hq_warranties
                WHERE UPPER(warranty_id) = %s
                   OR (cardinality(%s::text[]) > 0 AND UPPER(serial_number) = ANY(%s::text[]))
                   OR (cardinality(%s::text[]) > 0 AND customer_id = ANY(%s::text[]))
                """,
                (term, list(hit_serials), list(hit_serials), phone_ids, phone_ids),
            )
            for hw in hq_rows:
                wid = str(hw["warranty_id"])
                if hw.get("customer_id"):
                    needed_customer_ids.add(str(hw["customer_id"]))
                if wid not in warranties_by_id:
                    warranties_by_id[wid] = {
                        "id": wid,
                        "serial": hw.get("serial_number"),
                        "branch": hw.get("branch_code"),
                        "customerId": hw.get("customer_id"),
                        "issue": hw.get("issue"),
                        "status": hw.get("status"),
                        "receivedDate": hw.get("received_date"),
                    }
                sn_u = str(hw.get("serial_number") or "").strip().upper()
                if hw.get("order_id") and sn_u and sn_u not in seen_device_serials:
                    seen_device_serials.add(sn_u)
                    devices.append({
                        "serial": hw.get("serial_number"),
                        "sku": hw.get("sku"),
                        "orderId": hw.get("order_id"),
                        "soldDate": hw.get("sold_date"),
                        "warrantyEnd": hw.get("warranty_end"),
                        "branch": hw.get("branch_code"),
                        "customerId": hw.get("customer_id"),
                    })
    except Exception:
        pass

    # 3. Hydrate only the matched customer IDs (PK index lookup)
    missing_cids = [cid for cid in needed_customer_ids if cid and cid not in customers_by_id]
    if missing_cids:
        for c in _query_customers(
            "SELECT customer_id, name, phone FROM customers WHERE customer_id = ANY(%s)",
            (missing_cids,),
        ):
            customers_by_id[str(c["customer_id"])] = {"name": c.get("name") or "", "phone": c.get("phone") or ""}

    photos_map: Dict[str, Any] = {}
    if photos_map_fn and warranties_by_id:
        try:
            photos_map = photos_map_fn() or {}
        except Exception:
            photos_map = {}

    def _person(cid):
        c = customers_by_id.get(str(cid or "")) or {}
        return {"customerName": c.get("name") or "", "phone": c.get("phone") or ""}

    tickets_out = [
        {
            "id": w["id"],
            "serial": w.get("serial"),
            "branch": w.get("branch"),
            "issue": w.get("issue"),
            "status": w.get("status"),
            "receivedDate": w.get("receivedDate"),
            **_person(w.get("customerId")),
            "photos": photos_map.get(w["id"]) or [],
        }
        for w in warranties_by_id.values()
    ]
    devices_out = [
        {
            "serial": d.get("serial"),
            "sku": d.get("sku"),
            "orderId": d.get("orderId"),
            "soldDate": d.get("soldDate"),
            "warrantyEnd": d.get("warrantyEnd"),
            "branch": d.get("branch"),
            **_person(d.get("customerId")),
        }
        for d in devices
    ]
    return {
        "ok": True,
        "tickets": tickets_out,
        "devices": devices_out,
        "offlineBranches": offline_branches,
        "lookupMode": "indexed_sql",
    }


def start_branch_hq_sync_worker(interval_sec: float = 5.0) -> None:
    """Background daemon thread that forwards branch-queued sales & warranty photos to HQ automatically."""
    global _branch_hq_worker_started
    if _branch_hq_worker_started:
        return
    _branch_hq_worker_started = True

    def _loop():
        from backend.bootstrap import recover_lost_subscriptions

        next_slot_check = time.monotonic() + 60
        while True:
            time.sleep(interval_sec)
            if time.monotonic() >= next_slot_check:
                next_slot_check = time.monotonic() + 60
                try:
                    recover_lost_subscriptions()
                except Exception:
                    pass
            try:
                flush_branch_hq_outbox(limit=50)
            except Exception:
                pass
            try:
                recover_web_sagas()
            except Exception:
                pass
            try:
                reconcile_stuck_transfers(limit=20, min_age_seconds=max(5.0, float(interval_sec)))
            except Exception:
                pass
            try:
                reconcile_order_restock_journal(limit=50)
            except Exception:
                pass

    t = threading.Thread(target=_loop, name="branch-hq-sync-worker", daemon=True)
    t.start()




