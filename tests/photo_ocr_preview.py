"""Offline photo OCR preview: native reading order first, optional safe alternative.
Research CLI; not yet integrated into the Android app. No network calls.
"""
import argparse
import collections
import json
import os
import tempfile
import unicodedata
from pathlib import Path

def tokens(text):
    return collections.Counter(unicodedata.normalize('NFC',text).split())

def reading_variants(texts,boxes,group):
    if texts is None:
        return dict(text='',alternative=None,review_required=True,reason='empty')
    if not isinstance(texts,(tuple,list)) or not all(isinstance(t,str) for t in texts):
        raise ValueError('Invalid OCR text sequence')
    parts=[t.strip() for t in texts if t.strip()]
    native='\n'.join(parts)
    if not native:
        return dict(text='',alternative=None,review_required=True,reason='empty')
    # Never discard recognized tokens just to reconstruct geometry.
    alternative=group(texts,boxes)
    if not isinstance(alternative,str) or tokens(native)!=tokens(alternative):
        return dict(text=native,alternative=None,review_required=True,reason='unsafe_geometry_alternative')
    if native.split()==alternative.split():
        return dict(text=native,alternative=None,review_required=True,reason='same_token_order')
    return dict(text=native,alternative=alternative,review_required=True,reason='different_reading_order')

def write_report(path,report):
    path=Path(path)
    if path.exists() or path.is_symlink():raise FileExistsError('Refusing to overwrite existing output')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as out:
            temp=Path(out.name)
            json.dump(report,out,ensure_ascii=False,indent=2)
            out.flush();os.fsync(out.fileno())
        # Atomic publication without replacing a pre-existing destination.
        os.link(temp,path)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)

def recognize(image,det,rec):
    import numpy as np
    from PIL import Image
    from run_hwr200_page_benchmark import build_ocr,ordered_text,sha256,DET_SHA256,REC_SHA256
    from notebook_crop_pilot import MEDIUM_SHA256
    if sha256(det)!=DET_SHA256:raise ValueError('Detector checksum mismatch')
    checksum=sha256(rec)
    if checksum not in (REC_SHA256,MEDIUM_SHA256):raise ValueError('Unknown recognition model')
    if image.stat().st_size>64*1024*1024:raise ValueError('Image file exceeds 64 MiB')
    Image.MAX_IMAGE_PIXELS=30000000
    with Image.open(image) as source:
        if source.width*source.height>30000000:raise ValueError('Image exceeds pixel limit')
        bgr=np.asarray(source.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
    model=build_ocr(det,rec)
    result=model(bgr)
    report=reading_variants(getattr(result,'txts',None),getattr(result,'boxes',None),ordered_text)
    report.update(model='Medium' if checksum==MEDIUM_SHA256 else 'Tiny',model_sha256=checksum,
                  scope='Local research preview; verify transcription against the image. No trained-model independence or Android compatibility claim.')
    return report

def selftest():
    from run_hwr200_page_benchmark import ordered_text
    def box(x,y):return [[x,y],[x+10,y],[x+10,y+8],[x,y+8]]
    raw=['первое','второе','третье']
    report=reading_variants(raw,[box(0,20),box(0,0),box(0,40)],ordered_text)
    assert report['text']=='первое\nвторое\nтретье'
    assert report['alternative']=='второе\nпервое\nтретье'
    assert reading_variants(raw,[box(0,0),box(0,20),box(0,40)],ordered_text)['alternative'] is None
    assert reading_variants(raw,None,lambda t,b:'первое')['reason']=='unsafe_geometry_alternative'
    assert reading_variants(None,None,ordered_text)['reason']=='empty'
    for n in range(1,201):
        items=['слово'+str(i) for i in range(n)]
        r=reading_variants(items,None,lambda t,b:' '.join(reversed(t)))
        assert r['text'].split()==items and r['review_required']
        assert r['alternative'] is None if n==1 else tokens(r['alternative'])==tokens(r['text'])
        dropped=reading_variants(items,None,lambda t,b:' '.join(t[:-1]))
        assert dropped['alternative'] is None and dropped['text'].split()==items
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'result.json'
        write_report(path,report)
        assert json.loads(path.read_text(encoding='utf-8'))==report
        try:write_report(path,{'text':'overwrite'})
        except FileExistsError:pass
        else:raise AssertionError('Existing output overwritten')
        assert json.loads(path.read_text(encoding='utf-8'))==report
    print('PASS: 200 reading-order preservation cases, real geometry fixtures and no-overwrite export')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    for name in ('image','det','rec','output'):p.add_argument('--'+name,type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not all((a.image,a.det,a.rec,a.output)):p.error('Supply local image, detector, recognition weights and new output path')
        if a.output.exists() or a.output.is_symlink():p.error('Output already exists')
        write_report(a.output,recognize(a.image,a.det,a.rec))
