import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.auth import (
    RBACMiddleware,
    STAFF_COOKIE_NAME,
    assert_branch_in_scope,
    create_staff_token,
    extract_token_from_request,
    require_roles,
    require_staff,
    revoke_token,
)
from backend.bootstrap import bootstrap_cluster
from backend.service import (
    create_customer_scoped,
    create_order_scoped,
    create_product,
    customer_login,
    customer_register,
    delete_order_admin,
    delete_product,
    delete_staff_member,
    get_bridge_state,
    get_cluster_status,
    get_customer_profile,
    get_db_routines_status,
    get_overview_report,
    get_serial_info_service,
    get_storefront_state,
    list_customers_scoped,
    list_orders_scoped,
    list_products,
    list_staff_accounts,
    list_warranties_all,
    reset_cluster_data,
    run_db_routine_demo,
    run_query_demo,
    staff_login,
    staff_set_account,
    storefront_checkout,
    sync_bridge_state,
    update_customer_profile,
    update_order_status_scoped,
    update_product,
    update_serial_status_service,
    update_staff_role,
    update_warranty_status_service,
)
from backend.unstructured import (
    ensure_unstructured_ready,
    get_media_assets_for_entity,
    get_media_stream,
    get_unstructured_record,
    unified_search,
    upload_media_object,
    upsert_unstructured_record,
)

BASE_DIR = Path(__file__).resolve().parent.parent
APP_MODE = os.environ.get("TECHCORE_APP_MODE", "all").strip().lower()

app = FastAPI(
    title="TechToYou Storefront API" if APP_MODE == "storefront" else "TechToYou Distributed Polyglot DB & Web API",
    version="2.1.0",
    docs_url=None if APP_MODE == "storefront" else "/docs",
    redoc_url=None if APP_MODE == "storefront" else "/redoc",
    openapi_url=None if APP_MODE == "storefront" else "/openapi.json",
)

# RBACMiddleware registered before CORSMiddleware (Starlette executes LIFO so CORS wraps 401/403 too)
app.add_middleware(RBACMiddleware)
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


# ---------------------------------------------------------------------------
# Public Health & Storefront Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def api_health():
    return {"ok": True, "appMode": APP_MODE, "clusterBootstrapped": _cluster_ready.is_set()}


@app.get("/api/storefront/state")
def api_storefront_state():
    _ensure_ready()
    return get_storefront_state()


@app.post("/api/storefront/checkout")
def api_storefront_checkout(payload: Dict[str, Any]):
    with _sync_lock:
        if not _cluster_ready.is_set():
            bootstrap_cluster(force_reseed=False)
            ensure_unstructured_ready(force_reseed=False)
            _cluster_ready.set()
        return storefront_checkout(payload)


# ---------------------------------------------------------------------------
# Staff Authentication & RBAC Management
# ---------------------------------------------------------------------------

class StaffLoginReq(BaseModel):
    identifier: str
    password: str


class StaffAccountReq(BaseModel):
    staffId: str
    email: str = ""
    password: str = ""
    rbacRole: str = "nhan_vien"
    region: str = ""
    branch: str = "HCM01"
    name: str = ""


class StaffRoleUpdateReq(BaseModel):
    rbacRole: str
    region: Optional[str] = None
    branch: Optional[str] = None


@app.post("/api/staff/login")
def api_staff_login(req: StaffLoginReq):
    _ensure_ready()
    res = staff_login(req.identifier, req.password)
    if not res.get("ok"):
        raise HTTPException(status_code=401, detail=res.get("message") or "Sai email/mã nhân viên hoặc mật khẩu.")
    staff = res["staff"]
    token = create_staff_token(staff)
    resp = JSONResponse(content={"ok": True, "token": token, "staff": staff})
    resp.set_cookie(
        key=STAFF_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400,
    )
    return resp


@app.post("/api/staff/logout")
def api_staff_logout(request: Request):
    token = extract_token_from_request(request)
    revoke_token(token)
    resp = JSONResponse(content={"ok": True})
    resp.delete_cookie(STAFF_COOKIE_NAME)
    return resp


@app.get("/api/staff/me")
def api_staff_me(staff: Dict[str, Any] = Depends(require_staff)):
    return {"ok": True, "staff": staff}


@app.get("/api/staff/accounts")
def api_staff_accounts_list(staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return {"ok": True, "accounts": list_staff_accounts()}


@app.post("/api/staff/account")
def api_staff_account(req: StaffAccountReq, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    res = staff_set_account(
        staff_id=req.staffId,
        email=req.email,
        password=req.password,
        rbac_role=req.rbacRole,
        region=req.region,
        branch_code=req.branch,
        full_name=req.name,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("message") or "Không thể tạo tài khoản nhân sự.")
    return res


@app.put("/api/staff/{staff_id}/role")
def api_staff_update_role(staff_id: str, req: StaffRoleUpdateReq, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return update_staff_role(staff_id, req.rbacRole, req.region, req.branch)


@app.delete("/api/staff/{staff_id}")
def api_staff_delete(staff_id: str, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return delete_staff_member(staff_id)


# ---------------------------------------------------------------------------
# Admin-Only Cluster Monitoring, Demo & System Reports
# ---------------------------------------------------------------------------

class QueryDemoReq(BaseModel):
    mode: str = "partition_pruning"
    branch_id: int = 3


class RoutineDemoReq(BaseModel):
    routine: str = "upgrade_tiers"
    branch_id: int = 1


@app.get("/api/cluster/status")
def api_cluster_status(staff: Dict[str, Any] = Depends(require_roles("admin"))):
    return get_cluster_status()


@app.post("/api/cluster/query-demo")
def api_cluster_query_demo(req: QueryDemoReq, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    try:
        return run_query_demo(req.mode, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/cluster/routines")
def api_cluster_routines(staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return get_db_routines_status()


@app.post("/api/cluster/run-routine")
def api_cluster_run_routine(req: RoutineDemoReq, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    try:
        return run_db_routine_demo(req.routine, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/cluster/reset")
def api_cluster_reset(staff: Dict[str, Any] = Depends(require_roles("admin"))):
    with _sync_lock:
        res = reset_cluster_data()
        _cluster_ready.set()
        return res


@app.get("/api/reports/overview")
def api_reports_overview(branch: str = "ALL", staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return get_overview_report(branch)


# ---------------------------------------------------------------------------
# Scoped ERP State Bridge (Role + Region Enforced)
# ---------------------------------------------------------------------------

@app.get("/api/bridge/state")
def api_bridge_state(staff: Dict[str, Any] = Depends(require_staff)):
    _ensure_ready()
    return get_bridge_state(staff_ctx=staff)


@app.post("/api/bridge/sync")
def api_bridge_sync(payload: Dict[str, Any], staff: Dict[str, Any] = Depends(require_staff)):
    with _sync_lock:
        if not _cluster_ready.is_set():
            bootstrap_cluster(force_reseed=False)
            ensure_unstructured_ready(force_reseed=False)
            _cluster_ready.set()
        return sync_bridge_state(payload, staff_ctx=staff)


# ---------------------------------------------------------------------------
# Polyglot Unstructured (MongoDB + MinIO) & Unified Search
# ---------------------------------------------------------------------------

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
    specs: Optional[Dict[str, Any]] = None


@app.post("/api/media/upload")
def api_media_upload(req: MediaUploadReq, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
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
    staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien")),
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


@app.get("/api/media/entity/{entity_type}/{entity_id}")
def api_media_by_entity(entity_type: str, entity_id: str, staff: Dict[str, Any] = Depends(require_staff)):
    _ensure_ready()
    if staff["role"] == "nhan_vien" and entity_type == "warranty":
        raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền xem tài liệu bảo hành.")
    return {"ok": True, "items": get_media_assets_for_entity(entity_type, entity_id)}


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
def api_unstructured_upsert(req: UnstructuredRecordReq, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    payload = req.model_dump()
    if not payload.get("author"):
        payload["author"] = staff.get("id")
    return upsert_unstructured_record(payload)


@app.get("/api/unstructured/record/{entity_type}/{entity_id}")
def api_unstructured_get(entity_type: str, entity_id: str, staff: Dict[str, Any] = Depends(require_staff)):
    _ensure_ready()
    if staff["role"] == "nhan_vien" and entity_type == "warranty":
        raise HTTPException(status_code=403, detail="Nhân viên bán hàng không có quyền xem hồ sơ bảo hành.")
    doc = get_unstructured_record(entity_type, entity_id)
    if doc and staff["role"] == "nhan_vien" and entity_type == "order":
        doc_branch = str(doc.get("branch_code") or "").upper()
        if doc_branch and doc_branch not in (staff.get("allowedBranches") or []):
            raise HTTPException(status_code=403, detail="Không có quyền truy cập hồ sơ đơn hàng ngoài khu vực.")
    return {"found": doc is not None, "record": doc}


@app.get("/api/unified/search")
def api_unified_search(q: str = "", branch: str = "ALL", entity_type: str = "ALL", staff: Dict[str, Any] = Depends(require_staff)):
    _ensure_ready()
    role = staff["role"]
    allowed_branches = None
    allowed_types = None
    if role == "nhan_vien":
        if branch and branch != "ALL":
            assert_branch_in_scope(staff, branch)
        allowed_branches = staff.get("allowedBranches") or []
        allowed_types = ["order", "product"]
    elif role == "ky_thuat_vien":
        allowed_types = ["warranty", "product"]

    bridge = get_bridge_state(staff_ctx=staff)
    return unified_search(
        q=q,
        branch_code=branch,
        entity_type=entity_type,
        bridge_state=bridge,
        allowed_branches=allowed_branches,
        allowed_entity_types=allowed_types,
    )


# ---------------------------------------------------------------------------
# Direct REST Endpoints (Products, Orders, Customers, Warranties, Serials)
# ---------------------------------------------------------------------------

class ProductCreateReq(BaseModel):
    sku: str
    name: str
    category: str = "Linh kiện"
    brand: str = "TechToYou"
    price: float
    oldPrice: Optional[float] = None
    warranty: int = 36
    minStock: int = 4
    stock: int = 0
    branch: str = "HCM01"
    image: Optional[str] = None
    gallery: Optional[List[str]] = None
    specifications: Optional[Dict[str, Any]] = None


class ProductUpdateReq(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[float] = None
    oldPrice: Optional[float] = None
    warranty: Optional[int] = None
    minStock: Optional[int] = None
    image: Optional[str] = None
    gallery: Optional[List[str]] = None
    specifications: Optional[Dict[str, Any]] = None
    chipSpecs: Optional[List[str]] = None


@app.get("/api/products")
def api_products_list(q: str = "", category: str = "ALL", branch: str = "ALL", staff: Dict[str, Any] = Depends(require_staff)):
    _ensure_ready()
    if staff["role"] == "nhan_vien" and branch != "ALL":
        assert_branch_in_scope(staff, branch)
    return {"ok": True, "products": list_products(q=q, category=category, branch=branch)}


@app.post("/api/products")
def api_products_create(req: ProductCreateReq, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return create_product(req.model_dump())


@app.put("/api/products/{sku}")
def api_products_update(sku: str, req: ProductUpdateReq, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    return update_product(sku, req.model_dump(exclude_unset=True), staff_ctx=staff)


@app.delete("/api/products/{sku}")
def api_products_delete(sku: str, staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return delete_product(sku)


class OrderStatusReq(BaseModel):
    status: str
    branch: str = ""


@app.get("/api/orders")
def api_orders_list(branch: str = "ALL", staff: Dict[str, Any] = Depends(require_roles("admin", "nhan_vien"))):
    _ensure_ready()
    if staff["role"] == "nhan_vien" and branch != "ALL":
        assert_branch_in_scope(staff, branch)
    return {"ok": True, "orders": list_orders_scoped(staff, branch=branch)}


@app.post("/api/orders")
def api_orders_create(payload: Dict[str, Any], staff: Dict[str, Any] = Depends(require_roles("admin", "nhan_vien"))):
    _ensure_ready()
    assert_branch_in_scope(staff, payload.get("branch") or staff.get("branch"))
    return create_order_scoped(payload, staff_ctx=staff)


@app.put("/api/orders/{order_id}/status")
def api_orders_update_status(order_id: str, req: OrderStatusReq, staff: Dict[str, Any] = Depends(require_roles("admin", "nhan_vien"))):
    _ensure_ready()
    if req.branch:
        assert_branch_in_scope(staff, req.branch)
    return update_order_status_scoped(order_id, req.status, req.branch, staff_ctx=staff)


@app.delete("/api/orders/{order_id}")
def api_orders_delete(order_id: str, branch: str = "", staff: Dict[str, Any] = Depends(require_roles("admin"))):
    _ensure_ready()
    return delete_order_admin(order_id, branch=branch)


@app.get("/api/customers")
def api_customers_list(staff: Dict[str, Any] = Depends(require_roles("admin", "nhan_vien"))):
    _ensure_ready()
    return {"ok": True, "customers": list_customers_scoped(staff)}


@app.post("/api/customers")
def api_customers_create(payload: Dict[str, Any], staff: Dict[str, Any] = Depends(require_roles("admin", "nhan_vien"))):
    _ensure_ready()
    return create_customer_scoped(payload, staff_ctx=staff)


class WarrantyStatusReq(BaseModel):
    status: str
    branch: str = ""


class SerialStatusReq(BaseModel):
    status: str
    branch: str = ""


@app.get("/api/warranties")
def api_warranties_list(staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    return {"ok": True, "warranties": list_warranties_all()}


@app.put("/api/warranties/{warranty_id}/status")
def api_warranties_update_status(warranty_id: str, req: WarrantyStatusReq, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    return update_warranty_status_service(warranty_id, req.status, req.branch)


@app.get("/api/serials/{serial_number}")
def api_serial_lookup(serial_number: str, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    sr = get_serial_info_service(serial_number)
    if not sr:
        raise HTTPException(status_code=404, detail="Không tìm thấy Serial.")
    return {"ok": True, "serial": sr}


@app.put("/api/serials/{serial_number}/status")
def api_serial_update_status(serial_number: str, req: SerialStatusReq, staff: Dict[str, Any] = Depends(require_roles("admin", "ky_thuat_vien"))):
    _ensure_ready()
    return update_serial_status_service(serial_number, req.status, req.branch)


# ---------------------------------------------------------------------------
# Public Customer Portal Endpoints
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Static Files & HTML Pages
# ---------------------------------------------------------------------------

if (BASE_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(BASE_DIR / "assets")), name="assets")

STOREFRONT_STATIC = {
    "shop.html",
    "product.html",
    "build-pc.html",
    "cart.html",
    "account.html",
    "styles.css",
    "shop.css",
    "shop.js",
    "store-data.js",
}
ADMIN_STATIC = {
    "index.html",
    "styles.css",
    "app.js",
}
ALLOWED_STATIC = (
    STOREFRONT_STATIC
    if APP_MODE == "storefront"
    else (ADMIN_STATIC if APP_MODE == "admin" else (STOREFRONT_STATIC | ADMIN_STATIC))
)


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/index.html" if APP_MODE == "admin" else "/shop.html")


@app.get("/admin")
def admin_redirect():
    if APP_MODE == "storefront":
        raise HTTPException(status_code=404, detail="Not found")
    return RedirectResponse(url="/index.html")


@app.get("/{filename}")
def serve_root_file(filename: str):
    if filename in ALLOWED_STATIC:
        path = BASE_DIR / filename
        if path.exists():
            return FileResponse(str(path), headers={"Cache-Control": "no-cache"})
    raise HTTPException(status_code=404, detail="Not found")
