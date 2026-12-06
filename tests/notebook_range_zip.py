"""Bounded, opt-in random access to a public ZIP. No full-archive verification claim."""
import argparse
import io
import json
import re
import urllib.request
import zipfile

URL = 'https://huggingface.co/datasets/ai-forever/school_notebooks_RU/resolve/a10cd26104f054dc116a9dbc4a29c34b494eb9ae/images.zip'


class RangeZip(io.RawIOBase):
    def __init__(self, fetch, budget=64*1024*1024, block=256*1024):
        super().__init__()
        self.fetch = fetch
        self.budget = budget
        self.block = block
        self.used = self.pos = self.requests = 0
        self.cache = (-1, b'')
        first, self.size = self._get(0, 0)
        if len(first) != 1 or self.size <= 0:
            raise ValueError('Invalid archive size')

    def _get(self, start, end):
        count = end-start+1
        if count <= 0 or self.used+count > self.budget:
            raise ValueError('Archive transfer budget exceeded')
        self.used += count  # Charge even failed attempts.
        self.requests += 1
        data, total = self.fetch(start, end)
        if len(data) != count or total <= end or (hasattr(self, 'size') and total != self.size):
            raise ValueError('Inconsistent partial response')
        return data, total

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, offset, whence=0):
        pos = offset if whence == 0 else self.pos+offset if whence == 1 else self.size+offset if whence == 2 else -1
        if pos < 0: raise ValueError('Invalid seek')
        self.pos = pos
        return pos

    def read(self, n=-1):
        n = max(0, self.size-self.pos) if n < 0 else min(n, max(0, self.size-self.pos))
        if n > self.budget: raise ValueError('Read exceeds transfer budget')
        chunks = []
        while n:
            start = self.pos//self.block*self.block
            if self.cache[0] != start:
                self.cache = (start, self._get(start, min(start+self.block, self.size)-1)[0])
            data = self.cache[1]
            offset = self.pos-start
            take = min(n, len(data)-offset)
            if take <= 0: raise ValueError('Invalid cached range')
            chunks.append(data[offset:offset+take]); self.pos += take; n -= take
        return b''.join(chunks)


def http_fetch(start, end):
    req = urllib.request.Request(URL, headers={'Range': f'bytes={start}-{end}', 'Accept-Encoding': 'identity'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', resp.headers.get('Content-Range', ''))
        if resp.status != 206 or not match or tuple(map(int, match.groups()[:2])) != (start, end):
            raise ValueError('Server did not honor exact byte range; refusing full download')
        if not resp.geturl().startswith('https://') or resp.headers.get('Content-Encoding', 'identity').lower() != 'identity':
            raise ValueError('Unexpected transport encoding or scheme')
        return resp.read(end-start+2), int(match.group(3))


def inspect(fetch=http_fetch, budget=64*1024*1024):
    with RangeZip(fetch, budget=budget) as source, zipfile.ZipFile(source) as archive:
        entries = [x for x in archive.infolist() if not x.is_dir()]
        images = [x for x in entries if x.filename.lower().endswith(('.png','.jpg','.jpeg','.webp'))]
        return dict(archive_bytes=source.size, files=len(entries), images=len(images),
                    transferred_bytes=source.used, range_requests=source.requests,
                    scope='Central directory only; full archive SHA256 and image contents unverified')


def selftest():
    import random
    raw = io.BytesIO()
    rng = random.Random(7)
    payload = rng.randbytes(1024*1024)
    with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('page.jpg', payload); z.writestr('meta.txt', 'test')
    blob = raw.getvalue()
    fetch = lambda a,b: (blob[a:b+1],len(blob))
    report = inspect(fetch, budget=300000)
    assert report['files']==2 and report['images']==1 and report['transferred_bytes']<len(blob)
    with RangeZip(fetch,budget=2*1024*1024,block=65536) as f, zipfile.ZipFile(f) as z:
        assert z.read('page.jpg') == payload
    with RangeZip(fetch,budget=2*1024*1024,block=1024) as f:
        for _ in range(500):
            p=rng.randrange(len(blob)+100); n=rng.randrange(2000)
            f.seek(p); assert f.read(n)==blob[p:p+n]
    for wrong in (lambda a,b:(b'',len(blob)),lambda a,b:(blob[a:b+1],0)):
        try: RangeZip(wrong)
        except ValueError: pass
        else: raise AssertionError('Accepted malformed response')
    try: inspect(fetch,budget=10)
    except ValueError: pass
    else: raise AssertionError('Ignored byte budget')
    print('PASS: 500 random seek/read scenarios, exact ZIP extraction, bounded central directory, invalid response and budget guards')
    print(json.dumps(report))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    p.add_argument('--inspect-remote',action='store_true')
    a=p.parse_args()
    if a.selftest: selftest()
    elif a.inspect_remote: print(json.dumps(inspect(),indent=2))
    else: p.error('Choose an explicit mode')
