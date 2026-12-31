#!/usr/bin/env python3
"""
Integration & Failure-Injection Tests for Resilient Two-Step Stock Transfers (Item B).

Runs against the REAL running PostgreSQL cluster (`pg-hq`, `pg-cn1`, `pg-cn2`) using
real `bootstrap.bootstrap_cluster`, `connect_hq`, and `connect_branch` (no fake cursors
or fake connections). Network drops are simulated by patching `service.connect_hq` /
`service.connect_branch` to delegate to the real connection functions while raising
`psycopg2.OperationalError` at a chosen step.

Covers:
  1. Real PostgreSQL schema, CHECK/PK/UNIQUE constraints, stored procedures
     (`sp_dieu_chuyen_kho`, `sp_xuat_kho_ban_hang`), and least-privilege app grants.
  2. Request step: HQ disconnect (503, zero row, untouched stock) & `client_request_id`
     idempotency.
  3. Happy path request -> dispatch -> receive, real stock & serial movement across both
     shards, insufficient-stock rollback, branch RBAC (403), and the 409 contract when
     calling normal dispatch/receive/cancel endpoints again on a finished transfer
     (while `/retry` stays idempotent).
  4. Dispatch step: HQ disconnect after source shard commits -> visibly stuck in
     `'Đang xuất kho'`, retry recovers with zero double debit.
  5. Receive step (RISKIEST): HQ disconnect after destination shard commits -> visibly
     stuck in `'Đang nhập kho'` (`dest_credited=FALSE`), retry recovers with ZERO
     duplicated stock and exact chain stock conservation.
  6. Receive step when destination branch is offline -> visibly stuck with plain
     Vietnamese message, cancel blocked (409), auto-reconciles when reconnected.
  7. Receive step when source branch is offline -> credits destination once (partial
     stuck), finishes serial cleanup on retry without crediting destination twice.
  8. Cancel step: pending cancel + double-cancel 409, undebited stuck dispatch cancel
     (zero phantom stock), and debited stuck dispatch cancel with HQ drop mid-cancel
     (zero double refund on retry).

Run:
    python -m unittest tests/test_transfer_resilience.py -v
"""

from contextlib import contextmanager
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

from backend import bootstrap, main, service  # noqa: E402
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

TEST_SKU = "COOL-TR-PA120"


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


def _get_stock(branch_id: int, sku: str = TEST_SKU) -> int:
    with connect_branch(branch_id) as cn:
        row = fetch_one(
            cn,
            "SELECT qty FROM branch_inventory WHERE branch_id = %s AND sku = %s",
            (branch_id, sku),
        )
        return int(row["qty"]) if row else 0


def _get_total_stock(sku: str = TEST_SKU) -> int:
    return sum(_get_stock(node.branch_id, sku) for node in BRANCH_NODES)


def _get_serial_status(branch_id: int, serial_number: str):
    with connect_branch(branch_id) as cn:
        row = fetch_one(
            cn,
            "SELECT status FROM serials WHERE branch_id = %s AND serial_number = %s",
            (branch_id, serial_number),
        )
        return row["status"] if row else None


def _get_hq_transfer(transfer_id: str):
    with connect_hq() as hq:
        return fetch_one(hq, "SELECT * FROM transfers WHERE transfer_id = %s", (transfer_id,))


def _get_branch_ops(branch_id: int, transfer_id: str):
    with connect_branch(branch_id) as cn:
        rows = fetch_all(
            cn,
            """
            SELECT op_type
            FROM branch_transfer_ops
            WHERE branch_id = %s AND transfer_id = %s
            ORDER BY op_type ASC
            """,
            (branch_id, transfer_id),
        )
        return [r["op_type"] for r in rows]


@contextmanager
def _fail_hq_on_call(fail_call_index: int, message: str = "simulated network drop to pg-hq"):
    """
    Patch `service.connect_hq` so calls use the real PostgreSQL `connect_hq`,
    except the Nth call (1-based) raises `psycopg2.OperationalError`.
    """
    calls = {"n": 0}

    @contextmanager
    def _wrapped(autocommit: bool = False):
        calls["n"] += 1
        if calls["n"] == fail_call_index:
            raise psycopg2.OperationalError(message)
        with connect_hq(autocommit=autocommit) as conn:
            yield conn

    with patch.object(service, "connect_hq", side_effect=_wrapped):
        yield calls


@contextmanager
def _fail_branch_for(offline_branch_ids, message: str = "simulated branch shard unreachable"):
    """
    Patch `service.connect_branch` so calls targeting any branch in `offline_branch_ids`
    raise `psycopg2.OperationalError`, while all other branches use the real shard connection.
    """
    offline = {int(b) for b in offline_branch_ids}

    @contextmanager
    def _wrapped(branch_id: int, autocommit: bool = False):
        bid = int(branch_id)
        if bid in offline:
            raise psycopg2.OperationalError(f"{message} (CN{bid})")
        with connect_branch(bid, autocommit=autocommit) as conn:
            yield conn

    with patch.object(service, "connect_branch", side_effect=_wrapped):
        yield


class TestTwoStepStockTransferResilience(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=False)
        main._cluster_ready.set()

    def setUp(self):
        self.tag = uuid.uuid4().hex[:6].upper()
        self.created_transfer_ids = []
        self.created_serials = []
        self.orig_stock = {
            1: _get_stock(1, TEST_SKU),
            2: _get_stock(2, TEST_SKU),
        }
        self.orig_total = self.orig_stock[1] + self.orig_stock[2]
        self.assertGreaterEqual(
            self.orig_stock[1],
            5,
            f"Expected at least 5 units of {TEST_SKU} on HCM01 (CN1) before test",
        )

    def tearDown(self):
        # Discover any transfer created with this test's client_request_id prefix too
        all_tids = set(self.created_transfer_ids)
        try:
            with connect_hq_admin() as hq_adm:
                extra = fetch_all(
                    hq_adm,
                    "SELECT transfer_id FROM transfers WHERE client_request_id LIKE %s",
                    (f"trtest-{self.tag}-%",),
                )
                for r in extra:
                    all_tids.add(r["transfer_id"])
                tid_list = sorted(all_tids)
                if tid_list:
                    execute(hq_adm, "DELETE FROM transfers WHERE transfer_id = ANY(%s)", (tid_list,))
                    execute(
                        hq_adm,
                        "DELETE FROM hq_audit_logs WHERE target_table = 'transfers' AND entity_id = ANY(%s)",
                        (tid_list,),
                    )
        finally:
            tid_list = sorted(all_tids)
            sn_list = list(self.created_serials)
            for bid in (1, 2):
                with connect_branch_admin(bid) as cn_adm:
                    if tid_list:
                        execute(
                            cn_adm,
                            "DELETE FROM branch_transfer_ops WHERE branch_id = %s AND transfer_id = ANY(%s)",
                            (bid, tid_list),
                        )
                        execute(
                            cn_adm,
                            """
                            DELETE FROM shard_audit_logs
                            WHERE branch_id = %s
                              AND (detail->>'transfer_id' = ANY(%s) OR detail->>'order_id' = ANY(%s))
                            """,
                            (bid, tid_list, tid_list),
                        )
                    if sn_list:
                        execute(
                            cn_adm,
                            "DELETE FROM serials WHERE branch_id = %s AND serial_number = ANY(%s)",
                            (bid, sn_list),
                        )
                        execute(
                            cn_adm,
                            "DELETE FROM shard_audit_logs WHERE branch_id = %s AND target_table = 'serials' AND entity_id = ANY(%s)",
                            (bid, sn_list),
                        )
                    execute(
                        cn_adm,
                        "UPDATE branch_inventory SET qty = %s WHERE branch_id = %s AND sku = %s",
                        (self.orig_stock[bid], bid, TEST_SKU),
                    )
            main._invalidate_bridge_cache()

    def _seed_test_serials(self, branch_id: int, count: int):
        """
        Insert lexicographically early test serials (`SN-000-TR-...`) on `branch_id` so
        `_apply_shard_dispatch` (`ORDER BY serial_number ASC`) deterministically picks them.
        """
        serials = [f"SN-000-TR-{self.tag}-{i:02d}" for i in range(1, count + 1)]
        with connect_branch(branch_id) as cn:
            for sn in serials:
                execute(
                    cn,
                    """
                    INSERT INTO serials (branch_id, serial_number, sku, status, purchase_id, order_id)
                    VALUES (%s, %s, %s, 'TrongKho', NULL, NULL)
                    """,
                    (branch_id, sn, TEST_SKU),
                )
        self.created_serials.extend(serials)
        return serials

    def _create_pending_transfer(self, qty: int, suffix: str = "req", from_branch: str = "HCM01", to_branch: str = "HN01"):
        req_id = f"trtest-{self.tag}-{suffix}"
        res = service.create_stock_transfer(
            from_branch=from_branch,
            to_branch=to_branch,
            sku=TEST_SKU,
            qty=qty,
            init_status="Chờ duyệt",
            actor_branch=to_branch,
            note=f"Resilience test {self.tag} ({suffix})",
            client_request_id=req_id,
        )
        tid = res["transfer"]["id"]
        self.created_transfer_ids.append(tid)
        return res, tid, req_id

    # ------------------------------------------------------------------
    # 1. Real schema, constraints, stored procedures & least-privilege grants
    # ------------------------------------------------------------------
    def test_schema_constraints_procedures_and_least_privilege_grants(self):
        # 1a. Verify real columns on pg-hq.transfers and branch shards' branch_transfer_ops
        with connect_hq() as hq:
            for col in (
                "transfer_id",
                "from_branch_id",
                "to_branch_id",
                "sku",
                "qty",
                "status",
                "client_request_id",
                "source_debited",
                "dest_credited",
                "source_cleaned",
                "last_error",
                "stuck_since",
                "retry_count",
            ):
                self.assertTrue(_column_exists(hq, "transfers", col), f"pg-hq transfers missing `{col}`")
            self.assertFalse(_column_exists(hq, "transfers", "dispatched_serials"), "pg-hq transfers should not store serial list in one cell")
            for col in ("transfer_id", "serial_number", "sku", "purchase_id"):
                self.assertTrue(_column_exists(hq, "transfer_serials", col), f"pg-hq transfer_serials missing `{col}`")

        for node in BRANCH_NODES:
            with connect_branch(node.branch_id) as cn:
                for col in ("branch_id", "transfer_id", "op_type", "sku", "qty"):
                    self.assertTrue(
                        _column_exists(cn, "branch_transfer_ops", col),
                        f"{node.service} branch_transfer_ops missing `{col}`",
                    )
                self.assertFalse(_column_exists(cn, "branch_transfer_ops", "serials_json"))
                for col in ("branch_id", "transfer_id", "op_type", "serial_number", "sku", "purchase_id"):
                    self.assertTrue(
                        _column_exists(cn, "branch_transfer_op_serials", col),
                        f"{node.service} branch_transfer_op_serials missing `{col}`",
                    )

        # 1b. HQ least-privilege grants, CHECK/UNIQUE constraints, and sp_dieu_chuyen_kho guards
        hq_conn = psycopg2.connect(**get_hq_dsn())
        try:
            with hq_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM transfers")
                self.assertGreaterEqual(cur.fetchone()[0], 0)

                # App role must NOT be able to DELETE transfers
                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM transfers WHERE transfer_id = '__nonexistent__'")
                hq_conn.rollback()

                # CHECK (qty > 0) on transfers
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, status)
                        VALUES (%s, 1, 2, %s, 0, 'Chờ duyệt')
                        """,
                        (f"DC-CHK0-{self.tag}", TEST_SKU),
                    )
                hq_conn.rollback()

                # Stored procedure sp_dieu_chuyen_kho rejects same branch and qty <= 0
                with self.assertRaises(psycopg2.Error):
                    cur.execute(
                        "CALL sp_dieu_chuyen_kho(%s, 1, 1, %s, 1, 'now', 'Chờ duyệt')",
                        (f"DC-SP1-{self.tag}", TEST_SKU),
                    )
                hq_conn.rollback()

                with self.assertRaises(psycopg2.Error):
                    cur.execute(
                        "CALL sp_dieu_chuyen_kho(%s, 1, 2, %s, 0, 'now', 'Chờ duyệt')",
                        (f"DC-SP2-{self.tag}", TEST_SKU),
                    )
                hq_conn.rollback()

                # Partial UNIQUE index idx_transfers_client_req_id blocks duplicate client_request_id
                dup_req = f"trtest-uniq-{self.tag}"
                cur.execute(
                    """
                    INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, status, client_request_id)
                    VALUES (%s, 1, 2, %s, 1, 'Chờ duyệt', %s)
                    """,
                    (f"DC-UNIQ1-{self.tag}", TEST_SKU, dup_req),
                )
                with self.assertRaises(pg_errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO transfers (transfer_id, from_branch_id, to_branch_id, sku, qty, status, client_request_id)
                        VALUES (%s, 1, 2, %s, 1, 'Chờ duyệt', %s)
                        """,
                        (f"DC-UNIQ2-{self.tag}", TEST_SKU, dup_req),
                    )
                hq_conn.rollback()
        finally:
            hq_conn.close()

        # 1c. Shard least-privilege grants & CHECK/PK constraints on branch_transfer_ops
        cn_conn = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM branch_transfer_ops")
                self.assertGreaterEqual(cur.fetchone()[0], 0)

                # App role must NOT be able to DELETE idempotency ledger rows
                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM branch_transfer_ops WHERE transfer_id = '__nonexistent__'")
                cn_conn.rollback()

                # Shard CHECK (branch_id = 1) rejects wrong branch_id
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
                        VALUES (2, %s, 'DISPATCH', %s, 1)
                        """,
                        (f"DC-WRONG-B-{self.tag}", TEST_SKU),
                    )
                cn_conn.rollback()

                # CHECK op_type rejects unknown op_type
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
                        VALUES (1, %s, 'INVALID_OP', %s, 1)
                        """,
                        (f"DC-BAD-OP-{self.tag}", TEST_SKU),
                    )
                cn_conn.rollback()

                # CHECK qty > 0 rejects qty = 0
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
                        VALUES (1, %s, 'RECEIVE', %s, 0)
                        """,
                        (f"DC-QTY0-{self.tag}", TEST_SKU),
                    )
                cn_conn.rollback()

                # PRIMARY KEY (branch_id, transfer_id, op_type) enforces exactly-once per op
                pk_tid = f"DC-PK-{self.tag}"
                cur.execute(
                    """
                    INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
                    VALUES (1, %s, 'RECEIVE', %s, 1)
                    """,
                    (pk_tid, TEST_SKU),
                )
                with self.assertRaises(pg_errors.UniqueViolation):
                    cur.execute(
                        """
                        INSERT INTO branch_transfer_ops (branch_id, transfer_id, op_type, sku, qty)
                        VALUES (1, %s, 'RECEIVE', %s, 1)
                        """,
                        (pk_tid, TEST_SKU),
                    )
                cn_conn.rollback()
        finally:
            cn_conn.close()

    # ------------------------------------------------------------------
    # 2. Request step: HQ network drop + client_request_id idempotency
    # ------------------------------------------------------------------
    def test_request_step_hq_disconnect_and_idempotency(self):
        req_id = f"trtest-{self.tag}-req-drop"

        # HQ loses connection during create_stock_transfer -> 503, zero rows, untouched stock
        with _fail_hq_on_call(1, "simulated pg-hq unreachable during request"):
            with self.assertRaises(service.ServiceError) as ctx:
                service.create_stock_transfer(
                    from_branch="HCM01",
                    to_branch="HN01",
                    sku=TEST_SKU,
                    qty=2,
                    init_status="Chờ duyệt",
                    actor_branch="HN01",
                    client_request_id=req_id,
                )
        self.assertEqual(ctx.exception.status_code, 503)
        with connect_hq() as hq:
            row = fetch_one(hq, "SELECT 1 AS ok FROM transfers WHERE client_request_id = %s", (req_id,))
            self.assertIsNone(row)
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_stock(2), self.orig_stock[2])

        # Retry after HQ reconnects -> creates once; second identical request returns idempotent=True
        r1 = service.create_stock_transfer(
            from_branch="HCM01",
            to_branch="HN01",
            sku=TEST_SKU,
            qty=2,
            init_status="Chờ duyệt",
            actor_branch="HN01",
            client_request_id=req_id,
        )
        tid = r1["transfer"]["id"]
        self.created_transfer_ids.append(tid)
        self.assertFalse(r1["idempotent"])
        self.assertEqual(r1["transfer"]["status"], "Chờ duyệt")
        self.assertFalse(r1["transfer"]["isStuck"])

        r2 = service.create_stock_transfer(
            from_branch="HCM01",
            to_branch="HN01",
            sku=TEST_SKU,
            qty=2,
            init_status="Chờ duyệt",
            actor_branch="HN01",
            client_request_id=req_id,
        )
        self.assertTrue(r2["idempotent"])
        self.assertEqual(r2["transfer"]["id"], tid)

        with connect_hq() as hq:
            cnt = int(
                fetch_one(hq, "SELECT COUNT(*) AS c FROM transfers WHERE client_request_id = %s", (req_id,))["c"]
            )
            self.assertEqual(cnt, 1)
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_stock(2), self.orig_stock[2])

    # ------------------------------------------------------------------
    # 3. Happy path, insufficient-stock rollback, RBAC, and finished-transfer 409 contract
    # ------------------------------------------------------------------
    def test_happy_path_two_step_and_finished_transfer_409_contract(self):
        sns = self._seed_test_serials(1, 2)
        hcm_pos = {"staff": {"id": "NV-02", "branch": "HCM01"}}
        hn_pos = {"staff": {"id": "NV-06", "branch": "HN01"}}

        # 3a. Insufficient stock on real shard triggers sp_xuat_kho_ban_hang -> 409 & clean revert to 'Chờ duyệt'
        _, tid_over, _ = self._create_pending_transfer(qty=self.orig_stock[1] + 50, suffix="over")
        with self.assertRaises(service.ServiceError) as over_ctx:
            service.dispatch_stock_transfer(tid_over, actor_branch="HCM01")
        self.assertEqual(over_ctx.exception.status_code, 409)
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_branch_ops(1, tid_over), [])
        over_row = _get_hq_transfer(tid_over)
        self.assertEqual(over_row["status"], "Chờ duyệt")
        self.assertFalse(bool(over_row["source_debited"]))

        # 3b. Request -> Dispatch -> Receive happy path on real cluster
        _, tid, _ = self._create_pending_transfer(qty=2, suffix="happy")
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_stock(2), self.orig_stock[2])

        # Receiver (HN01) cannot dispatch HCM01's stock
        with self.assertRaises(service.ServiceError) as bad_disp:
            service.dispatch_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(bad_disp.exception.status_code, 403)

        # Sender (HCM01) dispatches -> deducts real CN1 stock & marks serials DangChuyen
        disp = service.dispatch_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(disp["transfer"]["status"], "Đang vận chuyển")
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2])
        self.assertEqual(_get_serial_status(1, sns[0]), "DangChuyen")
        self.assertEqual(_get_serial_status(1, sns[1]), "DangChuyen")
        self.assertEqual(_get_branch_ops(1, tid), ["DISPATCH"])

        # Normal dispatch endpoint called again on already-dispatched transfer MUST return 409 (no second debit)
        with self.assertRaises(HTTPException) as dup_disp_http:
            main.api_pos_dispatch_transfer(transfer_id=tid, session=hcm_pos)
        self.assertEqual(dup_disp_http.exception.status_code, 409)
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)

        # /retry endpoint on already-dispatched transfer stays idempotent (200, no second debit)
        retry_disp = main.api_pos_retry_transfer(transfer_id=tid, session=hcm_pos)
        self.assertTrue(retry_disp["ok"])
        self.assertTrue(retry_disp["idempotent"])
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)

        # Sender (HCM01) cannot confirm receipt for HN01
        with self.assertRaises(service.ServiceError) as bad_recv:
            service.receive_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(bad_recv.exception.status_code, 403)

        # Receiver (HN01) confirms receipt -> credits CN2, detaches CN1 serials, conserves chain stock
        recv = service.receive_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(recv["transfer"]["status"], "Đã nhập kho")
        self.assertFalse(recv["transfer"]["isStuck"])
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)
        self.assertIsNone(_get_serial_status(1, sns[0]))
        self.assertIsNone(_get_serial_status(1, sns[1]))
        self.assertEqual(_get_serial_status(2, sns[0]), "TrongKho")
        self.assertEqual(_get_serial_status(2, sns[1]), "TrongKho")
        self.assertEqual(_get_branch_ops(1, tid), ["DETACH_SERIALS", "DISPATCH"])
        self.assertEqual(_get_branch_ops(2, tid), ["RECEIVE"])

        # Normal receive endpoint called again on already-completed transfer MUST return 409 (no second credit)
        with self.assertRaises(HTTPException) as dup_recv_http:
            main.api_pos_receive_transfer(transfer_id=tid, session=hn_pos)
        self.assertEqual(dup_recv_http.exception.status_code, 409)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)

        # Normal cancel endpoint on completed transfer MUST return 409
        with self.assertRaises(HTTPException) as cancel_done_http:
            main.api_pos_cancel_transfer(transfer_id=tid, session=hn_pos)
        self.assertEqual(cancel_done_http.exception.status_code, 409)

        # /retry endpoint on already-completed transfer stays idempotent (200, no second credit)
        retry_done = main.api_pos_retry_transfer(transfer_id=tid, session=hn_pos)
        self.assertTrue(retry_done["ok"])
        self.assertTrue(retry_done["idempotent"])
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)

    # ------------------------------------------------------------------
    # 4. Dispatch step: HQ disconnect after source shard commits -> no double debit on retry
    # ------------------------------------------------------------------
    def test_dispatch_hq_disconnect_after_source_commit_no_double_debit_on_retry(self):
        sns = self._seed_test_serials(1, 2)
        _, tid, _ = self._create_pending_transfer(qty=2, suffix="disp-drop")

        # Call #1 to pg-hq writes 'Đang xuất kho'; CN1 commits stock debit + DISPATCH op;
        # Call #2 to pg-hq drops with OperationalError before 'Đang vận chuyển' is recorded.
        with _fail_hq_on_call(2, "simulated pg-hq drop after CN1 dispatch commit") as hq_calls:
            with self.assertRaises(service.ServiceError) as ctx:
                service.dispatch_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(hq_calls["n"], 2)

        # Real CN1 stock already deducted once; real pg-hq shows transfer visibly stuck
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2])
        self.assertEqual(_get_branch_ops(1, tid), ["DISPATCH"])
        stuck_row = _get_hq_transfer(tid)
        self.assertEqual(stuck_row["status"], "Đang xuất kho")
        self.assertFalse(bool(stuck_row["source_debited"]))
        stuck_list = service.get_stuck_transfers("HCM01")
        stuck_hit = next((t for t in stuck_list if t["id"] == tid), None)
        self.assertIsNotNone(stuck_hit)
        self.assertTrue(stuck_hit["isStuck"])
        self.assertEqual(stuck_hit["status"], "Đang xuất kho")

        # Network recovers: retry MUST advance to 'Đang vận chuyển' WITHOUT deducting CN1 again
        res_retry = service.retry_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(res_retry["transfer"]["status"], "Đang vận chuyển")
        self.assertFalse(res_retry["transfer"]["isStuck"])
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2, "Retry MUST NOT deduct CN1 stock twice")

        # Calling normal dispatch again on now-finished dispatch MUST return 409
        with self.assertRaises(service.ServiceError) as dup_disp:
            service.dispatch_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(dup_disp.exception.status_code, 409)
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)

        # Finish receive and verify real chain stock & serials across both shards
        service.receive_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)
        self.assertIsNone(_get_serial_status(1, sns[0]))
        self.assertEqual(_get_serial_status(2, sns[0]), "TrongKho")

    # ------------------------------------------------------------------
    # 5. RISKIEST TEST: Receive HQ disconnect after destination commits -> ZERO duplicated stock on retry
    # ------------------------------------------------------------------
    def test_receive_hq_disconnect_after_dest_commit_no_duplicated_stock_on_retry(self):
        """
        RISKIEST BEHAVIOUR TEST:
        Destination shard (pg-cn2 / HN01) commits stock credit (+3) and its `RECEIVE`
        row in `branch_transfer_ops`, then `pg-hq` loses the connection BEFORE HQ sets
        `dest_credited = TRUE` or `'Đã nhập kho'`. Retrying receive MUST NOT credit
        destination stock a second time.
        """
        sns = self._seed_test_serials(1, 3)
        _, tid, _ = self._create_pending_transfer(qty=3, suffix="recv-drop")
        service.dispatch_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 3)
        self.assertEqual(_get_stock(2), self.orig_stock[2])

        # Call #1 to pg-hq writes 'Đang nhập kho'; CN2 commits +3 stock + RECEIVE op;
        # Call #2 to pg-hq drops with OperationalError before dest_credited = TRUE is persisted.
        with _fail_hq_on_call(2, "simulated pg-hq drop after CN2 receive commit") as hq_calls:
            with self.assertRaises(service.ServiceError) as ctx:
                service.receive_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(hq_calls["n"], 2)

        # Real CN2 already has +3 stock, while real pg-hq still shows stuck 'Đang nhập kho' & dest_credited=FALSE
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 3)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 3)
        self.assertEqual(_get_branch_ops(2, tid), ["RECEIVE"])
        hq_stuck = _get_hq_transfer(tid)
        self.assertEqual(hq_stuck["status"], "Đang nhập kho")
        self.assertFalse(bool(hq_stuck["dest_credited"]))
        self.assertFalse(bool(hq_stuck["source_cleaned"]))
        stuck_ids = [t["id"] for t in service.get_stuck_transfers("HN01")]
        self.assertIn(tid, stuck_ids)

        # Network recovers: retry MUST complete cleanly with ZERO duplicated stock on CN2
        res_retry = service.retry_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(res_retry["transfer"]["status"], "Đã nhập kho")
        self.assertFalse(res_retry["transfer"]["isStuck"])
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 3)
        self.assertEqual(
            _get_stock(2),
            self.orig_stock[2] + 3,
            "Retry MUST NOT duplicate stock on destination shard pg-cn2!",
        )
        self.assertEqual(_get_total_stock(), self.orig_total, "Total stock across both shards must stay conserved")
        for sn in sns:
            self.assertIsNone(_get_serial_status(1, sn))
            self.assertEqual(_get_serial_status(2, sn), "TrongKho")
        self.assertNotIn(tid, [t["id"] for t in service.get_stuck_transfers()])

        # Normal receive on completed transfer MUST return 409 with no second credit; /retry stays idempotent
        with self.assertRaises(service.ServiceError) as dup_recv:
            service.receive_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(dup_recv.exception.status_code, 409)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 3)

        retry_again = service.retry_stock_transfer(tid, actor_branch="HN01")
        self.assertTrue(retry_again["idempotent"])
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 3)

    # ------------------------------------------------------------------
    # 6. Receive step when destination branch is offline -> stuck, cancel blocked, auto-reconcile
    # ------------------------------------------------------------------
    def test_receive_dest_branch_offline_stuck_and_auto_reconciles(self):
        self._seed_test_serials(1, 2)
        _, tid, _ = self._create_pending_transfer(qty=2, suffix="dst-off")
        service.dispatch_stock_transfer(tid, actor_branch="HCM01")

        # Receiving shard CN2 loses network before receive runs
        with _fail_branch_for([2], "simulated pg-cn2 offline during receive"):
            with self.assertRaises(service.ServiceError) as ctx:
                service.receive_stock_transfer(tid, actor_branch="HN01")
        self.assertEqual(ctx.exception.status_code, 503)

        stuck_hit = next((t for t in service.get_stuck_transfers("HN01") if t["id"] == tid), None)
        self.assertIsNotNone(stuck_hit)
        self.assertEqual(stuck_hit["status"], "Đang nhập kho")
        self.assertFalse(stuck_hit["destCredited"])
        self.assertIn("mất kết nối", stuck_hit["stuckReason"].lower())
        for tech_word in ("shard", "pg-cn", "pg-hq", "sql", "traceback", "outbox"):
            self.assertNotIn(tech_word, stuck_hit["stuckReason"].lower())

        # Once receive has started (even while stuck in 'Đang nhập kho'), cancel MUST be blocked (409)
        with self.assertRaises(service.ServiceError) as cancel_ctx:
            service.cancel_stock_transfer(tid, actor_branch=None)
        self.assertEqual(cancel_ctx.exception.status_code, 409)

        # CN2 reconnects -> background reconciler finishes the transfer automatically
        rec = service.reconcile_stuck_transfers()
        self.assertTrue(rec["ok"])
        self.assertGreaterEqual(rec["recovered"], 1)
        hq_done = _get_hq_transfer(tid)
        self.assertEqual(hq_done["status"], "Đã nhập kho")
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)
        self.assertNotIn(tid, [t["id"] for t in service.get_stuck_transfers()])

    # ------------------------------------------------------------------
    # 7. Receive step when source branch is offline -> partial credit once, cleanup on retry
    # ------------------------------------------------------------------
    def test_receive_source_branch_offline_credits_dest_once_and_cleans_up_on_retry(self):
        sns = self._seed_test_serials(1, 2)
        _, tid, _ = self._create_pending_transfer(qty=2, suffix="src-off")
        service.dispatch_stock_transfer(tid, actor_branch="HCM01")

        # Source shard CN1 loses network while goods arrive at CN2
        with _fail_branch_for([1], "simulated pg-cn1 offline during receive"):
            partial_res = service.receive_stock_transfer(tid, actor_branch="HN01")

        self.assertTrue(partial_res["ok"])
        self.assertTrue(partial_res["partial"])
        self.assertTrue(partial_res["stuck"])
        self.assertEqual(partial_res["transfer"]["status"], "Đang nhập kho")
        self.assertTrue(partial_res["transfer"]["destCredited"])
        self.assertFalse(partial_res["transfer"]["sourceCleaned"])

        # Real CN2 already has +2 stock & serials; real CN1 still holds DangChuyen serials until cleanup
        # (unless a live background reconciler in another process already detected real pg-cn1 online
        # and completed DETACH_SERIALS + finalized 'Đã nhập kho' right after partial_res returned).
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)
        hq_mid = _get_hq_transfer(tid)
        for sn in sns:
            self.assertEqual(_get_serial_status(2, sn), "TrongKho")
            if hq_mid["source_cleaned"]:
                self.assertEqual(hq_mid["status"], "Đã nhập kho")
                self.assertIsNone(_get_serial_status(1, sn))
            else:
                self.assertEqual(hq_mid["status"], "Đang nhập kho")
                self.assertEqual(_get_serial_status(1, sn), "DangChuyen")
        if hq_mid["source_cleaned"]:
            self.assertEqual(_get_branch_ops(1, tid), ["DETACH_SERIALS", "DISPATCH"])

        # CN1 reconnects -> retry finishes serial cleanup WITHOUT crediting CN2 a second time
        done_res = service.retry_stock_transfer(tid, actor_branch="HCM01")
        self.assertEqual(done_res["transfer"]["status"], "Đã nhập kho")
        self.assertFalse(done_res["transfer"]["isStuck"])
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_stock(2), self.orig_stock[2] + 2)
        self.assertEqual(_get_total_stock(), self.orig_total)
        self.assertEqual(_get_branch_ops(1, tid), ["DETACH_SERIALS", "DISPATCH"])
        self.assertEqual(_get_branch_ops(2, tid), ["RECEIVE"])
        for sn in sns:
            self.assertIsNone(_get_serial_status(1, sn))
            self.assertEqual(_get_serial_status(2, sn), "TrongKho")

    # ------------------------------------------------------------------
    # 8. Cancel step: pending cancel 409, undebited cancel (no phantom stock),
    #    debited cancel with HQ disconnect (no double refund)
    # ------------------------------------------------------------------
    def test_cancel_step_no_phantom_stock_no_double_refund_and_409_on_finished(self):
        hcm_pos = {"staff": {"id": "NV-02", "branch": "HCM01"}}

        # Case A: normal cancel of pending transfer -> 'Đã hủy', second normal cancel -> 409, /retry -> 200 idempotent
        _, tid_p, _ = self._create_pending_transfer(qty=1, suffix="can-pend")
        can_p = service.cancel_stock_transfer(tid_p, actor_branch="HCM01")
        self.assertEqual(can_p["transfer"]["status"], "Đã hủy")
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_stock(2), self.orig_stock[2])

        with self.assertRaises(HTTPException) as dup_can_http:
            main.api_pos_cancel_transfer(transfer_id=tid_p, session=hcm_pos)
        self.assertEqual(dup_can_http.exception.status_code, 409)

        retry_can_p = main.api_pos_retry_transfer(transfer_id=tid_p, session=hcm_pos)
        self.assertTrue(retry_can_p["ok"])
        self.assertTrue(retry_can_p["idempotent"])

        # Case B: CN1 offline BEFORE debit during dispatch -> cancelling MUST NOT add phantom stock
        _, tid_a, _ = self._create_pending_transfer(qty=2, suffix="can-undeb")
        with _fail_branch_for([1], "simulated pg-cn1 offline before debit"):
            with self.assertRaises(service.ServiceError) as err_a:
                service.dispatch_stock_transfer(tid_a, actor_branch="HCM01")
        self.assertEqual(err_a.exception.status_code, 503)
        self.assertEqual(_get_stock(1), self.orig_stock[1])

        cancel_a = service.cancel_stock_transfer(tid_a, actor_branch="HCM01")
        self.assertEqual(cancel_a["transfer"]["status"], "Đã hủy")
        self.assertEqual(
            _get_stock(1),
            self.orig_stock[1],
            "Cancelling an undebited stuck dispatch MUST NOT create phantom stock on pg-cn1",
        )
        self.assertEqual(_get_branch_ops(1, tid_a), ["CANCEL_REFUND"])

        # Case C: CN1 DID commit debit, HQ dropped -> cancel refunds ONCE even if HQ drops mid-cancel
        sns = self._seed_test_serials(1, 2)
        _, tid_b, _ = self._create_pending_transfer(qty=2, suffix="can-deb")
        with _fail_hq_on_call(2, "simulated pg-hq drop after CN1 debit"):
            with self.assertRaises(service.ServiceError) as err_b1:
                service.dispatch_stock_transfer(tid_b, actor_branch="HCM01")
        self.assertEqual(err_b1.exception.status_code, 503)
        self.assertEqual(_get_stock(1), self.orig_stock[1] - 2)
        self.assertEqual(_get_serial_status(1, sns[0]), "DangChuyen")

        # Cancel also hits a pg-hq disconnect on call #2 (right after CN1 refunded +2 & logged CANCEL_REFUND)
        with _fail_hq_on_call(2, "simulated pg-hq drop after CN1 cancel refund") as can_calls:
            with self.assertRaises(service.ServiceError) as err_b2:
                service.cancel_stock_transfer(tid_b, actor_branch="HCM01")
        self.assertEqual(err_b2.exception.status_code, 503)
        self.assertEqual(can_calls["n"], 2)
        self.assertEqual(_get_stock(1), self.orig_stock[1])
        self.assertEqual(_get_hq_transfer(tid_b)["status"], "Đang hủy")
        self.assertIn(tid_b, [t["id"] for t in service.get_stuck_transfers("HCM01")])

        # Retrying cancel MUST NOT refund CN1 a second time (must stay orig_stock[1], not +2)
        cancel_b = service.retry_stock_transfer(tid_b, actor_branch="HCM01")
        self.assertEqual(cancel_b["transfer"]["status"], "Đã hủy")
        self.assertFalse(cancel_b["transfer"]["isStuck"])
        self.assertEqual(_get_stock(1), self.orig_stock[1], "Retrying cancel MUST NOT double-refund CN1 stock")
        self.assertEqual(_get_stock(2), self.orig_stock[2])
        self.assertEqual(_get_total_stock(), self.orig_total)
        self.assertEqual(_get_serial_status(1, sns[0]), "TrongKho")
        self.assertEqual(_get_serial_status(1, sns[1]), "TrongKho")

        # Calling normal cancel again on already-cancelled transfer MUST return 409 with no extra refund
        with self.assertRaises(service.ServiceError) as dup_can_b:
            service.cancel_stock_transfer(tid_b, actor_branch="HCM01")
        self.assertEqual(dup_can_b.exception.status_code, 409)
        self.assertEqual(_get_stock(1), self.orig_stock[1])


if __name__ == "__main__":
    unittest.main()
