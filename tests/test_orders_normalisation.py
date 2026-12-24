#!/usr/bin/env python3
"""
Integration & Safety Tests for Schema Normalisation Item 4 (`orders`: `customer_history`
`(customer_id, revision)`, `orders.customer_revision` & `orders.delivery_address`, and
`order_build_photos`) plus High-Risk Invariants (duplicate orders on sync, stock deduction,
and cross-branch / RBAC permissions).

Uses Python stdlib `unittest` + existing project dependencies (`psycopg2`, `fastapi`).
Run with:
    python -m unittest tests/test_orders_normalisation.py -v
"""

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
    BRANCH_NODES,
    CODE_TO_BRANCH_ID,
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


class TestOrdersNormalisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=False)
        main._cluster_ready.set()

    # ------------------------------------------------------------------
    # 1. Schema shape, HQ FDW partition pruning, replication & seed data
    # ------------------------------------------------------------------
    def test_schema_fdw_replication_and_seed_data(self):
        # 1a. Branch shards: old copied columns removed, new columns + constraints present
        for node in BRANCH_NODES:
            with connect_branch(node.branch_id) as cn:
                for dropped_col in ("customer_name", "phone", "address", "build_photos"):
                    self.assertFalse(
                        _column_exists(cn, "orders", dropped_col),
                        f"{node.service} orders must not have legacy column `{dropped_col}`",
                    )
                for new_col in ("customer_revision", "delivery_address"):
                    self.assertTrue(
                        _column_exists(cn, "orders", new_col),
                        f"{node.service} orders must have `{new_col}`",
                    )
                for bp_col in ("branch_id", "order_id", "photo_seq", "photo_url", "created_at"):
                    self.assertTrue(
                        _column_exists(cn, "order_build_photos", bp_col),
                        f"{node.service} order_build_photos must have `{bp_col}`",
                    )
                for ch_col in ("customer_id", "revision", "name", "phone", "email", "province", "address", "tier"):
                    self.assertTrue(
                        _column_exists(cn, "customer_history", ch_col),
                        f"{node.service} customer_history must have `{ch_col}`",
                    )

        # 1b. CHECK constraint on orders enforces customer_id <-> customer_revision pairing
        cn_chk = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn_chk.cursor() as cur:
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO orders (
                            branch_id, order_id, customer_id, customer_revision,
                            status, total, source
                        )
                        VALUES (1, 'DH-BAD-REV', 'KH-001', NULL, 'Hoàn thành', 0, 'pos')
                        """
                    )
                cn_chk.rollback()

                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO orders (
                            branch_id, order_id, customer_id, customer_revision,
                            status, total, source
                        )
                        VALUES (1, 'DH-BAD-REV-0', 'KH-001', 0, 'Hoàn thành', 0, 'pos')
                        """
                    )
                cn_chk.rollback()
        finally:
            cn_chk.close()

        # 1c. HQ FDW parent tables, partition pruning, publication & seeded data
        with connect_hq() as hq:
            for dropped_col in ("customer_name", "phone", "address", "build_photos"):
                self.assertFalse(
                    _column_exists(hq, "orders", dropped_col),
                    f"HQ FDW parent `orders` must not have legacy column `{dropped_col}`",
                )
            self.assertTrue(_column_exists(hq, "orders", "customer_revision"))
            self.assertTrue(_column_exists(hq, "orders", "delivery_address"))

            plan_rows = fetch_all(
                hq,
                "EXPLAIN (COSTS OFF) SELECT order_id, photo_seq, photo_url FROM order_build_photos WHERE branch_id = 2",
            )
            plan_txt = "\n".join(next(iter(r.values())) for r in plan_rows)
            self.assertIn("Foreign Scan on order_build_photos_cn2", plan_txt)
            self.assertNotIn("order_build_photos_cn1", plan_txt)

            fdw_photos = fetch_all(
                hq,
                "SELECT branch_id, order_id, photo_seq, photo_url FROM order_build_photos",
            )
            fdw_photo_map = {
                (int(r["branch_id"]), r["order_id"], int(r["photo_seq"])): r["photo_url"]
                for r in fdw_photos
            }
            for p in seed_data.ORDER_BUILD_PHOTOS:
                key = (CODE_TO_BRANCH_ID[p["branch"]], p["orderId"], int(p["photoSeq"]))
                self.assertIn(key, fdw_photo_map, f"Missing seeded order_build_photos row {key} via HQ FDW")
                self.assertEqual(fdw_photo_map[key], p["photoUrl"])

        with connect_hq_admin() as hq_adm:
            pub_ch = fetch_one(
                hq_adm,
                """
                SELECT 1 AS ok FROM pg_publication_tables
                WHERE pubname = 'pub_global_catalog' AND tablename = 'customer_history'
                """,
            )
            self.assertIsNotNone(pub_ch, "pub_global_catalog must publish customer_history")

            pub_cust = fetch_one(
                hq_adm,
                """
                SELECT attnames FROM pg_publication_tables
                WHERE pubname = 'pub_global_catalog' AND tablename = 'customers'
                """,
            )
            attnames = list(pub_cust["attnames"]) if (pub_cust and pub_cust.get("attnames")) else []
            self.assertIn("current_revision", attnames)
            self.assertNotIn("password_hash", attnames)

        # Verify bridge state preserves seeded buildPhotos and deliveryAddress in legacy API shape
        bridge = service.get_bridge_state()
        orders_by_id = {o["id"]: o for o in bridge["orders"]}
        self.assertEqual(orders_by_id["DH-2611-085"]["buildPhotos"], ["assets/products/PC-BLACK.jpg"])
        self.assertEqual(orders_by_id["DH-2611-083"]["buildPhotos"], ["assets/products/PC-WHITE.jpg"])
        self.assertEqual(bridge["orderBuildPhotos"].get("DH-2611-085"), ["assets/products/PC-BLACK.jpg"])
        self.assertEqual(orders_by_id["DH-2611-084"]["customerName"], "Lê Minh Quân")
        self.assertEqual(orders_by_id["DH-2611-084"]["phone"], "0908 412 889")
        with connect_branch(2) as cn2:
            r081 = fetch_one(
                cn2,
                "SELECT delivery_address FROM orders WHERE branch_id = 2 AND order_id = 'DH-2611-081'",
            )
            if r081 and r081.get("delivery_address"):
                self.assertEqual(orders_by_id["DH-2611-081"]["address"], r081["delivery_address"])

    # ------------------------------------------------------------------
    # 2. Least-privilege DB grants on HQ & branch shards
    # ------------------------------------------------------------------
    def test_least_privilege_grants_on_customer_history_and_order_build_photos(self):
        # HQ app role: customer_history is append-only (SELECT, INSERT); order_build_photos FDW is SELECT-only
        hq = psycopg2.connect(**get_hq_dsn())
        try:
            with hq.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM customer_history")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("UPDATE customer_history SET name = 'Tampered' WHERE customer_id = '__none__'")
                hq.rollback()

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM customer_history WHERE customer_id = '__none__'")
                hq.rollback()

                cur.execute("SELECT COUNT(*) FROM order_build_photos")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO order_build_photos (branch_id, order_id, photo_seq, photo_url) "
                        "VALUES (1, '__deny__', 1, 'assets/products/PC-BLACK.jpg')"
                    )
                hq.rollback()
        finally:
            hq.close()

        # Shard app role: customer_history is read-only replica; order_build_photos is SELECT/INSERT/DELETE (no UPDATE)
        cn = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM customer_history")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO customer_history (customer_id, revision, name, phone) "
                        "VALUES ('__deny__', 1, 'X', '0900000000')"
                    )
                cn.rollback()

                cur.execute("SELECT COUNT(*) FROM order_build_photos")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE order_build_photos SET photo_url = 'assets/x.jpg' WHERE order_id = '__none__'"
                    )
                cn.rollback()

                # Shard CHECK constraint blocks wrong branch_id write
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO order_build_photos (branch_id, order_id, photo_seq, photo_url) "
                        "VALUES (2, 'DH-WRONG-SHARD', 1, 'assets/products/PC-BLACK.jpg')"
                    )
                cn.rollback()
        finally:
            cn.close()

    # ------------------------------------------------------------------
    # 3. Customer history revisions & delivery_address semantics
    # ------------------------------------------------------------------
    def test_customer_history_revisions_and_delivery_address_semantics(self):
        tag = uuid.uuid4().hex[:6].upper()
        sku = "COOL-TR-PA120"
        phone_v1 = f"091{str(int(tag, 16) % 10000000).zfill(7)}"
        phone_v2 = f"092{str(int(tag, 16) % 10000000).zfill(7)}"
        addr_v1 = f"10 Lê Lợi, Q.1, TP.HCM ({tag})"
        addr_diff = f"Giao tận nơi: 99 Nguyễn Huệ, Q.1, TP.HCM ({tag})"
        addr_v2 = f"20 Hai Bà Trưng, Q.3, TP.HCM ({tag})"

        with connect_branch(1) as cn:
            orig_qty = int(
                fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
            )

        cid = None
        created_order_ids = []
        try:
            # Create customer -> revision 1 recorded automatically in customer_history
            c_res = service.create_customer(
                name=f"Khách Lịch Sử V1 {tag}",
                phone=phone_v1,
                email=f"v1.{tag.lower()}@example.com",
                address=addr_v1,
                tier="Thành viên",
            )
            self.assertTrue(c_res["ok"])
            cid = c_res["customer"]["id"]

            with connect_hq() as hq:
                crow = fetch_one(hq, "SELECT current_revision FROM customers WHERE customer_id = %s", (cid,))
                self.assertEqual(int(crow["current_revision"]), 1)
                h1 = fetch_one(
                    hq,
                    "SELECT name, phone, address FROM customer_history WHERE customer_id = %s AND revision = 1",
                    (cid,),
                )
                self.assertIsNotNone(h1)
                self.assertEqual((h1["name"], h1["phone"], h1["address"]), (f"Khách Lịch Sử V1 {tag}", phone_v1, addr_v1))

            # Order 1: same address as customer profile -> delivery_address stored as NULL
            o1_res = service.create_web_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 1}],
                customer_name=f"Khách Lịch Sử V1 {tag}",
                phone=phone_v1,
                address=f"Giao tận nơi: {addr_v1}",
                raw_address=addr_v1,
                authenticated_customer_id=cid,
                client_request_id=f"hist-o1-{tag}",
            )
            o1_id = o1_res["order"]["id"]
            created_order_ids.append(o1_id)

            # Order 2: different delivery address -> delivery_address kept on order
            o2_res = service.create_web_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 1}],
                customer_name=f"Khách Lịch Sử V1 {tag}",
                phone=phone_v1,
                address=addr_diff,
                raw_address=f"99 Nguyễn Huệ, Q.1, TP.HCM ({tag})",
                authenticated_customer_id=cid,
                client_request_id=f"hist-o2-{tag}",
            )
            o2_id = o2_res["order"]["id"]
            created_order_ids.append(o2_id)

            with connect_branch(1) as cn:
                r1 = fetch_one(
                    cn,
                    "SELECT customer_id, customer_revision, delivery_address FROM orders WHERE branch_id = 1 AND order_id = %s",
                    (o1_id,),
                )
                self.assertEqual((r1["customer_id"], int(r1["customer_revision"]), r1["delivery_address"]), (cid, 1, None))

                r2 = fetch_one(
                    cn,
                    "SELECT customer_id, customer_revision, delivery_address FROM orders WHERE branch_id = 1 AND order_id = %s",
                    (o2_id,),
                )
                self.assertEqual((r2["customer_id"], int(r2["customer_revision"]), r2["delivery_address"]), (cid, 1, addr_diff))

            # Update customer profile -> triggers revision 2 while preserving revision 1
            upd = service.update_customer_profile(
                customer_id=cid,
                name=f"Khách Lịch Sử V2 {tag}",
                phone=phone_v2,
                email=f"v2.{tag.lower()}@example.com",
                province="TP.HCM",
                address=addr_v2,
            )
            self.assertTrue(upd["ok"])

            # Updating password_hash alone must NOT bump current_revision
            with connect_hq_admin() as hq_adm:
                execute(
                    hq_adm,
                    "UPDATE customers SET password_hash = 'pbkdf2$00$00' WHERE customer_id = %s",
                    (cid,),
                )
                crow2 = fetch_one(hq_adm, "SELECT current_revision FROM customers WHERE customer_id = %s", (cid,))
                self.assertEqual(int(crow2["current_revision"]), 2)

            # Order 3 after profile change -> pins customer_revision = 2
            o3_res = service.create_web_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 1}],
                customer_name=f"Khách Lịch Sử V2 {tag}",
                phone=phone_v2,
                address=addr_v2,
                raw_address=addr_v2,
                authenticated_customer_id=cid,
                client_request_id=f"hist-o3-{tag}",
            )
            o3_id = o3_res["order"]["id"]
            created_order_ids.append(o3_id)

            with connect_branch(1) as cn:
                r3 = fetch_one(
                    cn,
                    "SELECT customer_id, customer_revision, delivery_address FROM orders WHERE branch_id = 1 AND order_id = %s",
                    (o3_id,),
                )
                self.assertEqual((r3["customer_id"], int(r3["customer_revision"]), r3["delivery_address"]), (cid, 2, None))

            # Verify read paths (get_customer_profile & get_bridge_state) resolve historical snapshots accurately
            prof = service.get_customer_profile(cid)
            prof_orders = {o["id"]: o for o in prof["orders"]}
            self.assertEqual(prof_orders[o1_id]["customerName"], f"Khách Lịch Sử V1 {tag}")
            self.assertEqual(prof_orders[o1_id]["phone"], phone_v1)
            self.assertEqual(prof_orders[o1_id]["address"], addr_v1)

            self.assertEqual(prof_orders[o2_id]["customerName"], f"Khách Lịch Sử V1 {tag}")
            self.assertEqual(prof_orders[o2_id]["phone"], phone_v1)
            self.assertEqual(prof_orders[o2_id]["address"], addr_diff)

            self.assertEqual(prof_orders[o3_id]["customerName"], f"Khách Lịch Sử V2 {tag}")
            self.assertEqual(prof_orders[o3_id]["phone"], phone_v2)
            self.assertEqual(prof_orders[o3_id]["address"], addr_v2)

            bridge = service.get_bridge_state()
            br_orders = {o["id"]: o for o in bridge["orders"]}
            self.assertEqual(br_orders[o1_id]["customerName"], f"Khách Lịch Sử V1 {tag}")
            self.assertEqual(br_orders[o1_id]["address"], addr_v1)
            self.assertEqual(br_orders[o2_id]["address"], addr_diff)
            self.assertEqual(br_orders[o3_id]["customerName"], f"Khách Lịch Sử V2 {tag}")
            self.assertEqual(br_orders[o3_id]["address"], addr_v2)
        finally:
            with connect_branch_admin(1) as cn_adm:
                for oid in created_order_ids:
                    execute(cn_adm, "DELETE FROM branch_hq_outbox WHERE branch_id = 1 AND entity_id = %s", (oid,))
                    execute(cn_adm, "DELETE FROM orders WHERE branch_id = 1 AND order_id = %s", (oid,))
                    execute(
                        cn_adm,
                        "DELETE FROM shard_audit_logs WHERE branch_id = 1 AND (entity_id = %s OR detail->>'order_id' = %s)",
                        (oid, oid),
                    )
                execute(
                    cn_adm,
                    "UPDATE branch_inventory SET qty = %s WHERE branch_id = 1 AND sku = %s",
                    (orig_qty, sku),
                )
            if cid:
                with connect_hq_admin() as hq_adm:
                    execute(hq_adm, "DELETE FROM customer_history WHERE customer_id = %s", (cid,))
                    execute(hq_adm, "DELETE FROM customers WHERE customer_id = %s", (cid,))
                    execute(hq_adm, "DELETE FROM hq_audit_logs WHERE entity_id = %s", (cid,))

    # ------------------------------------------------------------------
    # 4. order_build_photos write/read/replace & ON DELETE CASCADE
    # ------------------------------------------------------------------
    def test_order_build_photos_write_read_replace_and_cascade(self):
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

        order_id = None
        try:
            res = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 1}],
                customer_id="KH-001",
                staff_id="NV-02",
                client_request_id=f"bp-test-{uuid.uuid4().hex[:10]}",
            )
            order_id = res["order"]["id"]
            self.assertEqual(res["order"]["buildPhotos"], [])

            # Upload 2 valid photos + 1 duplicate + 1 disallowed external URL
            upd1 = service.update_order_photos(
                order_id=order_id,
                build_photos=[
                    "assets/products/PC-WHITE.jpg",
                    "https://evil.example/x.jpg",
                    "assets/products/PC-BLACK.jpg",
                    "assets/products/PC-WHITE.jpg",
                ],
                branch="HCM01",
            )
            self.assertTrue(upd1["ok"])
            self.assertEqual(
                upd1["buildPhotos"],
                ["assets/products/PC-WHITE.jpg", "assets/products/PC-BLACK.jpg"],
            )

            with connect_hq() as hq:
                fdw_rows = fetch_all(
                    hq,
                    "SELECT photo_seq, photo_url FROM order_build_photos WHERE branch_id = 1 AND order_id = %s ORDER BY photo_seq ASC",
                    (order_id,),
                )
                self.assertEqual(
                    [(int(r["photo_seq"]), r["photo_url"]) for r in fdw_rows],
                    [(1, "assets/products/PC-WHITE.jpg"), (2, "assets/products/PC-BLACK.jpg")],
                )

            # Replace with a single photo -> old photo_seq=2 removed cleanly
            upd2 = service.update_order_photos(
                order_id=order_id,
                build_photos=["assets/products/PC-BLACK.jpg"],
                branch="HCM01",
            )
            self.assertEqual(upd2["buildPhotos"], ["assets/products/PC-BLACK.jpg"])
            bridge = service.get_bridge_state()
            found = next((o for o in bridge["orders"] if o["id"] == order_id), None)
            self.assertIsNotNone(found)
            self.assertEqual(found["buildPhotos"], ["assets/products/PC-BLACK.jpg"])
            self.assertEqual(bridge["orderBuildPhotos"].get(order_id), ["assets/products/PC-BLACK.jpg"])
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
                                "UPDATE serials SET status = 'TrongKho', order_id = NULL, sold_date = NULL, warranty_end = NULL WHERE branch_id = 1 AND serial_number = %s",
                                (sn,),
                            )
                        else:
                            execute(cn_adm, "DELETE FROM serials WHERE branch_id = 1 AND serial_number = %s", (sn,))
                    execute(cn_adm, "DELETE FROM branch_hq_outbox WHERE branch_id = 1 AND entity_id = %s", (order_id,))
                    execute(cn_adm, "DELETE FROM orders WHERE branch_id = 1 AND order_id = %s", (order_id,))
                    rem_photos = fetch_one(
                        cn_adm,
                        "SELECT 1 AS ok FROM order_build_photos WHERE branch_id = 1 AND order_id = %s",
                        (order_id,),
                    )
                    self.assertIsNone(rem_photos, "Deleting orders row must ON DELETE CASCADE order_build_photos")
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
    # 5. Riskiest behaviour: duplicate POS order on sync, stock deduction,
    #    revision pinning on replay, and cross-branch photo permissions
    # ------------------------------------------------------------------
    def test_risky_duplicate_order_sync_stock_deduction_and_permissions(self):
        tag = uuid.uuid4().hex[:6].upper()
        sku = "COOL-TR-PA120"
        phone_v1 = f"093{str(int(tag, 16) % 10000000).zfill(7)}"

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

        cid = None
        order_id = None
        try:
            c_res = service.create_customer(
                name=f"Sync Cust V1 {tag}",
                phone=phone_v1,
                address="12 Đồng Khởi, Q.1, TP.HCM",
            )
            cid = c_res["customer"]["id"]
            req_id = f"risk-sync-{tag}-{uuid.uuid4().hex[:6]}"

            # 5a. First POS order pins customer_revision=1 and deducts stock by 2
            first = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 2}],
                customer_id=cid,
                staff_id="NV-02",
                client_request_id=req_id,
            )
            self.assertTrue(first["ok"])
            self.assertFalse(first["idempotent"])
            order_id = first["order"]["id"]
            self.assertEqual(first["order"]["customerName"], f"Sync Cust V1 {tag}")

            # Customer changes name -> revision 2 before the client retries the same sync request
            service.update_customer_profile(
                customer_id=cid,
                name=f"Sync Cust V2 {tag}",
                phone=phone_v1,
                address="12 Đồng Khởi, Q.1, TP.HCM",
            )

            # 5b. Duplicate replay with identical client_request_id MUST NOT deduct stock twice
            #     and MUST return the original order pinned to customer_revision=1
            second = service.create_pos_order(
                branch="HCM01",
                items=[{"sku": sku, "qty": 2}],
                customer_id=cid,
                staff_id="NV-02",
                client_request_id=req_id,
            )
            self.assertTrue(second["ok"])
            self.assertTrue(second["idempotent"])
            self.assertEqual(second["order"]["id"], order_id)
            self.assertEqual(second["order"]["customerName"], f"Sync Cust V1 {tag}")

            with connect_branch(1) as cn:
                after_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(after_qty, orig_qty - 2, "Duplicate order sync must deduct stock exactly once")
                row = fetch_one(
                    cn,
                    "SELECT COUNT(*) AS cnt, MIN(customer_revision) AS rev FROM orders WHERE branch_id = 1 AND client_request_id = %s",
                    (req_id,),
                )
                self.assertEqual(int(row["cnt"]), 1)
                self.assertEqual(int(row["rev"]), 1)

            # 5c. Over-stock deduction guard: ordering more than available raises 409 and leaves stock untouched
            with self.assertRaises(service.ServiceError) as over_err:
                service.create_pos_order(
                    branch="HCM01",
                    items=[{"sku": sku, "qty": orig_qty + 100}],
                    customer_id=cid,
                    staff_id="NV-02",
                    client_request_id=f"risk-over-{tag}",
                )
            self.assertEqual(over_err.exception.status_code, 409)
            with connect_branch(1) as cn:
                still_qty = int(
                    fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = 1 AND sku = %s", (sku,))["qty"]
                )
                self.assertEqual(still_qty, orig_qty - 2)

            # 5d. Permissions on order_build_photos: HN01 staff MUST be refused (403) editing HCM01 order photos
            hn_session = {
                "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
                "permissions": {"orders": True},
            }
            with self.assertRaises(HTTPException) as cross_err:
                main.api_update_order_photos(
                    order_id=order_id,
                    req=main.OrderPhotosReq(buildPhotos=["assets/products/PC-BLACK.jpg"], branch="HCM01"),
                    session=hn_session,
                )
            self.assertEqual(cross_err.exception.status_code, 403)

            # Staff lacking `orders` permission (non-admin, non-tech) MUST also be refused (403)
            no_perm_session = {
                "staff": {"id": "NV-VIEW", "rbacRole": "viewer", "branch": "HCM01"},
                "permissions": {"orders": False},
            }
            with self.assertRaises(HTTPException) as noperm_err:
                main.api_update_order_photos(
                    order_id=order_id,
                    req=main.OrderPhotosReq(buildPhotos=["assets/products/PC-BLACK.jpg"], branch="HCM01"),
                    session=no_perm_session,
                )
            self.assertEqual(noperm_err.exception.status_code, 403)

            with connect_branch(1) as cn:
                cnt_photos = int(
                    fetch_one(
                        cn,
                        "SELECT COUNT(*) AS c FROM order_build_photos WHERE branch_id = 1 AND order_id = %s",
                        (order_id,),
                    )["c"]
                )
                self.assertEqual(cnt_photos, 0, "Unauthorized photo updates must not write to order_build_photos")

            # Same-branch HCM01 tech succeeds
            hcm_tech_session = {
                "staff": {"id": "NV-04", "rbacRole": "tech", "branch": "HCM01"},
                "permissions": {"orders": False},
            }
            ok_res = main.api_update_order_photos(
                order_id=order_id,
                req=main.OrderPhotosReq(buildPhotos=["assets/products/PC-WHITE.jpg"], branch="HCM01"),
                session=hcm_tech_session,
            )
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["buildPhotos"], ["assets/products/PC-WHITE.jpg"])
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
                                "UPDATE serials SET status = 'TrongKho', order_id = NULL, sold_date = NULL, warranty_end = NULL WHERE branch_id = 1 AND serial_number = %s",
                                (sn,),
                            )
                        else:
                            execute(cn_adm, "DELETE FROM serials WHERE branch_id = 1 AND serial_number = %s", (sn,))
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
            if cid:
                with connect_hq_admin() as hq_adm:
                    execute(hq_adm, "DELETE FROM customer_history WHERE customer_id = %s", (cid,))
                    execute(hq_adm, "DELETE FROM customers WHERE customer_id = %s", (cid,))
                    execute(hq_adm, "DELETE FROM hq_audit_logs WHERE entity_id = %s", (cid,))


if __name__ == "__main__":
    unittest.main()
