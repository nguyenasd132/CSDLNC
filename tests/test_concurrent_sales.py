#!/usr/bin/env python3
"""
Concurrency & Idempotency Test Suite for TechToYou Sales APIs.

Standard library only. Runs against a live server specified by TECHCORE_BASE_URL
(default: http://127.0.0.1:8080) without calling /api/cluster/reset.

Verifies:
1. N parallel POS sales of a SKU with stock k (N > k) produce exactly k successes,
   final stock 0, and k distinct server-generated order IDs.
2. A stale /api/bridge/sync payload sent afterwards neither restores stock nor
   removes any orders.
3. Repeating the same clientRequestId (sequentially and in parallel) returns the
   same order and does not decrement stock again.
4. Cancelling an order twice (sequentially and concurrently) restores stock only once.
5. Multi-branch web checkout allocates from the chosen branch first, then other
   branches, compensates on insufficient total stock, and restores to recorded
   branches on cancel.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import seed_data  # noqa: E402

BASE_URL = os.environ.get("TECHCORE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")


def http_json(method: str, path: str, body=None, headers=None, timeout: float = 15.0):
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "application/json"}
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"detail": raw}
        return err.code, parsed


def admin_login() -> dict:
    status, body = http_json(
        "POST",
        "/api/admin/login",
        {
            "identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"],
            "password": seed_data.DEMO_ADMIN_PASSWORD,
        },
    )
    assert status == 200 and body.get("ok") and body.get("token"), f"Admin login failed: {status} {body}"
    return {"X-Admin-Token": body["token"]}


def get_bridge_state(admin_headers: dict):
    status, data = http_json("GET", "/api/bridge/state", headers=admin_headers)
    assert status == 200, f"GET /api/bridge/state failed: HTTP {status} {data}"
    return data


def get_sku_stock(state: dict, sku: str, branch: str) -> int:
    return int((state.get("inventory") or {}).get(sku, {}).get(branch, 0))


def main() -> int:
    failures = []

    def check(cond: bool, msg: str):
        if cond:
            print(f"  [PASS] {msg}")
        else:
            failures.append(msg)
            print(f"  [FAIL] {msg}")

    # 0. Health check & Admin sign-in
    status, health = http_json("GET", "/api/health")
    assert status == 200 and health.get("ok"), f"Server unhealthy at {BASE_URL}: {status} {health}"
    admin_hdr = admin_login()

    # Create a dedicated unique test SKU (no /api/cluster/reset needed, safe to re-run)
    run_tag = f"{int(time.time()) % 100000}-{uuid.uuid4().hex[:6].upper()}"
    test_sku = f"TEST-CONC-{run_tag}"
    stock_k = 5
    parallel_n = 12
    branch = "HCM01"
    other_branch = "HN01"

    print(f"\n[Setup] Creating isolated test SKU {test_sku} with stock k={stock_k} on {branch}")
    seed_status, seed_res = http_json(
        "POST",
        "/api/bridge/sync",
        {
            "customProducts": [
                {
                    "sku": test_sku,
                    "name": f"Linh kiện kiểm thử đồng thời {run_tag}",
                    "category": "VGA",
                    "brand": "TechToYou",
                    "price": 1000000,
                    "warranty": 24,
                    "minStock": 1,
                    "section": "component",
                    "segment": "VGA",
                    "isCustom": True,
                }
            ],
            "inventory": {test_sku: {branch: 0, other_branch: 0}},
        },
        headers=admin_hdr,
    )
    assert seed_status == 200 and seed_res.get("ok"), f"Failed seeding test SKU: {seed_status} {seed_res}"

    imp_status, imp_res = http_json(
        "POST",
        "/api/inventory/import",
        {
            "branch": branch,
            "supplierId": "NCC-FPT",
            "staffId": "NV-01",
            "sku": test_sku,
            "qty": stock_k,
            "cost": 800000,
            "note": f"Setup concurrent test {run_tag}",
        },
        headers=admin_hdr,
    )
    assert imp_status == 200 and imp_res.get("ok"), f"Import stock failed: {imp_status} {imp_res}"

    # Capture stale state BEFORE any sales (stock == k, none of the upcoming orders exist)
    stale_state = get_bridge_state(admin_hdr)
    check(
        get_sku_stock(stale_state, test_sku, branch) == stock_k,
        f"Initial stock of {test_sku} on {branch} is {stock_k}",
    )

    # ------------------------------------------------------------------
    # 1. N parallel POS sales (N > k) -> exactly k successes, final stock 0, k distinct IDs
    # ------------------------------------------------------------------
    print(f"\n[Test 1] {parallel_n} parallel POS sales on stock k={stock_k}")
    barrier = threading.Barrier(parallel_n)

    def run_pos_sale(idx: int):
        barrier.wait(timeout=10)
        return http_json(
            "POST",
            "/api/orders/pos",
            {
                "branch": branch,
                "customerId": "KH-001",
                "customerName": "Lê Minh Quân",
                "customerPhone": "0908 412 889",
                "staffId": "NV-02",
                "orderType": "Bán lẻ",
                "paymentMethod": "Tiền mặt",
                "items": [{"sku": test_sku, "qty": 1, "price": 1000000}],
                "clientRequestId": f"pos-conc-{run_tag}-{idx}",
            },
            headers=admin_hdr,
        )

    with ThreadPoolExecutor(max_workers=parallel_n) as pool:
        results = list(pool.map(run_pos_sale, range(parallel_n)))

    successes = [body for code, body in results if code == 200 and body.get("ok")]
    rejections = [(code, body) for code, body in results if code != 200]
    order_ids = [b["order"]["id"] for b in successes]

    check(len(successes) == stock_k, f"Exactly k={stock_k} parallel POS sales succeeded (got {len(successes)})")
    check(
        len(rejections) == parallel_n - stock_k and all(c == 409 for c, _ in rejections),
        f"Remaining {parallel_n - stock_k} sales rejected with HTTP 409 (got {[c for c, _ in rejections]})",
    )
    check(len(set(order_ids)) == stock_k, f"All {stock_k} order IDs are distinct ({order_ids})")

    after_sales = get_bridge_state(admin_hdr)
    after_stock = get_sku_stock(after_sales, test_sku, branch)
    present_ids = {o["id"] for o in after_sales.get("orders") or []}
    check(after_stock == 0, f"Final stock of {test_sku} on {branch} is 0 (got {after_stock})")
    check(all(oid in present_ids for oid in order_ids), "All k orders exist in /api/bridge/state")

    # ------------------------------------------------------------------
    # 2. Stale /api/bridge/sync must NOT restore stock or remove orders
    # ------------------------------------------------------------------
    print("\n[Test 2] Stale /api/bridge/sync payload after sales")
    sync_status, sync_res = http_json("POST", "/api/bridge/sync", stale_state, headers=admin_hdr)
    check(sync_status == 200 and sync_res.get("ok"), f"Stale /api/bridge/sync returned HTTP {sync_status}")

    after_stale = get_bridge_state(admin_hdr)
    stale_check_stock = get_sku_stock(after_stale, test_sku, branch)
    stale_present_ids = {o["id"] for o in after_stale.get("orders") or []}
    check(stale_check_stock == 0, f"Stock stayed 0 after stale /api/bridge/sync (got {stale_check_stock})")
    check(
        all(oid in stale_present_ids for oid in order_ids),
        "All k orders survived stale /api/bridge/sync",
    )

    # ------------------------------------------------------------------
    # 3. Repeated clientRequestId gives one order and does not decrement again
    # ------------------------------------------------------------------
    print("\n[Test 3] Idempotent clientRequestId (sequential & parallel retries)")
    imp2_status, _ = http_json(
        "POST",
        "/api/inventory/import",
        {
            "branch": branch,
            "supplierId": "NCC-FPT",
            "staffId": "NV-01",
            "sku": test_sku,
            "qty": 2,
            "cost": 800000,
            "note": f"Idempotency test stock {run_tag}",
        },
        headers=admin_hdr,
    )
    assert imp2_status == 200, "Failed importing 2 units for idempotency test"

    idem_key = f"pos-idem-{run_tag}"
    idem_payload = {
        "branch": branch,
        "customerId": "KH-001",
        "customerName": "Lê Minh Quân",
        "customerPhone": "0908 412 889",
        "staffId": "NV-02",
        "orderType": "Bán lẻ",
        "paymentMethod": "Chuyển khoản",
        "items": [{"sku": test_sku, "qty": 1, "price": 1000000}],
        "clientRequestId": idem_key,
    }

    c1, b1 = http_json("POST", "/api/orders/pos", idem_payload, headers=admin_hdr)
    c2, b2 = http_json("POST", "/api/orders/pos", idem_payload, headers=admin_hdr)

    idem_barrier = threading.Barrier(3)

    def repeat_idem(_):
        idem_barrier.wait(timeout=10)
        return http_json("POST", "/api/orders/pos", idem_payload, headers=admin_hdr)

    with ThreadPoolExecutor(max_workers=3) as pool:
        parallel_idem = list(pool.map(repeat_idem, range(3)))

    all_idem_ok = (c1 == 200 and c2 == 200 and all(c == 200 for c, _ in parallel_idem))
    idem_ids = {b1["order"]["id"], b2["order"]["id"], *(b["order"]["id"] for _, b in parallel_idem)}
    after_idem = get_bridge_state(admin_hdr)
    idem_stock = get_sku_stock(after_idem, test_sku, branch)
    matching_orders = [o for o in after_idem.get("orders") or [] if o["id"] == b1["order"]["id"]]

    check(all_idem_ok and len(idem_ids) == 1, f"All repeated requests returned the exact same order ID ({idem_ids})")
    check(idem_stock == 1, f"Stock decremented once from 2 to 1 (got {idem_stock})")
    check(len(matching_orders) == 1, f"Exactly 1 order stored for repeated clientRequestId (got {len(matching_orders)})")

    # ------------------------------------------------------------------
    # 4. Cancelling twice restores stock once (sequential & concurrent)
    # ------------------------------------------------------------------
    print("\n[Test 4] Cancelling twice restores stock once")
    web_c, web_b = http_json(
        "POST",
        "/api/orders/web",
        {
            "branch": branch,
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "phone": "0908 412 889",
            "address": "Giao tận nơi: 42 Pasteur, Q.1",
            "paymentMethod": "COD",
            "items": [{"sku": test_sku, "name": "Test Item", "qty": 1, "price": 1000000}],
            "clientRequestId": f"web-cancel-seq-{run_tag}",
        },
    )
    assert web_c == 200 and web_b.get("ok"), f"Web order creation failed: {web_c} {web_b}"
    web_oid = web_b["order"]["id"]
    check(
        get_sku_stock(get_bridge_state(admin_hdr), test_sku, branch) == 0,
        f"Web order {web_oid} decremented stock from 1 to 0",
    )

    can1_c, can1_b = http_json("POST", f"/api/orders/{web_oid}/cancel", {"branch": branch}, headers=admin_hdr)
    can2_c, can2_b = http_json("POST", f"/api/orders/{web_oid}/cancel", {"branch": branch}, headers=admin_hdr)
    stock_after_seq_cancel = get_sku_stock(get_bridge_state(admin_hdr), test_sku, branch)
    check(can1_c == 200 and can1_b.get("ok"), f"First cancel of {web_oid} succeeded (HTTP {can1_c})")
    check(can2_c == 409, f"Second cancel of {web_oid} rejected with HTTP 409 (got {can2_c})")
    check(stock_after_seq_cancel == 1, f"Stock restored exactly once to 1 (got {stock_after_seq_cancel})")

    # Concurrent cancel test (4 threads cancelling the same order simultaneously)
    web2_c, web2_b = http_json(
        "POST",
        "/api/orders/web",
        {
            "branch": branch,
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "phone": "0908 412 889",
            "address": "Giao tận nơi: 42 Pasteur, Q.1",
            "paymentMethod": "COD",
            "items": [{"sku": test_sku, "name": "Test Item", "qty": 1, "price": 1000000}],
            "clientRequestId": f"web-cancel-conc-{run_tag}",
        },
    )
    assert web2_c == 200 and web2_b.get("ok"), f"Second web order failed: {web2_c} {web2_b}"
    web2_oid = web2_b["order"]["id"]

    cancel_barrier = threading.Barrier(4)

    def run_cancel(_):
        cancel_barrier.wait(timeout=10)
        return http_json("POST", f"/api/orders/{web2_oid}/cancel", {"branch": branch}, headers=admin_hdr)

    with ThreadPoolExecutor(max_workers=4) as pool:
        cancel_results = list(pool.map(run_cancel, range(4)))

    cancel_ok = [c for c, b in cancel_results if c == 200 and b.get("ok")]
    cancel_rej = [c for c, _ in cancel_results if c == 409]
    stock_after_conc_cancel = get_sku_stock(get_bridge_state(admin_hdr), test_sku, branch)
    check(
        len(cancel_ok) == 1 and len(cancel_rej) == 3,
        f"Concurrent cancel: 1 succeeded, 3 rejected with 409 (got {[c for c, _ in cancel_results]})",
    )
    check(
        stock_after_conc_cancel == 1,
        f"Stock after 4 concurrent cancels is 1 (got {stock_after_conc_cancel})",
    )

    # ------------------------------------------------------------------
    # 5. Multi-branch Web checkout: allocation, compensation, per-branch cancel restore
    # ------------------------------------------------------------------
    print("\n[Test 5] Multi-branch Web checkout, compensation & per-branch cancel restore")
    imp_other_c, _ = http_json(
        "POST",
        "/api/inventory/import",
        {
            "branch": other_branch,
            "supplierId": "NCC-TLC",
            "staffId": "NV-05",
            "sku": test_sku,
            "qty": 1,
            "cost": 800000,
            "note": f"Cross-branch web test {run_tag}",
        },
        headers=admin_hdr,
    )
    assert imp_other_c == 200, "Failed importing 1 unit on secondary branch"

    # Attempt qty=3 when HCM01=1 and HN01=1 -> must fail and compensate both branches
    over_c, _ = http_json(
        "POST",
        "/api/orders/web",
        {
            "branch": branch,
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "phone": "0908 412 889",
            "address": "Giao tận nơi: 42 Pasteur, Q.1",
            "paymentMethod": "COD",
            "items": [{"sku": test_sku, "name": "Test Item", "qty": 3, "price": 1000000}],
            "clientRequestId": f"web-over-{run_tag}",
        },
    )
    st_over = get_bridge_state(admin_hdr)
    check(over_c == 409, f"Over-stock cross-branch web order rejected with HTTP 409 (got {over_c})")
    check(
        get_sku_stock(st_over, test_sku, branch) == 1 and get_sku_stock(st_over, test_sku, other_branch) == 1,
        "Compensation restored both branches to (1, 1) after failed cross-branch web order",
    )

    # Order qty=2 -> takes 1 from HCM01 and 1 from HN01
    cross_c, cross_b = http_json(
        "POST",
        "/api/orders/web",
        {
            "branch": branch,
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "phone": "0908 412 889",
            "address": "Giao tận nơi: 42 Pasteur, Q.1",
            "paymentMethod": "COD",
            "items": [{"sku": test_sku, "name": "Test Item", "qty": 2, "price": 1000000}],
            "clientRequestId": f"web-cross-{run_tag}",
        },
    )
    assert cross_c == 200 and cross_b.get("ok"), f"Cross-branch web order failed: {cross_c} {cross_b}"
    cross_oid = cross_b["order"]["id"]
    allocs = cross_b["order"]["items"][0].get("allocations") or []
    alloc_map = {a["branch"]: a["qty"] for a in allocs}
    st_cross = get_bridge_state(admin_hdr)
    check(
        alloc_map == {branch: 1, other_branch: 1},
        f"Cross-branch allocations recorded on item snapshot ({alloc_map})",
    )
    check(
        get_sku_stock(st_cross, test_sku, branch) == 0 and get_sku_stock(st_cross, test_sku, other_branch) == 0,
        "Cross-branch web order decremented both branches to (0, 0)",
    )

    # Cancel cross-branch order -> restores 1 to HCM01 and 1 to HN01; second cancel rejected
    cc1, _ = http_json("POST", f"/api/orders/{cross_oid}/cancel", {"branch": branch}, headers=admin_hdr)
    cc2, _ = http_json("POST", f"/api/orders/{cross_oid}/cancel", {"branch": branch}, headers=admin_hdr)
    st_cc = get_bridge_state(admin_hdr)
    check(cc1 == 200 and cc2 == 409, f"Cross-branch cancel succeeded once then rejected (HTTP {cc1}, {cc2})")
    check(
        get_sku_stock(st_cc, test_sku, branch) == 1 and get_sku_stock(st_cc, test_sku, other_branch) == 1,
        "Cross-branch cancel restored stock to recorded branches (1, 1)",
    )

    http_json("POST", "/api/admin/logout", headers=admin_hdr)

    print("\n=== SUMMARY ===")
    if failures:
        print(f"FAILED ({len(failures)} assertion(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL CONCURRENT SALES TESTS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
