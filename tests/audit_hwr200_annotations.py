"""Bounded metadata-only HWR200 corpus audit; no image extraction or model training.

The public dataset includes repeated photographs, shared text, and reused
sentences. Do not assign independent splits until writer/document identity and
reuse links have been established. Annotation strings are never published.
"""
import argparse
import collections
import hashlib
import json
import re
import tempfile
import unicodedata
import zipfile
from pathlib import Path

MAX_MEMBERS=100000
MAX_MEMBER=2*1024*1024
MAX_TOTAL=512*1024*1024
SHA256="f0de0bdbaf6fc2676a61fbbf4203743bf28c17941e814b8f3ef663a191ce29e7"

def normalized(text):
    return " ".join(unicodedata.normalize("NFC",text).casefold().split())

def digest(text):
    return hashlib.sha256(normalized(text).encode()).hexdigest()

def reuse_graph(records):
    """Conservative connected components across shared text and source links."""
    parent=list(range(len(records)))
    size=[1]*len(records)
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    def union(a,b):
        a,b=root(a),root(b)
        if a==b:return
        if size[a]<size[b]:a,b=b,a
        parent[b]=a;size[a]+=size[b]
    by_name=collections.defaultdict(list)
    by_text={};by_sentence={};counts=collections.Counter()
    def alias(name):
        return Path(name.replace(chr(92),"/")).stem.casefold()
    for i,r in enumerate(records):
        by_name[alias(r["path"])].append(i)
        for key,table in [(r["text"],by_text)]+[(s,by_sentence) for s in r["sentences"]]:
            if key in table:union(i,table[key])
            else:table[key]=i
    for i,r in enumerate(records):
        for link in r["links"]:
            matches=by_name.get(alias(link),[])
            if not matches:counts["unresolved"]+=1;continue
            counts["resolved_unique" if len(matches)==1 else "resolved_ambiguous"]+=1
            # Join every plausible match rather than declaring a false split.
            for j in matches:union(i,j)
    groups=collections.Counter(root(i) for i in range(len(records)))
    sizes=sorted(groups.values(),reverse=True)
    return {"components":len(sizes),"largest_component":sizes[0] if sizes else 0,
            "largest_component_share":(sizes[0]/len(records)) if sizes else 0,
            "singleton_components":sum(n==1 for n in sizes),
            "source_link_resolution":dict(counts),
            "duplicate_basename_groups":sum(len(v)>1 for v in by_name.values()),
            "scope":"Text/reuse components only; writer and image identity not established."}

def audit(path):
    texts=collections.Counter();sentences=collections.Counter();words=collections.Counter()
    reuse=collections.Counter();schemas=collections.Counter();directories=collections.Counter()
    total=valid=skipped=bad=declared=0
    records=[]
    with zipfile.ZipFile(path) as archive:
        members=archive.infolist()
        if len(members)>MAX_MEMBERS or sum(m.file_size for m in members)>MAX_TOTAL:
            raise ValueError("Annotation archive exceeds audit budget")
        names=set()
        for m in members:
            if m.is_dir():continue
            if m.filename in names:raise ValueError("Duplicate archive member")
            names.add(m.filename)
            if not m.filename.lower().endswith(".json"):skipped+=1;continue
            total+=1
            if m.file_size>MAX_MEMBER:raise ValueError("Annotation exceeds member budget")
            try:
                with archive.open(m) as f:
                    data=f.read(MAX_MEMBER+1)
                if len(data)>MAX_MEMBER:raise ValueError("Expanded member exceeds budget")
                r=json.loads(data)
            except (UnicodeError,json.JSONDecodeError):
                bad+=1;continue
            if not isinstance(r,dict) or not isinstance(r.get("full_text"),str) or not normalized(r["full_text"]):
                bad+=1;continue
            valid+=1
            full=r["full_text"];texts[digest(full)]+=1
            words.update(re.findall(r"[^\W\d_]+|\d+",normalized(full)))
            if isinstance(r.get("words_count"),int) and r["words_count"]>=0:declared+=r["words_count"]
            schemas["+".join(sorted(k for k in r if k in ("sentences","full_text","words_count","reuse_0","reuse_1","start clear sentences","end clear sentences")))]+=1
            directories[str(len(Path(m.filename).parts)-1)]+=1
            seen=set();links=[]
            for group in [r.get("sentences"),r.get("start clear sentences"),r.get("end clear sentences")]+[v.get("sentences") for k,v in r.items() if k.startswith("reuse_") and isinstance(v,dict)]:
                if isinstance(group,list):
                    for sentence in group:
                        value=sentence.get("text") if isinstance(sentence,dict) else sentence
                        if isinstance(value,str) and normalized(value):seen.add(digest(value))
            for key in seen:sentences[key]+=1
            for key,value in r.items():
                if key.startswith("reuse_") and isinstance(value,dict):
                    reuse["links"]+=1
                    if isinstance(value.get("id"),str) and value["id"]:
                        reuse["with_source_id"]+=1;links.append(value["id"])
                    else:reuse["missing_source_id"]+=1
            records.append(dict(path=m.filename,text=digest(full),sentences=seen,links=links))
    return {"scope":"Annotation-only. Counts are not image counts, authors, independent samples or recognition scores.",
            "json_members":total,"valid_text_records":valid,"unrecognized_json_records":bad,"other_members":skipped,
            "unique_normalized_texts":len(texts),"exact_text_copies":sum(n-1 for n in texts.values()),
            "unique_word_types":len(words),"word_occurrences_in_annotations":sum(words.values()),
            "declared_words":declared,"unique_sentence_hashes":len(sentences),
            "sentence_hashes_in_multiple_records":sum(n>1 for n in sentences.values()),
            "reuse_links":dict(reuse),"known_schema_counts":dict(schemas),"path_depth_counts":dict(directories),
            "reuse_graph":reuse_graph(records),"writer_mapping_verified":False,"eligible_for_independent_split":False}

def selftest():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"a.zip"
        row={"full_text":"Мама мыла раму","words_count":3,"sentences":[{"text":"Мама мыла раму"}]}
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("a.json",json.dumps(row));z.writestr("b.json",json.dumps(dict(row,full_text=" МАМА  мыла раму ")))
            z.writestr("c.json",json.dumps({"full_text":"Новый текст","reuse_0":{"id":"a","sentences":row["sentences"]}}))
            z.writestr("bad.json","not JSON");z.writestr("ignore.txt","x")
        r=audit(path)
        assert r["valid_text_records"]==3 and r["unique_normalized_texts"]==2 and r["exact_text_copies"]==1
        assert r["unique_word_types"]==5 and r["word_occurrences_in_annotations"]==8
        assert r["sentence_hashes_in_multiple_records"]==1 and r["reuse_links"]["with_source_id"]==1
        assert r["unrecognized_json_records"]==1 and r["other_members"]==1
        assert r["reuse_graph"]["components"]==1 and r["reuse_graph"]["largest_component"]==3
        assert r["reuse_graph"]["source_link_resolution"]["resolved_unique"]==1
        fixture=[dict(path="one/a.json",text="t1",sentences={"s1"},links=[]),dict(path="two/a.json",text="t2",sentences=set(),links=[]),dict(path="c.json",text="t3",sentences={"s2"},links=["a","unknown"]),dict(path="d.json",text="t4",sentences={"s2"},links=[]),dict(path="e.json",text="t5",sentences=set(),links=[])]
        g=reuse_graph(fixture)
        assert g["components"]==2 and g["largest_component"]==4 and g["singleton_components"]==1
        assert g["source_link_resolution"]=={"resolved_ambiguous":1,"unresolved":1}
        assert reuse_graph(list(reversed(fixture)))==g
        assert not r["eligible_for_independent_split"] and "Мама" not in json.dumps(r,ensure_ascii=False)
        with zipfile.ZipFile(path,"w") as z:z.writestr("huge.json"," "* (MAX_MEMBER+1))
        try:audit(path)
        except ValueError:pass
        else:raise AssertionError("Oversized annotation accepted")
    print("PASS: bounded annotation audit, repeated text/reuse detection and aggregate-only output")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--archive",type=Path);p.add_argument("--output",type=Path);p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.archive or not a.output:p.error("Archive and output required")
        if a.archive.stat().st_size>16*1024*1024:raise ValueError("Compressed archive exceeds budget")
        if hashlib.sha256(a.archive.read_bytes()).hexdigest()!=SHA256:raise ValueError("Unexpected annotation SHA-256")
        report=audit(a.archive)
        a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print("HWR200_ANNOTATION_AUDIT",json.dumps(report,ensure_ascii=False))
