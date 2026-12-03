"""Independent UJI v2 character experiment, not connected-word accuracy.
Prat, Castro, Llorens, Marzal & Vilar (2008), DOI 10.24432/C5FG8S, CC BY 4.0.
No timestamps were captured; this model uses geometry and pen-up boundaries only.
"""
import argparse
import hashlib
import json
import random
import re
import string
from pathlib import Path
from collections import Counter
import zipfile

LABELS=string.ascii_letters+string.digits
STEPS=96
SEED=2718
SOURCE="https://doi.org/10.24432/C5FG8S"

def parse(text):
    lines=iter(line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("//"))
    ids=set()
    for header in lines:
        fields=header.split()
        if len(fields)!=3 or fields[0]!="WORD":raise ValueError("Invalid WORD header")
        _,label,session=fields
        if not re.fullmatch(r"(trn|tst)_(UJI|UPV)_W\d{2}-(01|02)",session):raise ValueError("Invalid writer session")
        writer=session.rsplit("-",1)[0]
        parts=next(lines,"").split()
        if len(parts)!=2 or parts[0]!="NUMSTROKES" or not 1<=int(parts[1])<=5:raise ValueError("Invalid stroke count")
        strokes=[]
        for _ in range(int(parts[1])):
            p=next(lines,"").split()
            if len(p)<3 or p[0]!="POINTS" or p[2]!="#":raise ValueError("Invalid stroke header")
            n=int(p[1])
            if not 1<=n<=10000 or len(p)!=3+2*n:raise ValueError("Invalid point count")
            xy=list(map(int,p[3:]))
            if any(abs(v)>1000000 for v in xy):raise ValueError("Invalid coordinate")
            strokes.append(list(zip(xy[::2],xy[1::2])))
        if len(label)!=1 or label not in LABELS:continue
        key=(session,label)
        if key in ids:raise ValueError("Duplicate sample")
        ids.add(key)
        yield dict(id=session+":"+label,writer=writer,label=label,strokes=strokes)

def split(rows):
    train_writers=sorted({r["writer"] for r in rows if r["writer"].startswith("trn_")},key=lambda w:hashlib.sha256(("uji-validation-v1:"+w).encode()).hexdigest())
    test_writers={r["writer"] for r in rows if r["writer"].startswith("tst_")}
    if len(train_writers)<5 or len(test_writers)<1:raise ValueError("Insufficient independent writers")
    val=set(train_writers[:max(1,len(train_writers)//5)])
    train=set(train_writers)-val
    return tuple([r for r in rows if r["writer"] in group] for group in (train,val,test_writers))

def features(strokes,site="UJI"):
    # Arc-length interpolation independently per stroke, with a slot for every dot.
    import math
    pts=[p for s in strokes for p in s]
    x0=min(x for x,y in pts);y0=min(y for x,y in pts)
    w=max(x for x,y in pts)-x0;h=max(y for x,y in pts)-y0
    scale=max(1,w,h)
    # The source records writing-box geometry in site-specific units. Retain
    # absolute glyph size and vertical position to distinguish e.g. c/C.
    if site not in ("UJI","UPV"):raise ValueError("Unknown acquisition site")
    box_height=20.4*(100 if site=="UJI" else 152)
    physical=[w/box_height,h/box_height,(y0+h)/box_height]
    lengths=[]
    for s in strokes:
        d=[0.]
        for a,b in zip(s,s[1:]):d.append(d[-1]+math.hypot(b[0]-a[0],b[1]-a[1]))
        lengths.append(d)
    minimum=[2 if d[-1]>0 else 1 for d in lengths]
    extra=STEPS-sum(minimum)
    weight=[d[-1] for d in lengths]
    if not sum(weight):weight=[1]*len(strokes)
    ideal=[extra*x/sum(weight) for x in weight]
    slots=[m+int(v) for m,v in zip(minimum,ideal)]
    for i in sorted(range(len(slots)),key=lambda i:(-(ideal[i]%1),i))[:STEPS-sum(slots)]:slots[i]+=1
    out=[]
    prev=None
    for s,d,n in zip(strokes,lengths,slots):
        k=0
        for j in range(n):
            pos=d[-1]*j/max(1,n-1)
            while k+1<len(d) and d[k+1]<pos:k+=1
            q=min(k+1,len(d)-1)
            frac=(pos-d[k])/(d[q]-d[k]) if d[q]>d[k] else 0
            x=(s[k][0]+frac*(s[q][0]-s[k][0])-x0)/scale
            y=(s[k][1]+frac*(s[q][1]-s[k][1])-y0)/scale
            dx,dy=(0,0) if j==0 else (x-prev[0],y-prev[1])
            out.append([x,y,dx,dy,float(j==0),w/scale,h/scale,*physical])
            prev=(x,y)
    assert len(out)==STEPS
    return out

def selftest():
    src="// sample\nWORD A trn_UJI_W03-01\nNUMSTROKES 2\nPOINTS 2 # -1 0 5 10\nPOINTS 1 # 2 3\nWORD a trn_UJI_W03-02\nNUMSTROKES 1\nPOINTS 2 # 0 0 3 6\n"
    rows=list(parse(src))
    assert [r["label"] for r in rows]==["A","a"] and rows[0]["writer"]==rows[1]["writer"]
    f=features(rows[0]["strokes"])
    assert len(f)==96 and sum(p[4] for p in f)==2 and f[0][:2]==[0,0]
    assert f[-1][4]==1 and f[-1][:2]==[.3,.3]
    assert features([[(3,4)]])[-1][:2]==[0,0]
    small=features([[(10,10),(20,30)]])[0];large=features([[(20,20),(40,60)]])[0]
    assert small[:7]==large[:7] and small[7]*2==large[7] and small[8]*2==large[8]
    assert abs(features([[(0,0),(152,304)]],"UPV")[0][8]-features([[(0,0),(100,200)]],"UJI")[0][8])<1e-10
    for broken in (src+src,src.replace("POINTS 2","POINTS 3",1),src.replace("NUMSTROKES 2","NUMSTROKES 9",1)):
        try:list(parse(broken))
        except ValueError:pass
        else:raise AssertionError("Malformed input accepted")
    mock=[dict(writer=f"trn_UJI_W{i:02}") for i in range(10)]+[dict(writer="tst_UPV_W60")]
    a,b,c=split(mock)
    assert len(a)==8 and len(b)==2 and len(c)==1
    assert not ({r["writer"] for r in a}&{r["writer"] for r in b})
    print("PASS: UJI format, case, dots, invalid records, independent split")

def train(rows,output,epochs,source_sha256=None):
    import torch
    from torch import nn
    torch.set_num_threads(2)
    torch.manual_seed(SEED);random.seed(SEED)
    parts=split(rows)
    def tensors(rs):
        return torch.tensor([features(r["strokes"],r["writer"].split("_")[1]) for r in rs],dtype=torch.float32),torch.tensor([LABELS.index(r["label"]) for r in rs])
    (x,y),(vx,vy),(tx,ty)=map(tensors,parts)
    # Three predetermined seeds; validation selects the checkpoint for each.
    # Average probabilities, not test-selected weights. No test-based selection.
    def make_model():
        return nn.Sequential(nn.Conv1d(10,48,5,padding=2),nn.BatchNorm1d(48),nn.GELU(),
            nn.Conv1d(48,64,5,padding=2),nn.BatchNorm1d(64),nn.GELU(),nn.MaxPool1d(2),
            nn.Conv1d(64,96,3,padding=1),nn.BatchNorm1d(96),nn.GELU(),
            nn.Conv1d(96,128,3,padding=1),nn.GELU(),nn.AdaptiveAvgPool1d(12),nn.Flatten(),
            nn.Linear(1536,192),nn.GELU(),nn.Dropout(.2),nn.Linear(192,len(LABELS)))
    def predict(model,data):
        model.eval()
        with torch.no_grad():return torch.cat([model(batch.transpose(1,2)) for batch in data.split(128)])
    checkpoints=[];epochs_used=[];validation_scores=[];test_probs=[];val_probs=[]
    for seed in (2718,3141,5772):
        torch.manual_seed(seed)
        model=make_model();opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.0005)
        schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=epochs,eta_min=.00008)
        criterion=nn.CrossEntropyLoss(label_smoothing=.03)
        best=-1;checkpoint=None;best_epoch=0
        for epoch in range(1,epochs+1):
            model.train()
            for ids in torch.randperm(len(x)).split(128):
                batch=x[ids].clone()
                shear=(torch.rand((len(ids),1))-.5)*.12
                batch[:,:,0]+=shear*batch[:,:,1];batch[:,:,2]+=shear*batch[:,:,3]
                # Apply small, consistent physical-size variation, never
                # erase the size cues needed to distinguish uppercase.
                scale=.94+torch.rand((len(ids),1))*.12
                batch[:,:,7]*=scale;batch[:,:,8]*=scale
                opt.zero_grad(set_to_none=True)
                loss=criterion(model(batch.transpose(1,2)),y[ids])
                if not torch.isfinite(loss):raise RuntimeError("Nonfinite loss")
                loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5);opt.step()
            schedule.step()
            accuracy=float((predict(model,vx).argmax(1)==vy).float().mean())
            print(json.dumps(dict(seed=seed,epoch=epoch,validation_accuracy=accuracy)),flush=True)
            if accuracy>best:
                best=accuracy;best_epoch=epoch;checkpoint={k:v.detach().clone() for k,v in model.state_dict().items()}
        if checkpoint is None:raise RuntimeError("No validation checkpoint")
        model.load_state_dict(checkpoint)
        checkpoints.append(checkpoint);epochs_used.append(best_epoch);validation_scores.append(best)
        val_probs.append(predict(model,vx).softmax(1));test_probs.append(predict(model,tx).softmax(1))
    validation_accuracy=float((torch.stack(val_probs).mean(0).argmax(1)==vy).float().mean())
    probs=torch.stack(test_probs).mean(0);pred=probs.argmax(1);top3=probs.topk(3,dim=1).indices
    groups={}
    for name,predicate in [("all",lambda c:True),("lowercase",str.islower),("uppercase",str.isupper),("digits",str.isdigit)]:
        ids=[i for i,r in enumerate(parts[2]) if predicate(r["label"])]
        groups[name]=dict(samples=len(ids),correct=sum(int(pred[i]==ty[i]) for i in ids),
            accuracy=sum(int(pred[i]==ty[i]) for i in ids)/len(ids) if ids else None,
            top3_oracle=sum(int((top3[i]==ty[i]).any()) for i in ids)/len(ids) if ids else None)
    writers={}
    for i,r in enumerate(parts[2]):
        c=writers.setdefault(r["writer"],Counter());c["samples"]+=1;c["correct"]+=int(pred[i]==ty[i])
    output.mkdir(parents=True,exist_ok=True)
    torch.save(dict(state_dicts=checkpoints,architecture="cnn-ensemble-v3",labels=LABELS,steps=STEPS,features=10,feature_version="geometry-with-physical-size-v2",source=SOURCE),output/"character-model.pt")
    report=dict(source=SOURCE,source_sha256=source_sha256,license="CC BY 4.0",attribution="Prat, F., Castro, M., Llorens, D., Marzal, A., & Vilar, J. (2008). UJI Pen Characters (Version 2), UCI Machine Learning Repository",feature_version="geometry-with-physical-size-v2",experiment="fixed three-seed ensemble; repeated official holdout is exploratory, not fresh final evaluation",scope="isolated English ASCII letters and digits, not connected handwriting",
        samples=[len(p) for p in parts],writers=[sorted({r["writer"] for r in p}) for p in parts],
        best_epochs=epochs_used,member_validation_accuracy=validation_scores,validation_accuracy=validation_accuracy,member_test_accuracy=[float((p.argmax(1)==ty).float().mean()) for p in test_probs],test=groups,per_writer=writers,
        confusion=Counter(parts[2][i]["label"]+" -> "+LABELS[int(pred[i])] for i in range(len(pred)) if pred[i]!=ty[i]))
    (output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--selftest",action="store_true");p.add_argument("--zip",type=Path);p.add_argument("--output",type=Path);p.add_argument("--epochs",type=int,default=20)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.zip or not a.output or not 1<=a.epochs<=60:p.error("Provide zip, output and valid epochs")
    with zipfile.ZipFile(a.zip) as z:
        matches=[i for i in z.infolist() if Path(i.filename).name=="ujipenchars2.txt"]
        if len(matches)!=1 or matches[0].file_size>20_000_000:raise ValueError("Unexpected archive")
        rows=list(parse(z.read(matches[0]).decode("utf-8-sig")))
    if len(rows)!=7440 or len({r["writer"] for r in rows})!=60:raise ValueError("Incomplete UJI ASCII corpus")
    digest=hashlib.sha256(a.zip.read_bytes()).hexdigest()
    if digest!="0881b522911b99d9922820289441b50fd3d307f71cd7f9cc70e86872424a5f90":raise ValueError("Unexpected corpus digest")
    train(rows,a.output,a.epochs,digest)

if __name__=="__main__":main()
