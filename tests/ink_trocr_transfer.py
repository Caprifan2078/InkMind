"""Independent Russian handwriting OCR transfer check; CPU inference only.

The model is research-only until its license, size and target-device behavior
are reviewed. Only aggregate metrics leave the runner; no weights or images.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
from ink_benchmark import load
from ink_training_integrity import deduplicate
from ink_raster_ocr import raster, score, select

MODEL="kazars24/trocr-base-handwritten-ru"
REV="5342fbb29ec56eb677f553738c2fcc2befd6b0ab"
SHA="c40c95b9d99af59cfe1911c778430c4d369a63bab3eb059a005ba5b1c8d9cd19"

def source_image(root,row):
    from PIL import Image,ImageChops,ImageOps
    # Prefer the source's actual raster, not a reconstruction of inferred
    # pen-up events. Only the approved nine public pangram words are read.
    folder,label=row["id"].split("/",1)
    if label not in {"съешь","ещё","этих","мягких","французских","булок","да","выпей","чаю"}:return None
    labels=[label,"cъешь"] if label=="съешь" else [label]
    for name in labels:
        path=root/folder/"extra"/(name+".png")
        if not path.is_file():continue
        with Image.open(path) as raw:
            if raw.width*raw.height>16_000_000:raise ValueError("Source image too large")
            rgba=raw.convert("RGBA")
            white=Image.new("RGBA",rgba.size,"white");white.alpha_composite(rgba)
            gray=white.convert("L")
        # Use the border as a background polarity indicator, not a label.
        corners=[gray.getpixel(p) for p in [(0,0),(gray.width-1,0),(0,gray.height-1),(gray.width-1,gray.height-1)]]
        if sum(corners)/4<128:gray=ImageOps.invert(gray)
        bbox=ImageChops.invert(gray).point(lambda x:255 if x>40 else 0).getbbox()
        if bbox:gray=gray.crop(bbox)
        gray.thumbnail((1008,256),Image.Resampling.LANCZOS)
        return ImageOps.expand(gray,border=8,fill=255).convert("RGB")
    return None

def selftest():
    from tempfile import TemporaryDirectory
    from PIL import Image,ImageDraw
    with TemporaryDirectory() as d:
        root=Path(d);folder=root/"w_1_1"/"extra";folder.mkdir(parents=True)
        im=Image.new("RGB",(100,100),"black");ImageDraw.Draw(im).line((20,20,60,60),fill="white",width=4);im.save(folder/"съешь.png")
        out=source_image(root,{"id":"w_1_1/съешь"})
        assert out is not None and out.width<100 and out.getpixel((0,0))==(255,255,255)
        assert out.getextrema()[0][0]<50
        assert source_image(root,{"id":"w_1_1/чаю"}) is None
        assert source_image(root,{"id":"w_1_1/name"}) is None
    print("PASS: original image polarity, crop, missing and out-of-scope samples")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true");p.add_argument("--source",type=Path);p.add_argument("--corpus",type=Path);p.add_argument("--output",type=Path);p.add_argument("--limit",type=int,default=64)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.source or not a.corpus or not a.output or not 1<=a.limit<=128:p.error("Valid source, corpus, output, limit required")
    import torch
    from huggingface_hub import snapshot_download
    from transformers import TrOCRProcessor,VisionEncoderDecoderModel
    torch.set_num_threads(2)
    torch.manual_seed(0)
    root=Path(snapshot_download(MODEL,revision=REV,allow_patterns=["*.json","*.txt","model.safetensors"]))
    with (root/"model.safetensors").open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=SHA:raise RuntimeError("Model weight checksum mismatch")
    processor=TrOCRProcessor.from_pretrained(root,local_files_only=True,trust_remote_code=False)
    model=VisionEncoderDecoderModel.from_pretrained(root,local_files_only=True,use_safetensors=True,trust_remote_code=False).eval()
    def infer(images):
        predictions=[];elapsed=0.
        for start in range(0,len(images),4):
            t=time.perf_counter()
            batch=processor(images=images[start:start+4],return_tensors="pt").pixel_values
            with torch.inference_mode():ids=model.generate(batch,max_new_tokens=32,num_beams=1,use_cache=True)
            predictions.extend(processor.batch_decode(ids,skip_special_tokens=True))
            elapsed+=time.perf_counter()-t
        if len(images)!=len(predictions):raise RuntimeError("Incomplete results")
        return predictions,elapsed*1000/max(1,len(images))
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r["kind"]=="human" and r.get("language","ru")=="ru"])
    rows=select(rows,a.limit)
    images=[raster(r["strokes"]) for r in rows];pred,ms=infer(images)
    paired=[(r,p,im) for r,p in zip(rows,pred,strict=True) if (im:=source_image(a.source,r)) is not None]
    report=dict(model=MODEL,revision=REV,weight_sha256=SHA,weight_bytes=(root/"model.safetensors").stat().st_size,
                scope="Exploratory Russian word transfer check on reused nine-word corpus, greedy decode, no app deployment",
                corpus=rows[0]["source"],source_revision=rows[0].get("source_revision"),license=rows[0]["license"],integrity=integrity,
                writers=len({r["writer_id"] for r in rows}),rasterized=dict(metrics=score(rows,pred),mean_ms=ms),
                original_image_available=len(paired),original_image_missing=len(rows)-len(paired))
    if paired:
        real,latency=infer([t[2] for t in paired]);refs=[t[0] for t in paired]
        report["paired_original"]=dict(metrics=score(refs,real),mean_ms=latency)
        report["paired_raster"]=dict(metrics=score(refs,[t[1] for t in paired]),mean_ms=None)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
