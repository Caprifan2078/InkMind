#!/usr/bin/env python3
"""Local Photo Lab signing. Never creates, uploads, or stores a private key/password."""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGE='org.inkmind.app.photoexperimental'


def identity(badging,signing):
    packages=re.findall(r"^package: name='([^']+)' versionCode='([0-9]+)'",badging,re.M)
    certs=re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$',signing,re.M)
    if len(packages)!=1 or packages[0][0]!=PACKAGE or len(certs)!=1:
        raise ValueError('Expected isolated Photo Lab package and exactly one verified signer')
    code=int(packages[0][1])
    if not 1<=code<=2147483647:raise ValueError('Invalid version code')
    return PACKAGE,code,certs[0].lower()


def sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


class AndroidTools:
    def __init__(self,sdk):
        root=sdk/'build-tools'/'35.0.0'
        self.aapt=root/('aapt.exe' if os.name=='nt' else 'aapt')
        self.jar=root/'lib'/'apksigner.jar'
        self.java=shutil.which('java')
        if not self.java or not self.aapt.is_file() or not self.jar.is_file():
            raise ValueError('Java and Android SDK build-tools 35.0.0 required')
    def metadata(self,apk):
        b=subprocess.check_output([str(self.aapt),'dump','badging',str(apk)],text=True,encoding='utf-8',errors='replace')
        s=subprocess.check_output([self.java,'-jar',str(self.jar),'verify','--verbose','--print-certs',str(apk)],text=True,encoding='utf-8',errors='replace')
        return identity(b,s)
    def sign(self,source,key,alias,output):
        # Inherit the interactive input stream. No password in arguments, environment or logs.
        subprocess.run([self.java,'-jar',str(self.jar),'sign','--ks',str(key),'--ks-key-alias',alias,'--out',str(output),str(source)],check=True)


def sign_checked(tools,source,key,alias,output,previous,first_install,repo):
    if os.path.lexists(output):raise ValueError('Output already exists')
    source,key,output=(p.resolve() for p in (source,key,output))
    if previous is not None:
        previous=previous.resolve()
        if not previous.is_file():raise ValueError('Previous APK not found')
    if first_install==(previous is not None):raise ValueError('Choose --previous or --first-install, exclusively')
    if not source.is_file() or not key.is_file() or not output.parent.is_dir():raise ValueError('Source, key and output directory must exist')
    if key.is_relative_to(repo.resolve()):raise ValueError('Keep signing key outside the repository')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',alias):raise ValueError('Invalid key alias')
    if output.suffix.lower()!='.apk' or os.path.lexists(output) or output in (source,key,previous):raise ValueError('Output must be a new APK path')
    source_meta=tools.metadata(source)
    old_meta=tools.metadata(previous) if previous is not None else None
    if old_meta and source_meta[1]<old_meta[1]:raise ValueError('Refusing version downgrade')
    before=sha256(source)
    with tempfile.TemporaryDirectory(prefix='.inkmind-sign-',dir=output.parent) as tmp:
        signed=Path(tmp)/'signed.apk'
        tools.sign(source,key,alias,signed)
        verified=tools.metadata(signed)
        if verified[:2]!=source_meta[:2] or sha256(source)!=before:raise ValueError('Source or package identity changed')
        if old_meta and verified[2]!=old_meta[2]:raise ValueError('Signer differs from previous APK; refusing update')
        digest=sha256(signed)
        # Atomic publication without replacing an existing destination; same-volume hard links required.
        os.link(signed,output)
    return dict(package=verified[0],version_code=verified[1],signer_sha256=verified[2],apk_sha256=digest,previous_signer_matched=old_meta is not None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk',type=Path,required=True);p.add_argument('--input',type=Path,required=True)
    p.add_argument('--keystore',type=Path,required=True);p.add_argument('--alias',default='inkmind-photo')
    p.add_argument('--output',type=Path,required=True)
    group=p.add_mutually_exclusive_group(required=True);group.add_argument('--previous',type=Path);group.add_argument('--first-install',action='store_true')
    a=p.parse_args()
    if a.first_install:print('First personal signature: existing debug-signed installs may be incompatible. Verify backups before uninstalling.')
    try:
        result=sign_checked(AndroidTools(a.sdk),a.input,a.keystore,a.alias,a.output,a.previous,a.first_install,Path(__file__).resolve().parents[1])
    except (ValueError,OSError,subprocess.CalledProcessError) as e:
        p.exit(1,f'Signing refused: {e}\n')
    import json
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
