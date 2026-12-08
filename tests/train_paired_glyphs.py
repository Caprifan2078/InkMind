"""Research-only paired recognition of genuine isolated Cyrillic glyphs.
No external inference, no word OCR claim. Training/validation/test authors are disjoint.
"""
import argparse
import collections
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from PIL import Image, ImageDraw

ALPHABET = 'абвгдеёжзийклмнопрстуфхцчшщъыьэюя'
STEPS = 64
SIZE = 32
SEED = 2718
REVISION = 'c6629026b1fdef51fd08e3d2fddffd82f97e60a5'
PROFILES = ('trajectory', 'raster', 'paired')


def geometry(strokes):
    if not isinstance(strokes, list) or not strokes or len(strokes) > STEPS:
        raise ValueError('Stroke count')
    out = []
    total = 0
    for s in strokes:
        if not isinstance(s, list) or not s:
            raise ValueError('Empty stroke')
        total += len(s)
        if total > 100000:
            raise ValueError('Point budget')
        a = np.asarray(s, dtype=np.float64)
        if a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(a).all() or np.abs(a[:, :2]).max() > 1e6:
            raise ValueError('Invalid points')
        out.append(a[:, :2])
    xy = np.concatenate(out)
    lo, hi = xy.min(0), xy.max(0)
    scale = max(1., float((hi-lo).max()))
    if scale > 1e6:
        raise ValueError('Extent')
    center = (lo + hi) / 2
    return [(s-center)/scale for s in out]


def fingerprint(strokes):
    """Translation/scale-normalized shape hash, retaining pen-up boundaries."""
    points = [[[round(float(v), 5) or 0. for v in point] for point in s] for s in strokes]
    return hashlib.sha256(json.dumps(points,separators=(',', ':')).encode()).hexdigest()


def pair(strokes):
    # Arc-length samples preserve each nondegenerate stroke's endpoints and dots.
    lengths = [np.r_[0., np.cumsum(np.linalg.norm(np.diff(s, axis=0), axis=1))] for s in strokes]
    minimum = np.array([2 if d[-1] > 0 else 1 for d in lengths], dtype=int)
    if minimum.sum() > STEPS:
        raise ValueError('Stroke sampling budget')
    weights = np.array([d[-1] for d in lengths])
    if not weights.sum(): weights[:] = 1.
    extra = (STEPS-minimum.sum()) * weights / weights.sum()
    count = minimum + np.floor(extra).astype(int)
    for i in sorted(range(len(count)), key=lambda i: (-(extra[i] % 1), i))[:STEPS-int(count.sum())]:
        count[i] += 1
    seq=[]
    for s,d,n in zip(strokes,lengths,count):
        if d[-1] == 0:
            p = np.repeat(s[:1], n, axis=0)
        else:
            target = np.linspace(0., d[-1], n)
            p = np.stack([np.interp(target, d, s[:,i]) for i in range(2)], axis=1)
        delta = np.diff(p, axis=0, prepend=p[:1])
        first = np.zeros((n, 1)); first[0,0] = 1.
        seq.append(np.concatenate([p,delta,first], axis=1))
    x=np.concatenate(seq).astype(np.float32)
    if x.shape != (STEPS,5): raise ValueError('Sampling contract')
    # Render exactly the same geometry, but never connect different strokes.
    im=Image.new('L',(SIZE*2,SIZE*2),0); draw=ImageDraw.Draw(im)
    for s in strokes:
        coords=[(float(v[0])*48+32,float(v[1])*48+32) for v in s]
        if len(coords)>1: draw.line(coords,fill=255,width=4,joint='curve')
        for a,b in (coords[0],coords[-1]): draw.ellipse((a-2,b-2,a+2,b+2),fill=255)
    y=np.asarray(im.resize((SIZE,SIZE),Image.Resampling.LANCZOS),dtype=np.float32)[None,:,:]/255
    return x,y


def load_rows(path):
    groups=collections.defaultdict(list); seen=set(); excluded=0; raw_count=0
    if path.stat().st_size>128*1024*1024: raise ValueError('Corpus size')
    with path.open(encoding='utf-8') as f:
        for line in f:
            raw_count+=1
            if raw_count>10000 or len(line)>5_000_000: raise ValueError('Corpus budget')
            r=json.loads(line)
            if r['id'] in seen: raise ValueError('Duplicate ID')
            seen.add(r['id'])
            label=r.get('text')
            if (r.get('kind')!='human' or r.get('sample_unit')!='isolated_character' or r.get('source_revision')!=REVISION
                or r.get('license')!='CC BY 4.0' or not isinstance(label,str) or len(label)!=1 or label not in ALPHABET
                or not isinstance(r.get('writer_id'),str) or not r['writer_id']):
                raise ValueError('Unexpected corpus provenance')
            try:
                g=geometry(r['strokes']); x,y=pair(g)
            except ValueError:
                excluded+=1; continue
            groups[fingerprint(g)].append((r,x,y))
    rows=[]; duplicates=conflicts=0
    for key,items in groups.items():
        if len({(r['writer_id'],r['text']) for r,_,_ in items})!=1:
            conflicts+=len(items); continue
        r,x,y=min(items,key=lambda v:v[0]['id']);duplicates+=len(items)-1
        rows.append(dict(id=r['id'],writer=r['writer_id'],label=r['text'],fingerprint=key,x=x,y=y))
    rows.sort(key=lambda r:r['id'])
    if not rows or len(rows)+excluded+duplicates+conflicts!=raw_count: raise ValueError('Corpus accounting')
    return rows,dict(input=raw_count,retained=len(rows),unsupported=excluded,duplicate_copies=duplicates,conflicting_geometry=conflicts)


def folds(rows):
    writers=sorted({r['writer'] for r in rows},key=lambda w:hashlib.sha256(('paired-glyphs-v1:'+w).encode()).hexdigest())
    if len(writers)<9: raise ValueError('Need at least nine authors')
    groups=[set(writers[i::3]) for i in range(3)]
    for i in range(3):
        test=groups[i]; val=groups[(i+1)%3]; train=groups[(i+2)%3]
        parts=[[r for r in rows if r['writer'] in group] for group in (train,val,test)]
        if any(not p for p in parts) or any(set(r['label'] for r in p)!=set(ALPHABET) for p in parts):
            raise ValueError('Incomplete letter coverage in author partition')
        keys=[{r['fingerprint'] for r in p} for p in parts]
        if keys[0]&keys[1] or keys[0]&keys[2] or keys[1]&keys[2]:raise ValueError('Geometry leakage')
        yield parts


class GlyphNet(nn.Module):
    def __init__(self,profile):
        super().__init__(); self.profile=profile
        if profile not in PROFILES:raise ValueError('Unknown model')
        # Single-stream heads widened to match the total paired parameter count.
        tw=166 if profile=='trajectory' else 64
        rw=119 if profile=='raster' else 64
        if profile!='raster':
            self.trajectory=nn.Sequential(nn.Conv1d(5,24,5,padding=2),nn.GELU(),nn.MaxPool1d(2),nn.Conv1d(24,32,5,padding=2),nn.GELU(),nn.AdaptiveAvgPool1d(8),nn.Flatten(),nn.Linear(256,tw),nn.GELU())
        if profile!='trajectory':
            self.raster=nn.Sequential(nn.Conv2d(1,12,3,padding=1),nn.GELU(),nn.MaxPool2d(2),nn.Conv2d(12,24,3,padding=1),nn.GELU(),nn.MaxPool2d(2),nn.AdaptiveAvgPool2d(4),nn.Flatten(),nn.Linear(384,rw),nn.GELU())
        self.head=nn.Sequential(nn.Dropout(.15),nn.Linear(128 if profile=='paired' else tw if profile=='trajectory' else rw,len(ALPHABET)))
    def forward(self,x,y):
        features=[]
        if self.profile!='raster':features.append(self.trajectory(x.transpose(1,2)))
        if self.profile!='trajectory':features.append(self.raster(y))
        return self.head(torch.cat(features,dim=1))


def arrays(rows):
    return (torch.from_numpy(np.stack([r['x'] for r in rows])),torch.from_numpy(np.stack([r['y'] for r in rows])),torch.tensor([ALPHABET.index(r['label']) for r in rows],dtype=torch.long))


def evaluate(model,data,rows):
    x,y,t=data; model.eval(); preds=[]; losses=0.
    with torch.inference_mode():
        for i in range(0,len(t),64):
            z=model(x[i:i+64],y[i:i+64]); losses+=float(nn.functional.cross_entropy(z,t[i:i+64],reduction='sum'))
            preds.extend(z.argmax(1).tolist())
    if len(preds)!=len(rows): raise ValueError('Prediction count')
    return losses/len(rows),preds


def train(profile,parts,epochs,fold):
    torch.manual_seed(SEED+fold); model=GlyphNet(profile)
    opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
    train_rows,val_rows,test_rows=parts; tx,ty,tl=arrays(train_rows); vd=arrays(val_rows); td=arrays(test_rows)
    # Independent RNG for minibatch order, same seed across three model types.
    rng=torch.Generator().manual_seed(SEED+100+fold)
    best=None; best_rank=None; best_epoch=0; start=time.perf_counter()
    for epoch in range(1,epochs+1):
        model.train(); order=torch.randperm(len(tl),generator=rng)
        for ids in order.split(64):
            opt.zero_grad(set_to_none=True); z=model(tx[ids],ty[ids]); loss=nn.functional.cross_entropy(z,tl[ids])
            if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);opt.step()
        loss,p=evaluate(model,vd,val_rows)
        correct=sum(a==b for a,b in zip(p,vd[2].tolist()))
        rank=(correct,-loss)
        if best_rank is None or rank>best_rank:
            best_rank=rank;best={k:v.detach().clone() for k,v in model.state_dict().items()};best_epoch=epoch
        if epoch-best_epoch>=7:break
    model.load_state_dict(best)
    _,p=evaluate(model,td,test_rows)
    summary=dict(best_epoch=best_epoch,validation_correct=best_rank[0],validation_count=len(val_rows),params=sum(p.numel() for p in model.parameters()),seconds=round(time.perf_counter()-start,3))
    return p,summary,best


def run(rows,integrity,epochs,out):
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    if not 1<=epochs<=40:raise ValueError('Epoch budget')
    all_predictions={k:{} for k in PROFILES}; fold_reports=[]
    out.mkdir(parents=True,exist_ok=False)
    for i,parts in enumerate(folds(rows)):
        fr=dict(fold=i,counts=[len(p) for p in parts],writers=[len({r['writer'] for r in p}) for p in parts],models={})
        for profile in PROFILES:
            p,m,state=train(profile,parts,epochs,i); fr['models'][profile]=m
            for r,pred in zip(parts[2],p):
                if r['id'] in all_predictions[profile]:raise ValueError('Duplicate test sample')
                all_predictions[profile][r['id']]=pred
            torch.save(dict(state_dict=state,profile=profile,alphabet=ALPHABET,steps=STEPS,size=SIZE,fold=i,feature_version='paired-glyph-v1'),out/f'{profile}-fold{i}.pt')
        fold_reports.append(fr);print(json.dumps(fr),flush=True)
    metrics={}
    for k,p in all_predictions.items():
        if set(p)!={r['id'] for r in rows}:raise ValueError('Missing held-out predictions')
        per=collections.defaultdict(lambda:[0,0]); writers=collections.defaultdict(lambda:[0,0]); confusion=collections.Counter();correct=0
        for r in rows:
            actual=r['label']; pred=ALPHABET[p[r['id']]]; good=pred==actual;correct+=good
            for a,b in ((per,actual),(writers,r['writer'])):a[b][0]+=int(good);a[b][1]+=1
            if not good:confusion[actual,pred]+=1
        metrics[k]=dict(correct=correct,samples=len(rows),accuracy=correct/len(rows),macro_writer_accuracy=sum(a/b for a,b in writers.values())/len(writers),per_letter={c:dict(correct=a,count=b) for c,(a,b) in sorted(per.items())},common_confusions=[dict(reference=a,prediction=b,count=n) for (a,b),n in confusion.most_common(12)])
    for k in ('trajectory','raster'):
        fixed=harmed=0
        for r in rows:
            label=ALPHABET.index(r['label']); a=all_predictions[k][r['id']]==label;b=all_predictions['paired'][r['id']]==label
            fixed+=b and not a;harmed+=a and not b
        metrics['paired']['vs_'+k]=dict(fixed=fixed,harmed=harmed)
    report=dict(scope='Real isolated Cyrillic letters, case folded; 3 author-disjoint rotating train/validation/test groups. Existing narrow corpus, inferred pen-up. Raster derived from same trace, not independent image capture. No word/line accuracy or app deployment.',revision=REVISION,license='CC BY 4.0',writers=len({r['writer'] for r in rows}),integrity=integrity,folds=fold_reports,metrics=metrics)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True)
    return report


def selftest():
    torch.set_num_threads(2)
    a=geometry([[[0,0,0],[0,20,1]],[[20,0,2],[20,20,3]]]); x,y=pair(a)
    assert x.shape==(64,5) and y.shape==(1,32,32) and x[:,4].sum()==2 and y[0,16,16]==0
    for i in range(1,501):
        b=geometry([[[100+i,100,0],[100+i,100+20*i,1]],[[100+21*i,100,2],[100+21*i,100+20*i,3]]]); xx,yy=pair(b)
        assert fingerprint(a)==fingerprint(b) and np.allclose(x,xx) and np.array_equal(y,yy)
    for invalid in ([],[[]],[[[float('nan'),0,0]]],[[[0,0]]]):
        try:geometry(invalid)
        except ValueError:pass
        else:raise AssertionError('Accepted malformed geometry')
    rows=[]
    for w in range(9):
        for j,c in enumerate(ALPHABET):rows.append(dict(id=f'{w}/{j}',writer=str(w),label=c,fingerprint=f'{w}/{j}',x=x,y=y))
    parts=list(folds(rows));assert len(parts)==3 and sum(len(p[2]) for p in parts)==len(rows)
    sizes=[sum(p.numel() for p in GlyphNet(profile).parameters()) for profile in PROFILES]
    assert max(sizes)/min(sizes)<1.01
    for profile in PROFILES:
        p,m,state=train(profile,parts[0],1,0); assert len(p)==99 and m['best_epoch']==1 and all(torch.isfinite(v).all() for v in state.values())
    print('PASS: 500 paired geometry invariance fixtures, invalid input guards, 3 rotating author folds and real gradient updates in all 3 models (synthetic smoke only)')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true');p.add_argument('--corpus',type=Path);p.add_argument('--output',type=Path);p.add_argument('--epochs',type=int,default=24)
    a=p.parse_args()
    if a.selftest:selftest()
    elif a.corpus and a.output:run(*load_rows(a.corpus),a.epochs,a.output)
    else:p.error('Missing input/output')
