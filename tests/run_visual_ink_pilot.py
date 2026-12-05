"""Reproducible CPU visual baseline on actual recorded public pen traces.

The original source has inferred pen-up boundaries. Rasterized images are not
photographs. This repeated nine-word corpus is exploratory, not a general test.
"""
import argparse
import io
import json
import math
import os
import statistics
import time
from pathlib import Path
from PIL import Image, ImageDraw
from ink_benchmark import load
from ink_training_integrity import deduplicate
from visual_ink_benchmark import evaluate, tesseract_engine

def render(row):
    w,h=row["width"],row["height"]
    if not all(math.isfinite(x) and 8<=x<=1000000 for x in (w,h)):
        raise ValueError("Invalid trace dimensions")
    scale=min(4,2048/w,256/h)
    size=(max(1,math.ceil(w*scale)),max(1,math.ceil(h*scale)))
    image=Image.new("L",size,255)
    draw=ImageDraw.Draw(image)
    width=max(1,round(1.6*scale))
    for stroke in row["strokes"]:
        if not stroke:raise ValueError("Empty stroke")
        points=[(round(x*scale),round(y*scale)) for x,y,*_ in stroke]
        if len(points)>1:draw.line(points,fill=0,width=width,joint="curve")
        r=width/2
        for x,y in (points[0],points[-1]):
            draw.ellipse((x-r,y-r,x+r,y+r),fill=0)
    out=io.BytesIO()
    image.save(out,format="PNG")
    return out.getvalue()

def summarize_latency(records):
    values=sorted(x["ms"] for x in records)
    return dict(p50_ms=statistics.median(values),p95_ms=values[math.ceil(.95*len(values))-1])

def paddle_engine(model_dir):
    # Pre-fetched, revision-pinned model; no implicit model downloads.
    root=Path(model_dir)
    required=("inference.json","inference.pdiparams","inference.yml")
    if any(not (root/name).is_file() or not (root/name).stat().st_size for name in required):
        raise ValueError("Incomplete local Paddle model")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"]="True"
    from paddleocr import TextRecognition
    import numpy as np
    model=TextRecognition(model_name="eslav_PP-OCRv5_mobile_rec",model_dir=str(root.resolve()),
                          device="cpu",cpu_threads=2,enable_mkldnn=False)
    def recognize(image,lang):
        if lang!="ru":raise ValueError("Russian pilot only")
        bgr=np.asarray(Image.open(io.BytesIO(image)).convert("RGB"))[:,:,::-1].copy()
        results=list(model.predict(input=bgr,batch_size=1))
        if len(results)!=1 or not isinstance(results[0].get("rec_text"),str):
            raise RuntimeError("Unexpected recognition result")
        return results[0]["rec_text"]
    return recognize

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus",required=True)
    p.add_argument("--baseline",required=True)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--paddle-model",type=Path)
    a=p.parse_args()
    source=load(a.corpus)
    rows,integrity=deduplicate([r for r in source.values() if r["kind"]=="human"])
    if not rows or len(rows)>1000:raise ValueError("Invalid exploratory corpus size")
    baseline=load(a.baseline)
    missing=set(r["id"] for r in rows)-set(baseline)
    if missing:raise ValueError("ML Kit results missing for retained corpus IDs")
    samples=[]
    for row in rows:
        meta=dict(id=row["id"],reference=row["text"],language=row.get("language","ru"),
                  writer_id=row["writer_id"],style=row.get("style","unknown"))
        samples.append((meta,render(row)))
    os.environ.setdefault("OMP_THREAD_LIMIT","1")
    visual=evaluate(samples,paddle_engine(a.paddle_model) if a.paddle_model else tesseract_engine())
    # Same IDs and normalization as visual engine. Ignore baseline timing here.
    queue=iter(baseline[m["id"]] for m,_ in samples)
    def mlkit(*_):
        r=next(queue)
        if "error" in r or not isinstance(r.get("prediction"),str):
            raise RuntimeError("Missing or failed ML Kit record")
        return r["prediction"]
    digital=evaluate(samples,mlkit)
    visual["latency"]=summarize_latency(visual["records"])
    digital["records"]=[{k:v for k,v in x.items() if k!="ms"} for x in digital["records"]]
    engine="visual_paddle" if a.paddle_model else "visual_tesseract"
    if a.paddle_model and not visual["groups"]["all"]["processed"]:
        raise RuntimeError("Paddle returned no usable inference records")
    report=dict(scope="Exploratory paired real pen traces; inferred pen-up boundaries; nine-word corpus; not photo OCR or release validation.",
                geometry_integrity=integrity,writers=len({r["writer_id"] for r in rows}),
                distinct_texts=len({r["text"] for r in rows}),digital_mlkit=digital,
                automatic_deployment=False)
    report[engine]=visual
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in (engine,"digital_mlkit")},ensure_ascii=False))
    print(json.dumps(dict(visual=visual["groups"],digital=digital["groups"],visual_latency=visual["latency"]),ensure_ascii=False))

if __name__=="__main__":main()
