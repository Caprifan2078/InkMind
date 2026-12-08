"""Writer-disjoint paired ablation of train-only handwriting geometry augmentation."""
import argparse
import collections
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from train_paired_glyphs import ALPHABET, REVISION, SEED, GlyphNet, arrays, evaluate, geometry, pair, load_rows

VARIANTS = ('trajectory_raw', 'trajectory_aug', 'paired_raw', 'paired_aug')


def visible_dedup(rows):
    """Quarantine connected duplicates across either model-visible representation."""
    parent=list(range(len(rows)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    seen={}
    for i,r in enumerate(rows):
        x=np.rint(r['x']*100000).astype('<i4').tobytes()
        y=np.rint(r['y']*255).astype('uint8').tobytes()
        for kind,b in (('trajectory',x),('raster',y)):
            key=kind,hashlib.sha256(b).digest()
            if key in seen:parent[root(i)]=root(seen[key])
            else:seen[key]=i
    groups=collections.defaultdict(list)
    for i,r in enumerate(rows):groups[root(i)].append(r)
    output=[];copies=conflicts=0
    for g in groups.values():
        if len({(r['writer'],r['label']) for r in g})!=1:conflicts+=len(g);continue
        output.append(min(g,key=lambda r:r['id']));copies+=len(g)-1
    output.sort(key=lambda r:r['id'])
    if len(output)+copies+conflicts!=len(rows):raise ValueError('Visible duplicate accounting')
    return output,dict(input=len(rows),retained=len(output),duplicate_copies=copies,conflicting_geometry=conflicts)


def folds(rows):
    writers=sorted({r['writer'] for r in rows},key=lambda w:hashlib.sha256(('paired-glyphs-5fold-v1:'+w).encode()).hexdigest())
    if len(writers)<10:raise ValueError('Need 10 independent authors')
    groups=[set(writers[i::5]) for i in range(5)]
    for i in range(5):
        test=groups[i];val=groups[(i+1)%5];train=set(writers)-test-val
        parts=[[r for r in rows if r['writer'] in group] for group in (train,val,test)]
        if any(not p for p in parts) or set(r['label'] for r in parts[0])!=set(ALPHABET):raise ValueError('Missing training class')
        keys=[{r['fingerprint'] for r in p} for p in parts]
        if keys[0]&keys[1] or keys[0]&keys[2] or keys[1]&keys[2]:raise ValueError('Geometry leakage')
        yield parts


def transform(x,y,mat,paired):
    # Same linear transform in pen space and centered raster space.
    # Inverse image map is required by affine_grid. No change to pen-up markers.
    z=x.clone();z[:,:,:2]=torch.bmm(x[:,:,:2],mat.transpose(1,2));z[:,:,2:4]=torch.bmm(x[:,:,2:4],mat.transpose(1,2))
    if not paired:return z,y
    theta=torch.cat([torch.linalg.inv(mat),torch.zeros((len(mat),2,1),dtype=mat.dtype,device=mat.device)],2)
    grid=F.affine_grid(theta,y.size(),align_corners=False)
    image=F.grid_sample(y,grid,mode='bilinear',padding_mode='zeros',align_corners=False)
    return z,image


def augment(x,y,rng,paired):
    # Mild slant, +/- 8 degrees, independent 0.9-1.1 scales, only train batches.
    n=len(x);v=torch.rand((n,4),generator=rng,dtype=x.dtype)
    angle=(v[:,0]-.5)*.27925268;cos=angle.cos();sin=angle.sin();sx=.9+.2*v[:,1];sy=.9+.2*v[:,2];slant=(v[:,3]-.5)*.2
    mat=torch.stack([cos*sx,cos*slant-sin*sy,sin*sx,sin*slant+cos*sy],1).reshape(n,2,2)
    return transform(x,y,mat,paired)


def train(variant,parts,epochs,fold):
    profile,mode=variant.split('_');torch.manual_seed(SEED+fold);model=GlyphNet(profile)
    opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
    tx,ty,tl=arrays(parts[0]);vd=arrays(parts[1]);td=arrays(parts[2])
    order_rng=torch.Generator().manual_seed(SEED+100+fold);aug_rng=torch.Generator().manual_seed(SEED+200+fold)
    best=None;rank=None;best_epoch=0;start=time.perf_counter()
    for epoch in range(1,epochs+1):
        model.train()
        for ids in torch.randperm(len(tl),generator=order_rng).split(64):
            x,y=tx[ids],ty[ids]
            if mode=='aug':x,y=augment(x,y,aug_rng,profile=='paired')
            opt.zero_grad(set_to_none=True);loss=F.cross_entropy(model(x,y),tl[ids])
            if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);opt.step()
        loss,p=evaluate(model,vd,parts[1]);correct=sum(a==b for a,b in zip(p,vd[2].tolist()));now=(correct,-loss)
        if rank is None or now>rank:rank=now;best={k:v.detach().clone() for k,v in model.state_dict().items()};best_epoch=epoch
        if epoch-best_epoch>=7:break
    model.load_state_dict(best);_,p=evaluate(model,td,parts[2]);return p,best,dict(best_epoch=best_epoch,validation_correct=rank[0],validation_count=len(parts[1]),params=sum(p.numel() for p in model.parameters()),seconds=round(time.perf_counter()-start,3))


def score(rows,pred):
    if set(pred)!={r['id'] for r in rows}:raise ValueError('Incomplete prediction coverage')
    by_writer=collections.defaultdict(lambda:[0,0]);by_letter=collections.defaultdict(lambda:[0,0]);correct=0
    for r in rows:
        good=pred[r['id']]==ALPHABET.index(r['label']);correct+=good
        for m,k in ((by_writer,r['writer']),(by_letter,r['label'])):m[k][0]+=int(good);m[k][1]+=1
    return dict(correct=correct,samples=len(rows),accuracy=correct/len(rows),macro_writer_accuracy=sum(a/b for a,b in by_writer.values())/len(by_writer),per_letter={k:dict(correct=a,count=b) for k,(a,b) in sorted(by_letter.items())})


def compare(rows,base,candidate):
    fixed=harmed=0
    for r in rows:
        label=ALPHABET.index(r['label']);a=base[r['id']]==label;b=candidate[r['id']]==label
        fixed+=b and not a;harmed+=a and not b
    return dict(fixed=fixed,harmed=harmed,net=fixed-harmed)


def run(corpus,out,epochs):
    if not 1<=epochs<=40:raise ValueError('Epoch budget')
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    rows,integrity=load_rows(corpus);rows,visible=visible_dedup(rows)
    if not rows:raise ValueError('Empty corpus after duplicate guard')
    out.mkdir(parents=True,exist_ok=False);pred={v:{} for v in VARIANTS};selected={};details=[]
    for i,parts in enumerate(folds(rows)):
        report=dict(fold=i,counts=[len(p) for p in parts],writers=[len({r['writer'] for r in p}) for p in parts],class_coverage=[len({r['label'] for r in p}) for p in parts],models={})
        for v in VARIANTS:
            p,best,stats=train(v,parts,epochs,i);report['models'][v]=stats
            for r,k in zip(parts[2],p):
                if r['id'] in pred[v]:raise ValueError('Duplicate test sample')
                pred[v][r['id']]=k
            # Verify safe reload of the exact selected state before publishing.
            path=out/f'{v}-fold{i}.pt';torch.save(dict(state_dict=best,variant=v,alphabet=ALPHABET,fold=i,feature_version='paired-glyph-v1'),path)
            restored=GlyphNet(v.split('_')[0]);payload=torch.load(path,map_location='cpu',weights_only=True);restored.load_state_dict(payload['state_dict'],strict=True)
            _,again=evaluate(restored,arrays(parts[2]),parts[2]);assert again==p
            stats['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        # Model/augmentation selection per fold uses only validation accuracy.
        choice=max(VARIANTS,key=lambda v:(report['models'][v]['validation_correct'],-VARIANTS.index(v)))
        report['validation_selected']=choice
        selected.update({r['id']:pred[choice][r['id']] for r in parts[2]});details.append(report);print(json.dumps(report),flush=True)
    metrics={v:score(rows,p) for v,p in pred.items()};metrics['validation_selected']=score(rows,selected)
    comparisons={v:compare(rows,pred[v.replace('_aug','_raw')],pred[v]) for v in ('trajectory_aug','paired_aug')};comparisons['selected_vs_trajectory_raw']=compare(rows,pred['trajectory_raw'],selected)
    result=dict(scope='Exploratory 33-class isolated Russian letters, case folded; 5 author-disjoint folds, 3 train groups / 1 val / 1 test. Both inputs reconstructed from one recorded trace. Exact visible duplicates removed; not near-duplicate proof. No word/line accuracy or deployment.',source_revision=REVISION,license='CC BY 4.0',writers=len({r['writer'] for r in rows}),integrity=integrity,visible_integrity=visible,folds=details,metrics=metrics,paired_comparisons=comparisons)
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False),flush=True)


def selftest():
    torch.set_num_threads(2)
    x,y=pair(geometry([[[0,0,0],[20,20,1]],[[0,20,2],[20,0,3]]]))
    a=torch.from_numpy(x)[None].repeat(500,1,1);b=torch.from_numpy(y)[None].repeat(500,1,1,1)
    z,img=augment(a,b,torch.Generator().manual_seed(87),True)
    assert torch.isfinite(z).all() and torch.isfinite(img).all() and img.min()>=0 and img.max()<=1
    assert torch.equal(z[:,:,4],a[:,:,4]);assert torch.equal(z[:,:,2:4][z[:,:,4]==1],torch.zeros((1000,2)))
    ident=torch.eye(2)[None].repeat(500,1,1);zz,yy=transform(a,b,ident,True);assert torch.equal(zz,a) and torch.allclose(yy,b,atol=1e-6)
    rows=[]
    for w in range(10):
        for j,c in enumerate(ALPHABET):rows.append(dict(id=f'{w}/{j}',writer=str(w),label=c,fingerprint=f'{w}/{j}',x=x.copy(),y=y.copy()))
    parts=list(folds(rows));assert len(parts)==5 and sum(len(p[2]) for p in parts)==330
    # Duplicate chain through two different views must quarantine the complete component.
    a0=dict(rows[0]);a1=dict(rows[1],x=a0['x'].copy(),y=np.zeros_like(y));a2=dict(rows[33],x=np.zeros_like(x),y=a1['y'].copy())
    a0['y']=np.ones_like(y)
    assert visible_dedup([a0,a1,a2])[1]['conflicting_geometry']==3
    copy=dict(a0,id='copy');assert visible_dedup([a0,copy])[1]['duplicate_copies']==1
    for v in VARIANTS:
        p,state,m=train(v,parts[0],1,0);assert len(p)==66 and m['best_epoch']==1 and all(torch.isfinite(t).all() for t in state.values())
    print('PASS: 500 paired affine transforms, pen marker and identity checks, 5 author folds, visible duplicate transitivity and 4 gradient smoke tests')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true');p.add_argument('--corpus',type=Path);p.add_argument('--output',type=Path);p.add_argument('--epochs',type=int,default=24)
    a=p.parse_args()
    if a.selftest:selftest()
    elif a.corpus and a.output:run(a.corpus,a.output,a.epochs)
    else:p.error('Missing input/output')
