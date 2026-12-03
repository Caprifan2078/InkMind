"""Non-commercial single-writer adaptation experiment on actual connected ink.
GW is restricted to research/education: no corpus, per-record predictions,
trained weights, or deployment artifacts are written. Aggregate metrics only.
The GW corpus has already been used for exploratory evaluation; this is not
an untouched external benchmark or evidence of writer-independent quality.
"""
import argparse
import hashlib
import json
from pathlib import Path
from train_ink_ctc import InkCTC, tensors, batch_loss, augment_features, evaluate, normalize, ALPHABETS, STEPS
from import_gw_english import convert, SOURCE, REV
from ink_training_integrity import deduplicate, geometry_key

ALPHABET=ALPHABETS["en"]

def word_split(rows):
    words=sorted({normalize(r["text"]) for r in rows},key=lambda w:hashlib.sha256(("gw-lexical-v1:"+w).encode()).hexdigest())
    if len(words)<20:raise ValueError("Too few distinct words")
    count=max(1,len(words)*15//100)
    test=set(words[:count]);val=set(words[count:2*count]);train=set(words[2*count:])
    splits=tuple([r for r in rows if normalize(r["text"]) in g] for g in (train,val,test))
    if not all(splits):raise ValueError("Empty split")
    keys=[{geometry_key(r) for r in part} for part in splits]
    assert not (keys[0]&keys[1] or keys[0]&keys[2] or keys[1]&keys[2])
    return splits

def selftest():
    rows=[dict(id=str(i),text="word"+chr(97+i//2),writer_id="one",
      strokes=[[[0,0,0],[i+1,2,1]]]) for i in range(50)]
    a,b,c=word_split(rows)
    assert sum(map(len,(a,b,c)))==50
    voc=[{r["text"] for r in p} for p in (a,b,c)]
    assert not (voc[0]&voc[1] or voc[0]&voc[2] or voc[1]&voc[2])
    assert [[r["id"] for r in p] for p in word_split(list(reversed(rows)))]==[list(reversed([r["id"] for r in p])) for p in (a,b,c)]
    print("PASS: fixed lexical holdout and disjoint geometry")

def main():
    import torch
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--gw",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--research-only",action="store_true")
    p.add_argument("--epochs",type=int,default=30)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.research_only or not a.gw or not a.output or not 1<=a.epochs<=60:p.error("Research-only confirmation and local paths required")
    torch.manual_seed(2718);torch.set_num_threads(2);torch.set_num_interop_threads(1)
    rows=[];skipped=0
    for folder in sorted(a.gw.iterdir()):
        if not folder.is_dir() or len(folder.name)!=7 or not folder.name.isdigit():continue
        for file in sorted(folder.glob("*.txt")):
            try:row=convert(file.read_text(encoding="utf-8-sig"),file.relative_to(a.gw).as_posix())
            except (ValueError,OSError,UnicodeError):skipped+=1;continue
            label=normalize(row["text"])
            if not label or " " in label or not set(label)<=set(ALPHABET) or len(label)>=STEPS//2 or sum(min(2,len(st)) for st in row["strokes"])>STEPS:
                skipped+=1;continue
            rows.append(row)
    rows,integrity=deduplicate(rows)
    train,val,test=word_split(rows)
    x,y=tensors(train,ALPHABET);vx,vy=tensors(val,ALPHABET);tx,_=tensors(test,ALPHABET)
    model=InkCTC(len(ALPHABET));opt=torch.optim.AdamW(model.parameters(),lr=.002)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=a.epochs,eta_min=.0001)
    best=float("inf");checkpoint=None;best_epoch=0
    for epoch in range(1,a.epochs+1):
        model.train()
        for ids in torch.randperm(len(x)).split(32):
            opt.zero_grad(set_to_none=True)
            loss=batch_loss(model,augment_features(x[ids]),[y[i] for i in ids.tolist()])
            if not torch.isfinite(loss):raise RuntimeError("Nonfinite training loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);opt.step()
        model.eval()
        with torch.no_grad():score=float(batch_loss(model,vx,vy))
        print(json.dumps(dict(epoch=epoch,validation_loss=score)),flush=True)
        if score<best:
            best=score;best_epoch=epoch;checkpoint={k:v.detach().clone() for k,v in model.state_dict().items()}
        schedule.step()
        if epoch-best_epoch>=7:break
    if checkpoint is None:raise RuntimeError("No validation checkpoint")
    model.load_state_dict(checkpoint)
    metrics,_=evaluate(model,tx,test,ALPHABET,"greedy")
    metrics.pop("per_writer",None)
    result=dict(source=SOURCE,revision=REV,license="Non-commercial research and educational use only",
      attribution="Wieprecht, Rothacker, Fink, Word Spotting in Historical Document Collections with Online-Handwritten Queries (DAS 2016)",
      scope="Single-writer real connected word adaptation; disjoint normalized word groups; reused corpus, exploratory, not unseen-writer performance; aggregate only",
      independent_writers=1,split_samples=list(map(len,(train,val,test))),split_unique_words=[len({normalize(r["text"]) for r in part}) for part in (train,val,test)],
      best_epoch=best_epoch,validation_loss=best,excluded=skipped,geometry_integrity=integrity,test=metrics)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result),flush=True)

if __name__=="__main__":main()
