"""Privacy-preserving HWR200 annotation archive probe.
Reads annotation metadata only; never emits text, filenames, IDs or images.
"""
import argparse
import collections
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

MAX_ARCHIVE=16*1024*1024
MAX_ENTRIES=50000
MAX_TOTAL=128*1024*1024
MAX_MEMBER=5*1024*1024


def _safe_info(info):
    name=info.filename.replace("\\","/")
    path=PurePosixPath(name)
    mode=(info.external_attr>>16)&0o170000
    if path.is_absolute() or ".." in path.parts or not path.parts or re.match(r"^[A-Za-z]:",name) or mode==stat.S_IFLNK:
        raise ValueError("Unsafe archive member")
    if info.file_size>MAX_MEMBER:
        raise ValueError("Annotation member too large")
    if info.flag_bits&1:
        raise ValueError("Encrypted annotations are not accepted")


def _walk(value,stats,depth=0):
    if depth>20:raise ValueError("Annotation nesting too deep")
    if isinstance(value,dict):
        stats["objects"]+=1
        for key,item in value.items():
            if not isinstance(key,str) or len(key)>128:raise ValueError("Invalid annotation key")
            stats["schema_keys"].add(key)
            low=key.casefold()
            if low.startswith("reuse_"):stats["reuse_groups"]+=1
            if low=="full_text" and isinstance(item,str):
                stats["full_text_documents"]+=1
                stats["full_text_characters"]+=len(item)
            if low=="sentences" and isinstance(item,list):
                stats["sentence_lists"]+=1
                stats["sentences"]+=len(item)
            if low in ("text","sentence") and isinstance(item,str):
                stats["text_fields"]+=1
                stats["text_characters"]+=len(item)
            if isinstance(item,(dict,list)):_walk(item,stats,depth+1)
    elif isinstance(value,list):
        stats["arrays"]+=1
        if len(value)>200000:raise ValueError("Annotation array too large")
        for item in value:_walk(item,stats,depth+1)


def probe(path):
    path=Path(path)
    if path.stat().st_size>MAX_ARCHIVE:raise ValueError("Annotation archive too large")
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    stats=collections.Counter()
    stats['schema_keys']=set()
    roots=collections.Counter()
    extensions=collections.Counter()
    total=0
    with zipfile.ZipFile(path) as archive:
        infos=archive.infolist()
        if not infos or len(infos)>MAX_ENTRIES:raise ValueError("Invalid annotation entry count")
        for info in infos:
            _safe_info(info)
            total+=info.file_size
            if total>MAX_TOTAL:raise ValueError("Annotation expansion limit exceeded")
            ext=PurePosixPath(info.filename).suffix.casefold() or "[none]"
            extensions[ext]+=1
            if info.is_dir():continue
            if ext not in (".json",".jsonl"):continue
            raw=archive.read(info)
            try:
                content=raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:raise ValueError("Non-UTF8 annotation file") from exc
            values=[json.loads(line) for line in content.splitlines() if line.strip()] if ext==".jsonl" else [json.loads(content)]
            stats["annotation_files"]+=1
            stats["annotation_records"]+=len(values)
            for value in values:
                if isinstance(value,dict):roots["+".join(sorted(value.keys()))]+=1
                _walk(value,stats)
    if stats["annotation_files"]==0:
        raise ValueError("No JSON or JSONL annotation records found")
    return {
        "source":"AntiplagiatCompany/HWR200",
        "license":"Apache-2.0",
        "archive_sha256":sha,
        "archive_bytes":path.stat().st_size,
        "archive_entries":len(infos),
        "uncompressed_bytes":total,
        "extensions":dict(sorted(extensions.items())),
        "annotation_files":stats["annotation_files"],
        "annotation_records":stats["annotation_records"],
        "root_schema_shapes":dict(sorted(roots.items())),
        "schema_keys":sorted(stats["schema_keys"]),
        "full_text_documents":stats["full_text_documents"],
        "full_text_characters":stats["full_text_characters"],
        "sentence_lists":stats["sentence_lists"],
        "sentences":stats["sentences"],
        "reuse_groups":stats["reuse_groups"],
        "text_fields":stats["text_fields"],
        "text_characters":stats["text_characters"],
        "privacy":"No annotation text, paths, filenames, writer IDs or images are emitted."
    }


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"annotations.zip"
        secret="PRIVATE SENTENCE SHOULD NEVER APPEAR"
        with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("writer_01/sample.json",json.dumps({"full_text":secret,"sentences":[{"id":"private-id","text":secret}],"reuse_0":{"sentences":[{"text":"hidden"}]}}))
        result=probe(path)
        encoded=json.dumps(result)
        assert secret not in encoded and "private-id" not in encoded and "writer_01" not in encoded
        assert result["annotation_records"]==1 and result["sentences"]==2
        assert result["reuse_groups"]==1 and result["full_text_documents"]==1
        for unsafe in ("../escape.json","C:/escape.json"):
            bad=Path(tmp)/"bad.zip"
            with zipfile.ZipFile(bad,"w") as z:z.writestr(unsafe,"{}")
            try:probe(bad)
            except ValueError:pass
            else:raise AssertionError("Unsafe archive path accepted: "+unsafe)
    print("PASS: HWR200 schema probe, privacy redaction, sentence/reuse counters and archive path guard")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--archive",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.archive or not a.output:p.error("Supply --archive and --output")
        result=probe(a.archive)
        a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k not in ("schema_keys","root_schema_shapes")},ensure_ascii=False))
