"""Train two small calibration heads on real annotated notebook word images.
Frozen PP-OCRv6 posteriors, distinct page names and word types across splits.
Not a full recognizer fine-tune or a writer-independent benchmark."""
import argparse, collections, hashlib, io, json, math, time, unicodedata, zipfile
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from notebook_vocabulary_audit import (read_train, inventory, choose, norm, WORD, TRAIN_SHA,
    REVISION, SHA256, VAL_SHA256, SIZE, read_pinned, select, key, member_for, crop_box,
    polygon_status, RangeZip, http_fetch, verify_model, tensor, edit, MODEL_SHA256, MODEL_REVISION)
ALPHA='абвгдеёжзийклмнопрстуфхцчшщъыьэюя'
SEED=2718
MODES=('bias','residual')
MAX_PAGE_COMPRESSED=1500000
MAX_TIME=512


def candidates(data, archive_entries, excluded):
    im={m['id']:m for m in data['images']}
    grouped=collections.defaultdict(list)
    # Check actual archive member size before deterministic page selection.
    for i,a in enumerate(data['annotations']):
        if a['image_id'] in excluded or a['category_id']!=0:continue
        attrs=a.get('attributes');s=attrs.get('translation') if isinstance(attrs,dict) else None
        if not isinstance(s,str):continue
        raw=unicodedata.normalize('NFC',s).strip();ref=norm(raw)
        if not 2<=len(ref)<=24 or not WORD.fullmatch(ref) or any(c not in ALPHA+ALPHA.upper() for c in raw):continue
        m=im[a['image_id']]
        if polygon_status(a.get('segmentation'),m)!='valid':continue
        grouped[m['id']].append((i,a,raw,ref))
    out={}
    for p,rows in grouped.items():
        member=member_for(im[p]['file_name'],archive_entries)
        if member.compress_size<=MAX_PAGE_COMPRESSED:out[p]=(im[p],member,rows)
    return out


def allocate(pool,n_pages,per_page,blocked,domain):
    used=set(blocked);pages=[]
    for p in sorted(pool,key=lambda p:key(domain+':page:'+str(p))):
        meta,member,rows=pool[p];chosen=[];new=set()
        for i,a,raw,ref in sorted(rows,key=lambda a:key(domain+':word:'+str(a[0]))):
            if ref in used or ref in new:continue
            chosen.append((a,raw,ref));new.add(ref)
            if len(chosen)==per_page:break
        if len(chosen)!=per_page:continue
        pages.append((meta,member,chosen));used.update(new)
        if len(pages)==n_pages:break
    if len(pages)!=n_pages:raise ValueError('Insufficient eligible distinct word types')
    return pages,used-set(blocked)


def decode(logp,characters):
    prev=-1;out=[]
    for k in logp.argmax(-1).tolist():
        if k and k!=prev:out.append(characters[k])
        prev=k
    return norm(''.join(out))


def extract(pages,archive,session,decoder,seen):
    from PIL import Image
    out=[]
    Image.MAX_IMAGE_PIXELS=30000000
    characters=decoder.character;indices={c:i for i,c in enumerate(characters)}
    for meta,member,rows in pages:
        raw=archive.read(member);digest=hashlib.sha256(raw).digest()
        if digest in seen['pages']:raise ValueError('Duplicate selected actual page bytes')
        seen['pages'].add(digest)
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image dimensions')
            rgb=im.convert('RGB')
            for a,label,ref in rows:
                crop=rgb.crop(crop_box(a['segmentation'],rgb.width,rgb.height))
                h=hashlib.sha256(str(crop.size).encode()+crop.tobytes()).digest()
                if h in seen['crops']:raise ValueError('Duplicate selected crop bytes')
                seen['crops'].add(h)
                row=dict(ref=ref,logp=None,target=None,baseline='')
                try:x=tensor(crop)
                except ValueError:out.append(row);continue
                z=session.run(None,{'x':x})[0]
                if z.ndim!=3 or z.shape[0]!=1 or z.shape[2]!=len(characters) or not 1<=z.shape[1]<=MAX_TIME or not np.isfinite(z).all() or z.min()<0 or not np.allclose(z.sum(-1),1.,rtol=1e-4,atol=1e-4):
                    raise ValueError('Expected normalized CTC posteriors')
                logp=torch.from_numpy(np.log(np.maximum(z[0],1e-12)).astype(np.float32))
                actual=norm(decoder.decode(z.argmax(axis=2),z.max(axis=2),remove_duplicate=True)[0][0][0])
                if actual!=decode(logp,characters):raise ValueError('Baseline decoder parity')
                targets=[indices[c] for c in label]
                if 0 in targets:raise ValueError('Blank target')
                row.update(logp=logp,target=torch.tensor(targets,dtype=torch.long),baseline=actual)
                out.append(row)
    return out


class Head(nn.Module):
    def __init__(self,mode,ids):
        super().__init__()
        if mode not in MODES:raise ValueError('Unknown head')
        self.mode=mode;self.register_buffer('ids',torch.tensor(ids,dtype=torch.long))
        n=len(ids);self.bias=nn.Parameter(torch.zeros(n))
        if mode=='residual':
            self.weight=nn.Parameter(torch.zeros(n,n))
    def forward(self,logp):
        local=logp.index_select(-1,self.ids)
        delta=self.bias.expand_as(local)
        if self.mode=='residual':
            delta=delta+F.linear(local.clamp(-16,0)/16,self.weight)
        delta=2*torch.tanh(delta)
        z=logp.clone();z[...,self.ids]=local+delta
        return z.log_softmax(-1),delta


def eligible(r):
    if r['logp'] is None:return False
    t=r['target'];return len(t)+int((t[1:]==t[:-1]).sum())<=len(r['logp'])


def batch(rows):
    x=nn.utils.rnn.pad_sequence([r['logp'] for r in rows],batch_first=True)
    lengths=torch.tensor([len(r['logp']) for r in rows],dtype=torch.long)
    target=torch.cat([r['target'] for r in rows]);target_lengths=torch.tensor([len(r['target']) for r in rows])
    return x,lengths,target,target_lengths


def score(rows,head,characters):
    stats=collections.Counter(samples=len(rows));pred=[]
    with torch.inference_mode():
        for r in rows:
            p=r['baseline'] if head is None else '' if r['logp'] is None else decode(head(r['logp'])[0],characters)
            pred.append(p);ref=r['ref'];stats['correct']+=p==ref;stats['edits']+=edit(ref,p);stats['chars']+=len(ref);stats['empty']+=not p;stats['unsupported']+=r['logp'] is None
            stats['fixed']+=p==ref and r['baseline']!=ref;stats['harmed']+=p!=ref and r['baseline']==ref;stats['changed']+=p!=r['baseline']
    return dict(stats,cer=stats['edits']/stats['chars'],exact=stats['correct']/len(rows)),pred


def train(mode,ids,tr,va,characters,epochs):
    torch.manual_seed(SEED);head=Head(mode,ids)
    opt=torch.optim.AdamW(head.parameters(),lr=.01,weight_decay=.005)
    rng=torch.Generator().manual_seed(SEED)
    valid=[r for r in tr if eligible(r)]
    if len(valid)<100:raise ValueError('Too few real training images')
    base,_=score(va,None,characters);zero,_=score(va,head,characters)
    if base!=zero:raise ValueError('Zero head changed baseline')
    best={k:v.detach().clone() for k,v in head.state_dict().items()};best_epoch=0
    rank=(base['edits'],-base['correct'],base['empty']);start=time.perf_counter()
    for epoch in range(1,epochs+1):
        for ids_batch in torch.randperm(len(valid),generator=rng).split(16):
            rows=[valid[i] for i in ids_batch.tolist()];x,l,t,tl=batch(rows)
            opt.zero_grad(set_to_none=True);logp,d=head(x)
            loss=F.ctc_loss(logp.transpose(0,1),t,l,tl,blank=0,zero_infinity=False)+.02*d.square().mean()
            if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
            loss.backward();nn.utils.clip_grad_norm_(head.parameters(),5);opt.step()
        v,_=score(va,head,characters);current=(v['edits'],-v['correct'],v['empty'])
        if current<rank and v['empty']<=base['empty'] and v['harmed']<=v['fixed']:
            rank=current;best_epoch=epoch;best={k:p.detach().clone() for k,p in head.state_dict().items()}
        if epoch-best_epoch>=5:break
    head.load_state_dict(best,strict=True);s,_=score(va,head,characters)
    return head,best,dict(best_epoch=best_epoch,train_usable=len(valid),params=sum(p.numel() for p in head.parameters()),seconds=round(time.perf_counter()-start,3),validation=s)


def run(train_path,val_path,test_path,model_path,out,epochs):
    import onnxruntime as ort
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    if not 1<=epochs<=20:raise ValueError('Epoch budget')
    tr_data=read_train(train_path);va_data=read_pinned(val_path,VAL_SHA256);te_data=read_pinned(test_path,SHA256,SIZE)
    tr_inv,va_inv,te_inv=map(inventory,(tr_data,va_data,te_data))
    names=[v['names'] for v in (tr_inv,va_inv,te_inv)]
    if names[0]&names[1] or names[0]&names[2] or names[1]&names[2]:raise ValueError('Page name overlap')
    excluded_test={m['id'] for m,_ in select(te_data)}|{m['id'] for m,_ in choose(te_data,tr_inv)}
    excluded_val={m['id'] for m,_ in select(va_data)}
    verify_model(model_path);opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(model_path),sess_options=opts,providers=['CPUExecutionProvider'])
    if [v.name for v in session.get_inputs()]!=['x'] or [v.name for v in session.get_outputs()]!=['fetch_name_0']:raise ValueError('Unexpected model graph')
    decoder=CTCLabelDecode(character=session.get_modelmeta().custom_metadata_map['character'].splitlines());characters=decoder.character
    if len(characters)!=852 or len(set(characters))!=len(characters) or any(c not in characters for c in ALPHA+ALPHA.upper()):raise ValueError('Alphabet contract')
    ids=[0]+[characters.index(c) for c in ALPHA+ALPHA.upper()]
    if len(set(ids))!=67:raise ValueError('Blank or alphabet contract')
    seen={'pages':set(),'crops':set()}
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        test,tt=allocate(candidates(te_data,entries,excluded_test),6,24,set(),'head-test-v1')
        val,vt=allocate(candidates(va_data,entries,excluded_val),6,24,tt,'head-val-v1')
        train_pages,rt=allocate(candidates(tr_data,entries,set()),12,36,tt|vt,'head-train-v1')
        assert not rt&vt and not rt&tt and not vt&tt
        del tr_data,va_data,te_data,tr_inv,va_inv,te_inv
        tr=extract(train_pages,archive,session,decoder,seen)
        va=extract(val,archive,session,decoder,seen)
        te=extract(test,archive,session,decoder,seen)
        transport=dict(transferred_bytes=source.used,range_requests=source.requests)
    assert len(tr)==432 and len(va)==144 and len(te)==144
    out.mkdir(parents=True,exist_ok=False)
    base_val,_=score(va,None,characters);base_test,_=score(te,None,characters)
    models={};test_predictions={};start=time.perf_counter()
    for mode in MODES:
        head,state,m=train(mode,ids,tr,va,characters,epochs)
        result,pred=score(te,head,characters);m['test']=result
        path=out/f'{mode}.pt';torch.save(dict(state_dict=state,mode=mode,alphabet=characters,model_sha256=MODEL_SHA256,ids=ids,feature_version='posterior-head-v1'),path)
        restored=Head(mode,ids);restored.load_state_dict(torch.load(path,weights_only=True,map_location='cpu')['state_dict'],strict=True)
        assert score(te,restored,characters)[1]==pred
        m['sha256']=hashlib.sha256(path.read_bytes()).hexdigest();models[mode]=m;test_predictions[mode]=pred
    # Overall candidate selection is validation-only and includes the unmodified model.
    choices={'baseline':base_val,**{k:v['validation'] for k,v in models.items()}}
    selected=min(choices,key=lambda k:(choices[k]['edits'],-choices[k]['correct'],choices[k]['empty'],list(choices).index(k)))
    report=dict(scope='Real school notebook image crops, frozen Medium posterior calibration only. Disjoint exact normalized word types and selected page names/bytes; unknown writer identity and pretraining overlap. No production deployment.',revision=REVISION,training_metadata_sha256=TRAIN_SHA,model_sha256=MODEL_SHA256,model_revision=MODEL_REVISION,train=dict(samples=len(tr),usable=sum(eligible(r) for r in tr),pages=12,unique_types=len(rt)),validation=dict(samples=len(va),pages=6,unique_types=len(vt)),test=dict(samples=len(te),pages=6,unique_types=len(tt)),baseline_validation=base_val,baseline_test=base_test,models=models,validation_selected=selected,selected_test=base_test if selected=='baseline' else models[selected]['test'],train_seconds=round(time.perf_counter()-start,3),**transport)
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report),flush=True)


def selftest():
    torch.set_num_threads(2);torch.manual_seed(SEED)
    chars=['blank','а','б','в'];z=torch.randn(8,4).log_softmax(-1)
    for mode in MODES:
        h=Head(mode,[0,1,2,3]);p,d=h(z);assert torch.allclose(p,z,atol=1e-6) and d.abs().sum()==0
        target=torch.tensor([1,1,2])
        loss=F.ctc_loss(p[:,None,:],target,torch.tensor([8]),torch.tensor([3]),blank=0)
        loss.backward();assert all(v.grad is not None and torch.isfinite(v.grad).all() for v in h.parameters())
        opt=torch.optim.AdamW(h.parameters(),lr=.01);opt.step();assert any(v.detach().abs().sum()>0 for v in h.parameters())
    assert decode(F.one_hot(torch.tensor([1,1,0,1,2,2]),4).float(),chars)=='ааб'
    for n in range(1,201):
        pool={i:(dict(id=i),None,[(j,{},str(j),str(j)) for j in range(i*20,i*20+20)]) for i in range(10)}
        pages,words=allocate(pool,3,5,{str(n)},'selftest')
        assert len(pages)==3 and len(words)==15 and str(n) not in words
        pages2,words2=allocate(pool,3,5,words,'selftest')
        assert len(words2)==15 and not words&words2
    print('PASS: 200 disjoint lexical allocation fixtures, zero-head parity, CTC repeated letters and real gradient updates for both heads')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for k in ('train','validation','test','model','output'):p.add_argument('--'+k,type=Path)
    p.add_argument('--epochs',type=int,default=12);a=p.parse_args()
    if a.selftest:selftest()
    elif all((a.train,a.validation,a.test,a.model,a.output)):run(a.train,a.validation,a.test,a.model,a.output,a.epochs)
    else:p.error('Missing input')
