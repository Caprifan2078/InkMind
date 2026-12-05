"""HWR200 page identity audit and bounded single-page image/transcript candidates.
A matching file structure is not proof that the author copied the text correctly.
No training or published image/label pairs.
"""
import argparse
import collections
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from PIL import Image, ImageOps
from hwr200_range_pilot import RemoteZIP,URL,CHUNK,SHA256,MAX_IMAGE,MAX_PIXELS
from hwr200_context_mapping import parts,index_annotations,matches,IMAGE_SUFFIXES

def group_pages(annotations,images):
    idx=index_annotations(annotations)
    groups=collections.defaultdict(list);counts=collections.Counter()
    for name in images:
        p=parts(name);n,found=matches(name,idx)
        if n<2 or len(found)!=1:
            counts["unmatched_or_ambiguous"]+=1;continue
        annotation=next(iter(found));a=parts(annotation)
        # Exact observed 5-component image layout, not basename guessing.
        if len(p)!=5 or not p[1].isascii() or not p[1].isdigit() or p[1:3]!=a[-2:] or not re.fullmatch(r"[0-9]{1,6}",p[-1]):
            counts["unsupported_layout"]+=1;continue
        groups[annotation].append((p[3],int(p[-1]),name))
        counts["structured_images"]+=1
    complete=[];single=[];incomplete=0;duplicate=0
    for ann,entries in sorted(groups.items()):
        by_condition=collections.defaultdict(dict);collision=False
        for cond,page,name in entries:
            if page in by_condition[cond]:collision=True
            by_condition[cond][page]=name
        if collision:duplicate+=1;continue
        sets=[set(v) for v in by_condition.values()]
        if len(sets)!=3 or not sets[0] or any(s!=sets[0] for s in sets[1:]):
            incomplete+=1;continue
        pages=sorted(sets[0])
        if pages[0] not in (0,1) or pages!=list(range(pages[0],pages[0]+len(pages))):
            incomplete+=1;continue
        doc={"annotation":ann,"pages":pages,"conditions":dict(by_condition)}
        complete.append(doc)
        if len(pages)==1:single.append(doc)
    report={"image_members":len(images),"structured_counts":dict(counts),
            "complete_three_condition_documents":len(complete),
            "complete_page_triplets":sum(len(d["pages"]) for d in complete),
            "single_page_candidates":len(single),"incomplete_documents":incomplete,
            "duplicate_page_key_documents":duplicate,"writer_identity_verified":False,
            "verified_transcription_pairs":0}
    assert sum(counts.values())==len(images)
    return report,single

def read_image(z,name):
    m=z.getinfo(name)
    if m.flag_bits&1 or not 0<m.file_size<=MAX_IMAGE or m.compress_size>MAX_IMAGE:
        raise ValueError("Image member budget")
    with z.open(m) as f:data=f.read(MAX_IMAGE+1)
    if len(data)!=m.file_size or len(data)>MAX_IMAGE:raise ValueError("Image length mismatch")
    with Image.open(io.BytesIO(data)) as im:
        if min(im.size)<1 or im.width*im.height>MAX_PIXELS:raise ValueError("Pixel budget")
        im=ImageOps.exif_transpose(im).convert("L")
        im.load()
        # A nonblank sanity check, not OCR or verified text alignment.
        preview=im.copy();preview.thumbnail((256,256))
        hist=preview.histogram();count=sum(hist)
        mean=sum(i*n for i,n in enumerate(hist))/count
        variance=sum((i-mean)**2*n for i,n in enumerate(hist))/count
        return {"width":im.width,"height":im.height,"pixel_stddev":round(variance**.5,2),
                "sha256":hashlib.sha256(data).hexdigest()}

def pilot(annotations,remote):
    with zipfile.ZipFile(annotations) as a,zipfile.ZipFile(remote) as z:
        ann=[m.filename for m in a.infolist() if not m.is_dir() and m.filename.lower().endswith(".json")]
        images=[m.filename for m in z.infolist() if not m.is_dir() and PurePosixPath(m.filename).suffix.lower() in IMAGE_SUFFIXES]
        if len(ann)>100000 or len(images)>50000:raise ValueError("Member budget")
        report,single=group_pages(ann,images)
        samples=[];skips=collections.Counter()
        for d in sorted(single,key=lambda d:hashlib.sha256(d["annotation"].encode()).digest()):
            if len(samples)>=4:break
            member=a.getinfo(d["annotation"])
            if member.file_size>2*CHUNK:raise ValueError("Annotation budget")
            with a.open(member) as f:r=json.loads(f.read(2*CHUNK+1))
            text=r.get("full_text")
            if not isinstance(text,str) or not text.strip():
                skips["empty_text"]+=1;continue
            names=[v[d["pages"][0]] for _,v in sorted(d["conditions"].items())]
            if any(not 0<z.getinfo(n).file_size<=MAX_IMAGE or z.getinfo(n).compress_size>MAX_IMAGE for n in names):
                skips["image_budget"]+=1;continue
            result=[read_image(z,n) for n in names]
            samples.append({"annotation_words":len(text.split()),"images":[{k:v for k,v in x.items() if k!="sha256"} for x in result],
                            "distinct_image_hashes":len({x["sha256"] for x in result}),
                            "all_images_nonblank":all(x["pixel_stddev"]>=2 for x in result)})
        report.update(sample_documents=len(samples),sample_decoded_images=sum(len(x["images"]) for x in samples),
                      samples=samples,skips=dict(skips),network_bytes=remote.downloaded,archive_bytes=remote.total,
                      scope="Three-condition page identity candidates; source text is not manually verified transcription.")
        return report

def selftest():
    annotations=["annotations/reuse/180/doc.json","annotations/reuse/181/doc.json","annotations/reuse/182/doc.json"]
    images=[f"shard/180/doc/{c}/0.jpg" for c in ("scan","light","dark")]
    images += [f"shard/181/doc/{c}/{p}.jpg" for c in ("scan","light","dark") for p in (1,2)]
    images += ["shard/182/doc/scan/1.jpg","shard/182/doc/light/1.jpg","shard/182/doc/dark/2.jpg"]
    r,s=group_pages(annotations,images)
    assert r["complete_three_condition_documents"]==2 and r["complete_page_triplets"]==3
    assert r["single_page_candidates"]==1 and r["incomplete_documents"]==1
    assert group_pages(annotations,images+["shard/180/doc/scan/00.png"])[0]["duplicate_page_key_documents"]==1
    assert group_pages(list(reversed(annotations)),list(reversed(images)))[0]==r
    assert s[0]["pages"]==[0]
    # Actual decode fixture, including blank detection.
    buf=io.BytesIO();png=io.BytesIO();Image.new("RGB",(32,24),"white").save(png,format="PNG")
    with zipfile.ZipFile(buf,"w") as z:z.writestr("scan.png",png.getvalue())
    with zipfile.ZipFile(buf) as z:
        assert read_image(z,"scan.png")["pixel_stddev"]==0
    print("PASS: complete page triplets, mismatched and duplicate page keys, order invariance, image decode")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--annotations",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.annotations or not a.output:p.error("Annotations and output required")
    if a.annotations.stat().st_size>16*CHUNK or hashlib.sha256(a.annotations.read_bytes()).hexdigest()!=SHA256:
        raise ValueError("Unexpected annotation archive")
    with RemoteZIP(URL,budget=48*CHUNK) as remote:r=pilot(a.annotations,remote)
    a.output.write_text(json.dumps(r,indent=2),encoding="utf-8")
    print("HWR200_PAGE_TRIPLETS",json.dumps(r))
if __name__=="__main__":main()
