"""Train an experimental character trigram prior on HWR200 annotations.
All evaluation word types are excluded from training; no handwriting training.
The prior proposes only existing digital-ink candidates, never new text.
"""
import argparse
import collections
import hashlib
import json
import math
import re
import tempfile
import zipfile
from pathlib import Path
from ink_benchmark import load,prediction_words,align
from ink_training_integrity import deduplicate
from audit_hwr200_annotations import SHA256,MAX_MEMBER,MAX_TOTAL,MAX_MEMBERS

ALPHABET=set("абвгдеёжзийклмнопрстуфхцчшщъыьэюя")
def vocab(path,excluded):
    result=set()
    with zipfile.ZipFile(path) as z:
        members=z.infolist()
        if len(members)>MAX_MEMBERS or sum(m.file_size for m in members)>MAX_TOTAL:
            raise ValueError("Annotation budget")
        for m in members:
            if m.is_dir() or not m.filename.lower().endswith(".json"):continue
            if m.file_size>MAX_MEMBER:raise ValueError("Member budget")
            with z.open(m) as f:
                r=json.loads(f.read(MAX_MEMBER+1))
            if not isinstance(r,dict) or not isinstance(r.get("full_text"),str):continue
            for w in prediction_words(r["full_text"]):
                if 2<=len(w)<=40 and set(w)<=ALPHABET and w not in excluded:result.add(w)
    return result

def train(types):
    tri=collections.Counter();bi=collections.Counter()
    for word in sorted(types):
        s="^^"+word+"$"
        for i in range(2,len(s)):
            tri[s[i-2:i+1]]+=1;bi[s[i-2:i]]+=1
    return tri,bi

def likelihood(word,model):
    if not word or not set(word)<=ALPHABET or len(word)>40:return None
    tri,bi=model;s="^^"+word+"$"
    return sum(math.log((tri[s[i-2:i+1]]+.5)/(bi[s[i-2:i]]+.5*34)) for i in range(2,len(s)))/(len(word)+1)

def pool(p):
    if p.get("error") or not isinstance(p.get("prediction"),str):return []
    first=" ".join(prediction_words(p["prediction"]))
    if not first:return []
    out=[first]
    for view in [p]+[p.get("variants",{}).get(k,{}) for k in ("denseGeometry","localWritingArea")]:
        if view.get("error"):continue
        for t in [view.get("prediction"),*(view.get("candidates") or [])[:5]]:
            if not isinstance(t,str):continue
            w=" ".join(prediction_words(t))
            if w and w not in out:out.append(w)
    return out[:16]

def proposals(pred,model):
    opts=pool(pred)
    if not opts:return ("","",0.)
    base=opts[0];value=likelihood(base,model)
    if value is None:return (base,base,0.)
    scores=[(likelihood(w,model),w) for w in opts]
    best=max(((v,w) for v,w in scores if v is not None),key=lambda x:x[0])
    return base,best[1],max(0.,best[0]-value)

def metrics(rows,prop,threshold):
    correct=fixed=harmed=errors=chars=0
    for r in rows:
        truth=" ".join(prediction_words(r["text"]))
        b,c,m=prop[r["id"]];chosen=c if m>threshold else b
        correct+=chosen==truth;fixed+=b!=truth and chosen==truth;harmed+=b==truth and chosen!=truth
        errors+=sum(align(truth,chosen));chars+=len(truth)
    return dict(samples=len(rows),correct=correct,accuracy=correct/len(rows),fixed=fixed,harmed=harmed,cer=errors/chars)

def compare(rows,prop,field):
    # Same split seed as the PARSeq adaptation experiment, for comparison.
    group=lambda r:r["writer_id"] if field=="writer" else " ".join(prediction_words(r["text"]))
    groups=sorted({group(r) for r in rows},key=lambda x:hashlib.sha256(("adapt-v1:"+field+":"+x).encode()).hexdigest())
    if len(groups)<6:raise ValueError("Insufficient independent groups")
    n=max(1,len(groups)//4)
    val=[r for r in rows if group(r) in set(groups[n:2*n])]
    test=[r for r in rows if group(r) in set(groups[:n])]
    base=metrics(val,prop,math.inf);best=math.inf;rank=(base["correct"],-base["cer"])
    for t in (.05,.1,.2,.3,.5,.75,1.,1.5):
        m=metrics(val,prop,t);k=(m["correct"],-m["cer"])
        if m["fixed"]>=2 and not m["harmed"] and m["cer"]<=base["cer"] and k>rank:best,rank=t,k
    return {"threshold":best if math.isfinite(best) else "baseline","validation":metrics(val,prop,best),
            "baseline":metrics(test,prop,math.inf),"rescored":metrics(test,prop,best)}

def selftest():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"a.zip"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("a.json",json.dumps({"full_text":"Мама мыла раму. Мама мама."}))
            z.writestr("b.json",json.dumps({"full_text":"мама молоко"}))
        types=vocab(path,{"мама"})
        assert types=={"мыла","раму","молоко"}
        model=train(types)
        assert all(math.isfinite(likelihood(w,model)) for w in ("мама","молоко","абв"))
        assert likelihood("abc",model) is None
        assert train(types)==train(list(reversed(sorted(types))))
        assert pool({"prediction":"мама","candidates":["мама","рама"]})==["мама","рама"]
        assert proposals({"error":"timeout"},model)==("","",0.)
        assert proposals({"prediction":"B12","candidates":["мама"]},model)==("b 12","b 12",0.)
        assert proposals({"prediction":"мама","candidates":["рама"]},model)[1] in {"мама","рама"}
    print("PASS: vocabulary exclusion, unique-type training, finite likelihood and candidate fallback")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--archive",type=Path);p.add_argument("--corpus");p.add_argument("--baseline");p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if a.archive.stat().st_size>16*1024*1024 or hashlib.sha256(a.archive.read_bytes()).hexdigest()!=SHA256:raise ValueError("Unexpected annotation archive")
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")=="ru"])
    excluded={w for r in rows for w in prediction_words(r["text"])}
    types=vocab(a.archive,excluded)
    assert not types&excluded
    if len(types)<1000:raise ValueError("Insufficient language corpus")
    model=train(types);baseline=load(a.baseline)
    prop={r["id"]:proposals(baseline[r["id"]],model) for r in rows}
    report={"scope":"Text-only character prior, not handwriting training; all evaluation words excluded from language vocabulary. No deployment.",
            "training_word_types":len(types),"excluded_evaluation_word_types":len(excluded),"integrity":integrity,
            "writer":compare(rows,prop,"writer"),"word":compare(rows,prop,"word")}
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("HWR200_CHARACTER_PRIOR",json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
