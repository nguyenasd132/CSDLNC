#!/usr/bin/env python3
"""
Offline Sync, Replay Idempotency, Warranty Photos & HQ Read-Only Lookup Test Suite.

Standard library only. Runs against a live server specified by TECHCORE_BASE_URL
(default: http://127.0.0.1:8080) without calling /api/cluster/reset.

Verifies the riskiest behaviours of offline selling, warranty photos, and transfers:
1. Offline POS shell assets & Service Worker headers (/pos.html, /offline-queue.js, /sw.js).
2. Duplicate order prevention on replay (concurrent + sequential replay of the same
   clientRequestId), server-owned pricing, exact single stock deduction, and idempotent
   branch-to-HQ outbox flush.
3. Server validation & rejection at sync: out-of-stock orders (409) and already-sold
   serials (409) are rejected without deducting stock or creating duplicate orders.
4. Warranty photo upload idempotency by SHA-256 content hash (JSON + multipart replay),
   mismatched hash rejection (400), and strict branch/auth permissions (401/403).
5. Warranty tickets and their photos created at a branch are copied to headquarters so
   another branch can still look them up read-only (GET /api/warranty-lookup + photo GET)
   while cross-branch writes/deletes remain forbidden (403).
6. Inter-branch transfers: strict sender-only dispatch (403 for receiver), receiver-only
   receive (403 for sender), stock conservation, and double-receive rejection (409).
"""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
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
    data = body
    req_headers = {"Accept": "*/*"}
    if isinstance(body, (dict, list)):
        data = json.dumps(body).encode("utf-8")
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


def http_multipart(path: str, fields: dict, file_field: str, filename: str, file_bytes: bytes, content_type: str, headers=None, timeout: float = 15.0):
    boundary = f"----TechCoreBoundary{uuid.uuid4().hex}"
    chunks = []
    for k, v in (fields or {}).items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(v).encode("utf-8") + b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
    )
    chunks.append(file_bytes + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    payload = b"".join(chunks)

    req_headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if headers:
        req_headers.update(headers)
    status, raw, resp_headers = http_raw("POST", path, body=payload, headers=req_headers, timeout=timeout)
    text = raw.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text) if text else {}
    except Exception:
        parsed = {"raw": text}
    return status, parsed, resp_headers


def make_unique_png(tag: str):
    """Build a valid 1x1 PNG with a unique tEXt chunk; return (bytes, sha256_hex, data_url)."""
    def _chunk(ctype: bytes, cdata: bytes) -> bytes:
        crc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        return struct.pack(">I", len(cdata)) + ctype + cdata + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    idat = _chunk(b"IDAT", zlib.compress(b"\x00\x11\x88\xee"))
    text = _chunk(b"tEXt", b"OfflineSync\x00" + tag.encode("utf-8"))
    iend = _chunk(b"IEND", b"")
    png_bytes = sig + ihdr + text + idat + iend
    sha256_hex = hashlib.sha256(png_bytes).hexdigest()
    data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
    return png_bytes, sha256_hex, data_url


def get_header_ci(headers: dict, name: str) -> str:
    low = name.lower()
    for k, v in (headers or {}).items():
        if str(k).lower() == low:
            return str(v)
    return ""


def get_branch_stock(pos_hdr: dict, sku: str, branch: str) -> int:
    code, state, _ = http_json("GET", "/api/pos/state", headers=pos_hdr)
    assert code == 200, f"GET /api/pos/state failed: {code} {state}"
    return int(((state.get("inventory") or {}).get(sku) or {}).get(branch, 0))


def main() -> int:
    failures = []
    tokens_to_revoke = []
    created_orders_to_cancel = []
    created_warranty_id = None
    admin_hdr = None

    def check(cond: bool, msg: str):
        if cond:
            print(f"  [PASS] {msg}")
        else:
            failures.append(msg)
            print(f"  [FAIL] {msg}")

    run_tag = f"{int(time.time()) % 100000}-{uuid.uuid4().hex[:6].upper()}"

    try:
        # ------------------------------------------------------------------
        # 0. Health check & offline shell assets
        # ------------------------------------------------------------------
        print("\n[Test 1] Server health & offline POS shell / Service Worker assets")
        h_code, h_body, _ = http_json("GET", "/api/health")
        assert h_code == 200 and h_body.get("ok"), f"Server unhealthy at {BASE_URL}: {h_code} {h_body}"

        for asset_path in ("/pos.html", "/pos.css", "/pos.js", "/offline-queue.js", "/sw.js"):
            st, raw, hdrs = http_raw("GET", asset_path)
            check(st == 200 and len(raw) > 100, f"GET {asset_path} -> 200 ({len(raw)} bytes)")
            if asset_path == "/sw.js":
                sw_scope = get_header_ci(hdrs, "Service-Worker-Allowed")
                sw_txt = raw.decode("utf-8", errors="replace")
                check(
                    sw_scope == "/" and "/pos.html" in sw_txt and "/offline-queue.js" in sw_txt,
                    f"/sw.js has Service-Worker-Allowed='/' and caches POS shell (header={sw_scope!r})",
                )

        # ------------------------------------------------------------------
        # Authenticate sessions (Admin, HCM01 POS/Admin, HN01 POS/Admin, Customer)
        # ------------------------------------------------------------------
        adm_code, adm_body, _ = http_json(
            "POST",
            "/api/admin/login",
            {"identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"], "password": seed_data.DEMO_ADMIN_PASSWORD},
        )
        assert adm_code == 200 and adm_body.get("token"), f"Admin login failed: {adm_code} {adm_body}"
        admin_hdr = {"X-Admin-Token": adm_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", admin_hdr))

        pos_pw = seed_data.DEMO_POS_STAFF_PASSWORD
        p_hcm_code, p_hcm_body, _ = http_json("POST", "/api/pos/login", {"identifier": "NV-02", "password": pos_pw})
        assert p_hcm_code == 200 and p_hcm_body.get("token"), f"POS HCM01 login failed: {p_hcm_code}"
        pos_hcm_hdr = {"X-POS-Token": p_hcm_body["token"]}
        tokens_to_revoke.append(("/api/pos/logout", pos_hcm_hdr))

        p_hn_code, p_hn_body, _ = http_json("POST", "/api/pos/login", {"identifier": "NV-06", "password": pos_pw})
        assert p_hn_code == 200 and p_hn_body.get("token"), f"POS HN01 login failed: {p_hn_code}"
        pos_hn_hdr = {"X-POS-Token": p_hn_body["token"]}
        tokens_to_revoke.append(("/api/pos/logout", pos_hn_hdr))

        e_hcm_code, e_hcm_body, _ = http_json("POST", "/api/admin/login", {"identifier": "NV-02", "password": pos_pw})
        assert e_hcm_code == 200 and e_hcm_body.get("token"), f"ERP HCM01 login failed: {e_hcm_code}"
        erp_hcm_hdr = {"X-Admin-Token": e_hcm_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", erp_hcm_hdr))

        e_hn_code, e_hn_body, _ = http_json("POST", "/api/admin/login", {"identifier": "NV-06", "password": pos_pw})
        assert e_hn_code == 200 and e_hn_body.get("token"), f"ERP HN01 login failed: {e_hn_code}"
        erp_hn_hdr = {"X-Admin-Token": e_hn_body["token"]}
        tokens_to_revoke.append(("/api/admin/logout", erp_hn_hdr))

        c_code, c_body, _ = http_json(
            "POST",
            "/api/customer/login",
            {"identifier": "0908 412 889", "password": seed_data.DEMO_CUSTOMER_PASSWORD},
        )
        assert c_code == 200 and c_body.get("token"), f"Customer login failed: {c_code}"
        cust_hdr = {"X-Customer-Token": c_body["token"]}
        tokens_to_revoke.append(("/api/customer/logout", cust_hdr))

        # Inspect HCM01 POS state and pick a product with stock >= 4 on both branches
        st_code, hcm_state, _ = http_json("GET", "/api/pos/state", headers=pos_hcm_hdr)
        assert st_code == 200, f"GET /api/pos/state failed: {st_code}"
        inv = hcm_state.get("inventory") or {}
        probe_prod = next(
            (
                p for p in (hcm_state.get("products") or [])
                if (inv.get(p["sku"]) or {}).get("HCM01", 0) >= 4
                and (inv.get(p["sku"]) or {}).get("HN01", 0) >= 3
                and int(p.get("price") or 0) >= 500_000
            ),
            None,
        )
        assert probe_prod is not None, "No SKU found with stock >= 4 on HCM01 and >= 3 on HN01"
        probe_sku = probe_prod["sku"]
        real_price = int(probe_prod["price"])

        # ------------------------------------------------------------------
        # 2. Duplicate Order Prevention (Concurrent + Sequential Replay) & Stock Deduction
        # ------------------------------------------------------------------
        print("\n[Test 2] Replay idempotency (concurrent + sequential), server pricing & exact stock deduction")
        stock_before = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        replay_req_id = f"sync-replay-{run_tag}"
        order_payload = {
            "branch": "HN01",  # spoofed — server must enforce HCM01
            "staffId": "NV-06",  # spoofed — server must enforce NV-02
            "customerName": f"Khách Đồng Bộ {run_tag}",
            "customerPhone": "0901234599",
            "paymentMethod": "Tiền mặt",
            "status": "Chờ xác nhận",
            "items": [{"sku": probe_sku, "qty": 2, "price": 1}],  # tampered price=1
            "clientRequestId": replay_req_id,
        }

        def _send_sale(_idx):
            return http_json("POST", "/api/pos/orders", order_payload, headers=pos_hcm_hdr)

        with ThreadPoolExecutor(max_workers=3) as pool:
            concurrent_results = list(pool.map(_send_sale, range(3)))

        seq_replay = http_json("POST", "/api/pos/orders", order_payload, headers=pos_hcm_hdr)
        all_results = concurrent_results + [seq_replay]

        codes = [r[0] for r in all_results]
        order_ids = {(r[1].get("order") or {}).get("id") for r in all_results}
        serial_sets = {tuple(sorted(r[1].get("serials") or [])) for r in all_results}
        created_order = all_results[0][1].get("order") or {}
        created_oid = created_order.get("id")
        if created_oid:
            created_orders_to_cancel.append((created_oid, pos_hcm_hdr))

        check(all(c == 200 for c in codes), f"All 4 replays (3 concurrent + 1 sequential) return 200 (codes={codes})")
        check(len(order_ids) == 1 and bool(created_oid), f"All 4 replays resolve to 1 single order ID (ids={order_ids})")
        check(len(serial_sets) == 1, f"All 4 replays return identical assigned serials (sets={serial_sets})")
        check(seq_replay[1].get("idempotent") is True, f"4th sequential replay returns idempotent=True (got {seq_replay[1].get('idempotent')})")

        billed_item_price = int(((created_order.get("items") or [{}])[0]).get("price") or 0)
        billed_total = int(created_order.get("total") or 0)
        check(
            billed_item_price == real_price
            and billed_total == real_price * 2
            and created_order.get("branch") == "HCM01"
            and created_order.get("staffId") == "NV-02",
            f"Server enforced real DB price/total & session branch/staff (price={billed_item_price} vs {real_price}, total={billed_total}, branch={created_order.get('branch')})",
        )

        stock_after_replay = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        check(
            stock_after_replay == stock_before - 2,
            f"Stock deducted ONCE (qty=2) despite 4 replays (before={stock_before}, after={stock_after_replay})",
        )

        # Verify only 1 matching order in GET /api/pos/state
        _, st_after, _ = http_json("GET", "/api/pos/state", headers=pos_hcm_hdr)
        matching_orders = [o for o in (st_after.get("orders") or []) if o.get("id") == created_oid]
        check(len(matching_orders) == 1, f"Exactly 1 order row exists for {created_oid} (found {len(matching_orders)})")

        # Branch-to-HQ outbox flush is idempotent
        fl1_code, fl1, _ = http_json("POST", "/api/pos/branch-sync/flush", headers=pos_hcm_hdr)
        fl2_code, fl2, _ = http_json("POST", "/api/pos/branch-sync/flush", headers=pos_hcm_hdr)
        bs_code, bs_body, _ = http_json("GET", "/api/pos/branch-sync/status", headers=pos_hcm_hdr)
        check(
            fl1_code == 200 and fl2_code == 200 and bs_code == 200 and bs_body.get("ok"),
            f"Branch-to-HQ outbox flush & status endpoints succeed idempotently (fl1={fl1_code}, fl2={fl2_code}, status={bs_code})",
        )

        # Cancel temporary pending order & confirm stock restored once; completed & already-cancelled orders reject cancel (409)
        if created_oid:
            cc_code, _, _ = http_json("POST", f"/api/pos/orders/{created_oid}/cancel", {}, headers=pos_hcm_hdr)
            created_orders_to_cancel.remove((created_oid, pos_hcm_hdr))
            stock_restored = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
            check(
                cc_code == 200 and stock_restored == stock_before,
                f"Cancel restores stock cleanly (cc={cc_code}, restored={stock_restored} vs before={stock_before})",
            )
            cc2_code, _, _ = http_json("POST", f"/api/pos/orders/{created_oid}/cancel", {}, headers=pos_hcm_hdr)
            stock_after_cc2 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
            check(
                cc2_code == 409 and stock_after_cc2 == stock_before,
                f"Double-cancel rejected with 409 & no duplicate restock (cc2={cc2_code}, stock={stock_after_cc2} vs before={stock_before})",
            )
            comp_cc_code, _, _ = http_json("POST", "/api/pos/orders/DH-2611-084/cancel", {}, headers=pos_hcm_hdr)
            check(
                comp_cc_code == 409,
                f"Cancelling completed order DH-2611-084 rejected with 409 (code={comp_cc_code})",
            )

        # ------------------------------------------------------------------
        # 3. Rejection at Sync: Out-of-Stock & Already-Sold Serial
        # ------------------------------------------------------------------
        print("\n[Test 3] Server rejects out-of-stock orders & already-sold serials without mutating stock")
        stock_pre_rej = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        oos_code, oos_body, _ = http_json(
            "POST",
            "/api/pos/orders",
            {
                "customerName": "Khách Hết Hàng",
                "paymentMethod": "Tiền mặt",
                "items": [{"sku": probe_sku, "qty": 99999}],
                "clientRequestId": f"sync-oos-{run_tag}",
            },
            headers=pos_hcm_hdr,
        )
        stock_post_oos = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        check(
            oos_code == 409 and stock_post_oos == stock_pre_rej,
            f"Out-of-stock sync rejected with 409 & stock untouched (code={oos_code}, stock={stock_post_oos} vs {stock_pre_rej})",
        )

        # Sell 1 unit (pending so cleanup can cancel & restore stock) to get a guaranteed DaBan serial on HCM01
        s1_code, s1_body, _ = http_json(
            "POST",
            "/api/pos/orders",
            {
                "customerName": "Khách Serial 1",
                "paymentMethod": "Tiền mặt",
                "status": "Chờ xác nhận",
                "items": [{"sku": probe_sku, "qty": 1}],
                "clientRequestId": f"sync-sn1-{run_tag}",
            },
            headers=pos_hcm_hdr,
        )
        assert s1_code == 200 and (s1_body.get("serials") or []), f"Setup sale for serial conflict failed: {s1_code} {s1_body}"
        s1_oid = (s1_body.get("order") or {}).get("id")
        sold_sn = s1_body["serials"][0]
        created_orders_to_cancel.append((s1_oid, pos_hcm_hdr))
        stock_after_s1 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")

        s2_code, s2_body, _ = http_json(
            "POST",
            "/api/pos/orders",
            {
                "customerName": "Khách Serial Trùng",
                "paymentMethod": "Tiền mặt",
                "items": [{"sku": probe_sku, "qty": 1, "serials": [sold_sn]}],
                "clientRequestId": f"sync-sn2-{run_tag}",
            },
            headers=pos_hcm_hdr,
        )
        stock_after_s2 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        check(
            s2_code == 409 and stock_after_s2 == stock_after_s1,
            f"Already-sold serial {sold_sn} rejected with 409 & stock rolled back (code={s2_code}, stock={stock_after_s2} vs {stock_after_s1})",
        )

        # Cancel s1 to restore stock
        http_json("POST", f"/api/pos/orders/{s1_oid}/cancel", {}, headers=pos_hcm_hdr)
        created_orders_to_cancel.remove((s1_oid, pos_hcm_hdr))

        # ------------------------------------------------------------------
        # 4 & 5. Warranty Ticket HQ Copy, Photo Dedup, Permissions & Cross-Branch Read-Only Lookup
        # ------------------------------------------------------------------
        print("\n[Test 4 & 5] Warranty tickets + photos HQ copy, content-hash idempotency, permissions & read-only lookup")
        # Auth & permission gates
        for method, path, payload in (
            ("GET", "/api/pos/warranties", None),
            ("GET", "/api/pos/warranties/RMA-2611-12/photos", None),
            ("POST", "/api/pos/warranties/RMA-2611-12/photos", {"dataUrl": "data:image/png;base64,AA==", "filename": "x.png"}),
            ("GET", "/api/pos/branch-sync/status", None),
            ("GET", "/api/warranty-lookup?q=RMA-2611-12", None),
            ("POST", "/api/warranties", {"branch": "HCM01", "serial": "SN-NV4070S-8821", "issue": "Test"}),
        ):
            ac, _, _ = http_json(method, path, payload)
            check(ac == 401, f"Anonymous {method} {path} -> 401 (got {ac})")

        c_w_code, _, _ = http_json("GET", "/api/pos/warranties", headers=cust_hdr)
        c_lk_code, _, _ = http_json("GET", "/api/warranty-lookup?q=RMA-2611-12", headers=cust_hdr)
        check(c_w_code == 403 and c_lk_code == 403, f"Customer refused on warranty APIs (pos={c_w_code}, lookup={c_lk_code})")

        # POS warranties scoped strictly to caller branch
        pw_code, pw_body, _ = http_json("GET", "/api/pos/warranties", headers=pos_hcm_hdr)
        foreign_w = [w.get("branch") for w in (pw_body.get("warranties") or []) if w.get("branch") != "HCM01"]
        check(pw_code == 200 and not foreign_w, f"GET /api/pos/warranties for HCM01 leaks zero HN01 tickets (foreign={foreign_w})")

        # Cross-branch write/read refusal on POS warranty photo endpoints
        png_bytes, png_sha, png_data_url = make_unique_png(f"offline-warr-{run_tag}")
        cross_up_code, _, _ = http_json(
            "POST",
            "/api/pos/warranties/RMA-2611-11/photos",
            {"dataUrl": png_data_url, "filename": "cross.png", "contentHash": png_sha},
            headers=pos_hcm_hdr,
        )
        cross_get_code, _, _ = http_json("GET", "/api/pos/warranties/RMA-2611-11/photos", headers=pos_hcm_hdr)
        check(
            cross_up_code == 403 and cross_get_code == 403,
            f"HCM01 POS refused on HN01 warranty ticket RMA-2611-11 (upload={cross_up_code}, get={cross_get_code})",
        )

        # HN01 staff refused creating a warranty ticket on HCM01
        cross_create_w, _, _ = http_json(
            "POST",
            "/api/warranties",
            {"branch": "HCM01", "serial": "SN-NV4070S-8821", "issue": "Cross branch hack"},
            headers=erp_hn_hdr,
        )
        check(cross_create_w == 403, f"HN01 staff refused creating HCM01 warranty ticket -> 403 (got {cross_create_w})")

        # Create a fresh warranty ticket on HCM01 -> must be saved on branch AND copied to HQ
        cw_code, cw_body, _ = http_json(
            "POST",
            "/api/warranties",
            {
                "branch": "HCM01",
                "serial": "SN-NV4070S-8821",
                "customerId": "KH-001",
                "issue": f"Kiểm tra đồng bộ ảnh bảo hành {run_tag}",
                "status": "Đang kiểm tra",
            },
            headers=erp_hcm_hdr,
        )
        created_warranty_id = (cw_body.get("warranty") or {}).get("id")
        check(
            cw_code == 200 and bool(created_warranty_id) and cw_body.get("hqCopied") is True,
            f"HCM01 warranty ticket created & copied to HQ (code={cw_code}, id={created_warranty_id}, hqCopied={cw_body.get('hqCopied')})",
        )
        assert created_warranty_id, f"Failed to create warranty ticket: {cw_code} {cw_body}"

        # Mismatched contentHash must be rejected (400)
        bad_hash_code, _, _ = http_json(
            "POST",
            f"/api/pos/warranties/{created_warranty_id}/photos",
            {"dataUrl": png_data_url, "filename": "badhash.png", "contentHash": "0" * 64},
            headers=pos_hcm_hdr,
        )
        check(bad_hash_code == 400, f"Mismatched contentHash rejected -> 400 (got {bad_hash_code})")

        # Upload photo via JSON then replay exact same photo via multipart -> content-hash idempotency
        up1_code, up1, _ = http_json(
            "POST",
            f"/api/pos/warranties/{created_warranty_id}/photos",
            {
                "dataUrl": png_data_url,
                "filename": f"rma-{run_tag}.png",
                "caption": "Ảnh mặt sau thiết bị",
                "contentHash": png_sha,
            },
            headers=pos_hcm_hdr,
        )
        up2_code, up2, _ = http_multipart(
            f"/api/pos/warranties/{created_warranty_id}/photos-file",
            fields={"caption": "Ảnh mặt sau thiết bị", "tags": "bao-hanh", "contentHash": png_sha},
            file_field="file",
            filename=f"rma-{run_tag}.png",
            file_bytes=png_bytes,
            content_type="image/png",
            headers=pos_hcm_hdr,
        )
        check(
            up1_code == 200 and up2_code == 200
            and up1.get("sha256") == png_sha and up2.get("sha256") == png_sha
            and up2.get("deduplicated") is True,
            f"Warranty photo retry is content-hash idempotent (up1={up1_code}, up2={up2_code}, dedup={up2.get('deduplicated')})",
        )

        gp_code, gp_body, _ = http_json("GET", f"/api/pos/warranties/{created_warranty_id}/photos", headers=pos_hcm_hdr)
        matching_shas = [p for p in (gp_body.get("photos") or []) if p.get("sha256") == png_sha]
        check(
            gp_code == 200 and len(matching_shas) == 1,
            f"Warranty photo appears exactly ONCE after retry (count={len(matching_shas)})",
        )

        # Cross-branch read-only lookup from HN01 via GET /api/warranty-lookup returns ticket + photo
        lk_code, lk_body, _ = http_json(
            "GET",
            f"/api/warranty-lookup?q={urllib.parse.quote(created_warranty_id)}",
            headers=erp_hn_hdr,
        )
        lk_tickets = [t for t in (lk_body.get("tickets") or []) if t.get("id") == created_warranty_id]
        lk_photos = (lk_tickets[0].get("photos") or []) if lk_tickets else []
        lk_photo_hit = next((p for p in lk_photos if p.get("sha256") == png_sha), None)
        check(
            lk_code == 200 and len(lk_tickets) == 1 and lk_tickets[0].get("branch") == "HCM01" and lk_photo_hit is not None,
            f"HN01 GET /api/warranty-lookup finds HCM01 ticket & photo (code={lk_code}, tickets={len(lk_tickets)}, photo_found={lk_photo_hit is not None})",
        )

        # HN01 staff (with warranty permission) can read the warranty photo read-only
        img_hn_code, img_hn_bytes, _ = http_raw("GET", f"/api/media/hash/{png_sha}", headers=erp_hn_hdr)
        img_anon_code, _, _ = http_raw("GET", f"/api/media/hash/{png_sha}")
        check(
            img_hn_code == 200 and img_hn_bytes == png_bytes and img_anon_code == 401,
            f"HN01 read-only warranty photo GET -> 200 exact bytes, anonymous -> 401 (hn={img_hn_code}, anon={img_anon_code})",
        )

        # HN01 staff remains FORBIDDEN from writing or deleting HCM01 warranty photos
        hn_write_code, _, _ = http_json(
            "POST",
            "/api/media/upload",
            {
                "dataUrl": png_data_url,
                "filename": "hack.png",
                "entityType": "warranty",
                "entityId": created_warranty_id,
                "branch": "HN01",
                "contentHash": png_sha,
            },
            headers=erp_hn_hdr,
        )
        hn_del_code, _, _ = http_json(
            "DELETE",
            f"/api/media/entity/warranty/{created_warranty_id}",
            headers=erp_hn_hdr,
        )
        check(
            hn_write_code == 403 and hn_del_code == 403,
            f"HN01 staff cannot upload or delete HCM01 warranty photos (write={hn_write_code}, del={hn_del_code})",
        )

        # HN01 POS writable warranty list must NOT include HCM01 ticket
        hn_pw_code, hn_pw_body, _ = http_json("GET", "/api/pos/warranties", headers=pos_hn_hdr)
        hn_saw_hcm_ticket = any(w.get("id") == created_warranty_id for w in (hn_pw_body.get("warranties") or []))
        check(hn_pw_code == 200 and not hn_saw_hcm_ticket, f"HN01 POS warranty list excludes HCM01 ticket (leaked={hn_saw_hcm_ticket})")

        # ------------------------------------------------------------------
        # 6. Inter-Branch Transfers: Two-Sided Permissions & Stock Conservation
        # ------------------------------------------------------------------
        print("\n[Test 6] Inter-branch transfer permissions, stock conservation & double-receive guard")
        hcm_stock_0 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        hn_stock_0 = get_branch_stock(pos_hn_hdr, probe_sku, "HN01")

        tr_req_code, tr_req_body, _ = http_json(
            "POST",
            "/api/pos/transfers",
            {"from": "HN01", "sku": probe_sku, "qty": 1, "note": f"Sync test {run_tag}"},
            headers=pos_hcm_hdr,
        )
        tr_obj = tr_req_body.get("transfer") or {}
        tid = tr_obj.get("id")
        check(
            tr_req_code == 200 and bool(tid) and tr_obj.get("status") == "Chờ duyệt"
            and tr_obj.get("from") == "HN01" and tr_obj.get("to") == "HCM01",
            f"HCM01 creates pending transfer request from HN01 (code={tr_req_code}, id={tid}, status={tr_obj.get('status')})",
        )
        assert tid, f"Transfer creation failed: {tr_req_code} {tr_req_body}"

        # Pending transfer must NOT alter stock yet
        check(
            get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01") == hcm_stock_0
            and get_branch_stock(pos_hn_hdr, probe_sku, "HN01") == hn_stock_0,
            "Stock on both branches unchanged while transfer is Chờ duyệt",
        )

        # Receiver (HCM01) MUST NOT be allowed to dispatch HN01's stock
        bad_disp_code, _, _ = http_json("POST", f"/api/pos/transfers/{tid}/dispatch", {}, headers=pos_hcm_hdr)
        check(bad_disp_code == 403, f"Receiving branch HCM01 refused dispatch -> 403 (got {bad_disp_code})")

        # Sender (HN01) dispatches -> deducts HN01 only
        disp_code, disp_body, _ = http_json("POST", f"/api/pos/transfers/{tid}/dispatch", {}, headers=pos_hn_hdr)
        check(
            disp_code == 200 and (disp_body.get("transfer") or {}).get("status") == "Đang vận chuyển"
            and get_branch_stock(pos_hn_hdr, probe_sku, "HN01") == hn_stock_0 - 1
            and get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01") == hcm_stock_0,
            f"Sending branch HN01 dispatches & deducts HN01 stock only (code={disp_code})",
        )

        # Sender (HN01) MUST NOT be allowed to confirm receipt for HCM01
        bad_recv_code, _, _ = http_json("POST", f"/api/pos/transfers/{tid}/receive", {}, headers=pos_hn_hdr)
        check(bad_recv_code == 403, f"Sending branch HN01 refused receive -> 403 (got {bad_recv_code})")

        # Receiver (HCM01) confirms receipt -> credits HCM01, total stock conserved
        recv_code, recv_body, _ = http_json("POST", f"/api/pos/transfers/{tid}/receive", {}, headers=pos_hcm_hdr)
        hcm_stock_1 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        hn_stock_1 = get_branch_stock(pos_hn_hdr, probe_sku, "HN01")
        check(
            recv_code == 200 and (recv_body.get("transfer") or {}).get("status") == "Đã nhập kho"
            and hcm_stock_1 == hcm_stock_0 + 1 and hn_stock_1 == hn_stock_0 - 1
            and (hcm_stock_1 + hn_stock_1) == (hcm_stock_0 + hn_stock_0),
            f"Receiving branch HCM01 confirms receipt & total stock conserved (HCM01={hcm_stock_1}, HN01={hn_stock_1})",
        )

        # Double-receive replay must be rejected (409) without crediting stock twice
        dup_recv_code, _, _ = http_json("POST", f"/api/pos/transfers/{tid}/receive", {}, headers=pos_hcm_hdr)
        hcm_stock_2 = get_branch_stock(pos_hcm_hdr, probe_sku, "HCM01")
        check(
            dup_recv_code == 409 and hcm_stock_2 == hcm_stock_1,
            f"Double-receive rejected with 409 & no duplicate credit (code={dup_recv_code}, HCM01={hcm_stock_2})",
        )

        # Rebalance 1 unit back HCM01 -> HN01 so test leaves branch stock unchanged
        rb_code, _, _ = http_json(
            "POST",
            "/api/transfers",
            {
                "from": "HCM01",
                "to": "HN01",
                "sku": probe_sku,
                "qty": 1,
                "initStatus": "Đã nhập kho",
                "note": f"Rebalance sync test {run_tag}",
            },
            headers=admin_hdr,
        )
        check(rb_code == 200, f"Rebalanced 1 unit HCM01 -> HN01 cleanly (code={rb_code})")

    finally:
        # Clean up any remaining temporary orders, warranty media, warranty ticket, and tokens
        for oid, hdr in created_orders_to_cancel:
            try:
                http_json("POST", f"/api/pos/orders/{oid}/cancel", {}, headers=hdr, timeout=5.0)
            except Exception:
                pass
        if created_warranty_id and admin_hdr:
            try:
                http_json("DELETE", f"/api/media/entity/warranty/{created_warranty_id}", headers=admin_hdr, timeout=5.0)
            except Exception:
                pass
            try:
                http_json("DELETE", f"/api/warranties/{created_warranty_id}?branch=HCM01", headers=admin_hdr, timeout=5.0)
            except Exception:
                pass
        for logout_path, hdr in tokens_to_revoke:
            try:
                http_json("POST", logout_path, headers=hdr, timeout=5.0)
            except Exception:
                pass

    print("\n=== OFFLINE SYNC & RISK TEST SUMMARY ===")
    if failures:
        print(f"FAILED ({len(failures)} assertion(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL OFFLINE SYNC, IDEMPOTENCY, WARRANTY & TRANSFER TESTS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
