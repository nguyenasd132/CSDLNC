#!/usr/bin/env python3
"""
Integration & Safety Tests for Schema Normalisation Item 1 (`purchase_order_items`)
and High-Risk Transactional Invariants (migration verification, least-privilege grants,
API shape compatibility, duplicate POS order sync, stock deduction, and transfers).

Uses Python stdlib `unittest` + existing project dependencies (`psycopg2`, `fastapi`).
Run with:
    python -m unittest tests/test_purchase_order_items.py -v
"""

import json
import os
import sys
import unittest
import uuid

import psycopg2
from fastapi import HTTPException
from psycopg2 import errors as pg_errors

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import bootstrap, main, seed_data, service  # noqa: E402
from backend.config import (  # noqa: E402
    CODE_TO_BRANCH_ID,
    get_branch_admin_dsn,
    get_branch_dsn,
    get_hq_dsn,
)
from backend.db import (  # noqa: E402
    connect_branch,
    connect_branch_admin,
    connect_hq,
    connect_hq_admin,
    execute,
    fetch_all,
    fetch_one,
)


def _column_exists(conn, table_name: str, column_name: str) -> bool:
    row = fetch_one(
        conn,
        """
        SELECT 1 AS ok
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
          AND column_name = %s
        """,
        (table_name, column_name),
    )
    return row is not None


class TestPurchaseOrderItemsNormalisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=False)

    # ------------------------------------------------------------------
    # 1. Migration: copy JSONB -> purchase_order_items, verify, drop, idempotency
    # ------------------------------------------------------------------
    def test_migration_copies_legacy_jsonb_verifies_and_is_idempotent(self):
        conn = psycopg2.connect(**get_branch_admin_dsn(1))
        conn.autocommit = False
        try:
            self.assertFalse(
                _column_exists(conn, "purchase_orders", "items"),
                "Expected purchase_orders.items to already be dropped after bootstrap",
            )

            # Simulate an unmigrated shard inside an isolated rolled-back transaction
            execute(
                conn,
                "ALTER TABLE purchase_orders ADD COLUMN items JSONB NOT NULL DEFAULT '[]'::jsonb",
            )
            execute(
                conn,
                """
                UPDATE purchase_orders po
                SET items = COALESCE((
                    SELECT jsonb_agg(
                        jsonb_build_object('sku', poi.sku, 'qty', poi.qty, 'cost', poi.unit_cost)
                        ORDER BY poi.sku
                    )
                    FROM purchase_order_items poi
                    WHERE poi.branch_id = po.branch_id AND poi.po_id = po.po_id
                ), '[]'::jsonb)
                WHERE po.branch_id = 1
                """,
            )
            legacy_po_id = f"PN-MIG-OK-{uuid.uuid4().hex[:6].upper()}"
            legacy_items = [
                {"sku": "GPU-NV4070S", "qty": 3, "cost": 15500000},
                {"sku": "PSU-RM850E", "qty": 2, "cost": 2950000},
            ]
            execute(
                conn,
                """
                INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
                VALUES (1, %s, 'NCC-FPT', 'NV-01', '01/12/2026 09:00', 'Legacy JSONB PO', %s::jsonb)
                """,
                (legacy_po_id, json.dumps(legacy_items)),
            )

            res1 = bootstrap.migrate_purchase_order_items_shard(conn, 1)
            self.assertFalse(res1["alreadyMigrated"])
            self.assertTrue(res1["verified"])
            self.assertEqual(res1["mismatched"], 0)
            self.assertEqual(res1["unparseable"], 0)
            self.assertEqual(res1["copiedRows"], 2)
            self.assertTrue(res1["dropped"])
            self.assertFalse(_column_exists(conn, "purchase_orders", "items"))

            migrated_rows = fetch_all(
                conn,
                """
                SELECT sku, qty, unit_cost
                FROM purchase_order_items
                WHERE branch_id = 1 AND po_id = %s
                ORDER BY sku ASC
                """,
                (legacy_po_id,),
            )
            self.assertEqual(
                [(r["sku"], int(r["qty"]), int(float(r["unit_cost"]))) for r in migrated_rows],
                [
                    ("GPU-NV4070S", 3, 15500000),
                    ("PSU-RM850E", 2, 2950000),
                ],
            )

            # Re-running migration must be an idempotent no-op
            res2 = bootstrap.migrate_purchase_order_items_shard(conn, 1)
            self.assertTrue(res2["alreadyMigrated"])
            self.assertEqual(res2["copiedRows"], 0)
            self.assertFalse(res2["dropped"])

            after_rerun = fetch_all(
                conn,
                "SELECT sku, qty, unit_cost FROM purchase_order_items WHERE branch_id = 1 AND po_id = %s ORDER BY sku ASC",
                (legacy_po_id,),
            )
            self.assertEqual(len(after_rerun), 2)
        finally:
            conn.rollback()
            conn.close()

    def test_migration_refuses_to_drop_column_on_verification_mismatch(self):
        # Subcase A: existing row in purchase_order_items disagrees with legacy JSONB -> must NOT drop `items`
        conn = psycopg2.connect(**get_branch_admin_dsn(1))
        conn.autocommit = False
        try:
            execute(
                conn,
                "ALTER TABLE purchase_orders ADD COLUMN items JSONB NOT NULL DEFAULT '[]'::jsonb",
            )
            execute(
                conn,
                """
                UPDATE purchase_orders po
                SET items = COALESCE((
                    SELECT jsonb_agg(
                        jsonb_build_object('sku', poi.sku, 'qty', poi.qty, 'cost', poi.unit_cost)
                        ORDER BY poi.sku
                    )
                    FROM purchase_order_items poi
                    WHERE poi.branch_id = po.branch_id AND poi.po_id = po.po_id
                ), '[]'::jsonb)
                WHERE po.branch_id = 1
                """,
            )
            po_id = f"PN-MIG-MIS-{uuid.uuid4().hex[:6].upper()}"
            execute(
                conn,
                """
                INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
                VALUES (1, %s, 'NCC-FPT', 'NV-01', '01/12/2026 09:00', 'Mismatch test', %s::jsonb)
                """,
                (po_id, json.dumps([{"sku": "GPU-NV4070S", "qty": 5, "cost": 16000000}])),
            )
            execute(
                conn,
                """
                INSERT INTO purchase_order_items (branch_id, po_id, sku, qty, unit_cost)
                VALUES (1, %s, 'GPU-NV4070S', 99, 16000000)
                """,
                (po_id,),
            )

            res = bootstrap.migrate_purchase_order_items_shard(conn, 1)
            self.assertFalse(res["verified"])
            self.assertGreaterEqual(res["mismatched"], 1)
            self.assertFalse(res["dropped"])
            self.assertTrue(
                _column_exists(conn, "purchase_orders", "items"),
                "Old items column must be preserved when copy verification fails",
            )
        finally:
            conn.rollback()
            conn.close()

        # Subcase B: unparseable/malformed legacy JSONB item -> must NOT drop `items`
        conn2 = psycopg2.connect(**get_branch_admin_dsn(1))
        conn2.autocommit = False
        try:
            execute(
                conn2,
                "ALTER TABLE purchase_orders ADD COLUMN items JSONB NOT NULL DEFAULT '[]'::jsonb",
            )
            po_bad = f"PN-MIG-BAD-{uuid.uuid4().hex[:6].upper()}"
            execute(
                conn2,
                """
                INSERT INTO purchase_orders (branch_id, po_id, supplier_id, staff_id, po_date_label, note, items)
                VALUES (1, %s, 'NCC-FPT', 'NV-01', '01/12/2026 09:00', 'Malformed JSONB', %s::jsonb)
                """,
                (po_bad, json.dumps([{"sku": "", "qty": 2, "cost": 1000}])),
            )

            res_bad = bootstrap.migrate_purchase_order_items_shard(conn2, 1)
            self.assertFalse(res_bad["verified"])
            self.assertGreaterEqual(res_bad["unparseable"], 1)
            self.assertFalse(res_bad["dropped"])
            self.assertTrue(
                _column_exists(conn2, "purchase_orders", "items"),
                "Old items column must be preserved when unparseable JSONB items exist",
            )
        finally:
            conn2.rollback()
            conn2.close()

    # ------------------------------------------------------------------
    # 2. HQ FDW parent tables, partition pruning, and seeded PO items
    # ------------------------------------------------------------------
    def test_hq_fdw_parent_and_partition_pruning_for_purchase_order_items(self):
        with connect_hq() as hq:
            self.assertFalse(_column_exists(hq, "purchase_orders", "items"))

            plan_rows = fetch_all(
                hq,
                "EXPLAIN (COSTS OFF) SELECT po_id, sku, qty, unit_cost FROM purchase_order_items WHERE branch_id = 2",
            )
            plan_txt = "\n".join(next(iter(r.values())) for r in plan_rows)
            self.assertIn("Foreign Scan on purchase_order_items_cn2", plan_txt)
            self.assertNotIn("purchase_order_items_cn1", plan_txt)

            rows = fetch_all(
                hq,
                "SELECT branch_id, po_id, sku, qty, unit_cost FROM purchase_order_items",
            )
            got = {
                (int(r["branch_id"]), r["po_id"], r["sku"]): (int(r["qty"]), int(float(r["unit_cost"])))
                for r in rows
            }
            for po in seed_data.PURCHASE_ORDERS:
                bid = CODE_TO_BRANCH_ID[po["branch"]]
                for it in po["items"]:
                    key = (bid, po["id"], it["sku"])
                    self.assertIn(key, got, f"Missing seeded purchase_order_items row {key} via HQ FDW")
                    self.assertEqual(got[key], (int(it["qty"]), int(it["cost"])))

    # ------------------------------------------------------------------
    # 3. Permissions: least-privilege DB grants + Admin RBAC on import
    # ------------------------------------------------------------------
    def test_least_privilege_grants_and_import_permissions(self):
        # Shard app role: SELECT & INSERT allowed, UPDATE & DELETE denied
        cn = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM purchase_order_items")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM purchase_order_items WHERE po_id = '__nonexistent__'")
                cn.rollback()

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE purchase_order_items SET qty = 1 WHERE po_id = '__nonexistent__'"
                    )
                cn.rollback()
        finally:
            cn.close()

        # HQ app role: SELECT allowed on FDW parent, INSERT denied
        hq = psycopg2.connect(**get_hq_dsn())
        try:
            with hq.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM purchase_order_items")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO purchase_order_items (branch_id, po_id, sku, qty, unit_cost) "
                        "VALUES (1, '__deny__', 'GPU-NV4070S', 1, 0)"
                    )
                hq.rollback()
        finally:
            hq.close()

        # API RBAC guard on /api/inventory/import: sales and tech must be rejected with 403
        for role in ("sales", "tech"):
            with self.assertRaises(HTTPException) as ctx:
                main._require_admin_role(
                    {"staff": {"id": "NV-TEST", "rbacRole": role, "branch": "HCM01"}}
                )
            self.assertEqual(ctx.exception.status_code, 403)

    # ------------------------------------------------------------------
    # 4. Write & Read path: import_stock_from_supplier -> normalized tables & API shape
    # ------------------------------------------------------------------
    def test_import_stock_writes_normalized_po_items_and_preserves_api_shape(self):
        sku = "RAM-COR32D5"
        with connect_branch(1) as cn:
            orig_qty = int(
                (fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,)) or {}).get("qty", 0)
            )

        po_id = None
        try:
            res = service.import_stock_from_supplier(
                branch="HCM01",
                supplier_id="NCC-FPT",
                sku=sku,
                qty=2,
                cost=3150000,
                staff_id="NV-01",
                note="Test normalized PO import",
            )
            self.assertTrue(res["ok"])
            po = res["purchaseOrder"]
            po_id = po["id"]
            self.assertEqual(po["branch"], "HCM01")
            self.assertEqual(po["supplierId"], "NCC-FPT")
            self.assertEqual(po["items"], [{"sku": sku, "qty": 2, "cost": 3150000}])
            self.assertEqual(len(res["serials"]), 2)

            # Verify direct shard storage + HQ FDW visibility + inventory bump
            with connect_branch(1) as cn:
                item_rows = fetch_all(
                    cn,
                    "SELECT sku, qty, unit_cost FROM purchase_order_items WHERE branch_id = 1 AND po_id = %s",
                    (po_id,),
                )
                self.assertEqual(len(item_rows), 1)
                self.assertEqual(
                    (item_rows[0]["sku"], int(item_rows[0]["qty"]), int(float(item_rows[0]["unit_cost"]))),
                    (sku, 2, 3150000),
                )
                new_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(new_qty, orig_qty + 2)

            with connect_hq() as hq:
                fdw_row = fetch_one(
                    hq,
                    "SELECT sku, qty, unit_cost FROM purchase_order_items WHERE branch_id = 1 AND po_id = %s",
                    (po_id,),
                )
                self.assertIsNotNone(fdw_row)
                self.assertEqual(int(fdw_row["qty"]), 2)
                self.assertEqual(int(float(fdw_row["unit_cost"])), 3150000)

            # Verify get_bridge_state() preserves legacy API response shape
            bridge = service.get_bridge_state()
            found = next((x for x in bridge["purchaseOrders"] if x["id"] == po_id), None)
            self.assertIsNotNone(found)
            self.assertEqual(found["items"], [{"sku": sku, "qty": 2, "cost": 3150000}])
        finally:
            if po_id:
                with connect_branch_admin(1) as cn_adm:
                    execute(cn_adm, "DELETE FROM serials WHERE branch_id = 1 AND purchase_id = %s", (po_id,))
                    execute(cn_adm, "DELETE FROM purchase_orders WHERE branch_id = 1 AND po_id = %s", (po_id,))
                    # Verify ON DELETE CASCADE cleaned purchase_order_items
                    rem = fetch_one(
                        cn_adm,
                        "SELECT 1 AS ok FROM purchase_order_items WHERE branch_id = 1 AND po_id = %s",
                        (po_id,),
                    )
                    self.assertIsNone(rem, "Deleting purchase_orders row must cascade to purchase_order_items")
                    execute(
                        cn_adm,
                        "UPDATE branch_inventory SET qty = %s WHERE branch_id = 1 AND sku = %s",
                        (orig_qty, sku),
                    )
                    execute(
                        cn_adm,
                        "DELETE FROM shard_audit_logs WHERE branch_id = 1 AND detail->>'po_id' = %s",
                        (po_id,),
                    )

    # ------------------------------------------------------------------
    # 5. Riskiest behaviour: duplicate POS order on sync & stock deduction
    # ------------------------------------------------------------------
    def test_duplicate_pos_order_sync_is_idempotent_and_deducts_stock_once(self):
        sku = "COOL-TR-PA120"
        with connect_branch(1) as cn:
            orig_qty = int(
                fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
            )
            orig_serials = {
                r["serial_number"]
                for r in fetch_all(
                    cn,
                    "SELECT serial_number FROM serials WHERE branch_id = 1 AND sku = %s AND status = 'TrongKho'",
                    (sku,),
                )
            }

        req_id = f"test-sync-{uuid.uuid4().hex[:12]}"
        order_id = None
        try:
            first = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 2}],
                customer_name="Khách lẻ",
                customer_phone="",
                staff_id="NV-02",
                client_request_id=req_id,
            )
            self.assertTrue(first["ok"])
            self.assertFalse(first["idempotent"])
            order_id = first["order"]["id"]

            # Replay exact same client_request_id (simulating network retry / offline sync replay)
            second = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 2}],
                customer_name="Khách lẻ",
                customer_phone="",
                staff_id="NV-02",
                client_request_id=req_id,
            )
            self.assertTrue(second["ok"])
            self.assertTrue(second["idempotent"])
            self.assertEqual(second["order"]["id"], order_id)

            # Stock must be deducted ONCE (by 2, NOT by 4) and only 1 order row must exist
            with connect_branch(1) as cn:
                after_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(after_qty, orig_qty - 2)
                cnt = int(
                    fetch_one(
                        cn,
                        "SELECT COUNT(*) AS c FROM orders WHERE branch_id = 1 AND client_request_id = %s",
                        (req_id,),
                    )["c"]
                )
                self.assertEqual(cnt, 1)

            # Stock deduction guard: selling more than available must fail with 409 and leave stock untouched
            with self.assertRaises(service.ServiceError) as err_ctx:
                service.create_pos_order(
                    branch="HCM01",
                    items=[{"sku": sku, "qty": orig_qty + 50}],
                    customer_name="Khách lẻ",
                    customer_phone="",
                    staff_id="NV-02",
                    client_request_id=f"test-over-{uuid.uuid4().hex[:12]}",
                )
            self.assertEqual(err_ctx.exception.status_code, 409)
            with connect_branch(1) as cn:
                unchanged_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(unchanged_qty, orig_qty - 2)
        finally:
            if order_id:
                with connect_branch_admin(1) as cn_adm:
                    assigned = fetch_all(
                        cn_adm,
                        "SELECT serial_number FROM serials WHERE branch_id = 1 AND order_id = %s",
                        (order_id,),
                    )
                    for r in assigned:
                        sn = r["serial_number"]
                        if sn in orig_serials:
                            execute(
                                cn_adm,
                                "UPDATE serials SET status = 'TrongKho', order_id = NULL WHERE branch_id = 1 AND serial_number = %s",
                                (sn,),
                            )
                        else:
                            execute(
                                cn_adm,
                                "DELETE FROM serials WHERE branch_id = 1 AND serial_number = %s",
                                (sn,),
                            )
                    execute(cn_adm, "DELETE FROM branch_hq_outbox WHERE branch_id = 1 AND entity_id = %s", (order_id,))
                    execute(cn_adm, "DELETE FROM orders WHERE branch_id = 1 AND order_id = %s", (order_id,))
                    execute(
                        cn_adm,
                        "UPDATE branch_inventory SET qty = %s WHERE branch_id = 1 AND sku = %s",
                        (orig_qty, sku),
                    )
                    execute(
                        cn_adm,
                        "DELETE FROM shard_audit_logs WHERE branch_id = 1 AND (entity_id = %s OR detail->>'order_id' = %s)",
                        (order_id, order_id),
                    )
                with connect_hq_admin() as hq_adm:
                    execute(hq_adm, "DELETE FROM hq_branch_sync_receipts WHERE entity_id = %s", (order_id,))
                    execute(hq_adm, "DELETE FROM hq_audit_logs WHERE entity_id = %s", (order_id,))

    # ------------------------------------------------------------------
    # 6. Riskiest behaviour: cross-branch transfers & branch permission checks
    # ------------------------------------------------------------------
    def test_transfer_moves_stock_and_enforces_branch_permissions(self):
        sku = "COOL-TR-PA120"
        with connect_branch(1) as cn1:
            hcm_orig = int(
                fetch_one(cn1, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
            )
        with connect_branch(2) as cn2:
            hn_orig = int(
                fetch_one(cn2, "SELECT qty FROM branch_inventory WHERE branch_id = 2 AND sku = %s", (sku,))["qty"]
            )

        tid = None
        try:
            created = service.create_stock_transfer(
                from_branch="HCM01",
                to_branch="HN01",
                sku=sku,
                qty=2,
                init_status="Chờ duyệt",
                actor_branch="HN01",
                note="Test transfer permissions",
            )
            tid = created["transfer"]["id"]
            self.assertEqual(created["transfer"]["status"], "Chờ duyệt")

            # Receiving branch cannot dispatch on behalf of sending branch (403)
            with self.assertRaises(service.ServiceError) as disp_err:
                service.dispatch_stock_transfer(tid, actor_branch="HN01")
            self.assertEqual(disp_err.exception.status_code, 403)

            # Sending branch dispatches -> deducts HCM01, does not credit HN01 yet
            dispatched = service.dispatch_stock_transfer(tid, actor_branch="HCM01")
            self.assertEqual(dispatched["transfer"]["status"], "Đang vận chuyển")
            with connect_branch(1) as cn1:
                self.assertEqual(
                    int(fetch_one(cn1, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]),
                    hcm_orig - 2,
                )
            with connect_branch(2) as cn2:
                self.assertEqual(
                    int(fetch_one(cn2, "SELECT qty FROM branch_inventory WHERE branch_id = 2 AND sku = %s", (sku,))["qty"]),
                    hn_orig,
                )

            # Sending branch cannot mark received (403)
            with self.assertRaises(service.ServiceError) as recv_err:
                service.receive_stock_transfer(tid, actor_branch="HCM01")
            self.assertEqual(recv_err.exception.status_code, 403)

            # Receiving branch confirms receipt -> credits HN01
            received = service.receive_stock_transfer(tid, actor_branch="HN01")
            self.assertEqual(received["transfer"]["status"], "Đã nhập kho")
            with connect_branch(2) as cn2:
                self.assertEqual(
                    int(fetch_one(cn2, "SELECT qty FROM branch_inventory WHERE branch_id = 2 AND sku = %s", (sku,))["qty"]),
                    hn_orig + 2,
                )
        finally:
            if tid:
                with connect_branch_admin(1) as cn1_adm:
                    execute(cn1_adm, "UPDATE branch_inventory SET qty = %s WHERE branch_id = 1 AND sku = %s", (hcm_orig, sku))
                    execute(cn1_adm, "DELETE FROM shard_audit_logs WHERE branch_id = 1 AND detail->>'order_id' = %s", (tid,))
                with connect_branch_admin(2) as cn2_adm:
                    execute(cn2_adm, "UPDATE branch_inventory SET qty = %s WHERE branch_id = 2 AND sku = %s", (hn_orig, sku))
                    execute(cn2_adm, "DELETE FROM shard_audit_logs WHERE branch_id = 2 AND detail->>'transfer_id' = %s", (tid,))
                with connect_hq_admin() as hq_adm:
                    execute(hq_adm, "DELETE FROM transfers WHERE transfer_id = %s", (tid,))
                    execute(hq_adm, "DELETE FROM hq_audit_logs WHERE entity_id = %s", (tid,))


if __name__ == "__main__":
    unittest.main()
