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
from backend.db import connect_hq, connect_branch, fetch_all, fetch_one, execute
from backend import seed_data
from backend.bootstrap import bootstrap_cluster

BASE_SKU_SET = {p["sku"] for p in seed_data.PRODUCTS}


class ServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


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
    now = datetime.now()
    m_total = (now.month - 1) + max(1, int(months or 36))
    end_year = now.year + (m_total // 12)
    end_month = (m_total % 12) + 1
    end_day = min(now.day, 28)
    return f"{end_day:02d}/{end_month:02d}/{end_year}"


def _safe_json(val, default):
    if val is None:
        return default
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(val)
    except Exception:
        return default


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
            replication = fetch_all(
                hq,
                """
                SELECT application_name, state, sync_state,
                       sent_lsn::text, write_lsn::text, replay_lsn::text
                FROM pg_stat_replication
                ORDER BY application_name
                """,
            )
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
                sub = fetch_one(cn, "SELECT subname, subenabled FROM pg_subscription WHERE subname = 'sub_global_catalog'")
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
                "SELECT order_id, branch_id, customer_name, total, status FROM orders ORDER BY created_at DESC LIMIT 5",
            )
        return {
            "mode": mode,
            "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
            "hqOnline": hq_online,
            "branchNode": bn.service,
            "branchCode": bn.code_id,
            "sql": (
                f"-- Truy vấn trực tiếp shard {bn.service} ({bn.code_id}) KHÔNG đi qua pg-hq (Local Autonomy)\n"
                f"SELECT order_id, branch_id, customer_name, total, status FROM orders ORDER BY created_at DESC LIMIT 5;"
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
                agg_rows = fetch_all(
                    hq,
                    """
                    SELECT branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue
                    FROM orders
                    GROUP BY branch_id
                    ORDER BY branch_id
                    """,
                )
            return {
                "mode": mode,
                "sql": "SELECT branch_id, COUNT(*) AS total_orders, COALESCE(SUM(total), 0) AS total_revenue FROM orders GROUP BY branch_id ORDER BY branch_id;",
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
            rep_rows = fetch_all(hq, "SELECT application_name, state, sync_state, sent_lsn::text, replay_lsn::text FROM pg_stat_replication ORDER BY application_name")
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
    """Return (conn, node_service) for the first reachable branch shard (Local Autonomy fallback)."""
    last_exc = None
    for bn in BRANCH_NODES:
        try:
            return connect_branch(bn.branch_id), bn.service
        except Exception as exc:
            last_exc = exc
    raise RuntimeError(f"Không có node PostgreSQL nào hoạt động (pg-hq và pg-cn1..5 đều ngoại tuyến): {last_exc}")


def get_bridge_state() -> Dict[str, Any]:
    hq_online = True
    catalog_source = "pg-hq"
    staff_acc_ids = set()
    try:
        with connect_hq() as hq:
            branches_rows = fetch_all(hq, "SELECT * FROM branches ORDER BY branch_id")
            suppliers_rows = fetch_all(hq, "SELECT * FROM suppliers ORDER BY supplier_id")
            customers_rows = fetch_all(hq, "SELECT * FROM customers ORDER BY created_at DESC, customer_id")
            products_rows = fetch_all(hq, "SELECT * FROM products ORDER BY updated_at DESC")
            rbac_rows = fetch_all(hq, "SELECT * FROM rbac_perms ORDER BY perm_id")
            transfers_rows = fetch_all(hq, "SELECT * FROM transfers ORDER BY updated_at DESC, transfer_id DESC")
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
            products_rows = fetch_all(cn, "SELECT * FROM products ORDER BY updated_at DESC")
            rbac_rows = fetch_all(cn, "SELECT * FROM rbac_perms ORDER BY perm_id")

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
    transfers = [
        {
            "id": r["transfer_id"],
            "from": BRANCH_ID_TO_CODE[int(r["from_branch_id"])],
            "to": BRANCH_ID_TO_CODE[int(r["to_branch_id"])],
            "sku": r["sku"],
            "qty": int(r["qty"]),
            "time": r.get("time_label") or "",
            "status": r["status"],
        }
        for r in transfers_rows
    ]

    deleted_skus = []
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
        if isinstance(specs.get("bom"), list):
            prod_obj["bom"] = specs["bom"]
        if specs.get("assemblyBranch"):
            prod_obj["assemblyBranch"] = specs["assemblyBranch"]
        if media.get("gallery"):
            prod_obj["gallery"] = media["gallery"]
            product_media[sku] = {"image": prod_obj["image"], "gallery": media["gallery"]}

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

                for o in fetch_all(cn, "SELECT * FROM orders ORDER BY created_at DESC, order_id DESC"):
                    meta = _safe_json(o.get("order_metadata"), {})
                    photos = _safe_json(o.get("build_photos"), [])
                    o_items = items_by_order.get(o["order_id"], [])
                    if photos:
                        order_build_photos[o["order_id"]] = photos
                    order_obj = {
                        "id": o["order_id"],
                        "branch": bn.code_id,
                        "customerId": o.get("customer_id"),
                        "staffId": o.get("staff_id"),
                        "channel": meta.get("channel") or ("Website" if o["source"] == "web" else "POS"),
                        "orderType": o.get("order_type") or "Bán lẻ",
                        "paymentMethod": o.get("payment_method") or "Chuyển khoản",
                        "address": o.get("address") or "",
                        "date": o.get("order_date_label") or "",
                        "status": o["status"],
                        "buildPhotos": photos,
                        "items": [
                            {
                                "sku": it["sku"],
                                "qty": it["qty"],
                                "price": it["price"],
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
                            "customerName": o.get("customer_name") or "",
                            "phone": o.get("phone") or "",
                            "address": o.get("address") or "",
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

                for po in fetch_all(cn, "SELECT * FROM purchase_orders ORDER BY po_id DESC"):
                    purchase_orders.append({
                        "id": po["po_id"],
                        "branch": bn.code_id,
                        "supplierId": po.get("supplier_id"),
                        "staffId": po.get("staff_id"),
                        "date": po.get("po_date_label") or "",
                        "note": po.get("note") or "",
                        "items": _safe_json(po.get("items"), []),
                    })

                for sr in fetch_all(cn, "SELECT * FROM serials ORDER BY serial_number DESC"):
                    serials.append({
                        "serial": sr["serial_number"],
                        "sku": sr["sku"],
                        "branch": bn.code_id,
                        "status": sr["status"],
                        "purchaseId": sr.get("purchase_id"),
                        "orderId": sr.get("order_id"),
                        "soldDate": sr.get("sold_date"),
                        "warrantyEnd": sr.get("warranty_end"),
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
        "purchaseOrders": purchase_orders,
        "serials": serials,
        "warranties": warranties,
        "customProducts": custom_products,
        "deletedSkus": deleted_skus,
        "productMedia": product_media,
        "productEdits": product_edits,
        "orderBuildPhotos": order_build_photos,
        "hqOnline": hq_online,
        "autonomyMode": "NORMAL" if hq_online else "LOCAL_AUTONOMY",
        "catalogSource": catalog_source,
    }


def _sync_hq_catalogs(payload: Dict[str, Any]) -> None:
    with connect_hq() as hq:
        # 1. Branches
        if isinstance(payload.get("branches"), list):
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

        # 2. Customers (full sync if Admin array passed, or upsert new customers from storefront)
        if isinstance(payload.get("customers"), list):
            cust_list = payload["customers"]
            keep_ids = [c["id"] for c in cust_list if c.get("id")]
            for c in cust_list:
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
            # Only delete removed customers when payload comes from full Admin sync (has 'orders' key too)
            if isinstance(payload.get("orders"), list) and keep_ids:
                execute(hq, "DELETE FROM customers WHERE NOT (customer_id = ANY(%s))", (keep_ids,))

        # 3. Suppliers
        if isinstance(payload.get("suppliers"), list):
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

        # 4. Products (customProducts + productEdits + productMedia + deletedSkus -> Logical Replication!)
        deleted_skus = set(payload.get("deletedSkus") or [])
        edits = payload.get("productEdits") or {}
        media_map = payload.get("productMedia") or {}
        custom_map = {p["sku"]: p for p in (payload.get("customProducts") or []) if p.get("sku")}

        for sku in deleted_skus:
            execute(hq, "UPDATE products SET is_deleted = TRUE, updated_at = NOW() WHERE sku = %s", (sku,))

        # Reconstruct upserts for custom products & edited products
        existing_rows = {r["sku"]: r for r in fetch_all(hq, "SELECT * FROM products")}
        touched_skus = (set(custom_map.keys()) | set(edits.keys()) | set(media_map.keys())) - deleted_skus
        for sku in touched_skus:
            base = existing_rows.get(sku) or {}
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
            image = md.get("image") or ed.get("image") or cp.get("image") or base.get("image") or "assets/products/PC-BLACK.jpg"
            gallery = md.get("gallery") or cp.get("gallery") or old_media.get("gallery") or []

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

        # 5. RBAC Matrix
        if isinstance(payload.get("rbacPerms"), list):
            for rp in payload["rbacPerms"]:
                execute(
                    hq,
                    "UPDATE rbac_perms SET sales_allowed = %s, tech_allowed = %s WHERE perm_id = %s",
                    (bool(rp.get("sales")), bool(rp.get("tech")), rp["id"]),
                )


def sync_bridge_state(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Synchronizes non-sales frontend state changes into the PostgreSQL cluster:
    - Global catalogs/customers/suppliers/branches/rbac -> pg-hq (Logical Replication -> shards)
    - Sharded non-sales branch data (seeding new SKU inventory rows, staff, warranties) -> routed to branch shards.
    - Sales-critical tables (existing inventory quantities, orders, order_items, serials, purchase_orders, transfers)
      are owned exclusively by dedicated transactional server endpoints and are NEVER overwritten or deleted here.
    - Local Autonomy: if pg-hq is offline, branch-local writes still commit directly to online shards.
    """
    offline_branches: List[str] = []
    hq_online = True
    try:
        _sync_hq_catalogs(payload)
    except Exception:
        hq_online = False

    # 7. Distribute Sharded Non-Sales Tables to each Branch Node pg-cn1..pg-cn2
    deleted_skus = set(payload.get("deletedSkus") or [])
    inv_map = payload.get("inventory") or {}
    staff_list = payload.get("staff") if isinstance(payload.get("staff"), list) else None
    staff_roles = payload.get("staffRoles") or {}
    warranties_list = payload.get("warranties") if isinstance(payload.get("warranties"), list) else None

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                # 7a. Inventory shard: ONLY seed brand-new SKU rows; NEVER overwrite existing quantities!
                if isinstance(payload.get("inventory"), dict):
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
                        if not has_ord:
                            execute(cn, "DELETE FROM branch_inventory WHERE branch_id = %s AND sku = %s", (bn.branch_id, d_sku))

                # 7b. Staff shard
                if staff_list is not None:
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

                # 7c-7e. Orders, order_items, purchase_orders, and serials are owned by dedicated server endpoints
                # and must NOT be created, modified, or deleted by /api/bridge/sync.

                # 7f. Warranties shard
                if warranties_list is not None:
                    branch_w = [w for w in warranties_list if w.get("branch") == bn.code_id]
                    keep_w = [w["id"] for w in branch_w if w.get("id")]
                    for w in branch_w:
                        execute(
                            cn,
                            """
                            INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, '[]'::jsonb)
                            ON CONFLICT (branch_id, warranty_id) DO UPDATE SET
                              status = EXCLUDED.status, issue = EXCLUDED.issue
                            """,
                            (bn.branch_id, w["id"], w.get("serial"), w.get("customerId"), w.get("issue", ""), w.get("receivedDate", ""), w.get("status", "Đang kiểm tra")),
                        )
                    if keep_w:
                        execute(cn, "DELETE FROM warranties WHERE branch_id = %s AND NOT (warranty_id = ANY(%s))", (bn.branch_id, keep_w))
                    else:
                        execute(cn, "DELETE FROM warranties WHERE branch_id = %s", (bn.branch_id,))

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
            custs = fetch_all(hq, "SELECT customer_id, phone, tier FROM customers")
            if not custs:
                return
            by_id = {c["customer_id"]: 0 for c in custs}
            phone_to_id = {_norm_phone(c.get("phone")): c["customer_id"] for c in custs if _norm_phone(c.get("phone"))}
            for bn in BRANCH_NODES:
                try:
                    with connect_branch(bn.branch_id) as cn:
                        for o in fetch_all(cn, "SELECT customer_id, phone, status, total FROM orders WHERE status <> 'Đã hủy'"):
                            cid = o.get("customer_id")
                            if cid not in by_id:
                                cid = phone_to_id.get(_norm_phone(o.get("phone")))
                            if cid in by_id:
                                by_id[cid] += int(float(o.get("total") or 0))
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
        rows = fetch_all(hq, "SELECT * FROM customers")
        existing = next((r for r in rows if _norm_phone(r.get("phone")) == norm), None)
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
            cid = f"KH-{str(int(time.time() * 1000))[-6:]}"
            execute(
                hq,
                """
                INSERT INTO customers (customer_id, name, phone, email, province, address, password_hash, tier)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Thành viên')
                """,
                (cid, name, phone, email.strip(), province.strip(), address.strip(), pw_hash),
            )
            row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (cid,))
    return {"ok": True, "customer": _cust_dict(row)}


def customer_login(identifier: str, password: str) -> Dict[str, Any]:
    raw = str(identifier or "").strip()
    norm = _norm_phone(raw)
    email_l = raw.lower()
    try:
        with connect_hq() as hq:
            rows = fetch_all(hq, "SELECT * FROM customers")
    except Exception:
        # Local Autonomy fallback: authenticate against replicated customers table on an online branch shard
        cn_ctx, _ = _first_online_shard_conn()
        with cn_ctx as cn:
            rows = fetch_all(cn, "SELECT * FROM customers")
    cust = next(
        (
            r for r in rows
            if (len(norm) >= 8 and _norm_phone(r.get("phone")) == norm)
            or ("@" in raw and str(r.get("email") or "").lower() == email_l)
        ),
        None,
    )
    if not cust:
        return {"ok": False, "message": "Không tìm thấy tài khoản. Vui lòng kiểm tra lại hoặc đăng ký mới."}
    stored_pw = (cust.get("password_hash") or "").strip()
    if stored_pw and not _verify_password(password, stored_pw):
        return {"ok": False, "message": "Mật khẩu không đúng."}
    return {"ok": True, "customer": _cust_dict(cust)}


def get_customer_profile(customer_id: str) -> Optional[Dict[str, Any]]:
    try:
        with connect_hq() as hq:
            cust = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
            if not cust:
                return None
            prod_rows = fetch_all(hq, "SELECT sku, name FROM products")
            sku_names = {r["sku"]: r["name"] for r in prod_rows}
    except Exception:
        cn_ctx, _ = _first_online_shard_conn()
        with cn_ctx as cn:
            cust = fetch_one(cn, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
            if not cust:
                return None
            prod_rows = fetch_all(cn, "SELECT sku, name FROM products")
            sku_names = {r["sku"]: r["name"] for r in prod_rows}

    ph = _norm_phone(cust.get("phone"))
    orders_out: List[Dict[str, Any]] = []
    serials_list: List[Dict[str, Any]] = []

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                b_orders = fetch_all(cn, "SELECT * FROM orders ORDER BY created_at DESC, order_id DESC")
                my_orders = [
                    o for o in b_orders
                    if o.get("customer_id") == customer_id or (ph and _norm_phone(o.get("phone")) == ph)
                ]
                if not my_orders:
                    continue
                order_ids = [o["order_id"] for o in my_orders]
                items_by_order: Dict[str, List[Dict[str, Any]]] = {}
                for it in fetch_all(cn, "SELECT * FROM order_items WHERE order_id = ANY(%s)", (order_ids,)):
                    snap = _safe_json(it.get("item_snapshot"), {})
                    items_by_order.setdefault(it["order_id"], []).append({
                        "sku": it["sku"],
                        "name": snap.get("name") or sku_names.get(it["sku"], it["sku"]),
                        "qty": int(it["qty"]),
                        "price": int(float(it["unit_price"])),
                    })
                for sr in fetch_all(
                    cn,
                    "SELECT * FROM serials WHERE order_id = ANY(%s) AND status IN ('DaBan', 'BaoHanh')",
                    (order_ids,),
                ):
                    serials_list.append({
                        "serial": sr["serial_number"],
                        "sku": sr["sku"],
                        "branch": bn.code_id,
                        "status": sr["status"],
                        "orderId": sr.get("order_id") or "",
                        "soldDate": sr.get("sold_date") or "",
                        "warrantyEnd": sr.get("warranty_end") or "",
                    })
                for o in my_orders:
                    o_items = items_by_order.get(o["order_id"], [])
                    total_val = int(float(o.get("total") or 0)) or sum(i["price"] * i["qty"] for i in o_items)
                    orders_out.append({
                        "id": o["order_id"],
                        "branch": bn.code_id,
                        "date": o.get("order_date_label") or "",
                        "customerId": o.get("customer_id") or customer_id,
                        "customerName": o.get("customer_name") or cust["name"],
                        "phone": o.get("phone") or cust["phone"],
                        "address": o.get("address") or cust.get("address") or "",
                        "paymentMethod": o.get("payment_method") or "",
                        "status": o["status"],
                        "total": total_val,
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
        rows = fetch_all(hq, "SELECT customer_id, phone FROM customers")
        dup = next((r for r in rows if r["customer_id"] != customer_id and _norm_phone(r.get("phone")) == norm), None)
        if dup:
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
    return {"ok": True, "staffId": staff_id, "email": email}


def staff_login(identifier: str, password: str) -> Dict[str, Any]:
    raw = str(identifier or "").strip()
    pw = str(password or "")
    if (raw.lower() in ("admin", "admin@techtoyou.vn", "") and pw == "admin123"):
        return {
            "ok": True,
            "staff": {
                "id": "ADMIN",
                "name": "Quản trị viên Hệ thống",
                "email": "admin@techtoyou.vn",
                "role": "Quản trị viên",
                "rbacRole": "admin",
                "branch": "ALL",
            },
        }
    low = raw.lower()
    with connect_hq() as hq:
        acc = fetch_one(
            hq,
            "SELECT * FROM staff_accounts WHERE LOWER(email) = %s OR LOWER(staff_id) = %s",
            (low, low),
        )
    if not acc or not _verify_password(pw, acc["password_hash"]):
        return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}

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


def _resolve_or_create_customer(
    branch_id: int,
    customer_id: Optional[str],
    customer_name: str,
    customer_phone: str,
    customer_email: str = "",
    customer_address: str = "",
    customer_tier: str = "Thành viên",
) -> Tuple[Optional[str], str, str]:
    cid = str(customer_id or "").strip() or None
    name = str(customer_name or "").strip()
    phone = str(customer_phone or "").strip()
    email = str(customer_email or "").strip()
    address = str(customer_address or "").strip()
    tier = str(customer_tier or "Thành viên").strip() or "Thành viên"

    if cid:
        try:
            with connect_hq() as hq:
                row = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (cid,))
                if row:
                    return row["customer_id"], name or row["name"], phone or row["phone"]
        except Exception:
            try:
                with connect_branch(branch_id) as cn:
                    row = fetch_one(cn, "SELECT * FROM customers WHERE customer_id = %s", (cid,))
                    if row:
                        return row["customer_id"], name or row["name"], phone or row["phone"]
            except Exception:
                pass
        return cid, name, phone

    norm = _norm_phone(phone)
    try:
        with connect_hq() as hq:
            if norm:
                rows = fetch_all(hq, "SELECT * FROM customers")
                existing = next((r for r in rows if _norm_phone(r.get("phone")) == norm), None)
                if existing:
                    return existing["customer_id"], name or existing["name"], phone or existing["phone"]
            if name or phone:
                seq = fetch_one(hq, "SELECT nextval('seq_customer_id') AS v")["v"]
                new_cid = f"KH-{int(seq):05d}"
                execute(
                    hq,
                    """
                    INSERT INTO customers (customer_id, name, phone, email, address, tier)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (customer_id) DO NOTHING
                    """,
                    (new_cid, name or "Khách lẻ", phone or "-", email or "-", address, tier),
                )
                return new_cid, name or "Khách lẻ", phone
    except Exception:
        # Local Autonomy fallback when pg-hq is offline: look up replicated customer or assign shard-local ID
        try:
            with connect_branch(branch_id) as cn:
                if norm:
                    rows = fetch_all(cn, "SELECT * FROM customers")
                    existing = next((r for r in rows if _norm_phone(r.get("phone")) == norm), None)
                    if existing:
                        return existing["customer_id"], name or existing["name"], phone or existing["phone"]
                if name or phone:
                    seq = fetch_one(cn, "SELECT nextval('seq_order_id') AS v")["v"]
                    return f"KH-CN{branch_id}-{int(seq):05d}", name or "Khách lẻ", phone
        except Exception:
            pass
    return None, name, phone


def _format_order_dict(order_row: Dict[str, Any], items_rows: List[Dict[str, Any]], branch_id: int) -> Dict[str, Any]:
    bn = BRANCH_ID_TO_NODE[branch_id]
    meta = _safe_json(order_row.get("order_metadata"), {})
    photos = _safe_json(order_row.get("build_photos"), [])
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
        "customerName": order_row.get("customer_name") or "",
        "phone": order_row.get("phone") or "",
        "address": order_row.get("address") or "",
        "staffId": order_row.get("staff_id"),
        "channel": meta.get("channel") or ("Website" if order_row.get("source") == "web" else "POS"),
        "orderType": order_row.get("order_type") or "Bán lẻ",
        "paymentMethod": order_row.get("payment_method") or "Chuyển khoản",
        "date": order_row.get("order_date_label") or "",
        "status": order_row["status"],
        "total": int(float(order_row.get("total") or 0)),
        "buildPhotos": photos,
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
    serial_rows = fetch_all(
        cn,
        "SELECT serial_number FROM serials WHERE branch_id = %s AND order_id = %s ORDER BY serial_number ASC",
        (branch_id, oid),
    )
    return _format_order_dict(order_row, items_rows, branch_id), [r["serial_number"] for r in serial_rows]


def _assign_serials_in_tx(
    cn,
    branch_id: int,
    order_id: str,
    sku_qty_warranty: List[Tuple[str, int, int]],
    sold_date: str,
) -> List[str]:
    assigned_all: List[str] = []
    for sku, qty, warranty_months in sku_qty_warranty:
        existing_rows = fetch_all(
            cn,
            "SELECT serial_number FROM serials WHERE branch_id = %s AND order_id = %s AND sku = %s AND status <> 'TrongKho' ORDER BY serial_number ASC",
            (branch_id, order_id, sku),
        )
        assigned_all.extend(r["serial_number"] for r in existing_rows)
        needed = max(0, int(qty) - len(existing_rows))
        if needed <= 0:
            continue
        warranty_end = _calc_warranty_end(warranty_months)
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
                SET status = 'DaBan', order_id = %s, sold_date = %s, warranty_end = %s
                WHERE branch_id = %s AND serial_number = %s
                """,
                (order_id, sold_date, warranty_end, branch_id, sn),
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
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                VALUES (%s, %s, %s, 'DaBan', NULL, %s, %s, %s)
                """,
                (branch_id, sn, sku, order_id, sold_date, warranty_end),
            )
            assigned_all.append(sn)
    return assigned_all


def _fetch_products_map(cn, skus: List[str]) -> Dict[str, Dict[str, Any]]:
    if not skus:
        return {}
    rows = fetch_all(
        cn,
        "SELECT sku, name, price, warranty FROM products WHERE sku = ANY(%s)",
        (skus,),
    )
    return {r["sku"]: r for r in rows}


def _compensate_branch_debits(debits: List[Tuple[int, str, int]], order_id: str, reason: str) -> None:
    by_branch: Dict[int, Dict[str, int]] = {}
    for bid, sku, qty in debits:
        if qty > 0:
            bmap = by_branch.setdefault(bid, {})
            bmap[sku] = bmap.get(sku, 0) + qty
    for bid in sorted(by_branch.keys()):
        try:
            with connect_branch(bid) as ccn:
                for sku in sorted(by_branch[bid].keys()):
                    restore_qty = by_branch[bid][sku]
                    execute(
                        ccn,
                        """
                        INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                        VALUES (%s, %s, %s, NOW())
                        ON CONFLICT (branch_id, sku) DO UPDATE SET
                          qty = branch_inventory.qty + EXCLUDED.qty,
                          updated_at = NOW()
                        """,
                        (bid, sku, restore_qty),
                    )
                    execute(
                        ccn,
                        """
                        INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                        VALUES (%s, 'branch_inventory', %s, 'SP_COMPENSATE_STOCK', %s::jsonb)
                        """,
                        (bid, sku, json.dumps({"qty": restore_qty, "order_id": order_id, "reason": reason})),
                    )
        except Exception as exc:
            print(f"[TechCore Compensation Warning] Failed to restore CN{bid} for {order_id}: {exc}")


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
) -> Dict[str, Any]:
    branch_id = _resolve_branch_id(branch)
    branch_code = BRANCH_ID_TO_CODE[branch_id]
    sorted_skus, grouped_qty, fallback_prices, fallback_names = _normalize_sale_items(items)
    allowed_statuses = {"Hoàn thành", "Chờ xác nhận", "Đang lắp ráp", "Đang giao 2h"}
    order_status = status if status in allowed_statuses else "Hoàn thành"
    req_id = str(client_request_id or "").strip() or None
    if req_id and len(req_id) > 80:
        raise ServiceError("Mã yêu cầu (clientRequestId) quá dài (tối đa 80 ký tự).", 400)

    resolved_cid, resolved_name, resolved_phone = _resolve_or_create_customer(
        branch_id=branch_id,
        customer_id=customer_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        customer_email=customer_email,
        customer_tier=customer_tier,
    )

    now_lbl = _now_label()
    sold_lbl = _today_label()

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
                    return {"ok": True, "idempotent": True, "order": ord_dict, "serials": sns}

            prod_map = _fetch_products_map(cn, sorted_skus)
            seq_val = fetch_one(cn, "SELECT nextval('seq_order_id') AS v")["v"]
            order_id = f"DH-CN{branch_id}-{int(seq_val):06d}"

            # Lock & decrement in stable sorted SKU order via sp_xuat_kho_ban_hang
            for sku in sorted_skus:
                execute(cn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (branch_id, sku, grouped_qty[sku], order_id))

            item_rows_data = []
            total = 0
            sku_qty_warranty: List[Tuple[str, int, int]] = []
            for sku in sorted_skus:
                qty = grouped_qty[sku]
                p = prod_map.get(sku) or {}
                unit_price = int(float(p["price"])) if p.get("price") is not None else fallback_prices.get(sku, 0)
                prod_name = p.get("name") or fallback_names.get(sku) or sku
                warranty_m = int(p.get("warranty") or 36)
                total += unit_price * qty
                snap = {
                    "sku": sku,
                    "name": prod_name,
                    "unit_price": unit_price,
                    "allocations": [{"branch": branch_code, "branch_id": branch_id, "qty": qty}],
                }
                item_rows_data.append((sku, qty, unit_price, snap))
                sku_qty_warranty.append((sku, qty, warranty_m))

            execute(
                cn,
                """
                INSERT INTO orders (
                    branch_id, order_id, customer_id, customer_name, phone, address,
                    staff_id, order_type, payment_method, order_date_label, status,
                    total, source, order_metadata, build_photos, client_request_id
                )
                VALUES (%s, %s, %s, %s, %s, '', %s, %s, %s, %s, %s, %s, 'pos', %s::jsonb, '[]'::jsonb, %s)
                """,
                (
                    branch_id, order_id, resolved_cid, resolved_name, resolved_phone,
                    staff_id or "NV-02", order_type or "Bán lẻ", payment_method or "Chuyển khoản",
                    now_lbl, order_status, total, json.dumps({"channel": "POS"}), req_id,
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

            assigned_serials = _assign_serials_in_tx(cn, branch_id, order_id, sku_qty_warranty, sold_lbl)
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

    _sync_customer_tiers_from_shards()
    return {"ok": True, "idempotent": False, "order": order_dict, "serials": assigned_serials}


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
) -> Dict[str, Any]:
    primary_branch_id = _resolve_branch_id(branch)
    primary_code = BRANCH_ID_TO_CODE[primary_branch_id]
    sorted_skus, grouped_qty, fallback_prices, fallback_names = _normalize_sale_items(items)
    req_id = str(client_request_id or "").strip() or None
    if req_id and len(req_id) > 80:
        raise ServiceError("Mã yêu cầu (clientRequestId) quá dài (tối đa 80 ký tự).", 400)

    resolved_cid, resolved_name, resolved_phone = _resolve_or_create_customer(
        branch_id=primary_branch_id,
        customer_id=customer_id,
        customer_name=customer_name,
        customer_phone=phone,
        customer_email=email,
        customer_address=raw_address or address,
        customer_tier="Thành viên",
    )

    now_lbl = _now_label()
    promo_norm = str(promo_code or "").strip().upper()
    inproc_lock = _get_request_lock(f"web:{primary_branch_id}:{req_id}") if req_id else None

    def _run_web_checkout() -> Dict[str, Any]:
        committed_debits: List[Tuple[int, str, int]] = []
        allocations: Dict[str, List[Dict[str, Any]]] = {sku: [] for sku in sorted_skus}
        remaining: Dict[str, int] = dict(grouped_qty)
        order_id = ""
        prod_map: Dict[str, Dict[str, Any]] = {}
        subtotal = 0
        shipping = 0
        discount = 0
        total = 0
        need_cross_branch = False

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

                prod_map = _fetch_products_map(cn, sorted_skus)
                for sku in sorted_skus:
                    p = prod_map.get(sku) or {}
                    up = int(float(p["price"])) if p.get("price") is not None else fallback_prices.get(sku, 0)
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

                    meta = {"channel": "Website", "promoCode": promo_norm, "discount": discount, "shipping": shipping}
                    execute(
                        cn,
                        """
                        INSERT INTO orders (
                            branch_id, order_id, customer_id, customer_name, phone, address,
                            staff_id, order_type, payment_method, order_date_label, status,
                            total, source, order_metadata, build_photos, client_request_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, NULL, 'Website', %s, %s, 'Chờ xác nhận', %s, 'web', %s::jsonb, '[]'::jsonb, %s)
                        """,
                        (
                            primary_branch_id, order_id, resolved_cid, resolved_name, resolved_phone,
                            address, payment_method or "COD", now_lbl, total, json.dumps(meta), req_id,
                        ),
                    )
                    for sku in sorted_skus:
                        p = prod_map.get(sku) or {}
                        up = int(float(p["price"])) if p.get("price") is not None else fallback_prices.get(sku, 0)
                        pname = p.get("name") or fallback_names.get(sku) or sku
                        snap = {"sku": sku, "name": pname, "unit_price": up, "allocations": allocations[sku]}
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
                    for sku in sorted_skus:
                        take = min(avail_primary[sku], remaining[sku])
                        if take > 0:
                            execute(cn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (primary_branch_id, sku, take, order_id))
                            primary_takes.append((sku, take))
            if need_cross_branch:
                for sku, take in primary_takes:
                    committed_debits.append((primary_branch_id, sku, take))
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
                                branch_takes.append((sku, take))
                except psycopg2.OperationalError:
                    # Secondary branch offline; check if remaining branches can cover or fail & compensate below
                    continue
                for sku, take in branch_takes:
                    committed_debits.append((ob.branch_id, sku, take))
                    allocations[sku].append({"branch": ob.code_id, "branch_id": ob.branch_id, "qty": take})
                    remaining[sku] -= take

            short_skus = [s for s in sorted_skus if remaining[s] > 0]
            if short_skus:
                s0 = short_skus[0]
                pname = (prod_map.get(s0) or {}).get("name") or fallback_names.get(s0) or s0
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
                        _compensate_branch_debits(committed_debits, order_id, "duplicate_client_request_id")
                        ord_dict, _ = _load_order_with_details(cn, primary_branch_id, existing)
                        return {"ok": True, "idempotent": True, "order": ord_dict}

                meta = {
                    "channel": "Website",
                    "promoCode": promo_norm,
                    "discount": discount,
                    "shipping": shipping,
                    "crossBranch": True,
                }
                execute(
                    cn,
                    """
                    INSERT INTO orders (
                        branch_id, order_id, customer_id, customer_name, phone, address,
                        staff_id, order_type, payment_method, order_date_label, status,
                        total, source, order_metadata, build_photos, client_request_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, NULL, 'Website', %s, %s, 'Chờ xác nhận', %s, 'web', %s::jsonb, '[]'::jsonb, %s)
                    """,
                    (
                        primary_branch_id, order_id, resolved_cid, resolved_name, resolved_phone,
                        address, payment_method or "COD", now_lbl, total, json.dumps(meta), req_id,
                    ),
                )
                for sku in sorted_skus:
                    p = prod_map.get(sku) or {}
                    up = int(float(p["price"])) if p.get("price") is not None else fallback_prices.get(sku, 0)
                    pname = p.get("name") or fallback_names.get(sku) or sku
                    snap = {"sku": sku, "name": pname, "unit_price": up, "allocations": allocations[sku]}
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
        except Exception as exc:
            _compensate_branch_debits(committed_debits, order_id, str(exc))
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

    _sync_customer_tiers_from_shards()
    updated_customer = None
    if resolved_cid:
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
) -> Dict[str, Any]:
    allowed = {"Chờ xác nhận", "Đang lắp ráp", "Đang giao 2h", "Hoàn thành"}
    if next_status not in allowed:
        raise ServiceError(f"Trạng thái đơn hàng không hợp lệ: {next_status}", 400)
    branch_id = _locate_order_shard(order_id, branch)
    sold_lbl = _today_label()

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
        prod_map = _fetch_products_map(cn, [r["sku"] for r in items_rows])
        sku_qty_warranty = [
            (r["sku"], int(r["qty"]), int((prod_map.get(r["sku"]) or {}).get("warranty") or 36))
            for r in items_rows
        ]
        assigned_serials = _assign_serials_in_tx(cn, branch_id, order_id, sku_qty_warranty, sold_lbl)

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


def cancel_order(order_id: str, branch: Optional[str] = None) -> Dict[str, Any]:
    primary_branch_id = _locate_order_shard(order_id, branch)
    remote_restores: Dict[int, Dict[str, int]] = {}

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
                            bmap = remote_restores.setdefault(abid, {})
                            bmap[it["sku"]] = bmap.get(it["sku"], 0) + aqty

            # sp_hoan_kho_huy_don locks the order row FOR UPDATE, rejects already-cancelled or completed orders,
            # restores primary_branch_id's recorded allocation, frees DaBan serials, and marks status = 'Đã hủy'.
            execute(cn, "CALL sp_hoan_kho_huy_don(%s, %s)", (primary_branch_id, order_id))
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    # Restore any cross-branch allocations recorded on the order items
    for rbid in sorted(remote_restores.keys()):
        with connect_branch(rbid) as rcn:
            for sku in sorted(remote_restores[rbid].keys()):
                qty = remote_restores[rbid][sku]
                execute(
                    rcn,
                    """
                    INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (branch_id, sku) DO UPDATE SET
                      qty = branch_inventory.qty + EXCLUDED.qty,
                      updated_at = NOW()
                    """,
                    (rbid, sku, qty),
                )
                execute(
                    rcn,
                    """
                    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                    VALUES (%s, 'branch_inventory', %s, 'SP_CANCEL_ORDER_REMOTE', %s::jsonb)
                    """,
                    (rbid, sku, json.dumps({"qty": qty, "order_id": order_id})),
                )
            execute(
                rcn,
                """
                UPDATE serials
                SET status = 'TrongKho', order_id = NULL, sold_date = NULL, warranty_end = NULL
                WHERE branch_id = %s AND order_id = %s AND status = 'DaBan'
                """,
                (rbid, order_id),
            )

    _sync_customer_tiers_from_shards()
    return {
        "ok": True,
        "orderId": order_id,
        "branch": BRANCH_ID_TO_CODE[primary_branch_id],
        "status": "Đã hủy",
    }


def update_order_photos(order_id: str, build_photos: List[str], branch: Optional[str] = None) -> Dict[str, Any]:
    branch_id = _locate_order_shard(order_id, branch)
    photos = [str(u) for u in (build_photos or []) if u][:6]
    with connect_branch(branch_id) as cn:
        execute(
            cn,
            "UPDATE orders SET build_photos = %s::jsonb WHERE branch_id = %s AND order_id = %s",
            (json.dumps(photos), branch_id, order_id),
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
                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                VALUES (%s, %s, %s, 'TrongKho', %s, NULL, NULL, NULL)
                """,
                (branch_id, sn, sku_clean, po_id),
            )
            created_serials.append(sn)

        po_items = [{"sku": sku_clean, "qty": qty_int, "cost": cost_val}]
        execute(
            cn,
            """
            INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (branch_id, po_id, supplier_id, staff_id or "NV-01", now_lbl, note or "Nhập bổ sung kho", json.dumps(po_items)),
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


def create_stock_transfer(
    from_branch: str,
    to_branch: str,
    sku: str,
    qty: int,
    init_status: str = "Đang vận chuyển",
) -> Dict[str, Any]:
    from_id = _resolve_branch_id(from_branch)
    to_id = _resolve_branch_id(to_branch)
    if from_id == to_id:
        raise ServiceError("Chi nhánh xuất và nhận phải khác nhau!", 400)
    sku_clean = str(sku or "").strip()
    if not sku_clean:
        raise ServiceError("Thiếu mã SKU điều chuyển.", 400)
    qty_int = int(qty or 0)
    if qty_int <= 0:
        raise ServiceError("Số lượng điều chuyển phải lớn hơn 0.", 400)
    status_val = "Đã nhập kho" if init_status == "Đã nhập kho" else "Đang vận chuyển"

    try:
        with connect_hq() as hq:
            seq_val = fetch_one(hq, "SELECT nextval('seq_transfer_id') AS v")["v"]
            transfer_id = f"DC-CN{from_id}-{int(seq_val):06d}"
    except Exception as exc:
        raise ServiceError("pg-hq đang ngoại tuyến, không thể tạo phiếu điều chuyển liên chi nhánh.", 503) from exc

    moved_serial_rows: List[Dict[str, Any]] = []
    # Step 1: atomically decrement source shard & mark/detach serials
    try:
        with connect_branch(from_id) as fcn:
            execute(fcn, "CALL sp_xuat_kho_ban_hang(%s, %s, %s, %s)", (from_id, sku_clean, qty_int, transfer_id))
            sr_rows = fetch_all(
                fcn,
                """
                SELECT serial_number, sku, purchase_id FROM serials
                WHERE branch_id = %s AND sku = %s AND status = 'TrongKho'
                ORDER BY serial_number ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (from_id, sku_clean, qty_int),
            )
            moved_serial_rows = sr_rows
            if sr_rows:
                sns = [r["serial_number"] for r in sr_rows]
                if status_val == "Đã nhập kho":
                    execute(fcn, "DELETE FROM serials WHERE branch_id = %s AND serial_number = ANY(%s)", (from_id, sns))
                else:
                    execute(fcn, "UPDATE serials SET status = 'DangChuyen' WHERE branch_id = %s AND serial_number = ANY(%s)", (from_id, sns))
    except psycopg2.Error as exc:
        raise ServiceError(_pg_err_msg(exc), 409) from exc

    dest_credited = False
    try:
        # Step 2: if immediate receive, credit destination shard
        if status_val == "Đã nhập kho":
            with connect_branch(to_id) as tcn:
                execute(
                    tcn,
                    """
                    INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (branch_id, sku) DO UPDATE SET
                      qty = branch_inventory.qty + EXCLUDED.qty,
                      updated_at = NOW()
                    """,
                    (to_id, sku_clean, qty_int),
                )
                for sr in moved_serial_rows:
                    execute(
                        tcn,
                        """
                        INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                        VALUES (%s, %s, %s, 'TrongKho', %s, NULL, NULL, NULL)
                        ON CONFLICT (branch_id, serial_number) DO UPDATE SET status = 'TrongKho'
                        """,
                        (to_id, sr["serial_number"], sr["sku"], sr.get("purchase_id")),
                    )
            dest_credited = True

        # Step 3: record transfer on pg-hq
        with connect_hq() as hq:
            execute(
                hq,
                "CALL sp_dieu_chuyen_kho(%s, %s, %s, %s, %s, %s, %s)",
                (transfer_id, from_id, to_id, sku_clean, qty_int, "Vừa xong", status_val),
            )
    except Exception as exc:
        # Compensate shards if a later step failed
        if dest_credited:
            try:
                with connect_branch(to_id) as tcn:
                    execute(
                        tcn,
                        "UPDATE branch_inventory SET qty = GREATEST(0, qty - %s), updated_at = NOW() WHERE branch_id = %s AND sku = %s",
                        (qty_int, to_id, sku_clean),
                    )
                    if moved_serial_rows:
                        execute(tcn, "DELETE FROM serials WHERE branch_id = %s AND serial_number = ANY(%s)", (to_id, [r["serial_number"] for r in moved_serial_rows]))
            except Exception:
                pass
        try:
            with connect_branch(from_id) as fcn:
                execute(
                    fcn,
                    """
                    INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (branch_id, sku) DO UPDATE SET qty = branch_inventory.qty + EXCLUDED.qty, updated_at = NOW()
                    """,
                    (from_id, sku_clean, qty_int),
                )
                for sr in moved_serial_rows:
                    execute(
                        fcn,
                        """
                        INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                        VALUES (%s, %s, %s, 'TrongKho', %s, NULL, NULL, NULL)
                        ON CONFLICT (branch_id, serial_number) DO UPDATE SET status = 'TrongKho'
                        """,
                        (from_id, sr["serial_number"], sr["sku"], sr.get("purchase_id")),
                    )
        except Exception:
            pass
        if isinstance(exc, ServiceError):
            raise
        raise ServiceError(_pg_err_msg(exc), 500) from exc

    return {
        "ok": True,
        "transfer": {
            "id": transfer_id,
            "from": BRANCH_ID_TO_CODE[from_id],
            "to": BRANCH_ID_TO_CODE[to_id],
            "sku": sku_clean,
            "qty": qty_int,
            "time": "Vừa xong",
            "status": status_val,
        },
    }


def receive_stock_transfer(transfer_id: str) -> Dict[str, Any]:
    with connect_hq() as hq:
        tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s FOR UPDATE", (transfer_id,))
        if not tr:
            raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)
        if tr["status"] != "Đang vận chuyển":
            raise ServiceError(f"Phiếu điều chuyển {transfer_id} đang ở trạng thái '{tr['status']}', không thể xác nhận nhận hàng.", 409)

        from_id = int(tr["from_branch_id"])
        to_id = int(tr["to_branch_id"])
        sku = tr["sku"]
        qty = int(tr["qty"])

        moved_serials: List[Dict[str, Any]] = []
        with connect_branch(from_id) as fcn:
            sr_rows = fetch_all(
                fcn,
                """
                SELECT serial_number, sku, purchase_id FROM serials
                WHERE branch_id = %s AND sku = %s AND status = 'DangChuyen'
                ORDER BY serial_number ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (from_id, sku, qty),
            )
            moved_serials = sr_rows
            if sr_rows:
                execute(fcn, "DELETE FROM serials WHERE branch_id = %s AND serial_number = ANY(%s)", (from_id, [r["serial_number"] for r in sr_rows]))

        try:
            with connect_branch(to_id) as tcn:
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
                for sr in moved_serials:
                    execute(
                        tcn,
                        """
                        INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                        VALUES (%s, %s, %s, 'TrongKho', %s, NULL, NULL, NULL)
                        ON CONFLICT (branch_id, serial_number) DO UPDATE SET status = 'TrongKho'
                        """,
                        (to_id, sr["serial_number"], sr["sku"], sr.get("purchase_id")),
                    )
                execute(
                    tcn,
                    """
                    INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                    VALUES (%s, 'branch_inventory', %s, 'SP_TRANSFER_RECEIVE', %s::jsonb)
                    """,
                    (to_id, sku, json.dumps({"transfer_id": transfer_id, "qty": qty})),
                )
        except Exception as exc:
            # Re-insert detached serials on source shard if destination failed
            if moved_serials:
                try:
                    with connect_branch(from_id) as fcn:
                        for sr in moved_serials:
                            execute(
                                fcn,
                                """
                                INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                                VALUES (%s, %s, %s, 'DangChuyen', %s, NULL, NULL, NULL)
                                ON CONFLICT (branch_id, serial_number) DO UPDATE SET status = 'DangChuyen'
                                """,
                                (from_id, sr["serial_number"], sr["sku"], sr.get("purchase_id")),
                            )
                except Exception:
                    pass
            raise ServiceError(f"Lỗi khi nhập kho đích: {_pg_err_msg(exc)}", 500) from exc

        execute(hq, "UPDATE transfers SET status = 'Đã nhập kho', updated_at = NOW() WHERE transfer_id = %s", (transfer_id,))

    return {
        "ok": True,
        "transfer": {
            "id": transfer_id,
            "from": BRANCH_ID_TO_CODE[from_id],
            "to": BRANCH_ID_TO_CODE[to_id],
            "sku": sku,
            "qty": qty,
            "time": tr.get("time_label") or "",
            "status": "Đã nhập kho",
        },
    }


def cancel_stock_transfer(transfer_id: str) -> Dict[str, Any]:
    with connect_hq() as hq:
        tr = fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s FOR UPDATE", (transfer_id,))
        if not tr:
            raise ServiceError(f"Không tìm thấy phiếu điều chuyển {transfer_id}.", 404)
        if tr["status"] != "Đang vận chuyển":
            raise ServiceError(f"Phiếu điều chuyển {transfer_id} đang ở trạng thái '{tr['status']}', không thể hủy.", 409)

        from_id = int(tr["from_branch_id"])
        to_id = int(tr["to_branch_id"])
        sku = tr["sku"]
        qty = int(tr["qty"])

        with connect_branch(from_id) as fcn:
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
                execute(
                    fcn,
                    "UPDATE serials SET status = 'TrongKho' WHERE branch_id = %s AND serial_number = ANY(%s)",
                    (from_id, [r["serial_number"] for r in sr_rows]),
                )
            execute(
                fcn,
                """
                INSERT INTO shard_audit_logs (branch_id, target_table, entity_id, action, detail)
                VALUES (%s, 'branch_inventory', %s, 'SP_TRANSFER_CANCEL', %s::jsonb)
                """,
                (from_id, sku, json.dumps({"transfer_id": transfer_id, "qty": qty})),
            )

        execute(hq, "UPDATE transfers SET status = 'Đã hủy', updated_at = NOW() WHERE transfer_id = %s", (transfer_id,))

    return {
        "ok": True,
        "transfer": {
            "id": transfer_id,
            "from": BRANCH_ID_TO_CODE[from_id],
            "to": BRANCH_ID_TO_CODE[to_id],
            "sku": sku,
            "qty": qty,
            "time": tr.get("time_label") or "",
            "status": "Đã hủy",
        },
    }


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

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                if fetch_one(cn, "SELECT 1 AS ok FROM serials WHERE UPPER(serial_number) = %s", (sn,)):
                    raise ServiceError(f"Mã Serial {sn} đã tồn tại!", 409)
        except ServiceError:
            raise
        except Exception:
            pass

    with connect_branch(branch_id) as cn:
        execute(
            cn,
            """
            INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
            VALUES (%s, %s, %s, 'TrongKho', NULL, NULL, NULL, NULL)
            """,
            (branch_id, sn, sku_clean),
        )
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


def delete_manual_serial(serial_number: str, branch: Optional[str] = None) -> Dict[str, Any]:
    sn = str(serial_number or "").strip().upper()
    candidates: List[int] = []
    if branch and str(branch).strip().upper() in CODE_TO_BRANCH_ID:
        candidates.append(CODE_TO_BRANCH_ID[str(branch).strip().upper()])
    for bn in BRANCH_NODES:
        if bn.branch_id not in candidates:
            candidates.append(bn.branch_id)

    for bid in candidates:
        with connect_branch(bid) as cn:
            row = fetch_one(cn, "SELECT serial_number, status FROM serials WHERE branch_id = %s AND UPPER(serial_number) = %s FOR UPDATE", (bid, sn))
            if row:
                if row["status"] != "TrongKho":
                    raise ServiceError(f"Chỉ có thể xóa Serial đang ở trạng thái TrongKho (hiện tại: {row['status']}).", 409)
                execute(cn, "DELETE FROM serials WHERE branch_id = %s AND serial_number = %s", (bid, row["serial_number"]))
                return {"ok": True, "serial": row["serial_number"]}

    raise ServiceError(f"Không tìm thấy Serial {sn}.", 404)



