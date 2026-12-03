"""Diagnose image OCR failures without picking a transform on the final test rows.

All data are public benchmark samples. GW is single-writer, research-only.
Print controls are separate from human accuracy. Only aggregates are exported.
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from ink_benchmark import load
from ink_training_integrity import deduplicate
from ink_raster_ocr import raster, score

MODELS={"ru":("eslav_PP-OCRv5_mobile_rec","cyrillic_PP-OCRv5_mobile_rec"),
        "en":("latin_PP-OCRv5_mobile_rec","en_PP-OCRv5_mobile_rec")}
VARIANTS=("base","tight","thin","bold","flip_y","rotate180")

def transform(image,mode):
    from PIL import Image,ImageChops,ImageOps,ImageFilter
    if mode=="base":return image
    if mode=="flip_y":return ImageOps.flip(image)
    if mode=="rotate180":return image.transpose(Image.Transpose.ROTATE_180)
    mono=image.convert("L")
    if mode=="thin":mono=mono.filter(ImageFilter.MaxFilter(3))
    elif mode=="bold":mono=mono.filter(ImageFilter.MinFilter(3))
    elif mode=="tight":
        bounds=ImageChops.invert(mono).point(lambda x:255 if x>32 else 0).getbbox()
        if bounds:mono=ImageOps.expand(mono.crop(bounds),border=3,fill=255)
    else:raise ValueError("Invalid variant")
    return mono.convert("RGB")

def split(rows,lang,limit):
    # For Russian isolate writers, for GW isolate normalized word groups only.
    from ink_training_integrity import normalized_label
    key=(lambda r:r["writer_id"]) if lang=="ru" else normalized_label
    groups=sorted({key(r) for r in rows},key=lambda x:hashlib.sha256(("raster-diagnostic-v1:"+x).encode()).hexdigest())
    if len(groups)<5:raise ValueError("Insufficient independent groups")
    n=max(1,len(groups)//4)
    validation=set(groups[:n]);test=set(groups[n:])
    order=lambda r:hashlib.sha256(("raster-row-v1:"+r["id"]).encode()).hexdigest()
    a=sorted((r for r in rows if key(r) in validation),key=order)[:limit]
    b=sorted((r for r in rows if key(r) in test),key=order)[:limit*2]
    assert not ({key(r) for r in a}&{key(r) for r in b})
    assert a and b
    return a,b

def controls(lang):
    from PIL import Image,ImageDraw,ImageFont
    texts={"ru":("Привет","Тетрадь","Русский язык","Число 150"),
           "en":("Hello","Notebook","English text","Number 150")}[lang]
    path=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font=ImageFont.truetype(str(path),36)
    images=[]
    for text in texts:
        box=font.getbbox(text);im=Image.new("RGB",(box[2]-box[0]+16,box[3]-box[1]+16),"white")
        ImageDraw.Draw(im).text((8-box[0],8-box[1]),text,font=font,fill="black")
        images.append(im)
    return [dict(text=t,language=lang) for t in texts],images

def predict(model,images):
    import numpy as np
    out=[];seconds=0.
    for offset in range(0,len(images),8):
        batch=[np.asarray(im) for im in images[offset:offset+8]]
        t=time.perf_counter();results=list(model.predict(input=batch,batch_size=8));seconds+=time.perf_counter()-t
        if len(results)!=len(batch):raise RuntimeError("Result count mismatch")
        for item in results:
            value=item.json
            if callable(value):value=value()
            result=value.get("res",value);text=result.get("rec_text")
            if not isinstance(text,str):raise RuntimeError("Invalid OCR result")
            out.append(text)
    return out,seconds*1000/max(1,len(images))

def evaluate(model,rows,images,variant):
    preds,ms=predict(model,[transform(im,variant) for im in images])
    return dict(metrics=score(rows,preds),mean_ms=ms)

def selftest():
    from PIL import Image,ImageOps
    a=Image.new("RGB",(30,20),"white");a.putpixel((5,2),(0,0,0))
    assert transform(a,"flip_y").getpixel((5,17))==(0,0,0)
    assert transform(a,"rotate180").getpixel((24,17))==(0,0,0)
    assert transform(a,"base").tobytes()==a.tobytes()
    assert transform(a,"tight").size==(7,7)
    assert transform(a,"bold").getpixel((4,2))==(0,0,0)
    assert transform(a,"thin").getpixel((5,2))==(255,255,255)
    rows=[dict(id=str(i),writer_id="w"+str(i%10),text="word"+str(i%17)) for i in range(100)]
    for lang in ("ru","en"):
        x,y=split(rows,lang,20)
        assert [r["id"] for r in x]==[r["id"] for r in split(rows[::-1],lang,20)[0]]
        assert not ({r["id"] for r in x}&{r["id"] for r in y})
    print("PASS: fixed transform geometry and deterministic writer/lexical isolation")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--corpus",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--language",choices=MODELS,default="ru")
    p.add_argument("--limit",type=int,default=128)
    p.add_argument("--research-only",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.corpus or not a.output or not 1<=a.limit<=256:p.error("Corpus, output and valid limit required")
    if a.language=="en" and not a.research_only:p.error("Research-only confirmation required")
    from paddleocr import TextRecognition
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")==a.language])
    val,test=split(rows,a.language,a.limit)
    vi=[raster(r["strokes"]) for r in val];ti=[raster(r["strokes"]) for r in test]
    cr,ci=controls(a.language)
    results=[];best=None
    for model_name in MODELS[a.language]:
        model=TextRecognition(model_name=model_name,device="cpu",enable_mkldnn=False,cpu_threads=2)
        control=evaluate(model,cr,ci,"base")
        for mode in VARIANTS:
            v=evaluate(model,val,vi,mode)
            record=dict(model=model_name,variant=mode,validation=v,printed_controls=control)
            results.append(record)
            print(json.dumps(record,ensure_ascii=False),flush=True)
            rank=(v["metrics"]["normalized_exact_accuracy"],-v["metrics"]["raw_cer"])
            if best is None or rank>best[0]:best=(rank,model_name,mode)
        del model
    _,name,mode=best
    # Freeze all choices using validation alone. Baseline is also evaluated on
    # identical test rows; no further model/transform search on the test split.
    model=TextRecognition(model_name=name,device="cpu",enable_mkldnn=False,cpu_threads=2)
    selected=evaluate(model,test,ti,mode)
    del model
    baseline=TextRecognition(model_name=MODELS[a.language][0],device="cpu",enable_mkldnn=False,cpu_threads=2)
    report=dict(language=a.language,scope="Exploratory reused corpus, validation-selected transform, identical test rows; GW single writer only; not production accuracy",
      partition="writer" if a.language=="ru" else "normalized lexical group",validation_samples=len(val),test_samples=len(test),
      validation_writers=len({r["writer_id"] for r in val}),test_writers=len({r["writer_id"] for r in test}),
      integrity=integrity,source=rows[0]["source"],license=rows[0]["license"],source_revision=rows[0].get("source_revision"),
      validation_grid=results,selected_model=name,selected_variant=mode,selected_test=selected,baseline_test=evaluate(baseline,test,ti,"base"))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":main()
