import base64
import hashlib
import io
import json
import mimetypes
import re
import socket
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import psycopg2
from minio import Minio
from minio.commonconfig import Tags
from pymongo import ASCENDING, DESCENDING, HASHED, TEXT, MongoClient
from pymongo.errors import ConnectionFailure, OperationFailure
from urllib3.exceptions import HTTPError

from backend.config import (
    BRANCH_ID_TO_CODE,
    BRANCH_NODES,
    CODE_TO_BRANCH_ID,
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
    MINIO_STANDBY_ENDPOINT,
    MONGO_DB,
    MONGO_REPLICA_SET,
    MONGO_RS_MEMBERS,
    MONGO_URI,
    build_mongo_uri,
    get_node_branch,
)
from backend.db import (
    connect_branch,
    connect_hq,
    connect_hq_admin,
    execute,
    fetch_all,
    fetch_one,
    get_circuit_breaker,
)

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_CACHE_DIR = BASE_DIR / ".media_cache"

_mongo_client: Optional[MongoClient] = None
_minio_client: Optional[Minio] = None
_minio_standby_client: Optional[Minio] = None
_outbox_lock = threading.Lock()
_outbox_worker_started = False
_static_asset_hash_lock = threading.Lock()
_static_asset_hash_index: Optional[Dict[str, Tuple[Path, str]]] = None


def _is_endpoint_reachable(endpoint: str, breaker_name: str, timeout: float = 1.5) -> bool:
    ep = (endpoint or "").strip()
    if not ep:
        return False
    cb = get_circuit_breaker(breaker_name)
    if not cb.allow_request():
        return False
    parsed = urlsplit(ep if "://" in ep else f"http://{ep}")
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 9000)
    if not host:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            cb.record_success()
            return True
    except OSError as exc:
        cb.record_failure(str(exc))
        return False


def _is_minio_reachable(timeout: float = 1.5) -> bool:
    return _is_endpoint_reachable(MINIO_ENDPOINT, "minio", timeout=timeout)


def _is_minio_standby_reachable(timeout: float = 1.5) -> bool:
    if not MINIO_STANDBY_ENDPOINT:
        return False
    return _is_endpoint_reachable(MINIO_STANDBY_ENDPOINT, "minio-standby", timeout=timeout)


def _save_local_media_cache(sha256: str, blob: bytes, mime: str) -> None:
    """Content-addressed local disk cache so uploaded media stays readable if primary MinIO goes offline."""
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64 or not blob:
        return
    try:
        bucket_dir = MEDIA_CACHE_DIR / clean[:2]
        bucket_dir.mkdir(parents=True, exist_ok=True)
        data_file = bucket_dir / f"{clean}.bin"
        meta_file = bucket_dir / f"{clean}.mime"
        if not data_file.exists():
            data_file.write_bytes(blob)
        meta_file.write_text(mime or "application/octet-stream", encoding="utf-8")
    except Exception:
        pass


def _read_local_media_cache(sha256: str) -> Optional[Tuple[bytes, str]]:
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None
    try:
        data_file = MEDIA_CACHE_DIR / clean[:2] / f"{clean}.bin"
        if not data_file.is_file():
            return None
        meta_file = MEDIA_CACHE_DIR / clean[:2] / f"{clean}.mime"
        mime = meta_file.read_text(encoding="utf-8").strip() if meta_file.is_file() else "application/octet-stream"
        return data_file.read_bytes(), mime or "application/octet-stream"
    except Exception:
        return None


def _is_static_asset_path(val: Optional[str]) -> bool:
    s = str(val or "").strip()
    return s.startswith("assets/") or s.startswith("/assets/")


def _resolve_static_asset_file(asset_path: str) -> Optional[Path]:
    clean = str(asset_path or "").strip().lstrip("/")
    if not clean.startswith("assets/"):
        return None
    assets_root = (BASE_DIR / "frontend" / "assets").resolve()
    try:
        candidate = (BASE_DIR / "frontend" / clean).resolve()
        candidate.relative_to(assets_root)
    except Exception:
        return None
    return candidate if candidate.is_file() else None


def _get_static_asset_by_sha256(sha256: str) -> Optional[Tuple[bytes, str]]:
    """
    Server-side fallback for seeded product pictures: map SHA-256 directly to
    static files under frontend/assets/ so /api/media/hash/<sha256> still works
    even if MinIO (or PostgreSQL/MongoDB) cannot serve the object.
    """
    global _static_asset_hash_index
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None
    with _static_asset_hash_lock:
        if _static_asset_hash_index is None:
            idx: Dict[str, Tuple[Path, str]] = {}
            assets_root = BASE_DIR / "frontend" / "assets"
            if assets_root.exists():
                for fpath in sorted(assets_root.rglob("*")):
                    if not fpath.is_file():
                        continue
                    try:
                        raw = fpath.read_bytes()
                    except Exception:
                        continue
                    digest = hashlib.sha256(raw).hexdigest()
                    mime = mimetypes.guess_type(fpath.name)[0] or "application/octet-stream"
                    idx.setdefault(digest, (fpath, mime))
            _static_asset_hash_index = idx
        hit = _static_asset_hash_index.get(clean)
    if not hit:
        return None
    fpath, mime = hit
    try:
        if fpath.is_file():
            return fpath.read_bytes(), mime
    except Exception:
        return None
    return None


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


def get_minio_standby_client() -> Optional[Minio]:
    global _minio_standby_client
    if not MINIO_STANDBY_ENDPOINT:
        return None
    if _minio_standby_client is None:
        _minio_standby_client = Minio(
            MINIO_STANDBY_ENDPOINT,
            access_key=MINIO_ACCESS_KEY,
            secret_key=MINIO_SECRET_KEY,
            secure=False,
        )
    return _minio_standby_client


def _resolve_branch_id_and_code(branch_code: Optional[str]) -> Tuple[int, str]:
    raw = str(branch_code or "HCM01").strip().upper()
    if raw in CODE_TO_BRANCH_ID:
        bid = CODE_TO_BRANCH_ID[raw]
        return bid, BRANCH_ID_TO_CODE[bid]
    for bn in BRANCH_NODES:
        if raw == bn.branch_code.upper():
            return bn.branch_id, bn.code_id
    return 1, BRANCH_ID_TO_CODE.get(1, "HCM01")


def _resolve_branch_code(branch_id: Any, joined_code: Optional[str] = None) -> str:
    code = str(joined_code or "").strip().upper()
    if code:
        return code
    try:
        return BRANCH_ID_TO_CODE.get(int(branch_id), "HCM01")
    except Exception:
        return "HCM01"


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
            c = MongoClient(build_mongo_uri(host, direct=True), directConnection=True, serverSelectionTimeoutMS=3000)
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
    mongo_ok = False
    try:
        ensure_mongo_replica_set(timeout_sec=30)
        db = get_mongo_db()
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
        mongo_ok = True
    except Exception as exc:
        print(f"[TechCore MongoDB RS Warning] {exc}")

    if force_reseed:
        try:
            with connect_hq_admin() as hq:
                execute(
                    hq,
                    "TRUNCATE TABLE media_sync_outbox, media_link_tags, media_links, media_registry RESTART IDENTITY CASCADE",
                )
        except Exception as exc:
            print(f"[TechCore Media Reset Warning] {exc}")

    minio_ok = False
    if _is_minio_reachable(timeout=1.5):
        try:
            mc = get_minio_client()
            if not mc.bucket_exists(MINIO_BUCKET):
                mc.make_bucket(MINIO_BUCKET)
            minio_ok = True
        except Exception as exc:
            print(f"[TechCore MinIO Warning] {exc}")
    else:
        print(f"[TechCore MinIO Warning] MinIO unreachable at {MINIO_ENDPOINT}; keeping static asset paths.")

    if mongo_ok:
        try:
            if get_mongo_db()["unstructured_records"].count_documents({}) < 12:
                seed_unstructured_defaults()
            get_mongo_db()["unstructured_records"].update_one(
                {"entity_type": "warranty", "entity_id": "RMA-2611-14", "notes": {"$regex": "lưu MinIO"}},
                {
                    "$set": {
                        "notes": "Đã test trên 5 nền màu chuẩn (đỏ, xanh, lục, trắng, đen) và chụp ảnh lưu hồ sơ. Đủ điều kiện bảo hành thay tấm nền chính hãng LG Việt Nam."
                    }
                },
            )
        except Exception as exc:
            print(f"[TechCore Unstructured Seed Warning] {exc}")

    if minio_ok:
        try:
            migrate_seeded_product_images_to_minio()
        except Exception as exc:
            print(f"[TechCore Product Media Seed Warning] {exc}")
        try:
            backfill_product_media_blobs()
        except Exception as exc:
            print(f"[TechCore Product Media Replicate Warning] {exc}")

    # Flush any pending outbox items from previous runs or migration
    if mongo_ok:
        try:
            with connect_hq() as hq:  # Sự kiện từng bỏ cuộc vì MongoDB, MinIO ngừng lâu: cho thử lại
                execute(hq, "UPDATE media_sync_outbox SET status = 'PENDING', attempts = 0 WHERE status = 'FAILED'")
            process_media_outbox(limit=200)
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
            execute(
                hq,
                """
                DELETE FROM product_media_blobs
                WHERE sha256 = %s
                  AND NOT EXISTS (
                      SELECT 1 FROM media_links WHERE sha256 = %s AND entity_type = 'product'
                  )
                """,
                (sha256, sha256),
            )

    elif ev_type == "UNSTRUCTURED_RECORD_DELETE":
        entity_type = payload.get("entity_type")
        entity_id = payload.get("entity_id")
        if entity_type and entity_id:
            rec_col.delete_one({"entity_type": entity_type, "entity_id": entity_id})


def is_connectivity_error(exc: BaseException) -> bool:
    """Lỗi do mất liên lạc với MongoDB, MinIO hoặc PostgreSQL, khác với lỗi của chính dữ liệu cần ghi."""
    return isinstance(exc, (psycopg2.OperationalError, ConnectionFailure, HTTPError, OSError))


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
                if is_connectivity_error(exc):
                    # Giữ nguyên hàng đợi và thứ tự, lần chạy sau làm tiếp; mất liên lạc lâu không làm hỏng sự kiện
                    failed += 1
                    break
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


def mirror_media_to_standby(limit: int = 200) -> int:
    """Chép sang MinIO dự phòng các ảnh còn thiếu (ảnh có trước khi bật, hoặc tải lên lúc nút này ngừng)."""
    if not MINIO_STANDBY_ENDPOINT or not _is_minio_reachable() or not _is_minio_standby_reachable():
        return 0
    main, standby = get_minio_client(), get_minio_standby_client()
    if not main.bucket_exists(MINIO_BUCKET):
        return 0
    if not standby.bucket_exists(MINIO_BUCKET):
        standby.make_bucket(MINIO_BUCKET)
    have = {o.object_name for o in standby.list_objects(MINIO_BUCKET, recursive=True)}
    copied = 0
    for obj in main.list_objects(MINIO_BUCKET, recursive=True):
        if obj.object_name in have:
            continue
        resp = main.get_object(MINIO_BUCKET, obj.object_name)
        try:
            data = resp.read()
            mime = resp.headers.get("Content-Type") or "application/octet-stream"
        finally:
            resp.close()
            resp.release_conn()
        standby.put_object(MINIO_BUCKET, obj.object_name, io.BytesIO(data), length=len(data), content_type=mime)
        copied += 1
        if copied >= limit:
            break
    return copied


def start_media_outbox_worker(interval_sec: float = 5.0):
    """Start a lightweight background daemon thread to retry pending outbox events."""
    global _outbox_worker_started
    if _outbox_worker_started:
        return
    _outbox_worker_started = True

    def _loop():
        next_mirror = 0.0
        while True:
            time.sleep(interval_sec)
            try:
                process_media_outbox(limit=50)
            except Exception:
                pass
            if MINIO_STANDBY_ENDPOINT and time.monotonic() >= next_mirror:
                next_mirror = time.monotonic() + 60
                try:
                    mirror_media_to_standby()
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
    flush_outbox: bool = True,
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
    branch_id, effective_branch_code = _resolve_branch_id_and_code(branch_code)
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
        s3_tags["branch"] = effective_branch_code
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
                "x-amz-meta-branch": effective_branch_code,
            },
            tags=s3_tags,
        )

    # Local content-addressed cache + optional standby MinIO mirror (reduces HQ MinIO SPOF)
    _save_local_media_cache(sha256, blob, mime)
    if MINIO_STANDBY_ENDPOINT and _is_minio_standby_reachable(timeout=1.0):
        try:
            sm = get_minio_standby_client()
            if sm is not None:
                if not sm.bucket_exists(MINIO_BUCKET):
                    sm.make_bucket(MINIO_BUCKET)
                try:
                    sm.stat_object(MINIO_BUCKET, object_key)
                except Exception:
                    sm.put_object(
                        MINIO_BUCKET,
                        object_key,
                        io.BytesIO(blob),
                        length=len(blob),
                        content_type=mime,
                    )
        except Exception:
            pass

    # 2. Single PostgreSQL ACID transaction: media_registry + media_links + media_link_tags + media_sync_outbox
    outbox_payload = {
        "object_key": object_key,
        "filename": filename,
        "mime_type": mime,
        "size_bytes": len(blob),
        "entity_type": entity_type,
        "entity_id": entity_id,
        "branch_code": effective_branch_code,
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
            INSERT INTO media_links (sha256, entity_type, entity_id, branch_id, filename, caption, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (sha256, entity_type, entity_id) DO UPDATE
            SET branch_id = EXCLUDED.branch_id,
                filename = EXCLUDED.filename,
                caption = EXCLUDED.caption,
                updated_at = NOW()
            """,
            (sha256, entity_type, entity_id, branch_id, filename, effective_caption),
        )

        if clean_tags:
            execute(
                hq,
                """
                DELETE FROM media_link_tags
                WHERE sha256 = %s AND entity_type = %s AND entity_id = %s
                  AND NOT (tag = ANY(%s))
                """,
                (sha256, entity_type, entity_id, clean_tags),
            )
            for tag_val in clean_tags:
                execute(
                    hq,
                    """
                    INSERT INTO media_link_tags (sha256, entity_type, entity_id, tag)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (sha256, entity_type, entity_id, tag) DO NOTHING
                    """,
                    (sha256, entity_type, entity_id, tag_val),
                )
        else:
            execute(
                hq,
                """
                DELETE FROM media_link_tags
                WHERE sha256 = %s AND entity_type = %s AND entity_id = %s
                """,
                (sha256, entity_type, entity_id),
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

        # Replicate public product images to all branch shards via pub_global_catalog -> product_media_blobs
        if str(entity_type or "").strip().lower() == "product":
            execute(
                hq,
                """
                INSERT INTO product_media_blobs (sha256, mime_type, size_bytes, media_blob, updated_at)
                VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (sha256) DO UPDATE
                SET mime_type = EXCLUDED.mime_type,
                    size_bytes = EXCLUDED.size_bytes,
                    media_blob = EXCLUDED.media_blob,
                    updated_at = NOW()
                """,
                (sha256, mime, len(blob), psycopg2.Binary(blob)),
            )

    # 3. Best-effort immediate outbox flush (if MongoDB is momentarily down, background worker retries)
    mongo_synced = False
    if flush_outbox:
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
        "hqSynced": True,
        "queuedForHq": False,
    }


def upload_media_with_branch_fallback(
    raw_bytes: Optional[bytes] = None,
    data_url: Optional[str] = None,
    filename: str = "upload.jpg",
    entity_type: str = "general",
    entity_id: str = "UNASSIGNED",
    branch_code: str = "HCM01",
    tags: Optional[List[str]] = None,
    caption: str = "",
    flush_outbox: bool = True,
    expected_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Upload media via HQ (MinIO + pg-hq + MongoDB) when reachable; if pg-hq or MinIO
    is unreachable (Case b: branch-only autonomy), durably queue the image blob in the
    branch shard's `branch_hq_outbox` keyed by content SHA-256 so retries are idempotent
    and background forwarding delivers it to HQ exactly once.
    """
    blob, mime, ext = _parse_data_url_or_bytes(raw_bytes, data_url, filename)
    if not blob:
        raise ValueError("Tệp hình ảnh trống.")
    sha256 = hashlib.sha256(blob).hexdigest()
    if expected_sha256 and str(expected_sha256).strip().lower() != sha256:
        raise ValueError("Nội dung tệp hình ảnh không khớp, vui lòng chọn lại ảnh.")

    clean_tags = sorted({t.strip().lower() for t in (tags or []) if t and t.strip()})
    effective_branch = str(branch_code or "HCM01").strip().upper()
    branch_id = CODE_TO_BRANCH_ID.get(effective_branch, 1)
    effective_caption = caption or filename
    object_key = f"objects/sha256/{sha256[:2]}/{sha256}{ext}"

    if _is_minio_reachable(timeout=1.5):
        try:
            return upload_media_object(
                raw_bytes=blob,
                filename=filename,
                entity_type=entity_type,
                entity_id=entity_id,
                branch_code=effective_branch,
                tags=clean_tags,
                caption=effective_caption,
                flush_outbox=flush_outbox,
            )
        except ValueError:
            raise
        except Exception as exc:
            print(f"[TechCore Branch Media Fallback] HQ/MinIO unavailable, queueing on branch {effective_branch}: {exc}")

    event_type = "WARRANTY_PHOTO_SYNC" if str(entity_type).strip().lower() == "warranty" else "MEDIA_UPLOAD_SYNC"
    idem_key = f"media:{branch_id}:{str(entity_type).strip().lower()}:{entity_id}:{sha256}"
    payload = {
        "sha256": sha256,
        "object_key": object_key,
        "filename": filename,
        "mime_type": mime,
        "ext": ext,
        "size_bytes": len(blob),
        "entity_type": str(entity_type).strip().lower(),
        "entity_id": entity_id,
        "branch_code": effective_branch,
        "branch_id": branch_id,
        "tags": clean_tags,
        "caption": effective_caption,
    }

    with connect_branch(branch_id) as cn:
        existing = fetch_one(
            cn,
            "SELECT event_id, status FROM branch_hq_outbox WHERE idempotency_key = %s FOR UPDATE",
            (idem_key,),
        )
        deduplicated = existing is not None
        if existing:
            if existing.get("status") != "SYNCED":
                execute(
                    cn,
                    """
                    UPDATE branch_hq_outbox
                    SET payload = %s::jsonb,
                        media_blob = COALESCE(media_blob, %s),
                        status = 'PENDING',
                        last_error = NULL
                    WHERE event_id = %s
                    """,
                    (json.dumps(payload), psycopg2.Binary(blob), existing["event_id"]),
                )
        else:
            execute(
                cn,
                """
                INSERT INTO branch_hq_outbox (
                    branch_id, idempotency_key, event_type, entity_id, payload, media_blob, status
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, %s, 'PENDING')
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                (branch_id, idem_key, event_type, entity_id, json.dumps(payload), psycopg2.Binary(blob)),
            )

    return {
        "ok": True,
        "url": f"/api/media/hash/{sha256}",
        "sha256": sha256,
        "objectKey": object_key,
        "mimeType": mime,
        "sizeBytes": len(blob),
        "deduplicated": deduplicated,
        "refCount": 1,
        "mongoSynced": False,
        "hqSynced": False,
        "queuedForHq": True,
    }


def migrate_seeded_product_images_to_minio() -> Dict[str, Any]:
    """
    Idempotently upload sample product pictures (still pointing at assets/...) into MinIO
    using the exact same upload_media_object pipeline (media_registry + media_links + outbox)
    with entity_type='product', entity_id=SKU, and update products on pg-hq so they replicate
    to branch shards. Never overwrites user-changed images; skips cleanly if MinIO is down.
    """
    if not _is_minio_reachable(timeout=1.5):
        return {"ok": False, "skipped": True, "reason": "minio_unreachable", "updated": 0}

    try:
        mc = get_minio_client()
        if not mc.bucket_exists(MINIO_BUCKET):
            mc.make_bucket(MINIO_BUCKET)
    except Exception as exc:
        print(f"[TechCore Product Media Seed Warning] MinIO unavailable: {exc}")
        return {"ok": False, "skipped": True, "reason": str(exc), "updated": 0}

    try:
        with connect_hq() as hq:
            rows = fetch_all(
                hq,
                "SELECT sku, name, category, brand, image, media FROM products WHERE NOT is_deleted ORDER BY sku",
            )
    except Exception as exc:
        print(f"[TechCore Product Media Seed Warning] pg-hq unavailable: {exc}")
        return {"ok": False, "skipped": True, "reason": str(exc), "updated": 0}

    updated_count = 0
    uploaded_count = 0
    file_bytes_cache: Dict[Path, bytes] = {}

    for r in rows:
        sku = str(r.get("sku") or "").strip()
        if not sku:
            continue
        cur_image = str(r.get("image") or "").strip()
        raw_media = r.get("media")
        if isinstance(raw_media, dict):
            cur_media = dict(raw_media)
        elif isinstance(raw_media, str):
            try:
                cur_media = json.loads(raw_media) or {}
            except Exception:
                cur_media = {}
        else:
            cur_media = {}
        cur_gallery = cur_media.get("gallery") if isinstance(cur_media.get("gallery"), list) else []

        needs_main = _is_static_asset_path(cur_image)
        needs_gallery = any(_is_static_asset_path(g) for g in cur_gallery)
        if not needs_main and not needs_gallery:
            continue

        tags = [t for t in [str(r.get("category") or "").strip(), str(r.get("brand") or "").strip(), "product"] if t]
        caption = str(r.get("name") or sku)
        url_by_static_for_sku: Dict[str, str] = {}

        def _upload_static_for_sku(asset_path: str) -> Optional[str]:
            nonlocal uploaded_count
            norm_key = asset_path.strip().lstrip("/")
            if norm_key in url_by_static_for_sku:
                return url_by_static_for_sku[norm_key]
            fpath = _resolve_static_asset_file(asset_path)
            if not fpath:
                return None
            raw = file_bytes_cache.get(fpath)
            if raw is None:
                raw = fpath.read_bytes()
                file_bytes_cache[fpath] = raw
            up = upload_media_object(
                raw_bytes=raw,
                filename=fpath.name,
                entity_type="product",
                entity_id=sku,
                branch_code="HCM01",
                tags=tags,
                caption=caption,
                flush_outbox=False,
            )
            uploaded_count += 1
            url_by_static_for_sku[norm_key] = up["url"]
            return up["url"]

        new_image = cur_image
        if needs_main:
            try:
                migrated_url = _upload_static_for_sku(cur_image)
                if migrated_url:
                    new_image = migrated_url
            except Exception as exc:
                print(f"[TechCore Product Media Seed Warning] Failed uploading {cur_image} for {sku}: {exc}")
                return {"ok": False, "skipped": True, "reason": str(exc), "updated": updated_count}

        new_gallery = list(cur_gallery)
        if needs_gallery:
            replaced_gallery: List[str] = []
            for g in cur_gallery:
                if _is_static_asset_path(g):
                    try:
                        g_url = _upload_static_for_sku(str(g))
                        replaced_gallery.append(g_url or str(g))
                    except Exception as exc:
                        print(f"[TechCore Product Media Seed Warning] Failed uploading gallery {g} for {sku}: {exc}")
                        replaced_gallery.append(str(g))
                else:
                    replaced_gallery.append(g)
            new_gallery = replaced_gallery

        if new_image != cur_image or new_gallery != cur_gallery:
            next_media = {**cur_media, "image": new_image, "gallery": new_gallery}
            with connect_hq() as hq:
                if needs_main and new_image != cur_image:
                    # Only replace image if it still points at assets/... (never overwrite user-changed image)
                    execute(
                        hq,
                        """
                        UPDATE products
                        SET image = CASE
                                WHEN image LIKE 'assets/%%' OR image LIKE '/assets/%%' THEN %s
                                ELSE image
                            END,
                            media = CASE
                                WHEN image LIKE 'assets/%%' OR image LIKE '/assets/%%' THEN %s::jsonb
                                ELSE jsonb_set(COALESCE(media, '{}'::jsonb), '{gallery}', %s::jsonb, TRUE)
                            END,
                            updated_at = NOW()
                        WHERE sku = %s
                        """,
                        (new_image, json.dumps(next_media), json.dumps(new_gallery), sku),
                    )
                else:
                    execute(
                        hq,
                        """
                        UPDATE products
                        SET media = jsonb_set(COALESCE(media, '{}'::jsonb), '{gallery}', %s::jsonb, TRUE),
                            updated_at = NOW()
                        WHERE sku = %s
                        """,
                        (json.dumps(new_gallery), sku),
                    )
            updated_count += 1

    if uploaded_count > 0:
        try:
            process_media_outbox(limit=max(200, uploaded_count + 20))
        except Exception:
            pass

    return {"ok": True, "skipped": False, "updated": updated_count, "uploaded": uploaded_count}


def get_media_links_for_hash(sha256: str) -> List[Dict[str, Any]]:
    """Return linked entities for a media SHA-256 (used to enforce access control on private order/warranty photos)."""
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return []
    links: List[Dict[str, Any]] = []
    try:
        with connect_hq() as hq:
            rows = fetch_all(
                hq,
                """
                SELECT ml.entity_type, ml.entity_id, ml.branch_id, b.code_id AS branch_code
                FROM media_links ml
                LEFT JOIN branches b ON b.branch_id = ml.branch_id
                WHERE ml.sha256 = %s
                """,
                (clean,),
            )
            links = [
                {
                    "entity_type": str(r.get("entity_type") or "").strip().lower(),
                    "entity_id": str(r.get("entity_id") or "").strip(),
                    "branch_code": _resolve_branch_code(r.get("branch_id"), r.get("branch_code")),
                }
                for r in rows
            ]
    except Exception:
        links = []
    if not links:
        try:
            doc = get_mongo_db()["media_assets"].find_one({"sha256": clean}, {"_id": 0, "linked_entities": 1})
            if doc and isinstance(doc.get("linked_entities"), list):
                links = [
                    {
                        "entity_type": str(x.get("entity_type") or "").strip().lower(),
                        "entity_id": str(x.get("entity_id") or "").strip(),
                        "branch_code": str(x.get("branch_code") or "").strip().upper(),
                    }
                    for x in doc["linked_entities"]
                ]
        except Exception:
            pass

    # Also include branch-queued media (Case b: uploaded while HQ was unreachable)
    seen = {(lk["entity_type"], lk["entity_id"], lk["branch_code"]) for lk in links}
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                q_rows = fetch_all(
                    cn,
                    """
                    SELECT payload FROM branch_hq_outbox
                    WHERE event_type IN ('WARRANTY_PHOTO_SYNC', 'MEDIA_UPLOAD_SYNC')
                      AND payload->>'sha256' = %s
                    """,
                    (clean,),
                )
                for qr in q_rows:
                    p = qr.get("payload") or {}
                    if isinstance(p, str):
                        try:
                            p = json.loads(p)
                        except Exception:
                            p = {}
                    et = str(p.get("entity_type") or "warranty").strip().lower()
                    eid = str(p.get("entity_id") or "").strip()
                    bc = str(p.get("branch_code") or bn.code_id).strip().upper()
                    key = (et, eid, bc)
                    if eid and key not in seen:
                        seen.add(key)
                        links.append({"entity_type": et, "entity_id": eid, "branch_code": bc})
        except Exception:
            continue
    return links


def get_warranty_photos_map(branch_code: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    """
    Build {warranty_id: [{sha256, url, filename, caption, tags, branch, pendingHqSync, createdAt}]}
    merging HQ media_links (or MongoDB fallback) with branch_hq_outbox pending warranty photos.
    """
    branch_filter = str(branch_code or "").strip().upper()
    if branch_filter == "ALL":
        branch_filter = ""

    by_warranty: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def _add_photo(wid: str, item: Dict[str, Any], prefer_existing: bool = False):
        if not wid or not item.get("sha256"):
            return
        bucket = by_warranty.setdefault(wid, {})
        sha = item["sha256"]
        if sha in bucket and prefer_existing:
            return
        bucket[sha] = item

    # 1. HQ media_links + media_link_tags + branches (SSOT)
    hq_loaded = False
    try:
        with connect_hq() as hq:
            base_select = """
                SELECT
                    ml.sha256,
                    ml.entity_id,
                    ml.branch_id,
                    b.code_id AS branch_code,
                    ml.filename,
                    ml.caption,
                    COALESCE(
                        (
                            SELECT array_agg(mlt.tag ORDER BY mlt.tag)
                            FROM media_link_tags mlt
                            WHERE mlt.sha256 = ml.sha256
                              AND mlt.entity_type = ml.entity_type
                              AND mlt.entity_id = ml.entity_id
                        ),
                        ARRAY[]::text[]
                    ) AS tags,
                    ml.created_at
                FROM media_links ml
                LEFT JOIN branches b ON b.branch_id = ml.branch_id
                WHERE ml.entity_type = 'warranty'
            """
            if branch_filter:
                filter_bid = CODE_TO_BRANCH_ID.get(branch_filter)
                if filter_bid is not None:
                    rows = fetch_all(
                        hq,
                        base_select + " AND ml.branch_id = %s ORDER BY ml.created_at DESC",
                        (filter_bid,),
                    )
                else:
                    rows = fetch_all(
                        hq,
                        base_select + " AND UPPER(b.code_id) = %s ORDER BY ml.created_at DESC",
                        (branch_filter,),
                    )
            else:
                rows = fetch_all(
                    hq,
                    base_select + " ORDER BY ml.created_at DESC",
                )
            hq_loaded = True
            for r in rows:
                sha = str(r.get("sha256") or "").strip().lower()
                wid = str(r.get("entity_id") or "").strip()
                raw_tags = r.get("tags")
                if isinstance(raw_tags, str):
                    try:
                        raw_tags = json.loads(raw_tags)
                    except Exception:
                        raw_tags = []
                tags_list = [str(t) for t in raw_tags if t] if isinstance(raw_tags, (list, tuple)) else []
                created_at = r.get("created_at")
                _add_photo(
                    wid,
                    {
                        "sha256": sha,
                        "url": f"/api/media/hash/{sha}",
                        "filename": str(r.get("filename") or "anh-bao-hanh.jpg"),
                        "caption": str(r.get("caption") or ""),
                        "tags": tags_list,
                        "branch": _resolve_branch_code(r.get("branch_id"), r.get("branch_code")),
                        "pendingHqSync": False,
                        "createdAt": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at or ""),
                    },
                )
    except Exception:
        hq_loaded = False

    # 2. MongoDB fallback if HQ PostgreSQL is offline
    if not hq_loaded:
        try:
            q_filter: Dict[str, Any] = {"linked_entities.entity_type": "warranty"}
            if branch_filter:
                q_filter["linked_entities.branch_code"] = branch_filter
            for doc in get_mongo_db()["media_assets"].find(q_filter, {"_id": 0}):
                sha = str(doc.get("sha256") or "").strip().lower()
                for lk in (doc.get("linked_entities") or []):
                    if str(lk.get("entity_type") or "").lower() != "warranty":
                        continue
                    bc = str(lk.get("branch_code") or "").strip().upper()
                    if branch_filter and bc != branch_filter:
                        continue
                    wid = str(lk.get("entity_id") or "").strip()
                    _add_photo(
                        wid,
                        {
                            "sha256": sha,
                            "url": f"/api/media/hash/{sha}",
                            "filename": str(doc.get("filename") or "anh-bao-hanh.jpg"),
                            "caption": str(doc.get("caption") or ""),
                            "tags": doc.get("tags") if isinstance(doc.get("tags"), list) else [],
                            "branch": bc,
                            "pendingHqSync": False,
                            "createdAt": str(doc.get("created_at") or ""),
                        },
                    )
        except Exception:
            pass

    # 3. Branch shard pending warranty photo queue (Case b)
    target_nodes = [bn for bn in BRANCH_NODES if not branch_filter or bn.code_id == branch_filter]
    for bn in target_nodes:
        try:
            with connect_branch(bn.branch_id) as cn:
                q_rows = fetch_all(
                    cn,
                    """
                    SELECT entity_id, payload, status, created_at
                    FROM branch_hq_outbox
                    WHERE event_type = 'WARRANTY_PHOTO_SYNC' AND status <> 'FAILED'
                    ORDER BY created_at DESC
                    """,
                )
                for qr in q_rows:
                    p = qr.get("payload") or {}
                    if isinstance(p, str):
                        try:
                            p = json.loads(p)
                        except Exception:
                            p = {}
                    sha = str(p.get("sha256") or "").strip().lower()
                    wid = str(qr.get("entity_id") or p.get("entity_id") or "").strip()
                    created_at = qr.get("created_at")
                    _add_photo(
                        wid,
                        {
                            "sha256": sha,
                            "url": f"/api/media/hash/{sha}",
                            "filename": str(p.get("filename") or "anh-bao-hanh.jpg"),
                            "caption": str(p.get("caption") or ""),
                            "tags": p.get("tags") if isinstance(p.get("tags"), list) else [],
                            "branch": str(p.get("branch_code") or bn.code_id).strip().upper(),
                            "pendingHqSync": str(qr.get("status") or "").upper() != "SYNCED",
                            "createdAt": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at or ""),
                        },
                        prefer_existing=True,
                    )
        except Exception:
            continue

    return {wid: list(sha_map.values()) for wid, sha_map in by_warranty.items()}


def get_warranty_photos(warranty_id: str, branch_code: Optional[str] = None) -> List[Dict[str, Any]]:
    wid = str(warranty_id or "").strip()
    if not wid:
        return []
    return get_warranty_photos_map(branch_code=branch_code).get(wid, [])


def get_media_links_for_entity(entity_type: str, entity_id: str) -> List[Dict[str, Any]]:
    """Return all media link rows (including branch_code) associated with an entity."""
    et = str(entity_type or "").strip().lower()
    eid = str(entity_id or "").strip()
    if not et or not eid:
        return []
    try:
        with connect_hq() as hq:
            rows = fetch_all(
                hq,
                """
                SELECT ml.sha256, ml.entity_type, ml.entity_id, ml.branch_id, b.code_id AS branch_code
                FROM media_links ml
                LEFT JOIN branches b ON b.branch_id = ml.branch_id
                WHERE ml.entity_type = %s AND ml.entity_id = %s
                """,
                (et, eid),
            )
            return [
                {
                    "sha256": str(r.get("sha256") or ""),
                    "entity_type": str(r.get("entity_type") or "").strip().lower(),
                    "entity_id": str(r.get("entity_id") or "").strip(),
                    "branch_code": _resolve_branch_code(r.get("branch_id"), r.get("branch_code")),
                }
                for r in rows
            ]
    except Exception:
        return []


def is_static_asset_hash(sha256: str) -> bool:
    return _get_static_asset_by_sha256(sha256) is not None


def _ordered_branch_ids_for_node() -> List[int]:
    """Prefer this node's own branch shard first (when NODE_BRANCH is set), then other shards."""
    node_branch = get_node_branch()
    ordered: List[int] = []
    if node_branch and node_branch in CODE_TO_BRANCH_ID:
        ordered.append(CODE_TO_BRANCH_ID[node_branch])
    for bn in BRANCH_NODES:
        if bn.branch_id not in ordered:
            ordered.append(bn.branch_id)
    return ordered


def backfill_product_media_blobs() -> Dict[str, Any]:
    """
    Ensure every product image currently referenced in `media_links (entity_type='product')`
    has its binary stored in `product_media_blobs` on `pg-hq` so PostgreSQL Logical Replication
    replicates all product images to every branch shard (`pg-cn1`, `pg-cn2`).
    """
    synced = 0
    try:
        with connect_hq() as hq:
            missing = fetch_all(
                hq,
                """
                SELECT DISTINCT mr.sha256, mr.object_key, mr.mime_type
                FROM media_registry mr
                JOIN media_links ml ON ml.sha256 = mr.sha256
                WHERE ml.entity_type = 'product'
                  AND NOT EXISTS (
                      SELECT 1 FROM product_media_blobs pmb WHERE pmb.sha256 = mr.sha256
                  )
                """,
            )
    except Exception as exc:
        return {"ok": False, "synced": 0, "error": str(exc)}

    if not missing:
        return {"ok": True, "synced": 0}

    mc = get_minio_client() if _is_minio_reachable(timeout=1.5) else None
    for row in missing:
        sha = str(row.get("sha256") or "").strip().lower()
        obj_key = row.get("object_key")
        mime = str(row.get("mime_type") or "image/jpeg")
        blob: Optional[bytes] = None
        if mc is not None and obj_key:
            try:
                resp = mc.get_object(MINIO_BUCKET, obj_key)
                try:
                    blob = resp.read()
                finally:
                    resp.close()
                    resp.release_conn()
            except Exception:
                blob = None
        if blob is None:
            cached = _read_local_media_cache(sha)
            if cached:
                blob, mime = cached
        if blob is None:
            static_hit = _get_static_asset_by_sha256(sha)
            if static_hit:
                blob, mime = static_hit
        if not blob:
            continue
        try:
            with connect_hq() as hq:
                execute(
                    hq,
                    """
                    INSERT INTO product_media_blobs (sha256, mime_type, size_bytes, media_blob, updated_at)
                    VALUES (%s, %s, %s, %s, NOW())
                    ON CONFLICT (sha256) DO NOTHING
                    """,
                    (sha, mime, len(blob), psycopg2.Binary(blob)),
                )
            synced += 1
        except Exception:
            continue
    return {"ok": True, "synced": synced}


def is_replicated_product_media_hash(sha256: str) -> bool:
    """
    Return True if `sha256` exists in the replicated `product_media_blobs` table.
    Checks local branch shard(s) first so branch POS servers can authorize public product images
    even when `pg-hq` and HQ MinIO are offline.
    """
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return False
    for bid in _ordered_branch_ids_for_node():
        try:
            with connect_branch(bid) as cn:
                if fetch_one(cn, "SELECT 1 AS ok FROM product_media_blobs WHERE sha256 = %s", (clean,)):
                    return True
        except Exception:
            continue
    try:
        with connect_hq(read_only=True) as hq:
            if fetch_one(hq, "SELECT 1 AS ok FROM product_media_blobs WHERE sha256 = %s", (clean,)):
                return True
    except Exception:
        pass
    return False


def _get_replicated_product_media_blob(sha256: str) -> Optional[Tuple[bytes, str]]:
    """Read replicated product image binary from local branch shard(s) first, then HQ."""
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None
    for bid in _ordered_branch_ids_for_node():
        try:
            with connect_branch(bid) as cn:
                r = fetch_one(cn, "SELECT media_blob, mime_type FROM product_media_blobs WHERE sha256 = %s", (clean,))
                if r and r.get("media_blob") is not None:
                    return bytes(r["media_blob"]), str(r.get("mime_type") or "image/jpeg")
        except Exception:
            continue
    try:
        with connect_hq(read_only=True) as hq:
            r = fetch_one(hq, "SELECT media_blob, mime_type FROM product_media_blobs WHERE sha256 = %s", (clean,))
            if r and r.get("media_blob") is not None:
                return bytes(r["media_blob"]), str(r.get("mime_type") or "image/jpeg")
    except Exception:
        pass
    return None


def get_media_stream(sha256: str) -> Optional[Tuple[bytes, str]]:
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None

    # On branch-locked nodes (POS/branch autonomy), serve replicated product images directly from local shard first
    if get_node_branch():
        replicated_local = _get_replicated_product_media_blob(clean)
        if replicated_local is not None:
            return replicated_local

    row = None
    try:
        with connect_hq(read_only=True) as hq:
            row = fetch_one(hq, "SELECT object_key, mime_type FROM media_registry WHERE sha256 = %s", (clean,))
    except Exception:
        row = None

    object_key = None
    mime = "image/jpeg"
    if not row:
        try:
            doc = get_mongo_db()["media_assets"].find_one({"sha256": clean})
            if doc:
                object_key = doc.get("object_key")
                mime = doc.get("mime_type", "image/jpeg")
        except Exception:
            object_key = None
    else:
        object_key = row.get("object_key")
        mime = row.get("mime_type", "image/jpeg")

    if object_key and _is_minio_reachable(timeout=1.5):
        try:
            mc = get_minio_client()
            resp = mc.get_object(MINIO_BUCKET, object_key)
            try:
                data = resp.read()
                _save_local_media_cache(clean, data, mime)
                return data, mime
            finally:
                resp.close()
                resp.release_conn()
        except Exception:
            pass

    if object_key and MINIO_STANDBY_ENDPOINT and _is_minio_standby_reachable(timeout=1.5):
        try:
            sm = get_minio_standby_client()
            if sm is not None:
                resp = sm.get_object(MINIO_BUCKET, object_key)
                try:
                    data = resp.read()
                    _save_local_media_cache(clean, data, mime)
                    return data, mime
                finally:
                    resp.close()
                    resp.release_conn()
        except Exception:
            pass

    # Replicated product image fallback from branch shards / HQ PostgreSQL (works when MinIO & pg-hq are offline)
    replicated_prod = _get_replicated_product_media_blob(clean)
    if replicated_prod is not None:
        _save_local_media_cache(clean, replicated_prod[0], replicated_prod[1])
        return replicated_prod

    cached = _read_local_media_cache(clean)
    if cached is not None:
        return cached

    # Branch-side queue fallback when media is stored on a branch shard awaiting HQ sync
    for bn in BRANCH_NODES:
        try:
            with connect_branch(bn.branch_id) as cn:
                qrow = fetch_one(
                    cn,
                    """
                    SELECT media_blob, payload FROM branch_hq_outbox
                    WHERE event_type IN ('WARRANTY_PHOTO_SYNC', 'MEDIA_UPLOAD_SYNC')
                      AND payload->>'sha256' = %s
                      AND media_blob IS NOT NULL
                    LIMIT 1
                    """,
                    (clean,),
                )
                if qrow and qrow.get("media_blob") is not None:
                    p = qrow.get("payload") or {}
                    if isinstance(p, str):
                        try:
                            p = json.loads(p)
                        except Exception:
                            p = {}
                    return bytes(qrow["media_blob"]), str(p.get("mime_type") or "image/jpeg")
        except Exception:
            continue

    # Server-side fallback to static asset file when MinIO cannot serve a seeded picture
    return _get_static_asset_by_sha256(clean)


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
        link_rows = fetch_all(
            hq,
            """
            SELECT
                ml.sha256,
                ml.entity_type,
                ml.entity_id,
                ml.branch_id,
                b.code_id AS branch_code,
                ml.filename,
                ml.caption,
                COALESCE(
                    (
                        SELECT array_agg(mlt.tag ORDER BY mlt.tag)
                        FROM media_link_tags mlt
                        WHERE mlt.sha256 = ml.sha256
                          AND mlt.entity_type = ml.entity_type
                          AND mlt.entity_id = ml.entity_id
                    ),
                    ARRAY[]::text[]
                ) AS tags
            FROM media_links ml
            LEFT JOIN branches b ON b.branch_id = ml.branch_id
            """,
        )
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
                "branch_code": _resolve_branch_code(l.get("branch_id"), l.get("branch_code")),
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
    if _is_minio_reachable(timeout=1.5):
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
            "notes": "Đã test trên 5 nền màu chuẩn (đỏ, xanh, lục, trắng, đen) và chụp ảnh lưu hồ sơ. Đủ điều kiện bảo hành thay tấm nền chính hãng LG Việt Nam.",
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


def _fold_search_text(text: Any) -> str:
    raw = str(text or "").replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", raw)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def _is_digit_group_token(token: str) -> bool:
    return bool(re.fullmatch(r"[\d.\-]+", token)) and any(ch.isdigit() for ch in token)


def _tokenize_search_query(query: str) -> List[Dict[str, str]]:
    """
    Split a search query into AND terms.
    Consecutive digit-group tokens (e.g. '0909 112 345' or '0909.112') are merged
    into one phone/digit term so spaced or dotted phone numbers match as one unit.
    """
    raw_tokens = [t for t in (query or "").strip().split() if t]
    terms: List[Dict[str, str]] = []
    i = 0
    while i < len(raw_tokens):
        tok = raw_tokens[i]
        if _is_digit_group_token(tok):
            digits = [re.sub(r"\D+", "", tok)]
            j = i + 1
            while j < len(raw_tokens) and _is_digit_group_token(raw_tokens[j]):
                digits.append(re.sub(r"\D+", "", raw_tokens[j]))
                j += 1
            merged = "".join(digits)
            if merged:
                terms.append({"kind": "digits", "folded": merged, "compact": merged})
            i = j
            continue
        clean = tok.lstrip("#")
        folded = _fold_search_text(clean)
        compact = re.sub(r"[\s\-.]+", "", folded)
        if folded or compact:
            terms.append({"kind": "text", "folded": folded, "compact": compact})
        i += 1
    return terms


def _build_search_haystack(fields: List[Any]) -> Tuple[str, str]:
    folded_parts = [_fold_search_text(f) for f in fields if f is not None and str(f).strip()]
    compact_parts = [re.sub(r"[\s\-.]+", "", p) for p in folded_parts]
    return "\n".join(folded_parts), "\n".join(compact_parts)


def _term_matches_haystack(term: Dict[str, str], hay_folded: str, hay_compact: str) -> bool:
    if term["kind"] == "digits":
        return bool(term["compact"]) and term["compact"] in hay_compact
    return (bool(term["folded"]) and term["folded"] in hay_folded) or (
        bool(term["compact"]) and term["compact"] in hay_compact
    )


def _collect_diagnostic_values(diag: Any) -> List[Any]:
    if isinstance(diag, dict):
        return [v for v in diag.values() if v is not None]
    if isinstance(diag, list):
        return [v for v in diag if v is not None]
    return [diag] if diag is not None else []


def unified_search(
    q: str = "",
    branch_code: str = "ALL",
    entity_type: str = "ALL",
    bridge_state: Optional[Dict[str, Any]] = None,
    allowed_entity_types: Optional[set] = None,
    exact_only: bool = False,
) -> Dict[str, Any]:
    """
    Federated search merging:
    - MongoDB ($text full-text search + tags + media_assets SHA-256)
    - PostgreSQL 3-node cluster (products + sharded orders/warranties/inventory)
    - MinIO S3 media objects
    Supports multi-word AND queries across the joined record (customer, order/warranty,
    serial, SKU, product name, technical notes/tags, and media metadata).
    With `exact_only`, `bridge_state` already holds just the records found by phone, serial or code
    (see `backend.lookup`), so only notes and photos of those records are read.
    """
    t0 = time.perf_counter()
    db = get_mongo_db()
    rec_col = db["unstructured_records"]
    med_col = db["media_assets"]
    kw = (q or "").strip()
    terms = _tokenize_search_query(kw)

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

    state = bridge_state or {}
    exact_keys = (
        [("order", o["id"]) for o in (state.get("orders") or [])]
        + [("warranty", w["id"]) for w in (state.get("warranties") or [])]
        if exact_only
        else []
    )
    exact_ids = [eid for _et, eid in exact_keys]

    # Pre-fetch media_assets once (eliminates N+1 MongoDB queries per result card)
    try:
        media_filter = {"linked_entities.entity_id": {"$in": exact_ids}} if exact_only else {}
        all_media_docs = list(med_col.find(media_filter, {"_id": 0}))
    except Exception:
        all_media_docs = []
    media_by_entity: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for m in all_media_docs:
        for link in (m.get("linked_entities") or []):
            et, ei = link.get("entity_type"), link.get("entity_id")
            if et and ei and (not exact_only or (et, ei) in exact_keys):
                media_by_entity.setdefault((et, ei), []).append(m)

    # 1. Load MongoDB unstructured_records & optional $text relevance scores
    mongo_filter: Dict[str, Any] = {}
    if branch_code and branch_code != "ALL":
        mongo_filter["branch_code"] = branch_code
    if entity_type and entity_type != "ALL":
        mongo_filter["entity_type"] = entity_type
    if exact_only:
        mongo_filter["entity_id"] = {"$in": exact_ids}

    mongo_text_scores: Dict[Tuple[str, str], float] = {}
    mongo_by_entity: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if kw:
        try:
            if exact_only:
                raise LookupError  # Đã biết chính xác hồ sơ, không cần tìm toàn văn
            cursor = rec_col.find(
                {**mongo_filter, "$text": {"$search": kw}},
                {"_id": 0, "entity_type": 1, "entity_id": 1, "score": {"$meta": "textScore"}},
            ).sort([("score", {"$meta": "textScore"})]).limit(50)
            for doc in cursor:
                mongo_text_scores[(doc["entity_type"], doc["entity_id"])] = float(doc.get("score") or 1.0)
        except Exception:
            pass
        try:
            for doc in rec_col.find(mongo_filter, {"_id": 0}):
                mongo_by_entity[(doc["entity_type"], doc["entity_id"])] = doc
        except Exception:
            pass
    else:
        try:
            for doc in rec_col.find(mongo_filter, {"_id": 0}).sort("updated_at", DESCENDING).limit(20):
                key = (doc["entity_type"], doc["entity_id"])
                mongo_by_entity[key] = doc
                ent = ensure_entry(doc["entity_type"], doc["entity_id"])
                ent["branch"] = doc.get("branch_code") or ent["branch"]
                ent["title"] = doc.get("title") or ent["title"]
                ent["score"] = max(ent["score"], 1.0)
                if "MongoDB (Gần đây)" not in ent["matchSources"]:
                    ent["matchSources"].append("MongoDB (Gần đây)")
        except Exception:
            pass

    # 2. Load PostgreSQL products ONCE (used for search and enrichment) + real pg_trgm match set when kw is set
    pg_products_map: Dict[str, Dict[str, Any]] = {}
    pg_trgm_hits: set = set()
    try:
        with connect_hq(read_only=True) as hq:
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
            if kw:
                like_pat = f"%{kw}%"
                for row in fetch_all(
                    hq,
                    "SELECT sku FROM products WHERE NOT is_deleted AND (name ILIKE %s OR sku ILIKE %s)",
                    (like_pat, like_pat),
                ):
                    pg_trgm_hits.add(row["sku"])
    except Exception:
        pass

    # 3. Build structured lookup maps from bridge_state
    orders_map = {o["id"]: o for o in (state.get("orders") or []) if o.get("id")}
    warranties_map = {w["id"]: w for w in (state.get("warranties") or []) if w.get("id")}
    cust_map = {c["id"]: c for c in (state.get("customers") or []) if c.get("id")}
    inv_map = state.get("inventory") or {}
    prods_by_sku: Dict[str, Dict[str, Any]] = {}
    for p in (state.get("products") or []):
        if p.get("sku"):
            prods_by_sku[p["sku"]] = p
    for p in (state.get("customProducts") or []):
        if p.get("sku") and p["sku"] not in prods_by_sku:
            prods_by_sku[p["sku"]] = p
    for k, ed in (state.get("productEdits") or {}).items():
        if k not in prods_by_sku:
            prods_by_sku[k] = {"sku": k, **ed}
    for k, p in pg_products_map.items():
        if k not in prods_by_sku:
            prods_by_sku[k] = p

    serials_by_code: Dict[str, Dict[str, Any]] = {}
    serials_by_order: Dict[str, List[Dict[str, Any]]] = {}
    for s in (state.get("serials") or []):
        code = str(s.get("serial") or "").strip().upper()
        if code:
            serials_by_code[code] = s
        oid = s.get("orderId")
        if oid:
            serials_by_order.setdefault(oid, []).append(s)

    # 4. Evaluate multi-word AND query across joined PostgreSQL + MongoDB + MinIO records
    if kw and terms:
        candidates: List[Tuple[str, str]] = []
        seen_candidates = set()

        def add_candidate(etype: str, eid: str):
            key = (etype, eid)
            if key not in seen_candidates:
                seen_candidates.add(key)
                candidates.append(key)

        if entity_type in ("ALL", "order"):
            for o in (state.get("orders") or []):
                if not o.get("id"):
                    continue
                if branch_code != "ALL" and o.get("branch") != branch_code:
                    continue
                add_candidate("order", o["id"])
        if entity_type in ("ALL", "warranty"):
            for w in (state.get("warranties") or []):
                if not w.get("id"):
                    continue
                if branch_code != "ALL" and w.get("branch") != branch_code:
                    continue
                add_candidate("warranty", w["id"])
        if entity_type in ("ALL", "product") and not exact_only:
            for sku in prods_by_sku:
                add_candidate("product", sku)
        for et, ei in mongo_by_entity:
            add_candidate(et, ei)
        for (et, ei), mlist in media_by_entity.items():
            if entity_type != "ALL" and et != entity_type:
                continue
            if branch_code != "ALL" and not any(
                link.get("branch_code") == branch_code
                for m in mlist
                for link in (m.get("linked_entities") or [])
                if link.get("entity_type") == et and link.get("entity_id") == ei
            ):
                continue
            add_candidate(et, ei)

        for etype, eid in candidates:
            pg_fields: List[Any] = []
            branch_val = "HCM01"
            title_val: Optional[str] = None

            if etype == "order":
                o = orders_map.get(eid)
                if o:
                    branch_val = o.get("branch") or branch_val
                    cust = cust_map.get(o.get("customerId")) or {}
                    pg_fields.extend([
                        o.get("id"),
                        o.get("orderType"),
                        o.get("status"),
                        o.get("channel"),
                        o.get("paymentMethod"),
                        o.get("branch"),
                        o.get("customerId"),
                        o.get("customerName"),
                        o.get("phone"),
                        cust.get("name"),
                        cust.get("phone"),
                        cust.get("email"),
                    ])
                    for it in (o.get("items") or []):
                        sku = it.get("sku")
                        prod = prods_by_sku.get(sku) or pg_products_map.get(sku) or {}
                        pg_fields.extend([
                            sku,
                            it.get("name"),
                            prod.get("name"),
                            prod.get("brand"),
                            prod.get("category"),
                        ])
                    for s in (serials_by_order.get(eid) or []):
                        s_sku = s.get("sku")
                        sp = prods_by_sku.get(s_sku) or pg_products_map.get(s_sku) or {}
                        pg_fields.extend([s.get("serial"), s_sku, sp.get("name")])
            elif etype == "warranty":
                w = warranties_map.get(eid)
                if w:
                    branch_val = w.get("branch") or branch_val
                    cust = cust_map.get(w.get("customerId")) or {}
                    s = serials_by_code.get(str(w.get("serial") or "").strip().upper()) or {}
                    s_sku = s.get("sku")
                    prod = prods_by_sku.get(s_sku) or pg_products_map.get(s_sku) or {}
                    if not cust and s.get("orderId") and s["orderId"] in orders_map:
                        cust = cust_map.get(orders_map[s["orderId"]].get("customerId")) or {}
                    pg_fields.extend([
                        w.get("id"),
                        w.get("serial"),
                        w.get("issue"),
                        w.get("status"),
                        w.get("branch"),
                        w.get("customerId"),
                        cust.get("name"),
                        cust.get("phone"),
                        cust.get("email"),
                        s_sku,
                        s.get("orderId"),
                        prod.get("name"),
                        prod.get("brand"),
                        prod.get("category"),
                    ])
            elif etype == "product":
                p = prods_by_sku.get(eid) or pg_products_map.get(eid)
                if p:
                    title_val = p.get("name")
                    pg_fields.extend([eid, p.get("name"), p.get("brand"), p.get("category")])

            doc = mongo_by_entity.get((etype, eid))
            mongo_fields: List[Any] = []
            if doc:
                branch_val = doc.get("branch_code") or branch_val
                title_val = doc.get("title") or title_val
                mongo_fields.extend([
                    doc.get("entity_id"),
                    doc.get("title"),
                    doc.get("summary"),
                    doc.get("notes"),
                    *(doc.get("tags") or []),
                    *_collect_diagnostic_values(doc.get("diagnostics")),
                ])
                for mr in (doc.get("media_refs") or []):
                    mongo_fields.extend([mr.get("sha256"), mr.get("caption")])

            mlist = media_by_entity.get((etype, eid)) or []
            media_fields: List[Any] = []
            for m in mlist:
                media_fields.extend([
                    m.get("sha256"),
                    m.get("filename"),
                    m.get("caption"),
                    *(m.get("tags") or []),
                ])

            pg_folded, pg_compact = _build_search_haystack(pg_fields)
            mongo_folded, mongo_compact = _build_search_haystack(mongo_fields)
            media_folded, media_compact = _build_search_haystack(media_fields)
            all_folded = "\n".join(x for x in (pg_folded, mongo_folded, media_folded) if x)
            all_compact = "\n".join(x for x in (pg_compact, mongo_compact, media_compact) if x)

            if not exact_only and not all(_term_matches_haystack(t, all_folded, all_compact) for t in terms):
                continue

            ent = ensure_entry(etype, eid)
            ent["branch"] = branch_val
            if title_val:
                ent["title"] = title_val

            text_score = mongo_text_scores.get((etype, eid), 0.0)
            matched_mongo = text_score > 0.0 or any(
                _term_matches_haystack(t, mongo_folded, mongo_compact) for t in terms
            )
            matched_media = any(_term_matches_haystack(t, media_folded, media_compact) for t in terms)
            sha_haystack = "\n".join(str(m.get("sha256") or "").lower() for m in mlist)
            matched_media_sha = bool(sha_haystack) and any(
                _term_matches_haystack(t, sha_haystack, sha_haystack) for t in terms
            )
            matched_pg = exact_only or any(_term_matches_haystack(t, pg_folded, pg_compact) for t in terms)

            if matched_mongo:
                ent["score"] = max(ent["score"], text_score if text_score > 0.0 else 1.0)
                mongo_src = "MongoDB ($text)" if text_score > 0.0 else "MongoDB (Hồ sơ)"
                if mongo_src not in ent["matchSources"]:
                    ent["matchSources"].append(mongo_src)
            if matched_media:
                ent["score"] = max(ent["score"], 2.0)
                media_src = "MinIO (SHA-256)" if matched_media_sha else "MinIO (Media)"
                if media_src not in ent["matchSources"]:
                    ent["matchSources"].append(media_src)
            if matched_pg:
                if etype == "product":
                    pg_src = "PostgreSQL (pg_trgm)" if eid in pg_trgm_hits else "PostgreSQL (Danh mục)"
                else:
                    pg_src = "PostgreSQL (Shard)"
                ent["score"] = max(ent["score"], 1.5 if etype == "product" else 1.2)
                if pg_src not in ent["matchSources"]:
                    ent["matchSources"].append(pg_src)

    # 5. Enrich each matched entry with PG + MinIO + Mongo
    results = []
    for (etype, eid), ent in records_by_key.items():
        data_sources: List[str] = []
        mongo_doc = mongo_by_entity.get((etype, eid))
        if mongo_doc:
            data_sources.append("MongoDB")
            ent["branch"] = mongo_doc.get("branch_code") or ent["branch"]
            ent["title"] = mongo_doc.get("title") or ent["title"]
            ent["unstructured"] = {
                "summary": mongo_doc.get("summary", ""),
                "notes": mongo_doc.get("notes", ""),
                "tags": mongo_doc.get("tags", []),
                "diagnostics": mongo_doc.get("diagnostics"),
                "author": mongo_doc.get("author"),
                "updatedAt": mongo_doc.get("updated_at"),
            }
            for mr in (mongo_doc.get("media_refs") or []):
                if mr.get("sha256") and not any(x["sha256"] == mr["sha256"] for x in ent["media"]):
                    ent["media"].append({
                        "sha256": mr["sha256"],
                        "url": mr.get("url") or f"/api/media/hash/{mr['sha256']}",
                        "objectKey": mr.get("object_key", ""),
                        "caption": mr.get("caption", ""),
                    })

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
            if "MinIO (S3)" not in data_sources:
                data_sources.append("MinIO (S3)")

        if etype == "order":
            o = orders_map.get(eid)
            if o:
                cust = cust_map.get(o.get("customerId")) or {}
                total = sum(int(i.get("qty", 1)) * float(i.get("price", 0)) for i in (o.get("items") or []))
                order_items = []
                for it in (o.get("items") or []):
                    sku = str(it.get("sku") or "")
                    p_obj = prods_by_sku.get(sku) or pg_products_map.get(sku) or {}
                    order_items.append({
                        "sku": sku,
                        "name": p_obj.get("name") or it.get("name") or sku,
                        "qty": int(it.get("qty", 1)),
                    })
                ent["branch"] = o.get("branch", ent["branch"])
                ent["structured"] = {
                    "status": o.get("status"),
                    "orderType": o.get("orderType"),
                    "customerId": o.get("customerId"),
                    "customerName": o.get("customerName") or cust.get("name") or o.get("customerId") or "Khách lẻ",
                    "customerPhone": o.get("phone") or cust.get("phone") or "",
                    "total": int(total),
                    "itemCount": len(o.get("items") or []),
                    "items": order_items,
                    "shardNode": o.get("_shardNode"),
                    "date": o.get("date"),
                }
                if "PostgreSQL (3NF)" not in data_sources:
                    data_sources.append("PostgreSQL (3NF)")
        elif etype == "warranty":
            w = warranties_map.get(eid)
            if w:
                cust = cust_map.get(w.get("customerId")) or {}
                s = serials_by_code.get(str(w.get("serial") or "").strip().upper()) or {}
                s_sku = str(s.get("sku") or "")
                prod = prods_by_sku.get(s_sku) or pg_products_map.get(s_sku) or {}
                ent["branch"] = w.get("branch", ent["branch"])
                ent["structured"] = {
                    "serial": w.get("serial"),
                    "sku": s_sku,
                    "productName": prod.get("name") or s_sku,
                    "issue": w.get("issue"),
                    "status": w.get("status"),
                    "customerId": w.get("customerId"),
                    "customerName": cust.get("name") or w.get("customerId"),
                    "customerPhone": cust.get("phone") or "",
                    "receivedDate": w.get("receivedDate"),
                }
                for wp in (w.get("photos") or []):
                    wp_sha = str(wp.get("sha256") or "").strip().lower()
                    wp_url = wp.get("url") or (f"/api/media/hash/{wp_sha}" if wp_sha else "")
                    if not wp_url:
                        continue
                    if not any((wp_sha and x.get("sha256") == wp_sha) or x.get("url") == wp_url for x in ent["media"]):
                        ent["media"].append({
                            "sha256": wp_sha,
                            "url": wp_url,
                            "filename": wp.get("filename") or "anh-bao-hanh.jpg",
                            "caption": wp.get("caption") or "",
                            "tags": wp.get("tags") or [],
                        })
                if "PostgreSQL (3NF)" not in data_sources:
                    data_sources.append("PostgreSQL (3NF)")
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
                if "PostgreSQL (3NF)" not in data_sources:
                    data_sources.append("PostgreSQL (3NF)")

        ent["dataSources"] = data_sources

        if allowed_entity_types is not None and etype not in allowed_entity_types:
            continue
        if branch_code and branch_code != "ALL" and etype in ("order", "warranty"):
            if str(ent.get("branch") or "").strip().upper() != branch_code:
                continue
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
