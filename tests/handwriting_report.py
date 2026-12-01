#!/usr/bin/env python3
import json,sys,statistics
from collections import defaultdict
from pathlib import Path
out=Path(sys.argv[1]);rows=[]
for line in (out/"human-log.txt").read_text(encoding="utf-8").splitlines():
    if "RESULT {" in line:rows.append(json.loads(line.split("RESULT ",1)[1]))
manifest=json.loads((out/"corpus-manifest.json").read_text())
assert len(rows)==len({r["id"] for r in rows}),"duplicated results"
assert len(rows)==manifest["ru"]["samples"]+manifest["en"]["samples"],"incomplete benchmark"
groups=defaultdict(list)
for r in rows:groups[r["language"]].append(r)
summary={}
for lang,g in groups.items():
    summary[lang]={"samples":len(g),"writers":len({r["writer"] for r in g}),"failed":sum(not r["ok"] for r in g),"exact":sum(r["exact"] for r in g),"char_errors":sum(r["char_errors"] for r in g),"chars":sum(r["chars"] for r in g),"word_errors":sum(r["word_errors"] for r in g),"words":sum(r["words"] for r in g),"median_ms":statistics.median(r["ms"] for r in g)}
    s=summary[lang];s["CER"]=s["char_errors"]/max(1,s["chars"]);s["WER"]=s["word_errors"]/max(1,s["words"]);s["exact_rate"]=s["exact"]/s["samples"]
(out/"summary.json").write_text(json.dumps({"corpus":manifest,"results":summary},ensure_ascii=False,indent=2))
(out/"samples-metrics.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
print(json.dumps({"corpus":manifest,"results":summary},ensure_ascii=False,indent=2))
