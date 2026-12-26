"""Read an existing V0.8 handoff and selected V3 long texts. No network or database access."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import argparse, json, re, io
from hashlib import sha256

START=Path(__file__).resolve().parents[1]/'START_HERE.md'
FILES=['01-选题与听众处境.md','02-原始检索资料及来源.md','03-生活观察记录.md',
       '04-人物关系与不同解释.md','05-素材真实性与使用限制.md','06-检索运行报告.json']

def material(src):
    if src.is_dir():
        if any((src/n).is_symlink() for n in FILES):
            raise ValueError('不读取符号链接')
        rows={n:(src/n).read_bytes() for n in FILES}
    else:
        rows={}
        with ZipFile(src) as z:
            for f in z.infolist():
                key=f.filename.replace(chr(92),'/').split('/')[-1]
                if key not in FILES: continue
                if key in rows or f.file_size>8_000_000:
                    raise ValueError('重复或过大的文件 '+key)
                rows[key]=z.read(f)
    if set(rows)!=set(FILES) or any(not b.decode('utf-8-sig').strip() for b in rows.values()):
        raise ValueError('六件材料不完整或包含空白文件')
    return rows

def corpus(src,picks):
    with ZipFile(src) as z:
        [meta]=[n for n in z.namelist() if n.endswith('01-夜听情感长文/_meta/meta.json')]
        data=json.loads(z.read(meta).decode('utf-8-sig'))
        index={r['id']:r for r in data}
        if len(index)!=len(data): raise ValueError('原稿编号重复')
        if not picks:
            return '\n'.join(k+' '+v['title'] for k,v in index.items())
        if len(picks)!=len(set(picks)) or not 2<=len(picks)<=3:
            raise ValueError('选择两三篇不同的长文原稿')
        parts=['# 07 栏目原稿','用户提供的 V3 原稿，供本次私下对读。区分原作与本题事实，勿搬用情节、引语或署名。']
        for key in picks:
            if key not in index: raise ValueError('未知的长文编号 '+key)
            r=index[key]
            text=z.read(meta[:-len('_meta/meta.json')]+'raw/'+r['file']).decode('utf-8-sig')
            a,b=r['first_paragraph'],r['last_paragraph']
            i=text.index(a); j=text.index(b,i)+len(b)
            lines=[line.strip() for line in text[i:j].splitlines() if line.strip()]
            body='\n\n'.join(re.sub(r'!\[[^\]]*\]\([^)]*\)','',l).replace('**','') for l in lines)
            if 'mp.weixin.qq' in body or '请在原文中收听' in body or not body.strip():
                raise ValueError('请复核原稿边界 '+key)
            parts.append('## '+key+' '+r['title']+'\n\n'+body)
        return '\n\n'.join(parts)+'\n'

def make(src,topic,context,out,v3=None,picks=None):
    rows=material(src)
    r=json.loads(rows[FILES[-1]].decode('utf-8-sig'))
    if not topic.strip() or r.get('topic')!=topic or r.get('status')!='ready_for_writer':
        raise ValueError('选题不符或研读尚未完成')
    if r.get('article_body_generated') is not False or r['retrieval'].get('source')!='local_cli':
        raise ValueError('需要本地检索且未生成正文的交接包')
    ret=r['retrieval']; qs=ret['queries']
    if not isinstance(qs,list) or not qs or any(type(q.get('count'))!=int or q['count']<0 for q in qs):
        raise ValueError('请核对各查询的实际条数')
    raw_total=sum(q['count'] for q in qs)
    if not 0<=ret['selected_count']<=ret['candidates_count']<=raw_total:
        raise ValueError('入选、候选、返回数矛盾')
    if ret['selected_count']!=r['materials']['source_blocks']:
        raise ValueError('入选来源数不一致，补查应另列')
    ctx=context.read_text(encoding='utf-8-sig')
    if any(k not in ctx for k in ['## 读者处境','## 外部参考','## 近期记录','## 仍缺什么']) or '待填' in ctx:
        raise ValueError('请按 CONTEXT.md 补齐 08，确实缺失时说明原因')
    if bool(v3)!=bool(picks): raise ValueError('--v3 和 --ids 需要一起提供')
    texts=corpus(v3,picks) if v3 else '# 07 本轮未附 V3 原稿\n请按已有材料工作，不声称精读原稿。'
    start=START.read_bytes()
    extra={'00-START_HERE.md':start,'07-栏目原稿.md':texts.encode(),'08-外部参考与近期记录.md':ctx.encode()}
    buf=io.BytesIO()
    with ZipFile(buf,'w',compression=ZIP_DEFLATED) as z:
        for name,data in sorted({**rows,**extra}.items()): z.writestr(name,data)
    with out.open('xb') as f: f.write(buf.getvalue())
    return dict(topic=topic,returned=raw_total,candidates=ret['candidates_count'],
                degraded=ret.get('degraded'),ids=picks or [],sha256=sha256(buf.getvalue()).hexdigest())

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='cmd',required=True)
    sub.add_parser('catalog').add_argument('v3',type=Path)
    p=sub.add_parser('build')
    for name,t in [('materials',Path),('topic',str),('context',Path),('out',Path)]:
        p.add_argument(name,type=t)
    p.add_argument('--v3',type=Path)
    p.add_argument('--ids',nargs='+')
    args=ap.parse_args()
    if args.cmd=='catalog': print(corpus(args.v3,None))
    else: print(json.dumps(make(args.materials,args.topic,args.context,args.out,args.v3,args.ids),ensure_ascii=False))
