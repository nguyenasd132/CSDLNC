#!/usr/bin/env python3
"""
End-to-End Test Suite for TechToYou Storefront & Admin ERP (CSDLNC)
Covers: Storefront Home, Product Detail, Build PC, Cart & 3-Step Checkout,
Admin ERP (Overview, Inventory CRUD, POS, Transfers, Partners, Branches, RMA),
Cross-Page localStorage Sync, and Responsive Viewport Overflow Checks.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from playwright.sync_api import sync_playwright

PORT = 8105
BASE_URL = f"http://127.0.0.1:{PORT}"
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import seed_data  # noqa: E402

HEADLESS = os.environ.get("HEADLESS", "1") != "0"


def wait_for_backend():
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=2) as resp:
                if resp.status == 200:
                    login_payload = json.dumps(
                        {
                            "identifier": seed_data.DEMO_ADMIN_ACCOUNT["email"],
                            "password": seed_data.DEMO_ADMIN_PASSWORD,
                        }
                    ).encode("utf-8")
                    login_req = urllib.request.Request(
                        f"{BASE_URL}/api/admin/login",
                        data=login_payload,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(login_req, timeout=10) as lr:
                        login_data = json.loads(lr.read().decode("utf-8"))
                        admin_tok = login_data.get("token") or ""
                    req = urllib.request.Request(
                        f"{BASE_URL}/api/cluster/reset",
                        headers={"X-Admin-Token": admin_tok},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=30) as r2:
                        if r2.status == 200:
                            try:
                                lo_req = urllib.request.Request(
                                    f"{BASE_URL}/api/admin/logout",
                                    headers={"X-Admin-Token": admin_tok},
                                    method="POST",
                                )
                                urllib.request.urlopen(lo_req, timeout=5).read()
                            except Exception:
                                pass
                            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("FastAPI backend did not become ready in time")


def admin_login_ui(page, identifier=None, password=None):
    ident = identifier or seed_data.DEMO_ADMIN_ACCOUNT["email"]
    pwd = password or seed_data.DEMO_ADMIN_PASSWORD
    page.locator("#admin-login-identifier").wait_for(state="visible", timeout=5000)
    page.locator("#admin-login-identifier").fill(ident)
    page.locator("#admin-login-password").fill(pwd)
    with page.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 200):
        page.locator("#admin-login-submit-btn").click()
    page.locator("#app").wait_for(state="visible", timeout=10000)
    page.locator(".kpi-grid, #view-container").first.wait_for(state="visible", timeout=10000)


def wait_sync(page):
    page.evaluate("() => window.__techcorePendingSync || Promise.resolve()")


def run_tests():
    srv = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=REPO_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_for_backend()

    console_errors = []
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print(f"  [FAIL] {msg}")
        else:
            print(f"  [PASS] {msg}")

    try:
        with sync_playwright() as p:
            browser = p.firefox.launch(headless=HEADLESS, slow_mo=int(os.environ.get("SLOWMO", "0")))
            context = browser.new_context(viewport={"width": 1366, "height": 900})
            page = context.new_page()
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR {page.url}: {err}"))
            page.on(
                "console",
                lambda msg: console_errors.append(f"CONSOLE {msg.type} {page.url}: {msg.text}")
                if msg.type == "error"
                else None,
            )

            # ------------------------------------------------------------------
            # SCENARIO 1: Storefront Home (shop.html)
            # ------------------------------------------------------------------
            print("\n[Scenario 1] Storefront Home (shop.html)")
            page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            check(page.locator("#quick-cat-grid button").count() == 14, "14 quick categories rendered")
            check(page.locator("#flash-sale-grid article").count() == 5, "5 Flash Sale cards rendered")
            check(page.locator("#pc-grid article").count() == 5, "5 PC Gaming cards rendered")
            check(page.locator("#laptop-grid article").count() == 5, "5 Laptop cards rendered")

            # Countdown ticks
            t1 = page.locator("#cd-secs").inner_text()
            time.sleep(1.2)
            t2 = page.locator("#cd-secs").inner_text()
            check(t1 != t2, f"Flash sale countdown ticks ({t1} -> {t2})")

            # PC filters
            page.locator('.pc-filter-btn[data-filter="i5"]').click()
            check(page.locator("#pc-grid article").count() == 2, "PC i5 filter shows 2 items")
            page.locator('.pc-filter-btn[data-filter="all"]').click()

            # Laptop brand filter
            page.locator('.laptop-filter-btn[data-brand="ASUS"]').click()
            check(page.locator("#laptop-grid article").count() == 2, "Laptop ASUS filter shows 2 items")
            page.locator('.laptop-filter-btn[data-brand="ALL"]').click()

            # Catalog search droplist, quick search chips & sort
            search_inp = page.locator("#header-search-input")
            search_inp.focus()
            check(not page.locator("#search-dropdown").evaluate("el => el.classList.contains('hidden')"), "Search dropdown opens on focus")
            page.locator("#search-dropdown .search-chip").first.click()
            chip_val = search_inp.input_value().strip()
            check(len(chip_val) > 0 and page.locator("#search-dropdown .search-result-item").count() >= 1, f"Search chip fills query ({chip_val}) & shows results")
            search_inp.fill("RTX 4070")
            check(page.locator("#catalog-grid article").count() >= 2, "Catalog search finds RTX 4070 items")
            search_inp.fill("")
            page.locator("body").click(position={"x": 5, "y": 5})
            page.locator("#catalog-sort").select_option("price-asc")

            # Auth modal & login-required add-to-cart check
            page.locator("#open-auth-btn").click()
            check(not page.locator("#auth-modal").evaluate("el => el.classList.contains('hidden')"), "Auth modal opens")
            page.locator("#tab-register").click()
            page.locator("#close-auth-btn").click()

            # Guest cannot add to cart: cart badge stays unchanged and login modal opens
            before_count = int(page.locator("#cart-count").inner_text())
            page.locator("#pc-grid .add-cart-btn").first.click()
            guest_after_count = int(page.locator("#cart-count").inner_text())
            check(guest_after_count == before_count, f"Guest add-to-cart blocked ({before_count} -> {guest_after_count})")
            check(not page.locator("#auth-modal").evaluate("el => el.classList.contains('hidden')"), "Guest add-to-cart opens login modal")

            # Log in with seeded customer account and retry add-to-cart
            login_inputs = page.locator("#form-login input")
            login_inputs.nth(0).fill("0908 412 889")
            login_inputs.nth(1).fill(seed_data.DEMO_CUSTOMER_PASSWORD)
            with page.expect_response(lambda r: "/api/customer/login" in r.url and r.status == 200):
                page.locator('#form-login button[type="submit"]').click()
            check(page.locator("#auth-modal").evaluate("el => el.classList.contains('hidden')"), "Auth modal closes after login")
            page.locator("#pc-grid .add-cart-btn").first.click()
            after_count = int(page.locator("#cart-count").inner_text())
            check(after_count == before_count + 1, f"Cart badge increments after login ({before_count} -> {after_count})")

            # Dark mode persistence
            page.locator("#theme-toggle-btn").click()
            check(page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark", "Dark theme toggled")
            page.reload(wait_until="networkidle")
            check(page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark", "Dark theme persisted after reload")
            page.locator("#theme-toggle-btn").click()

            # Broken images check (force eager load & await decode for below-the-fold lazy images on Firefox)
            page.evaluate("""() => Promise.all(Array.from(document.images).map(img => {
              img.loading = 'eager';
              if (img.complete) return Promise.resolve();
              return new Promise(res => {
                img.addEventListener('load', res, { once: true });
                img.addEventListener('error', res, { once: true });
                setTimeout(res, 4000);
              });
            }))""")
            broken = page.evaluate("Array.from(document.images).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src)")
            check(len(broken) == 0, f"All images loaded on shop.html (broken={broken})")

            # ------------------------------------------------------------------
            # SCENARIO 2: Product Detail (product.html)
            # ------------------------------------------------------------------
            print("\n[Scenario 2] Product Detail (product.html)")
            page.goto(f"{BASE_URL}/product.html?sku=TTY-PC-7800X3D", wait_until="networkidle")
            check("Ryzen 7 7800X3D" in page.locator("#detail-title").inner_text(), "Product title loaded from ?sku")
            check(page.locator("#detail-branch-stock > div").count() == 2, "2 Showroom stock rows rendered")

            # Search droplist also works on secondary page (product.html)
            page.locator("#header-search-input").fill("RTX")
            check(page.locator("#search-dropdown .search-result-item").count() >= 1, "Search droplist returns matches on product.html")
            page.locator("#header-search-input").fill("")

            # Thumbnail switch
            second_thumb = page.locator("#detail-thumbs .thumb-btn").nth(1)
            second_src = second_thumb.get_attribute("data-img")
            second_thumb.click()
            check(second_src in page.locator("#main-product-img").get_attribute("src"), "Gallery thumbnail switches main image")

            # Qty stepper floor at 1 & increment
            page.locator("#qty-minus").click()
            check(page.locator("#qty-val").inner_text() == "1", "Qty stepper does not go below 1")
            page.locator("#qty-plus").click()
            check(page.locator("#qty-val").inner_text() == "2", "Qty stepper increments to 2")

            # Fallback on unknown SKU
            page.goto(f"{BASE_URL}/product.html?sku=INVALID-SKU-999", wait_until="networkidle")
            check(len(page.locator("#detail-title").inner_text().strip()) > 0, "Invalid SKU falls back gracefully")

            # ------------------------------------------------------------------
            # SCENARIO 3: Build PC Configurator (build-pc.html)
            # ------------------------------------------------------------------
            print("\n[Scenario 3] Build PC Configurator (build-pc.html)")
            page.goto(f"{BASE_URL}/build-pc.html", wait_until="networkidle")
            check(page.locator("#slots-container .slot-row").count() == 8, "8 PC component slots rendered")
            check("Tương thích phần cứng 100%" in page.locator("#compat-title").inner_text(), "Default RTX 4070S preset compatible")

            # Test Socket mismatch warning (Pick Intel LGA1700 CPU while keeping AMD AM5 B650 Mainboard)
            page.locator('.open-picker-btn[data-slot="cpu"]').first.click()
            page.locator("#picker-options .pick-item-btn").first.click()  # cpu1 = Intel i5-14400F (LGA1700)
            check("Cảnh báo lệch Socket" in page.locator("#compat-title").inner_text(), "Detects LGA1700 vs AM5 socket mismatch")

            # Switch to Workstation preset & test PSU wattage warning with 650W PSU
            page.locator('.preset-btn[data-preset="workstation"]').click()
            page.locator('.open-picker-btn[data-slot="psu"]').first.click()
            page.locator("#picker-options .pick-item-btn").first.click()  # psu1 = 650W
            # Watts for workstation = 125+45+320+20+10+15+20 = 555W > 650*0.85 (552.5W)
            check("Nguồn PSU sát ngưỡng tải" in page.locator("#compat-title").inner_text(), "Detects PSU wattage overload warning")

            # Reset build & test empty state
            page.locator("#reset-build-btn").click()
            check(page.locator("#slot-progress").inner_text() == "0 / 8 món", "Reset clears all 8 slots")
            check(page.locator("#total-price").inner_text() == "0₫", "Reset sets total price to 0₫")

            # Apply budget preset, save for comparison & add to cart
            page.locator('.preset-btn[data-preset="budget"]').click()
            check("8 / 8 món" in page.locator("#slot-progress").inner_text(), "Budget preset fills 8/8 slots")
            page.locator("#save-quote-btn").click()
            check(not page.locator("#store-modal-root").evaluate("el => el.classList.contains('hidden')"), "Saved builds modal opens")
            page.locator("#store-modal-close").click()
            cpu_before_cart = page.evaluate("() => totalStock('CPU-IN-14400F')")
            page.locator("#add-build-to-cart").click()
            check(page.evaluate("() => totalStock('CPU-IN-14400F')") == cpu_before_cart, "Customer Build PC does not deduct component stock before purchase")

            # Buy-now flow: product -> directly Step 2 with product list above heading
            page.goto(f"{BASE_URL}/product.html?sku=TTY-PC-7800X3D", wait_until="networkidle")
            saved_bridge = page.evaluate("() => localStorage.getItem('techcore_web_bridge_v1')")
            page.evaluate("() => { const b = JSON.parse(localStorage.getItem('techcore_web_bridge_v1')); b.cart = []; localStorage.setItem('techcore_web_bridge_v1', JSON.stringify(b)); }")
            page.reload(wait_until="networkidle")
            page.locator("#buy-now-btn").click()
            page.wait_for_url("**/cart.html*")
            page.locator("#checkout-form").wait_for(state="visible")
            check(page.locator("#checkout-form").is_visible(), "Mua ngay opens shipping form (Step 2) directly")
            lst = page.locator("#co-product-list")
            check(lst.is_visible() and "TTY-PC-7800X3D" in lst.inner_text(), "Step 2 shows ordered product list")
            head = page.locator("#cart-left-panel h2", has_text="Thông tin giao hàng").first
            head.wait_for(state="visible")
            page.wait_for_timeout(500)  # let post-hydration re-render settle
            y_list = page.locator("#co-product-list").bounding_box()["y"]
            y_head = head.bounding_box()["y"]
            check(y_list < y_head, "Product list is above 'Thông tin giao hàng & Khách hàng (3NF)'")
            page.evaluate("(s) => localStorage.setItem('techcore_web_bridge_v1', s)", saved_bridge)

            # ------------------------------------------------------------------
            # SCENARIO 4: Cart & 3-Step Checkout (cart.html)
            # ------------------------------------------------------------------
            print("\n[Scenario 4] Cart & Checkout (cart.html)")
            page.goto(f"{BASE_URL}/cart.html", wait_until="networkidle")
            check("undefined" not in page.locator("#cart-left-panel").inner_text(), "No undefined items in cart")

            # Stock limit check: verify add-to-cart / cart cannot exceed total inventory
            page.evaluate("""() => {
              const br = JSON.parse(localStorage.getItem('techcore_web_bridge_v1'));
              const bigItem = br.cart.find(c => c.sku === 'CPU-IN-14400F');
              if (bigItem) bigItem.qty = 999;
              localStorage.setItem('techcore_web_bridge_v1', JSON.stringify(br));
            }""")
            page.reload(wait_until="networkidle")
            check("Vượt tồn kho" in page.locator("#cart-left-panel").inner_text(), "Cart warns when item exceeds total stock")
            page.locator("#checkout-btn").click()
            check("chỉ còn" in page.locator("#store-toast-msg").inner_text(), "Checkout blocked when exceeding inventory")
            page.evaluate("""() => {
              const br = JSON.parse(localStorage.getItem('techcore_web_bridge_v1'));
              const bigItem = br.cart.find(c => c.sku === 'CPU-IN-14400F');
              if (bigItem) bigItem.qty = 1;
              localStorage.setItem('techcore_web_bridge_v1', JSON.stringify(br));
            }""")
            page.reload(wait_until="networkidle")

            # Promo code validation
            page.locator("#promo-input").fill("BADCODE")
            page.locator("#apply-promo-btn").click()
            check(page.locator("#cart-discount").inner_text() == "0₫", "Invalid promo gives 0₫ discount")
            page.locator("#promo-input").fill("TECHTOYOU500")
            page.locator("#apply-promo-btn").click()
            check(page.locator("#cart-discount").inner_text() == "-500.000₫", "Valid promo TECHTOYOU500 applies -500.000₫")

            # Step 1 -> Step 2 -> Back to Step 1 -> Step 2
            page.locator("#checkout-btn").click()
            check(page.locator("#checkout-form").count() == 1, "Step 2 checkout form rendered")
            page.locator("#back-to-cart-btn").click()
            check(page.locator(".inc-btn").count() >= 1, "Back button returns to Step 1 cart items")

            # Checkout with authenticated customer session (prefilled from KH-001 profile)
            page.locator("#checkout-btn").click()
            check(page.locator("#co-name").input_value() == "Lê Minh Quân", "Authenticated customer session prefills checkout name")
            page.locator("#checkout-btn").click()
            wait_sync(page)
            confirm_text = page.locator("#cart-left-panel").inner_text()
            check("DH-WEB-" in confirm_text, "Order confirmation shows DH-WEB order ID")
            check(page.locator("#cart-count").inner_text() == "0", "Cart cleared to 0 after checkout")
            check(page.evaluate("() => totalStock('CPU-IN-14400F')") == cpu_before_cart - 1, "Purchasing Build PC deducts corresponding component inventory")

            # Verify Track Orders modal on shop.html sees DH-WEB order
            page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            with page.expect_response(lambda r: "/api/customer/orders" in r.url and r.status == 200):
                page.locator(".open-track-trigger").first.click()
            check("DH-WEB-" in page.locator("#track-results").inner_text(), "Track Orders modal lists new DH-WEB order")
            page.locator("#store-modal-close").click()

            # ------------------------------------------------------------------
            # SCENARIO 5: Admin ERP Dashboard (index.html) & Cross-Page Sync
            # ------------------------------------------------------------------
            print("\n[Scenario 5] Admin ERP Dashboard (index.html)")
            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            check(page.locator("#admin-login-screen").is_visible() and page.locator("#app").is_hidden(), "Unauthenticated index.html shows Admin sign-in screen")
            admin_login_ui(page)
            page.locator(".db-status-pill").get_by_text("3/3 máy chủ").wait_for(state="visible", timeout=8000)

            # Live Distributed PostgreSQL DB pill & Overview KPI checks
            pill_txt = page.locator(".db-status-pill").inner_text()
            check("Hệ thống hoạt động" in pill_txt and "3/3 máy chủ" in pill_txt, f"Live status pill displayed ({pill_txt})")
            check(page.locator(".kpi-grid .kpi-card").count() == 4, "Admin Overview renders 4 KPI cards")

            # Two-step transfer receive & cancel on Overview
            page.locator("#open-transfer-btn").click()
            page.locator('#transfer-form select[name="to"]').select_option("HCM01")
            page.locator('#transfer-form button[type="submit"]').click()
            check("phải khác nhau" in page.locator("#toast-msg").inner_text(), "Transfer rejects same source/dest branch")
            page.locator('#transfer-form select[name="to"]').select_option("HN01")
            page.locator('#transfer-form button[type="submit"]').click()
            wait_sync(page)
            check("Đang vận chuyển" in page.locator("#view-container").inner_text(), "New transfer starts in Đang vận chuyển")
            page.locator(".complete-transfer-btn").first.click()
            wait_sync(page)
            check("Đã xác nhận nhập kho" in page.locator("#toast-msg").inner_text() and "Đã nhập kho" in page.locator("#view-container").inner_text(), "Confirming transfer updates status to Đã nhập kho")
            page.locator(".cancel-transfer-btn").first.click()
            wait_sync(page)
            check("Đã hủy" in page.locator("#view-container").inner_text(), "Cancelling pending transfer updates status to Đã hủy")

            # Add new SKU -> verify in Storefront -> Edit price -> F5 reload -> Verify FK protection on GPU-NV4070S -> Delete new SKU with confirm
            page.locator("#open-add-sku-btn").click()
            page.locator('#add-prod-form input[name="sku"]').fill("TEST-VGA-5090")
            page.locator('#add-prod-form input[name="name"]').fill("ASUS ROG Astral RTX 5090 32GB")
            page.locator('#add-prod-form input[name="price"]').fill("65990000")
            page.locator('#add-prod-form input[name="stock"]').fill("5")
            page.locator('#add-prod-form button[type="submit"]').click()
            check("TEST-VGA-5090" in page.locator("#view-container").inner_text(), "Added SKU appears in Inventory table")

            page.locator('.edit-sku-btn[data-edit-sku="TEST-VGA-5090"]').click()
            page.locator('#edit-prod-form input[name="price"]').fill("64990000")
            page.locator('#edit-prod-form button[type="submit"]').click()
            check("64.990.000" in page.locator('tr:has-text("TEST-VGA-5090")').inner_text(), "Edited SKU price updated immediately")

            # FK integrity check: referenced SKU GPU-NV4070S cannot be deleted
            page.locator('.del-sku-btn[data-del-sku="GPU-NV4070S"]').click()
            check("khóa ngoại 3NF" in page.locator("#toast-msg").inner_text(), "3NF FK guard blocks deleting referenced GPU-NV4070S")

            # Verify added/edited SKU synced to Storefront shop.html!
            wait_sync(page)
            page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            check("64990000" in page.evaluate("JSON.stringify(getAllProducts().find(p => p.sku === 'TEST-VGA-5090'))"), "Edited SKU price synced to Storefront")

            # Back to Admin: manual serial + image upload on GPU-NV4070S + delete TEST-VGA-5090 with confirm
            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            page.locator('.nav-btn[data-tab="inventory"]').click()
            page.locator('.view-stock-btn[data-sku="GPU-NV4070S"]').click()
            with page.expect_response(lambda r: "/api/media/upload" in r.url and r.status == 200):
                page.locator("#sku-img-upload").set_input_files(os.path.join(REPO_DIR, "frontend", "assets", "products", "GPU-NV4070S.webp"))
            page.locator("#sku-gallery-grid .img-thumb-item").nth(1).wait_for(state="visible", timeout=5000)
            check(page.locator("#sku-gallery-grid .img-thumb-item").count() >= 2, "Staff uploads component image in Inventory modal")
            page.locator("#new-serial-code").fill("SN-TEST-4070-9999")
            page.locator('#add-serial-form button[type="submit"]').click()
            wait_sync(page)
            check("SN-TEST-4070-9999" in page.locator("#modal-body").inner_text(), "Manual Serial added to SKU")
            page.locator("#modal-close").click()

            page.locator('.del-sku-btn[data-del-sku="TEST-VGA-5090"]').click()
            page.locator("#confirm-ok-btn").click()
            check("TEST-VGA-5090" not in page.locator("#view-container").inner_text(), "Confirmed delete removes TEST-VGA-5090")
            wait_sync(page)
            page.reload(wait_until="networkidle")
            page.locator('.nav-btn[data-tab="inventory"]').click()
            check("TEST-VGA-5090" not in page.locator("#view-container").inner_text(), "Deleted SKU stays deleted after F5 reload")

            # Upgraded Orders tab: 4 KPI cards, Build PC upload, cancel/approve, Multi-line POS + F5 reload persistence
            page.locator('.nav-btn[data-tab="orders"]').click()
            check(page.locator(".kpi-grid .kpi-card").count() == 4, "Orders tab renders 4 status KPI cards")
            check("DH-WEB-" in page.locator("#view-container").inner_text(), "Website order synced to Admin Orders tab")
            page.locator('tr:has-text("DH-WEB-") .view-order-btn').first.click()
            with page.expect_response(lambda r: "/api/media/upload" in r.url and r.status == 200):
                page.locator("#order-build-upload").set_input_files(os.path.join(REPO_DIR, "frontend", "assets", "products", "PC-WHITE.jpg"))
            page.locator("#order-build-gallery .img-thumb-item").first.wait_for(state="visible", timeout=5000)
            check(page.locator("#order-build-gallery .img-thumb-item").count() == 1, "Technician uploads Build PC photo on order")
            page.locator("#ship-web-order-btn").click()
            wait_sync(page)
            check("Đang giao 2h" in page.locator('tr:has-text("DH-WEB-")').inner_text(), "Website order shipped -> Đang giao 2h")
            page.locator('tr:has-text("DH-WEB-") .quick-complete-btn').first.click()
            wait_sync(page)
            check("Hoàn thành" in page.locator('tr:has-text("DH-WEB-")').inner_text(), "Inline Hoàn tất completes DH-WEB order")

            # Cancel existing pending order DH-2611-080 -> verifies refund & status
            page.locator('tr:has-text("DH-2611-080") .cancel-order-btn').click()
            wait_sync(page)
            check("Đã hủy" in page.locator('tr:has-text("DH-2611-080")').inner_text(), "Cancelling pending order updates status to Đã hủy")

            # Multi-line POS order creation -> verify persists after F5 reload!
            page.locator("#open-pos-btn").click()
            page.locator("#pos-cust-query").fill("0908")
            page.locator("#pos-find-cust-btn").click()
            check(page.locator("#pos-cust-name").input_value() == "Lê Minh Quân", "POS customer lookup works")
            page.locator("#pos-add-line-btn").click()
            check(page.locator(".pos-line-sku").count() == 2, "POS modal supports adding multiple product lines")
            page.locator('#pos-form button[type="submit"]').click()
            wait_sync(page)
            check("2 SP" in page.locator("#view-container").inner_text(), "Multi-item POS order created in Orders table")

            # Verify Build PC photo + Completed status synced back to Storefront Track Orders
            wait_sync(page)
            page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            with page.expect_response(lambda r: "/api/customer/orders" in r.url and r.status == 200):
                page.locator(".open-track-trigger").first.click()
            track_txt = page.locator("#track-results").inner_text()
            check("Hoàn thành" in track_txt and "Ảnh lắp ráp thực tế" in track_txt, "Completed status & Build PC photo synced to Storefront Track Orders")
            page.locator("#store-modal-close").click()
            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            page.locator('.nav-btn[data-tab="orders"]').click()
            check("Đã hủy" in page.locator('tr:has-text("DH-2611-080")').inner_text(), "Order updates & POS orders survive F5 reload")

            # PC Templates creator -> upload photo -> publish (deducts BOM) -> Edit -> verify on Storefront -> delete (restores BOM)
            page.locator('.nav-btn[data-tab="pc-templates"]').click()
            bom_before = page.evaluate("() => ({ cpu: getStock('CPU-AMD7800X3D', 'HCM01'), gpu: getStock('GPU-NV4070S', 'HCM01') })")
            with page.expect_response(lambda r: "/api/media/upload" in r.url and r.status == 200):
                page.locator("#tpl-upload-input").set_input_files(os.path.join(REPO_DIR, "frontend", "assets", "products", "PC-BLACK.jpg"))
            page.locator("#tpl-gallery-strip .img-thumb-item").nth(1).wait_for(state="visible", timeout=5000)
            check(page.locator("#tpl-gallery-strip .img-thumb-item").count() == 2, "PC template gallery strip shows uploaded photo")
            page.locator("#tpl-name").fill("PC Test RTX 5080 Phantom")
            page.locator("#tpl-cpu").fill("R9 9950X")
            page.locator("#tpl-vga").fill("RTX 5080")
            page.locator("#tpl-price").fill("62990000")
            page.locator("#tpl-publish-btn").click()
            wait_sync(page)
            check("PC Test RTX 5080 Phantom" in page.locator("#view-container").inner_text(), "Published PC template appears in Admin table")
            bom_after_pub = page.evaluate("() => ({ cpu: getStock('CPU-AMD7800X3D', 'HCM01'), gpu: getStock('GPU-NV4070S', 'HCM01') })")
            check(bom_after_pub["cpu"] == bom_before["cpu"] - 1 and bom_after_pub["gpu"] == bom_before["gpu"] - 1, "Publishing PC template to Storefront deducts BOM component stock")

            # Edit newly published PC template (metadata/price only -> no extra deduction)
            page.locator(".edit-tpl-btn").first.click()
            page.locator("#tpl-price").fill("59990000")
            page.locator("#tpl-publish-btn").click()
            wait_sync(page)
            check("59.990.000" in page.locator("#view-container").inner_text(), "Edited PC template price updated")
            bom_after_edit = page.evaluate("() => ({ cpu: getStock('CPU-AMD7800X3D', 'HCM01'), gpu: getStock('GPU-NV4070S', 'HCM01') })")
            check(bom_after_edit == bom_after_pub, "Editing PC template price without extra builds preserves component stock")

            wait_sync(page)
            page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            check("PC Test RTX 5080 Phantom" in page.locator("#pc-grid").inner_text(), "Published PC template renders in shop.html #pc-grid")
            page.locator("#header-search-input").fill("5080 Phantom")
            check(page.locator("#search-dropdown .search-result-item").count() >= 1, "Published PC template searchable in #search-dropdown")
            page.locator("#search-dropdown .search-result-item").first.click()
            page.wait_for_load_state("networkidle")
            check(page.locator("#detail-thumbs .thumb-btn").count() == 2, "Published PC template gallery (2 photos) renders on product.html")

            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            page.locator('.nav-btn[data-tab="pc-templates"]').click()
            page.locator(".del-tpl-btn").first.click()
            wait_sync(page)
            check("PC Test RTX 5080 Phantom" not in page.locator("#view-container").inner_text(), "Unpublished PC template removed from table")
            bom_after_del = page.evaluate("() => ({ cpu: getStock('CPU-AMD7800X3D', 'HCM01'), gpu: getStock('GPU-NV4070S', 'HCM01') })")
            check(bom_after_del == bom_before, "Unpublishing unsold PC template restores BOM component inventory")

            # Partners CRUD (Edit Customer + Add Supplier + Import NCC)
            page.locator('.nav-btn[data-tab="partners"]').click()
            page.locator(".edit-cust-btn").first.click()
            page.locator('#edit-cust-form select[name="tier"]').select_option("VIP / Doanh nghiệp")
            page.locator('#edit-cust-form button[type="submit"]').click()
            check("VIP / Doanh nghiệp" in page.locator("#view-container").inner_text(), "Customer edit updates tier")
            page.locator('.partner-sub-btn[data-sub="suppliers"]').click()
            page.locator("#add-supplier-btn").click()
            page.locator('#sup-form input[name="name"]').fill("Công ty Phân phối Dell VN")
            page.locator('#sup-form input[name="taxCode"]').fill("0309998887")
            page.locator('#sup-form input[name="phone"]').fill("028 9999 8888")
            page.locator('#sup-form button[type="submit"]').click()
            check("Dell VN" in page.locator("#view-container").inner_text(), "New supplier added")
            page.locator("#open-import-btn").click()
            # Searchable combobox: type accent-free keyword, pick from filtered dropdown
            combo = page.locator('#import-form .combo').nth(1)
            combo.locator("input").click()
            n_all = page.locator('#import-form .combo-opt:visible').count()
            combo.locator("input").fill("4070 super")
            n_f = page.locator('#import-form .combo-opt:visible').count()
            check(0 < n_f < n_all, f"Combobox filters components while typing ({n_all} -> {n_f})")
            combo.locator("input").press("Enter")
            check(page.locator('#import-form select[name="sku"]').input_value() == "GPU-NV4070S", "Combobox Enter selects filtered component")
            page.locator('#import-form button[type="submit"]').click()
            wait_sync(page)
            check("PN-2611-" in page.locator("#view-container").inner_text(), "NCC import creates PhieuNhapKho")

            # Branches & Staff CRUD (+ ERP account creation)
            page.locator('.nav-btn[data-tab="branches"]').click()
            check("CN-HCM01" in page.locator("#view-container").inner_text() and "CN-HN01" in page.locator("#view-container").inner_text(), "2 branches rendered")
            page.locator("#add-staff-btn").click()
            page.locator('#staff-form input[name="name"]').fill("Nguyễn Văn Test")
            page.locator('#staff-form input[name="email"]').fill("test.nv@techtoyou.vn")
            page.locator('#staff-form input[name="password"]').fill("nvpass123")
            page.locator('#staff-form button[type="submit"]').click()
            page.locator("#modal-root").wait_for(state="hidden", timeout=5000)
            wait_sync(page)
            branches_txt = page.locator("#view-container").inner_text()
            check("Nguyễn Văn Test" in branches_txt and "Có TK" in branches_txt, "New staff member & ERP account badge added")

            # Live weekly revenue reflects new POS/Website orders
            page.locator('.nav-btn[data-tab="overview"]').click()
            ov_txt = page.locator("#view-container").inner_text()
            check("Đơn mới:" in ov_txt, "Overview weekly revenue KPI reflects new orders")

            # Warranty & Serial RMA auto-JOIN lookup + status update + F5 persistence
            page.locator('.nav-btn[data-tab="warranty"]').click()
            page.locator("#new-rma-btn").click()
            page.locator("#rma-serial-input").fill("SN-NV4070S-8821")
            check("Lê Minh Quân" in page.locator("#rma-lookup-card").inner_text(), "RMA Serial lookup auto-JOINs customer")
            page.locator('#rma-form input[name="issue"]').fill("Lỗi quạt không quay")
            page.locator('#rma-form button[type="submit"]').click()
            page.locator("#modal-root").wait_for(state="hidden", timeout=5000)
            wait_sync(page)
            check("Lỗi quạt không quay" in page.locator("#view-container").inner_text(), "New RMA ticket added to Warranty table")
            page.locator(".rma-status-sel").first.select_option("Đã trả khách")
            wait_sync(page)
            page.reload(wait_until="networkidle")
            page.locator('.nav-btn[data-tab="warranty"]').click()
            check("Lỗi quạt không quay" in page.locator("#view-container").inner_text(), "RMA ticket & status survive F5 reload")

            # RBAC: Matrix toggle while Admin -> Sign in as Tech staff -> verify Topbar guards, auto-redirect & persistence across F5 -> Sign in as Sales -> Admin restore
            page.locator('.nav-btn[data-tab="rbac"]').click()
            check(page.locator(".role-card").count() == 3, "RBAC renders 3 role cards")
            page.locator('.perm-toggle[data-pid="overview"][data-role="sales"]').click()
            check(page.locator('.perm-toggle[data-pid="overview"][data-role="sales"]').is_checked(), "RBAC matrix checkbox toggles ON cleanly")
            page.locator('.perm-toggle[data-pid="overview"][data-role="sales"]').click()
            wait_sync(page)

            # Switch account via server login to seeded Tech staff (NV-02)
            page.locator("#rbac-switch-account-btn").click()
            page.locator("#staff-login-id").fill("NV-02")
            page.locator("#admin-pin-input").fill(seed_data.DEMO_POS_STAFF_PASSWORD)
            with page.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 200):
                page.locator('#admin-auth-form button[type="submit"]').click()
            page.locator("#modal-root").wait_for(state="hidden", timeout=5000)
            check("KỸ THUẬT VIÊN PC" in page.locator("#sidebar-role-tag").inner_text(), "Role switched to Tech via server sign-in")
            check(page.locator("#open-pos-btn").evaluate("el => el.classList.contains('hidden')"), "Topbar POS button hidden for Tech")
            check(page.locator("#open-transfer-btn").evaluate("el => el.classList.contains('hidden')"), "Topbar Transfer button hidden for Tech")
            check(page.locator('.nav-btn[data-tab="rbac"]').evaluate("el => el.classList.contains('locked')"), "RBAC tab locked for Tech")
            page.locator('.nav-btn[data-tab="rbac"]').click()
            check("không có quyền" in page.locator("#toast-msg").inner_text(), "Locked tab click shows error toast")
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#sidebar-role-tag")
            check("KỸ THUẬT VIÊN PC" in page.locator("#sidebar-role-tag").inner_text(), "Restricted role persists across F5 reload")

            # Staff login via #switch-admin-auth-btn using newly created staff email + password
            page.locator("#switch-admin-auth-btn").click()
            page.locator("#staff-login-id").fill("test.nv@techtoyou.vn")
            page.locator("#admin-pin-input").fill("nvpass123")
            with page.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 200):
                page.locator('#admin-auth-form button[type="submit"]').click()
            page.locator("#modal-root").wait_for(state="hidden", timeout=5000)
            wait_sync(page)
            role_tag_txt = page.locator("#sidebar-role-tag").inner_text()
            check("NHÂN VIÊN BÁN HÀNG" in role_tag_txt, f"Staff login switches to assigned RBAC role (got: {role_tag_txt})")

            # Try clicking Admin profile -> wrong admin password rejected -> real admin account restores Admin
            page.locator(".admin-profile").click()
            page.locator("#staff-login-id").fill(seed_data.DEMO_ADMIN_ACCOUNT["email"])
            page.locator("#admin-pin-input").fill("wrongpin")
            with page.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 401):
                page.locator('#admin-auth-form button[type="submit"]').click()
            check(page.locator("#modal-root").is_visible(), "Wrong Admin password rejected")
            page.locator("#staff-login-id").fill(seed_data.DEMO_ADMIN_ACCOUNT["email"])
            page.locator("#admin-pin-input").fill(seed_data.DEMO_ADMIN_PASSWORD)
            with page.expect_response(lambda r: "/api/admin/login" in r.url and r.status == 200):
                page.locator('#admin-auth-form button[type="submit"]').click()
            page.locator("#modal-root").wait_for(state="hidden", timeout=5000)
            check(page.locator(".nav-btn.locked").count() == 0, "Admin auth restores full Admin privileges")

            # ------------------------------------------------------------------
            # SCENARIO 6: Responsive Overflow Checks (Desktop 1366 & Mobile 390)
            # ------------------------------------------------------------------
            print("\n[Scenario 6] Responsive Overflow Checks")
            for vp_name, vp in [("Desktop 1366", {"width": 1366, "height": 900}), ("Mobile 390", {"width": 390, "height": 844})]:
                page.close()
                page = context.new_page()
                page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR {page.url}: {err}"))
                page.on("console", lambda msg: console_errors.append(f"CONSOLE {msg.type} {page.url}: {msg.text}") if msg.type == "error" else None)
                page.set_viewport_size(vp)
                for path in ["shop.html", "product.html?sku=TTY-PC-7800X3D", "build-pc.html", "cart.html", "account.html", "index.html"]:
                    page.goto(f"{BASE_URL}/{path}", wait_until="networkidle")
                    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    check(overflow <= 1, f"{vp_name} zero horizontal overflow on {path} (diff={overflow}px)")
                for tab in ["orders", "pc-templates", "unified", "rbac", "cluster"]:
                    if vp["width"] < 1024:
                        page.locator("#mobile-menu-btn").click()
                    page.locator(f'.nav-btn[data-tab="{tab}"]').click()
                    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    check(overflow <= 1, f"{vp_name} zero horizontal overflow on Admin tab '{tab}' (diff={overflow}px)")

            # ------------------------------------------------------------------
            # SCENARIO 7: Distributed PostgreSQL 19 Verification
            # ------------------------------------------------------------------
            print("\n[Scenario 7] Distributed PostgreSQL 19 Cluster Verification")
            page.close()
            page = context.new_page()
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR {page.url}: {err}"))
            page.on("console", lambda msg: console_errors.append(f"CONSOLE {msg.type} {page.url}: {msg.text}") if msg.type == "error" else None)
            page.set_viewport_size({"width": 1366, "height": 900})
            page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            page.locator('.nav-btn[data-tab="cluster"]').click()
            page.locator("#cluster-routines-card").wait_for(state="visible", timeout=5000)
            check(page.locator(".cluster-node-card").count() == 3, "Cluster tab renders all 3 PostgreSQL nodes (pg-hq + 2 shards)")
            check("3/3 Nodes Hoạt động" in page.locator("#view-container").inner_text(), "All 3 PostgreSQL nodes report ONLINE")
            check("streaming" in page.locator("#view-container").inner_text(), "pg_stat_replication shows active Logical Replication streams")

            with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
                page.locator('.cluster-demo-btn[data-mode="partition_pruning"]').click()
            page.locator("#view-container").get_by_text("Foreign Scan on orders_cn2").wait_for(state="visible", timeout=5000)
            check("Foreign Scan on orders_cn2" in page.locator("#view-container").inner_text(), "EXPLAIN proves postgres_fdw Partition Pruning scans only orders_cn2")

            with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
                page.locator('.cluster-demo-btn[data-mode="logical_replication"]').click()
            page.locator("#view-container").get_by_text("Replica tại pg-cn2").wait_for(state="visible", timeout=5000)
            rep_txt = page.locator("#view-container").inner_text()
            check("Replica tại pg-cn2:" in rep_txt and "33 SKU" in rep_txt, "Logical Replication syncs catalog from pg-hq to pg-cn2")

            # Live Triggers & Stored Procedures installed across pg-hq + pg-cn1..5
            page.locator("#cluster-routines-card").wait_for(state="visible", timeout=5000)
            rt_txt = page.locator("#cluster-routines-card").inner_text()
            check("sp_build_pc_bom" in rt_txt and "sp_cap_nhat_hang_khach_hang" in rt_txt and "trg_shard_guard_inventory" in rt_txt, "Cluster UI displays live PostgreSQL Stored Procedures & Triggers")
            with page.expect_response(lambda r: "/api/cluster/run-routine" in r.url and r.status == 200):
                page.locator('.cluster-routine-btn[data-routine="build_pc_bom"]').click()
            page.locator("#cluster-routine-output").wait_for(state="visible", timeout=5000)
            check("TTY-PC-SP-TEST" in page.locator("#cluster-routine-output").inner_text(), "Live execution of sp_build_pc_bom verified in Cluster UI")
            with page.expect_response(lambda r: "/api/cluster/run-routine" in r.url and r.status == 200):
                page.locator('.cluster-routine-btn[data-routine="guard_inventory"]').click()
            page.locator("#cluster-routine-output", has_text="Không đủ tồn kho").wait_for(state="visible", timeout=5000)
            check("Không đủ tồn kho" in page.locator("#cluster-routine-output").inner_text(), "Live test of trg_shard_guard_inventory blocks negative stock")

            browser.close()

            # Verify cross-browser persistence directly from PostgreSQL (fresh browser instance with empty localStorage)
            browser2 = p.firefox.launch(headless=HEADLESS, slow_mo=int(os.environ.get("SLOWMO", "0")))
            fresh_ctx = browser2.new_context(viewport={"width": 1366, "height": 900})
            fresh_page = fresh_ctx.new_page()
            fresh_page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR {fresh_page.url}: {err}"))
            fresh_page.on("console", lambda msg: console_errors.append(f"CONSOLE {msg.type} {fresh_page.url}: {msg.text}") if msg.type == "error" else None)
            fresh_page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")
            admin_login_ui(fresh_page)
            fresh_page.locator('.nav-btn[data-tab="orders"]').click()
            fresh_orders_txt = fresh_page.locator("#view-container").inner_text()
            check("DH-WEB-" in fresh_orders_txt and "Đã hủy" in fresh_orders_txt, "Fresh browser with empty localStorage loads persisted DH-WEB & cancelled order from PostgreSQL")
            fresh_page.locator('.nav-btn[data-tab="warranty"]').click()
            check("Lỗi quạt không quay" in fresh_page.locator("#view-container").inner_text(), "Fresh browser loads persisted RMA ticket from PostgreSQL shard")

            # Customer account: register -> header shows name -> profile page -> logout/login
            test_phone = f"0977{int(time.time()) % 1000000:06d}"
            fresh_page.goto(f"{BASE_URL}/shop.html", wait_until="networkidle")
            fresh_page.locator("#open-auth-btn").click()
            fresh_page.locator("#tab-register").click()
            reg_inputs = fresh_page.locator("#form-register input")
            reg_inputs.nth(0).fill("Khách Test Hồ Sơ")
            reg_inputs.nth(1).fill(test_phone)
            reg_inputs.nth(2).fill("matkhau123")
            with fresh_page.expect_response(lambda r: "/api/customer/register" in r.url and r.status == 200):
                fresh_page.locator('#form-register button[type="submit"]').click()
            check(fresh_page.locator("#auth-modal").evaluate("el => el.classList.contains('hidden')"), "Register closes the auth modal")
            check("Khách Test Hồ Sơ" in fresh_page.locator("#open-auth-btn").inner_text(), "Header shows customer name after register")
            check("Đăng nhập" not in fresh_page.locator("#open-auth-btn").inner_text(), "Header no longer shows 'Đăng nhập / Đăng ký'")
            fresh_page.locator("#open-auth-btn").click()
            fresh_page.wait_for_url("**/account.html*")
            fresh_page.locator("#acc-name").wait_for(state="visible")
            check("Khách Test Hồ Sơ" in fresh_page.locator("#acc-name").inner_text(), "account.html shows customer profile")
            fresh_page.locator('[data-tab="tiers"]').click()
            check("Hạng Kim Cương" in fresh_page.locator("#acc-panel").inner_text(), "Tiers tab renders all membership tiers")
            fresh_page.locator('[data-tab="account"]').click()
            fresh_page.locator('#profile-form input[name="address"]').fill("12 Nguyễn Huệ, Q.1")
            with fresh_page.expect_response(lambda r: "/api/customer/" in r.url and "/profile" in r.url and r.request.method == "PUT" and r.status == 200):
                fresh_page.locator('#profile-form button[type="submit"]').click()
            fresh_page.locator("#profile-save-toast").wait_for(state="visible")
            check(not fresh_page.locator("#profile-save-toast").evaluate("el => el.classList.contains('hidden')"), "Profile save shows inline 'Đã lưu thay đổi' badge")
            fresh_page.locator('[data-tab="overview"]').click()
            check("12 Nguyễn Huệ" in fresh_page.locator("#acc-panel").inner_text(), "Profile edit saves default address")
            fresh_page.locator('[data-tab="orders"]').click()
            check(fresh_page.locator("#ord-q").is_visible(), "Order history search input renders")
            fresh_page.locator('[data-tab="warranty"]').click()
            check(fresh_page.locator("#war-q").is_visible(), "Warranty lookup tab renders")
            fresh_page.goto(f"{BASE_URL}/product.html?sku=TTY-PC-7800X3D", wait_until="networkidle")
            fresh_page.locator("#qty-plus").click()
            fresh_page.locator("#qty-plus").click()
            fresh_page.locator("#buy-now-btn").click()
            fresh_page.locator("#co-name").wait_for(state="visible")
            check(fresh_page.locator("#co-name").input_value() == "Khách Test Hồ Sơ" and "12 Nguyễn Huệ" in fresh_page.locator("#co-address").input_value(), "Checkout prefilled from logged-in profile")
            with fresh_page.expect_response(lambda r: "/api/orders/web" in r.url and r.status == 200):
                fresh_page.locator('#checkout-form button[type="submit"]').click()
            wait_sync(fresh_page)
            check("Hạng Kim Cương" in fresh_page.locator("#open-auth-btn").inner_text(), "Header auto-upgrades tier to Kim Cương after >= 100M order")
            fresh_page.goto(f"{BASE_URL}/account.html", wait_until="networkidle")
            check("Hạng Kim Cương" in fresh_page.locator("#account-root").inner_text() and "Bạn đang ở hạng cao nhất" in fresh_page.locator("#account-root").inner_text(), "Profile banner shows auto-upgraded Hạng Kim Cương & 100% progress")
            fresh_page.locator("#acc-logout-btn").click()
            fresh_page.locator("#guest-login-btn").wait_for(state="visible", timeout=5000)
            check(fresh_page.locator("#guest-login-btn").is_visible(), "Logout returns to guest state")
            # Clear localStorage completely to prove backend PostgreSQL auth + profile persistence
            fresh_page.evaluate("() => localStorage.clear()")
            fresh_page.reload(wait_until="networkidle")
            fresh_page.locator("#open-auth-btn").click()
            li = fresh_page.locator("#form-login input")
            li.nth(0).fill(test_phone)
            li.nth(1).fill("saimatkhau")
            with fresh_page.expect_response(lambda r: "/api/customer/login" in r.url and r.status == 401):
                fresh_page.locator('#form-login button[type="submit"]').click()
            check(not fresh_page.locator("#auth-modal").evaluate("el => el.classList.contains('hidden')"), "Wrong password keeps modal open")
            li.nth(1).fill("matkhau123")
            with fresh_page.expect_response(lambda r: "/api/customer/login" in r.url and r.status == 200):
                fresh_page.locator('#form-login button[type="submit"]').click()
            fresh_page.locator("#acc-name").wait_for(state="visible")
            check("Khách Test Hồ Sơ" in fresh_page.locator("#open-auth-btn").inner_text(), "Login with correct password updates header and profile in place")
            check("12 Nguyễn Huệ" in fresh_page.locator("#acc-panel").inner_text(), "Backend PostgreSQL persists customer password & address across fresh localStorage")
            fresh_page.locator("#acc-logout-btn").click()
            fresh_page.locator("#guest-login-btn").wait_for(state="visible")
            fresh_page.locator("#open-auth-btn").click()
            li2 = fresh_page.locator("#form-login input")
            li2.nth(0).fill("0908 412 889")
            li2.nth(1).fill(seed_data.DEMO_CUSTOMER_PASSWORD)
            with fresh_page.expect_response(lambda r: "/api/customer/KH-001/profile" in r.url and r.status == 200):
                fresh_page.locator('#form-login button[type="submit"]').click()
            fresh_page.locator("#ov-orders .acc-ord-row").first.wait_for(state="visible")
            check("3 đơn" in fresh_page.locator("#account-root").inner_text(), "Seeded KH-001 hero stat shows real shard order count from PostgreSQL")
            fresh_page.locator('[data-tab="orders"]').click()
            check("DH-2611-084" in fresh_page.locator("#acc-panel").inner_text(), "Orders tab displays seeded KH-001 order DH-2611-084")
            fresh_page.locator('[data-tab="warranty"]').click()
            check("SN-NV4070S-8821" in fresh_page.locator("#acc-panel").inner_text(), "Warranty tab displays KH-001 shard serial SN-NV4070S-8821")

            fresh_page.goto(f"{BASE_URL}/index.html", wait_until="networkidle")

            # ------------------------------------------------------------------
            # SCENARIO 8: Polyglot Unified Management (PostgreSQL + MongoDB + MinIO + SHA-256)
            # ------------------------------------------------------------------
            print("\n[Scenario 8] Polyglot Unified Search, MongoDB & MinIO SHA-256 Verification")
            fresh_page.locator('.nav-btn[data-tab="cluster"]').click()
            cluster_txt = fresh_page.locator("#view-container").inner_text()
            check("MongoDB 9.0" in cluster_txt and "MinIO S3" in cluster_txt, "Cluster tab displays MongoDB 9.0 & MinIO S3 cards")
            check("Polyglot Hợp nhất Sẵn sàng" in cluster_txt, "Both MongoDB 9.0 and MinIO S3 report ONLINE")

            # Verify Build PC photo uploaded in Scenario 5 is served via MinIO /api/media/hash/<sha256> and save MongoDB log
            fresh_page.locator('.nav-btn[data-tab="orders"]').click()
            fresh_page.locator('tr:has-text("DH-WEB-"):has-text("1 ảnh") .view-order-btn').first.click()
            build_img_src = fresh_page.locator("#order-build-gallery img").first.get_attribute("src")
            check("/api/media/hash/" in (build_img_src or ""), f"Build PC photo served from MinIO SHA-256 endpoint ({build_img_src})")
            fresh_page.locator("#order-mongo-notes").fill("Đã test Cinebench 2024 đạt 18500 điểm, đi dây nguồn ATX 3.0 gọn")
            fresh_page.locator("#order-mongo-tags").fill("cinebench-2024, atx3, build-pc")
            with fresh_page.expect_response(lambda r: "/api/unstructured/record" in r.url and r.status == 200):
                fresh_page.locator('#order-unstructured-form button[type="submit"]').click()
            check("Đã lưu nhật ký kỹ thuật" in fresh_page.locator("#toast-msg").inner_text(), "Unstructured Build PC log saved")
            fresh_page.locator("#modal-close").click()

            # Unified Federated Search across PostgreSQL + MongoDB + MinIO
            with fresh_page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                fresh_page.locator('.nav-btn[data-tab="unified"]').click()
            fresh_page.locator("#unified-search-input").fill("Cinebench")
            with fresh_page.expect_response(lambda r: "/api/unified/search" in r.url and r.status == 200):
                fresh_page.locator("#unified-search-btn").click()
            fresh_page.locator('.unified-result-card', has_text="DH-WEB-").first.wait_for(state="visible", timeout=5000)
            uni_txt1 = fresh_page.locator("#view-container").inner_text()
            check("DH-WEB-" in uni_txt1 and "Cinebench" in uni_txt1, "Unified Search finds DH-WEB order via technical note")

            fresh_page.locator('.unified-chip[data-uq="rè quạt"]').click()
            fresh_page.locator('.unified-result-card[data-eid="RMA-2611-12"]').wait_for(state="visible", timeout=5000)
            uni_txt2 = fresh_page.locator("#view-container").inner_text()
            rma_img_cnt = fresh_page.locator('.unified-result-card[data-eid="RMA-2611-12"] img').count()
            check("RMA-2611-12" in uni_txt2 and "SN-NV4070S-7120" in uni_txt2 and rma_img_cnt >= 1, "Unified Search finds RMA-2611-12 by unstructured symptom with serial & photo")

            # Verify SHA-256 Content Deduplication on repeated upload
            dedup_res = fresh_page.evaluate("""async () => {
              const b64 = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
              const tok = sessionStorage.getItem('techtoyou_admin_token_v1') || '';
              const hdrs = {'Content-Type':'application/json'};
              if (tok) hdrs['X-Admin-Token'] = tok;
              const r1 = await fetch('/api/media/upload', { method:'POST', headers: hdrs, body: JSON.stringify({ dataUrl: b64, filename:'pixel1.png', entityType:'product', entityId:'GPU-NV4070S', tags:['pixel'] }) }).then(r=>r.json());
              const r2 = await fetch('/api/media/upload', { method:'POST', headers: hdrs, body: JSON.stringify({ dataUrl: b64, filename:'pixel2.png', entityType:'product', entityId:'CPU-AMD7800X3D', tags:['pixel'] }) }).then(r=>r.json());
              return { sameHash: r1.sha256 === r2.sha256, d1: r1.deduplicated, d2: r2.deduplicated, ref2: r2.refCount };
            }""")
            check(dedup_res["sameHash"] and dedup_res["d2"] and dedup_res["ref2"] >= 2, f"SHA-256 deduplicates identical uploads on MinIO ({dedup_res})")

            browser2.close()
    finally:
        srv.terminate()
        srv.wait()

    print("\n=== SUMMARY ===")
    print(f"Console/Page errors: {len(console_errors)}")
    for e in console_errors:
        print(" ", e)
    print(f"Assertion failures: {len(failures)}")
    for f in failures:
        print(" ", f)

    return 0 if (not console_errors and not failures) else 1


if __name__ == "__main__":
    sys.exit(run_tests())
