#!/usr/bin/env python3
"""Real handwriting research fixtures. Never put source data in the production APK.
RU: author-recorded words, CC BY 4.0 dataset DOI 10.17632/3h6h5d7xg2.1.
EN: BRUSH (Kotani, Tellex, Tompkin, ECCV 2020), noncommercial research only.
No synthetic letters; no word concatenation. Source text stays in the test APK.
"""
import argparse, csv, hashlib, io, json, math, pickle, random, re, statistics, zipfile
from collections import defaultdict
from pathlib import Path, PurePosixPath

def make_row(id,lang,writer,source,kind,ref,strokes):
    if not ref.strip() or len(ref)>400 or not strokes: raise ValueError("empty or long sample")
    pts=[p for s in strokes for p in s]
    if not 3<=len(pts)<=10000 or not all(math.isfinite(v) for p in pts for v in p): raise ValueError("invalid points")
    x0=min(p[0] for p in pts); y0=min(p[1] for p in pts)
    w=max(p[0] for p in pts)-x0; h=max(p[1] for p in pts)-y0
    if w<1 or h<1: raise ValueError("degenerate ink")
    scale=100/max(h,1);t0=pts[0][2]
    out=[{"points":[[round((x-x0)*scale+10,3),round((y-y0)*scale+10,3),int(max(0,t-t0))] for x,y,t in s]} for s in strokes if s]
    return dict(id=id,language=lang,writer=writer,source=source,kind=kind,reference=ref,width=round(w*scale+20,3),height=120,strokes=out)

def csv_nums(path):
    return [int(x) for x in next(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))))]

def russian(root):
    groups=defaultdict(list)
    for folder in sorted(root.glob("w_*")):
        m=re.fullmatch(r"w_(\d+)_(\d+)",folder.name)
        if not m: continue
        writer="ru-"+m[1]
        for p in sorted((folder/"extra").glob("*")):
            if not p.is_file() or p.suffix or p.name.endswith("_times"): continue
            ref=p.name.replace("c","с")
            if not re.fullmatch(r"[а-яёА-ЯЁ]{2,30}",ref): continue
            coords=csv_nums(p);times=csv_nums(p.with_name(p.name+"_times"))
            if len(coords)!=2*len(times): raise ValueError("coordinate/time mismatch")
            strokes=[];stroke=[];time=0
            # Scanner records drag points but NOT explicit pen-up. Split on
            # elapsed gaps; large spatial jumps can also indicate a pen lift.
            for j,(x,y) in enumerate(zip(coords[::2],coords[1::2])):
                dt=times[j];time+=max(0,dt) if j else 0
                point=[x,-y,time] # Pyglet Y points upward, ML Kit Y downward
                if stroke and (dt>=100 or math.hypot(x-stroke[-1][0],-y-stroke[-1][1])>70):
                    strokes.append(stroke);stroke=[]
                stroke.append(point)
            if stroke:strokes.append(stroke)
            groups[writer].append(make_row("ru-"+hashlib.sha256((folder.name+"/"+p.name).encode()).hexdigest()[:20],"ru",writer,"Russian Handwritings Tracked","word_inferred_pen_lifts",ref,strokes))
    # Include every available whole-word recording. No score-dependent selection.
    rows=[row for writer,items in sorted(groups.items()) for row in items]
    if len(groups)<10 or len(rows)<100:raise ValueError("Russian corpus unexpectedly incomplete")
    return rows

class NumpyDataOnly(pickle.Unpickler):
    """Do not allow arbitrary globals from external pickle files."""
    def find_class(self,module,name):
        import numpy as np
        allowed={
            ("numpy","ndarray"):np.ndarray,("numpy","dtype"):np.dtype,
            ("numpy.core.multiarray","_reconstruct"):np.core.multiarray._reconstruct,
            ("numpy._core.multiarray","_reconstruct"):np.core.multiarray._reconstruct,
            ("numpy.core.multiarray","scalar"):np.core.multiarray.scalar,
            ("numpy._core.multiarray","scalar"):np.core.multiarray.scalar,
            ("numpy.core.numeric","_frombuffer"):np.core.numeric._frombuffer,
            ("numpy._core.numeric","_frombuffer"):np.core.numeric._frombuffer,
        }
        if (module,name) not in allowed:raise pickle.UnpicklingError("forbidden pickle global")
        return allowed[(module,name)]

def english(archive,per_writer=5):
    import numpy as np
    groups=defaultdict(list)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            if info.is_dir() or len(p.parts)<2 or info.file_size>8*1024*1024:continue
            if not re.fullmatch(r"\d+",p.parent.name) or not re.fullmatch(r"\d+(?:\.pkl)?",p.name):continue
            groups[p.parent.name].append(info)
        rows=[];rng=random.Random(82603)
        writers=sorted(groups);rng.shuffle(writers)
        for index,writer in enumerate(writers[:170]):
            items=sorted(groups[writer],key=lambda x:x.filename);rng.shuffle(items)
            accepted=0
            for info in items:
                try:
                    ref,drawing,_=NumpyDataOnly(io.BytesIO(z.read(info))).load()
                    if not isinstance(ref,str) or len(ref.split())<2 or not re.search(r"[A-Za-z]",ref):continue
                    a=np.asarray(drawing,dtype=float)
                    if a.ndim!=2 or a.shape[1]!=3 or not 3<=len(a)<=10000 or not np.isfinite(a).all():continue
                    strokes=[];stroke=[]
                    for i,(x,y,eos) in enumerate(a):
                        stroke.append([float(x),float(y),i*10])
                        if eos==1:strokes.append(stroke);stroke=[]
                    if stroke:strokes.append(stroke)
                    row=make_row("brush-"+writer+"-"+PurePosixPath(info.filename).stem,"en-US","en-"+writer,"BRUSH","human_line_recorded_pen_lifts",ref,strokes)
                except (ValueError,TypeError,pickle.UnpicklingError,IndexError):continue
                row["cohort"]="regression" if index<100 else "unseen_writer"
                rows.append(row);accepted+=1
                if accepted>=per_writer:break
        if len(rows)<300:raise ValueError(f"too few BRUSH lines: {len(rows)}, folders {len(groups)}")
    return rows

def composed_pages(rows):
    # Layout stress fixture only: actual recorded strokes translated into separate
    # rows, NOT an originally handwritten multi-line paragraph.
    groups=defaultdict(list)
    for r in rows:groups[r["language"],r["writer"]].append(r)
    pages=[]
    for (lang,writer),items in sorted(groups.items()):
        if lang=="en-US":
            items=[r for r in items if r.get("cohort")=="unseen_writer"]
        if len(items)<3:continue
        for start in range(0,min(len(items)-2,6),3):
            block=items[start:start+3];strokes=[];y=0;time=0;maxx=0
            for k,row in enumerate(block):
                xshift=(k%2)*18
                for st in row["strokes"]:
                    strokes.append({"points":[[round(x+xshift,3),round(yy+y,3),t+time] for x,yy,t in st["points"]]})
                maxx=max(maxx,row["width"]+xshift)
                time=max(p[2] for s in strokes for p in s["points"])+400
                y+=row["height"]+[20,45,65][(start+k)%3]
            pages.append(dict(id="layout-"+writer+"-"+str(start),language=lang,writer=writer,source=block[0]["source"],kind="composed_real_stroke_rows",cohort="composed_layout",expected_lines=3,reference="\n".join(r["reference"] for r in block),width=maxx,height=y,strokes=strokes))
    return pages

def word_tokens(ref):
    return len(ref.split())

def lexical_words(ref):
    return sum(bool(re.search(r"[A-Za-zА-Яа-яЁё]",w)) for w in ref.split())

def balanced_sample(rows,target):
    # Round-robin writers, first five retained as the existing regression cohort.
    # No repeated recording, artificial duplication or score-based selection.
    groups=defaultdict(list)
    for row in rows:groups[row["writer"]].append(row)
    chosen=[];total=0
    for i in range(max(map(len,groups.values()),default=0)):
        for writer,items in sorted(groups.items()):
            if i>=len(items):continue
            row=items[i]
            if i>=5:row={**row,"cohort":"expanded_recording"}
            chosen.append(row);total+=lexical_words(row["reference"])
        if total>=target:break
    if total<target:raise ValueError(f"Only {total} original lexical words; need {target}")
    assert len(chosen)==len({r["id"] for r in chosen})
    return chosen

def main():
    a=argparse.ArgumentParser();a.add_argument("--ru",type=Path,required=True);a.add_argument("--brush",type=Path);a.add_argument("--out",type=Path,required=True);a.add_argument("--manifest",type=Path,required=True);a.add_argument("--en-words",type=int,default=0);p=a.parse_args()
    ru=russian(p.ru);en=[];error=None
    if p.brush:
        try:en=english(p.brush,50 if p.en_words else 5)
        except Exception as e:error=str(e)
    else:error="BRUSH download unavailable"
    if not en: raise RuntimeError('English corpus unavailable: '+str(error))
    if p.en_words:en=balanced_sample(en,p.en_words)
    pages=[] if p.en_words else composed_pages(ru+en)
    rows=ru+en+pages
    p.out.parent.mkdir(parents=True,exist_ok=True)
    p.out.write_text("".join(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n" for r in rows),encoding="utf-8")
    manifest={"ru":{"samples":len(ru),"writers":len({r["writer"] for r in ru}),"words":len({r["reference"] for r in ru}),"source":"10.17632/3h6h5d7xg2.1","pen_lifts":"inferred","selection":"all recorded words"},"en":{"samples":len(en),"writers":len({r["writer"] for r in en}),"source":"BRUSH ECCV 2020","error":error,"selection":"up to five lines per 170 seeded authors","unseen_writer_samples":sum(r.get("cohort")=="unseen_writer" for r in en),"unseen_writers":len({r["writer"] for r in en if r.get("cohort")=="unseen_writer"})},"composed_layout":{"samples":len(pages),"ru":sum(r["language"]=="ru" for r in pages),"en":sum(r["language"]=="en-US" for r in pages)}}
    manifest["scale_run"]=bool(p.en_words)
    manifest["en"]["selection"]="balanced original BRUSH recordings" if p.en_words else manifest["en"]["selection"]
    for lang,items in (("ru",ru),("en",en)):
        manifest[lang]["reference_word_tokens"]=sum(word_tokens(r["reference"]) for r in items)
        manifest[lang]["reference_lexical_words"]=sum(lexical_words(r["reference"]) for r in items)
        manifest[lang]["target_lexical_words"]=10000 if p.en_words else None
        manifest[lang]["target_met"]=manifest[lang]["reference_lexical_words"]>=10000 if p.en_words else None
    manifest["modes"]=["direct","editor-single","editor-smart"] if p.en_words else ["direct","editor-page","editor-lines","editor-single","editor-smart"]
    # A separate metadata-only index allows exact verification of benchmark coverage.
    index=[{k:r[k] for k in ("id","language","writer","kind")} | {"cohort":r.get("cohort","regression"),"expected_lines":r.get("expected_lines",1),"reference_words":word_tokens(r["reference"])} for r in rows]
    if len({r["id"] for r in index})!=len(index):raise ValueError("duplicate corpus IDs")
    p.manifest.with_name("sample-index.json").write_text(json.dumps(index,ensure_ascii=False),encoding="utf-8")
    p.manifest.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(manifest,ensure_ascii=False))
if __name__=="__main__":main()
