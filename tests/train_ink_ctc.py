"""Experimental offline character recognizer for real online handwriting.

Train only on source traces with verified transcriptions. CTC emits character
sequences, not a closed list of nine pangram words. No test writer is used for
training or early stopping. The tiny Russian pilot cannot establish general
recognition quality; the unseen-word protocol explicitly measures that limit.
"""
import argparse
import hashlib
import json
import math
import random
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from ink_benchmark import load, align
from ink_ctc_decode import prefix_beam
from ink_training_integrity import geometry_key, deduplicate
from ink_synthetic_curriculum import curriculum
from ink_geometry_features import geometry_features

ALPHABETS={"ru":" абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
           "en":" abcdefghijklmnopqrstuvwxyz"}
STEPS=256
FEATURES=8
SEED=2718

def sample_indices(strokes, budget=STEPS):
    """Preserve at least one point for dots and both endpoints for every curve."""
    lengths=[len(s) for s in strokes]
    if not lengths or not all(lengths): raise ValueError("Empty stroke")
    minimum=[min(2,n) for n in lengths]
    if sum(minimum)>budget: raise ValueError("Too many strokes for sequence budget")
    extra=budget-sum(minimum)
    weights=[max(0,n-1) for n in lengths]
    if not sum(weights):weights=[1]*len(lengths)
    scale=sum(weights)
    allocation=[extra*w/scale for w in weights]
    slots=[m+int(v) for m,v in zip(minimum,allocation)]
    for i in sorted(range(len(slots)),key=lambda i:(-(allocation[i]%1),i))[:budget-sum(slots)]:
        slots[i]+=1
    result=[]
    offset=0
    for i,(length,count) in enumerate(zip(lengths,slots)):
        for j in range(count):
            index=round(j*(length-1)/max(1,count-1))
            result.append((i,index,offset+index))
        offset+=length
    assert len(result)==budget
    return result

def encode(row,sampling="indices"):
    if sampling=="arc":return torch.tensor(geometry_features(row,STEPS),dtype=torch.float32)
    if sampling!="indices":raise ValueError("Invalid sampling mode")
    # Sampling never interpolates across pen-up boundaries or drops detached dots.
    strokes=row["strokes"]
    pts=[(float(x),float(y),int(t)) for stroke in strokes for x,y,t in stroke]
    if not pts:raise ValueError("Empty strokes")
    xmin=min(p[0] for p in pts);xmax=max(p[0] for p in pts)
    ymin=min(p[1] for p in pts);ymax=max(p[1] for p in pts)
    w=max(1.,xmax-xmin);h=max(1.,ymax-ymin)
    aspect=math.log(w/h)
    out=[];prev=None
    for stroke,index,global_index in sample_indices(strokes):
        x,y,t=pts[global_index]
        xn=(x-xmin)/w;yn=(y-ymin)/h
        if prev is None:dx=dy=dt=0.;up=1.
        else:
            px,py,pt,ps=prev
            up=float(ps!=stroke)
            dx=(x-px)/w;dy=(y-py)/h
            dt=0. if str(row.get('timestamp_source','')).startswith('synthetic') else min(1.,math.log1p(max(0,t-pt))/8.)
        out.append([xn,yn,dx,dy,dt,up,max(-3.,min(3.,aspect))/3.,global_index/max(1,len(pts)-1)])
        prev=(x,y,t,stroke)
    return torch.tensor(out,dtype=torch.float32)

class InkCTC(nn.Module):
    def __init__(self,nchars,encoder='gru'):
        super().__init__()
        self.stem=nn.Sequential(nn.Conv1d(FEATURES,48,5,padding=2),nn.GELU(),
                                nn.Conv1d(48,48,3,padding=1),nn.GELU())
        if encoder not in ('gru','lstm'):raise ValueError('Invalid encoder')
        hidden=64 if encoder=='gru' else 56
        recurrent=nn.GRU if encoder=='gru' else nn.LSTM
        self.encoder=recurrent(48,hidden,num_layers=2,batch_first=True,bidirectional=True,dropout=.15)
        self.head=nn.Linear(2*hidden,nchars+1)
    def forward(self,x):
        x=self.stem(x.transpose(1,2)).transpose(1,2)
        x,_=self.encoder(x)
        return self.head(x).log_softmax(-1)

def decode(logits,alphabet):
    # CTC blank index 0. Collapse repetitions before removing blanks.
    output=[]
    for seq in logits.argmax(-1).cpu().tolist():
        previous=-1;chars=[]
        for k in seq:
            if k!=previous and k!=0:chars.append(alphabet[k-1])
            previous=k
        output.append("".join(chars))
    return output

def normalize(text):
    return " ".join(text.lower().split())

def vocabulary(rows):
    return {w for r in rows for w in normalize(r["text"]).split()}

def partition(rows,unseen_words=False):
    writers=sorted({r["writer_id"] for r in rows},key=lambda w:hashlib.sha256(("ink-split-v1:"+w).encode()).hexdigest())
    if len(writers)<5:raise ValueError("At least five independent writers are required")
    ntest=max(1,len(writers)//5);nval=max(1,len(writers)//5)
    test=set(writers[:ntest]);val=set(writers[ntest:ntest+nval])
    held=set()
    if unseen_words:
        # Select actual WORDS, not whole sentences. Never select by model errors.
        pool=sorted(vocabulary([r for r in rows if r["writer_id"] in test]),key=lambda w:hashlib.sha256(("ink-word-split-v2:"+w).encode()).hexdigest())
        if len(pool)<5:raise ValueError("At least five distinct test words required")
        fraction=.20 if all(len(normalize(r["text"]).split())==1 for r in rows) else .05
        held=set(pool[:max(1,int(len(pool)*fraction))])
    contains=lambda r:bool(set(normalize(r["text"]).split())&held)
    train=[r for r in rows if r["writer_id"] not in test|val and not contains(r)]
    validation=[r for r in rows if r["writer_id"] in val and not contains(r)]
    testing=[r for r in rows if r["writer_id"] in test and (not held or contains(r))]
    if not train or not validation or not testing:raise ValueError("Empty independent split")
    assert not ({r["writer_id"] for r in train}&{r["writer_id"] for r in testing})
    assert not ({r["writer_id"] for r in validation}&{r["writer_id"] for r in testing})
    assert not (held & (vocabulary(train)|vocabulary(validation)))
    groups=[{geometry_key(r) for r in split} for split in (train,validation,testing)]
    assert not (groups[0]&groups[1] or groups[0]&groups[2] or groups[1]&groups[2]), "Geometry leakage"
    return train,validation,testing,sorted(held)

def tensors(rows,alphabet,sampling="indices"):
    lookup={c:i+1 for i,c in enumerate(alphabet)}
    x=torch.stack([encode(r,sampling) for r in rows])
    labels=[torch.tensor([lookup[c] for c in normalize(r["text"])],dtype=torch.long) for r in rows]
    return x,labels

def augment_features(x):
    # Train-only mild affine shear and vertical scaling. Preserve stroke markers,
    # timestamps and ordering. Never count these transformations as human data.
    y=x.clone()
    shear=(torch.rand((len(x),1),device=x.device)-.5)*.16
    vertical=.92+torch.rand((len(x),1),device=x.device)*.16
    y[:,:,1]=vertical*x[:,:,1]+shear*(x[:,:,0]-.5)
    y[:,:,3]=vertical*x[:,:,3]+shear*x[:,:,2]
    # Some tablets and imported trajectories lack reliable timing. Train a
    # minority of complete examples without time, not with invented timestamps.
    missing_time=torch.rand(len(x),device=x.device)<.20
    y[missing_time,:,4]=0
    return y

def batch_loss(model,x,labels):
    logits=model(x).transpose(0,1)
    return F.ctc_loss(logits,torch.cat(labels),torch.full((len(labels),),STEPS,dtype=torch.long),
                      torch.tensor([len(y) for y in labels]),blank=0,zero_infinity=False)

def evaluate(model,x,rows,alphabet,mode="greedy"):
    model.eval()
    with torch.no_grad():
        predictions=[]
        for i in range(0,len(x),32):
            logits=model(x[i:i+32])
            if mode=="beam":predictions.extend(prefix_beam(seq,alphabet) for seq in logits.cpu().tolist())
            else:predictions.extend(decode(logits,alphabet))
    report=score_transcripts(rows,predictions)
    return report,[dict(id=r["id"],prediction=p) for r,p in zip(rows,predictions)]

def score_transcripts(rows,predictions):
    """Report word and character errors and per-writer exact accuracy.
    References are lowercased, whitespace-normalized; digits and punctuation are
    excluded by the current sequence alphabet, not claimed as supported.
    """
    if not rows or len(rows)!=len(predictions):raise ValueError("Missing or extra predictions")
    total_char=errors=correct=total_words=word_errors=0
    writers={}
    for r,p in zip(rows,predictions):
        ref=normalize(r["text"]);pred=p
        s,d,i=align(ref,pred)
        errors+=s+d+i;total_char+=len(ref);correct+=pred==ref
        ws,wd,wi=align(ref.split(),pred.split())
        total_words+=len(ref.split());word_errors+=ws+wd+wi
        w=writers.setdefault(r["writer_id"],dict(samples=0,exact_correct=0,reference_words=0,word_errors=0))
        w["samples"]+=1;w["exact_correct"]+=int(pred==ref);w["reference_words"]+=len(ref.split());w["word_errors"]+=ws+wd+wi
    for w in writers.values():
        w["exact_accuracy"]=w["exact_correct"]/w["samples"]
        w["wer"]=w["word_errors"]/max(1,w["reference_words"])
    return dict(samples=len(rows),exact_correct=correct,exact_accuracy=correct/len(rows),
                character_errors=errors,reference_characters=total_char,cer=errors/max(1,total_char),
                word_errors=word_errors,reference_words=total_words,wer=word_errors/max(1,total_words),
                per_writer=writers,macro_writer_exact_accuracy=sum(w["exact_accuracy"] for w in writers.values())/len(writers),
                scope="Lowercase alphabet; raw prediction exact/CER, split word WER; not case, numeral, or punctuation accuracy")

def train_protocol(rows,alphabet,out,name,epochs,unseen_words,characters,character_epochs,synthetic_count=0,synthetic_epochs=3,synthetic_replay_weight=0.,sampling="indices",encoder="gru"):
    torch.manual_seed(SEED);random.seed(SEED)
    train,val,test,held=partition(rows,unseen_words)
    tx,ty=tensors(train,alphabet,sampling);vx,vy=tensors(val,alphabet,sampling);xx,xy=tensors(test,alphabet,sampling)
    model=InkCTC(len(alphabet),encoder);optim=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.0001)
    # Character pretraining is restricted to training writers, never validation/test authors.
    training_writers={r["writer_id"] for r in train}
    held_geometry={geometry_key(r) for r in val+test}
    glyphs=[r for r in characters if r["writer_id"] in training_writers and geometry_key(r) not in held_geometry and r.get("sample_unit")=="isolated_character"
            and len(normalize(r["text"]))==1 and normalize(r["text"]) in alphabet
            and all(r["strokes"]) and sum(min(2,len(stroke)) for stroke in r["strokes"])<=STEPS]
    glyphs,glyph_integrity=deduplicate(glyphs)
    gx=gy=None
    if glyphs and character_epochs:
        gx,gy=tensors(glyphs,alphabet,sampling)
        for epoch in range(1,character_epochs+1):
            model.train();order=torch.randperm(len(glyphs));total=0.
            for start in range(0,len(glyphs),32):
                ids=order[start:start+32];labels=[gy[i] for i in ids.tolist()]
                optim.zero_grad(set_to_none=True)
                loss=batch_loss(model,augment_features(gx[ids]),labels)
                if not torch.isfinite(loss):raise RuntimeError("Nonfinite character pretraining loss")
                loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);optim.step()
                total+=float(loss.detach())*len(ids)
            print(json.dumps(dict(protocol=name,phase="real_isolated_character_pretraining",epoch=epoch,loss=total/len(glyphs))),flush=True)
        optim=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    # Synthetic curriculum is generated only AFTER the human split and glyph
    # deduplication. Never use it in validation, checkpoint selection or scoring.
    synthetic=curriculum(glyphs,training_writers,held,synthetic_count,SEED) if "ё" in alphabet and synthetic_count else []
    assert all(r["kind"]=="synthetic" and r["writer_id"] in training_writers for r in synthetic)
    assert not (set(held)&vocabulary(synthetic))
    if synthetic:
        sx,sy=tensors(synthetic,alphabet,sampling)
        for epoch in range(1,synthetic_epochs+1):
            model.train();order=torch.randperm(len(synthetic));total=0.
            for start in range(0,len(synthetic),32):
                ids=order[start:start+32];labels=[sy[i] for i in ids.tolist()]
                optim.zero_grad(set_to_none=True)
                loss=batch_loss(model,augment_features(sx[ids]),labels)
                # Retain genuine word trajectories while learning artificial combinations.
                ri=torch.randint(len(train),(min(12,len(train)),))
                loss=loss+.5*batch_loss(model,augment_features(tx[ri]),[ty[i] for i in ri.tolist()])
                if not torch.isfinite(loss):raise RuntimeError("Nonfinite synthetic training loss")
                loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);optim.step()
                total+=float(loss.detach())*len(ids)
            print(json.dumps(dict(protocol=name,phase="synthetic_curriculum_with_real_replay",epoch=epoch,loss=total/len(synthetic))),flush=True)
        optim=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    best=float("inf");checkpoint=None;best_epoch=0;replay_batches=0;synthetic_replay_batches=0
    scheduler=torch.optim.lr_scheduler.ReduceLROnPlateau(optim,mode="min",factor=.5,patience=6,min_lr=.00008)
    for epoch in range(1,epochs+1):
        model.train()
        order=torch.randperm(len(train))
        for start in range(0,len(train),24):
            ids=order[start:start+24];labels=[ty[i] for i in ids.tolist()]
            optim.zero_grad(set_to_none=True)
            loss=batch_loss(model,augment_features(tx[ids]),labels)
            # Replay only training authors' real isolated letters to reduce forgetting.
            if gx is not None and (start//24)%4==0:
                gi=torch.randint(len(glyphs),(min(16,len(glyphs)),))
                loss=loss+.25*batch_loss(model,augment_features(gx[gi]),[gy[i] for i in gi.tolist()])
                replay_batches+=1
            # Retain broad character sequences during adaptation to genuine cursive.
            # Artificial rows are from training authors only; never use test text.
            if synthetic and synthetic_replay_weight>0 and (start//24)%2==0:
                si=torch.randint(len(synthetic),(min(12,len(synthetic)),))
                loss=loss+synthetic_replay_weight*batch_loss(model,augment_features(sx[si]),[sy[i] for i in si.tolist()])
                synthetic_replay_batches+=1
            if not torch.isfinite(loss):raise RuntimeError("Nonfinite training loss")
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),5.);optim.step()
        model.eval()
        with torch.no_grad():
            validation=float(batch_loss(model,vx,vy))
        scheduler.step(validation)
        if validation<best:
            best=validation;best_epoch=epoch
            checkpoint={k:v.detach().clone() for k,v in model.state_dict().items()}
        if epoch%10==0 or epoch==1:print(json.dumps(dict(protocol=name,epoch=epoch,validation_loss=validation)),flush=True)
        if epoch-best_epoch>=15:break
    if checkpoint is None:raise RuntimeError("No validation checkpoint")
    model.load_state_dict(checkpoint)
    # Decoder selection uses validation writers only; test scores cannot choose the model.
    validation_modes={mode:evaluate(model,vx,val,alphabet,mode)[0] for mode in ("greedy","beam")}
    chosen=max(validation_modes,key=lambda mode:(validation_modes[mode]["exact_accuracy"],-validation_modes[mode]["cer"],mode=="greedy"))
    report,predictions=evaluate(model,xx,test,alphabet,chosen)
    report.update(decoder=chosen,validation_decoders=validation_modes)
    model_file=out/(name+".pt")
    torch.save(dict(state_dict=checkpoint,alphabet=alphabet,steps=STEPS,features=FEATURES,seed=SEED,encoder=encoder,feature_version="arc-length-v1" if sampling=="arc" else "stroke-endpoints-v2",decoder=chosen),model_file)
    with (out/(name+"-predictions.jsonl")).open("w",encoding="utf-8") as f:
        for record in predictions:f.write(json.dumps(record,ensure_ascii=False)+"\n")
    report.update(protocol=name,sampling=sampling,encoder=encoder,train_samples=len(train),validation_samples=len(val),test_samples=len(test),
        train_writers=sorted({r["writer_id"] for r in train}),validation_writers=sorted({r["writer_id"] for r in val}),
        test_writers=sorted({r["writer_id"] for r in test}),heldout_words=held,test_ids=[r["id"] for r in test],best_epoch=best_epoch,validation_loss=best,
        train_unique_words=len(vocabulary(train)),test_unique_words=len(vocabulary(test)),
        unseen_test_words=len(vocabulary(test)-vocabulary(train)-vocabulary(val)),
        pretraining_glyph_samples=len(glyphs),pretraining_glyph_epochs=character_epochs if glyphs else 0,
        glyph_integrity=glyph_integrity,replay_batches=replay_batches,
        synthetic_replay_weight=synthetic_replay_weight,synthetic_replay_batches=synthetic_replay_batches,
        synthetic_train_samples=len(synthetic),synthetic_unique_texts=len({r["text"] for r in synthetic}),
        synthetic_epochs=synthetic_epochs if synthetic else 0,
        synthetic_scope="Artificial glyph compositions only; excluded from all evaluation and human counts.",
        train_augmentation='mild affine shear and scale; 20% full-example timestamp dropout',
        parameters=sum(p.numel() for p in model.parameters()),model_bytes=model_file.stat().st_size,
        unseen_characters=sorted(set("".join(normalize(r["text"]) for r in test))-set("".join(normalize(r["text"]) for r in train))),
        unseen_characters_after_glyph_pretraining=sorted(set("".join(normalize(r["text"]) for r in test))-set("".join(normalize(r["text"]) for r in train+(glyphs if gx is not None else [])))))
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--corpus",required=True);p.add_argument("--output",required=True)
    p.add_argument("--language",choices=["ru","en"],default="ru")
    p.add_argument("--epochs",type=int,default=60)
    p.add_argument("--characters")
    p.add_argument("--character-epochs",type=int,default=8)
    p.add_argument("--synthetic-count",type=int,default=2000)
    p.add_argument("--synthetic-epochs",type=int,default=3)
    p.add_argument("--synthetic-replay-weight",type=float,default=0.)
    p.add_argument("--sampling",choices=["indices","arc"],default="indices")
    p.add_argument("--encoder",choices=["gru","lstm"],default="gru")
    a=p.parse_args()
    if not 0<=a.synthetic_count<=10000 or not 0<=a.synthetic_epochs<=20:p.error("Synthetic training budget exceeded")
    if not 0<=a.synthetic_replay_weight<=1:p.error("Synthetic replay weight must be between zero and one")
    if not 1<=a.epochs<=150 or not 0<=a.character_epochs<=40:p.error("Training epoch budget exceeded")
    if not a.synthetic_epochs:a.synthetic_count=0
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    alphabet=ALPHABETS[a.language]
    all_rows=list(load(a.corpus).values())
    characters=[r for r in load(a.characters).values() if r["kind"]=="human" and r.get("language","ru")==a.language] if a.characters else []
    rows=[r for r in all_rows if r["kind"]=="human" and r.get("language","ru")==a.language
          and normalize(r["text"]) and set(normalize(r["text"]))<=set(alphabet) and len(normalize(r["text"]))<STEPS//2
          and sum(min(2,len(stroke)) for stroke in r["strokes"])<=STEPS and all(r["strokes"])]
    rows,integrity=deduplicate(rows)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if not rows:raise SystemExit("No usable real handwriting")
    report=dict(language=a.language,source_samples=len(all_rows),usable_human_samples=len(rows),
                unique_reference_texts=len({normalize(r["text"]) for r in rows}),geometry_integrity=integrity,
                scope="Experimental character CTC, not a production replacement. No test writer in training.")
    for name,holdout in [("writer_holdout",False),("writer_and_word_holdout",True)]:
        report[name]=train_protocol(rows,alphabet,out,name,a.epochs,holdout,characters,a.character_epochs,a.synthetic_count,a.synthetic_epochs,a.synthetic_replay_weight,a.sampling,a.encoder)
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
