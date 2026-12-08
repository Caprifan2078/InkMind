"""Offline Android detector parity fixtures; only aggregate evidence is uploaded."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from PIL import Image

SHA='f42c0fbd294d95eac1a550e131b277dac97462c8025fa4b6c3cec1b7894bd3d5'

def shape(w,h):
    if min(w,h)<1 or w*h>4_000_000:raise ValueError('Page dimensions')
    scale=min(1.,1280/max(w,h))
    nw,nh=(int(x*scale/32+.5)*32 for x in (w,h))
    if min(nw,nh)<32 or max(nw,nh)>1280:raise ValueError('Detector dimensions')
    return nw,nh

def tensor(image):
    w,h=image.size
    if min(w,h)<32 or max(w,h)>1280 or w%32 or h%32:raise ValueError('Tensor dimensions')
    rgba=np.asarray(image.convert('RGBA'),dtype=np.uint32)
    rgb=(rgba[:,:,:3]*rgba[:,:,3:]+255*(255-rgba[:,:,3:])+127)//255
    return ((rgb[:,:,::-1].astype(np.float32)/np.float32(255)-np.float32(.5))/np.float32(.5)).transpose(2,0,1)[None].copy()

def check_map(a,w,h):
    if a.shape!=(1,1,h,w) or a.dtype!=np.float32 or not np.isfinite(a).all() or a.min()<0 or a.max()>1:raise ValueError('Invalid detector map')
    return a[0,0]

def selftest():
    assert shape(2000,2000)==(1280,1280) and shape(600,1200)==(608,1216)
    rng=np.random.default_rng(87)
    for i in range(200):
        rgba=rng.integers(0,256,(32,32,4),dtype=np.uint8)
        a=tensor(Image.fromarray(rgba,'RGBA'))
        p=rgba[0,0].astype(int)
        assert a.shape==(1,3,32,32)
        for c in range(3):assert abs(a[0,c,0,0]-(2*round((p[2-c]*p[3]+255*(255-p[3]))/255)/255-1))<2e-7
    a=np.zeros((1,1,32,64),np.float32);assert check_map(a,64,32).shape==(32,64)
    for invalid in [np.full_like(a,np.nan),np.full_like(a,1.1),a[:,:,:31,:],a.astype(np.float64)]:
        try:check_map(invalid,64,32)
        except ValueError:pass
        else:raise AssertionError('Invalid map accepted')
    print('PASS: Python detector shape, 200 BGR/alpha fixtures, invalid output rejection')

def main():
    p=argparse.ArgumentParser();p.add_argument('--selftest',action='store_true');p.add_argument('--model',type=Path);p.add_argument('--pages',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.model,a.pages,a.output)):p.error('Missing fixture paths')
    if not 0<a.model.stat().st_size<=50_000_000 or hashlib.sha256(a.model.read_bytes()).hexdigest()!=SHA:raise ValueError('Detector checksum mismatch')
    import onnxruntime as ort
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(a.model),sess_options=opts,providers=['CPUExecutionProvider'])
    if len(session.get_inputs())!=1 or len(session.get_outputs())!=1:raise ValueError('Unexpected graph signature')
    files=sorted(a.pages.glob('*.png'))
    if len(files)!=4:raise ValueError('Expected four pages')
    a.output.mkdir(parents=True,exist_ok=False)
    rows=[]
    for i,path in enumerate(files):
        with Image.open(path) as im:
            w,h=shape(*im.size);image=im.convert('RGB').resize((w,h),Image.Resampling.BILINEAR)
        data=tensor(image);pred=check_map(session.run(None,{session.get_inputs()[0].name:data})[0],w,h)
        if not (pred>.3).any():raise ValueError('Empty reference detector mask')
        stem=f'{i:02d}';image.save(a.output/(stem+'.png'));pred.astype('<f4').tofile(a.output/(stem+'.bin'))
        rows.append(dict(width=w,height=h,foreground=int((pred>.3).sum())))
    print(json.dumps(dict(pages=len(rows),model_bytes=a.model.stat().st_size,maps=rows)))

if __name__=='__main__':main()
