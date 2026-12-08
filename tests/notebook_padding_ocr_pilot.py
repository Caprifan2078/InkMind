"""Exploratory paired page OCR with bounded detector padding. No deployment."""
import argparse, collections, json, statistics, time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from photo_detector_padding import PROFILES, expand, quads

NAMES=('raw','pad12','pad24')


def perspective_crop(image,quad):
    # Identical warp in all profiles. Preserve order, never mutate the detector output.
    q=np.asarray(quad,dtype=np.float32)
    if q.shape!=(4,2) or not np.isfinite(q).all() or not cv2.isContourConvex(q):
        raise ValueError('Invalid crop geometry')
    w=int(round(max(np.linalg.norm(q[1]-q[0]),np.linalg.norm(q[2]-q[3]))))
    h=int(round(max(np.linalg.norm(q[3]-q[0]),np.linalg.norm(q[2]-q[1]))))
    if min(w,h)<2 or max(w,h)>12000 or w*h>4_000_000:
        raise ValueError('Crop limits')
    dst=np.asarray([[0,0],[w-1,0],[w-1,h-1],[0,h-1]],dtype=np.float32)
    crop=cv2.warpPerspective(image,cv2.getPerspectiveTransform(q,dst),(w,h),
                             flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    if h/w>=1.5:crop=np.rot90(crop).copy()
    return crop


def recognize_regions(image,boxes,recognizer,min_score):
    # Keep native region ordering; do not sort using ground truth.
    boxes=quads(boxes)
    if len(boxes)>160:raise ValueError('Page region budget')
    texts=[];errors=0;empty=0
    for box in boxes:
        try:
            crop=perspective_crop(image,box)
            out=recognizer(crop,use_det=False,use_cls=False,use_rec=True)
            values=getattr(out,'txts',None);scores=getattr(out,'scores',None)
            if values is None or scores is None or len(values)!=1 or len(scores)!=1:
                if values is not None and len(values):raise ValueError('Unexpected recognition shape')
                text=''
            else:
                score=float(scores[0])
                if not np.isfinite(score) or not isinstance(values[0],str):raise ValueError('Invalid recognition result')
                text=values[0].strip() if score>=min_score else ''
        except Exception:
            text='';errors+=1
        empty+=int(not text);texts.append(text)
    return ' '.join(x for x in texts if x),errors,empty


def measure(rows,engine,normalize,distance):
    if not rows or len(rows)>36:raise ValueError('Page count')
    threshold=float(engine.text_score)
    if not 0<=threshold<=1:raise ValueError('Invalid recognition threshold')
    totals={k:collections.Counter() for k in ('native',)+NAMES}
    times={k:[] for k in totals};pairs={k:collections.Counter() for k in ('pad12','pad24')}
    baseline=collections.Counter();det_times=[]
    Image.MAX_IMAGE_PIXELS=30_000_000
    for i,row in enumerate(rows):
        with Image.open(row['image']) as im:
            if not 0<im.width*im.height<=30_000_000:raise ValueError('Page size')
            image=np.asarray(im.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
        ref=normalize(row['reference'])
        if not ref:raise ValueError('Empty reference')
        start=time.perf_counter();native=engine(image.copy(),use_det=True,use_cls=False,use_rec=True)
        native_text=normalize(' '.join(getattr(native,'txts',None) or []))
        times['native'].append((time.perf_counter()-start)*1000)
        start=time.perf_counter();det=engine(image.copy(),use_det=True,use_cls=False,use_rec=False)
        det_times.append((time.perf_counter()-start)*1000)
        if not hasattr(det,'boxes'):raise ValueError('Missing detector output')
        boxes=quads(det.boxes)
        variants={'raw':boxes,**{k:expand(boxes,k) for k in PROFILES}}
        outputs={'native':native_text};region_counts={'native':(0,0)}
        order=NAMES[i%3:]+NAMES[:i%3]
        for k in order:
            start=time.perf_counter();text,errors,empty=recognize_regions(image,variants[k],engine,threshold)
            times[k].append((time.perf_counter()-start)*1000)
            outputs[k]=normalize(text);region_counts[k]=(errors,empty)
        baseline['exact_native_reconstruction']+=int(outputs['raw']==native_text)
        baseline['raw_native_character_distance']+=distance(outputs['raw'],native_text)
        scores={}
        for k,text in outputs.items():
            ce=distance(ref,text);we=distance(ref.split(),text.split());scores[k]=(ce,we)
            c=totals[k];c['pages']+=1;c['reference_characters']+=len(ref);c['reference_words']+=len(ref.split())
            c['character_errors']+=ce;c['word_errors']+=we;c['empty_pages']+=int(not text)
            c['region_errors']+=region_counts[k][0];c['empty_regions']+=region_counts[k][1]
            if k!='native':c['regions']+=len(boxes)
        for k in pairs:
            for j,metric in enumerate(('character','word')):
                a,b=scores['raw'][j],scores[k][j]
                pairs[k][metric+('_improved' if b<a else '_regressed' if b>a else '_unchanged')]+=1
    if totals['raw']['empty_pages']==len(rows) or totals['native']['empty_pages']==len(rows):
        raise ValueError('No valid page recognition evidence')
    report={}
    for k,c in totals.items():
        report[k]=dict(c,cer=c['character_errors']/c['reference_characters'],wer=c['word_errors']/c['reference_words'],
                       latency_median_ms=statistics.median(times[k]))
    return dict(pages=len(rows),profiles=report,paired={k:dict(v) for k,v in pairs.items()},
                adapter_parity=dict(baseline),detector_median_ms=statistics.median(det_times),
                scope='Exploratory paired OCR on previously observed pages. Native full pipeline is a separate baseline; raw/padded use identical perspective crop and per-region recognition, fixed detector order. Adapter parity explicitly measured; not automatic promotion or device claim.')


def selftest():
    import tempfile
    from types import SimpleNamespace
    from run_hwr200_page_benchmark import normalize,edit_distance
    image=np.full((100,160,3),255,dtype=np.uint8)
    q=np.asarray([[20,20],[120,20],[120,40],[20,40]],dtype=np.float32)
    image[20:41,20:121]=0
    original=image.copy()
    assert perspective_crop(image,q).shape==(20,100,3)
    assert np.array_equal(image,original)
    for bad in (q*0,[[0,0],[0,1],[1,1],[1,0]]):
        try:perspective_crop(image,bad)
        except ValueError:pass
        else:raise AssertionError('Invalid crop accepted')
    class Engine:
        text_score=.5
        def __call__(self,img,use_det,use_cls,use_rec):
            assert not use_cls
            if use_det:return SimpleNamespace(boxes=[q],txts=('тест',) if use_rec else None)
            return SimpleNamespace(txts=('тест',),scores=(.9,))
    engine=Engine()
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'page.png';Image.fromarray(image).save(path)
        rows=[dict(image=path,reference='тест') for _ in range(3)]
        report=measure(rows,engine,normalize,edit_distance)
    assert report['adapter_parity']['exact_native_reconstruction']==3
    assert all(v['cer']==0 and v['pages']==3 for v in report['profiles'].values())
    assert all(v['character_unchanged']==3 for v in report['paired'].values())
    print('PASS: perspective crop, immutable source, malformed geometry, paired OCR adapter and baseline parity fixture')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for name in ('dataset-root','det','tiny','medium','output'):p.add_argument('--'+name,type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.dataset_root,a.det,a.tiny,a.medium,a.output)):p.error('Supply pinned inputs')
    from run_hwr200_page_benchmark import load_rows,build_ocr,normalize,edit_distance,sha256,DET_SHA256,REC_SHA256,DATASET_REVISION
    from notebook_medium_page_pilot import choose
    from notebook_crop_pilot import fetch_medium,MEDIUM_SHA256
    if sha256(a.det)!=DET_SHA256 or sha256(a.tiny)!=REC_SHA256:raise ValueError('Model checksum mismatch')
    evidence=fetch_medium(a.medium)
    if sha256(a.medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
    rows,_=load_rows(a.dataset_root)
    selected=choose(rows,n=3)
    report=measure(selected,build_ocr(a.det,a.medium),normalize,edit_distance)
    report.update(dataset_revision=DATASET_REVISION,medium_model=evidence,detector_sha256=DET_SHA256,
                  writers=len({r['writer'] for r in selected}))
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


if __name__=='__main__':main()
