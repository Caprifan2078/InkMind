"""Use frozen word CTC checkpoints only to rescore existing ML Kit alternatives."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import torch
from torch.nn import functional as F
from ink_benchmark import load
from train_connected_aux import CHARS, ALPHABET, STEPS, MODES, Net, clean, partitions, normalize, tensors, metrics

RULES=tuple((mode,power,margin,penalty) for mode in MODES for power in (0,1) for margin in (.25,1.,2.) for penalty in (0.,.5))


def ranked(record):
    if not isinstance(record,dict) or record.get('error') or not isinstance(record.get('prediction'),str):
        return '',[]
    base=normalize(record['prediction'])
    values=record.get('candidates')
    values=values[:12] if isinstance(values,list) else []
    candidates=list(dict.fromkeys(normalize(t) for t in [base]+values if isinstance(t,str) and t.strip()))[:5]
    # Preserve unsupported original output, not a silently altered transcription.
    if not base or len(base)>32 or not set(base)<=set(ALPHABET):
        return base,[]
    return base,[c for c in candidates if c and len(c)<=32 and set(c)<=set(ALPHABET)]


def score_candidates(logits,candidates):
    if not candidates:return {}
    if logits.ndim!=2 or logits.shape[1]!=len(CHARS)+1 or not torch.isfinite(logits).all():
        raise ValueError('Bad checkpoint output')
    labels=[torch.tensor([CHARS.index(c)+1 for c in s],dtype=torch.long) for s in candidates]
    lengths=torch.tensor([len(y) for y in labels])
    # Negative CTC loss = summed log likelihood over all valid alignments.
    # No reference label is used; candidates originate from ML Kit.
    log_probs=logits[:,None,:].expand(-1,len(labels),-1).contiguous()
    values=-F.ctc_loss(log_probs,torch.cat(labels),torch.full((len(labels),),len(logits),dtype=torch.long),lengths,blank=0,reduction='none',zero_infinity=False)
    return {s:float(v) for s,v in zip(candidates,values) if math.isfinite(float(v))}


def propose(base,candidates,scores,rule):
    mode,power,margin,penalty=rule
    if base not in scores.get(mode,{}) or len(candidates)<2:return base
    scores=scores[mode]
    def value(c):return scores[c]/len(c)**power-penalty*candidates.index(c)
    usable=[c for c in candidates if c in scores]
    if not usable:return base
    best=max(usable,key=lambda c:(value(c),c==base,-candidates.index(c)))
    return best if value(best)-value(base)>margin else base


def evaluate(rows,records,rule):
    pred=[];base=[];fixed=harmed=changed=oracle=0
    for r in rows:
        rec=records[r['row']['id']];a=rec['base'];b=propose(a,rec['candidates'],rec['scores'],rule) if rule is not None else a
        t=r['label'];base.append(a);pred.append(b);fixed+=a!=t and b==t;harmed+=a==t and b!=t;changed+=a!=b;oracle+=t==a or t in rec['candidates']
    result=metrics(rows,pred);result.update(fixed=fixed,harmed=harmed,changed=changed,oracle=oracle)
    return result,pred


def choose(rows,records):
    baseline,_=evaluate(rows,records,None)
    possible=[]
    for rule in RULES:
        s,_=evaluate(rows,records,rule)
        if s['fixed']>=2 and s['fixed']>=3*s['harmed'] and s['correct']>baseline['correct'] and s['edits']<=baseline['edits'] and s['word_errors']<=baseline['word_errors']:
            possible.append((rule,s))
    return min(possible,key=lambda v:(-v[1]['correct'],v[1]['harmed'],v[1]['edits'],RULES.index(v[0])))[0] if possible else None


def load_model(folder,report,fold,mode):
    path=folder/f'{mode}-{fold}.pt'; expected=report['folds'][fold]['models'][mode]['sha256']
    if path.stat().st_size>4*1024*1024 or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('Frozen checkpoint hash mismatch')
    p=torch.load(path,weights_only=True,map_location='cpu')
    if p.get('mode')!=mode or p.get('alphabet')!=CHARS or p.get('steps')!=STEPS or p.get('feature_version')!='arc-no-time-v1':raise ValueError('Checkpoint contract')
    model=Net();model.load_state_dict(p['state_dict'],strict=True);model.eval();return model


def run(words,glyphs,baseline,folder,output):
    torch.set_num_threads(2)
    if (folder/'report.json').stat().st_size>2*1024*1024:raise ValueError('Report size')
    frozen=json.loads((folder/'report.json').read_text(encoding='utf-8'))
    rows,integrity=clean(words,glyphs)
    if frozen['integrity']!=integrity or len(frozen['folds'])!=5:raise ValueError('Corpus or fold mismatch')
    all_rows=[];all_pred=[];all_base=[];held_ids=set();details=[];all_records={}
    for i,(tr,va,te,glyph,held) in enumerate(partitions(rows)):
        expected=frozen['folds'][i]
        if expected['fold']!=i or expected['counts']['train']!=len(tr) or expected['counts']['validation']!=len(va) or expected['counts']['test']!=len(te) or expected['counts']['glyph']!=len(glyph):raise ValueError('Frozen fold counts changed')
        records={}
        for r in va+te:
            ident=r['row']['id']
            if ident not in baseline:raise ValueError('Missing paired ML Kit record')
            base,candidates=ranked(baseline[ident]);records[ident]=dict(base=base,candidates=candidates,scores={})
        for mode in MODES:
            model=load_model(folder,frozen,i,mode)
            x,_=tensors(va+te)
            with torch.inference_mode():
                for offset in range(0,len(x),32):
                    logits=model(x[offset:offset+32])[0]
                    for r,z in zip((va+te)[offset:offset+32],logits):
                        rec=records[r['row']['id']];rec['scores'][mode]=score_candidates(z,rec['candidates'])
        rule=choose(va,records)
        vbase,_=evaluate(va,records,None);vselected,_=evaluate(va,records,rule)
        tb,b=evaluate(te,records,None);ts,p=evaluate(te,records,rule)
        details.append(dict(fold=i,rule=list(rule) if rule else 'baseline',validation_baseline=vbase,validation_selected=vselected,test_baseline=tb,test_selected=ts))
        all_rows.extend(te);all_pred.extend(p);all_base.extend(b);held_ids.update(r['row']['id'] for r in te if r['label'] in held)
        for r in te:
            ident=r['row']['id']
            if ident in all_records:raise ValueError('Repeated test')
            all_records[ident]=records[ident]
    if len(all_rows)!=len([r for r in rows if r['unit']=='word']):raise ValueError('Incomplete test coverage')
    groups={}
    for group,idx in [('all',list(range(len(all_rows)))),('joint_novel',[i for i,r in enumerate(all_rows) if r['row']['id'] in held_ids]),('known_words',[i for i,r in enumerate(all_rows) if r['row']['id'] not in held_ids])]:
        rs=[all_rows[i] for i in idx];b=[all_base[i] for i in idx];p=[all_pred[i] for i in idx]
        fixed=sum(a!=r['label'] and z==r['label'] for r,a,z in zip(rs,b,p));harmed=sum(a==r['label'] and z!=r['label'] for r,a,z in zip(rs,b,p))
        groups[group]=dict(baseline=metrics(rs,b),selected=metrics(rs,p),fixed=fixed,harmed=harmed,changed=sum(a!=z for a,z in zip(b,p)),candidate_oracle=sum(r['label']==all_records[r['row']['id']]['base'] or r['label'] in all_records[r['row']['id']]['candidates'] for r in rs))
    report=dict(scope='Exploratory frozen CTC likelihood rescoring of existing ML Kit candidates; same nine-word corpus, validation-only policy choice. No new weights, no automatic promotion. Candidate oracle is not accuracy.',integrity=integrity,groups=groups,folds=details)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True)


def selftest():
    assert ranked({'prediction':' МАМА ','candidates':['рама','мама',None,'тест','тест']})==('мама',['мама','рама','тест'])
    assert ranked({'prediction':'x=2','candidates':['мама']})==('x=2',[])
    assert ranked({'error':'timeout','prediction':'мама'})==('',[])
    z=torch.full((4,len(CHARS)+1),-20.)
    z[0,2]=0.;z[1,0]=0.;z[2,2]=0.;z[3,3]=0.
    scores=score_candidates(z.log_softmax(-1),['ааб','аб','а','б'])
    assert scores['ааб']>scores['аб'] and scores['ааб']>scores['а']
    # Compare against explicit enumeration of CTC paths on 4 frames/3 symbols.
    import itertools
    logp=torch.log_softmax(torch.tensor([[1.,2.,3.],[2.,1.,0.],[1.,0.,2.],[3.,1.,2.]]),-1)
    for target in ('а','б','аа','аб','ба','бб'):
        probabilities=[]
        for path in itertools.product(range(3),repeat=4):
            out=[];prev=-1
            for k in path:
                if k and k!=prev:out.append('аб'[k-1])
                prev=k
            if ''.join(out)==target:probabilities.append(sum(float(logp[i,k]) for i,k in enumerate(path)))
        full=torch.full((4,len(CHARS)+1),-100.)
        full[:,0]=logp[:,0];full[:,2]=logp[:,1];full[:,3]=logp[:,2]
        actual=score_candidates(full,[target])[target]
        expected=torch.logsumexp(torch.tensor(probabilities),0).item()
        assert abs(actual-expected)<1e-5,(target,actual,expected)
    rule=('ctc',1,.25,0.)
    assert propose('мама',['мама','рама'],{'ctc':{'мама':-8.,'рама':-3.}},rule)=='рама'
    assert propose('мама',['мама','рама'],{'ctc':{'мама':-8.,'рама':-7.5}},rule)=='мама'
    rows=[dict(row={'id':str(i)},label='рама') for i in range(6)]
    records={str(i):dict(base='мама',candidates=['мама','рама'],scores={'ctc':{'мама':-10.,'рама':-1.}}) for i in range(6)}
    assert choose(rows,records) is not None
    assert choose([dict(r,label='мама') for r in rows],records) is None
    print('PASS: exact CTC path enumeration, repeated letters, unsupported candidate fallback and validation harm gate')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for k in ('words','glyphs','baseline','weights','output'):p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    elif all((a.words,a.glyphs,a.baseline,a.weights,a.output)):run(list(load(a.words).values()),list(load(a.glyphs).values()),load(a.baseline),a.weights,a.output)
    else:p.error('Missing input/output')
