"""Matched CTC vs auxiliary letter supervision on real Russian word traces.

No test writer or held word enters training. Synthetic glyph compositions only
from training authors. No timing features; no app or default model changes.
"""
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
from ink_benchmark import load, align
from ink_geometry_features import geometry_features
from ink_synthetic_curriculum import curriculum
from train_paired_glyphs import geometry, fingerprint, REVISION, ALPHABET

CHARS = ' ' + ALPHABET
STEPS = 96
SEED = 2718
MODES = ('ctc', 'ctc_aux')


def key(s, domain):
    return hashlib.sha256((domain+':'+s).encode()).hexdigest()


def normalize(s):
    return ' '.join(s.casefold().split())


def prepare(r):
    g=geometry(r['strokes'])
    seq=np.asarray(geometry_features(r,STEPS),dtype=np.float32)
    seq[:,4]=0 # no timing available in Xournal imports
    if seq.shape!=(STEPS,8) or not np.isfinite(seq).all():
        raise ValueError('Bad geometry')
    # Both raw geometry and visible feature collisions are guarded.
    return fingerprint(g),hashlib.sha256(np.rint(seq*100000).astype('<i4').tobytes()).hexdigest(),seq


def clean(words, glyphs):
    rows=[]; excluded=0; ids=set()
    for unit,items in (('word',words),('glyph',glyphs)):
        for r in items:
            if r['id'] in ids:raise ValueError('Duplicate ID')
            ids.add(r['id'])
            label=normalize(r['text'])
            if r.get('kind')!='human' or r.get('source_revision')!=REVISION or r.get('license')!='CC BY 4.0' or not r.get('writer_id') or not label or not set(label)<=set(ALPHABET) or (unit=='glyph' and (len(label)!=1 or r.get('sample_unit')!='isolated_character')):
                raise ValueError('Unexpected public corpus provenance')
            try: raw,visible,x=prepare(r)
            except ValueError:excluded+=1;continue
            rows.append(dict(row=r,unit=unit,raw=raw,visible=visible,x=x,label=label))
    parent=list(range(len(rows))); seen={}
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,r in enumerate(rows):
        for kind in ('raw','visible'):
            h=(kind,r[kind])
            if h in seen:parent[root(i)]=root(seen[h])
            else:seen[h]=i
    groups=collections.defaultdict(list)
    for i,r in enumerate(rows):groups[root(i)].append(r)
    result=[];copies=conflicts=0
    for g in groups.values():
        if len({(r['row']['writer_id'],r['label'],r['unit']) for r in g})!=1:conflicts+=len(g);continue
        result.append(min(g,key=lambda r:r['row']['id']));copies+=len(g)-1
    result.sort(key=lambda r:r['row']['id'])
    assert len(result)+copies+conflicts+excluded==len(words)+len(glyphs)
    return result,dict(input=len(words)+len(glyphs),retained=len(result),unsupported=excluded,duplicate_copies=copies,conflicts=conflicts)


def partitions(rows):
    words=[r for r in rows if r['unit']=='word']
    authors=sorted({r['row']['writer_id'] for r in words},key=lambda x:key(x,'word-author-v1'))
    lex=sorted({r['label'] for r in words},key=lambda x:key(x,'word-label-v1'))
    if len(authors)<10 or len(lex)<9:raise ValueError('Insufficient source diversity')
    # Five test-author groups and three disjoint held-vocabulary groups.
    # Each word sample is tested exactly once; a subset is jointly novel.
    wg=[set(authors[i::5]) for i in range(5)]
    lg=[set(lex[i::3]) for i in range(3)]
    for i in range(5):
        test=wg[i];val=wg[(i+1)%5];train=set(authors)-test-val
        held=lg[i%3]
        tr=[r for r in words if r['row']['writer_id'] in train and r['label'] not in held]
        va=[r for r in words if r['row']['writer_id'] in val and r['label'] not in held]
        te=[r for r in words if r['row']['writer_id'] in test]
        glyph=[r for r in rows if r['unit']=='glyph' and r['row']['writer_id'] in train]
        if not tr or not va or not te or not glyph or not any(r['label'] in held for r in te):raise ValueError('Empty fold')
        assert not {r['label'] for r in tr+va}&held
        assert set(r['label'] for r in glyph)==set(ALPHABET)
        yield tr,va,te,glyph,held


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.stem=nn.Sequential(nn.Conv1d(8,32,5,stride=2,padding=2),nn.GELU(),nn.Conv1d(32,48,3,padding=1),nn.GELU())
        self.encoder=nn.GRU(48,48,batch_first=True,bidirectional=True)
        self.ctc=nn.Linear(96,len(CHARS)+1)
        self.glyph=nn.Linear(96*2,len(ALPHABET))
    def forward(self,x):
        z=self.stem(x.transpose(1,2)).transpose(1,2)
        z,_=self.encoder(z)
        return self.ctc(z).log_softmax(-1),self.glyph(torch.cat([z.mean(1),z.amax(1)],dim=1))


def tensors(rows):
    return torch.from_numpy(np.stack([r['x'] for r in rows])),[torch.tensor([CHARS.index(c)+1 for c in r['label']],dtype=torch.long) for r in rows]


def ctc_loss(logits,labels):
    return F.ctc_loss(logits.transpose(0,1),torch.cat(labels),torch.full((len(labels),),logits.shape[1],dtype=torch.long),torch.tensor([len(y) for y in labels]),blank=0,zero_infinity=False)


def decode(logits):
    out=[]
    for seq in logits.argmax(-1).tolist():
        prev=-1; chars=[]
        for k in seq:
            if k and k!=prev:chars.append(CHARS[k-1])
            prev=k
        out.append(''.join(chars))
    return out


def augment(x,rng):
    z=x.clone();v=torch.rand((len(x),2),generator=rng)
    shear=(v[:,0:1]-.5)*.16;scale=.9+.2*v[:,1:2]
    z[:,:,1]=(x[:,:,1]-.5)*scale+.5+shear*(x[:,:,0]-.5)
    z[:,:,3]=scale*x[:,:,3]+shear*x[:,:,2]
    return z


def metrics(rows,pred):
    if not rows or len(rows)!=len(pred):raise ValueError('Missing predictions')
    errors=correct=chars=word_errors=0
    for r,p in zip(rows,pred):
        t=r['label'];errors+=sum(align(t,p));chars+=len(t);correct+=p==t
        word_errors+=sum(align(t.split(),p.split()))
    return dict(samples=len(rows),correct=correct,accuracy=correct/len(rows),chars=chars,edits=errors,cer=errors/chars,word_errors=word_errors,wer=word_errors/len(rows))


def predict(model,x):
    model.eval()
    with torch.inference_mode():
        return [p for batch in x.split(64) for p in decode(model(batch)[0])]


def synthetic_rows(glyph,tr,held,count,fold):
    writers={r['row']['writer_id'] for r in tr}
    texts=curriculum([r['row'] for r in glyph],writers,held,count,SEED+fold)
    result=[]
    for r in texts:
        label=normalize(r['text'])
        assert r['kind']=='synthetic' and r['writer_id'] in writers and not set(label.split())&held
        try:raw,visible,x=prepare(r)
        except ValueError:continue
        result.append(dict(row=r,unit='synthetic',raw=raw,visible=visible,x=x,label=label))
    return result


def train(mode,tr,va,te,glyph,synthetic,fold,epochs):
    torch.manual_seed(SEED+fold);model=Net()
    rng=torch.Generator().manual_seed(SEED+100+fold)
    aug=torch.Generator().manual_seed(SEED+200+fold)
    opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.001)
    gx,gy=tensors(glyph);tx,ty=tensors(tr);vx,vy=tensors(va);xx,_=tensors(te)
    sx,sy=tensors(synthetic) if synthetic else (None,None)
    def step(x,labels,aux=False):
        opt.zero_grad(set_to_none=True);logits,letters=model(augment(x,aug));loss=ctc_loss(logits,labels)
        if aux:
            target=torch.tensor([int(y[0])-2 for y in labels],dtype=torch.long)
            loss=loss+.5*F.cross_entropy(letters,target)
        if not torch.isfinite(loss):raise ValueError('Nonfinite training loss')
        loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);opt.step()
    start=time.perf_counter();model.train()
    for epoch in range(6):
        for ids in torch.randperm(len(gx),generator=rng).split(64):
            step(gx[ids],[gy[i] for i in ids.tolist()],mode=='ctc_aux')
    opt=torch.optim.AdamW(model.parameters(),lr=.0015,weight_decay=.001)
    if synthetic:
        for epoch in range(3):
            for ids in torch.randperm(len(sx),generator=rng).split(32):
                step(sx[ids],[sy[i] for i in ids.tolist()])
    best=None;rank=None;best_epoch=0
    for epoch in range(1,epochs+1):
        model.train()
        for ids in torch.randperm(len(tx),generator=rng).split(24):
            step(tx[ids],[ty[i] for i in ids.tolist()])
        pv=predict(model,vx);score=metrics(va,pv)
        model.eval()
        with torch.no_grad():val_loss=float(ctc_loss(model(vx)[0],vy))
        current=(-score['edits'],score['correct'],-val_loss)
        if rank is None or current>rank:
            rank=current;best={k:v.detach().clone() for k,v in model.state_dict().items()};best_epoch=epoch
        if epoch-best_epoch>=9:break
    model.load_state_dict(best);pred=predict(model,xx)
    return pred,best,dict(best_epoch=best_epoch,validation_edits=-rank[0],validation_correct=rank[1],validation_loss=-rank[2],params=sum(p.numel() for p in model.parameters()),seconds=round(time.perf_counter()-start,3))


def run(words,glyphs,baseline,out,epochs,count):
    if not 1<=epochs<=60 or not 0<=count<=1500:raise ValueError('Training budget')
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    rows,integrity=clean(words,glyphs);out.mkdir(parents=True,exist_ok=False)
    all_rows=[];pred={m:{} for m in MODES};selected={};held_ids=set();details=[]
    for i,(tr,va,te,glyph,held) in enumerate(partitions(rows)):
        synth=synthetic_rows(glyph,tr,held,count,i)
        # Exclude artificial inputs identical to ANY validation or test input.
        blocked={r[k] for r in va+te for k in ('raw','visible')}
        synth=[r for r in synth if r['raw'] not in blocked and r['visible'] not in blocked]
        all_rows.extend(te);held_ids.update(r['row']['id'] for r in te if r['label'] in held)
        fr=dict(fold=i,counts=dict(train=len(tr),validation=len(va),test=len(te),glyph=len(glyph),synthetic=len(synth),novel_words=len(held),novel_test=sum(r['label'] in held for r in te)),writers=[len({r['row']['writer_id'] for r in p}) for p in (tr,va,te)],models={})
        for mode in MODES:
            p,weights,stats=train(mode,tr,va,te,glyph,synth,i,epochs)
            ids=[r['row']['id'] for r in te]
            if set(ids)&pred[mode].keys():raise ValueError('Repeated held-out row')
            pred[mode].update(zip(ids,p))
            path=out/f'{mode}-{i}.pt';torch.save(dict(state_dict=weights,alphabet=CHARS,steps=STEPS,feature_version='arc-no-time-v1',mode=mode),path)
            restored=Net();restored.load_state_dict(torch.load(path,weights_only=True,map_location='cpu')['state_dict'],strict=True)
            assert predict(restored,tensors(te)[0])==p
            stats['sha256']=hashlib.sha256(path.read_bytes()).hexdigest();fr['models'][mode]=stats
        choice=min(MODES,key=lambda m:(fr['models'][m]['validation_edits'],-fr['models'][m]['validation_correct'],fr['models'][m]['validation_loss']))
        fr['validation_selected']=choice;selected.update({r['row']['id']:pred[choice][r['row']['id']] for r in te});details.append(fr);print(json.dumps(fr),flush=True)
    ids=[r['row']['id'] for r in all_rows]
    if len(ids)!=len(set(ids)) or set(ids)!={r['row']['id'] for r in rows if r['unit']=='word'}:raise ValueError('Incomplete real-word coverage')
    if not set(ids)<=set(baseline):raise ValueError('Missing paired ML Kit IDs')
    base={k:normalize(baseline[k].get('prediction','')) if isinstance(baseline[k].get('prediction'),str) and not baseline[k].get('error') else '' for k in ids}
    pred.update(mlkit=base,validation_selected=selected)
    groups={'all':all_rows,'joint_novel':[r for r in all_rows if r['row']['id'] in held_ids],'known_words':[r for r in all_rows if r['row']['id'] not in held_ids]}
    report=dict(scope='Exploratory real words from existing nine-word corpus; writer-disjoint folds and separately scored held word subsets. Synthetic glyph composites train only. No timing features, deployment or new external validation.',integrity=integrity,folds=details,groups={g:{m:metrics(rs,[p[r['row']['id']] for r in rs]) for m,p in pred.items()} for g,rs in groups.items()})
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True)


def selftest():
    torch.set_num_threads(2);torch.manual_seed(SEED)
    x=torch.randn(4,STEPS,8);x[:,:,4]=0
    model=Net();logits,glyph=model(x);assert logits.shape==(4,48,len(CHARS)+1) and glyph.shape==(4,33)
    labels=[torch.tensor([2]),torch.tensor([3]),torch.tensor([4]),torch.tensor([5])]
    loss=ctc_loss(logits,labels)+.5*F.cross_entropy(glyph,torch.arange(4));loss.backward();assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    assert decode(torch.nn.functional.one_hot(torch.tensor([[2,2,0,2,3,3]]),len(CHARS)+1).float())==['ааб']
    for i in range(500):
        r=dict(strokes=[[[i,0,0],[i+10,20,1]],[[i+20,10,2]]])
        a,b,v=prepare(r);assert v.shape==(STEPS,8) and np.all(v[:,4]==0)
        q=dict(strokes=[[[0,0,0],[10,20,1]],[[20,10,2]]]);aa,bb,vv=prepare(q);assert a==aa and b==bb and np.array_equal(v,vv)
    print('PASS: 500 translation/no-time features, CTC repeated letters, paired auxiliary gradient and finite shape contract')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for k in ('words','glyphs','baseline','output'):p.add_argument('--'+k,type=Path)
    p.add_argument('--epochs',type=int,default=30);p.add_argument('--synthetic',type=int,default=512)
    a=p.parse_args()
    if a.selftest:selftest()
    elif all((a.words,a.glyphs,a.baseline,a.output)):run(list(load(a.words).values()),list(load(a.glyphs).values()),load(a.baseline),a.output,a.epochs,a.synthetic)
    else:p.error('Missing input/output')
