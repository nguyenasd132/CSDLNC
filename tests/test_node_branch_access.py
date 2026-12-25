#!/usr/bin/env python3
"""
Node-Branch Access Enforcement Test Suite.

Verifies that setting NODE_BRANCH on a branch backend server enforces:
- On an HCM01 node (deploy/docker-compose.cn1.yml):
  * Only HCM01 staff can sign in to POS (/api/pos/login) and Admin ERP (/api/admin/login, /api/staff/login).
  * HN01 staff (including branch-level admins in HN01) are rejected with HTTP 403 on both POS and Admin ERP.
  * System ADMIN (branch=ALL) is still allowed on Admin ERP, and still rejected on POS (403).
- Symmetrically on an HN01 node (deploy/docker-compose.cn2.yml).
- When NODE_BRANCH is unset / ALL (HQ / all-in-one), both branches can sign in normally.
- /api/health exposes nodeBranch / nodeBranchCode / nodeBranchName accurately.
- Existing sessions from another branch are rejected (403) during session validation.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from backend import config, pos_auth  # noqa: E402
from backend.service import ServiceError  # noqa: E402

MOCK_USERS = {
    "nv-01": {
        "id": "NV-01",
        "name": "Trần Minh Khôi",
        "email": "khoi.tran@techtoyou.vn",
        "role": "Quản lý chi nhánh",
        "rbacRole": "admin",
        "branch": "HCM01",
    },
    "nv-02": {
        "id": "NV-02",
        "name": "Nguyễn Gia Bảo",
        "email": "bao.nguyen@techtoyou.vn",
        "role": "Tư vấn Build PC",
        "rbacRole": "tech",
        "branch": "HCM01",
    },
    "nv-05-admin": {
        "id": "NV-05",
        "name": "Phạm Thu Hà",
        "email": "ha.pham@techtoyou.vn",
        "role": "Quản lý chi nhánh",
        "rbacRole": "admin",
        "branch": "HN01",
    },
    "nv-06": {
        "id": "NV-06",
        "name": "Vũ Ngọc Ánh",
        "email": "anh.vu@techtoyou.vn",
        "role": "Tư vấn bán hàng",
        "rbacRole": "sales",
        "branch": "HN01",
    },
    "admin": {
        "id": "ADMIN",
        "name": "Quản trị viên Hệ thống",
        "email": "admin@techtoyou.vn",
        "role": "Quản trị viên",
        "rbacRole": "admin",
        "branch": "ALL",
    },
}


def fake_staff_login(identifier: str, password: str):
    key = str(identifier or "").strip().lower()
    if password != "secret123" or key not in MOCK_USERS:
        return {"ok": False, "message": "Sai email/mã nhân viên hoặc mật khẩu."}
    return {"ok": True, "staff": dict(MOCK_USERS[key])}


class NodeBranchConfigTests(unittest.TestCase):
    def test_get_node_branch_variants(self):
        cases = [
            ({}, None),
            ({"NODE_BRANCH": ""}, None),
            ({"NODE_BRANCH": "ALL"}, None),
            ({"NODE_BRANCH": "hq"}, None),
            ({"NODE_BRANCH": "HCM01"}, "HCM01"),
            ({"NODE_BRANCH": "hcm01"}, "HCM01"),
            ({"NODE_BRANCH": "CN-HCM01"}, "HCM01"),
            ({"NODE_BRANCH": "1"}, "HCM01"),
            ({"NODE_BRANCH": "HN01"}, "HN01"),
            ({"NODE_BRANCH": "CN-HN01"}, "HN01"),
            ({"NODE_BRANCH": "2"}, "HN01"),
            ({"TECHCORE_NODE_BRANCH": "HCM01"}, "HCM01"),
            ({"NODE_BRANCH": "UNKNOWN_BRANCH"}, "UNKNOWN_BRANCH"),
        ]
        for env_vals, expected in cases:
            with mock.patch.dict(os.environ, env_vals, clear=True):
                self.assertEqual(config.get_node_branch(), expected, f"Failed for env={env_vals}")

    def test_get_node_branch_info(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HCM01"}, clear=True):
            info = config.get_node_branch_info()
            self.assertIsNotNone(info)
            self.assertEqual(info["id"], "HCM01")
            self.assertEqual(info["code"], "CN-HCM01")
            self.assertEqual(info["branchId"], 1)

        with mock.patch.dict(os.environ, {"NODE_BRANCH": "ALL"}, clear=True):
            self.assertIsNone(config.get_node_branch_info())

    def test_compose_files_configure_node_branch(self):
        cn1 = (REPO_DIR / "deploy" / "docker-compose.cn1.yml").read_text(encoding="utf-8")
        cn2 = (REPO_DIR / "deploy" / "docker-compose.cn2.yml").read_text(encoding="utf-8")
        hq = (REPO_DIR / "deploy" / "docker-compose.hq.yml").read_text(encoding="utf-8")
        root = (REPO_DIR / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn('NODE_BRANCH: "HCM01"', cn1)
        self.assertIn('NODE_BRANCH: "HN01"', cn2)
        self.assertIn("NODE_BRANCH: ${NODE_BRANCH:-ALL}", hq)
        self.assertIn("NODE_BRANCH: ${NODE_BRANCH:-ALL}", root)


class NodeBranchAuthEnforcementTests(unittest.TestCase):
    def setUp(self):
        pos_auth.clear_pos_auth_state()
        self.patches = [
            mock.patch.object(pos_auth, "staff_login", side_effect=fake_staff_login),
            mock.patch.object(pos_auth, "_resolve_staff_lockout_key", side_effect=lambda raw, scope="staff": f"{scope}:{raw.lower()}"),
            mock.patch.object(pos_auth, "_refresh_staff_role", side_effect=lambda staff: dict(staff)),
            mock.patch.object(pos_auth, "get_role_permissions", return_value={"inventory": True, "orders": True, "warranty": True}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        pos_auth.clear_pos_auth_state()

    def test_hcm01_node_allows_hcm_only_on_pos_and_hcm_plus_admin_on_erp(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HCM01"}, clear=False):
            # HCM01 staff succeeds on POS and Admin ERP
            pos_hcm = pos_auth.pos_login("NV-02", "secret123")
            self.assertTrue(pos_hcm["ok"])
            self.assertEqual(pos_hcm["staff"]["branch"], "HCM01")
            self.assertEqual(pos_auth.validate_pos_session(pos_hcm["token"])["staff"]["id"], "NV-02")

            adm_hcm = pos_auth.admin_login("NV-02", "secret123")
            self.assertTrue(adm_hcm["ok"])
            self.assertEqual(pos_auth.validate_admin_session(adm_hcm["token"])["staff"]["id"], "NV-02")

            # HCM01 branch manager (rbacRole=admin, branch=HCM01) succeeds
            adm_hcm_mgr = pos_auth.admin_login("NV-01", "secret123")
            self.assertTrue(adm_hcm_mgr["ok"])

            # System ADMIN allowed on Admin ERP, rejected on POS
            adm_sys = pos_auth.admin_login("ADMIN", "secret123")
            self.assertTrue(adm_sys["ok"])
            self.assertEqual(pos_auth.validate_admin_session(adm_sys["token"])["staff"]["branch"], "ALL")

            with self.assertRaises(ServiceError) as ctx_admin_pos:
                pos_auth.pos_login("ADMIN", "secret123")
            self.assertEqual(ctx_admin_pos.exception.status_code, 403)

            # HN01 sales staff rejected on POS and Admin ERP
            with self.assertRaises(ServiceError) as ctx_hn_pos:
                pos_auth.pos_login("NV-06", "secret123")
            self.assertEqual(ctx_hn_pos.exception.status_code, 403)
            self.assertIn("CN-HCM01", ctx_hn_pos.exception.message)

            with self.assertRaises(ServiceError) as ctx_hn_adm:
                pos_auth.admin_login("NV-06", "secret123")
            self.assertEqual(ctx_hn_adm.exception.status_code, 403)
            self.assertIn("CN-HCM01", ctx_hn_adm.exception.message)

            # HN01 branch-level admin (rbacRole=admin, branch=HN01) MUST still be rejected on HCM01 node
            with self.assertRaises(ServiceError) as ctx_hn_mgr:
                pos_auth.admin_login("NV-05-admin", "secret123")
            self.assertEqual(ctx_hn_mgr.exception.status_code, 403)

    def test_hn01_node_blocks_hcm_staff_and_allows_hn_staff(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HN01"}, clear=False):
            pos_hn = pos_auth.pos_login("NV-06", "secret123")
            self.assertTrue(pos_hn["ok"])
            self.assertEqual(pos_hn["staff"]["branch"], "HN01")

            adm_hn = pos_auth.admin_login("NV-06", "secret123")
            self.assertTrue(adm_hn["ok"])

            adm_sys = pos_auth.admin_login("ADMIN", "secret123")
            self.assertTrue(adm_sys["ok"])

            with self.assertRaises(ServiceError) as ctx_hcm_pos:
                pos_auth.pos_login("NV-02", "secret123")
            self.assertEqual(ctx_hcm_pos.exception.status_code, 403)
            self.assertIn("CN-HN01", ctx_hcm_pos.exception.message)

            with self.assertRaises(ServiceError) as ctx_hcm_adm:
                pos_auth.admin_login("NV-01", "secret123")
            self.assertEqual(ctx_hcm_adm.exception.status_code, 403)
            self.assertIn("CN-HN01", ctx_hcm_adm.exception.message)

    def test_unrestricted_node_allows_both_branches(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "ALL"}, clear=False):
            self.assertTrue(pos_auth.pos_login("NV-02", "secret123")["ok"])
            self.assertTrue(pos_auth.pos_login("NV-06", "secret123")["ok"])
            self.assertTrue(pos_auth.admin_login("NV-02", "secret123")["ok"])
            self.assertTrue(pos_auth.admin_login("NV-06", "secret123")["ok"])
            self.assertTrue(pos_auth.admin_login("ADMIN", "secret123")["ok"])

    def test_existing_session_rejected_when_node_branch_mismatches(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "ALL"}, clear=False):
            hn_pos = pos_auth.pos_login("NV-06", "secret123")
            hn_adm = pos_auth.admin_login("NV-06", "secret123")
            sys_adm = pos_auth.admin_login("ADMIN", "secret123")

        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HCM01"}, clear=False):
            with self.assertRaises(ServiceError) as ctx_pos:
                pos_auth.validate_pos_session(hn_pos["token"])
            self.assertEqual(ctx_pos.exception.status_code, 403)

            with self.assertRaises(ServiceError) as ctx_adm:
                pos_auth.validate_admin_session(hn_adm["token"])
            self.assertEqual(ctx_adm.exception.status_code, 403)

            # System admin session stays valid
            self.assertEqual(pos_auth.validate_admin_session(sys_adm["token"])["staff"]["id"], "ADMIN")


class FastApiEndpointNodeBranchTests(unittest.TestCase):
    def setUp(self):
        try:
            from fastapi.testclient import TestClient  # noqa: F401
        except Exception as exc:
            self.skipTest(f"FastAPI TestClient unavailable: {exc}")

        from fastapi.testclient import TestClient
        from backend import main

        pos_auth.clear_pos_auth_state()
        self.main = main
        self.client = TestClient(main.app)
        self.patches = [
            mock.patch.object(main, "_ensure_ready", return_value=None),
            mock.patch.object(pos_auth, "staff_login", side_effect=fake_staff_login),
            mock.patch.object(pos_auth, "_resolve_staff_lockout_key", side_effect=lambda raw, scope="staff": f"{scope}:{raw.lower()}"),
            mock.patch.object(pos_auth, "_refresh_staff_role", side_effect=lambda staff: dict(staff)),
            mock.patch.object(pos_auth, "get_role_permissions", return_value={"inventory": True, "orders": True, "warranty": True}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in getattr(self, "patches", []):
            p.stop()
        pos_auth.clear_pos_auth_state()

    def test_http_health_and_login_endpoints_under_hcm01_lock(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HCM01"}, clear=False):
            h = self.client.get("/api/health")
            self.assertEqual(h.status_code, 200)
            body = h.json()
            self.assertEqual(body["nodeBranch"], "HCM01")
            self.assertEqual(body["nodeBranchCode"], "CN-HCM01")
            self.assertIn("TP.HCM", body["nodeBranchName"])

            # HCM01 staff POS & Admin login succeed
            r_hcm_pos = self.client.post("/api/pos/login", json={"identifier": "NV-02", "password": "secret123"})
            self.assertEqual(r_hcm_pos.status_code, 200)

            r_hcm_adm = self.client.post("/api/admin/login", json={"identifier": "NV-02", "password": "secret123"})
            self.assertEqual(r_hcm_adm.status_code, 200)

            # HN01 staff POS, Admin, and legacy /api/staff/login all return 403
            for path in ("/api/pos/login", "/api/admin/login", "/api/staff/login"):
                r_hn = self.client.post(path, json={"identifier": "NV-06", "password": "secret123"})
                self.assertEqual(r_hn.status_code, 403, f"Expected 403 on {path} for HN01 staff on HCM01 node")
                self.assertIn("CN-HCM01", r_hn.json().get("detail", ""))

            # System ADMIN succeeds on /api/admin/login, rejected on /api/pos/login
            r_sys_adm = self.client.post("/api/admin/login", json={"identifier": "ADMIN", "password": "secret123"})
            self.assertEqual(r_sys_adm.status_code, 200)

            r_sys_pos = self.client.post("/api/pos/login", json={"identifier": "ADMIN", "password": "secret123"})
            self.assertEqual(r_sys_pos.status_code, 403)

    def test_http_health_unrestricted_and_hn01_and_session_revalidation(self):
        with mock.patch.dict(os.environ, {"NODE_BRANCH": "ALL"}, clear=False):
            h_all = self.client.get("/api/health").json()
            self.assertIsNone(h_all["nodeBranch"])
            self.assertIsNone(h_all["nodeBranchCode"])

            hn_pos_tok = self.client.post("/api/pos/login", json={"identifier": "NV-06", "password": "secret123"}).json()["token"]
            hn_adm_tok = self.client.post("/api/admin/login", json={"identifier": "NV-06", "password": "secret123"}).json()["token"]

        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HCM01"}, clear=False):
            r_pos_me = self.client.get("/api/pos/me", headers={"X-POS-Token": hn_pos_tok})
            self.assertEqual(r_pos_me.status_code, 403)
            r_adm_me = self.client.get("/api/admin/me", headers={"X-Admin-Token": hn_adm_tok})
            self.assertEqual(r_adm_me.status_code, 403)

        with mock.patch.dict(os.environ, {"NODE_BRANCH": "HN01"}, clear=False):
            h_hn = self.client.get("/api/health").json()
            self.assertEqual(h_hn["nodeBranch"], "HN01")
            self.assertEqual(h_hn["nodeBranchCode"], "CN-HN01")

            r_hcm_pos = self.client.post("/api/pos/login", json={"identifier": "NV-02", "password": "secret123"})
            self.assertEqual(r_hcm_pos.status_code, 403)
            r_hn_pos = self.client.post("/api/pos/login", json={"identifier": "NV-06", "password": "secret123"})
            self.assertEqual(r_hn_pos.status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
