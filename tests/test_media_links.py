#!/usr/bin/env python3
"""
Integration & Safety Tests for Schema Normalisation Item 2 (`media_links` & `media_link_tags`)
and High-Risk Permission Invariants (idempotent migration with verification gates,
least-privilege DB grants, API shape compatibility, tag cascade/replacement, and
branch-isolated media read/delete permissions derived from `media_links.branch_id`).

Uses Python stdlib `unittest` + existing project dependencies (`psycopg2`, `fastapi`).
Run with:
    python -m unittest tests/test_media_links.py -v
"""

import hashlib
import json
import os
import sys
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import psycopg2
from fastapi import HTTPException
from psycopg2 import errors as pg_errors

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from backend import bootstrap, main, unstructured  # noqa: E402
from backend.config import get_hq_admin_dsn, get_hq_dsn  # noqa: E402
from backend.db import connect_hq, connect_hq_admin, execute, fetch_all, fetch_one  # noqa: E402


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


def _fake_sha(seed_text: str) -> str:
    return hashlib.sha256(seed_text.encode("utf-8")).hexdigest()


def _simulate_unmigrated_media_links(conn) -> None:
    """
    Re-introduce legacy `branch_code` and `tags` columns on `media_links` inside an
    isolated uncommitted transaction and backfill existing rows so `migrate_media_links_hq`
    can be tested faithfully without polluting the live database.
    """
    execute(
        conn,
        "ALTER TABLE media_links ADD COLUMN IF NOT EXISTS branch_code VARCHAR(15) NOT NULL DEFAULT 'HCM01'",
    )
    execute(
        conn,
        "ALTER TABLE media_links ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '[]'::jsonb",
    )
    execute(
        conn,
        """
        UPDATE media_links ml
        SET branch_code = COALESCE(b.code_id, 'HCM01'),
            tags = COALESCE(
                (
                    SELECT jsonb_agg(mlt.tag ORDER BY mlt.tag)
                    FROM media_link_tags mlt
                    WHERE mlt.sha256 = ml.sha256
                      AND mlt.entity_type = ml.entity_type
                      AND mlt.entity_id = ml.entity_id
                ),
                '[]'::jsonb
            )
        FROM branches b
        WHERE b.branch_id = ml.branch_id
        """,
    )


class TestMediaLinksNormalisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bootstrap.bootstrap_cluster(force_reseed=False)
        main._cluster_ready.set()

    # ------------------------------------------------------------------
    # 1. Normalized schema, FK to branches, media_link_tags PK/FK/CHECK/index
    # ------------------------------------------------------------------
    def test_schema_constraints_and_indexes_on_hq(self):
        with connect_hq() as hq:
            self.assertTrue(_column_exists(hq, "media_links", "branch_id"))
            self.assertFalse(
                _column_exists(hq, "media_links", "branch_code"),
                "Expected media_links.branch_code to be removed after bootstrap",
            )
            self.assertFalse(
                _column_exists(hq, "media_links", "tags"),
                "Expected media_links.tags to be removed after bootstrap",
            )

            # FK media_links(branch_id) -> branches(branch_id)
            branch_fk = fetch_one(
                hq,
                """
                SELECT 1 AS ok
                FROM pg_constraint c
                JOIN pg_class rel ON rel.oid = c.conrelid
                JOIN pg_class frel ON frel.oid = c.confrelid
                WHERE c.contype = 'f'
                  AND rel.relname = 'media_links'
                  AND frel.relname = 'branches'
                """,
            )
            self.assertIsNotNone(branch_fk, "media_links.branch_id must reference branches(branch_id)")

            # media_link_tags columns & PK
            for col in ("sha256", "entity_type", "entity_id", "tag"):
                self.assertTrue(_column_exists(hq, "media_link_tags", col))

            tag_fk = fetch_one(
                hq,
                """
                SELECT c.confdeltype
                FROM pg_constraint c
                JOIN pg_class rel ON rel.oid = c.conrelid
                JOIN pg_class frel ON frel.oid = c.confrelid
                WHERE c.contype = 'f'
                  AND rel.relname = 'media_link_tags'
                  AND frel.relname = 'media_links'
                """,
            )
            self.assertIsNotNone(tag_fk, "media_link_tags must reference media_links")
            self.assertEqual(tag_fk["confdeltype"], "c", "media_link_tags FK must be ON DELETE CASCADE")

            idx = fetch_one(
                hq,
                "SELECT 1 AS ok FROM pg_indexes WHERE schemaname = 'public' AND indexname = 'idx_media_link_tags_tag'",
            )
            self.assertIsNotNone(idx, "Expected index idx_media_link_tags_tag on media_link_tags(tag)")

    # ------------------------------------------------------------------
    # 2. Idempotent migration: copy tags + repair/verify branch_id -> drop -> rerun
    # ------------------------------------------------------------------
    def test_migration_copies_legacy_data_verifies_and_is_idempotent(self):
        conn = psycopg2.connect(**get_hq_admin_dsn())
        conn.autocommit = False
        try:
            _simulate_unmigrated_media_links(conn)

            tag = uuid.uuid4().hex[:8]
            sha1 = _fake_sha(f"mig-ok-1-{tag}")
            sha2 = _fake_sha(f"mig-ok-2-{tag}")
            eid1 = f"RMA-MIG-{tag}"
            eid2 = f"ORD-MIG-{tag}"

            execute(
                conn,
                """
                INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count)
                VALUES (%s, %s, 'image/png', 128, 1), (%s, %s, 'image/png', 256, 1)
                """,
                (sha1, f"objects/test/{sha1}.png", sha2, f"objects/test/{sha2}.png"),
            )
            # Row 1: stale branch_id=1 with branch_code='HN01' + mixed-case/whitespace/duplicate tags
            execute(
                conn,
                """
                INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags)
                VALUES (%s, 'warranty', %s, 1, 'HN01', 'rma.png', 'Test HN01', %s::jsonb)
                """,
                (sha1, eid1, json.dumps(["  RMA ", "Bao-Hanh", "rma", "  "])),
            )
            # Row 2: normal HCM01 row with empty tags array
            execute(
                conn,
                """
                INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags)
                VALUES (%s, 'order', %s, 1, 'HCM01', 'ord.png', 'Test HCM01', '[]'::jsonb)
                """,
                (sha2, eid2),
            )

            res1 = bootstrap.migrate_media_links_hq(conn)
            self.assertFalse(res1["alreadyMigrated"])
            self.assertGreaterEqual(res1["branchRepaired"], 1)
            self.assertEqual(res1["branchMismatched"], 0)
            self.assertTrue(res1["branchVerified"])
            self.assertTrue(res1["droppedBranchCode"])
            self.assertEqual(res1["copiedTags"], 2)
            self.assertEqual(res1["tagMismatched"], 0)
            self.assertEqual(res1["tagUnparseable"], 0)
            self.assertTrue(res1["tagsVerified"])
            self.assertTrue(res1["droppedTags"])
            self.assertTrue(res1["verified"])
            self.assertTrue(res1["dropped"])

            self.assertFalse(_column_exists(conn, "media_links", "branch_code"))
            self.assertFalse(_column_exists(conn, "media_links", "tags"))

            # Verify branch_id was repaired from 1 -> 2 for HN01
            repaired_row = fetch_one(
                conn,
                "SELECT branch_id FROM media_links WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s",
                (sha1, eid1),
            )
            self.assertEqual(int(repaired_row["branch_id"]), 2)

            # Verify tags copied and normalized
            copied = fetch_all(
                conn,
                """
                SELECT tag FROM media_link_tags
                WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s
                ORDER BY tag ASC
                """,
                (sha1, eid1),
            )
            self.assertEqual([r["tag"] for r in copied], ["bao-hanh", "rma"])

            # Re-running migration must be an idempotent no-op
            res2 = bootstrap.migrate_media_links_hq(conn)
            self.assertTrue(res2["alreadyMigrated"])
            self.assertEqual(res2["copiedTags"], 0)
            self.assertFalse(res2["dropped"])
        finally:
            conn.rollback()
            conn.close()

    # ------------------------------------------------------------------
    # 3. Migration safety gates: refuse to drop old columns when verification fails
    # ------------------------------------------------------------------
    def test_migration_refuses_to_drop_columns_on_verification_failure(self):
        # Subcase A: pre-existing conflicting extra tag in media_link_tags -> keep `tags`
        conn_a = psycopg2.connect(**get_hq_admin_dsn())
        conn_a.autocommit = False
        try:
            _simulate_unmigrated_media_links(conn_a)
            tag = uuid.uuid4().hex[:8]
            sha = _fake_sha(f"mig-mismatch-{tag}")
            eid = f"RMA-MIS-{tag}"
            execute(
                conn_a,
                "INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count) VALUES (%s, %s, 'image/png', 64, 1)",
                (sha, f"objects/test/{sha}.png"),
            )
            execute(
                conn_a,
                """
                INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags)
                VALUES (%s, 'warranty', %s, 1, 'HCM01', 'm.png', 'Mismatch', %s::jsonb)
                """,
                (sha, eid, json.dumps(["rma"])),
            )
            execute(
                conn_a,
                "INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag) VALUES (%s, 'warranty', %s, 'rogue-tag')",
                (sha, eid),
            )

            res = bootstrap.migrate_media_links_hq(conn_a)
            self.assertFalse(res["tagsVerified"])
            self.assertGreaterEqual(res["tagMismatched"], 1)
            self.assertFalse(res["droppedTags"])
            self.assertTrue(
                _column_exists(conn_a, "media_links", "tags"),
                "Old tags column must be preserved when media_link_tags verification mismatches",
            )
        finally:
            conn_a.rollback()
            conn_a.close()

        # Subcase B: unparseable JSONB in media_links.tags -> keep `tags`
        conn_b = psycopg2.connect(**get_hq_admin_dsn())
        conn_b.autocommit = False
        try:
            _simulate_unmigrated_media_links(conn_b)
            tag = uuid.uuid4().hex[:8]
            sha = _fake_sha(f"mig-bad-tags-{tag}")
            eid = f"RMA-BAD-{tag}"
            execute(
                conn_b,
                "INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count) VALUES (%s, %s, 'image/png', 64, 1)",
                (sha, f"objects/test/{sha}.png"),
            )
            execute(
                conn_b,
                """
                INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags)
                VALUES (%s, 'warranty', %s, 1, 'HCM01', 'bad.png', 'Bad tags', %s::jsonb)
                """,
                (sha, eid, json.dumps(["ok-tag", 12345])),
            )

            res = bootstrap.migrate_media_links_hq(conn_b)
            self.assertFalse(res["tagsVerified"])
            self.assertGreaterEqual(res["tagUnparseable"], 1)
            self.assertFalse(res["droppedTags"])
            self.assertTrue(
                _column_exists(conn_b, "media_links", "tags"),
                "Old tags column must be preserved when unparseable JSONB tags exist",
            )
        finally:
            conn_b.rollback()
            conn_b.close()

        # Subcase C: unmapped legacy branch_code -> keep `branch_code`
        conn_c = psycopg2.connect(**get_hq_admin_dsn())
        conn_c.autocommit = False
        try:
            _simulate_unmigrated_media_links(conn_c)
            tag = uuid.uuid4().hex[:8]
            sha = _fake_sha(f"mig-bad-branch-{tag}")
            eid = f"RMA-BR-{tag}"
            execute(
                conn_c,
                "INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count) VALUES (%s, %s, 'image/png', 64, 1)",
                (sha, f"objects/test/{sha}.png"),
            )
            execute(
                conn_c,
                """
                INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags)
                VALUES (%s, 'warranty', %s, 1, 'DN01', 'br.png', 'Unknown branch', '["rma"]'::jsonb)
                """,
                (sha, eid),
            )

            res = bootstrap.migrate_media_links_hq(conn_c)
            self.assertFalse(res["branchVerified"])
            self.assertGreaterEqual(res["branchMismatched"], 1)
            self.assertFalse(res["droppedBranchCode"])
            self.assertTrue(
                _column_exists(conn_c, "media_links", "branch_code"),
                "Old branch_code column must be preserved when a legacy branch_code cannot be derived from branches",
            )
        finally:
            conn_c.rollback()
            conn_c.close()

    # ------------------------------------------------------------------
    # 4. Least-privilege DB grants on pg-hq for media_link_tags
    # ------------------------------------------------------------------
    def test_least_privilege_grants_on_media_link_tags(self):
        hq = psycopg2.connect(**get_hq_dsn())
        try:
            with hq.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM media_link_tags")
                cur.fetchone()

                # UPDATE is intentionally not granted on media_link_tags (all columns are PK)
                with self.assertRaises(pg_errors.InsufficientPrivilege):
                    cur.execute("UPDATE media_link_tags SET tag = 'hacked' WHERE entity_id = '__nonexistent__'")
                hq.rollback()

                # Verify app role can INSERT and DELETE media_link_tags inside a rolled-back tx
                sha = _fake_sha(f"grant-test-{uuid.uuid4().hex[:8]}")
                cur.execute(
                    "INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count) "
                    "VALUES (%s, %s, 'image/png', 16, 1)",
                    (sha, f"objects/test/{sha}.png"),
                )
                cur.execute(
                    "INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, filename, caption) "
                    "VALUES (%s, 'warranty', 'RMA-GRANT-TEST', 2, 'g.png', 'Grant test')",
                    (sha,),
                )
                cur.execute(
                    "INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag) "
                    "VALUES (%s, 'warranty', 'RMA-GRANT-TEST', 'bao-hanh')",
                    (sha,),
                )
                cur.execute(
                    "DELETE FROM media_link_tags WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = 'RMA-GRANT-TEST'",
                    (sha,),
                )
                hq.rollback()
        finally:
            hq.close()

    # ------------------------------------------------------------------
    # 5. Read/Write paths, API response shape, tag replacement & ON DELETE CASCADE
    # ------------------------------------------------------------------
    def test_read_write_paths_preserve_api_shape_and_cascade_tags(self):
        tag = uuid.uuid4().hex[:8]
        sha = _fake_sha(f"rw-shared-{tag}")
        wid_hn = f"RMA-TEST-HN-{tag}"
        oid_hcm = f"ORD-TEST-HCM-{tag}"

        try:
            with connect_hq() as hq:
                execute(
                    hq,
                    """
                    INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count)
                    VALUES (%s, %s, 'image/png', 100, 2)
                    """,
                    (sha, f"objects/test/{sha}.png"),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, filename, caption)
                    VALUES (%s, 'warranty', %s, 2, 'hn-rma.png', 'Ảnh bảo hành HN01'),
                           (%s, 'order', %s, 1, 'hcm-ord.png', 'Ảnh đơn hàng HCM01')
                    """,
                    (sha, wid_hn, sha, oid_hcm),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag)
                    VALUES (%s, 'warranty', %s, 'bao-hanh'),
                           (%s, 'warranty', %s, 'rma'),
                           (%s, 'order', %s, 'build-pc')
                    """,
                    (sha, wid_hn, sha, wid_hn, sha, oid_hcm),
                )

            # Derived branch_code on get_media_links_for_hash & get_media_links_for_entity
            hash_links = unstructured.get_media_links_for_hash(sha)
            by_ent = {(lk["entity_type"], lk["entity_id"]): lk["branch_code"] for lk in hash_links}
            self.assertEqual(by_ent.get(("warranty", wid_hn)), "HN01")
            self.assertEqual(by_ent.get(("order", oid_hcm)), "HCM01")

            ent_links = unstructured.get_media_links_for_entity("warranty", wid_hn)
            self.assertEqual(len(ent_links), 1)
            self.assertEqual(ent_links[0]["branch_code"], "HN01")

            # Legacy API response shape on get_warranty_photos_map / get_warranty_photos
            hn_photos = unstructured.get_warranty_photos(wid_hn, branch_code="HN01")
            self.assertEqual(len(hn_photos), 1)
            p = hn_photos[0]
            self.assertEqual(p["sha256"], sha)
            self.assertEqual(p["url"], f"/api/media/hash/{sha}")
            self.assertEqual(p["filename"], "hn-rma.png")
            self.assertEqual(p["caption"], "Ảnh bảo hành HN01")
            self.assertEqual(p["branch"], "HN01")
            self.assertEqual(p["tags"], ["bao-hanh", "rma"])
            self.assertFalse(p["pendingHqSync"])
            self.assertTrue(bool(p["createdAt"]))

            # Filtering by HCM01 must NOT return HN01 warranty photos
            self.assertEqual(unstructured.get_warranty_photos(wid_hn, branch_code="HCM01"), [])

            # Deleting warranty entity link cascades ONLY its tags, leaving shared sha256's order tags intact
            with patch.object(unstructured, "process_media_outbox", return_value={"ok": True, "processed": 0}):
                unstructured.release_media_refs_for_entity("warranty", wid_hn)

            with connect_hq() as hq:
                rem_w_tags = fetch_all(
                    hq,
                    "SELECT tag FROM media_link_tags WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s",
                    (sha, wid_hn),
                )
                self.assertEqual(rem_w_tags, [], "Deleting media_links row must ON DELETE CASCADE to media_link_tags")

                rem_o_tags = fetch_all(
                    hq,
                    "SELECT tag FROM media_link_tags WHERE sha256 = %s AND entity_type = 'order' AND entity_id = %s",
                    (sha, oid_hcm),
                )
                self.assertEqual([r["tag"] for r in rem_o_tags], ["build-pc"])
        finally:
            with connect_hq_admin() as hq_adm:
                execute(hq_adm, "DELETE FROM media_sync_outbox WHERE sha256 = %s OR payload->>'entity_id' IN (%s, %s)", (sha, wid_hn, oid_hcm))
                execute(hq_adm, "DELETE FROM media_links WHERE sha256 = %s", (sha,))
                execute(hq_adm, "DELETE FROM media_registry WHERE sha256 = %s", (sha,))

    def test_upload_media_object_writes_normalized_tables_and_replaces_tags(self):
        if not unstructured._is_minio_reachable(timeout=1.5):
            self.skipTest("MinIO is unreachable in this environment")

        tag = uuid.uuid4().hex[:8]
        raw_bytes = f"media-links-norm-test-{tag}".encode("utf-8")
        wid = f"RMA-UP-{tag}"
        sha = None
        try:
            up1 = unstructured.upload_media_object(
                raw_bytes=raw_bytes,
                filename=f"up-{tag}.png",
                entity_type="warranty",
                entity_id=wid,
                branch_code="HN01",
                tags=["Bao-Hanh", "  RMA ", "bao-hanh"],
                caption="Lần 1",
                flush_outbox=False,
            )
            sha = up1["sha256"]
            self.assertTrue(up1["ok"])

            with connect_hq() as hq:
                link_row = fetch_one(
                    hq,
                    "SELECT branch_id, filename, caption FROM media_links WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s",
                    (sha, wid),
                )
                self.assertEqual(int(link_row["branch_id"]), 2)
                t1 = [
                    r["tag"]
                    for r in fetch_all(
                        hq,
                        "SELECT tag FROM media_link_tags WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s ORDER BY tag",
                        (sha, wid),
                    )
                ]
                self.assertEqual(t1, ["bao-hanh", "rma"])

            # Re-uploading same (sha256, entity_type, entity_id) with updated tags replaces removed tags cleanly
            up2 = unstructured.upload_media_object(
                raw_bytes=raw_bytes,
                filename=f"up-{tag}.png",
                entity_type="warranty",
                entity_id=wid,
                branch_code="HN01",
                tags=["bao-hanh", "moi"],
                caption="Lần 2",
                flush_outbox=False,
            )
            self.assertTrue(up2["deduplicated"])
            with connect_hq() as hq:
                t2 = [
                    r["tag"]
                    for r in fetch_all(
                        hq,
                        "SELECT tag FROM media_link_tags WHERE sha256 = %s AND entity_type = 'warranty' AND entity_id = %s ORDER BY tag",
                        (sha, wid),
                    )
                ]
                self.assertEqual(t2, ["bao-hanh", "moi"])
        finally:
            if sha:
                with connect_hq_admin() as hq_adm:
                    row = fetch_one(hq_adm, "SELECT object_key FROM media_registry WHERE sha256 = %s", (sha,))
                    execute(hq_adm, "DELETE FROM media_sync_outbox WHERE sha256 = %s", (sha,))
                    execute(hq_adm, "DELETE FROM media_links WHERE sha256 = %s", (sha,))
                    execute(hq_adm, "DELETE FROM media_registry WHERE sha256 = %s", (sha,))
                    if row and row.get("object_key"):
                        try:
                            unstructured.get_minio_client().remove_object(unstructured.MINIO_BUCKET, row["object_key"])
                        except Exception:
                            pass

    # ------------------------------------------------------------------
    # 6. Riskiest behaviour: branch permissions on private media read & delete
    #    derived strictly from `media_links.branch_id -> branches.code_id`
    # ------------------------------------------------------------------
    def test_media_branch_permissions_derived_from_branch_id(self):
        tag = uuid.uuid4().hex[:8]
        sha = _fake_sha(f"priv-perm-{tag}")
        order_id = f"DH-PERM-HN-{tag}"

        hcm_session = {
            "token": "tok-hcm-staff",
            "kind": "admin",
            "staff": {"id": "NV-02", "rbacRole": "tech", "branch": "HCM01"},
            "permissions": {"orders": True, "warranty": True},
        }
        hn_session = {
            "token": "tok-hn-staff",
            "kind": "admin",
            "staff": {"id": "NV-06", "rbacRole": "sales", "branch": "HN01"},
            "permissions": {"orders": True, "warranty": False},
        }
        sys_admin_session = {
            "token": "tok-sys-admin",
            "kind": "admin",
            "staff": {"id": "ADMIN", "rbacRole": "admin", "branch": "ALL"},
            "permissions": {"orders": True, "warranty": True},
        }
        sessions_by_tok = {
            "tok-hcm-staff": hcm_session,
            "tok-hn-staff": hn_session,
            "tok-sys-admin": sys_admin_session,
        }
        fake_req = SimpleNamespace(cookies={})

        try:
            # Store private order photo owned by HN01 (branch_id=2) ONLY in normalized tables
            with connect_hq() as hq:
                execute(
                    hq,
                    """
                    INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count)
                    VALUES (%s, %s, 'image/png', 64, 1)
                    """,
                    (sha, f"objects/test/{sha}.png"),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, filename, caption)
                    VALUES (%s, 'order', %s, 2, 'private-hn.png', 'Private HN01 build photo')
                    """,
                    (sha, order_id),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag)
                    VALUES (%s, 'order', %s, 'private-build')
                    """,
                    (sha, order_id),
                )

            with patch.object(main, "peek_session", side_effect=lambda tok: sessions_by_tok.get(tok)), \
                 patch.object(main, "get_media_stream", return_value=(b"\x89PNG\r\n\x1a\n", "image/png")):

                # Anonymous caller -> 401
                with self.assertRaises(HTTPException) as anon_err:
                    main.api_media_get_by_hash(
                        sha,
                        fake_req,
                        x_admin_token=None,
                        x_pos_token=None,
                        x_customer_token=None,
                        authorization=None,
                    )
                self.assertEqual(anon_err.exception.status_code, 401)

                # Cross-branch staff (HCM01) viewing HN01 private media -> 403
                with self.assertRaises(HTTPException) as hcm_read_err:
                    main.api_media_get_by_hash(
                        sha,
                        fake_req,
                        x_admin_token="tok-hcm-staff",
                        x_pos_token=None,
                        x_customer_token=None,
                        authorization=None,
                    )
                self.assertEqual(hcm_read_err.exception.status_code, 403)

                # Same-branch staff (HN01) viewing HN01 private media -> 200
                hn_resp = main.api_media_get_by_hash(
                    sha,
                    fake_req,
                    x_admin_token="tok-hn-staff",
                    x_pos_token=None,
                    x_customer_token=None,
                    authorization=None,
                )
                self.assertEqual(hn_resp.status_code, 200)

                # System admin (ALL) viewing HN01 private media -> 200
                adm_resp = main.api_media_get_by_hash(
                    sha,
                    fake_req,
                    x_admin_token="tok-sys-admin",
                    x_pos_token=None,
                    x_customer_token=None,
                    authorization=None,
                )
                self.assertEqual(adm_resp.status_code, 200)

            # Cross-branch staff (HCM01) attempting DELETE on HN01 entity media -> 403 and rows preserved
            with self.assertRaises(HTTPException) as hcm_del_err:
                main.api_media_release_entity("order", order_id, session=hcm_session)
            self.assertEqual(hcm_del_err.exception.status_code, 403)

            with connect_hq() as hq:
                still_link = fetch_one(
                    hq,
                    "SELECT 1 AS ok FROM media_links WHERE sha256 = %s AND entity_type = 'order' AND entity_id = %s",
                    (sha, order_id),
                )
                still_tag = fetch_one(
                    hq,
                    "SELECT 1 AS ok FROM media_link_tags WHERE sha256 = %s AND entity_type = 'order' AND entity_id = %s",
                    (sha, order_id),
                )
                self.assertIsNotNone(still_link, "Failed cross-branch delete must not remove media_links")
                self.assertIsNotNone(still_tag, "Failed cross-branch delete must not remove media_link_tags")

            # Same-branch staff (HN01) deleting HN01 entity media -> succeeds & cascades tags
            with patch.object(unstructured, "process_media_outbox", return_value={"ok": True, "processed": 0}):
                del_res = main.api_media_release_entity("order", order_id, session=hn_session)
            self.assertTrue(del_res["ok"])

            with connect_hq() as hq:
                gone_link = fetch_one(
                    hq,
                    "SELECT 1 AS ok FROM media_links WHERE sha256 = %s AND entity_type = 'order' AND entity_id = %s",
                    (sha, order_id),
                )
                gone_tag = fetch_one(
                    hq,
                    "SELECT 1 AS ok FROM media_link_tags WHERE sha256 = %s AND entity_type = 'order' AND entity_id = %s",
                    (sha, order_id),
                )
                self.assertIsNone(gone_link)
                self.assertIsNone(gone_tag)
        finally:
            with connect_hq_admin() as hq_adm:
                execute(hq_adm, "DELETE FROM media_sync_outbox WHERE sha256 = %s OR payload->>'entity_id' = %s", (sha, order_id))
                execute(hq_adm, "DELETE FROM media_links WHERE sha256 = %s", (sha,))
                execute(hq_adm, "DELETE FROM media_registry WHERE sha256 = %s", (sha,))


if __name__ == "__main__":
    unittest.main()
