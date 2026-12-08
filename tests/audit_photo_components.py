"""Score Java component proposals on real word boxes; upload only aggregate metrics."""
import argparse
import collections
import json
import math
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from photo_component_profiles import rectangle_unclip,contour_reference,overlap_metrics


def score(truth, quads):
    if not 1 <= len(truth) <= 1000 or len(quads) > 1000:
        raise ValueError('Geometry workload')
    a = np.asarray(quads, dtype=np.float32).reshape(-1, 4, 2)
    if not np.isfinite(a).all() or any(not cv2.isContourConvex(q) or cv2.contourArea(q) <= 0 for q in a):
        raise ValueError('Invalid proposal')
    bounds = np.column_stack((a[:,:,0].min(1),a[:,:,1].min(1),a[:,:,0].max(1),a[:,:,1].max(1))) if len(a) else np.empty((0,4))
    totals=collections.Counter(pages=1,word_boxes=len(truth),regions=len(a),empty_pages=int(not len(a)))
    touched=set()
    for l,t,r,b in truth:
        area=(r-l)*(b-t)
        if not math.isfinite(area) or area<=0:raise ValueError('Invalid truth')
        hits=np.maximum(0,np.minimum(r,bounds[:,2])-np.maximum(l,bounds[:,0]))*np.maximum(0,np.minimum(b,bounds[:,3])-np.maximum(t,bounds[:,1]))
        word=np.asarray([[l,t],[r,t],[r,b],[l,b]],dtype=np.float32)
        ratios=[]
        for i in np.flatnonzero(hits>0):
            inter,_=cv2.intersectConvexConvex(word,a[i]);ratio=max(0.,min(1.,float(inter)/area));ratios.append(ratio)
            if ratio>=.5:touched.add(int(i))
        best=max(ratios,default=0.)
        totals['bbox_95']+=int(len(hits)>0 and float(hits.max())/area>=.95-1e-6)
        for name,threshold in [('polygon_50',.5),('polygon_80',.8),('polygon_95',.95)]:
            totals[name]+=int(best>=threshold-1e-6)
        totals['duplicate_95']+=int(sum(x>=.95-1e-6 for x in ratios)>1)
    totals['complete_pages']=int(totals['polygon_95']==len(truth))
    totals['regions_without_50pct_word_overlap']=len(a)-len(touched)
    return totals


def read_proposals(path,w,h):
    if path.stat().st_size>256000:raise ValueError('Proposal size')
    lines=path.read_text(encoding='utf-8').splitlines()
    iw,ih,components,foreground,n,ms=lines[0].split('\t')
    iw,ih,components,foreground,n=map(int,(iw,ih,components,foreground,n));ms=float(ms)
    if (iw,ih)!=(w,h) or not 0<=n<=1000 or len(lines)!=n+1 or not 0<=n<=components<=foreground<=w*h or not math.isfinite(ms) or ms<0:
        raise ValueError('Proposal header')
    quads=[];distances=[]
    for line in lines[1:]:
        values=line.split('\t')
        if len(values)!=11:raise ValueError('Proposal columns')
        q=np.asarray(values[:8],dtype=np.float32).reshape(4,2)
        confidence=float(values[8]);pixels=int(values[9]);distance=float(values[10])
        if not np.isfinite(q).all() or (np.abs(q)>4*max(w,h)).any() or not .5-1e-8<=confidence<=1 or not 8<=pixels<=foreground or not math.isfinite(distance) or not 0<=distance<=max(w,h):
            raise ValueError('Proposal bounds')
        quads.append(q);distances.append(distance)
    return quads,distances,components,foreground,ms


def evaluate(pages,maps,classes):
    files=sorted(pages.glob('*.png'))
    if len(files)!=4:raise ValueError('Expected four pages')
    profiles=('component','rectangle_unclip','contour_reference')
    totals={k:collections.Counter() for k in profiles};details=[]
    for path in files:
        with Image.open(path) as im:ow,oh=im.size
        with Image.open(maps/(path.stem+'.png')) as im:w,h=im.size
        if min(ow,oh)<64 or ow*oh>4000000 or min(w,h)<32 or max(w,h)>1280:raise ValueError('Image bounds')
        geometry=path.with_suffix('.tsv')
        if geometry.stat().st_size>64000:raise ValueError('Truth size')
        truth=[]
        for line in geometry.read_text(encoding='utf-8').splitlines():
            l,t,r,b=map(int,line.split('\t'))
            if not (0<=l<r<=ow and 0<=t<b<=oh):raise ValueError('Truth bounds')
            truth.append((l*w/ow,t*h/oh,r*w/ow,b*h/oh))
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'proposals.tsv'
            subprocess.run(['java','-cp',str(classes),'org.inkmind.app.PhotoDetectorComponentAudit',str(maps/(path.stem+'.bin')),str(w),str(h),str(output)],check=True,timeout=30)
            quads,distances,components,foreground,ms=read_proposals(output,w,h)
        raw=np.fromfile(maps/(path.stem+'.bin'),dtype='<f4').reshape(h,w)
        candidates=dict(component=quads,rectangle_unclip=rectangle_unclip(quads,distances),contour_reference=contour_reference(raw))
        page={}
        for k,boxes in candidates.items():
            record=score(truth,boxes);record.update(overlap_metrics(boxes,w,h));totals[k].update(record);page[k]=dict(record)
        details.append(dict(profiles=page,components=components,foreground=foreground,proposal_ms=ms))
    report={k:dict(c,**{m+'_coverage':c[m]/c['word_boxes'] for m in ('bbox_95','polygon_50','polygon_80','polygon_95')}) for k,c in totals.items()}
    return dict(pages=len(files),word_boxes=totals['component']['word_boxes'],profiles=report,rows=details,scope='Same four pages and fixed 1280-side probability maps. Contour reference is an OpenCV approximation, not RapidOCR parity. Geometry only; not OCR or independent dataset claim. Unmatched regions can be legitimate non-Russian text.')


def selftest():
    def q(l,t,r,b):return [[l,t],[r,t],[r,b],[l,b]]
    r=score([(0,0,100,20)],[q(0,0,95,20)])
    assert r['polygon_95']==1 and r['complete_pages']==1
    assert score([(0,0,100,20)],[q(0,0,50,20),q(50,0,100,20)])['polygon_95']==0
    assert score([(0,0,100,20)],[q(0,0,100,20)]*2)['duplicate_95']==1
    assert score([(0,0,100,20)],[])['empty_pages']==1
    diamond=[[[50,0],[100,50],[50,100],[0,50]]]
    r=score([(0,0,100,100)],diamond)
    assert r['bbox_95']==1 and r['polygon_50']==1 and r['polygon_95']==0
    print('PASS: exact, split, duplicate, empty and rotated polygon geometry')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--selftest',action='store_true')
    for name in ('pages','maps','classes','output'):p.add_argument('--'+name,type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not all((a.pages,a.maps,a.classes,a.output)):p.error('Missing fixture paths')
        report=evaluate(a.pages,a.maps,a.classes)
        if report['word_boxes']!=582:raise ValueError('Expected 582 annotated words')
        a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
