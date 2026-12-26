import sys,tempfile,unittest,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import writer as w
E=w.HERE/"examples"
class Check(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.out=self.root/"out";self.b=w.load(E/"brief.json");self.f=w.load(E/"fixture.json")
    def demo(self):
        w.prepare(self.root,self.b,self.out,reply=self.f)
        for x in ("draft.md","choices.json"):shutil.copy(E/x,self.out/x)
    def test_draft(self):
        self.demo();r=w.audit(self.out);self.assertFalse(r["errors"]);self.assertFalse(r["overlaps"])
        self.assertTrue(650<=r["characters"]<=950)
        with self.assertRaises(ValueError):w.feedback(self.out,"accept","试验")
        with self.assertRaises(ValueError):self.demo()
    def test_bad_ref(self):
        self.demo();c=w.load(self.out/"choices.json");c["used"][0]["ref"]="R99"
        w.write(self.out/"choices.json",c);self.assertTrue(w.audit(self.out)["errors"])
    def test_overlapping(self):
        self.demo();w.write(self.out/"draft.md",w.load(self.out/"references.json")[0]["text"])
        self.assertEqual(w.audit(self.out)["overlaps"][0]["source_id"],"DEMO-01")
    def test_cli(self):
        (self.root/"dw_retrieval.py").write_text('import sys,json\nprint(json.dumps(dict(query=sys.argv[2],retrieved_mode="lexical_fallback",degraded=True,results=[dict(source_id="xx",text="sample")])))',encoding='utf8')
        r=w.prepare(self.root,self.b,self.out)
        self.assertEqual(r['count'],1);self.assertEqual(len(r['missing_angles']),3)
        self.assertTrue(all(x['degraded'] for x in r['queries'].values()))
    def test_empty(self):
        with self.assertRaises(ValueError):w.prepare(self.root,self.b,self.out,reply={k:{"results":[]} for k in self.f})
        self.assertFalse(self.out.exists())
    def test_relation(self):
        r=w.choose({"a":[dict(source_id="1",text="甲",related_sources=["2"])],"b":[dict(source_id="2",text="乙"),dict(source_id="3",text="丙")]})
        self.assertEqual([x["source_id"] for x in r],["1","3"])
    def test_field_normalization(self):
        r=w.choose({"a":[dict(source_id="1",text="甲")],"b":[dict(source_id="2",text="乙",content_type="quote",kind=None)]})
        self.assertIsNone(r[0]["quality_review"])
        self.assertEqual(r[0]["related_sources"],[])
        self.assertEqual(r[1]["kind"],"quote")
        self.assertEqual(w.normalize_hit({"source_id":"3","text":"丙","quality_review":{"grade":"S"}})["quality_review"],{"grade":"S"})
if __name__=="__main__":unittest.main()
