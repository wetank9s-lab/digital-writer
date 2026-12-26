"""Run from repo root with python -B dw09/test_handoff.py. Synthetic data only."""
import json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from handoff import make, FILES

class Test(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d=Path(temp.name)
        self.out=self.d/'out.zip'
        self.ct=self.d/'ctx.md'
        self.ct.write_text('## 读者处境\n模拟\n## 外部参考\n无\n## 近期记录\n无\n## 仍缺什么\n模拟',encoding='utf-8')
        for name in FILES[:-1]: (self.d/name).write_text('仅测试',encoding='utf-8')
        self.r=dict(topic='演示',status='ready_for_writer',article_body_generated=False,
                    retrieval=dict(source='local_cli',queries=[dict(count=2)],candidates_count=2,selected_count=1),
                    materials=dict(source_blocks=1))

    def go(self,**kwargs):
        (self.d/FILES[-1]).write_text(json.dumps(self.r),encoding='utf-8')
        return make(self.d,'演示',self.ct,self.out,**kwargs)

    def test_allowlist(self):
        self.go()
        with ZipFile(self.out) as z:
            self.assertEqual(len(z.namelist()),9)
            self.assertNotIn('ctx.md',z.namelist())
        with self.assertRaises(FileExistsError): self.go()

    def test_pending(self):
        self.r['status']='pending'
        with self.assertRaises(ValueError):self.go()

    def test_topic(self):
        self.r['topic']='旧题'
        with self.assertRaises(ValueError):self.go()

    def test_counts(self):
        self.r['retrieval']['candidates_count']=8
        with self.assertRaises(ValueError):self.go()

    def test_v3(self):
        arc=self.d/'v3.zip'; base='01-夜听情感长文/'
        with ZipFile(arc,'w') as z:
            data=[]
            for key in ('0101','0102'):
                data.append(dict(id=key,file=key+'.md',title=key,first_paragraph='首段',last_paragraph='尾段'))
                z.writestr(base+'raw/'+key+'.md','非正文\n首段\n尾段\n非正文')
            z.writestr(base+'_meta/meta.json',json.dumps(data))
        self.go(v3=arc,picks=['0101','0102'])
        with ZipFile(self.out) as z:
            txt=z.read('07-栏目原稿.md').decode()
            self.assertEqual(txt.count('首段'),2)
            self.assertNotIn('非正文',txt)

if __name__=='__main__':unittest.main()
