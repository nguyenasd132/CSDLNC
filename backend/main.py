import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.bootstrap import bootstrap_cluster, get_bootstrapped_nodes
from backend.config import BRANCH_NODES
from backend.service import (
    ServiceError,
    add_manual_serial,
    build_pc_template,
    cancel_order,
    cancel_stock_transfer,
    create_pos_order,
    create_stock_transfer,
    create_web_order,
    customer_login,
    customer_register,
    delete_manual_serial,
    filter_products_by_specs,
    get_bridge_state,
    get_cluster_status,
    get_customer_profile,
    get_db_routines_status,
    import_stock_from_supplier,
    receive_stock_transfer,
    reset_cluster_data,
    run_db_routine_demo,
    run_query_demo,
    staff_login,
    staff_set_account,
    sync_bridge_state,
    unpublish_pc_template,
    update_customer_profile,
    update_order_photos,
    update_order_status,
)
from backend.unstructured import (
    customer_safe_search,
    ensure_unstructured_ready,
    get_media_outbox_status,
    get_media_stream,
    get_unstructured_record,
    process_media_outbox,
    reconcile_media_refs,
    release_media_refs_for_entity,
    start_media_outbox_worker,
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
_all_nodes_bootstrapped = threading.Event()
_sync_lock = threading.Lock()


def _ensure_ready():
    if not _cluster_ready.is_set():
        with _sync_lock:
            if not _cluster_ready.is_set():
                try:
                    all_ok = bootstrap_cluster(force_reseed=False)
                    try:
                        ensure_unstructured_ready(force_reseed=False)
                    except Exception as u_exc:
                        print(f"[TechCore Unstructured Warning] {u_exc}")
                    _cluster_ready.set()
                    if all_ok:
                        _all_nodes_bootstrapped.set()
                except Exception as exc:
                    # Local Autonomy: if pg-hq is down but branch shards are online, allow serving from shards
                    status = get_cluster_status()
                    if status.get("onlineShards", 0) > 0:
                        _cluster_ready.set()
                        print(f"[TechCore Local Autonomy] pg-hq offline, serving from {status['onlineShards']}/{len(BRANCH_NODES)} shards: {exc}")
                    else:
                        raise


@app.on_event("startup")
def on_startup():
    try:
        _ensure_ready()
    except Exception as exc:
        print(f"[TechCore Startup Warning] Cluster bootstrap deferred: {exc}")
    start_media_outbox_worker(interval_sec=5.0)


class QueryDemoReq(BaseModel):
    mode: str = "partition_pruning"
    branch_id: int = 2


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
    status = get_cluster_status()
    if not _all_nodes_bootstrapped.is_set():
        bootstrapped = get_bootstrapped_nodes()
        needs_bootstrap = [
            n["node"] for n in status.get("nodes", [])
            if n.get("node") not in bootstrapped and (
                n.get("online")
                or "does not exist" in (n.get("error") or "").lower()
            )
        ]
        if needs_bootstrap:
            with _sync_lock:
                try:
                    all_ok = bootstrap_cluster(force_reseed=False, timeout_sec=3)
                    _cluster_ready.set()
                    if all_ok:
                        _all_nodes_bootstrapped.set()
                except Exception:
                    pass
            status = get_cluster_status()
    return status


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


_bridge_cache: Dict[str, Any] = {"ts": 0.0, "data": None}
_bridge_cache_lock = threading.Lock()


def _invalidate_bridge_cache():
    with _bridge_cache_lock:
        _bridge_cache["ts"] = 0.0
        _bridge_cache["data"] = None


def _get_cached_bridge_state(ttl_sec: float = 12.0) -> Dict[str, Any]:
    now = time.monotonic()
    with _bridge_cache_lock:
        if _bridge_cache["data"] is not None and (now - _bridge_cache["ts"]) < ttl_sec:
            return _bridge_cache["data"]
    data = get_bridge_state()
    with _bridge_cache_lock:
        _bridge_cache["data"] = data
        _bridge_cache["ts"] = time.monotonic()
    return data


@app.post("/api/cluster/run-routine")
def api_cluster_run_routine(req: RoutineDemoReq):
    _ensure_ready()
    try:
        res = run_db_routine_demo(req.routine, req.branch_id)
        _invalidate_bridge_cache()
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/cluster/reset")
def api_cluster_reset():
    with _sync_lock:
        res = reset_cluster_data()
        _invalidate_bridge_cache()
        _cluster_ready.set()
        return res


@app.get("/api/bridge/state")
def api_bridge_state():
    _ensure_ready()
    data = get_bridge_state()
    with _bridge_cache_lock:
        _bridge_cache["data"] = data
        _bridge_cache["ts"] = time.monotonic()
    return data


@app.post("/api/bridge/sync")
def api_bridge_sync(payload: Dict[str, Any]):
    _ensure_ready()
    with _sync_lock:
        res = sync_bridge_state(payload)
        _invalidate_bridge_cache()
        return res


class OrderItemReq(BaseModel):
    sku: str
    qty: int = 1
    price: Optional[int] = None
    name: Optional[str] = None


class PosOrderReq(BaseModel):
    branch: str = "HCM01"
    customerId: Optional[str] = None
    customerName: str = ""
    customerPhone: str = ""
    customerEmail: str = ""
    customerTier: str = "Thành viên"
    staffId: str = "NV-02"
    orderType: str = "Bán lẻ"
    paymentMethod: str = "Chuyển khoản"
    status: str = "Hoàn thành"
    items: List[OrderItemReq]
    clientRequestId: Optional[str] = None


class WebOrderReq(BaseModel):
    branch: str = "HCM01"
    customerId: Optional[str] = None
    customerName: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    rawAddress: str = ""
    paymentMethod: str = "Thanh toán khi nhận hàng (COD)"
    promoCode: str = ""
    items: List[OrderItemReq]
    clientRequestId: Optional[str] = None


class OrderStatusReq(BaseModel):
    status: str
    staffId: Optional[str] = "NV-02"
    branch: Optional[str] = None


class OrderCancelReq(BaseModel):
    branch: Optional[str] = None


class OrderPhotosReq(BaseModel):
    buildPhotos: List[str] = []
    branch: Optional[str] = None


class StockImportReq(BaseModel):
    branch: str = "HCM01"
    supplierId: str = "NCC-FPT"
    staffId: str = "NV-01"
    sku: str
    qty: int
    cost: float = 0
    note: str = "Nhập bổ sung kho"


class TransferCreateReq(BaseModel):
    from_branch: str = Field(alias="from")
    to_branch: str = Field(alias="to")
    sku: str
    qty: int
    initStatus: str = "Đang vận chuyển"

    model_config = {"populate_by_name": True}


class BomItemReq(BaseModel):
    sku: str
    qty: int = 1


class PcTemplateBuildReq(BaseModel):
    sku: Optional[str] = None
    name: str
    segment: str = "PC Gaming"
    pcCat: str = "i5"
    price: int
    oldPrice: Optional[int] = None
    image: str = "assets/products/PC-WHITE.jpg"
    gallery: List[str] = []
    chipSpecs: List[str] = []
    branch: str = "HCM01"
    buildQty: int = 1
    bom: List[BomItemReq] = []


class ManualSerialReq(BaseModel):
    serial: str
    sku: str
    branch: str = "HCM01"


@app.post("/api/orders/pos")
def api_create_pos_order(req: PosOrderReq):
    _ensure_ready()
    try:
        res = create_pos_order(
            branch=req.branch,
            items=[it.model_dump() for it in req.items],
            customer_id=req.customerId,
            customer_name=req.customerName,
            customer_phone=req.customerPhone,
            customer_email=req.customerEmail,
            customer_tier=req.customerTier,
            staff_id=req.staffId,
            order_type=req.orderType,
            payment_method=req.paymentMethod,
            status=req.status,
            client_request_id=req.clientRequestId,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/web")
def api_create_web_order(req: WebOrderReq):
    _ensure_ready()
    try:
        res = create_web_order(
            branch=req.branch,
            items=[it.model_dump() for it in req.items],
            customer_id=req.customerId,
            customer_name=req.customerName,
            phone=req.phone,
            email=req.email,
            address=req.address,
            raw_address=req.rawAddress,
            payment_method=req.paymentMethod,
            promo_code=req.promoCode,
            client_request_id=req.clientRequestId,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/{order_id}/status")
def api_update_order_status(order_id: str, req: OrderStatusReq):
    _ensure_ready()
    try:
        res = update_order_status(
            order_id=order_id,
            next_status=req.status,
            staff_id=req.staffId,
            branch=req.branch,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(order_id: str, req: Optional[OrderCancelReq] = None):
    _ensure_ready()
    try:
        res = cancel_order(order_id=order_id, branch=req.branch if req else None)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.put("/api/orders/{order_id}/photos")
def api_update_order_photos(order_id: str, req: OrderPhotosReq):
    _ensure_ready()
    try:
        res = update_order_photos(order_id=order_id, build_photos=req.buildPhotos, branch=req.branch)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/inventory/import")
def api_inventory_import(req: StockImportReq):
    _ensure_ready()
    try:
        res = import_stock_from_supplier(
            branch=req.branch,
            supplier_id=req.supplierId,
            sku=req.sku,
            qty=req.qty,
            cost=req.cost,
            staff_id=req.staffId,
            note=req.note,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/transfers")
def api_create_transfer(req: TransferCreateReq):
    _ensure_ready()
    try:
        res = create_stock_transfer(
            from_branch=req.from_branch,
            to_branch=req.to_branch,
            sku=req.sku,
            qty=req.qty,
            init_status=req.initStatus,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/transfers/{transfer_id}/receive")
def api_receive_transfer(transfer_id: str):
    _ensure_ready()
    try:
        res = receive_stock_transfer(transfer_id)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/transfers/{transfer_id}/cancel")
def api_cancel_transfer(transfer_id: str):
    _ensure_ready()
    try:
        res = cancel_stock_transfer(transfer_id)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/pc-templates/build")
def api_build_pc_template(req: PcTemplateBuildReq):
    _ensure_ready()
    try:
        res = build_pc_template(
            sku=req.sku,
            name=req.name,
            segment=req.segment,
            pc_cat=req.pcCat,
            price=req.price,
            old_price=req.oldPrice,
            image=req.image,
            gallery=req.gallery,
            chip_specs=req.chipSpecs,
            branch=req.branch,
            build_qty=req.buildQty,
            bom=[b.model_dump() for b in req.bom],
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/pc-templates/{sku}/unpublish")
def api_unpublish_pc_template(sku: str):
    _ensure_ready()
    try:
        res = unpublish_pc_template(sku)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/serials")
def api_add_manual_serial(req: ManualSerialReq):
    _ensure_ready()
    try:
        res = add_manual_serial(serial_number=req.serial, sku=req.sku, branch=req.branch)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.delete("/api/serials/{serial_number}")
def api_delete_manual_serial(serial_number: str, branch: Optional[str] = None):
    _ensure_ready()
    try:
        res = delete_manual_serial(serial_number=serial_number, branch=branch)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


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


@app.delete("/api/media/entity/{entity_type}/{entity_id}")
def api_media_release_entity(entity_type: str, entity_id: str):
    _ensure_ready()
    try:
        return release_media_refs_for_entity(entity_type, entity_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/media/outbox")
def api_media_outbox_status(limit: int = 20):
    _ensure_ready()
    return get_media_outbox_status(limit=limit)


@app.post("/api/media/outbox/flush")
def api_media_outbox_flush(limit: int = 50):
    _ensure_ready()
    return process_media_outbox(limit=limit)


@app.post("/api/media/reconcile")
def api_media_reconcile(prune_orphans: bool = False):
    _ensure_ready()
    try:
        return reconcile_media_refs(prune_orphan_minio=prune_orphans)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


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
    bridge = _get_cached_bridge_state()
    return unified_search(q=q, branch_code=branch, entity_type=entity_type, bridge_state=bridge)


@app.get("/api/customer/search")
def api_customer_safe_search(q: str = "", scope: str = "public", customer_id: str = ""):
    _ensure_ready()
    bridge = _get_cached_bridge_state()
    return customer_safe_search(q=q, scope=scope, customer_id=customer_id, bridge_state=bridge)


@app.get("/api/products/filter")
def api_products_filter(
    category: str = "ALL",
    brand: str = "ALL",
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    q: str = "",
    sort: str = "featured",
    ram_gb: Optional[int] = None,
    ram_type: str = "",
    socket: str = "",
    vram_gb: Optional[int] = None,
    storage_gb: Optional[int] = None,
    wattage: Optional[int] = None,
    efficiency: str = "",
    form_factor: str = "",
    cooling_type: str = "",
    refresh_hz: Optional[int] = None,
):
    _ensure_ready()
    return filter_products_by_specs(
        category=category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        q=q,
        sort=sort,
        ram_gb=ram_gb,
        ram_type=ram_type,
        socket=socket,
        vram_gb=vram_gb,
        storage_gb=storage_gb,
        wattage=wattage,
        efficiency=efficiency,
        form_factor=form_factor,
        cooling_type=cooling_type,
        refresh_hz=refresh_hz,
    )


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


# Serve static files cleanly (frontend/assets + HTML/CSS/JS)
FRONTEND_DIR = BASE_DIR / "frontend"
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")

ALLOWED_STATIC = {
    "shop.html",
    "product.html",
    "build-pc.html",
    "cart.html",
    "account.html",
    "index.html",
    "styles.css",
    "shop.css",
    "app.js",
    "shop.js",
    "store-data.js",
}


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/shop.html")


@app.get("/{filename}")
def serve_root_file(filename: str):
    if filename in ALLOWED_STATIC:
        path = FRONTEND_DIR / filename
        if path.exists():
            return FileResponse(str(path), headers={"Cache-Control": "no-cache"})
    raise HTTPException(status_code=404, detail="Not found")
