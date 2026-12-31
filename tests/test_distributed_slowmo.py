#!/usr/bin/env python3
"""
Slow-Mo Distributed Database Verification Test (CSDLNC)

Kiểm tra trực tiếp cả tầng PostgreSQL 19 phân tán (6 nodes: pg-hq + pg-cn1..5)
lẫn giao diện Giám sát Cụm Phân tán DB trên trình duyệt ở chế độ slow-motion.

Cách chạy:
  # Mặc định: mở trình duyệt có giao diện (headed) + slow-mo 800ms
  python3 tests/test_distributed_slowmo.py

  # Tùy chỉnh tốc độ / trình duyệt / chế độ headless
  SLOWMO=1200 STEP_PAUSE=1.5 python3 tests/test_distributed_slowmo.py
  HEADLESS=1 SLOWMO=0 python3 tests/test_distributed_slowmo.py
"""

import os
import subprocess
import sys
import time
import urllib.request
import psycopg2
from psycopg2 import errors as pg_errors
from playwright.sync_api import sync_playwright

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend.config import BRANCH_NODES, get_branch_dsn, get_hq_dsn

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
FALLBACK_PORT = int(os.environ.get("FALLBACK_PORT", "8106"))
HEADLESS = os.environ.get("HEADLESS", "0") == "1"
SLOWMO = int(os.environ.get("SLOWMO", "800"))
STEP_PAUSE = float(os.environ.get("STEP_PAUSE", "1.2"))
BROWSER_NAME = os.environ.get("BROWSER", "firefox").lower()


def pause(seconds: float | None = None):
    """Tạm dừng ngắn giữa các thao tác để dễ quan sát khi demo slow-mo."""
    if HEADLESS and SLOWMO == 0:
        return
    time.sleep(STEP_PAUSE if seconds is None else seconds)


def is_backend_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_backend():
    """Dùng server đang chạy (VD: docker compose ở cổng 8080), hoặc tự bật uvicorn dự phòng."""
    if is_backend_up(BASE_URL):
        print(f"[INFO] Kết nối tới backend đang chạy tại {BASE_URL}")
        return BASE_URL, None

    fallback_url = f"http://127.0.0.1:{FALLBACK_PORT}"
    print(f"[INFO] Không thấy server ở {BASE_URL}, đang khởi chạy uvicorn dự phòng tại {fallback_url}...")
    srv = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(FALLBACK_PORT),
            "--log-level",
            "warning",
        ],
        cwd=REPO_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        if is_backend_up(fallback_url):
            return fallback_url, srv
        time.sleep(0.5)
    srv.terminate()
    raise RuntimeError("FastAPI backend không sẵn sàng đúng thời hạn.")


def verify_postgres_distribution(check):
    """Phần 1: Kiểm tra trực tiếp 3 node PostgreSQL 19 (sharding, CHECK, FDW, Logical Replication)."""
    total_shards = len(BRANCH_NODES)
    print(f"\n=== [Phần 1] Kiểm tra trực tiếp {1 + total_shards} Node PostgreSQL 19 (pg-hq + {total_shards} Shards) ===")

    # 1. Kiểm tra phân mảnh ngang trên từng shard pg-cn1..2
    for node in BRANCH_NODES:
        with psycopg2.connect(**get_branch_dsn(node.branch_id)) as cn, cn.cursor() as cur:
            cur.execute("SELECT DISTINCT branch_id FROM orders")
            order_branches = [r[0] for r in cur.fetchall()]
            check(
                all(b == node.branch_id for b in order_branches),
                f"{node.service} ({node.code_id}) chỉ chứa đơn hàng branch_id={node.branch_id} (found={order_branches})",
            )

            cur.execute("SELECT DISTINCT branch_id FROM branch_inventory")
            inv_branches = [r[0] for r in cur.fetchall()]
            check(
                inv_branches == [node.branch_id],
                f"{node.service} ({node.code_id}) chỉ chứa tồn kho branch_id={node.branch_id} (found={inv_branches})",
            )

            cur.execute("SELECT DISTINCT branch_id FROM purchase_order_items")
            poi_branches = [r[0] for r in cur.fetchall()]
            check(
                all(b == node.branch_id for b in poi_branches) and len(poi_branches) == 1,
                f"{node.service} ({node.code_id}) chỉ chứa purchase_order_items branch_id={node.branch_id} (found={poi_branches})",
            )

            cur.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'purchase_orders' AND column_name = 'items'
                """
            )
            check(
                cur.fetchone() is None,
                f"{node.service} ({node.code_id}) đã chuẩn hóa purchase_orders (không còn cột JSONB items)",
            )

            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'orders'
                  AND column_name IN ('customer_name', 'phone', 'address', 'build_photos')
                """
            )
            legacy_order_cols = [r[0] for r in cur.fetchall()]
            check(
                len(legacy_order_cols) == 0,
                f"{node.service} ({node.code_id}) đã chuẩn hóa orders (không còn cột customer_name/phone/address/build_photos; found={legacy_order_cols})",
            )

            cur.execute("SELECT DISTINCT branch_id FROM order_build_photos")
            obp_branches = [r[0] for r in cur.fetchall()]
            check(
                all(b == node.branch_id for b in obp_branches) and len(obp_branches) == 1,
                f"{node.service} ({node.code_id}) chỉ chứa order_build_photos branch_id={node.branch_id} (found={obp_branches})",
            )

            cur.execute("SELECT DISTINCT branch_id FROM warranty_history")
            wh_branches = [r[0] for r in cur.fetchall()]
            check(
                all(b == node.branch_id for b in wh_branches) and len(wh_branches) == 1,
                f"{node.service} ({node.code_id}) chỉ chứa warranty_history branch_id={node.branch_id} (found={wh_branches})",
            )

            cur.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'warranties' AND column_name = 'service_log'
                """
            )
            check(
                cur.fetchone() is None,
                f"{node.service} ({node.code_id}) đã chuẩn hóa warranties (không còn cột JSONB service_log)",
            )

            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'serials'
                  AND column_name IN ('sold_date', 'warranty_end')
                """
            )
            legacy_serial_cols = [r[0] for r in cur.fetchall()]
            check(
                len(legacy_serial_cols) == 0,
                f"{node.service} ({node.code_id}) đã chuẩn hóa serials (không còn cột sold_date/warranty_end; found={legacy_serial_cols})",
            )

            cur.execute("SELECT subname, subenabled FROM pg_subscription WHERE subname = 'sub_global_catalog'")
            sub_row = cur.fetchone()
            check(
                bool(sub_row and sub_row[1] is True),
                f"{node.service} bật Logical Subscription sub_global_catalog",
            )

    # 2. Kiểm tra ràng buộc CHECK (branch_id = 1) chặn ghi sai shard trên pg-cn1
    blocked_wrong_shard = False
    cn1 = psycopg2.connect(**get_branch_dsn(1))
    try:
        with cn1.cursor() as cur:
            cur.execute(
                "INSERT INTO branch_inventory (branch_id, sku, qty) VALUES (2, 'SHARD-TEST-INVALID', 1)"
            )
        cn1.commit()
    except pg_errors.CheckViolation:
        blocked_wrong_shard = True
        cn1.rollback()
    finally:
        cn1.close()
    check(blocked_wrong_shard, "pg-cn1 chặn ghi dữ liệu sai shard (branch_id=2) bằng CHECK constraint")

    # 3. Kiểm tra pg-hq: Publication, Replication streams, và EXPLAIN Partition Pruning qua postgres_fdw
    with psycopg2.connect(**get_hq_dsn()) as hq, hq.cursor() as cur:
        cur.execute("SELECT pubname FROM pg_publication WHERE pubname = 'pub_global_catalog'")
        check(cur.fetchone() is not None, "pg-hq đã tạo PUBLICATION pub_global_catalog")

        cur.execute("SELECT COUNT(*) FROM pg_stat_replication WHERE state = 'streaming'")
        stream_count = cur.fetchone()[0]
        check(
            stream_count == total_shards,
            f"pg-hq có đủ {total_shards} luồng Logical Replication đang streaming (hiện tại={stream_count})",
        )

        cur.execute(
            "EXPLAIN (COSTS OFF) SELECT order_id, branch_id, total FROM orders WHERE branch_id = 2"
        )
        plan_lines = "\n".join(r[0] for r in cur.fetchall())
        pruned_ok = "Foreign Scan on orders_cn2" in plan_lines and "orders_cn1" not in plan_lines
        check(pruned_ok, "EXPLAIN trên pg-hq chứng minh Partition Pruning chỉ quét Foreign Table orders_cn2 (bỏ qua orders_cn1)")

        cur.execute(
            "EXPLAIN (COSTS OFF) SELECT po_id, sku, qty, unit_cost FROM purchase_order_items WHERE branch_id = 2"
        )
        po_plan_lines = "\n".join(r[0] for r in cur.fetchall())
        po_pruned_ok = (
            "Foreign Scan on purchase_order_items_cn2" in po_plan_lines
            and "purchase_order_items_cn1" not in po_plan_lines
        )
        check(
            po_pruned_ok,
            "EXPLAIN trên pg-hq chứng minh Partition Pruning chỉ quét Foreign Table purchase_order_items_cn2 (bỏ qua purchase_order_items_cn1)",
        )

        cur.execute(
            "EXPLAIN (COSTS OFF) SELECT warranty_id, entry_seq, status FROM warranty_history WHERE branch_id = 2"
        )
        wh_plan_lines = "\n".join(r[0] for r in cur.fetchall())
        wh_pruned_ok = (
            "Foreign Scan on warranty_history_cn2" in wh_plan_lines
            and "warranty_history_cn1" not in wh_plan_lines
        )
        check(
            wh_pruned_ok,
            "EXPLAIN trên pg-hq chứng minh Partition Pruning chỉ quét Foreign Table warranty_history_cn2 (bỏ qua warranty_history_cn1)",
        )

        cur.execute(
            "EXPLAIN (COSTS OFF) SELECT order_id, photo_seq, photo_url FROM order_build_photos WHERE branch_id = 2"
        )
        obp_plan_lines = "\n".join(r[0] for r in cur.fetchall())
        obp_pruned_ok = (
            "Foreign Scan on order_build_photos_cn2" in obp_plan_lines
            and "order_build_photos_cn1" not in obp_plan_lines
        )
        check(
            obp_pruned_ok,
            "EXPLAIN trên pg-hq chứng minh Partition Pruning chỉ quét Foreign Table order_build_photos_cn2 (bỏ qua order_build_photos_cn1)",
        )

        cur.execute(
            "EXPLAIN (COSTS OFF) SELECT serial_number, sku, order_id FROM serials WHERE branch_id = 2"
        )
        sn_plan_lines = "\n".join(r[0] for r in cur.fetchall())
        sn_pruned_ok = (
            "Foreign Scan on serials_cn2" in sn_plan_lines
            and "serials_cn1" not in sn_plan_lines
        )
        check(
            sn_pruned_ok,
            "EXPLAIN trên pg-hq chứng minh Partition Pruning chỉ quét Foreign Table serials_cn2 (bỏ qua serials_cn1)",
        )

        # 4. Kiểm tra đồng bộ số lượng sản phẩm & customer_history từ pg-hq sang pg-cn2 qua Logical Replication
        cur.execute("SELECT COUNT(*) FROM products WHERE NOT is_deleted")
        hq_skus = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM customer_history")
        hq_ch_cnt = cur.fetchone()[0]

    with psycopg2.connect(**get_branch_dsn(2)) as cn2, cn2.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM products WHERE NOT is_deleted")
        cn2_skus = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM customer_history")
        cn2_ch_cnt = cur.fetchone()[0]
    check(
        hq_skus > 0 and hq_skus == cn2_skus,
        f"Logical Replication đồng bộ khớp danh mục sản phẩm pg-hq ({hq_skus} SKU) == pg-cn2 ({cn2_skus} SKU)",
    )
    check(
        hq_ch_cnt > 0 and hq_ch_cnt == cn2_ch_cnt,
        f"Logical Replication đồng bộ khớp customer_history pg-hq ({hq_ch_cnt}) == pg-cn2 ({cn2_ch_cnt})",
    )


def show_step_banner(page, step_no: int, total_steps: int, title: str, detail: str):
    """Hiển thị thanh thuyết minh nổi ở cuối trình duyệt + in rõ bước hiện tại ra terminal."""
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
                    border: '2px solid #38BDF8',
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
                    <span style="background:#0284C7;color:#fff;font-weight:700;font-size:12px;padding:2px 8px;border-radius:999px;">
                        BƯỚC ${stepNo}/${totalSteps}
                    </span>
                    <strong style="font-size:15px;color:#38BDF8;">${title}</strong>
                </div>
                <div style="font-size:13px;color:#E2E8F0;line-height:1.45;">${detail}</div>
            `;
        }""",
        [step_no, total_steps, title, detail],
    )


def verify_ui_slowmo(base_url: str, check):
    """Phần 2: Kiểm tra trực quan trên giao diện Admin ERP ở chế độ slow-mo."""
    print(f"\n=== [Phần 2] Demo Slow-Mo trên trình duyệt (HEADLESS={HEADLESS}, SLOWMO={SLOWMO}ms) ===")
    console_errors = []
    total_steps = 7

    with sync_playwright() as p:
        launcher = getattr(p, BROWSER_NAME, p.firefox)
        browser = launcher.launch(headless=HEADLESS, slow_mo=SLOWMO)
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
        page.on(
            "console",
            lambda msg: console_errors.append(f"CONSOLE {msg.type}: {msg.text}")
            if msg.type == "error"
            else None,
        )

        # Bước 1: Mở trang Quản trị ERP & vào tab Cụm Phân tán DB
        page.goto(f"{base_url}/index.html", wait_until="networkidle")
        show_step_banner(
            page,
            1,
            total_steps,
            "Kiểm tra trạng thái cụm 3 Node PostgreSQL + MongoDB + MinIO",
            "Mở tab Cụm Phân tán DB để xác minh 3/3 node PostgreSQL (pg-hq, pg-cn1, pg-cn2) đang ONLINE, 2 luồng Logical Replication đang streaming, cùng MongoDB 9.0 & MinIO S3.",
        )
        pause()

        with page.expect_response(lambda r: "/api/cluster/status" in r.url and r.status == 200):
            page.locator('.nav-btn[data-tab="cluster"]').click()
        page.locator(".cluster-node-card").first.wait_for(state="visible", timeout=10000)
        page.wait_for_timeout(300)
        pause()

        node_count = page.locator(".cluster-node-card").count()
        view_text = page.locator("#view-container").inner_text()
        check(node_count == 3, f"Tab Cụm Phân tán DB hiển thị đủ 3 node PostgreSQL (đếm được={node_count})")
        check("3/3 Nodes Hoạt động" in view_text, "Trạng thái cụm hiển thị '3/3 Nodes Hoạt động'")
        check("streaming" in view_text, "Hiển thị luồng Logical Replication ở trạng thái 'streaming'")
        check(
            "MongoDB 9.0" in view_text and "MinIO S3" in view_text,
            "Hiển thị đầy đủ tầng Polyglot Persistence (MongoDB 9.0 & MinIO S3)",
        )

        # Bước 2: Demo EXPLAIN Partition Pruning trên chi nhánh HN01 (branch_id=2)
        show_step_banner(
            page,
            2,
            total_steps,
            "Chứng minh Partition Pruning cho chi nhánh HN01 (branch_id = 2)",
            "Chạy EXPLAIN SELECT ... WHERE branch_id = 2 trên pg-hq -> PostgreSQL chỉ quét duy nhất Foreign Table orders_cn2, bỏ qua orders_cn1.",
        )
        branch_sel = page.locator("#cluster-demo-branch")
        branch_sel.scroll_into_view_if_needed()
        branch_sel.select_option("2")
        pause(0.6)
        with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
            page.locator('.cluster-demo-btn[data-mode="partition_pruning"]').click()
        page.locator("#view-container").get_by_text("Foreign Scan on orders_cn2").wait_for(state="visible", timeout=5000)
        check(
            "Foreign Scan on orders_cn2" in page.locator("#view-container").inner_text(),
            "UI Demo: EXPLAIN Partition Pruning cho HN01 chỉ quét Foreign Scan on orders_cn2",
        )
        pause()

        # Bước 3: Đổi sang chi nhánh HCM01 (branch_id=1) và chạy lại Partition Pruning
        show_step_banner(
            page,
            3,
            total_steps,
            "Đổi sang chi nhánh HCM01 (branch_id = 1) để kiểm chứng định tuyến",
            "Chạy lại EXPLAIN với branch_id = 1 -> kế hoạch thực thi tự chuyển sang Foreign Scan on orders_cn1.",
        )
        branch_sel.select_option("1")
        pause(0.6)
        with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
            page.locator('.cluster-demo-btn[data-mode="partition_pruning"]').click()
        page.locator("#view-container").get_by_text("Foreign Scan on orders_cn1").wait_for(state="visible", timeout=5000)
        check(
            "Foreign Scan on orders_cn1" in page.locator("#view-container").inner_text(),
            "UI Demo: Đổi sang HCM01 -> Partition Pruning chuyển sang Foreign Scan on orders_cn1",
        )
        pause()

        # Bước 4: Demo Kiểm tra Logical Replication trên node pg-cn2
        show_step_banner(
            page,
            4,
            total_steps,
            "Kiểm tra Logical Replication (HQ Master -> Shard pg-cn2)",
            "Đối chiếu bảng products trên pg-hq với bản sao tại pg-cn2 qua PUBLICATION pub_global_catalog -> SUBSCRIPTION sub_global_catalog.",
        )
        branch_sel.select_option("2")
        pause(0.6)
        with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
            page.locator('.cluster-demo-btn[data-mode="logical_replication"]').click()
        page.locator("#view-container").get_by_text("Replica tại pg-cn2").wait_for(state="visible", timeout=5000)
        check(
            "Replica tại pg-cn2" in page.locator("#view-container").inner_text(),
            "UI Demo: Logical Replication xác nhận bản sao danh mục trên pg-cn2",
        )
        pause()

        # Bước 5: Demo Tổng hợp FDW Toàn chuỗi (GROUP BY branch_id trên 2 shard)
        show_step_banner(
            page,
            5,
            total_steps,
            "Truy vấn Tổng hợp Toàn chuỗi qua postgres_fdw",
            "Chạy GROUP BY branch_id trên pg-hq để gom doanh thu và số đơn hàng từ cả 2 shard pg-cn1 & pg-cn2 chỉ bằng 1 câu SQL.",
        )
        with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
            page.locator('.cluster-demo-btn[data-mode="fdw_global"]').click()
        page.locator("#view-container").get_by_text("GROUP BY branch_id").wait_for(state="visible", timeout=5000)
        pause()
        fdw_txt = page.locator("#view-container").inner_text()
        check(
            "GROUP BY branch_id" in fdw_txt,
            "UI Demo: Tổng hợp FDW toàn chuỗi gom dữ liệu từ 2 shard về pg-hq",
        )

        # Bước 6: Demo Tự trị Cục bộ (Local Autonomy - truy vấn thẳng shard bỏ qua pg-hq)
        show_step_banner(
            page,
            6,
            total_steps,
            "Kiểm chứng Tự trị Cục bộ (Local Autonomy — Bỏ qua pg-hq)",
            "Kết nối thẳng tới shard pg-cn2 (không đi qua máy chủ trung tâm pg-hq) để đọc bản sao danh mục, tồn kho và đơn hàng cục bộ.",
        )
        with page.expect_response(lambda r: "/api/cluster/query-demo" in r.url and r.status == 200):
            page.locator('.cluster-demo-btn[data-mode="local_autonomy"]').click()
        page.locator("#view-container").get_by_text("Bypass pg-hq").wait_for(state="visible", timeout=5000)
        check(
            "Direct Shard Connection" in page.locator("#view-container").inner_text(),
            "UI Demo: Local Autonomy đọc trực tiếp dữ liệu & bản sao danh mục từ shard không qua pg-hq",
        )
        pause()

        # Bước 7: Kiểm tra Stored Procedure & Trigger phân tán
        show_step_banner(
            page,
            7,
            total_steps,
            "Kiểm tra Trigger phân tán chặn tồn kho âm trên Shard",
            "Thử cập nhật qty = -5 trên shard chi nhánh -> Trigger trg_shard_guard_inventory chặn lại ngay tại chỗ và báo 'Không đủ tồn kho'.",
        )
        routines_card = page.locator("#cluster-routines-card")
        routines_card.scroll_into_view_if_needed()
        routines_card.wait_for(state="visible", timeout=5000)
        pause()

        with page.expect_response(lambda r: "/api/cluster/run-routine" in r.url and r.status == 200):
            page.locator('.cluster-routine-btn[data-routine="guard_inventory"]').click()
        page.locator("#cluster-routine-output", has_text="Không đủ tồn kho").wait_for(state="visible", timeout=5000)
        check(
            "Không đủ tồn kho" in page.locator("#cluster-routine-output").inner_text(),
            "UI Demo: Trigger trg_shard_guard_inventory trên shard chặn tồn kho âm",
        )
        pause()

        check(len(console_errors) == 0, f"Không có lỗi JS/Console trên trình duyệt (errors={console_errors})")
        browser.close()


def verify_hq_failover_autonomy(base_url: str, check):
    """Phần 3 (Tùy chọn TEST_HQ_FAILOVER=1): Dừng techcore-pg-hq để chứng minh Local Autonomy thực tế."""
    import json

    total_shards = len(BRANCH_NODES)
    print("\n=== [Phần 3] Kiểm chứng Local Autonomy thực tế khi tắt pg-hq ===")
    hq_container = os.environ.get("PG_HQ_CONTAINER", "techcore-pg-hq")
    subprocess.run(["docker", "stop", hq_container], check=True)
    try:
        pause(1.0)
        with urllib.request.urlopen(f"{base_url}/api/cluster/status", timeout=10) as r:
            st = json.loads(r.read().decode("utf-8"))
        check(
            st.get("autonomyMode") == "LOCAL_AUTONOMY" and st.get("onlineShards") == total_shards,
            f"Khi tắt {hq_container}, cụm tự chuyển sang LOCAL_AUTONOMY với {st.get('onlineShards')}/{total_shards} shards online",
        )

        with urllib.request.urlopen(f"{base_url}/api/bridge/state", timeout=10) as r:
            br = json.loads(r.read().decode("utf-8"))
        check(
            br.get("autonomyMode") == "LOCAL_AUTONOMY" and len(br.get("customers") or []) > 0,
            f"Storefront/ERP vẫn đọc được danh mục & khách hàng từ bản sao shard ({br.get('catalogSource')})",
        )

        req_login = urllib.request.Request(
            f"{base_url}/api/customer/login",
            data=json.dumps({"identifier": "0908 412 889", "password": seed_data.DEMO_CUSTOMER_PASSWORD}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_login, timeout=10) as r:
            login_res = json.loads(r.read().decode("utf-8"))
        check(login_res.get("ok") is True, "Khách hàng vẫn đăng nhập thành công khi pg-hq ngoại tuyến")
    finally:
        print(f"[INFO] Khởi động lại {hq_container}...")
        subprocess.run(["docker", "start", hq_container], check=True)


def main():
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print(f"  [FAIL] {msg}")
        else:
            print(f"  [PASS] {msg}")

    base_url, srv = ensure_backend()
    try:
        verify_postgres_distribution(check)
        verify_ui_slowmo(base_url, check)
        if os.environ.get("TEST_HQ_FAILOVER", "0") == "1":
            verify_hq_failover_autonomy(base_url, check)
    finally:
        if srv is not None:
            srv.terminate()
            srv.wait(timeout=5)

    print("\n" + "=" * 60)
    if failures:
        print(f"KẾT QUẢ: THẤT BẠI ({len(failures)} lỗi):")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("KẾT QUẢ: TẤT CẢ KIỂM TRA PHÂN TÁN ĐỀU ĐẠT (PASS)!")


if __name__ == "__main__":
    main()
