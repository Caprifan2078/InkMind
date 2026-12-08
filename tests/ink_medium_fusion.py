"""Research-only paired Digital Ink + frozen Medium image OCR; no app deployment."""
import argparse
import collections
import hashlib
import json
import math
import re
import time
import unicodedata
from pathlib import Path

MODEL_SIZE = 62764959
MODEL_SHA256 = '997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0'
MODEL_REVISION = '4f35024ef590b24c12101abfa5184c7fbb5f7299'
PENS = (2, 4, 6)
POLICIES = ('baseline', 'agreement', 'agreement_high', 'two_families', 'fallback')


def norm(value):
    if not isinstance(value, str) or len(value) > 1024:
        return ''
    return ' '.join(re.findall(r'[^\W\d_]+|\d+', unicodedata.normalize('NFC', value).lower()))


def ranked(record):
    if not isinstance(record, dict) or record.get('error') or not norm(record.get('prediction')):
        return []
    extra = record.get('candidates', [])
    if not isinstance(extra, list):
        extra = []
    return list(dict.fromkeys(filter(None, map(norm, [record['prediction']] + extra[:10]))))[:5]


def decide(base, views):
    a = ranked(base)
    primary = a[0] if a else ''
    alternatives = base.get('variants', {}) if isinstance(base, dict) else {}
    if not isinstance(alternatives, dict):
        alternatives = {}
    digital = [ranked(alternatives.get(k)) for k in ('denseGeometry', 'localWritingArea')]
    valid = []
    for p in PENS:
        item = views.get(p, {})
        text, confidence = norm(item.get('prediction')), item.get('confidence')
        if text and isinstance(confidence, (int, float)) and math.isfinite(confidence) and 0 <= confidence <= 1:
            valid.append((text, confidence))
    counts = collections.Counter(t for t, _ in valid)
    winner, votes = min(counts.items(), key=lambda item: (-item[1], item[0])) if counts else ('', 0)
    agreed = votes >= 2 and winner in a
    strong = agreed and min(c for t, c in valid if t == winner) >= .9
    both = votes >= 2 and any(d and d[0] == winner for d in digital)
    return {'baseline': primary, 'agreement': winner if agreed else primary,
            'agreement_high': winner if strong else primary,
            'two_families': winner if primary and both else primary,
            'fallback': winner if not primary and votes == 3 else primary}, set(a + [x for d in digital for x in d] + [t for t, _ in valid])


def edit(a, b):
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1]+1, row[j]+1, row[j-1]+(x != y)))
        row = nxt
    return row[-1]


def measure(rows, policy):
    c = collections.Counter(samples=len(rows))
    for r in rows:
        truth, base, pred = r['truth'], r['choices']['baseline'], r['choices'][policy] if isinstance(policy, str) else r['choices'][r['chosen']]
        c['correct'] += pred == truth
        c['baseline_correct'] += base == truth
        c['fixed'] += pred == truth and base != truth
        c['harmed'] += pred != truth and base == truth
        c['changed'] += pred != base
        c['empty'] += not pred
        c['chars'] += len(truth)
        c['edits'] += edit(truth, pred)
        c['word_errors'] += edit(truth.split(), pred.split())
        c['oracle'] += truth in r['pool']
    return dict(c, accuracy=c['correct']/len(rows), cer=c['edits']/c['chars'], wer=c['word_errors']/len(rows)) if rows else dict(c)


def group_folds(values, domain):
    values = sorted(set(values), key=lambda x: hashlib.sha256((domain+':'+x).encode()).hexdigest())
    if len(values) < 6:
        raise ValueError('Insufficient group diversity')
    return {v: i % 3 for i, v in enumerate(values)}


def crossfit(rows):
    """Nine joint cells: every test sample is unseen by both writer and word in calibration."""
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate row')
    w = group_folds((r['writer'] for r in rows), 'writer-v1')
    t = group_folds((r['truth'] for r in rows), 'word-v1')
    out, folds = [], []
    for i in range(3):
        for j in range(3):
            cal = [r for r in rows if w[r['writer']] != i and t[r['truth']] != j]
            held = [r for r in rows if w[r['writer']] == i and t[r['truth']] == j]
            if not held:
                continue
            if not cal or {r['writer'] for r in cal} & {r['writer'] for r in held} or {r['truth'] for r in cal} & {r['truth'] for r in held}:
                raise ValueError('Invalid joint fold')
            base = measure(cal, 'baseline')
            stats = {p: measure(cal, p) for p in POLICIES}
            eligible = [p for p in POLICIES[1:] if stats[p]['fixed'] >= 2 and stats[p]['fixed'] >= 3*stats[p]['harmed'] and stats[p]['correct'] > base['correct'] and stats[p]['edits'] <= base['edits'] and stats[p]['word_errors'] <= base['word_errors']]
            chosen = min(eligible, key=lambda p: (-stats[p]['correct'], stats[p]['harmed'], stats[p]['edits'], POLICIES.index(p))) if eligible else 'baseline'
            out.extend(dict(r, chosen=chosen) for r in held)
            folds.append(dict(cell=[i,j], calibration=len(cal), held=len(held), policy=chosen, baseline=measure(held,'baseline'), selected=measure(held,chosen)))
    if len(out) != len(rows) or {r['id'] for r in out} != {r['id'] for r in rows}:
        raise ValueError('Incomplete held-out coverage')
    return dict(baseline=measure(out,'baseline'), selected=measure(out,None), folds=folds)


def render(strokes, pen):
    from PIL import Image, ImageDraw
    if not strokes or any(not s for s in strokes) or sum(map(len,strokes)) > 100000:
        raise ValueError('Invalid strokes')
    pts = [p for st in strokes for p in st]
    if any(len(p)<2 or not all(math.isfinite(x) for x in p[:2]) for p in pts):
        raise ValueError('Invalid coordinates')
    xs,ys = [p[0] for p in pts],[p[1] for p in pts]
    xmin,ymin=min(xs),min(ys)
    w,h = max(xs)-xmin,max(ys)-ymin
    if max(w,h)>1000000:
        raise ValueError('Invalid extent')
    s=min(48/max(h,1),1000/max(w,1)); margin=8; aa=2
    width,height=math.ceil(w*s)+2*margin,math.ceil(h*s)+2*margin
    im=Image.new('RGB',(width*aa,height*aa),'white'); draw=ImageDraw.Draw(im)
    for st in strokes:
        coords=[((x-xmin)*s*aa+margin*aa,(y-ymin)*s*aa+margin*aa) for x,y,*_ in st]
        if len(coords)>1: draw.line(coords,fill='black',width=pen*aa,joint='curve')
        for x,y in (coords[0],coords[-1]):
            d=pen*aa/2; draw.ellipse((x-d,y-d,x+d,y+d),fill='black')
    return im.resize((width,height),Image.Resampling.LANCZOS)


def tensor(image):
    import cv2
    import numpy as np
    w,h=image.size
    resized=(48*w+h-1)//h
    padded=(max(640,72*w//h)+7)//8*8
    if not 1<=h<=w or resized>1365 or padded>2048:
        raise ValueError('Outside native crop contract')
    bgr=np.asarray(image,dtype=np.uint8)[:,:,::-1].copy()
    pixels=cv2.resize(bgr,(resized,48)).astype(np.float32).transpose(2,0,1)/255
    result=np.zeros((1,3,48,padded),dtype=np.float32)
    result[0,:,:,:resized]=(pixels-.5)/.5
    return result


def verify_model(path, size=MODEL_SIZE, expected=MODEL_SHA256):
    if path.stat().st_size != size:raise ValueError('Pinned model size mismatch')
    h=hashlib.sha256(); count=0
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(262144),b''):
            count+=len(chunk)
            if count>size:raise ValueError('Pinned model size mismatch')
            h.update(chunk)
    if count!=size or h.hexdigest()!=expected:raise ValueError('Pinned model SHA-256 mismatch')


def run(corpus, baseline, model, output):
    import numpy as np
    import onnxruntime as ort
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    from ink_benchmark import load
    from ink_training_integrity import deduplicate
    verify_model(model)
    raw=load(corpus); rows,integrity=deduplicate([r for r in raw.values() if r['kind']=='human' and r.get('language','ru')=='ru'])
    if len(rows)!=318 or any(not norm(r['text']) or ' ' in norm(r['text']) for r in rows):
        raise ValueError('Unexpected corpus')
    mlkit=load(baseline)
    if any(r['id'] not in mlkit for r in rows):raise ValueError('Missing paired baseline')
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=opts,providers=['CPUExecutionProvider'])
    if [v.name for v in session.get_inputs()]!=['x'] or [v.name for v in session.get_outputs()]!=['fetch_name_0']:
        raise ValueError('Unexpected graph')
    decoder=CTCLabelDecode(character=session.get_modelmeta().custom_metadata_map['character'].splitlines())
    if len(decoder.character)!=852:raise ValueError('Unexpected alphabet')
    records=[]; latency=[]; unsupported=collections.Counter(); image_exact=collections.Counter()
    for row in rows:
        views={}; truth=norm(row['text'])
        for pen in PENS:
            image=render(row['strokes'],pen)
            try:x=tensor(image)
            except ValueError:unsupported[pen]+=1;continue
            start=time.perf_counter(); scores=session.run(None,{'x':x})[0];latency.append((time.perf_counter()-start)*1000)
            if scores.ndim!=3 or scores.shape[0]!=1 or scores.shape[2]!=852 or not np.isfinite(scores).all():raise ValueError('Invalid output')
            decoded=decoder.decode(scores.argmax(axis=2),scores.max(axis=2),remove_duplicate=True)[0][0]
            text,conf=decoded[0],float(decoded[1]); views[pen]=dict(prediction=text,confidence=conf)
            image_exact[pen]+=norm(text)==truth
        choices,pool=decide(mlkit[row['id']],views)
        records.append(dict(id=row['id'],writer=row['writer_id'],truth=truth,choices=choices,pool=pool))
    report=dict(scope='Exploratory reused nine-word human corpus; joint writer+word calibration exclusion; not external validation. Raster inputs reconstructed from traces; no neural weights trained or deployed.',model_sha256=MODEL_SHA256,model_revision=MODEL_REVISION,integrity=integrity,writers=len({r['writer'] for r in records}),words=len({r['truth'] for r in records}),image_exact=dict(image_exact),unsupported=dict(unsupported),median_inference_ms=float(np.median(latency)) if latency else None,fixed_policies={p:measure(records,p) for p in POLICIES},joint_holdout=crossfit(records))
    output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


def selftest():
    import random
    import numpy as np
    rng=random.Random(87)
    base={'prediction':'рама','candidates':['мама'],'variants':{'denseGeometry':{'prediction':'мама'}}}
    views={p:{'prediction':'мама','confidence':.95} for p in PENS}
    ch,pool=decide(base,views); assert ch['baseline']=='рама' and ch['agreement_high']=='мама' and ch['two_families']=='мама' and 'мама' in pool
    assert decide({'error':'timeout','prediction':'рама'},views)[0]['fallback']=='мама'
    assert decide(base,{2:views[2]})[0]['agreement']=='рама'
    assert decide(base,{p:{'prediction':'мама','confidence':float('nan')} for p in PENS})[0]['agreement']=='рама'
    for _ in range(1000):
        a=''.join(rng.choices('аёж',k=rng.randrange(20))); b=''.join(rng.choices('аёж',k=rng.randrange(20)))
        assert edit(a,b)==edit(b,a) and abs(len(a)-len(b))<=edit(a,b)<=max(len(a),len(b))
    rows=[]
    for i in range(12):
        for j in range(9):
            truth=f'слово{j}'; choices={p:truth for p in POLICIES};choices['baseline']='ошибка'
            rows.append(dict(id=f'{i}/{j}',writer=f'w{i}',truth=truth,choices=choices,pool={truth}))
    result=crossfit(rows);assert result['selected']['correct']==108 and result['baseline']['correct']==0
    assert sum(f['held'] for f in result['folds'])==108
    assert all(f['policy']!='baseline' for f in result['folds'])
    for row in rows:
        row['choices']={p:'ошибка' for p in POLICIES};row['choices']['baseline']=row['truth']
    assert crossfit(rows)['selected']['correct']==108 and all(f['policy']=='baseline' for f in crossfit(rows)['folds'])
    from PIL import ImageChops
    strokes=[[[0,0,0],[0,20,1]],[[40,0,2],[40,20,3]]]
    for pen in PENS:
        im=render(strokes,pen); shifted=render([[[x+100,y-20,t] for x,y,t in st] for st in strokes],pen)
        assert ImageChops.difference(im,shifted).getbbox() is None
        assert im.getpixel((im.width//2,im.height//2))==(255,255,255)
        x=tensor(im);assert x.shape==(1,3,48,640) and np.isfinite(x).all() and x.min()>=-1 and x.max()<=1
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        model=Path(d)/'fixture';model.write_bytes(b'abc'); digest=hashlib.sha256(b'abc').hexdigest()
        verify_model(model,3,digest)
        for size,sha in ((2,digest),(3,'0'*64),(4,digest)):
            try:verify_model(model,size,sha)
            except ValueError:pass
            else:raise AssertionError('Accepted unpinned weights')
    print('PASS: 1000 Unicode edit pairs; 108 joint held-out rows, harm fallback, pen gaps, translation, native tensor and model hash contracts')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for key in ('corpus','baseline','model','output'):p.add_argument('--'+key,type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    elif all((a.corpus,a.baseline,a.model,a.output)):run(a.corpus,a.baseline,a.model,a.output)
    else:p.error('Missing paired input paths')
