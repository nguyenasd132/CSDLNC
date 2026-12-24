"""Verify seeded warranty tickets match the orders that sold their serials.

Run directly with: python tests/test_seed_warranty_consistency.py
No database connection or external dependencies required.
"""

from collections import Counter
from datetime import datetime
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import seed_data  # noqa: E402
from backend.bootstrap import derive_serial_warranty_dates  # noqa: E402


def _parse_ddmmyyyy(value: str) -> datetime:
    date_part = str(value or "").strip().split()[0]
    return datetime.strptime(date_part, "%d/%m/%Y")


def test_seeded_warranties_match_selling_orders() -> None:
    orders_by_id = {o["id"]: o for o in seed_data.ORDERS}
    serials_by_sn = {s["serial"]: s for s in seed_data.SERIALS}
    customers_by_id = {c["id"]: c for c in seed_data.CUSTOMERS}
    products_by_sku = {p["sku"]: p for p in seed_data.PRODUCTS}

    assert seed_data.WARRANTIES, "WARRANTIES seed list must not be empty"

    for w in seed_data.WARRANTIES:
        wid = w["id"]
        sn = w["serial"]
        assert sn in serials_by_sn, f"{wid}: serial {sn} not found in SERIALS"

        sr = serials_by_sn[sn]
        assert sr["branch"] == w["branch"], (
            f"{wid}: serial {sn} branch {sr['branch']} != warranty branch {w['branch']}"
        )
        assert sr["status"] == "BaoHanh", (
            f"{wid}: serial {sn} status is {sr['status']}, expected BaoHanh"
        )
        assert sr["sku"] in products_by_sku, (
            f"{wid}: serial {sn} sku {sr['sku']} not found in PRODUCTS"
        )

        oid = sr.get("orderId")
        assert oid and oid in orders_by_id, (
            f"{wid}: serial {sn} orderId {oid!r} not found in ORDERS"
        )
        order = orders_by_id[oid]

        assert order["branch"] == w["branch"], (
            f"{wid}: order {oid} branch {order['branch']} != warranty branch {w['branch']}"
        )
        assert w["customerId"] in customers_by_id, (
            f"{wid}: customerId {w['customerId']} not found in CUSTOMERS"
        )
        assert order["customerId"] == w["customerId"], (
            f"{wid}: warranty customer {w['customerId']} != order {oid} customer {order['customerId']}"
        )

        order_date = str(order["date"]).strip().split()[0]
        warranty_months = int(products_by_sku[sr["sku"]].get("warranty") or 36)
        sold_date, warranty_end = derive_serial_warranty_dates(
            oid,
            order["date"],
            None,
            warranty_months,
        )
        assert sold_date == order_date, (
            f"{wid}: serial {sn} derived soldDate {sold_date!r} != order {oid} date {order_date}"
        )
        assert warranty_end is not None, (
            f"{wid}: serial {sn} derived warrantyEnd is None"
        )

        order_skus = {item["sku"] for item in order["items"]}
        assert sr["sku"] in order_skus, (
            f"{wid}: serial {sn} sku {sr['sku']} not in order {oid} items {order_skus}"
        )

        sold_dt = _parse_ddmmyyyy(sold_date)
        received_dt = _parse_ddmmyyyy(w["receivedDate"])
        warranty_end_dt = _parse_ddmmyyyy(warranty_end)
        assert sold_dt <= received_dt, (
            f"{wid}: receivedDate {w['receivedDate']} is earlier than soldDate {sold_date}"
        )
        assert sold_dt < warranty_end_dt, (
            f"{wid}: warrantyEnd {warranty_end} is not after soldDate {sold_date}"
        )

    # Also verify no order has more sold/warranty serials for a SKU than the quantity sold
    order_sku_counts = Counter(
        (s["orderId"], s["sku"])
        for s in seed_data.SERIALS
        if s.get("orderId")
    )
    for (oid, sku), count in order_sku_counts.items():
        assert oid in orders_by_id, f"Serial references missing order {oid}"
        sold_qty = sum(it["qty"] for it in orders_by_id[oid]["items"] if it["sku"] == sku)
        assert count <= sold_qty, (
            f"Order {oid} has {count} serials for {sku} but only sold qty={sold_qty}"
        )


if __name__ == "__main__":
    test_seeded_warranties_match_selling_orders()
    print(f"PASS: All {len(seed_data.WARRANTIES)} seeded warranty tickets match their selling orders.")
