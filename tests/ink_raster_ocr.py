"""Evaluate image OCR on genuine pen trajectories; not synthetic-font accuracy.
No private input, no remote inference, no corpus images or predictions published.
English GW is noncommercial research only. Initial model acquisition is online.
"""
import argparse
import collections
import hashlib
import json
import math
import time
import unicodedata
from pathlib import Path
from ink_benchmark import load, align, words

MODELS={"ru":"eslav_PP-OCRv5_mobile_rec","en":"latin_PP-OCRv5_mobile_rec"}

def raster(strokes):
    from PIL import Image,ImageDraw
    if not strokes or any(not s for s in strokes):raise ValueError("Empty stroke")
    if len(strokes)>20000 or sum(map(len,strokes))>100000:raise ValueError("Ink budget exceeded")
    pts=[p for s in strokes for p in s]
    if any(len(p)<2 or not all(math.isfinite(v) for v in p[:2]) for p in pts):raise ValueError("Invalid coordinates")
    xmin=min(p[0] for p in pts);xmax=max(p[0] for p in pts)
    ymin=min(p[1] for p in pts);ymax=max(p[1] for p in pts)
    w=xmax-xmin;h=ymax-ymin
    if max(w,h)>1_000_000:raise ValueError("Invalid dimensions")
    # Keep aspect ratio, retain detached dots, never join separate strokes.
    scale=min(48/max(h,1),1008/max(w,1))
    width=max(16,math.ceil(w*scale)+16);height=max(16,math.ceil(h*scale)+16)
    aa=2;image=Image.new("L",(width*aa,height*aa),255);draw=ImageDraw.Draw(image)
    radius=2.2*aa
    for s in strokes:
        coords=[((p[0]-xmin)*scale*aa+8*aa,(p[1]-ymin)*scale*aa+8*aa) for p in s]
        if len(coords)>1:draw.line(coords,fill=0,width=round(2*radius),joint="curve")
        for x,y in (coords[0],coords[-1]):
            draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=0)
    return image.resize((width,height),Image.Resampling.LANCZOS).convert("RGB")

def select(rows,limit):
    return sorted(rows,key=lambda r:hashlib.sha256(("raster-ocr-v1:"+r["id"]).encode()).hexdigest())[:limit]

def score(rows,predictions):
    c=collections.Counter()
    for row,pred in zip(rows,predictions,strict=True):
        truth=unicodedata.normalize("NFC",row["text"])
        text=unicodedata.normalize("NFC",pred)
        ref=words(truth,row.get("language","ru"));hyp=words(text,row.get("language","ru"))
        c["samples"]+=1;c["raw_exact"]+=text==truth;c["normalized_exact"]+=ref==hyp
        c["reference_words"]+=len(ref);c["word_errors"]+=sum(align(ref,hyp))
        c["reference_characters"]+=len(truth);c["character_errors"]+=sum(align(truth,text))
        c["empty_predictions"]+=not bool(text.strip())
    if not c["samples"] or not c["reference_words"] or not c["reference_characters"]:raise ValueError("Empty evaluation")
    return dict(c,raw_exact_accuracy=c["raw_exact"]/c["samples"],normalized_exact_accuracy=c["normalized_exact"]/c["samples"],wer=c["word_errors"]/c["reference_words"],raw_cer=c["character_errors"]/c["reference_characters"])

def selftest():
    from PIL import ImageChops
    s=[[[0,0,0],[0,20,1]],[[20,0,2],[20,20,3]]]
    a=raster(s);b=raster([[[x+100,y-20,t] for x,y,t in st] for st in s])
    assert ImageChops.difference(a,b).getbbox() is None
    assert a.getpixel((a.width//2,a.height//2))==(255,255,255)
    dot=raster([[[2,2,0]]]);assert dot.getextrema()[0][0]<128
    big=raster([[[0,0,0],[100000,1,1]]]);assert big.width<=1024 and big.height<=64
    for bad in [[],[[]],[[[float("nan"),2,0]]]]:
        try:raster(bad)
        except ValueError:pass
        else:raise AssertionError("Invalid geometry accepted")
    rows=[dict(id=str(i),text="Hello",language="en") for i in range(1000)]
    assert [r["id"] for r in select(rows,100)]==[r["id"] for r in select(list(reversed(rows)),100)]
    m=score(rows[:3],["Hello","hello",""])
    assert m["raw_exact"]==1 and m["normalized_exact"]==2 and m["empty_predictions"]==1 and m["word_errors"]==1
    print("PASS: raster translation, pen gaps, dots, size limits, deterministic selection and failure-inclusive scoring")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--corpus",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--language",choices=MODELS,default="ru")
    p.add_argument("--limit",type=int,default=512)
    p.add_argument("--research-only",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.corpus or not a.output or not 1<=a.limit<=5000:p.error("Corpus, output and valid limit required")
    if a.language=="en" and not a.research_only:p.error("GW research-only confirmation required")
    import numpy as np
    from paddleocr import TextRecognition
    from importlib.metadata import version
    rows=select([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")==a.language],a.limit)
    if not rows:raise ValueError("No matching human records")
    model=TextRecognition(model_name=MODELS[a.language],device="cpu",enable_mkldnn=False,cpu_threads=2)
    predictions=[];elapsed=[];start=time.perf_counter()
    for offset in range(0,len(rows),8):
        batch=rows[offset:offset+8]
        images=[np.asarray(raster(r["strokes"])) for r in batch]
        t=time.perf_counter();results=list(model.predict(input=images,batch_size=8));elapsed.append(time.perf_counter()-t)
        if len(results)!=len(batch):raise RuntimeError("Result count mismatch")
        for item in results:
            value=item.json
            if callable(value):value=value()
            result=value.get("res",value)
            text=result.get("rec_text")
            if not isinstance(text,str):raise RuntimeError("Invalid OCR result")
            predictions.append(text)
    report=dict(model=MODELS[a.language],paddleocr_version=version("paddleocr"),paddlepaddle_version=version("paddlepaddle"),
        language=a.language,scope="Exploratory pretrained image OCR on rasterized real pen trajectories; same public corpus previously evaluated; no deployment",
        source=rows[0]["source"],source_revision=rows[0].get("source_revision"),license=rows[0]["license"],
        writers=len({r["writer_id"] for r in rows}),sample_selection="fixed SHA256 ordering",render_version="aspect-preserving-black-ink-v1",
        total_seconds=time.perf_counter()-start,mean_inference_ms_per_sample=sum(elapsed)*1000/len(rows),metrics=score(rows,predictions))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":main()
