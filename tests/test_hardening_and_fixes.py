#!/usr/bin/env python3
"""
Unit & API verification suite for all testing error fixes and limitation remediations:
1. Circuit Breaker (CLOSED -> OPEN -> fast-fail -> HALF_OPEN -> CLOSED)
2. Non-throwing /api/auth/session probe (returns 200 authenticated:false instead of browser 401)
3. POS role separation: technician (tech) vs sales staff (canSell/canTransferStock/canManageCustomers)
4. Strong seeded default passwords (no weak test passwords)
5. Docker empty env-var fallback resilience in backend/config.py
6. Normalized transfer_serials / branch_transfer_op_serials & removal of 2 redundant indexes in DDL
7. Accurate matchSources vs dataSources in unified_search
"""

import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from backend import bootstrap, config, db, main, pos_auth, seed_data, unstructured  # noqa: E402


class CircuitBreakerTests(unittest.TestCase):
    def setUp(self):
        db.reset_circuit_breakers()

    def tearDown(self):
        db.reset_circuit_breakers()

    def test_circuit_breaker_opens_fails_fast_and_recovers(self):
        cb = db.NodeCircuitBreaker("test-hq", failure_threshold=1, recovery_timeout=0.15)
        self.assertTrue(cb.allow_request())
        cb.record_failure("connection timed out")
        self.assertEqual(cb.status()["state"], "OPEN")

        # Immediate fail-fast while OPEN
        t0 = time.perf_counter()
        self.assertFalse(cb.allow_request())
        elapsed_ms = (time.perf_counter() - t0) * 1000
        self.assertLess(elapsed_ms, 5.0)

        # Wait for cooldown -> HALF_OPEN allows 1 probe, blocks concurrent second
        time.sleep(0.17)
        self.assertTrue(cb.allow_request())
        self.assertFalse(cb.allow_request())

        # Success closes circuit
        cb.record_success()
        self.assertEqual(cb.status()["state"], "CLOSED")
        self.assertTrue(cb.allow_request())


class ConfigAndSecurityDefaultsTests(unittest.TestCase):
    def test_empty_docker_env_vars_fall_back_safely(self):
        with mock.patch.dict(
            os.environ,
            {
                "PG_HOST_HQ": "",
                "PG_PORT_HQ": "",
                "PG_HOST_CN1": "",
                "PG_PORT_CN1": "",
            },
            clear=False,
        ):
            hq_dsn = config.get_hq_dsn()
            cn1_dsn = config.get_branch_dsn(1)
            self.assertTrue(hq_dsn["host"])
            self.assertGreater(hq_dsn["port"], 0)
            self.assertTrue(cn1_dsn["host"])
            self.assertGreater(cn1_dsn["port"], 0)

    def test_seed_passwords_are_not_weak_defaults(self):
        weak = {"123456", "admin123", "posdemo123", "password", "admin"}
        for pw in (
            seed_data.DEMO_ADMIN_PASSWORD,
            seed_data.DEMO_POS_STAFF_PASSWORD,
            seed_data.DEMO_CUSTOMER_PASSWORD,
        ):
            self.assertNotIn(pw.lower(), weak)
            self.assertGreaterEqual(len(pw), 10)

    def test_schema_drops_redundant_indexes_and_normalizes_transfers(self):
        self.assertIn("DROP INDEX IF EXISTS idx_media_sha256_hash", bootstrap.HQ_COORDINATOR_SQL)
        self.assertNotIn("CREATE INDEX IF NOT EXISTS idx_media_sha256_hash", bootstrap.HQ_COORDINATOR_SQL)
        self.assertIn("CREATE TABLE IF NOT EXISTS transfer_serials", bootstrap.HQ_COORDINATOR_SQL)
        self.assertIn("CREATE TABLE IF NOT EXISTS staff_registry", bootstrap.HQ_COORDINATOR_SQL)
        self.assertIn("CREATE TABLE IF NOT EXISTS serial_registry", bootstrap.HQ_COORDINATOR_SQL)
        self.assertIn("CREATE TABLE IF NOT EXISTS order_restock_journal", bootstrap.HQ_COORDINATOR_SQL)
        self.assertIn("uq_customers_phone_digits", bootstrap.GLOBAL_TABLES_SQL)
        self.assertIn("uq_suppliers_tax_code", bootstrap.GLOBAL_TABLES_SQL)

        shard_sql = bootstrap.shard_tables_sql(1)
        self.assertIn("DROP INDEX IF EXISTS idx_shard_order_build_photos_order", shard_sql)
        self.assertNotIn("CREATE INDEX IF NOT EXISTS idx_shard_order_build_photos_order", shard_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS branch_transfer_op_serials", shard_sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS branch_staff_accounts", shard_sql)
        self.assertIn("idx_shard_serials_upper_sn", shard_sql)
        self.assertIn("idx_shard_warranties_upper_sn", shard_sql)


class AuthSessionAndPosRoleTests(unittest.TestCase):
    def setUp(self):
        pos_auth.clear_pos_auth_state()
        self.client = TestClient(main.app)
        self.mock_users = {
            "nv-02": {
                "id": "NV-02",
                "name": "Nguyễn Gia Bảo",
                "email": "bao.nguyen@techtoyou.vn",
                "role": "Tư vấn Build PC",
                "rbacRole": "tech",
                "branch": "HCM01",
            },
            "nv-03": {
                "id": "NV-03",
                "name": "Lê Phương Linh",
                "email": "linh.le@techtoyou.vn",
                "role": "Tư vấn bán hàng",
                "rbacRole": "sales",
                "branch": "HCM01",
            },
        }
        self.role_perms = {
            "tech": {"inventory": True, "orders": False, "partners": False, "warranty": True},
            "sales": {"inventory": True, "orders": True, "partners": True, "warranty": True},
        }

        def fake_login(ident, pw):
            k = str(ident or "").strip().lower()
            if pw != "ValidPass@2026!" or k not in self.mock_users:
                return {"ok": False, "message": "Sai thông tin."}
            return {"ok": True, "staff": dict(self.mock_users[k])}

        self.patches = [
            mock.patch.object(main, "_ensure_ready", return_value=None),
            mock.patch.object(pos_auth, "staff_login", side_effect=fake_login),
            mock.patch.object(pos_auth, "_resolve_staff_lockout_key", side_effect=lambda raw, scope="staff": f"{scope}:{raw.lower()}"),
            mock.patch.object(pos_auth, "_refresh_staff_role", side_effect=lambda staff: dict(staff)),
            mock.patch.object(pos_auth, "get_role_permissions", side_effect=lambda r: dict(self.role_perms.get(r, {}))),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        pos_auth.clear_pos_auth_state()

    def test_auth_session_probe_returns_200_instead_of_401_when_unauthenticated(self):
        for kind in ("admin", "pos", "customer"):
            r = self.client.get(f"/api/auth/session?kind={kind}")
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertTrue(body["ok"])
            self.assertFalse(body["authenticated"])

        # Strict /me endpoints must still return 401
        self.assertEqual(self.client.get("/api/admin/me").status_code, 401)
        self.assertEqual(self.client.get("/api/pos/me").status_code, 401)
        self.assertEqual(self.client.get("/api/customer/me").status_code, 401)

    def test_pos_distinguishes_technician_from_sales_staff(self):
        r_tech = self.client.post("/api/pos/login", json={"identifier": "NV-02", "password": "ValidPass@2026!"})
        self.assertEqual(r_tech.status_code, 200)
        tech_body = r_tech.json()
        self.assertFalse(tech_body["posCapabilities"]["canSell"])
        self.assertTrue(tech_body["posCapabilities"]["canWarranty"])
        self.assertTrue(tech_body["posCapabilities"]["isTechnician"])

        tech_hdr = {"X-POS-Token": tech_body["token"]}
        # Tech is blocked (403) from creating POS orders, customers, or stock transfers
        r_ord = self.client.post(
            "/api/pos/orders",
            json={"items": [{"sku": "GPU-NV4070S", "qty": 1}], "paymentMethod": "Tiền mặt"},
            headers=tech_hdr,
        )
        self.assertEqual(r_ord.status_code, 403)

        r_cust = self.client.post(
            "/api/pos/customers",
            json={"name": "Test", "phone": "0909123456"},
            headers=tech_hdr,
        )
        self.assertEqual(r_cust.status_code, 403)

        r_tr = self.client.post(
            "/api/pos/transfers",
            json={"from": "HN01", "sku": "GPU-NV4070S", "qty": 1},
            headers=tech_hdr,
        )
        self.assertEqual(r_tr.status_code, 403)

        # Sales staff has full POS selling capability
        r_sales = self.client.post("/api/pos/login", json={"identifier": "NV-03", "password": "ValidPass@2026!"})
        self.assertEqual(r_sales.status_code, 200)
        sales_body = r_sales.json()
        self.assertTrue(sales_body["posCapabilities"]["canSell"])
        self.assertTrue(sales_body["posCapabilities"]["canManageCustomers"])
        self.assertTrue(sales_body["posCapabilities"]["canTransferStock"])
        self.assertFalse(sales_body["posCapabilities"]["isTechnician"])


class UnifiedSearchSourceLabelTests(unittest.TestCase):
    def test_empty_query_does_not_claim_mongodb_text_search(self):
        fake_rec_col = mock.MagicMock()
        fake_cursor = mock.MagicMock()
        fake_cursor.sort.return_value.limit.return_value = [
            {
                "entity_type": "order",
                "entity_id": "DH-1",
                "branch_code": "HCM01",
                "title": "Order 1",
                "summary": "Build PC",
                "notes": "Test",
                "tags": [],
            }
        ]
        fake_rec_col.find.return_value = fake_cursor
        fake_med_col = mock.MagicMock()
        fake_med_col.find.return_value = []
        fake_db = {"unstructured_records": fake_rec_col, "media_assets": fake_med_col}

        with mock.patch.object(unstructured, "get_mongo_db", return_value=fake_db), \
             mock.patch.object(unstructured, "connect_hq", side_effect=RuntimeError("offline")):
            res = unstructured.unified_search(q="", branch_code="ALL", entity_type="ALL", bridge_state={})

        self.assertEqual(len(res["results"]), 1)
        sources = res["results"][0]["matchSources"]
        self.assertNotIn("MongoDB ($text)", sources)
        self.assertIn("MongoDB (Gần đây)", sources)


if __name__ == "__main__":
    unittest.main(verbosity=2)
