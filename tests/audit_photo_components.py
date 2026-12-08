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


PADDING_PROFILES = (0.25, 0.5, 0.75)


def padded_quads(quads, fraction):
    """Expand each oriented rectangle by a fraction of its short side per edge."""
    if fraction not in PADDING_PROFILES:
        raise ValueError('Unknown padding profile')
    result=[]
    for quad in quads:
        q=np.asarray(quad,dtype=np.float64).reshape(4,2)
        u=q[1]-q[0];v=q[3]-q[0]
        lu=float(np.linalg.norm(u));lv=float(np.linalg.norm(v))
        if not np.isfinite(q).all() or min(lu,lv)<=0:
            raise ValueError('Invalid rectangle')
        # read_proposals uses float32, so coordinate quantization grows with position.
        tol=max(1e-3,8*np.finfo(np.float32).eps*float(np.abs(q).max()))
        if abs(float(np.dot(u,v)))>tol*(lu+lv) or not np.allclose(q[2],q[0]+u+v,rtol=0,atol=tol):
            raise ValueError('Expected oriented rectangle')
        d=fraction*min(lu,lv);du=u*d/lu;dv=v*d/lv
        result.append(np.asarray([q[0]-du-dv,q[1]+du-dv,q[2]+du+dv,q[3]-du+dv],dtype=np.float32))
    return result


def area_metrics(quads,w,h):
    """Sum proposal areas (overlaps counted twice) and out-of-image area."""
    frame=np.asarray([[0,0],[w,0],[w,h],[0,h]],dtype=np.float32)
    area=outside=0.
    for quad in quads:
        q=np.asarray(quad,dtype=np.float32)
        a=float(cv2.contourArea(q));inside,_=cv2.intersectConvexConvex(q,frame)
        area+=a;outside+=max(0.,a-min(a,float(inside)))
    return area,outside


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
    quads=[]
    for line in lines[1:]:
        values=line.split('\t')
        if len(values)!=10:raise ValueError('Proposal columns')
        q=np.asarray(values[:8],dtype=np.float32).reshape(4,2)
        confidence=float(values[8]);pixels=int(values[9])
        if not np.isfinite(q).all() or (np.abs(q)>4*max(w,h)).any() or not .5-1e-8<=confidence<=1 or not 8<=pixels<=foreground:
            raise ValueError('Proposal bounds')
        quads.append(q)
    return quads,components,foreground,ms


def evaluate(pages,maps,classes):
    files=sorted(pages.glob('*.png'))
    if len(files)!=4:raise ValueError('Expected four pages')
    total=collections.Counter();details=[]
    profiles={f:collections.Counter() for f in (0.,*PADDING_PROFILES)}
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
            quads,components,foreground,ms=read_proposals(output,w,h)
        result=score(truth,quads);total.update(result)
        for fraction,aggregate in profiles.items():
            expanded=padded_quads(quads,fraction) if fraction else quads
            stats=score(truth,expanded) if fraction else result
            area,outside=area_metrics(expanded,w,h)
            aggregate.update(stats)
            aggregate.update(proposal_area=area,outside_area=outside,page_area=w*h)
        details.append(dict(result,components=components,foreground=foreground,proposal_ms=ms))
    base_area=profiles[0.]['proposal_area']
    sweep=[]
    for fraction,stats in profiles.items():
        area=stats['proposal_area']
        sweep.append(dict(stats,padding_per_edge_short_side=fraction,
            polygon_95_coverage=stats['polygon_95']/stats['word_boxes'],
            area_relative_to_baseline=area/base_area if base_area else None,
            outside_area_fraction=stats['outside_area']/area if area else None,
            proposal_area_over_page_area=area/stats['page_area']))
    return dict(total,padding_sweep=sweep,padding_scope='Exploratory paired geometry, identical maps and truth. No OCR, reading-order or precision claim; summed area counts overlaps twice. Do not select or deploy on these four pages alone.',**{k+'_coverage':total[k]/total['word_boxes'] for k in ('bbox_95','polygon_50','polygon_80','polygon_95')},rows=details,scope='Same four pages, detector resized to 1280-side profile. Polygon overlap of a single region; no OCR or independent dataset claim. Unmatched regions can be legitimate non-Russian text.')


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
    # A thin predicted rectangle loses the annotation at baseline; padding recovers it.
    tight=q(10,12,90,18)
    truth=[(8,9,92,21)]
    assert score(truth,[tight])['polygon_95']==0
    assert score(truth,padded_quads([tight],.75))['polygon_95']==1
    assert area_metrics([],128,128)==(0.,0.)
    assert area_metrics([q(200,200,210,210)],128,128)==(100.,100.)
    rng=np.random.default_rng(87)
    for _ in range(1000):
        length=float(rng.uniform(8,200));short=float(rng.uniform(4,length));theta=float(rng.uniform(-math.pi,math.pi))
        u=np.array([math.cos(theta),math.sin(theta)])*length
        v=np.array([-math.sin(theta),math.cos(theta)])*short
        p=rng.uniform(-50,200,size=2)
        rect=np.asarray([p,p+u,p+u+v,p+v],dtype=np.float32)
        prev=area_metrics([rect],128,128)[0]
        for fraction in PADDING_PROFILES:
            expanded=padded_quads([rect],fraction)[0]
            area,outside=area_metrics([expanded],128,128)
            assert math.isclose(area,(length+2*fraction*short)*(short+2*fraction*short),rel_tol=3e-5,abs_tol=.002)
            assert area>prev and 0<=outside<=area
            assert all(cv2.pointPolygonTest(expanded,(float(x),float(y)),False)>=0 for x,y in rect)
            prev=area
    # Narrow rotated components near the far edge can lose precision in float32.
    import random
    edge=random.Random(123)
    for _ in range(10000):
        length=edge.uniform(3,1200);short=edge.uniform(3,min(length,50));theta=edge.uniform(-math.pi,math.pi)
        u=np.array([math.cos(theta),math.sin(theta)])*length
        v=np.array([-math.sin(theta),math.cos(theta)])*short
        p=np.array([edge.uniform(0,1280),edge.uniform(0,1280)])
        rect=np.asarray([p,p+u,p+u+v,p+v],dtype=np.float32)
        assert len(padded_quads([rect],.25))==1
    for invalid in [q(0,0,0,1),[[0,0],[2,0],[3,2],[0,2]],[[0,0],[2,0],[3,2],[1,2]]]:
        try:padded_quads([invalid],.25)
        except ValueError:pass
        else:raise AssertionError('Malformed rectangle accepted')
    print('PASS: exact/split/duplicate/empty/rotated geometry, 3000 padding checks, 10000 float32 edge-coordinate checks')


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
