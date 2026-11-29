import os
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.bootstrap import bootstrap_cluster
from backend.service import get_cluster_status, get_bridge_state, reset_cluster_data, run_query_demo, sync_bridge_state

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="TechToYou Distributed PostgreSQL & Web API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_cluster_ready = threading.Event()
_sync_lock = threading.Lock()


@app.on_event("startup")
def on_startup():
    try:
        bootstrap_cluster(force_reseed=False)
        _cluster_ready.set()
    except Exception as exc:
        print(f"[TechCore Startup Warning] Cluster bootstrap deferred: {exc}")


class QueryDemoReq(BaseModel):
    mode: str = "partition_pruning"
    branch_id: int = 3


@app.get("/api/health")
def api_health():
    return {"ok": True, "clusterBootstrapped": _cluster_ready.is_set()}


@app.get("/api/cluster/status")
def api_cluster_status():
    return get_cluster_status()


@app.post("/api/cluster/query-demo")
def api_cluster_query_demo(req: QueryDemoReq):
    try:
        return run_query_demo(req.mode, req.branch_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/cluster/reset")
def api_cluster_reset():
    with _sync_lock:
        res = reset_cluster_data()
        _cluster_ready.set()
        return res


@app.get("/api/bridge/state")
def api_bridge_state():
    if not _cluster_ready.is_set():
        with _sync_lock:
            if not _cluster_ready.is_set():
                bootstrap_cluster(force_reseed=False)
                _cluster_ready.set()
    return get_bridge_state()


@app.post("/api/bridge/sync")
def api_bridge_sync(payload: Dict[str, Any]):
    with _sync_lock:
        if not _cluster_ready.is_set():
            bootstrap_cluster(force_reseed=False)
            _cluster_ready.set()
        return sync_bridge_state(payload)


# Serve static files cleanly (assets + HTML/CSS/JS)
if (BASE_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(BASE_DIR / "assets")), name="assets")

ALLOWED_STATIC = {
    "shop.html",
    "product.html",
    "build-pc.html",
    "cart.html",
    "index.html",
    "styles.css",
    "shop.css",
    "app.js",
    "shop.js",
    "store-data.js",
}


@app.get("/")
def root_redirect():
    return RedirectResponse(url="/shop.html")


@app.get("/{filename}")
def serve_root_file(filename: str):
    if filename in ALLOWED_STATIC:
        path = BASE_DIR / filename
        if path.exists():
            return FileResponse(str(path))
    raise HTTPException(status_code=404, detail="Not found")
