"""Research only: compare true digital-ink trajectories rendered as images with ML Kit.
No synthetic handwriting, no fitting to the test labels, no model deployment.
The corpus is the same limited nine-word Russian pilot, not a broad vocabulary test.
"""
import argparse,collections,hashlib,json,math,re,time,urllib.request,urllib.parse
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import yaml
import onnx
import onnxruntime as ort
from ink_benchmark import load,prediction_words,align
from ink_training_integrity import deduplicate
MODELS={
    "paddle5":("PaddlePaddle/cyrillic_PP-OCRv5_mobile_rec_onnx","2cef88145434beb8afa9dd82d77d799eb1ad7b29"),
    "metrika6tiny":("metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx",None),
    "metrika6medium":("metrika-labs/PP-OCRv6_medium_rec_cyrillic_onnx",None),
}
def allowed(url):
    u=urllib.parse.urlparse(url);host=u.hostname or ""
    return u.scheme=="https" and (host in ("huggingface.co","hf.co") or host.endswith((".huggingface.co",".hf.co")))
def fetch(url,cap):
    with urllib.request.urlopen(url,timeout=90) as r:
        if not allowed(r.geturl()):raise ValueError("Unexpected redirect")
        result=r.read(cap+1)
    if len(result)>cap:raise ValueError("Oversized data")
    return result
def load_model(key,root):
    repo,revision=MODELS[key]
    suffix="/revision/"+revision if revision else ""
    meta=json.loads(fetch(f"https://huggingface.co/api/models/{repo}{suffix}?blobs=true",2_000_000))
    if meta.get("id")!=repo or not re.fullmatch(r"[a-f0-9]{40}",meta.get("sha","")):raise ValueError("Model identity")
    sha=meta["sha"]
    if revision and sha!=revision:raise ValueError("Revision changed")
    license=(meta.get("cardData") or {}).get("license","")
    if license not in ("apache-2.0","mit","cc-by-4.0","cc-by-sa-4.0"):raise ValueError("License not verified: "+str(license))
    siblings={f["rfilename"]:f for f in meta["siblings"]}
    folder=root/key;folder.mkdir(parents=True,exist_ok=True)
    file=siblings["inference.onnx"];digest=file.get("lfs",{}).get("sha256","")
    size=file.get("size") or file.get("lfs",{}).get("size")
    if not re.fullmatch(r"[0-9a-f]{64}",digest) or type(size)!=int or not 0<size<=100_000_000:raise ValueError("Missing or invalid ONNX digest/size")
    model=fetch(f"https://huggingface.co/{repo}/resolve/{sha}/inference.onnx",size)
    if len(model)!=size or hashlib.sha256(model).hexdigest()!=digest:raise ValueError("ONNX integrity mismatch")
    config=fetch(f"https://huggingface.co/{repo}/resolve/{sha}/inference.yml",1_000_000)
    data=yaml.safe_load(config)
    post=data["PostProcess"]
    if post.get("name")!="CTCLabelDecode":raise ValueError("Unsupported decoder")
    chars=post.get("character_dict")
    if not isinstance(chars,list) or not 20<=len(chars)<=5000 or any(not isinstance(x,str) or not x or len(x)>8 for x in chars):raise ValueError("Unsupported charset")
    # Paddle CTC prepends blank, optional space only if output dimension needs it.
    charset=[""]+chars
    graph=onnx.load_model_from_string(model)
    if any(t.data_location==onnx.TensorProto.EXTERNAL or t.external_data for t in graph.graph.initializer):raise ValueError("External data unsupported")
    path=folder/"inference.onnx";path.write_bytes(model)
    opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1
    sess=ort.InferenceSession(str(path),sess_options=opt,providers=["CPUExecutionProvider"])
    if len(sess.get_inputs())!=1:raise ValueError("Unexpected input count")
    inp=sess.get_inputs()[0];shape=inp.shape
    if len(shape)!=4 or inp.type!="tensor(float)" or shape[1]!=3:raise ValueError("Unexpected image input")
    height=shape[2] if isinstance(shape[2],int) else 48
    width=shape[3] if isinstance(shape[3],int) else 320
    if not 16<=height<=128 or not 32<=width<=2048:raise ValueError("Unexpected image dimensions")
    provenance={"repository":repo,"revision":sha,"license":license,"onnx_sha256":digest,"bytes":size,"config_sha256":hashlib.sha256(config).hexdigest(),"shape":shape}
    return sess,inp.name,charset,height,width,provenance
def render(strokes,line_width):
    points=[p for stroke in strokes for p in stroke]
    if not points or len(points)>100000:raise ValueError("Invalid trace")
    xs=[float(p[0]) for p in points];ys=[float(p[1]) for p in points]
    if not all(math.isfinite(x) for x in xs+ys):raise ValueError("Nonfinite trace")
    lo_x,lo_y=min(xs),min(ys)
    w,h=max(xs)-lo_x,max(ys)-lo_y
    scale=min(128/max(1,h),1024/max(1,w))
    margin=12;pen=max(1,round(line_width))
    im=Image.new("RGB",(max(1,math.ceil(w*scale))+2*margin,max(1,math.ceil(h*scale))+2*margin),"white")
    draw=ImageDraw.Draw(im)
    for stroke in strokes:
        coords=[((p[0]-lo_x)*scale+margin,(p[1]-lo_y)*scale+margin) for p in stroke]
        if len(coords)>1:draw.line(coords,fill="black",width=pen,joint="curve")
        for x,y in (coords[0],coords[-1]):
            r=pen/2;draw.ellipse((x-r,y-r,x+r,y+r),fill="black")
    return im
def preprocess(im,height,width):
    w=min(width,max(1,math.ceil(im.width*height/im.height)))
    im=im.resize((w,height),Image.Resampling.BILINEAR)
    arr=np.asarray(im,dtype=np.float32)[:,:,::-1]/127.5-1.
    canvas=np.zeros((1,3,height,width),np.float32)
    canvas[0,:,:,:w]=arr.transpose(2,0,1)
    return canvas
def decode(output,charset):
    if output.ndim!=3 or output.shape[0]!=1 or not np.isfinite(output).all():raise ValueError("Unexpected output tensor")
    size=output.shape[-1]
    if size==len(charset)+1 and " " not in charset:charset=charset+[" "]
    if size!=len(charset):raise ValueError(f"Dictionary dimension mismatch: {size}/{len(charset)}")
    prev=-1;result=[]
    for idx in np.argmax(output[0],axis=1):
        if idx!=0 and idx!=prev:result.append(charset[int(idx)])
        prev=idx
    return "".join(result)
def metrics(rows,pred):
    n=len(rows);correct=chars=char_errors=0
    for row in rows:
        truth=" ".join(prediction_words(row["text"]))
        actual=" ".join(prediction_words(pred.get(row["id"],"")))
        correct+=actual==truth;chars+=len(truth);char_errors+=sum(align(truth,actual))
    return {"samples":n,"correct":correct,"accuracy":correct/n,"cer":char_errors/chars}
def selftest():
    im=render([[[0,0,0],[10,10,5]],[[20,0,8]]],4)
    assert im.width>im.height and np.asarray(im).min()==0
    x=preprocess(im,48,320);assert x.shape==(1,3,48,320) and x.min()>=-1 and x.max()<=1
    output=np.eye(3,dtype=np.float32)[[0,1,1,0,1,2,2]][None]
    assert decode(output,["","а","б"])=="ааб"
    rows=[{"id":"a","text":"да"},{"id":"b","text":"да"}]
    assert metrics(rows,{"a":"да"})["correct"]==1 and metrics(rows,{"a":"да"})["cer"]==.5
    print("PASS rendering separate pen strokes, dimensions, CTC collapse and missing-output denominators")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    for x in ("corpus","baseline","cache","output"):p.add_argument("--"+x)
    p.add_argument("--model",choices=MODELS)
    a=p.parse_args()
    if a.selftest:selftest();return
    rows,integrity=deduplicate([r for r in load(a.corpus).values() if r.get("kind")=="human" and r.get("language","ru")=="ru"])
    baseline=load(a.baseline)
    old={r["id"]:baseline.get(r["id"],{}).get("prediction","") for r in rows}
    assert rows and all(r["id"] in baseline for r in rows)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    report={"scope":"Research; same 318 deduplicated real traces, 9 repeated words. No production deployment.","integrity":integrity,"baseline":metrics(rows,old)}
    try:
        sess,name,chars,h,w,prov=load_model(a.model,Path(a.cache));report["model"]=prov
        result={};times=[]
        for row in rows:
            im=render(row["strokes"],4);start=time.perf_counter()
            output=sess.run(None,{name:preprocess(im,h,w)})
            if len(output)!=1:raise ValueError("Unexpected output count")
            result[row["id"]]=decode(output[0],chars);times.append((time.perf_counter()-start)*1000)
        fixed=harmed=union=0
        for row in rows:
            key=row["id"];truth=prediction_words(row["text"])
            before=prediction_words(old[key])==truth;after=prediction_words(result[key])==truth
            fixed+=not before and after;harmed+=before and not after;union+=before or after
        report.update(raster=metrics(rows,result),fixed=fixed,harmed=harmed,oracle_union=union/len(rows),p95_ms=float(np.percentile(times,95)),
            by_writer={w:{"baseline":metrics([r for r in rows if r["writer_id"]==w],old),"raster":metrics([r for r in rows if r["writer_id"]==w],result)} for w in sorted({r["writer_id"] for r in rows})},
            predictions=result,status="complete")
        print("RASTER_AB",json.dumps({k:v for k,v in report.items() if k not in ("predictions","by_writer")},ensure_ascii=False),flush=True)
    except Exception as e:
        report.update(status="blocked",error=str(e));raise
    finally:out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
