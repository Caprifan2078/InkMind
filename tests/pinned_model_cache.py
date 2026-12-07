"""Bounded, atomic cache for a checksum-pinned research model."""
import hashlib
import os
import re
import tempfile
import urllib.request
from pathlib import Path

CHUNK = 256 * 1024


def valid_file(path, size, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(CHUNK), b''):
            h.update(block)
    return h.hexdigest() == digest


def fetch_pinned(path, url, size, digest, opener=urllib.request.urlopen):
    path = Path(path)
    if type(size) is not int or not 0 < size <= 100_000_000 or not re.fullmatch(r'[0-9a-f]{64}', digest) or not url.startswith('https://'):
        raise ValueError('Invalid pinned model specification')
    if path.is_symlink():
        raise ValueError('Refusing symlink model destination')
    if valid_file(path, size, digest):
        return 'cache_hit'
    req = urllib.request.Request(url, headers={'Accept-Encoding': 'identity'})
    temp = None
    try:
        with opener(req, timeout=90) as response:
            if response.status != 200 or not response.geturl().startswith('https://') or response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('Unexpected model response')
            h = hashlib.sha256()
            received = 0
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.model-', suffix='.part', delete=False) as out:
                temp = Path(out.name)
                while True:
                    block = response.read(min(CHUNK, size-received+1))
                    if not block:
                        break
                    received += len(block)
                    if received > size:
                        raise ValueError('Model exceeds pinned size')
                    h.update(block)
                    out.write(block)
                if received != size or h.hexdigest() != digest:
                    raise ValueError('Pinned model integrity mismatch')
                out.flush()
                os.fsync(out.fileno())
        os.replace(temp, path)
        return 'downloaded'
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def selftest():
    import io
    import random
    rng = random.Random(2026)
    payload = rng.randbytes(CHUNK * 2 + 17)
    digest = hashlib.sha256(payload).hexdigest()
    reads = []
    class Response(io.BytesIO):
        status = 200
        headers = {}
        def geturl(self): return 'https://example.invalid/model'
        def read(self, n=-1):
            assert 0 < n <= CHUNK
            reads.append(n)
            return super().read(n)
    def opener(data): return lambda req, timeout: Response(data)
    def no_network(*args, **kwargs): raise AssertionError('Cache hit used network')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'model.onnx'
        assert fetch_pinned(path, 'https://example.invalid/model', len(payload), digest, opener(payload)) == 'downloaded'
        assert path.read_bytes() == payload and max(reads) == CHUNK
        assert fetch_pinned(path, 'https://example.invalid/model', len(payload), digest, no_network) == 'cache_hit'
        for bad in (payload[:-1], payload+b'x', b'x'+payload[1:]):
            path.write_bytes(b'old working file')
            try: fetch_pinned(path, 'https://example.invalid/model', len(payload), digest, opener(bad))
            except ValueError: pass
            else: raise AssertionError('Corrupt response accepted')
            assert path.read_bytes() == b'old working file'
            assert not list(Path(folder).glob('.model-*.part'))
        for n in range(1,201):
            raw = rng.randbytes(n)
            path.write_bytes(b'invalid')
            assert fetch_pinned(path,'https://example.invalid/model',n,hashlib.sha256(raw).hexdigest(),opener(raw)) == 'downloaded'
            assert path.read_bytes() == raw
        path.unlink()
        path.symlink_to(Path(folder)/'elsewhere')
        try: fetch_pinned(path,'https://example.invalid/model',len(payload),digest,opener(payload))
        except ValueError: pass
        else: raise AssertionError('Symlink accepted')
    print('PASS: 200 atomic replacement cases, bounded chunk reads, cache reuse, truncated/oversized/corrupt responses, cleanup and symlink guard')


if __name__ == '__main__':
    selftest()
