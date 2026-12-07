"""Create 24 geometry-selected real crop fixtures and Python ONNX reference outputs.
Local CI temporary inputs only; no raw data included in uploaded aggregate reports.
"""
import argparse,collections,hashlib,io,json,math,re,zipfile
from pathlib import Path,PurePosixPath
from notebook_range_zip import RangeZip,http_fetch
from probe_school_notebooks import read_pinned,VAL_SHA256,audit,polygon_status
from photo_ctc_model_contract import verify_model

def box(seg,w,h):
    polygons=seg if isinstance(seg[0],list) else [seg]
    coords=[(x,y) for p in polygons for x,y in zip(p[::2],p[1::2])]
    return (max(0,math.floor(min(x for x,y in coords))-2),max(0,math.floor(min(y for x,y in coords))-2),
            min(w,math.ceil(max(x for x,y in coords))+2),min(h,math.ceil(max(y for x,y in coords))+2))

def key(x):return hashlib.sha256(('inkmind-mobile-v1:'+str(x)).encode()).hexdigest()

def select(data):
    audit(data)
    images={x['id']:x for x in data['images']}
    grouped=collections.defaultdict(list)
    for i,ann in enumerate(data['annotations']):
        meta=images[ann['image_id']]
        text=(ann.get('attributes') or {}).get('translation')
        if ann['category_id']!=0 or not isinstance(text,str) or not re.search(r'[а-яё]',text,re.I) or polygon_status(ann.get('segmentation'),meta)!='valid':continue
        x,y,X,Y=box(ann['segmentation'],meta['width'],meta['height'])
        if X-x<Y-y or Y-y<8 or X-x>20*(Y-y):continue
        grouped[meta['id']].append((i,(x,y,X,Y),text))
    chosen=sorted((p for p in grouped if len(grouped[p])>=6),key=key)[:4]
    if len(chosen)!=4:raise ValueError('Insufficient horizontal word crops')
    return [(images[p],sorted(grouped[p],key=lambda r:key(r[0]))[:6]) for p in chosen]

def member_for(name,entries):
    name=name.replace('\\','/')
    if not name or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts:raise ValueError('Unsafe image name')
    matches=[e for e in entries if e.filename==name]
    if not matches:matches=[e for e in entries if PurePosixPath(e.filename).name==PurePosixPath(name).name]
    if len(matches)!=1 or not 0<matches[0].file_size<=16*1024*1024 or matches[0].flag_bits&1:raise ValueError('Unsafe image member')
    return matches[0]

def prepare(annotations,model,output):
    import cv2
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    verify_model(model)
    data=read_pinned(annotations,VAL_SHA256)
    selected=select(data)
    output.mkdir(parents=True,exist_ok=False)
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=opts,providers=['CPUExecutionProvider'])
    decoder=CTCLabelDecode(character=session.get_modelmeta().custom_metadata_map['character'].splitlines())
    manifest=[]
    Image.MAX_IMAGE_PIXELS=30000000
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        for meta,rows in selected:
            raw=archive.read(member_for(meta['file_name'],archive.infolist()))
            with Image.open(io.BytesIO(raw)) as im:
                if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image shape mismatch')
                rgb=im.convert('RGB')
                for _,bounds,reference in rows:
                    crop=rgb.crop(bounds)
                    w,h=crop.size;resized=(48*w+h-1)//h;padded=(max(640,72*w//h)+7)//8*8
                    bgr=np.asarray(crop,dtype=np.uint8)[:,:,::-1].copy()
                    resized_image=cv2.resize(bgr,(resized,48)).astype(np.float32).transpose(2,0,1)/255
                    tensor=np.zeros((1,3,48,padded),dtype=np.float32)
                    tensor[0,:,:,:resized]=(resized_image-.5)/.5
                    scores=session.run(None,{'x':tensor})[0]
                    prediction=decoder.decode(scores.argmax(axis=2),scores.max(axis=2),remove_duplicate=True)[0][0][0]
                    name=f'{len(manifest):02d}.png'
                    crop.save(output/name)
                    manifest.append(dict(file=name,reference=reference,python=prediction))
        print(json.dumps(dict(samples=len(manifest),pages=len(selected),transferred_bytes=source.used,range_requests=source.requests)))
    if len(manifest)!=24:raise ValueError('Fixture count mismatch')
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('annotations','model','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();prepare(a.annotations,a.model,a.output)
