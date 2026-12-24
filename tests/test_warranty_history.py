#!/usr/bin/env python3
"""
Integration & Safety Tests for Schema Normalisation Item 3 (`warranties.service_log` -> `warranty_history`)
and High-Risk Permission & Replication Invariants (idempotent migration with verification gates,
HQ FDW partition pruning, HQ read-only replica fallback, least-privilege append-only DB grants,
API response shape compatibility, ON DELETE CASCADE, and strict cross-branch / RBAC permissions).

Uses Python stdlib `unittest` + existing project dependencies (`psycopg2`, `fastapi`).
Run with:
    python -m unittest tests/test_warranty_history.py -v
"""

import json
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
    CODE_TO_BRANCH_ID,
    get_branch_admin_dsn,
    get_branch_dsn,
    get_hq_dsn,
)
from backend.db import (  # noqa: E402
    connect_branch,
    connect_branch_admin,
    connect_hq,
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


def _simulate_unmigrated_warranties(conn, branch_id: int) -> None:
    """
    Re-introduce legacy `warranties.service_log` inside an isolated uncommitted
    transaction and backfill existing normalized `warranty_history` rows into it
    so `migrate_warranty_history_shard` can be verified cleanly without modifying
    committed data.
    """
    execute(
        conn,
        "ALTER TABLE warranties ADD COLUMN service_log JSONB NOT NULL DEFAULT '[]'::jsonb",
    )
    execute(
        conn,
        """
        UPDATE warranties w
        SET service_log = COALESCE(
            (
                SELECT jsonb_agg(
                    jsonb_strip_nulls(
                        jsonb_build_object(
                            'service_id', wh.service_id,
                            'received_branch_id', wh.received_branch_id,
                            'status', wh.status,
                            'action', wh.action,
                            'actor', wh.actor,
                            'note', wh.note,
                            'diagnosis', wh.diagnosis,
                            'cost_charged', wh.cost_charged,
                            'logged_at', wh.logged_at,
                            'return_date', wh.return_date
                        )
                    )
                    ORDER BY wh.entry_seq ASC
                )
                FROM warranty_history wh
                WHERE wh.branch_id = w.branch_id
                  AND wh.warranty_id = w.warranty_id
            ),
            '[]'::jsonb
        )
        WHERE w.branch_id = %s
        """,
        (branch_id,),
    )


class TestWarrantyHistoryNormalisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=False)
        main._cluster_ready.set()

    # ------------------------------------------------------------------
    # 1. Migration: copy legacy JSONB service_log -> warranty_history, verify, drop, idempotency
    # ------------------------------------------------------------------
    def test_migration_copies_legacy_jsonb_verifies_and_is_idempotent(self):
        conn = psycopg2.connect(**get_branch_admin_dsn(1))
        conn.autocommit = False
        try:
            self.assertFalse(
                _column_exists(conn, "warranties", "service_log"),
                "Expected warranties.service_log to already be dropped after bootstrap",
            )

            _simulate_unmigrated_warranties(conn, 1)

            legacy_wid = f"RMA-MIG-OK-{uuid.uuid4().hex[:6].upper()}"
            legacy_log = [
                {
                    "service_id": "SRV-2026-001",
                    "received_branch_id": 1,
                    "received_date": "2026-11-12T10:00:00+07:00",
                    "technician": "Trần Quốc Toản",
                    "customer_complaint": "Màn hình bị sọc dọc khi chơi game nặng",
                    "diagnosis": "Lỗi cáp màn hình eDP do gập mở",
                    "actions_taken": [
                        {
                            "action": "REPLACE_PART",
                            "part_name": "Cáp tín hiệu eDP 165Hz",
                            "part_sku": "PART-EDP-G16",
                            "cost_charged": 150000,
                        }
                    ],
                    "status": "COMPLETED",
                    "return_date": "2026-11-12T16:00:00+07:00",
                },
                {
                    "status": "Đã trả khách",
                    "action": "HANDED_OVER",
                    "actor": "NV-04",
                    "note": "Khách kiểm tra máy và ký nhận",
                    "cost_charged": 0,
                    "logged_at": "12/11/2026",
                },
            ]
            execute(
                conn,
                """
                INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
                VALUES (1, %s, 'SN-NV4070S-8821', 'KH-001', 'Màn hình bị sọc dọc', '12/11/2026', 'Đã trả khách', %s::jsonb)
                """,
                (legacy_wid, json.dumps(legacy_log)),
            )

            res1 = bootstrap.migrate_warranty_history_shard(conn, 1)
            self.assertFalse(res1["alreadyMigrated"])
            self.assertTrue(res1["verified"])
            self.assertEqual(res1["mismatched"], 0)
            self.assertEqual(res1["unparseable"], 0)
            self.assertEqual(res1["copiedRows"], 2)
            self.assertTrue(res1["dropped"])
            self.assertFalse(_column_exists(conn, "warranties", "service_log"))

            migrated = fetch_all(
                conn,
                """
                SELECT entry_seq, service_id, received_branch_id, status, action, actor,
                       note, diagnosis, cost_charged, logged_at, return_date
                FROM warranty_history
                WHERE branch_id = 1 AND warranty_id = %s
                ORDER BY entry_seq ASC
                """,
                (legacy_wid,),
            )
            self.assertEqual(len(migrated), 2)

            e1 = migrated[0]
            self.assertEqual(int(e1["entry_seq"]), 1)
            self.assertEqual(e1["service_id"], "SRV-2026-001")
            self.assertEqual(int(e1["received_branch_id"]), 1)
            self.assertEqual(e1["status"], "COMPLETED")
            self.assertEqual(e1["action"], "REPLACE_PART: Cáp tín hiệu eDP 165Hz (PART-EDP-G16)")
            self.assertEqual(e1["actor"], "Trần Quốc Toản")
            self.assertEqual(e1["note"], "Màn hình bị sọc dọc khi chơi game nặng")
            self.assertEqual(e1["diagnosis"], "Lỗi cáp màn hình eDP do gập mở")
            self.assertEqual(int(float(e1["cost_charged"])), 150000)
            self.assertEqual(e1["logged_at"], "2026-11-12T10:00:00+07:00")
            self.assertEqual(e1["return_date"], "2026-11-12T16:00:00+07:00")

            e2 = migrated[1]
            self.assertEqual(int(e2["entry_seq"]), 2)
            self.assertEqual(e2["status"], "Đã trả khách")
            self.assertEqual(e2["action"], "HANDED_OVER")
            self.assertEqual(e2["actor"], "NV-04")
            self.assertEqual(e2["note"], "Khách kiểm tra máy và ký nhận")
            self.assertEqual(int(float(e2["cost_charged"])), 0)
            self.assertEqual(e2["logged_at"], "12/11/2026")

            # Re-running migration must be an idempotent no-op
            res2 = bootstrap.migrate_warranty_history_shard(conn, 1)
            self.assertTrue(res2["alreadyMigrated"])
            self.assertEqual(res2["copiedRows"], 0)
            self.assertFalse(res2["dropped"])

            after_rerun = fetch_all(
                conn,
                "SELECT entry_seq FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                (legacy_wid,),
            )
            self.assertEqual(len(after_rerun), 2)
        finally:
            conn.rollback()
            conn.close()

    # ------------------------------------------------------------------
    # 2. Migration safety gates: refuse to drop service_log on mismatch or unparseable JSONB
    # ------------------------------------------------------------------
    def test_migration_refuses_to_drop_column_on_verification_mismatch_and_unparseable(self):
        # Subcase A: conflicting row in warranty_history disagrees with legacy JSONB -> must NOT drop
        conn = psycopg2.connect(**get_branch_admin_dsn(1))
        conn.autocommit = False
        try:
            _simulate_unmigrated_warranties(conn, 1)
            wid_mis = f"RMA-MIG-MIS-{uuid.uuid4().hex[:6].upper()}"
            execute(
                conn,
                """
                INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
                VALUES (1, %s, 'SN-NV4070S-8821', 'KH-001', 'Mismatch test', '01/12/2026', 'Đang kiểm tra', %s::jsonb)
                """,
                (wid_mis, json.dumps([{"status": "Đang kiểm tra", "action": "RECEIVED", "note": "Expected note"}])),
            )
            execute(
                conn,
                """
                INSERT INTO warranty_history (branch_id, warranty_id, entry_seq, status, action, actor, note, logged_at)
                VALUES (1, %s, 1, 'Hoàn tất', 'TAMPERED', 'NV-01', 'Conflicting note', '01/12/2026')
                """,
                (wid_mis,),
            )

            res = bootstrap.migrate_warranty_history_shard(conn, 1)
            self.assertFalse(res["verified"])
            self.assertGreaterEqual(res["mismatched"], 1)
            self.assertFalse(res["dropped"])
            self.assertTrue(
                _column_exists(conn, "warranties", "service_log"),
                "Old service_log column must be preserved when copy verification fails",
            )
        finally:
            conn.rollback()
            conn.close()

        # Subcase B: malformed / unparseable legacy JSONB entries -> must NOT drop
        malformed_payloads = [
            json.dumps({"not": "an array"}),
            json.dumps([{}]),
            json.dumps([{"status": "Đang kiểm tra", "cost_charged": -100}]),
            json.dumps(["plain-string-entry"]),
        ]
        for bad_json in malformed_payloads:
            conn_bad = psycopg2.connect(**get_branch_admin_dsn(1))
            conn_bad.autocommit = False
            try:
                _simulate_unmigrated_warranties(conn_bad, 1)
                wid_bad = f"RMA-MIG-BAD-{uuid.uuid4().hex[:6].upper()}"
                execute(
                    conn_bad,
                    """
                    INSERT INTO warranties (branch_id, warranty_id, serial_number, customer_id, issue, received_date, status, service_log)
                    VALUES (1, %s, 'SN-NV4070S-8821', 'KH-001', 'Malformed test', '01/12/2026', 'Đang kiểm tra', %s::jsonb)
                    """,
                    (wid_bad, bad_json),
                )

                res_bad = bootstrap.migrate_warranty_history_shard(conn_bad, 1)
                self.assertFalse(res_bad["verified"], f"Expected verification failure for payload {bad_json}")
                self.assertGreaterEqual(res_bad["unparseable"], 1)
                self.assertFalse(res_bad["dropped"])
                self.assertTrue(
                    _column_exists(conn_bad, "warranties", "service_log"),
                    f"Old service_log column must be preserved for unparseable payload {bad_json}",
                )
            finally:
                conn_bad.rollback()
                conn_bad.close()

    # ------------------------------------------------------------------
    # 3. HQ FDW parent table, partition pruning, and HQ offline replica seed data
    # ------------------------------------------------------------------
    def test_hq_fdw_parent_partition_pruning_and_hq_replica_seed_data(self):
        with connect_hq() as hq:
            self.assertFalse(
                _column_exists(hq, "warranties", "service_log"),
                "HQ FDW parent `warranties` must no longer have `service_log` column",
            )

            plan_rows = fetch_all(
                hq,
                "EXPLAIN (COSTS OFF) SELECT warranty_id, entry_seq, status, action FROM warranty_history WHERE branch_id = 2",
            )
            plan_txt = "\n".join(next(iter(r.values())) for r in plan_rows)
            self.assertIn("Foreign Scan on warranty_history_cn2", plan_txt)
            self.assertNotIn("warranty_history_cn1", plan_txt)

            fdw_rows = fetch_all(
                hq,
                "SELECT branch_id, warranty_id, entry_seq, status, action, actor FROM warranty_history",
            )
            fdw_map = {
                (int(r["branch_id"]), r["warranty_id"], int(r["entry_seq"])): (r["status"], r["action"], r["actor"])
                for r in fdw_rows
            }

            replica_rows = fetch_all(
                hq,
                "SELECT branch_id, warranty_id, entry_seq, status, action, actor FROM hq_warranty_history",
            )
            replica_map = {
                (int(r["branch_id"]), r["warranty_id"], int(r["entry_seq"])): (r["status"], r["action"], r["actor"])
                for r in replica_rows
            }

            for h in seed_data.WARRANTY_HISTORY:
                bid = CODE_TO_BRANCH_ID[h["branch"]]
                key = (bid, h["warrantyId"], int(h["entrySeq"]))
                expected_tuple = (h["status"], h["action"], h["actor"])
                self.assertIn(key, fdw_map, f"Missing seeded warranty_history row {key} via HQ FDW")
                self.assertEqual(fdw_map[key], expected_tuple)
                self.assertIn(key, replica_map, f"Missing seeded hq_warranty_history replica row {key}")
                self.assertEqual(replica_map[key], expected_tuple)

    # ------------------------------------------------------------------
    # 4. Least-privilege DB grants & shard CHECK isolation
    # ------------------------------------------------------------------
    def test_least_privilege_grants_on_shard_hq_replica_and_fdw(self):
        # Shard app role: SELECT & INSERT allowed on warranty_history; UPDATE & DELETE denied (append-only)
        cn = psycopg2.connect(**get_branch_dsn(1))
        try:
            with cn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM warranty_history")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE warranty_history SET status = 'TAMPERED' WHERE warranty_id = '__nonexistent__'"
                    )
                cn.rollback()

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM warranty_history WHERE warranty_id = '__nonexistent__'")
                cn.rollback()

                # Shard CHECK constraint blocks wrong branch_id write
                with self.assertRaises(pg_errors.CheckViolation):
                    cur.execute(
                        """
                        INSERT INTO warranty_history (branch_id, warranty_id, entry_seq, status)
                        VALUES (2, 'RMA-WRONG-SHARD', 1, 'Đang kiểm tra')
                        """
                    )
                cn.rollback()
        finally:
            cn.close()

        # HQ app role: FDW parent warranty_history is SELECT-only; hq_warranty_history is SELECT + INSERT only
        hq = psycopg2.connect(**get_hq_dsn())
        try:
            with hq.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM warranty_history")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "INSERT INTO warranty_history (branch_id, warranty_id, entry_seq, status) "
                        "VALUES (1, '__deny__', 1, 'Đang kiểm tra')"
                    )
                hq.rollback()

                cur.execute("SELECT COUNT(*) FROM hq_warranty_history")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute(
                        "UPDATE hq_warranty_history SET status = 'TAMPERED' WHERE warranty_id = '__nonexistent__'"
                    )
                hq.rollback()

                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM hq_warranty_history WHERE warranty_id = '__nonexistent__'")
                hq.rollback()
        finally:
            hq.close()

    # ------------------------------------------------------------------
    # 5. End-to-end write/read paths, stored procedure, offline HQ fallback, cascade & API shape
    # ------------------------------------------------------------------
    def test_warranty_write_read_paths_sp_cascade_and_api_shape(self):
        wid = f"RMA-TEST-{uuid.uuid4().hex[:6].upper()}"
        serial_sn = "SN-NV4070S-8821"
        with connect_branch(1) as cn:
            orig_sn_status = (
                fetch_one(cn, "SELECT status FROM serials WHERE branch_id = 1 AND serial_number = %s", (serial_sn,)) or {}
            ).get("status")

        try:
            # 5a. Create warranty ticket -> writes warranties + initial warranty_history + HQ mirror
            created = service.create_warranty_ticket(
                branch="HCM01",
                serial=serial_sn,
                issue="Quạt kêu khi tải cao",
                customer_id="KH-001",
                warranty_id=wid,
                received_date="02/12/2026",
                status="Đang kiểm tra",
                actor="NV-04",
            )
            self.assertTrue(created["ok"])
            self.assertTrue(created["hqCopied"])
            # Preserve exact existing warranty response shape
            self.assertEqual(
                set(created["warranty"].keys()),
                {"id", "serial", "branch", "customerId", "issue", "receivedDate", "status", "photos"},
            )
            self.assertEqual(created["warranty"]["id"], wid)

            # 5b. Append service history entry with status transition
            added = service.add_warranty_history_entry(
                branch="HCM01",
                warranty_id=wid,
                status="Gửi hãng",
                action="SENT_TO_VENDOR",
                actor="NV-04",
                note="Chuyển TTBH ASUS kiểm tra quạt",
                diagnosis="Bạc đạn quạt số 1 rơ",
                cost_charged=250000,
                logged_at="03/12/2026",
                service_id=f"SRV-{wid}-02",
                update_ticket_status=True,
            )
            self.assertTrue(added["ok"])
            self.assertTrue(added["hqCopied"])
            self.assertEqual(added["entry"]["entrySeq"], 2)
            self.assertEqual(added["entry"]["status"], "Gửi hãng")
            self.assertEqual(added["entry"]["costCharged"], 250000)

            # 5c. Status change via sync_bridge_state appends entry_seq=3 (non-admin branch staff)
            hcm_tech_staff = {"id": "NV-04", "rbacRole": "tech", "branch": "HCM01"}
            sync_res = service.sync_bridge_state(
                {
                    "warranties": [
                        {
                            "id": wid,
                            "serial": serial_sn,
                            "branch": "HCM01",
                            "customerId": "KH-001",
                            "issue": "Quạt kêu khi tải cao",
                            "receivedDate": "02/12/2026",
                            "status": "Hoàn tất",
                        }
                    ]
                },
                session_staff=hcm_tech_staff,
                permissions={"warranty": True},
            )
            self.assertTrue(sync_res["ok"])

            # 5d. Live shard read + HQ FDW read + HQ offline-branch fallback read
            hist = service.get_warranty_history(wid, branch="HCM01")
            self.assertEqual([h["entrySeq"] for h in hist], [1, 2, 3])
            self.assertEqual([h["action"] for h in hist], ["RECEIVED", "SENT_TO_VENDOR", "STATUS_CHANGED"])
            self.assertEqual([h["status"] for h in hist], ["Đang kiểm tra", "Gửi hãng", "Hoàn tất"])
            self.assertEqual(hist[0]["actor"], "NV-04")
            self.assertEqual(hist[1]["costCharged"], 250000)
            self.assertEqual(hist[2]["actor"], "NV-04")

            with connect_hq() as hq:
                fdw_cnt = int(
                    fetch_one(
                        hq,
                        "SELECT COUNT(*) AS c FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                        (wid,),
                    )["c"]
                )
                self.assertEqual(fdw_cnt, 3)

            with patch("backend.service.connect_branch", side_effect=psycopg2.OperationalError("shard offline")):
                fallback_hist = service.get_warranty_history(wid, branch="HCM01")
            self.assertEqual([h["entrySeq"] for h in fallback_hist], [1, 2, 3])
            self.assertEqual([h["status"] for h in fallback_hist], ["Đang kiểm tra", "Gửi hãng", "Hoàn tất"])

            # 5e. Existing API shapes (get_bridge_state, get_branch_warranties, api_warranty_lookup) unchanged
            branch_ws = service.get_branch_warranties("HCM01")
            bw_hit = next((w for w in branch_ws if w["id"] == wid), None)
            self.assertIsNotNone(bw_hit)
            self.assertEqual(
                set(bw_hit.keys()),
                {"id", "serial", "branch", "customerId", "issue", "receivedDate", "status", "photos"},
            )
            self.assertEqual(bw_hit["status"], "Hoàn tất")

            bridge = service.get_bridge_state()
            br_hit = next((w for w in bridge["warranties"] if w["id"] == wid), None)
            self.assertIsNotNone(br_hit)
            self.assertEqual(
                set(br_hit.keys()),
                {"id", "serial", "branch", "customerId", "issue", "receivedDate", "status", "photos"},
            )

            main._invalidate_bridge_cache()
            lk = main.api_warranty_lookup(
                q=wid,
                session={
                    "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
                    "permissions": {"warranty": True},
                },
            )
            self.assertTrue(lk["ok"])
            lk_hit = next((t for t in lk["tickets"] if t["id"] == wid), None)
            self.assertIsNotNone(lk_hit)
            self.assertEqual(
                set(lk_hit.keys()),
                {"id", "serial", "branch", "issue", "status", "receivedDate", "customerName", "phone", "photos"},
            )

            # 5f. Stored procedure `sp_tiep_nhan_bao_hanh` works without service_log & records history
            sp_conn = psycopg2.connect(**get_branch_dsn(1))
            sp_conn.autocommit = False
            try:
                sp_wid = f"RMA-SP-{uuid.uuid4().hex[:6].upper()}"
                execute(
                    sp_conn,
                    "CALL sp_tiep_nhan_bao_hanh(%s, %s, %s, %s, %s, %s)",
                    (1, sp_wid, serial_sn, "KH-001", "SP RMA test", "04/12/2026"),
                )
                sp_hist = fetch_all(
                    sp_conn,
                    "SELECT entry_seq, action, status, note FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                    (sp_wid,),
                )
                self.assertEqual(len(sp_hist), 1)
                self.assertEqual((int(sp_hist[0]["entry_seq"]), sp_hist[0]["action"], sp_hist[0]["status"]), (1, "RECEIVED", "Đang kiểm tra"))
            finally:
                sp_conn.rollback()
                sp_conn.close()

            # 5g. Deleting ticket cascades cleanly on BOTH shard warranty_history AND HQ hq_warranty_history
            del_res = service.delete_warranty_ticket(wid, branch="HCM01")
            self.assertTrue(del_res["ok"])
            with connect_branch(1) as cn:
                rem_shard = fetch_one(
                    cn,
                    "SELECT 1 AS ok FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                    (wid,),
                )
                self.assertIsNone(rem_shard, "Deleting shard warranty must ON DELETE CASCADE warranty_history")
            with connect_hq() as hq:
                rem_hq = fetch_one(
                    hq,
                    "SELECT 1 AS ok FROM hq_warranty_history WHERE warranty_id = %s",
                    (wid,),
                )
                self.assertIsNone(rem_hq, "Deleting hq_warranties row must ON DELETE CASCADE hq_warranty_history")
            wid = None
        finally:
            if wid:
                try:
                    service.delete_warranty_ticket(wid, branch="HCM01")
                except Exception:
                    pass
            if orig_sn_status:
                with connect_branch_admin(1) as cn_adm:
                    execute(
                        cn_adm,
                        "UPDATE serials SET status = %s WHERE branch_id = 1 AND serial_number = %s",
                        (orig_sn_status, serial_sn),
                    )

    # ------------------------------------------------------------------
    # 6. Riskiest behaviour: strict RBAC & cross-branch permissions on warranty history
    # ------------------------------------------------------------------
    def test_risky_warranty_history_permissions_and_cross_branch_isolation(self):
        # RMA-2611-12 is a seeded HCM01 warranty ticket
        hcm_ticket_id = "RMA-2611-12"
        with connect_branch(1) as cn:
            before_count = int(
                fetch_one(
                    cn,
                    "SELECT COUNT(*) AS c FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                    (hcm_ticket_id,),
                )["c"]
            )

        # 6a. Staff WITHOUT `warranty` permission is refused (403) on both GET and POST history
        # Note: seeded roles `admin`, `sales`, and `tech` all have `warranty=True` in `rbac_perms`,
        # so use a role (`viewer`) that actually lacks the `warranty` permission.
        no_perm_session = {
            "staff": {"id": "NV-04", "rbacRole": "viewer", "branch": "HCM01"},
            "permissions": {"warranty": False},
        }
        with self.assertRaises(HTTPException) as ctx_get_noperm:
            main.api_admin_warranty_history_get(warranty_id=hcm_ticket_id, session=no_perm_session)
        self.assertEqual(ctx_get_noperm.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_post_noperm:
            main.api_admin_warranty_history_add(
                warranty_id=hcm_ticket_id,
                req=main.WarrantyHistoryCreateReq(branch="HCM01", note="Unauthorized log"),
                session=no_perm_session,
            )
        self.assertEqual(ctx_post_noperm.exception.status_code, 403)

        # 6b. HN01 staff WITH `warranty` permission is refused (403) reading or writing HCM01 history
        hn_admin_session = {
            "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
            "permissions": {"warranty": True},
        }
        with self.assertRaises(HTTPException) as ctx_get_cross:
            main.api_admin_warranty_history_get(warranty_id=hcm_ticket_id, session=hn_admin_session)
        self.assertEqual(ctx_get_cross.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_post_cross_spoof:
            main.api_admin_warranty_history_add(
                warranty_id=hcm_ticket_id,
                req=main.WarrantyHistoryCreateReq(branch="HCM01", note="Cross-branch spoofed write"),
                session=hn_admin_session,
            )
        self.assertEqual(ctx_post_cross_spoof.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_post_cross_own_branch:
            main.api_admin_warranty_history_add(
                warranty_id=hcm_ticket_id,
                req=main.WarrantyHistoryCreateReq(branch="HN01", note="Cross-branch write via own branch"),
                session=hn_admin_session,
            )
        self.assertEqual(ctx_post_cross_own_branch.exception.status_code, 403)

        # 6c. HN01 POS cashier is refused (403) reading HCM01 ticket history
        hn_pos_session = {"staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"}}
        with self.assertRaises(HTTPException) as ctx_pos_cross:
            main.api_pos_warranty_history_get(warranty_id=hcm_ticket_id, session=hn_pos_session)
        self.assertEqual(ctx_pos_cross.exception.status_code, 403)

        # 6d. Direct service call with wrong branch raises ServiceError(403)
        with self.assertRaises(service.ServiceError) as svc_err:
            service.add_warranty_history_entry(
                branch="HN01",
                warranty_id=hcm_ticket_id,
                note="Direct cross-branch write",
                actor="NV-06",
            )
        self.assertEqual(svc_err.exception.status_code, 403)

        # 6e. Same-branch staff (HCM01) and System Admin (ALL) succeed reading HCM01 history
        hcm_session = {
            "staff": {"id": "NV-04", "rbacRole": "tech", "branch": "HCM01"},
            "permissions": {"warranty": True},
        }
        own_res = main.api_admin_warranty_history_get(warranty_id=hcm_ticket_id, session=hcm_session)
        self.assertTrue(own_res["ok"])
        self.assertEqual(own_res["branch"], "HCM01")
        self.assertGreaterEqual(len(own_res["history"]), 1)

        # 6f. Verify zero unauthorized rows were appended to HCM01 warranty_history
        with connect_branch(1) as cn:
            after_count = int(
                fetch_one(
                    cn,
                    "SELECT COUNT(*) AS c FROM warranty_history WHERE branch_id = 1 AND warranty_id = %s",
                    (hcm_ticket_id,),
                )["c"]
            )
        self.assertEqual(after_count, before_count)


if __name__ == "__main__":
    unittest.main()
