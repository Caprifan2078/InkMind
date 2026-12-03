"""Independent lexical prior on already-produced ML Kit candidates.

No new words are generated. No corpus-derived dictionary is fitted. The fixed
grid is chosen only on validation groups, then measured on disjoint groups.
This reused nine-word Russian pilot is exploratory, not a 95% quality claim.
"""
import argparse
import collections
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from ink_benchmark import load, prediction_words
from ink_training_integrity import deduplicate

VARIANTS=("denseGeometry","localWritingArea")
RULES=(("baseline",0.,0.,0),("votes",0.,.20,2),
       ("rank",0.,.30,1),("lexical_025",.25,.25,2),
       ("lexical_050",.50,.35,2),("lexical_100",1.,.50,2),
       ("lexical_unknown",.75,.50,1))
def single_word(text):
    s=unicodedata.normalize("NFC",str(text)).strip().casefold()
    return s if re.fullmatch(r"[а-яё]{2,40}",s) else None

def lists(record):
    result=[]
    variants=record.get("variants",{})
    for p in (record,*(variants.get(k,{}) for k in VARIANTS)):
        if not isinstance(p,dict) or "error" in p or not isinstance(p.get("prediction"),str):continue
        raw=p["prediction"]
        values=p.get("candidates",[])
        if not isinstance(values,list):values=[]
        unique=[];seen=set()
        for v in [raw,*values[:5]]:
            if not isinstance(v,str):continue
            key=single_word(v)
            if not key or key in seen:continue
            seen.add(key);unique.append((key,v))
            if len(unique)==5:break
        if unique:result.append(unique)
    return result

def propose(record,rule,freq):
    baseline=record.get("prediction","")
    if not isinstance(baseline,str) or "error" in record:return ""
    name,weight,margin,min_support=rule
    if name=="baseline":return baseline
    base=single_word(baseline)
    if base is None:return baseline
    passes=lists(record)
    if len(passes)<2:return baseline
    votes=collections.Counter();support=collections.Counter();rank=collections.Counter();raw={}
    for items in passes:
        for i,(key,value) in enumerate(items):
            raw.setdefault(key,value);support[key]+=1;rank[key]+=1/(i+1)
            if i==0:votes[key]+=1
    if base not in rank:return baseline
    if name=="lexical_unknown" and freq(base)>=2.:return baseline
    def value(key):
        if name=="votes":return float(votes[key])
        # Lexical prior is independent of test labels; never synthesize a word.
        return rank[key]+weight*max(-3.,min(3.,freq(key)-freq(base)))
    choices=[k for k in rank if k!=base and support[k]>=min_support]
    if not choices:return baseline
    best=max(choices,key=lambda k:(value(k),votes[k],support[k],k))
    if value(best)<=value(base)+margin:return baseline
    return raw[best]

def measure(rows,preds,rule,freq):
    c=collections.Counter()
    for r in rows:
        rec=preds.get(r["id"],{})
        base=rec.get("prediction","") if "error" not in rec else ""
        if not isinstance(base,str):base=""
        out=propose(rec,rule,freq)
        truth=prediction_words(r["text"])
        a=prediction_words(base)==truth;b=prediction_words(out)==truth
        union={key for p in lists(rec) for key,_ in p}
        c["samples"]+=1;c["baseline_correct"]+=a;c["correct"]+=b
        c["fixed"]+=not a and b;c["harmed"]+=a and not b;c["changed"]+=out!=base
        c["candidate_union_oracle"]+=len(truth)==1 and truth[0] in union
        c["missing"]+=not bool(base.strip())
    n=c["samples"]
    if not n:raise ValueError("Empty split")
    return dict(c,accuracy=c["correct"]/n,baseline_accuracy=c["baseline_correct"]/n,oracle_rate=c["candidate_union_oracle"]/n)

def experiment(rows,preds,field,freq):
    key=lambda r:r[field] if field=="writer_id" else " ".join(prediction_words(r["text"]))
    groups=sorted({key(r) for r in rows},key=lambda k:hashlib.sha256(("lexical-prior-v1:"+field+":"+k).encode()).hexdigest())
    if len(groups)<5:raise ValueError("Not enough independent groups")
    n=max(1,len(groups)//3);val=set(groups[:n]);test=set(groups[n:])
    a=[r for r in rows if key(r) in val];b=[r for r in rows if key(r) in test]
    results=[dict(rule=rule[0],metrics=measure(a,preds,rule,freq)) for rule in RULES]
    # Require positive validation gain without harming a correct result.
    qualified=[i for i,x in enumerate(results) if x["metrics"]["fixed"]>0 and x["metrics"]["harmed"]==0]
    best=max(qualified,key=lambda i:(results[i]["metrics"]["correct"],-results[i]["metrics"]["changed"],-i)) if qualified else 0
    return dict(partition=field,validation_groups=len(val),test_groups=len(test),validation=results,
                selected_rule=RULES[best][0],test=measure(b,preds,RULES[best],freq),
                baseline=measure(b,preds,RULES[0],freq))

def selftest():
    freq=lambda s:5. if s=="слово" else 0.
    r={"prediction":"слово","candidates":["слово","слово"],"variants":{"denseGeometry":{"prediction":"слово"},"localWritingArea":{"prediction":"слово"}}}
    assert propose(r,RULES[-1],freq)=="слово"
    bad={"prediction":"славо","candidates":["славо","слово"],"variants":{"denseGeometry":{"prediction":"слово"},"localWritingArea":{"prediction":"слово"}}}
    assert propose(bad,RULES[1],freq)=="слово"
    assert propose({"prediction":"150","variants":bad["variants"]},RULES[-1],freq)=="150"
    assert propose({"prediction":"не меняй","variants":bad["variants"]},RULES[-1],freq)=="не меняй"
    assert propose({"prediction":"славо","error":"timeout"},RULES[-1],freq)==""
    assert propose({"prediction":"славо"},RULES[-1],freq)=="славо"
    rows=[dict(id="x",text="слово"),dict(id="y",text="слово")]
    m=measure(rows,{"x":bad},RULES[1],freq)
    assert m["samples"]==2 and m["correct"]==1 and m["missing"]==1 and m["fixed"]==1
    assert m["candidate_union_oracle"]==1
    print("PASS: fixed candidate-only rules, numbers, multiword text, missing output and oracle denominators")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true");p.add_argument("--corpus");p.add_argument("--predictions");p.add_argument("--output")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.corpus or not a.predictions or not a.output:p.error("Corpus, predictions, output required")
    from wordfreq import zipf_frequency
    from functools import lru_cache
    @lru_cache(maxsize=16384)
    def freq(text):return zipf_frequency(text,"ru")
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")=="ru"])
    preds=load(a.predictions)
    report=dict(scope="Exploratory reused nine-word corpus; candidate-only lexical prior; no production deployment; test labels never used for rule selection",
                lexical_source="wordfreq 3.1.1, Robyn Speer; Apache-2.0 code, CC BY-SA 4.0 frequency data, https://github.com/rspeer/wordfreq/blob/master/NOTICE.md",
                samples=len(rows),integrity=integrity,writer_holdout=experiment(rows,preds,"writer_id",freq),
                word_holdout=experiment(rows,preds,"text",freq))
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
