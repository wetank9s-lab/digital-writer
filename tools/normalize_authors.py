#!/usr/bin/env python3
"""Build a non-destructive attribution sidecar from the v1 manifest."""
import argparse
import collections
import csv
import json
import re
import unicodedata
import zipfile
from pathlib import Path

# Explicit normalization proposals. Neither aliases nor metadata verify authorship.
ALIASES = {
    "马克奥勒留": "马可·奥勒留",
    "马克·奥勒留": "马可·奥勒留",
    "马可奥勒留": "马可·奥勒留",
}
COUNTRIES = {"古罗马","古希腊","中国","英国","美国","法国","德国","俄国","俄罗斯","苏联",
             "奥地利","日本","韩国","印度","西班牙","意大利","加拿大","葡萄牙","挪威","丹麦",
             "瑞典","瑞士","爱尔兰","波兰","捷克","荷兰","比利时"}
UNKNOWN = {"","未标注","未知","不详","出处不详","佚名","匿名","无名氏","来自","网络","网络摘录","网文"}
SOURCE = re.compile(r"网易云|网抑云|评论区|热评|摘自京剧")
PUBLISHER = {"创美工厂出品":"创美工厂", "著外图凌零出品":"外图凌零"}

def normalize(raw):
    raw=raw or ""
    s=unicodedata.normalize("NFKC",raw).strip()
    s=re.sub(r"^[\s_|*\-—–﹣]+|[\s_|*\-—–﹣]+$", "", s)
    s=re.sub(r"^[Bb][Yy]\s*","",s) if re.match(r"^[Bb][Yy]\s*[\u3400-\u9fff]",s) else s
    s=s.replace("．","·")
    if re.search(r"[\u3400-\u9fff]\.[\u3400-\u9fff]",s):
        s=re.sub(r"(?<=[\u3400-\u9fff])\.(?=[\u3400-\u9fff])","·",s)
    s=re.sub(r"(?<=[\u3400-\u9fff])\.$","",s).strip()
    countries=[]
    for c in COUNTRIES:
        pat=r"\["+re.escape(c)+r"\]"
        if re.search(pat,s):
            countries.append(c)
            s=re.sub(pat,"",s).strip()
    publisher=""
    for suffix,label in PUBLISHER.items():
        if s.endswith(suffix):
            publisher=label
            s=s[:-len(suffix)].rstrip(" /◇")
            break
    s=s.strip()
    channel=""
    if s in UNKNOWN:
        kind="unknown"
        name=""
    elif SOURCE.search(s):
        kind="source_label"
        channel=s
        name=""
        # Explicit handles can be retained as a candidate, even without a name.
        m=re.search(r"@\s*([^\s,，。；;]+)",s)
        if m:
            name="@"+m.group(1)
            kind="handle_candidate"
    elif s.startswith("@"):
        kind="handle_candidate"
        name=s
    elif re.search(r"[|/◇《》«»。！？；，：\[\]]|出品|以上\d+条|^摘自|^来自|发言",s) or len(s)>22:
        kind="ambiguous"
        name=""
        channel=s
    else:
        kind="person_or_org_candidate"
        name=ALIASES.get(s,s)
    return {"author_raw":raw,"author_normalized":name,"attribution_kind":kind,
            "country_labels":sorted(countries),"publisher_label":publisher,"source_label":channel,
            "changed":raw!=name,"attribution_status":"unverified"}

def load_manifest(source):
    if source.is_dir():
        raw=(source/"metadata"/"manifest.jsonl").read_bytes()
    else:
        with zipfile.ZipFile(source) as z:
            raw=z.read("metadata/manifest.jsonl")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]

def group_status(rows):
    attrs=[normalize(x.get("author_claimed")) for x in rows]
    names=sorted({a["author_normalized"] for a in attrs if a["author_normalized"]})
    missing=any(not a["author_normalized"] for a in attrs)
    works=sorted({unicodedata.normalize("NFKC", x.get("work_claimed") or "").strip().strip("《》")
                  for x in rows if x.get("work_claimed")})
    old_conflict=any("attribution_conflict" in (r.get("flags") or []) for r in rows)
    if len(names)>1:
        state="multiple_author_candidates"
    elif len(works)>1:
        state="multiple_work_candidates"
    elif old_conflict and names and missing:
        state="partial_attribution"
    elif old_conflict:
        state="raw_attribution_difference"
    else:
        state="single_or_unknown"
    return names,works,state

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path,help="v1 ZIP or checked-out repository root")
    p.add_argument("--out",type=Path,default=Path("attribution-overlay"))
    a=p.parse_args()
    data=load_manifest(a.source)
    entries=[r for r in data if r.get("body_sha256")]
    reps=[r for r in entries if r.get("is_representative")]
    assert len({r["id"] for r in reps})==len(reps)
    groups=collections.defaultdict(list)
    for r in entries:
        groups[r["body_sha256"]].append(r)
    a.out.mkdir(parents=True,exist_ok=True)
    cnt=collections.Counter()
    author_counts=collections.Counter(r.get("author_claimed") or "" for r in reps)
    with (a.out/"author-map.tsv").open("w",encoding="utf-8-sig",newline="") as f:
        columns=["author_raw","author_normalized","attribution_kind","country_labels","publisher_label","source_label","changed","attribution_status","representative_count"]
        writer=csv.DictWriter(f,fieldnames=columns,delimiter="\t")
        writer.writeheader()
        for name,n in author_counts.most_common():
            row=normalize(name)
            row["country_labels"]="、".join(row["country_labels"])
            writer.writerow(dict(row,representative_count=n))
    with (a.out/"attribution-overlay.jsonl").open("w",encoding="utf8") as f:
        for r in reps:
            attr=normalize(r["author_claimed"])
            names,works,state=group_status(groups[r["body_sha256"]])
            # Do not promote a candidate from duplicates into the representative automatically.
            # Retain the original unknown assignment and flag for review.
            rec=dict(id=r["id"],output_file=r["output_file"],body_sha256=r["body_sha256"],
                     source_collection=r["source_collection"],source_start_line=r["source_start_line"],
                     source_end_line=r["source_end_line"],type=r["type"],
                     work_raw=r["work_claimed"], flags=r["flags"], **attr,
                     candidate_authors=names,candidate_works=works,group_state=state)
            cnt["representatives"]+=1
            cnt["normalized_author_changed"]+=bool(attr["author_raw"] and attr["changed"])
            cnt[attr["attribution_kind"]]+=1
            if "attribution_conflict" in r["flags"]:
                cnt["previous_conflict_groups"]+=1
                cnt["previous_conflict_"+state]+=1
            f.write(json.dumps(rec,ensure_ascii=False)+"\n")
    (a.out/"normalization-summary.json").write_text(json.dumps(dict(cnt),ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(dict(cnt),ensure_ascii=False,indent=2))

if __name__=="__main__":
    assert normalize("［古罗马］马可．奥勒留◇创美工厂出品")["author_normalized"]=="马可·奥勒留"
    assert normalize("| 迟子建")["author_normalized"]=="迟子建"
    assert normalize("_ 迟子建")["author_normalized"]=="迟子建"
    assert normalize("网易云音乐热评")["author_normalized"]==""
    assert normalize("列夫·托尔斯泰［俄国］")["country_labels"]==["俄国"]
    main()
