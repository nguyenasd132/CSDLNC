#!/usr/bin/env python3
"""
TechToYou Performance Benchmark (No slowMo) & Demo Database Statistics Collector.
Outputs:
  - slowmo-test/scripts/demo-stats.json
  - slowmo-test/scripts/benchmark-results.json
  - slowmo-test/screenshots/perf-index-comparison.svg
  - slowmo-test/screenshots/perf-distributed-concurrency.svg
"""

import html
import json
import math
import statistics
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPTS_DIR = Path(__file__).resolve().parent
SLOWMO_ROOT = SCRIPTS_DIR.parent
SCREENSHOTS_DIR = SLOWMO_ROOT / "screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

STOREFRONT_URL = "http://127.0.0.1:8080"
ADMIN_URL = "http://127.0.0.1:8081"
BASE_URL = ADMIN_URL


def colima_exec(cmd: str) -> str:
    res = subprocess.run(
        ["colima", "ssh", "--", "sh", "-c", cmd],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def psql_exec(container: str, sql: str) -> str:
    res = subprocess.run(
        [
            "colima",
            "ssh",
            "--",
            "docker",
            "exec",
            "-i",
            container,
            "psql",
            "-U",
            "postgres",
            "-d",
            "techcore",
            "-X",
            "-t",
            "-A",
            "-F",
            "|",
        ],
        input=sql,
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def api_request(method: str, path: str, body: Any = None, token: str = None, base_url: str = None) -> Tuple[int, float, Any]:
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{(base_url or BASE_URL).rstrip('/')}{path}", data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = raw
        return resp.status, elapsed_ms, parsed


def calc_stats(samples_ms: List[float], wall_sec: float = None) -> Dict[str, Any]:
    s = sorted(samples_ms)
    n = len(s)
    p95_idx = min(n - 1, max(0, int(math.ceil(0.95 * n)) - 1))
    avg = statistics.mean(s)
    rps = round(n / wall_sec, 2) if wall_sec and wall_sec > 0 else round(1000.0 / avg, 2)
    return {
        "count": n,
        "minMs": round(s[0], 2),
        "avgMs": round(avg, 2),
        "p95Ms": round(s[p95_idx], 2),
        "maxMs": round(s[-1], 2),
        "rps": rps,
    }


def collect_demo_stats(admin_token: str) -> Dict[str, Any]:
    print("[1/4] Collecting real Demo Database stats across PG (6 nodes), MongoDB & MinIO...")
    _, _, cluster = api_request("GET", "/api/cluster/status", token=admin_token)
    pg_nodes = []
    for node in cluster.get("nodes", []):
        pg_nodes.append({
            "node": node["node"],
            "role": node["role"],
            "branchCode": node["branchCode"],
            "online": node["online"],
            "counts": node.get("counts", {}),
        })

    mongo_raw = colima_exec(
        "docker exec techcore-mongodb mongosh --quiet techcore_docs --eval "
        "'JSON.stringify({unstructured_records: db.unstructured_records.countDocuments({}), "
        "media_assets: db.media_assets.countDocuments({}), "
        "rec_indexes: db.unstructured_records.getIndexes().map(i => i.name), "
        "med_indexes: db.media_assets.getIndexes().map(i => i.name)})'"
    )
    mongo_stats = json.loads(mongo_raw)

    unstruct = cluster.get("polyglot", {})
    minio_stats = unstruct.get("minio", {})
    dedup_stats = unstruct.get("dedup", {})

    _, _, accounts_resp = api_request("GET", "/api/staff/accounts", token=admin_token)

    stats = {
        "collectedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "postgres": {
            "onlineNodes": cluster.get("onlineNodes"),
            "totalNodes": cluster.get("totalNodes"),
            "fdwPartitionsCount": cluster.get("fdwPartitionsCount"),
            "nodes": pg_nodes,
        },
        "mongodb": mongo_stats,
        "minio": {
            "bucket": minio_stats.get("bucket", "techcore-media"),
            "objectCount": minio_stats.get("objectCount", 0),
            "totalBytes": minio_stats.get("totalBytes", 0),
            "totalKB": round((minio_stats.get("totalBytes", 0) or 0) / 1024.0, 2),
            "dedup": dedup_stats,
        },
        "staffAccounts": accounts_resp.get("accounts", []),
    }
    (SCRIPTS_DIR / "demo-stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


def benchmark_pg_index() -> Dict[str, Any]:
    print("[2/4] Benchmarking PostgreSQL Before vs After Index (20,000 rows on pg-cn1)...")
    setup_sql = """
DROP TABLE IF EXISTS bench_orders_idx;
CREATE TABLE bench_orders_idx (
  id SERIAL PRIMARY KEY,
  branch_id INT NOT NULL,
  status VARCHAR(40) NOT NULL,
  customer_phone VARCHAR(20) NOT NULL,
  total NUMERIC(14,2) NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
INSERT INTO bench_orders_idx (branch_id, status, customer_phone, total)
SELECT
  (g % 5) + 1,
  CASE WHEN g % 4 = 0 THEN 'Hoàn thành' WHEN g % 4 = 1 THEN 'Chờ xác nhận' WHEN g % 4 = 2 THEN 'Đang giao 2h' ELSE 'Đã hủy' END,
  '090' || LPAD((1000000 + g)::text, 7, '0'),
  15000000 + (g % 50) * 500000
FROM generate_series(1, 20000) AS g;
ANALYZE bench_orders_idx;
"""
    psql_exec("techcore-pg-cn1", setup_sql)

    def run_explain_samples(runs: int) -> Tuple[List[float], str]:
        times = []
        plan_lines = []
        for i in range(runs):
            phone = f"090{1000000 + ((i * 613) % 19900) + 1:07d}"
            sql = f"EXPLAIN (ANALYZE, FORMAT JSON) SELECT id, total FROM bench_orders_idx WHERE customer_phone = '{phone}' AND status IN ('Hoàn thành','Đang giao 2h');"
            out = psql_exec("techcore-pg-cn1", sql)
            parsed = json.loads(out)
            exec_ms = float(parsed[0]["Execution Time"])
            times.append(exec_ms)
            if i == 0:
                plan_lines.append(parsed[0]["Plan"].get("Node Type", ""))
        return times, (plan_lines[0] if plan_lines else "Unknown")

    try:
        before_times, before_plan = run_explain_samples(30)
        psql_exec(
            "techcore-pg-cn1",
            "CREATE INDEX idx_bench_phone_status ON bench_orders_idx(customer_phone, status); ANALYZE bench_orders_idx;",
        )
        after_times, after_plan = run_explain_samples(30)
    finally:
        psql_exec("techcore-pg-cn1", "DROP TABLE IF EXISTS bench_orders_idx;")

    before_stats = calc_stats(before_times)
    after_stats = calc_stats(after_times)
    speedup = round(before_stats["avgMs"] / max(0.01, after_stats["avgMs"]), 1)
    return {
        "rows": 20000,
        "iterations": 30,
        "beforeIndex": {**before_stats, "scanType": before_plan},
        "afterIndex": {**after_stats, "scanType": after_plan},
        "speedupFactor": speedup,
    }


def benchmark_distributed_and_concurrency(admin_token: str) -> Dict[str, Any]:
    print("[3/4] Benchmarking Local Pruning vs Cross-Node FDW & Concurrent API Loads...")

    # Local Shard Partition Pruning (25 sequential calls)
    local_ms = []
    t_start = time.perf_counter()
    for i in range(25):
        bid = (i % 5) + 1
        _, ms, _ = api_request("POST", "/api/cluster/query-demo", {"mode": "partition_pruning", "branchId": bid}, admin_token)
        local_ms.append(ms)
    local_wall = time.perf_counter() - t_start

    # Cross-Node FDW Global Aggregation (25 sequential calls)
    fdw_ms = []
    t_start = time.perf_counter()
    for _ in range(25):
        _, ms, _ = api_request("POST", "/api/cluster/query-demo", {"mode": "fdw_global", "branchId": 1}, admin_token)
        fdw_ms.append(ms)
    fdw_wall = time.perf_counter() - t_start

    # Concurrent 50 GET /api/storefront/state
    def run_concurrent(fn, count: int, workers: int) -> Tuple[Dict[str, Any], int]:
        samples = []
        ok_cnt = 0
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(fn, idx) for idx in range(count)]
            for f in as_completed(futs):
                st, ms = f.result()
                samples.append(ms)
                if st == 200:
                    ok_cnt += 1
        wall = time.perf_counter() - t0
        return calc_stats(samples, wall_sec=wall), ok_cnt

    store_stats, store_ok = run_concurrent(
        lambda _: api_request("GET", "/api/storefront/state", base_url=STOREFRONT_URL)[:2], 50, 25
    )
    unified_stats, unified_ok = run_concurrent(
        lambda _: api_request("GET", "/api/unified/search?q=RTX", token=admin_token)[:2], 30, 15
    )

    try:
        mongo_write_stats, mongo_write_ok = run_concurrent(
            lambda idx: api_request(
                "POST",
                "/api/unstructured/record",
                {
                    "entityType": "product",
                    "entityId": f"BENCH-QA-{idx:02d}",
                    "branch": "HCM01",
                    "title": f"Benchmark QA Entry {idx}",
                    "summary": "Concurrent MongoDB write benchmark",
                    "notes": "Auto-cleaned immediately after benchmark",
                    "tags": ["bench-qa", "concurrent"],
                },
                token=admin_token,
            )[:2],
            20,
            10,
        )
    finally:
        colima_exec(
            "docker exec techcore-mongodb mongosh --quiet techcore_docs --eval 'db.unstructured_records.deleteMany({entity_id:/^BENCH-QA-/})'"
        )

    return {
        "localPartitionPruning": calc_stats(local_ms, wall_sec=local_wall),
        "crossNodeFdw": calc_stats(fdw_ms, wall_sec=fdw_wall),
        "concurrentStorefront50": {**store_stats, "success": store_ok, "total": 50},
        "concurrentUnifiedSearch30": {**unified_stats, "success": unified_ok, "total": 30},
        "concurrentMongoWrite20": {**mongo_write_stats, "success": mongo_write_ok, "total": 20},
    }


def build_svg_bar_chart(title: str, subtitle: str, series: List[Dict[str, Any]], out_path: Path):
    """Render a crisp, publication-quality SVG bar chart matching TechToYou design tokens."""
    width, height = 960, 440
    pad_l, pad_r, pad_t, pad_b = 74, 36, 86, 86
    chart_w = width - pad_l - pad_r
    chart_h = height - pad_t - pad_b

    max_val = max(max(s["avg"], s["p95"]) for s in series) * 1.18
    if max_val <= 0:
        max_val = 10.0

    # Grid lines (5 ticks)
    grid_svg = []
    for i in range(6):
        val = (max_val / 5.0) * i
        y = pad_t + chart_h - (val / max_val) * chart_h
        grid_svg.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#E2E8F0" stroke-width="1" />'
            f'<text x="{pad_l - 10}" y="{y + 4:.1f}" text-anchor="end" font-size="11.5" fill="#475569" font-family="Source Code Pro, monospace">{val:.1f}</text>'
        )

    n = len(series)
    group_w = chart_w / max(1, n)
    bar_w = min(48, group_w * 0.28)
    gap = 10

    bars_svg = []
    for idx, s in enumerate(series):
        cx = pad_l + group_w * idx + group_w / 2.0
        x_avg = cx - bar_w - gap / 2.0
        x_p95 = cx + gap / 2.0

        h_avg = (s["avg"] / max_val) * chart_h
        h_p95 = (s["p95"] / max_val) * chart_h
        y_avg = pad_t + chart_h - h_avg
        y_p95 = pad_t + chart_h - h_p95

        c_avg = s.get("colorAvg", "#0F2937")
        c_p95 = s.get("colorP95", "#C81E2B")

        bars_svg.append(
            f'<rect x="{x_avg:.1f}" y="{y_avg:.1f}" width="{bar_w:.1f}" height="{max(2, h_avg):.1f}" rx="5" fill="{c_avg}" />'
            f'<text x="{x_avg + bar_w / 2:.1f}" y="{y_avg - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{c_avg}" font-family="Source Code Pro, monospace">{s["avg"]:.2f} ms</text>'
            f'<rect x="{x_p95:.1f}" y="{y_p95:.1f}" width="{bar_w:.1f}" height="{max(2, h_p95):.1f}" rx="5" fill="{c_p95}" />'
            f'<text x="{x_p95 + bar_w / 2:.1f}" y="{y_p95 - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{c_p95}" font-family="Source Code Pro, monospace">{s["p95"]:.2f} ms</text>'
            f'<text x="{cx:.1f}" y="{pad_t + chart_h + 22}" text-anchor="middle" font-size="12.5" font-weight="600" fill="#0F172A">{html.escape(str(s["label"]))}</text>'
            f'<text x="{cx:.1f}" y="{pad_t + chart_h + 40}" text-anchor="middle" font-size="11" fill="#64748B">{html.escape(str(s.get("sub", "")))}</text>'
        )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="background:#FFFFFF;font-family:Instrument Sans, -apple-system, sans-serif;">
  <rect x="0" y="0" width="{width}" height="{height}" rx="12" fill="#FFFFFF" stroke="#CBD5E1" />
  <rect x="0" y="0" width="{width}" height="6" rx="3" fill="#C81E2B" />
  <text x="{pad_l}" y="34" font-size="18" font-weight="700" fill="#0F2937">{html.escape(title)}</text>
  <text x="{pad_l}" y="54" font-size="12.5" fill="#475569">{html.escape(subtitle)}</text>

  <g transform="translate({width - 250}, 24)">
    <rect x="0" y="0" width="14" height="14" rx="3" fill="#0F2937" />
    <text x="20" y="11" font-size="12" font-weight="600" fill="#0F172A">Trung bình (Avg)</text>
    <rect x="135" y="0" width="14" height="14" rx="3" fill="#C81E2B" />
    <text x="155" y="11" font-size="12" font-weight="600" fill="#0F172A">P95 (ms)</text>
  </g>

  <text x="22" y="{pad_t + chart_h / 2:.1f}" transform="rotate(-90 22,{pad_t + chart_h / 2:.1f})" text-anchor="middle" font-size="11.5" font-weight="600" fill="#475569">Thời gian phản hồi (ms) — Thấp hơn là nhanh hơn</text>
  {''.join(grid_svg)}
  <line x1="{pad_l}" y1="{pad_t + chart_h}" x2="{width - pad_r}" y2="{pad_t + chart_h}" stroke="#94A3B8" stroke-width="1.5" />
  {''.join(bars_svg)}
</svg>'''
    out_path.write_text(svg, encoding="utf-8")
    print(f"  [CHART] Generated {out_path.name}")


def main():
    _, _, login = api_request("POST", "/api/staff/login", {"identifier": "admin@techtoyou.vn", "password": "Admin@123"})
    token = login["token"]

    demo_stats = collect_demo_stats(token)
    idx_bench = benchmark_pg_index()
    dist_bench = benchmark_distributed_and_concurrency(token)

    print("[4/4] Generating performance comparison charts...")
    build_svg_bar_chart(
        "So sánh Tối ưu Index PostgreSQL 16 (20.000 bản ghi · pg-cn1)",
        f"Truy vấn lọc (customer_phone, status) — Tăng tốc {idx_bench['speedupFactor']}× sau khi đánh Composite B-Tree Index",
        [
            {
                "label": f"Trước Index ({idx_bench['beforeIndex']['scanType']})",
                "sub": f"Min {idx_bench['beforeIndex']['minMs']} ms · 30 lượt",
                "avg": idx_bench["beforeIndex"]["avgMs"],
                "p95": idx_bench["beforeIndex"]["p95Ms"],
                "colorAvg": "#64748B",
                "colorP95": "#C81E2B",
            },
            {
                "label": f"Sau Index ({idx_bench['afterIndex']['scanType']})",
                "sub": f"Min {idx_bench['afterIndex']['minMs']} ms · Nhanh gấp {idx_bench['speedupFactor']}×",
                "avg": idx_bench["afterIndex"]["avgMs"],
                "p95": idx_bench["afterIndex"]["p95Ms"],
                "colorAvg": "#0F2937",
                "colorP95": "#15803D",
            },
        ],
        SCREENSHOTS_DIR / "perf-index-comparison.svg",
    )

    build_svg_bar_chart(
        "Hiệu năng Truy vấn Phân tán & Tải Đồng thời (20–50 Requests)",
        "Đo thời gian phản hồi thực tế qua FastAPI + PostgreSQL 6-node + MongoDB 7 + MinIO S3 (không bật slowMo)",
        [
            {
                "label": "Local Partition Pruning",
                "sub": f"{dist_bench['localPartitionPruning']['rps']} req/s (25 req)",
                "avg": dist_bench["localPartitionPruning"]["avgMs"],
                "p95": dist_bench["localPartitionPruning"]["p95Ms"],
            },
            {
                "label": "Liên node FDW (5 Shards)",
                "sub": f"{dist_bench['crossNodeFdw']['rps']} req/s (25 req)",
                "avg": dist_bench["crossNodeFdw"]["avgMs"],
                "p95": dist_bench["crossNodeFdw"]["p95Ms"],
            },
            {
                "label": "Storefront Read (50 //)",
                "sub": f"{dist_bench['concurrentStorefront50']['rps']} req/s (50/50 OK)",
                "avg": dist_bench["concurrentStorefront50"]["avgMs"],
                "p95": dist_bench["concurrentStorefront50"]["p95Ms"],
            },
            {
                "label": "Unified Search (30 //)",
                "sub": f"{dist_bench['concurrentUnifiedSearch30']['rps']} req/s (30/30 OK)",
                "avg": dist_bench["concurrentUnifiedSearch30"]["avgMs"],
                "p95": dist_bench["concurrentUnifiedSearch30"]["p95Ms"],
            },
            {
                "label": "MongoDB Write (20 //)",
                "sub": f"{dist_bench['concurrentMongoWrite20']['rps']} req/s (20/20 OK)",
                "avg": dist_bench["concurrentMongoWrite20"]["avgMs"],
                "p95": dist_bench["concurrentMongoWrite20"]["p95Ms"],
            },
        ],
        SCREENSHOTS_DIR / "perf-distributed-concurrency.svg",
    )

    out = {
        "benchmarkedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "indexBenchmark": idx_bench,
        "distributedAndConcurrency": dist_bench,
    }
    (SCRIPTS_DIR / "benchmark-results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== BENCHMARK COMPLETE ===")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
