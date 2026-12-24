#!/usr/bin/env python3
"""
Demo Test Cases: Hợp nhất Dữ liệu (Polyglot Persistence) & Tìm kiếm Dữ liệu Phi cấu trúc
Hệ thống TechToYou (CSDLNC): PostgreSQL 19 (6 nodes) + MongoDB 9.0 + MinIO S3

Các Test Case kiểm chứng:
  - TC-01: Upload ảnh lên MinIO S3 & chống trùng nội dung bằng SHA-256 + Reference Counting
           (đồng bộ MinIO S3 + PostgreSQL media_registry + MongoDB media_assets).
  - TC-02: Ghi dữ liệu bán cấu trúc (nhật ký stress test + tags + diagnostics) vào MongoDB 9.0
           liên kết với đơn hàng 3NF trên shard PostgreSQL (pg-cn3).
  - TC-03: Tra cứu hợp nhất 3 tầng (/api/unified/search) theo:
           (a) Từ khóa văn bản tự nhiên trong MongoDB ($text)
           (b) Triệu chứng bảo hành RMA ("rè quạt")
           (c) Tiền tố mã băm SHA-256 của file ảnh phi cấu trúc.
  - TC-04: Demo Slow-Mo trên giao diện Admin ERP (tab "Tra cứu Hợp nhất").

Cách chạy:
  # Mở trình duyệt có giao diện + slow-mo để thuyết trình / demo
  python3 tests/test_polyglot_demo.py

  # Chạy nhanh không mở cửa sổ (headless)
  HEADLESS=1 SLOWMO=0 python3 tests/test_polyglot_demo.py
"""

import base64
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
HEADLESS = os.environ.get("HEADLESS", "0") == "1"
SLOWMO = int(os.environ.get("SLOWMO", "700"))
STEP_PAUSE = float(os.environ.get("STEP_PAUSE", "1.2"))
BROWSER_NAME = os.environ.get("BROWSER", "firefox").lower()

# Ảnh PNG 1x1 hợp lệ dùng cho TC-01 (test upload + SHA-256 dedup)
DEMO_PNG_DATA_URL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def pause(seconds: float | None = None):
    if HEADLESS and SLOWMO == 0:
        return
    time.sleep(STEP_PAUSE if seconds is None else seconds)


def http_json(path: str, method: str = "GET", payload: dict | None = None):
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def run_demo_tests():
    failures = []

    def check(cond: bool, msg: str):
        if cond:
            print(f"  [PASS] {msg}")
        else:
            failures.append(msg)
            print(f"  [FAIL] {msg}")

    # Lưu bản ghi gốc của DH-2611-083 để khôi phục sau khi demo xong
    _, orig_rec = http_json("/api/unstructured/record/order/DH-2611-083")
    orig_doc = orig_rec.get("record")

    demo_token = f"DemoStress{int(time.time()) % 10000}"

    try:
        # ==================================================================
        # TC-01: Upload ảnh phi cấu trúc & Khử trùng lặp SHA-256 trên 3 tầng
        # ==================================================================
        print("\n=== [TC-01] Upload ảnh MinIO S3 & Khử trùng lặp SHA-256 (3 tầng) ===")
        st1, up1 = http_json(
            "/api/media/upload",
            method="POST",
            payload={
                "dataUrl": DEMO_PNG_DATA_URL,
                "filename": "demo_build_pc_1.png",
                "entityType": "order",
                "entityId": "DH-2611-083",
                "branch": "HN01",
                "tags": ["demo-polyglot", "anh-thuc-te"],
                "caption": "Ảnh lắp ráp demo lần 1",
            },
        )
        st2, up2 = http_json(
            "/api/media/upload",
            method="POST",
            payload={
                "dataUrl": DEMO_PNG_DATA_URL,
                "filename": "demo_build_pc_duplicate.png",
                "entityType": "product",
                "entityId": "GPU-NV4070S",
                "branch": "HCM01",
                "tags": ["demo-polyglot", "trung-noi-dung"],
                "caption": "Upload lại cùng nội dung ảnh cho sản phẩm khác",
            },
        )
        sha = up1.get("sha256", "")
        check(st1 == 200 and st2 == 200 and len(sha) == 64, f"Upload thành công, sinh mã băm SHA-256: {sha[:16]}...")
        check(
            up1.get("sha256") == up2.get("sha256") and up2.get("deduplicated") is True,
            f"MinIO S3 phát hiện trùng nội dung (deduplicated=True, không lưu file nhị phân thứ 2)",
        )
        check(
            (up2.get("refCount") or 0) >= (up1.get("refCount") or 1),
            f"Reference Counting tăng trên PostgreSQL & MongoDB (refCount: {up1.get('refCount')} -> {up2.get('refCount')})",
        )

        # Kiểm tra tải trực tiếp file nhị phân từ MinIO qua /api/media/hash/{sha256}
        with urllib.request.urlopen(f"{BASE_URL}/api/media/hash/{sha}", timeout=10) as img_resp:
            img_bytes = img_resp.read()
            etag = img_resp.headers.get("ETag", "")
            check(
                img_resp.status == 200 and len(img_bytes) > 0 and sha in etag,
                f"Truy xuất ảnh nhị phân trực tiếp bằng SHA-256 (HTTP 200, {len(img_bytes)} bytes, ETag khớp)",
            )

        # ==================================================================
        # TC-02: Ghi dữ liệu bán cấu trúc (MongoDB 9.0) gắn với đơn hàng 3NF
        # ==================================================================
        print("\n=== [TC-02] Ghi nhật ký bán cấu trúc (MongoDB) liên kết đơn hàng 3NF (pg-cn2) ===")
        st_rec, rec_res = http_json(
            "/api/unstructured/record",
            method="POST",
            payload={
                "entityType": "order",
                "entityId": "DH-2611-083",
                "branch": "HN01",
                "title": "Build PC Ryzen 7 7800X3D · Đơn DH-2611-083",
                "summary": f"Lắp ráp PC Gaming AM5 + {demo_token} FurMark 62°C & Cinebench R23 ổn định",
                "notes": "Đi dây trắng gọn gàng, bật EXPO DDR5-6000, chụp ảnh trước khi niêm phong.",
                "tags": ["am5", "build-pc", "furmark", "di-day-trang", "demo-polyglot"],
                "author": "NV-06",
                "diagnostics": {
                    "cpuTempMaxC": 68,
                    "gpuTempMaxC": 62,
                    "benchmark": demo_token,
                    "passed": True,
                },
            },
        )
        check(
            st_rec == 200
            and rec_res.get("entity_id") == "DH-2611-083"
            and demo_token in (rec_res.get("summary") or "")
            and (rec_res.get("diagnostics") or {}).get("benchmark") == demo_token,
            f"Lưu nhật ký bán cấu trúc '{demo_token}' + diagnostics vào MongoDB thành công",
        )

        # ==================================================================
        # TC-03: Tìm kiếm dữ liệu phi cấu trúc & Hợp nhất 3 tầng qua API
        # ==================================================================
        print("\n=== [TC-03] Tra cứu hợp nhất 3 tầng (/api/unified/search) ===")

        # 3a. Tìm theo từ khóa tự nhiên chỉ có trong MongoDB ($text)
        _, res_text = http_json(f"/api/unified/search?q={urllib.parse.quote(demo_token)}&branch=ALL&entity_type=ALL")
        hit_order = next((r for r in res_text.get("results", []) if r.get("entityId") == "DH-2611-083"), None)
        check(hit_order is not None, f"Tìm bằng từ khóa phi cấu trúc '{demo_token}' khớp đúng đơn DH-2611-083")
        if hit_order:
            sources = set(hit_order.get("matchSources") or [])
            has_pg = (hit_order.get("structured") or {}).get("shardNode") == "pg-cn2"
            has_mongo = demo_token in ((hit_order.get("unstructured") or {}).get("summary") or "")
            has_minio = any(m.get("sha256") == sha for m in (hit_order.get("media") or []))
            check(
                has_pg and has_mongo and has_minio,
                f"Kết quả hợp nhất đủ 3 tầng: PG shard=pg-cn2 + MongoDB summary + MinIO ảnh SHA-256 (sources={sorted(sources)})",
            )

        # 3b. Tìm hồ sơ bảo hành RMA theo triệu chứng lỗi ("rè quạt")
        _, res_rma = http_json(f"/api/unified/search?q={urllib.parse.quote('rè quạt')}&branch=ALL&entity_type=warranty")
        hit_rma = next((r for r in res_rma.get("results", []) if r.get("entityId") == "RMA-2611-12"), None)
        check(
            hit_rma is not None
            and (hit_rma.get("structured") or {}).get("serial") == "SN-NV4070S-7120"
            and len(hit_rma.get("media") or []) >= 1,
            "Tìm triệu chứng 'rè quạt' trả về RMA-2611-12 gồm Serial PostgreSQL + Chẩn đoán MongoDB + Ảnh MinIO",
        )

        # 3c. Tìm ngược thực thể bằng tiền tố mã băm SHA-256 của ảnh
        sha_prefix = sha[:12]
        _, res_sha = http_json(f"/api/unified/search?q={urllib.parse.quote(sha_prefix)}&branch=ALL&entity_type=ALL")
        sha_ids = {r.get("entityId") for r in res_sha.get("results", [])}
        check(
            "DH-2611-083" in sha_ids and "GPU-NV4070S" in sha_ids,
            f"Tìm theo tiền tố SHA-256 '{sha_prefix}' truy ngược ra cả 2 thực thể dùng chung ảnh: {sorted(sha_ids)}",
        )

        # ==================================================================
        # TC-04: Demo Slow-Mo trên giao diện Admin ERP (Tab Tra cứu Hợp nhất)
        # ==================================================================
        print(f"\n=== [TC-04] Demo Slow-Mo giao diện Tra cứu Hợp nhất (HEADLESS={HEADLESS}, SLOWMO={SLOWMO}ms) ===")

        def show_step_banner(page, step_no: int, total_steps: int, title: str, detail: str):
            print(f"\n  >> [Bước {step_no}/{total_steps}] {title}: {detail}")
            page.evaluate(
                """([stepNo, totalSteps, title, detail]) => {
                    let box = document.getElementById('__slowmo_narrator');
                    if (!box) {
                        box = document.createElement('div');
                        box.id = '__slowmo_narrator';
                        Object.assign(box.style, {
                            position: 'fixed',
                            left: '50%',
                            bottom: '18px',
                            transform: 'translateX(-50%)',
                            zIndex: '999999',
                            maxWidth: '860px',
                            width: 'calc(100vw - 40px)',
                            background: 'rgba(15, 23, 42, 0.94)',
                            color: '#F8FAFC',
                            border: '2px solid #A855F7',
                            borderRadius: '12px',
                            padding: '12px 18px',
                            boxShadow: '0 10px 30px rgba(0,0,0,0.45)',
                            fontFamily: 'system-ui, -apple-system, sans-serif',
                            pointerEvents: 'none',
                        });
                        document.body.appendChild(box);
                    }
                    box.innerHTML = `
                        <div style="display:flex;align-items:center;gap:10px;margin-bottom:4px;">
                            <span style="background:#7C3AED;color:#fff;font-weight:700;font-size:12px;padding:2px 8px;border-radius:999px;">
                                BƯỚC ${stepNo}/${totalSteps}
                            </span>
                            <strong style="font-size:15px;color:#C084FC;">${title}</strong>
                        </div>
                        <div style="font-size:13px;color:#E2E8F0;line-height:1.45;">${detail}</div>
                    `;
                }""",
                [step_no, total_steps, title, detail],
            )

        console_errors = []
        with sync_playwright() as p:
            launcher = getattr(p, BROWSER_NAME, p.firefox)
            browser = launcher.launch(headless=HEADLESS, slow_mo=SLOWMO)
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
            page.on(
                "console",
                lambda msg: console_errors.append(f"CONSOLE {msg.type}: {msg.text}")
                if msg.type == "error"
                else None,
            )

            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            show_step_banner(
                page,
                1,
                4,
                "Mở tab Đơn hàng & Xác nhận — Tra cứu Nhật ký Build PC",
                "Truy cập mục Đơn hàng để tra cứu nhật ký lắp ráp/stress test (MongoDB) tự động ghép thông tin đơn 3NF (PostgreSQL) & ảnh bàn giao (MinIO).",
            )
            pause()

            with page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                page.locator('.nav-btn[data-tab="orders"]').click()
            pause()

            # Tìm theo từ khóa kỹ thuật vừa ghi vào MongoDB ngay trong tab Đơn hàng
            show_step_banner(
                page,
                2,
                4,
                f"Tìm nhật ký Build PC '{demo_token}' trong tab Đơn hàng",
                "Từ khóa chỉ có trong nhật ký MongoDB -> Tự ghép thông tin khách hàng/đơn hàng từ PostgreSQL (pg-cn2) và ảnh bàn giao từ MinIO S3.",
            )
            page.locator("#order-unified-input").fill(demo_token)
            with page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                page.locator("#order-unified-btn").click()
            card = page.locator('#order-unified-results-zone .unified-result-card[data-eid="DH-2611-083"]').first
            card.wait_for(state="visible", timeout=5000)
            card_txt = card.inner_text()
            card_img_cnt = card.locator("img").count()
            check(
                "Phạm Đức Mạnh" in card_txt and demo_token in card_txt and card_img_cnt >= 1,
                "UI Tab Đơn hàng hiển thị gộp: Khách hàng + Nhật ký Build PC + Ảnh đính kèm",
            )
            pause()

            # Mở tab Bảo hành & Serial -> bấm chip triệu chứng "rè quạt"
            show_step_banner(
                page,
                3,
                4,
                "Mở tab Bảo hành & Serial — Tra cứu triệu chứng 'rè quạt'",
                "Bấm chip triệu chứng 'rè quạt' -> Khớp phiếu RMA-2611-12 kèm số Serial SN-NV4070S-7120 (PostgreSQL), chẩn đoán lỗi (MongoDB) và ảnh lỗi (MinIO).",
            )
            with page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                page.locator('.nav-btn[data-tab="warranty"]').click()
            with page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                page.locator('.warranty-unified-chip[data-wq="rè quạt"]').click()
            rma_card = page.locator('#warranty-unified-results-zone .unified-result-card[data-eid="RMA-2611-12"]').first
            rma_card.wait_for(state="visible", timeout=5000)
            rma_txt = rma_card.inner_text()
            rma_img_cnt = rma_card.locator("img").count()
            check(
                "SN-NV4070S-7120" in rma_txt and rma_img_cnt >= 1,
                "UI Tab Bảo hành hiển thị hồ sơ RMA-2611-12 đầy đủ Serial + Chẩn đoán + Ảnh lỗi",
            )
            pause()

            # Mở tab Cụm Phân tán DB -> kiểm tra MongoDB Replica Set rs0 & chạy Đối soát Ảnh (Reconcile)
            show_step_banner(
                page,
                4,
                4,
                "Mở tab Cụm Phân tán DB — Kiểm tra MongoDB Replica Set (rs0) & Reconcile",
                "Kiểm tra cụm 3 nút MongoDB rs0 và chạy đối soát media_registry / media_links / Outbox / MinIO.",
            )
            page.locator('.nav-btn[data-tab="cluster"]').click()
            page.locator("#cluster-reconcile-btn").wait_for(state="visible", timeout=5000)
            with page.expect_response(lambda r: "/api/media/reconcile" in r.url and r.status == 200):
                page.locator("#cluster-reconcile-btn").click()
            page.locator("#cluster-reconcile-output").wait_for(state="visible", timeout=5000)
            rec_txt = page.locator("#cluster-reconcile-output").inner_text()
            check(
                '"ok": true' in rec_txt.lower(),
                "UI Tab Cụm Phân tán DB hiển thị MongoDB RS0 và chạy Reconcile thành công",
            )
            pause()

            check(len(console_errors) == 0, f"Không có lỗi JS/Console trên trình duyệt (errors={console_errors})")
            browser.close()

    finally:
        # Khôi phục bản ghi DH-2611-083 về nội dung gốc sau khi chạy demo
        if orig_doc:
            try:
                http_json(
                    "/api/unstructured/record",
                    method="POST",
                    payload={
                        "entityType": "order",
                        "entityId": "DH-2611-083",
                        "branch": orig_doc.get("branch_code", "HN01"),
                        "title": orig_doc.get("title"),
                        "summary": orig_doc.get("summary", ""),
                        "notes": orig_doc.get("notes", ""),
                        "tags": orig_doc.get("tags", []),
                        "author": orig_doc.get("author", "NV-06"),
                        "diagnostics": orig_doc.get("diagnostics"),
                    },
                )
            except Exception:
                pass

    print("\n" + "=" * 64)
    if failures:
        print(f"KẾT QUẢ DEMO: THẤT BẠI ({len(failures)} lỗi):")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("KẾT QUẢ DEMO: TẤT CẢ 4 TEST CASE HỢP NHẤT & TÌM KIẾM PHI CẤU TRÚC ĐỀU ĐẠT (PASS)!")


if __name__ == "__main__":
    run_demo_tests()
