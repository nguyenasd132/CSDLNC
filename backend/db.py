from contextlib import contextmanager
import os
import threading
import time
from typing import Dict, Optional

import psycopg2
from psycopg2.extras import RealDictCursor
from backend.config import (
    BRANCH_NODES,
    get_branch_admin_dsn,
    get_branch_dsn,
    get_hq_admin_dsn,
    get_hq_dsn,
    get_hq_standby_dsn,
)


class CircuitOpenError(psycopg2.OperationalError):
    """Raised immediately (fail-fast) when a target node's circuit breaker is OPEN."""


class NodeCircuitBreaker:
    """Thread-safe 3-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN) to prevent timeout cascades under packet loss."""

    def __init__(
        self,
        name: str,
        failure_threshold: Optional[int] = None,
        recovery_timeout: Optional[float] = None,
    ):
        self.name = name
        self._lock = threading.Lock()
        self._default_threshold = failure_threshold
        self._default_recovery = recovery_timeout
        self._state = "CLOSED"
        self._failures = 0
        self._opened_at = 0.0
        self._last_error = ""
        self._half_open_probe_in_flight = False

    @property
    def failure_threshold(self) -> int:
        if self._default_threshold is not None:
            return max(1, int(self._default_threshold))
        try:
            return max(1, int(os.environ.get("CB_FAILURE_THRESHOLD", "1")))
        except (TypeError, ValueError):
            return 1

    @property
    def recovery_timeout(self) -> float:
        if self._default_recovery is not None:
            return max(0.1, float(self._default_recovery))
        try:
            return max(0.5, float(os.environ.get("CB_RECOVERY_SECONDS", "8.0")))
        except (TypeError, ValueError):
            return 8.0

    def allow_request(self, bypass: bool = False) -> bool:
        if bypass:
            return True
        now = time.monotonic()
        with self._lock:
            if self._state == "CLOSED":
                return True
            if self._state == "OPEN":
                elapsed = now - self._opened_at
                if elapsed >= self.recovery_timeout:
                    self._state = "HALF_OPEN"
                    self._half_open_probe_in_flight = True
                    return True
                return False
            # HALF_OPEN: allow only one probe at a time; fail fast for concurrent callers
            if not self._half_open_probe_in_flight:
                self._half_open_probe_in_flight = True
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self._state = "CLOSED"
            self._failures = 0
            self._opened_at = 0.0
            self._last_error = ""
            self._half_open_probe_in_flight = False

    def record_failure(self, err: str = "") -> None:
        now = time.monotonic()
        with self._lock:
            self._failures += 1
            self._last_error = str(err or "")[:240]
            self._half_open_probe_in_flight = False
            if self._state == "HALF_OPEN" or self._failures >= self.failure_threshold:
                self._state = "OPEN"
                self._opened_at = now

    def reset(self) -> None:
        self.record_success()

    def status(self) -> Dict[str, object]:
        now = time.monotonic()
        with self._lock:
            retry_after = 0.0
            state = self._state
            if state == "OPEN":
                rem = self.recovery_timeout - (now - self._opened_at)
                if rem <= 0:
                    state = "HALF_OPEN"
                else:
                    retry_after = round(rem, 2)
            return {
                "node": self.name,
                "state": state,
                "failures": self._failures,
                "retryAfterSeconds": retry_after,
                "lastError": self._last_error,
            }


_breakers_lock = threading.Lock()
_breakers: Dict[str, NodeCircuitBreaker] = {}


def get_circuit_breaker(node_name: str) -> NodeCircuitBreaker:
    with _breakers_lock:
        cb = _breakers.get(node_name)
        if cb is None:
            cb = NodeCircuitBreaker(node_name)
            _breakers[node_name] = cb
        return cb


def get_circuit_breaker_status() -> Dict[str, Dict[str, object]]:
    with _breakers_lock:
        items = list(_breakers.items())
    return {name: cb.status() for name, cb in sorted(items)}


def reset_circuit_breakers(node_name: Optional[str] = None) -> None:
    with _breakers_lock:
        if node_name:
            cb = _breakers.get(node_name)
            if cb:
                cb.reset()
        else:
            for cb in _breakers.values():
                cb.reset()


@contextmanager
def _connect(dsn: dict, autocommit: bool = False, breaker_name: Optional[str] = None, bypass_breaker: bool = False):
    cb = get_circuit_breaker(breaker_name) if breaker_name else None
    if cb is not None and not cb.allow_request(bypass=bypass_breaker):
        st = cb.status()
        raise CircuitOpenError(
            f"Circuit breaker OPEN for {breaker_name} (retry in {st['retryAfterSeconds']}s): {st['lastError']}"
        )
    try:
        conn = psycopg2.connect(**dsn)
    except psycopg2.OperationalError as exc:
        if cb is not None:
            cb.record_failure(str(exc))
        raise
    if cb is not None:
        cb.record_success()
    conn.autocommit = autocommit
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except psycopg2.OperationalError as exc:
        # OperationalError gồm cả lỗi khóa chết, chờ khóa quá hạn và lỗi của một nút khác được gọi bên trong
        # khối with. Chỉ ngắt mạch khi chính kết nối này đã đứt.
        if cb is not None and conn.closed:
            cb.record_failure(str(exc))
        if not autocommit:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    except Exception:
        if not autocommit:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


@contextmanager
def connect_hq(autocommit: bool = False, bypass_breaker: bool = False, read_only: bool = False):
    """Connect to pg-hq using the least-privilege application role (with circuit breaker and optional standby read fallback)."""
    primary = _connect(get_hq_dsn(admin=False), autocommit=autocommit, breaker_name="pg-hq", bypass_breaker=bypass_breaker)
    standby_dsn = get_hq_standby_dsn(admin=False) if read_only else None
    if standby_dsn is None:
        with primary as conn:
            yield conn
        return
    # Chỉ chuyển sang nút dự phòng khi không mở được kết nối tới nút chính; lỗi phát sinh khi đang đọc thì báo như thường.
    active = primary
    try:
        conn = active.__enter__()
    except psycopg2.OperationalError:
        active = _connect(standby_dsn, autocommit=autocommit, breaker_name="pg-hq-standby", bypass_breaker=bypass_breaker)
        conn = active.__enter__()
    try:
        yield conn
    except BaseException as exc:
        if not active.__exit__(type(exc), exc, exc.__traceback__):
            raise
    else:
        active.__exit__(None, None, None)


@contextmanager
def connect_hq_admin(autocommit: bool = False, bypass_breaker: bool = True):
    """Connect to pg-hq using the superuser/admin role (bootstrap, replication, FDW DDL only)."""
    with _connect(get_hq_admin_dsn(), autocommit=autocommit, breaker_name="pg-hq", bypass_breaker=bypass_breaker) as conn:
        yield conn


@contextmanager
def connect_branch(branch_id: int, autocommit: bool = False, bypass_breaker: bool = False):
    """Connect to a branch shard using the least-privilege application role."""
    with _connect(
        get_branch_dsn(branch_id, admin=False),
        autocommit=autocommit,
        breaker_name=f"pg-cn{branch_id}",
        bypass_breaker=bypass_breaker,
    ) as conn:
        yield conn


@contextmanager
def connect_branch_admin(branch_id: int, autocommit: bool = False, bypass_breaker: bool = True):
    """Connect to a branch shard using the superuser/admin role (bootstrap & replication only)."""
    with _connect(
        get_branch_admin_dsn(branch_id),
        autocommit=autocommit,
        breaker_name=f"pg-cn{branch_id}",
        bypass_breaker=bypass_breaker,
    ) as conn:
        yield conn


def fetch_all(conn, sql: str, params=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def fetch_one(conn, sql: str, params=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


def execute(conn, sql: str, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)


def all_branch_ids():
    return [n.branch_id for n in BRANCH_NODES]
