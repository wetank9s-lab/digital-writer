"""Local stdio MCP adapter (V0.3.1). Reuses providers in-process via dw_retrieval._CACHE."""
import os, time
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from dw_retrieval import Index, load_config, cache_info, VERSION

mcp = FastMCP("digital-writer-retrieval-v031")
root = Path(os.environ.get("DW_ROOT", str(Path(__file__).resolve().parent)))
db = Path(os.environ.get("DW_DB", str(root / ".dw-v03" / "index.sqlite")))
config_path = Path(os.environ.get("DW_CONFIG", str(root / "dw-config.json")))
_last = {"status": None}


def _cfg(mode=None, reranker=None):
    c = load_config(config_path if config_path.is_file() else None)
    if mode: c["mode"] = mode.upper()
    if reranker is not None: c["use_reranker"] = bool(reranker)
    return c


@mcp.tool()
def search_knowledge(query: str, k: int = 10, mode: str = "", reranker: bool | None = None) -> dict:
    """Search local unverified writing references. mode: FAST (FTS5) | BALANCED (FTS5+light embedding+RRF) | DEEP (hybrid + optional reranker). Empty mode uses dw-config.json."""
    if not db.is_file(): raise ValueError("Build the index first")
    idx = Index(db)
    try:
        t = time.perf_counter()
        cfg = _cfg(mode or None, reranker)
        out = idx.search(query, k, None, None, mode=cfg["mode"], cfg=cfg)
        out["elapsed_ms"] = round((time.perf_counter() - t) * 1000, 1)
        _last["status"] = {"version": VERSION, "mode": out["mode"], "degraded": out["degraded"], "reranked": out["reranked"], "providers": cache_info()}
        return out
    finally:
        idx.close()


@mcp.tool()
def knowledge_status() -> dict:
    """Return document, chunk, vector counts, per-pool vector coverage and loaded in-process providers."""
    if not db.is_file(): raise ValueError("Build the index first")
    idx = Index(db)
    try:
        cfg = _cfg()
        st = idx.status(cfg.get("embed_model"))
        st["config_mode"] = cfg["mode"]; st["providers_in_process"] = cache_info(); st["last_request"] = _last["status"]
        return st
    finally:
        idx.close()


if __name__ == "__main__":
    # On Windows, importing torch for the first time inside a FastMCP tool worker thread deadlocks
    # (the stdio request never gets a reply). Pre-import torch (and sentence_transformers) in the
    # main thread before starting the stdio event loop so the first BALANCED/DEEP call stays fast.
    try:
        import torch  # noqa: F401
        from sentence_transformers import SentenceTransformer, CrossEncoder  # noqa: F401
    except Exception:
        pass
    mcp.run(transport="stdio")
