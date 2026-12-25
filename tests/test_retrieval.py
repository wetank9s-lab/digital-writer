import hashlib, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dw_retrieval import Index, clean_md, chunks, load_config, validate_config, EmbeddingProvider, RerankerProvider


class HashEmbedding(EmbeddingProvider):
    """Tiny deterministic stand-in provider (no network, no torch)."""
    name = "test:hash"; model_id = "test/hash"; dim = 8
    def _v(self, text):
        h = hashlib.sha256(text.encode("utf-8")).digest()
        return [((h[i] / 255.0) - 0.5) for i in range(self.dim)]
    def embed_documents(self, texts, batch_size=16):
        return [self._v(t[:20]) for t in texts]  # question prefix only, so all chunks of one question share a vector
    def embed_query(self, text):
        return self._v(text)


class ConstantReranker(RerankerProvider):
    name = "test:const"; model_id = "test/rerank"
    def score(self, query, docs, batch_size=8):
        return [float(len(d)) for d in docs]


def make_root(t):
    root = Path(t); m = root / "metadata"; m.mkdir()
    a = root / "kb/views/a.md"; a.parent.mkdir(parents=True)
    a.write_text("---\nauthor: 名字\n---\n朋友也需要边界。", encoding="utf-8")
    body = "同事经常把工作交给我。学会拒绝，厘清职场边界，才能避免负担。"
    recs = []
    for i in range(1, 4):
        b = body + f"（样本{i}）"
        recs.append(dict(record_id=f"r{i}", source_id=f"ZHA-{i}", vector_primary=True, content_type="original_answer_body", text=b,
            source_hash=hashlib.sha256(b.encode()).hexdigest(), question_title="怎样建立职场边界", source_url="https://example.org/a",
            author_normalized=f"甲{i}", topic="职场", collection_score=99 - i))
    p = m / "records.jsonl"
    p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs + [dict(recs[0], record_id="s1", content_type="extractive_template_summary", vector_primary=False)]) + "\n", encoding="utf-8")
    return root


class TestIndex(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_root(t)
            idx = Index(root / "idx.sqlite")
            self.assertEqual(idx.build(root)["documents"], 4)
            self.assertEqual(idx.build(root)["unchanged"], 4)
            got = idx.search("职场边界", 2, mode="FAST")["results"]
            # keyword retrieval never ranks by collection_score: all three answers are identical apart from score/suffix,
            # and the single essay entry may interleave on an equal RRF score
            self.assertEqual(set(h["source_id"] for h in got), {"ZHA-1", "kb/views/a.md"})
            kw = idx.search("职场边界", 10, mode="FAST")["results"]
            self.assertEqual(sum(1 for h in kw if h["pool"] == "answer"), 2)   # question-level dedup keeps 1 answer per question
            self.assertNotIn("author:", json.dumps(got, ensure_ascii=False))
            # rebuild after removing a source file
            (root / "kb/views/a.md").unlink()
            self.assertEqual(idx.build(root)["deleted"], 1)
            p = root / "metadata/records.jsonl"
            recs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
            recs[0]["source_hash"] = "0" * 64
            p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError): idx.build(root)
            idx.close()

    def test_chunk_coverage(self):
        text = "好好生活。" * 400
        parts = list(chunks(text))
        self.assertEqual(parts[0][0], 0); self.assertEqual(parts[-1][1], len(text))
        self.assertTrue(all(b[0] <= a[1] for a, b in zip(parts, parts[1:])))
        self.assertEqual(clean_md("---\nname: x\n---\n1. 正文", "1."), "正文")

    def test_modes_coverage_and_degradation(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_root(t); idx = Index(root / "idx.sqlite"); idx.build(root)
            # FAST: no vectors needed
            r = idx.search("职场边界", 3, mode="FAST")
            self.assertEqual(r["mode"], "FAST"); self.assertFalse(r["degraded"]); self.assertEqual(r["semantic_pools"], [])
            # BALANCED with no vectors at all -> lexical fallback + degraded flag
            r = idx.search("职场边界", 3, mode="BALANCED")
            self.assertTrue(r["degraded"]); self.assertEqual(r["retrieved_mode"], "lexical_fallback"); self.assertIn("fell back", r["degraded_reason"])
            # embed only the answer pool with the hash provider
            prov = HashEmbedding()
            out = idx.embed(model=prov.model_id, batch=2, pools=["answer"], provider=prov)
            self.assertGreater(out["embedded"], 0)
            cov = idx.coverage(prov.model_id)["pools"]
            self.assertTrue(cov["answer"]["complete"]); self.assertEqual(cov["excerpt"]["vectors"], 0)
            # partial coverage: answer pool semantic, other pools keyword only, degraded flagged
            import dw_retrieval as dw
            dw._CACHE.clear()
            dw._CACHE[("embed", str(idx.path), prov.model_id, None, 0, False, None)] = prov
            r = idx.search("职场边界", 3, mode="DEEP", cfg={"embed_model": prov.model_id, "use_reranker": False})
            self.assertEqual(r["semantic_pools"], ["answer"]); self.assertEqual(r["lexical_only_pools"], ["essay", "excerpt"])
            self.assertTrue(r["degraded"]); self.assertIn("keyword", r["degraded_reason"])
            self.assertIsNotNone(r["vector_coverage"]["answer"]["coverage"])
            # idempotent incremental embed
            self.assertEqual(idx.embed(model=prov.model_id, batch=4, pools=["answer"], provider=prov)["embedded"], 0)
            # reranker only touches the global top-N (clamped to 10..20) and never uses collection_score
            calls = []
            class Probe(ConstantReranker):
                def score(self, query, docs, batch_size=8):
                    calls.append(len(docs)); return super().score(query, docs, batch_size)
            dw._CACHE[("rerank", str(idx.path), "BAAI/bge-reranker-v2-m3", 0, None)] = Probe()
            r2 = idx.search("职场边界", 2, mode="DEEP", cfg={"embed_model": prov.model_id, "rerank_pool": 50, "use_reranker": True})
            self.assertTrue(r2["reranked"]); self.assertEqual(r2["rerank_pool"], 20)   # clamped to 10..20
            self.assertEqual(calls, [3])                                              # tiny fixture: 2 answers + 1 essay deduped candidate (3rd answer shares the question)
            self.assertTrue(all("rerank_score" in h for h in r2["results"]))
            self.assertEqual(r2["ranking_weights"]["collection_score"], 0.0)
            # rerank direction regression: higher rerank_score must rank first (a reversed sort once passed the tests)
            class Asc(ConstantReranker):
                def score(self, query, docs, batch_size=8):
                    return [float(i + 1) for i in range(len(docs))]   # later candidate gets the higher score
            dw._CACHE[("rerank", str(idx.path), "BAAI/bge-reranker-v2-m3", 0, None)] = Asc()
            r3 = idx.search("职场边界", 2, mode="DEEP", cfg={"embed_model": prov.model_id, "rerank_pool": 10, "use_reranker": True})
            sc = [h["rerank_score"] for h in r3["results"]]
            self.assertEqual(sc, sorted(sc, reverse=True))
            self.assertEqual(r3["results"][0]["rerank_score"], max(sc))
            # collection_score must not influence FAST order: record 1 has the highest score, record 3 the lowest
            order = [h["source_id"] for h in idx.search("职场边界", 3, mode="FAST")["results"]]
            self.assertIn("ZHA-1", order)
            # answers beat the essay on equal RRF; the question dedup keeps one answer per question_title
            self.assertTrue(all(h["pool"] in ("answer", "essay") for h in idx.search("职场边界", 3, mode="FAST")["results"]))
            idx.close()

    def test_config_validation(self):
        c = load_config(None)
        self.assertEqual(c["mode"], "BALANCED")
        self.assertEqual(validate_config({"mode": "fast", "rerank_pool": 99})["rerank_pool"], 20)
        self.assertEqual(validate_config({"mode": "FAST", "rerank_pool": 3})["rerank_pool"], 10)
        with self.assertRaises(ValueError): validate_config({"mode": "TURBO"})
        self.assertTrue(issubclass(HashEmbedding, EmbeddingProvider) and issubclass(ConstantReranker, RerankerProvider))


if __name__ == "__main__":
    unittest.main()
