import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dw_retrieval import Index, clean_md, chunks
class TestIndex(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); m=root/"metadata"; m.mkdir()
            a=root/"kb/articles/a.md"; a.parent.mkdir(parents=True)
            a.write_text("---\nauthor: 名字\n---\n朋友也需要边界。",encoding="utf-8")
            body="同事经常把工作交给我。学会拒绝，厘清职场边界，才能避免负担。"
            rec=dict(record_id="r1",source_id="ZHA-1",vector_primary=True,content_type="original_answer_body",text=body,
                source_hash=hashlib.sha256(body.encode()).hexdigest(),question_title="怎样建立职场边界",source_url="https://example.org/a",author_normalized="甲",topic="职场")
            p=m/"records.jsonl"
            def write(r):p.write_text("\n".join(json.dumps(x,ensure_ascii=False) for x in r)+"\n",encoding="utf-8")
            write([rec,dict(rec,record_id="s1",content_type="extractive_template_summary",vector_primary=False)])
            idx=Index(root/"idx.sqlite")
            self.assertEqual(idx.build(root)["documents"],2)
            self.assertEqual(idx.build(root)["unchanged"],2)
            got=idx.search("职场边界",2)["results"]
            self.assertEqual(got[0]["source_id"],"ZHA-1")
            self.assertNotIn("author:",json.dumps(got,ensure_ascii=False))
            a.unlink(); self.assertEqual(idx.build(root)["deleted"],1)
            write([dict(rec,source_hash="0"*64)])
            with self.assertRaises(ValueError):idx.build(root)
            self.assertEqual(idx.status()["documents"],1)
            idx.close()
    def test_chunk_coverage(self):
        text="好好生活。"*400
        parts=list(chunks(text))
        self.assertEqual(parts[0][0],0); self.assertEqual(parts[-1][1],len(text))
        self.assertTrue(all(b[0]<=a[1] for a,b in zip(parts,parts[1:])))
        self.assertEqual(clean_md("---\nname: x\n---\n1. 正文","1."),"正文")
if __name__=="__main__": unittest.main()
