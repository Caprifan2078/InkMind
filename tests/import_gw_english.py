"""Import genuine English pen trajectories for non-commercial research.

Source: cwiep/gw-online-dataset, revision dedfc7f6b44cd7a203fd04de8d4d4d406f8eb11c.
Wieprecht, Rothacker, Fink, Word Spotting in Historical Document Collections
with Online-Handwritten Queries (DAS 2016). One modern writer copied the text.
The source README describes Y upwards, but its original renderer uses inverted
plot axes and direct visual inspection of the word letters confirms Y-down.
The recorded coordinates already follow screen orientation. Pen-up flags are real;
point timestamps were not collected.
Do not distribute converted data, train a production model, or report invented
timing as measured. The sequential clock below is a transport placeholder only.
"""
import argparse
import json
import math
import re
from pathlib import Path

SOURCE="https://github.com/cwiep/gw-online-dataset"
REV="dedfc7f6b44cd7a203fd04de8d4d4d406f8eb11c"

def convert(text,relative_path):
    lines=text.splitlines()
    label=lines[0].strip() if lines else ""
    if not re.search(r"\w",label):raise ValueError("No reference word")
    pts=[]
    for line in lines[1:]:
        if not line.strip():continue
        fields=line.split()
        if len(fields)!=3:raise ValueError("Expected x y pen-state")
        x,y,flag=map(float,fields)
        if not math.isfinite(x) or not math.isfinite(y) or flag not in (0,1):raise ValueError("Invalid point")
        pts.append((x,y,int(flag)))
    if not 0<len(pts)<=100000:raise ValueError("Invalid point count")
    xmin=min(x for x,y,f in pts);xmax=max(x for x,y,f in pts)
    ymin=min(y for x,y,f in pts);ymax=max(y for x,y,f in pts)
    if max(xmax-xmin,ymax-ymin)>999992:raise ValueError("Invalid dimensions")
    strokes=[];current=[]
    for i,(x,y,flag) in enumerate(pts):
        current.append([x-xmin+4,y-ymin+4,i*10])
        if flag:strokes.append(current);current=[]
    if current:strokes.append(current)
    if len(strokes)>20000:raise ValueError("Too many strokes")
    return dict(id="gw/"+relative_path,text=label,language="en",kind="human",style="unknown",
        writer_id="gw-single-writer",source=SOURCE,source_revision=REV,
        license="Non-commercial research and educational use only",sample_unit="word",
        timestamp_source="synthetic_sequential_placeholder_not_measured",coordinate_orientation="screen_y_down_verified",
        stroke_boundaries="recorded",width=xmax-xmin+8,height=ymax-ymin+8,strokes=strokes)

def selftest():
    r=convert("letters\n10 20 0\n20 30 1\n25 25 1\n","2700270/1.txt")
    assert r["strokes"]==[[[4.,4.,0],[14.,14.,10]],[[19.,9.,20]]]
    assert r["width"]==23 and r["height"]==18
    assert r["coordinate_orientation"]=="screen_y_down_verified"
    # Ascender above baseline in the actual source convention.
    ascender=convert("l\n10 40 0\n10 10 0\n12 40 1\n","fixture")
    assert ascender["strokes"][0][1][1]<ascender["strokes"][0][0][1]
    assert r["language"]=="en" and r["writer_id"]=="gw-single-writer"
    assert r["stroke_boundaries"]=="recorded" and r["timestamp_source"].startswith("synthetic")
    for bad in ["\n1 2 1","word\n1 2 3","word\nnan 2 1","word"]:
        try:convert(bad,"bad")
        except ValueError:pass
        else:raise AssertionError("Invalid input accepted")
    print("PASS: GW coordinate conversion and rejected malformed data (format test)")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--research-only",action="store_true");p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.research_only or not a.source or not a.output:p.error("Research-only confirmation and local paths required")
    rows=[];skipped=0
    for folder in sorted(a.source.iterdir()):
        if not folder.is_dir() or not re.fullmatch(r"\d{7}",folder.name):continue
        for file in sorted(folder.glob("*.txt")):
            try:rows.append(convert(file.read_text(encoding="utf-8-sig"),file.relative_to(a.source).as_posix()))
            except (ValueError,OSError,UnicodeError):skipped+=1
    if not rows:raise SystemExit("No usable word samples")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("w",encoding="utf-8") as out:
        for r in rows:out.write(json.dumps(r,ensure_ascii=False)+"\n")
    from ink_benchmark import words
    tokens=[w for r in rows for w in words(r["text"],"en")]
    print(json.dumps(dict(samples=len(rows),real_words=len(tokens),unique_words=len(set(tokens)),writers=1,skipped=skipped,
        source=SOURCE,revision=REV,scope="single-writer research; screen Y-down verified; no measured timestamps"),ensure_ascii=False))
if __name__=="__main__":main()
