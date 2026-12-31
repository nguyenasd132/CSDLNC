import math
import re
import secrets
import threading
import time
from typing import Any, Dict, Optional

import psycopg2

from backend import seed_data
from backend.config import BRANCH_ID_TO_NODE, BRANCH_NODES, CODE_TO_BRANCH_ID, get_node_branch
from backend.db import connect_branch, connect_hq, fetch_all, fetch_one
from backend.service import ServiceError, customer_login, customer_register, staff_login

POS_SESSION_TTL_SECONDS = 12 * 3600  # 12 hours
ADMIN_SESSION_TTL_SECONDS = 12 * 3600  # 12 hours
CUSTOMER_SESSION_TTL_SECONDS = 12 * 3600  # 12 hours

POS_MAX_FAILED_ATTEMPTS = 5
POS_LOCKOUT_SECONDS = 60  # 1 minute
POS_ATTEMPT_WINDOW_SECONDS = 300  # 5 minutes

_auth_lock = threading.Lock()
# Maps token -> {"token": str, "kind": "pos"|"admin"|"customer", ...}
_sessions: Dict[str, Dict[str, Any]] = {}
_failed_attempts: Dict[str, Dict[str, Any]] = {}


def _prune_locked(now_mono: float) -> None:
    if len(_sessions) > 1024:
        expired = [tok for tok, s in _sessions.items() if now_mono >= s["expires_mono"]]
        for tok in expired:
            del _sessions[tok]
    if len(_failed_attempts) > 2048:
        stale = [
            k
            for k, rec in _failed_attempts.items()
            if now_mono >= rec.get("locked_until", 0.0)
            and (now_mono - rec.get("last_fail", 0.0)) > POS_ATTEMPT_WINDOW_SECONDS
        ]
        for k in stale:
            del _failed_attempts[k]


def _resolve_staff_lockout_key(raw_identifier: str, scope: str = "staff") -> str:
    low = str(raw_identifier or "").strip().lower()
    if not low:
        return ""
    try:
        with connect_hq() as hq:
            acc = fetch_one(
                hq,
                "SELECT staff_id FROM staff_accounts WHERE LOWER(email) = %s OR LOWER(staff_id) = %s",
                (low, low),
            )
            if acc and acc.get("staff_id"):
                return f"{scope}:{str(acc['staff_id']).strip().lower()}"
    except Exception:
        pass
    return f"{scope}_id:{low}"


def _resolve_customer_lockout_key(raw_identifier: str) -> str:
    raw = str(raw_identifier or "").strip()
    digits = re.sub(r"\D+", "", raw)
    if len(digits) >= 8:
        return f"cust_phone:{digits}"
    return f"cust_id:{raw.lower()}"


def _check_lockout(lock_key: str) -> None:
    now_mono = time.monotonic()
    with _auth_lock:
        _prune_locked(now_mono)
        rec = _failed_attempts.get(lock_key)
        if rec:
            locked_until = float(rec.get("locked_until", 0.0))
            if now_mono < locked_until:
                wait_sec = max(1, int(math.ceil(locked_until - now_mono)))
                raise ServiceError(
                    f"Tài khoản đang tạm khóa do nhập sai mật khẩu nhiều lần. Vui lòng thử lại sau {wait_sec} giây.",
                    429,
                    headers={"Retry-After": str(wait_sec)},
                )
            if locked_until > 0.0 and now_mono >= locked_until:
                del _failed_attempts[lock_key]


def _record_failed_attempt(lock_key: str, wrong_msg_prefix: str) -> None:
    now_fail = time.monotonic()
    with _auth_lock:
        rec = _failed_attempts.get(lock_key)
        if not rec or (now_fail - float(rec.get("last_fail", 0.0))) > POS_ATTEMPT_WINDOW_SECONDS:
            rec = {"count": 0, "last_fail": now_fail, "locked_until": 0.0}
        rec["count"] = int(rec.get("count", 0)) + 1
        rec["last_fail"] = now_fail
        if rec["count"] >= POS_MAX_FAILED_ATTEMPTS:
            rec["locked_until"] = now_fail + POS_LOCKOUT_SECONDS
            _failed_attempts[lock_key] = rec
            raise ServiceError(
                f"Bạn đã nhập sai mật khẩu {POS_MAX_FAILED_ATTEMPTS} lần liên tiếp. Tài khoản tạm khóa trong {POS_LOCKOUT_SECONDS} giây.",
                429,
                headers={"Retry-After": str(POS_LOCKOUT_SECONDS)},
            )
        _failed_attempts[lock_key] = rec
        remaining = POS_MAX_FAILED_ATTEMPTS - rec["count"]
    raise ServiceError(
        f"{wrong_msg_prefix} Còn {remaining} lần thử trước khi tạm khóa.",
        401,
    )


def get_role_permissions(rbac_role: str) -> Dict[str, bool]:
    """Load live permissions for an RBAC role from PostgreSQL rbac_perms table."""
    role = str(rbac_role or "").strip().lower()
    if role == "admin":
        base = {p["id"]: True for p in seed_data.RBAC_PERMS}
        base["cluster"] = True
        base["unified"] = True
        return base

    rows = []
    try:
        with connect_hq() as hq:
            rows = fetch_all(hq, "SELECT perm_id, admin_allowed, sales_allowed, tech_allowed FROM rbac_perms")
    except Exception:
        for bn in BRANCH_NODES:
            try:
                with connect_branch(bn.branch_id) as cn:
                    rows = fetch_all(cn, "SELECT perm_id, admin_allowed, sales_allowed, tech_allowed FROM rbac_perms")
                    if rows:
                        break
            except Exception:
                continue

    perms: Dict[str, bool] = {}
    if rows:
        col = "sales_allowed" if role == "sales" else ("tech_allowed" if role == "tech" else "")
        for r in rows:
            perms[r["perm_id"]] = bool(r.get(col)) if col else False
    else:
        for p in seed_data.RBAC_PERMS:
            perms[p["id"]] = bool(p.get(role, False))

    # Cluster & unified follow server rules: cluster is admin-only; unified requires orders or warranty
    perms["cluster"] = False
    perms["unified"] = bool(perms.get("orders") or perms.get("warranty"))
    return perms


def _refresh_staff_role(staff: Dict[str, Any]) -> Dict[str, Any]:
    """Refresh live rbacRole and branch from shard DB for non-ADMIN staff so role updates apply immediately."""
    out = dict(staff)
    sid = str(out.get("id") or "").strip()
    if sid.upper() == "ADMIN":
        out["rbacRole"] = "admin"
        out["branch"] = "ALL"
        return out
    branch_code = str(out.get("branch") or "").strip().upper()
    bid = CODE_TO_BRANCH_ID.get(branch_code)
    if bid:
        try:
            with connect_branch(bid) as cn:
                sr = fetch_one(cn, "SELECT name, email, role_title, rbac_role FROM staff WHERE staff_id = %s", (sid,))
                if sr:
                    out["name"] = sr.get("name") or out.get("name")
                    out["email"] = sr.get("email") or out.get("email")
                    out["role"] = sr.get("role_title") or out.get("role")
                    out["rbacRole"] = sr.get("rbac_role") or out.get("rbacRole") or "sales"
        except Exception:
            pass
    return out


def staff_has_perm(staff: Dict[str, Any], perm_id: str) -> bool:
    role = str((staff or {}).get("rbacRole") or "").strip().lower()
    if role == "admin":
        return True
    perms = get_role_permissions(role)
    return bool(perms.get(perm_id, False))


def is_system_admin(staff: Dict[str, Any]) -> bool:
    return (
        str((staff or {}).get("rbacRole") or "").strip().lower() == "admin"
        and str((staff or {}).get("branch") or "").strip().upper() == "ALL"
    )


def _format_branch_label(branch_code: str) -> str:
    code = str(branch_code or "").strip().upper()
    bid = CODE_TO_BRANCH_ID.get(code)
    node = BRANCH_ID_TO_NODE.get(bid) if bid is not None else None
    if node:
        return f"{node.branch_code} ({node.name})"
    return code


def _enforce_node_branch(staff: Dict[str, Any], allow_system_admin: bool = False) -> None:
    """When NODE_BRANCH is configured on a branch server, only allow staff of that branch (and optionally system ADMIN)."""
    node_branch = get_node_branch()
    if not node_branch:
        return
    if allow_system_admin and is_system_admin(staff):
        return
    staff_branch = str((staff or {}).get("branch") or "").strip().upper()
    if staff_branch != node_branch:
        node_label = _format_branch_label(node_branch)
        staff_label = _format_branch_label(staff_branch) if staff_branch else "chi nhánh khác"
        raise ServiceError(
            f"Chỉ nhân viên chi nhánh {node_label} mới được truy cập máy chủ này. "
            f"Tài khoản của bạn thuộc chi nhánh {staff_label}.",
            403,
        )


def _issue_session(kind: str, ttl_seconds: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    token = secrets.token_urlsafe(32)
    now_ok = time.monotonic()
    expires_at_epoch = int(time.time() + ttl_seconds)
    record = {
        "token": token,
        "kind": kind,
        "created_mono": now_ok,
        "expires_mono": now_ok + ttl_seconds,
        "expires_at": expires_at_epoch,
        **payload,
    }
    with _auth_lock:
        _prune_locked(now_ok)
        _sessions[token] = record
    return record


# =============================================================================
# POS Staff Auth (kind="pos")
# =============================================================================


def get_pos_capabilities(staff: Dict[str, Any], perms: Optional[Dict[str, bool]] = None) -> Dict[str, bool]:
    """
    Distinguish POS capabilities between Sales/Admin vs Technician (`tech`):
    - Sales & Branch Admin: full retail POS checkout, customer registration, stock transfers, and warranty intake.
    - Technician (`tech`): warranty/RMA intake & service, serial/order lookup, and inventory view — NOT retail sales checkout or stock transfers.
    """
    role = str((staff or {}).get("rbacRole") or "sales").strip().lower()
    p = perms if isinstance(perms, dict) else get_role_permissions(role)
    is_admin = role == "admin"
    can_sell = is_admin or bool(p.get("orders"))
    can_customers = is_admin or bool(p.get("partners") or p.get("orders"))
    can_transfers = is_admin or bool(p.get("orders"))
    can_warranty = is_admin or bool(p.get("warranty")) or role == "tech"
    return {
        "canSell": can_sell,
        "canManageCustomers": can_customers,
        "canTransferStock": can_transfers,
        "canWarranty": can_warranty,
        "isTechnician": role == "tech",
    }


def pos_login(identifier: str, password: str) -> Dict[str, Any]:
    raw_id = str(identifier or "").strip()
    pw = str(password or "")
    if not raw_id or not pw:
        raise ServiceError("Vui lòng nhập đầy đủ mã nhân viên (hoặc email) và mật khẩu.", 400)

    lock_key = _resolve_staff_lockout_key(raw_id, scope="pos")
    _check_lockout(lock_key)

    try:
        result = staff_login(raw_id, pw)
    except psycopg2.OperationalError as exc:
        raise ServiceError("Mất kết nối máy chủ, chưa thể xác thực tài khoản lúc này.", 503) from exc
    except Exception as exc:
        raise ServiceError("Không thể kiểm tra tài khoản lúc này. Vui lòng thử lại.", 503) from exc

    if not result or not result.get("ok"):
        _record_failed_attempt(lock_key, "Sai mã nhân viên/email hoặc mật khẩu.")

    staff = _refresh_staff_role(dict(result.get("staff") or {}))
    staff_id = str(staff.get("id") or "").strip()
    branch_code = str(staff.get("branch") or "").strip().upper()
    if staff_id.upper() == "ADMIN" or branch_code == "ALL" or branch_code not in CODE_TO_BRANCH_ID:
        raise ServiceError(
            "Tài khoản quản trị toàn hệ thống không được phép đăng nhập quầy POS. Vui lòng sử dụng tài khoản nhân viên chi nhánh.",
            403,
        )

    staff["branch"] = branch_code
    _enforce_node_branch(staff, allow_system_admin=False)
    perms = get_role_permissions(staff.get("rbacRole") or "sales")
    caps = get_pos_capabilities(staff, perms)
    with _auth_lock:
        _failed_attempts.pop(lock_key, None)
        _failed_attempts.pop(f"pos_id:{raw_id.lower()}", None)
    rec = _issue_session("pos", POS_SESSION_TTL_SECONDS, {"staff": staff})

    return {
        "ok": True,
        "token": rec["token"],
        "expiresAt": rec["expires_at"],
        "expiresInSeconds": POS_SESSION_TTL_SECONDS,
        "staff": dict(staff),
        "permissions": perms,
        "posCapabilities": caps,
    }


def validate_pos_session(token: Optional[str]) -> Dict[str, Any]:
    tok = str(token or "").strip()
    if not tok:
        raise ServiceError("Vui lòng đăng nhập để sử dụng quầy thu ngân.", 401)
    now_mono = time.monotonic()
    with _auth_lock:
        sess = _sessions.get(tok)
        if not sess:
            raise ServiceError(
                "Phiên đăng nhập đã hết hạn hoặc máy chủ vừa khởi động lại. Vui lòng đăng nhập lại.",
                401,
            )
        if now_mono >= float(sess["expires_mono"]):
            _sessions.pop(tok, None)
            raise ServiceError("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", 401)
        if sess.get("kind") != "pos":
            raise ServiceError("Tài khoản này không có quyền truy cập quầy thu ngân.", 403)
        staff_snapshot = dict(sess["staff"])
        expires_at = sess["expires_at"]

    live_staff = _refresh_staff_role(staff_snapshot)
    _enforce_node_branch(live_staff, allow_system_admin=False)
    perms = get_role_permissions(live_staff.get("rbacRole") or "sales")
    caps = get_pos_capabilities(live_staff, perms)
    return {
        "token": tok,
        "kind": "pos",
        "staff": live_staff,
        "permissions": perms,
        "posCapabilities": caps,
        "expiresAt": expires_at,
    }


def revoke_pos_session(token: Optional[str]) -> bool:
    return revoke_session(token)


# =============================================================================
# Admin ERP Staff Auth (kind="admin")
# =============================================================================


def admin_login(identifier: str, password: str) -> Dict[str, Any]:
    raw_id = str(identifier or "").strip()
    pw = str(password or "")
    if not raw_id or not pw:
        raise ServiceError("Vui lòng nhập đầy đủ mã nhân viên (hoặc email) và mật khẩu.", 400)

    lock_key = _resolve_staff_lockout_key(raw_id, scope="admin")
    _check_lockout(lock_key)

    try:
        result = staff_login(raw_id, pw)
    except psycopg2.OperationalError as exc:
        raise ServiceError("Mất kết nối máy chủ, chưa thể xác thực tài khoản lúc này.", 503) from exc
    except Exception as exc:
        raise ServiceError("Không thể kiểm tra tài khoản lúc này. Vui lòng thử lại.", 503) from exc

    if not result or not result.get("ok"):
        _record_failed_attempt(lock_key, "Sai mã nhân viên/email hoặc mật khẩu.")

    staff = _refresh_staff_role(dict(result.get("staff") or {}))
    branch_code = str(staff.get("branch") or "").strip().upper()
    if branch_code != "ALL" and branch_code not in CODE_TO_BRANCH_ID:
        raise ServiceError("Tài khoản không thuộc chi nhánh hợp lệ.", 403)
    staff["branch"] = branch_code
    _enforce_node_branch(staff, allow_system_admin=True)
    perms = get_role_permissions(staff.get("rbacRole") or "sales")

    with _auth_lock:
        _failed_attempts.pop(lock_key, None)
        _failed_attempts.pop(f"admin_id:{raw_id.lower()}", None)
    rec = _issue_session("admin", ADMIN_SESSION_TTL_SECONDS, {"staff": staff})

    return {
        "ok": True,
        "token": rec["token"],
        "expiresAt": rec["expires_at"],
        "expiresInSeconds": ADMIN_SESSION_TTL_SECONDS,
        "staff": dict(staff),
        "permissions": perms,
    }


def validate_admin_session(token: Optional[str]) -> Dict[str, Any]:
    tok = str(token or "").strip()
    if not tok:
        raise ServiceError("Vui lòng đăng nhập để sử dụng hệ thống quản trị.", 401)
    now_mono = time.monotonic()
    with _auth_lock:
        sess = _sessions.get(tok)
        if not sess:
            raise ServiceError(
                "Phiên đăng nhập đã hết hạn hoặc máy chủ vừa khởi động lại. Vui lòng đăng nhập lại.",
                401,
            )
        if now_mono >= float(sess["expires_mono"]):
            _sessions.pop(tok, None)
            raise ServiceError("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", 401)
        kind = sess.get("kind")
        if kind != "admin":
            raise ServiceError("Bạn không có quyền truy cập chức năng quản trị này.", 403)
        staff_snapshot = dict(sess["staff"])
        expires_at = sess["expires_at"]

    live_staff = _refresh_staff_role(staff_snapshot)
    _enforce_node_branch(live_staff, allow_system_admin=True)
    perms = get_role_permissions(live_staff.get("rbacRole") or "sales")
    return {
        "token": tok,
        "kind": "admin",
        "staff": live_staff,
        "permissions": perms,
        "expiresAt": expires_at,
    }


# =============================================================================
# Customer Auth (kind="customer")
# =============================================================================


def customer_session_login(identifier: str, password: str) -> Dict[str, Any]:
    raw_id = str(identifier or "").strip()
    pw = str(password or "")
    if not raw_id or not pw:
        raise ServiceError("Vui lòng nhập đầy đủ số điện thoại/email và mật khẩu.", 400)

    lock_key = _resolve_customer_lockout_key(raw_id)
    _check_lockout(lock_key)

    try:
        result = customer_login(raw_id, pw)
    except psycopg2.OperationalError as exc:
        raise ServiceError("Mất kết nối máy chủ, chưa thể đăng nhập lúc này.", 503) from exc
    except ServiceError:
        raise
    except Exception as exc:
        raise ServiceError("Không thể kiểm tra tài khoản lúc này. Vui lòng thử lại.", 503) from exc

    if not result or not result.get("ok"):
        _record_failed_attempt(lock_key, result.get("message") or "Sai thông tin đăng nhập hoặc mật khẩu.")

    cust = dict(result.get("customer") or {})
    with _auth_lock:
        _failed_attempts.pop(lock_key, None)
    rec = _issue_session("customer", CUSTOMER_SESSION_TTL_SECONDS, {"customer": cust})
    return {
        "ok": True,
        "token": rec["token"],
        "expiresAt": rec["expires_at"],
        "expiresInSeconds": CUSTOMER_SESSION_TTL_SECONDS,
        "customer": dict(cust),
    }


def customer_session_register(
    name: str,
    phone: str,
    password: str,
    email: str = "",
    province: str = "",
    address: str = "",
) -> Dict[str, Any]:
    try:
        result = customer_register(
            name=name,
            phone=phone,
            password=password,
            email=email,
            province=province,
            address=address,
        )
    except psycopg2.OperationalError as exc:
        raise ServiceError("Mất kết nối máy chủ, chưa thể đăng ký tài khoản lúc này.", 503) from exc

    if not result or not result.get("ok"):
        msg = (result or {}).get("message") or "Không thể tạo tài khoản."
        code = 409 if "đã có tài khoản" in msg.lower() else 400
        raise ServiceError(msg, code)

    cust = dict(result.get("customer") or {})
    rec = _issue_session("customer", CUSTOMER_SESSION_TTL_SECONDS, {"customer": cust})
    return {
        "ok": True,
        "token": rec["token"],
        "expiresAt": rec["expires_at"],
        "expiresInSeconds": CUSTOMER_SESSION_TTL_SECONDS,
        "customer": dict(cust),
    }


def validate_customer_session(token: Optional[str]) -> Dict[str, Any]:
    tok = str(token or "").strip()
    if not tok:
        raise ServiceError("Vui lòng đăng nhập tài khoản khách hàng.", 401)
    now_mono = time.monotonic()
    with _auth_lock:
        sess = _sessions.get(tok)
        if not sess:
            raise ServiceError("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", 401)
        if now_mono >= float(sess["expires_mono"]):
            _sessions.pop(tok, None)
            raise ServiceError("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", 401)
        if sess.get("kind") != "customer":
            raise ServiceError("Tài khoản này không phải tài khoản khách hàng.", 403)
        return {
            "token": sess["token"],
            "kind": "customer",
            "customer": dict(sess["customer"]),
            "expiresAt": sess["expires_at"],
        }


def update_customer_session_profile(token: Optional[str], customer_dict: Dict[str, Any]) -> None:
    tok = str(token or "").strip()
    if not tok or not customer_dict:
        return
    with _auth_lock:
        sess = _sessions.get(tok)
        if sess and sess.get("kind") == "customer":
            sess["customer"] = dict(customer_dict)


# =============================================================================
# Shared Session Helpers
# =============================================================================


def peek_session(token: Optional[str]) -> Optional[Dict[str, Any]]:
    """Inspect a token without raising; returns None if missing, unknown, or expired."""
    tok = str(token or "").strip()
    if not tok:
        return None
    now_mono = time.monotonic()
    with _auth_lock:
        sess = _sessions.get(tok)
        if not sess:
            return None
        if now_mono >= float(sess["expires_mono"]):
            _sessions.pop(tok, None)
            return None
        out = {
            "token": sess["token"],
            "kind": sess["kind"],
            "expiresAt": sess["expires_at"],
        }
        if "staff" in sess:
            out["staff"] = dict(sess["staff"])
        if "customer" in sess:
            out["customer"] = dict(sess["customer"])
        return out


def revoke_session(token: Optional[str]) -> bool:
    tok = str(token or "").strip()
    if not tok:
        return False
    with _auth_lock:
        return _sessions.pop(tok, None) is not None


def clear_pos_auth_state() -> None:
    with _auth_lock:
        _sessions.clear()
        _failed_attempts.clear()
