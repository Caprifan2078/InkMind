"""Bounded SDK preflight for hosted CI, not a retry of product tests."""
import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path

PACKAGE = 'system-images;android-34;google_apis;x86_64'
IMAGE_PATH = Path('system-images/android-34/google_apis/x86_64')
REQUIRED = {'package.xml': 1, 'source.properties': 1, 'system.img': 64*1024*1024,
            'userdata.img': 1024*1024, 'ramdisk.img': 1}


def manager(root):
    preferred = root/'cmdline-tools/latest/bin/sdkmanager'
    if preferred.is_file() and os.access(preferred, os.X_OK):
        return preferred
    choices = [p for p in (root/'cmdline-tools').glob('*/bin/sdkmanager') if p.is_file() and os.access(p, os.X_OK)]
    if not choices:
        raise RuntimeError('Android SDK command-line tools unavailable')
    return max(choices, key=lambda p: tuple(int(x) for x in p.parent.parent.name.split('.') if x.isdigit()))


def intact(root):
    image = root/IMAGE_PATH
    try:
        return all((image/name).is_file() and (image/name).stat().st_size >= size for name,size in REQUIRED.items()) and any((image/name).is_file() and (image/name).stat().st_size>0 for name in ('kernel-ranchu','kernel-ranchu-64'))
    except OSError:
        return False


def execute(command, limit):
    try:
        return subprocess.run(command, timeout=limit, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=False)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 124, 'SDK command timed out')


def ensure(root, run=execute, pause=time.sleep):
    root=root.resolve(); sdk=manager(root); prefix=[str(sdk), '--sdk_root='+str(root)]
    def call(args, limit):
        return run(prefix+args, limit)
    def registered():
        result=call(['--list_installed'],90)
        if result.returncode:
            return None
        return any(line.split('|',1)[0].strip()==PACKAGE for line in result.stdout.splitlines())
    for attempt in range(1,4):
        state=registered()
        if state is True and intact(root):
            print('Android 34 system image present; SDK registration and file sanity verified')
            return attempt
        if state is True:
            print('Registered SDK image is incomplete; repairing only the CI system-image package')
            removed=call(['--uninstall',PACKAGE],90)
            if removed.returncode:
                print('SDK repair failed: '+removed.stdout[-1000:])
                if attempt<3:pause(attempt*5)
                continue
        result=call(['--install',PACKAGE,'--channel=0'],240)
        if result.returncode==0 and registered() is True and intact(root):
            print('Android system image ready after bounded SDK install')
            return attempt
        print(f'SDK image preflight attempt {attempt}/3 failed: '+result.stdout[-1500:])
        if attempt<3:pause(attempt*5)
    raise RuntimeError('Android system image unavailable after 3 attempts; no app tests executed')


def selftest():
    def fixture(root):
        sdk=root/'cmdline-tools/latest/bin/sdkmanager';sdk.parent.mkdir(parents=True);sdk.write_text('#!/bin/sh\n');sdk.chmod(0o700)
    def complete(root):
        image=root/IMAGE_PATH;image.mkdir(parents=True,exist_ok=True)
        for name,size in dict(REQUIRED,**{'kernel-ranchu':1}).items():
            with (image/name).open('wb') as f:f.truncate(size)
    for scenario in ('cached','retry','repair','incomplete','unavailable','uninstall-fails','query-fails'):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);calls=[];sleeps=[];state={'registered':scenario in ('cached','repair','uninstall-fails'),'installs':0}
            if scenario=='cached':complete(root)
            def fake(command,limit):
                args=command[2:];calls.append(args)
                assert command[1]=='--sdk_root='+str(root.resolve()) and limit in (90,240)
                if args==['--list_installed']:
                    return subprocess.CompletedProcess(command,1 if scenario=='query-fails' else 0,PACKAGE+' | 1 | image' if state['registered'] else '')
                if args[0]=='--uninstall':
                    assert args==['--uninstall',PACKAGE]
                    if scenario=='uninstall-fails':return subprocess.CompletedProcess(command,1,'repair failed')
                    state['registered']=False;return subprocess.CompletedProcess(command,0,'removed')
                assert args==['--install',PACKAGE,'--channel=0'];state['installs']+=1
                if scenario=='unavailable' or (scenario=='retry' and state['installs']==1):return subprocess.CompletedProcess(command,124,'truncated ZIP')
                state['registered']=True
                if scenario!='incomplete':complete(root)
                return subprocess.CompletedProcess(command,0,'installed')
            if scenario in ('cached','retry','repair'):
                assert ensure(root,fake,sleeps.append)==(2 if scenario=='retry' else 1)
            else:
                try:ensure(root,fake,sleeps.append)
                except RuntimeError:pass
                else:raise AssertionError('Accepted unverified image')
            assert state['installs']=={'cached':0,'retry':2,'repair':1,'incomplete':3,'unavailable':3,'uninstall-fails':0,'query-fails':3}[scenario]
            assert sum(a[0]=='--uninstall' for a in calls)=={'cached':0,'retry':0,'repair':1,'incomplete':2,'unavailable':0,'uninstall-fails':3,'query-fails':0}[scenario]
            assert sleeps==([5] if scenario=='retry' else [5,10] if scenario in ('incomplete','unavailable','uninstall-fails','query-fails') else [])
    print('PASS: 7 SDK image preflight scenarios; no retry of app instrumentation')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true');p.add_argument('--ci',action='store_true');a=p.parse_args()
    if a.selftest:selftest()
    elif a.ci and os.environ.get('GITHUB_ACTIONS')=='true':
        root=os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
        if not root:raise SystemExit('Android SDK root unavailable')
        ensure(Path(root))
    else:p.error('SDK repair only runs explicitly on GitHub Actions; use --selftest locally')
