"""CPU transfer-learning experiment: freeze PARSeq encoder/decoder, adapt only head.
Training/validation/test groups are disjoint. No automatic APK deployment.
The corpus is previously inspected, nine words; this is exploratory domain adaptation.
"""
import argparse
import hashlib
import json
import random
from pathlib import Path
import torch
from torch.nn import functional as F
from ink_benchmark import load, prediction_words
from ink_training_integrity import deduplicate, geometry_key
from ink_synthetic_curriculum import curriculum
from parseq_russian_ink_ab import load_parseq, render, preprocess, score, paired

def group(r, field):
    return r["writer_id"] if field=="writer" else " ".join(prediction_words(r["text"]))

def split(rows, field):
    groups=sorted({group(r,field) for r in rows},key=lambda x:hashlib.sha256(("adapt-v1:"+field+":"+x).encode()).hexdigest())
    if len(groups)<6: raise ValueError("Too few independent groups")
    n=max(1,len(groups)//4)
    test=set(groups[:n]); val=set(groups[n:2*n]); train=set(groups[2*n:])
    return tuple([r for r in rows if group(r,field) in g] for g in (train,val,test))

def features(model, tokenizer, row, height, pen):
    label=" ".join(prediction_words(row["text"]))
    if not label or len(label)>model.max_label_length: raise ValueError("Unsupported label length")
    tokens=tokenizer.encode([label])
    tgt=tokens[:,:-1]
    mask=torch.triu(torch.ones((tgt.shape[1],tgt.shape[1]),dtype=torch.bool),1)
    with torch.no_grad():
        memory=model.encode(preprocess(render(row["strokes"],height,pen)))
        feat=model.decode(tgt,memory,tgt_mask=mask,tgt_query_mask=mask)
    return feat.squeeze(0).detach(),tokens[0,1:]

def predict_rows(model, tokenizer, rows):
    out={}
    with torch.inference_mode():
        for r in rows:
            x=preprocess(render(r["strokes"],96,4))
            logits=model(tokenizer,x)
            labels,probs=tokenizer.decode(logits.softmax(-1))
            confidence=float(probs[0].mean()) if len(probs[0]) else 0.0
            out[r["id"]]={"prediction":labels[0],"confidence":confidence}
    return out

def fuse(rows, baseline, raster, policy):
    """Fixed candidate policies, never use reference text at inference."""
    mode, threshold=policy
    out={}
    for row in rows:
        k=row["id"]; b=baseline.get(k,{}); a=raster.get(k,{})
        primary=b.get("prediction","") if not b.get("error") else ""
        candidate=a.get("prediction","")
        key=prediction_words(candidate)
        options=b.get("candidates") or []
        known=any(prediction_words(x)==key for x in options[:5] if isinstance(x,str))
        variants=b.get("variants",{})
        agrees=any(not v.get("error") and prediction_words(v.get("prediction",""))==key
                   for name,v in variants.items() if name in ("denseGeometry","localWritingArea"))
        use=(mode!="baseline" and primary and key and key!=prediction_words(primary)
             and known and a.get("confidence",0)>=threshold and (mode=="candidate" or agrees))
        out[k]={"prediction":candidate if use else primary}
    return out

def select_fusion(rows, baseline, raster):
    base=score(rows,fuse(rows,baseline,raster,("baseline",1)))
    best=("baseline",1); best_rank=(base["exact_correct"],-base["cer"])
    for mode in ("agreement","candidate"):
        for threshold in (.8,.9,.95):
            p=(mode,threshold); pred=fuse(rows,baseline,raster,p)
            delta=paired(rows,baseline,pred); m=score(rows,pred)
            rank=(m["exact_correct"],-m["cer"])
            if delta["fixed"]>=2 and delta["harmed"]==0 and m["cer"]<=base["cer"] and rank>best_rank:
                best,best_rank=p,rank
    return best

def synthetic_training_rows(characters, train, val, test, count):
    writers={r['writer_id'] for r in train}
    forbidden={word for r in val+test for word in prediction_words(r['text'])} if count else set()
    reserved={geometry_key(r) for r in val+test}
    glyphs,_=deduplicate([r for r in characters if r.get('writer_id') in writers and r.get('kind')=='human' and r.get('sample_unit')=='isolated_character' and geometry_key(r) not in reserved])
    composed=curriculum(glyphs,writers,forbidden,count,seed=4103)
    assert all(r['writer_id'] in writers and r['kind']=='synthetic' and not set(prediction_words(r['text']))&forbidden for r in composed)
    return composed

def fit(model, tokenizer, rows, baseline, field, characters=(), synthetic_count=0):
    train,val,test=split(rows,field)
    model.eval()
    for p in model.parameters(): p.requires_grad_(False)
    for p in model.head.parameters(): p.requires_grad_(True)
    original={k:v.detach().clone() for k,v in model.head.state_dict().items()}
    reference={k:v.detach().clone() for k,v in model.head.named_parameters()}
    before_val=predict_rows(model,tokenizer,val)
    before_test=predict_rows(model,tokenizer,test)
    examples=[features(model,tokenizer,r,h,p) for r in train for h,p in [(96,4),(128,4),(96,2)]]
    composed=synthetic_training_rows(characters,train,val,test,synthetic_count) if synthetic_count else []
    synthetic=[features(model,tokenizer,r,96,4) for r in composed]
    x=torch.cat([v[0] for v in examples]); y=torch.cat([v[1] for v in examples])
    sx=torch.cat([v[0] for v in synthetic]) if synthetic else None
    sy=torch.cat([v[1] for v in synthetic]) if synthetic else None
    opt=torch.optim.AdamW(model.head.parameters(),lr=0.0003,weight_decay=0)
    rng=torch.Generator().manual_seed(4103)
    aux_rng=torch.Generator().manual_seed(4104)
    optimizer_steps=0
    best=score(val,before_val); selected=0; best_state=original
    history=[]
    for epoch in range(1,13):
        for ix in torch.randperm(len(y),generator=rng).split(128):
            opt.zero_grad()
            # Both arms have identical real-token batches and optimizer steps.
            loss=F.cross_entropy(model.head(x[ix]),y[ix])
            if sy is not None:
                aux=torch.randint(len(sy),(len(ix),),generator=aux_rng)
                loss=loss+.25*F.cross_entropy(model.head(sx[aux]),sy[aux])
            loss=loss+sum((p-reference[k]).square().mean() for k,p in model.head.named_parameters())*.1
            if not torch.isfinite(loss):raise RuntimeError("Nonfinite transfer loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(model.head.parameters(),1.0);opt.step();optimizer_steps+=1
        if epoch in (1,3,6,12):
            m=score(val,predict_rows(model,tokenizer,val))
            history.append({"epoch":epoch,**m})
            if (m["exact_correct"],-m["cer"])>(best["exact_correct"],-best["cer"]):
                best=m;selected=epoch;best_state={k:v.detach().clone() for k,v in model.head.state_dict().items()}
    model.head.load_state_dict(best_state)
    adapted_val=predict_rows(model,tokenizer,val)
    policy=select_fusion(val,baseline,adapted_val)
    after=predict_rows(model,tokenizer,test)
    fused=fuse(test,baseline,after,policy)
    report={"train_samples":len(train),"validation_samples":len(val),"test_samples":len(test),
            "groups":{k:sorted({group(r,field) for r in a}) for k,a in zip(("train","validation","test"),(train,val,test))},
            "trainable_parameters":sum(p.numel() for p in model.parameters() if p.requires_grad),
            "synthetic_training_samples":len(composed),"synthetic_unique_texts":len({r["text"] for r in composed}),
            "real_training_tokens":len(y),"synthetic_training_tokens":len(sy) if sy is not None else 0,
            "optimizer_steps":optimizer_steps,"synthetic_auxiliary_weight":.25 if sy is not None else 0.0,
            "synthetic_note":"Composed isolated real glyphs, not genuine connected handwriting; training only.",
            "selected_epoch":selected,"validation_history":history,"validation_before":score(val,before_val),
            "validation_selected":best,"test_pretrained":score(test,before_test),"test_adapted":score(test,after),
            "test_mlkit":score(test,baseline),"paired_adaptation":paired(test,before_test,after),
            "fusion_policy":list(policy),"fusion_validation":score(val,fuse(val,baseline,adapted_val,policy)),
            "fusion_test":score(test,fused),"fusion_paired":paired(test,baseline,fused),
            "test_ids":[r["id"] for r in test]}
    model.head.load_state_dict(original)
    return report

def selftest():
    rows=[dict(id=str(i),writer_id="w"+str(i%8),text="слово"+str(i%9)) for i in range(72)]
    for field in ("writer","word"):
        a,b,c=split(rows,field)
        assert len(a)+len(b)+len(c)==len(rows)
        groups=[{group(r,field) for r in s} for s in (a,b,c)]
        assert not any(groups[i]&groups[j] for i,j in [(0,1),(0,2),(1,2)])
        assert split(list(reversed(rows)),field)[0][0]["id"] in {r["id"] for r in a}
    # Verify a real gradient update and frozen input, not a mocked training claim.
    head=torch.nn.Linear(8,4);x=torch.randn(32,8);y=torch.arange(32)%4
    before=head.weight.detach().clone(); opt=torch.optim.AdamW(head.parameters(),lr=.01)
    loss=F.cross_entropy(head(x),y);loss.backward();opt.step()
    assert not torch.equal(before,head.weight) and torch.isfinite(loss)
    fixture=[{"id":str(i),"text":"мама"} for i in range(3)]
    baseline={r["id"]:{"prediction":"рама","candidates":["рама","мама"],"variants":{"denseGeometry":{"prediction":"мама"}}} for r in fixture}
    raster={r["id"]:{"prediction":"мама","confidence":.97} for r in fixture}
    policy=select_fusion(fixture,baseline,raster)
    assert policy[0]!="baseline" and score(fixture,fuse(fixture,baseline,raster,policy))["exact_correct"]==3
    assert select_fusion([dict(r,text="рама") for r in fixture],baseline,raster)[0]=="baseline"
    assert fuse(fixture,baseline,{r["id"]:{"prediction":"чужой","confidence":.99} for r in fixture},policy)["0"]["prediction"]=="рама"
    assert fuse(fixture,{"0":{"error":"timeout"}},raster,policy)["0"]["prediction"]==""
    # Each letter has different geometry so integrity deduplication retains it.
    glyphs=[dict(id=w+c,writer_id=w,text=c,kind="human",sample_unit="isolated_character",
                 strokes=[[[0,0,0],[j+1+(100 if w=="test" else 0),20,10]]])
            for w in ("train","test") for j,c in enumerate("абвгдеёжзийклмнопрстуфхцчшщъыьэюя")]
    example=lambda w,t: dict(id=w+t,writer_id=w,text=t,strokes=[[[0,0,0],[4,100,10]]])
    mixed=synthetic_training_rows(glyphs,[example("train","новый")],[example("val","анализ")],[example("test","сумма")],64)
    assert len(mixed)==64 and all(r["writer_id"]=="train" and r["kind"]=="synthetic" for r in mixed)
    assert all(not {"анализ","сумма"}&set(prediction_words(r["text"])) for r in mixed)
    assert all(all(x.startswith("train") for x in r["source_glyph_ids"]) for r in mixed)
    print("PASS: disjoint groups, finite head gradient, conservative fusion selection and synthetic isolation")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true");p.add_argument("--corpus");p.add_argument("--baseline");p.add_argument("--weights");p.add_argument("--output");p.add_argument("--characters");p.add_argument("--synthetic-count",type=int,default=0)
    a=p.parse_args();torch.set_num_threads(2);torch.manual_seed(4103);random.seed(4103)
    if a.selftest:selftest();return
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")=="ru"])
    baseline=load(a.baseline)
    if any(r["id"] not in baseline for r in rows):raise ValueError("Missing baseline rows")
    if not 0<=a.synthetic_count<=512 or (a.synthetic_count and not a.characters):raise ValueError("Synthetic budget/characters missing")
    characters=list(load(a.characters).values()) if a.characters else []
    model,tokenizer,provenance=load_parseq(a.weights)
    report={"scope":"Exploratory adaptation of pretrained PARSeq, separate writer and word splits; no deployment. Pretrained overlap unknown.","integrity":integrity,"model":provenance}
    for field in ("writer","word"):
        report[field]=fit(model,tokenizer,rows,baseline,field,characters,a.synthetic_count)
        print("PARSEQ_ADAPT",field,json.dumps({k:v for k,v in report[field].items() if k!="test_ids"},ensure_ascii=False),flush=True)
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
