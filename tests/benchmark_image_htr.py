"""Independent offline image HTR benchmark; no font-based synthetic handwriting.

Only run on licensed local model weights and real, labeled samples.
For digital ink, the image is rasterized directly from the original strokes.
This is a research comparator, not an Android integration.
"""
import argparse
import json
import math
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

def rasterize(row):
    strokes=row["strokes"]
    points=[p for stroke in strokes for p in stroke]
    if not points or len(points)>100000:raise ValueError("Invalid trace")
    if any(not all(math.isfinite(float(v)) for v in p[:2]) for p in points):raise ValueError("Invalid coordinates")
    xmin=min(p[0] for p in points);xmax=max(p[0] for p in points)
    ymin=min(p[1] for p in points);ymax=max(p[1] for p in points)
    w=max(1.,xmax-xmin);h=max(1.,ymax-ymin)
    scale=min(112/h,1800/w,8.)
    pad=8
    image=Image.new("RGB",(max(16,math.ceil(w*scale)+2*pad),max(16,math.ceil(h*scale)+2*pad)),"white")
    draw=ImageDraw.Draw(image)
    pen=max(1,min(6,round(scale*1.6)))
    for stroke in strokes:
        coords=[((p[0]-xmin)*scale+pad,(p[1]-ymin)*scale+pad) for p in stroke]
        if len(coords)>1:draw.line(coords,fill="black",width=pen,joint="curve")
        elif coords:
            x,y=coords[0];r=pen/2
            draw.ellipse((x-r,y-r,x+r,y+r),fill="black")
    return image

def selftest():
    from PIL import ImageChops
    row={"strokes":[[[0,10,0],[20,10,10]],[[10,0,20]]]}
    img=rasterize(row)
    assert img.mode=="RGB" and img.getbbox()
    assert img.getpixel((8+80,8))!=(255,255,255)
    assert img.getpixel((8+80,8+40))==(255,255,255)
    shifted={"strokes":[[[100,110,0],[120,110,10]],[[110,100,20]]]}
    assert ImageChops.difference(img,rasterize(shifted)).getbbox() is None
    print("PASS: real trajectory rasterization preserves detached dots, avoids pen-up joins, invariant to translation")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--corpus",type=Path,help="Real ink JSONL")
    p.add_argument("--manifest",type=Path,help="Real image JSONL, each row id/text/image_path/kind/writer_id/license")
    p.add_argument("--model-dir",type=Path,help="Locally stored compatible safetensors model, with tokenizer and processor")
    p.add_argument("--output",type=Path);p.add_argument("--language",choices=["ru","en"],default="ru")
    p.add_argument("--limit",type=int,default=0,help="Optional limit; partial results must be labeled")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    if bool(a.corpus)==bool(a.manifest) or not a.model_dir or not a.output:p.error("Supply exactly one corpus or image manifest, a local model and an output path")
    import torch
    from transformers import AutoImageProcessor,AutoTokenizer,VisionEncoderDecoderModel
    from ink_benchmark import load,score
    source=load(a.corpus or a.manifest)
    rows={k:r for k,r in source.items() if r["kind"]=="human" and r.get("language","ru")==a.language and r.get("sample_unit")!="isolated_character"}
    if not rows:raise SystemExit("No usable human-labeled data")
    torch.set_num_threads(2)
    processor=AutoImageProcessor.from_pretrained(a.model_dir,local_files_only=True,trust_remote_code=False)
    tokenizer=AutoTokenizer.from_pretrained(a.model_dir,local_files_only=True,trust_remote_code=False)
    model=VisionEncoderDecoderModel.from_pretrained(a.model_dir,local_files_only=True,use_safetensors=True,trust_remote_code=False).eval()
    a.output.mkdir(parents=True,exist_ok=True)
    preds={}
    with (a.output/"predictions.jsonl").open("w",encoding="utf-8") as out:
        for i,(k,r) in enumerate(rows.items()):
            if a.limit and i>=a.limit:break
            started=time.monotonic()
            rec={"id":k}
            try:
                if a.corpus:image=rasterize(r)
                else:
                    path=(a.manifest.parent/r["image_path"]).resolve()
                    with Image.open(path) as raw:
                        if raw.width*raw.height>25000000:raise ValueError("Image too large")
                        image=ImageOps.exif_transpose(raw).convert("RGB")
                with torch.inference_mode():
                    pixels=processor(images=image,return_tensors="pt").pixel_values
                    ids=model.generate(pixels,max_new_tokens=128,num_beams=4)
                rec["prediction"]=tokenizer.batch_decode(ids,skip_special_tokens=True)[0]
            except Exception as exc:rec["error"]=type(exc).__name__+": "+str(exc)[:300]
            rec["ms"]=round((time.monotonic()-started)*1000)
            preds[k]=rec;out.write(json.dumps(rec,ensure_ascii=False)+"\n");out.flush()
    report={"scope":"offline image recognizer; real human ink or image only; no Android accuracy claim",
        "model":a.model_dir.name,"language":a.language,"input":"rasterized_real_ink" if a.corpus else "real_handwritten_images",
        "source_samples":len(rows),"attempted_samples":len(preds),"metrics":score(rows,preds)}
    (a.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report["metrics"]["all"],ensure_ascii=False))
if __name__=="__main__":main()
