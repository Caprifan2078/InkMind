"""Convert authorized DCOH-English JSON locally, for non-commercial research.

Do not download or redistribute this restricted data automatically.
Official access: https://github.com/SCUT-DLVCLab/DCOH-120K
Li, Peng, Jin, Pattern Recognition 159 (2025), 111130.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

SOURCE="https://github.com/SCUT-DLVCLab/DCOH-120K"
LICENSE="CC BY-NC-ND 4.0; authorized non-commercial research only; do not redistribute conversions"

def convert(data,sample_id,split,timestamp_scale):
    label=data["label"]
    if not isinstance(label,str) or not label.strip():raise ValueError("Empty label")
    if data["writer"] is None or str(data["writer"]).strip()=="":raise ValueError("Missing author")
    writer="dcoh-"+hashlib.sha256(str(data["writer"]).encode()).hexdigest()[:20]
    points=data["points"]
    if not isinstance(points,list) or not points or len(points)>100000:raise ValueError("Invalid point count")
    strokes=[];previous=None;closed=set();origin=None;last=0
    xmin=ymin=float("inf");xmax=ymax=-float("inf")
    for p in points:
        if len(p)!=7:raise ValueError("Expected seven point fields")
        x,y=float(p[0]),float(p[1]);index=p[2];t=float(p[3])
        if not all(math.isfinite(v) for v in (x,y,t)):raise ValueError("Nonfinite point")
        if origin is None:origin=t
        time=round((t-origin)*timestamp_scale)
        if time<last:raise ValueError("Nonmonotonic source timestamp")
        if not strokes or index!=previous:
            if index in closed:raise ValueError("Reopened stroke index")
            if strokes:closed.add(previous)
            strokes.append([]);previous=index
        strokes[-1].append([x,y,time]);last=time
        xmin=min(xmin,x);xmax=max(xmax,x);ymin=min(ymin,y);ymax=max(ymax,y)
    if len(strokes)>20000 or max(xmax-xmin,ymax-ymin)>999992:raise ValueError("Excessive ink geometry")
    for stroke in strokes:
        for p in stroke:p[0]-=xmin-4;p[1]-=ymin-4
    return dict(id="dcoh/"+split+"/"+sample_id,text=label,language="en",kind="human",style="unknown",
        writer_id=writer,source=SOURCE,license=LICENSE,sample_unit="line",source_split=split,
        timestamp_source="recorded; scale explicitly supplied",stroke_boundaries="recorded",
        width=xmax-xmin+8,height=ymax-ymin+8,strokes=strokes)

def selftest():
    data={"writer":9,"label":"actual label","points":[[12,20,0,100,0,0,.4],[20,25,0,110,0,0,.4],
          [18,13,1,160,0,0,.5]]}
    r=convert(data,"1","test",1.)
    assert r["text"]=="actual label" and r["language"]=="en" and len(r["strokes"])==2
    assert r["strokes"]==[[[4.,11.,0],[12.,16.,10]],[[10.,4.,60]]]
    assert r["width"]==16 and r["height"]==20
    assert r["writer_id"]==convert(data,"2","train",1.)["writer_id"]
    assert r["source_split"]=="test" and r["style"]=="unknown"
    print("PASS: authorized DCOH conversion geometry and author identity (format fixture only)")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--timestamp-scale-ms",type=float,help="Confirmed source unit in milliseconds")
    p.add_argument("--split",choices=["train","test"],help="Keep the official partitions separate")
    p.add_argument("--authorized-research",action="store_true")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.authorized_research:p.error("Official authorization and research-only acceptance required")
    if not a.source or not a.output or not a.split or a.timestamp_scale_ms is None or not math.isfinite(a.timestamp_scale_ms) or a.timestamp_scale_ms<=0:
        p.error("Supply authorized source directory, local output, official split and confirmed timestamp unit")
    rows=[];skipped=[]
    for split in (a.split,):
        for file in sorted((a.source/("English_"+split)).glob("*.json")):
            try:rows.append(convert(json.loads(file.read_text(encoding="utf-8-sig")),file.stem,split,a.timestamp_scale_ms))
            except (ValueError,TypeError,KeyError,OSError) as exc:skipped.append((split,file.name,str(exc)))
    if not rows:raise SystemExit("No usable authorized source files")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("w",encoding="utf-8") as out:
        for r in rows:out.write(json.dumps(r,ensure_ascii=False)+"\n")
    print(json.dumps(dict(samples=len(rows),writers=len({r["writer_id"] for r in rows}),
        distinct_lines=len({r["text"] for r in rows}),skipped_count=len(skipped),skipped_examples=skipped[:20],
        scope="Local non-commercial research only; not production model data"),ensure_ascii=False))
if __name__=="__main__":main()
