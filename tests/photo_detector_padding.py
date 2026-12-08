"""Bounded expansion of ordered detector quads, with explicit collision diagnostics."""
import collections

import cv2
import numpy as np

PROFILES={'pad12':(1.04,1.12),'pad24':(1.08,1.24)}


def quads(boxes):
    a=np.asarray([] if boxes is None else boxes,dtype=np.float32)
    if a.size==0:return np.empty((0,4,2),dtype=np.float32)
    if a.ndim!=3 or a.shape[1:]!=(4,2) or len(a)>1000 or not np.isfinite(a).all() or (np.abs(a)>120_000).any():
        raise ValueError('Invalid detector quads')
    if any(not cv2.isContourConvex(q) or cv2.contourArea(q)<=0 for q in a):
        raise ValueError('Detector quad order or geometry')
    return a


def expand(boxes,profile):
    a=quads(boxes)
    if profile not in PROFILES:raise ValueError('Unknown padding profile')
    long_gain,short_gain=PROFILES[profile]
    out=a.copy()
    for i,q in enumerate(a):
        u=(q[1]-q[0]+q[2]-q[3])/2
        v=(q[3]-q[0]+q[2]-q[1])/2
        gu,gv=(long_gain,short_gain) if np.linalg.norm(u)>=np.linalg.norm(v) else (short_gain,long_gain)
        du=u*(gu-1)/2;dv=v*(gv-1)/2
        out[i]=q+np.asarray([-du-dv,du-dv,du+dv,-du+dv],dtype=np.float32)
        area=cv2.contourArea(out[i]);base=cv2.contourArea(q)
        if not cv2.isContourConvex(out[i]) or area<base*.999 or area>base*1.5:
            raise ValueError('Unsafe expanded quad')
    return out


def metrics(boxes,width,height):
    a=quads(boxes)
    if min(width,height)<1 or width*height>4_000_000:raise ValueError('Page size')
    result=collections.Counter(regions=len(a),overlap_pairs_20=0,area_sum=0.0,outside_area_sum=0.0)
    if not len(a):return result
    areas=np.asarray([cv2.contourArea(q) for q in a],dtype=np.float64)
    page=np.asarray([[0,0],[width,0],[width,height],[0,height]],dtype=np.float32)
    result['area_sum']=float(areas.sum())
    for q,area in zip(a,areas):
        hit,_=cv2.intersectConvexConvex(q,page)
        result['outside_area_sum']+=max(0.0,float(area)-max(0.0,min(float(area),float(hit))))
    bounds=np.column_stack((a[:,:,0].min(1),a[:,:,1].min(1),a[:,:,0].max(1),a[:,:,1].max(1)))
    for i,(l,t,r,b) in enumerate(bounds):
        overlaps=np.maximum(0,np.minimum(r,bounds[i+1:,2])-np.maximum(l,bounds[i+1:,0]))*np.maximum(0,np.minimum(b,bounds[i+1:,3])-np.maximum(t,bounds[i+1:,1]))
        minimum=np.minimum(areas[i],areas[i+1:])
        for j in np.flatnonzero(overlaps>=.2*minimum):
            k=i+1+int(j);hit,_=cv2.intersectConvexConvex(a[i],a[k])
            if hit>=.2*min(areas[i],areas[k]):result['overlap_pairs_20']+=1
    return result


def selftest():
    rng=np.random.default_rng(134)
    for i in range(500):
        w,h=map(float,rng.integers(8,200,size=2));theta=float(rng.uniform(-3.14,3.14));rot=np.asarray([[np.cos(theta),-np.sin(theta)],[np.sin(theta),np.cos(theta)]],dtype=np.float32)
        q=np.asarray([[0,0],[w,0],[w,h],[0,h]],dtype=np.float32)@rot.T+300
        orig=q.copy();base=cv2.contourArea(q)
        for name,(g1,g2) in PROFILES.items():
            out=expand([q],name)[0];area=cv2.contourArea(out)
            assert abs(area/base-g1*g2)<.0001 and np.allclose(out.mean(0),q.mean(0),atol=.0001)
            assert np.array_equal(q,orig)
            hit,_=cv2.intersectConvexConvex(out,q);assert hit>=base*.999
    r=lambda x,y,X,Y:[[x,y],[X,y],[X,Y],[x,Y]]
    assert metrics([r(0,0,100,100),r(50,0,150,100)],200,200)['overlap_pairs_20']==1
    assert metrics([r(0,0,100,100),r(90,0,190,100)],200,200)['overlap_pairs_20']==0
    assert metrics([r(-10,0,10,10)],100,100)['outside_area_sum']==100
    assert metrics(None,100,100)['regions']==0 and expand(None,'pad12').shape==(0,4,2)
    for bad in ([[[0,0],[10,10],[10,0],[0,10]]], [[[0,0],[0,0],[10,10],[0,10]]], [[[0,0],[10,0],[float('nan'),10],[0,10]]]):
        try:expand(bad,'pad12')
        except ValueError:pass
        else:raise AssertionError('Invalid input accepted')
    print('PASS: 500 rotated quads x 2 padding profiles, original coverage, collision and outside-page metrics')


if __name__=='__main__':selftest()
