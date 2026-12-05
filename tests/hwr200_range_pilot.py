"""Read a small pilot from a remote HWR200 ZIP, never download the full archive.
Strict range responses, bounded network/decompression, aggregate-only output.
No claim of transcription/image alignment or independent writer split.
"""
import argparse
import collections
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from PIL import Image
from audit_hwr200_annotations import SHA256

CHUNK=1024*1024
BUDGET=48*CHUNK
MAX_REQUESTS=100
MAX_IMAGE=5*CHUNK
MAX_PIXELS=25000000
URL="https://huggingface.co/datasets/AntiplagiatCompany/HWR200/resolve/366a882/hwr200_180_199.zip"

def http_range(url,start,end):
    request=urllib.request.Request(url,headers={"Range":f"bytes={start}-{end}","Accept-Encoding":"identity","User-Agent":"InkMind-corpus-research/1"})
    with urllib.request.urlopen(request,timeout=30) as r:
        m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",r.headers.get("Content-Range",""))
        if r.status!=206 or not m or r.headers.get("Content-Encoding","identity")!="identity":
            raise ValueError("Remote server did not honor exact byte range; full download refused")
        a,b,total=map(int,m.groups())
        if a!=start or b!=end or not 0<=a<=b<total:
            raise ValueError("Unexpected content range")
        data=r.read(end-start+2)
        if len(data)!=end-start+1:raise ValueError("Incomplete or oversized range")
        return total,data

class RemoteZIP(io.RawIOBase):
    def __init__(self,url,getter=http_range,budget=BUDGET,chunk=CHUNK):
        super().__init__()
        self.url=url;self.getter=getter;self.budget=budget;self.chunk=chunk
        self.pos=0;self.downloaded=0;self.requests=0
        self.cache=collections.OrderedDict()
        self.total,data=self._get(0,0)
        if self.total<1 or len(data)!=1:raise ValueError("Invalid archive length")
    def _get(self,a,b):
        n=b-a+1
        if n<1 or self.downloaded+n>self.budget or self.requests>=MAX_REQUESTS:
            raise ValueError("Remote ZIP pilot budget exceeded")
        self.requests+=1;self.downloaded+=n
        total,data=self.getter(self.url,a,b)
        if len(data)!=n:raise ValueError("Invalid range size")
        if hasattr(self,"total") and total!=self.total:raise ValueError("Archive length changed")
        return total,data
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        p=offset if whence==0 else self.pos+offset if whence==1 else self.total+offset if whence==2 else -1
        if p<0:raise ValueError("Invalid seek")
        self.pos=p;return p
    def read(self,n=-1):
        if self.closed:raise ValueError("Closed remote ZIP")
        if self.pos>=self.total:return b""
        n=self.total-self.pos if n<0 else min(n,self.total-self.pos)
        if n>self.budget:raise ValueError("Unbounded read refused")
        out=[]
        while n:
            block=self.pos//self.chunk
            start=block*self.chunk
            if block not in self.cache:
                _,data=self._get(start,min(self.total-1,start+self.chunk-1))
                self.cache[block]=data
                if len(self.cache)>8:self.cache.popitem(last=False)
            self.cache.move_to_end(block)
            offset=self.pos-start;data=self.cache[block]
            take=min(n,len(data)-offset)
            out.append(data[offset:offset+take]);self.pos+=take;n-=take
        return b"".join(out)

def annotation_aliases(path):
    if path.stat().st_size>16*CHUNK or hashlib.sha256(path.read_bytes()).hexdigest()!=SHA256:
        raise ValueError("Unexpected annotation archive")
    with zipfile.ZipFile(path) as z:
        return collections.Counter(PurePosixPath(m.filename).stem.casefold() for m in z.infolist()
                                   if not m.is_dir() and m.filename.lower().endswith(".json"))

def alias_candidates(name,aliases):
    # Only an exact stem/path-component match is counted, not a guessed mapping.
    p=PurePosixPath(name.replace(chr(92),"/"))
    return {s for s in [p.stem.casefold(),*(x.casefold() for x in p.parts[:-1])] if s in aliases}

def inspect(remote,aliases):
    with zipfile.ZipFile(remote) as z:
        members=z.infolist()
        if len(members)>50000:raise ValueError("Too many archive members")
        images=[m for m in members if not m.is_dir() and PurePosixPath(m.filename).suffix.lower() in (".jpg",".jpeg",".png",".tif",".tiff",".bmp")]
        eligible=[m for m in images if 0<m.file_size<=MAX_IMAGE and m.compress_size<=MAX_IMAGE and not m.flag_bits&1]
        if not eligible:raise ValueError("No bounded image members")
        counts=collections.Counter()
        for m in images:
            matches=alias_candidates(m.filename,aliases)
            counts["unique_annotation_alias" if len(matches)==1 and aliases[next(iter(matches))]==1 else "ambiguous_annotation_alias" if matches else "unmatched"]+=1
        eligible.sort(key=lambda m:hashlib.sha256(m.filename.encode()).digest())
        samples=[];errors=collections.Counter()
        for m in eligible[:6]:
            try:
                with z.open(m) as f:data=f.read(MAX_IMAGE+1)
                if len(data)!=m.file_size or len(data)>MAX_IMAGE:raise ValueError("Image size mismatch")
                with Image.open(io.BytesIO(data)) as im:
                    width,height=im.size
                    if width<1 or height<1 or width*height>MAX_PIXELS:raise ValueError("Pixel budget")
                    fmt=im.format;im.verify()
                samples.append({"width":width,"height":height,"format":fmt,"bytes":len(data),
                                "annotation_alias_count":len(alias_candidates(m.filename,aliases))})
            except (OSError,ValueError,zipfile.BadZipFile) as e:
                # A range budget failure is not an invalid photo.
                if isinstance(e,ValueError) and str(e).startswith(("Remote ZIP","Remote server","Unexpected content","Incomplete or oversized")):raise
                errors[type(e).__name__]+=1
        return {"scope":"Image ZIP pilot only; filename aliases are not verified transcription or writer identity.",
                "archive_members":len(members),"image_members":len(images),"bounded_image_members":len(eligible),
                "annotation_alias_counts":dict(counts),"verified_image_headers_and_crc":len(samples),
                "sample_image_metadata":samples,"sample_errors":dict(errors),"network_bytes":remote.downloaded,
                "range_requests":remote.requests,"archive_bytes":remote.total}

def selftest():
    payload=io.BytesIO()
    image=io.BytesIO();Image.new("RGB",(32,24),"white").save(image,format="PNG")
    with zipfile.ZipFile(payload,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("writer/text1/scan.png",image.getvalue());z.writestr("writer/other.png",image.getvalue())
        z.writestr("notes.txt","ignore")
    raw=payload.getvalue()
    def fake(url,a,b):return len(raw),raw[a:b+1]
    with RemoteZIP("fixture",fake,budget=4096,chunk=64) as remote:
        result=inspect(remote,{"text1":1})
        assert result["image_members"]==2 and result["verified_image_headers_and_crc"]==2
        assert result["annotation_alias_counts"]=={"unique_annotation_alias":1,"unmatched":1}
        assert result["network_bytes"]<=4096
    with RemoteZIP("fixture",fake,budget=64,chunk=64) as remote:
        try:remote.read(64)
        except ValueError:pass
        else:raise AssertionError("Budget not enforced")
    assert alias_candidates("one/text1.jpg",{"text1":1})=={"text1"}
    print("PASS: range ZIP fixture, bounded reads, image CRC/headers and exact annotation aliases")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--selftest",action="store_true");p.add_argument("--annotations",type=Path);p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.annotations or not a.output:p.error("Annotations and output required")
        with RemoteZIP(URL) as remote:report=inspect(remote,annotation_aliases(a.annotations))
        a.output.write_text(json.dumps(report,indent=2),encoding="utf-8")
        print("HWR200_IMAGE_PILOT",json.dumps(report))
