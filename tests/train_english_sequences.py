"""English sequence research: learn from artificial compositions of licensed
UJI glyphs, then measure transfer to real connected words without training on GW.
Never represent composited words as human handwriting or publish GW predictions.
"""
import argparse
import hashlib
import json
import random
import string
import zipfile
from collections import defaultdict
from pathlib import Path
from train_uji_characters import parse, split, SOURCE
from train_ink_ctc import InkCTC, tensors, batch_loss, augment_features, evaluate, normalize, ALPHABETS, STEPS
from import_gw_english import convert

# Original study prompts, independent of the external evaluation corpus.
WORDS="""analysis archive answer average balance budget chapter classroom column
compare conclusion concept cost data date define density diagram distance
energy equation example experiment figure formula function graph gravity
height history hypothesis information input language lecture length library
linear logic mass material matrix measure memory method model motion note
number object output page pattern percent physics pressure process project
proof question rate reading record reference research result review sample
science section shape solution source speed statement study subject system
table temperature term text theory time title topic total training value
variable vector volume weight word work writing oxygen chemical biology
finance demand supply revenue expense profit loss market contract account
learn explain calculate observe describe compare practice repeat check""".split()
PHRASES=["the "+w for w in WORDS]+["a new "+w for w in WORDS]+["the value of x","a linear function","total cost and profit","read the next page","write the answer"]
ALPHABET=ALPHABETS["en"]

def compose(pool,writer,text,rng,sample_id):
    # All letters within a record come from the same real source writer.
    # Preserve physical scale and relative vertical alignment in the writing box.
    cursor=4.;clock=0;strokes=[];parents=[]
    for ch in text:
        if ch==" ":cursor+=18;continue
        row=rng.choice(pool[writer][ch]);parents.append(row["id"])
        unit=100 if "_UJI_" in writer else 152
        all_points=[p for st in row["strokes"] for p in st]
        xmin=min(x for x,y in all_points);xmax=max(x for x,y in all_points)
        scale=rng.uniform(3.6,4.4)/unit
        shift=rng.uniform(-1.5,1.5)
        for st in row["strokes"]:
            out=[]
            for x,y in st:
                out.append([cursor+(x-xmin)*scale,y*scale+shift,clock]);clock+=8
            strokes.append(out);clock+=12
        cursor+=max(4.,(xmax-xmin)*scale)+rng.uniform(1,5)
    y0=min(p[1] for st in strokes for p in st)
    for st in strokes:
        for p in st:p[1]=p[1]-y0+4
    return dict(id=sample_id,writer_id=writer,text=text,language="en",kind="synthetic",
      style="unknown",source=SOURCE,license="CC BY 4.0",timestamp_source="synthetic_composite",
      source_glyph_ids=parents,strokes=strokes,width=max(p[0] for st in strokes for p in st)+4,
      height=max(p[1] for st in strokes for p in st)+4)

def generate(rows,count,seed,phrases=True):
    rng=random.Random(seed);pool=defaultdict(lambda:defaultdict(list))
    for row in rows:
        if row["label"] in string.ascii_lowercase:pool[row["writer"]][row["label"]].append(row)
    vocabulary=sorted(set(WORDS+(PHRASES if phrases else [])))
    possible=[(w,t) for w in sorted(pool) for t in vocabulary if set(t.replace(" ",""))<=set(pool[w])]
    if not possible:raise ValueError("No complete writer vocabulary")
    rng.shuffle(possible);out=[]
    for i in range(count):
        w,t=possible[i%len(possible)]
        row=compose(pool,w,t,rng,f"english-synthetic-{seed}-{i}")
        if sum(min(2,len(st)) for st in row["strokes"])<=STEPS:out.append(row)
    return out

def selftest():
    mock=[dict(id=w+c,writer=w,label=c,strokes=[[(0,100),(100,200)],[(10,90)]])
          for w in ["trn_UJI_W01","trn_UPV_W02"] for c in string.ascii_lowercase]
    rows=generate(mock,100,2718)
    assert len(rows)==100 and len({r["id"] for r in rows})==100
    assert all(r["kind"]=="synthetic" and r["timestamp_source"].startswith("synthetic") for r in rows)
    assert all(all(p.startswith(r["writer_id"]) for p in r["source_glyph_ids"]) for r in rows)
    assert all(set(r["text"])<=set(ALPHABET) for r in rows)
    assert rows==generate(mock,100,2718)
    print("PASS: synthetic sequence provenance, deterministic composition, alphabet and writer boundaries")

def main():
    import torch
    p=argparse.ArgumentParser();p.add_argument("--selftest",action="store_true");p.add_argument("--zip",type=Path);p.add_argument("--gw",type=Path);p.add_argument("--output",type=Path);p.add_argument("--epochs",type=int,default=24)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.zip or not a.gw or not a.output or not 1<=a.epochs<=60:p.error("Provide corpus paths and valid epoch count")
    torch.manual_seed(2718);torch.set_num_threads(2);torch.set_num_interop_threads(1)
    with zipfile.ZipFile(a.zip) as z:
        matches=[i for i in z.infolist() if Path(i.filename).name=="ujipenchars2.txt"]
        if len(matches)!=1 or matches[0].file_size>20_000_000:raise ValueError("Unexpected archive")
        glyphs=list(parse(z.read(matches[0]).decode("utf-8-sig")))
    if len(glyphs)!=7440:raise ValueError("Incomplete UJI ASCII corpus")
    tr,va,_=split(glyphs)
    train=generate(tr,4000,2718);val=generate(va,600,2719)
    assert not ({r["writer_id"] for r in train}&{r["writer_id"] for r in val})
    x,y=tensors(train,ALPHABET);vx,vy=tensors(val,ALPHABET)
    model=InkCTC(len(ALPHABET));opt=torch.optim.AdamW(model.parameters(),lr=.002)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=a.epochs,eta_min=.0002)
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
        print(json.dumps(dict(epoch=epoch,synthetic_validation_loss=score)),flush=True)
        if score<best:
            best=score;best_epoch=epoch;checkpoint={k:v.detach().clone() for k,v in model.state_dict().items()}
        schedule.step()
        if epoch-best_epoch>=7:break
    if checkpoint is None:raise RuntimeError("No checkpoint")
    model.load_state_dict(checkpoint)
    # Choose the checkpoint exclusively using synthetic validation writers.
    # Only after freezing it, import genuine external research words.
    external=[];excluded=0;seen=set()
    from ink_training_integrity import geometry_key
    for folder in sorted(a.gw.iterdir()):
        if not folder.is_dir() or len(folder.name)!=7 or not folder.name.isdigit():continue
        for file in sorted(folder.glob("*.txt")):
            try:row=convert(file.read_text(encoding="utf-8-sig"),file.relative_to(a.gw).as_posix())
            except (ValueError,OSError,UnicodeError):excluded+=1;continue
            label=normalize(row["text"])
            if not label or not set(label)<=set(ALPHABET) or len(label)>=STEPS//2 or sum(min(2,len(st)) for st in row["strokes"])>STEPS:
                excluded+=1;continue
            key=geometry_key(row)
            if key in seen:excluded+=1;continue
            seen.add(key);external.append(row)
    if not external:raise ValueError("No eligible real English evaluation words")
    # Limit memory: evaluate deterministic batches, aggregate counts only.
    counts=defaultdict(int)
    for offset in range(0,len(external),128):
        rs=external[offset:offset+128];ex,_=tensors(rs,ALPHABET)
        metrics,_=evaluate(model,ex,rs,ALPHABET,"greedy")
        for key in ("samples","exact_correct","character_errors","reference_characters","word_errors","reference_words"):
            counts[key]+=metrics[key]
    report=dict(scope="Synthetic UJI training only; genuine GW single-writer research evaluation, no production deployment",
        source_sha256=hashlib.sha256(a.zip.read_bytes()).hexdigest(),synthetic_train=len(train),synthetic_validation=len(val),
        train_writers=len({r["writer_id"] for r in train}),validation_writers=len({r["writer_id"] for r in val}),best_epoch=best_epoch,
        real_external_writers=1,excluded_external_records=excluded,**counts)
    report.update(exact_accuracy=counts["exact_correct"]/counts["samples"],cer=counts["character_errors"]/counts["reference_characters"],wer=counts["word_errors"]/counts["reference_words"])
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report),flush=True)

if __name__=="__main__":main()
