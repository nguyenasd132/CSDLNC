import base64
import hashlib
import io
import json
import mimetypes
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from minio import Minio
from minio.commonconfig import Tags
from pymongo import ASCENDING, DESCENDING, HASHED, TEXT, MongoClient
from pymongo.errors import OperationFailure

from backend.config import (
    CODE_TO_BRANCH_ID,
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
    MONGO_DB,
    MONGO_REPLICA_SET,
    MONGO_RS_MEMBERS,
    MONGO_URI,
)
from backend.db import connect_hq, execute, fetch_all, fetch_one

BASE_DIR = Path(__file__).resolve().parent.parent

_mongo_client: Optional[MongoClient] = None
_minio_client: Optional[Minio] = None
_outbox_lock = threading.Lock()
_outbox_worker_started = False


def get_mongo_client() -> MongoClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=3000,
            retryWrites=True,
            retryReads=True,
        )
    return _mongo_client


def get_mongo_db():
    return get_mongo_client()[MONGO_DB]


def get_minio_client() -> Minio:
    global _minio_client
    if _minio_client is None:
        _minio_client = Minio(
            MINIO_ENDPOINT,
            access_key=MINIO_ACCESS_KEY,
            secret_key=MINIO_SECRET_KEY,
            secure=False,
        )
    return _minio_client


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_mongo_replica_set(timeout_sec: int = 30) -> Dict[str, Any]:
    """
    Ensure the 3-node MongoDB Replica Set (mongo-hq, mongo-cn1, mongo-cn2) is initialized
    and has an elected PRIMARY. Safe to call repeatedly (idempotent).
    """
    if not MONGO_RS_MEMBERS:
        return {"ok": True, "mode": "standalone"}

    # Try connecting directly to the first reachable member (preferring mongo-hq)
    direct_client: Optional[MongoClient] = None
    target_host = None
    last_err = None
    for host in MONGO_RS_MEMBERS:
        try:
            c = MongoClient(f"mongodb://{host}/", directConnection=True, serverSelectionTimeoutMS=3000)
            c.admin.command("ping")
            direct_client = c
            target_host = host
            break
        except Exception as exc:
            last_err = exc

    if direct_client is None:
        raise RuntimeError(f"Cannot reach any MongoDB member in {MONGO_RS_MEMBERS}: {last_err}")

    try:
        try:
            status = direct_client.admin.command("replSetGetStatus")
            members = status.get("members") or []
            primary = next((m.get("name") for m in members if m.get("stateStr") == "PRIMARY"), None)
            if primary:
                return {"ok": True, "initialized": True, "replicaSet": status.get("set"), "primary": primary}
        except OperationFailure as exc:
            # Code 76: NoReplicationEnabled (standalone MongoDB)
            if exc.code == 76:
                return {"ok": True, "mode": "standalone"}
            # Code 94: NotYetInitialized -> initiate Replica Set
            if exc.code == 94:
                rs_members = []
                for idx, m_host in enumerate(MONGO_RS_MEMBERS):
                    # Give HQ (idx 0) higher priority so it prefers being PRIMARY when online,
                    # while CN1 & CN2 can elect a new PRIMARY when HQ is offline.
                    rs_members.append({"_id": idx, "host": m_host, "priority": 2 if idx == 0 else 1})
                rs_config = {"_id": MONGO_REPLICA_SET, "members": rs_members}
                try:
                    direct_client.admin.command("replSetInitiate", rs_config)
                    print(f"[TechCore MongoDB RS] Initiated Replica Set '{MONGO_REPLICA_SET}' on {target_host}: {MONGO_RS_MEMBERS}")
                except OperationFailure as init_exc:
                    # Code 23: AlreadyInitialized (race condition)
                    if init_exc.code != 23:
                        raise
            else:
                raise

        # Wait until a PRIMARY is elected
        deadline = time.time() + timeout_sec
        primary = None
        while time.time() < deadline:
            try:
                st = direct_client.admin.command("replSetGetStatus")
                primary = next((m.get("name") for m in (st.get("members") or []) if m.get("stateStr") == "PRIMARY"), None)
                if primary:
                    break
            except Exception:
                pass
            time.sleep(0.5)

        return {
            "ok": bool(primary),
            "initialized": True,
            "replicaSet": MONGO_REPLICA_SET,
            "primary": primary,
        }
    finally:
        direct_client.close()


def _parse_data_url_or_bytes(raw_bytes: Optional[bytes], data_url: Optional[str], filename: str) -> Tuple[bytes, str, str]:
    if raw_bytes is not None:
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        ext = Path(filename).suffix.lower() or (mimetypes.guess_extension(mime) or ".bin")
        return raw_bytes, mime, ext

    if not data_url:
        raise ValueError("Missing file bytes or data_url")

    if data_url.startswith("data:"):
        header, b64_part = data_url.split(",", 1)
        mime = header.split(";")[0].replace("data:", "").strip() or "image/jpeg"
        ext = mimetypes.guess_extension(mime) or ".jpg"
        if ext == ".jpe":
            ext = ".jpg"
        decoded = base64.b64decode(b64_part)
        return decoded, mime, ext

    raise ValueError("Unsupported data_url format")


def ensure_unstructured_ready(force_reseed: bool = False):
    try:
        ensure_mongo_replica_set(timeout_sec=30)
    except Exception as exc:
        print(f"[TechCore MongoDB RS Warning] {exc}")

    db = get_mongo_db()
    mc = get_minio_client()

    if not mc.bucket_exists(MINIO_BUCKET):
        mc.make_bucket(MINIO_BUCKET)

    rec_col = db["unstructured_records"]
    med_col = db["media_assets"]

    # Weighted Full-Text Search Index on MongoDB unstructured_records
    rec_col.create_index(
        [
            ("title", TEXT),
            ("tags", TEXT),
            ("diagnostics.symptom", TEXT),
            ("summary", TEXT),
            ("notes", TEXT),
            ("diagnostics.solution", TEXT),
        ],
        name="unstructured_fts_idx",
        weights={
            "title": 10,
            "tags": 8,
            "diagnostics.symptom": 6,
            "summary": 5,
            "notes": 4,
            "diagnostics.solution": 4,
        },
        default_language="none",
    )
    rec_col.create_index([("entity_type", ASCENDING), ("entity_id", ASCENDING)], unique=True, name="entity_unique_idx")
    rec_col.create_index([("branch_id", ASCENDING), ("updated_at", DESCENDING)], name="branch_updated_idx")
    rec_col.create_index([("tags", ASCENDING)], name="tags_multikey_idx")

    # Media Assets Indexes: Unique SHA-256 + Hashed Index + Multikey Entity Links
    med_col.create_index([("sha256", ASCENDING)], unique=True, name="media_sha256_unique")
    med_col.create_index([("sha256", HASHED)], name="media_sha256_hashed")
    med_col.create_index([("linked_entities.entity_id", ASCENDING)], name="media_entity_multikey")
    med_col.create_index([("tags", ASCENDING)], name="media_tags_multikey")

    if force_reseed:
        rec_col.delete_many({})
        med_col.delete_many({})
        with connect_hq() as hq:
            execute(hq, "TRUNCATE TABLE media_sync_outbox, media_links, media_registry RESTART IDENTITY CASCADE")

    if rec_col.count_documents({}) < 12:
        seed_unstructured_defaults()

    # Flush any pending outbox items from previous runs
    try:
        process_media_outbox(limit=50)
    except Exception:
        pass


def _apply_outbox_event(event: Dict[str, Any]) -> None:
    """
    Idempotently apply a single PostgreSQL media_sync_outbox event to MongoDB & MinIO.
    PostgreSQL (media_registry + media_links) is always the Single Source of Truth.
    """
    ev_type = event["event_type"]
    sha256 = event["sha256"]
    payload = event.get("payload") or {}
    if isinstance(payload, str):
        payload = json.loads(payload)

    db = get_mongo_db()
    med_col = db["media_assets"]
    rec_col = db["unstructured_records"]
    now = _now_iso()

    if ev_type == "MEDIA_LINK_UPSERT":
        object_key = payload["object_key"]
        filename = payload.get("filename") or "upload.jpg"
        mime = payload.get("mime_type") or "image/jpeg"
        size_bytes = int(payload.get("size_bytes") or 0)
        entity_type = payload.get("entity_type") or "general"
        entity_id = payload.get("entity_id") or "UNASSIGNED"
        branch_code = payload.get("branch_code") or "HCM01"
        branch_id = int(payload.get("branch_id") or 1)
        clean_tags = payload.get("tags") or []
        caption = payload.get("caption") or filename

        med_col.update_one(
            {"sha256": sha256},
            {
                "$setOnInsert": {
                    "sha256": sha256,
                    "object_key": object_key,
                    "bucket": MINIO_BUCKET,
                    "filename": filename,
                    "mime_type": mime,
                    "size_bytes": size_bytes,
                    "created_at": now,
                },
                "$set": {
                    "caption": caption,
                    "updated_at": now,
                },
                "$addToSet": {
                    "tags": {"$each": clean_tags},
                    "linked_entities": {
                        "entity_type": entity_type,
                        "entity_id": entity_id,
                        "branch_code": branch_code,
                        "branch_id": branch_id,
                    },
                },
            },
            upsert=True,
        )

        if entity_type and entity_id and entity_id != "UNASSIGNED":
            rec_col.update_one(
                {"entity_type": entity_type, "entity_id": entity_id},
                {
                    "$setOnInsert": {
                        "entity_type": entity_type,
                        "entity_id": entity_id,
                        "branch_code": branch_code,
                        "branch_id": branch_id,
                        "title": f"{entity_type.upper()} {entity_id}",
                        "summary": caption or "Đính kèm hình ảnh kỹ thuật",
                        "notes": caption or "",
                        "created_at": now,
                    },
                    "$set": {"updated_at": now},
                    "$addToSet": {
                        "tags": {"$each": clean_tags},
                        "media_refs": {
                            "sha256": sha256,
                            "url": f"/api/media/hash/{sha256}",
                            "object_key": object_key,
                            "caption": caption,
                        },
                    },
                },
                upsert=True,
            )

    elif ev_type == "MEDIA_LINK_REMOVE":
        entity_type = payload.get("entity_type")
        entity_id = payload.get("entity_id")
        if entity_type and entity_id:
            med_col.update_one(
                {"sha256": sha256},
                {
                    "$pull": {"linked_entities": {"entity_type": entity_type, "entity_id": entity_id}},
                    "$set": {"updated_at": now},
                },
            )
            rec_col.update_one(
                {"entity_type": entity_type, "entity_id": entity_id},
                {"$pull": {"media_refs": {"sha256": sha256}}, "$set": {"updated_at": now}},
            )

    elif ev_type == "MEDIA_GC_DELETE":
        object_key = payload.get("object_key")
        # Double-check in PostgreSQL before deleting binary object to avoid race with concurrent re-upload
        with connect_hq() as hq:
            row = fetch_one(
                hq,
                "SELECT ref_count, pending_delete, object_key FROM media_registry WHERE sha256 = %s",
                (sha256,),
            )
            if row and (int(row["ref_count"]) > 0 or not row["pending_delete"]):
                return
            object_key = object_key or (row["object_key"] if row else None)

        med_col.delete_one({"sha256": sha256})
        if object_key:
            try:
                get_minio_client().remove_object(MINIO_BUCKET, object_key)
            except Exception:
                pass
        with connect_hq() as hq:
            execute(
                hq,
                "DELETE FROM media_registry WHERE sha256 = %s AND ref_count = 0 AND pending_delete = TRUE",
                (sha256,),
            )

    elif ev_type == "UNSTRUCTURED_RECORD_DELETE":
        entity_type = payload.get("entity_type")
        entity_id = payload.get("entity_id")
        if entity_type and entity_id:
            rec_col.delete_one({"entity_type": entity_type, "entity_id": entity_id})


def process_media_outbox(limit: int = 50, max_attempts: int = 10) -> Dict[str, Any]:
    """
    Drain pending Transactional Outbox events from PostgreSQL (media_sync_outbox)
    to MongoDB & MinIO in FIFO order. Thread-safe and idempotent.
    """
    processed = 0
    failed = 0
    if not _outbox_lock.acquire(blocking=False):
        return {"ok": True, "skipped": True, "processed": 0, "failed": 0}

    try:
        with connect_hq() as hq:
            events = fetch_all(
                hq,
                """
                SELECT event_id, event_type, sha256, payload, attempts
                FROM media_sync_outbox
                WHERE status = 'PENDING' AND attempts < %s
                ORDER BY event_id ASC
                LIMIT %s
                """,
                (max_attempts, limit),
            )

        for ev in events:
            try:
                _apply_outbox_event(ev)
                with connect_hq() as hq:
                    execute(
                        hq,
                        """
                        UPDATE media_sync_outbox
                        SET status = 'DONE', attempts = attempts + 1, last_error = NULL, processed_at = NOW()
                        WHERE event_id = %s
                        """,
                        (ev["event_id"],),
                    )
                processed += 1
            except Exception as exc:
                next_attempts = int(ev.get("attempts") or 0) + 1
                next_status = "FAILED" if next_attempts >= max_attempts else "PENDING"
                with connect_hq() as hq:
                    execute(
                        hq,
                        """
                        UPDATE media_sync_outbox
                        SET status = %s, attempts = %s, last_error = %s
                        WHERE event_id = %s
                        """,
                        (next_status, next_attempts, str(exc)[:500], ev["event_id"]),
                    )
                failed += 1
        return {"ok": failed == 0, "processed": processed, "failed": failed}
    finally:
        _outbox_lock.release()


def start_media_outbox_worker(interval_sec: float = 5.0):
    """Start a lightweight background daemon thread to retry pending outbox events."""
    global _outbox_worker_started
    if _outbox_worker_started:
        return
    _outbox_worker_started = True

    def _loop():
        while True:
            time.sleep(interval_sec)
            try:
                process_media_outbox(limit=50)
            except Exception:
                pass

    t = threading.Thread(target=_loop, name="media-outbox-worker", daemon=True)
    t.start()


def get_media_outbox_status(limit: int = 20) -> Dict[str, Any]:
    with connect_hq() as hq:
        summary_rows = fetch_all(
            hq,
            "SELECT status, COUNT(*) AS cnt FROM media_sync_outbox GROUP BY status",
        )
        recent = fetch_all(
            hq,
            """
            SELECT event_id, event_type, sha256, status, attempts, last_error, created_at, processed_at
            FROM media_sync_outbox
            ORDER BY event_id DESC
            LIMIT %s
            """,
            (limit,),
        )
    counts = {r["status"]: int(r["cnt"]) for r in summary_rows}
    for r in recent:
        if r.get("created_at"):
            r["created_at"] = r["created_at"].isoformat()
        if r.get("processed_at"):
            r["processed_at"] = r["processed_at"].isoformat()
    return {
        "counts": {
            "pending": counts.get("PENDING", 0),
            "done": counts.get("DONE", 0),
            "failed": counts.get("FAILED", 0),
        },
        "recent": recent,
    }


def upload_media_object(
    raw_bytes: Optional[bytes] = None,
    data_url: Optional[str] = None,
    filename: str = "upload.jpg",
    entity_type: str = "general",
    entity_id: str = "UNASSIGNED",
    branch_code: str = "HCM01",
    tags: Optional[List[str]] = None,
    caption: str = "",
) -> Dict[str, Any]:
    """
    Content-addressed upload with PostgreSQL (media_registry + media_links) as Single Source of Truth
    and Transactional Outbox (media_sync_outbox) for guaranteed PostgreSQL -> MongoDB consistency.
    Order: MinIO put_object (idempotent by SHA-256) -> Single PG ACID tx -> Outbox flush to MongoDB.
    """
    blob, mime, ext = _parse_data_url_or_bytes(raw_bytes, data_url, filename)
    sha256 = hashlib.sha256(blob).hexdigest()
    object_key = f"objects/sha256/{sha256[:2]}/{sha256}{ext}"
    clean_tags = sorted({t.strip().lower() for t in (tags or []) if t and t.strip()})
    branch_id = CODE_TO_BRANCH_ID.get(branch_code, 1)
    effective_caption = caption or filename

    mc = get_minio_client()
    if not mc.bucket_exists(MINIO_BUCKET):
        mc.make_bucket(MINIO_BUCKET)

    # 1. MinIO write first (content-addressed by SHA-256 -> completely idempotent)
    object_exists_in_minio = False
    try:
        mc.stat_object(MINIO_BUCKET, object_key)
        object_exists_in_minio = True
    except Exception:
        object_exists_in_minio = False

    if not object_exists_in_minio:
        s3_tags = Tags.new_object_tags()
        s3_tags["branch"] = branch_code
        s3_tags["entity_type"] = entity_type
        mc.put_object(
            MINIO_BUCKET,
            object_key,
            io.BytesIO(blob),
            length=len(blob),
            content_type=mime,
            metadata={
                "x-amz-meta-sha256": sha256,
                "x-amz-meta-entity": f"{entity_type}:{entity_id}",
                "x-amz-meta-branch": branch_code,
            },
            tags=s3_tags,
        )

    # 2. Single PostgreSQL ACID transaction: media_registry + media_links + media_sync_outbox
    outbox_payload = {
        "object_key": object_key,
        "filename": filename,
        "mime_type": mime,
        "size_bytes": len(blob),
        "entity_type": entity_type,
        "entity_id": entity_id,
        "branch_code": branch_code,
        "branch_id": branch_id,
        "tags": clean_tags,
        "caption": effective_caption,
    }

    with connect_hq() as hq:
        existing_pg = fetch_one(
            hq,
            "SELECT sha256, object_key, ref_count FROM media_registry WHERE sha256 = %s FOR UPDATE",
            (sha256,),
        )
        deduplicated = bool(existing_pg and object_exists_in_minio)

        execute(
            hq,
            """
            INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count, entity_hint, pending_delete, updated_at)
            VALUES (%s, %s, %s, %s, 0, %s, FALSE, NOW())
            ON CONFLICT (sha256) DO UPDATE
            SET pending_delete = FALSE, updated_at = NOW()
            """,
            (sha256, object_key, mime, len(blob), f"{entity_type}:{entity_id}"),
        )

        execute(
            hq,
            """
            INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, NOW())
            ON CONFLICT (sha256, entity_type, entity_id) DO UPDATE
            SET branch_id = EXCLUDED.branch_id,
                branch_code = EXCLUDED.branch_code,
                filename = EXCLUDED.filename,
                caption = EXCLUDED.caption,
                tags = EXCLUDED.tags,
                updated_at = NOW()
            """,
            (sha256, entity_type, entity_id, branch_id, branch_code, filename, effective_caption, json.dumps(clean_tags)),
        )

        cnt_row = fetch_one(
            hq,
            """
            UPDATE media_registry
            SET ref_count = (SELECT COUNT(*) FROM media_links WHERE sha256 = %s),
                pending_delete = FALSE,
                updated_at = NOW()
            WHERE sha256 = %s
            RETURNING ref_count
            """,
            (sha256, sha256),
        )
        new_ref = int(cnt_row["ref_count"]) if cnt_row else 1

        execute(
            hq,
            """
            INSERT INTO media_sync_outbox (event_type, sha256, payload, status)
            VALUES ('MEDIA_LINK_UPSERT', %s, %s::jsonb, 'PENDING')
            """,
            (sha256, json.dumps(outbox_payload)),
        )

    # 3. Best-effort immediate outbox flush (if MongoDB is momentarily down, background worker retries)
    mongo_synced = True
    try:
        res = process_media_outbox(limit=20)
        mongo_synced = bool(res.get("ok", True))
    except Exception:
        mongo_synced = False

    return {
        "ok": True,
        "url": f"/api/media/hash/{sha256}",
        "sha256": sha256,
        "objectKey": object_key,
        "mimeType": mime,
        "sizeBytes": len(blob),
        "deduplicated": deduplicated,
        "refCount": new_ref,
        "mongoSynced": mongo_synced,
    }


def get_media_stream(sha256: str) -> Optional[Tuple[bytes, str]]:
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None
    row = None
    try:
        with connect_hq() as hq:
            row = fetch_one(hq, "SELECT object_key, mime_type FROM media_registry WHERE sha256 = %s", (clean,))
    except Exception:
        row = None

    if not row:
        doc = get_mongo_db()["media_assets"].find_one({"sha256": clean})
        if not doc:
            return None
        object_key = doc["object_key"]
        mime = doc.get("mime_type", "image/jpeg")
    else:
        object_key = row["object_key"]
        mime = row.get("mime_type", "image/jpeg")

    mc = get_minio_client()
    resp = mc.get_object(MINIO_BUCKET, object_key)
    try:
        data = resp.read()
        return data, mime
    finally:
        resp.close()
        resp.release_conn()


def release_media_refs_for_entity(entity_type: str, entity_id: str) -> Dict[str, Any]:
    """
    Atomically detach all media links for (entity_type, entity_id) in PostgreSQL,
    recompute exact ref_count from media_links, and enqueue outbox events for MongoDB & MinIO GC.
    Never deletes MinIO object before PostgreSQL commits.
    """
    affected_shas: List[str] = []
    with connect_hq() as hq:
        rows = fetch_all(
            hq,
            """
            SELECT ml.sha256, mr.object_key
            FROM media_links ml
            JOIN media_registry mr ON mr.sha256 = ml.sha256
            WHERE ml.entity_type = %s AND ml.entity_id = %s
            """,
            (entity_type, entity_id),
        )
        execute(
            hq,
            "DELETE FROM media_links WHERE entity_type = %s AND entity_id = %s",
            (entity_type, entity_id),
        )

        for r in rows:
            sha = r["sha256"]
            affected_shas.append(sha)
            cnt_row = fetch_one(hq, "SELECT COUNT(*) AS c FROM media_links WHERE sha256 = %s", (sha,))
            new_cnt = int(cnt_row["c"]) if cnt_row else 0

            if new_cnt == 0:
                execute(
                    hq,
                    """
                    UPDATE media_registry
                    SET ref_count = 0, pending_delete = TRUE, updated_at = NOW()
                    WHERE sha256 = %s
                    """,
                    (sha,),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_sync_outbox (event_type, sha256, payload, status)
                    VALUES ('MEDIA_GC_DELETE', %s, %s::jsonb, 'PENDING')
                    """,
                    (sha, json.dumps({"object_key": r["object_key"], "entity_type": entity_type, "entity_id": entity_id})),
                )
            else:
                execute(
                    hq,
                    "UPDATE media_registry SET ref_count = %s, updated_at = NOW() WHERE sha256 = %s",
                    (new_cnt, sha),
                )
                execute(
                    hq,
                    """
                    INSERT INTO media_sync_outbox (event_type, sha256, payload, status)
                    VALUES ('MEDIA_LINK_REMOVE', %s, %s::jsonb, 'PENDING')
                    """,
                    (sha, json.dumps({"entity_type": entity_type, "entity_id": entity_id})),
                )

        execute(
            hq,
            """
            INSERT INTO media_sync_outbox (event_type, sha256, payload, status)
            VALUES ('UNSTRUCTURED_RECORD_DELETE', %s, %s::jsonb, 'PENDING')
            """,
            ("0" * 64, json.dumps({"entity_type": entity_type, "entity_id": entity_id})),
        )

    outbox_res = {"ok": False, "processed": 0}
    try:
        outbox_res = process_media_outbox(limit=50)
    except Exception:
        pass

    return {
        "ok": True,
        "entityType": entity_type,
        "entityId": entity_id,
        "affectedSha256": affected_shas,
        "outbox": outbox_res,
    }


def reconcile_media_refs(prune_orphan_minio: bool = False) -> Dict[str, Any]:
    """
    Full reconciliation across PostgreSQL (Single Source of Truth), MongoDB (Read Model), and MinIO S3:
    1. Flush pending outbox events.
    2. Recompute exact ref_count on media_registry from media_links.
    3. Sync MongoDB media_assets strictly from PostgreSQL media_registry + media_links.
    4. Remove stale MongoDB media_assets not present in PostgreSQL.
    5. Garbage-collect pending_delete rows (ref_count = 0) from MinIO & PostgreSQL.
    6. Detect (and optionally delete) orphan MinIO objects not tracked in media_registry.
    """
    outbox_res = process_media_outbox(limit=200)
    reconciled_registry = 0
    synced_mongo = 0
    removed_stale_mongo = 0
    gc_deleted = 0
    orphan_minio: List[str] = []

    with connect_hq() as hq:
        # Recompute exact ref_count for all rows in media_registry
        execute(
            hq,
            """
            UPDATE media_registry mr
            SET ref_count = COALESCE((SELECT COUNT(*) FROM media_links ml WHERE ml.sha256 = mr.sha256), 0),
                pending_delete = (COALESCE((SELECT COUNT(*) FROM media_links ml WHERE ml.sha256 = mr.sha256), 0) = 0),
                updated_at = NOW()
            """,
        )
        reg_rows = fetch_all(hq, "SELECT sha256, object_key, mime_type, size_bytes, ref_count, pending_delete, created_at FROM media_registry")
        link_rows = fetch_all(hq, "SELECT sha256, entity_type, entity_id, branch_id, branch_code, filename, caption, tags FROM media_links")
        reconciled_registry = len(reg_rows)

    links_by_sha: Dict[str, List[Dict[str, Any]]] = {}
    for l in link_rows:
        links_by_sha.setdefault(l["sha256"], []).append(l)

    db = get_mongo_db()
    med_col = db["media_assets"]
    mc = get_minio_client()
    now = _now_iso()

    active_shas = set()
    active_keys = set()

    for r in reg_rows:
        sha = r["sha256"]
        if int(r["ref_count"]) == 0 and r["pending_delete"]:
            med_col.delete_one({"sha256": sha})
            try:
                mc.remove_object(MINIO_BUCKET, r["object_key"])
            except Exception:
                pass
            with connect_hq() as hq:
                execute(hq, "DELETE FROM media_registry WHERE sha256 = %s AND ref_count = 0 AND pending_delete = TRUE", (sha,))
            gc_deleted += 1
            continue

        active_shas.add(sha)
        active_keys.add(r["object_key"])
        l_list = links_by_sha.get(sha) or []
        linked_entities = [
            {
                "entity_type": l["entity_type"],
                "entity_id": l["entity_id"],
                "branch_code": l["branch_code"],
                "branch_id": int(l["branch_id"]),
            }
            for l in l_list
        ]
        all_tags = sorted({t for l in l_list for t in (l.get("tags") or [])})
        latest_caption = next((l["caption"] for l in reversed(l_list) if l.get("caption")), "")
        latest_filename = next((l["filename"] for l in reversed(l_list) if l.get("filename")), "upload.jpg")

        med_col.update_one(
            {"sha256": sha},
            {
                "$set": {
                    "sha256": sha,
                    "object_key": r["object_key"],
                    "bucket": MINIO_BUCKET,
                    "filename": latest_filename,
                    "mime_type": r["mime_type"],
                    "size_bytes": int(r["size_bytes"]),
                    "caption": latest_caption or latest_filename,
                    "tags": all_tags,
                    "linked_entities": linked_entities,
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": r["created_at"].isoformat() if r.get("created_at") else now},
            },
            upsert=True,
        )
        synced_mongo += 1

    # Remove stale MongoDB media_assets not in PostgreSQL active_shas
    mongo_shas = {d["sha256"] for d in med_col.find({}, {"sha256": 1, "_id": 0}) if d.get("sha256")}
    stale_shas = mongo_shas - active_shas
    if stale_shas:
        res_del = med_col.delete_many({"sha256": {"$in": list(stale_shas)}})
        removed_stale_mongo = int(res_del.deleted_count)

    # Check orphan MinIO objects
    try:
        if mc.bucket_exists(MINIO_BUCKET):
            for obj in mc.list_objects(MINIO_BUCKET, recursive=True):
                if obj.object_name not in active_keys:
                    orphan_minio.append(obj.object_name)
                    if prune_orphan_minio:
                        try:
                            mc.remove_object(MINIO_BUCKET, obj.object_name)
                        except Exception:
                            pass
    except Exception:
        pass

    return {
        "ok": True,
        "outbox": outbox_res,
        "reconciledRegistry": reconciled_registry,
        "syncedMongoAssets": synced_mongo,
        "removedStaleMongo": removed_stale_mongo,
        "gcDeletedObjects": gc_deleted,
        "orphanMinioObjects": orphan_minio,
        "prunedOrphans": prune_orphan_minio,
    }


def upsert_unstructured_record(payload: Dict[str, Any]) -> Dict[str, Any]:
    entity_type = (payload.get("entityType") or "order").strip()
    entity_id = (payload.get("entityId") or "").strip()
    if not entity_id:
        raise ValueError("entityId is required")
    branch_code = payload.get("branch") or "HCM01"
    branch_id = CODE_TO_BRANCH_ID.get(branch_code, 1)
    tags = sorted({t.strip().lower() for t in (payload.get("tags") or []) if t and t.strip()})
    now = _now_iso()

    doc_set: Dict[str, Any] = {
        "branch_code": branch_code,
        "branch_id": branch_id,
        "title": payload.get("title") or f"{entity_type.upper()} {entity_id}",
        "summary": payload.get("summary") or "",
        "notes": payload.get("notes") or "",
        "tags": tags,
        "updated_at": now,
    }
    if payload.get("diagnostics") is not None:
        doc_set["diagnostics"] = payload["diagnostics"]
    if payload.get("author"):
        doc_set["author"] = payload["author"]

    db = get_mongo_db()
    db["unstructured_records"].update_one(
        {"entity_type": entity_type, "entity_id": entity_id},
        {"$setOnInsert": {"entity_type": entity_type, "entity_id": entity_id, "created_at": now}, "$set": doc_set},
        upsert=True,
    )
    saved = db["unstructured_records"].find_one({"entity_type": entity_type, "entity_id": entity_id}, {"_id": 0})
    return saved or {}


def get_unstructured_record(entity_type: str, entity_id: str) -> Optional[Dict[str, Any]]:
    return get_mongo_db()["unstructured_records"].find_one(
        {"entity_type": entity_type, "entity_id": entity_id},
        {"_id": 0},
    )


def seed_unstructured_defaults():
    # Seed sample binary photos into MinIO with SHA-256 deduplication
    assets_dir = BASE_DIR / "frontend" / "assets" / "products"
    media_specs = [
        ("PC-WHITE.jpg", "order", "DH-2611-083", "HN01", ["build-pc", "ryzen7-7800x3d", "white-setup", "stress-test"], "Ảnh bàn giao Build PC Ryzen 7 7800X3D đi dây gọn mặt sau"),
        ("GPU-NV4070S.webp", "warranty", "RMA-2611-12", "HCM01", ["rma", "rtx-4070-super", "re-quat", "asus"], "Ảnh chụp cận cảnh cụm quạt VGA RTX 4070 SUPER trước khi gửi hãng"),
        ("PC-BLACK.jpg", "order", "DH-2611-085", "HCM01", ["build-pc", "ryzen7-9800x3d", "rtx-5080", "aio-360"], "Ảnh nghiệm thu bộ PC Ryzen 7 9800X3D + RTX 5080 full đen"),
        ("MON-LG27GP850.jpg", "warranty", "RMA-2611-14", "HN01", ["rma", "dead-pixel", "nano-ips", "lg-27gp850"], "Ảnh chụp kiểm tra 2 điểm chết trên nền trắng màn hình LG 27GP850"),
        ("LAP-ROG16G.webp", "warranty", "RMA-2611-15", "HCM01", ["rma", "liquid-metal", "qua-nhiet", "rog-zephyrus"], "Ảnh vệ sinh tản nhiệt & tra keo Liquid Metal cho ASUS ROG Zephyrus G16"),
    ]

    uploaded_by_entity: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for fname, etype, eid, br, tags, caption in media_specs:
        fpath = assets_dir / fname
        if fpath.exists():
            try:
                up = upload_media_object(
                    raw_bytes=fpath.read_bytes(),
                    filename=fname,
                    entity_type=etype,
                    entity_id=eid,
                    branch_code=br,
                    tags=tags,
                    caption=caption,
                )
                uploaded_by_entity[(etype, eid)] = {**up, "caption": caption}
            except Exception:
                pass

    samples = [
        {
            "entityType": "order",
            "entityId": "DH-2611-083",
            "branch": "HN01",
            "title": "Build PC Ryzen 7 7800X3D · Đơn DH-2611-083",
            "summary": "Lắp ráp PC Gaming AM5 + test ổn định FurMark & Cinebench R23",
            "notes": "Kỹ thuật viên Vũ Ngọc Ánh & Trần Hữu Lộc hoàn tất đi dây trắng giấu nguồn. Nhiệt độ CPU max 69°C, RAM Corsair chạy XMP 6000MHz ổn định 30 phút không lỗi.",
            "tags": ["build-pc", "furmark", "am5", "ddr5-6000", "di-day-trang"],
            "author": "NV-06",
            "diagnostics": {"symptom": "Khách yêu cầu stress test 30 phút trước giao", "solution": "Pass FurMark 69°C & MemTest"},
        },
        {
            "entityType": "order",
            "entityId": "DH-2611-084",
            "branch": "HCM01",
            "title": "Nâng cấp VGA RTX 4070 SUPER + PSU 850W · Đơn DH-2611-084",
            "summary": "Lắp card ASUS Dual RTX 4070 SUPER và nguồn Corsair RM850e ATX 3.0",
            "notes": "Đã kiểm tra dây cấp nguồn 12VHPWR cắm khít hoàn toàn, cập nhật driver NVIDIA Studio mới nhất và chạy 3DMark Time Spy đạt 21.400 điểm.",
            "tags": ["vga", "rtx-4070s", "12vhpwr", "atx-3.0"],
            "author": "NV-02",
        },
        {
            "entityType": "order",
            "entityId": "DH-2611-085",
            "branch": "HCM01",
            "title": "Build PC Flagship Ryzen 7 9800X3D + RTX 5080 · Đơn DH-2611-085",
            "summary": "Lắp ráp cấu hình 4K Gaming & AI Local LLM kèm màn hình LG 2K 180Hz",
            "notes": "Cấu hình chạy tản nước AIO 360mm, test Cinebench R24 đạt 1385 điểm đa nhân, GPU RTX 5080 giữ 64°C dưới tải FurMark 4K. Đã cân chỉnh đường cong quạt siêu êm.",
            "tags": ["build-pc", "rtx-5080", "9800x3d", "furmark", "aio-360", "ai-llm"],
            "author": "NV-04",
            "diagnostics": {"symptom": "Yêu cầu tối ưu độ ồn < 38dB khi chạy AI & game 4K", "solution": "Chỉnh fan curve PWM & undervolt nhẹ -15mV"},
        },
        {
            "entityType": "order",
            "entityId": "DH-2611-086",
            "branch": "HN01",
            "title": "Bàn giao 2 Máy trạm Render Kiến trúc · Đơn DH-2611-086",
            "summary": "Lô 2 bộ PC Intel i7-14700K + 64GB DDR5 cho Công ty Kiến trúc V-Design",
            "notes": "Đã cài đặt sẵn Lumion, V-Ray, Blender Benchmark và kích hoạt XMP 6000MHz cho bộ RAM Kingston 64GB. Kèm biên bản nghiệm thu doanh nghiệp và hóa đơn VAT.",
            "tags": ["workstation", "doanh-nghiep", "blender", "render", "64gb-ddr5"],
            "author": "NV-05",
        },
        {
            "entityType": "order",
            "entityId": "DH-2611-087",
            "branch": "HCM01",
            "title": "Build PC Full Trắng NZXT H6 Flow · Đơn DH-2611-087",
            "summary": "Lắp vỏ kính panoramic trắng + tản nước DeepCool LS720 360mm ARGB",
            "notes": "Đi dây cáp nối dài màu trắng toàn bộ mặt trước, đồng bộ LED ARGB qua phần mềm MSI Mystic Light. Đang chờ hoàn tất test nhiệt 20 phút trước khi giao.",
            "tags": ["build-pc", "di-day-trang", "nzxt-h6", "aio-360", "argb"],
            "author": "NV-02",
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-12",
            "branch": "HCM01",
            "title": "Phiếu RMA-2611-12 · RTX 4070 SUPER kêu rè quạt",
            "summary": "Tiếp nhận bảo hành tiếng ồn bạc đạn quạt khi tải >75% RPM",
            "notes": "Kiểm tra thực tế tại phòng kỹ thuật CN-HCM01: quạt số 2 phát tiếng lạch cạch ở vòng tua 2200 RPM. Đã lập biên bản gửi trung tâm bảo hành ASUS Việt Nam.",
            "tags": ["rma", "re-quat", "bac-dan", "gui-hang", "gpu-nv4070s"],
            "author": "NV-02",
            "diagnostics": {"symptom": "Quạt kêu rè ở tải >75%", "solution": "Gửi hãng thay cụm tản fan mới"},
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-11",
            "branch": "HN01",
            "title": "Phiếu RMA-2611-11 · Mainboard MSI B650 không nhận khe RAM B2",
            "summary": "Chẩn đoán lỗi khe DIMM B2 trên MSI MAG B650 TOMAHAWK WIFI",
            "notes": "Đã vệ sinh chân socket AM5 bằng dung dịch chuyên dụng và test chéo thanh RAM Kingston, xác định khe B2 không lên POST (đèn vàng DRAM sáng).",
            "tags": ["rma", "mainboard", "ram-b2", "dram-led", "am5"],
            "author": "NV-04",
            "diagnostics": {"symptom": "Không nhận khe RAM B2, báo đèn vàng DRAM", "solution": "Đang test BIOS mới nhất & kiểm tra chân DIMM"},
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-13",
            "branch": "HCM01",
            "title": "Phiếu RMA-2611-13 · Nguồn Corsair RM850e sập nguồn & coil whine",
            "summary": "Kiểm tra sụt áp đường 12V và tiếng rít cuộn cảm (coil whine) khi full load",
            "notes": "Đo tải giả lập 750W bằng thiết bị test nguồn: đường +12V tụt xuống 11.1V và kích hoạt bảo vệ OCP sau 4 phút. Đề xuất đổi mới nguồn theo chính sách 84 tháng.",
            "tags": ["rma", "coil-whine", "sap-nguon", "psu-850w", "ocp"],
            "author": "NV-04",
            "diagnostics": {"symptom": "Sập nguồn khi tải GPU 100%, phát tiếng coil whine", "solution": "Đổi mới nguồn Corsair RM850e chính hãng"},
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-14",
            "branch": "HN01",
            "title": "Phiếu RMA-2611-14 · Màn hình LG 27GP850 có 2 điểm chết",
            "summary": "Kiểm tra tấm nền Nano IPS 2K 180Hz phát hiện 2 dead pixel góc phải",
            "notes": "Đã test trên 5 nền màu chuẩn (đỏ, xanh, lục, trắng, đen) và chụp ảnh lưu MinIO. Đủ điều kiện bảo hành thay tấm nền chính hãng LG Việt Nam.",
            "tags": ["rma", "dead-pixel", "man-hinh", "nano-ips", "lg-27gp850"],
            "author": "NV-06",
            "diagnostics": {"symptom": "2 điểm chết góc phải trên nền trắng", "solution": "Gửi TTBH LG thay tấm nền mới"},
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-15",
            "branch": "HCM01",
            "title": "Phiếu RMA-2611-15 · Laptop ROG Zephyrus G16 quá nhiệt 96°C",
            "summary": "Vệ sinh bụi quạt và tra lại keo tản nhiệt Liquid Metal cho CPU Ultra 9",
            "notes": "Sau khi vệ sinh heatsink và phủ lại lớp Liquid Metal chuẩn hãng, nhiệt độ CPU khi render Premiere giảm từ 96°C xuống còn 78°C, không còn throttle xung nhịp.",
            "tags": ["rma", "qua-nhiet", "liquid-metal", "ve-sinh-laptop", "rog-zephyrus"],
            "author": "NV-02",
            "diagnostics": {"symptom": "Quá nhiệt 96°C gây tụt xung khi render", "solution": "Hoàn tất tra keo Liquid Metal, nhiệt độ ổn định 78°C"},
        },
        {
            "entityType": "warranty",
            "entityId": "RMA-2611-16",
            "branch": "HN01",
            "title": "Phiếu RMA-2611-16 · SSD Samsung 990 PRO giảm tốc độ ghi",
            "summary": "Kiểm tra sức khỏe SMART 98% và cập nhật firmware qua Samsung Magician",
            "notes": "Test CrystalDiskMark trước bảo hành chỉ đạt 900MB/s ghi tuần tự do lỗi firmware cũ. Đã sao lưu dữ liệu khách và hẹn kiểm tra lại sau khi nạp firmware bản mới nhất.",
            "tags": ["rma", "ssd-nvme", "firmware", "samsung-990pro", "smart"],
            "author": "NV-05",
            "diagnostics": {"symptom": "Tốc độ ghi tụt còn 900MB/s", "solution": "Cập nhật firmware Samsung Magician & test lại"},
        },
        {
            "entityType": "product",
            "entityId": "TTY-PC-7800X3D",
            "branch": "HCM01",
            "title": "Hồ sơ kỹ thuật PC TechToYou Ryzen 7 7800X3D / RTX 5070",
            "summary": "Cấu hình tối ưu gaming 2K 180Hz với 3D V-Cache & tản nước AIO 360mm",
            "notes": "Hỗ trợ PBO Curve Optimizer -20mV giúp CPU mát hơn 6°C khi chơi CS2, Valorant và Cyberpunk 2077 bật DLSS Frame Generation.",
            "tags": ["3d-vcache", "gaming-2k", "aio-360", "dlss", "pbo"],
            "author": "NV-01",
        },
        {
            "entityType": "product",
            "entityId": "GPU-NV4070S",
            "branch": "HCM01",
            "title": "Đánh giá thực tế ASUS Dual GeForce RTX 4070 SUPER OC 12GB",
            "summary": "Hiệu năng tản nhiệt 2 quạt Axial-tech và điện năng tiêu thụ 220W",
            "notes": "Phù hợp vỏ Case M-ATX nhỏ gọn; nhiệt độ phòng máy lạnh duy trì 65°C khi render Blender và gaming 1440p Ultra.",
            "tags": ["rtx-4070s", "axial-tech", "2k-ultra", "blender"],
            "author": "NV-02",
        },
        {
            "entityType": "product",
            "entityId": "LAP-ROG16G",
            "branch": "HCM01",
            "title": "Hồ sơ kỹ thuật ASUS ROG Zephyrus G16 OLED 240Hz",
            "summary": "Màn hình ROG Nebula OLED 240Hz chuẩn màu 100% DCI-P3, mỏng nhẹ 1.85kg",
            "notes": "Hỗ trợ sạc nhanh Type-C PD 100W, tản nhiệt Tri-Fan kết hợp keo Liquid Metal. Rất phù hợp đồ họa di động, dựng phim 4K và gaming AAA.",
            "tags": ["oled-240hz", "liquid-metal", "rog-zephyrus", "dci-p3", "type-c-pd"],
            "author": "NV-01",
        },
    ]
    for s in samples:
        upsert_unstructured_record(s)

    rec_col = get_mongo_db()["unstructured_records"]
    for (etype, eid), up in uploaded_by_entity.items():
        rec_col.update_one(
            {"entity_type": etype, "entity_id": eid},
            {"$addToSet": {"media_refs": {"sha256": up["sha256"], "url": up["url"], "object_key": up["objectKey"], "caption": up["caption"]}}},
        )


def unified_search(
    q: str = "",
    branch_code: str = "ALL",
    entity_type: str = "ALL",
    bridge_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Federated search merging:
    - MongoDB ($text full-text search + tags + media_assets SHA-256)
    - PostgreSQL 3-node cluster (products + sharded orders/warranties/inventory)
    - MinIO S3 media objects
    """
    t0 = time.perf_counter()
    db = get_mongo_db()
    rec_col = db["unstructured_records"]
    med_col = db["media_assets"]
    kw = (q or "").strip()

    records_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def ensure_entry(etype: str, eid: str) -> Dict[str, Any]:
        k = (etype, eid)
        if k not in records_by_key:
            records_by_key[k] = {
                "entityType": etype,
                "entityId": eid,
                "branch": "HCM01",
                "title": f"{etype.upper()} {eid}",
                "matchSources": [],
                "score": 0.0,
                "structured": {},
                "unstructured": None,
                "media": [],
            }
        return records_by_key[k]

    # Pre-fetch media_assets once (eliminates N+1 MongoDB queries per result card)
    all_media_docs = list(med_col.find({}, {"_id": 0}))
    media_by_entity: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for m in all_media_docs:
        for link in (m.get("linked_entities") or []):
            et, ei = link.get("entity_type"), link.get("entity_id")
            if et and ei:
                media_by_entity.setdefault((et, ei), []).append(m)

    # 1. Search MongoDB unstructured_records ($text + regex partial fallback)
    mongo_filter: Dict[str, Any] = {}
    if branch_code and branch_code != "ALL":
        mongo_filter["branch_code"] = branch_code
    if entity_type and entity_type != "ALL":
        mongo_filter["entity_type"] = entity_type

    mongo_hits: List[Dict[str, Any]] = []
    if kw:
        # 1a. Native MongoDB $text search
        try:
            cursor = rec_col.find(
                {**mongo_filter, "$text": {"$search": kw}},
                {"_id": 0, "score": {"$meta": "textScore"}},
            ).sort([("score", {"$meta": "textScore"})]).limit(20)
            mongo_hits.extend(list(cursor))
        except Exception:
            pass

        # 1b. Regex partial fallback (helpful for Vietnamese diacritics / partial SKUs / hashtags)
        seen_ids = {(d["entity_type"], d["entity_id"]) for d in mongo_hits}
        clean_kw = kw.lstrip("#")
        rx = {"$regex": clean_kw, "$options": "i"}
        rx_cursor = rec_col.find(
            {
                **mongo_filter,
                "$or": [
                    {"title": rx},
                    {"summary": rx},
                    {"notes": rx},
                    {"tags": rx},
                    {"entity_id": rx},
                    {"diagnostics.symptom": rx},
                    {"diagnostics.solution": rx},
                ],
            },
            {"_id": 0},
        ).limit(20)
        for doc in rx_cursor:
            key = (doc["entity_type"], doc["entity_id"])
            if key not in seen_ids:
                doc["score"] = 1.0
                mongo_hits.append(doc)
                seen_ids.add(key)

        # 1c. Search MinIO media_assets in-memory (already fetched once) by SHA-256 / filename / caption / tags
        kw_low_media = clean_kw.lower()
        for m in all_media_docs:
            hay_m = " ".join([
                str(m.get("sha256") or ""),
                str(m.get("filename") or ""),
                str(m.get("caption") or ""),
                " ".join(m.get("tags") or []),
            ]).lower()
            if kw_low_media not in hay_m:
                continue
            for link in (m.get("linked_entities") or []):
                etype = link.get("entity_type")
                eid = link.get("entity_id")
                if not etype or not eid:
                    continue
                if branch_code != "ALL" and link.get("branch_code") != branch_code:
                    continue
                if entity_type != "ALL" and etype != entity_type:
                    continue
                ent = ensure_entry(etype, eid)
                ent["branch"] = link.get("branch_code") or ent["branch"]
                if "MinIO (SHA-256)" not in ent["matchSources"]:
                    ent["matchSources"].append("MinIO (SHA-256)")
                ent["score"] = max(ent["score"], 2.0)
                if not any(x["sha256"] == m["sha256"] for x in ent["media"]):
                    ent["media"].append({
                        "sha256": m["sha256"],
                        "url": f"/api/media/hash/{m['sha256']}",
                        "objectKey": m["object_key"],
                        "filename": m.get("filename"),
                        "sizeBytes": m.get("size_bytes", 0),
                        "caption": m.get("caption", ""),
                        "tags": m.get("tags", []),
                    })
    else:
        mongo_hits = list(rec_col.find(mongo_filter, {"_id": 0}).sort("updated_at", DESCENDING).limit(20))

    for doc in mongo_hits:
        ent = ensure_entry(doc["entity_type"], doc["entity_id"])
        ent["branch"] = doc.get("branch_code") or ent["branch"]
        ent["title"] = doc.get("title") or ent["title"]
        ent["score"] = max(ent["score"], float(doc.get("score") or 1.0))
        if "MongoDB ($text)" not in ent["matchSources"]:
            ent["matchSources"].append("MongoDB ($text)")
        ent["unstructured"] = {
            "summary": doc.get("summary", ""),
            "notes": doc.get("notes", ""),
            "tags": doc.get("tags", []),
            "diagnostics": doc.get("diagnostics"),
            "author": doc.get("author"),
            "updatedAt": doc.get("updated_at"),
        }
        for mr in (doc.get("media_refs") or []):
            if mr.get("sha256") and not any(x["sha256"] == mr["sha256"] for x in ent["media"]):
                ent["media"].append({
                    "sha256": mr["sha256"],
                    "url": mr.get("url") or f"/api/media/hash/{mr['sha256']}",
                    "objectKey": mr.get("object_key", ""),
                    "caption": mr.get("caption", ""),
                })

    # 2. Load PostgreSQL products ONCE (used for both pg_trgm search and enrichment)
    pg_products_map: Dict[str, Dict[str, Any]] = {}
    try:
        with connect_hq() as hq:
            for row in fetch_all(
                hq,
                "SELECT sku, name, category, brand, price, image FROM products WHERE NOT is_deleted ORDER BY price DESC",
            ):
                pg_products_map[row["sku"]] = {
                    "sku": row["sku"],
                    "name": row["name"],
                    "category": row["category"],
                    "brand": row["brand"],
                    "price": int(row["price"]) if row.get("price") is not None else 0,
                    "image": row.get("image") or "assets/products/PC-BLACK.jpg",
                }
    except Exception:
        pass

    if kw and entity_type in ("ALL", "product"):
        kw_low_p = kw.lower()
        matched_p = 0
        for p in pg_products_map.values():
            hay_p = f"{p['sku']} {p['name']} {p['brand']} {p['category']}".lower()
            if kw_low_p in hay_p:
                ent = ensure_entry("product", p["sku"])
                ent["title"] = p["name"]
                ent["score"] = max(ent["score"], 1.5)
                if "PostgreSQL (pg_trgm)" not in ent["matchSources"]:
                    ent["matchSources"].append("PostgreSQL (pg_trgm)")
                matched_p += 1
                if matched_p >= 10:
                    break

    # 3. Federate & Enrich every result with live PostgreSQL 3NF data + MinIO assets
    state = bridge_state or {}
    orders_map = {o["id"]: o for o in (state.get("orders") or [])}
    warranties_map = {w["id"]: w for w in (state.get("warranties") or [])}
    cust_map = {c["id"]: c for c in (state.get("customers") or [])}
    inv_map = state.get("inventory") or {}
    prods_by_sku = {p["sku"]: p for p in (state.get("customProducts") or [])}
    for k, ed in (state.get("productEdits") or {}).items():
        if k not in prods_by_sku:
            prods_by_sku[k] = {"sku": k, **ed}

    # Also catch orders/warranties matching kw in structured fields
    if kw:
        kw_low = kw.lower()
        if entity_type in ("ALL", "order"):
            for o in (state.get("orders") or []):
                if branch_code != "ALL" and o.get("branch") != branch_code:
                    continue
                cust = cust_map.get(o.get("customerId")) or {}
                hay = f"{o.get('id')} {o.get('orderType')} {o.get('status')} {cust.get('name', '')}".lower()
                if kw_low in hay:
                    ent = ensure_entry("order", o["id"])
                    ent["branch"] = o.get("branch", "HCM01")
                    if "PostgreSQL (Shard)" not in ent["matchSources"]:
                        ent["matchSources"].append("PostgreSQL (Shard)")
        if entity_type in ("ALL", "warranty"):
            for w in (state.get("warranties") or []):
                if branch_code != "ALL" and w.get("branch") != branch_code:
                    continue
                hay = f"{w.get('id')} {w.get('serial')} {w.get('issue')} {w.get('status')}".lower()
                if kw_low in hay:
                    ent = ensure_entry("warranty", w["id"])
                    ent["branch"] = w.get("branch", "HCM01")
                    if "PostgreSQL (Shard)" not in ent["matchSources"]:
                        ent["matchSources"].append("PostgreSQL (Shard)")

    # Batch-fetch any missing unstructured_records in 1 query (eliminates N+1 find_one)
    missing_or = [
        {"entity_type": et, "entity_id": ei}
        for (et, ei), ent in records_by_key.items()
        if ent["unstructured"] is None
    ]
    missing_docs_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if missing_or:
        for d in rec_col.find({"$or": missing_or}, {"_id": 0}):
            missing_docs_map[(d["entity_type"], d["entity_id"])] = d

    # Enrich each entry with PG + MinIO + Mongo
    results = []
    for (etype, eid), ent in records_by_key.items():
        # Attach any additional media_assets linked to this entity (from pre-fetched map)
        for m in media_by_entity.get((etype, eid), []):
            if not any(x["sha256"] == m["sha256"] for x in ent["media"]):
                ent["media"].append({
                    "sha256": m["sha256"],
                    "url": f"/api/media/hash/{m['sha256']}",
                    "objectKey": m["object_key"],
                    "filename": m.get("filename"),
                    "sizeBytes": m.get("size_bytes", 0),
                    "caption": m.get("caption", ""),
                    "tags": m.get("tags", []),
                })
            if "MinIO (S3)" not in ent["matchSources"] and not any("MinIO" in s for s in ent["matchSources"]):
                ent["matchSources"].append("MinIO (S3)")

        if ent["unstructured"] is None:
            mongo_doc = missing_docs_map.get((etype, eid))
            if mongo_doc:
                ent["unstructured"] = {
                    "summary": mongo_doc.get("summary", ""),
                    "notes": mongo_doc.get("notes", ""),
                    "tags": mongo_doc.get("tags", []),
                    "diagnostics": mongo_doc.get("diagnostics"),
                    "author": mongo_doc.get("author"),
                    "updatedAt": mongo_doc.get("updated_at"),
                }

        if etype == "order":
            o = orders_map.get(eid)
            if o:
                cust = cust_map.get(o.get("customerId")) or {}
                total = sum(int(i.get("qty", 1)) * float(i.get("price", 0)) for i in (o.get("items") or []))
                ent["branch"] = o.get("branch", ent["branch"])
                ent["structured"] = {
                    "status": o.get("status"),
                    "orderType": o.get("orderType"),
                    "customerId": o.get("customerId"),
                    "customerName": cust.get("name") or o.get("customerId") or "Khách lẻ",
                    "total": int(total),
                    "itemCount": len(o.get("items") or []),
                    "shardNode": o.get("_shardNode"),
                    "date": o.get("date"),
                }
                if not any("PostgreSQL" in s for s in ent["matchSources"]):
                    ent["matchSources"].append("PostgreSQL (3NF)")
        elif etype == "warranty":
            w = warranties_map.get(eid)
            if w:
                cust = cust_map.get(w.get("customerId")) or {}
                ent["branch"] = w.get("branch", ent["branch"])
                ent["structured"] = {
                    "serial": w.get("serial"),
                    "issue": w.get("issue"),
                    "status": w.get("status"),
                    "customerId": w.get("customerId"),
                    "customerName": cust.get("name") or w.get("customerId"),
                    "receivedDate": w.get("receivedDate"),
                }
                if not any("PostgreSQL" in s for s in ent["matchSources"]):
                    ent["matchSources"].append("PostgreSQL (3NF)")
        elif etype == "product":
            p = prods_by_sku.get(eid) or pg_products_map.get(eid)
            if p:
                inv_row = inv_map.get(eid) or {}
                ent["title"] = p.get("name") or ent["title"]
                ent["structured"] = {
                    "sku": eid,
                    "name": p.get("name") or ent["title"],
                    "category": p.get("category"),
                    "brand": p.get("brand"),
                    "price": p.get("price"),
                    "image": p.get("image") or (pg_products_map.get(eid) or {}).get("image") or "assets/products/PC-BLACK.jpg",
                    "totalStock": sum(inv_row.values()),
                    "branchStock": inv_row,
                }
                if not any("PostgreSQL" in s for s in ent["matchSources"]):
                    ent["matchSources"].append("PostgreSQL (3NF)")

        results.append(ent)

    results.sort(key=lambda x: x["score"], reverse=True)
    return {
        "query": kw,
        "count": len(results),
        "elapsedMs": round((time.perf_counter() - t0) * 1000, 1),
        "results": results[:30],
    }


def customer_safe_search(
    q: str = "",
    scope: str = "public",
    customer_id: str = "",
    bridge_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Safe customer-facing unstructured & unified search with strict privacy isolation:
    - scope='public': searches ONLY public product records (entity_type='product'),
      never exposing internal orders, RMA tickets, serials, or other customers' data.
    - scope='personal': requires a valid logged-in customer_id and strictly filters
      results to ONLY orders and RMA warranties owned by that customer_id.
    """
    clean_scope = (scope or "public").strip().lower()
    kw = (q or "").strip()
    state = bridge_state or {}

    if clean_scope == "personal":
        cid = (customer_id or "").strip()
        if not cid:
            return {
                "ok": False,
                "scope": "personal",
                "privacyEnforced": True,
                "query": kw,
                "count": 0,
                "results": [],
                "message": "Yêu cầu đăng nhập để tra cứu hồ sơ kỹ thuật cá nhân.",
            }

        owned_orders = {o["id"] for o in (state.get("orders") or []) if o.get("customerId") == cid and o.get("id")}
        owned_warranties = {w["id"] for w in (state.get("warranties") or []) if w.get("customerId") == cid and w.get("id")}

        if not owned_orders and not owned_warranties:
            return {
                "ok": True,
                "scope": "personal",
                "customerId": cid,
                "privacyEnforced": True,
                "query": kw,
                "count": 0,
                "results": [],
            }

        raw = unified_search(q=kw, branch_code="ALL", entity_type="ALL", bridge_state=state)
        filtered = []
        for item in raw.get("results") or []:
            et = item.get("entityType")
            eid = item.get("entityId")
            if (et == "order" and eid in owned_orders) or (et == "warranty" and eid in owned_warranties):
                # Strip internal staff author code before returning to customer
                un = item.get("unstructured")
                if isinstance(un, dict):
                    un = {k: v for k, v in un.items() if k != "author"}
                    item = {**item, "unstructured": un}
                filtered.append(item)

        return {
            "ok": True,
            "scope": "personal",
            "customerId": cid,
            "privacyEnforced": True,
            "query": kw,
            "count": len(filtered),
            "results": filtered[:20],
        }

    # Default: strict public scope (products ONLY)
    raw = unified_search(q=kw, branch_code="ALL", entity_type="product", bridge_state=state)
    pub_results = []
    for item in raw.get("results") or []:
        if item.get("entityType") != "product":
            continue
        un = item.get("unstructured")
        if isinstance(un, dict):
            un = {k: v for k, v in un.items() if k != "author"}
            item = {**item, "unstructured": un}
        pub_results.append(item)

    return {
        "ok": True,
        "scope": "public",
        "privacyEnforced": True,
        "query": kw,
        "count": len(pub_results),
        "results": pub_results[:12],
    }


def get_unstructured_cluster_stats() -> Dict[str, Any]:
    mongo_info: Dict[str, Any] = {"online": False}
    minio_info: Dict[str, Any] = {"online": False}
    pg_media_info: Dict[str, Any] = {"uniqueFiles": 0, "totalRefs": 0, "mediaLinks": 0}
    outbox_counts: Dict[str, int] = {"pending": 0, "done": 0, "failed": 0}

    try:
        client = get_mongo_client()
        db = client[MONGO_DB]
        db.command("ping")
        rec_cnt = db["unstructured_records"].count_documents({})
        med_cnt = db["media_assets"].count_documents({})
        rec_indexes = list(db["unstructured_records"].index_information().keys())
        med_indexes = list(db["media_assets"].index_information().keys())

        rs_info: Dict[str, Any] = {"enabled": False, "set": None, "primary": None, "members": [], "onlineMembers": 1, "totalMembers": 1}
        try:
            rs_status = client.admin.command("replSetGetStatus")
            members_out = []
            primary_host = None
            online_cnt = 0
            for m in (rs_status.get("members") or []):
                is_up = int(m.get("health", 0)) == 1
                if is_up:
                    online_cnt += 1
                if m.get("stateStr") == "PRIMARY":
                    primary_host = m.get("name")
                members_out.append({
                    "id": m.get("_id"),
                    "host": m.get("name"),
                    "state": m.get("stateStr"),
                    "health": is_up,
                    "self": bool(m.get("self", False)),
                })
            rs_info = {
                "enabled": True,
                "set": rs_status.get("set"),
                "primary": primary_host,
                "onlineMembers": online_cnt,
                "totalMembers": len(members_out),
                "members": members_out,
                "readPreference": "secondaryPreferred",
            }
        except Exception:
            pass

        mongo_info = {
            "online": True,
            "database": MONGO_DB,
            "port": 27017,
            "recordCount": rec_cnt,
            "mediaAssetCount": med_cnt,
            "indexes": rec_indexes + med_indexes,
            "replicaSet": rs_info,
        }
    except Exception as exc:
        mongo_info = {"online": False, "error": str(exc)}

    try:
        mc = get_minio_client()
        exists = mc.bucket_exists(MINIO_BUCKET)
        objs = list(mc.list_objects(MINIO_BUCKET, recursive=True)) if exists else []
        total_bytes = sum(o.size for o in objs)
        minio_info = {
            "online": True,
            "bucket": MINIO_BUCKET,
            "port": 9000,
            "consolePort": 9001,
            "objectCount": len(objs),
            "totalBytes": total_bytes,
        }
    except Exception as exc:
        minio_info = {"online": False, "error": str(exc)}

    try:
        with connect_hq() as hq:
            row = fetch_one(hq, "SELECT COUNT(*) AS u, COALESCE(SUM(ref_count), 0) AS r FROM media_registry WHERE NOT pending_delete")
            lrow = fetch_one(hq, "SELECT COUNT(*) AS c FROM media_links")
            if row:
                pg_media_info = {
                    "uniqueFiles": int(row["u"]),
                    "totalRefs": int(row["r"]),
                    "mediaLinks": int(lrow["c"]) if lrow else int(row["r"]),
                }
            ob_rows = fetch_all(hq, "SELECT status, COUNT(*) AS c FROM media_sync_outbox GROUP BY status")
            for obr in ob_rows:
                st = (obr.get("status") or "").lower()
                if st in outbox_counts:
                    outbox_counts[st] = int(obr["c"])
    except Exception:
        pass

    return {
        "mongodb": mongo_info,
        "minio": minio_info,
        "outbox": outbox_counts,
        "dedup": {
            "uniqueObjects": pg_media_info["uniqueFiles"],
            "totalReferences": pg_media_info["totalRefs"],
            "mediaLinks": pg_media_info["mediaLinks"],
            "savedDuplicates": max(0, pg_media_info["totalRefs"] - pg_media_info["uniqueFiles"]),
        },
    }
