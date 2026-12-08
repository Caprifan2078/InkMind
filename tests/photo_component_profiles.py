"""Compare fixed geometry candidates on the same neural maps; no OCR or promotion."""
import collections
import math
import cv2
import numpy as np


def rectangle_unclip(quads, distances):
    if len(quads)!=len(distances):raise ValueError('Unpaired geometry')
    out=[]
    for box,d in zip(quads,distances):
        q=np.asarray(box,dtype=np.float64)
        if q.shape!=(4,2) or not np.isfinite(q).all() or not math.isfinite(d) or d<0:raise ValueError('Invalid geometry')
        u=q[1]-q[0];v=q[3]-q[0];uw=np.linalg.norm(u);vh=np.linalg.norm(v)
        w,h=uw-2*d,vh-2*d
        if min(w,h)<2.999999 or abs(float(np.dot(u,v)))>1e-5*uw*vh:raise ValueError('Invalid rectangle')
        target=1.2*w*h/(2*(w+h))
        # Never shrink existing proposals; cap additional extension to original short side.
        extra=max(0.,min(min(w,h),target-d))
        du=u/uw*extra;dv=v/vh*extra
        expanded=q+np.asarray([-du-dv,du-dv,du+dv,-du+dv]);out.append(expanded.astype(np.float32))
    return out


def contour_reference(prob):
    if prob.ndim!=2 or prob.dtype!=np.float32 or not np.isfinite(prob).all() or prob.min()<0 or prob.max()>1:raise ValueError('Invalid map')
    h,w=prob.shape
    if min(w,h)<32 or max(w,h)>1280:raise ValueError('Map bounds')
    contours,_=cv2.findContours((prob>.3).astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    if len(contours)>10000:raise ValueError('Contour budget')
    out=[]
    for contour in contours:
        rect=cv2.minAreaRect(contour);(cx,cy),(rw,rh),angle=rect
        if min(rw,rh)<3:continue
        q=cv2.boxPoints(rect);l,t=np.maximum(0,np.floor(q.min(0))).astype(int);r,b=np.minimum([w,h],np.ceil(q.max(0)+1)).astype(int)
        if l>=r or t>=b:continue
        mask=np.zeros((b-t,r-l),np.uint8);cv2.fillPoly(mask,[np.rint(q-[l,t]).astype(np.int32)],1)
        if mask.sum()==0 or cv2.mean(prob[t:b,l:r],mask=mask)[0]<.5:continue
        d=1.2*rw*rh/(2*(rw+rh));expanded=cv2.boxPoints(((cx,cy),(rw+2*d,rh+2*d),angle))
        out.append(expanded)
        if len(out)>1000:raise ValueError('Contour proposal budget')
    return out


def overlap_metrics(quads,w,h):
    a=np.asarray(quads,dtype=np.float32).reshape(-1,4,2)
    if not len(a):return dict(collision_pairs=0,region_area=0.,outside_area=0.)
    areas=np.asarray([cv2.contourArea(q) for q in a]);page=np.asarray([[0,0],[w,0],[w,h],[0,h]],np.float32)
    if not np.isfinite(areas).all() or (areas<=0).any():raise ValueError('Invalid region area')
    bounds=np.column_stack((a[:,:,0].min(1),a[:,:,1].min(1),a[:,:,0].max(1),a[:,:,1].max(1)))
    collisions=0;outside=0.
    for i,(l,t,r,b) in enumerate(bounds):
        hit,_=cv2.intersectConvexConvex(a[i],page);outside+=max(0.,areas[i]-max(0.,min(float(hit),areas[i])))
        hits=np.maximum(0,np.minimum(r,bounds[i+1:,2])-np.maximum(l,bounds[i+1:,0]))*np.maximum(0,np.minimum(b,bounds[i+1:,3])-np.maximum(t,bounds[i+1:,1]))
        for j in np.flatnonzero(hits>=.2*np.minimum(areas[i],areas[i+1:])):
            k=i+1+int(j);hit,_=cv2.intersectConvexConvex(a[i],a[k]);collisions+=int(hit>=.2*min(areas[i],areas[k]))
    return dict(collision_pairs=collisions,region_area=float(areas.sum()),outside_area=float(outside))


def selftest():
    rng=np.random.default_rng(134)
    for _ in range(500):
        w,h=rng.uniform(3.1,100,2);d=float(rng.uniform(.1,2.));angle=float(rng.uniform(-180,180))
        q=cv2.boxPoints(((200.,200.),(float(w+2*d),float(h+2*d)),angle)).astype(np.float64)
        expanded=rectangle_unclip([q],[d])[0]
        expected=1.2*w*h/(2*(w+h));extra=max(0,min(w,h,expected-d));area=(w+2*d+2*extra)*(h+2*d+2*extra)
        assert abs(cv2.contourArea(expanded)-area)<.025
        assert np.allclose(expanded.mean(0),q.mean(0),atol=.0001)
    q=np.asarray([[0,0],[100,0],[100,20],[0,20]],np.float32)
    assert overlap_metrics([q,q],100,20)['collision_pairs']==1
    assert overlap_metrics([q+[-10,0]],100,20)['outside_area']==200
    prob=np.zeros((128,128),np.float32);prob[20:40,20:100]=.9;prob[80:100,20:100]=.9
    assert len(contour_reference(prob))==2
    assert not contour_reference(np.zeros_like(prob))
    print('PASS: 500 rotated rectangle expansion cases, contour and collision fixtures')

if __name__=='__main__':selftest()
