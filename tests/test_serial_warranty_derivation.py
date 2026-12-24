#!/usr/bin/env python3
"""
Integration & Safety Tests for Schema Normalisation Item 5
(Derive `serials.sold_date` and `serials.warranty_end` from the linked order & product warranty
while keeping cross-branch & offline-branch warranty lookup working) plus high-risk behaviour
checks: duplicate orders on sync, stock deduction, permissions, and inter-branch transfers.

Uses Python stdlib `unittest` + existing project dependencies (`psycopg2`, `fastapi`).
Run with:
    python -m unittest tests/test_serial_warranty_derivation.py -v
"""

from datetime import datetime
import os
import sys
import unittest
import uuid
from unittest.mock import patch

import psycopg2
from fastapi import HTTPException
from psycopg2 import errors as pg_errors

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import bootstrap, main, seed_data, service  # noqa: E402
from backend.config import (  # noqa: E402
    BRANCH_NODES,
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


class TestSerialWarrantyDerivation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=True)
        main._invalidate_bridge_cache()
        main._cluster_ready.set()

    # ------------------------------------------------------------------
    # 1. Pure date derivation semantics (no DB dependency)
    # ------------------------------------------------------------------
    def test_date_derivation_helpers_edge_cases(self):
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates("DH-2611-084", "28/11/2026 09:42", None, 36),
            ("28/11/2026", "28/11/2029"),
        )
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates("DH-2611-088", "30/11/2026 09:05", None, 120),
            ("30/11/2026", "30/11/2036"),
        )
        # Month-end clamping (non-leap and leap year)
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates("DH-1", "31/01/2026 08:00", None, 1),
            ("31/01/2026", "28/02/2026"),
        )
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates("DH-2", "31/01/2028 08:00", None, 1),
            ("31/01/2028", "29/02/2028"),
        )
        # Fallback to created_at when order_date_label is missing/unparseable
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates("DH-3", "", datetime(2026, 5, 15, 10, 30), 24),
            ("15/05/2026", "15/05/2028"),
        )
        # Unsold serial (order_id is None) returns (None, None)
        self.assertEqual(
            bootstrap.derive_serial_warranty_dates(None, "28/11/2026 09:42", None, 36),
            (None, None),
        )

    # ------------------------------------------------------------------
    # 2. Schema, HQ FDW partition pruning, and least-privilege grants
    # ------------------------------------------------------------------
    def test_schema_fdw_pruning_and_grants_without_serial_date_columns(self):
        for bn in BRANCH_NODES:
            with connect_branch(bn.branch_id) as cn:
                self.assertFalse(
                    _column_exists(cn, "serials", "sold_date"),
                    f"Shard {bn.service} `serials` must NOT have `sold_date` column",
                )
                self.assertFalse(
                    _column_exists(cn, "serials", "warranty_end"),
                    f"Shard {bn.service} `serials` must NOT have `warranty_end` column",
                )

        with connect_hq() as hq:
            self.assertFalse(
                _column_exists(hq, "serials", "sold_date"),
                "HQ FDW parent `serials` must NOT have `sold_date` column",
            )
            self.assertFalse(
                _column_exists(hq, "serials", "warranty_end"),
                "HQ FDW parent `serials` must NOT have `warranty_end` column",
            )
            for bn in BRANCH_NODES:
                part = f"serials_cn{bn.branch_id}"
                self.assertFalse(_column_exists(hq, part, "sold_date"))
                self.assertFalse(_column_exists(hq, part, "warranty_end"))

            plan_rows = fetch_all(
                hq,
                "EXPLAIN (COSTS OFF) SELECT serial_number, sku, order_id FROM serials WHERE branch_id = 2",
            )
            plan_txt = "\n".join(next(iter(r.values())) for r in plan_rows)
            self.assertIn("Foreign Scan on serials_cn2", plan_txt)
            self.assertNotIn("serials_cn1", plan_txt)

        # Least-privilege grant check: HQ app role has SELECT-only on FDW parent `serials`
        hq_conn = psycopg2.connect(**get_hq_dsn())
        try:
            with hq_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM serials")
                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM serials WHERE branch_id = 1 AND serial_number = 'NON-EXISTENT'")
                hq_conn.rollback()
        finally:
            hq_conn.close()

        # Shard app role can join serials + orders + replicated products locally
        cn1 = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn1.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.serial_number, o.order_date_label, p.warranty
                    FROM serials s
                    LEFT JOIN orders o ON o.branch_id = s.branch_id AND o.order_id = s.order_id
                    LEFT JOIN products p ON p.sku = s.sku
                    WHERE s.branch_id = 1
                    LIMIT 5
                    """
                )
                self.assertGreaterEqual(len(cur.fetchall()), 1)
        finally:
            cn1.close()

    # ------------------------------------------------------------------
    # 3. Derived soldDate/warrantyEnd across bridge state, customer profile &
    #    online + offline-shard warranty lookup
    # ------------------------------------------------------------------
    def test_seeded_serials_customer_profile_and_warranty_lookup_online_and_offline(self):
        orders_by_id = {o["id"]: o for o in seed_data.ORDERS}
        warranty_by_sku = {p["sku"]: int(p.get("warranty") or 36) for p in seed_data.PRODUCTS}

        bridge = service.get_bridge_state()
        serials_map = {s["serial"]: s for s in bridge["serials"]}

        expected_keys = {
            "serial",
            "sku",
            "branch",
            "status",
            "purchaseId",
            "orderId",
            "soldDate",
            "warrantyEnd",
        }
        for sr in seed_data.SERIALS:
            got = serials_map.get(sr["serial"])
            self.assertIsNotNone(got, f"Seeded serial {sr['serial']} missing from bridge state")
            self.assertEqual(set(got.keys()), expected_keys)
            oid = sr.get("orderId")
            if oid:
                exp_sold, exp_end = bootstrap.derive_serial_warranty_dates(
                    oid,
                    orders_by_id[oid]["date"],
                    None,
                    warranty_by_sku[sr["sku"]],
                )
                self.assertEqual(got["soldDate"], exp_sold, f"Derived soldDate mismatch for {sr['serial']}")
                self.assertEqual(got["warrantyEnd"], exp_end, f"Derived warrantyEnd mismatch for {sr['serial']}")
            else:
                self.assertIsNone(got["soldDate"])
                self.assertIsNone(got["warrantyEnd"])

        # Customer profile warranty tab keeps exact derived dates
        prof = service.get_customer_profile("KH-001")
        self.assertIsNotNone(prof)
        prof_serials = {s["serial"]: s for s in prof["serials"]}
        self.assertIn("SN-NV4070S-8821", prof_serials)
        self.assertEqual(prof_serials["SN-NV4070S-8821"]["soldDate"], "28/11/2026")
        self.assertEqual(prof_serials["SN-NV4070S-8821"]["warrantyEnd"], "28/11/2029")
        self.assertIn("SN-RM850E-4102", prof_serials)
        self.assertEqual(prof_serials["SN-RM850E-4102"]["soldDate"], "28/11/2026")
        self.assertEqual(prof_serials["SN-RM850E-4102"]["warrantyEnd"], "28/11/2033")

        hn_session = {
            "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
            "permissions": {"warranty": True},
        }

        # Online cross-branch warranty lookup by ticket ID & serial
        main._invalidate_bridge_cache()
        lk_online = main.api_warranty_lookup(q="RMA-2611-12", session=hn_session)
        self.assertTrue(lk_online["ok"])
        dev_online = next((d for d in lk_online["devices"] if d["serial"] == "SN-NV4070S-7120"), None)
        self.assertIsNotNone(dev_online)
        self.assertEqual(dev_online["orderId"], "DH-2603-001")
        self.assertEqual(dev_online["soldDate"], "14/03/2026")
        self.assertEqual(dev_online["warrantyEnd"], "14/03/2029")

        # Offline originating branch (pg-cn1 unreachable): lookup MUST still work via hq_warranties
        real_connect_branch = service.connect_branch

        def _cn1_offline(branch_id: int, *args, **kwargs):
            if int(branch_id) == 1:
                raise psycopg2.OperationalError("simulated pg-cn1 offline")
            return real_connect_branch(branch_id, *args, **kwargs)

        main._invalidate_bridge_cache()
        with patch("backend.service.connect_branch", side_effect=_cn1_offline):
            lk_offline = main.api_warranty_lookup(q="SN-NV4070S-7120", session=hn_session)
        main._invalidate_bridge_cache()

        self.assertTrue(lk_offline["ok"])
        self.assertIn("HCM01", lk_offline["offlineBranches"])
        self.assertTrue(any(t["id"] == "RMA-2611-12" for t in lk_offline["tickets"]))
        dev_offline = next((d for d in lk_offline["devices"] if d["serial"] == "SN-NV4070S-7120"), None)
        self.assertIsNotNone(dev_offline, "Offline-branch warranty lookup must still return device warranty dates")
        self.assertEqual(dev_offline["orderId"], "DH-2603-001")
        self.assertEqual(dev_offline["soldDate"], "14/03/2026")
        self.assertEqual(dev_offline["warrantyEnd"], "14/03/2029")

    # ------------------------------------------------------------------
    # 4. POS sale -> derived warranty -> RMA ticket -> offline lookup -> cancel
    # ------------------------------------------------------------------
    def test_pos_sale_warranty_lookup_and_cancel_order_roundtrip(self):
        sku = "COOL-TR-PA120"  # 24 months warranty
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

        order_id = None
        warranty_id = None
        assigned_sn = None
        try:
            sale = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 1}],
                customer_id="KH-001",
                staff_id="NV-02",
                status="Chờ xác nhận",
                client_request_id=f"test-warr-rt-{uuid.uuid4().hex[:12]}",
            )
            self.assertTrue(sale["ok"])
            order_id = sale["order"]["id"]
            assigned_sn = sale["serials"][0]

            expected_sold, expected_end = bootstrap.derive_serial_warranty_dates(
                order_id,
                sale["order"]["date"],
                None,
                24,
            )
            self.assertIsNotNone(expected_sold)
            self.assertIsNotNone(expected_end)

            # Bridge state derives soldDate & warrantyEnd from the new order
            bridge = service.get_bridge_state()
            sr_obj = next((s for s in bridge["serials"] if s["serial"] == assigned_sn), None)
            self.assertIsNotNone(sr_obj)
            self.assertEqual(sr_obj["orderId"], order_id)
            self.assertEqual(sr_obj["soldDate"], expected_sold)
            self.assertEqual(sr_obj["warrantyEnd"], expected_end)

            # Create warranty ticket -> HQ replica gets derived sold_date & warranty_end
            rma = service.create_warranty_ticket(
                branch="HCM01",
                serial=assigned_sn,
                issue="Kiểm tra quạt tản nhiệt",
                customer_id="KH-001",
                actor="NV-04",
            )
            self.assertTrue(rma["ok"])
            self.assertTrue(rma["hqCopied"])
            warranty_id = rma["warranty"]["id"]

            with connect_hq() as hq:
                hrow = fetch_one(
                    hq,
                    "SELECT order_id, sold_date, warranty_end FROM hq_warranties WHERE warranty_id = %s",
                    (warranty_id,),
                )
                self.assertIsNotNone(hrow)
                self.assertEqual(hrow["order_id"], order_id)
                self.assertEqual(hrow["sold_date"], expected_sold)
                self.assertEqual(hrow["warranty_end"], expected_end)

            # Delete ticket so serial returns to DaBan, then cancel the pending order via sp_hoan_kho_huy_don
            service.delete_warranty_ticket(warranty_id, branch="HCM01")
            warranty_id = None

            cancel_res = service.cancel_order(order_id, branch="HCM01")
            self.assertTrue(cancel_res["ok"])
            self.assertEqual(cancel_res["status"], "Đã hủy")

            bridge_after = service.get_bridge_state()
            sr_after = next((s for s in bridge_after["serials"] if s["serial"] == assigned_sn), None)
            self.assertIsNotNone(sr_after)
            self.assertEqual(sr_after["status"], "TrongKho")
            self.assertIsNone(sr_after["orderId"])
            self.assertIsNone(sr_after["soldDate"])
            self.assertIsNone(sr_after["warrantyEnd"])
        finally:
            if warranty_id:
                try:
                    service.delete_warranty_ticket(warranty_id, branch="HCM01")
                except Exception:
                    pass
            if order_id:
                with connect_branch_admin(1) as cn_adm:
                    if assigned_sn:
                        if assigned_sn in orig_serials:
                            execute(
                                cn_adm,
                                "UPDATE serials SET status = 'TrongKho', order_id = NULL WHERE branch_id = 1 AND serial_number = %s",
                                (assigned_sn,),
                            )
                        else:
                            execute(
                                cn_adm,
                                "DELETE FROM serials WHERE branch_id = 1 AND serial_number = %s",
                                (assigned_sn,),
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
    # 5. Riskiest behaviour: duplicate orders on sync & stock deduction guard
    # ------------------------------------------------------------------
    def test_risky_duplicate_order_sync_and_stock_deduction_guard(self):
        sku = "RAM-KF-16D5"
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

        req_id = f"test-item5-sync-{uuid.uuid4().hex[:12]}"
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
            first_serials = sorted(first["serials"])
            self.assertEqual(len(first_serials), 2)

            # Replay exact same client_request_id (offline sync retry) -> must NOT duplicate order or double-deduct stock
            replay = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 2}],
                customer_name="Khách lẻ",
                customer_phone="",
                staff_id="NV-02",
                client_request_id=req_id,
            )
            self.assertTrue(replay["ok"])
            self.assertTrue(replay["idempotent"])
            self.assertEqual(replay["order"]["id"], order_id)
            self.assertEqual(sorted(replay["serials"]), first_serials)

            with connect_branch(1) as cn:
                after_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(after_qty, orig_qty - 2)
                order_cnt = int(
                    fetch_one(
                        cn,
                        "SELECT COUNT(*) AS c FROM orders WHERE branch_id = 1 AND client_request_id = %s",
                        (req_id,),
                    )["c"]
                )
                self.assertEqual(order_cnt, 1)

            # Oversell guard: requesting more than available stock must fail (409) and leave stock untouched
            with self.assertRaises(service.ServiceError) as oos_err:
                service.create_pos_order(
                    branch="HCM01",
                    items=[{"sku": sku, "qty": orig_qty + 50}],
                    customer_name="Khách lẻ",
                    customer_phone="",
                    staff_id="NV-02",
                    client_request_id=f"test-item5-oos-{uuid.uuid4().hex[:12]}",
                )
            self.assertEqual(oos_err.exception.status_code, 409)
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
    # 6. Riskiest behaviour: permissions & cross-branch isolation
    # ------------------------------------------------------------------
    def test_risky_warranty_lookup_and_serial_permissions(self):
        # Staff lacking `warranty` permission is denied (403) on GET /api/warranty-lookup
        no_perm_session = {
            "staff": {"id": "NV-04", "rbacRole": "viewer", "branch": "HCM01"},
            "permissions": {"warranty": False},
        }
        with self.assertRaises(HTTPException) as ctx_lk:
            main.api_warranty_lookup(q="SN-NV4070S-8821", session=no_perm_session)
        self.assertEqual(ctx_lk.exception.status_code, 403)

        # HN01 staff WITH `warranty` permission can read-only lookup HCM01 device with derived dates...
        hn_session = {
            "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
            "permissions": {"warranty": True},
        }
        main._invalidate_bridge_cache()
        lk = main.api_warranty_lookup(q="SN-NV4070S-8821", session=hn_session)
        self.assertTrue(lk["ok"])
        dev = next((d for d in lk["devices"] if d["serial"] == "SN-NV4070S-8821"), None)
        self.assertIsNotNone(dev)
        self.assertEqual(dev["soldDate"], "28/11/2026")
        self.assertEqual(dev["warrantyEnd"], "28/11/2029")

        # ...but HN01 staff is refused (403) creating a warranty ticket on HCM01
        with self.assertRaises(HTTPException) as ctx_create:
            main.api_create_warranty(
                req=main.WarrantyCreateReq(branch="HCM01", serial="SN-NV4070S-8821", issue="Cross-branch write"),
                session=hn_session,
            )
        self.assertEqual(ctx_create.exception.status_code, 403)

        # ...and HN01 staff is refused (403) deleting an HCM01 serial
        with self.assertRaises(service.ServiceError) as ctx_del:
            service.delete_manual_serial("SN-NV4070S-9001", branch="HN01", restrict_to_branch=True)
        self.assertEqual(ctx_del.exception.status_code, 403)

    # ------------------------------------------------------------------
    # 7. Riskiest behaviour: inter-branch transfer serial movement & permissions
    # ------------------------------------------------------------------
    def test_risky_transfer_moves_serial_and_enforces_two_sided_permissions(self):
        sku = "CASE-XM-AQM"
        test_sn = f"SN-000-TR5-{uuid.uuid4().hex[:8].upper()}"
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
            # Add a manual serial (without sold_date/warranty_end columns) on HCM01
            added = service.add_manual_serial(test_sn, sku, "HCM01")
            self.assertTrue(added["ok"])
            self.assertIsNone(added["serial"]["soldDate"])
            self.assertIsNone(added["serial"]["warrantyEnd"])

            created = service.create_stock_transfer(
                from_branch="HCM01",
                to_branch="HN01",
                sku=sku,
                qty=1,
                init_status="Chờ duyệt",
                actor_branch="HN01",
                note="Item 5 transfer serial test",
            )
            tid = created["transfer"]["id"]

            # Receiving branch cannot dispatch on behalf of sending branch (403)
            with self.assertRaises(service.ServiceError) as disp_err:
                service.dispatch_stock_transfer(tid, actor_branch="HN01")
            self.assertEqual(disp_err.exception.status_code, 403)

            # Sending branch dispatches -> stock deducted on HCM01, serial marked DangChuyen
            dispatched = service.dispatch_stock_transfer(tid, actor_branch="HCM01")
            self.assertEqual(dispatched["transfer"]["status"], "Đang vận chuyển")
            with connect_branch(1) as cn1:
                self.assertEqual(
                    int(fetch_one(cn1, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]),
                    hcm_orig - 1,
                )

            # Sending branch cannot receive its own outgoing transfer (403)
            with self.assertRaises(service.ServiceError) as recv_err:
                service.receive_stock_transfer(tid, actor_branch="HCM01")
            self.assertEqual(recv_err.exception.status_code, 403)

            # Receiving branch confirms receipt -> stock credited on HN01, serial moved cleanly
            received = service.receive_stock_transfer(tid, actor_branch="HN01")
            self.assertEqual(received["transfer"]["status"], "Đã nhập kho")
            with connect_branch(2) as cn2:
                self.assertEqual(
                    int(fetch_one(cn2, "SELECT qty FROM branch_inventory WHERE branch_id = 2 AND sku = %s", (sku,))["qty"]),
                    hn_orig + 1,
                )
                moved_row = fetch_one(
                    cn2,
                    "SELECT status, order_id FROM serials WHERE branch_id = 2 AND serial_number = %s",
                    (test_sn,),
                )
                self.assertIsNotNone(moved_row)
                self.assertEqual(moved_row["status"], "TrongKho")
                self.assertIsNone(moved_row["order_id"])
        finally:
            with connect_branch_admin(1) as cn1_adm:
                execute(cn1_adm, "DELETE FROM serials WHERE branch_id = 1 AND serial_number = %s", (test_sn,))
                execute(cn1_adm, "UPDATE branch_inventory SET qty = %s WHERE branch_id = 1 AND sku = %s", (hcm_orig, sku))
                if tid:
                    execute(cn1_adm, "DELETE FROM shard_audit_logs WHERE branch_id = 1 AND detail->>'order_id' = %s", (tid,))
            with connect_branch_admin(2) as cn2_adm:
                execute(cn2_adm, "DELETE FROM serials WHERE branch_id = 2 AND serial_number = %s", (test_sn,))
                execute(cn2_adm, "UPDATE branch_inventory SET qty = %s WHERE branch_id = 2 AND sku = %s", (hn_orig, sku))
                if tid:
                    execute(cn2_adm, "DELETE FROM shard_audit_logs WHERE branch_id = 2 AND detail->>'transfer_id' = %s", (tid,))
            if tid:
                with connect_hq_admin() as hq_adm:
                    execute(hq_adm, "DELETE FROM transfers WHERE transfer_id = %s", (tid,))
                    execute(hq_adm, "DELETE FROM hq_audit_logs WHERE entity_id = %s", (tid,))


if __name__ == "__main__":
    unittest.main()
