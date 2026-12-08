"""Full-page PP-OCRv6 stress benchmark on the handwritten-only Russian page set.
Artifacts contain aggregate metrics only: no images, text, file names or writer IDs.
"""
import argparse,collections,csv,hashlib,json,re,statistics,time,unicodedata
from pathlib import Path,PurePosixPath
import numpy as np
from PIL import Image

DATASET_REVISION="6cc8ed1c3345db0874e27944c8d3d034fd342bd0"
REC_REVISION="97605e1c5693397348c36071659e3ff30adb276f"
REC_SHA256="d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05"
DET_SHA256="f42c0fbd294d95eac1a550e131b277dac97462c8025fa4b6c3cec1b7894bd3d5"

def normalize(text):
    return " ".join(unicodedata.normalize("NFC",str(text)).casefold().split())

def edit_distance(a,b):
    """Exact unit-cost Levenshtein, bit-parallel DP for characters or word tokens."""
    if a==b:return 0
    if len(a)>len(b):a,b=b,a
    m=len(a)
    if not m:return len(b)
    masks={}
    for i,token in enumerate(a):masks[token]=masks.get(token,0)|(1<<i)
    mask=(1<<m)-1;high=1<<(m-1)
    positive=mask;negative=0;score=m
    for token in b:
        equal=masks.get(token,0)
        xv=equal|negative
        xh=(((equal&positive)+positive)^positive)|equal
        ph=negative|~(xh|positive)
        mh=positive&xh
        score+=int(bool(ph&high))-int(bool(mh&high))
        ph=(ph<<1)|1;mh<<=1
        positive=(mh|~(xv|ph))&mask
        negative=(ph&xv)&mask
    return score

def _reference_edit_distance(a,b):
    if a==b:return 0
    while a and b and a[0]==b[0]:a=a[1:];b=b[1:]
    while a and b and a[-1]==b[-1]:a=a[:-1];b=b[:-1]
    if not a:return len(b)
    if not b:return len(a)
    if len(a)>len(b):a,b=b,a
    prev=list(range(len(a)+1))
    for j,y in enumerate(b,1):
        cur=[j]
        for i,x in enumerate(a,1):
            cur.append(min(cur[-1]+1,prev[i]+1,prev[i-1]+(x!=y)))
        prev=cur
    return prev[-1]

def distance_selftest():
    import itertools,random
    values=[''.join(t) for n in range(6) for t in itertools.product('аб',repeat=n)]
    for a in values:
        for b in values:assert edit_distance(a,b)==_reference_edit_distance(a,b),(a,b)
    rng=random.Random(20261206)
    for _ in range(1000):
        a=[rng.choice(['слово','ёж','🙂','12','-']) for _ in range(rng.randrange(65))]
        b=[rng.choice(['слово','ёж','🙂','12','-']) for _ in range(rng.randrange(65))]
        assert edit_distance(a,b)==_reference_edit_distance(a,b),(a,b)
    for n in (31,32,63,64,65,127,128,129,1024,4096):
        assert edit_distance('а'*n,'б'*n)==n
        assert edit_distance('а'*n,'а'*(n+3))==3
    print('PASS: 4969 exhaustive and randomized distance pairs, 20 boundary assertions')

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def passage_overlap(rows, exact_groups=()):
    """Measure exact shared token windows across writers; aggregate counts only."""
    tokens=[re.findall(r'[^\W_]+',normalize(r['reference'])) for r in rows]
    result={}
    for size in (12,24):
        windows=collections.defaultdict(set)
        for i,words in enumerate(tokens):
            for j in range(len(words)-size+1):
                windows[tuple(words[j:j+size])].add(i)
        pairs=set();affected=set();shared=0
        writers={r['writer'] for r in rows};parents={w:w for w in writers}
        def root(w):
            while parents[w]!=w:
                parents[w]=parents[parents[w]];w=parents[w]
            return w
        for pages in windows.values():
            ws={rows[i]['writer'] for i in pages}
            if len(ws)<2:continue
            shared+=1;affected.update(pages)
            first=root(next(iter(ws)))
            for w in ws:parents[root(w)]=first
            ordered=sorted(pages)
            for j,a in enumerate(ordered):
                for b in ordered[j+1:]:
                    if rows[a]['writer']!=rows[b]['writer']:pairs.add((a,b))
        components=collections.Counter(root(w) for w in writers)
        result[str(size)]=dict(shared_windows=shared,cross_writer_page_pairs=len(pairs),
            affected_pages=len(affected),affected_writers=len({rows[i]['writer'] for i in affected}),
            writer_components=len(components),largest_writer_component=max(components.values(),default=0))
        # Join independent evidence before defining a writer-disjoint split.
        if exact_groups:
            for group in exact_groups:
                first=root(group[0]['writer'])
                for row in group[1:]:parents[root(row['writer'])]=first
            combined=collections.Counter(root(w) for w in writers)
            result[str(size)]['combined_writer_components']=len(combined)
            result[str(size)]['combined_largest_writer_component']=max(combined.values(),default=0)
    return result

def passage_selftest():
    shared=' '.join('слово'+str(i) for i in range(24))
    rows=[dict(writer='private-a',reference='начало '+shared),dict(writer='private-b',reference=shared+' конец'),dict(writer='private-c',reference='другое')]
    r=passage_overlap(rows)
    assert r['24']==dict(shared_windows=1,cross_writer_page_pairs=1,affected_pages=2,affected_writers=2,writer_components=2,largest_writer_component=2)
    assert r['12']['shared_windows']==13
    assert 'private-' not in json.dumps(r) and 'слово' not in json.dumps(r,ensure_ascii=False)
    for n in range(1,101):
        samples=[dict(writer=str(i),reference=shared+' '+str(i)) for i in range(n)]
        r=passage_overlap(samples)['24']
        assert r['cross_writer_page_pairs']==n*(n-1)//2
        assert r['affected_pages']==(n if n>1 else 0)
        assert r['largest_writer_component']==n
        assert r['writer_components']==1
    assert passage_overlap([dict(writer='one',reference=shared)]*3)['24']['shared_windows']==0
    assert passage_overlap([])['24']['writer_components']==0
    mixed=[dict(writer='a',reference='unique'),dict(writer='b',reference=shared),dict(writer='c',reference=shared+' end'),dict(writer='d',reference='isolated')]
    p=passage_overlap(mixed,[[mixed[0],mixed[1]]])['24']
    assert p['writer_components']==3 and p['largest_writer_component']==2
    assert p['combined_writer_components']==2 and p['combined_largest_writer_component']==3
    for n in range(3,101):
        linked=[dict(writer=str(i),reference=shared if i>=1 else 'unique') for i in range(n)]
        p=passage_overlap(linked,[[linked[0],linked[1]]])['24']
        assert p['combined_writer_components']==1 and p['combined_largest_writer_component']==n

    print('PASS: shared passage detection, same-writer exclusion, privacy and 100 cross-writer stress scenarios')

def corpus_integrity(rows):
    """Aggregate duplicate evidence; never export hashes, labels or writer IDs."""
    images=collections.defaultdict(list)
    texts=collections.defaultdict(list)
    parents={row['writer']:row['writer'] for row in rows}
    def root(w):
        while parents[w]!=w:
            parents[w]=parents[parents[w]];w=parents[w]
        return w
    for row in rows:
        images[sha256(row['image'])].append(row)
        texts[normalize(row['reference'])].append(row)
    for group in list(images.values())+list(texts.values()):
        first=root(group[0]['writer'])
        for row in group[1:]:parents[root(row['writer'])]=first
    def counts(groups):
        repeated=[g for g in groups.values() if len(g)>1]
        return dict(unique=len(groups),duplicate_groups=len(repeated),
            duplicate_copies=sum(len(g)-1 for g in repeated),
            cross_writer_groups=sum(len({r['writer'] for r in g})>1 for g in repeated),
            cross_condition_groups=sum(len({r['condition'] for r in g})>1 for g in repeated))
    components=collections.Counter(root(w) for w in parents)
    return dict(image_bytes=counts(images),normalized_reference=counts(texts),
        conflicting_image_labels=sum(len({normalize(r['reference']) for r in g})>1 for g in images.values()),
        writer_components=len(components),largest_writer_component=max(components.values(),default=0),
        passage_overlap=passage_overlap(rows,list(images.values())+list(texts.values())),
        scope='Exact image bytes, normalized full-page references, and shared contiguous 12/24-token windows; paraphrases, near-duplicate images and model training overlap remain unverified.')

def integrity_selftest():
    import tempfile,json
    with tempfile.TemporaryDirectory() as tmp:
        paths=[Path(tmp)/str(i) for i in range(5)]
        for i,p in enumerate(paths):p.write_bytes(bytes([i if i!=1 else 0]))
        rows=[dict(image=p,writer=w,reference=t,condition=c) for p,w,t,c in zip(paths,
            ['private-a','private-a','private-b','private-c','private-d'],
            [' Секрет ','секрет','СЕКРЕТ','другой','другой'],
            ['scan','light','dark','scan','dark'])]
        r=corpus_integrity(rows)
        assert r['image_bytes']==dict(unique=4,duplicate_groups=1,duplicate_copies=1,cross_writer_groups=0,cross_condition_groups=1)
        assert r['normalized_reference']==dict(unique=2,duplicate_groups=2,duplicate_copies=3,cross_writer_groups=2,cross_condition_groups=2)
        assert r['writer_components']==2 and r['largest_writer_component']==2
        assert r['conflicting_image_labels']==0
        assert 'private-' not in json.dumps(r) and 'секрет' not in json.dumps(r,ensure_ascii=False)
        rows[1]['reference']='иная метка'
        assert corpus_integrity(rows)['conflicting_image_labels']==1
        for i in range(1,101):
            sample=[dict(image=paths[j%5],writer=str(j),reference='shared',condition='scan') for j in range(i)]
            v=corpus_integrity(sample)
            assert v['writer_components']==1 and v['largest_writer_component']==i
            assert v['normalized_reference']['duplicate_copies']==i-1
    print('PASS: duplicate image/reference evidence, connected writers, conflicting labels, privacy and 100 stress scenarios')

def ordered_text(texts,boxes):
    if not isinstance(texts,(tuple,list)) or not texts:return ""
    if boxes is None or len(boxes)!=len(texts):
        return "\n".join(str(x).strip() for x in texts if str(x).strip())
    items=[]
    for text,box in zip(texts,boxes):
        value=str(text).strip()
        if not value:continue
        p=np.asarray(box,dtype=float)
        if p.shape!=(4,2) or not np.isfinite(p).all():continue
        x0=float(p[:,0].min());x1=float(p[:,0].max())
        y0=float(p[:,1].min());y1=float(p[:,1].max())
        items.append(dict(text=value,x0=x0,x1=x1,y0=y0,y1=y1,
                          cy=(y0+y1)/2,h=max(1.,y1-y0)))
    if not items:return "\n".join(str(x).strip() for x in texts if str(x).strip())
    items.sort(key=lambda x:(x["cy"],x["x0"]));lines=[]
    for item in items:
        best=None;score_best=float("inf")
        for line in lines:
            overlap=max(0.,min(item["y1"],line["y1"])-max(item["y0"],line["y0"]))
            ratio=overlap/max(1.,min(item["h"],line["h"]))
            delta=abs(item["cy"]-line["cy"])
            if ratio>=.25 or delta<=.45*max(item["h"],line["h"]):
                score=delta/max(1.,max(item["h"],line["h"]))
                if score<score_best:best=line;score_best=score
        if best is None:
            lines.append(dict(items=[item],y0=item["y0"],y1=item["y1"],cy=item["cy"],h=item["h"]))
        else:
            best["items"].append(item)
            best["y0"]=min(best["y0"],item["y0"]);best["y1"]=max(best["y1"],item["y1"])
            best["cy"]=statistics.median(x["cy"] for x in best["items"])
            best["h"]=max(1.,best["y1"]-best["y0"])
    lines.sort(key=lambda x:(x["y0"],min(i["x0"] for i in x["items"])))
    return "\n".join(" ".join(i["text"] for i in sorted(line["items"],key=lambda x:x["x0"])) for line in lines)

def summarize(rows):
    if not rows:raise ValueError("Empty evaluation group")
    ce=rc=we=rw=exact=empty=runaway=0;page_cer=[];page_wer=[]
    for row in rows:
        ref=normalize(row["reference"]);pred=normalize(row["prediction"])
        c=edit_distance(ref,pred);w=edit_distance(ref.split(),pred.split())
        ce+=c;rc+=len(ref);we+=w;rw+=len(ref.split())
        exact+=int(ref==pred);empty+=int(not pred);runaway+=int(len(pred)>max(1000,3*len(ref)))
        page_cer.append(min(1.,c/max(1,len(ref))))
        page_wer.append(min(1.,w/max(1,len(ref.split()))))
    return dict(pages=len(rows),exact_pages=exact,exact_page_accuracy=exact/len(rows),
        empty_pages=empty,runaway_pages=runaway,corpus_cer=ce/max(1,rc),corpus_wer=we/max(1,rw),
        page_mean_cer_capped=statistics.mean(page_cer),page_mean_wer_capped=statistics.mean(page_wer),
        reference_characters=rc,reference_words=rw,character_errors=ce,word_errors=we)

def load_rows(root):
    root=Path(root).resolve();csv_path=root/"data.csv"
    if not csv_path.is_file():raise FileNotFoundError("Pinned handwritten benchmark data.csv is missing")
    rows=[]
    with csv_path.open("r",encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            rel=PurePosixPath(row.get("image_path",""))
            if rel.is_absolute() or ".." in rel.parts or not rel.parts:raise ValueError("Unsafe image path")
            image=root.joinpath(*rel.parts).resolve()
            if not image.is_relative_to(root) or not image.is_file():raise ValueError("Missing or escaped image")
            name=rel.name;writer=re.search(r"^w(\d+)_",name);condition=re.search(r"_(scan|dark|light)_p\d+\.",name,re.I)
            text=row.get("text","")
            if not writer or not condition or not text.strip():raise ValueError("Invalid annotation")
            rows.append(dict(image=image,reference=text,writer=writer.group(1),condition=condition.group(1).lower()))
    if len(rows)!=199 or len({str(x["image"]) for x in rows})!=199:raise ValueError("Expected 199 unique pages")
    if len({x["writer"] for x in rows})!=30:raise ValueError("Expected 30 writers")
    counts={k:sum(x["condition"]==k for x in rows) for k in ("scan","dark","light")}
    if counts!={"scan":75,"dark":68,"light":56}:raise ValueError("Capture-condition counts changed")
    return rows,counts

def build_ocr(det_path,rec_path,overrides=None):
    from rapidocr import RapidOCR
    params={
        "Global.use_det":True,"Global.use_cls":False,"Global.use_rec":True,
        "Det.model_path":str(Path(det_path).resolve()),"Rec.model_path":str(Path(rec_path).resolve()),
        "Rec.lang_type":"cyrillic","Rec.rec_img_shape":[3,48,640],
        "EngineConfig.onnxruntime.intra_op_num_threads":2,
        "EngineConfig.onnxruntime.inter_op_num_threads":1}
    if overrides:
        if set(overrides)-{"Det.unclip_ratio","Det.use_dilation"}:raise ValueError("Unsupported research override")
        params.update(overrides)
    ocr=RapidOCR(params=params)
    load_det=getattr(ocr,"_load_det_model",None);load_rec=getattr(ocr,"_load_rec_model",None)
    if not callable(load_det) or not callable(load_rec):raise RuntimeError("RapidOCR 3.10 initializers unavailable")
    load_det();load_rec()
    rec=getattr(ocr,"text_rec",None);resize=getattr(rec,"resize_norm_img",None)
    if not callable(resize):raise RuntimeError("Recognition resize adapter unavailable")
    rec.rec_image_shape=[3,48,48]
    rec.resize_norm_img=lambda img,ratio:resize(img,max(640/48,1.5*ratio))
    return ocr

def enhance_contrast(bgr):
    """Fixed research-only contrast profile; never inspect reference labels."""
    import cv2
    if bgr.ndim!=3 or bgr.shape[2]!=3 or bgr.dtype!=np.uint8 or not bgr.size:
        raise ValueError("Invalid BGR image")
    gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
    clahe=cv2.createCLAHE(clipLimit=2.0,tileGridSize=(8,8))
    return cv2.cvtColor(clahe.apply(gray),cv2.COLOR_GRAY2BGR)

def compare_pages(baseline,variant):
    if not baseline or len(baseline)!=len(variant):
        raise ValueError("Unpaired page comparison")
    counts=collections.Counter()
    by_condition=collections.defaultdict(collections.Counter)
    for a,b in zip(baseline,variant):
        if any(a[k]!=b[k] for k in ("reference","writer","condition","sample_index")):
            raise ValueError("Page pairing mismatch")
        ref=normalize(a["reference"])
        p=normalize(a["prediction"]);q=normalize(b["prediction"])
        d=edit_distance(ref,p);e=edit_distance(ref,q)
        dw=edit_distance(ref.split(),p.split());ew=edit_distance(ref.split(),q.split())
        for c in (counts,by_condition[a["condition"]]):
            c["pages"]+=1
            c["char_errors_before"]+=d;c["char_errors_after"]+=e
            c["word_errors_before"]+=dw;c["word_errors_after"]+=ew
            c["char_improved"]+=e<d;c["char_regressed"]+=e>d;c["char_unchanged"]+=e==d
            c["word_improved"]+=ew<dw;c["word_regressed"]+=ew>dw;c["word_unchanged"]+=ew==dw
            c["reference_characters"]+=len(ref);c["reference_words"]+=len(ref.split())
            c["empty_before"]+=not p;c["empty_after"]+=not q
            c["inference_errors_before"]+=bool(a.get("failed"));c["inference_errors_after"]+=bool(b.get("failed"))
    def metrics(c):
        return dict(c,delta_cer=(c["char_errors_after"]-c["char_errors_before"])/max(1,c["reference_characters"]),
            delta_wer=(c["word_errors_after"]-c["word_errors_before"])/max(1,c["reference_words"]))
    return dict(all=metrics(counts),by_condition={k:metrics(c) for k,c in sorted(by_condition.items())})

def summarize_run(records,times,errors):
    by_condition={k:summarize([r for r in records if r["condition"]==k]) for k in ("scan","dark","light")}
    by_writer=[summarize([r for r in records if r["writer"]==w]) for w in sorted({r["writer"] for r in records})]
    acc=[x["exact_page_accuracy"] for x in by_writer];times=sorted(times)
    q=lambda p:times[min(len(times)-1,round((len(times)-1)*p))]
    return dict(all=summarize(records),by_condition=by_condition,
        writer_summary=dict(writers=len(by_writer),exact_accuracy_min=min(acc),
            exact_accuracy_median=statistics.median(acc),exact_accuracy_max=max(acc)),
        inference_errors=errors,latency_ms=dict(p50=q(.5),p95=q(.95),max=max(times)))

def evaluate(rows,ocr):
    records={"baseline":[],"clahe":[]};times={"baseline":[],"clahe":[]};errors=collections.Counter()
    for i,row in enumerate(rows):
        # Counterbalance pass order; decode and preprocess independently for each timed pass.
        order=("baseline","clahe") if i%2==0 else ("clahe","baseline")
        for profile in order:
            start=time.perf_counter();failed=False
            try:
                with Image.open(row["image"]) as source:bgr=np.asarray(source.convert("RGB"),dtype=np.uint8)[:,:,::-1].copy()
                if profile=="clahe":bgr=enhance_contrast(bgr)
                result=ocr(bgr)
                prediction=ordered_text(getattr(result,"txts",None),getattr(result,"boxes",None))
            except Exception:
                prediction="";errors[profile]+=1;failed=True
            times[profile].append((time.perf_counter()-start)*1000)
            records[profile].append(dict(reference=row["reference"],prediction=prediction,writer=row["writer"],
                condition=row["condition"],sample_index=i,failed=failed))
    baseline=summarize_run(records["baseline"],times["baseline"],errors["baseline"])
    alternative=summarize_run(records["clahe"],times["clahe"],errors["clahe"])
    baseline["contrast_experiment"]=dict(profile="Grayscale CLAHE, clipLimit=2, tiles=8x8; all pages; no label-based selection",
        result=alternative,paired=compare_pages(records["baseline"],records["clahe"]),
        scope="Exploratory paired stress test; no automatic promotion. Timings include decode and preprocessing; no device benchmark.")
    return baseline

def selftest():
    def b(x0,y0,x1,y1):return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
    assert ordered_text(["world","hello","next"],[b(40,10,80,20),b(5,10,35,20),b(5,40,35,50)])=="hello world\nnext"
    assert normalize(" ЁЖ \n ёлка ")=="ёж ёлка"
    assert edit_distance("кот","кот")==0 and edit_distance("дом","том")==1
    m=summarize([dict(reference="кот",prediction="кот"),dict(reference="дом",prediction="том")])
    assert m["pages"]==2 and m["exact_pages"]==1 and m["corpus_cer"]>0 and m["page_mean_wer_capped"]<=1
    # Contrast preprocessing must preserve dimensions, dtype, source and channel contract.
    gradient=np.tile(np.arange(100,140,dtype=np.uint8),(40,1))
    image=np.stack([gradient]*3,axis=-1);before=image.copy()
    enhanced=enhance_contrast(image)
    assert enhanced.shape==image.shape and enhanced.dtype==image.dtype
    assert np.array_equal(image,before) and np.array_equal(enhanced[:,:,0],enhanced[:,:,2])
    def row(i,prediction):
        return dict(reference="кот",prediction=prediction,writer="private",condition="scan",sample_index=i)
    first=[row(0,"том"),row(1,"кот"),row(2,"кот")]
    second=[row(0,"кот"),row(1,"том"),row(2,"кот")]
    paired=compare_pages(first,second)["all"]
    assert paired["char_improved"]==1 and paired["char_regressed"]==1 and paired["char_unchanged"]==1
    assert paired["delta_cer"]==0 and paired["delta_wer"]==0
    assert "private" not in json.dumps(paired)
    try:compare_pages(first,second[::-1])
    except ValueError:pass
    else:raise AssertionError("Mismatched pages accepted")
    for n in range(1,101):
        a=[row(i,"кот") for i in range(n)]
        b=[row(i,"" if i%2 else "кот") for i in range(n)]
        p=compare_pages(a,b)["all"]
        assert p["char_regressed"]==n//2 and p["char_unchanged"]==n-n//2
        assert p["empty_after"]==n//2 and p["delta_cer"]==(n//2)/n
    print("PASS: fixed contrast profile and 100 paired page accounting scenarios")
    print("PASS: HWR200 page order, normalization, CER/WER and capped page metrics")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--selftest",action="store_true")
    p.add_argument("--dataset-root",type=Path);p.add_argument("--det-model",type=Path)
    p.add_argument("--rec-model",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    if a.selftest:selftest();integrity_selftest();passage_selftest();distance_selftest();return
    if not all((a.dataset_root,a.det_model,a.rec_model,a.output)):p.error("Supply all dataset/model/output paths")
    if not a.det_model.is_file() or not a.rec_model.is_file():raise FileNotFoundError("ONNX model missing")
    dsha=sha256(a.det_model);rsha=sha256(a.rec_model)
    if dsha!=DET_SHA256 or rsha!=REC_SHA256:raise ValueError("PP-OCRv6 checksum mismatch")
    rows,conditions=load_rows(a.dataset_root);integrity=corpus_integrity(rows)
    result=evaluate(rows,build_ocr(a.det_model,a.rec_model))
    report=dict(dataset=dict(name="Omar-2002/ru_benchmark_data handwritten subset",
        revision=DATASET_REVISION,license="CC-BY-4.0 annotations; HWR200 images Apache-2.0",
        pages=len(rows),writers=30,conditions=conditions,integrity=integrity),
        model=dict(name="PP-OCRv6 Tiny Cyrillic",revision=REC_REVISION,recognition_sha256=rsha,
        detector_runtime="RapidOCR 3.10.0 PP-OCRv6 det tiny",detector_sha256=dsha,license="Apache-2.0"),
        evaluation=dict(language="Russian",scope="Full-page stress test; possible HWR200 training overlap unknown",
        normalization="NFC + casefold + collapsed whitespace; punctuation retained",
        reading_order="Detected boxes grouped by vertical overlap; top-to-bottom, left-to-right",
        privacy="Aggregate metrics only; no page text, image, path or writer ID emitted."),result=result)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="evaluation"},ensure_ascii=False))

if __name__=="__main__":main()
