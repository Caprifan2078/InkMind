"""Train a small CPU image-normalization CNN on registered HWR200 page captures.
Reference is another photograph, not ground-truth clean ink. Four document holdouts,
fixed training schedule, no text labels, no OCR accuracy or deployment claim.
"""
import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path,PurePosixPath
import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from PIL import Image,ImageOps
from hwr200_range_pilot import RemoteZIP,URL,CHUNK,SHA256,MAX_IMAGE,MAX_PIXELS
from hwr200_context_mapping import IMAGE_SUFFIXES
from hwr200_page_triplets import group_pages
from hwr200_page_registration import features,register,synthetic

PATCH=64
MAX_PATCHES=96
EPOCHS=8

def image(z,name):
    m=z.getinfo(name)
    if m.flag_bits&1 or not 0<m.file_size<=MAX_IMAGE or m.compress_size>MAX_IMAGE:raise ValueError("Image budget")
    with z.open(m) as f:data=f.read(MAX_IMAGE+1)
    if len(data)!=m.file_size or len(data)>MAX_IMAGE:raise ValueError("Image length mismatch")
    with Image.open(io.BytesIO(data)) as im:
        if min(im.size)<1 or im.width*im.height>MAX_PIXELS:raise ValueError("Pixel budget")
        gray=ImageOps.exif_transpose(im).convert("L")
        gray.thumbnail((1200,1200),Image.Resampling.LANCZOS)
        return np.asarray(gray).copy()

def patches(source,target,H):
    h,w=target.shape
    warped=cv2.warpPerspective(source,H,(w,h),flags=cv2.INTER_LINEAR,borderValue=255)
    mask=cv2.warpPerspective(np.ones(source.shape,np.uint8),H,(w,h),flags=cv2.INTER_NEAREST,borderValue=0)
    mask=cv2.erode(mask,np.ones((7,7),np.uint8))
    # Compare locally normalized structure to reject badly registered/cropped patches.
    ax=cv2.GaussianBlur(warped.astype(np.float32),(3,3),0)
    bx=cv2.GaussianBlur(target.astype(np.float32),(3,3),0)
    result=[]
    for y in range(0,h-PATCH+1,PATCH):
        for x in range(0,w-PATCH+1,PATCH):
            sl=np.s_[y:y+PATCH,x:x+PATCH]
            if not mask[sl].all():continue
            u,v=ax[sl],bx[sl]
            if min(u.std(),v.std())<9:continue
            corr=float(np.mean((u-u.mean())*(v-v.mean()))/(u.std()*v.std()))
            if not np.isfinite(corr) or corr<.55:continue
            result.append((warped[sl].copy(),target[sl].copy()))
    # Deterministic evenly distributed selection, bounded per capture.
    if len(result)>MAX_PATCHES:
        result=[result[i] for i in np.linspace(0,len(result)-1,MAX_PATCHES,dtype=int)]
    return result

class Normalizer(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Conv2d(1,16,3,padding=1,padding_mode="reflect"),nn.ReLU(),
                               nn.Conv2d(16,16,3,padding=1,padding_mode="reflect"),nn.ReLU(),
                               nn.Conv2d(16,1,3,padding=1,padding_mode="reflect"))
        nn.init.zeros_(self.net[-1].weight);nn.init.zeros_(self.net[-1].bias)
    def forward(self,x):return (x+self.net(x)).clamp(0,1)

def tensors(rows):
    if not rows:raise ValueError("No paired patches")
    a,b=zip(*rows)
    return tuple(torch.from_numpy(np.stack(v)[:,None].astype(np.float32)/255) for v in (a,b))

def gradients(x):
    return x[:,:,:,1:]-x[:,:,:,:-1],x[:,:,1:,:]-x[:,:,:-1,:]

def local_dark_contrast(x):
    background=F.avg_pool2d(F.pad(x,(7,7,7,7),mode="reflect"),15,stride=1)
    return (background-x).clamp_min(0)

def stroke_metrics(p,y):
    # Proxy masks from local contrast, not human-labelled ink segmentation.
    a,b=local_dark_contrast(p),local_dark_contrast(y)
    predicted=a>=.07;reference=b>=.07
    tp=int((predicted&reference).sum());fp=int((predicted&~reference).sum())
    fn=int((~predicted&reference).sum())
    return {"stroke_proxy_f1":2*tp/max(1,2*tp+fp+fn),
            "stroke_proxy_recall":tp/max(1,tp+fn),
            "stroke_proxy_precision":tp/max(1,tp+fp),
            "local_contrast_mae":float((a-b).abs().mean())}

def lossfn(p,y,stroke_aware=False):
    # Penalize washed-out strokes and lost edges, not just average brightness.
    weight=1+2*(1-y)
    grad=sum(F.l1_loss(a,b) for a,b in zip(gradients(p),gradients(y)))
    pixel=(weight*(p-y).abs()).mean()
    if not stroke_aware:return pixel+.25*grad
    contrast,reference=local_dark_contrast(p),local_dark_contrast(y)
    # Weight deviations near ink while retaining a background penalty.
    contrast_loss=((1+4*reference)*(contrast-reference).abs()).mean()
    return pixel+.75*grad+1.5*contrast_loss

def measure(p,y):
    return {"mae":float((p-y).abs().mean()),
            "dark_weighted_mae":float(((1+2*(1-y))*(p-y).abs()).sum()/(1+2*(1-y)).sum()),
            "gradient_mae":float(sum(F.l1_loss(a,b) for a,b in zip(gradients(p),gradients(y)))/2),
            **stroke_metrics(p,y)}

def fit(train,test,seed,stroke_aware=False):
    torch.manual_seed(seed)
    x,y=tensors(train);tx,ty=tensors(test)
    model=Normalizer();opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    rng=torch.Generator().manual_seed(seed)
    steps=0
    for _ in range(EPOCHS):
        for idx in torch.randperm(len(x),generator=rng).split(16):
            opt.zero_grad()
            loss=lossfn(model(x[idx]),y[idx],stroke_aware)
            if not torch.isfinite(loss):raise RuntimeError("Nonfinite training loss")
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step();steps+=1
    model.eval()
    clahe=cv2.createCLAHE(clipLimit=2.,tileGridSize=(4,4))
    cx=torch.from_numpy(np.stack([clahe.apply(np.uint8(a[0].numpy()*255)) for a in tx])[:,None].astype(np.float32)/255)
    with torch.inference_mode():
        pred=torch.cat([model(v) for v in tx.split(16)])
        return {"train_patches":len(train),"test_patches":len(test),"optimizer_steps":steps,
                "parameters":sum(p.numel() for p in model.parameters()),
                "raw":measure(tx,ty),"clahe":measure(cx,ty),"cnn":measure(pred,ty)}

def extract(annotations,remote):
    with zipfile.ZipFile(annotations) as a,zipfile.ZipFile(remote) as z:
        ann=[m.filename for m in a.infolist() if not m.is_dir() and m.filename.lower().endswith(".json")]
        images=[m.filename for m in z.infolist() if not m.is_dir() and PurePosixPath(m.filename).suffix.lower() in IMAGE_SUFFIXES]
        if len(ann)>100000 or len(images)>50000:raise ValueError("Member budget")
        _,single=group_pages(ann,images)
        docs=[];rejected=0;paired=0
        for d in sorted(single,key=lambda d:hashlib.sha256(d["annotation"].encode()).digest()):
            if len(docs)>=4:break
            names=[v[d["pages"][0]] for _,v in sorted(d["conditions"].items())]
            if any(not 0<z.getinfo(n).file_size<=MAX_IMAGE or z.getinfo(n).compress_size>MAX_IMAGE for n in names):continue
            views=[image(z,n) for n in names]
            target=views[0];tf=features(target)
            rows=[]
            for source in views[1:]:
                result=register(features(source),tf,return_transform=True)
                if not result["accepted"]:rejected+=1;continue
                paired+=1;rows+=patches(source,target,np.asarray(result["transform"]))
            if len(rows)>=12:docs.append(rows)
        if len(docs)<4:raise ValueError("Fewer than four eligible document groups; training refused")
        return docs,dict(registered_capture_pairs=paired,rejected_capture_pairs=rejected,patches_per_document=[len(d) for d in docs])

def selftest():
    a=synthetic(100)
    b=np.uint8(np.clip(a.astype(np.float32)*.7+12,0,255))
    rows=patches(b,a,np.eye(3))
    assert len(rows)>=12 and len(rows)<=MAX_PATCHES
    assert not patches(np.full_like(a,255),a,np.eye(3))
    assert not patches(b,a,np.array([[1.,0.,5000.],[0.,1.,0.],[0.,0.,1.]]))
    model=Normalizer();x,y=tensors(rows[:16])
    assert torch.equal(model(x),x)
    loss=lossfn(model(x),y);loss.backward()
    assert model.net[-1].weight.grad.abs().sum()>0
    metrics=fit(rows[:12],rows[12:16],4103)
    assert metrics["optimizer_steps"]==EPOCHS and all(np.isfinite(v) for k in ("raw","clahe","cnn") for v in metrics[k].values())
    # A perfect reconstruction scores better than an erased or invented stroke.
    ref=torch.ones(1,1,64,64);ref[:,:,16:48,31:33]=.1
    blank=torch.ones_like(ref);invented=ref.clone();invented[:,:,16:48,10:12]=.1
    good=stroke_metrics(ref,ref);lost=stroke_metrics(blank,ref);extra=stroke_metrics(invented,ref)
    assert good["stroke_proxy_f1"]==1 and good["local_contrast_mae"]==0
    assert lost["stroke_proxy_recall"]==0 and lost["stroke_proxy_f1"]==0
    assert extra["stroke_proxy_precision"]<1 and extra["stroke_proxy_recall"]==1
    assert lossfn(blank,ref,True)>lossfn(ref,ref,True)
    enhanced=fit(rows[:12],rows[12:16],4103,stroke_aware=True)
    assert enhanced["optimizer_steps"]==metrics["optimizer_steps"]
    assert enhanced["raw"]==metrics["raw"] and enhanced["clahe"]==metrics["clahe"]
    print("PASS: paired patch guards, real CNN training, stroke loss and erased/invented ink proxy checks")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--annotations",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args();cv2.setNumThreads(1);torch.set_num_threads(2)
    if a.selftest:selftest();return
    if not a.annotations or not a.output:p.error("Annotations and output required")
    if a.annotations.stat().st_size>16*CHUNK or hashlib.sha256(a.annotations.read_bytes()).hexdigest()!=SHA256:raise ValueError("Unexpected annotation archive")
    with RemoteZIP(URL,budget=48*CHUNK) as remote:
        docs,integrity=extract(a.annotations,remote)
        integrity.update(network_bytes=remote.downloaded,archive_bytes=remote.total)
    folds=[]
    for i,test in enumerate(docs):
        train=[p for j,d in enumerate(docs) if j!=i for p in d]
        baseline=fit(train,test,4103+i)
        enhanced=fit(train,test,4103+i,stroke_aware=True)
        for key in ("train_patches","test_patches","optimizer_steps","parameters","raw","clahe"):
            assert baseline[key]==enhanced[key],key
        baseline["stroke_cnn"]=enhanced["cnn"]
        folds.append(baseline)
    means={k:{m:float(np.mean([f[k][m] for f in folds])) for m in folds[0][k]} for k in ("raw","clahe","cnn","stroke_cnn")}
    report={"scope":"Matched-budget baseline and stroke-aware CNN comparison, previously inspected four-document corpus. Local contrast masks are proxies, not verified ink. No OCR accuracy or deployment.",
            "integrity":integrity,"folds":folds,"document_macro_average":means}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    print("HWR200_PAIRED_CNN",json.dumps(report,allow_nan=False))
if __name__=="__main__":main()
