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

def inventory_bounds(reference, prediction):
    r, p = collections.Counter(reference), collections.Counter(prediction)
    missing = sum((r-p).values())
    excess = sum((p-r).values())
    return missing, excess, max(missing, excess)


def compare_order(reference, native, grouped, distance):
    ref, raw, ordered = reference.split(), native.split(), grouped.split()
    result = collections.Counter(pages=1, reference_words=len(ref))
    for name, tokens in (('native', raw), ('grouped', ordered)):
        missing, excess, bound = inventory_bounds(ref, tokens)
        errors = distance(ref, tokens)
        if errors < bound:
            raise ValueError('Invalid edit distance below token inventory bound')
        result.update({name+'_missing': missing, name+'_excess': excess,
                       name+'_inventory_lower_bound': bound, name+'_word_errors': errors,
                       name+'_above_inventory_bound': errors-bound})
    result['same_token_inventory'] = int(collections.Counter(raw) == collections.Counter(ordered))
    before, after = result['native_word_errors'], result['grouped_word_errors']
    result['grouping_improved' if after < before else 'grouping_regressed' if after > before else 'grouping_unchanged'] = 1
    return result


def order_selftest():
    import itertools
    from run_hwr200_page_benchmark import edit_distance
    r=compare_order('а б в','в б а','а б в',edit_distance)
    assert r['native_inventory_lower_bound']==0 and r['native_word_errors']==2
    assert r['grouping_improved']==1 and r['same_token_inventory']==1
    r=compare_order('а б в','а б в','а в',edit_distance)
    assert r['grouped_inventory_lower_bound']==1 and r['same_token_inventory']==0
    assert r['grouping_regressed']==1
    seq=[x for n in range(6) for x in itertools.product('аб',repeat=n)]
    for a in seq:
        for b in seq:
            m,e,lower=inventory_bounds(a,b)
            assert lower<=edit_distance(a,b) and m-e==len(a)-len(b)
    print('PASS: 3969 exhaustive token inventory bounds and fixed ordering cases')


def evaluate_pair(rows,models):
    from run_hwr200_page_benchmark import normalize,edit_distance
    records={k:[] for k in models};times={k:[] for k in models};errors=collections.Counter()
    diagnostics={k:collections.Counter() for k in models}
    Image.MAX_IMAGE_PIXELS=30000000
    for i,row in enumerate(rows):
        for profile in (('tiny','medium') if i%2==0 else ('medium','tiny')):
            start=time.perf_counter();failed=False;native=''
            try:
                with Image.open(row['image']) as source:
                    if source.width*source.height>30000000:raise ValueError('Image pixel limit')
                    bgr=np.asarray(source.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
                result=models[profile](bgr)
                texts=getattr(result,'txts',None)
                prediction=ordered_text(texts,getattr(result,'boxes',None))
                native=' '.join(str(x).strip() for x in texts if str(x).strip()) if isinstance(texts,(tuple,list)) else ''
            except Exception:
                prediction='';native='';failed=True;errors[profile]+=1
            times[profile].append((time.perf_counter()-start)*1000)
            diagnostics[profile].update(compare_order(normalize(row['reference']),normalize(native),normalize(prediction),edit_distance))
            records[profile].append(dict(reference=row['reference'],prediction=prediction,writer=row['writer'],
                condition=row['condition'],sample_index=i,failed=failed))
    if any(errors[k]==len(rows) for k in models):raise ValueError('Model has no successful inference')
    return dict(profiles={k:summarize_run(records[k],times[k],errors[k]) for k in models},
        paired=compare_pages(records['tiny'],records['medium']),
        ordering_diagnostic=dict(profiles={k:dict(v) for k,v in diagnostics.items()},
            scope='Native versus grouped order on identical inference results. Multiset edit lower bound is not exact attribution to detector, recognition or ordering. No labels or predictions emitted.'))

def linux_memory():
    """Process-only resident memory; Linux /proc reports values in KiB."""
    values={}
    for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines():
        if line.startswith(('VmRSS:', 'VmHWM:')):
            name,value,unit=line.split()
            if unit!='kB':raise ValueError('Unexpected memory unit')
            values[name[:-1]]=int(value)
    if set(values)!={'VmRSS','VmHWM'}:raise ValueError('Missing Linux memory counters')
    return dict(rss_kib=values['VmRSS'],peak_rss_kib=values['VmHWM'])

def resource_profile(rows,factory):
    import statistics
    before=linux_memory();start=time.perf_counter();cpu_start=time.process_time()
    model=factory()
    load_ms=(time.perf_counter()-start)*1000
    loaded=linux_memory()
    durations=[];failures=0;empty=0;ref_chars=0;char_errors=0
    from run_hwr200_page_benchmark import normalize,edit_distance
    Image.MAX_IMAGE_PIXELS=30000000
    for row in rows:
        t=time.perf_counter()
        try:
            with Image.open(row['image']) as source:
                if source.width*source.height>30000000:raise ValueError('Image pixel limit')
                bgr=np.asarray(source.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
            out=model(bgr)
            prediction=normalize(ordered_text(getattr(out,'txts',None),getattr(out,'boxes',None)))
        except Exception:
            failures+=1;prediction=''
        durations.append((time.perf_counter()-t)*1000)
        ref=normalize(row['reference']);ref_chars+=len(ref);char_errors+=edit_distance(ref,prediction)
        empty+=not prediction
    if not durations or failures==len(rows):raise ValueError('No resource inference evidence')
    end=linux_memory()
    return dict(pages=len(rows),before=before,after_model_load=loaded,after_inference=end,
                model_load_ms=load_ms,first_page_ms=durations[0],latencies_ms=durations,
                subsequent_median_ms=statistics.median(durations[1:]) if len(durations)>1 else None,
                process_cpu_ms=(time.process_time()-cpu_start)*1000,inference_errors=failures,
                empty_pages=empty,character_errors=char_errors,reference_characters=ref_chars)

def isolated_profiles(args):
    import subprocess,sys,tempfile
    reports={}
    with tempfile.TemporaryDirectory() as folder:
        for profile in ('tiny','medium'):
            output=Path(folder)/(profile+'.json')
            cmd=[sys.executable,str(Path(__file__).resolve()),'--resource-worker',profile,
                 '--dataset-root',str(args.dataset_root),'--det',str(args.det),
                 '--tiny',str(args.tiny),'--medium',str(args.medium),'--output',str(output)]
            run=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=240)
            if run.returncode!=0 or not output.is_file():raise RuntimeError('Isolated '+profile+' resource measurement failed')
            reports[profile]=json.loads(output.read_text(encoding='utf-8'))
    if any(v['pages']!=6 for v in reports.values()):raise ValueError('Resource sample count mismatch')
    if reports['tiny']['reference_characters']!=reports['medium']['reference_characters']:raise ValueError('Resource workload mismatch')
    return dict(profiles=reports,scope='Separate Linux processes, same fixed six pages (two per capture condition), model initialization and cold first page included; no mobile RAM or battery claim. Six observations only; no reliable tail-percentile estimate.')

def choose_order_confirmation(rows,n=12):
    excluded={r['image'] for r in choose(rows)}
    selected=[]
    for condition in ('scan','dark','light'):
        group=[r for r in rows if r['condition']==condition and r['image'] not in excluded]
        group.sort(key=lambda r:hashlib.sha256(('inkmind-order-confirm-v1:'+Path(r['image']).name).encode()).hexdigest())
        first=[];extra=[];writers=set()
        for row in group:
            if row['writer'] in writers:extra.append(row)
            else:first.append(row);writers.add(row['writer'])
        part=(first+extra)[:n]
        if len(part)!=n:raise ValueError('Insufficient confirmation pages')
        selected.extend(part)
    if len({r['image'] for r in selected})!=3*n or any(r['image'] in excluded for r in selected):
        raise ValueError('Confirmation page overlap')
    return selected


def confirm_order(rows,model):
    from run_hwr200_page_benchmark import normalize,edit_distance
    totals=collections.Counter()
    conditions=collections.defaultdict(collections.Counter)
    Image.MAX_IMAGE_PIXELS=30000000
    for row in rows:
        try:
            with Image.open(row['image']) as source:
                if source.width*source.height>30000000:raise ValueError('Image pixel limit')
                bgr=np.asarray(source.convert('RGB'),dtype=np.uint8)[:,:,::-1].copy()
            result=model(bgr)
            texts=getattr(result,'txts',None)
            native=' '.join(str(x).strip() for x in texts if str(x).strip()) if isinstance(texts,(tuple,list)) else ''
            grouped=ordered_text(texts,getattr(result,'boxes',None))
        except Exception:
            raise RuntimeError('Confirmation inference failed') from None
        ref=normalize(row['reference']);native=normalize(native);grouped=normalize(grouped)
        record=compare_order(ref,native,grouped,edit_distance)
        record.update(reference_characters=len(ref),native_character_errors=edit_distance(ref,native),
                      grouped_character_errors=edit_distance(ref,grouped),native_empty=int(not native),grouped_empty=int(not grouped))
        totals.update(record);conditions[row['condition']].update(record)
    if not totals['pages'] or totals['native_empty']==totals['pages']:
        raise ValueError('No valid recognition evidence')
    def summarize(c):
        return dict(c,native_cer=c['native_character_errors']/c['reference_characters'],
                    grouped_cer=c['grouped_character_errors']/c['reference_characters'],
                    native_wer=c['native_word_errors']/c['reference_words'],
                    grouped_wer=c['grouped_word_errors']/c['reference_words'])
    return dict(all=summarize(totals),by_condition={k:summarize(v) for k,v in sorted(conditions.items())},
                scope='One inference per page, identical recognized tokens compared in native and grouped order. 18 discovery pages excluded; other corpus overlap, writer independence and pretraining unknown.')


def selftest():
    order_selftest()
    rows=[dict(image=Path(f'w{i}_{c}_p0.jpg'),writer=str(i),condition=c,reference='тест')
          for c in ('scan','dark','light') for i in range(10)]
    a=choose(rows);assert len(a)==18 and a==choose(list(reversed(rows)))
    assert all(len({r['writer'] for r in a if r['condition']==c})==6 for c in ('scan','dark','light'))
    try:choose(rows[:10])
    except ValueError:pass
    else:raise AssertionError('Incomplete conditions accepted')
    wider=[dict(image=Path(f'w{i}_{c}_p0.jpg'),writer=str(i),condition=c,reference='тест') for c in ('scan','dark','light') for i in range(24)]
    confirmation=choose_order_confirmation(wider)
    assert len(confirmation)==36 and confirmation==choose_order_confirmation(list(reversed(wider)))
    assert not {r['image'] for r in confirmation}&{r['image'] for r in choose(wider)}
    for c in ('scan','dark','light'):assert sum(r['condition']==c for r in confirmation)==12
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
        assert report['ordering_diagnostic']['profiles']['tiny']['grouped_word_errors']==18
        assert report['ordering_diagnostic']['profiles']['medium']['grouped_word_errors']==0
        ordered=confirm_order(fixture,engine('тест'))
        assert ordered['all']['pages']==18 and ordered['all']['native_wer']==ordered['all']['grouped_wer']==0
        assert ordered['all']['same_token_inventory']==18
        measured=resource_profile(fixture[:6],lambda:engine('тест'))
        assert measured['pages']==6 and len(measured['latencies_ms'])==6
        assert measured['character_errors']==0 and measured['inference_errors']==0
        assert measured['after_inference']['peak_rss_kib']>=measured['before']['peak_rss_kib']
        assert measured['model_load_ms']>=0 and measured['subsequent_median_ms']>=0
    print('PASS: real Linux memory counters and isolated-profile workload fixture')

    print('PASS: deterministic distinct-writer selection and paired image decode/scoring fixtures')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    p.add_argument('--resource-worker',choices=('tiny','medium'))
    p.add_argument('--confirm-order',action='store_true')
    for arg in ('dataset-root','det','tiny','medium','output'):p.add_argument('--'+arg,type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.dataset_root,a.det,a.tiny,a.medium,a.output)):p.error('Supply all paths')
    if sha256(a.det)!=DET_SHA256 or sha256(a.tiny)!=REC_SHA256:raise ValueError('Tiny/detector checksum mismatch')
    if a.resource_worker:
        if sha256(a.medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
        rows,_=load_rows(a.dataset_root)
        result=resource_profile(choose(rows,n=2),lambda:build_ocr(a.det,a.tiny if a.resource_worker=='tiny' else a.medium))
        a.output.write_text(json.dumps(result),encoding='utf-8');return

    evidence=fetch_medium(a.medium)
    if sha256(a.medium)!=MEDIUM_SHA256:raise ValueError('Medium checksum mismatch')
    rows,_=load_rows(a.dataset_root)
    if a.confirm_order:
        selected=choose_order_confirmation(rows)
        report=dict(dataset_revision=DATASET_REVISION,pages=len(selected),writers=len({r['writer'] for r in selected}),medium_model=evidence,detector_sha256=DET_SHA256,discovery_pages_excluded=18,result=confirm_order(selected,build_ocr(a.det,a.medium)))
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report));return
    selected=choose(rows)
    resources=isolated_profiles(a)
    report=dict(dataset_revision=DATASET_REVISION,pages=len(selected),writers=len({r['writer'] for r in selected}),
                medium_model=evidence,tiny_sha256=REC_SHA256,detector_sha256=DET_SHA256,
                scope='Fixed 18-page HWR200 stress pilot; same detector and ordering; unknown pretraining overlap; no generalization or device claim.',
                resource_profile=resources,
                result=evaluate_pair(selected,{'tiny':build_ocr(a.det,a.tiny),'medium':build_ocr(a.det,a.medium)}))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))

if __name__=='__main__':main()
