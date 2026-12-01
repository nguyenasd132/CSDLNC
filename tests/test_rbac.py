#!/usr/bin/env python3
"""
Automated RBAC Verification Suite for TechToYou (admin, nhan_vien, ky_thuat_vien).
Tests 401 unauthenticated guards, 403 role & region enforcement across all APIs,
MongoDB/MinIO technician uploads, and public storefront isolation.
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

STOREFRONT_URL = os.environ.get("TECHCORE_STOREFRONT_URL", "http://127.0.0.1:8080").rstrip("/")
ADMIN_URL = os.environ.get("TECHCORE_ADMIN_URL", os.environ.get("TECHCORE_BASE_URL", "http://127.0.0.1:8081")).rstrip("/")
BASE_URL = ADMIN_URL

ACCOUNTS = {
    "admin": ("admin@techtoyou.vn", "Admin@123"),
    "nhan_vien": ("nhanvien@techtoyou.vn", "NhanVien@123"),
    "ky_thuat_vien": ("kythuat@techtoyou.vn", "KyThuat@123"),
}

failures = []


def req(method: str, path: str, body=None, token: str = "", headers=None, base_url: str = None):
    url = f"{(base_url or BASE_URL).rstrip('/')}{path}"
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except Exception:
            return err.code, raw


def multipart_upload(path: str, token: str, filename: str, content: bytes, fields: dict):
    boundary = f"----TechCoreBoundary{uuid.uuid4().hex}"
    parts = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/pdf\r\n\r\n"
        ).encode("utf-8")
        + content
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    payload = b"".join(parts)
    return req(
        "POST",
        path,
        body=payload,
        token=token,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )


def check(cond: bool, msg: str):
    if cond:
        print(f"  [PASS] {msg}")
    else:
        failures.append(msg)
        print(f"  [FAIL] {msg}")


def run():
    print(f"=== RBAC & Port Isolation Verification (Storefront={STOREFRONT_URL}, Admin={ADMIN_URL}) ===")

    # 0. Storefront Hard Isolation (:8080 must return 404 for all admin/docs/internal paths)
    print("\n[0] Storefront Hard Isolation (:8080 -> 404 for Admin & Docs)")
    for sf_method, sf_path, sf_body in [
        ("GET", "/index.html", None),
        ("GET", "/app.js", None),
        ("GET", "/admin", None),
        ("GET", "/docs", None),
        ("GET", "/redoc", None),
        ("GET", "/openapi.json", None),
        ("POST", "/api/staff/login", {"identifier": "admin@techtoyou.vn", "password": "Admin@123"}),
        ("GET", "/api/cluster/status", None),
        ("GET", "/api/bridge/state", None),
    ]:
        st_sf, _ = req(sf_method, sf_path, sf_body, base_url=STOREFRONT_URL)
        check(st_sf == 404, f"Storefront {sf_method} {sf_path} -> 404 (got {st_sf})")

    st_shop, _ = req("GET", "/shop.html", base_url=STOREFRONT_URL)
    check(st_shop == 200, f"Storefront GET /shop.html -> 200 (got {st_shop})")

    # 1. Public endpoints work without token & do not leak internal tables
    print("\n[1] Public Health & Storefront Isolation")
    st, d = req("GET", "/api/health", base_url=STOREFRONT_URL)
    check(st == 200 and d.get("ok") is True and d.get("appMode") == "storefront", "Storefront /api/health -> 200")
    st_adm_h, d_adm_h = req("GET", "/api/health", base_url=ADMIN_URL)
    check(st_adm_h == 200 and d_adm_h.get("ok") is True and d_adm_h.get("appMode") == "admin", "Admin /api/health -> 200")
    st, sf = req("GET", "/api/storefront/state", base_url=STOREFRONT_URL)
    check(
        st == 200
        and "inventory" in sf
        and "staff" not in sf
        and "staffRoles" not in sf
        and "rbacPerms" not in sf
        and "suppliers" not in sf,
        "GET /api/storefront/state -> 200 and excludes internal staff/rbac/suppliers",
    )

    # 2. Unauthenticated requests must return 401
    print("\n[2] Unauthenticated Guard (401)")
    protected = [
        ("GET", "/api/staff/me", None),
        ("GET", "/api/bridge/state", None),
        ("POST", "/api/bridge/sync", {}),
        ("GET", "/api/cluster/status", None),
        ("POST", "/api/cluster/query-demo", {"mode": "partition_pruning", "branch_id": 3}),
        ("GET", "/api/cluster/routines", None),
        ("POST", "/api/cluster/run-routine", {"routine": "upgrade_tiers", "branch_id": 1}),
        ("GET", "/api/reports/overview", None),
        ("GET", "/api/staff/accounts", None),
        ("POST", "/api/staff/account", {"staffId": "X", "email": "x@x.vn", "password": "1234"}),
        ("GET", "/api/products", None),
        ("POST", "/api/products", {"sku": "T1", "name": "T1", "price": 1000}),
        ("GET", "/api/orders", None),
        ("GET", "/api/customers", None),
        ("GET", "/api/warranties", None),
        ("GET", "/api/unified/search?q=RTX", None),
    ]
    for m, p, b in protected:
        code, _ = req(m, p, b)
        check(code == 401, f"{m} {p} without token -> 401 (got {code})")

    # 3. Login tests (wrong -> 401, 3 seed roles -> 200)
    print("\n[3] Staff Authentication (3 Seed Accounts)")
    code, _ = req("POST", "/api/staff/login", {"identifier": "admin@techtoyou.vn", "password": "wrong"})
    check(code == 401, f"Wrong password -> 401 (got {code})")

    tokens = {}
    profiles = {}
    for role_key, (email, pw) in ACCOUNTS.items():
        code, data = req("POST", "/api/staff/login", {"identifier": email, "password": pw})
        check(
            code == 200 and data.get("ok") and bool(data.get("token")) and data.get("staff", {}).get("rbacRole") == role_key,
            f"Login {email} -> 200, rbacRole={role_key}",
        )
        tokens[role_key] = data["token"]
        profiles[role_key] = data["staff"]

    check(profiles["nhan_vien"]["region"] == "BAC", f"nhan_vien region is BAC (got {profiles['nhan_vien']['region']})")
    check(set(profiles["nhan_vien"]["allowedBranches"]) == {"HN01", "HN02"}, "nhan_vien allowedBranches == {HN01, HN02}")

    # 4. Admin permissions
    print("\n[4] Admin Role Matrix (Full Access)")
    t_adm = tokens["admin"]
    for m, p, b in [
        ("GET", "/api/cluster/status", None),
        ("POST", "/api/cluster/query-demo", {"mode": "fault_tolerance", "branch_id": 1}),
        ("GET", "/api/reports/overview", None),
        ("GET", "/api/staff/accounts", None),
        ("GET", "/api/products", None),
        ("GET", "/api/orders", None),
        ("GET", "/api/customers", None),
        ("GET", "/api/warranties", None),
    ]:
        code, _ = req(m, p, b, token=t_adm)
        check(code == 200, f"Admin {m} {p} -> 200 (got {code})")

    # Admin create & delete temporary product
    test_sku = "RBAC-TEST-SKU"
    code, _ = req("POST", "/api/products", {"sku": test_sku, "name": "RBAC Test GPU", "category": "VGA", "price": 12000000, "branch": "HCM01", "stock": 2}, token=t_adm)
    check(code == 200, f"Admin POST /api/products -> 200 (got {code})")

    # 5. Nhan vien (BAC region) permissions
    print("\n[5] Nhan Vien (BAC) Role & Region Matrix")
    t_nv = tokens["nhan_vien"]
    code, br_nv = req("GET", "/api/bridge/state", token=t_nv)
    check(code == 200, f"nhan_vien GET /api/bridge/state -> 200 (got {code})")
    nv_orders = br_nv.get("orders") or []
    check(all(o["branch"] in ("HN01", "HN02") for o in nv_orders), "nhan_vien bridge orders scoped strictly to BAC (HN01/HN02)")
    check(len(br_nv.get("suppliers") or []) == 0 and len(br_nv.get("warranties") or []) == 0, "nhan_vien bridge hides suppliers and warranties")

    code, _ = req("GET", "/api/orders?branch=HN01", token=t_nv)
    check(code == 200, f"nhan_vien GET /api/orders?branch=HN01 (own region) -> 200 (got {code})")
    code, _ = req("GET", "/api/orders?branch=HCM01", token=t_nv)
    check(code == 403, f"nhan_vien GET /api/orders?branch=HCM01 (other region) -> 403 (got {code})")
    code, _ = req("GET", "/api/orders?branch=DN01", token=t_nv)
    check(code == 403, f"nhan_vien GET /api/orders?branch=DN01 (other region) -> 403 (got {code})")
    code, _ = req("POST", "/api/orders", {"branch": "HCM01", "items": [{"sku": "GPU-NV4070S", "qty": 1, "price": 17990000}]}, token=t_nv)
    check(code == 403, f"nhan_vien POST /api/orders branch HCM01 -> 403 (got {code})")

    tmp_oid = f"DH-RBAC-{uuid.uuid4().hex[:6].upper()}"
    code, _ = req("POST", "/api/orders", {"id": tmp_oid, "branch": "HN01", "customerId": "KH-002", "items": [{"sku": "GPU-NV4070S", "qty": 1, "price": 17990000}]}, token=t_nv)
    check(code == 200, f"nhan_vien POST /api/orders branch HN01 -> 200 (got {code})")
    code, _ = req("PUT", f"/api/orders/{tmp_oid}/status", {"status": "Đang giao 2h", "branch": "HN01"}, token=t_nv)
    check(code == 200, f"nhan_vien PUT /api/orders/{tmp_oid}/status (HN01) -> 200 (got {code})")
    code, _ = req("DELETE", f"/api/orders/{tmp_oid}?branch=HN01", token=t_nv)
    check(code == 403, f"nhan_vien DELETE /api/orders -> 403 (got {code})")
    # Clean up order as admin
    req("DELETE", f"/api/orders/{tmp_oid}?branch=HN01", token=t_adm)

    for m, p, b in [
        ("GET", "/api/cluster/status", None),
        ("POST", "/api/cluster/query-demo", {"mode": "partition_pruning", "branch_id": 3}),
        ("GET", "/api/reports/overview", None),
        ("GET", "/api/staff/accounts", None),
        ("POST", "/api/staff/account", {"staffId": "NV-99", "email": "x@techtoyou.vn", "password": "1234"}),
        ("POST", "/api/products", {"sku": "NOPE", "name": "Nope", "price": 1000}),
        ("PUT", f"/api/products/{test_sku}", {"price": 9999999}),
        ("DELETE", f"/api/products/{test_sku}", None),
        ("GET", "/api/warranties", None),
        ("POST", "/api/unstructured/record", {"entityType": "product", "entityId": "GPU-NV4070S", "notes": "hack"}),
    ]:
        code, _ = req(m, p, b, token=t_nv)
        check(code == 403, f"nhan_vien {m} {p} -> 403 (got {code})")

    # 6. Ky thuat vien permissions
    print("\n[6] Ky Thuat Vien Role Matrix")
    t_ktv = tokens["ky_thuat_vien"]
    code, _ = req("GET", "/api/products", token=t_ktv)
    check(code == 200, f"ky_thuat_vien GET /api/products -> 200 (got {code})")
    code, _ = req("GET", "/api/warranties", token=t_ktv)
    check(code == 200, f"ky_thuat_vien GET /api/warranties -> 200 (got {code})")
    code, _ = req("POST", "/api/unstructured/record", {"entityType": "product", "entityId": test_sku, "branch": "HCM01", "summary": "Spec test", "notes": "Dual fan, PCIe 4.0", "tags": ["test-ktv"]}, token=t_ktv)
    check(code == 200, f"ky_thuat_vien POST /api/unstructured/record (MongoDB specs) -> 200 (got {code})")
    code, up_doc = multipart_upload(
        "/api/media/upload-file",
        token=t_ktv,
        filename="warranty_policy.pdf",
        content=b"%PDF-1.4 TechToYou RBAC Test Doc",
        fields={"entityType": "warranty", "entityId": "RMA-2611-11", "branch": "HN01", "tags": "rma,phieu-bh", "caption": "Phieu bao hanh test"},
    )
    check(code == 200 and up_doc.get("ok"), f"ky_thuat_vien POST /api/media/upload-file (MinIO doc) -> 200 (got {code})")
    code, _ = req("PUT", "/api/warranties/RMA-2611-11/status", {"status": "Đang kiểm tra", "branch": "HN01"}, token=t_ktv)
    check(code == 200, f"ky_thuat_vien PUT /api/warranties/RMA-2611-11/status -> 200 (got {code})")
    code, _ = req("PUT", "/api/serials/SN-NV4070S-9001/status", {"status": "TrongKho", "branch": "HCM01"}, token=t_ktv)
    check(code == 200, f"ky_thuat_vien PUT /api/serials/.../status -> 200 (got {code})")

    # KTV allowed to update product technical fields when price is unchanged, blocked when changing price!
    code, _ = req("PUT", f"/api/products/{test_sku}", {"name": "RBAC Test GPU Rev2"}, token=t_ktv)
    check(code == 200, f"ky_thuat_vien PUT /api/products (without price change) -> 200 (got {code})")
    code, _ = req("PUT", f"/api/products/{test_sku}", {"price": 15000000}, token=t_ktv)
    check(code == 403, f"ky_thuat_vien PUT /api/products (modify price) -> 403 (got {code})")
    code, _ = req("POST", "/api/bridge/sync", {"productEdits": {test_sku: {"price": 15000000}}}, token=t_ktv)
    check(code == 403, f"ky_thuat_vien POST /api/bridge/sync (price edit) -> 403 (got {code})")

    for m, p, b in [
        ("GET", "/api/cluster/status", None),
        ("GET", "/api/reports/overview", None),
        ("GET", "/api/staff/accounts", None),
        ("POST", "/api/products", {"sku": "NOPE", "name": "Nope", "price": 1000}),
        ("DELETE", f"/api/products/{test_sku}", None),
        ("GET", "/api/orders", None),
        ("POST", "/api/orders", {"branch": "HCM01", "items": [{"sku": "GPU-NV4070S", "qty": 1, "price": 17990000}]}),
        ("GET", "/api/customers", None),
        ("POST", "/api/customers", {"name": "Blocked", "phone": "0900000000"}),
    ]:
        code, _ = req(m, p, b, token=t_ktv)
        check(code == 403, f"ky_thuat_vien {m} {p} -> 403 (got {code})")

    # Cleanup temp SKU as Admin
    code, _ = req("DELETE", f"/api/products/{test_sku}", token=t_adm)
    check(code == 200, f"Admin cleanup DELETE /api/products/{test_sku} -> 200 (got {code})")

    # Logout invalidates token -> 401
    code, _ = req("POST", "/api/staff/logout", token=t_nv)
    check(code == 200, "POST /api/staff/logout -> 200")
    code, _ = req("GET", "/api/staff/me", token=t_nv)
    check(code == 401, f"Revoked token after logout -> 401 (got {code})")

    print(f"\n=== SUMMARY: {len(failures)} failures ===")
    if failures:
        for f in failures:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
