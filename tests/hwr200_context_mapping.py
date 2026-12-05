"""Audit HWR200 image-to-annotation path matches without assuming author identity."""
import argparse
import collections
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from hwr200_range_pilot import RemoteZIP,URL,CHUNK,SHA256

IMAGE_SUFFIXES={".jpg",".jpeg",".png",".tif",".tiff",".bmp"}

def parts(name):
    p=PurePosixPath(name.replace(chr(92),"/"))
    if not p.parts or p.is_absolute() or ".." in p.parts:
        raise ValueError("Invalid archive member path")
    return tuple(s.casefold() for s in (*p.parts[:-1],p.stem))

def index_annotations(names):
    index=collections.defaultdict(set)
    for name in names:
        p=parts(name)
        # Index only suffixes ending in the annotation document identifier.
        for n in range(1,len(p)+1):
            index[p[-n:]].add(name)
    return index

def matches(name,index):
    p=parts(name)
    hits=collections.defaultdict(set)
    # A photo may live in a directory named for its document.
    for end in range(1,len(p)+1):
        for start in range(end):
            key=p[start:end]
            hits[len(key)].update(index.get(key,()))
    nonempty={k:v for k,v in hits.items() if v}
    if not nonempty:return 0,set()
    best=max(nonempty)
    return best,nonempty[best]

def shape(name):
    p=parts(name)
    def tag(t):
        if t.isascii() and t.isdigit():return "digits"
        if re.fullmatch(r"[a-z0-9]+(?:[_-][a-z0-9]+)+",t):return "separated-id"
        if re.fullmatch(r"[a-z]+",t):return "ascii-word"
        if re.fullmatch(r"[a-z0-9]+",t):return "ascii-alnum"
        return "other"
    return "/".join(map(tag,p))

def audit_names(annotations,images):
    idx=index_annotations(annotations)
    counts=collections.Counter();depth=collections.Counter()
    groups=collections.Counter()
    for name in images:
        n,found=matches(name,idx)
        depth[str(n)]+=1
        if n>=2 and len(found)==1:
            counts["unique_contextual_candidate"]+=1
            groups[next(iter(found))]+=1
        elif len(found)==1:counts["unique_short_alias_only"]+=1
        elif found:counts["ambiguous"]+=1
        else:counts["unmatched"]+=1
    return {"annotation_members":len(annotations),"image_members":len(images),
            "candidate_counts":dict(counts),"matching_context_depth":dict(depth),
            "annotation_path_shapes":dict(collections.Counter(map(shape,annotations))),
            "image_path_shapes":dict(collections.Counter(map(shape,images))),
            "contextual_annotation_candidates":len(groups),
            "images_per_contextual_candidate":dict(collections.Counter(map(str,groups.values()))),
            "scope":"Exact multi-component path matches are candidate links only; verify page, transcription and writer before training.",
            "verified_image_transcription_pairs":0}

def selftest():
    annotations=["a/180/doc.json","b/181/doc.json","b/181/other.json","x/id.json"]
    images=["shard/180/doc/scan.png","shard/181/doc/photo.jpg","shard/doc/scan.png","shard/id.png","shard/none.png"]
    r=audit_names(annotations,images)
    assert r["candidate_counts"]=={"unique_contextual_candidate":2,"ambiguous":1,"unique_short_alias_only":1,"unmatched":1}
    assert matches("shard/180/doc/scan.png",index_annotations(annotations))==(2,{"a/180/doc.json"})
    assert matches("shard/181/doc/photo.jpg",index_annotations(annotations))==(2,{"b/181/doc.json"})
    assert audit_names(list(reversed(annotations)),list(reversed(images)))==r
    assert matches("181/doc/x/180/doc/scan.png",index_annotations(annotations))[1]==set(annotations[:2])
    try:parts("../escape.jpg")
    except ValueError:pass
    else:raise AssertionError("Unsafe path accepted")
    # Exhaustive repeated IDs across authors, not just one hand-picked fixture.
    ann=[f"labels/{i}/doc.json" for i in range(200)]
    imgs=[f"photos/{i}/doc/{j}.jpg" for i in range(200) for j in range(3)]
    result=audit_names(ann,imgs)
    assert result["candidate_counts"]=={"unique_contextual_candidate":600}
    assert result["images_per_contextual_candidate"]=={"3":200}
    print("PASS: 600 synthetic contextual path matches, ambiguous alias and traversal guards")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--annotations",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.annotations or not a.output:p.error("Annotations and output required")
    if a.annotations.stat().st_size>16*CHUNK or hashlib.sha256(a.annotations.read_bytes()).hexdigest()!=SHA256:
        raise ValueError("Unexpected annotation archive")
    with zipfile.ZipFile(a.annotations) as z:
        annotations=[m.filename for m in z.infolist() if not m.is_dir() and m.filename.lower().endswith(".json")]
    with RemoteZIP(URL,budget=16*CHUNK) as remote:
        with zipfile.ZipFile(remote) as z:
            images=[m.filename for m in z.infolist() if not m.is_dir() and PurePosixPath(m.filename).suffix.lower() in IMAGE_SUFFIXES]
        if len(annotations)>100000 or len(images)>50000:raise ValueError("Member budget")
        report=audit_names(annotations,images)
        report.update(network_bytes=remote.downloaded,archive_bytes=remote.total)
    a.output.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print("HWR200_CONTEXT_MAPPING",json.dumps(report))
if __name__=="__main__":main()
