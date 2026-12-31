#!/usr/bin/env python3
"""
Security Hardening Test Suite for TechToYou Distributed Shop & Admin ERP.

Standard library only. Runs against a live server specified by TECHCORE_BASE_URL
(default: http://127.0.0.1:8080) without calling /api/cluster/reset.

Verifies:
1. Anonymous callers are refused (HTTP 401) across all protected admin, bridge,
   cluster, staff, POS, media write/admin, unstructured, unified search, and
   customer personal endpoints.
2. Public storefront endpoints succeed without login and expose only product
   catalogue & stock (never customers, orders, staff, warranties, serials, or hashes).
3. Server computes prices, discounts, totals, and identity on guest checkout,
   authenticated customer checkout, and POS sales (spoofed price/customer/branch
   values from the browser are ignored).
4. Customer callers are isolated to their own account, orders, profile, personal
   search, and private order media (403 on other customers and all staff/admin APIs).
5. POS cashiers are refused (403) on admin/ERP/cluster/media-write/unified-search
   APIs and scoped strictly to their own branch.
6. Branch-scoped ERP staff (tech/sales) are refused (403) on cluster/maintenance,
   staff account creation, inventory import, RBAC/branch/staff sync, other-branch
   orders/media/unified-search, and role-disallowed actions.
7. Private order/warranty media at /api/media/hash/{sha256} enforces access control
   (anonymous -> 401, other customer -> 403, other branch -> 403, owning customer
   and same-branch staff and system admin -> 200).
8. No JSON response across any endpoint contains password fields or PBKDF2 hashes.
"""

import base64
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import seed_data  # noqa: E402

BASE_URL = os.environ.get("TECHCORE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")


def http_raw(method: str, path: str, body=None, headers=None, timeout: float = 15.0):
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "*/*"}
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read(), dict(err.headers)


def http_json(method: str, path: str, body=None, headers=None, timeout: float = 15.0):
    status, raw, resp_headers = http_raw(method, path, body=body, headers=headers, timeout=timeout)
    text = raw.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text) if text else {}
    except Exception:
        parsed = {"raw": text}
    return status, parsed, resp_headers


def make_unique_png_data_url(tag: str) -> str:
    """Create a valid 1x1 PNG with a unique tEXt chunk so its SHA-256 never collides with public assets."""
    def _chunk(ctype: bytes, cdata: bytes) -> bytes:
        crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        return struct.pack(">I", len(cdata)) + ctype + cdata + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    idat = _chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
    text = _chunk(b"tEXt", b"Comment\x00" + tag.encode("utf-8"))
    iend = _chunk(b"IEND", b"")
    png_bytes = sig + ihdr + text + idat + iend
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")


def find_secret_leaks(obj, path="$"):
    """Recursively find any key mentioning password or any value containing a PBKDF2 hash."""
    leaks = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            child_path = f"{path}.{k}"
            if "password" in kl:
                leaks.append(f"sensitive key at {child_path}")
            leaks.extend(find_secret_leaks(v, child_path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            leaks.extend(find_secret_leaks(item, f"{path}[{idx}]"))
    elif isinstance(obj, str):
        if "pbkdf2$" in obj.lower():
            leaks.append(f"pbkdf2 hash value at {path}")
    return leaks


def main() -> int:
    failures = []
    audited_payloads = []
    tokens_to_revoke = []

    def check(cond: bool, msg: str):
        if cond:
            print(f"  [PASS] {msg}")
        else:
            failures.append(msg)
            print(f"  [FAIL] {msg}")

    def record_audit(label: str, payload):
        audited_payloads.append((label, payload))

    run_tag = f"{int(time.time()) % 100000}-{uuid.uuid4().hex[:6].upper()}"

    try:
        # ------------------------------------------------------------------
        # 0. Health check
        # ------------------------------------------------------------------
        h_code, h_body, _ = http_json("GET", "/api/health")
        assert h_code == 200 and h_body.get("ok"), f"Server unhealthy at {BASE_URL}: {h_code} {h_body}"
        record_audit("GET /api/health", h_body)

        # ------------------------------------------------------------------
        # 1. Anonymous caller refused (401) on all protected endpoints
        # ------------------------------------------------------------------
        print("\n[Test 1] Anonymous callers refused (401) across all protected APIs")
        anon_checks = [
            ("GET", "/api/admin/me", None),
            ("GET", "/api/bridge/state", None),
            ("POST", "/api/bridge/sync", {"branches": []}),
            ("GET", "/api/cluster/status", None),
            ("POST", "/api/cluster/query-demo", {"mode": "partition_pruning", "branch_id": 1}),
            ("GET", "/api/cluster/routines", None),
            ("POST", "/api/cluster/run-routine", {"routine": "upgrade_tiers", "branch_id": 1}),
            ("POST", "/api/cluster/reset", None),
            ("POST", "/api/orders/pos", {"branch": "HCM01", "items": [{"sku": "RAM-COR32D5", "qty": 1}]}),
            ("POST", "/api/orders/DH-2611-084/status", {"status": "Hoàn thành"}),
            ("POST", "/api/orders/DH-2611-084/cancel", {"branch": "HCM01"}),
            ("PUT", "/api/orders/DH-2611-084/photos", {"buildPhotos": [], "branch": "HCM01"}),
            ("POST", "/api/inventory/import", {"branch": "HCM01", "supplierId": "NCC-FPT", "sku": "RAM-COR32D5", "qty": 1}),
            ("POST", "/api/transfers", {"from": "HCM01", "to": "HN01", "sku": "RAM-COR32D5", "qty": 1}),
            ("POST", "/api/transfers/DC-FAKE-01/receive", None),
            ("POST", "/api/transfers/DC-FAKE-01/cancel", None),
            ("POST", "/api/customers", {"name": "Anon", "phone": "0900000099"}),
            ("POST", "/api/staff/account", {"staffId": "NV-02", "email": "x@techtoyou.vn", "password": "hacked"}),
            ("POST", "/api/pc-templates/build", {"name": "Hack PC", "price": 1000000, "branch": "HCM01", "buildQty": 1}),
            ("POST", "/api/pc-templates/TTY-PC-7800X3D/unpublish", None),
            ("POST", "/api/serials", {"serial": "SN-ANON-1", "sku": "RAM-COR32D5", "branch": "HCM01"}),
            ("DELETE", "/api/serials/SN-ANON-1", None),
            ("POST", "/api/media/upload", {"dataUrl": make_unique_png_data_url("anon"), "filename": "a.png"}),
            ("DELETE", "/api/media/entity/order/DH-2611-084", None),
            ("GET", "/api/media/outbox", None),
            ("POST", "/api/media/outbox/flush", None),
            ("POST", "/api/media/reconcile", None),
            ("GET", "/api/unstructured/record/order/DH-2611-084", None),
            ("POST", "/api/unstructured/record", {"entityType": "order", "entityId": "DH-2611-084", "branch": "HCM01"}),
            ("GET", "/api/unified/search?q=FurMark", None),
            ("GET", "/api/customer/me", None),
            ("GET", "/api/customer/orders", None),
            ("GET", "/api/customer/KH-001/profile", None),
            ("PUT", "/api/customer/KH-001/profile", {"name": "Hack", "phone": "0908412889"}),
            ("GET", "/api/customer/search?scope=personal&customer_id=KH-001", None),
            ("GET", "/api/pos/me", None),
            ("GET", "/api/pos/state", None),
            ("POST", "/api/pos/orders", {"items": [{"sku": "RAM-COR32D5", "qty": 1}]}),
        ]
        for method, path, payload in anon_checks:
            code, body, _ = http_json(method, path, payload)
            record_audit(f"ANON {method} {path}", body)
            check(code == 401, f"Anonymous {method} {path} -> 401 (got {code})")

        # ------------------------------------------------------------------
        # 2. Public storefront endpoints work without login and leak no PII/secrets
        # ------------------------------------------------------------------
        print("\n[Test 2] Public storefront endpoints expose catalogue/stock only")
        sf_code, sf_body, _ = http_json("GET", "/api/storefront/state")
        record_audit("GET /api/storefront/state", sf_body)
        forbidden_sf_keys = {
            "customers", "orders", "webOrders", "staff", "suppliers",
            "serials", "warranties", "purchaseOrders", "transfers", "rbacPerms", "staffRoles",
        }
        present_forbidden = forbidden_sf_keys.intersection(sf_body.keys())
        check(
            sf_code == 200 and bool(sf_body.get("inventory")) and not present_forbidden,
            f"GET /api/storefront/state returns 200 with inventory and no sensitive keys (leaked={present_forbidden})",
        )

        pf_code, pf_body, _ = http_json("GET", "/api/products/filter?category=VGA")
        record_audit("GET /api/products/filter", pf_body)
        check(pf_code == 200 and pf_body.get("ok"), f"GET /api/products/filter public -> 200 (got {pf_code})")

        ps_code, ps_body, _ = http_json("GET", "/api/customer/search?scope=public&q=RTX")
        record_audit("GET /api/customer/search?scope=public", ps_body)
        non_prod = [r.get("entityType") for r in (ps_body.get("results") or []) if r.get("entityType") != "product"]
        check(
            ps_code == 200 and not non_prod,
            f"Public /api/customer/search returns only products (non_prod={non_prod})",
        )

        # Sign in as system admin for setup & cleanup
        adm_code, adm_body, _ = http_json(
            "POST",
            "/api/admin/login",
            {
                "identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"],
                "password": seed_data.DEMO_ADMIN_PASSWORD,
            },
        )
        assert adm_code == 200 and adm_body.get("token"), f"System admin login failed: {adm_code} {adm_body}"
        record_audit("POST /api/admin/login (ADMIN)", adm_body)
        admin_hdr = {"X-Admin-Token": adm_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", admin_hdr))

        adm_bridge_code, adm_bridge, _ = http_json("GET", "/api/bridge/state", headers=admin_hdr)
        assert adm_bridge_code == 200, f"Admin bridge state failed: {adm_bridge_code}"
        record_audit("GET /api/bridge/state (ADMIN)", adm_bridge)

        # Pick a product with available stock for price-tampering tests
        catalog_prod = next(
            (
                p for p in (sf_body.get("products") or sf_body.get("customProducts") or [])
                if (sf_body.get("inventory") or {}).get(p["sku"], {}).get("HCM01", 0) >= 3
                and int(p.get("price") or 0) >= 1_000_000
            ),
            None,
        )
        assert catalog_prod is not None, "No in-stock product found on HCM01 for pricing checks"
        probe_sku = catalog_prod["sku"]
        real_price = int(catalog_prod["price"])

        # Guest checkout: works without login, ignores spoofed price & spoofed customerId
        guest_code, guest_body, _ = http_json(
            "POST",
            "/api/orders/web",
            {
                "branch": "HCM01",
                "customerId": "KH-001",  # spoofed — must be ignored for guest
                "customerName": f"Khách Vãng Lai {run_tag}",
                "phone": "0908 412 889",  # KH-001 phone — must NOT attach/leak KH-001
                "address": "Giao tận nơi: 100 Nguyễn Huệ, Q.1",
                "paymentMethod": "COD",
                "promoCode": "FAKEPROMO999",
                "items": [{"sku": probe_sku, "name": "Hacked 1đ", "qty": 1, "price": 1}],
                "clientRequestId": f"sec-guest-{run_tag}",
            },
        )
        record_audit("POST /api/orders/web (guest)", guest_body)
        guest_order = guest_body.get("order") or {}
        guest_item_price = int(((guest_order.get("items") or [{}])[0]).get("price") or 0)
        check(
            guest_code == 200
            and guest_item_price == real_price
            and int(guest_order.get("total") or 0) >= real_price
            and guest_order.get("customerId") is None
            and "customer" not in guest_body,
            f"Guest checkout ignores spoofed price/customerId (item_price={guest_item_price} vs {real_price}, cid={guest_order.get('customerId')})",
        )
        if guest_order.get("id"):
            http_json("POST", f"/api/orders/{guest_order['id']}/cancel", {"branch": "HCM01"}, headers=admin_hdr)

        # ------------------------------------------------------------------
        # 3. Customer isolation & authenticated web checkout pricing
        # ------------------------------------------------------------------
        print("\n[Test 3] Customer session isolation, refusal on staff/other-customer APIs & server pricing")
        bad_c_code, bad_c_body, _ = http_json(
            "POST",
            "/api/customer/login",
            {"identifier": "0908 412 889", "password": "wrong-customer-pw"},
        )
        record_audit("POST /api/customer/login (wrong pw)", bad_c_body)
        check(bad_c_code == 401 and not bad_c_body.get("token"), f"Wrong customer password -> 401 (got {bad_c_code})")

        c1_code, c1_body, _ = http_json(
            "POST",
            "/api/customer/login",
            {"identifier": "0908 412 889", "password": seed_data.DEMO_CUSTOMER_PASSWORD},
        )
        assert c1_code == 200 and c1_body.get("token"), f"KH-001 login failed: {c1_code} {c1_body}"
        record_audit("POST /api/customer/login (KH-001)", c1_body)
        c1_hdr = {"X-Customer-Token": c1_body["token"]}
        tokens_to_revoke.append(("/api/customer/logout", c1_hdr))

        c2_code, c2_body, _ = http_json(
            "POST",
            "/api/customer/login",
            {"identifier": "0912 773 204", "password": seed_data.DEMO_CUSTOMER_PASSWORD},
        )
        assert c2_code == 200 and c2_body.get("token"), f"KH-002 login failed: {c2_code} {c2_body}"
        record_audit("POST /api/customer/login (KH-002)", c2_body)
        c2_hdr = {"X-Customer-Token": c2_body["token"]}
        tokens_to_revoke.append(("/api/customer/logout", c2_hdr))

        # KH-001 can access own profile & orders
        own_prof_code, own_prof, _ = http_json("GET", "/api/customer/KH-001/profile", headers=c1_hdr)
        record_audit("GET /api/customer/KH-001/profile", own_prof)
        check(own_prof_code == 200 and (own_prof.get("customer") or {}).get("id") == "KH-001", f"KH-001 reads own profile -> 200 (got {own_prof_code})")

        own_ord_code, own_ord, _ = http_json("GET", "/api/customer/orders", headers=c1_hdr)
        record_audit("GET /api/customer/orders (KH-001)", own_ord)
        foreign_in_own = [o.get("customerId") for o in (own_ord.get("orders") or []) if o.get("customerId") != "KH-001"]
        check(own_ord_code == 200 and not foreign_in_own, f"KH-001 /api/customer/orders returns only KH-001 orders (foreign={foreign_in_own})")

        # KH-001 refused (403) on KH-002 data and all staff/admin/POS endpoints
        c1_forbidden = [
            ("GET", "/api/customer/KH-002/profile", None),
            ("PUT", "/api/customer/KH-002/profile", {"name": "Hacked KH2", "phone": "0912773204"}),
            ("GET", "/api/customer/search?scope=personal&customer_id=KH-002", None),
            ("GET", "/api/bridge/state", None),
            ("POST", "/api/bridge/sync", {"branches": []}),
            ("GET", "/api/cluster/status", None),
            ("POST", "/api/cluster/reset", None),
            ("GET", "/api/pos/state", None),
            ("POST", "/api/orders/pos", {"branch": "HCM01", "items": [{"sku": probe_sku, "qty": 1}]}),
            ("POST", "/api/media/upload", {"dataUrl": make_unique_png_data_url("cust"), "filename": "c.png"}),
            ("DELETE", "/api/media/entity/order/DH-2611-084", None),
            ("GET", "/api/unified/search?q=FurMark", None),
            ("POST", "/api/staff/account", {"staffId": "NV-02", "email": "x@techtoyou.vn", "password": "hacked"}),
        ]
        for method, path, payload in c1_forbidden:
            code, body, _ = http_json(method, path, payload, headers=c1_hdr)
            record_audit(f"CUST1 {method} {path}", body)
            check(code == 403, f"Customer KH-001 {method} {path} -> 403 (got {code})")

        # Authenticated customer checkout ignores spoofed price and spoofed customerId="KH-002"
        auth_web_code, auth_web_body, _ = http_json(
            "POST",
            "/api/orders/web",
            {
                "branch": "HCM01",
                "customerId": "KH-002",  # spoofed — server must bind KH-001 from session
                "customerName": "Lê Minh Quân",
                "phone": "0908 412 889",
                "address": "Giao tận nơi: 42 Pasteur, Q.1",
                "paymentMethod": "COD",
                "promoCode": "",
                "items": [{"sku": probe_sku, "name": "Hacked 1đ", "qty": 1, "price": 1}],
                "clientRequestId": f"sec-cust1-{run_tag}",
            },
            headers=c1_hdr,
        )
        record_audit("POST /api/orders/web (KH-001)", auth_web_body)
        c1_order = auth_web_body.get("order") or {}
        c1_order_id = c1_order.get("id")
        c1_item_price = int(((c1_order.get("items") or [{}])[0]).get("price") or 0)
        check(
            auth_web_code == 200
            and c1_order.get("customerId") == "KH-001"
            and c1_item_price == real_price,
            f"Authenticated web checkout binds KH-001 & real price (cid={c1_order.get('customerId')}, price={c1_item_price} vs {real_price})",
        )

        # ------------------------------------------------------------------
        # 4. POS cashier isolation & server pricing
        # ------------------------------------------------------------------
        print("\n[Test 4] POS cashier refused on ERP/admin/cluster/media APIs & server-enforced branch/pricing")
        pos_pw = seed_data.DEMO_POS_STAFF_PASSWORD
        p1_code, p1_body, _ = http_json("POST", "/api/pos/login", {"identifier": "NV-03", "password": pos_pw})
        assert p1_code == 200 and p1_body.get("token"), f"POS NV-03 login failed: {p1_code} {p1_body}"
        record_audit("POST /api/pos/login (NV-03)", p1_body)
        pos_hcm_hdr = {"X-POS-Token": p1_body["token"]}
        tokens_to_revoke.append(("/api/pos/logout", pos_hcm_hdr))

        p_tech_code, p_tech_body, _ = http_json("POST", "/api/pos/login", {"identifier": "NV-02", "password": pos_pw})
        assert p_tech_code == 200 and p_tech_body.get("token"), f"POS NV-02 (tech) login failed: {p_tech_code} {p_tech_body}"
        pos_tech_hdr = {"X-POS-Token": p_tech_body["token"]}
        tokens_to_revoke.append(("/api/pos/logout", pos_tech_hdr))
        tech_sale_code, _, _ = http_json(
            "POST",
            "/api/pos/orders",
            {"items": [{"sku": probe_sku, "qty": 1}], "paymentMethod": "Tiền mặt"},
            headers=pos_tech_hdr,
        )
        check(
            tech_sale_code == 403 and not (p_tech_body.get("posCapabilities") or {}).get("canSell"),
            f"POS technician (NV-02) distinguished from sales and refused on POST /api/pos/orders -> 403 (got {tech_sale_code})",
        )

        p2_code, p2_body, _ = http_json("POST", "/api/pos/login", {"identifier": "NV-06", "password": pos_pw})
        assert p2_code == 200 and p2_body.get("token"), f"POS NV-06 login failed: {p2_code} {p2_body}"
        record_audit("POST /api/pos/login (NV-06)", p2_body)
        pos_hn_hdr = {"X-POS-Token": p2_body["token"]}
        tokens_to_revoke.append(("/api/pos/logout", pos_hn_hdr))

        pos_forbidden = [
            ("GET", "/api/admin/me", None),
            ("GET", "/api/bridge/state", None),
            ("POST", "/api/bridge/sync", {"branches": []}),
            ("GET", "/api/cluster/status", None),
            ("POST", "/api/cluster/reset", None),
            ("POST", "/api/inventory/import", {"branch": "HCM01", "supplierId": "NCC-FPT", "sku": probe_sku, "qty": 1}),
            ("POST", "/api/staff/account", {"staffId": "NV-02", "email": "x@techtoyou.vn", "password": "hacked"}),
            ("POST", "/api/media/upload", {"dataUrl": make_unique_png_data_url("pos"), "filename": "p.png"}),
            ("DELETE", "/api/media/entity/order/DH-2611-084", None),
            ("GET", "/api/unified/search?q=FurMark", None),
            ("GET", "/api/customer/KH-001/profile", None),
        ]
        for method, path, payload in pos_forbidden:
            code, body, _ = http_json(method, path, payload, headers=pos_hcm_hdr)
            record_audit(f"POS_HCM {method} {path}", body)
            check(code == 403, f"POS cashier {method} {path} -> 403 (got {code})")

        ps_st_code, ps_st, _ = http_json("GET", "/api/pos/state", headers=pos_hcm_hdr)
        record_audit("GET /api/pos/state (NV-03)", ps_st)
        other_br_orders = [o.get("branch") for o in (ps_st.get("orders") or []) if o.get("branch") != "HCM01"]
        other_br_serials = [s.get("branch") for s in (ps_st.get("serials") or []) if s.get("branch") != "HCM01"]
        other_br_staff = [s.get("branch") for s in (ps_st.get("staff") or []) if s.get("branch") != "HCM01"]
        check(
            ps_st_code == 200 and not other_br_orders and not other_br_serials and not other_br_staff,
            f"POS /api/pos/state scoped strictly to HCM01 (foreign orders={other_br_orders}, serials={other_br_serials}, staff={other_br_staff})",
        )

        # POS order with tampered price=1, branch=HN01, staffId=NV-06 -> server overrides all three
        pos_sale_code, pos_sale_body, _ = http_json(
            "POST",
            "/api/pos/orders",
            {
                "branch": "HN01",
                "staffId": "NV-06",
                "customerName": "Khách POS Test",
                "customerPhone": "0900112233",
                "customerTier": "Kim Cương",
                "paymentMethod": "Tiền mặt",
                "items": [{"sku": probe_sku, "qty": 1, "price": 1}],
                "clientRequestId": f"sec-pos-{run_tag}",
            },
            headers=pos_hcm_hdr,
        )
        record_audit("POST /api/pos/orders (NV-03)", pos_sale_body)
        pos_ord = pos_sale_body.get("order") or {}
        pos_item_price = int(((pos_ord.get("items") or [{}])[0]).get("price") or 0)
        check(
            pos_sale_code == 200
            and pos_ord.get("branch") == "HCM01"
            and pos_ord.get("staffId") == "NV-03"
            and pos_item_price == real_price,
            f"POS sale enforces session branch/staff & real DB price (branch={pos_ord.get('branch')}, staff={pos_ord.get('staffId')}, price={pos_item_price} vs {real_price})",
        )
        if pos_ord.get("id"):
            http_json("POST", f"/api/pos/orders/{pos_ord['id']}/cancel", {}, headers=pos_hcm_hdr)

        # ------------------------------------------------------------------
        # 5. Branch-scoped ERP staff isolation (tech HCM01 & sales HN01)
        # ------------------------------------------------------------------
        print("\n[Test 5] Branch-scoped ERP staff isolation (role & branch authorization)")
        e_tech_code, e_tech_body, _ = http_json("POST", "/api/admin/login", {"identifier": "NV-02", "password": pos_pw})
        assert e_tech_code == 200 and e_tech_body.get("token"), f"ERP NV-02 login failed: {e_tech_code} {e_tech_body}"
        record_audit("POST /api/admin/login (NV-02)", e_tech_body)
        erp_hcm_tech_hdr = {"X-Admin-Token": e_tech_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", erp_hcm_tech_hdr))

        e_sales_code, e_sales_body, _ = http_json("POST", "/api/admin/login", {"identifier": "NV-06", "password": pos_pw})
        assert e_sales_code == 200 and e_sales_body.get("token"), f"ERP NV-06 login failed: {e_sales_code} {e_sales_body}"
        record_audit("POST /api/admin/login (NV-06)", e_sales_body)
        erp_hn_sales_hdr = {"X-Admin-Token": e_sales_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", erp_hn_sales_hdr))

        # Both branch staff refused on cluster/maintenance/admin-only APIs
        for label, hdr in (("NV-02 tech HCM01", erp_hcm_tech_hdr), ("NV-06 sales HN01", erp_hn_sales_hdr)):
            for method, path, payload in (
                ("GET", "/api/cluster/status", None),
                ("POST", "/api/cluster/reset", None),
                ("POST", "/api/cluster/query-demo", {"mode": "partition_pruning", "branch_id": 1}),
                ("POST", "/api/cluster/run-routine", {"routine": "upgrade_tiers", "branch_id": 1}),
                ("GET", "/api/media/outbox", None),
                ("POST", "/api/media/reconcile", None),
                ("POST", "/api/staff/account", {"staffId": "NV-02", "email": "x@techtoyou.vn", "password": "hacked"}),
                ("POST", "/api/inventory/import", {"branch": "HCM01", "supplierId": "NCC-FPT", "sku": probe_sku, "qty": 1}),
                ("POST", "/api/transfers", {"from": "HCM01", "to": "HN01", "sku": probe_sku, "qty": 1}),
                ("POST", "/api/bridge/sync", {"rbacPerms": [{"id": "rbac", "sales": True, "tech": True}]}),
                ("POST", "/api/bridge/sync", {"staff": []}),
                ("POST", "/api/bridge/sync", {"branches": []}),
            ):
                code, body, _ = http_json(method, path, payload, headers=hdr)
                record_audit(f"{label} {method} {path}", body)
                check(code == 403, f"{label} {method} {path} -> 403 (got {code})")

        # /api/bridge/state strictly scoped to staff's own branch
        br_hn_code, br_hn, _ = http_json("GET", "/api/bridge/state", headers=erp_hn_sales_hdr)
        record_audit("GET /api/bridge/state (NV-06 HN01)", br_hn)
        hn_foreign_ord = [o.get("branch") for o in (br_hn.get("orders") or []) if o.get("branch") != "HN01"]
        hn_foreign_rma = [w.get("branch") for w in (br_hn.get("warranties") or []) if w.get("branch") != "HN01"]
        hn_foreign_sn = [s.get("branch") for s in (br_hn.get("serials") or []) if s.get("branch") != "HN01"]
        hn_foreign_stf = [s.get("branch") for s in (br_hn.get("staff") or []) if s.get("branch") != "HN01"]
        check(
            br_hn_code == 200 and not hn_foreign_ord and not hn_foreign_rma and not hn_foreign_sn and not hn_foreign_stf,
            f"NV-06 HN01 /api/bridge/state has zero HCM01 data (ord={hn_foreign_ord}, rma={hn_foreign_rma}, sn={hn_foreign_sn}, stf={hn_foreign_stf})",
        )

        # Cross-branch refusals for HN01 staff targeting HCM01
        for method, path, payload in (
            ("GET", "/api/unified/search?q=FurMark&branch=HCM01", None),
            ("POST", "/api/orders/DH-2611-084/status", {"status": "Hoàn thành", "branch": "HCM01"}),
            ("PUT", "/api/orders/DH-2611-084/photos", {"buildPhotos": [], "branch": "HCM01"}),
            ("GET", "/api/unstructured/record/order/DH-2611-084", None),
        ):
            code, body, _ = http_json(method, path, payload, headers=erp_hn_sales_hdr)
            record_audit(f"HN01_CROSS {method} {path}", body)
            check(code == 403, f"HN01 staff cross-branch {method} {path} -> 403 (got {code})")

        # Unified search for HN01 staff with branch=ALL must only return HN01 orders/warranties
        us_hn_code, us_hn, _ = http_json("GET", "/api/unified/search?q=&branch=ALL&entity_type=order", headers=erp_hn_sales_hdr)
        record_audit("GET /api/unified/search (NV-06 HN01)", us_hn)
        us_hn_foreign = [r.get("branch") for r in (us_hn.get("results") or []) if r.get("branch") != "HN01"]
        check(
            us_hn_code == 200 and not us_hn_foreign,
            f"HN01 unified search returns only HN01 orders (foreign={us_hn_foreign})",
        )

        # Role enforcement: tech (NV-02) cannot create POS orders via /api/orders/pos
        tech_pos_code, tech_pos_body, _ = http_json(
            "POST",
            "/api/orders/pos",
            {"branch": "HCM01", "items": [{"sku": probe_sku, "qty": 1}]},
            headers=erp_hcm_tech_hdr,
        )
        record_audit("POST /api/orders/pos (NV-02 tech)", tech_pos_body)
        check(tech_pos_code == 403, f"Tech staff NV-02 refused on POST /api/orders/pos -> 403 (got {tech_pos_code})")

        # ------------------------------------------------------------------
        # 6. Private media access control on /api/media/hash/{sha256} & DELETE
        # ------------------------------------------------------------------
        print("\n[Test 6] Private order media isolation (/api/media/hash/{sha256} & DELETE)")
        assert c1_order_id, "Temporary KH-001 HCM01 order ID missing"
        up_code, up_body, _ = http_json(
            "POST",
            "/api/media/upload",
            {
                "dataUrl": make_unique_png_data_url(f"sec-private-{run_tag}"),
                "filename": f"private-{run_tag}.png",
                "entityType": "order",
                "entityId": c1_order_id,
                "branch": "HCM01",
                "tags": ["security-test"],
                "caption": "Private build photo",
            },
            headers=admin_hdr,
        )
        record_audit("POST /api/media/upload (private order)", up_body)
        assert up_code == 200 and up_body.get("sha256"), f"Private media upload failed: {up_code} {up_body}"
        priv_sha = up_body["sha256"]
        priv_path = f"/api/media/hash/{priv_sha}"

        m_anon, _, _ = http_raw("GET", priv_path)
        m_c2, _, _ = http_raw("GET", priv_path, headers=c2_hdr)
        m_hn_erp, _, _ = http_raw("GET", priv_path, headers=erp_hn_sales_hdr)
        m_hn_pos, _, _ = http_raw("GET", priv_path, headers=pos_hn_hdr)
        m_c1, _, _ = http_raw("GET", priv_path, headers=c1_hdr)
        m_hcm_erp, _, _ = http_raw("GET", priv_path, headers=erp_hcm_tech_hdr)
        m_adm, _, _ = http_raw("GET", priv_path, headers=admin_hdr)

        check(m_anon == 401, f"Private order media anonymous -> 401 (got {m_anon})")
        check(m_c2 == 403, f"Private order media other customer KH-002 -> 403 (got {m_c2})")
        check(m_hn_erp == 403 and m_hn_pos == 403, f"Private order media other branch HN01 -> 403 (erp={m_hn_erp}, pos={m_hn_pos})")
        check(m_c1 == 200, f"Private order media owning customer KH-001 -> 200 (got {m_c1})")
        check(m_hcm_erp == 200, f"Private order media same-branch staff HCM01 -> 200 (got {m_hcm_erp})")
        check(m_adm == 200, f"Private order media system admin -> 200 (got {m_adm})")

        # Other-branch staff cannot delete media of HCM01 order
        del_cross_code, del_cross_body, _ = http_json(
            "DELETE",
            f"/api/media/entity/order/{c1_order_id}",
            headers=erp_hn_sales_hdr,
        )
        record_audit("DELETE /api/media/entity (HN01 cross)", del_cross_body)
        check(del_cross_code == 403, f"HN01 staff refused DELETE on HCM01 order media -> 403 (got {del_cross_code})")

        # Cleanup temporary media & temporary KH-001 order
        del_adm_code, _, _ = http_json("DELETE", f"/api/media/entity/order/{c1_order_id}", headers=admin_hdr)
        check(del_adm_code == 200, f"Admin cleaned up temporary private order media -> 200 (got {del_adm_code})")
        http_json("POST", f"/api/orders/{c1_order_id}/cancel", {"branch": "HCM01"}, headers=admin_hdr)

        # ------------------------------------------------------------------
        # 7. Zero password / hash leaks across ALL recorded JSON responses
        # ------------------------------------------------------------------
        print("\n[Test 7] Auditing all collected responses for password/hash leakage")
        all_leaks = []
        for label, payload in audited_payloads:
            leaks = find_secret_leaks(payload)
            if leaks:
                all_leaks.append((label, leaks))
        check(
            not all_leaks,
            f"Zero password keys or PBKDF2 hashes across {len(audited_payloads)} API responses (leaks={all_leaks})",
        )
    finally:
        for logout_path, hdr in tokens_to_revoke:
            try:
                http_json("POST", logout_path, headers=hdr, timeout=5.0)
            except Exception:
                pass

    print("\n=== SECURITY TEST SUMMARY ===")
    if failures:
        print(f"FAILED ({len(failures)} assertion(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL SECURITY HARDENING TESTS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
