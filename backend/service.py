import hashlib
import hmac
import json
import os
import re
import time
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from backend.config import (
    BRANCH_NODES,
    BRANCH_ID_TO_CODE,
    BRANCH_TO_REGION,
    CODE_TO_BRANCH_ID,
    REGION_TO_BRANCHES,
    ROLE_DEFAULT_TAB,
    normalize_region,
    normalize_role,
)
from backend.db import connect_hq, connect_branch, fetch_all, fetch_one, execute
from backend import seed_data
from backend.bootstrap import bootstrap_cluster
from backend.unstructured import cleanup_unstructured_for_entity

BASE_SKU_SET = {p["sku"] for p in seed_data.PRODUCTS}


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
        nodes.append({"node": "pg-hq", "role": "HQ Coordinator (Master & FDW)", "port": 55400, "online": False, "error": str(exc)})

    if hq_online:
        nodes.append({
            "node": "pg-hq",
            "role": "HQ Master + postgres_fdw",
            "branchId": 0,
            "branchCode": "HQ-MASTER",
            "port": 55400,
            "online": True,
            "counts": {"products": hq_products, "customers": hq_customers, "transfers": hq_transfers},
        })

    online_count = 1 if hq_online else 0
    for bn in BRANCH_NODES:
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
                    "port": bn.host_port,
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
                "port": bn.host_port,
                "online": False,
                "error": str(exc),
            })

    try:
        from backend.unstructured import get_unstructured_cluster_stats
        polyglot = get_unstructured_cluster_stats()
    except Exception:
        polyglot = {"mongodb": {"online": False}, "minio": {"online": False}, "dedup": {"uniqueObjects": 0, "totalReferences": 0, "savedDuplicates": 0}}

    extra_on = (1 if polyglot.get("mongodb", {}).get("online") else 0) + (1 if polyglot.get("minio", {}).get("online") else 0)
    return {
        "totalNodes": 6,
        "onlineNodes": online_count,
        "allEnginesTotal": 8,
        "allEnginesOnline": online_count + extra_on,
        "nodes": nodes,
        "replication": replication,
        "fdwPartitionsCount": len(fdw_partitions),
        "fdwPartitions": fdw_partitions,
        "polyglot": polyglot,
    }


def run_query_demo(mode: str, branch_id: int = 3) -> Dict[str, Any]:
    branch_id = max(1, min(5, int(branch_id or 3)))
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

    if mode == "fault_tolerance":
        shard_results = []
        online_shards = 0
        for bn in BRANCH_NODES:
            t0 = time.time()
            try:
                with connect_branch(bn.branch_id) as cn:
                    cnt = (fetch_one(cn, "SELECT COUNT(*) AS c FROM orders") or {}).get("c", 0)
                    inv = (fetch_one(cn, "SELECT COALESCE(SUM(qty), 0) AS s FROM branch_inventory") or {}).get("s", 0)
                    online_shards += 1
                    shard_results.append({
                        "node": bn.service,
                        "branch": bn.code_id,
                        "region": bn.region,
                        "status": "ONLINE (Autonomous Read/Write OK)",
                        "latencyMs": round((time.time() - t0) * 1000, 2),
                        "orders": int(cnt),
                        "inventoryUnits": int(inv),
                    })
            except Exception as exc:
                shard_results.append({
                    "node": bn.service,
                    "branch": bn.code_id,
                    "region": bn.region,
                    "status": f"DEGRADED / OFFLINE: {exc}",
                    "latencyMs": None,
                })
        return {
            "mode": "fault_tolerance",
            "sql": "-- Kiểm tra khả năng chịu lỗi cô lập từng Shard & Graceful Degradation\nSELECT inet_server_addr(), COUNT(*) FROM orders;",
            "onlineShards": online_shards,
            "totalShards": len(BRANCH_NODES),
            "message": f"Đang hoạt động độc lập {online_shards}/{len(BRANCH_NODES)} shard chi nhánh. Khi một shard ngắt kết nối, các chi nhánh còn lại vẫn giao dịch bình thường.",
            "rows": shard_results,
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


def get_bridge_state(staff_ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    role = normalize_role(staff_ctx.get("role")) if staff_ctx else "admin"
    allowed_branches = set(staff_ctx.get("allowedBranches") or [n.code_id for n in BRANCH_NODES]) if staff_ctx else {n.code_id for n in BRANCH_NODES}
    staff_region = (staff_ctx.get("region") or "ALL") if staff_ctx else "ALL"
    current_staff_id = (staff_ctx.get("id") or "") if staff_ctx else ""

    with connect_hq() as hq:
        branches_rows = fetch_all(hq, "SELECT * FROM branches ORDER BY branch_id")
        suppliers_rows = fetch_all(hq, "SELECT * FROM suppliers ORDER BY supplier_id")
        customers_rows = fetch_all(hq, "SELECT * FROM customers ORDER BY created_at DESC, customer_id")
        products_rows = fetch_all(hq, "SELECT * FROM products ORDER BY updated_at DESC")
        rbac_rows = fetch_all(hq, "SELECT * FROM rbac_perms ORDER BY perm_id")
        transfers_rows = fetch_all(hq, "SELECT * FROM transfers ORDER BY updated_at DESC, transfer_id DESC")

    branches = [
        {
            "id": r["code_id"],
            "code": r["branch_code"],
            "name": r["name"],
            "region": BRANCH_TO_REGION.get(r["code_id"], "NAM"),
            "address": r["address"],
            "manager": r["manager"],
            "staffCount": int(r["staff_count"]),
            "target": int(float(r["target"])),
            "status": r["status"],
            "hotline": r.get("hotline") or "028.3939.6868",
        }
        for r in branches_rows
    ]
    suppliers = (
        [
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
        if role == "admin"
        else []
    )

    def _infer_cust_region(r: Dict[str, Any]) -> str:
        if r.get("region") in ("BAC", "TRUNG", "NAM"):
            return r["region"]
        if r.get("branch_code") in BRANCH_TO_REGION:
            return BRANCH_TO_REGION[r["branch_code"]]
        addr = f"{r.get('province') or ''} {r.get('address') or ''}".lower()
        if any(k in addr for k in ("hà nội", "ha noi", "hải phòng", "quảng ninh", "bắc ninh", "thái nguyên")):
            return "BAC"
        if any(k in addr for k in ("đà nẵng", "da nang", "huế", "hue", "nha trang", "nghệ an", "khánh hòa")):
            return "TRUNG"
        return "NAM"

    all_customers = [
        {
            "id": r["customer_id"],
            "name": r["name"],
            "phone": r["phone"],
            "email": r.get("email") or "",
            "province": r.get("province") or "",
            "address": r.get("address") or "",
            "region": _infer_cust_region(r),
            "branch": r.get("branch_code") or "",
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
    transfers = (
        [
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
        if role == "admin"
        else []
    )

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

    with connect_hq() as hq:
        staff_acc_ids = {r["staff_id"] for r in fetch_all(hq, "SELECT staff_id FROM staff_accounts")}

    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                for row in fetch_all(cn, "SELECT sku, qty FROM branch_inventory"):
                    inv_row = inventory.setdefault(row["sku"], {n.code_id: 0 for n in BRANCH_NODES})
                    inv_row[bn.code_id] = int(row["qty"])

                for r in fetch_all(cn, "SELECT * FROM staff ORDER BY staff_id"):
                    r_role = normalize_role(r["rbac_role"])
                    if role != "admin" and r["staff_id"] != current_staff_id:
                        continue
                    staff.append({
                        "id": r["staff_id"],
                        "name": r["name"],
                        "email": r.get("email") or "",
                        "role": r.get("role_title") or "",
                        "rbacRole": r_role,
                        "region": "ALL" if r_role == "admin" else bn.region,
                        "branch": bn.code_id,
                        "shift": r.get("shift") or "Full-time",
                        "performance": r.get("performance") or "100% KPI",
                        "hasAccount": r["staff_id"] in staff_acc_ids,
                    })

                if role in ("admin", "nhan_vien") and (role == "admin" or bn.code_id in allowed_branches):
                    items_by_order: Dict[str, List[Dict[str, Any]]] = {}
                    for it in fetch_all(cn, "SELECT * FROM order_items"):
                        snap = _safe_json(it.get("item_snapshot"), {})
                        items_by_order.setdefault(it["order_id"], []).append({
                            "sku": it["sku"],
                            "qty": int(it["qty"]),
                            "price": int(float(it["unit_price"])),
                            "name": snap.get("name"),
                        })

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
                            "items": [{"sku": it["sku"], "qty": it["qty"], "price": it["price"]} for it in o_items],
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
                                    {"sku": it["sku"], "qty": it["qty"], "price": it["price"], "name": it.get("name") or it["sku"]}
                                    for it in o_items
                                ],
                            })

                if role == "admin":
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

                if role in ("admin", "ky_thuat_vien") or (role == "nhan_vien" and bn.code_id in allowed_branches):
                    allowed_order_ids = {o["id"] for o in orders if o["branch"] == bn.code_id}
                    for sr in fetch_all(cn, "SELECT * FROM serials ORDER BY serial_number DESC"):
                        if role == "nhan_vien" and sr.get("order_id") not in allowed_order_ids:
                            continue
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

                if role in ("admin", "ky_thuat_vien"):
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

    if role == "admin":
        customers = all_customers
    elif role == "nhan_vien":
        order_cust_ids = {o.get("customerId") for o in orders if o.get("customerId")}
        customers = [
            c for c in all_customers
            if c.get("region") == staff_region or c["id"] in order_cust_ids
        ]
    else:
        rma_cust_ids = {w.get("customerId") for w in warranties if w.get("customerId")}
        customers = [
            {"id": c["id"], "name": c["name"], "phone": c["phone"], "email": "", "province": "", "address": "", "region": c["region"], "branch": c["branch"], "tier": c["tier"]}
            for c in all_customers
            if c["id"] in rma_cust_ids
        ]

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
    }


def get_storefront_state() -> Dict[str, Any]:
    """Dữ liệu công khai tối thiểu cho trang bán hàng (không chứa dữ liệu nhân sự/nội bộ)."""
    full = get_bridge_state(staff_ctx=None)
    return {
        "clusterMode": full["clusterMode"],
        "offlineBranches": full["offlineBranches"],
        "branches": full["branches"],
        "inventory": full["inventory"],
        "webOrders": full["webOrders"],
        "customProducts": full["customProducts"],
        "deletedSkus": full["deletedSkus"],
        "productMedia": full["productMedia"],
        "productEdits": full["productEdits"],
        "orderBuildPhotos": full["orderBuildPhotos"],
    }


def storefront_checkout(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Xử lý đồng bộ đơn đặt hàng từ Website Storefront (không cấp quyền chỉnh sửa danh mục/nhân sự)."""
    safe_payload = {
        "customers": payload.get("customers") if isinstance(payload.get("customers"), list) else [],
        "webOrders": payload.get("webOrders") if isinstance(payload.get("webOrders"), list) else [],
        "inventory": payload.get("inventory") if isinstance(payload.get("inventory"), dict) else None,
        "orderBuildPhotos": payload.get("orderBuildPhotos") if isinstance(payload.get("orderBuildPhotos"), dict) else {},
    }
    return sync_bridge_state(safe_payload, staff_ctx=None)


def _validate_bridge_sync_rbac(payload: Dict[str, Any], staff_ctx: Dict[str, Any], hq) -> None:
    role = normalize_role(staff_ctx.get("role"))
    if role == "admin":
        return

    allowed_branches = set(staff_ctx.get("allowedBranches") or [])
    existing_prods = {r["sku"]: r for r in fetch_all(hq, "SELECT sku, price, old_price, is_deleted FROM products")}
    already_deleted = {sku for sku, row in existing_prods.items() if row.get("is_deleted")}
    incoming_deleted = set(payload.get("deletedSkus") or [])
    if incoming_deleted - already_deleted:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xóa sản phẩm khỏi hệ thống.")

    if role == "nhan_vien":
        if payload.get("warranties"):
            raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền tạo hoặc chỉnh sửa phiếu bảo hành.")
        if payload.get("suppliers") or payload.get("transfers") or payload.get("purchaseOrders"):
            raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền quản lý NCC, nhập kho hoặc điều chuyển.")

        for cp in (payload.get("customProducts") or []):
            sku = cp.get("sku")
            if sku and sku not in existing_prods:
                raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền thêm sản phẩm mới.")

        for sku, ed in (payload.get("productEdits") or {}).items():
            base = existing_prods.get(sku)
            if not base:
                raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền thêm sản phẩm mới.")
            if ed.get("price") is not None and int(float(ed["price"])) != int(float(base["price"])):
                raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền sửa giá bán sản phẩm.")

        incoming_orders = payload.get("orders") if isinstance(payload.get("orders"), list) else []
        incoming_web = payload.get("webOrders") if isinstance(payload.get("webOrders"), list) else []
        for o in incoming_orders + incoming_web:
            br = str(o.get("branch") or "").upper()
            if br and br not in allowed_branches:
                raise HTTPException(
                    status_code=403,
                    detail=f"Nhân viên khu vực {staff_ctx.get('region')} không được thao tác đơn hàng tại chi nhánh {br}.",
                )

        # Kiểm tra không được xóa đơn hàng đã có trong các chi nhánh thuộc quyền
        if isinstance(payload.get("orders"), list):
            incoming_ids = {o.get("id") for o in incoming_orders if o.get("id")}
            for bn in BRANCH_NODES:
                if bn.code_id in allowed_branches:
                    try:
                        with connect_branch(bn.branch_id) as cn:
                            db_oids = {r["order_id"] for r in fetch_all(cn, "SELECT order_id FROM orders")}
                            if db_oids - incoming_ids:
                                raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền xóa đơn hàng.")
                    except HTTPException:
                        raise
                    except Exception:
                        pass

    elif role == "ky_thuat_vien":
        if payload.get("orders") or payload.get("webOrders"):
            raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền tạo, sửa hoặc hủy đơn hàng.")
        if payload.get("suppliers") or payload.get("transfers") or payload.get("purchaseOrders"):
            raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền thao tác NCC hoặc điều chuyển kho.")

        for cp in (payload.get("customProducts") or []):
            sku = cp.get("sku")
            if not sku or sku not in existing_prods:
                raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền thêm hoặc xóa sản phẩm mới.")
            base = existing_prods[sku]
            if cp.get("price") is not None and int(float(cp["price"])) != int(float(base["price"])):
                raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền sửa giá bán sản phẩm.")

        for sku, ed in (payload.get("productEdits") or {}).items():
            base = existing_prods.get(sku)
            if not base:
                raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền thêm sản phẩm mới.")
            if ed.get("price") is not None and int(float(ed["price"])) != int(float(base["price"])):
                raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền sửa giá bán sản phẩm.")
            if "oldPrice" in ed:
                base_old = (int(float(base["old_price"])) or None) if base.get("old_price") is not None else None
                ed_old = (int(float(ed["oldPrice"])) or None) if ed.get("oldPrice") is not None else None
                if ed_old != base_old:
                    raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền sửa giá niêm yết sản phẩm.")


def sync_bridge_state(payload: Dict[str, Any], staff_ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Synchronizes frontend state changes directly into the 6-node PostgreSQL cluster:
    - Enforces RBAC role & region constraints when staff_ctx is provided.
    - Global catalogs/customers/suppliers/branches/rbac/transfers -> pg-hq (Logical Replication -> pg-cn1..5)
    - Sharded transactional/branch data -> routed to pg-cn1..5
    """
    offline_branches: List[str] = []
    role = normalize_role(staff_ctx.get("role")) if staff_ctx else "admin"
    allowed_branches = set(staff_ctx.get("allowedBranches") or [n.code_id for n in BRANCH_NODES]) if staff_ctx else {n.code_id for n in BRANCH_NODES}
    staff_region = (staff_ctx.get("region") or "ALL") if staff_ctx else "ALL"

    with connect_hq() as hq:
        if staff_ctx is not None:
            _validate_bridge_sync_rbac(payload, staff_ctx, hq)

        # 1. Branches (Admin only)
        if role == "admin" and isinstance(payload.get("branches"), list):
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

        # 2. Customers (Admin full sync; nhan_vien upsert within region only; storefront upsert for order)
        if role in ("admin", "nhan_vien") and isinstance(payload.get("customers"), list):
            cust_list = payload["customers"]
            keep_ids = [c["id"] for c in cust_list if c.get("id")]
            for c in cust_list:
                c_branch = c.get("branch") or ""
                c_region = c.get("region") or (staff_region if role == "nhan_vien" and staff_region != "ALL" else normalize_region("", c_branch))
                execute(
                    hq,
                    """
                    INSERT INTO customers (customer_id, name, phone, email, province, address, region, branch_code, tier)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (customer_id) DO UPDATE SET
                      name = EXCLUDED.name, phone = EXCLUDED.phone, email = EXCLUDED.email,
                      province = CASE WHEN COALESCE(EXCLUDED.province, '') <> '' THEN EXCLUDED.province ELSE customers.province END,
                      address = CASE WHEN COALESCE(EXCLUDED.address, '') <> '' THEN EXCLUDED.address ELSE customers.address END,
                      region = CASE WHEN COALESCE(EXCLUDED.region, '') <> '' THEN EXCLUDED.region ELSE customers.region END,
                      branch_code = CASE WHEN COALESCE(EXCLUDED.branch_code, '') <> '' THEN EXCLUDED.branch_code ELSE customers.branch_code END,
                      tier = EXCLUDED.tier
                    """,
                    (c["id"], c["name"], c["phone"], c.get("email", ""), c.get("province", ""), c.get("address", ""), c_region, c_branch, c.get("tier", "Thành viên")),
                )
            if role == "admin" and isinstance(payload.get("orders"), list) and keep_ids:
                execute(hq, "DELETE FROM customers WHERE NOT (customer_id = ANY(%s))", (keep_ids,))

        # 3. Suppliers (Admin only)
        if role == "admin" and isinstance(payload.get("suppliers"), list):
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

        # 4. Products (Admin: full CRUD; ky_thuat_vien: only media + technical specs, price/old_price/is_deleted locked)
        deleted_skus = set(payload.get("deletedSkus") or []) if role == "admin" else set()
        edits = payload.get("productEdits") or {}
        media_map = payload.get("productMedia") or {}
        custom_map = {p["sku"]: p for p in (payload.get("customProducts") or []) if p.get("sku")}

        if role == "admin":
            for sku in deleted_skus:
                execute(hq, "UPDATE products SET is_deleted = TRUE, updated_at = NOW() WHERE sku = %s", (sku,))
                cleanup_unstructured_for_entity("product", sku)

        if role in ("admin", "ky_thuat_vien"):
            existing_rows = {r["sku"]: r for r in fetch_all(hq, "SELECT * FROM products")}
            touched_skus = (set(custom_map.keys()) | set(edits.keys()) | set(media_map.keys())) - deleted_skus
            for sku in touched_skus:
                base = existing_rows.get(sku) or {}
                if role == "ky_thuat_vien" and not base:
                    continue
                cp = custom_map.get(sku) or {}
                ed = edits.get(sku) or {}
                md = media_map.get(sku) or {}
                old_specs = _safe_json(base.get("specifications"), {})
                old_media = _safe_json(base.get("media"), {})

                name = ed.get("name") or cp.get("name") or base.get("name") or sku
                category = ed.get("category") or cp.get("category") or base.get("category") or "Linh kiện"
                brand = ed.get("brand") or cp.get("brand") or base.get("brand") or "TechToYou"
                if role == "ky_thuat_vien":
                    price = float(base.get("price") or 0)
                    old_price = base.get("old_price")
                else:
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

        # 5. RBAC Matrix (Admin only)
        if role == "admin" and isinstance(payload.get("rbacPerms"), list):
            for rp in payload["rbacPerms"]:
                execute(
                    hq,
                    "UPDATE rbac_perms SET sales_allowed = %s, tech_allowed = %s WHERE perm_id = %s",
                    (bool(rp.get("sales")), bool(rp.get("tech")), rp["id"]),
                )

        # 6. Transfers Coordinator (Admin only)
        if role == "admin" and isinstance(payload.get("transfers"), list):
            t_list = payload["transfers"]
            keep_t = [t["id"] for t in t_list if t.get("id")]
            for t in t_list:
                from_id = CODE_TO_BRANCH_ID.get(t["from"], 1)
                to_id = CODE_TO_BRANCH_ID.get(t["to"], 2)
                execute(
                    hq,
                    """
                    INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, time_label, status, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (transfer_id) DO UPDATE SET status = EXCLUDED.status, updated_at = NOW()
                    """,
                    (t["id"], from_id, to_id, t["sku"], int(t["qty"]), t.get("time", ""), t["status"]),
                )
            if keep_t:
                execute(hq, "DELETE FROM transfers WHERE NOT (transfer_id = ANY(%s))", (keep_t,))

        # 6b. Sync Staff Account metadata (Admin only, while HQ conn is open)
        if role == "admin" and isinstance(payload.get("staff"), list):
            s_roles = payload.get("staffRoles") or {}
            for s in payload["staff"]:
                sid = s.get("id")
                if not sid:
                    continue
                role_val = normalize_role(s_roles.get(sid, s.get("rbacRole", "nhan_vien")))
                br_code = str(s.get("branch") or "HCM01").upper()
                reg_val = "ALL" if role_val == "admin" else BRANCH_TO_REGION.get(br_code, "NAM")
                execute(
                    hq,
                    """
                    UPDATE staff_accounts
                    SET rbac_role = %s,
                        region = %s,
                        branch_code = %s,
                        full_name = %s,
                        updated_at = NOW()
                    WHERE staff_id = %s
                    """,
                    (role_val, reg_val, br_code, s.get("name") or sid, sid),
                )

    # 7. Distribute Sharded Tables to each Branch Node pg-cn1..pg-cn5
    has_full_orders = isinstance(payload.get("orders"), list)
    inv_map = payload.get("inventory") or {}
    staff_list = payload.get("staff") if isinstance(payload.get("staff"), list) else None
    staff_roles = payload.get("staffRoles") or {}
    orders_list = payload.get("orders") if has_full_orders else None
    web_orders_list = payload.get("webOrders") if isinstance(payload.get("webOrders"), list) else None
    po_list = payload.get("purchaseOrders") if isinstance(payload.get("purchaseOrders"), list) else None
    serials_list = payload.get("serials") if isinstance(payload.get("serials"), list) else None
    warranties_list = payload.get("warranties") if isinstance(payload.get("warranties"), list) else None
    order_photos_map = payload.get("orderBuildPhotos") or {}
    cust_by_id = {c["id"]: c for c in (payload.get("customers") or []) if c.get("id")}
    web_by_id = {wo["id"]: wo for wo in (web_orders_list or []) if wo.get("id")}

    for bn in BRANCH_NODES:
        if role == "nhan_vien" and bn.code_id not in allowed_branches:
            continue
        try:
            with connect_branch(bn.branch_id) as cn:
                # 7a. Inventory shard
                if role in ("admin", "nhan_vien", "ky_thuat_vien") and isinstance(payload.get("inventory"), dict):
                    for sku, row in inv_map.items():
                        if isinstance(row, dict) and bn.code_id in row:
                            qty = max(0, int(row[bn.code_id]))
                            execute(
                                cn,
                                """
                                INSERT INTO branch_inventory (branch_id, sku, qty, updated_at)
                                VALUES (%s, %s, %s, NOW())
                                ON CONFLICT (branch_id, sku) DO UPDATE SET qty = EXCLUDED.qty, updated_at = NOW()
                                """,
                                (bn.branch_id, sku, qty),
                            )
                    if role == "admin":
                        for d_sku in deleted_skus:
                            execute(cn, "DELETE FROM branch_inventory WHERE branch_id = %s AND sku = %s", (bn.branch_id, d_sku))

                # 7b. Staff shard (Admin only)
                if role == "admin" and staff_list is not None:
                    branch_staff = [s for s in staff_list if s.get("branch") == bn.code_id]
                    keep_s = [s["id"] for s in branch_staff if s.get("id")]
                    for s in branch_staff:
                        role_val = normalize_role(staff_roles.get(s["id"], s.get("rbacRole", "nhan_vien")))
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

                # 7c. Orders shard (Admin + nhan_vien in allowed branches)
                if role in ("admin", "nhan_vien") and orders_list is not None:
                    branch_orders = [o for o in orders_list if o.get("branch") == bn.code_id]
                    keep_o = [o["id"] for o in branch_orders if o.get("id")]
                    for o in branch_orders:
                        oid = o["id"]
                        wo = web_by_id.get(oid) or {}
                        cust = cust_by_id.get(o.get("customerId")) or {}
                        items = o.get("items") or []
                        total = sum(int(it.get("qty", 1)) * float(it.get("price", 0)) for it in items)
                        is_web = (o.get("channel") == "Website" or o.get("orderType") == "Website" or str(oid).startswith("DH-WEB"))
                        source = "web" if is_web else "pos"
                        photos = o.get("buildPhotos") if isinstance(o.get("buildPhotos"), list) and o.get("buildPhotos") else order_photos_map.get(oid, [])
                        meta = {"channel": o.get("channel") or ("Website" if is_web else "POS")}
                        execute(
                            cn,
                            """
                            INSERT INTO orders (branch_id, order_id, customer_id, customer_name, phone, address, staff_id, order_type, payment_method, order_date_label, status, total, source, order_metadata, build_photos)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                            ON CONFLICT (branch_id, order_id) DO UPDATE SET
                              status = EXCLUDED.status, staff_id = EXCLUDED.staff_id, total = EXCLUDED.total,
                              build_photos = EXCLUDED.build_photos, order_metadata = EXCLUDED.order_metadata
                            """,
                            (
                                bn.branch_id, oid, o.get("customerId"),
                                wo.get("customerName") or cust.get("name") or "",
                                wo.get("phone") or cust.get("phone") or "",
                                o.get("address") or wo.get("address") or "",
                                o.get("staffId"), o.get("orderType") or "Bán lẻ",
                                o.get("paymentMethod") or "Chuyển khoản",
                                o.get("date") or "", o.get("status") or "Chờ xác nhận",
                                total, source, json.dumps(meta), json.dumps(photos),
                            ),
                        )
                        for it in items:
                            snap = {"sku": it["sku"], "unit_price": it.get("price", 0)}
                            if wo:
                                match_wo_it = next((wi for wi in (wo.get("items") or []) if wi.get("sku") == it["sku"]), None)
                                if match_wo_it and match_wo_it.get("name"):
                                    snap["name"] = match_wo_it["name"]
                            execute(
                                cn,
                                """
                                INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                                VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                                ON CONFLICT (branch_id, order_id, sku) DO UPDATE SET qty = EXCLUDED.qty, unit_price = EXCLUDED.unit_price
                                """,
                                (bn.branch_id, oid, it["sku"], int(it.get("qty", 1)), float(it.get("price", 0)), json.dumps(snap)),
                            )
                    if role == "admin" and keep_o:
                        execute(cn, "DELETE FROM orders WHERE branch_id = %s AND NOT (order_id = ANY(%s))", (bn.branch_id, keep_o))
                elif role in ("admin", "nhan_vien") and web_orders_list is not None:
                    # Upsert Storefront checkout webOrders directly into their target branch shard!
                    for wo in [w for w in web_orders_list if w.get("branch") == bn.code_id]:
                        oid = wo["id"]
                        items = wo.get("items") or []
                        total = float(wo.get("total") if wo.get("total") is not None else sum(int(i.get("qty", 1)) * float(i.get("price", 0)) for i in items))
                        photos = wo.get("buildPhotos") or order_photos_map.get(oid) or []
                        execute(
                            cn,
                            """
                            INSERT INTO orders (branch_id, order_id, customer_id, customer_name, phone, address, staff_id, order_type, payment_method, order_date_label, status, total, source, order_metadata, build_photos)
                            VALUES (%s, %s, %s, %s, %s, %s, NULL, 'Website', %s, %s, %s, %s, 'web', '{"channel":"Website"}'::jsonb, %s::jsonb)
                            ON CONFLICT (branch_id, order_id) DO UPDATE SET
                              customer_name = EXCLUDED.customer_name, phone = EXCLUDED.phone, address = EXCLUDED.address
                            """,
                            (bn.branch_id, oid, wo.get("customerId"), wo.get("customerName", ""), wo.get("phone", ""), wo.get("address", ""), wo.get("paymentMethod", "COD"), wo.get("date", ""), wo.get("status", "Chờ xác nhận"), total, json.dumps(photos)),
                        )
                        for it in items:
                            execute(
                                cn,
                                """
                                INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                                VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                                ON CONFLICT (branch_id, order_id, sku) DO NOTHING
                                """,
                                (bn.branch_id, oid, it["sku"], int(it.get("qty", 1)), float(it.get("price", 0)), json.dumps({"sku": it["sku"], "name": it.get("name", it["sku"])})),
                            )

                # 7d. Purchase Orders shard (Admin only)
                if role == "admin" and po_list is not None:
                    branch_pos = [po for po in po_list if po.get("branch") == bn.code_id]
                    for po in branch_pos:
                        execute(
                            cn,
                            """
                            INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
                            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                            ON CONFLICT (branch_id, po_id) DO UPDATE SET items = EXCLUDED.items, note = EXCLUDED.note
                            """,
                            (bn.branch_id, po["id"], po.get("supplierId"), po.get("staffId"), po.get("date", ""), po.get("note", ""), json.dumps(po.get("items") or [])),
                        )

                # 7e. Serials shard
                if role in ("admin", "ky_thuat_vien", "nhan_vien") and serials_list is not None:
                    branch_sr = [sr for sr in serials_list if sr.get("branch") == bn.code_id]
                    keep_sr = [sr["serial"] for sr in branch_sr if sr.get("serial")]
                    for sr in branch_sr:
                        execute(
                            cn,
                            """
                            INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id, sold_date, warranty_end)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (branch_id, serial_number) DO UPDATE SET
                              status = EXCLUDED.status, order_id = EXCLUDED.order_id,
                              sold_date = EXCLUDED.sold_date, warranty_end = EXCLUDED.warranty_end
                            """,
                            (bn.branch_id, sr["serial"], sr["sku"], sr["status"], sr.get("purchaseId"), sr.get("orderId"), sr.get("soldDate"), sr.get("warrantyEnd")),
                        )
                    if role in ("admin", "ky_thuat_vien"):
                        if keep_sr:
                            execute(cn, "DELETE FROM serials WHERE branch_id = %s AND NOT (serial_number = ANY(%s))", (bn.branch_id, keep_sr))
                        else:
                            execute(cn, "DELETE FROM serials WHERE branch_id = %s", (bn.branch_id,))

                # 7f. Warranties shard (Admin + ky_thuat_vien)
                if role in ("admin", "ky_thuat_vien") and warranties_list is not None:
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
                    if role == "admin":
                        if keep_w:
                            execute(cn, "DELETE FROM warranties WHERE branch_id = %s AND NOT (warranty_id = ANY(%s))", (bn.branch_id, keep_w))
                        else:
                            execute(cn, "DELETE FROM warranties WHERE branch_id = %s", (bn.branch_id,))

        except Exception:
            offline_branches.append(bn.code_id)

    if isinstance(payload.get("orders"), list) or isinstance(payload.get("webOrders"), list):
        _sync_customer_tiers_from_shards()

    return {"ok": True, "offlineBranches": offline_branches}


def reset_cluster_data() -> Dict[str, Any]:
    bootstrap_cluster(force_reseed=True)
    try:
        from backend.unstructured import ensure_unstructured_ready
        ensure_unstructured_ready(force_reseed=True)
    except Exception as exc:
        print(f"[TechCore Reset Warning] Unstructured reset issue: {exc}")
    return {"ok": True, "message": "Đã đặt lại dữ liệu chuẩn trên 6 node PostgreSQL, MongoDB và MinIO"}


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
    with connect_hq() as hq:
        rows = fetch_all(hq, "SELECT * FROM customers")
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
    with connect_hq() as hq:
        cust = fetch_one(hq, "SELECT * FROM customers WHERE customer_id = %s", (customer_id,))
        if not cust:
            return None
        prod_rows = fetch_all(hq, "SELECT sku, name FROM products")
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
    branch_id = max(1, min(5, int(branch_id or 1)))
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


def staff_set_account(
    staff_id: str,
    email: str,
    password: str = "",
    rbac_role: str = "nhan_vien",
    region: str = "",
    branch_code: str = "HCM01",
    full_name: str = "",
) -> Dict[str, Any]:
    staff_id = str(staff_id or "").strip().upper()
    email = str(email or "").strip().lower()
    password = str(password or "")
    role = normalize_role(rbac_role)
    branch = str(branch_code or "HCM01").strip().upper()
    if branch not in CODE_TO_BRANCH_ID:
        branch = "HCM01"
    reg = "ALL" if role == "admin" else normalize_region(region, branch)

    if not staff_id:
        return {"ok": False, "message": "Thiếu mã nhân viên."}
    if not email or "@" not in email:
        return {"ok": False, "message": "Email nhân viên không hợp lệ."}

    with connect_hq() as hq:
        existing = fetch_one(hq, "SELECT * FROM staff_accounts WHERE staff_id = %s", (staff_id,))
        if not existing and len(password) < 4:
            return {"ok": False, "message": "Mật khẩu nhân viên tối thiểu 4 ký tự."}
        if password and len(password) < 4:
            return {"ok": False, "message": "Mật khẩu nhân viên tối thiểu 4 ký tự."}
        pw_hash = _hash_password(password) if password else existing["password_hash"]
        name_val = full_name.strip() or (existing.get("full_name") if existing else "") or staff_id
        execute(
            hq,
            """
            INSERT INTO staff_accounts (staff_id, email, password_hash, rbac_role, region, branch_code, full_name, is_active, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, NOW())
            ON CONFLICT (staff_id) DO UPDATE SET
              email = EXCLUDED.email,
              password_hash = EXCLUDED.password_hash,
              rbac_role = EXCLUDED.rbac_role,
              region = EXCLUDED.region,
              branch_code = EXCLUDED.branch_code,
              full_name = CASE WHEN EXCLUDED.full_name <> '' THEN EXCLUDED.full_name ELSE staff_accounts.full_name END,
              is_active = TRUE,
              updated_at = NOW()
            """,
            (staff_id, email, pw_hash, role, reg, branch, name_val),
        )

    bid = CODE_TO_BRANCH_ID.get(branch)
    if bid:
        try:
            with connect_branch(bid) as cn:
                sr = fetch_one(cn, "SELECT staff_id FROM staff WHERE staff_id = %s", (staff_id,))
                if sr:
                    execute(cn, "UPDATE staff SET email = %s, rbac_role = %s WHERE staff_id = %s", (email, role, staff_id))
                elif not staff_id.startswith("ADMIN"):
                    execute(
                        cn,
                        """
                        INSERT INTO staff (branch_id, staff_id, name, email, role_title, rbac_role, shift, performance)
                        VALUES (%s, %s, %s, %s, %s, %s, 'Full-time', '100% KPI')
                        ON CONFLICT (branch_id, staff_id) DO NOTHING
                        """,
                        (bid, staff_id, name_val, email, "Nhân viên", role),
                    )
        except Exception:
            pass

    return {"ok": True, "staffId": staff_id, "email": email, "rbacRole": role, "region": reg, "branch": branch}


def list_staff_accounts() -> List[Dict[str, Any]]:
    with connect_hq() as hq:
        rows = fetch_all(
            hq,
            """
            SELECT staff_id, email, rbac_role, region, branch_code, full_name, is_active, updated_at
            FROM staff_accounts
            ORDER BY staff_id
            """,
        )
    out = []
    for r in rows:
        role = normalize_role(r.get("rbac_role") or "nhan_vien")
        branch = r.get("branch_code") or "HCM01"
        region = "ALL" if role == "admin" else normalize_region(r.get("region") or "", branch)
        out.append({
            "staffId": r["staff_id"],
            "email": r["email"],
            "name": r.get("full_name") or r["staff_id"],
            "rbacRole": role,
            "region": region,
            "branch": branch,
            "isActive": bool(r.get("is_active", True)),
        })
    return out


def update_staff_role(staff_id: str, rbac_role: str, region: Optional[str] = None, branch_code: Optional[str] = None) -> Dict[str, Any]:
    sid = str(staff_id or "").strip().upper()
    role = normalize_role(rbac_role)
    with connect_hq() as hq:
        acc = fetch_one(hq, "SELECT * FROM staff_accounts WHERE staff_id = %s", (sid,))
        branch = (branch_code or (acc.get("branch_code") if acc else None) or "HCM01").upper()
        reg = "ALL" if role == "admin" else normalize_region(region or (acc.get("region") if acc else "") or "", branch)
        if acc:
            execute(
                hq,
                "UPDATE staff_accounts SET rbac_role = %s, region = %s, branch_code = %s, updated_at = NOW() WHERE staff_id = %s",
                (role, reg, branch, sid),
            )
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                execute(cn, "UPDATE staff SET rbac_role = %s WHERE staff_id = %s", (role, sid))
        except Exception:
            pass
    return {"ok": True, "staffId": sid, "rbacRole": role, "region": reg, "branch": branch}


def delete_staff_member(staff_id: str) -> Dict[str, Any]:
    sid = str(staff_id or "").strip().upper()
    if sid in ("ADMIN-01", "ADMIN"):
        raise HTTPException(status_code=400, detail="Không thể xóa tài khoản quản trị mặc định.")
    with connect_hq() as hq:
        execute(hq, "DELETE FROM staff_accounts WHERE staff_id = %s", (sid,))
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                execute(cn, "DELETE FROM staff WHERE staff_id = %s", (sid,))
        except Exception:
            pass
    return {"ok": True, "staffId": sid}


def staff_login(identifier: str, password: str) -> Dict[str, Any]:
    raw = str(identifier or "").strip()
    pw = str(password or "")
    low = raw.lower()
    if not low or not pw:
        return {"ok": False, "message": "Vui lòng nhập đầy đủ email/mã nhân viên và mật khẩu."}

    with connect_hq() as hq:
        acc = fetch_one(
            hq,
            "SELECT * FROM staff_accounts WHERE LOWER(email) = %s OR LOWER(staff_id) = %s",
            (low, low),
        )
    if not acc or not acc.get("is_active", True) or not _verify_password(pw, acc["password_hash"]):
        return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}

    shard_info = None
    shard_branch = None
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                sr = fetch_one(cn, "SELECT * FROM staff WHERE staff_id = %s", (acc["staff_id"],))
                if sr:
                    shard_info = sr
                    shard_branch = bn.code_id
                    break
        except Exception:
            pass

    role = normalize_role((shard_info or {}).get("rbac_role") or acc.get("rbac_role") or "nhan_vien")
    branch = shard_branch or acc.get("branch_code") or "HCM01"
    region = "ALL" if role == "admin" else normalize_region(acc.get("region") or "", branch)
    allowed_branches = list(REGION_TO_BRANCHES["ALL"]) if role in ("admin", "ky_thuat_vien") else list(REGION_TO_BRANCHES.get(region, [branch]))

    return {
        "ok": True,
        "staff": {
            "id": acc["staff_id"],
            "name": (shard_info or {}).get("name") or acc.get("full_name") or acc["staff_id"],
            "email": (shard_info or {}).get("email") or acc["email"],
            "role": (shard_info or {}).get("role_title") or ("Quản trị viên" if role == "admin" else ("Kỹ thuật viên" if role == "ky_thuat_vien" else "Nhân viên bán hàng")),
            "rbacRole": role,
            "region": region,
            "branch": branch,
            "allowedBranches": allowed_branches,
            "defaultTab": ROLE_DEFAULT_TAB.get(role, "orders"),
        },
    }


def list_products(q: str = "", category: str = "ALL", branch: str = "ALL") -> List[Dict[str, Any]]:
    state_data = get_bridge_state(staff_ctx=None)
    inv = state_data["inventory"]
    prods = []
    kw = (q or "").strip().lower()
    with connect_hq() as hq:
        rows = fetch_all(hq, "SELECT * FROM products WHERE NOT is_deleted ORDER BY updated_at DESC")
    for r in rows:
        if category != "ALL" and r["category"] != category:
            continue
        if kw and kw not in r["name"].lower() and kw not in r["sku"].lower() and kw not in r["brand"].lower():
            continue
        specs = _safe_json(r.get("specifications"), {})
        media = _safe_json(r.get("media"), {})
        sku_inv = inv.get(r["sku"], {})
        prods.append({
            "sku": r["sku"],
            "name": r["name"],
            "category": r["category"],
            "brand": r["brand"],
            "price": int(float(r["price"])),
            "oldPrice": int(float(r["old_price"])) if r.get("old_price") is not None else None,
            "warranty": int(r["warranty"]),
            "minStock": int(r["min_stock"]),
            "image": r.get("image") or media.get("image") or "",
            "media": media,
            "specifications": specs,
            "stock": sku_inv if branch == "ALL" else sku_inv.get(branch, 0),
        })
    return prods


def create_product(data: Dict[str, Any]) -> Dict[str, Any]:
    sku = str(data.get("sku") or "").strip().upper()
    if not sku:
        raise HTTPException(status_code=400, detail="Thiếu mã SKU.")
    with connect_hq() as hq:
        exists = fetch_one(hq, "SELECT sku, is_deleted FROM products WHERE sku = %s", (sku,))
        if exists and not exists.get("is_deleted"):
            raise HTTPException(status_code=400, detail=f"Mã SKU {sku} đã tồn tại.")
        media = {"image": data.get("image") or "assets/products/PC-BLACK.jpg", "gallery": data.get("gallery") or []}
        specs = data.get("specifications") or {"segment": data.get("category", "Linh kiện"), "section": "component", "isCustom": True}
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
            (
                sku,
                data.get("name") or sku,
                data.get("category") or "Linh kiện",
                data.get("brand") or "TechToYou",
                float(data.get("price") or 0),
                float(data["oldPrice"]) if data.get("oldPrice") is not None else None,
                int(data.get("warranty") or 36),
                int(data.get("minStock") or 4),
                media["image"],
                json.dumps(media),
                json.dumps(specs),
            ),
        )
    init_branch = str(data.get("branch") or "HCM01").upper()
    init_stock = max(0, int(data.get("stock") or 0))
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                execute(
                    cn,
                    "INSERT INTO branch_inventory (branch_id, sku, qty) VALUES (%s, %s, %s) ON CONFLICT (branch_id, sku) DO UPDATE SET qty = EXCLUDED.qty",
                    (bn.branch_id, sku, init_stock if bn.code_id == init_branch else 0),
                )
        except Exception:
            pass
    return {"ok": True, "sku": sku}


def update_product(sku: str, data: Dict[str, Any], staff_ctx: Dict[str, Any]) -> Dict[str, Any]:
    role = normalize_role(staff_ctx.get("role"))
    if role == "nhan_vien":
        raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền chỉnh sửa sản phẩm.")
    with connect_hq() as hq:
        row = fetch_one(hq, "SELECT * FROM products WHERE sku = %s AND NOT is_deleted", (sku,))
        if not row:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy sản phẩm {sku}.")
        if role == "ky_thuat_vien":
            if ("price" in data and data["price"] is not None and int(float(data["price"])) != int(float(row["price"]))) or (
                "oldPrice" in data and data["oldPrice"] is not None and int(float(data["oldPrice"])) != int(float(row.get("old_price") or 0))
            ):
                raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền sửa giá bán sản phẩm.")

        old_specs = _safe_json(row.get("specifications"), {})
        old_media = _safe_json(row.get("media"), {})
        new_specs = {**old_specs, **(data.get("specifications") or {})}
        if "chipSpecs" in data:
            new_specs["chipSpecs"] = data["chipSpecs"]
        new_media = {**old_media}
        if data.get("image"):
            new_media["image"] = data["image"]
        if isinstance(data.get("gallery"), list):
            new_media["gallery"] = data["gallery"]

        new_price = float(row["price"]) if role == "ky_thuat_vien" else float(data.get("price") if data.get("price") is not None else row["price"])
        new_old = row.get("old_price") if role == "ky_thuat_vien" else (float(data["oldPrice"]) if data.get("oldPrice") is not None else row.get("old_price"))

        execute(
            hq,
            """
            UPDATE products
            SET name = %s, category = %s, brand = %s, price = %s, old_price = %s,
                warranty = %s, min_stock = %s, image = %s, media = %s::jsonb,
                specifications = %s::jsonb, updated_at = NOW()
            WHERE sku = %s
            """,
            (
                data.get("name") or row["name"],
                data.get("category") or row["category"],
                data.get("brand") or row["brand"],
                new_price,
                new_old,
                int(data.get("warranty") or row["warranty"]),
                int(data.get("minStock") or row["min_stock"]),
                data.get("image") or row.get("image"),
                json.dumps(new_media),
                json.dumps(new_specs),
                sku,
            ),
        )
    return {"ok": True, "sku": sku}


def delete_product(sku: str) -> Dict[str, Any]:
    with connect_hq() as hq:
        row = fetch_one(hq, "SELECT sku FROM products WHERE sku = %s AND NOT is_deleted", (sku,))
        if not row:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy sản phẩm {sku}.")
        execute(hq, "UPDATE products SET is_deleted = TRUE, updated_at = NOW() WHERE sku = %s", (sku,))
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                execute(cn, "DELETE FROM branch_inventory WHERE branch_id = %s AND sku = %s", (bn.branch_id, sku))
        except Exception:
            pass
    cleanup_unstructured_for_entity("product", sku)
    return {"ok": True, "sku": sku}


def list_orders_scoped(staff_ctx: Dict[str, Any], branch: str = "ALL") -> List[Dict[str, Any]]:
    st = get_bridge_state(staff_ctx)
    orders = st["orders"]
    if branch and branch != "ALL":
        orders = [o for o in orders if o["branch"] == branch.upper()]
    return orders


def create_order_scoped(data: Dict[str, Any], staff_ctx: Dict[str, Any]) -> Dict[str, Any]:
    branch = str(data.get("branch") or staff_ctx.get("branch") or "HCM01").upper()
    bid = CODE_TO_BRANCH_ID.get(branch)
    if not bid:
        raise HTTPException(status_code=400, detail="Chi nhánh không hợp lệ.")
    items = data.get("items") or []
    if not items:
        raise HTTPException(status_code=400, detail="Đơn hàng phải có ít nhất 1 sản phẩm.")
    oid = str(data.get("id") or f"DH-{int(time.time()) % 1000000}")
    total = sum(int(i.get("qty", 1)) * float(i.get("price", 0)) for i in items)
    with connect_branch(bid) as cn:
        execute(
            cn,
            """
            INSERT INTO orders (branch_id, order_id, customer_id, customer_name, phone, address, staff_id, order_type, payment_method, order_date_label, status, total, source, order_metadata, build_photos)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pos', '{"channel":"POS"}'::jsonb, '[]'::jsonb)
            """,
            (
                bid, oid, data.get("customerId"), data.get("customerName") or "", data.get("phone") or "",
                data.get("address") or "", staff_ctx.get("id"), data.get("orderType") or "Bán lẻ",
                data.get("paymentMethod") or "Chuyển khoản", data.get("date") or "Vừa xong",
                data.get("status") or "Chờ xác nhận", total,
            ),
        )
        for it in items:
            execute(
                cn,
                """
                INSERT INTO order_items (branch_id, order_id, sku, qty, unit_price, item_snapshot)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                """,
                (bid, oid, it["sku"], int(it.get("qty", 1)), float(it.get("price", 0)), json.dumps({"sku": it["sku"], "unit_price": it.get("price", 0)})),
            )
    return {"ok": True, "id": oid, "branch": branch, "total": int(total)}


def update_order_status_scoped(order_id: str, status: str, branch: str, staff_ctx: Dict[str, Any]) -> Dict[str, Any]:
    target_branch = str(branch or "").upper()
    if not target_branch:
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    if fetch_one(cn, "SELECT 1 FROM orders WHERE order_id = %s", (order_id,)):
                        target_branch = bn.code_id
                        break
            except Exception:
                pass
    if not target_branch or target_branch not in CODE_TO_BRANCH_ID:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đơn hàng {order_id}.")
    if staff_ctx.get("role") == "nhan_vien" and target_branch not in (staff_ctx.get("allowedBranches") or []):
        raise HTTPException(status_code=403, detail=f"Không có quyền cập nhật đơn hàng thuộc chi nhánh {target_branch}.")
    bid = CODE_TO_BRANCH_ID[target_branch]
    with connect_branch(bid) as cn:
        execute(cn, "UPDATE orders SET status = %s WHERE branch_id = %s AND order_id = %s", (status, bid, order_id))
    return {"ok": True, "id": order_id, "branch": target_branch, "status": status}


def delete_order_admin(order_id: str, branch: str = "") -> Dict[str, Any]:
    target_branch = str(branch or "").upper()
    if not target_branch:
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    if fetch_one(cn, "SELECT 1 FROM orders WHERE order_id = %s", (order_id,)):
                        target_branch = bn.code_id
                        break
            except Exception:
                pass
    if not target_branch or target_branch not in CODE_TO_BRANCH_ID:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đơn hàng {order_id}.")
    bid = CODE_TO_BRANCH_ID[target_branch]
    with connect_branch(bid) as cn:
        execute(cn, "DELETE FROM orders WHERE branch_id = %s AND order_id = %s", (bid, order_id))
    return {"ok": True, "id": order_id, "branch": target_branch}


def list_customers_scoped(staff_ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    return get_bridge_state(staff_ctx)["customers"]


def create_customer_scoped(data: Dict[str, Any], staff_ctx: Dict[str, Any]) -> Dict[str, Any]:
    cid = str(data.get("id") or f"KH-{str(int(time.time() * 1000))[-6:]}")
    role = normalize_role(staff_ctx.get("role"))
    branch = str(data.get("branch") or staff_ctx.get("branch") or "HCM01").upper()
    region = staff_ctx.get("region") if role == "nhan_vien" else normalize_region(data.get("region") or "", branch)
    if role == "nhan_vien" and branch not in (staff_ctx.get("allowedBranches") or []):
        raise HTTPException(status_code=403, detail=f"Không thể tạo khách hàng cho chi nhánh {branch} ngoài khu vực của bạn.")
    with connect_hq() as hq:
        execute(
            hq,
            """
            INSERT INTO customers (customer_id, name, phone, email, province, address, region, branch_code, tier)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (cid, data.get("name") or cid, data.get("phone") or "", data.get("email") or "", data.get("province") or "", data.get("address") or "", region, branch, data.get("tier") or "Thành viên"),
        )
    return {"ok": True, "id": cid, "region": region, "branch": branch}


def list_warranties_all() -> List[Dict[str, Any]]:
    return get_bridge_state(staff_ctx=None)["warranties"]


def update_warranty_status_service(warranty_id: str, status: str, branch: str = "") -> Dict[str, Any]:
    target_branch = str(branch or "").upper()
    serial_num = None
    if not target_branch:
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    row = fetch_one(cn, "SELECT serial_number FROM warranties WHERE warranty_id = %s", (warranty_id,))
                    if row:
                        target_branch = bn.code_id
                        serial_num = row.get("serial_number")
                        break
            except Exception:
                pass
    if not target_branch or target_branch not in CODE_TO_BRANCH_ID:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy phiếu bảo hành {warranty_id}.")
    bid = CODE_TO_BRANCH_ID[target_branch]
    with connect_branch(bid) as cn:
        if not serial_num:
            row = fetch_one(cn, "SELECT serial_number FROM warranties WHERE warranty_id = %s", (warranty_id,))
            serial_num = row.get("serial_number") if row else None
        execute(cn, "UPDATE warranties SET status = %s WHERE branch_id = %s AND warranty_id = %s", (status, bid, warranty_id))
        if serial_num:
            new_sr_status = "DaBan" if status in ("Đã trả khách", "Đã đổi mới") else "BaoHanh"
            execute(cn, "UPDATE serials SET status = %s WHERE branch_id = %s AND serial_number = %s", (new_sr_status, bid, serial_num))
    return {"ok": True, "id": warranty_id, "status": status}


def get_serial_info_service(serial_number: str) -> Optional[Dict[str, Any]]:
    sn = str(serial_number or "").strip().upper()
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                sr = fetch_one(cn, "SELECT * FROM serials WHERE UPPER(serial_number) = %s", (sn,))
                if sr:
                    return {
                        "serial": sr["serial_number"],
                        "sku": sr["sku"],
                        "branch": bn.code_id,
                        "status": sr["status"],
                        "orderId": sr.get("order_id"),
                        "soldDate": sr.get("sold_date"),
                        "warrantyEnd": sr.get("warranty_end"),
                    }
        except Exception:
            pass
    return None


def update_serial_status_service(serial_number: str, status: str, branch: str = "") -> Dict[str, Any]:
    sn = str(serial_number or "").strip().upper()
    target_branch = str(branch or "").upper()
    if not target_branch:
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    if fetch_one(cn, "SELECT 1 FROM serials WHERE UPPER(serial_number) = %s", (sn,)):
                        target_branch = bn.code_id
                        break
            except Exception:
                pass
    if not target_branch or target_branch not in CODE_TO_BRANCH_ID:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy serial {sn}.")
    bid = CODE_TO_BRANCH_ID[target_branch]
    with connect_branch(bid) as cn:
        execute(cn, "UPDATE serials SET status = %s WHERE branch_id = %s AND UPPER(serial_number) = %s", (status, bid, sn))
    return {"ok": True, "serial": sn, "branch": target_branch, "status": status}


def get_overview_report(branch: str = "ALL") -> Dict[str, Any]:
    by_branch = []
    total_orders = 0
    total_revenue = 0
    for bn in BRANCH_NODES:
        if branch != "ALL" and bn.code_id != branch.upper():
            continue
        try:
            with connect_branch(bn.branch_id) as cn:
                row = fetch_one(cn, "SELECT COUNT(*) AS cnt, COALESCE(SUM(total), 0) AS rev FROM orders WHERE status <> 'Đã hủy'")
                cnt = int((row or {}).get("cnt") or 0)
                rev = int(float((row or {}).get("rev") or 0))
                total_orders += cnt
                total_revenue += rev
                by_branch.append({"branch": bn.code_id, "region": bn.region, "orders": cnt, "revenue": rev})
        except Exception:
            by_branch.append({"branch": bn.code_id, "region": bn.region, "orders": 0, "revenue": 0, "offline": True})
    return {"ok": True, "branch": branch, "totalOrders": total_orders, "totalRevenue": total_revenue, "byBranch": by_branch}


