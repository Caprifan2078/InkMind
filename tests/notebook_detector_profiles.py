"""Paired native OCR detector settings; research only, no automatic promotion."""
import argparse, collections, hashlib, json, statistics, time
from pathlib import Path

PROFILES = {'native': {}, 'tight': {'Det.unclip_ratio': 1.2}, 'no_dilation': {'Det.use_dilation': False}}

def choose_confirmation(rows, discovery, order_confirmation, n=6):
    """Exclude all explicitly selected earlier pages; no label-dependent selection."""
    excluded={r['image'] for r in discovery+order_confirmation}
    chosen=[]
    for condition in ('scan','dark','light'):
        pool=[r for r in rows if r['condition']==condition and r['image'] not in excluded]
        pool.sort(key=lambda r:hashlib.sha256(('inkmind-detector-confirm-v1:'+Path(r['image']).name).encode()).hexdigest())
        first=[];extra=[];writers=set()
        for row in pool:
            if row['writer'] in writers:extra.append(row)
            else:first.append(row);writers.add(row['writer'])
        part=(first+extra)[:n]
        if len(part)!=n:raise ValueError('Insufficient confirmation pages')
        chosen.extend(part)
    if len({r['image'] for r in chosen})!=3*n or any(r['image'] in excluded for r in chosen):
        raise ValueError('Confirmation overlap')
    return chosen,len(excluded)


def evaluate(rows, engines, load_image, normalize, distance):
    if not 1 <= len(rows) <= 36 or tuple(engines) != tuple(PROFILES):
        raise ValueError('Invalid paired workload')
    totals = {k: collections.Counter() for k in engines}
    timings = {k: [] for k in engines}
    paired = {k: collections.Counter() for k in list(engines)[1:]}
    names = tuple(engines)
    conditions=collections.defaultdict(lambda:{k:collections.Counter() for k in names})
    writer_deltas=collections.defaultdict(lambda:collections.Counter())
    for i, row in enumerate(rows):
        image = load_image(row['image'])
        ref = normalize(row['reference'])
        if not ref or not ref.split():
            raise ValueError('Empty reference')
        scores = {}
        for k in names[i % len(names):] + names[:i % len(names)]:
            start = time.perf_counter()
            try:
                result = engines[k](image.copy(), use_det=True, use_cls=False, use_rec=True)
                values = getattr(result, 'txts', None)
                if values is not None and (not isinstance(values, (tuple, list)) or not all(isinstance(t, str) for t in values)):
                    raise ValueError('Unexpected OCR text')
                pred = normalize(' '.join(values or []))
            except Exception:
                pred = ''
                totals[k]['inference_errors'] += 1
            timings[k].append((time.perf_counter() - start) * 1000)
            ce, we = distance(ref, pred), distance(ref.split(), pred.split())
            scores[k] = (ce, we)
            c = totals[k]
            record=dict(pages=1, reference_characters=len(ref), reference_words=len(ref.split()),
                        character_errors=ce, word_errors=we, empty_pages=int(not pred))
            c.update(record)
            conditions[row.get('condition','fixture')][k].update(record)
        for k in paired:
            writer_deltas[row.get('writer','fixture')][k]+=scores[k][0]-scores['native'][0]
            for j, metric in enumerate(('character', 'word')):
                a, b = scores['native'][j], scores[k][j]
                paired[k][metric + ('_improved' if b < a else '_regressed' if b > a else '_unchanged')] += 1
    report = {}
    for k, c in totals.items():
        if c['pages'] != len(rows) or c['empty_pages'] == len(rows):
            raise ValueError('No valid OCR evidence for ' + k)
        report[k] = dict(c, cer=c['character_errors']/c['reference_characters'],
                         wer=c['word_errors']/c['reference_words'], median_ms=statistics.median(timings[k]))
    by_condition={}
    for condition,profiles in conditions.items():
        by_condition[condition]={k:dict(c,cer=c['character_errors']/c['reference_characters'],
                                        wer=c['word_errors']/c['reference_words']) for k,c in profiles.items()}
    writers={k:dict(improved=sum(c[k]<0 for c in writer_deltas.values()),
                    regressed=sum(c[k]>0 for c in writer_deltas.values()),
                    unchanged=sum(c[k]==0 for c in writer_deltas.values())) for k in paired}
    return dict(pages=len(rows), profiles=report, paired={k: dict(v) for k,v in paired.items()},
                by_condition=by_condition, paired_writers=writers,
                settings=PROFILES, scope='Paired native OCR and frozen weights. No blind evaluation or deployment claim.')


def selftest():
    from types import SimpleNamespace
    class Image:
        def copy(self): return Image()
    def distance(a,b):
        v=list(range(len(b)+1))
        for i,x in enumerate(a,1):
            w=[i]
            for j,y in enumerate(b,1):w.append(min(v[j]+1,w[-1]+1,v[j-1]+(x!=y)))
            v=w
        return v[-1]
    calls=[]
    def engine(k,text):
        def call(image,**opts):
            assert opts==dict(use_det=True,use_cls=False,use_rec=True)
            calls.append(k)
            return SimpleNamespace(txts=[text])
        return call
    rows=[dict(image='fixture',reference='тест мир') for _ in range(9)]
    engines={k:engine(k,t) for k,t in zip(PROFILES,('тест мир','тес мир','тест'))}
    r=evaluate(rows,engines,lambda _:Image(),str.strip,distance)
    assert r['profiles']['native']['cer']==0
    assert r['profiles']['tight']['character_errors']==9
    assert r['profiles']['no_dilation']['word_errors']==9
    assert r['paired']['tight']['character_regressed']==9
    assert calls[:9]==['native','tight','no_dilation','tight','no_dilation','native','no_dilation','native','tight']
    try:evaluate(rows,dict(engines,tight=engine('tight','')),lambda _:Image(),str.strip,distance)
    except ValueError:pass
    else:raise AssertionError('Empty profile accepted')
    assert r['by_condition']['fixture']['tight']['character_errors']==9
    assert r['paired_writers']['tight']['regressed']==1
    fixture=[dict(image=Path(f'{c}-{i}.png'),writer=i%12,condition=c)
             for c in ('scan','dark','light') for i in range(30)]
    discovery=[r for r in fixture if int(r['image'].stem.split('-')[-1])<6]
    order=[r for r in fixture if 6<=int(r['image'].stem.split('-')[-1])<18]
    selected,excluded=choose_confirmation(fixture,discovery,order)
    assert excluded==54 and len(selected)==18
    assert selected==choose_confirmation(list(reversed(fixture)),discovery,order)[0]
    assert not {x['image'] for x in selected}&{x['image'] for x in discovery+order}
    try:choose_confirmation(discovery+order,discovery,order)
    except ValueError:pass
    else:raise AssertionError('Insufficient disjoint pages accepted')
    print('PASS: paired scoring, rotated order, native calls, missing evidence rejection, deterministic disjoint confirmation selection')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for n in ('dataset-root','det','tiny','medium','output'):p.add_argument('--'+n,type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.dataset_root,a.det,a.tiny,a.medium,a.output)):p.error('Supply pinned paths')
    import numpy as np
    from PIL import Image
    from run_hwr200_page_benchmark import load_rows,build_ocr,normalize,edit_distance,sha256,DET_SHA256,REC_SHA256,DATASET_REVISION
    from notebook_medium_page_pilot import choose,choose_order_confirmation
    from notebook_crop_pilot import fetch_medium,MEDIUM_SHA256
    if sha256(a.det)!=DET_SHA256 or sha256(a.tiny)!=REC_SHA256:raise ValueError('Model checksum mismatch')
    evidence=fetch_medium(a.medium)
    if sha256(a.medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
    rows,_=load_rows(a.dataset_root)
    selected,excluded=choose_confirmation(rows,choose(rows),choose_order_confirmation(rows))
    if excluded!=54 or len(selected)!=18:raise ValueError('Confirmation scope changed')
    def load(path):
        with Image.open(path) as im:
            if not 0<im.width*im.height<=30_000_000:raise ValueError('Page size')
            return np.asarray(im.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
    Image.MAX_IMAGE_PIXELS=30_000_000
    engines={k:build_ocr(a.det,a.medium,overrides=v) for k,v in PROFILES.items()}
    report=evaluate(selected,engines,load,normalize,edit_distance)
    report.update(dataset_revision=DATASET_REVISION,medium_model=evidence,detector_sha256=DET_SHA256,writers=len({r['writer'] for r in selected}),excluded_prior_pages=excluded,scope='18 pages disjoint from explicitly selected 18 discovery and 36 order-confirmation pages. Same corpus, possible writer/passage/pretraining and other benchmark overlap; not a blind test.')
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))

if __name__=='__main__':main()
