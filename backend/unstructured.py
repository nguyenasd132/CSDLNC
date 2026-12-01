import base64
import hashlib
import io
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from minio import Minio
from minio.commonconfig import Tags
from pymongo import ASCENDING, DESCENDING, HASHED, TEXT, MongoClient

from backend.config import (
    CODE_TO_BRANCH_ID,
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
    MONGO_DB,
    MONGO_URI,
)
from backend.db import connect_hq, execute, fetch_all, fetch_one

BASE_DIR = Path(__file__).resolve().parent.parent

_mongo_client: Optional[MongoClient] = None
_minio_client: Optional[Minio] = None


def get_mongo_db():
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    return _mongo_client[MONGO_DB]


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
            execute(hq, "TRUNCATE TABLE media_registry")

    if rec_col.count_documents({}) == 0:
        seed_unstructured_defaults()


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
    blob, mime, ext = _parse_data_url_or_bytes(raw_bytes, data_url, filename)
    sha256 = hashlib.sha256(blob).hexdigest()
    object_key = f"objects/sha256/{sha256[:2]}/{sha256}{ext}"
    clean_tags = sorted({t.strip().lower() for t in (tags or []) if t and t.strip()})
    branch_id = CODE_TO_BRANCH_ID.get(branch_code, 1)

    mc = get_minio_client()
    db = get_mongo_db()
    med_col = db["media_assets"]

    if not mc.bucket_exists(MINIO_BUCKET):
        mc.make_bucket(MINIO_BUCKET)

    # Check SHA-256 deduplication across PostgreSQL media_registry & MinIO
    object_exists_in_minio = False
    try:
        mc.stat_object(MINIO_BUCKET, object_key)
        object_exists_in_minio = True
    except Exception:
        object_exists_in_minio = False

    with connect_hq() as hq:
        existing_pg = fetch_one(hq, "SELECT sha256, object_key, ref_count FROM media_registry WHERE sha256 = %s", (sha256,))
        deduplicated = bool(existing_pg and object_exists_in_minio)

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

        if existing_pg:
            execute(hq, "UPDATE media_registry SET ref_count = ref_count + 1 WHERE sha256 = %s", (sha256,))
            new_ref = int(existing_pg["ref_count"]) + 1
        else:
            execute(
                hq,
                """
                INSERT INTO media_registry (sha256, object_key, mime_type, size_bytes, ref_count, entity_hint)
                VALUES (%s, %s, %s, %s, 1, %s)
                ON CONFLICT (sha256) DO UPDATE SET ref_count = media_registry.ref_count + 1
                """,
                (sha256, object_key, mime, len(blob), f"{entity_type}:{entity_id}"),
            )
            new_ref = 1

    now = _now_iso()
    med_col.update_one(
        {"sha256": sha256},
        {
            "$setOnInsert": {
                "sha256": sha256,
                "object_key": object_key,
                "bucket": MINIO_BUCKET,
                "filename": filename,
                "mime_type": mime,
                "size_bytes": len(blob),
                "created_at": now,
            },
            "$set": {
                "caption": caption or filename,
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
        db["unstructured_records"].update_one(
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
                        "caption": caption or filename,
                    },
                },
            },
            upsert=True,
        )

    return {
        "ok": True,
        "url": f"/api/media/hash/{sha256}",
        "sha256": sha256,
        "objectKey": object_key,
        "mimeType": mime,
        "sizeBytes": len(blob),
        "deduplicated": deduplicated,
        "refCount": new_ref,
    }


def get_media_stream(sha256: str) -> Optional[Tuple[bytes, str]]:
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        return None
    with connect_hq() as hq:
        row = fetch_one(hq, "SELECT object_key, mime_type FROM media_registry WHERE sha256 = %s", (clean,))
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


def release_media_refs_for_entity(entity_type: str, entity_id: str):
    db = get_mongo_db()
    mc = get_minio_client()
    med_col = db["media_assets"]
    affected = list(med_col.find({"linked_entities": {"$elemMatch": {"entity_type": entity_type, "entity_id": entity_id}}}))
    for doc in affected:
        sha256 = doc["sha256"]
        med_col.update_one(
            {"sha256": sha256},
            {"$pull": {"linked_entities": {"entity_type": entity_type, "entity_id": entity_id}}},
        )
        with connect_hq() as hq:
            row = fetch_one(hq, "SELECT ref_count, object_key FROM media_registry WHERE sha256 = %s", (sha256,))
            if row:
                new_cnt = max(0, int(row["ref_count"]) - 1)
                if new_cnt == 0:
                    execute(hq, "DELETE FROM media_registry WHERE sha256 = %s", (sha256,))
                    med_col.delete_one({"sha256": sha256})
                    try:
                        mc.remove_object(MINIO_BUCKET, row["object_key"])
                    except Exception:
                        pass
                else:
                    execute(hq, "UPDATE media_registry SET ref_count = %s WHERE sha256 = %s", (new_cnt, sha256))

    db["unstructured_records"].delete_one({"entity_type": entity_type, "entity_id": entity_id})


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
    if payload.get("specs") is not None:
        doc_set["specs"] = payload["specs"]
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


def get_media_assets_for_entity(entity_type: str, entity_id: str) -> List[Dict[str, Any]]:
    med_col = get_mongo_db()["media_assets"]
    out: List[Dict[str, Any]] = []
    for m in med_col.find(
        {"linked_entities": {"$elemMatch": {"entity_type": entity_type, "entity_id": entity_id}}},
        {"_id": 0},
    ):
        out.append({
            "sha256": m["sha256"],
            "url": f"/api/media/hash/{m['sha256']}",
            "objectKey": m.get("object_key", ""),
            "filename": m.get("filename", ""),
            "mimeType": m.get("mime_type", "application/octet-stream"),
            "sizeBytes": m.get("size_bytes", 0),
            "caption": m.get("caption", ""),
            "tags": m.get("tags", []),
            "updatedAt": m.get("updated_at", ""),
        })
    return out


def seed_unstructured_defaults():
    # Seed sample binary photos into MinIO with SHA-256 deduplication
    sample_pc = BASE_DIR / "assets" / "products" / "PC-WHITE.jpg"
    sample_gpu = BASE_DIR / "assets" / "products" / "GPU-NV4070S.webp"

    pc_upload = None
    gpu_upload = None
    if sample_pc.exists():
        pc_upload = upload_media_object(
            raw_bytes=sample_pc.read_bytes(),
            filename="PC-WHITE.jpg",
            entity_type="order",
            entity_id="DH-2611-083",
            branch_code="HN01",
            tags=["build-pc", "ryzen7-7800x3d", "white-setup", "stress-test"],
            caption="Ảnh bàn giao Build PC Ryzen 7 7800X3D đi dây gọn mặt sau",
        )
    if sample_gpu.exists():
        gpu_upload = upload_media_object(
            raw_bytes=sample_gpu.read_bytes(),
            filename="GPU-NV4070S.webp",
            entity_type="warranty",
            entity_id="RMA-2611-12",
            branch_code="HCM01",
            tags=["rma", "rtx-4070-super", "re-quat", "asus"],
            caption="Ảnh chụp cận cảnh cụm quạt VGA RTX 4070 SUPER trước khi gửi hãng",
        )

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
    ]
    for s in samples:
        upsert_unstructured_record(s)

    if pc_upload:
        get_mongo_db()["unstructured_records"].update_one(
            {"entity_type": "order", "entity_id": "DH-2611-083"},
            {"$addToSet": {"media_refs": {"sha256": pc_upload["sha256"], "url": pc_upload["url"], "object_key": pc_upload["objectKey"], "caption": "Ảnh bàn giao Build PC"}}},
        )
    if gpu_upload:
        get_mongo_db()["unstructured_records"].update_one(
            {"entity_type": "warranty", "entity_id": "RMA-2611-12"},
            {"$addToSet": {"media_refs": {"sha256": gpu_upload["sha256"], "url": gpu_upload["url"], "object_key": gpu_upload["objectKey"], "caption": "Ảnh VGA gửi hãng"}}},
        )


def unified_search(
    q: str = "",
    branch_code: str = "ALL",
    entity_type: str = "ALL",
    bridge_state: Optional[Dict[str, Any]] = None,
    allowed_branches: Optional[List[str]] = None,
    allowed_entity_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Federated search merging:
    - MongoDB ($text full-text search + tags + media_assets SHA-256)
    - PostgreSQL 6-node cluster (pg_trgm/tsvector products + sharded orders/warranties/inventory)
    - MinIO S3 media objects
    """
    db = get_mongo_db()
    rec_col = db["unstructured_records"]
    med_col = db["media_assets"]
    kw = (q or "").strip()
    allowed_br_set = set(allowed_branches) if allowed_branches is not None else None
    allowed_type_set = set(allowed_entity_types) if allowed_entity_types is not None else None

    records_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def _is_entry_allowed(etype: str, br: Optional[str]) -> bool:
        if allowed_type_set is not None and etype not in allowed_type_set:
            return False
        if allowed_br_set is not None and etype != "product":
            if br and br not in allowed_br_set:
                return False
        return True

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

    # 1. Search MongoDB unstructured_records ($text + regex partial fallback)
    mongo_filter: Dict[str, Any] = {}
    if branch_code and branch_code != "ALL":
        mongo_filter["branch_code"] = branch_code
    elif allowed_br_set is not None:
        mongo_filter["$or"] = [
            {"entity_type": "product"},
            {"branch_code": {"$in": list(allowed_br_set)}},
        ]
    if entity_type and entity_type != "ALL":
        if allowed_type_set is not None and entity_type not in allowed_type_set:
            return {"query": kw, "count": 0, "results": []}
        mongo_filter["entity_type"] = entity_type
    elif allowed_type_set is not None:
        mongo_filter["entity_type"] = {"$in": list(allowed_type_set)}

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

        # 1c. Search MinIO media_assets by SHA-256 / filename / caption / tags
        med_cursor = med_col.find(
            {
                "$or": [
                    {"sha256": rx},
                    {"filename": rx},
                    {"caption": rx},
                    {"tags": rx},
                ]
            },
            {"_id": 0},
        ).limit(15)
        for m in med_cursor:
            for link in (m.get("linked_entities") or []):
                etype = link.get("entity_type")
                eid = link.get("entity_id")
                if not etype or not eid:
                    continue
                if branch_code != "ALL" and link.get("branch_code") != branch_code:
                    continue
                if entity_type != "ALL" and etype != entity_type:
                    continue
                if not _is_entry_allowed(etype, link.get("branch_code")):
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
            "specs": doc.get("specs"),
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

    # 2. Search PostgreSQL Structured Tables (pg_trgm + tsvector products)
    if kw and entity_type in ("ALL", "product") and (allowed_type_set is None or "product" in allowed_type_set):
        with connect_hq() as hq:
            pg_prods = fetch_all(
                hq,
                """
                SELECT sku, name, category, brand, price
                FROM products
                WHERE NOT is_deleted
                  AND (name ILIKE %s OR sku ILIKE %s OR brand ILIKE %s OR category ILIKE %s)
                ORDER BY price DESC
                LIMIT 10
                """,
                (f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"),
            )
        for p in pg_prods:
            ent = ensure_entry("product", p["sku"])
            ent["title"] = p["name"]
            ent["score"] = max(ent["score"], 1.5)
            if "PostgreSQL (pg_trgm)" not in ent["matchSources"]:
                ent["matchSources"].append("PostgreSQL (pg_trgm)")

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

    # Enrich each entry with PG + MinIO + Mongo
    results = []
    for (etype, eid), ent in records_by_key.items():
        # Attach any additional media_assets linked to this entity
        for m in med_col.find({"linked_entities": {"$elemMatch": {"entity_type": etype, "entity_id": eid}}}, {"_id": 0}):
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
            mongo_doc = rec_col.find_one({"entity_type": etype, "entity_id": eid}, {"_id": 0})
            if mongo_doc:
                ent["unstructured"] = {
                    "summary": mongo_doc.get("summary", ""),
                    "notes": mongo_doc.get("notes", ""),
                    "tags": mongo_doc.get("tags", []),
                    "diagnostics": mongo_doc.get("diagnostics"),
                    "specs": mongo_doc.get("specs"),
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
                    "customerName": cust.get("name") or w.get("customerId"),
                    "receivedDate": w.get("receivedDate"),
                }
                if not any("PostgreSQL" in s for s in ent["matchSources"]):
                    ent["matchSources"].append("PostgreSQL (3NF)")
        elif etype == "product":
            p = prods_by_sku.get(eid)
            if p:
                inv_row = inv_map.get(eid) or {}
                ent["title"] = p.get("name") or ent["title"]
                ent["structured"] = {
                    "sku": eid,
                    "category": p.get("category"),
                    "brand": p.get("brand"),
                    "price": p.get("price"),
                    "totalStock": sum(inv_row.values()),
                    "branchStock": inv_row,
                }
                if not any("PostgreSQL" in s for s in ent["matchSources"]):
                    ent["matchSources"].append("PostgreSQL (3NF)")

        if not _is_entry_allowed(etype, ent.get("branch")):
            continue
        results.append(ent)

    results.sort(key=lambda x: x["score"], reverse=True)
    return {
        "query": kw,
        "count": len(results),
        "results": results[:30],
    }


def get_unstructured_cluster_stats() -> Dict[str, Any]:
    mongo_info: Dict[str, Any] = {"online": False}
    minio_info: Dict[str, Any] = {"online": False}
    pg_media_info: Dict[str, Any] = {"uniqueFiles": 0, "totalRefs": 0}

    try:
        db = get_mongo_db()
        db.command("ping")
        rec_cnt = db["unstructured_records"].count_documents({})
        med_cnt = db["media_assets"].count_documents({})
        rec_indexes = list(db["unstructured_records"].index_information().keys())
        med_indexes = list(db["media_assets"].index_information().keys())
        mongo_info = {
            "online": True,
            "database": MONGO_DB,
            "port": 27017,
            "recordCount": rec_cnt,
            "mediaAssetCount": med_cnt,
            "indexes": rec_indexes + med_indexes,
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
            row = fetch_one(hq, "SELECT COUNT(*) AS u, COALESCE(SUM(ref_count), 0) AS r FROM media_registry")
            if row:
                pg_media_info = {"uniqueFiles": int(row["u"]), "totalRefs": int(row["r"])}
    except Exception:
        pass

    return {
        "mongodb": mongo_info,
        "minio": minio_info,
        "dedup": {
            "uniqueObjects": pg_media_info["uniqueFiles"],
            "totalReferences": pg_media_info["totalRefs"],
            "savedDuplicates": max(0, pg_media_info["totalRefs"] - pg_media_info["uniqueFiles"]),
        },
    }


def cleanup_unstructured_for_entity(entity_type: str, entity_id: str) -> Dict[str, Any]:
    """Remove unstructured MongoDB records and orphan MinIO/media_registry objects when an entity is deleted."""
    records_deleted = 0
    media_removed = 0
    try:
        db = get_mongo_db()
        mc = get_minio_client()
        res = db["unstructured_records"].delete_many(
            {"entity_type": entity_type, "entity_id": entity_id}
        )
        records_deleted = int(res.deleted_count or 0)

        med_col = db["media_assets"]
        linked_docs = list(
            med_col.find(
                {
                    "linked_entities": {
                        "$elemMatch": {"entity_type": entity_type, "entity_id": entity_id}
                    }
                }
            )
        )
        for doc in linked_docs:
            med_col.update_one(
                {"_id": doc["_id"]},
                {"$pull": {"linked_entities": {"entity_type": entity_type, "entity_id": entity_id}}},
            )
            updated = med_col.find_one({"_id": doc["_id"]})
            remaining_links = (updated or {}).get("linked_entities") or []
            sha = doc.get("sha256")
            if not remaining_links:
                obj_key = doc.get("object_key")
                if obj_key:
                    try:
                        mc.remove_object(MINIO_BUCKET, obj_key)
                    except Exception:
                        pass
                med_col.delete_one({"_id": doc["_id"]})
                if sha:
                    try:
                        with connect_hq() as hq:
                            execute(hq, "DELETE FROM media_registry WHERE sha256 = %s", (sha,))
                    except Exception:
                        pass
                media_removed += 1
            elif sha:
                try:
                    with connect_hq() as hq:
                        execute(
                            hq,
                            "UPDATE media_registry SET ref_count = %s WHERE sha256 = %s",
                            (len(remaining_links), sha),
                        )
                except Exception:
                    pass
    except Exception as exc:
        return {"ok": False, "error": str(exc), "recordsDeleted": records_deleted, "mediaRemoved": media_removed}
    return {"ok": True, "recordsDeleted": records_deleted, "mediaRemoved": media_removed}
