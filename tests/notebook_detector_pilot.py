"""Pinned detector-only validation on real notebooks. Aggregate geometry evidence only."""
import argparse
import collections
import hashlib
import io
import json
import math
import re
import statistics
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def page_key(value):
    return hashlib.sha256(('inkmind-mobile-v1:'+str(value)).encode()).hexdigest()


def choose_pages(data, polygon_status, crop_box, count=12):
    # Reproduce the four-page mobile layout selection before extending it.
    images={x['id']:x for x in data['images']}
    grouped=collections.defaultdict(list)
    eligible=collections.Counter()
    for ann in data['annotations']:
        meta=images[ann['image_id']]
        text=(ann.get('attributes') or {}).get('translation')
        if ann['category_id']!=0 or not isinstance(text,str) or not re.search(r'[а-яё]',text,re.I) or polygon_status(ann.get('segmentation'),meta)!='valid':
            continue
        x,y,X,Y=crop_box(ann['segmentation'],meta['width'],meta['height'])
        grouped[meta['id']].append((x,y,X,Y))
        if X-x>=Y-y and Y-y>=8 and X-x<=20*(Y-y):
            eligible[meta['id']]+=1
    ids=sorted((p for p,n in eligible.items() if n>=6),key=page_key)[:count]
    if len(ids)!=count or not 4<=count<=12:
        raise ValueError('Insufficient fixed validation pages')
    return [(images[p],grouped[p]) for p in ids]


def scale_page(rgb, words):
    w,h=rgb.size
    if not 0<w*h<=30_000_000 or not 1<=len(words)<=1000:
        raise ValueError('Page bounds')
    scale=min(1.0,math.sqrt(4_000_000/(w*h)))
    nw,nh=math.floor(w*scale),math.floor(h*scale)
    if min(nw,nh)<64 or nw*nh>4_000_000:
        raise ValueError('Scaled page bounds')
    truth=[]
    for x,y,X,Y in words:
        if not (0<=x<X<=w and 0<=y<Y<=h):raise ValueError('Word box bounds')
        truth.append((x*nw//w,y*nh//h,min(nw,(X*nw+w-1)//w),min(nh,(Y*nh+h-1)//h)))
    bgr=np.asarray(rgb.resize((nw,nh),Image.Resampling.LANCZOS),dtype=np.uint8)[:,:,::-1].copy()
    return bgr,truth


def score_page(words, boxes, width, height):
    if not 1<=len(words)<=1000 or min(width,height)<1 or width*height>4_000_000:
        raise ValueError('Geometry workload bounds')
    rects=np.asarray(words,dtype=np.float64)
    if rects.shape!=(len(words),4) or not np.isfinite(rects).all() or (rects[:,0]<0).any() or (rects[:,1]<0).any() or (rects[:,2]>width).any() or (rects[:,3]>height).any() or (rects[:,2]<=rects[:,0]).any() or (rects[:,3]<=rects[:,1]).any():
        raise ValueError('Invalid ground truth')
    a=np.asarray([] if boxes is None else boxes,dtype=np.float32)
    if a.size==0:a=np.empty((0,4,2),dtype=np.float32)
    if a.ndim!=3 or a.shape[1:]!=(4,2) or len(a)>1000 or not np.isfinite(a).all() or (np.abs(a)>4*max(width,height)).any():
        raise ValueError('Invalid detector geometry')
    quads=[]
    for q in a:
        hull=cv2.convexHull(q)
        if len(hull)!=4 or cv2.contourArea(hull)<=0:
            raise ValueError('Degenerate detector quad')
        quads.append(hull)
    if len(a):
        bounds=np.column_stack((a[:,:,0].min(1),a[:,:,1].min(1),a[:,:,0].max(1),a[:,:,1].max(1)))
    else:bounds=np.empty((0,4))
    totals=collections.Counter(pages=1,word_boxes=len(words),detections=len(a),empty_pages=int(len(a)==0))
    touched=set()
    for l,t,r,b in rects:
        area=(r-l)*(b-t)
        overlaps=np.maximum(0,np.minimum(r,bounds[:,2])-np.maximum(l,bounds[:,0]))*np.maximum(0,np.minimum(b,bounds[:,3])-np.maximum(t,bounds[:,1]))
        bbox_best=float(overlaps.max()/area) if len(overlaps) else 0.0
        poly_best=0.0;matches=0
        word=np.asarray([[l,t],[r,t],[r,b],[l,b]],dtype=np.float32)
        for i in np.flatnonzero(overlaps>0):
            hit,_=cv2.intersectConvexConvex(word,quads[i]);ratio=max(0.0,min(1.0,float(hit)/area))
            if ratio>=.5:touched.add(int(i))
            if ratio>=.95-1e-6:matches+=1
            poly_best=max(poly_best,ratio)
        totals['bbox_95']+=int(bbox_best>=.95-1e-6)
        for name,limit in (('polygon_50',.5),('polygon_80',.8),('polygon_95',.95)):
            totals[name]+=int(poly_best>=limit-1e-6)
        totals['duplicate_95']+=int(matches>1)
    totals['complete_bbox_pages']=int(totals['bbox_95']==len(words))
    totals['complete_polygon_pages']=int(totals['polygon_95']==len(words))
    totals['detections_without_50pct_word_overlap']=len(a)-len(touched)
    return totals


def summarize(counts, times):
    if not counts['pages'] or not counts['word_boxes'] or len(times)!=counts['pages']:
        raise ValueError('Empty coverage evaluation')
    return dict(counts, **{k+'_coverage':counts[k]/counts['word_boxes'] for k in ('bbox_95','polygon_50','polygon_80','polygon_95')},
                latency_median_ms=statistics.median(times),latency_max_ms=max(times))


def evaluate(data, engine, archive, select, box, polygon_status, member_for, count=12):
    selected=select(data,polygon_status,box,count)
    from photo_detector_padding import PROFILES,expand,metrics
    first=collections.Counter();all_pages=collections.Counter();first_times=[];times=[]
    padding_counts={k:collections.Counter() for k in PROFILES};padding_times={k:[] for k in PROFILES}
    raw_regions=collections.Counter();padding_regions={k:collections.Counter() for k in PROFILES};paired={k:collections.Counter() for k in PROFILES}
    entries=archive.infolist()
    Image.MAX_IMAGE_PIXELS=30_000_000
    for index,(meta,words) in enumerate(selected):
        raw=archive.read(member_for(meta['file_name'],entries))
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=(meta['width'],meta['height']) or im.width*im.height>30_000_000:raise ValueError('Image dimensions mismatch')
            bgr,truth=scale_page(im.convert('RGB'),words)
        start=time.perf_counter()
        result=engine(bgr,use_det=True,use_cls=False,use_rec=False)
        elapsed=(time.perf_counter()-start)*1000
        if not hasattr(result,'boxes'):raise RuntimeError('Unexpected detector output')
        w,h=bgr.shape[1],bgr.shape[0]
        scored=score_page(truth,result.boxes,w,h);all_pages.update(scored);times.append(elapsed)
        raw_regions.update(metrics(result.boxes,w,h))
        for k in PROFILES:
            start=time.perf_counter()
            try:expanded=expand(result.boxes,k)
            except ValueError:expanded=result.boxes;paired[k]['fallback_pages']+=1
            padding_times[k].append((time.perf_counter()-start)*1000)
            c=score_page(truth,expanded,w,h);padding_counts[k].update(c);padding_regions[k].update(metrics(expanded,w,h))
            delta=c['polygon_95']-scored['polygon_95']
            paired[k]['improved' if delta>0 else 'regressed' if delta<0 else 'unchanged']+=1
        if index<4:first.update(scored);first_times.append(elapsed)
    padding={}
    for k in PROFILES:
        # Times here are only quad expansion; geometry scoring is not deployment cost.
        summary=summarize(padding_counts[k],padding_times[k])
        summary['expansion_median_ms']=summary.pop('latency_median_ms');summary['expansion_max_ms']=summary.pop('latency_max_ms')
        padding[k]=dict(coverage=summary,regions=dict(padding_regions[k]),paired=dict(paired[k]),
                        total_region_area_ratio=padding_regions[k]['area_sum']/raw_regions['area_sum'] if raw_regions['area_sum'] else None)
    return dict(first_four=summarize(first,first_times),all=summarize(all_pages,times),raw_regions=dict(raw_regions),padding_profiles=padding,
                scope='Detector only. Same first-four selection and 4MP word-box scaling as projection audit. AABB coverage is optimistic; polygon coverage is stricter. Detections without overlapping eligible Russian word boxes are not necessarily false positives. No OCR, reading order, device or writer independence claim.')


def selftest():
    def quad(l,t,r,b):return [[l,t],[r,t],[r,b],[l,b]]
    rng=np.random.default_rng(2078)
    for _ in range(500):
        l,t=map(int,rng.integers(0,200,size=2));w,h=map(int,rng.integers(8,80,size=2));cut=int(rng.integers(0,w+1))
        boxes=[quad(l,t,l+w,h+t)] if cut==0 else [quad(l,t,l+cut,t+h)]
        result=score_page([(l,t,l+w,t+h)],boxes,400,400)
        ratio=1 if cut==0 else cut/w
        for name,threshold in [('bbox_95',.95),('polygon_50',.5),('polygon_80',.8),('polygon_95',.95)]:
            assert result[name]==int(ratio>=threshold-1e-6),(ratio,name,result)
    diamond=[[[50,0],[100,50],[50,100],[0,50]]]
    r=score_page([(0,0,100,100)],diamond,100,100)
    assert r['bbox_95']==1 and r['polygon_50']==1 and r['polygon_95']==0
    assert score_page([(0,0,100,20)],[quad(0,0,50,20),quad(50,0,100,20)],100,100)['polygon_95']==0
    r=score_page([(0,0,100,20)],[quad(0,0,100,20)]*2,100,100)
    assert r['duplicate_95']==1 and r['polygon_95']==1
    assert score_page([(0,0,100,20)],None,100,100)['empty_pages']==1
    for invalid in ([[[0,0],[0,0],[2,2],[0,2]]],[[[0,0],[1,0],[float('nan'),1],[0,1]]], [quad(0,0,10,10)]*1001):
        try:score_page([(0,0,10,10)],invalid,100,100)
        except ValueError:pass
        else:raise AssertionError('Invalid geometry accepted')
    # Exercise deterministic selection, actual image decode/resize, and scoring adapter with fake inference.
    from types import SimpleNamespace
    data=dict(images=[dict(id=i,file_name=str(i)+'.png',width=100,height=100) for i in range(15)],
              annotations=[dict(image_id=i,category_id=0,segmentation=[10,10,60,20],attributes={'translation':'тест'}) for i in range(15) for j in range(6)])
    status=lambda s,m:'valid';box=lambda s,w,h:tuple(s)
    chosen=choose_pages(data,status,box)
    assert len(chosen)==12 and chosen[:4]==choose_pages(data,status,box,4)
    assert chosen==choose_pages(dict(data,images=list(reversed(data['images']))),status,box)
    payload=io.BytesIO();Image.new('RGB',(100,100),'white').save(payload,format='PNG')
    zip_bytes=io.BytesIO()
    with zipfile.ZipFile(zip_bytes,'w') as z:
        for m in data['images']:z.writestr(m['file_name'],payload.getvalue())
    with zipfile.ZipFile(zip_bytes) as z:
        def engine(image,**options):
            assert image.shape==(100,100,3) and options==dict(use_det=True,use_cls=False,use_rec=False)
            return SimpleNamespace(boxes=[quad(10,10,60,20)])
        report=evaluate(data,engine,z,choose_pages,box,status,lambda name,entries:next(e for e in entries if e.filename==name))
    assert report['first_four']['word_boxes']==24 and report['all']['word_boxes']==72
    assert report['all']['polygon_95_coverage']==1 and report['first_four']['pages']==4
    assert all(p['coverage']['polygon_95_coverage']==1 and p['paired']['unchanged']==12 and p['total_region_area_ratio']>1 for p in report['padding_profiles'].values())
    print('PASS: 500 randomized coverage cases, rotated/split/duplicate/empty/invalid boxes, deterministic 12-page adapter')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for name in ('annotations','det','rec','output'):p.add_argument('--'+name,type=Path)
    args=p.parse_args()
    if args.selftest:selftest();return
    if not all((args.annotations,args.det,args.rec,args.output)):p.error('Supply pinned inputs and output')
    from probe_school_notebooks import read_pinned,VAL_SHA256,audit,polygon_status
    from notebook_crop_pilot import crop_box,member_for
    from notebook_range_zip import RangeZip,http_fetch
    from run_hwr200_page_benchmark import build_ocr,sha256,DET_SHA256,REC_SHA256
    if sha256(args.det)!=DET_SHA256 or sha256(args.rec)!=REC_SHA256:raise ValueError('Model checksum mismatch')
    data=read_pinned(args.annotations,VAL_SHA256);audit(data)
    engine=build_ocr(args.det,args.rec)
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        report=evaluate(data,engine,archive,choose_pages,crop_box,polygon_status,member_for)
        report.update(transferred_bytes=source.used,range_requests=source.requests,detector_sha256=DET_SHA256,split='validation')
    if report['first_four']['word_boxes']!=582:raise ValueError('Projection comparison denominator changed')
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


if __name__=='__main__':main()
