#!/usr/bin/env python3
"""Paired, all-sample report. Oracle is diagnostic only."""
import json,sys,statistics
from collections import defaultdict
from pathlib import Path
out=Path(sys.argv[1]);rows=[]
for line in (out/"human-log.txt").read_text(encoding="utf-8").splitlines():
    if "RESULT {" in line:rows.append(json.loads(line.split("RESULT ",1)[1]))
manifest=json.loads((out/"corpus-manifest.json").read_text())
modes=("direct","editor-page","editor-lines","editor-single")
count=manifest["ru"]["samples"]+manifest["en"]["samples"]
assert len(rows)==len({(r["id"],r["mode"]) for r in rows})==count*len(modes),"duplicate or incomplete results"
groups=defaultdict(list);pairs=defaultdict(dict)
for r in rows:
    assert r["mode"] in modes
    groups[r["language"],r["mode"]].append(r);pairs[r["language"],r["id"]][r["mode"]]=r
assert all(set(g)==set(modes) for g in pairs.values()),"missing paired mode"
def stats(g):
    s={"samples":len(g),"writers":len({r["writer"] for r in g}),"failed":sum(not r["ok"] for r in g),"exact":sum(r["exact"] for r in g),"char_errors":sum(r["char_errors"] for r in g),"chars":sum(r["chars"] for r in g),"word_errors":sum(r["word_errors"] for r in g),"words":sum(r["words"] for r in g),"median_ms":statistics.median(r["ms"] for r in g),"p95_ms":sorted(r["ms"] for r in g)[int((len(g)-1)*.95)],"split_samples":sum(r["lines"]>1 for r in g)}
    s["CER"]=s["char_errors"]/max(1,s["chars"]);s["WER"]=s["word_errors"]/max(1,s["words"]);s["exact_rate"]=s["exact"]/s["samples"];s["casefold_CER"]=sum(r["casefold_char_errors"] for r in g)/max(1,s["chars"])
    oracle=[r for r in g if "oracle_char_errors" in r]
    if oracle:s["oracle_single_line"]={"samples":len(oracle),"CER":sum(r["oracle_char_errors"] for r in oracle)/max(1,sum(r["chars"] for r in oracle)),"exact_rate":sum(r["oracle_exact"] for r in oracle)/len(oracle)}
    by_writer=defaultdict(list)
    for r in g:by_writer[r["writer"]].append(r)
    writer_cers=[sum(r["char_errors"] for r in w)/max(1,sum(r["chars"] for r in w)) for w in by_writer.values()]
    s["macro_writer_CER"]=statistics.mean(writer_cers)
    return s
summary={}
for (lang,mode),g in groups.items():
    summary.setdefault(lang,{})[mode]=stats(g)
paired={}
for lang in summary:
    paired[lang]={}
    for mode in modes[1:]:
        deltas=[g[mode]["char_errors"]-g["direct"]["char_errors"] for (l,_),g in pairs.items() if l==lang]
        paired[lang][mode]={"improved":sum(d<0 for d in deltas),"worse":sum(d>0 for d in deltas),"unchanged":sum(d==0 for d in deltas),"net_char_errors":sum(deltas)}
result={"corpus":manifest,"results":summary,"paired_vs_direct":paired}
(out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
(out/"samples-metrics.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
print(json.dumps(result,ensure_ascii=False,indent=2))
