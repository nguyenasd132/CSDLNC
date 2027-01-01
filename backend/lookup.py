"""
Tra cứu theo số điện thoại, số serial, mã đơn hoặc mã phiếu bảo hành.

Mỗi bước là một truy vấn có chỉ mục tại trụ sở hoặc chi nhánh, chỉ đọc các dòng liên quan. Kết quả có
cùng dạng với get_bridge_state() nên phần ghép dữ liệu của tra cứu hợp nhất và tra cứu bảo hành dùng lại được.
"""
import re
from typing import Any, Dict, List, Optional, Set, Tuple

import psycopg2

from backend.config import BRANCH_NODES
from backend.consistency import find_customers_by_phone
from backend.db import connect_branch, connect_hq, fetch_all
from backend.service import (
    _fetch_serial_meta_with_dates,
    _first_online_shard_conn,
    _load_order_with_details,
)

GUEST_PHONE_SQL = r"regexp_replace(order_metadata->>'guestPhone', '\D', '', 'g')"
CUSTOMER_COLS = "customer_id, name, phone, email, province, address, tier"
_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{4,59}$")


def parse_identifier(query: str) -> Tuple[Optional[str], str]:
    """Phân loại từ khóa: ('phone', chữ số), ('code', mã viết hoa) hoặc (None, '')."""
    term = str(query or "").strip().upper().lstrip("#")
    digits = re.sub(r"\D", "", term)
    if 9 <= len(digits) <= 11 and re.fullmatch(r"[\d .\-]+", term):
        return "phone", digits
    if _CODE_RE.match(term) and digits:
        return "code", term
    return None, ""


def _customers_by_ids(conn, ids: Set[str]) -> List[Dict[str, Any]]:
    if not ids:
        return []
    return fetch_all(conn, f"SELECT {CUSTOMER_COLS} FROM customers WHERE customer_id = ANY(%s)", (sorted(ids),))


def _with_catalog(fn):
    """Đọc danh mục ở trụ sở; trụ sở mất liên lạc thì đọc bản sao tại một chi nhánh đang chạy."""
    try:
        with connect_hq() as hq:
            return fn(hq)
    except psycopg2.Error:
        cn_ctx, _node = _first_online_shard_conn()
        with cn_ctx as cn:
            return fn(cn)


def lookup_state(query: str) -> Optional[Dict[str, Any]]:
    """
    Trả về trạng thái thu gọn chỉ gồm các dòng liên quan tới từ khóa, hoặc None nếu từ khóa không phải
    số điện thoại hay mã đầy đủ (khi đó nơi gọi dùng cách tìm nhiều từ khóa).
    """
    kind, value = parse_identifier(query)
    if not kind:
        return None

    customer_ids: Set[str] = set()
    if kind == "phone":
        rows = _with_catalog(lambda conn: find_customers_by_phone(conn, value, "customer_id"))
        customer_ids = {r["customer_id"] for r in rows}
    cid_list = sorted(customer_ids)

    offline: Set[str] = set()
    serials_hit: Set[str] = {value} if kind == "code" else set()
    order_keys: Set[Tuple[int, str]] = set()

    # Vòng 1: từ khóa -> đơn hàng, phiếu bảo hành -> tập serial liên quan
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                if kind == "phone":
                    orders = fetch_all(
                        cn,
                        f"""
                        SELECT order_id FROM orders WHERE customer_id = ANY(%s)
                        UNION
                        SELECT order_id FROM orders
                        WHERE order_metadata ? 'guestPhone' AND {GUEST_PHONE_SQL} = %s
                        """,
                        (cid_list, value),
                    )
                    tickets = fetch_all(
                        cn, "SELECT serial_number FROM warranties WHERE customer_id = ANY(%s)", (cid_list,)
                    )
                else:
                    orders = fetch_all(
                        cn, "SELECT order_id FROM orders WHERE branch_id = %s AND order_id = %s", (bn.branch_id, value)
                    )
                    tickets = fetch_all(
                        cn,
                        "SELECT serial_number FROM warranties WHERE branch_id = %s AND warranty_id = %s",
                        (bn.branch_id, value),
                    )
                oids = [r["order_id"] for r in orders]
                order_keys |= {(bn.branch_id, oid) for oid in oids}
                serials_hit |= {str(r["serial_number"] or "").strip().upper() for r in tickets}
                if oids:
                    serials_hit |= {
                        str(r["serial_number"]).upper()
                        for r in fetch_all(
                            cn,
                            "SELECT serial_number FROM serials WHERE branch_id = %s AND order_id = ANY(%s)",
                            (bn.branch_id, oids),
                        )
                    }
        except psycopg2.OperationalError:
            offline.add(bn.code_id)
    serials_hit.discard("")
    sn_list = sorted(serials_hit)

    # Vòng 2: đọc đủ phiếu, serial và đơn của tập serial đó ở mọi chi nhánh
    orders_out: List[Dict[str, Any]] = []
    serials_out: List[Dict[str, Any]] = []
    warranties_out: List[Dict[str, Any]] = []
    for bn in BRANCH_NODES:
        if bn.code_id in offline:
            continue
        try:
            with connect_branch(bn.branch_id) as cn:
                meta = _fetch_serial_meta_with_dates(cn, bn.branch_id, sn_list)
                for sr in meta.values():
                    serials_out.append(
                        {
                            "serial": sr["serial_number"],
                            "sku": sr["sku"],
                            "branch": bn.code_id,
                            "status": sr["status"],
                            "orderId": sr.get("order_id"),
                            "soldDate": sr.get("sold_date"),
                            "warrantyEnd": sr.get("warranty_end"),
                        }
                    )
                    if sr.get("order_id"):
                        order_keys.add((bn.branch_id, sr["order_id"]))
                for w in fetch_all(
                    cn,
                    """
                    SELECT warranty_id, serial_number, customer_id, issue, received_date, status FROM warranties
                    WHERE UPPER(serial_number) = ANY(%s)
                    UNION
                    SELECT warranty_id, serial_number, customer_id, issue, received_date, status FROM warranties
                    WHERE customer_id = ANY(%s)
                    UNION
                    SELECT warranty_id, serial_number, customer_id, issue, received_date, status FROM warranties
                    WHERE branch_id = %s AND warranty_id = %s
                    ORDER BY warranty_id DESC
                    """,
                    (sn_list, cid_list, bn.branch_id, value),
                ):
                    warranties_out.append(
                        {
                            "id": w["warranty_id"],
                            "serial": w.get("serial_number") or "",
                            "branch": bn.code_id,
                            "customerId": w.get("customer_id"),
                            "issue": w.get("issue") or "",
                            "receivedDate": w.get("received_date") or "",
                            "status": w.get("status") or "Đang kiểm tra",
                        }
                    )
                oids = sorted(oid for bid, oid in order_keys if bid == bn.branch_id)
                if oids:
                    for row in fetch_all(
                        cn,
                        "SELECT * FROM orders WHERE branch_id = %s AND order_id = ANY(%s) ORDER BY created_at DESC",
                        (bn.branch_id, oids),
                    ):
                        order, _sns = _load_order_with_details(cn, bn.branch_id, row)
                        orders_out.append(order)
        except psycopg2.OperationalError:
            offline.add(bn.code_id)

    customer_ids |= {o["customerId"] for o in orders_out if o.get("customerId")}
    customer_ids |= {w["customerId"] for w in warranties_out if w.get("customerId")}
    skus = sorted(
        {it["sku"] for o in orders_out for it in o.get("items") or []} | {s["sku"] for s in serials_out if s.get("sku")}
    )

    def read_catalog(conn):
        products = fetch_all(
            conn, "SELECT sku, name, category, brand, price, image FROM products WHERE sku = ANY(%s)", (skus,)
        )
        return _customers_by_ids(conn, customer_ids), products

    customers, products = _with_catalog(read_catalog)
    return {
        "lookupKind": kind,
        "lookupSerials": sn_list,
        "lookupCustomerIds": cid_list,
        "orders": orders_out,
        "warranties": warranties_out,
        "serials": serials_out,
        "customers": [
            {
                "id": c["customer_id"],
                "name": c["name"],
                "phone": c["phone"],
                "email": c.get("email") or "",
                "province": c.get("province") or "",
                "address": c.get("address") or "",
                "tier": c.get("tier") or "Thành viên",
            }
            for c in customers
        ],
        "products": [
            {
                "sku": p["sku"],
                "name": p["name"],
                "category": p["category"],
                "brand": p["brand"],
                "price": int(p["price"] or 0),
                "image": p.get("image") or "assets/products/PC-BLACK.jpg",
            }
            for p in products
        ],
        "inventory": {},
        "offlineBranches": sorted(offline),
    }
