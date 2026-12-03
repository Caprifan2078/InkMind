"""Density-independent experimental sequence features; no cross-pen interpolation."""
import math

def geometry_features(row,budget=256):
    strokes=row["strokes"]
    if not strokes or any(not s for s in strokes):raise ValueError("Empty stroke")
    if len(strokes)>budget:raise ValueError("Too many strokes")
    curves=[]
    xmin=ymin=float("inf");xmax=ymax=-float("inf")
    for s in strokes:
        points=[tuple(map(float,p[:3])) for p in s]
        if any(len(p)!=3 or not all(map(math.isfinite,p)) for p in points):raise ValueError("Invalid point")
        lengths=[0.]
        for i,(x,y,t) in enumerate(points):
            xmin=min(xmin,x);xmax=max(xmax,x);ymin=min(ymin,y);ymax=max(ymax,y)
            if i:
                a,b,prev=points[i-1]
                if t<prev:raise ValueError("Nonmonotonic stroke")
                lengths.append(lengths[-1]+math.hypot(x-a,y-b))
        curves.append((points,lengths))
    w=max(1.,xmax-xmin);h=max(1.,ymax-ymin)
    aspect=max(-3.,min(3.,math.log(w/h)))/3.
    minimum=[2 if d[-1]>0 else 1 for _,d in curves]
    if sum(minimum)>budget:raise ValueError("Too many strokes for sequence budget")
    extra=budget-sum(minimum)
    weights=[d[-1] for _,d in curves]
    if not sum(weights):weights=[1.]*len(curves)
    ideal=[extra*v/sum(weights) for v in weights]
    slots=[n+int(v) for n,v in zip(minimum,ideal)]
    for i in sorted(range(len(slots)),key=lambda i:(-(ideal[i]%1),i))[:budget-sum(slots)]:slots[i]+=1
    out=[];previous=None;synthetic=str(row.get("timestamp_source","")).startswith("synthetic")
    for (points,d),count in zip(curves,slots):
        k=0
        for j in range(count):
            if j==0:x,y,t=points[0]
            elif j==count-1:x,y,t=points[-1]
            else:
                at=d[-1]*j/max(1,count-1)
                while k+1<len(d) and d[k+1]<at:k+=1
                q=min(k+1,len(d)-1)
                f=(at-d[k])/(d[q]-d[k]) if d[q]>d[k] else 0.
                x,y,t=(a+(b-a)*f for a,b in zip(points[k],points[q]))
            xn,yn=(x-xmin)/w,(y-ymin)/h
            dx,dy,dt=(0.,0.,0.) if previous is None else (xn-previous[0],yn-previous[1],0. if synthetic else min(1.,math.log1p(max(0.,t-previous[2]))/8.))
            out.append([xn,yn,dx,dy,dt,float(j==0),aspect,len(out)/max(1,budget-1)])
            previous=(xn,yn,t)
    if len(out)!=budget:raise RuntimeError("Unexpected feature length")
    return out

def selftest():
    a=dict(strokes=[[[0,0,0],[100,0,100]],[[100,20,110]]])
    b=dict(strokes=[[[i,0,i] for i in range(101)],[[100,20,110]]])
    x=geometry_features(a);y=geometry_features(b)
    assert len(x)==len(y)==256 and sum(p[5] for p in x)==2
    assert max(abs(p-q) for u,v in zip(x,y) for p,q in zip(u,v))<1e-10
    assert x[0][:2]==[0,0] and x[-1][:2]==[1,1]
    assert x[-1][5]==1 and x[-2][0]==1
    assert all(p[4]==0 for p in geometry_features(dict(b,timestamp_source="synthetic_composite")))
    assert all(math.isfinite(v) for p in geometry_features(dict(strokes=[[[1,1,0]]])) for v in p)
    # 1000 density changes along the same path cannot alter the sampled geometry.
    for n in range(2,1002):
        r=dict(strokes=[[[100*i/(n-1),0,100*i/(n-1)] for i in range(n)],[[100,20,110]]])
        z=geometry_features(r)
        assert max(abs(p-q) for u,v in zip(x,z) for p,q in zip(u,v))<1e-10
    for invalid in [[],[[]],[[[0,0,1],[1,1,0]]],[[[float("nan"),0,0]]]]:
        try:geometry_features(dict(strokes=invalid))
        except ValueError:pass
        else:raise AssertionError("Invalid stroke accepted")
    print("PASS: 1000 sampling-density variants, detached dots, endpoints, timestamps, invalid strokes")

if __name__=="__main__":selftest()
