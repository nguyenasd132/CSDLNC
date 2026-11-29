import os
from dataclasses import dataclass

IN_DOCKER = os.environ.get("TECHCORE_IN_DOCKER", "0") == "1"
PG_USER = os.environ.get("PG_USER", "postgres")
PG_PASS = os.environ.get("PG_PASS", "techcore_pass")
PG_DB = os.environ.get("PG_DB", "techcore")

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongodb:27017" if IN_DOCKER else "mongodb://127.0.0.1:27017")
MONGO_DB = os.environ.get("MONGO_DB", "techcore_docs")

MINIO_ENDPOINT = os.environ.get("MINIO_ENDPOINT", "minio:9000" if IN_DOCKER else "127.0.0.1:9000")
MINIO_ACCESS_KEY = os.environ.get("MINIO_ACCESS_KEY", "techcore_minio")
MINIO_SECRET_KEY = os.environ.get("MINIO_SECRET_KEY", "techcore_minio_pass")
MINIO_BUCKET = os.environ.get("MINIO_BUCKET", "techcore-media")


@dataclass(frozen=True)
class BranchNode:
    branch_id: int
    code_id: str      # HCM01, HCM02, ...
    branch_code: str  # CN-HCM01, ...
    service: str      # pg-cn1 .. pg-cn5
    host_port: int    # 55401 .. 55405
    name: str


BRANCH_NODES = [
    BranchNode(1, "HCM01", "CN-HCM01", "pg-cn1", 55401, "Quận 1, TP.HCM"),
    BranchNode(2, "HCM02", "CN-HCM02", "pg-cn2", 55402, "Thủ Đức, TP.HCM"),
    BranchNode(3, "HN01",  "CN-HN01",  "pg-cn3", 55403, "Cầu Giấy, Hà Nội"),
    BranchNode(4, "HN02",  "CN-HN02",  "pg-cn4", 55404, "Hai Bà Trưng, HN"),
    BranchNode(5, "DN01",  "CN-DN01",  "pg-cn5", 55405, "Hải Châu, Đà Nẵng"),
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
