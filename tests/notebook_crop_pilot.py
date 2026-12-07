"""Fixed held-out notebook crop pilot, aggregate-only output, research use."""
import argparse, collections, hashlib, io, json, math, re, time, statistics, zipfile
from pathlib import Path, PurePosixPath
from notebook_range_zip import RangeZip, http_fetch
from probe_school_notebooks import read_pinned, SHA256, SIZE, audit, polygon_status

def key(value):
    return hashlib.sha256(('inkmind-notebook-pilot-v1:'+str(value)).encode()).hexdigest()

def select(data, pages=12, per_page=20):
    audit(data)
    images={x['id']:x for x in data['images']}
    grouped=collections.defaultdict(list)
    for i,ann in enumerate(data['annotations']):
        attrs=ann.get('attributes')
        text=attrs.get('translation') if isinstance(attrs,dict) else None
        image=images[ann['image_id']]
        if ann['category_id']==0 and isinstance(text,str) and re.search(r'[а-яё]',text,re.I) and polygon_status(ann.get('segmentation'),image)=='valid':
            grouped[image['id']].append((i,ann,text))
    chosen=sorted(grouped,key=key)[:pages]
    if len(chosen)!=pages:raise ValueError('Insufficient eligible pages')
    return [(images[p],sorted(grouped[p],key=lambda r:key(r[0]))[:per_page]) for p in chosen]

def member_for(name, entries):
    name=name.replace('\\','/')
    if not name or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts:
        raise ValueError('Unsafe metadata name')
    matches=[e for e in entries if e.filename==name]
    if not matches:matches=[e for e in entries if PurePosixPath(e.filename).name==PurePosixPath(name).name]
    if len(matches)!=1:raise ValueError('Missing or ambiguous archive member')
    e=matches[0]
    if not 0<e.file_size<=16*1024*1024 or e.flag_bits&1:raise ValueError('Unsafe image member size or encryption')
    return e

def crop_box(seg,width,height):
    polygons=seg if isinstance(seg[0],list) else [seg]
    coords=[(x,y) for p in polygons for x,y in zip(p[::2],p[1::2])]
    x0=max(0,math.floor(min(x for x,y in coords))-2)
    y0=max(0,math.floor(min(y for x,y in coords))-2)
    x1=min(width,math.ceil(max(x for x,y in coords))+2)
    y1=min(height,math.ceil(max(y for x,y in coords))+2)
    if x1<=x0 or y1<=y0:raise ValueError('Empty crop')
    return x0,y0,x1,y1

def pilot(data,det,rec):
    import numpy as np
    from PIL import Image
    from run_hwr200_page_benchmark import build_ocr, normalize, edit_distance, sha256, DET_SHA256, REC_SHA256
    if sha256(det)!=DET_SHA256 or sha256(rec)!=REC_SHA256:raise ValueError('Model checksum mismatch')
    selected=select(data)
    ocr=build_ocr(det,rec)
    counts=collections.Counter();times=[]
    Image.MAX_IMAGE_PIXELS=30000000
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        for meta,rows in selected:
            member=member_for(meta['file_name'],entries)
            raw=archive.read(member) # ZIP CRC checked by zipfile
            with Image.open(io.BytesIO(raw)) as im:
                if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image dimensions mismatch or limit exceeded')
                rgb=im.convert('RGB')
                for _,ann,ref in rows:
                    ref=normalize(ref)
                    start=time.perf_counter()
                    try:
                        crop=np.asarray(rgb.crop(crop_box(ann['segmentation'],rgb.width,rgb.height)),dtype=np.uint8)[:,:,::-1].copy()
                        result=ocr(crop,use_det=False,use_cls=False,use_rec=True)
                        pred=normalize(' '.join(getattr(result,'txts',None) or []))
                    except Exception:
                        pred='';counts['inference_errors']+=1
                    times.append((time.perf_counter()-start)*1000)
                    counts['samples']+=1;counts['exact']+=int(ref==pred);counts['empty']+=int(not pred)
                    counts['character_errors']+=edit_distance(ref,pred);counts['reference_characters']+=len(ref)
                    counts['word_errors']+=edit_distance(ref.split(),pred.split());counts['reference_words']+=len(ref.split())
            counts['pages']+=1
        report=dict(counts,transferred_bytes=source.used,range_requests=source.requests)
    if counts['samples']==0 or counts['inference_errors']==counts['samples']:raise ValueError('No valid recognition evidence')
    report.update(cer=counts['character_errors']/counts['reference_characters'],wer=counts['word_errors']/counts['reference_words'],
                  exact_fraction=counts['exact']/counts['samples'],latency_p50_ms=statistics.median(times),
                  scope='Exploratory test-only category 0 bounding-box crop recognition; no detector, writer independence, full ZIP hash or training-overlap claim')
    return report

def selftest():
    assert crop_box([1,1,9,1,9,9,1,9],10,10)==(0,0,10,10)
    assert crop_box([[4,4,8,4,8,8,4,8]],20,20)==(2,2,10,10)
    e=zipfile.ZipInfo('images/a.jpg');e.file_size=100
    assert member_for('a.jpg',[e]) is e
    for name,entries in [('a.jpg',[e,e]),('../a.jpg',[e]),('b.jpg',[e])]:
        try:member_for(name,entries)
        except ValueError:pass
        else:raise AssertionError('Unsafe member accepted')
    data=dict(images=[dict(id=i,file_name=str(i)+'.jpg',width=100,height=100) for i in range(15)],categories=[dict(id=0)],
              annotations=[dict(image_id=i,category_id=0,segmentation=[1,1,9,1,9,9,1,9],attributes={'translation':'тест'}) for i in range(15) for j in range(25)])
    a=select(data);assert len(a)==12 and all(len(r)==20 for _,r in a) and a==select(data)
    print('PASS: deterministic crop selection, geometry and safe archive member fixtures')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    p.add_argument('--annotations',type=Path);p.add_argument('--det',type=Path);p.add_argument('--rec',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not all((a.annotations,a.det,a.rec,a.output)):p.error('Supply pinned annotations, models and output')
        report=pilot(read_pinned(a.annotations,SHA256,SIZE),a.det,a.rec)
        a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
