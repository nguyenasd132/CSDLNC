from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from backend.config import get_hq_dsn, get_branch_dsn, BRANCH_NODES


@contextmanager
def connect_hq(autocommit: bool = False):
    conn = psycopg2.connect(**get_hq_dsn())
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
def connect_branch(branch_id: int, autocommit: bool = False):
    conn = psycopg2.connect(**get_branch_dsn(branch_id))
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


def fetch_all(conn, sql: str, params=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params or ())
        return [dict(r) for r in cur.fetchall()]


def fetch_one(conn, sql: str, params=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, params or ())
        row = cur.fetchone()
        return dict(row) if row else None


def execute(conn, sql: str, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params or ())


def all_branch_ids():
    return [n.branch_id for n in BRANCH_NODES]
