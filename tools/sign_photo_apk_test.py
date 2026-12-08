import tempfile,unittest
from pathlib import Path
from sign_photo_apk import identity,sign_checked,PACKAGE

A='a'*64;B='b'*64

class FakeTools:
    def __init__(self,certificate=A,version=87,fail=False):self.cert=certificate;self.version=version;self.fail=fail;self.signs=0
    def metadata(self,p):
        data=p.read_bytes()
        if data==b'previous':return PACKAGE,87,A
        if data==b'source':return PACKAGE,self.version,B
        if data==b'signed':return PACKAGE,self.version,self.cert
        raise ValueError('Invalid APK')
    def sign(self,source,key,alias,output):
        self.signs+=1;output.write_bytes(b'signed')
        if self.fail:raise ValueError('Signing failed')

class Tests(unittest.TestCase):
    def test_identity(self):
        good=f"package: name='{PACKAGE}' versionCode='87' versionName='0.87'"
        cert='Signer #1 certificate SHA-256 digest: '+A
        self.assertEqual(identity(good,cert),(PACKAGE,87,A))
        for bad,signature in [(good.replace(PACKAGE,'org.inkmind.app'),cert),(good,cert+'\n'+cert),(good,'invalid'),(good.replace("'87'","'0'"),cert)]:
            with self.assertRaises(ValueError):identity(bad,signature)
    def test_guardrails(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);repo=root/'repo';repo.mkdir()
            source=root/'input.apk';source.write_bytes(b'source');key=root/'key.p12';key.write_bytes(b'fake fixture only');old=root/'old.apk';old.write_bytes(b'previous')
            output=root/'output.apk'
            def run(tools,**kw):
                args=dict(tools=tools,source=source,key=key,alias='inkmind-photo',output=output,previous=old,first_install=False,repo=repo);args.update(kw);return sign_checked(**args)
            good=FakeTools();result=run(good);self.assertEqual(output.read_bytes(),b'signed');self.assertTrue(result['previous_signer_matched']);self.assertEqual(source.read_bytes(),b'source');self.assertEqual(good.signs,1)
            with self.assertRaises(ValueError):run(good)
            self.assertEqual(output.read_bytes(),b'signed');output.unlink()
            for tools,kw in [(FakeTools(B),{}),(FakeTools(version=86),{}),(FakeTools(fail=True),{}),(FakeTools(),{'previous':None}),(FakeTools(),{'first_install':True}),(FakeTools(),{'alias':'bad alias'}),(FakeTools(),{'output':source})]:
                with self.assertRaises(ValueError):run(tools,**kw)
                self.assertFalse(output.exists());self.assertEqual(source.read_bytes(),b'source')
                self.assertFalse(list(root.glob('.inkmind-sign-*')))
            if hasattr(output,'symlink_to'):
                try:output.symlink_to(root/'unintended.apk')
                except OSError:pass
                else:
                    with self.assertRaises(ValueError):run(FakeTools())
                    self.assertFalse((root/'unintended.apk').exists());output.unlink()
            private=repo/'key.p12';private.write_bytes(b'fixture')
            with self.assertRaises(ValueError):run(FakeTools(),key=private)
            self.assertFalse(output.exists())
            result=run(FakeTools(),previous=None,first_install=True);self.assertFalse(result['previous_signer_matched'])

if __name__=='__main__':unittest.main(verbosity=2)
