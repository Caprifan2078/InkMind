"""Convert only the published pangram words, not names/signatures.
Source: Dmitriy Yatsenko and Konstantin Smirnov, Russian Handwritings Tracked,
DOI 10.17632/3h6h5d7xg2.1, CC BY 4.0 dataset.
The acquisition software stores flat drag points and inter-point delays, not
pen-up events; stroke boundaries below are an inference, not ground truth.
"""
import argparse
import csv
import json
import math
import re
from pathlib import Path

SOURCE = "https://doi.org/10.17632/3h6h5d7xg2.1"
REV = "c6629026b1fdef51fd08e3d2fddffd82f97e60a5"
WORDS = {"съешь", "ещё", "этих", "мягких", "французских", "булок", "да", "выпей", "чаю"}

def read_numbers(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [int(value) for row in csv.reader(stream) for value in row if value.strip()]

def convert(coords, delays, gap=120):
    if len(coords) != len(delays)*2 or not delays or any(d < 0 for d in delays):
        raise ValueError("Coordinate/time count mismatch or invalid delays")
    if len(delays)>100000:
        raise ValueError("Sample exceeds native point limit")
    xs,ys=coords[::2],coords[1::2]
    # The source uses upward Y (pyglet); Android's screen Y increases downward.
    xmin,ymax=min(xs),max(ys)
    width,height=max(xs)-xmin+8,ymax-min(ys)+8
    if width>1000000 or height>1000000:
        raise ValueError("Invalid writing area")
    strokes=[]; t=0
    for i,(x,y) in enumerate(zip(xs,ys)):
        if i: t+=delays[i]
        if i==0 or (delays[i]>=gap and math.hypot(x-xs[i-1],y-ys[i-1])>=3):
            strokes.append([])
        strokes[-1].append([x-xmin+4,ymax-y+4,t])
    return strokes,width,height

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--characters-output",type=Path)
    args=parser.parse_args()
    rows=[]; skipped=[]
    for folder in sorted(args.source.glob("w_*_*/extra")):
        m=re.fullmatch(r"w_(\d+)_(\d+)",folder.parent.name)
        if not m: continue
        for path in sorted(folder.iterdir()):
            label=path.name.replace("cъешь","съешь")
            if label not in WORDS or not path.is_file(): continue
            try:
                strokes,width,height=convert(read_numbers(path),read_numbers(path.with_name(path.name+"_times")))
                rows.append(dict(id=folder.parent.name+"/"+label,text=label,kind="human",
                    style="unknown",writer_id="tracked-"+m[1],source=SOURCE,source_revision=REV,
                    license="CC BY 4.0",stroke_boundaries="inferred_gap_120ms",width=width,height=height,strokes=strokes))
            except (OSError,ValueError) as err:
                skipped.append({"sample":folder.parent.name+"/"+label,"error":str(err)})
    if not rows: raise SystemExit("No usable real words")
    ids=[r["id"] for r in rows]
    if len(ids)!=len(set(ids)): raise SystemExit("Duplicate source IDs")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("w",encoding="utf-8") as out:
        for row in rows: out.write(json.dumps(row,ensure_ascii=False)+"\n")
    if args.characters_output:
        glyphs=[];glyph_skipped=[]
        for folder in sorted(args.source.glob("w_*_*")):
            m=re.fullmatch(r"w_(\d+)_(\d+)",folder.name)
            if not m or not folder.is_dir():continue
            for path in sorted(folder.iterdir()):
                if not path.is_file() or not re.fullmatch(r"[а-яёА-ЯЁ]",path.name):continue
                try:
                    strokes,width,height=convert(read_numbers(path),read_numbers(path.with_name(path.name+"_times")))
                    glyphs.append(dict(id=folder.name+"/character/"+path.name,text=path.name.lower(),original_case=path.name,
                        language="ru",kind="human",sample_unit="isolated_character",style="unknown",
                        writer_id="tracked-"+m[1],source=SOURCE,source_revision=REV,license="CC BY 4.0",
                        stroke_boundaries="inferred_gap_120ms",width=width,height=height,strokes=strokes))
                except (OSError,ValueError) as err:
                    glyph_skipped.append(dict(sample=folder.name+"/"+path.name,error=str(err)))
        if not glyphs:raise SystemExit("No usable isolated character traces")
        args.characters_output.parent.mkdir(parents=True,exist_ok=True)
        with args.characters_output.open("w",encoding="utf-8") as out:
            for row in glyphs:out.write(json.dumps(row,ensure_ascii=False)+"\n")
        print(json.dumps({"isolated_character_samples":len(glyphs),"distinct_characters":len({r["text"] for r in glyphs}),
            "writers":len({r["writer_id"] for r in glyphs}),"skipped":glyph_skipped,
            "note":"Isolated letters for pretraining only; never included in word accuracy"},ensure_ascii=False))
    print(json.dumps({"real_word_samples":len(rows),"writers":len({r["writer_id"] for r in rows}),
                      "unique_words":len({r["text"] for r in rows}),"skipped":skipped,
                      "source":SOURCE,"revision":REV,"style":"unknown",
                      "note":"Real coordinates; inferred stroke boundaries; not 100k-word corpus"},ensure_ascii=False))
if __name__=="__main__": main()
