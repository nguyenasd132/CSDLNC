from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from backend.config import (
    BRANCH_NODES,
    get_branch_admin_dsn,
    get_branch_dsn,
    get_hq_admin_dsn,
    get_hq_dsn,
)


@contextmanager
def _connect(dsn: dict, autocommit: bool = False):
    conn = psycopg2.connect(**dsn)
    conn.autocommit = autocommit
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def connect_hq(autocommit: bool = False):
    """Connect to pg-hq using the least-privilege application role."""
    with _connect(get_hq_dsn(admin=False), autocommit=autocommit) as conn:
        yield conn


@contextmanager
def connect_hq_admin(autocommit: bool = False):
    """Connect to pg-hq using the superuser/admin role (bootstrap, replication, FDW DDL only)."""
    with _connect(get_hq_admin_dsn(), autocommit=autocommit) as conn:
        yield conn


@contextmanager
def connect_branch(branch_id: int, autocommit: bool = False):
    """Connect to a branch shard using the least-privilege application role."""
    with _connect(get_branch_dsn(branch_id, admin=False), autocommit=autocommit) as conn:
        yield conn


@contextmanager
def connect_branch_admin(branch_id: int, autocommit: bool = False):
    """Connect to a branch shard using the superuser/admin role (bootstrap & replication only)."""
    with _connect(get_branch_admin_dsn(branch_id), autocommit=autocommit) as conn:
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
