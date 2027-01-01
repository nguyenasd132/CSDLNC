#!/usr/bin/env python3
"""
Kiểm thử các tình huống mất liên lạc, tắt giữa chừng và dữ liệu cũ còn trùng.

Chạy trên cụm PostgreSQL thật đang mở cổng ra máy (pg-hq, pg-cn1, pg-cn2). Mất mạng được mô phỏng bằng cách cho
connect_hq / connect_branch báo lỗi ở đúng bước cần thử; API tắt giữa chừng bằng cách ném SystemExit.

    python -m unittest tests/test_consistency_recovery.py -v
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
import sys
import time
import unittest
import uuid
from unittest import mock

import psycopg2
from pymongo.errors import ServerSelectionTimeoutError

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import bootstrap, consistency, db, lookup, pos_auth, seed_data, service, unstructured  # noqa: E402
from backend.db import connect_branch, connect_branch_admin, connect_hq, connect_hq_admin, execute, fetch_all, fetch_one  # noqa: E402

SKU = "COOL-TR-PA120"


def phone() -> str:
    return "09" + str(uuid.uuid4().int)[:8]


def stock(branch_id: int) -> int:
    with connect_branch(branch_id) as cn:
        row = fetch_one(cn, "SELECT qty FROM branch_inventory WHERE branch_id = %s AND sku = %s", (branch_id, SKU))
        return int((row or {}).get("qty") or 0)


def set_stock(branch_id: int, qty: int) -> None:
    with connect_branch(branch_id) as cn:
        execute(
            cn,
            """
            INSERT INTO branch_inventory (branch_id, sku, qty) VALUES (%s, %s, %s)
            ON CONFLICT (branch_id, sku) DO UPDATE SET qty = EXCLUDED.qty
            """,
            (branch_id, SKU, qty),
        )


@contextmanager
def offline(*_args, **_kwargs):
    raise psycopg2.OperationalError("mất liên lạc (giả lập)")
    yield  # pragma: no cover


def branch_offline(branch_id: int):
    real = connect_branch
    return lambda bid, *a, **k: offline() if bid == branch_id else real(bid, *a, **k)


class BreakerTests(unittest.TestCase):
    def setUp(self):
        db.reset_circuit_breakers()

    tearDown = setUp

    def state(self, node):
        return db.get_circuit_breaker(node).status()["state"]

    def test_query_level_operational_error_does_not_open_the_breaker(self):
        with self.assertRaises(psycopg2.errors.LockNotAvailable):
            with connect_branch(1) as cn:
                execute(cn, "DO $$ BEGIN RAISE lock_not_available; END $$")
        self.assertEqual(self.state("pg-cn1"), "CLOSED")

    def test_error_of_one_node_does_not_open_the_breaker_of_another(self):
        with self.assertRaises(psycopg2.OperationalError):
            with connect_branch(1):
                with offline():
                    pass
        self.assertEqual(self.state("pg-cn1"), "CLOSED")

    def test_lost_connection_opens_the_breaker(self):
        with self.assertRaises(psycopg2.OperationalError):
            with connect_branch(1) as cn:
                pid = fetch_one(cn, "SELECT pg_backend_pid() AS p")["p"]
                with connect_branch_admin(1) as admin:
                    execute(admin, "SELECT pg_terminate_backend(%s)", (pid,))
                execute(cn, "SELECT 1")
        self.assertEqual(self.state("pg-cn1"), "OPEN")

    def test_read_only_falls_back_to_standby_only_when_primary_is_unreachable(self):
        standby = dict(db.get_hq_dsn())
        with mock.patch.object(db, "get_hq_standby_dsn", return_value=standby):
            with self.assertRaises(psycopg2.errors.LockNotAvailable):
                with connect_hq(read_only=True) as hq:
                    execute(hq, "DO $$ BEGIN RAISE lock_not_available; END $$")
            dead = {**standby, "port": 1}
            with mock.patch.object(db, "get_hq_dsn", return_value=dead):
                with connect_hq(read_only=True) as hq:
                    self.assertEqual(fetch_one(hq, "SELECT 1 AS ok")["ok"], 1)
                with self.assertRaises(psycopg2.OperationalError):
                    with connect_hq():
                        pass


class DuplicateCustomerTests(unittest.TestCase):
    def test_old_duplicates_do_not_break_bootstrap_and_can_be_merged(self):
        ph = phone()
        ids = [f"KH-T{uuid.uuid4().hex[:8]}" for _ in range(2)]
        order_id = f"DH-T{uuid.uuid4().hex[:10]}"
        with connect_hq_admin() as hq:
            execute(hq, "DROP INDEX IF EXISTS uq_customers_phone_digits")
            for i, cid in enumerate(ids):
                shown = ph if i else f"{ph[:4]} {ph[4:7]} {ph[7:]}"
                execute(
                    hq,
                    """
                    INSERT INTO customers (customer_id, name, phone, created_at)
                    VALUES (%s, 'Khách thử', %s, NOW() + make_interval(secs => %s))
                    """,
                    (cid, shown, i),
                )
        try:
            with connect_branch(1) as cn:
                execute(
                    cn,
                    """
                    INSERT INTO orders (branch_id, order_id, customer_id, customer_revision, order_type, payment_method,
                                        order_date_label, status, total, source)
                    VALUES (1, %s, %s, 1, 'Bán lẻ', 'Tiền mặt', '01/01/2027', 'Hoàn thành', 0, 'pos')
                    """,
                    (order_id, ids[1]),
                )
            with connect_hq_admin() as hq:
                execute(hq, bootstrap.GLOBAL_TABLES_SQL)  # Không được báo lỗi dù còn trùng
                self.assertFalse(bootstrap.ensure_hq_unique_constraints(hq)["customerPhone"])
                self.assertIsNotNone(fetch_one(hq, "SELECT 1 AS ok FROM pg_indexes WHERE indexname = 'idx_customers_phone_digits'"))
            groups = consistency.merge_duplicate_customers(apply=True)
            self.assertIn({"keep": ids[0], "merge": [ids[1]]}, groups)
            with connect_branch(1) as cn:
                row = fetch_one(cn, "SELECT customer_id FROM orders WHERE order_id = %s", (order_id,))
            self.assertEqual(row["customer_id"], ids[0])
            with connect_hq_admin() as hq:
                self.assertTrue(bootstrap.ensure_hq_unique_constraints(hq)["customerPhone"])
            with self.assertRaises(service.ServiceError) as ctx:
                service.create_customer(name="Trùng số", phone=f"{ph[:3]}.{ph[3:]}")
            self.assertEqual(ctx.exception.status_code, 409)
        finally:
            with connect_branch_admin(1) as cn:
                execute(cn, "DELETE FROM orders WHERE order_id = %s", (order_id,))
            with connect_hq_admin() as hq:
                execute(hq, "DELETE FROM customers WHERE customer_id = ANY(%s)", (ids,))
                bootstrap.ensure_hq_unique_constraints(hq)

    def test_same_customer_created_offline_at_two_branches_ends_as_one_record(self):
        ph = phone()
        for bid in (1, 2):
            set_stock(bid, stock(bid) + 1)
        orders = {}
        with mock.patch.object(service, "connect_hq", offline):
            for bid, code in ((1, "HCM01"), (2, "HN01")):
                res = service.create_pos_order(
                    branch=code, items=[{"sku": SKU, "qty": 1}], customer_name="Khách mất mạng", customer_phone=ph,
                    client_request_id=f"t-{uuid.uuid4().hex}",
                )
                orders[bid] = res["order"]["id"]
        for _ in range(20):
            service.flush_branch_hq_outbox()
            linked = set()
            for bid, oid in orders.items():
                with connect_branch(bid) as cn:
                    linked.add(fetch_one(cn, "SELECT customer_id FROM orders WHERE order_id = %s", (oid,))["customer_id"])
            with connect_hq() as hq:
                found = consistency.find_customers_by_phone(hq, ph, "customer_id")
            if len(found) == 1 and linked == {found[0]["customer_id"]}:
                return
            time.sleep(0.5)
        self.fail(f"Còn {len(found)} hồ sơ, đơn gắn với {linked}")


class WebOrderRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.before = {1: stock(1), 2: stock(2)}
        set_stock(1, 1)
        set_stock(2, 2)

    def tearDown(self):
        for bid, qty in self.before.items():
            set_stock(bid, qty)

    def place(self):
        return service.create_web_order(
            branch="HCM01", items=[{"sku": SKU, "qty": 3}], customer_name="Khách web", phone=phone(), address="Thử",
            client_request_id=f"t-{uuid.uuid4().hex}",
        )

    def test_api_killed_after_taking_stock_gives_it_back_once(self):
        with mock.patch.object(service, "commit_web_saga", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.place()
        self.assertEqual((stock(1), stock(2)), (0, 0))
        consistency.recover_web_sagas(open_timeout_seconds=0)
        self.assertEqual((stock(1), stock(2)), (1, 2))
        consistency.recover_web_sagas(open_timeout_seconds=0)
        self.assertEqual((stock(1), stock(2)), (1, 2))

    def test_cancel_while_other_branch_is_offline_is_finished_later(self):
        oid = self.place()["order"]["id"]
        self.assertEqual((stock(1), stock(2)), (0, 0))
        with mock.patch.object(consistency, "connect_branch", branch_offline(2)):
            res = service.cancel_order(oid, "HCM01")
        self.assertTrue(res["restockPending"])
        consistency.recover_web_sagas()
        consistency.recover_web_sagas()
        self.assertEqual((stock(1), stock(2)), (1, 2))

    def test_old_restock_journal_is_applied_once_and_never_given_up(self):
        oid = f"DH-T{uuid.uuid4().hex[:10]}"
        with connect_hq() as hq:
            execute(
                hq,
                """
                INSERT INTO order_restock_journal (order_id, branch_id, sku, qty, reason, status, attempts)
                VALUES (%s, 2, %s, 5, 'CANCEL_ORDER_REMOTE', 'FAILED', 10)
                """,
                (oid, SKU),
            )
        service.reconcile_order_restock_journal()
        self.assertEqual(stock(2), 7)
        with connect_hq() as hq:  # API tắt ngay sau khi cộng kho, chưa kịp đánh dấu đã xong
            execute(hq, "UPDATE order_restock_journal SET status = 'PENDING' WHERE order_id = %s", (oid,))
        service.reconcile_order_restock_journal()
        self.assertEqual(stock(2), 7)
        with connect_hq_admin() as hq:
            execute(hq, "DELETE FROM order_restock_journal WHERE order_id = %s", (oid,))


class ChainWideIdentityTests(unittest.TestCase):
    def test_serial_is_unique_across_branches(self):
        sn = f"SN-T{uuid.uuid4().hex[:10]}".upper()
        service.add_manual_serial(sn, SKU, "HCM01")
        try:
            with self.assertRaises(service.ServiceError) as ctx:
                service.add_manual_serial(sn.lower(), SKU, "HN01")
            self.assertEqual(ctx.exception.status_code, 409)
        finally:
            service.delete_manual_serial(sn)

    def test_auto_generated_serial_of_another_branch_is_rejected(self):
        with connect_branch(1) as cn:
            sn = fetch_one(cn, "SELECT serial_number FROM serials WHERE branch_id = 1 ORDER BY serial_number DESC LIMIT 1")["serial_number"]
        with connect_hq_admin() as hq:
            execute(hq, "DELETE FROM serial_registry WHERE serial_number = %s", (sn,))
        with self.assertRaises(service.ServiceError):
            service.add_manual_serial(sn, SKU, "HN01")

    def test_staff_id_belongs_to_one_branch(self):
        with connect_hq() as hq:
            self.assertEqual(consistency.claim_staff(hq, "NV-03", 2), 1)
            self.assertIsNone(consistency.claim_staff(hq, "NV-03", 1))


class SessionTests(unittest.TestCase):
    def test_session_survives_api_restart_and_logout_is_final(self):
        for login, validate, args in (
            (pos_auth.pos_login, pos_auth.validate_pos_session, ("NV-03", seed_data.DEMO_POS_STAFF_PASSWORD)),
            (pos_auth.admin_login, pos_auth.validate_admin_session, ("admin", seed_data.DEMO_ADMIN_PASSWORD)),
        ):
            token = login(*args)["token"]
            pos_auth.clear_pos_auth_state()  # Bộ nhớ trống như khi API vừa khởi động lại
            self.assertTrue(validate(token)["staff"]["id"])
            pos_auth.clear_pos_auth_state()
            self.assertTrue(pos_auth.revoke_session(token))
            pos_auth.clear_pos_auth_state()
            with self.assertRaises(service.ServiceError):
                validate(token)

    def test_only_a_hash_of_the_token_is_stored(self):
        token = pos_auth.pos_login("NV-03", seed_data.DEMO_POS_STAFF_PASSWORD)["token"]
        with connect_branch(1) as cn:
            rows = fetch_all(cn, "SELECT token_hash, payload::text AS payload FROM auth_sessions")
        self.assertTrue(rows)
        self.assertFalse(any(token in r["token_hash"] + r["payload"] for r in rows))
        pos_auth.revoke_session(token)


class LookupTests(unittest.TestCase):
    def plan(self, conn, sql, params):
        execute(conn, "SET LOCAL enable_seqscan = off")
        return "\n".join(next(iter(r.values())) for r in fetch_all(conn, "EXPLAIN " + sql, params))

    def test_phone_and_serial_lookups_can_use_indexes(self):
        with connect_hq() as hq:
            p = self.plan(hq, f"SELECT * FROM customers WHERE {bootstrap.PHONE_NORM_SQL} = %s AND {bootstrap.PHONE_NORM_VALID_SQL}", ("0908412889",))
        self.assertRegex(p, "customers_phone_digits")
        with connect_branch(1) as cn:
            self.assertIn("upper", self.plan(cn, "SELECT * FROM serials WHERE UPPER(serial_number) = %s", ("SN-X",)))
            self.assertIn("idx_shard_warranties_upper_sn", self.plan(cn, "SELECT * FROM warranties WHERE UPPER(serial_number) = %s", ("SN-X",)))

    def test_lookup_state_reads_only_related_rows(self):
        with connect_hq() as hq:
            ph = fetch_one(hq, "SELECT phone FROM customers WHERE customer_id = 'KH-001'")["phone"]
        st = lookup.lookup_state(ph)
        self.assertTrue(st["orders"])
        self.assertEqual({o["customerId"] for o in st["orders"]}, {"KH-001"})
        one = lookup.lookup_state(st["orders"][0]["id"].lower())
        self.assertIn(st["orders"][0]["id"], {o["id"] for o in one["orders"]})
        self.assertIsNone(lookup.lookup_state("tản nhiệt"))


class OutboxTests(unittest.TestCase):
    def test_long_outage_does_not_drop_media_events(self):
        with connect_hq() as hq:
            eid = fetch_one(
                hq,
                """
                INSERT INTO media_sync_outbox (event_type, sha256, payload, attempts)
                VALUES ('UNSTRUCTURED_RECORD_DELETE', %s, '{}'::jsonb, 9) RETURNING event_id
                """,
                ("0" * 64,),
            )["event_id"]
        try:
            with mock.patch.object(unstructured, "_apply_outbox_event", side_effect=ServerSelectionTimeoutError("mất liên lạc")):
                unstructured.process_media_outbox(limit=500)
            with connect_hq() as hq:
                self.assertNotEqual(fetch_one(hq, "SELECT status FROM media_sync_outbox WHERE event_id = %s", (eid,))["status"], "FAILED")
        finally:
            with connect_hq_admin() as hq:
                execute(hq, "DELETE FROM media_sync_outbox WHERE event_id = %s", (eid,))


class UpgradeTests(unittest.TestCase):
    def test_machines_starting_together_do_not_collide(self):
        with connect_hq_admin() as hq:
            execute(hq, "DROP SEQUENCE IF EXISTS seq_lab_probe")
        make = "CREATE SEQUENCE IF NOT EXISTS seq_lab_probe; SELECT pg_sleep(0.3)"

        def one(_):
            with bootstrap._single_bootstrap({"pg-hq"}), connect_hq_admin() as hq:
                execute(hq, make)
            return True

        try:
            with ThreadPoolExecutor(4) as pool:
                self.assertEqual(list(pool.map(one, range(4))), [True] * 4)
        finally:
            with connect_hq_admin() as hq:
                execute(hq, "DROP SEQUENCE IF EXISTS seq_lab_probe")

    def test_branch_without_any_seller_gets_one(self):
        with connect_branch_admin(1) as cn:
            execute(cn, "DELETE FROM staff WHERE branch_id = 1 AND rbac_role = 'sales' AND staff_id = 'NV-03'")
            others = fetch_one(cn, "SELECT COUNT(*) AS c FROM staff WHERE branch_id = 1 AND rbac_role = 'sales'")["c"]
            bootstrap._ensure_branch_seller(cn, 1, "HCM01")
            row = fetch_one(cn, "SELECT rbac_role FROM staff WHERE branch_id = 1 AND staff_id = 'NV-03'")
            if others:
                cn.rollback()
                self.skipTest("Chi nhánh đang có nhân viên bán hàng khác")
            self.assertEqual(row["rbac_role"], "sales")


if __name__ == "__main__":
    unittest.main(verbosity=2)
