import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.bootstrap import bootstrap_cluster, get_bootstrapped_nodes
from backend.config import BRANCH_NODES, CODE_TO_BRANCH_ID, get_node_branch_info
from backend.db import get_circuit_breaker_status
from backend.pos_auth import (
    ADMIN_SESSION_TTL_SECONDS,
    CUSTOMER_SESSION_TTL_SECONDS,
    POS_SESSION_TTL_SECONDS,
    admin_login,
    clear_pos_auth_state,
    customer_session_login,
    customer_session_register,
    is_system_admin,
    peek_session,
    pos_login,
    revoke_pos_session,
    revoke_session,
    staff_has_perm,
    update_customer_session_profile,
    validate_admin_session,
    validate_customer_session,
    validate_pos_session,
)
from backend.service import (
    ServiceError,
    add_manual_serial,
    add_warranty_history_entry,
    build_pc_template,
    cancel_order,
    cancel_stock_transfer,
    create_customer,
    create_pos_order,
    create_stock_transfer,
    create_warranty_ticket,
    create_web_order,
    delete_manual_serial,
    delete_warranty_ticket,
    dispatch_stock_transfer,
    ensure_warranty_in_branch,
    filter_products_by_specs,
    flush_branch_hq_outbox,
    get_branch_hq_outbox_status,
    get_branch_warranties,
    get_bridge_state,
    get_cluster_status,
    get_customer_orders,
    get_customer_profile,
    get_db_routines_status,
    get_entity_branch_and_owner,
    get_hq_warranties,
    get_order_restock_journal_status,
    get_pos_state,
    get_scoped_bridge_state,
    get_storefront_state,
    get_stuck_transfers,
    get_warranty_history,
    import_stock_from_supplier,
    lookup_warranty_indexed,
    receive_stock_transfer,
    reconcile_order_restock_journal,
    reset_cluster_data,
    retry_stock_transfer,
    run_db_routine_demo,
    run_query_demo,
    staff_set_account,
    start_branch_hq_sync_worker,
    sync_bridge_state,
    unpublish_pc_template,
    update_customer_profile,
    update_order_photos,
    update_order_status,
)
from backend.lookup import lookup_state
from backend.unstructured import (
    customer_safe_search,
    ensure_unstructured_ready,
    get_media_links_for_entity,
    get_media_links_for_hash,
    get_media_outbox_status,
    get_media_stream,
    get_unstructured_record,
    get_warranty_photos,
    get_warranty_photos_map,
    is_replicated_product_media_hash,
    is_static_asset_hash,
    process_media_outbox,
    reconcile_media_refs,
    release_media_refs_for_entity,
    start_media_outbox_worker,
    unified_search,
    upload_media_object,
    upload_media_with_branch_fallback,
    upsert_unstructured_record,
)

BASE_DIR = Path(__file__).resolve().parent.parent

ADMIN_COOKIE = "tty_admin_token"
POS_COOKIE = "tty_pos_token"
CUSTOMER_COOKIE = "tty_customer_token"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

app = FastAPI(title="TechToYou Distributed Polyglot DB & Web API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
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


# Giá trị mẫu trong mã nguồn, dùng để nhắc người triển khai đổi mật khẩu
_SECRET_DEFAULTS = {
    "PG_ADMIN_PASS": "techcore_pass",
    "PG_APP_PASS": "techcore_app_pass",
    "MONGO_PASS": "techcore_mongo_pass",
    "MINIO_SECRET_KEY": "techcore_minio_pass",
}


@app.on_event("startup")
def on_startup():
    try:
        _ensure_ready()
    except Exception as exc:
        print(f"[TechCore Startup Warning] Cluster bootstrap deferred: {exc}")
    default_secrets = [k for k in _SECRET_DEFAULTS if os.environ.get(k) in (None, "", _SECRET_DEFAULTS[k])]
    if default_secrets:
        print(f"[TechToYou] Đang dùng mật khẩu mẫu cho: {', '.join(default_secrets)}. Đặt giá trị riêng trong .env khi chạy thật.")
    start_media_outbox_worker(interval_sec=5.0)
    start_branch_hq_sync_worker(interval_sec=5.0)


# =============================================================================
# Auth Extraction & Authorization Dependencies
# =============================================================================


def _bearer_from_header(authorization: Optional[str]) -> str:
    if authorization:
        val = authorization.strip()
        if val.lower().startswith("bearer "):
            return val[7:].strip()
    return ""


def _set_session_cookie(response: Response, cookie_name: str, token: str, max_age: int) -> None:
    response.set_cookie(
        key=cookie_name,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response, cookie_name: str) -> None:
    response.delete_cookie(key=cookie_name, path="/")


def _extract_pos_token(
    request: Request,
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> str:
    if x_pos_token and x_pos_token.strip():
        return x_pos_token.strip()
    bearer = _bearer_from_header(authorization)
    if bearer:
        return bearer
    if x_customer_token and x_customer_token.strip():
        return x_customer_token.strip()
    if x_admin_token and x_admin_token.strip():
        return x_admin_token.strip()
    return str(request.cookies.get(POS_COOKIE) or "").strip()


def _extract_admin_token(
    request: Request,
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> str:
    if x_admin_token and x_admin_token.strip():
        return x_admin_token.strip()
    bearer = _bearer_from_header(authorization)
    if bearer:
        return bearer
    # If another role's explicit header is sent to an admin endpoint, pass it through so validator rejects with 403
    if x_pos_token and x_pos_token.strip():
        return x_pos_token.strip()
    if x_customer_token and x_customer_token.strip():
        return x_customer_token.strip()
    return str(request.cookies.get(ADMIN_COOKIE) or "").strip()


def _extract_customer_token(
    request: Request,
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> str:
    if x_customer_token and x_customer_token.strip():
        return x_customer_token.strip()
    bearer = _bearer_from_header(authorization)
    if bearer:
        return bearer
    if x_pos_token and x_pos_token.strip():
        return x_pos_token.strip()
    if x_admin_token and x_admin_token.strip():
        return x_admin_token.strip()
    return str(request.cookies.get(CUSTOMER_COOKIE) or "").strip()


def _extract_optional_customer_session(
    request: Request,
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> Optional[Dict[str, Any]]:
    candidates = []
    if x_customer_token and x_customer_token.strip():
        candidates.append(x_customer_token.strip())
    bearer = _bearer_from_header(authorization)
    if bearer:
        candidates.append(bearer)
    cookie_tok = str(request.cookies.get(CUSTOMER_COOKIE) or "").strip()
    if cookie_tok:
        candidates.append(cookie_tok)
    for tok in candidates:
        sess = peek_session(tok)
        if sess and sess.get("kind") == "customer":
            return sess
    return None


def _require_pos_session(token: str = Depends(_extract_pos_token)) -> Dict[str, Any]:
    try:
        return validate_pos_session(token)
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


def _require_admin_session(token: str = Depends(_extract_admin_token)) -> Dict[str, Any]:
    try:
        return validate_admin_session(token)
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


def _require_system_admin(session: Dict[str, Any] = Depends(_require_admin_session)) -> Dict[str, Any]:
    staff = session["staff"]
    if not is_system_admin(staff):
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên toàn hệ thống mới có quyền thực hiện thao tác này.")
    return session


def _require_admin_role(session: Dict[str, Any] = Depends(_require_admin_session)) -> Dict[str, Any]:
    staff = session["staff"]
    if str(staff.get("rbacRole") or "").lower() != "admin":
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên mới có quyền thực hiện thao tác này.")
    return session


def _require_customer_session(token: str = Depends(_extract_customer_token)) -> Dict[str, Any]:
    try:
        return validate_customer_session(token)
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


def _enforce_staff_branch(staff: Dict[str, Any], target_branch: Optional[str]) -> str:
    staff_branch = str(staff.get("branch") or "").strip().upper()
    if staff_branch == "ALL":
        return str(target_branch or "HCM01").strip().upper()
    if target_branch and str(target_branch).strip().upper() != staff_branch:
        raise HTTPException(status_code=403, detail="Bạn không có quyền thao tác trên dữ liệu của chi nhánh khác.")
    return staff_branch


def _enforce_staff_perm(session: Dict[str, Any], perm_id: str, msg: str = "Bạn không có quyền thực hiện chức năng này.") -> None:
    staff = session["staff"]
    perms = session.get("permissions") or {}
    if str(staff.get("rbacRole") or "").lower() == "admin":
        return
    if not perms.get(perm_id) and not staff_has_perm(staff, perm_id):
        raise HTTPException(status_code=403, detail=msg)


# =============================================================================
# Bridge Cache
# =============================================================================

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


# =============================================================================
# Request Models
# =============================================================================


class QueryDemoReq(BaseModel):
    mode: str = "partition_pruning"
    branch_id: int = 2


class RoutineDemoReq(BaseModel):
    routine: str = "upgrade_tiers"
    branch_id: int = 1


class MediaUploadReq(BaseModel):
    dataUrl: str
    filename: str = "upload.jpg"
    entityType: str = "general"
    entityId: str = "UNASSIGNED"
    branch: str = "HCM01"
    tags: List[str] = []
    caption: str = ""
    contentHash: Optional[str] = None


class PosWarrantyPhotoReq(BaseModel):
    dataUrl: str
    filename: str = "anh-bao-hanh.jpg"
    caption: str = ""
    tags: List[str] = []
    contentHash: Optional[str] = None


class WarrantyCreateReq(BaseModel):
    branch: Optional[str] = None
    serial: str
    issue: str
    customerId: Optional[str] = None
    id: Optional[str] = None
    receivedDate: Optional[str] = None
    status: str = "Đang kiểm tra"


class WarrantyHistoryCreateReq(BaseModel):
    branch: Optional[str] = None
    status: Optional[str] = None
    action: str = "SERVICE_UPDATE"
    note: str = ""
    diagnosis: str = ""
    costCharged: float = 0
    loggedAt: Optional[str] = None
    serviceId: Optional[str] = None
    returnDate: Optional[str] = None
    updateTicketStatus: bool = False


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


class OrderItemReq(BaseModel):
    sku: str
    qty: int = 1
    price: Optional[int] = None
    name: Optional[str] = None
    serials: Optional[List[str]] = None


class PosOrderReq(BaseModel):
    branch: str = "HCM01"
    customerId: Optional[str] = None
    customerName: str = ""
    customerPhone: str = ""
    customerEmail: str = ""
    customerTier: str = "Thành viên"
    staffId: Optional[str] = None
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
    staffId: Optional[str] = None
    branch: Optional[str] = None


class OrderCancelReq(BaseModel):
    branch: Optional[str] = None


class OrderPhotosReq(BaseModel):
    buildPhotos: List[str] = []
    branch: Optional[str] = None


class StockImportReq(BaseModel):
    branch: str = "HCM01"
    supplierId: str = "NCC-FPT"
    staffId: Optional[str] = None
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
    actorBranch: Optional[str] = None
    note: str = ""
    clientRequestId: Optional[str] = None

    model_config = {"populate_by_name": True}


class TransferActionReq(BaseModel):
    actorBranch: Optional[str] = None


class CustomerCreateReq(BaseModel):
    name: str
    phone: str
    email: str = ""
    address: str = ""
    tier: str = "Thành viên"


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


class StaffAccountReq(BaseModel):
    staffId: str
    email: str = ""
    password: str


class StaffLoginReq(BaseModel):
    identifier: str
    password: str


class PosLoginReq(BaseModel):
    identifier: str
    password: str


class PosSaleReq(BaseModel):
    # Branch, staffId, price, and tier from client are always ignored in favor of server values.
    branch: Optional[str] = None
    staffId: Optional[str] = None
    customerId: Optional[str] = None
    customerName: str = ""
    customerPhone: str = ""
    customerEmail: str = ""
    customerTier: str = "Thành viên"
    orderType: str = "Bán lẻ"
    paymentMethod: str = "Tiền mặt"
    status: str = "Hoàn thành"
    items: List[OrderItemReq]
    clientRequestId: Optional[str] = None


class PosOrderStatusReq(BaseModel):
    status: str
    staffId: Optional[str] = None
    branch: Optional[str] = None


class PosTransferCreateReq(BaseModel):
    from_branch: str = Field(alias="from")
    to_branch: Optional[str] = Field(default=None, alias="to")
    sku: str
    qty: int
    initStatus: Optional[str] = None
    actorBranch: Optional[str] = None
    note: str = ""
    clientRequestId: Optional[str] = None

    model_config = {"populate_by_name": True}


# =============================================================================
# Public Health & Storefront Catalog Endpoints
# =============================================================================


@app.get("/api/health")
def api_health():
    node_info = get_node_branch_info()
    return {
        "ok": True,
        "clusterBootstrapped": _cluster_ready.is_set(),
        "nodeBranch": node_info["id"] if node_info else None,
        "nodeBranchCode": node_info["code"] if node_info else None,
        "nodeBranchName": node_info["name"] if node_info else None,
        "circuitBreakers": get_circuit_breaker_status(),
    }


@app.get("/api/auth/session")
def api_auth_session(
    kind: str = "admin",
    request: Request = None,
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    """Non-throwing session probe for browser bootstrap so unauthenticated page loads return HTTP 200 instead of HTTP 401."""
    clean_kind = (kind or "admin").strip().lower()
    if clean_kind == "admin":
        tok = _extract_admin_token(request, x_admin_token, x_pos_token, x_customer_token, authorization)
        if not tok:
            return {"ok": True, "authenticated": False, "kind": "admin"}
        try:
            sess = validate_admin_session(tok)
            return {
                "ok": True,
                "authenticated": True,
                "kind": "admin",
                "staff": sess["staff"],
                "permissions": sess["permissions"],
                "expiresAt": sess["expiresAt"],
            }
        except ServiceError as exc:
            if exc.status_code == 403:
                return {"ok": True, "authenticated": False, "kind": "admin", "forbidden": True, "detail": exc.message}
            return {"ok": True, "authenticated": False, "kind": "admin"}
    if clean_kind == "pos":
        tok = _extract_pos_token(request, x_pos_token, x_admin_token, x_customer_token, authorization)
        if not tok:
            return {"ok": True, "authenticated": False, "kind": "pos"}
        try:
            sess = validate_pos_session(tok)
            return {
                "ok": True,
                "authenticated": True,
                "kind": "pos",
                "staff": sess["staff"],
                "permissions": sess.get("permissions") or {},
                "posCapabilities": sess.get("posCapabilities") or {},
                "expiresAt": sess["expiresAt"],
            }
        except ServiceError as exc:
            if exc.status_code == 403:
                return {"ok": True, "authenticated": False, "kind": "pos", "forbidden": True, "detail": exc.message}
            return {"ok": True, "authenticated": False, "kind": "pos"}
    if clean_kind == "customer":
        tok = _extract_customer_token(request, x_customer_token, x_pos_token, x_admin_token, authorization)
        if not tok:
            return {"ok": True, "authenticated": False, "kind": "customer"}
        try:
            sess = validate_customer_session(tok)
            return {
                "ok": True,
                "authenticated": True,
                "kind": "customer",
                "customer": sess["customer"],
                "expiresAt": sess["expiresAt"],
            }
        except ServiceError:
            return {"ok": True, "authenticated": False, "kind": "customer"}
    return {"ok": True, "authenticated": False, "kind": clean_kind}


@app.get("/api/storefront/state")
def api_storefront_state():
    """Public storefront catalog and branch stock only — never exposes customers, orders, staff, or hashes."""
    _ensure_ready()
    return get_storefront_state()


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


# =============================================================================
# Admin ERP Session & Cluster Maintenance Endpoints
# =============================================================================


@app.post("/api/admin/login")
def api_admin_login(req: StaffLoginReq, response: Response):
    _ensure_ready()
    try:
        res = admin_login(req.identifier, req.password)
        _set_session_cookie(response, ADMIN_COOKIE, res["token"], ADMIN_SESSION_TTL_SECONDS)
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/admin/logout")
def api_admin_logout(response: Response, token: str = Depends(_extract_admin_token)):
    revoke_session(token)
    _clear_session_cookie(response, ADMIN_COOKIE)
    return {"ok": True}


@app.get("/api/admin/me")
def api_admin_me(session: Dict[str, Any] = Depends(_require_admin_session)):
    return {
        "ok": True,
        "staff": session["staff"],
        "permissions": session["permissions"],
        "expiresAt": session["expiresAt"],
    }


@app.post("/api/staff/login")
def api_staff_login(req: StaffLoginReq, response: Response):
    _ensure_ready()
    try:
        res = admin_login(req.identifier, req.password)
        _set_session_cookie(response, ADMIN_COOKIE, res["token"], ADMIN_SESSION_TTL_SECONDS)
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/staff/account")
def api_staff_account(req: StaffAccountReq, session: Dict[str, Any] = Depends(_require_admin_role)):
    _ensure_ready()
    actor = session["staff"]
    target_id = str(req.staffId or "").strip()
    if target_id.upper() == "ADMIN" and not is_system_admin(actor):
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên toàn hệ thống mới được đổi mật khẩu tài khoản ADMIN.")
    res = staff_set_account(target_id, req.email, req.password)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("message") or "Không thể thiết lập tài khoản nhân viên.")
    _invalidate_bridge_cache()
    return res


@app.get("/api/cluster/status")
def api_cluster_status(session: Dict[str, Any] = Depends(_require_system_admin)):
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
def api_cluster_query_demo(req: QueryDemoReq, session: Dict[str, Any] = Depends(_require_system_admin)):
    try:
        return run_query_demo(req.mode, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/cluster/routines")
def api_cluster_routines(session: Dict[str, Any] = Depends(_require_system_admin)):
    _ensure_ready()
    return get_db_routines_status()


@app.post("/api/cluster/run-routine")
def api_cluster_run_routine(req: RoutineDemoReq, session: Dict[str, Any] = Depends(_require_system_admin)):
    _ensure_ready()
    try:
        res = run_db_routine_demo(req.routine, req.branch_id)
        _invalidate_bridge_cache()
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/cluster/reset")
def api_cluster_reset(session: Dict[str, Any] = Depends(_require_system_admin)):
    with _sync_lock:
        res = reset_cluster_data()
        clear_pos_auth_state()
        _invalidate_bridge_cache()
        _cluster_ready.set()
        return res


# =============================================================================
# Admin ERP Bridge & Operational Endpoints
# =============================================================================


@app.get("/api/bridge/state")
def api_bridge_state(session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    staff = session["staff"]
    perms = session["permissions"]
    if is_system_admin(staff):
        data = get_bridge_state()
        with _bridge_cache_lock:
            _bridge_cache["data"] = data
            _bridge_cache["ts"] = time.monotonic()
        return {**data, "sessionStaff": dict(staff), "permissions": dict(perms)}
    return get_scoped_bridge_state(staff, perms)


@app.post("/api/bridge/sync")
def api_bridge_sync(payload: Dict[str, Any], session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    try:
        with _sync_lock:
            res = sync_bridge_state(payload, session_staff=session["staff"], permissions=session["permissions"])
            _invalidate_bridge_cache()
            return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/pos")
def api_create_pos_order(req: PosOrderReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    staff = session["staff"]
    _enforce_staff_perm(session, "orders", "Bạn không có quyền tạo đơn hàng tại quầy.")
    if str(staff.get("rbacRole") or "").lower() == "tech":
        raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền lập hóa đơn bán hàng.")
    effective_branch = _enforce_staff_branch(staff, req.branch)
    try:
        res = create_pos_order(
            branch=effective_branch,
            items=[it.model_dump() for it in req.items],
            customer_id=req.customerId,
            customer_name=req.customerName,
            customer_phone=req.customerPhone,
            customer_email=req.customerEmail,
            customer_tier=req.customerTier,
            staff_id=staff["id"],
            order_type=req.orderType,
            payment_method=req.paymentMethod,
            status=req.status,
            client_request_id=req.clientRequestId,
            allow_tier_override=(str(staff.get("rbacRole") or "").lower() == "admin"),
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/web")
def api_create_web_order(
    req: WebOrderReq,
    customer_session: Optional[Dict[str, Any]] = Depends(_extract_optional_customer_session),
):
    """Public guest checkout OR authenticated customer checkout (server owns pricing and identity)."""
    _ensure_ready()
    auth_cid = customer_session["customer"]["id"] if customer_session else None
    try:
        res = create_web_order(
            branch=req.branch,
            items=[it.model_dump() for it in req.items],
            customer_id=None,
            customer_name=req.customerName,
            phone=req.phone,
            email=req.email,
            address=req.address,
            raw_address=req.rawAddress,
            payment_method=req.paymentMethod,
            promo_code=req.promoCode,
            client_request_id=req.clientRequestId,
            authenticated_customer_id=auth_cid,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/{order_id}/status")
def api_update_order_status(
    order_id: str,
    req: OrderStatusReq,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    _enforce_staff_perm(session, "orders", "Bạn không có quyền cập nhật trạng thái đơn hàng.")
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        res = update_order_status(
            order_id=order_id,
            next_status=req.status,
            staff_id=staff["id"],
            branch=req.branch if is_all else staff["branch"],
            restrict_to_branch=(not is_all),
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    req: Optional[OrderCancelReq] = None,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    _enforce_staff_perm(session, "orders", "Bạn không có quyền hủy đơn hàng.")
    if str(staff.get("rbacRole") or "").lower() == "tech":
        raise HTTPException(status_code=403, detail="Kỹ thuật viên không có quyền hủy đơn hàng.")
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        res = cancel_order(
            order_id=order_id,
            branch=(req.branch if req else None) if is_all else staff["branch"],
            restrict_to_branch=(not is_all),
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.put("/api/orders/{order_id}/photos")
def api_update_order_photos(
    order_id: str,
    req: OrderPhotosReq,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    if role not in ("admin", "tech"):
        _enforce_staff_perm(session, "orders", "Bạn không có quyền cập nhật ảnh lắp ráp cho đơn hàng.")
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        res = update_order_photos(
            order_id=order_id,
            build_photos=req.buildPhotos,
            branch=req.branch if is_all else staff["branch"],
            restrict_to_branch=(not is_all),
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/inventory/import")
def api_inventory_import(req: StockImportReq, session: Dict[str, Any] = Depends(_require_admin_role)):
    _ensure_ready()
    staff = session["staff"]
    effective_branch = _enforce_staff_branch(staff, req.branch)
    try:
        res = import_stock_from_supplier(
            branch=effective_branch,
            supplier_id=req.supplierId,
            sku=req.sku,
            qty=req.qty,
            cost=req.cost,
            staff_id=staff["id"],
            note=req.note,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/api/transfers/stuck")
def api_get_stuck_transfers(session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    staff = session["staff"]
    staff_branch = str(staff.get("branch") or "ALL").strip().upper()
    items = get_stuck_transfers(branch_code=None if staff_branch == "ALL" else staff_branch)
    return {"ok": True, "count": len(items), "transfers": items}


@app.post("/api/transfers")
def api_create_transfer(req: TransferCreateReq, session: Dict[str, Any] = Depends(_require_admin_role)):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        return create_stock_transfer(
            from_branch=req.from_branch,
            to_branch=req.to_branch if is_all else staff["branch"],
            sku=req.sku,
            qty=req.qty,
            init_status=req.initStatus if is_all else "Chờ duyệt",
            actor_branch=None if is_all else staff["branch"],
            note=req.note,
            client_request_id=req.clientRequestId,
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/transfers/{transfer_id}/dispatch")
def api_dispatch_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_admin_role),
):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        return dispatch_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=(req.actorBranch if req else None) if is_all else staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/transfers/{transfer_id}/receive")
def api_receive_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_admin_role),
):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        return receive_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=None if is_all else staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/transfers/{transfer_id}/cancel")
def api_cancel_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_admin_role),
):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        return cancel_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=None if is_all else staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/transfers/{transfer_id}/retry")
def api_retry_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_admin_role),
):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        return retry_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=(req.actorBranch if req else None) if is_all else staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/customers")
def api_create_customer(req: CustomerCreateReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    if role != "admin" and not (session["permissions"].get("partners") or session["permissions"].get("orders")):
        raise HTTPException(status_code=403, detail="Bạn không có quyền thêm khách hàng mới.")
    effective_tier = req.tier if role == "admin" else "Thành viên"
    try:
        res = create_customer(
            name=req.name,
            phone=req.phone,
            email=req.email,
            address=req.address,
            tier=effective_tier,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/pc-templates/build")
def api_build_pc_template(req: PcTemplateBuildReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    _enforce_staff_perm(session, "pc-templates", "Bạn không có quyền dựng và đăng cấu hình PC mẫu.")
    effective_branch = _enforce_staff_branch(session["staff"], req.branch)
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
            branch=effective_branch,
            build_qty=req.buildQty,
            bom=[b.model_dump() for b in req.bom],
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/pc-templates/{sku}/unpublish")
def api_unpublish_pc_template(sku: str, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    _enforce_staff_perm(session, "pc-templates", "Bạn không có quyền gỡ cấu hình PC mẫu.")
    try:
        res = unpublish_pc_template(sku)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/serials")
def api_add_manual_serial(req: ManualSerialReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    if role != "admin" and not (role == "tech" and session["permissions"].get("inventory")):
        raise HTTPException(status_code=403, detail="Bạn không có quyền thêm mã Serial vào kho.")
    effective_branch = _enforce_staff_branch(staff, req.branch)
    try:
        res = add_manual_serial(serial_number=req.serial, sku=req.sku, branch=effective_branch)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.delete("/api/serials/{serial_number}")
def api_delete_manual_serial(
    serial_number: str,
    branch: Optional[str] = None,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    if role != "admin" and not (role == "tech" and session["permissions"].get("inventory")):
        raise HTTPException(status_code=403, detail="Bạn không có quyền xóa mã Serial.")
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        res = delete_manual_serial(
            serial_number=serial_number,
            branch=branch if is_all else staff["branch"],
            restrict_to_branch=(not is_all),
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


# =============================================================================
# Media & Unstructured / Unified Search Endpoints
# =============================================================================


def _authorize_staff_entity_write(
    session: Dict[str, Any],
    entity_type: str,
    entity_id: str,
    branch: Optional[str],
) -> str:
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    perms = session.get("permissions") or {}
    et = str(entity_type or "general").strip().lower()

    if role != "admin":
        if et == "product" and role != "tech":
            raise HTTPException(status_code=403, detail="Bạn không có quyền cập nhật hình ảnh sản phẩm.")
        if et == "order" and role != "tech" and not perms.get("orders"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền đính kèm hồ sơ cho đơn hàng.")
        if et == "warranty" and not perms.get("warranty"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền đính kèm hồ sơ bảo hành.")

    effective_branch = _enforce_staff_branch(staff, branch)
    if str(staff.get("branch") or "").upper() != "ALL" and et in ("order", "warranty") and entity_id and entity_id != "UNASSIGNED":
        meta = get_entity_branch_and_owner(et, entity_id)
        if meta and meta["branch"] != effective_branch:
            raise HTTPException(status_code=403, detail="Bạn không có quyền thao tác trên hồ sơ của chi nhánh khác.")
    return effective_branch


@app.post("/api/media/upload")
def api_media_upload(req: MediaUploadReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    effective_branch = _authorize_staff_entity_write(session, req.entityType, req.entityId, req.branch)
    if len(req.dataUrl or "") > int(MAX_UPLOAD_BYTES * 1.4):
        raise HTTPException(status_code=413, detail="Tệp tải lên vượt quá dung lượng cho phép.")
    try:
        if str(req.entityType or "").strip().lower() == "warranty":
            res = upload_media_with_branch_fallback(
                data_url=req.dataUrl,
                filename=req.filename,
                entity_type="warranty",
                entity_id=req.entityId,
                branch_code=effective_branch,
                tags=req.tags,
                caption=req.caption,
                expected_sha256=req.contentHash,
            )
            _invalidate_bridge_cache()
            return res
        res = upload_media_object(
            data_url=req.dataUrl,
            filename=req.filename,
            entity_type=req.entityType,
            entity_id=req.entityId,
            branch_code=effective_branch,
            tags=req.tags,
            caption=req.caption,
        )
        _invalidate_bridge_cache()
        return res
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
    contentHash: Optional[str] = Form(None),
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    effective_branch = _authorize_staff_entity_write(session, entityType, entityId, branch)
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp tải lên vượt quá dung lượng cho phép.")
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    try:
        if str(entityType or "").strip().lower() == "warranty":
            res = upload_media_with_branch_fallback(
                raw_bytes=raw,
                filename=file.filename or "anh-bao-hanh.jpg",
                entity_type="warranty",
                entity_id=entityId,
                branch_code=effective_branch,
                tags=tag_list,
                caption=caption or (file.filename or ""),
                expected_sha256=contentHash,
            )
            _invalidate_bridge_cache()
            return res
        res = upload_media_object(
            raw_bytes=raw,
            filename=file.filename or "upload.bin",
            entity_type=entityType,
            entity_id=entityId,
            branch_code=effective_branch,
            tags=tag_list,
            caption=caption or (file.filename or ""),
        )
        _invalidate_bridge_cache()
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/warranties")
def api_create_warranty(
    req: WarrantyCreateReq,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _enforce_staff_perm(session, "warranty", "Bạn không có quyền tạo phiếu bảo hành.")
    effective_branch = _enforce_staff_branch(session["staff"], req.branch)
    try:
        res = create_warranty_ticket(
            branch=effective_branch,
            serial=req.serial,
            issue=req.issue,
            customer_id=req.customerId,
            warranty_id=req.id,
            received_date=req.receivedDate,
            status=req.status,
            actor=session["staff"]["id"],
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.delete("/api/warranties/{warranty_id}")
def api_delete_warranty(
    warranty_id: str,
    branch: Optional[str] = None,
    session: Dict[str, Any] = Depends(_require_admin_role),
):
    _ensure_ready()
    staff = session["staff"]
    is_all = str(staff.get("branch") or "").upper() == "ALL"
    try:
        res = delete_warranty_ticket(warranty_id, branch=branch if is_all else staff["branch"])
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/api/warranties/{warranty_id}/photos")
def api_admin_warranty_photos(
    warranty_id: str,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _enforce_staff_perm(session, "warranty", "Bạn không có quyền xem ảnh phiếu bảo hành.")
    staff = session["staff"]
    staff_branch = str(staff.get("branch") or "ALL").strip().upper()
    meta = get_entity_branch_and_owner("warranty", warranty_id)
    if not meta:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu bảo hành này.")
    if staff_branch != "ALL" and meta["branch"] != staff_branch:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem phiếu bảo hành của chi nhánh khác.")
    photos = get_warranty_photos(warranty_id, branch_code=meta["branch"])
    return {"ok": True, "warrantyId": warranty_id, "branch": meta["branch"], "photos": photos}


@app.get("/api/warranties/{warranty_id}/history")
def api_admin_warranty_history_get(
    warranty_id: str,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _enforce_staff_perm(session, "warranty", "Bạn không có quyền xem lịch sử bảo hành.")
    staff = session["staff"]
    staff_branch = str(staff.get("branch") or "ALL").strip().upper()
    meta = get_entity_branch_and_owner("warranty", warranty_id)
    if not meta:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu bảo hành này.")
    if staff_branch != "ALL" and meta["branch"] != staff_branch:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem lịch sử phiếu bảo hành của chi nhánh khác.")
    history = get_warranty_history(warranty_id, branch=meta["branch"])
    return {"ok": True, "warrantyId": warranty_id, "branch": meta["branch"], "history": history}


@app.post("/api/warranties/{warranty_id}/history")
def api_admin_warranty_history_add(
    warranty_id: str,
    req: WarrantyHistoryCreateReq,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _enforce_staff_perm(session, "warranty", "Bạn không có quyền ghi nhật ký bảo hành.")
    staff = session["staff"]
    staff_branch = str(staff.get("branch") or "ALL").strip().upper()
    if staff_branch == "ALL" and not req.branch:
        meta = get_entity_branch_and_owner("warranty", warranty_id)
        if not meta:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiếu bảo hành này.")
        effective_branch = meta["branch"]
    else:
        effective_branch = _enforce_staff_branch(staff, req.branch)
    try:
        res = add_warranty_history_entry(
            branch=effective_branch,
            warranty_id=warranty_id,
            status=req.status,
            action=req.action,
            actor=staff["id"],
            note=req.note,
            diagnosis=req.diagnosis,
            cost_charged=req.costCharged,
            logged_at=req.loggedAt,
            service_id=req.serviceId,
            return_date=req.returnDate,
            update_ticket_status=req.updateTicketStatus,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/api/branch-sync/status")
def api_branch_sync_status(
    limit: int = 30,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff_branch = str(session["staff"].get("branch") or "ALL").strip().upper()
    return get_branch_hq_outbox_status(branch_code=None if staff_branch == "ALL" else staff_branch, limit=limit)


@app.post("/api/branch-sync/flush")
def api_branch_sync_flush(
    limit: int = 50,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff_branch = str(session["staff"].get("branch") or "ALL").strip().upper()
    bid = None if staff_branch == "ALL" else CODE_TO_BRANCH_ID.get(staff_branch)
    res = flush_branch_hq_outbox(branch_id=bid, limit=limit)
    _invalidate_bridge_cache()
    return res


def _collect_caller_sessions(
    request: Request,
    x_admin_token: Optional[str],
    x_pos_token: Optional[str],
    x_customer_token: Optional[str],
    authorization: Optional[str],
) -> List[Dict[str, Any]]:
    raw_tokens: List[str] = []
    for hdr in (x_admin_token, x_pos_token, x_customer_token, _bearer_from_header(authorization)):
        if hdr and hdr.strip():
            raw_tokens.append(hdr.strip())
    if not raw_tokens:
        for cname in (ADMIN_COOKIE, POS_COOKIE, CUSTOMER_COOKIE):
            cv = str(request.cookies.get(cname) or "").strip()
            if cv:
                raw_tokens.append(cv)
    sessions: List[Dict[str, Any]] = []
    seen = set()
    for tok in raw_tokens:
        if tok in seen:
            continue
        seen.add(tok)
        s = peek_session(tok)
        if s:
            sessions.append(s)
    return sessions


@app.get("/api/media/hash/{sha256}")
def api_media_get_by_hash(
    sha256: str,
    request: Request,
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    clean = (sha256 or "").strip().lower()
    if len(clean) != 64:
        raise HTTPException(status_code=404, detail="Media object not found")

    is_public = is_static_asset_hash(clean) or is_replicated_product_media_hash(clean)
    links: List[Dict[str, Any]] = []
    if not is_public:
        links = get_media_links_for_hash(clean)
        if any(lk.get("entity_type") == "product" for lk in links):
            is_public = True

    if not is_public:
        sessions = _collect_caller_sessions(request, x_admin_token, x_pos_token, x_customer_token, authorization)
        if not sessions:
            raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để xem hình ảnh này.")
        authorized = False
        for sess in sessions:
            kind = sess.get("kind")
            if kind == "admin" and is_system_admin(sess.get("staff") or {}):
                authorized = True
                break
            if kind in ("admin", "pos"):
                s_branch = str((sess.get("staff") or {}).get("branch") or "").strip().upper()
                if s_branch and any(lk.get("branch_code") == s_branch for lk in links):
                    authorized = True
                    break
                # Read-only cross-branch access to warranty photos (matches GET /api/warranty-lookup)
                if kind == "admin" and staff_has_perm(sess.get("staff") or {}, "warranty"):
                    if any(lk.get("entity_type") == "warranty" for lk in links):
                        authorized = True
                        break
            if kind == "customer":
                cid = str((sess.get("customer") or {}).get("id") or "").strip()
                if cid:
                    for lk in links:
                        if lk.get("entity_type") in ("order", "warranty"):
                            meta = get_entity_branch_and_owner(lk["entity_type"], lk["entity_id"])
                            if meta and meta.get("customerId") == cid:
                                authorized = True
                                break
                if authorized:
                    break
        if not authorized:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem hình ảnh này.")

    res = get_media_stream(clean)
    if not res:
        raise HTTPException(status_code=404, detail="Media object not found")
    data, mime = res
    cache_hdr = "public, max-age=86400" if is_public else "private, no-store"
    return Response(
        content=data,
        media_type=mime,
        headers={
            "ETag": f'"{clean}"',
            "Cache-Control": cache_hdr,
        },
    )


@app.delete("/api/media/entity/{entity_type}/{entity_id}")
def api_media_release_entity(
    entity_type: str,
    entity_id: str,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    effective_branch = _authorize_staff_entity_write(session, entity_type, entity_id, None)
    staff = session["staff"]
    if str(staff.get("branch") or "").strip().upper() != "ALL":
        existing_links = get_media_links_for_entity(entity_type, entity_id)
        if any(lk.get("branch_code") and lk["branch_code"] != effective_branch for lk in existing_links):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xóa hình ảnh của chi nhánh khác.")
    try:
        return release_media_refs_for_entity(entity_type, entity_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/media/outbox")
def api_media_outbox_status(limit: int = 20, session: Dict[str, Any] = Depends(_require_system_admin)):
    _ensure_ready()
    return get_media_outbox_status(limit=limit)


@app.post("/api/media/outbox/flush")
def api_media_outbox_flush(limit: int = 50, session: Dict[str, Any] = Depends(_require_system_admin)):
    _ensure_ready()
    return process_media_outbox(limit=limit)


@app.post("/api/media/reconcile")
def api_media_reconcile(prune_orphans: bool = False, session: Dict[str, Any] = Depends(_require_system_admin)):
    _ensure_ready()
    try:
        return reconcile_media_refs(prune_orphan_minio=prune_orphans)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/unstructured/record")
def api_unstructured_upsert(req: UnstructuredRecordReq, session: Dict[str, Any] = Depends(_require_admin_session)):
    _ensure_ready()
    effective_branch = _authorize_staff_entity_write(session, req.entityType, req.entityId, req.branch)
    payload = req.model_dump()
    payload["branch"] = effective_branch
    payload["author"] = session["staff"]["id"]
    return upsert_unstructured_record(payload)


@app.get("/api/unstructured/record/{entity_type}/{entity_id}")
def api_unstructured_get(
    entity_type: str,
    entity_id: str,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    role = str(staff.get("rbacRole") or "").lower()
    et = str(entity_type or "").strip().lower()
    if role != "admin":
        if et == "order" and not session["permissions"].get("orders") and role != "tech":
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem nhật ký đơn hàng.")
        if et == "warranty" and not session["permissions"].get("warranty"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem hồ sơ bảo hành.")
    doc = get_unstructured_record(entity_type, entity_id)
    if doc and str(staff.get("branch") or "").upper() != "ALL" and et in ("order", "warranty"):
        doc_branch = str(doc.get("branch_code") or "").strip().upper()
        if doc_branch and doc_branch != str(staff.get("branch") or "").upper():
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem hồ sơ của chi nhánh khác.")
    return {"found": doc is not None, "record": doc}


@app.get("/api/warranty-lookup")
def api_warranty_lookup(
    q: str = "",
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    """Indexed read-only lookup across every branch: exact ticket code, serial, or full phone number.
    Queries PostgreSQL indexes directly on branch shards plus HQ warranty replicas without loading full bridge state."""
    _ensure_ready()
    _enforce_staff_perm(session, "warranty", "Bạn không có quyền tra cứu bảo hành.")
    return lookup_warranty_indexed(q=q, photos_map_fn=get_warranty_photos_map)


@app.get("/api/unified/search")
def api_unified_search(
    q: str = "",
    branch: str = "ALL",
    entity_type: str = "ALL",
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    staff = session["staff"]
    perms = session["permissions"]
    role = str(staff.get("rbacRole") or "").lower()
    staff_branch = str(staff.get("branch") or "").strip().upper()

    if role == "admin":
        allowed_types = {"order", "warranty", "product"}
    else:
        allowed_types = set()
        if perms.get("orders"):
            allowed_types.add("order")
        if perms.get("warranty"):
            allowed_types.add("warranty")
        if perms.get("inventory") or perms.get("pc-templates"):
            allowed_types.add("product")

    req_et = (entity_type or "ALL").strip()
    if req_et.upper() != "ALL" and req_et.lower() not in allowed_types:
        raise HTTPException(status_code=403, detail="Bạn không có quyền tra cứu loại hồ sơ này.")

    req_branch = (branch or "ALL").strip().upper()
    # Số điện thoại hoặc mã đầy đủ: tra thẳng bằng chỉ mục. Không thấy thì tìm theo nhiều từ khóa.
    exact = lookup_state(q) if req_et.lower() != "product" else None
    if exact is not None and not (exact["orders"] or exact["warranties"]):
        exact = None

    if staff_branch != "ALL":
        if req_branch != "ALL" and req_branch != staff_branch:
            raise HTTPException(status_code=403, detail="Bạn không có quyền tra cứu dữ liệu của chi nhánh khác.")
        effective_branch = staff_branch
        bridge = get_scoped_bridge_state(staff, perms, state=exact)
    else:
        effective_branch = req_branch
        bridge = exact if exact is not None else _get_cached_bridge_state()

    return unified_search(
        q=q,
        branch_code=effective_branch,
        entity_type=req_et,
        bridge_state=bridge,
        allowed_entity_types=allowed_types,
        exact_only=exact is not None,
    )


# =============================================================================
# Customer Authentication & Scoped Customer Endpoints
# =============================================================================


@app.get("/api/customer/search")
def api_customer_safe_search(
    q: str = "",
    scope: str = "public",
    customer_id: str = "",
    request: Request = None,
    x_customer_token: Optional[str] = Header(default=None, alias="X-Customer-Token"),
    x_pos_token: Optional[str] = Header(default=None, alias="X-POS-Token"),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    _ensure_ready()
    clean_scope = (scope or "public").strip().lower()
    if clean_scope == "personal":
        tok = _extract_customer_token(request, x_customer_token, x_pos_token, x_admin_token, authorization)
        try:
            sess = validate_customer_session(tok)
        except ServiceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
        auth_cid = sess["customer"]["id"]
        if customer_id and customer_id.strip() != auth_cid:
            raise HTTPException(status_code=403, detail="Bạn chỉ có thể tra cứu hồ sơ thuộc tài khoản của mình.")
        bridge = _get_cached_bridge_state()
        return customer_safe_search(q=q, scope="personal", customer_id=auth_cid, bridge_state=bridge)

    bridge = _get_cached_bridge_state()
    return customer_safe_search(q=q, scope="public", customer_id="", bridge_state=bridge)


@app.post("/api/customer/register")
def api_customer_register(req: CustomerRegisterRequest, response: Response):
    _ensure_ready()
    try:
        res = customer_session_register(
            name=req.name,
            phone=req.phone,
            password=req.password,
            email=req.email,
            province=req.province,
            address=req.address,
        )
        _set_session_cookie(response, CUSTOMER_COOKIE, res["token"], CUSTOMER_SESSION_TTL_SECONDS)
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/customer/login")
def api_customer_login(req: CustomerLoginRequest, response: Response):
    _ensure_ready()
    try:
        res = customer_session_login(identifier=req.identifier, password=req.password)
        _set_session_cookie(response, CUSTOMER_COOKIE, res["token"], CUSTOMER_SESSION_TTL_SECONDS)
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/customer/logout")
def api_customer_logout(response: Response, token: str = Depends(_extract_customer_token)):
    revoke_session(token)
    _clear_session_cookie(response, CUSTOMER_COOKIE)
    return {"ok": True}


@app.get("/api/customer/me")
def api_customer_me(session: Dict[str, Any] = Depends(_require_customer_session)):
    return {
        "ok": True,
        "customer": session["customer"],
        "expiresAt": session["expiresAt"],
    }


@app.get("/api/customer/orders")
def api_customer_orders(session: Dict[str, Any] = Depends(_require_customer_session)):
    _ensure_ready()
    cid = session["customer"]["id"]
    return {"ok": True, "customerId": cid, "orders": get_customer_orders(cid)}


@app.get("/api/customer/{customer_id}/profile")
def api_customer_profile_get(
    customer_id: str,
    session: Dict[str, Any] = Depends(_require_customer_session),
):
    _ensure_ready()
    if customer_id.strip() != session["customer"]["id"]:
        raise HTTPException(status_code=403, detail="Bạn chỉ được phép xem hồ sơ tài khoản của chính mình.")
    prof = get_customer_profile(session["customer"]["id"])
    if not prof:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách hàng.")
    if prof.get("customer"):
        update_customer_session_profile(session["token"], prof["customer"])
    return prof


@app.put("/api/customer/{customer_id}/profile")
def api_customer_profile_put(
    customer_id: str,
    req: CustomerProfileUpdateRequest,
    session: Dict[str, Any] = Depends(_require_customer_session),
):
    _ensure_ready()
    if customer_id.strip() != session["customer"]["id"]:
        raise HTTPException(status_code=403, detail="Bạn chỉ được phép chỉnh sửa hồ sơ tài khoản của chính mình.")
    res = update_customer_profile(
        customer_id=session["customer"]["id"],
        name=req.name,
        phone=req.phone,
        email=req.email,
        province=req.province,
        address=req.address,
    )
    if res.get("ok") and res.get("customer"):
        update_customer_session_profile(session["token"], res["customer"])
        _invalidate_bridge_cache()
    return res


# =============================================================================
# Authenticated POS Endpoints (/api/pos/*)
# =============================================================================


@app.post("/api/pos/login")
def api_pos_login(req: PosLoginReq, response: Response):
    _ensure_ready()
    try:
        res = pos_login(req.identifier, req.password)
        _set_session_cookie(response, POS_COOKIE, res["token"], POS_SESSION_TTL_SECONDS)
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/pos/logout")
def api_pos_logout(response: Response, token: str = Depends(_extract_pos_token)):
    revoke_pos_session(token)
    _clear_session_cookie(response, POS_COOKIE)
    return {"ok": True}


def _enforce_pos_cap(session: Dict[str, Any], cap: str, detail: str) -> None:
    caps = session.get("posCapabilities")
    if not isinstance(caps, dict):
        from backend.pos_auth import get_pos_capabilities
        caps = get_pos_capabilities(session.get("staff") or {}, session.get("permissions"))
    if not caps.get(cap, False):
        raise HTTPException(status_code=403, detail=detail)


@app.get("/api/pos/me")
def api_pos_me(session: Dict[str, Any] = Depends(_require_pos_session)):
    return {
        "ok": True,
        "staff": session["staff"],
        "permissions": session.get("permissions") or {},
        "posCapabilities": session.get("posCapabilities") or {},
        "expiresAt": session["expiresAt"],
    }


@app.get("/api/pos/state")
def api_pos_state(session: Dict[str, Any] = Depends(_require_pos_session)):
    _ensure_ready()
    try:
        state = get_pos_state(session["staff"])
        state["permissions"] = session.get("permissions") or {}
        state["posCapabilities"] = session.get("posCapabilities") or {}
        return state
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/pos/orders")
def api_pos_create_order(req: PosSaleReq, session: Dict[str, Any] = Depends(_require_pos_session)):
    _ensure_ready()
    _enforce_pos_cap(
        session,
        "canSell",
        "Kỹ thuật viên không có quyền lập hóa đơn bán hàng tại quầy POS. Vui lòng dùng tài khoản nhân viên bán hàng hoặc quản lý chi nhánh.",
    )
    staff = session["staff"]
    try:
        res = create_pos_order(
            branch=staff["branch"],
            items=[it.model_dump() for it in req.items],
            customer_id=req.customerId,
            customer_name=req.customerName,
            customer_phone=req.customerPhone,
            customer_email=req.customerEmail,
            customer_tier="Thành viên",
            staff_id=staff["id"],
            order_type=req.orderType,
            payment_method=req.paymentMethod,
            status=req.status,
            client_request_id=req.clientRequestId,
            allow_tier_override=False,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/pos/orders/{order_id}/status")
def api_pos_update_order_status(
    order_id: str,
    req: PosOrderStatusReq,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(
        session,
        "canSell",
        "Kỹ thuật viên không có quyền cập nhật trạng thái đơn bán hàng tại quầy POS.",
    )
    staff = session["staff"]
    try:
        res = update_order_status(
            order_id=order_id,
            next_status=req.status,
            staff_id=staff["id"],
            branch=staff["branch"],
            restrict_to_branch=True,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/pos/orders/{order_id}/cancel")
def api_pos_cancel_order(
    order_id: str,
    req: Optional[OrderCancelReq] = None,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(
        session,
        "canSell",
        "Kỹ thuật viên không có quyền hủy đơn bán hàng tại quầy POS.",
    )
    staff = session["staff"]
    try:
        res = cancel_order(
            order_id=order_id,
            branch=staff["branch"],
            restrict_to_branch=True,
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.get("/api/pos/transfers/stuck")
def api_pos_get_stuck_transfers(session: Dict[str, Any] = Depends(_require_pos_session)):
    _ensure_ready()
    staff = session["staff"]
    items = get_stuck_transfers(branch_code=staff["branch"])
    return {"ok": True, "branch": staff["branch"], "count": len(items), "transfers": items}


@app.post("/api/pos/transfers")
def api_pos_create_transfer(
    req: PosTransferCreateReq,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canTransferStock", "Kỹ thuật viên không có quyền tạo phiếu điều chuyển kho tại quầy POS.")
    staff = session["staff"]
    try:
        return create_stock_transfer(
            from_branch=req.from_branch,
            to_branch=staff["branch"],
            sku=req.sku,
            qty=req.qty,
            init_status="Chờ duyệt",
            actor_branch=staff["branch"],
            note=req.note,
            client_request_id=req.clientRequestId,
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/pos/transfers/{transfer_id}/dispatch")
def api_pos_dispatch_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canTransferStock", "Kỹ thuật viên không có quyền xuất kho điều chuyển tại quầy POS.")
    staff = session["staff"]
    try:
        return dispatch_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/pos/transfers/{transfer_id}/receive")
def api_pos_receive_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canTransferStock", "Kỹ thuật viên không có quyền xác nhận nhập kho điều chuyển tại quầy POS.")
    staff = session["staff"]
    try:
        return receive_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/pos/transfers/{transfer_id}/cancel")
def api_pos_cancel_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canTransferStock", "Kỹ thuật viên không có quyền hủy phiếu điều chuyển tại quầy POS.")
    staff = session["staff"]
    try:
        return cancel_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/pos/transfers/{transfer_id}/retry")
def api_pos_retry_transfer(
    transfer_id: str,
    req: Optional[TransferActionReq] = None,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canTransferStock", "Kỹ thuật viên không có quyền thử lại phiếu điều chuyển tại quầy POS.")
    staff = session["staff"]
    try:
        return retry_stock_transfer(
            transfer_id=transfer_id,
            actor_branch=staff["branch"],
        )
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    finally:
        _invalidate_bridge_cache()


@app.post("/api/pos/customers")
def api_pos_create_customer(
    req: CustomerCreateReq,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    _enforce_pos_cap(session, "canManageCustomers", "Kỹ thuật viên không có quyền tạo hồ sơ khách hàng mới tại quầy POS.")
    try:
        res = create_customer(
            name=req.name,
            phone=req.phone,
            email=req.email,
            address=req.address,
            tier="Thành viên",
        )
        _invalidate_bridge_cache()
        return res
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.get("/api/cluster/restock-journal")
def api_cluster_restock_journal(
    limit: int = 20,
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _require_system_admin_session(session)
    return get_order_restock_journal_status(limit=max(1, min(100, int(limit or 20))))


@app.post("/api/cluster/restock-journal/reconcile")
def api_cluster_restock_journal_reconcile(
    session: Dict[str, Any] = Depends(_require_admin_session),
):
    _ensure_ready()
    _require_system_admin_session(session)
    return reconcile_order_restock_journal(limit=100)


@app.get("/api/pos/warranties")
def api_pos_warranties(session: Dict[str, Any] = Depends(_require_pos_session)):
    _ensure_ready()
    staff = session["staff"]
    try:
        items = get_branch_warranties(staff["branch"])
        return {"ok": True, "branch": staff["branch"], "warranties": items}
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.get("/api/pos/warranties/{warranty_id}/photos")
def api_pos_warranty_photos_get(
    warranty_id: str,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    try:
        w = ensure_warranty_in_branch(warranty_id, staff["branch"])
        photos = get_warranty_photos(w["id"], branch_code=staff["branch"])
        return {"ok": True, "warrantyId": w["id"], "branch": staff["branch"], "photos": photos}
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.get("/api/pos/warranties/{warranty_id}/history")
def api_pos_warranty_history_get(
    warranty_id: str,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    try:
        w = ensure_warranty_in_branch(warranty_id, staff["branch"])
        history = get_warranty_history(w["id"], branch=staff["branch"])
        return {"ok": True, "warrantyId": w["id"], "branch": staff["branch"], "history": history}
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc


@app.post("/api/pos/warranties/{warranty_id}/photos")
def api_pos_warranty_photo_upload(
    warranty_id: str,
    req: PosWarrantyPhotoReq,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    try:
        w = ensure_warranty_in_branch(warranty_id, staff["branch"])
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    if len(req.dataUrl or "") > int(MAX_UPLOAD_BYTES * 1.4):
        raise HTTPException(status_code=413, detail="Ảnh tải lên vượt quá dung lượng cho phép.")
    try:
        tags = list(req.tags or [])
        if "bao-hanh" not in [str(t).strip().lower() for t in tags]:
            tags.append("bao-hanh")
        res = upload_media_with_branch_fallback(
            data_url=req.dataUrl,
            filename=req.filename or "anh-bao-hanh.jpg",
            entity_type="warranty",
            entity_id=w["id"],
            branch_code=staff["branch"],
            tags=tags,
            caption=req.caption or f"Ảnh bảo hành phiếu {w['id']}",
            expected_sha256=req.contentHash,
        )
        _invalidate_bridge_cache()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Không thể lưu ảnh bảo hành lúc này. Vui lòng thử lại.") from exc


@app.post("/api/pos/warranties/{warranty_id}/photos-file")
async def api_pos_warranty_photo_upload_file(
    warranty_id: str,
    file: UploadFile = File(...),
    caption: str = Form(""),
    tags: str = Form(""),
    contentHash: Optional[str] = Form(None),
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    try:
        w = ensure_warranty_in_branch(warranty_id, staff["branch"])
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message, headers=exc.headers) from exc
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ảnh tải lên vượt quá dung lượng cho phép.")
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    if "bao-hanh" not in [t.lower() for t in tag_list]:
        tag_list.append("bao-hanh")
    try:
        res = upload_media_with_branch_fallback(
            raw_bytes=raw,
            filename=file.filename or "anh-bao-hanh.jpg",
            entity_type="warranty",
            entity_id=w["id"],
            branch_code=staff["branch"],
            tags=tag_list,
            caption=caption or f"Ảnh bảo hành phiếu {w['id']}",
            expected_sha256=contentHash,
        )
        _invalidate_bridge_cache()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Không thể lưu ảnh bảo hành lúc này. Vui lòng thử lại.") from exc


@app.get("/api/pos/branch-sync/status")
def api_pos_branch_sync_status(
    limit: int = 30,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    return get_branch_hq_outbox_status(branch_code=staff["branch"], limit=limit)


@app.post("/api/pos/branch-sync/flush")
def api_pos_branch_sync_flush(
    limit: int = 50,
    session: Dict[str, Any] = Depends(_require_pos_session),
):
    _ensure_ready()
    staff = session["staff"]
    bid = CODE_TO_BRANCH_ID.get(staff["branch"])
    res = flush_branch_hq_outbox(branch_id=bid, limit=limit)
    _invalidate_bridge_cache()
    return res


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
    "pos.html",
    "styles.css",
    "shop.css",
    "pos.css",
    "app.js",
    "shop.js",
    "pos.js",
    "store-data.js",
    "offline-queue.js",
    "sw.js",
}


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/shop.html")


@app.get("/{filename}")
def serve_root_file(filename: str):
    if filename in ALLOWED_STATIC:
        path = FRONTEND_DIR / filename
        if path.exists():
            headers = {"Cache-Control": "no-cache"}
            if filename == "sw.js":
                headers["Service-Worker-Allowed"] = "/"
            return FileResponse(str(path), headers=headers)
    raise HTTPException(status_code=404, detail="Not found")
