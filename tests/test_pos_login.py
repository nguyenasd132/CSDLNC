#!/usr/bin/env python3
"""
POS Staff Authentication & Branch Enforcement Test Suite.

Standard library only. Runs against a live server specified by TECHCORE_BASE_URL
(default: http://127.0.0.1:8080) without calling /api/cluster/reset.

Verifies:
1. Missing or invalid POS token returns HTTP 401 across all /api/pos/* endpoints.
2. Wrong password returns HTTP 401; built-in ADMIN (branch ALL) is rejected (403).
3. Valid staff login returns a 12-hour session token bound to the staff's branch.
4. A POS sale sent with branch A's token claiming branch B & staff B is recorded
   in branch A under staff A (and only branch A's stock decreases).
5. Cross-branch transfer rules: branch B cannot dispatch a transfer branch A must
   send (403); branch A cannot receive a transfer meant for branch B (403).
6. Cross-branch order rules: branch B cannot change status or cancel branch A's
   order (403), while branch A can.
7. Repeated failed login attempts trigger per-account lockout (HTTP 429).
8. After sign-out (/api/pos/logout), the revoked token is immediately unusable (401).
"""

import json
import os
import sys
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
            return resp.status, json.loads(raw) if raw else {}, dict(resp.headers)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"detail": raw}
        return err.code, parsed, dict(err.headers)


def get_bridge_state(admin_headers: dict):
    status, data, _ = http_json("GET", "/api/bridge/state", headers=admin_headers)
    assert status == 200, f"GET /api/bridge/state failed: HTTP {status} {data}"
    return data


def admin_login() -> dict:
    status, body, _ = http_json(
        "POST",
        "/api/admin/login",
        {
            "identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"],
            "password": seed_data.DEMO_ADMIN_PASSWORD,
        },
    )
    assert status == 200 and body.get("ok") and body.get("token"), f"Admin login failed: {status} {body}"
    return {"X-Admin-Token": body["token"]}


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

    # 0. Health check & Admin session for test setup/verification
    h_status, h_body, _ = http_json("GET", "/api/health")
    assert h_status == 200 and h_body.get("ok"), f"Server unhealthy at {BASE_URL}: {h_status} {h_body}"
    admin_hdr = admin_login()

    demo_pw = seed_data.DEMO_POS_STAFF_PASSWORD
    acc_by_branch = {a["branch"]: a for a in seed_data.DEMO_POS_STAFF_ACCOUNTS}
    acc_a = acc_by_branch["HCM01"]
    acc_b = acc_by_branch["HN01"]

    run_tag = f"{int(time.time()) % 100000}-{uuid.uuid4().hex[:6].upper()}"
    test_sku = f"TEST-POSAUTH-{run_tag}"

    # ------------------------------------------------------------------
    # 1. Missing or invalid token -> 401
    # ------------------------------------------------------------------
    print("\n[Test 1] Missing or invalid POS token returns HTTP 401")
    unauth_checks = [
        ("GET", "/api/pos/me", None),
        ("GET", "/api/pos/state", None),
        ("POST", "/api/pos/orders", {"items": [{"sku": "GPU-NV4070S", "qty": 1}]}),
        ("POST", "/api/pos/orders/DH-FAKE-01/status", {"status": "Hoàn thành"}),
        ("POST", "/api/pos/orders/DH-FAKE-01/cancel", {}),
        ("POST", "/api/pos/transfers", {"from": "HCM01", "sku": "GPU-NV4070S", "qty": 1}),
        ("POST", "/api/pos/transfers/DC-FAKE-01/dispatch", {}),
        ("POST", "/api/pos/transfers/DC-FAKE-01/receive", {}),
        ("POST", "/api/pos/transfers/DC-FAKE-01/cancel", {}),
        ("POST", "/api/pos/customers", {"name": "Test", "phone": "0900000001"}),
    ]
    for method, path, payload in unauth_checks:
        code, _, _ = http_json(method, path, payload)
        check(code == 401, f"{method} {path} without token -> 401 (got {code})")

    bad_tok_code, _, _ = http_json("GET", "/api/pos/state", headers={"X-POS-Token": "invalid-token-" + run_tag})
    check(bad_tok_code == 401, f"GET /api/pos/state with bogus token -> 401 (got {bad_tok_code})")

    # ------------------------------------------------------------------
    # 2. Wrong password -> 401; built-in ADMIN account rejected -> 403
    # ------------------------------------------------------------------
    print("\n[Test 2] Wrong password returns 401 and built-in ADMIN is rejected on POS")
    wp_code, wp_body, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": acc_a["staffId"], "password": "wrong-password-123"},
    )
    check(wp_code == 401 and not wp_body.get("token"), f"Wrong password for {acc_a['staffId']} -> 401 (got {wp_code})")

    adm1_code, adm1_body, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": "admin", "password": seed_data.DEMO_ADMIN_PASSWORD},
    )
    check(adm1_code == 403 and not adm1_body.get("token"), f"Built-in ADMIN ('admin') rejected -> 403 (got {adm1_code})")

    adm2_code, adm2_body, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": "admin@techtoyou.vn", "password": seed_data.DEMO_ADMIN_PASSWORD},
    )
    check(
        adm2_code == 403 and not adm2_body.get("token"),
        f"Built-in ADMIN ('admin@techtoyou.vn') rejected -> 403 (got {adm2_code})",
    )

    empty_id_code, _, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": "", "password": seed_data.DEMO_ADMIN_PASSWORD},
    )
    check(empty_id_code in (400, 401, 403), f"Empty identifier with admin password rejected (got {empty_id_code})")

    # ------------------------------------------------------------------
    # 3. Valid sign-in for Branch A (HCM01) and Branch B (HN01)
    # ------------------------------------------------------------------
    print("\n[Test 3] Valid staff sign-in for HCM01 and HN01")
    la_code, la_body, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": acc_a["staffId"], "password": demo_pw},
    )
    assert la_code == 200 and la_body.get("ok") and la_body.get("token"), f"Branch A login failed: {la_code} {la_body}"
    token_a = la_body["token"]
    hdr_a = {"X-POS-Token": token_a}
    check(
        la_body["staff"]["branch"] == "HCM01"
        and la_body["staff"]["id"] == acc_a["staffId"]
        and la_body.get("expiresInSeconds") == 12 * 3600,
        f"Branch A login succeeded for {acc_a['staffId']} (branch={la_body['staff']['branch']}, ttl={la_body.get('expiresInSeconds')}s)",
    )

    lb_code, lb_body, _ = http_json(
        "POST",
        "/api/pos/login",
        {"identifier": acc_b["email"], "password": demo_pw},
    )
    assert lb_code == 200 and lb_body.get("ok") and lb_body.get("token"), f"Branch B login failed: {lb_code} {lb_body}"
    token_b = lb_body["token"]
    hdr_b = {"X-POS-Token": token_b}
    check(
        lb_body["staff"]["branch"] == "HN01" and lb_body["staff"]["id"] == acc_b["staffId"],
        f"Branch B login by email succeeded for {acc_b['staffId']} (branch={lb_body['staff']['branch']})",
    )

    me_code, me_body, _ = http_json("GET", "/api/pos/me", headers={"Authorization": f"Bearer {token_a}"})
    check(
        me_code == 200 and me_body.get("staff", {}).get("branch") == "HCM01",
        f"GET /api/pos/me accepts Authorization Bearer token (got {me_code})",
    )

    st_a_code, st_a_body, _ = http_json("GET", "/api/pos/state", headers=hdr_a)
    check(
        st_a_code == 200 and st_a_body.get("currentBranch") == "HCM01",
        f"GET /api/pos/state returns HCM01-scoped state for branch A token (got {st_a_code})",
    )

    # ------------------------------------------------------------------
    # Setup isolated test SKU with stock=3 in both HCM01 and HN01
    # ------------------------------------------------------------------
    print(f"\n[Setup] Creating isolated SKU {test_sku} with stock=3 on HCM01 and HN01")
    s_code, s_body, _ = http_json(
        "POST",
        "/api/bridge/sync",
        {
            "customProducts": [
                {
                    "sku": test_sku,
                    "name": f"Sản phẩm kiểm thử POS Auth {run_tag}",
                    "category": "RAM",
                    "brand": "TechToYou",
                    "price": 1500000,
                    "warranty": 24,
                    "minStock": 1,
                    "section": "component",
                    "segment": "RAM",
                    "isCustom": True,
                }
            ],
            "inventory": {test_sku: {"HCM01": 0, "HN01": 0}},
        },
        headers=admin_hdr,
    )
    assert s_code == 200 and s_body.get("ok"), f"Seed test SKU failed: {s_code} {s_body}"

    for b_code, staff_id in (("HCM01", "NV-01"), ("HN01", "NV-05")):
        imp_code, imp_body, _ = http_json(
            "POST",
            "/api/inventory/import",
            {
                "branch": b_code,
                "supplierId": "NCC-FPT",
                "staffId": staff_id,
                "sku": test_sku,
                "qty": 3,
                "cost": 1000000,
                "note": f"Setup POS auth test {run_tag}",
            },
            headers=admin_hdr,
        )
        assert imp_code == 200 and imp_body.get("ok"), f"Import to {b_code} failed: {imp_code} {imp_body}"

    # ------------------------------------------------------------------
    # 4. Branch A token claiming branch B & staff B records sale in A under staff A
    # ------------------------------------------------------------------
    print("\n[Test 4] Sale with HCM01 token spoofing HN01 & NV-06 is recorded in HCM01 under NV-02")
    sale_code, sale_body, _ = http_json(
        "POST",
        "/api/pos/orders",
        {
            "branch": "HN01",
            "staffId": acc_b["staffId"],
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "customerPhone": "0908 412 889",
            "paymentMethod": "Tiền mặt",
            "items": [{"sku": test_sku, "qty": 1, "price": 1500000}],
            "clientRequestId": f"pos-auth-spoof-{run_tag}",
        },
        headers=hdr_a,
    )
    assert sale_code == 200 and sale_body.get("ok"), f"POS sale failed: {sale_code} {sale_body}"
    recorded_order = sale_body["order"]
    check(
        recorded_order["branch"] == "HCM01",
        f"Sale branch forced to session branch HCM01 (got {recorded_order['branch']})",
    )
    check(
        recorded_order["staffId"] == acc_a["staffId"],
        f"Sale staffId forced to session staff {acc_a['staffId']} (got {recorded_order['staffId']})",
    )
    after_sale_state = get_bridge_state(admin_hdr)
    check(
        get_sku_stock(after_sale_state, test_sku, "HCM01") == 2
        and get_sku_stock(after_sale_state, test_sku, "HN01") == 3,
        "Only HCM01 stock decremented (3 -> 2) while HN01 stayed 3",
    )

    # ------------------------------------------------------------------
    # 5. Transfer enforcement: B cannot dispatch A's outgoing transfer; A cannot receive B's incoming transfer
    # ------------------------------------------------------------------
    print("\n[Test 5] Cross-branch transfer enforcement")
    tr_code, tr_body, _ = http_json(
        "POST",
        "/api/pos/transfers",
        {
            "from": "HCM01",
            "to": "HCM01",  # spoofed, must be ignored and set to session branch HN01
            "initStatus": "Đang vận chuyển",  # spoofed, must be ignored and forced to 'Chờ duyệt'
            "actorBranch": "HCM01",  # spoofed, must be ignored
            "sku": test_sku,
            "qty": 1,
            "note": f"Test transfer {run_tag}",
        },
        headers=hdr_b,
    )
    assert tr_code == 200 and tr_body.get("ok"), f"Transfer request failed: {tr_code} {tr_body}"
    tr_obj = tr_body["transfer"]
    tr_id = tr_obj["id"]
    check(
        tr_obj["from"] == "HCM01" and tr_obj["to"] == "HN01" and tr_obj["status"] == "Chờ duyệt",
        f"Transfer request forced to -> HN01 & 'Chờ duyệt' (got {tr_obj['from']}->{tr_obj['to']}, {tr_obj['status']})",
    )

    bad_disp_code, _, _ = http_json(
        "POST",
        f"/api/pos/transfers/{tr_id}/dispatch",
        {"actorBranch": "HCM01"},
        headers=hdr_b,
    )
    check(bad_disp_code == 403, f"Staff of HN01 cannot dispatch HCM01->HN01 transfer -> 403 (got {bad_disp_code})")

    ok_disp_code, ok_disp_body, _ = http_json(
        "POST",
        f"/api/pos/transfers/{tr_id}/dispatch",
        {},
        headers=hdr_a,
    )
    check(
        ok_disp_code == 200 and ok_disp_body.get("transfer", {}).get("status") == "Đang vận chuyển",
        f"Staff of HCM01 dispatched transfer {tr_id} -> 200 (got {ok_disp_code})",
    )

    bad_recv_code, _, _ = http_json(
        "POST",
        f"/api/pos/transfers/{tr_id}/receive",
        {"actorBranch": "HN01"},
        headers=hdr_a,
    )
    check(bad_recv_code == 403, f"Staff of HCM01 cannot receive HCM01->HN01 transfer -> 403 (got {bad_recv_code})")

    ok_recv_code, ok_recv_body, _ = http_json(
        "POST",
        f"/api/pos/transfers/{tr_id}/receive",
        {},
        headers=hdr_b,
    )
    check(
        ok_recv_code == 200 and ok_recv_body.get("transfer", {}).get("status") == "Đã nhập kho",
        f"Staff of HN01 received transfer {tr_id} -> 200 (got {ok_recv_code})",
    )

    # ------------------------------------------------------------------
    # 6. Cross-branch order enforcement: B cannot update or cancel A's order
    # ------------------------------------------------------------------
    print("\n[Test 6] Cross-branch web order enforcement")
    wo_code, wo_body, _ = http_json(
        "POST",
        "/api/orders/web",
        {
            "branch": "HCM01",
            "customerId": "KH-001",
            "customerName": "Lê Minh Quân",
            "phone": "0908 412 889",
            "address": "42 Pasteur, Q.1, TP.HCM",
            "paymentMethod": "COD",
            "items": [{"sku": test_sku, "name": "Test Item", "qty": 1, "price": 1500000}],
            "clientRequestId": f"web-auth-test-{run_tag}",
        },
    )
    assert wo_code == 200 and wo_body.get("ok"), f"Web order creation failed: {wo_code} {wo_body}"
    web_oid = wo_body["order"]["id"]

    bad_st_code, _, _ = http_json(
        "POST",
        f"/api/pos/orders/{web_oid}/status",
        {"status": "Đang lắp ráp", "branch": "HCM01", "staffId": acc_a["staffId"]},
        headers=hdr_b,
    )
    check(bad_st_code == 403, f"Staff of HN01 cannot update status of HCM01 order {web_oid} -> 403 (got {bad_st_code})")

    bad_can_code, _, _ = http_json(
        "POST",
        f"/api/pos/orders/{web_oid}/cancel",
        {"branch": "HCM01"},
        headers=hdr_b,
    )
    check(bad_can_code == 403, f"Staff of HN01 cannot cancel HCM01 order {web_oid} -> 403 (got {bad_can_code})")

    ok_st_code, ok_st_body, _ = http_json(
        "POST",
        f"/api/pos/orders/{web_oid}/status",
        {"status": "Đang lắp ráp"},
        headers=hdr_a,
    )
    check(
        ok_st_code == 200 and ok_st_body.get("order", {}).get("status") == "Đang lắp ráp",
        f"Staff of HCM01 updated status of {web_oid} -> 200 (got {ok_st_code})",
    )

    ok_can_code, ok_can_body, _ = http_json(
        "POST",
        f"/api/pos/orders/{web_oid}/cancel",
        {},
        headers=hdr_a,
    )
    check(
        ok_can_code == 200 and ok_can_body.get("status") == "Đã hủy",
        f"Staff of HCM01 cancelled {web_oid} -> 200 (got {ok_can_code})",
    )

    # ------------------------------------------------------------------
    # 7. Authenticated add customer
    # ------------------------------------------------------------------
    print("\n[Test 7] Authenticated add customer via /api/pos/customers")
    unique_phone = f"0988{int(time.time() * 10) % 1000000:06d}"
    cust_code, cust_body, _ = http_json(
        "POST",
        "/api/pos/customers",
        {"name": f"Khách POS {run_tag}", "phone": unique_phone, "email": "", "address": "Q.1, TP.HCM"},
        headers=hdr_a,
    )
    check(cust_code == 200 and cust_body.get("ok"), f"POST /api/pos/customers succeeded -> 200 (got {cust_code})")

    # ------------------------------------------------------------------
    # 8. Lockout after repeated failed login attempts (5 failures -> 429)
    # ------------------------------------------------------------------
    print("\n[Test 8] Lockout after repeated failed login attempts")
    lock_id = f"lockout-probe-{run_tag}@techtoyou.vn"
    fail_codes = []
    for idx in range(5):
        c, _, hdrs = http_json("POST", "/api/pos/login", {"identifier": lock_id, "password": f"badpw-{idx}"})
        fail_codes.append((c, hdrs.get("Retry-After") or hdrs.get("retry-after")))

    check(
        [c for c, _ in fail_codes[:4]] == [401, 401, 401, 401],
        f"First 4 failed attempts return 401 (got {[c for c, _ in fail_codes[:4]]})",
    )
    check(
        fail_codes[4][0] == 429 and bool(fail_codes[4][1]),
        f"5th failed attempt triggers lockout 429 with Retry-After (got {fail_codes[4]})",
    )
    locked_next_code, _, _ = http_json("POST", "/api/pos/login", {"identifier": lock_id, "password": "another-attempt"})
    check(locked_next_code == 429, f"Subsequent attempt during lockout stays blocked with 429 (got {locked_next_code})")

    # ------------------------------------------------------------------
    # 9. Token unusable immediately after sign-out
    # ------------------------------------------------------------------
    print("\n[Test 9] Token unusable after sign-out")
    lo_a_code, lo_a_body, _ = http_json("POST", "/api/pos/logout", headers=hdr_a)
    check(lo_a_code == 200 and lo_a_body.get("ok"), f"POST /api/pos/logout for branch A -> 200 (got {lo_a_code})")

    after_lo_me, _, _ = http_json("GET", "/api/pos/me", headers=hdr_a)
    after_lo_st, _, _ = http_json("GET", "/api/pos/state", headers=hdr_a)
    after_lo_ord, _, _ = http_json(
        "POST",
        "/api/pos/orders",
        {"items": [{"sku": test_sku, "qty": 1}]},
        headers=hdr_a,
    )
    check(
        after_lo_me == 401 and after_lo_st == 401 and after_lo_ord == 401,
        f"Signed-out token rejected with 401 on /me, /state, /orders (got {after_lo_me}, {after_lo_st}, {after_lo_ord})",
    )

    still_b_code, _, _ = http_json("GET", "/api/pos/me", headers=hdr_b)
    check(still_b_code == 200, f"Other staff session (branch B) unaffected by branch A sign-out (got {still_b_code})")

    http_json("POST", "/api/pos/logout", headers=hdr_b)
    after_lo_b, _, _ = http_json("GET", "/api/pos/me", headers=hdr_b)
    check(after_lo_b == 401, f"Branch B token rejected with 401 after sign-out (got {after_lo_b})")
    http_json("POST", "/api/admin/logout", headers=admin_hdr)

    print("\n=== SUMMARY ===")
    if failures:
        print(f"FAILED ({len(failures)} assertion(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL POS LOGIN & BRANCH ENFORCEMENT TESTS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
