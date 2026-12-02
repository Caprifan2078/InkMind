#!/usr/bin/env python3
"""Paired, all-sample report. Oracle is diagnostic only."""
import json,sys,statistics
from collections import defaultdict
from pathlib import Path
out=Path(sys.argv[1]);rows=[]
for line in (out/"human-log.txt").read_text(encoding="utf-8").splitlines():
    if "RESULT {" in line:rows.append(json.loads(line.split("RESULT ",1)[1]))
manifest=json.loads((out/"corpus-manifest.json").read_text())
modes=tuple(manifest.get("modes",["direct","editor-page","editor-lines","editor-single","editor-smart"]))
count=manifest["ru"]["samples"]+manifest["en"]["samples"]+manifest["composed_layout"]["samples"]
assert len(rows)==len({(r["id"],r["mode"]) for r in rows})==count*len(modes),"duplicate or incomplete results"
index=json.loads((out/"sample-index.json").read_text())
expected={r["id"]:r for r in index}
assert len(expected)==len(index)==count,"invalid sample index"
assert {(r["id"],r["mode"]) for r in rows}=={(i,m) for i in expected for m in modes},"sample coverage mismatch"
for r in rows:
    for key in ("language","writer","kind","cohort","expected_lines"):
        assert r[key]==expected[r["id"]][key],"sample metadata mismatch: "+key
    for key in ("char_errors","word_errors","chars","words","ms","lines","failed_lines"):
        assert type(r[key]) is int and r[key]>=0,"invalid metric: "+key
    assert r["words"]==expected[r["id"]]["reference_words"],"reference word count mismatch"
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
    s["line_count_exact_rate"]=sum(r["lines"]==r["expected_lines"] for r in g)/len(g)
    return s
summary={}
for (lang,mode),g in groups.items():
    # Never pool composed pages into the original single-line accuracy.
    original=[r for r in g if r["cohort"]!="composed_layout"]
    summary.setdefault(lang,{})[mode]=stats(original)
cohorts={}
for (lang,mode),g in groups.items():
    for cohort in sorted({r["cohort"] for r in g}):
        sub=[r for r in g if r["cohort"]==cohort]
        cohorts.setdefault(lang,{}).setdefault(cohort,{})[mode]=stats(sub)
paired={}
for lang in summary:
    paired[lang]={}
    for mode in modes[1:]:
        deltas=[g[mode]["char_errors"]-g["direct"]["char_errors"] for (l,_),g in pairs.items() if l==lang and g["direct"]["cohort"]!="composed_layout"]
        paired[lang][mode]={"improved":sum(d<0 for d in deltas),"worse":sum(d>0 for d in deltas),"unchanged":sum(d==0 for d in deltas),"net_char_errors":sum(deltas)}
# Protect the validated single-line path on the previous corpus. A small
# tolerance accommodates minor SDK variation; experimental smart is reported,
# not promoted automatically based on this regression set.
gates={}
for lang in summary:
    base=cohorts[lang]["regression"]["direct"]
    actual=cohorts[lang]["regression"]["editor-single"]
    gates[lang]={"passed":actual["CER"]<=base["CER"]+.005 and actual["failed"]<=base["failed"],"max_CER":base["CER"]+.005,"actual_CER":actual["CER"]}
coverage={}
for lang,key in (("ru","ru"),("en-US","en")):
    coverage[lang]={"words_per_mode":summary[lang]["direct"]["words"],"lexical_words_original":manifest[key]["reference_lexical_words"],"goal_met":manifest[key]["target_met"]}
    assert coverage[lang]["words_per_mode"]==manifest[key]["reference_word_tokens"],"word coverage mismatch"
if manifest.get("scale_run"):assert coverage["en-US"]["goal_met"],"English 10k goal not met"
result={"corpus":manifest,"results":summary,"cohorts":cohorts,"paired_vs_direct":paired,"quality_gates":gates,"coverage":coverage}
(out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
(out/"samples-metrics.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
print(json.dumps(result,ensure_ascii=False,indent=2))
assert all(g["passed"] for g in gates.values()),"single-line quality regression"
