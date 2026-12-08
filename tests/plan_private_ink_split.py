"""Local-only, stable author partition and exact reference/geometry isolation.
No network, no automatic training, no author names or labels in the report.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

SPLITS=('train','validation','test')
DOMAIN='inkmind-private-author-split-v1:'
MINIMUM={'train':(3,30,20),'validation':(2,10,8),'test':(2,10,8)}


def assign(writer):
    n=int(hashlib.sha256((DOMAIN+writer).encode()).hexdigest()[:16],16)%5
    return 'test' if n==0 else 'validation' if n==1 else 'train'


def tokens(text):
    return tuple(re.findall(r'[^\W_]+',unicodedata.normalize('NFC',text).casefold().replace('ё','е')))


def text_keys(text):
    t=tokens(text)
    if not t:return set()
    return {('full',t)}|{('passage5',t[i:i+5]) for i in range(len(t)-4)}


def shape(row):
    strokes=row['strokes']; points=[p for st in strokes for p in st]
    xs=[p[0] for p in points];ys=[p[1] for p in points]
    xmin,ymin=min(xs),min(ys);scale=max(max(xs)-xmin,max(ys)-ymin)
    scale=scale if scale>0 else 1
    quantized=[[[round((x-xmin)/scale*10000),round((y-ymin)/scale*10000)] for x,y,_ in st] for st in strokes]
    return hashlib.sha256(json.dumps(quantized,separators=(',',':')).encode()).digest()


def plan(rows,language):
    if language not in ('ru','en'):raise ValueError('Unsupported language')
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Merge and validate IDs first')
    # Audit geometry across BOTH languages before filtering a requested language.
    geometry=collections.defaultdict(list)
    for r in rows:geometry[shape(r)].append(r)
    unique=[];copies=conflicts=0
    for g in geometry.values():
        if len({(r['writer_id'],r['language'],r['text']) for r in g})!=1:conflicts+=len(g);continue
        unique.append(min(g,key=lambda r:r['id']));copies+=len(g)-1
    groups={k:[] for k in SPLITS};other=no_tokens=0
    for r in unique:
        if r['language']!=language:other+=1;continue
        keys=text_keys(r['text'])
        if not keys:no_tokens+=1;continue
        groups[assign(r['writer_id'])].append((r,keys))
    blocked=set();retained={};removed={}
    # Held-out text has priority. Never move an author into another partition.
    for k in ('test','validation','train'):
        kept=[(r,keys) for r,keys in groups[k] if not keys&blocked]
        retained[k]=sorted((r for r,_ in kept),key=lambda r:r['id'])
        removed[k]=len(groups[k])-len(kept)
        for _,keys in kept:blocked.update(keys)
    stats={};all_authors=set();all_keys=set();all_shapes=set()
    train_tokens={w for r in retained['train'] for w in tokens(r['text'])}
    val_tokens={w for r in retained['validation'] for w in tokens(r['text'])}
    for k in SPLITS:
        rs=retained[k];authors={r['writer_id'] for r in rs};refs={tokens(r['text']) for r in rs}
        keys=set().union(*(text_keys(r['text']) for r in rs));shapes={shape(r) for r in rs}
        if all_authors&authors or all_keys&keys or all_shapes&shapes:raise ValueError('Partition leakage')
        all_authors.update(authors);all_keys.update(keys);all_shapes.update(shapes)
        prior=train_tokens|val_tokens if k=='test' else train_tokens
        words={w for ref in refs for w in ref}
        n,a,u=len(rs),len(authors),len(refs);ma,mn,mu=MINIMUM[k]
        stats[k]=dict(samples=n,writers=a,unique_normalized_references=u,removed_text_overlap=removed[k],unique_token_types=len(words),
                      absent_from_prior_token_types=len(words-prior) if k!='train' else None,
                      novel_single_word_rows=sum(len(tokens(r['text']))==1 and tokens(r['text'])[0] not in prior for r in rs) if k!='train' else None,
                      minimum_research_gate=a>=ma and n>=mn and u>=mu)
    if len(rows)!=copies+conflicts+other+no_tokens+sum(removed.values())+sum(len(v) for v in retained.values()):raise ValueError('Accounting mismatch')
    report=dict(scope='Local exact normalized reference/5-token passage and quantized scale/translation shape isolation. Stable author hash; not proof of actual author identity, near-duplicate exclusion or sufficient generalization. Token novelty is measured, not enforced for every word.',language=language,assignment_version=DOMAIN,input=len(rows),duplicate_copies=copies,conflicting_geometry=conflicts,other_language=other,nontext_rows=no_tokens,groups=stats,eligible=all(s['minimum_research_gate'] for s in stats.values()))
    return retained,report


def private_output(path):
    parent=path.parent.resolve();target=parent/path.name
    if path.name in ('','.','..') or target.exists() or target.is_symlink():raise FileExistsError('Use a new private output directory')
    if any((p/'.git').exists() for p in (parent,*parent.parents)):raise ValueError('Keep private corpus outside Git')
    return target


def publish(path,parts,report):
    if not report['eligible']:raise ValueError('Insufficient independent local samples; audit only')
    target=private_output(path);target.mkdir(mode=0o700);created=[]
    def write(name,items):
        p=target/name;fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);created.append(p)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            for item in items:f.write(json.dumps(item,ensure_ascii=False,allow_nan=False)+'\n')
            f.flush();os.fsync(f.fileno())
    try:
        for k in SPLITS:write(k+'.jsonl',parts[k])
        write('report.json',[report]);write('COMPLETE',[{'assignment_version':DOMAIN}])
    except BaseException:
        for p in reversed(created):p.unlink(missing_ok=True)
        target.rmdir();raise


def selftest():
    writers={k:[] for k in SPLITS}
    for n in range(1000):
        w=f'fixture_{n}';k=assign(w)
        if len(writers[k])<4:writers[k].append(w)
        if all(len(v)==4 for v in writers.values()):break
    def row(i,w,text,language='ru'):
        return dict(id=f'fixture_{i}',writer_id=w,text=text,language=language,strokes=[[[0,0,0],[1,0,1],[i/1000,1,2]]])
    rows=[row(i+1,w,f'пример задания номер {i} отдельный текст') for i,w in enumerate(w for k in SPLITS for w in writers[k] for _ in range(12))]
    parts,report=plan(rows,'ru');assert report['eligible'] and sum(len(v) for v in parts.values())==144
    assert 'fixture_' not in json.dumps(report) and 'пример' not in json.dumps(report,ensure_ascii=False)
    for i in range(1,201):
        a=row(200+i,writers['train'][0],'Общий ТЕКСТ, Ёлка.');b=row(500+i,writers['test'][0],'общий текст елка')
        c=row(800+i,writers['validation'][0],'в начале один два три четыре пять конец');d=row(1100+i,writers['train'][1],'один два три четыре пять после')
        # Distinct geometry, shared normalized full text and embedded 5-token passage.
        rs,p=plan([a,b,c,d],'ru')
        assert len(rs['test'])==1 and len(rs['validation'])==1 and not rs['train']
        assert p['groups']['train']['removed_text_overlap']==2
        assert plan([d,c,b,a],'ru')==(rs,p)
        clone=dict(a,id='copy',strokes=[[[10,20,0],[12,20,5],[10+2*(200+i)/1000,22,9]]])
        assert plan([a,clone],'ru')[1]['duplicate_copies']==1
        conflict=dict(clone,writer_id=writers['test'][1]);assert plan([a,conflict],'ru')[1]['conflicting_geometry']==2
        assert plan([a,dict(clone,language='en')],'ru')[1]['conflicting_geometry']==2
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'result';publish(p,parts,report)
        assert len(list(p.iterdir()))==5 and (p/'COMPLETE').is_file()
        for k in SPLITS:assert [json.loads(s) for s in (p/(k+'.jsonl')).read_text().splitlines()]==parts[k]
        if os.name=='posix':assert p.stat().st_mode&0o077==0 and all(f.stat().st_mode&0o077==0 for f in p.iterdir())
        for dest,bad in [(p,report),(Path(d)/'too-small',dict(report,eligible=False))]:
            try:publish(dest,parts,bad)
            except (ValueError,FileExistsError):pass
            else:raise AssertionError('Unsafe publication')
        git=Path(d)/'git';git.mkdir();(git/'.git').mkdir()
        try:publish(git/'private',parts,report)
        except ValueError:pass
        else:raise AssertionError('Private corpus allowed inside Git')
    print('PASS: 200 paired text/geometry isolation fixtures, stable author groups, private exclusive publication and research gate')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs='*',type=Path);p.add_argument('--language',choices=('ru','en'));p.add_argument('--output',type=Path);p.add_argument('--authorized-local-use',action='store_true');p.add_argument('--selftest',action='store_true');a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.inputs or not a.language or not a.authorized_local_use:p.error('Explicit local authorization, language and verified JSONL inputs required')
        from merge_verified_ink import merge
        rows,merged=merge(a.inputs);parts,report=plan(rows,a.language)
        report['merge_counts']={k:v for k,v in merged.items() if k!='languages'}
        if a.output:publish(a.output,parts,report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
