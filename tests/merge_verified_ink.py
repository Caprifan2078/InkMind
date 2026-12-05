"""Merge manually verified InkMind JSONL exports locally; never upload samples."""
import argparse
import collections
import json
import os
import re
import tempfile
from pathlib import Path
from ink_benchmark import validate, words
from ink_training_integrity import geometry_key

MAX_BYTES=64*1024*1024
MAX_LINE=8*1024*1024
MAX_ROWS=20000
MAX_POINTS=2000000
FIELDS=("id","text","language","style","kind","writer_id","source","license","sample_unit","stroke_boundaries","width","height","strokes")

def read_export(path):
    if path.stat().st_size>MAX_BYTES:raise ValueError("Export exceeds size limit")
    with path.open("rb") as f:
        line_no=0
        while True:
            line=f.readline(MAX_LINE+1)
            if not line:break
            line_no+=1
            if len(line)>MAX_LINE:raise ValueError("JSONL line exceeds limit")
            if not line.strip():continue
            try:
                raw=json.loads(line.decode("utf-8"))
                row={k:raw[k] for k in FIELDS}
                if row["source"]!="InkMind: manually verified real digital ink" or row["license"]!="Private sample; no redistribution permission" or row["kind"]!="human" or row["sample_unit"]!="verified_line" or row["stroke_boundaries"]!="recorded":
                    raise ValueError("Not a verified private InkMind sample")
                if not isinstance(row["id"],str) or not 1<=len(row["id"])<=128 or not re.fullmatch(r"[a-zA-Z0-9_-]+",row["id"]):raise ValueError("Invalid sample ID")
                if not isinstance(row["writer_id"],str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",row["writer_id"]):raise ValueError("Invalid writer code")
                if not isinstance(row["text"],str) or not 1<=len(row["text"])<=4000 or any(c in row["text"] for c in "\r\n"):raise ValueError("Invalid reference")
                if not 8<=row["width"]<=1000000 or not 8<=row["height"]<=1000000:raise ValueError("Invalid dimensions")
                if len(row["strokes"])>20000 or sum(map(len,row["strokes"]))>100000:raise ValueError("Stroke limit")
                validate({row["id"]:row})
                if any(not (0<=x<=row["width"] and 0<=y<=row["height"] and t<=9007199254740991) for st in row["strokes"] for x,y,t in st):raise ValueError("Point outside bounds")
                yield row
            except (KeyError,TypeError,ValueError,AssertionError,OverflowError) as e:
                raise ValueError(f"Invalid record on line {line_no}") from None

def merge(paths):
    by_id={}; total=points=repeated=0
    for path in paths:
        for row in read_export(path):
            total+=1;points+=sum(map(len,row["strokes"]))
            if total>MAX_ROWS or points>MAX_POINTS:raise ValueError("Combined corpus exceeds local budget")
            old=by_id.get(row["id"])
            if old is not None:
                if old!=row:raise ValueError("Conflicting sample IDs; no output written")
                repeated+=1;continue
            by_id[row["id"]]=row
    groups=collections.defaultdict(list)
    for row in by_id.values():groups[geometry_key(row)].append(row)
    retained=[];duplicates=ambiguous=0
    for group in groups.values():
        # Exact transcription, language and writer must agree. Do not silently
        # fold case or punctuation for a private full-transcription corpus.
        identity={(r["writer_id"],r["language"],r["text"]) for r in group}
        if len(identity)>1:ambiguous+=len(group);continue
        retained.append(min(group,key=lambda r:r["id"]))
        duplicates+=len(group)-1
    retained.sort(key=lambda r:r["id"])
    report={"input_records":total,"identical_id_copies":repeated,"duplicate_geometry":duplicates,
            "ambiguous_geometry":ambiguous,"retained":len(retained),"languages":{}}
    assert total==repeated+duplicates+ambiguous+len(retained)
    for lang in ("ru","en"):
        subset=[r for r in retained if r["language"]==lang]
        tokens=[w for r in subset for w in words(r["text"],lang)]
        writers=collections.Counter(r["writer_id"] for r in subset)
        styles=collections.Counter(r["style"] for r in subset)
        lengths=[len(words(r["text"],lang)) for r in subset]
        texts=collections.Counter(" ".join(words(r["text"],lang)) for r in subset)
        report["languages"][lang]={"samples":len(subset),"words":len(tokens),"unique_words":len(set(tokens)),
                                   "writers":len(writers),"samples_per_writer":dict(sorted(writers.items())),
                                   "styles":dict(sorted(styles.items())),
                                   "connected_lines":sum(n>=2 for n in lengths),
                                   "unique_normalized_lines":len(texts),
                                   "most_common_line_count":max(texts.values(),default=0),
                                   "largest_writer_share":max(writers.values(),default=0)/len(subset) if subset else None}
        # These are descriptive corpus statistics, not a held-out test or accuracy claim.
    return retained,report

def write_new(path,rows):
    # Exclusive publication: never overwrite a source or existing corpus.
    if path.exists():raise FileExistsError("Output already exists")
    fd,tmp=tempfile.mkstemp(prefix=".inkmind-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            for r in rows:f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
        os.link(tmp,path)
    finally:
        os.unlink(tmp)

def selftest():
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d); a=folder/"a.jsonl"; b=folder/"b.jsonl"; out=folder/"out.jsonl"
        def row(id,dx,writer="w1",text="мама",lang="ru",t=10):
            return dict(id=id,text=text,language=lang,style="unknown",kind="human",writer_id=writer,
                source="InkMind: manually verified real digital ink",license="Private sample; no redistribution permission",
                sample_unit="verified_line",stroke_boundaries="recorded",width=100,height=100,
                strokes=[[[4,4,0],[4+dx,24,t]]])
        def save(path,rows):path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
        x=row("a",10);save(a,[x,row("b",20),row("c",30)])
        save(b,[x,row("d",10,t=80),row("e",20,writer="w2"),row("f",30,text="Мама"),row("g",40,lang="en",text="hello")])
        rows,report=merge([a,b])
        assert [r["id"] for r in rows]==["a","g"]
        assert report["input_records"]==8 and report["identical_id_copies"]==1 and report["duplicate_geometry"]==1 and report["ambiguous_geometry"]==4
        assert report["languages"]["ru"]["words"]==1 and report["languages"]["en"]["writers"]==1
        assert report["languages"]["ru"]["connected_lines"]==0 and report["languages"]["ru"]["largest_writer_share"]==1
        assert report["languages"]["ru"]["samples_per_writer"]=={"w1":1}
        assert report["languages"]["ru"]["styles"]=={"unknown":1}
        save(b,[row("h",11,text="новая строка"),row("i",12,text="новая строка",writer="w2"),row("j",13,text="другая строка",writer="w2")])
        _,diversity=merge([b]);d=diversity["languages"]["ru"]
        assert d["connected_lines"]==3 and d["unique_normalized_lines"]==2 and d["most_common_line_count"]==2
        assert d["largest_writer_share"]==2/3 and d["samples_per_writer"]=={"w1":1,"w2":2}
        assert diversity["languages"]["en"]["largest_writer_share"] is None
        save(b,[x,row("d",10,t=80),row("e",20,writer="w2"),row("f",30,text="Мама"),row("g",40,lang="en",text="hello")])
        assert merge([b,a])==(rows,report)
        write_new(out,rows)
        assert list(read_export(out))==rows
        try:write_new(out,[])
        except FileExistsError:pass
        else:raise AssertionError("Overwrite")
        save(b,[dict(x,text="рама")])
        try:merge([a,b])
        except ValueError:pass
        else:raise AssertionError("ID collision")
        for bad in [dict(x,kind="synthetic"),dict(x,writer_id="name with spaces"),dict(x,strokes=[[[4,4,0],[1000,4,1]]]),dict(x,stroke_boundaries="inferred")]:
            save(b,[bad])
            try:merge([b])
            except ValueError:pass
            else:raise AssertionError("Invalid sample accepted")
        print("PASS: verified local corpus merge, collision isolation and exclusive output")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs",nargs="*",type=Path);p.add_argument("--output",type=Path);p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.inputs or not a.output:p.error("Supply local JSONL inputs and a new output file")
        rows,report=merge(a.inputs)
        if not rows:raise SystemExit("No usable verified samples; no output written")
        write_new(a.output,rows)
        print(json.dumps(report,ensure_ascii=False,indent=2))
