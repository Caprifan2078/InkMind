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

def masked_crop(rgb, seg, masked):
    from PIL import Image, ImageDraw
    box=crop_box(seg,rgb.width,rgb.height)
    crop=rgb.crop(box)
    if not masked:return crop
    mask=Image.new('L',crop.size,0)
    draw=ImageDraw.Draw(mask)
    polygons=seg if isinstance(seg[0],list) else [seg]
    for poly in polygons:
        draw.polygon([(x-box[0],y-box[1]) for x,y in zip(poly[::2],poly[1::2])],fill=255)
    white=Image.new('RGB',crop.size,(255,255,255))
    white.paste(crop,mask=mask)
    return white

def validation_mask_pilot(data,det,rec,medium=None,split='validation'):
    import numpy as np
    from PIL import Image
    from run_hwr200_page_benchmark import build_ocr,normalize,edit_distance,sha256,DET_SHA256,REC_SHA256
    if sha256(det)!=DET_SHA256 or sha256(rec)!=REC_SHA256:raise ValueError('Model checksum mismatch')
    if split not in ('validation','test') or (split=='test' and medium is None):raise ValueError('Unsupported experiment split')
    if medium is not None and sha256(medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
    selected=select(data);ocr=build_ocr(det,rec)
    models={'bbox':ocr,'mask':ocr} if medium is None else {'tiny':ocr,'medium':build_ocr(det,medium)}
    profiles=tuple(models)
    Image.MAX_IMAGE_PIXELS=30000000
    totals={k:collections.Counter() for k in profiles};times={k:[] for k in totals};paired=collections.Counter()
    unique_refs=set();page_count=0;sample_index=0;page_deltas=[]
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        for meta,rows in selected:
            page_before={k:totals[k]['character_errors'] for k in profiles}
            raw=archive.read(member_for(meta['file_name'],entries))
            with Image.open(io.BytesIO(raw)) as im:
                if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image dimensions mismatch or limit exceeded')
                rgb=im.convert('RGB')
                for _,ann,raw_ref in rows:
                    ref=normalize(raw_ref);unique_refs.add(ref);scores={}
                    order=profiles if sample_index%2==0 else profiles[::-1]
                    for profile in order:
                        c=totals[profile];start=time.perf_counter()
                        try:
                            crop=np.asarray(masked_crop(rgb,ann['segmentation'],profile=='mask'),dtype=np.uint8)[:,:,::-1].copy()
                            result=models[profile](crop,use_det=False,use_cls=False,use_rec=True)
                            pred=normalize(' '.join(getattr(result,'txts',None) or []))
                        except Exception:
                            pred='';c['inference_errors']+=1
                        times[profile].append((time.perf_counter()-start)*1000)
                        ce=edit_distance(ref,pred);we=edit_distance(ref.split(),pred.split());scores[profile]=(ce,we)
                        c['samples']+=1;c['exact']+=int(ref==pred);c['empty']+=int(not pred)
                        c['character_errors']+=ce;c['word_errors']+=we;c['reference_characters']+=len(ref);c['reference_words']+=len(ref.split())
                    for i,k in enumerate(('character','word')):
                        before,after=scores[profiles[0]][i],scores[profiles[1]][i]
                        paired[k+'_improved' if after<before else k+'_regressed' if after>before else k+'_unchanged']+=1
                    sample_index+=1
            page_deltas.append((totals[profiles[1]]['character_errors']-page_before[profiles[1]])-(totals[profiles[0]]['character_errors']-page_before[profiles[0]]))
            page_count+=1
        transfer=dict(transferred_bytes=source.used,range_requests=source.requests)
    report={}
    for k,c in totals.items():
        if not c['samples'] or c['inference_errors']==c['samples']:raise ValueError('No valid recognition evidence')
        ordered=sorted(times[k])
        report[k]=dict(c,cer=c['character_errors']/c['reference_characters'],wer=c['word_errors']/c['reference_words'],exact_fraction=c['exact']/c['samples'],latency_p50_ms=statistics.median(ordered),latency_p95_ms=ordered[math.ceil(.95*len(ordered))-1])
    return dict(pages=page_count,samples=sample_index,unique_normalized_references=len(unique_refs),profiles=report,paired=dict(paired),**transfer,page_pairing=dict(improved=sum(d<0 for d in page_deltas),regressed=sum(d>0 for d in page_deltas),unchanged=sum(d==0 for d in page_deltas)),split=split,scope='Fixed category 0 crops, same labels and boxes, counterbalanced order. Test Tiny baseline previously observed; no blind or independent author claim. No automatic promotion.', experiment='mask' if medium is None else 'tiny_vs_medium')

def contrast_validation(data,det,medium):
    """Paired validation-only preprocessing experiment; no automatic model promotion."""
    import numpy as np
    from PIL import Image
    from photo_contrast_profiles import variants
    from run_hwr200_page_benchmark import build_ocr,normalize,edit_distance,sha256,DET_SHA256
    if sha256(det)!=DET_SHA256 or sha256(medium)!=MEDIUM_SHA256:raise ValueError('Model checksum mismatch')
    selected=select(data)
    names=('raw','color_levels','gray_levels');ocr=build_ocr(det,medium)
    totals={k:collections.Counter() for k in names};times={k:[] for k in names}
    paired={k:collections.Counter() for k in names[1:]};page_pair={k:collections.Counter() for k in names[1:]}
    transform_ms=[];changed=collections.Counter();sample=0
    Image.MAX_IMAGE_PIXELS=30000000
    with RangeZip(http_fetch) as source,zipfile.ZipFile(source) as archive:
        entries=archive.infolist()
        for meta,rows in selected:
            before={k:totals[k]['character_errors'] for k in names}
            raw=archive.read(member_for(meta['file_name'],entries))
            with Image.open(io.BytesIO(raw)) as im:
                if im.size!=(meta['width'],meta['height']) or im.width*im.height>30000000:raise ValueError('Image dimensions mismatch')
                rgb=im.convert('RGB')
                for _,ann,raw_ref in rows:
                    ref=normalize(raw_ref)
                    crop=np.asarray(masked_crop(rgb,ann['segmentation'],False),dtype=np.uint8)[:,:,::-1].copy()
                    start=time.perf_counter();images=variants(crop);transform_ms.append((time.perf_counter()-start)*1000)
                    for k in names[1:]:changed[k]+=int(not np.array_equal(images[k],crop))
                    # Rotate inference order, use independent copies to protect the paired input.
                    order=names[sample%3:]+names[:sample%3];scores={}
                    for k in order:
                        c=totals[k];start=time.perf_counter()
                        try:
                            result=ocr(images[k].copy(),use_det=False,use_cls=False,use_rec=True)
                            pred=normalize(' '.join(getattr(result,'txts',None) or []))
                        except Exception:
                            pred='';c['inference_errors']+=1
                        times[k].append((time.perf_counter()-start)*1000)
                        ce=edit_distance(ref,pred);scores[k]=ce
                        c['samples']+=1;c['exact']+=int(pred==ref);c['empty']+=int(not pred)
                        c['character_errors']+=ce;c['reference_characters']+=len(ref)
                        c['word_errors']+=edit_distance(ref.split(),pred.split());c['reference_words']+=len(ref.split())
                    for k in names[1:]:
                        paired[k]['improved' if scores[k]<scores['raw'] else 'regressed' if scores[k]>scores['raw'] else 'unchanged']+=1
                    sample+=1
            for k in names[1:]:
                delta=(totals[k]['character_errors']-before[k])-(totals['raw']['character_errors']-before['raw'])
                page_pair[k]['improved' if delta<0 else 'regressed' if delta>0 else 'unchanged']+=1
        transfer=dict(transferred_bytes=source.used,range_requests=source.requests)
    if sample!=240 or len(selected)!=12:raise ValueError('Expected fixed 240 validation crops')
    report={}
    for k,c in totals.items():
        if c['samples']!=sample or c['inference_errors']==sample:raise ValueError('Incomplete evaluation')
        report[k]=dict(c,cer=c['character_errors']/c['reference_characters'],wer=c['word_errors']/c['reference_words'],
                       exact_fraction=c['exact']/sample,latency_p50_ms=statistics.median(times[k]),
                       latency_p95_ms=sorted(times[k])[math.ceil(.95*sample)-1])
    return dict(experiment='medium_contrast_validation',split='validation',pages=len(selected),samples=sample,profiles=report,
                paired={k:dict(v) for k,v in paired.items()},page_pairing={k:dict(v) for k,v in page_pair.items()},
                changed_crops=dict(changed),transform_p50_ms=statistics.median(transform_ms),**transfer,
                scope='Exploratory validation crops; no test-set tuning, no independent author claim, no automatic promotion')

MEDIUM_REVISION='4f35024ef590b24c12101abfa5184c7fbb5f7299'
MEDIUM_SHA256='997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0'
MEDIUM_SIZE=62764959

def fetch_medium(path):
    """Fetch exactly the artifact measured in the validation comparison."""
    from pinned_model_cache import fetch_pinned
    repo='metrika-labs/PP-OCRv6_medium_rec_cyrillic_onnx'
    url='https://huggingface.co/'+repo+'/resolve/'+MEDIUM_REVISION+'/inference.onnx'
    transport=fetch_pinned(path,url,MEDIUM_SIZE,MEDIUM_SHA256)
    return dict(repository=repo,revision=MEDIUM_REVISION,sha256=MEDIUM_SHA256,bytes=MEDIUM_SIZE,license='Apache-2.0 (publisher metadata verified in validation run)',transport=transport)


def selftest():
    from pinned_model_cache import selftest as cache_selftest
    cache_selftest()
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
    from PIL import Image
    im=Image.new('RGB',(20,20),(10,20,30));seg=[4,4,12,4,4,12]
    base=masked_crop(im,seg,False);mask=masked_crop(im,seg,True)
    assert base.size==mask.size and base.getpixel((0,0))==(10,20,30)
    assert mask.getpixel((0,0))==(255,255,255) and mask.getpixel((3,3))==(10,20,30)
    assert im.getpixel((0,0))==(10,20,30)
    for n in range(3,103):
        p=[2,2,n+2,2,2,n+2];img=Image.new('RGB',(n+5,n+5),(0,0,0))
        c=masked_crop(img,p,True)
        assert c.getpixel((0,0))==(255,255,255) and c.getpixel((2,2))==(0,0,0)
        assert c.size==masked_crop(img,p,False).size
    print('PASS: 100 polygon masking fixtures; source and crop dimensions preserved')
    print('PASS: deterministic crop selection, geometry and safe archive member fixtures')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    p.add_argument('--mask-validation',action='store_true')
    p.add_argument('--compare-medium',type=Path)
    p.add_argument('--test-comparison',action='store_true')
    p.add_argument('--contrast-validation',action='store_true')
    p.add_argument('--annotations',type=Path);p.add_argument('--det',type=Path);p.add_argument('--rec',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not all((a.annotations,a.det,a.rec,a.output)):p.error('Supply pinned annotations, models and output')
        if a.compare_medium:
            from probe_school_notebooks import VAL_SHA256
            evidence=fetch_medium(a.compare_medium)
            if a.contrast_validation and a.test_comparison:p.error('Contrast experiment must stay on validation')
            data=read_pinned(a.annotations,SHA256,SIZE) if a.test_comparison else read_pinned(a.annotations,VAL_SHA256)
            report=contrast_validation(data,a.det,a.compare_medium) if a.contrast_validation else validation_mask_pilot(data,a.det,a.rec,a.compare_medium,split='test' if a.test_comparison else 'validation')
            report['medium_model']=evidence
        elif a.mask_validation:
            from probe_school_notebooks import VAL_SHA256
            report=validation_mask_pilot(read_pinned(a.annotations,VAL_SHA256),a.det,a.rec)
        else:
            report=pilot(read_pinned(a.annotations,SHA256,SIZE),a.det,a.rec)
        a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
