"""Learn repeated ML Kit confusions from verified references, research only.

Never deploy this nine-word pilot's rules as universal spelling correction.
A correctly written name or uncommon word can look like a learned error.
"""
import argparse
import collections
import json
import re
import unicodedata
from pathlib import Path
from ink_benchmark import load
from ink_training_integrity import deduplicate

def norm(s):
    return unicodedata.normalize("NFC",s).casefold().strip()

def tokens(s):
    return re.findall(r"[^\W\d_]+|\d+",norm(s))

def edit(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):
            q.append(min(q[-1]+1,p[j]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]

def learn(rows):
    stats=collections.defaultdict(collections.Counter)
    authors=collections.defaultdict(set)
    for r in rows:
        x=norm(r["prediction"]);y=norm(r["text"])
        stats[x][y]+=1
        authors[x,y].add(r["writer_id"])
    out={}
    for x,c in stats.items():
        y,n=c.most_common(1)[0]
        if (x!=y and len(tokens(x))==1 and len(tokens(y))==1
                and len(authors[x,y])>=3 and n==sum(c.values()) and edit(x,y)<=2):
            out[x]=y
    return out

def evaluate(rows,group):
    before=after=fix=harm=changes=0
    rules=collections.Counter()
    folds=[]
    key=lambda r: " ".join(tokens(r["text"])) if group=="text" else r[group]
    for g in sorted(set(key(r) for r in rows)):
        train=[r for r in rows if key(r)!=g]
        test=[r for r in rows if key(r)==g]
        model=learn(train)
        b=a=0
        for r in test:
            x=norm(r["prediction"]);y=norm(r["text"]);z=model.get(x,x)
            old=tokens(x)==tokens(y);new=tokens(z)==tokens(y)
            b+=old;a+=new;fix+=not old and new;harm+=old and not new;changes+=z!=x
            if z!=x:rules[(x,z)]+=1
        before+=b;after+=a
        folds.append(dict(group=g,total=len(test),before=b,after=a))
    return dict(group=group,total=len(rows),before=before,after=after,fixed=fix,harmed=harm,
                changed=changes,accuracy_before=before/len(rows),accuracy_after=after/len(rows),
                rules=[[*k,v] for k,v in rules.items()],folds=folds)

def prepare(source,preds):
    if preds.keys()-source.keys():raise ValueError("Unknown prediction ID")
    human=[dict(r,id=k) for k,r in source.items() if r["kind"]=="human" and r.get("language","ru")=="ru"]
    unique,integrity=deduplicate(human)
    rows=[]
    for r in unique:
        p=preds.get(r["id"],{})
        if "error" not in p and isinstance(p.get("prediction"),str):
            rows.append(dict(text=r["text"],writer_id=r["writer_id"],prediction=p["prediction"]))
    integrity["missing_or_failed_predictions"]=len(unique)-len(rows)
    return rows,integrity

def selftest():
    rows=[dict(text=t,writer_id=str(i),prediction="рама") for i,t in enumerate(("Мама","мама","МАМА","мама!"))]
    report=evaluate(rows,"text")
    assert len(report["folds"])==1 and report["fixed"]==0
    assert len(evaluate(rows,"writer_id")["folds"])==4
    def sample(i,writer,text,offset=0):
        return dict(id=i,kind="human",writer_id=writer,text=text,language="ru",strokes=[[[offset,0,0],[offset+10,20,3]]])
    a=sample("a","w","мама")
    b=sample("b","w","мама",20)
    p={"a":{"prediction":"рама"},"b":{"prediction":"рама"}}
    kept,info=prepare({"a":a,"b":b},p)
    assert len(kept)==1 and info["duplicate_copies"]==1
    kept,info=prepare({"a":a,"b":dict(b,writer_id="other")},p)
    assert not kept and info["ambiguous_records"]==2
    kept,info=prepare({"a":a},{"a":{"error":"timeout"}})
    assert not kept and info["missing_or_failed_predictions"]==1
    kept,info=prepare({"a":dict(a,language="en")},{"a":{"prediction":"mama"}})
    assert not kept
    print("PASS: normalized holdout, duplicate/conflict isolation, missing results, language isolation")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--corpus")
    p.add_argument("--predictions")
    p.add_argument("--output")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:
        selftest();return
    if not all((a.corpus,a.predictions,a.output)):p.error("corpus, predictions and output are required")
    source=load(a.corpus);preds=load(a.predictions)
    assert not(preds.keys()-source.keys())
    rows,integrity=prepare(source,preds)
    if not rows: raise SystemExit("No successful real samples")
    report=dict(scope="research only; no universal correction or accuracy claim",
                reference_samples=len(source),processed_human_samples=len(rows),geometry_integrity=integrity,
                writer_holdout=evaluate(rows,"writer_id"),word_holdout=evaluate(rows,"text"),
                trained_rules=learn(rows))
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:{kk:vv for kk,vv in report[k].items() if kk not in ("folds","rules")} for k in ("writer_holdout","word_holdout")},ensure_ascii=False))
if __name__=="__main__":main()
