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

def rapidocr_engine(model_path):
    # Explicit local ONNX path; detection/classification are disabled for
    # already-cropped word traces. No model auto-download is permitted.
    root=Path(model_path)
    if not root.is_file() or root.stat().st_size<1_000_000:
        raise ValueError("Incomplete PP-OCRv6 Cyrillic ONNX model")
    from rapidocr import RapidOCR
    import numpy as np
    model=RapidOCR(params={
        "Global.use_det":False,
        "Global.use_cls":False,
        "Rec.model_path":str(root.resolve()),
        "Rec.rec_img_shape":[3,48,640],
        "EngineConfig.onnxruntime.intra_op_num_threads":2,
        "EngineConfig.onnxruntime.inter_op_num_threads":1,
    })
    # RapidOCR 3.10 lazily initializes the recognition engine on first use.
    # Initialize it explicitly so the pinned model's resize profile can be set
    # before inference. This is intentionally version-pinned in CI.
    load_rec=getattr(model,"_load_rec_model",None)
    if not callable(load_rec):
        raise RuntimeError("RapidOCR 3.10 recognition initializer is unavailable")
    load_rec()
    text_rec=getattr(model,"text_rec",None)
    original_resize=getattr(text_rec,"resize_norm_img",None)
    if not callable(original_resize):
        raise RuntimeError("RapidOCR recognition resize adapter is unavailable")
    text_rec.rec_image_shape=[3,48,48]
    text_rec.resize_norm_img=lambda img,ratio:original_resize(img,max(640/48,1.5*ratio))
    def recognize(image,lang):
        if lang!="ru":raise ValueError("PP-OCRv6 Cyrillic pilot is Russian-only")
        bgr=np.asarray(Image.open(io.BytesIO(image)).convert("RGB"))[:,:,::-1].copy()
        result=model(bgr)
        texts=getattr(result,"txts",None)
        if not isinstance(texts,(tuple,list)) or len(texts)!=1 or not isinstance(texts[0],str):
            raise RuntimeError("Unexpected RapidOCR recognition result")
        return texts[0]
    return recognize

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus",required=True)
    p.add_argument("--baseline",required=True)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--paddle-model",type=Path)
    p.add_argument("--rapidocr-model",type=Path)
    a=p.parse_args()
    if a.paddle_model and a.rapidocr_model:p.error("Choose one visual recognition model")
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
    if a.rapidocr_model:
        visual_engine=rapidocr_engine(a.rapidocr_model)
        engine="visual_rapidocr"
    elif a.paddle_model:
        visual_engine=paddle_engine(a.paddle_model)
        engine="visual_paddle"
    else:
        visual_engine=tesseract_engine()
        engine="visual_tesseract"
    visual=evaluate(samples,visual_engine)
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
    if (a.paddle_model or a.rapidocr_model) and not visual["groups"]["all"]["processed"]:
        raise RuntimeError("Visual recognizer returned no usable inference records")
    report=dict(scope="Exploratory paired real pen traces; inferred pen-up boundaries; nine-word corpus; not photo OCR or release validation.",
                geometry_integrity=integrity,writers=len({r["writer_id"] for r in rows}),
                distinct_texts=len({r["text"] for r in rows}),digital_mlkit=digital,
                automatic_deployment=False)
    report[engine]=visual
    if a.rapidocr_model:
        report["model"]={"repo":"metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx",
                         "revision":"97605e1c5693397348c36071659e3ff30adb276f",
                         "sha256":"d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05",
                         "license":"Apache-2.0","runtime":"rapidocr 3.10.0 / onnxruntime 1.22.1"}
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in (engine,"digital_mlkit")},ensure_ascii=False))
    print(json.dumps(dict(visual=visual["groups"],digital=digital["groups"],visual_latency=visual["latency"]),ensure_ascii=False))

if __name__=="__main__":main()
