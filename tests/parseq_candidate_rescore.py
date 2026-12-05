"""Research: score ML Kit alternatives directly against frozen PARSeq image features.
Unlike greedy OCR fusion, this evaluates the visual likelihood of each proposed
word (including EOS) without conditioning on a reference label.
"""
import argparse
import json
import math
from pathlib import Path
import torch
from ink_benchmark import load,prediction_words
from ink_training_integrity import deduplicate
from parseq_russian_ink_ab import load_parseq,render,preprocess,score,paired
from parseq_head_adaptation import split

def candidate_pool(p):
    if p.get("error") or not isinstance(p.get("prediction"),str):return []
    primary=" ".join(prediction_words(p["prediction"]))
    if not primary:return []
    pool=[primary]
    views=[p]+[p.get("variants",{}).get(k,{}) for k in ("denseGeometry","localWritingArea")]
    for view in views:
        if view.get("error"):continue
        for t in [view.get("prediction"),*(view.get("candidates") or [])[:5]]:
            if not isinstance(t,str):continue
            key=" ".join(prediction_words(t))
            if key and key not in pool:pool.append(key)
    return pool[:16]

def sequence_scores(model,tokenizer,image,labels):
    # Skip unsupported candidates, not their characters. Never strip symbols
    # to manufacture a valid sequence. Preserve the baseline on failure.
    allowed=[s for s in labels if len(s)<=model.max_label_length and all(c in tokenizer._stoi for c in s)]
    if not allowed:return {}
    with torch.inference_mode():
        tokens=tokenizer.encode(allowed)
        tgt=tokens[:,:-1]; expected=tokens[:,1:]
        n=tgt.shape[1]
        mask=torch.triu(torch.ones((n,n),dtype=torch.bool),1)
        memory=model.encode(image).expand(len(allowed),-1,-1)
        features=model.decode(tgt,memory,tgt_mask=mask,tgt_query_mask=mask,tgt_padding_mask=tgt.eq(tokenizer.pad_id))
        logits=model.head(features).log_softmax(-1)
        valid=expected.ne(tokenizer.pad_id)
        safe=expected.masked_fill(~valid,0)
        logp=logits.gather(-1,safe.unsqueeze(-1)).squeeze(-1).masked_fill(~valid,0)
        values=(logp.sum(-1)/valid.sum(-1).clamp_min(1)).tolist()
    return {s:v for s,v in zip(allowed,values) if math.isfinite(v)}

def propose(p,scores):
    pool=candidate_pool(p)
    if not pool:return {"base":"","candidate":"","margin":0.0}
    base=pool[0]
    if base not in scores:return {"base":base,"candidate":base,"margin":0.0}
    # Stable candidate rank resolves exact ties in favor of the original.
    best=max((s for s in pool if s in scores),key=lambda s:scores[s])
    return {"base":base,"candidate":best,"margin":max(0.,scores[best]-scores[base])}

def apply(rows,proposals,threshold):
    return {r["id"]:{"prediction":p["candidate"] if p["margin"]>threshold else p["base"]}
            for r in rows for p in (proposals[r["id"]],)}

def evaluate(rows,baseline,proposals,field):
    _,val,test=split(rows,field)
    before=score(val,apply(val,proposals,math.inf))
    best=math.inf;rank=(before["exact_correct"],-before["cer"])
    for t in (.05,.1,.2,.3,.5,.75,1.0,1.5):
        pred=apply(val,proposals,t)
        m=score(val,pred); d=paired(val,baseline,pred)
        r=(m["exact_correct"],-m["cer"])
        if d["fixed"]>=2 and d["harmed"]==0 and m["cer"]<=before["cer"] and r>rank:
            best,rank=t,r
    fused=apply(test,proposals,best)
    return {"threshold":best if math.isfinite(best) else "baseline","validation_samples":len(val),
            "test_ids":[r["id"] for r in test],"baseline":score(test,apply(test,proposals,math.inf)),
            "rescored":score(test,fused),"paired":paired(test,baseline,fused),
            "candidate_oracle":sum(" ".join(prediction_words(r["text"])) in candidate_pool(baseline[r["id"]]) for r in test)/len(test)}

def selftest():
    p={"prediction":"рама","candidates":["рама","мама","мама"],"variants":{"denseGeometry":{"prediction":"дама"}}}
    assert candidate_pool(p)==["рама","мама","дама"]
    assert propose(p,{"рама":-2,"мама":-1})=={"base":"рама","candidate":"мама","margin":1.0}
    assert propose(p,{"рама":-1,"мама":-1})["candidate"]=="рама"
    assert propose(p,{"мама":-1})["candidate"]=="рама"
    assert candidate_pool({"error":"timeout","prediction":"мама"})==[]
    assert propose(p,{"рама":-1,"чужой":0})["candidate"]=="рама"
    # Synthetic frozen-model tensor check: masking PAD and including EOS.
    class Tokenizer:
        _stoi={"а":1,"б":2};pad_id=4
        def encode(self,labels):
            return torch.tensor([[3,1,0,4] if s=="а" else [3,1,2,0] for s in labels])
    class Model:
        max_label_length=3
        def encode(self,x):return torch.zeros(1,2,3)
        def decode(self,tgt,memory,**kw):
            assert memory.shape[0]==len(tgt)
            return torch.zeros(len(tgt),tgt.shape[1],3)
        def head(self,f):return f
    v=sequence_scores(Model(),Tokenizer(),torch.zeros(1,3,48,512),["а","аб","x"])
    assert set(v)=={"а","аб"} and all(abs(x+math.log(3))<1e-6 for x in v.values())
    print("PASS: candidate isolation, ties, missing baseline, length-normalized EOS scoring")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--corpus");p.add_argument("--baseline");p.add_argument("--weights");p.add_argument("--output")
    a=p.parse_args();torch.set_num_threads(2)
    if a.selftest:selftest();return
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")=="ru"])
    baseline=load(a.baseline)
    if any(r["id"] not in baseline for r in rows):raise ValueError("Missing baseline")
    model,tokenizer,provenance=load_parseq(a.weights)
    proposals={}
    for r in rows:
        k=r["id"];pool=candidate_pool(baseline[k])
        scores=sequence_scores(model,tokenizer,preprocess(render(r["strokes"],96,4)),pool) if pool else {}
        proposals[k]=propose(baseline[k],scores)
    report={"scope":"Exploratory frozen PARSeq candidate likelihood; separate writer and word validation/test partitions. No deployment.",
            "integrity":integrity,"model":provenance}
    for field in ("writer","word"):
        report[field]=evaluate(rows,baseline,proposals,field)
        print("PARSEQ_RESCORE",field,json.dumps({k:v for k,v in report[field].items() if k!="test_ids"},ensure_ascii=False),flush=True)
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
