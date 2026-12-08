"""Verify the frozen recognition graph and Java CTC against actual model tensors."""
import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
from pathlib import Path

MODEL_SIZE=62764959
MODEL_SHA256='997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0'
MODEL_REVISION='4f35024ef590b24c12101abfa5184c7fbb5f7299'
ROOT=Path(__file__).resolve().parents[1]
RUNNER="""package org.inkmind.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
public final class CtcTensorRunner {
    public static void main(String[] args) throws Exception {
        try (DataInputStream in=new DataInputStream(new BufferedInputStream(new FileInputStream(args[0])))) {
            int rows=in.readInt(), cols=in.readInt();
            if(rows<0||rows>8192||cols<2||cols>4096)throw new IOException("Invalid shape");
            String[] alphabet=new String[cols];
            for(int i=0;i<cols;i++){
                int length=in.readInt();
                if(length<0||length>4096)throw new IOException("Invalid alphabet entry");
                byte[] b=new byte[length];in.readFully(b);
                alphabet[i]=new String(b,StandardCharsets.UTF_8);
            }
            float[][] scores=new float[rows][cols];
            for(int i=0;i<rows;i++)for(int j=0;j<cols;j++)scores[i][j]=in.readFloat();
            if(in.read()!=-1)throw new IOException("Trailing data");
            System.out.write(PhotoCtcDecoder.decode(scores,alphabet).getBytes(StandardCharsets.UTF_8));
        }
    }
}
"""

def verify_model(path):
    if path.stat().st_size!=MODEL_SIZE:raise ValueError('Pinned model size mismatch')
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(256*1024),b''):h.update(chunk)
    if h.hexdigest()!=MODEL_SHA256:raise ValueError('Pinned model checksum mismatch')

def encode_fixture(path,scores,alphabet):
    rows,cols=scores.shape
    if cols!=len(alphabet) or not 0<=rows<=8192 or not 2<=cols<=4096:raise ValueError('Unsupported tensor dimensions')
    with path.open('wb') as f:
        f.write(struct.pack('>ii',rows,cols))
        for value in alphabet:
            raw=value.encode('utf-8')
            if len(raw)>4096:raise ValueError('Oversized alphabet entry')
            f.write(struct.pack('>i',len(raw)));f.write(raw)
        f.write(scores.astype('>f4',copy=False).tobytes())

def probe(path):
    verify_model(path)
    import numpy as np
    import onnxruntime as ort
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
    inputs=session.get_inputs();outputs=session.get_outputs()
    if len(inputs)!=1 or len(outputs)!=1 or inputs[0].type!='tensor(float)':
        raise ValueError('Unexpected recognition graph interface')
    meta=session.get_modelmeta().custom_metadata_map
    if not meta.get('character'):raise ValueError('Missing embedded character dictionary')
    decoder=CTCLabelDecode(character=meta['character'].splitlines())
    alphabet=list(decoder.character)
    if decoder.get_ignored_tokens()!=[0] or not 2<=len(alphabet)<=4096 or not all(isinstance(t,str) and t for t in alphabet[1:]):
        raise ValueError('Unsupported CTC alphabet')
    if 'а' not in alphabet or 'ё' not in alphabet:raise ValueError('Incomplete Cyrillic alphabet')
    rng=np.random.default_rng(2026);cases=[]
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d);runner=folder/'CtcTensorRunner.java';runner.write_text(RUNNER,encoding='utf-8')
        subprocess.run(['javac','-encoding','UTF-8','-d',str(folder),str(runner),
            str(ROOT/'app/src/main/java/org/inkmind/app/PhotoCtcDecoder.java'),
            str(ROOT/'tests/PhotoCtcDecoderSelfTest.java')],check=True)
        subprocess.run(['java','-cp',str(folder),'org.inkmind.app.PhotoCtcDecoderSelfTest'],check=True)
        for width in (640,960):
            for pattern in ('white','noise'):
                tensor=np.ones((1,3,48,width),dtype=np.float32) if pattern=='white' else rng.uniform(-1,1,(1,3,48,width)).astype(np.float32)
                result=session.run(None,{inputs[0].name:tensor})[0]
                if result.ndim!=3 or result.shape[0]!=1 or result.shape[2]!=len(alphabet) or result.dtype!=np.float32 or not np.isfinite(result).all():
                    raise ValueError('Unexpected recognition output or alphabet mismatch')
                ids=result.argmax(axis=2);prob=result.max(axis=2)
                expected=decoder.decode(ids,prob,remove_duplicate=True)[0][0][0]
                fixture=folder/'scores.bin';encode_fixture(fixture,result[0],alphabet)
                actual=subprocess.check_output(['java','-cp',str(folder),'org.inkmind.app.CtcTensorRunner',str(fixture)],timeout=30).decode('utf-8')
                if actual!=expected:raise ValueError('Java CTC disagrees with reference decoder')
                cases.append(dict(width=width,pattern=pattern,output_shape=list(result.shape),equal=True,decoded_length=len(actual)))
    return dict(model_revision=MODEL_REVISION,model_sha256=MODEL_SHA256,
                input=dict(name=inputs[0].name,shape=inputs[0].shape,type=inputs[0].type),
                output=dict(name=outputs[0].name,shape=outputs[0].shape,type=outputs[0].type),
                alphabet_size=len(alphabet),alphabet_sha256=hashlib.sha256(json.dumps(alphabet,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),
                cases=cases,scope='Actual frozen ONNX tensors on synthetic normalized inputs; Java CTC parity only, not Android inference or accuracy.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();report=probe(a.model)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps(report))
