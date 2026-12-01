import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from typing import Any, Dict, Optional

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import (
    REGION_LABELS,
    REGION_TO_BRANCHES,
    ROLE_DEFAULT_TAB,
    normalize_region,
    normalize_role,
)

AUTH_SECRET = os.environ.get("TECHCORE_AUTH_SECRET", "techcore-csdlnc-rbac-secret-2026")
TOKEN_TTL_SECONDS = int(os.environ.get("TECHCORE_TOKEN_TTL", "86400"))
STAFF_COOKIE_NAME = "techcore_staff_token"
APP_MODE = os.environ.get("TECHCORE_APP_MODE", "all").strip().lower()

_revoked_jtis: Dict[str, int] = {}
_revoke_lock = threading.Lock()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _sign(payload_b64: str) -> str:
    sig = hmac.new(AUTH_SECRET.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(sig)


def _prune_revoked(now: int) -> None:
    expired = [jti for jti, exp in _revoked_jtis.items() if exp < now]
    for jti in expired:
        _revoked_jtis.pop(jti, None)


def create_staff_token(staff: Dict[str, Any]) -> str:
    """Ký token phiên làm việc HMAC-SHA256 chứa thông tin vai trò và khu vực."""
    now = int(time.time())
    role = normalize_role(staff.get("rbacRole") or staff.get("role") or "nhan_vien")
    branch = str(staff.get("branch") or "HCM01").upper()
    region = "ALL" if role == "admin" else normalize_region(staff.get("region") or "", branch)
    allowed_branches = (
        list(REGION_TO_BRANCHES["ALL"])
        if role in ("admin", "ky_thuat_vien")
        else list(REGION_TO_BRANCHES.get(region, [branch]))
    )
    payload = {
        "sub": str(staff.get("id") or ""),
        "email": str(staff.get("email") or "").lower(),
        "name": str(staff.get("name") or ""),
        "role": role,
        "region": region,
        "branch": branch,
        "allowedBranches": staff.get("allowedBranches") or allowed_branches,
        "defaultTab": ROLE_DEFAULT_TAB.get(role, "orders"),
        "jti": secrets.token_hex(12),
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload_b64 = _b64url_encode(raw)
    sig_b64 = _sign(payload_b64)
    return f"{payload_b64}.{sig_b64}"


def verify_staff_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.strip().split(".", 1)
        expected_sig = _sign(payload_b64)
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        now = int(time.time())
        if int(payload.get("exp", 0)) < now:
            return None
        jti = str(payload.get("jti") or "")
        with _revoke_lock:
            _prune_revoked(now)
            if jti and jti in _revoked_jtis:
                return None
        role = normalize_role(payload.get("role") or "nhan_vien")
        branch = str(payload.get("branch") or "HCM01").upper()
        region = "ALL" if role == "admin" else normalize_region(payload.get("region") or "", branch)
        allowed = (
            list(REGION_TO_BRANCHES["ALL"])
            if role in ("admin", "ky_thuat_vien")
            else list(REGION_TO_BRANCHES.get(region, [branch]))
        )
        payload["role"] = role
        payload["rbacRole"] = role
        payload["region"] = region
        payload["branch"] = branch
        payload["allowedBranches"] = allowed
        payload["defaultTab"] = ROLE_DEFAULT_TAB.get(role, "orders")
        payload["id"] = payload.get("sub")
        return payload
    except Exception:
        return None


def revoke_token(token: Optional[str]) -> None:
    claims = verify_staff_token(token)
    if not claims:
        return
    jti = str(claims.get("jti") or "")
    exp = int(claims.get("exp") or (int(time.time()) + TOKEN_TTL_SECONDS))
    if jti:
        with _revoke_lock:
            _revoked_jtis[jti] = exp


def extract_token_from_request(request: Request) -> Optional[str]:
    auth_hdr = request.headers.get("authorization") or ""
    if auth_hdr.lower().startswith("bearer "):
        tok = auth_hdr[7:].strip()
        if tok:
            return tok
    cookie_tok = request.cookies.get(STAFF_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok.strip()
    return None


def _is_public_api(path: str, method: str) -> bool:
    if not path.startswith("/api/"):
        return True
    if method == "OPTIONS":
        return True
    if path == "/api/health":
        return True
    if path in ("/api/staff/login", "/api/staff/logout"):
        return True
    if path.startswith("/api/media/hash/") and method == "GET":
        return True
    if path.startswith("/api/storefront/"):
        return True
    if path.startswith("/api/customer/"):
        return True
    return False


def _middleware_role_check(path: str, method: str, role: str) -> Optional[str]:
    """Kiểm tra phân quyền cấp Route tại Middleware; trả về thông báo lỗi nếu bị từ chối."""
    if path.startswith("/api/cluster/"):
        if role != "admin":
            return "Chỉ Quản trị viên (admin) mới có quyền truy cập Giám sát Hệ thống & Demo CSDL."
    if path.startswith("/api/reports/"):
        if role != "admin":
            return "Bạn không có quyền xem báo cáo doanh thu toàn hệ thống."
    if path.startswith("/api/staff/accounts") or path == "/api/staff/account":
        if role != "admin":
            return "Chỉ Quản trị viên được phép quản lý tài khoản và phân quyền nhân sự."
    if path.startswith("/api/staff/") and path not in ("/api/staff/me", "/api/staff/login", "/api/staff/logout"):
        if role != "admin":
            return "Chỉ Quản trị viên được phép thay đổi hồ sơ hoặc vai trò nhân sự."
    if path.startswith("/api/media/upload"):
        if role not in ("admin", "ky_thuat_vien"):
            return "Chỉ Quản trị viên hoặc Kỹ thuật viên mới được tải lên hình ảnh/tài liệu MinIO."
    if path == "/api/unstructured/record" and method in ("POST", "PUT", "DELETE"):
        if role not in ("admin", "ky_thuat_vien"):
            return "Chỉ Quản trị viên hoặc Kỹ thuật viên mới được cập nhật dữ liệu kỹ thuật MongoDB."
    if path.startswith("/api/orders"):
        if role not in ("admin", "nhan_vien"):
            return "Kỹ thuật viên không có quyền thao tác đơn hàng."
    if path.startswith("/api/customers"):
        if role not in ("admin", "nhan_vien"):
            return "Kỹ thuật viên không có quyền quản lý thông tin khách hàng."
    if path.startswith("/api/warranties") or path.startswith("/api/serials"):
        if role not in ("admin", "ky_thuat_vien"):
            return "Chỉ Quản trị viên hoặc Kỹ thuật viên được phép thao tác bảo hành & serial."
    if path == "/api/products" and method == "POST":
        if role != "admin":
            return "Chỉ Quản trị viên được phép tạo mới sản phẩm."
    if path.startswith("/api/products/") and method == "DELETE":
        if role != "admin":
            return "Chỉ Quản trị viên được phép xóa sản phẩm."
    return None


_STOREFRONT_EXACT_PATHS = {
    "/",
    "/shop.html",
    "/product.html",
    "/build-pc.html",
    "/cart.html",
    "/account.html",
    "/styles.css",
    "/shop.css",
    "/shop.js",
    "/store-data.js",
    "/api/health",
}


def _is_storefront_allowed_path(path: str, method: str) -> bool:
    if method == "OPTIONS":
        return True
    if path in _STOREFRONT_EXACT_PATHS:
        return True
    if path.startswith("/assets/"):
        return True
    if path.startswith("/api/storefront/") or path.startswith("/api/customer/"):
        return True
    if path.startswith("/api/media/hash/") and method == "GET":
        return True
    return False


class RBACMiddleware(BaseHTTPMiddleware):
    """Middleware bảo vệ lớp 1: xác thực phiên đăng nhập (401) và kiểm tra vai trò (403)."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method.upper()
        if APP_MODE == "storefront" and not _is_storefront_allowed_path(path, method):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if _is_public_api(path, method):
            return await call_next(request)

        token = extract_token_from_request(request)
        claims = verify_staff_token(token)
        if not claims:
            return JSONResponse(
                status_code=401,
                content={"detail": "Chưa đăng nhập hoặc phiên làm việc đã hết hạn. Vui lòng đăng nhập lại."},
            )

        request.state.staff = claims
        deny_reason = _middleware_role_check(path, method, claims["role"])
        if deny_reason:
            return JSONResponse(status_code=403, content={"detail": deny_reason})

        return await call_next(request)


def require_staff(request: Request) -> Dict[str, Any]:
    staff = getattr(request.state, "staff", None)
    if not staff:
        claims = verify_staff_token(extract_token_from_request(request))
        if not claims:
            raise HTTPException(status_code=401, detail="Chưa đăng nhập hoặc phiên làm việc đã hết hạn.")
        staff = claims
        request.state.staff = staff
    return staff


def require_roles(*allowed_roles: str):
    allowed = {normalize_role(r) for r in allowed_roles}

    def _dep(request: Request) -> Dict[str, Any]:
        staff = require_staff(request)
        if staff["role"] not in allowed:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản của bạn không có quyền thực hiện thao tác này.",
            )
        return staff

    return _dep


def assert_branch_in_scope(staff: Dict[str, Any], branch_code: Optional[str]) -> None:
    if not staff or staff.get("role") != "nhan_vien":
        return
    code = str(branch_code or "").strip().upper()
    if not code or code == "ALL":
        raise HTTPException(
            status_code=403,
            detail=f"Nhân viên khu vực {REGION_LABELS.get(staff.get('region', ''), staff.get('region', ''))} chỉ được thao tác dữ liệu trong chi nhánh thuộc khu vực của mình.",
        )
    if code not in (staff.get("allowedBranches") or []):
        raise HTTPException(
            status_code=403,
            detail=f"Nhân viên khu vực {REGION_LABELS.get(staff.get('region', ''), staff.get('region', ''))} không có quyền truy cập dữ liệu chi nhánh {code}.",
        )
