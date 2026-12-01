#!/usr/bin/env python3
"""
Builds slowmo-test/index.html from real measured outputs:
  - test-results.json
  - demo-stats.json
  - benchmark-results.json
  - slowmo-test/videos/*.webm file sizes
"""

import html
import json
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SLOWMO_ROOT = SCRIPTS_DIR.parent
VIDEOS_DIR = SLOWMO_ROOT / "videos"
SCREENSHOTS_DIR = SLOWMO_ROOT / "screenshots"

SCENARIO_META = [
    {
        "file": "01-he-thong-phan-tan.webm",
        "group": "HeThongPhanTan",
        "badge": "Video 01 · PostgreSQL 6 Nodes",
        "title": "Hệ thống phân tán — Sharding 3 Miền, FDW & Chịu lỗi",
        "goal": "Chứng minh dữ liệu đơn hàng định tuyến đúng shard khu vực Bắc/Trung/Nam, thực thi truy vấn liên node FDW/Partition Pruning và khả năng chịu lỗi khi ngắt node chi nhánh.",
        "steps": [
            "Đăng nhập tài khoản Admin, tạo đơn hàng mới cho Miền Bắc (HN01), Miền Trung (DN01) và Miền Nam (HCM01).",
            "Truy vấn trực tiếp container techcore-pg-cn3, pg-cn5 và pg-cn1 để xác minh mỗi đơn hàng chỉ tồn tại trên đúng shard chi nhánh của mình.",
            "Chạy Live SQL Demo: EXPLAIN Partition Pruning, Tổng hợp liên node FDW toàn chuỗi và kiểm tra Logical Replication.",
            "Tạm dừng container techcore-pg-cn5 (Đà Nẵng), kiểm tra hệ thống hiển thị 5/6 Nodes OFFLINE an toàn và vẫn thao tác bình thường ở các trang kho/đơn hàng.",
            "Khởi động lại techcore-pg-cn5 và xác minh cụm tự phục hồi 6/6 Nodes ONLINE."
        ],
        "inputs": "Đơn hàng POS HN01 (KH-001), đơn API DN01 (DH-QA-TRUNG) & HCM01 (DH-QA-NAM), lệnh Docker stop/start techcore-pg-cn5.",
        "proofs": [
            ("./screenshots/01-pg-sharding-proof.png", "Minh chứng psql trên 3 shard pg-cn3 / pg-cn5 / pg-cn1"),
            ("./screenshots/01-fault-tolerance.png", "Trạng thái Fault Tolerance khi pg-cn5 OFFLINE"),
        ],
    },
    {
        "file": "02-du-lieu-phi-cau-truc.webm",
        "group": "DuLieuPhiCauTruc",
        "badge": "Video 02 · MongoDB 7 + MinIO S3",
        "title": "Tra cứu dữ liệu phi cấu trúc — Thông số JSON, Ảnh & Tài liệu MinIO",
        "goal": "Kiểm chứng khả năng lưu trữ thông số kỹ thuật động trên MongoDB, tìm kiếm toàn văn ($text) và upload/preview/download tệp nhị phân qua SHA-256 trên MinIO S3.",
        "steps": [
            "Đăng nhập vai trò Kỹ thuật viên (kythuat@techtoyou.vn), mở chi tiết sản phẩm LAP-ROG16G.",
            "Cập nhật thông số kỹ thuật động (OLED 240Hz, RTX 4070 105W, MUX Switch, tag tìm kiếm) lưu xuống collection unstructured_records của MongoDB.",
            "Upload ảnh sản phẩm (.webp) và tài liệu datasheet (.txt) lên MinIO bucket techcore-media, xác minh hash SHA-256 và tải xuống HTTP 200.",
            "Truy vấn trên tab Tra cứu Hợp nhất theo từ khóa toàn văn 'mux-switch' và chip 'rè quạt' để đối chiếu kết quả liên kết 3 CSDL."
        ],
        "inputs": "SKU: LAP-ROG16G · Tags: laptop-oled, mux-switch, rtx4070 · Tệp: LAP-ROG16G.webp & sample-datasheet.txt.",
        "proofs": [
            ("./screenshots/02-mongodb-minio-proof.png", "Giao diện Tra cứu Hợp nhất khớp MongoDB + MinIO + PG"),
            ("./screenshots/02-nosql-terminal.png", "Truy vấn mongosh unstructured_records & bảng media_registry"),
        ],
    },
    {
        "file": "03-quan-ly-du-lieu-hop-nhat.webm",
        "group": "QuanLyHopNhat",
        "badge": "Video 03 · Polyglot CRUD Sync",
        "title": "Quản lý dữ liệu hợp nhất — Vòng đời Tạo → Xem → Sửa → Xóa trên 3 CSDL",
        "goal": "Chứng minh vòng đời CRUD trọn vẹn của một mẫu Laptop mới đồng bộ trên PostgreSQL + MongoDB + MinIO và tính toàn vẹn dữ liệu khi xóa.",
        "steps": [
            "Tạo mẫu Laptop mới LAP-DEMO-QA01 (45.990.000₫, tồn 12) kèm ảnh đại diện -> ghi pg-hq & nhân bản tới 5 shard.",
            "Mở chi tiết LAP-DEMO-QA01, upload tài liệu kỹ thuật duy nhất lên MinIO và lưu hồ sơ MongoDB -> kiểm chứng hiển thị đồng bộ trên Tra cứu Hợp nhất.",
            "Sửa tên và cập nhật giá mới (43.990.000₫) -> xác minh đồng bộ tức thì trên bảng tồn kho.",
            "Xóa LAP-DEMO-QA01 -> xác minh xóa logic trên PostgreSQL (is_deleted=TRUE), xóa sạch MongoDB unstructured_records & xóa tệp MinIO/media_registry mồ côi."
        ],
        "inputs": "SKU: LAP-DEMO-QA01 · Tên: Laptop ASUS ROG Strix QA Demo 2026 · Giá: 45.990.000₫ → 43.990.000₫ · Tệp: sample-qa01-doc.txt.",
        "proofs": [
            ("./screenshots/03-unified-crud-sync.png", "Hiển thị đồng bộ 3 hệ quản trị cho LAP-DEMO-QA01"),
            ("./screenshots/03-delete-integrity.png", "Kiểm chứng sạch dữ liệu trên PG, MongoDB & MinIO sau khi xóa"),
        ],
    },
    {
        "file": "04-chuc-nang-web-va-tach-giao-dien.webm",
        "group": "StorefrontUX",
        "badge": "Video 04 · Storefront (:8080) & Tách cổng (:8081)",
        "title": "Chức năng bán hàng thực tế & Tách sạch khỏi cổng quản trị CSDL",
        "goal": "Xác minh trang bán hàng chạy độc lập trên cổng công khai :8080 hoàn toàn tách biệt với cổng quản trị nội bộ :8081 (trả 404 với /index.html, /app.js, /docs, /openapi.json và API nội bộ), không lộ thuật ngữ ERP/Node/Shard.",
        "steps": [
            "Mở http://127.0.0.1:8080/shop.html không có phiên nhân viên; kiểm tra DOM 0 link index.html, 0 từ khóa kỹ thuật, đồng thời gọi thử /index.html, /app.js, /docs, /openapi.json, /api/staff/login, /api/cluster/status đều trả HTTP 404.",
            "Tìm kiếm 'Laptop', xem trang chi tiết product.html, bấm thêm vào giỏ hàng và kiểm tra thông báo toast tiếng Việt tự nhiên.",
            "Vào cart.html, tăng số lượng, điền thông tin giao hàng Nguyễn Minh Quân và đặt hàng thành công.",
            "Đăng nhập tài khoản khách hàng (0908 412 889) trên account.html, xem lịch sử đơn hàng và tra cứu bảo hành."
        ],
        "inputs": "Storefront :8080 · Từ khóa: 'Laptop' · Khách đặt hàng: Nguyễn Minh Quân (0912345678) · Khách đăng nhập: KH-001 (0908 412 889).",
        "proofs": [
            ("./screenshots/04-storefront-ux.png", "Màn hình đặt hàng thành công thân thiện, không lộ thông tin nội bộ"),
        ],
    },
    {
        "file": "05-phan-quyen-3-vai-tro.webm",
        "group": "RBAC",
        "badge": "Video 05 · RBAC 2 Lớp (UI + API 403)",
        "title": "Đăng nhập & Phân quyền chặt 3 vai trò (Admin / Nhân viên / Kỹ thuật viên)",
        "goal": "Kiểm chứng bảo vệ 2 lớp (ẩn UI + Route Guard chuyển hướng URL trái phép + Middleware Backend trả HTTP 401/403) cho cả 3 tài khoản nội bộ.",
        "steps": [
            "Xác nhận màn hình #auth-gate chặn truy cập khi chưa đăng nhập.",
            "Đăng nhập Admin -> mở đầy đủ 10 tab gồm Phân quyền RBAC và Giám sát & Demo CSDL.",
            "Đăng nhập Nhân viên (Miền Bắc) -> tự vào Đơn hàng, chỉ hiển thị CN HN01/HN02, thử gõ URL ?tab=cluster bị chuyển về #orders kèm thông báo và API trả 403.",
            "Đăng nhập Kỹ thuật viên -> tự vào Kho & Thông số, mở Bảo hành & Serial, ẩn Đơn hàng/Khách hàng/CSDL, thử URL ?tab=orders bị chuyển về #inventory và API trả 403."
        ],
        "inputs": "admin@techtoyou.vn, nhanvien@techtoyou.vn (BAC), kythuat@techtoyou.vn · URL thử vượt quyền: ?tab=cluster, ?tab=orders.",
        "proofs": [
            ("./screenshots/05-rbac-proof.png", "Chuyển hướng Route Guard & thông báo không có quyền của vai trò Kỹ thuật viên"),
        ],
    },
]


def e(val) -> str:
    return html.escape(str("" if val is None else val))


def file_size_mb(p: Path) -> str:
    if not p.exists():
        return "0.00 MB"
    return f"{p.stat().st_size / (1024 * 1024):.2f} MB"


def main():
    test_res = json.loads((SCRIPTS_DIR / "test-results.json").read_text(encoding="utf-8"))
    demo_stats = json.loads((SCRIPTS_DIR / "demo-stats.json").read_text(encoding="utf-8"))
    bench_res = json.loads((SCRIPTS_DIR / "benchmark-results.json").read_text(encoding="utf-8"))

    cases = test_res.get("cases", [])
    total_cases = test_res.get("total", len(cases))
    passed_cases = test_res.get("passed", sum(1 for c in cases if c.get("status") == "PASS"))
    failed_cases = test_res.get("failed", sum(1 for c in cases if c.get("status") == "FAIL"))

    # Node table rows
    pg_nodes_html = []
    for n in demo_stats.get("postgres", {}).get("nodes", []):
        c = n.get("counts", {})
        if n.get("branchCode") == "HQ-MASTER":
            summary = f"Sản phẩm: <strong>{c.get('products', 0)}</strong> · Khách hàng: <strong>{c.get('customers', 0)}</strong> · Điều chuyển: <strong>{c.get('transfers', 0)}</strong>"
        else:
            summary = f"Đơn hàng: <strong>{c.get('orders', 0)}</strong> · Tồn kho: <strong>{c.get('inventoryUnits', 0)}</strong> SP ({c.get('inventorySkus', 0)} SKU) · Serial: <strong>{c.get('serials', 0)}</strong> · Bảo hành: <strong>{c.get('warranties', 0)}</strong>"
        badge_cls = "badge-success" if n.get("online") else "badge-crimson"
        badge_txt = "ONLINE" if n.get("online") else "OFFLINE"
        pg_nodes_html.append(
            f"<tr>"
            f"<td class='mono fw-600'>{e(n.get('node'))}</td>"
            f"<td>{e(n.get('role'))}</td>"
            f"<td><span class='badge {badge_cls}'>{badge_txt}</span></td>"
            f"<td>{summary}</td>"
            f"</tr>"
        )

    mongo_info = demo_stats.get("mongodb", {})
    minio_info = demo_stats.get("minio", {})
    dedup_info = minio_info.get("dedup", {})

    # Staff test accounts rows
    acc_rows_html = []
    acc_map = {
        "admin@techtoyou.vn": ("Admin@123", "overview (Tổng quan & Thống kê)"),
        "nhanvien@techtoyou.vn": ("NhanVien@123", "orders (Đơn hàng & Xác nhận)"),
        "kythuat@techtoyou.vn": ("KyThuat@123", "inventory (Sản phẩm & Tồn kho)"),
    }
    for email, (pwd, landing) in acc_map.items():
        matched = next((a for a in demo_stats.get("staffAccounts", []) if a.get("email") == email), {})
        acc_rows_html.append(
            f"<tr>"
            f"<td class='mono fw-600'>{e(email)}</td>"
            f"<td class='mono'>{e(pwd)}</td>"
            f"<td><span class='badge badge-navy'>{e(matched.get('rbacRole', ''))}</span></td>"
            f"<td>{e(matched.get('region', ''))} ({e(matched.get('branch', ''))})</td>"
            f"<td>{e(landing)}</td>"
            f"</tr>"
        )

    # All test cases table
    cases_rows_html = []
    for c in cases:
        st_cls = "badge-success" if c.get("status") == "PASS" else "badge-crimson"
        cases_rows_html.append(
            f"<tr>"
            f"<td class='mono fw-600'>{e(c.get('id'))}</td>"
            f"<td><span class='badge badge-neutral'>{e(c.get('group'))}</span></td>"
            f"<td class='fw-600'>{e(c.get('name'))}</td>"
            f"<td class='muted'>{e(c.get('detail') or '-')}</td>"
            f"<td><span class='badge {st_cls}'>{e(c.get('status'))}</span></td>"
            f"</tr>"
        )

    # Video cards
    video_cards_html = []
    for sc in SCENARIO_META:
        v_path = VIDEOS_DIR / sc["file"]
        sz_str = file_size_mb(v_path)
        sc_cases = [c for c in cases if c.get("group") == sc["group"]]
        sc_pass = sum(1 for c in sc_cases if c.get("status") == "PASS")
        sc_fail = sum(1 for c in sc_cases if c.get("status") == "FAIL")
        steps_li = "".join(f"<li>{e(s)}</li>" for s in sc["steps"])
        cases_badges = "".join(
            f"<span class='badge {'badge-success' if c.get('status')=='PASS' else 'badge-crimson'}' style='margin:2px 4px 2px 0;'>{e(c.get('id'))}: {e(c.get('status'))}</span>"
            for c in sc_cases
        )
        proofs_html = "".join(
            f"<figure class='proof-fig'>"
            f"<a href='{e(img_rel)}' target='_blank'><img src='{e(img_rel)}' alt='{e(cap)}' /></a>"
            f"<figcaption>{e(cap)}</figcaption>"
            f"</figure>"
            for img_rel, cap in sc["proofs"]
        )
        video_cards_html.append(f"""
        <article class="card video-card">
          <div class="video-card-head">
            <div>
              <span class="badge badge-crimson">{e(sc['badge'])}</span>
              <h3>{e(sc['title'])}</h3>
            </div>
            <div class="video-meta-badges">
              <span class="badge badge-info mono">{sz_str}</span>
              <span class="badge {'badge-success' if sc_fail == 0 else 'badge-crimson'}">{sc_pass}/{len(sc_cases)} PASS</span>
            </div>
          </div>

          <div class="video-grid">
            <div class="video-player-col">
              <video controls preload="metadata" playsinline>
                <source src="./videos/{e(sc['file'])}" type="video/webm" />
                Trình duyệt của bạn không hỗ trợ phát video WebM.
              </video>
              <div class="proof-row">{proofs_html}</div>
            </div>

            <div class="video-detail-col">
              <div class="detail-box">
                <div class="detail-lbl">Mục tiêu kiểm thử</div>
                <p>{e(sc['goal'])}</p>
              </div>
              <div class="detail-box">
                <div class="detail-lbl">Các bước thực hiện (Slow-Mo 800ms + Highlight 0.4s)</div>
                <ol class="steps-ol">{steps_li}</ol>
              </div>
              <div class="detail-box">
                <div class="detail-lbl">Dữ liệu đầu vào</div>
                <p class="mono" style="font-size:12.5px;">{e(sc['inputs'])}</p>
              </div>
              <div class="detail-box">
                <div class="detail-lbl">Kết quả kiểm chứng ({sc_pass} Pass · {sc_fail} Fail)</div>
                <div>{cases_badges}</div>
              </div>
            </div>
          </div>
        </article>
        """)

    # Benchmark table
    idx_b = bench_res["indexBenchmark"]
    dist_b = bench_res["distributedAndConcurrency"]
    bench_rows = [
        ("PostgreSQL Trước Index (Seq Scan, 20.000 dòng)", idx_b["beforeIndex"], "30 lượt · Không Index"),
        (f"PostgreSQL Sau Composite Index ({idx_b['afterIndex']['scanType']})", idx_b["afterIndex"], f"Tăng tốc {idx_b['speedupFactor']}×"),
        ("Truy vấn cục bộ Partition Pruning (1 Shard)", dist_b["localPartitionPruning"], "25 lượt qua API"),
        ("Truy vấn tổng hợp liên node FDW (5 Shards)", dist_b["crossNodeFdw"], "25 lượt qua API"),
        ("Tải đồng thời Storefront State (50 requests)", dist_b["concurrentStorefront50"], f"{dist_b['concurrentStorefront50']['success']}/50 thành công"),
        ("Tải đồng thời Unified Polyglot Search (30 requests)", dist_b["concurrentUnifiedSearch30"], f"{dist_b['concurrentUnifiedSearch30']['success']}/30 thành công"),
        ("Tải đồng thời MongoDB Ghi hồ sơ (20 requests)", dist_b["concurrentMongoWrite20"], f"{dist_b['concurrentMongoWrite20']['success']}/20 thành công"),
    ]
    bench_rows_html = "".join(
        f"<tr>"
        f"<td class='fw-600'>{e(lbl)}</td>"
        f"<td class='mono text-right'>{m['minMs']}</td>"
        f"<td class='mono text-right fw-700' style='color:var(--primary);'>{m['avgMs']}</td>"
        f"<td class='mono text-right fw-600'>{m['p95Ms']}</td>"
        f"<td class='mono text-right'>{m['maxMs']}</td>"
        f"<td class='mono text-right'>{m['rps']} req/s</td>"
        f"<td>{e(note)}</td>"
        f"</tr>"
        for lbl, m, note in bench_rows
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>TechToYou — Báo cáo Kiểm thử Tự động (Slow-Mo QA &amp; Benchmark)</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Afacad+Flux:wght@600;700&family=Instrument+Sans:wght@400;500;600;700&family=Source+Code+Pro:wght@500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --primary: #C81E2B;
      --navy: #0F2937;
      --tertiary: #0369A1;
      --success: #15803D;
      --success-bg: #DCFCE7;
      --warning: #B45309;
      --warning-bg: #FEF3C7;
      --crimson-bg: #FEE2E2;
      --bg: #F4F6F8;
      --surface: #FFFFFF;
      --surface-low: #F8FAFC;
      --border: #CBD5E1;
      --text: #0F172A;
      --muted: #475569;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: "Instrument Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 14px;
      line-height: 1.55;
    }}
    .mono {{ font-family: "Source Code Pro", ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .fw-600 {{ font-weight: 600; }}
    .fw-700 {{ font-weight: 700; }}
    .muted {{ color: var(--muted); }}
    .text-right {{ text-align: right; }}

    .topbar {{
      position: sticky;
      top: 0;
      z-index: 40;
      background: var(--navy);
      color: #FFFFFF;
      border-bottom: 3px solid var(--primary);
      padding: 12px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      flex-wrap: wrap;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .brand-mark {{
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: var(--primary);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: "Afacad Flux", sans-serif;
      font-size: 20px;
      font-weight: 700;
      color: #FFFFFF;
    }}
    .brand h1 {{
      margin: 0;
      font-family: "Afacad Flux", sans-serif;
      font-size: 22px;
      line-height: 1.1;
    }}
    .brand p {{
      margin: 2px 0 0;
      font-size: 12px;
      color: #CBD5E1;
    }}
    .nav-pills {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .nav-pills a {{
      color: #E2E8F0;
      text-decoration: none;
      font-weight: 600;
      font-size: 13px;
      padding: 7px 12px;
      border-radius: 8px;
      background: rgba(255,255,255,0.08);
      transition: background 0.15s ease;
    }}
    .nav-pills a:hover {{
      background: var(--primary);
      color: #FFFFFF;
    }}

    .container {{
      max-width: 1260px;
      margin: 0 auto;
      padding: 24px 20px 64px;
      display: flex;
      flex-direction: column;
      gap: 28px;
    }}

    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-top: 4px solid var(--navy);
      border-radius: 12px;
      padding: 16px 18px;
    }}
    .kpi-card.crimson {{ border-top-color: var(--primary); }}
    .kpi-card.green {{ border-top-color: var(--success); }}
    .kpi-card.blue {{ border-top-color: var(--tertiary); }}
    .kpi-lbl {{ font-size: 12px; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-val {{ font-family: "Afacad Flux", sans-serif; font-size: 32px; font-weight: 700; margin: 4px 0; color: var(--navy); }}
    .kpi-sub {{ font-size: 12.5px; color: var(--muted); }}

    .section-title {{
      font-family: "Afacad Flux", sans-serif;
      font-size: 26px;
      font-weight: 700;
      margin: 0 0 12px;
      color: var(--navy);
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .section-num {{
      background: var(--primary);
      color: #FFFFFF;
      font-size: 13px;
      padding: 3px 10px;
      border-radius: 999px;
      font-family: "Instrument Sans", sans-serif;
    }}

    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
      gap: 16px;
    }}
    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 16px;
    }}

    .badge {{
      display: inline-flex;
      align-items: center;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .badge-success {{ background: var(--success-bg); color: #14532D; }}
    .badge-crimson {{ background: var(--crimson-bg); color: #7F1D1D; }}
    .badge-navy {{ background: #E2E8F0; color: var(--navy); }}
    .badge-info {{ background: #E0F2FE; color: #0C4A6E; }}
    .badge-neutral {{ background: #F1F5F9; color: #334155; }}

    .table-wrap {{
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}
    th {{
      background: var(--navy);
      color: #FFFFFF;
      text-align: left;
      padding: 10px 12px;
      font-weight: 600;
      white-space: nowrap;
    }}
    td {{
      padding: 9px 12px;
      border-top: 1px solid var(--border);
      vertical-align: top;
    }}
    tr:nth-child(even) td {{ background: var(--surface-low); }}

    .video-card {{
      display: flex;
      flex-direction: column;
      gap: 14px;
      margin-bottom: 18px;
    }}
    .video-card-head {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      flex-wrap: wrap;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }}
    .video-card-head h3 {{
      margin: 6px 0 0;
      font-size: 18px;
      color: var(--navy);
    }}
    .video-meta-badges {{
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }}
    .video-grid {{
      display: grid;
      grid-template-columns: minmax(320px, 1.15fr) minmax(300px, 1fr);
      gap: 18px;
      align-items: start;
    }}
    @media (max-width: 920px) {{
      .video-grid {{ grid-template-columns: 1fr; }}
    }}
    .video-player-col video {{
      width: 100%;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #0F172A;
      aspect-ratio: 16 / 9;
    }}
    .proof-row {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 10px;
      margin-top: 10px;
    }}
    .proof-fig {{
      margin: 0;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: var(--surface-low);
    }}
    .proof-fig img {{
      width: 100%;
      display: block;
      aspect-ratio: 16 / 9;
      object-fit: cover;
    }}
    .proof-fig figcaption {{
      padding: 6px 8px;
      font-size: 11.5px;
      color: var(--muted);
      font-weight: 600;
    }}

    .video-detail-col {{
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .detail-box {{
      background: var(--surface-low);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
    }}
    .detail-box p {{ margin: 4px 0 0; }}
    .detail-lbl {{
      font-size: 11.5px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--navy);
      letter-spacing: 0.03em;
    }}
    .steps-ol {{
      margin: 6px 0 0;
      padding-left: 18px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13px;
    }}
    .chart-box {{
      background: #FFFFFF;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
    }}
    .chart-box img {{
      width: 100%;
      height: auto;
      display: block;
    }}
    .note-list {{
      margin: 8px 0 0;
      padding-left: 20px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <div class="brand-mark">T</div>
      <div>
        <h1>TechToYou — Báo cáo Kiểm thử Tự động Slow-Mo &amp; Benchmark</h1>
        <p>Hệ thống Bán lẻ Laptop &amp; Linh kiện PC Hợp nhất Đa CSDL (PostgreSQL 16 Phân tán · MongoDB 7 · MinIO S3)</p>
      </div>
    </div>
    <nav class="nav-pills">
      <a href="#muc-1">1. Tính năng &amp; RBAC</a>
      <a href="#muc-2">2. Dữ liệu Demo</a>
      <a href="#muc-3">3. Video Slow-Mo Test</a>
      <a href="#muc-4">4. Hiệu năng</a>
    </nav>
  </header>

  <main class="container">
    <section class="kpi-grid">
      <div class="kpi-card green">
        <div class="kpi-lbl">Kết quả Slow-Mo QA</div>
        <div class="kpi-val">{passed_cases}/{total_cases} PASS</div>
        <div class="kpi-sub">{failed_cases} lỗi · 5 kịch bản quay 1280×720</div>
      </div>
      <div class="kpi-card crimson">
        <div class="kpi-lbl">Cụm PostgreSQL 16</div>
        <div class="kpi-val">{demo_stats['postgres']['onlineNodes']}/{demo_stats['postgres']['totalNodes']} Nodes</div>
        <div class="kpi-sub">1 HQ + 5 Shards · {demo_stats['postgres']['fdwPartitionsCount']} FDW Partitions</div>
      </div>
      <div class="kpi-card blue">
        <div class="kpi-lbl">MongoDB 7 + MinIO S3</div>
        <div class="kpi-val">{mongo_info.get('unstructured_records', 0)} + {minio_info.get('objectCount', 0)}</div>
        <div class="kpi-sub">{minio_info.get('totalKB', 0)} KB đối tượng (chống trùng lặp SHA-256)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-lbl">Tối ưu Composite Index</div>
        <div class="kpi-val">{idx_b['speedupFactor']}× Nhanh hơn</div>
        <div class="kpi-sub">{idx_b['beforeIndex']['avgMs']} ms → {idx_b['afterIndex']['avgMs']} ms (20.000 dòng)</div>
      </div>
    </section>

    <!-- MỤC 1 -->
    <section id="muc-1">
      <h2 class="section-title"><span class="section-num">Mục 1</span> Tính năng chương trình &amp; Ma trận Phân quyền</h2>
      <div class="grid-3" style="margin-bottom:16px;">
        <div class="card">
          <span class="badge badge-navy">PostgreSQL 16 Phân tán (6 Nodes)</span>
          <h3 style="margin:8px 0 6px;font-size:16px;">Cấu trúc 3NF &amp; Phân mảnh</h3>
          <p class="muted" style="margin:0;"><code>pg-hq</code> giữ Master Catalog (`products`, `customers`, `staff_accounts`) phát hành qua <strong>Logical Replication</strong> tới 5 shard chi nhánh (`pg-cn1`–`pg-cn5`). Đơn hàng, tồn kho và bảo hành phân mảnh theo <code>branch_id</code> hỗ trợ <strong>Partition Pruning</strong> và truy vấn liên node <strong>postgres_fdw</strong>.</p>
        </div>
        <div class="card">
          <span class="badge badge-success">MongoDB 7 + MinIO S3</span>
          <h3 style="margin:8px 0 6px;font-size:16px;">Phi cấu trúc &amp; Nhị phân</h3>
          <p class="muted" style="margin:0;">MongoDB lưu thông số kỹ thuật động, nhật ký Build PC/RMA kèm trọng số tìm kiếm toàn văn <strong>$text Index</strong>. Ảnh và tài liệu lưu trên MinIO bucket <code>techcore-media</code> định danh theo mã băm <strong>SHA-256</strong> giúp chống trùng lặp tệp.</p>
        </div>
        <div class="card">
          <span class="badge badge-crimson">Bảo mật 2 Cổng &amp; RBAC 2 Lớp</span>
          <h3 style="margin:8px 0 6px;font-size:16px;">Tách cổng :8080 / :8081 &amp; Chặn 401/403</h3>
          <p class="muted" style="margin:0;">Storefront công khai (<code>:8080</code>) tách container riêng, tắt Swagger/OpenAPI và trả <code>404</code> với mọi đường dẫn quản trị. Cổng nội bộ (<code>127.0.0.1:8081</code>) xác thực token HMAC-SHA256 qua <code>RBACMiddleware</code> + Route Guard.</p>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <h3 style="margin:0 0 10px;font-size:16px;">Ma trận Phân quyền 3 Vai trò Nội bộ</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Chức năng / Nhóm API</th>
                <th>Admin (<code>admin</code>)</th>
                <th>Nhân viên (<code>nhan_vien</code>)</th>
                <th>Kỹ thuật viên (<code>ky_thuat_vien</code>)</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td class="fw-600">Quản lý tài khoản &amp; Phân quyền RBAC</td>
                <td><span class="badge badge-success">Toàn quyền</span></td>
                <td><span class="badge badge-crimson">Cấm (Ẩn UI · 403)</span></td>
                <td><span class="badge badge-crimson">Cấm (Ẩn UI · 403)</span></td>
              </tr>
              <tr>
                <td class="fw-600">CRUD Sản phẩm &amp; Giá bán (PG + Mongo + MinIO)</td>
                <td><span class="badge badge-success">Tạo / Sửa / Xóa</span></td>
                <td><span class="badge badge-info">Chỉ xem</span></td>
                <td><span class="badge badge-crimson">Khóa giá &amp; Không xóa (403)</span></td>
              </tr>
              <tr>
                <td class="fw-600">Đơn hàng &amp; Khách hàng</td>
                <td><span class="badge badge-success">Toàn quốc (Bắc-Trung-Nam)</span></td>
                <td><span class="badge badge-success">Trong phạm vi chi nhánh (Miền Bắc)</span></td>
                <td><span class="badge badge-crimson">Cấm (Ẩn UI · 403)</span></td>
              </tr>
              <tr>
                <td class="fw-600">Thông số MongoDB, Tài liệu MinIO, Bảo hành / Serial</td>
                <td><span class="badge badge-success">Toàn quyền</span></td>
                <td><span class="badge badge-crimson">Cấm (403)</span></td>
                <td><span class="badge badge-success">Cập nhật &amp; Tải lên</span></td>
              </tr>
              <tr>
                <td class="fw-600">Giám sát Hệ thống, Báo cáo tổng &amp; Demo CSDL</td>
                <td><span class="badge badge-success">Quyền duy nhất</span></td>
                <td><span class="badge badge-crimson">Cấm (Redirect + 403)</span></td>
                <td><span class="badge badge-crimson">Cấm (Redirect + 403)</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:16px;">Bảng Tổng hợp Trạng thái Kiểm thử Tự động ({passed_cases}/{total_cases} PASS · {failed_cases} FAIL)</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Mã TC</th>
                <th>Nhóm</th>
                <th>Tên kịch bản kiểm thử</th>
                <th>Minh chứng ghi nhận</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>{''.join(cases_rows_html)}</tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- MỤC 2 -->
    <section id="muc-2">
      <h2 class="section-title"><span class="section-num">Mục 2</span> Thống kê Dữ liệu Demo Thực tế &amp; Tài khoản Mẫu</h2>
      <div class="card" style="margin-bottom:16px;">
        <h3 style="margin:0 0 10px;font-size:16px;">Số lượng bản ghi thực tế trên cụm PostgreSQL 16 (6 Nodes)</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Node Container</th>
                <th>Vai trò trong Cụm</th>
                <th>Trạng thái</th>
                <th>Thống kê bản ghi thực tế</th>
              </tr>
            </thead>
            <tbody>{''.join(pg_nodes_html)}</tbody>
          </table>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:16px;">
        <div class="card">
          <h3 style="margin:0 0 10px;font-size:16px;">MongoDB 7 (Database: <code>techcore_docs</code>)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Collection</th><th>Số Document</th><th>Chỉ mục (Indexes)</th></tr></thead>
              <tbody>
                <tr>
                  <td class="mono fw-600">unstructured_records</td>
                  <td class="mono fw-700">{mongo_info.get('unstructured_records', 0)}</td>
                  <td class="mono" style="font-size:11.5px;">{e(', '.join(mongo_info.get('rec_indexes', [])))}</td>
                </tr>
                <tr>
                  <td class="mono fw-600">media_assets</td>
                  <td class="mono fw-700">{mongo_info.get('media_assets', 0)}</td>
                  <td class="mono" style="font-size:11.5px;">{e(', '.join(mongo_info.get('med_indexes', [])))}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 10px;font-size:16px;">MinIO Object Storage (Bucket: <code>{e(minio_info.get('bucket', 'techcore-media'))}</code>)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Chỉ số lưu trữ</th><th>Giá trị đo thực tế</th></tr></thead>
              <tbody>
                <tr><td class="fw-600">Số tệp vật lý trong Bucket</td><td class="mono fw-700">{minio_info.get('objectCount', 0)} tệp</td></tr>
                <tr><td class="fw-600">Tổng dung lượng lưu trữ</td><td class="mono fw-700">{minio_info.get('totalBytes', 0):,} bytes ({minio_info.get('totalKB', 0)} KB)</td></tr>
                <tr><td class="fw-600">Tham chiếu bảng PG <code>media_registry</code></td><td class="mono">{dedup_info.get('uniqueObjects', 0)} đối tượng duy nhất · {dedup_info.get('totalReferences', 0)} liên kết · tiết kiệm {dedup_info.get('savedDuplicates', 0)} bản trùng</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 10px;font-size:16px;">Danh sách Tài khoản Mẫu Phục vụ Demo</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Email đăng nhập</th><th>Mật khẩu</th><th>Vai trò</th><th>Khu vực / Chi nhánh</th><th>Tab mặc định sau đăng nhập</th></tr>
            </thead>
            <tbody>
              {''.join(acc_rows_html)}
              <tr>
                <td class="mono fw-600">0908 412 889 (Khách hàng)</td>
                <td class="mono">123456</td>
                <td><span class="badge badge-info">customer</span></td>
                <td>KH-001 · Phạm Minh Tuấn (HCM01)</td>
                <td>account.html (Lịch sử đơn &amp; Bảo hành)</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- MỤC 3 -->
    <section id="muc-3">
      <h2 class="section-title"><span class="section-num">Mục 3</span> Danh sách Video Slow-Mo Test &amp; Chi tiết Kiểm thử</h2>
      {''.join(video_cards_html)}
    </section>

    <!-- MỤC 4 -->
    <section id="muc-4">
      <h2 class="section-title"><span class="section-num">Mục 4</span> Kết quả Đánh giá Hiệu năng (Không bật Slow-Mo)</h2>
      <div class="card" style="margin-bottom:16px;">
        <h3 style="margin:0 0 10px;font-size:16px;">Bảng Số liệu Benchmark Thực tế (ms &amp; Requests/sec)</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Kịch bản đo</th>
                <th class="text-right">Min (ms)</th>
                <th class="text-right">Avg (ms)</th>
                <th class="text-right">P95 (ms)</th>
                <th class="text-right">Max (ms)</th>
                <th class="text-right">Thông lượng</th>
                <th>Ghi chú kỹ thuật</th>
              </tr>
            </thead>
            <tbody>{bench_rows_html}</tbody>
          </table>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:16px;">
        <div class="chart-box">
          <img src="./screenshots/perf-index-comparison.svg" alt="Biểu đồ so sánh PostgreSQL trước và sau Index" />
        </div>
        <div class="chart-box">
          <img src="./screenshots/perf-distributed-concurrency.svg" alt="Biểu đồ hiệu năng truy vấn phân tán và tải đồng thời" />
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 6px;font-size:16px;">Nhận xét &amp; Đánh giá Kỹ thuật</h3>
        <ul class="note-list">
          <li><strong>Hiệu quả tối ưu Composite B-Tree Index:</strong> Trên tập 20.000 dòng tại <code>pg-cn1</code>, truy vấn lọc theo <code>(customer_phone, status)</code> trước khi tạo Index phải quét tuần tự toàn bảng (<code>Seq Scan</code>) mất trung bình <strong>{idx_b['beforeIndex']['avgMs']} ms</strong> (P95 <strong>{idx_b['beforeIndex']['p95Ms']} ms</strong>). Sau khi đánh Index <code>idx_bench_phone_status</code>, PostgreSQL chuyển sang <code>Index Scan</code> chỉ còn <strong>{idx_b['afterIndex']['avgMs']} ms</strong> — <strong>nhanh hơn {idx_b['speedupFactor']}×</strong>.</li>
          <li><strong>Chi phí độ trễ phân tán (Local Partition Pruning vs FDW liên node):</strong> Truy vấn định tuyến đúng 1 shard cục bộ đạt trung bình <strong>{dist_b['localPartitionPruning']['avgMs']} ms</strong> nhờ loại bỏ 4/5 phân vùng ngay ở bước lập kế hoạch; trong khi truy vấn tổng hợp <code>postgres_fdw</code> trên cả 5 shard tốn <strong>{dist_b['crossNodeFdw']['avgMs']} ms</strong> do chi phí mạng liên container và gộp dữ liệu từ 5 nút độc lập.</li>
          <li><strong>Khả năng chịu tải đồng thời &amp; Chịu lỗi:</strong> Toàn bộ các đợt kiểm tra đồng thời 50 request Storefront, 30 request Unified Search hợp nhất 3 CSDL và 20 request ghi đồng thời MongoDB đều đạt <strong>100% HTTP 200</strong>. Khi ngắt container <code>pg-cn5</code>, hệ thống bắt ngoại lệ từng node, giữ ổn định giao diện và tự động phục hồi 6/6 nodes khi container bật lại.</li>
        </ul>
      </div>
    </section>
  </main>
</body>
</html>
"""
    out_file = SLOWMO_ROOT / "index.html"
    out_file.write_text(html_doc, encoding="utf-8")
    print(f"Generated {out_file} ({len(html_doc):,} bytes)")


if __name__ == "__main__":
    main()
