import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.bootstrap import bootstrap_cluster
from backend.service import (
    customer_login,
    customer_register,
    get_bridge_state,
    get_cluster_status,
    get_customer_profile,
    get_db_routines_status,
    reset_cluster_data,
    run_db_routine_demo,
    run_query_demo,
    staff_login,
    staff_set_account,
    sync_bridge_state,
    update_customer_profile,
)
from backend.unstructured import (
    ensure_unstructured_ready,
    get_media_stream,
    get_unstructured_record,
    unified_search,
    upload_media_object,
    upsert_unstructured_record,
)

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="TechToYou Distributed Polyglot DB & Web API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_cluster_ready = threading.Event()
_sync_lock = threading.Lock()


def _ensure_ready():
    if not _cluster_ready.is_set():
        with _sync_lock:
            if not _cluster_ready.is_set():
                bootstrap_cluster(force_reseed=False)
                ensure_unstructured_ready(force_reseed=False)
                _cluster_ready.set()


@app.on_event("startup")
def on_startup():
    try:
        _ensure_ready()
    except Exception as exc:
        print(f"[TechCore Startup Warning] Cluster bootstrap deferred: {exc}")


class QueryDemoReq(BaseModel):
    mode: str = "partition_pruning"
    branch_id: int = 3


class MediaUploadReq(BaseModel):
    dataUrl: str
    filename: str = "upload.jpg"
    entityType: str = "general"
    entityId: str = "UNASSIGNED"
    branch: str = "HCM01"
    tags: List[str] = []
    caption: str = ""


class UnstructuredRecordReq(BaseModel):
    entityType: str
    entityId: str
    branch: str = "HCM01"
    title: Optional[str] = None
    summary: str = ""
    notes: str = ""
    tags: List[str] = []
    author: Optional[str] = None
    diagnostics: Optional[Dict[str, Any]] = None


@app.get("/api/health")
def api_health():
    return {"ok": True, "clusterBootstrapped": _cluster_ready.is_set()}


@app.get("/api/cluster/status")
def api_cluster_status():
    return get_cluster_status()


@app.post("/api/cluster/query-demo")
def api_cluster_query_demo(req: QueryDemoReq):
    try:
        return run_query_demo(req.mode, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class RoutineDemoReq(BaseModel):
    routine: str = "upgrade_tiers"
    branch_id: int = 1


@app.get("/api/cluster/routines")
def api_cluster_routines():
    _ensure_ready()
    return get_db_routines_status()


@app.post("/api/cluster/run-routine")
def api_cluster_run_routine(req: RoutineDemoReq):
    _ensure_ready()
    try:
        return run_db_routine_demo(req.routine, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/cluster/reset")
def api_cluster_reset():
    with _sync_lock:
        res = reset_cluster_data()
        _cluster_ready.set()
        return res


@app.get("/api/bridge/state")
def api_bridge_state():
    _ensure_ready()
    return get_bridge_state()


@app.post("/api/bridge/sync")
def api_bridge_sync(payload: Dict[str, Any]):
    with _sync_lock:
        if not _cluster_ready.is_set():
            bootstrap_cluster(force_reseed=False)
            ensure_unstructured_ready(force_reseed=False)
            _cluster_ready.set()
        return sync_bridge_state(payload)


@app.post("/api/media/upload")
def api_media_upload(req: MediaUploadReq):
    _ensure_ready()
    try:
        return upload_media_object(
            data_url=req.dataUrl,
            filename=req.filename,
            entity_type=req.entityType,
            entity_id=req.entityId,
            branch_code=req.branch,
            tags=req.tags,
            caption=req.caption,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/media/upload-file")
async def api_media_upload_file(
    file: UploadFile = File(...),
    entityType: str = Form("general"),
    entityId: str = Form("UNASSIGNED"),
    branch: str = Form("HCM01"),
    tags: str = Form(""),
    caption: str = Form(""),
):
    _ensure_ready()
    raw = await file.read()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    return upload_media_object(
        raw_bytes=raw,
        filename=file.filename or "upload.bin",
        entity_type=entityType,
        entity_id=entityId,
        branch_code=branch,
        tags=tag_list,
        caption=caption or (file.filename or ""),
    )


@app.get("/api/media/hash/{sha256}")
def api_media_get_by_hash(sha256: str):
    res = get_media_stream(sha256)
    if not res:
        raise HTTPException(status_code=404, detail="Media object not found")
    data, mime = res
    return Response(
        content=data,
        media_type=mime,
        headers={
            "ETag": f'"{sha256}"',
            "Cache-Control": "public, max-age=86400",
        },
    )


@app.post("/api/unstructured/record")
def api_unstructured_upsert(req: UnstructuredRecordReq):
    _ensure_ready()
    return upsert_unstructured_record(req.model_dump())


@app.get("/api/unstructured/record/{entity_type}/{entity_id}")
def api_unstructured_get(entity_type: str, entity_id: str):
    _ensure_ready()
    doc = get_unstructured_record(entity_type, entity_id)
    return {"found": doc is not None, "record": doc}


@app.get("/api/unified/search")
def api_unified_search(q: str = "", branch: str = "ALL", entity_type: str = "ALL"):
    _ensure_ready()
    bridge = get_bridge_state()
    return unified_search(q=q, branch_code=branch, entity_type=entity_type, bridge_state=bridge)


class CustomerRegisterRequest(BaseModel):
    name: str
    phone: str
    password: str
    email: str = ""
    province: str = ""
    address: str = ""


class CustomerLoginRequest(BaseModel):
    identifier: str
    password: str


class CustomerProfileUpdateRequest(BaseModel):
    name: str
    phone: str
    email: str = ""
    province: str = ""
    address: str = ""


@app.post("/api/customer/register")
def api_customer_register(req: CustomerRegisterRequest):
    _ensure_ready()
    return customer_register(
        name=req.name,
        phone=req.phone,
        password=req.password,
        email=req.email,
        province=req.province,
        address=req.address,
    )


@app.post("/api/customer/login")
def api_customer_login(req: CustomerLoginRequest):
    _ensure_ready()
    return customer_login(identifier=req.identifier, password=req.password)


@app.get("/api/customer/{customer_id}/profile")
def api_customer_profile_get(customer_id: str):
    _ensure_ready()
    prof = get_customer_profile(customer_id)
    if not prof:
        raise HTTPException(status_code=404, detail="Customer not found")
    return prof


@app.put("/api/customer/{customer_id}/profile")
def api_customer_profile_put(customer_id: str, req: CustomerProfileUpdateRequest):
    _ensure_ready()
    return update_customer_profile(
        customer_id=customer_id,
        name=req.name,
        phone=req.phone,
        email=req.email,
        province=req.province,
        address=req.address,
    )


class StaffAccountReq(BaseModel):
    staffId: str
    email: str = ""
    password: str


class StaffLoginReq(BaseModel):
    identifier: str
    password: str


@app.post("/api/staff/account")
def api_staff_account(req: StaffAccountReq):
    _ensure_ready()
    return staff_set_account(req.staffId, req.email, req.password)


@app.post("/api/staff/login")
def api_staff_login(req: StaffLoginReq):
    _ensure_ready()
    return staff_login(req.identifier, req.password)


# Serve static files cleanly (assets + Frontend separated into storefront, admin, shared)
FRONTEND_DIR = BASE_DIR / "frontend"
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")

STATIC_FILE_MAP = {
    "shop.html": FRONTEND_DIR / "storefront" / "shop.html",
    "product.html": FRONTEND_DIR / "storefront" / "product.html",
    "build-pc.html": FRONTEND_DIR / "storefront" / "build-pc.html",
    "cart.html": FRONTEND_DIR / "storefront" / "cart.html",
    "account.html": FRONTEND_DIR / "storefront" / "account.html",
    "shop.js": FRONTEND_DIR / "storefront" / "shop.js",
    "store-data.js": FRONTEND_DIR / "storefront" / "store-data.js",
    "shop.css": FRONTEND_DIR / "storefront" / "shop.css",
    "index.html": FRONTEND_DIR / "admin" / "index.html",
    "app.js": FRONTEND_DIR / "admin" / "app.js",
    "styles.css": FRONTEND_DIR / "shared" / "styles.css",
}


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/shop.html")


@app.get("/shop")
def shop_redirect():
    return RedirectResponse(url="/shop.html")


@app.get("/admin")
def admin_redirect():
    return RedirectResponse(url="/index.html")


@app.get("/{filename}")
def serve_root_file(filename: str):
    path = STATIC_FILE_MAP.get(filename)
    if path and path.exists():
        return FileResponse(str(path), headers={"Cache-Control": "no-cache"})
    raise HTTPException(status_code=404, detail="Not found")
