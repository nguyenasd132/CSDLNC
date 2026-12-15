import os
from dataclasses import dataclass

IN_DOCKER = os.environ.get("TECHCORE_IN_DOCKER", "0") == "1"
PG_USER = os.environ.get("PG_USER", "postgres")
PG_PASS = os.environ.get("PG_PASS", "techcore_pass")
PG_DB = os.environ.get("PG_DB", "techcore")

MONGO_REPLICA_SET = os.environ.get("MONGO_REPLICA_SET", "rs0")
_DEFAULT_MONGO_MEMBERS = (
    "mongo-hq:27017,mongo-cn1:27017,mongo-cn2:27017"
    if IN_DOCKER
    else "127.0.0.1:27017,127.0.0.1:27018,127.0.0.1:27019"
)
MONGO_RS_MEMBERS = [
    m.strip()
    for m in os.environ.get("MONGO_RS_MEMBERS", _DEFAULT_MONGO_MEMBERS).split(",")
    if m.strip()
]
_DEFAULT_MONGO_URI = (
    f"mongodb://{','.join(MONGO_RS_MEMBERS)}/?replicaSet={MONGO_REPLICA_SET}&readPreference=secondaryPreferred"
)
MONGO_URI = os.environ.get("MONGO_URI", _DEFAULT_MONGO_URI)
MONGO_DB = os.environ.get("MONGO_DB", "techcore_docs")

MINIO_ENDPOINT = os.environ.get("MINIO_ENDPOINT", "minio:9000" if IN_DOCKER else "127.0.0.1:9000")
MINIO_ACCESS_KEY = os.environ.get("MINIO_ACCESS_KEY", "techcore_minio")
MINIO_SECRET_KEY = os.environ.get("MINIO_SECRET_KEY", "techcore_minio_pass")
MINIO_BUCKET = os.environ.get("MINIO_BUCKET", "techcore-media")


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


def get_hq_dsn() -> dict:
    return {
        "host": os.environ.get("PG_HOST_HQ", "pg-hq" if IN_DOCKER else "127.0.0.1"),
        "port": int(os.environ.get("PG_PORT_HQ", "5432" if IN_DOCKER else "55400")),
        "dbname": PG_DB,
        "user": PG_USER,
        "password": PG_PASS,
        "connect_timeout": 3,
    }


def get_branch_dsn(branch_id: int) -> dict:
    node = BRANCH_ID_TO_NODE[branch_id]
    env_host = os.environ.get(f"PG_HOST_CN{branch_id}")
    env_port = os.environ.get(f"PG_PORT_CN{branch_id}")
    return {
        "host": env_host or (node.service if IN_DOCKER else "127.0.0.1"),
        "port": int(env_port or (5432 if IN_DOCKER else node.host_port)),
        "dbname": PG_DB,
        "user": PG_USER,
        "password": PG_PASS,
        "connect_timeout": 3,
    }


def get_hq_replication_target() -> tuple[str, int]:
    """Host & port that remote branch shards use to subscribe to pg-hq (e.g. Tailscale IP:55400)."""
    repl_host = os.environ.get("PG_REPL_HOST_HQ") or os.environ.get("TS_IP_HQ")
    repl_port = os.environ.get("PG_REPL_PORT_HQ")
    if repl_host:
        return repl_host.strip(), int(repl_port or 55400)
    return "pg-hq", 5432


def get_branch_fdw_target(branch_id: int) -> tuple[str, int]:
    """Host & port that pg-hq uses via postgres_fdw to reach branch shard (e.g. Tailscale IP:55401/55402)."""
    node = BRANCH_ID_TO_NODE[branch_id]
    fdw_host = (
        os.environ.get(f"PG_FDW_HOST_CN{branch_id}")
        or os.environ.get(f"PG_HOST_CN{branch_id}")
        or os.environ.get(f"TS_IP_CN{branch_id}")
    )
    fdw_port = os.environ.get(f"PG_FDW_PORT_CN{branch_id}") or os.environ.get(f"PG_PORT_CN{branch_id}")
    if fdw_host and fdw_host.strip() not in ("127.0.0.1", "localhost", node.service):
        return fdw_host.strip(), int(fdw_port or node.host_port)
    return node.service, 5432
