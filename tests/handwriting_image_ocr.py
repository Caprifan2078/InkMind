#!/usr/bin/env python3
"""Separate OFFLINE image-OCR candidate evaluation, not InkMind digital ink.
Only the handwritten HWR200-derived subset; no output text or image artifacts.
"""
import argparse,csv,hashlib,json,re,statistics,subprocess,tempfile,time,unicodedata
from pathlib import Path
from collections import defaultdict
from PIL import Image,ImageOps
from rapidfuzz.distance import Levenshtein

def normalize(s):
    return " ".join(unicodedata.normalize("NFC",s).split())

def inventory(root):
    root=root.resolve(); by_page={}; priority={"scan":0,"light":1,"dark":2}
    with (root/"data.csv").open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            p=(root/row["image_path"]).resolve()
            if not p.is_relative_to(root):raise ValueError("unsafe image path")
            m=re.fullmatch(r"w(\d+)_(.+)_(scan|light|dark)_p(\d+)\.jpg",p.name,re.I)
            if not m:raise ValueError("unexpected source filename")
            writer,essay,condition,page=m.groups(); condition=condition.lower()
            key=(writer,essay,page);ref=normalize(row["text"])
            if not ref or not p.is_file():raise ValueError("missing image or reference")
            if key in by_page:
                if by_page[key]["ref"]!=ref:raise ValueError("inconsistent duplicate page reference")
                if priority[by_page[key]["condition"]]<=priority[condition]:continue
            by_page[key]={"file":p,"ref":ref,"writer":writer,"condition":condition,"id":hashlib.sha256(("|".join(key)).encode()).hexdigest()[:20]}
    return sorted(by_page.values(),key=lambda x:x["id"])

def lexical(ref):
    return sum(bool(re.search(r"[А-Яа-яЁё]",w)) for w in ref.split())

def summary(rows):
    chars=sum(r["chars"] for r in rows);words=sum(r["words"] for r in rows)
    return {"pages":len(rows),"writers":len({r["writer"] for r in rows}),"lexical_words":sum(r["lexical_words"] for r in rows),"CER":sum(r["char_errors"] for r in rows)/max(1,chars),"WER":sum(r["word_errors"] for r in rows)/max(1,words),"failed":sum(not r["ok"] for r in rows),"empty":sum(r["empty"] for r in rows),"median_ms":statistics.median(r["ms"] for r in rows)}

def main():
    a=argparse.ArgumentParser();a.add_argument("root",type=Path);a.add_argument("out",type=Path);p=a.parse_args()
    p.out.mkdir(parents=True,exist_ok=True)
    records=inventory(p.root);total=sum(lexical(r["ref"]) for r in records)
    manifest={"source":"HWR200, via Omar-2002/ru_benchmark_data handwritten subset","unique_pages":len(records),"writers":len({r["writer"] for r in records}),"reference_lexical_words":total,"target":10000,"target_met":total>=10000,"engine":"Tesseract rus; external CPU OCR baseline, NOT InkMind ML Kit","normalization":"NFC and collapsed whitespace, case and punctuation retained"}
    (p.out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2));print(json.dumps(manifest,ensure_ascii=False))
    if total<10000:raise RuntimeError("Russian image corpus below 10000 actual words")
    modes=("original","contrast")
    results=[]
    for row in records:
        with Image.open(row["file"]) as image:
            im=ImageOps.exif_transpose(image).convert("L")
            im.thumbnail((2600,2600))
            for mode in modes:
                img=ImageOps.autocontrast(im,cutoff=1) if mode=="contrast" else im
                with tempfile.TemporaryDirectory() as d:
                    path=Path(d)/"page.png";img.save(path)
                    start=time.monotonic();ok=True;pred=""
                    try:
                        run=subprocess.run(["tesseract",str(path),"stdout","-l","rus","--psm","6"],capture_output=True,timeout=60,check=False)
                        ok=run.returncode==0
                        if ok:pred=normalize(run.stdout.decode("utf-8",errors="replace"))
                    except subprocess.TimeoutExpired:ok=False
                    ms=round((time.monotonic()-start)*1000)
                ref=row["ref"];r={"id":row["id"],"writer":row["writer"],"condition":row["condition"],"mode":mode,"ok":ok,"empty":not pred,"chars":len(ref),"words":len(ref.split()),"lexical_words":lexical(ref),"char_errors":Levenshtein.distance(ref,pred),"word_errors":Levenshtein.distance(ref.split(),pred.split()),"ms":ms}
                results.append(r)
                with (p.out/"metrics.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(r)+"\n")
    assert len({(r["id"],r["mode"]) for r in results})==len(records)*len(modes)==len(results)
    out={"manifest":manifest,"results":{m:summary([r for r in results if r["mode"]==m]) for m in modes}}
    (p.out/"summary.json").write_text(json.dumps(out,ensure_ascii=False,indent=2));print(json.dumps(out,ensure_ascii=False))
if __name__=="__main__":main()
