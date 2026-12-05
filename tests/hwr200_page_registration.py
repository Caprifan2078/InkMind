"""Research-only geometric registration of the same handwritten page across captures.
No text alignment, no trained model, no automatic APK deployment.
"""
import argparse
import hashlib
import io
import itertools
import json
import zipfile
from pathlib import Path, PurePosixPath
import cv2
import numpy as np
from PIL import Image,ImageOps
from hwr200_range_pilot import RemoteZIP,URL,CHUNK,SHA256,MAX_IMAGE,MAX_PIXELS
from hwr200_context_mapping import IMAGE_SUFFIXES
from hwr200_page_triplets import group_pages

def prepare(gray):
    if gray.ndim != 2 or not gray.size or min(gray.shape)<64:
        raise ValueError('Invalid grayscale page')
    h,w=gray.shape
    scale=min(1.,1200/max(h,w))
    if scale<1:gray=cv2.resize(gray,(round(w*scale),round(h*scale)),interpolation=cv2.INTER_AREA)
    return cv2.createCLAHE(clipLimit=2.0,tileGridSize=(8,8)).apply(gray)

def features(gray):
    page=prepare(gray)
    kp,des=cv2.ORB_create(nfeatures=3500,fastThreshold=12).detectAndCompute(page,None)
    return page.shape,kp,des

def register(a,b,return_transform=False):
    def reject(reason,**values):return dict(accepted=False,reason=reason,**values)
    ash,ak,ad=a;bsh,bk,bd=b
    if ad is None or bd is None or min(len(ad),len(bd))<40:return reject('few_features')
    matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
    def ratio(src,dst):
        return {p.queryIdx:p.trainIdx for pair in matcher.knnMatch(src,dst,k=2) if len(pair)==2 for p,q in [pair] if p.distance<.78*q.distance}
    forward=ratio(ad,bd);back=ratio(bd,ad)
    matches=sorted((i,j) for i,j in forward.items() if back.get(j)==i)
    if len(matches)<40:return reject('few_mutual_matches',matches=len(matches))
    x=np.float32([ak[i].pt for i,j in matches]);y=np.float32([bk[j].pt for i,j in matches])
    hold=np.arange(len(x))%5==0
    cv2.setRNGSeed(4103)
    H,mask=cv2.findHomography(x[~hold],y[~hold],cv2.RANSAC,4.0,maxIters=3000,confidence=.995)
    if H is None or mask is None or not np.isfinite(H).all():return reject('no_homography',matches=len(matches))
    try:inverse=np.linalg.inv(H)
    except np.linalg.LinAlgError:return reject('singular')
    def transform(points,mat):return cv2.perspectiveTransform(points.reshape(-1,1,2),mat).reshape(-1,2)
    errors=np.maximum(np.linalg.norm(transform(x[hold],H)-y[hold],axis=1),np.linalg.norm(transform(y[hold],inverse)-x[hold],axis=1))
    ok=errors<=5.;fit_inliers=mask.ravel().astype(bool)
    def coverage(points,shape):
        return float(cv2.contourArea(cv2.convexHull(points)))/(shape[0]*shape[1]) if len(points)>=3 else 0.
    spread=min(coverage(x[~hold][fit_inliers],ash),coverage(y[~hold][fit_inliers],bsh))
    ah,aw=ash;bh,bw=bsh
    corners=np.float32([[0,0],[aw-1,0],[aw-1,ah-1],[0,ah-1]])
    projected=transform(corners,H)
    area=float(cv2.contourArea(projected,oriented=True)) if np.isfinite(projected).all() else -1.
    values=dict(matches=len(matches),fit_inliers=int(fit_inliers.sum()),holdout_matches=int(hold.sum()),holdout_inliers=int(ok.sum()),holdout_rate=float(ok.mean()),spread=round(spread,4),area_ratio=round(area/(bh*bw),4))
    if fit_inliers.sum()<24 or fit_inliers.mean()<.55 or ok.sum()<8 or ok.mean()<.60 or spread<.04:return reject('weak_geometric_support',**values)
    if not .25<=area/(bh*bw)<=4 or not cv2.isContourConvex(projected):return reject('implausible_projection',**values)
    boundary=np.float32([[0,0],[bw-1,0],[bw-1,bh-1],[0,bh-1]])
    overlap,_=cv2.intersectConvexConvex(projected,boundary)
    values['overlap']=round(float(overlap)/min(area,(bw-1)*(bh-1)),4)
    if values['overlap']<.55:return reject('low_overlap',**values)
    result=dict(accepted=True,reason='geometric_consistency',**values)
    if return_transform:result['transform']=H.tolist()
    return result

def synthetic(seed):
    rng=np.random.default_rng(seed);image=np.full((850,680),245,np.uint8)
    for row in range(13):
        for col in range(10):
            x=25+col*63;y=35+row*61
            pts=np.cumsum(rng.integers(-15,16,(8,2)),axis=0)+[x,y]
            cv2.polylines(image,[pts.astype(np.int32)],False,25,2,cv2.LINE_AA)
    return image

def selftest():
    cv2.setNumThreads(1)
    rng=np.random.default_rng(42);positive=negative=0
    for i in range(10):
        page=synthetic(i);h,w=page.shape
        corners=np.float32([[0,0],[w-1,0],[w-1,h-1],[0,h-1]])
        target=corners+rng.uniform(-25,25,(4,2)).astype(np.float32)
        changed=cv2.warpPerspective(page,cv2.getPerspectiveTransform(corners,target),(w,h),borderValue=245)
        changed=np.uint8(np.clip(changed.astype(np.float32)*np.linspace(.55,.95,w)[None,:]+8,0,255))
        f=features(page);good=register(f,features(changed));bad=register(f,features(synthetic(i+100)))
        assert good['accepted'],good
        assert not bad['accepted'],bad
        positive+=1;negative+=1
    assert not register(features(np.full((300,300),255,np.uint8)),features(synthetic(1)))['accepted']
    print(f'PASS: {positive} warped/relit pairs, {negative} unrelated pairs, blank page rejected')

def image_features(z,name):
    m=z.getinfo(name)
    if m.flag_bits&1 or not 0<m.file_size<=MAX_IMAGE or m.compress_size>MAX_IMAGE:raise ValueError("Image budget")
    with z.open(m) as f:data=f.read(MAX_IMAGE+1)
    if len(data)!=m.file_size or len(data)>MAX_IMAGE:raise ValueError("Image length mismatch")
    with Image.open(io.BytesIO(data)) as im:
        if min(im.size)<1 or im.width*im.height>MAX_PIXELS:raise ValueError("Pixel budget")
        gray=ImageOps.exif_transpose(im).convert("L")
        gray.thumbnail((1200,1200),Image.Resampling.LANCZOS)
        return features(np.asarray(gray))

def pilot(annotations,remote):
    with zipfile.ZipFile(annotations) as a,zipfile.ZipFile(remote) as z:
        ann=[m.filename for m in a.infolist() if not m.is_dir() and m.filename.lower().endswith(".json")]
        images=[m.filename for m in z.infolist() if not m.is_dir() and PurePosixPath(m.filename).suffix.lower() in IMAGE_SUFFIXES]
        if len(ann)>100000 or len(images)>50000:raise ValueError("Member budget")
        _,single=group_pages(ann,images)
        docs=[]
        for d in sorted(single,key=lambda d:hashlib.sha256(d["annotation"].encode()).digest()):
            if len(docs)>=4:break
            names=[v[d["pages"][0]] for _,v in sorted(d["conditions"].items())]
            if any(not 0<z.getinfo(n).file_size<=MAX_IMAGE or z.getinfo(n).compress_size>MAX_IMAGE for n in names):continue
            docs.append([image_features(z,n) for n in names])
        if len(docs)<2:raise ValueError("Insufficient bounded pages")
        positive=[register(x,y) for doc in docs for x,y in itertools.combinations(doc,2)]
        negative=[register(x[0],y[0]) for x,y in itertools.combinations(docs,2)]
        return {"scope":"Page registration using filename-based candidate identity, not verified text or handwriting recognition.",
                "documents":len(docs),"expected_same_page_pairs":len(positive),"accepted_same_page_pairs":sum(x["accepted"] for x in positive),
                "different_document_pairs":len(negative),"accepted_different_document_pairs":sum(x["accepted"] for x in negative),
                "same_page_results":positive,"different_document_results":negative,
                "network_bytes":remote.downloaded,"archive_bytes":remote.total}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--selftest",action="store_true");p.add_argument("--annotations",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();cv2.setNumThreads(1)
    if a.selftest:selftest();return
    if not a.annotations or not a.output:p.error("Annotations and output required")
    if a.annotations.stat().st_size>16*CHUNK or hashlib.sha256(a.annotations.read_bytes()).hexdigest()!=SHA256:raise ValueError("Unexpected annotation archive")
    with RemoteZIP(URL,budget=48*CHUNK) as remote:r=pilot(a.annotations,remote)
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False),encoding="utf-8")
    print("HWR200_PAGE_REGISTRATION",json.dumps(r,allow_nan=False))

if __name__=="__main__":main()
