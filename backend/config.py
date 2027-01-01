import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus


def _load_dotenv_file() -> None:
    """Load key=value pairs from workspace `.env` using stdlib only (does not override existing env vars)."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if not key:
                continue
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            os.environ.setdefault(key, val)
    except Exception:
        pass


_load_dotenv_file()

IN_DOCKER = os.environ.get("TECHCORE_IN_DOCKER", "0") == "1"

PG_DB = os.environ.get("PG_DB") or os.environ.get("POSTGRES_DB") or "techcore"

# Separate superuser/admin credential ONLY for bootstrap, schema DDL, FDW setup, and logical replication.
PG_ADMIN_USER = (
    os.environ.get("PG_ADMIN_USER")
    or os.environ.get("POSTGRES_USER")
    or "postgres"
)
PG_ADMIN_PASS = (
    os.environ.get("PG_ADMIN_PASS")
    or os.environ.get("POSTGRES_PASSWORD")
    or "techcore_pass"
)

# Least-privilege application role used by runtime API connections.
PG_APP_USER = os.environ.get("PG_APP_USER") or "techcore_app"
PG_APP_PASS = os.environ.get("PG_APP_PASS") or "techcore_app_pass"

# Backwards-compatible aliases pointing to the least-privilege application role.
PG_USER = PG_APP_USER
PG_PASS = PG_APP_PASS

_raw_mongo_user = os.environ.get("MONGO_USER")
MONGO_USER = (
    ""
    if (_raw_mongo_user is not None and _raw_mongo_user.strip().lower() in ("none", "off", "disabled"))
    else ((_raw_mongo_user or "").strip() or "techcore_mongo")
)
MONGO_PASS = os.environ.get("MONGO_PASS") if os.environ.get("MONGO_PASS") is not None else "techcore_mongo_pass"
MONGO_AUTH_SOURCE = (os.environ.get("MONGO_AUTH_SOURCE") or "").strip() or "admin"
MONGO_REPLICA_SET = os.environ.get("MONGO_REPLICA_SET", "rs0")
_DEFAULT_MONGO_MEMBERS = (
    "mongo-hq:27017,mongo-cn1:27017,mongo-cn2:27017"
    if IN_DOCKER
    else "127.0.0.1:27017,127.0.0.1:27018,127.0.0.1:27019"
)


def _clean_mongo_members(raw: str) -> list[str]:
    members = []
    for item in (raw or "").split(","):
        m = item.strip()
        if not m or m.startswith(":"):
            continue
        members.append(m)
    return members


MONGO_RS_MEMBERS = _clean_mongo_members(os.environ.get("MONGO_RS_MEMBERS", "")) or _clean_mongo_members(
    _DEFAULT_MONGO_MEMBERS
)


def build_mongo_uri(hosts: str, replica_set: str = "", direct: bool = False) -> str:
    auth_prefix = ""
    if MONGO_USER:
        auth_prefix = f"{quote_plus(MONGO_USER)}:{quote_plus(MONGO_PASS)}@"
    params = []
    if replica_set and not direct:
        params.append(f"replicaSet={replica_set}")
        params.append("readPreference=secondaryPreferred")
    if MONGO_USER:
        params.append(f"authSource={quote_plus(MONGO_AUTH_SOURCE)}")
    qs = f"?{'&'.join(params)}" if params else ""
    return f"mongodb://{auth_prefix}{hosts}/{qs}"


_DEFAULT_MONGO_URI = build_mongo_uri(",".join(MONGO_RS_MEMBERS), replica_set=MONGO_REPLICA_SET)
MONGO_URI = (os.environ.get("MONGO_URI") or "").strip() or _DEFAULT_MONGO_URI
MONGO_DB = (os.environ.get("MONGO_DB") or "").strip() or "techcore_docs"

_raw_minio_ep = (os.environ.get("MINIO_ENDPOINT") or "").strip()
MINIO_ENDPOINT = (
    _raw_minio_ep
    if (_raw_minio_ep and not _raw_minio_ep.startswith(":"))
    else ("minio:9000" if IN_DOCKER else "127.0.0.1:9000")
)
_raw_minio_standby = (os.environ.get("MINIO_STANDBY_ENDPOINT") or "").strip()
MINIO_STANDBY_ENDPOINT = _raw_minio_standby if (_raw_minio_standby and not _raw_minio_standby.startswith(":")) else ""
MINIO_ACCESS_KEY = (
    os.environ.get("MINIO_ACCESS_KEY")
    or os.environ.get("MINIO_ROOT_USER")
    or "techcore_minio"
)
MINIO_SECRET_KEY = (
    os.environ.get("MINIO_SECRET_KEY")
    or os.environ.get("MINIO_ROOT_PASSWORD")
    or "techcore_minio_pass"
)
MINIO_BUCKET = (os.environ.get("MINIO_BUCKET") or "").strip() or "techcore-media"


@dataclass(frozen=True)
class BranchNode:
    branch_id: int
    code_id: str      # HCM01, HN01
    branch_code: str  # CN-HCM01, CN-HN01
    service: str      # pg-cn1, pg-cn2
    host_port: int    # 55401, 55402
    name: str


BRANCH_NODES = [
    BranchNode(1, "HCM01", "CN-HCM01", "pg-cn1", 55401, "Quận 1, TP.HCM"),
    BranchNode(2, "HN01",  "CN-HN01",  "pg-cn2", 55402, "Cầu Giấy, Hà Nội"),
]

CODE_TO_BRANCH_ID = {n.code_id: n.branch_id for n in BRANCH_NODES}
BRANCH_ID_TO_CODE = {n.branch_id: n.code_id for n in BRANCH_NODES}
BRANCH_ID_TO_NODE = {n.branch_id: n for n in BRANCH_NODES}
BRANCH_CODE_TO_CODE_ID = {n.branch_code.upper(): n.code_id for n in BRANCH_NODES}


def get_node_branch() -> str | None:
    """Return the branch code_id (e.g. 'HCM01', 'HN01') this backend node is locked to, or None if unrestricted (HQ/ALL)."""
    raw = (os.environ.get("NODE_BRANCH") or os.environ.get("TECHCORE_NODE_BRANCH") or "").strip().upper()
    if not raw or raw in ("ALL", "HQ", "NONE", "*"):
        return None
    if raw in CODE_TO_BRANCH_ID:
        return raw
    if raw in BRANCH_CODE_TO_CODE_ID:
        return BRANCH_CODE_TO_CODE_ID[raw]
    if raw.isdigit() and int(raw) in BRANCH_ID_TO_CODE:
        return BRANCH_ID_TO_CODE[int(raw)]
    return raw


def get_node_branch_info() -> dict | None:
    """Return metadata for the locked branch node, or None when running unrestricted (HQ/ALL)."""
    code_id = get_node_branch()
    if not code_id:
        return None
    bid = CODE_TO_BRANCH_ID.get(code_id)
    node = BRANCH_ID_TO_NODE.get(bid) if bid is not None else None
    if node:
        return {
            "id": node.code_id,
            "code": node.branch_code,
            "name": node.name,
            "branchId": node.branch_id,
        }
    return {
        "id": code_id,
        "code": code_id,
        "name": code_id,
        "branchId": None,
    }


def _pg_connect_timeout() -> int:
    try:
        return max(1, int(os.environ.get("PG_CONNECT_TIMEOUT", "2")))
    except (TypeError, ValueError):
        return 2
# Phát hiện kết nối đã đứt giữa chừng thay vì chờ mặc định của hệ điều hành (nhiều phút).
_TCP_OPTIONS = {
    "keepalives": 1,
    "keepalives_idle": 5,
    "keepalives_interval": 2,
    "keepalives_count": 3,
    "tcp_user_timeout": 8000,
}


def get_hq_dsn(admin: bool = False) -> dict:
    env_host = (os.environ.get("PG_HOST_HQ") or "").strip()
    env_port = (os.environ.get("PG_PORT_HQ") or "").strip()
    return {
        "host": env_host or ("pg-hq" if IN_DOCKER else "127.0.0.1"),
        "port": int(env_port or ("5432" if IN_DOCKER else "55400")),
        "dbname": PG_DB,
        "user": PG_ADMIN_USER if admin else PG_APP_USER,
        "password": PG_ADMIN_PASS if admin else PG_APP_PASS,
        "connect_timeout": _pg_connect_timeout(),
        **_TCP_OPTIONS,
    }


def get_hq_standby_dsn(admin: bool = False) -> dict | None:
    env_host = (os.environ.get("PG_HOST_HQ_STANDBY") or "").strip()
    if not env_host:
        return None
    env_port = (os.environ.get("PG_PORT_HQ_STANDBY") or "").strip()
    return {
        "host": env_host,
        "port": int(env_port or ("5432" if IN_DOCKER else "55403")),
        "dbname": PG_DB,
        "user": PG_ADMIN_USER if admin else PG_APP_USER,
        "password": PG_ADMIN_PASS if admin else PG_APP_PASS,
        "connect_timeout": _pg_connect_timeout(),
        **_TCP_OPTIONS,
    }


def get_hq_admin_dsn() -> dict:
    return get_hq_dsn(admin=True)


def get_branch_dsn(branch_id: int, admin: bool = False) -> dict:
    node = BRANCH_ID_TO_NODE[branch_id]
    env_host = (os.environ.get(f"PG_HOST_CN{branch_id}") or "").strip()
    env_port = (os.environ.get(f"PG_PORT_CN{branch_id}") or "").strip()
    return {
        "host": env_host or (node.service if IN_DOCKER else "127.0.0.1"),
        "port": int(env_port or (5432 if IN_DOCKER else node.host_port)),
        "dbname": PG_DB,
        "user": PG_ADMIN_USER if admin else PG_APP_USER,
        "password": PG_ADMIN_PASS if admin else PG_APP_PASS,
        "connect_timeout": _pg_connect_timeout(),
        **_TCP_OPTIONS,
    }


def get_branch_admin_dsn(branch_id: int) -> dict:
    return get_branch_dsn(branch_id, admin=True)


def get_hq_replication_target() -> tuple[str, int]:
    """Host & port that remote branch shards use to subscribe to pg-hq (e.g. Tailscale IP:55400)."""
    repl_host = (os.environ.get("PG_REPL_HOST_HQ") or os.environ.get("TS_IP_HQ") or "").strip()
    repl_port = (os.environ.get("PG_REPL_PORT_HQ") or "").strip()
    if repl_host:
        return repl_host, int(repl_port or 55400)
    return "pg-hq", 5432


def get_branch_fdw_target(branch_id: int) -> tuple[str, int]:
    """Host & port that pg-hq uses via postgres_fdw to reach branch shard (e.g. Tailscale IP:55401/55402)."""
    node = BRANCH_ID_TO_NODE[branch_id]
    fdw_host = (
        (os.environ.get(f"PG_FDW_HOST_CN{branch_id}") or "").strip()
        or (os.environ.get(f"PG_HOST_CN{branch_id}") or "").strip()
        or (os.environ.get(f"TS_IP_CN{branch_id}") or "").strip()
    )
    fdw_port = (
        (os.environ.get(f"PG_FDW_PORT_CN{branch_id}") or "").strip()
        or (os.environ.get(f"PG_PORT_CN{branch_id}") or "").strip()
    )
    if fdw_host and fdw_host not in ("127.0.0.1", "localhost", node.service):
        return fdw_host, int(fdw_port or node.host_port)
    return node.service, 5432
