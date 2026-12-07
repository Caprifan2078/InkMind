"""Fixed full-page paired Tiny/Medium stress pilot; aggregate results only."""
import argparse,collections,hashlib,json,time
from pathlib import Path
import numpy as np
from PIL import Image
from run_hwr200_page_benchmark import (load_rows,build_ocr,sha256,DET_SHA256,REC_SHA256,
    DATASET_REVISION,ordered_text,summarize_run,compare_pages)
from notebook_crop_pilot import fetch_medium,MEDIUM_SHA256

def choose(rows,n=6):
    selected=[]
    for condition in ('scan','dark','light'):
        group=[r for r in rows if r['condition']==condition]
        # Fixed filename-only order, prefer distinct writers within a condition.
        group.sort(key=lambda r:hashlib.sha256(('inkmind-page-medium-v1:'+Path(r['image']).name).encode()).hexdigest())
        used=set();part=[]
        for r in group:
            if r['writer'] in used:continue
            used.add(r['writer']);part.append(r)
            if len(part)==n:break
        if len(part)!=n:raise ValueError('Insufficient distinct writers')
        selected.extend(part)
    return selected

def evaluate_pair(rows,models):
    records={k:[] for k in models};times={k:[] for k in models};errors=collections.Counter()
    Image.MAX_IMAGE_PIXELS=30000000
    for i,row in enumerate(rows):
        for profile in (('tiny','medium') if i%2==0 else ('medium','tiny')):
            start=time.perf_counter();failed=False
            try:
                with Image.open(row['image']) as source:
                    if source.width*source.height>30000000:raise ValueError('Image pixel limit')
                    bgr=np.asarray(source.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
                result=models[profile](bgr)
                prediction=ordered_text(getattr(result,'txts',None),getattr(result,'boxes',None))
            except Exception:
                prediction='';failed=True;errors[profile]+=1
            times[profile].append((time.perf_counter()-start)*1000)
            records[profile].append(dict(reference=row['reference'],prediction=prediction,writer=row['writer'],
                condition=row['condition'],sample_index=i,failed=failed))
    if any(errors[k]==len(rows) for k in models):raise ValueError('Model has no successful inference')
    return dict(profiles={k:summarize_run(records[k],times[k],errors[k]) for k in models},
        paired=compare_pages(records['tiny'],records['medium']))

def selftest():
    rows=[dict(image=Path(f'w{i}_{c}_p0.jpg'),writer=str(i),condition=c,reference='тест')
          for c in ('scan','dark','light') for i in range(10)]
    a=choose(rows);assert len(a)==18 and a==choose(list(reversed(rows)))
    assert all(len({r['writer'] for r in a if r['condition']==c})==6 for c in ('scan','dark','light'))
    try:choose(rows[:10])
    except ValueError:pass
    else:raise AssertionError('Incomplete conditions accepted')
    # Actual decode, inference adapter and scoring path with deterministic fake engines.
    import tempfile
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'page.png';Image.new('RGB',(16,16),'white').save(path)
        fixture=[dict(r,image=path) for r in a]
        def engine(text):
            return lambda image:SimpleNamespace(txts=[text],boxes=[[[0,0],[12,0],[12,8],[0,8]]])
        report=evaluate_pair(fixture,{'tiny':engine('тес'),'medium':engine('тест')})
        assert report['paired']['all']['char_improved']==18
        assert report['profiles']['medium']['all']['corpus_cer']==0
        assert report['profiles']['tiny']['all']['corpus_cer']==.25
    print('PASS: deterministic distinct-writer selection and paired image decode/scoring fixtures')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    for arg in ('dataset-root','det','tiny','medium','output'):p.add_argument('--'+arg,type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.dataset_root,a.det,a.tiny,a.medium,a.output)):p.error('Supply all paths')
    if sha256(a.det)!=DET_SHA256 or sha256(a.tiny)!=REC_SHA256:raise ValueError('Tiny/detector checksum mismatch')
    evidence=fetch_medium(a.medium)
    if sha256(a.medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
    rows,_=load_rows(a.dataset_root);selected=choose(rows)
    report=dict(dataset_revision=DATASET_REVISION,pages=len(selected),writers=len({r['writer'] for r in selected}),
                medium_model=evidence,tiny_sha256=REC_SHA256,detector_sha256=DET_SHA256,
                scope='Fixed 18-page HWR200 stress pilot; same detector and ordering; unknown pretraining overlap; no generalization or device claim.',
                result=evaluate_pair(selected,{'tiny':build_ocr(a.det,a.tiny),'medium':build_ocr(a.det,a.medium)}))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))

if __name__=='__main__':main()
