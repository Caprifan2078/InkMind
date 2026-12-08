"""Check packaging only; use Android apksigner for cryptographic verification."""
import argparse, collections, json, re, tempfile, zipfile
from pathlib import Path

ABIS={'arm64-v8a','armeabi-v7a','x86','x86_64'}
LIBS={'libdigitalink.so','libonnxruntime.so','libonnxruntime4j_jni.so'}


def inspect(path, expected):
    if not expected or not expected<=ABIS:raise ValueError('Invalid expected ABI set')
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>20000 or 'AndroidManifest.xml' not in names:
            raise ValueError('Invalid APK entries')
        found=collections.defaultdict(set);sizes=collections.Counter()
        for entry in z.infolist():
            name=entry.filename
            if not name.startswith('lib/') or entry.is_dir():continue
            parts=name.split('/')
            if len(parts)!=3 or parts[1] not in expected or not parts[2].endswith('.so') or entry.file_size<=0:
                raise ValueError('Unexpected native entry')
            found[parts[1]].add(parts[2]);sizes[parts[1]]+=entry.compress_size
        if set(found)!=expected or any(not LIBS<=libs for libs in found.values()):
            raise ValueError('Missing expected native engines')
    return dict(apk_bytes=Path(path).stat().st_size,abis=sorted(found),native_compressed_bytes=dict(sizes))


def fingerprint(text):
    values=re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$',text,re.M)
    if len(values)!=1:raise ValueError('Expected exactly one signer SHA-256 digest')
    return values[0].lower()


def selftest():
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'a.apk'
        def make(abis,omit=None,extra=None):
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('AndroidManifest.xml',b'manifest')
                for abi in abis:
                    for lib in sorted(LIBS):
                        if (abi,lib)!=omit:z.writestr(f'lib/{abi}/{lib}',b'ELF')
                if extra:z.writestr(extra,b'ELF')
        for abis in ({'arm64-v8a'},ABIS):
            make(abis);assert inspect(path,abis)['abis']==sorted(abis)
        for abis,omit,extra in [({'x86'},None,None),({'arm64-v8a'},('arm64-v8a','libdigitalink.so'),None),({'arm64-v8a'},None,'lib/arm64-v8a/../oops.so')]:
            make(abis,omit,extra)
            try:inspect(path,{'arm64-v8a'})
            except ValueError:pass
            else:raise AssertionError('Invalid layout accepted')
        line='Signer #1 certificate SHA-256 digest: '+'A'*64
        assert fingerprint(line)=='a'*64
        for text in ('',line+'\n'+line,'Signer #1 certificate SHA-256 digest: abc'):
            try:fingerprint(text)
            except ValueError:pass
            else:raise AssertionError('Invalid signer evidence accepted')
    print('PASS: universal/ARM64 layouts, foreign/missing/unsafe library refusal, signer evidence parsing')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true')
    p.add_argument('--apk',type=Path);p.add_argument('--abi',choices=('universal','arm64-v8a'),default='universal')
    p.add_argument('--signing',type=Path);p.add_argument('--same-signer-as',type=Path)
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.apk:p.error('--apk required')
    report=inspect(a.apk,ABIS if a.abi=='universal' else {a.abi})
    if a.signing:
        report['signer_sha256']=fingerprint(a.signing.read_text(encoding='utf-8'))
    if a.same_signer_as:
        if report.get('signer_sha256')!=fingerprint(a.same_signer_as.read_text(encoding='utf-8')):
            raise ValueError('Different APK signers')
        report['same_signer']=True
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
