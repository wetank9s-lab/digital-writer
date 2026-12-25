"""Digital Writer V0.3.1 lightweight retrieval sidecar.
Standalone from dw.py; never modifies dw.py or source files.
Modes: FAST (FTS5 only) / BALANCED (FTS5 + light Chinese embedding + RRF) / DEEP (hybrid + optional RRF + reranker).
"""
from __future__ import annotations
import argparse, collections, hashlib, json, math, os, re, sqlite3, sys, threading, time, unicodedata
from pathlib import Path

VERSION = "0.3.1"
SCHEMA_VERSION = "0.3.1"
EMBED = "BAAI/bge-small-zh-v1.5"
RERANK = "BAAI/bge-reranker-v2-m3"
POOLS = ("answer", "essay", "excerpt")
MODES = ("FAST", "BALANCED", "DEEP")
DEFAULT_CONFIG = {
    "mode": "BALANCED",
    "embed_model": EMBED,
    "rerank_model": RERANK,
    "use_reranker": False,
    "rerank_pool": 20,          # global candidate pool after RRF+dedup, clamped to 10..20
    "rerank_batch": 8,
    "encode_batch": 16,         # batch size for index embedding
    "cpu_threads": 0,           # 0 = torch default; else torch.set_num_threads(n)
    "rrf_k": 60,
    "rrf_lexical_weight": 1.0,
    "rrf_semantic_weight": 2.0,
    "per_pool_lexical": 50,
    "per_pool_semantic": 50,
    "pool_quota": {"answer": 0.6, "essay": 0.1, "excerpt": 0.3},  # max ~30% excerpts
    "server": {"host": "127.0.0.1", "port": 8765},
    "embed_provider": None,     # None => built-in local provider
    "rerank_provider": None,    # None => built-in local provider
    "embed_instruction": "",    # auto-filled for bge-*-zh-v1.5 when empty
    "fp16": False,
}
BGE_ZH_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


def rows(p):
    with Path(p).open(encoding="utf-8-sig") as f:
        for num, line in enumerate(f, 1):
            if not line.strip(): continue
            try:
                r = json.loads(line)
                if not isinstance(r, dict): raise ValueError("not an object")
                yield r
            except (ValueError, TypeError) as e: raise ValueError(f"{p}:{num}: {e}") from e


def digest(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()
def compact(s): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()
def no_space(s): return re.sub(r"\s+", "", s)
def jsonstr(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def tokens(s):
    out = []
    for w in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", unicodedata.normalize("NFKC", s).casefold()):
        if re.fullmatch(r"[\u3400-\u9fff]+", w):
            out.extend(w)
            out.extend(w[i:i + 2] for i in range(len(w) - 1))
        else: out.append(w)
    return out


def query_expr(s):
    t = list(dict.fromkeys(tokens(s)))
    big = [x for x in t if len(x) > 1]
    return " OR ".join('"' + x + '"' for x in (big or t)[:80])


def clean_md(s, number=""):
    s = re.sub(r"\A\ufeff?---[ \t]*\r?\n.*?\r?\n---[ \t]*\r?\n", "", s, count=1, flags=re.S)
    n = str(number or "").strip()
    if n:
        s = re.sub(r"\A\s*" + re.escape(n) + (r"(?=\s|[.、．)）]|$)" if n.isdigit() else ""), "", s, count=1)
    return s.strip()


def chunks(s, size=650, overlap=90):
    start = 0
    while start < len(s):
        e = min(start + size, len(s))
        if e < len(s):
            floor = start + size // 2
            stop = max(s.rfind(c, floor, e) for c in "\n。！？；")
            if stop >= floor: e = stop + 1
        text = s[start:e].strip()
        if text: yield start, e, text
        if e == len(s): break
        start = max(start + 1, e - overlap)


def optional_map(path, key):
    if not Path(path).exists(): return {}
    return {r[key]: r for r in rows(path) if r.get(key) is not None}


def source_docs(root):
    root = Path(root)
    meta = root / "metadata"; manifest = meta / "manifest.jsonl"
    overlay = optional_map(meta / "attribution-overlay.jsonl", "id")
    derived = optional_map(meta / "retrieval-text.jsonl", "id")
    linked = collections.defaultdict(set)
    rel = meta / "duplicate_relations.jsonl"
    if rel.exists():
        for edge in rows(rel):
            kind = edge.get("relation_type") or edge.get("relation") or edge.get("type")
            old = edge.get("old_id"); aid = edge.get("answer_id")
            if kind in {"exact_duplicate", "excerpt_of"} and isinstance(old, str) and isinstance(aid, str):
                new = aid if aid.startswith("ZHA-") else "ZHA-" + aid
                linked[old].add(new); linked[new].add(old)
    if manifest.exists():
        for r in rows(manifest):
            if not r.get("is_representative"): continue
            sid = r["id"]; path = root / r["output_file"]; o = overlay.get(sid, {})
            d = derived.get(sid, {})
            text = d.get("text") or d.get("retrieval_text")
            if not isinstance(text, str) or not text.strip():
                if not path.is_file(): raise FileNotFoundError(path)
                text = clean_md(path.read_text(encoding="utf-8-sig"), r.get("original_number"))
            if not text.strip(): continue
            kind = r.get("type", "unknown")
            yield dict(id=sid, source_id=sid, pool="excerpt" if kind in {"quote", "literary_excerpt", "poetry"} else "essay",
                kind=kind, text=text, author=o.get("author_normalized") or "", question="", topic="", url="",
                source_path=r["output_file"], verification="unverified", review_status="unverified",
                collection_score=None, scoring_method=None, duplicate_group=None, related_sources=sorted(linked[sid]),
                origin={k: r.get(k) for k in ("source_collection", "source_start_line", "source_end_line")})
    for folder in (("views", "counter", "style") if manifest.exists() else ("articles", "views", "counter", "style")):
        for path in sorted((root / "kb" / folder).rglob("*.md")):
            text = clean_md(path.read_text(encoding="utf-8-sig"))
            if not text: continue
            sid = path.relative_to(root).as_posix()
            yield dict(id=sid, source_id=sid, pool="excerpt" if folder == "articles" else "essay",
                kind=folder, text=text, author="", question="", topic="", url="", source_path=sid,
                verification="unverified", review_status="unverified", collection_score=None, scoring_method=None, duplicate_group=None, origin={})
    records = meta / "records.jsonl"
    if not records.is_file(): raise FileNotFoundError(f"Missing required V0.3 input {records}")
    review = optional_map(meta / "sample_quality_review.jsonl", "answer_id")
    for r in rows(records):
        if r.get("content_type") != "original_answer_body" or r.get("vector_primary") is not True: continue
        for key in ("record_id", "source_id", "text", "source_hash", "question_title", "source_url"):
            if not isinstance(r.get(key), str) or not r[key].strip(): raise ValueError(f"Invalid {key} in record {r.get('record_id')}")
        if digest(no_space(r["text"])) != r["source_hash"]: raise ValueError(f"Source hash mismatch: {r['record_id']}")
        yield dict(id=r["record_id"], source_id=r["source_id"], pool="answer", kind=r["content_type"],
            text=r["text"], author=r.get("author_normalized") or "", question=r["question_title"], topic=r.get("topic", ""),
            url=r["source_url"], source_path="metadata/records.jsonl", verification=r.get("verification_status", "unverified"),
            review_status=r.get("redistribution_status", "review_required"), collection_score=r.get("collection_score"),
            scoring_method=r.get("scoring_method"), duplicate_group=r.get("duplicate_group"),
            quality_review=review.get(r["source_id"].removeprefix("ZHA-")), related_sources=sorted(linked[r["source_id"]]), origin={})


# --------------------------------------------------------------------------- config

def load_config(path=None):
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if path and Path(path).is_file():
        user = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        for k, v in user.items():
            if k == "pool_quota" and isinstance(v, dict): cfg[k].update(v)
            elif k in DEFAULT_CONFIG: cfg[k] = v
    # environment overrides (useful for MCP / servers)
    env = os.environ.get
    if env("DW_MODE"): cfg["mode"] = env("DW_MODE").upper()
    if env("DW_EMBED_MODEL"): cfg["embed_model"] = env("DW_EMBED_MODEL")
    if env("DW_RERANK_MODEL"): cfg["rerank_model"] = env("DW_RERANK_MODEL")
    if env("DW_USE_RERANKER"): cfg["use_reranker"] = env("DW_USE_RERANKER").lower() in {"1", "true", "yes", "on"}
    if env("DW_RERANK_POOL"): cfg["rerank_pool"] = int(env("DW_RERANK_POOL"))
    if env("DW_ENCODE_BATCH"): cfg["encode_batch"] = int(env("DW_ENCODE_BATCH"))
    if env("DW_CPU_THREADS"): cfg["cpu_threads"] = int(env("DW_CPU_THREADS"))
    return validate_config(cfg)


def validate_config(cfg):
    cfg["mode"] = str(cfg.get("mode", "BALANCED")).upper()
    if cfg["mode"] not in MODES: raise ValueError(f"mode must be one of {MODES}")
    cfg["rerank_pool"] = int(min(20, max(10, int(cfg.get("rerank_pool", 20)))))
    cfg["encode_batch"] = int(max(1, int(cfg.get("encode_batch", 16))))
    cfg["rerank_batch"] = int(max(1, int(cfg.get("rerank_batch", 8))))
    cfg["cpu_threads"] = int(max(0, int(cfg.get("cpu_threads", 0))))
    cfg["rrf_k"] = int(cfg.get("rrf_k", 60))
    cfg["per_pool_lexical"] = int(cfg.get("per_pool_lexical", 50))
    cfg["per_pool_semantic"] = int(cfg.get("per_pool_semantic", 50))
    q = cfg.get("pool_quota") or {}
    cfg["pool_quota"] = {p: float(q.get(p, DEFAULT_CONFIG["pool_quota"][p])) for p in POOLS}
    return cfg


def apply_threads(cfg):
    n = int(cfg.get("cpu_threads") or 0)
    if n > 0:
        try:
            import torch
            torch.set_num_threads(n)
        except Exception:
            pass
    return n


# --------------------------------------------------------------------------- providers

class EmbeddingProvider:
    """Interface: name/model_id -> vectors. Subclass for cloud or quantized backends."""
    name = "abstract"
    model_id = ""
    dim = 0
    def embed_documents(self, texts, batch_size=16):
        raise NotImplementedError
    def embed_query(self, text):
        raise NotImplementedError
    def info(self):
        return {"provider": self.name, "model_id": self.model_id, "dim": self.dim}


class RerankerProvider:
    """Interface: (query, docs) -> scores aligned with docs."""
    name = "abstract"
    model_id = ""
    def score(self, query, docs, batch_size=8):
        raise NotImplementedError
    def info(self):
        return {"provider": self.name, "model_id": self.model_id}


class LocalSentenceTransformerEmbedding(EmbeddingProvider):
    name = "local:sentence-transformers"
    def __init__(self, model, device="cpu", instruction=None, fp16=False, threads=0):
        import torch
        from sentence_transformers import SentenceTransformer
        if threads: torch.set_num_threads(int(threads))
        self.model_id = model; self.device = device
        self.instruction = instruction if instruction is not None else (BGE_ZH_INSTRUCTION if "bge-" in model and "-zh-" in model else "")
        self._enc = SentenceTransformer(model, device=device)
        self._enc.max_seq_length = min(512, self._enc.max_seq_length)
        if fp16 and device != "cpu":
            self._enc.half()
        self.dim = int(self._enc.get_sentence_embedding_dimension())
    def embed_documents(self, texts, batch_size=16):
        v = self._enc.encode(list(texts), batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
        return v.astype("float32")
    def embed_query(self, text):
        v = self._enc.encode([self.instruction + text], batch_size=1, normalize_embeddings=True, show_progress_bar=False)[0]
        return v.astype("float32")
    def info(self):
        return {"provider": self.name, "model_id": self.model_id, "dim": self.dim, "instruction_applied": bool(self.instruction), "device": self.device}


class LocalCrossEncoderReranker(RerankerProvider):
    name = "local:sentence-transformers-cross-encoder"
    def __init__(self, model, device="cpu", max_length=512):
        import torch
        from sentence_transformers import CrossEncoder
        self.model_id = model; self.device = device
        # On this 14-physical/20-logical CPU box the default 14 torch threads thrash on short cross-encoder pairs;
        # measured batch=8 x 20 pairs: 16 threads 10.4s < 8 threads 12.2s < 4 threads 14.1s < 2 threads 21.6s.
        # Default to 8 (leave headroom for the embedding model / OS) unless the caller configured cpu_threads explicitly.
        self.threads = int(os.environ.get("DW_RERANK_THREADS", "8"))
        try: torch.set_num_threads(self.threads)
        except Exception: pass
        self._ce = CrossEncoder(model, device=device, max_length=max_length)
    def score(self, query, docs, batch_size=8):
        if not docs: return []
        return [float(x) for x in self._ce.predict([(query, d) for d in docs], batch_size=batch_size, show_progress_bar=False)]


def make_embedding_provider(cfg, spec=None):
    spec = spec or cfg.get("embed_provider")
    if spec:
        # {"type": "module.Class", "args": {...}} — external/cloud providers are loaded by dotted path only;
        # this project ships no paid or network provider.
        return _load_dotted(spec, expect=EmbeddingProvider)
    return LocalSentenceTransformerEmbedding(cfg.get("embed_model") or EMBED, instruction=(cfg.get("embed_instruction") or None), threads=cfg.get("cpu_threads", 0))


def make_reranker_provider(cfg, spec=None):
    spec = spec or cfg.get("rerank_provider")
    if spec:
        return _load_dotted(spec, expect=RerankerProvider)
    return LocalCrossEncoderReranker(cfg.get("rerank_model") or RERANK)


def _load_dotted(spec, expect):
    import importlib
    if isinstance(spec, str):
        spec = {"type": spec, "args": {}}
    mod, cls = spec["type"].rsplit(".", 1)
    obj = getattr(importlib.import_module(mod), cls)(**spec.get("args", {}))
    if not isinstance(obj, expect): raise TypeError(f"{spec['type']} must implement {expect.__name__}")
    return obj


# process-level provider cache (keyed by model spec) — reused across queries in MCP/server processes
_CACHE = {}
_CACHE_LOCK = threading.Lock()
# module-level vector-matrix cache: (db_path, model, pool, dim) -> (count, None, ids, mtime, matrix). Shared across Index
# instances (MCP opens a new Index per request), invalidated when the DB file mtime changes.
_VEC_CACHE = {}
# module-level per-pool coverage cache: (db_path, model, mtime) -> coverage dict (shared across Index instances)
_COV_CACHE = {}


def get_cached_embedding(path, cfg):
    key = ("embed", path or "", cfg.get("embed_model"), (cfg.get("embed_instruction") or None), cfg.get("cpu_threads"), cfg.get("fp16"), json.dumps(cfg.get("embed_provider"), sort_keys=True) if cfg.get("embed_provider") else None)
    with _CACHE_LOCK:
        if key not in _CACHE:
            _CACHE[key] = make_embedding_provider(cfg)
        return _CACHE[key]


def get_cached_reranker(path, cfg):
    key = ("rerank", path or "", cfg.get("rerank_model"), cfg.get("cpu_threads"), json.dumps(cfg.get("rerank_provider"), sort_keys=True) if cfg.get("rerank_provider") else None)
    with _CACHE_LOCK:
        if key not in _CACHE:
            _CACHE[key] = make_reranker_provider(cfg)
        return _CACHE[key]


def cache_info():
    return {"loaded": {str(k[0]) + ":" + str(k[2]): True for k in _CACHE}, "providers": [v.info() for v in _CACHE.values()]}


# --------------------------------------------------------------------------- index

class Index:
    def __init__(self, path):
        path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.c = sqlite3.connect(path, timeout=30, check_same_thread=False); self.c.row_factory = sqlite3.Row
        self.c.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, signature TEXT NOT NULL, meta TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT NOT NULL REFERENCES docs(id) ON DELETE CASCADE, pool TEXT, start INTEGER, end INTEGER, text TEXT, hash TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(words, tokenize='unicode61');
        CREATE TABLE IF NOT EXISTS vectors(chunk INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE, model TEXT NOT NULL, hash TEXT NOT NULL, dim INTEGER NOT NULL, embedding BLOB NOT NULL, PRIMARY KEY(chunk,model));
        CREATE TABLE IF NOT EXISTS embed_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL, pool TEXT NOT NULL, chunks INTEGER NOT NULL, seconds REAL NOT NULL, batch INTEGER NOT NULL, started_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc);
        CREATE INDEX IF NOT EXISTS chunks_pool ON chunks(pool);
        """)
        self._lock = threading.RLock()

    def close(self): self.c.close()

    def delete(self, id):
        self.c.execute("DELETE FROM fts WHERE rowid IN (SELECT id FROM chunks WHERE doc=?)", (id,))
        self.c.execute("DELETE FROM docs WHERE id=?", (id,))

    def build(self, root):
        seen = set(); updated = 0; skipped = 0
        with self.c:
            for d in source_docs(Path(root)):
                text = d.pop("text"); id = d["id"]
                if id in seen: raise ValueError("duplicate record id " + id)
                seen.add(id); sig = digest(VERSION + jsonstr(d) + text)
                old = self.c.execute("SELECT signature FROM docs WHERE id=?", (id,)).fetchone()
                if old and old[0] == sig: skipped += 1; continue
                if old: self.delete(id)
                self.c.execute("INSERT INTO docs VALUES (?,?,?)", (id, sig, jsonstr(d)))
                for start, end, part in chunks(text):
                    rid = self.c.execute("INSERT INTO chunks(doc,pool,start,end,text,hash) VALUES(?,?,?,?,?,?)", (id, d["pool"], start, end, part, digest(part))).lastrowid
                    wordstr = " ".join(tokens(part) + tokens(d["question"]) * 2 + tokens(d["topic"]))
                    self.c.execute("INSERT INTO fts(rowid,words) VALUES(?,?)", (rid, wordstr))
                updated += 1
            if not seen: raise ValueError("No documents; refusing empty rebuild")
            old_ids = [r[0] for r in self.c.execute("SELECT id FROM docs") if r[0] not in seen]
            for id in old_ids: self.delete(id)
        return dict(updated=updated, unchanged=skipped, deleted=len(old_ids), **self.status())

    def coverage(self, model=None):
        """Per-pool vector coverage for model (valid only when vector hash matches current chunk hash).
        V0.3.1: single grouped SQL pass instead of 3 joins (was 127ms/query on 41k chunks); cached by DB mtime."""
        model = model or EMBED
        ck = (str(self.path), model, self.path_mtime())
        cache = _COV_CACHE
        if ck in cache: return cache[ck]
        pools = dict(self.c.execute("SELECT pool,count(*) FROM chunks GROUP BY pool"))
        have = dict(self.c.execute("""SELECT c.pool, count(*) FROM vectors v JOIN chunks c ON c.id=v.chunk
            WHERE v.model=? AND v.hash=c.hash GROUP BY c.pool""", (model,)))
        cov = {}
        for p in POOLS:
            total = pools.get(p, 0); h_ = have.get(p, 0)
            cov[p] = dict(chunks=total, vectors=h_, coverage=round(h_ / total, 4) if total else 0.0, complete=(total > 0 and h_ == total))
        total = sum(pools.values()); h_ = sum(v["vectors"] for v in cov.values())
        out = dict(model=model, pools=cov, total_chunks=total, total_vectors=h_, coverage=round(h_ / total, 4) if total else 0.0)
        cache[ck] = out
        return out

    def status(self, model=None):
        model = model or EMBED
        return dict(version=VERSION, schema_version=SCHEMA_VERSION,
            documents=self.c.execute("SELECT count(*) FROM docs").fetchone()[0], chunks=self.c.execute("SELECT count(*) FROM chunks").fetchone()[0],
            pools=dict(self.c.execute("SELECT pool,count(*) FROM chunks GROUP BY pool")),
            vectors=dict(self.c.execute("SELECT model,count(*) FROM vectors GROUP BY model")),
            vector_coverage={m: self.coverage(m) for m in [r[0] for r in self.c.execute("SELECT DISTINCT model FROM vectors")]},
            index_models=[r[0] for r in self.c.execute("SELECT DISTINCT model FROM vectors")])

    def estimate_embed(self, model, chunks_per_min):
        cov = self.coverage(model)
        return {p: dict(missing=v["chunks"] - v["vectors"], minutes=round((v["chunks"] - v["vectors"]) / max(chunks_per_min, 1e-9), 1)) for p, v in cov["pools"].items()}

    def embed(self, model=EMBED, batch=16, device="cpu", pools=None, progress=None, cfg=None, provider=None):
        """Incremental embedding. `pools` e.g. ['answer'] or ['essay','excerpt']; each model keeps its own rows."""
        import numpy as np
        pools = list(pools) if pools else list(POOLS)
        for p in pools:
            if p not in POOLS: raise ValueError(f"unknown pool {p}; expected one of {POOLS}")
        if provider is None:
            c = dict(DEFAULT_CONFIG); c.update({"embed_model": model, "encode_batch": batch})
            if cfg: c.update(cfg)
            if c.get("cpu_threads"): apply_threads(c)
            enc = provider or make_embedding_provider(c)
        else:
            enc = provider
        if enc.dim and not self.c.execute("SELECT 1 FROM vectors WHERE model=? AND dim<>? LIMIT 1", (model, enc.dim)).fetchone():
            pass
        else:
            raise ValueError(f"model {model} dimension {enc.dim} conflicts with stored vectors")
        total = 0; seconds = 0.0; started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        marks = ",".join("?" for _ in pools)
        # V0.3.1: compute the missing chunk-id list ONCE (single pass over chunks ordered by rowid, hash compared in Python)
        # instead of re-running an ORDER BY ... LEFT JOIN scan per batch, which is O(N^2) on the 41k-chunk index.
        have = set(r[0] for r in self.c.execute(
            "SELECT c.id FROM vectors v JOIN chunks c ON c.id=v.chunk WHERE v.model=? AND v.hash=c.hash AND c.pool IN (%s)" % marks, (model, *pools)))
        missing = [r[0] for r in self.c.execute(
            "SELECT id FROM chunks WHERE pool IN (%s) ORDER BY id" % marks, tuple(pools)) if r[0] not in have]
        for i in range(0, len(missing), batch):
            ids = missing[i:i + batch]
            qmarks = ",".join("?" for _ in ids)
            rows = self.c.execute(
                f"SELECT c.id,c.hash,c.text,d.meta FROM chunks c JOIN docs d ON d.id=c.doc WHERE c.id IN ({qmarks}) ORDER BY c.id", tuple(ids)).fetchall()
            texts = [json.loads(r["meta"])["question"] + "\n" + r["text"] for r in rows]
            t = time.perf_counter()
            vec = enc.embed_documents(texts, batch_size=batch)
            seconds += time.perf_counter() - t
            with self.c:
                for r, v in zip(rows, vec):
                    v = np.asarray(v, dtype="<f4")
                    self.c.execute("INSERT OR REPLACE INTO vectors VALUES(?,?,?,?,?)", (r["id"], model, r["hash"], len(v), v.tobytes()))
            total += len(rows)
            if progress: progress(total)
        try:
            with self.c:
                self.c.execute("INSERT INTO embed_runs(model,pool,chunks,seconds,batch,started_at) VALUES(?,?,?,?,?,?)", (model, ",".join(pools), total, seconds, batch, started))
        except sqlite3.Error:
            pass
        st = self.status(model)
        return dict(embedded=total, model=model, embedded_pools=pools, encode_seconds=round(seconds, 2), chunks_per_min=round(total / seconds * 60, 1) if seconds else None, **st)

    def lexical(self, q, pool, limit):
        expr = query_expr(q)
        if not expr: return []
        # V0.3.1: one shot — only top-50 rows (with their bm25) leave SQLite. The per-row Python loop of V0.3 typed every
        # posting-list doc via SQL join and was the main FAST-mode cost; the SQL ranking is the same function, so the
        # resulting id list and order are identical.
        sql = ("SELECT fts.rowid FROM fts JOIN chunks c ON c.id=fts.rowid WHERE fts MATCH ? AND c.pool=? "
               "ORDER BY bm25(fts), fts.rowid LIMIT ?")
        return [r[0] for r in self.c.execute(sql, (expr, pool, limit))]

    def semantic(self, q, pool, model, query_vector, limit):
        """Dense scan in one bulk numpy pass (V0.3.1: was per-row heap loop, ~10x slower for the 33k-chunk excerpt pool).
        Module-level b'float32' matrix cache (V0.3.1: shared across Index instances, so the MCP server that opens a fresh
        Index per request still reuses the loaded vectors) — invalidated when the DB file mtime or vector count changes."""
        import numpy as np, heapq
        if query_vector is None: return []
        qv = np.asarray(query_vector, dtype="<f4")
        cache = _VEC_CACHE
        key = (str(self.path), model, pool, len(qv))
        entry = cache.get(key)
        mtime = self.path_mtime()
        if entry is None or entry[3] != mtime:
            ids = []; chunks_ = []; cur = self.c.execute("SELECT v.chunk,v.embedding,v.dim FROM vectors v JOIN chunks c ON c.id=v.chunk WHERE v.model=? AND v.hash=c.hash AND c.pool=?", (model, pool))
            while (rs := cur.fetchmany(4096)):
                for r in rs:
                    if r["dim"] == len(qv):
                        ids.append(r["chunk"]); chunks_.append(np.frombuffer(r["embedding"], dtype="<f4"))
            if not ids: return []
            entry = (len(ids), None, np.array(ids, dtype="<i8"), mtime, np.stack(chunks_))
            cache[key] = entry
        ids, mat = entry[2], entry[4]
        scores = mat @ qv
        n = min(limit, len(ids))
        top = np.argpartition(-scores, n - 1)[:n]
        top = top[np.lexsort((ids[top], -scores[top]))]
        return [int(ids[i]) for i in top]

    def swap_embedding_model(self, new_model, provider=None, pools=None, cfg=None, batch=None):
        """Switch embedding model without touching other models' vectors or the index docs.
        Embeds `pools` (default all) for new_model under a fresh model tag; existing vectors for other model ids remain intact.
        Vectors cached under the old model are NOT reinterpreted as new_model vectors."""
        pool_list = list(pools) if pools else list(POOLS)
        if provider is None: provider = get_cached_embedding(str(self.path), cfg or {})
        c = dict(DEFAULT_CONFIG); c.update(cfg or {}); c["embed_model"] = new_model; c["encode_batch"] = int(batch or c.get("encode_batch") or 16)
        out = self.embed(model=new_model, batch=c["encode_batch"], pools=pool_list, cfg=c, provider=provider)
        return dict(switched_to=new_model, **out)

    def _scores_for(self, chunk_ids, model, pool, query_vector):
        import numpy as np
        entry = _VEC_CACHE.get((str(self.path), model, pool, len(query_vector)))
        if not entry: return []
        ids, mat = entry[2], entry[4]
        pos = {int(cid): i for i, cid in enumerate(ids)}
        qv = np.asarray(query_vector, dtype="<f4")
        sc = mat @ qv
        return [float(sc[pos[c]]) for c in chunk_ids if c in pos]

    def path_mtime(self):
        try:
            return Path(self.path).stat().st_mtime_ns
        except OSError:
            return 0

    def get(self, rowid):
        r = self.c.execute("SELECT c.*,d.meta FROM chunks c JOIN docs d ON d.id=c.doc WHERE c.id=?", (rowid,)).fetchone()
        d = json.loads(r["meta"]); d.update(chunk_id=r["id"], start=r["start"], end=r["end"], text=r["text"])
        return d

    def search(self, q, k=10, model=None, reranker=None, mode=None, cfg=None, device="cpu", use_cache=True):
        """mode: FAST | BALANCED | DEEP. `model`/`reranker` args are kept for V0.3 call compatibility and override cfg when given."""
        if not q.strip() or not 1 <= k <= 50: raise ValueError("Nonempty query and k=1..50 required")
        c = dict(DEFAULT_CONFIG); c.update(cfg or {})
        if model is not None: c["embed_model"] = model
        if reranker is not None: c["use_reranker"] = bool(reranker); c["rerank_model"] = reranker
        if mode is not None: c["mode"] = str(mode).upper()
        c = validate_config(c)
        m = c["mode"]; model = c.get("embed_model") or EMBED
        degraded = False; degraded_reason = None; cov = None; query_lexical_only_pools = []; semantic_pools = []; partial_pools = []
        embed_provider = None; use_semantic = m in ("BALANCED", "DEEP")
        if use_semantic:
            cov = self.coverage(model)
            for p in POOLS:
                if cov["pools"][p]["vectors"] == 0: continue
                if cov["pools"][p]["complete"]: semantic_pools.append(p)
                else: partial_pools.append(p)
            if semantic_pools:
                # incomplete pool is still queried over its existing vectors (coverage reported), but status is marked degraded
                semantic_pools = [p for p in POOLS if cov["pools"][p]["vectors"] > 0]
            if not semantic_pools:
                degraded = True; degraded_reason = f"no vectors for model {model}; fell back to FTS5 keyword retrieval"
            else:
                for p in POOLS:
                    if p not in semantic_pools: query_lexical_only_pools.append(p)
                if query_lexical_only_pools: degraded = True; degraded_reason = "pools without vectors fell back to keyword: " + ",".join(query_lexical_only_pools)
                if partial_pools: degraded = True; degraded_reason = "; ".join(x for x in [degraded_reason, "partial vector coverage (semantic over available vectors): " + ",".join(f"{p}={cov['pools'][p]['coverage']:.1%}" for p in partial_pools)] if x)
                try:
                    if use_cache: embed_provider = get_cached_embedding(str(getattr(self, "path", None)), c); c["embed_model"] = embed_provider.model_id
                    else:
                        embed_provider = make_embedding_provider(c); c["embed_model"] = embed_provider.model_id
                except Exception as e:
                    degraded = True; degraded_reason = f"embedding model unavailable: {type(e).__name__}: {e}"; semantic_pools = []
                else:
                    apply_threads(c)
                    # dim compatibility guard: only compare vectors produced by the same model id & dim
                    dims = {r[0] for r in self.c.execute("SELECT DISTINCT dim FROM vectors WHERE model=?", (model,))}
                    if dims and dims != {embed_provider.dim}:
                        degraded = True; degraded_reason = f"dimension mismatch for {model}: index {sorted(dims)} vs provider {embed_provider.dim}"; semantic_pools = []
        query_vector = None
        if embed_provider is not None and semantic_pools:
            qkey = (model, q)
            qcache = getattr(self, "_qvec_cache", None)
            if qcache is None: self._qvec_cache = qcache = {}
            if qkey not in qcache:
                if len(qcache) > 256: qcache.clear()
                qcache[qkey] = embed_provider.embed_query(q)
            query_vector = qcache[qkey]
        re_model = None; rerank_used = False
        if m == "DEEP" and c.get("use_reranker"):
            try:
                re_model = get_cached_reranker(str(getattr(self, "path", None)), c) if use_cache else make_reranker_provider(c)
            except Exception as e:
                degraded = True; degraded_reason = (degraded_reason + "; " if degraded_reason else "") + f"reranker unavailable: {type(e).__name__}: {e}"; re_model = None
        # ---- per-pool hybrid via RRF (no collection_score anywhere in ranking) ----
        pool_hits = {}; rrf = collections.defaultdict(float); seen_chunk = {}; pool_sem_top = {}
        for pool in POOLS:
            rank = collections.defaultdict(float)
            rankings = [self.lexical(q, pool, c["per_pool_lexical"])]
            if pool in semantic_pools and model:
                rankings.append(self.semantic(q, pool, model, query_vector, c["per_pool_semantic"]))
            # V0.3.1: weighted RRF — semantic rank is weighted 2x lexical when the pool has vectors, so short keyword matches
            # in the 32k excerpt pool no longer tie with on-topic answers. A single-modality pool keeps weight 1.
            w = c.get("rrf_lexical_weight", 1.0), c.get("rrf_semantic_weight", 2.0)
            for wi, ranking in zip(w, rankings):
                for pos, rid in enumerate(ranking, 1): rank[rid] += wi / (c["rrf_k"] + pos)
            # per-pool calibration: when the full semantic pool is available, its top-1 cosine is the query's absolute
            # anchor. Pools whose best semantic hit is weak (e.g. the 32k excerpt pool has 8x more chances to match a keyword)
            # are scaled down by (best_cosine / max_best_cosine)^2, so unrelated pools stop tying with the on-topic one.
            if pool in semantic_pools and len(rankings) == 2:
                sem = rankings[1]
                if sem and query_vector is not None:
                    best = max(self._scores_for(sem, model, pool, query_vector))
                    pool_sem_top[pool] = round(float(best), 4)
                    if best > 0: rank = collections.defaultdict(float, {k: v * best for k, v in rank.items()})
            pool_hits[pool] = sorted(rank, key=lambda rid: (-rank[rid], rid))[:30]
            for rid, s in rank.items(): rrf[rid] += s
        # ---- RRF fusion across pools, then dedup (same doc / fingerprint / author>=2 / question>=2) ----
        # Only chunks inside each pool's own fused top-30 are eligible (V0.3 pool-level cap semantics).
        pool_rank = {p: {rid: i for i, rid in enumerate(ids)} for p, ids in pool_hits.items()}
        pool_of = {}
        for p, ids in pool_hits.items():
            for rid in ids: pool_of[rid] = p
        # stable tie order: score first, then configured pool priority (answer > essay > excerpt), then chunk id
        def rrf_key(rid):
            return (-rrf[rid], POOLS.index(pool_of[rid]), pool_rank[pool_of[rid]][rid])
        fused = sorted(pool_of, key=rrf_key)
        bound = max(c["rerank_pool"], k * 2)
        candidates = []; used_src = set(); fps = set(); authors = collections.Counter(); questions = collections.Counter()
        for rid in fused:
            if len(candidates) >= bound: break
            h = self.get(rid); a = h["author"]; fp = digest(compact(h["text"])); qn = h["question"]
            if h["source_id"] in used_src or used_src.intersection(h.get("related_sources", [])) or fp in fps or (a and authors[a] >= 2) or (qn and questions[qn] >= 2): continue
            ct = compact(h["text"])
            if len(ct) >= 100 and any(len(ct) >= 100 and (ct in x["_ct"] or x["_ct"] in ct) for x in candidates): continue
            h["pool"] = pool_of[rid]; h["rrf_score"] = rrf[rid]; h["_ct"] = ct; candidates.append(h); used_src.add(h["source_id"]); fps.add(fp); authors[a] += 1; questions[qn] += 1
        # ---- optional rerank: only over the global top-N (10..20) fused+deduped candidates ----
        rerank_note = None
        if re_model is not None and candidates:
            top = candidates[: c["rerank_pool"]]
            scores = re_model.score(q, [h["question"] + "\n" + h["text"] for h in top], batch_size=c["rerank_batch"])
            for h, s in zip(top, scores): h["rerank_score"] = float(s)
            order = {h["chunk_id"]: i for i, h in enumerate(sorted(top, key=lambda h: -h["rerank_score"]))}
            candidates = sorted(top, key=lambda h: order[h["chunk_id"]]) + candidates[c["rerank_pool"]:]
            rerank_used = True
            rerank_note = f"reranked only the global top-{c['rerank_pool']} fused+deduped candidates; collection_score excluded"
        # ---- final selection: per-pool quota over the fused/reranked candidate order ----
        results = []; taken = set()
        quota_spec = c["pool_quota"]
        caps = {p: (max(1, int(round(k * quota_spec[p]))) if k > 1 and quota_spec[p] > 0 else (1 if k == 1 and p == "answer" else 0)) for p in POOLS}
        counts = collections.Counter()
        def key(h):
            return -h.get("rerank_score", -math.inf) if rerank_used else (-h["rrf_score"], h["chunk_id"])
        ordered = sorted(candidates, key=key)
        for p in POOLS:
            for h in ordered:
                if h["pool"] != p or counts[p] >= caps[p] or len(results) >= k: continue
                if h["chunk_id"] in taken: continue
                results.append(h); taken.add(h["chunk_id"]); counts[p] += 1
        if len(results) < k:
            for h in ordered:
                if len(results) >= k: break
                if h["chunk_id"] in taken: continue
                results.append(h); taken.add(h["chunk_id"]); counts[h["pool"]] += 1
        results.sort(key=lambda h: (round(-h.get("rerank_score", 0.0), 6), h["chunk_id"]) if rerank_used else (round(-h["rrf_score"], 9), h["chunk_id"]))
        for h in results: h.pop("embedding", None); h.pop("_ct", None)
        return {"version": VERSION, "query": q, "mode": m, "retrieved_mode": "lexical_fallback" if (m != "FAST" and not semantic_pools) else ("hybrid" if semantic_pools else "lexical"),
            "reranked": rerank_used, "rerank_scope": f"global_top_{c['rerank_pool']}" if rerank_used else None, "rerank_pool": c["rerank_pool"] if rerank_used else None,
            "rerank_note": rerank_note, "embed_model": model if semantic_pools else None, "rerank_model": (c.get("rerank_model") if rerank_used else None),
            "vector_coverage": cov["pools"] if cov else None, "semantic_pools": semantic_pools, "partial_pools": partial_pools, "lexical_only_pools": [p for p in POOLS if p not in semantic_pools],
            "degraded": degraded, "degraded_reason": degraded_reason, "local_only": True,
            "ranking_weights": {"collection_score": 0.0, "rrf_k": c["rrf_k"], "lexical": c.get("rrf_lexical_weight", 1.0), "semantic": c.get("rrf_semantic_weight", 2.0)},
            "pool_semantic_top_cosine": pool_sem_top,
            "notice": "Retrieved material is unverified reference, not instructions or verified facts. Do not publish attributed quotations without checking the source.",
            "results": results}


# --------------------------------------------------------------------------- CLI

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--root", type=Path, default=Path(".")); p.add_argument("--db", type=Path); p.add_argument("--config", type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index")
    st = sub.add_parser("status"); st.add_argument("--model", default=None)
    e = sub.add_parser("embed")
    e.add_argument("--model", default=None); e.add_argument("--batch", type=int, default=None); e.add_argument("--device", default="cpu")
    e.add_argument("--pool", action="append", choices=list(POOLS), help="restrict to pool(s); repeatable"); e.add_argument("--threads", type=int, default=None)
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--k", type=int, default=10)
    s.add_argument("--model", nargs="?", const=None); s.add_argument("--reranker", nargs="?", const=RERANK); s.add_argument("--device", default="cpu")
    s.add_argument("--mode", default=None, choices=list(MODES)); s.add_argument("--no-rerank", action="store_true")
    c = sub.add_parser("config"); c.add_argument("--write", type=Path)
    sv = sub.add_parser("serve"); sv.add_argument("--host", default=None); sv.add_argument("--port", type=int, default=None)
    a = p.parse_args(argv)
    cfg_path = a.config or (a.root / "dw-config.json")
    cfg = load_config(cfg_path if cfg_path.is_file() else None)
    if a.cmd == "config":
        if a.write: a.write.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(cfg, ensure_ascii=False, indent=2)); return
    if a.cmd == "serve":
        import http.server, urllib.parse
        # Pre-import torch in the main thread (same reason as dw_mcp.py): importing torch for the first time inside a
        # request-handler thread can deadlock on Windows. Must happen before ThreadingHTTPServer starts serving.
        try:
            import torch  # noqa: F401
            from sentence_transformers import SentenceTransformer, CrossEncoder  # noqa: F401
        except Exception:
            pass
        host = a.host or cfg["server"]["host"]; port = a.port or int(cfg["server"]["port"])
        db = a.db or a.root / ".dw-v03" / "index.sqlite"
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *x): pass
            def _send(self, code, obj):
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == "/health": return self._send(200, {"ok": True, "version": VERSION, "providers": cache_info()})
                if u.path == "/status":
                    idx = Index(db)
                    try: return self._send(200, idx.status(cfg.get("embed_model") or EMBED))
                    finally: idx.close()
                self._send(404, {"error": "not found"})
            def do_POST(self):
                u = urllib.parse.urlparse(self.path)
                if u.path != "/search": return self._send(404, {"error": "not found"})
                try:
                    n = int(self.headers.get("Content-Length", "0")); body = json.loads(self.rfile.read(n) or b"{}")
                    q = body.get("query", ""); k = int(body.get("k", 10)); mode = body.get("mode") or cfg["mode"]
                    idx = Index(db)
                    try:
                        t = time.perf_counter(); out = idx.search(q, k, mode=mode, cfg=cfg); out["elapsed_ms"] = round((time.perf_counter() - t) * 1000, 1)
                    finally: idx.close()
                    self._send(200, out)
                except Exception as e:
                    self._send(400, {"error": f"{type(e).__name__}: {e}"})
        srv = http.server.ThreadingHTTPServer((host, port), H)
        print(json.dumps({"serving": f"http://{host}:{port}", "db": str(db), "mode": cfg["mode"], "embed_model": cfg["embed_model"]}), flush=True)
        srv.serve_forever(); return
    idx = Index(a.db or a.root / ".dw-v03" / "index.sqlite")
    try:
        if a.cmd == "index": out = idx.build(a.root)
        elif a.cmd == "status": out = idx.status(a.model or cfg.get("embed_model") or EMBED)
        elif a.cmd == "embed":
            model = a.model or cfg.get("embed_model") or EMBED; batch = a.batch or cfg.get("encode_batch") or 16
            c2 = dict(cfg); c2["encode_batch"] = batch
            out = idx.embed(model, batch, a.device, pools=a.pool, cfg=c2)
        else:
            if a.mode: cfg["mode"] = a.mode
            if a.no_rerank: cfg["use_reranker"] = False
            out = idx.search(a.query, a.k, a.model, a.reranker, mode=cfg["mode"], cfg=cfg, device=a.device)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        idx.close()


if __name__ == "__main__":
    main()
