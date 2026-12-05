"""Local-only line image OCR benchmark; no archive extraction or network calls."""
import argparse
import collections
import json
import re
import shutil
import struct
import subprocess
import time
import unicodedata
import zipfile
from pathlib import Path
from ink_benchmark import align

def normalize(s):
    return " ".join(unicodedata.normalize("NFC",s).split())

def read_samples(path):
    if Path(path).stat().st_size>32*1024*1024:
        raise ValueError("Archive too large")
    with zipfile.ZipFile(path) as z:
        info=z.infolist()
        names=[i.filename for i in info]
        if len(info)>102 or len(set(names))!=len(names) or sum(i.file_size for i in info)>32*1024*1024:
            raise ValueError("Archive entry limit or duplicates")
        rows=[json.loads(line) for line in z.read("manifest.jsonl").decode("utf-8").splitlines() if line.strip()]
        if not 1<=len(rows)<=100:
            raise ValueError("Invalid sample count")
        ids=set()
        for row in rows:
            k=row["id"]
            if not isinstance(k,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}",k) or k in ids:
                raise ValueError("Duplicate or invalid sample ID")
            ids.add(k)
            if row["image"]!="lines/"+k+".png" or row["language"] not in ("ru","en") or row["kind"]!="rendered_human_ink":
                raise ValueError("Invalid sample metadata")
            if not isinstance(row["reference"],str) or not 1<=len(normalize(row["reference"]))<=4000:
                raise ValueError("Invalid reference")
            raw=z.read(row["image"])
            if len(raw)<33 or raw[:8]!=b"\x89PNG\r\n\x1a\n" or raw[12:16]!=b"IHDR":
                raise ValueError("Invalid PNG header")
            w,h=struct.unpack(">II",raw[16:24])
            if not 1<=w<=2048 or not 1<=h<=256 or (w,h)!=(row["width"],row["height"]):
                raise ValueError("Invalid PNG dimensions")
            yield row,raw

def evaluate(samples,recognize):
    report=collections.defaultdict(collections.Counter)
    records=[]
    for row,image in samples:
        ref=normalize(row["reference"])
        start=time.perf_counter()
        error=None
        try:
            actual=normalize(recognize(image,row["language"]))
            if len(actual)>8000:
                raise ValueError("Prediction too long")
        except (RuntimeError,ValueError,subprocess.SubprocessError,OSError) as exc:
            actual=""
            error=type(exc).__name__
        ms=round((time.perf_counter()-start)*1000,3)
        count=dict(samples=1,processed=int(error is None),exact=int(error is None and actual==ref),
                   chars=len(ref),words=len(ref.split()),char_errors=sum(align(ref,actual)),
                   word_errors=sum(align(ref.split(),actual.split())))
        for group in ("all",row["language"],row["language"]+"/"+str(row.get("style","unknown"))):
            report[group].update(count)
        records.append(dict(id=row["id"],language=row["language"],writer_id=row.get("writer_id"),
                            prediction=actual,reference=ref,error=error,ms=ms))
    return {"scope":"Rasterized human ink; not photographs. NFC, case and punctuation retained; whitespace collapsed.",
            "groups":{k:dict(c,coverage=c["processed"]/c["samples"],CER=c["char_errors"]/c["chars"],
                              WER=c["word_errors"]/c["words"],exact_accuracy=c["exact"]/c["samples"])
                      for k,c in report.items()},"records":records}

def tesseract_engine():
    executable=shutil.which("tesseract")
    if not executable:
        raise RuntimeError("Install Tesseract and rus/eng language packs first.")
    def recognize(image,lang):
        p=subprocess.run([executable,"stdin","stdout","-l",{"ru":"rus","en":"eng"}[lang],"--psm","7"],
                         input=image,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=True)
        return p.stdout.decode("utf-8")
    return recognize

def selftest():
    samples=[(dict(id=str(i),reference="Привет мир",language="ru",style="ordinary"),b"")
             for i in range(3)]
    it=iter(["Привет мир","Привет",None])
    def fake(*_):
        value=next(it)
        if value is None:raise RuntimeError("Fixture failure")
        return value
    result=evaluate(samples,fake)["groups"]["all"]
    assert result["samples"]==3 and result["processed"]==2
    assert result["word_errors"]==3 and result["WER"]==.5
    assert result["exact_accuracy"]==1/3 and result["coverage"]==2/3
    assert normalize("е\u0308 \n слово")=="ё слово"
    print("PASS: visual scoring, coverage, failed sample accounting and NFC")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",nargs="?")
    p.add_argument("--output",type=Path)
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:
        selftest()
        return
    if not a.archive or not a.output:p.error("Supply ZIP and a new output JSON path")
    samples=list(read_samples(a.archive))
    result=evaluate(samples,tesseract_engine())
    result["engine"]="Tesseract psm 7 (printed-text baseline, not a handwriting specialist)"
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result["groups"],ensure_ascii=False))

if __name__=="__main__":main()
