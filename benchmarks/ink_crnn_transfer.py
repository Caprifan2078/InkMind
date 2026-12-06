#!/usr/bin/env python3
"""Evaluate a pinned, lightweight Russian CRNN-CTC model on real pen samples.

No predictions, images, writer IDs or sample paths are written to the report.
The checkpoint is loaded with torch.load(weights_only=True); unsafe pickle
fallbacks are deliberately forbidden.
"""
import argparse,hashlib,json,math,statistics,sys,time
from pathlib import Path
import numpy as np
import torch
from PIL import Image,ImageOps

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from ink_benchmark import load,words
from ink_raster_ocr import raster,score,select
from ink_training_integrity import deduplicate
from ink_trocr_transfer import source_image

MODEL_REPO="achimrabus/crnn-ctc-russian"
MODEL_REVISION="ebb5fc91eb44f40f049bafd74bc95f7c0e2b1ee8"
MODEL_LICENSE="Apache-2.0"
MODEL_SHA256="74482bd0eb8e33b25a197d0452559b888809dd0ae4e014274301a513f553dd32"
DET_SHA256="f42c0fbd294d95eac1a550e131b277dac97462c8025fa4b6c3cec1b7894bd3d5"
HWR200_REVISION="6cc8ed1c3345db0874e27944c8d3d034fd342bd0"
MAX_IMAGE_WIDTH=8192
TARGET_HEIGHT=128

class CRNN(torch.nn.Module):
    def __init__(self,num_classes=247):
        super().__init__()
        filters=[12,24,48,48];pools=[2,2,0,2];layers=[];channels=1
        for i,out_channels in enumerate(filters):
            layers.extend([torch.nn.Conv2d(channels,out_channels,3,padding=1),
                torch.nn.BatchNorm2d(out_channels),torch.nn.LeakyReLU(.2,inplace=True)])
            if pools[i]>0:layers.append(torch.nn.MaxPool2d(2,2))
            channels=out_channels
        self.cnn=torch.nn.Sequential(*layers)
        out_height=TARGET_HEIGHT//(2**sum(p>0 for p in pools))
        self.rnn=torch.nn.LSTM(filters[-1]*out_height,256,num_layers=3,dropout=.5,
                               bidirectional=True,batch_first=False)
        self.lin_dropout=torch.nn.Dropout(.5)
        self.fc=torch.nn.Linear(512,num_classes)

    def forward(self,image):
        conv=self.cnn(image);batch,channels,height,width=conv.shape
        seq=conv.permute(3,0,1,2).reshape(width,batch,channels*height)
        seq,_=self.rnn(seq)
        return torch.nn.functional.log_softmax(self.fc(self.lin_dropout(seq)),dim=2)

def sha256_file(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):digest.update(chunk)
    return digest.hexdigest()

def read_symbols(path):
    lines=[line.rstrip("\r\n") for line in Path(path).read_text(encoding="utf-8").splitlines()]
    lines=[line for line in lines if line]
    if not lines:raise ValueError("Empty CRNN vocabulary")
    if " " in lines[0]:
        parts=lines[0].split()
        if len(parts)==2 and parts[1].isdigit():
            symbols=[]
            for line in lines:
                index=line.split()[-1]
                if index.isdigit():symbols.append(line[:line.rfind(" "+index)])
            lines=symbols
    if lines and lines[0]=="<ctc>":lines=lines[1:]
    return {i+1:(" " if token in ("<SPACE>","<space>") else token)
            for i,token in enumerate(lines)}

def decode_indices(indices,idx2char):
    result=[];previous=-1
    for raw in indices:
        index=int(raw)
        if index!=0 and index!=previous:
            char=idx2char.get(index,"")
            if char:result.append(char)
        previous=index
    return "".join(result)

def load_model(model_dir):
    model_dir=Path(model_dir)
    checkpoint_path=model_dir/"best_model.pt"
    config_path=model_dir/"model_config.json"
    symbols_path=model_dir/"symbols.txt"
    for path in (checkpoint_path,config_path,symbols_path):
        if not path.is_file():raise FileNotFoundError("Pinned CRNN model file is missing")
    if checkpoint_path.stat().st_size>60*1024*1024:raise ValueError("CRNN checkpoint exceeds 60 MB")
    if sha256_file(checkpoint_path)!=MODEL_SHA256:raise ValueError("CRNN checkpoint checksum mismatch")
    config=json.loads(config_path.read_text(encoding="utf-8"))
    expected={"img_height":128,"num_classes":247,"vocabulary_size":246,
        "cnn_filters":[12,24,48,48],"cnn_poolsize":[2,2,0,2],
        "rnn_hidden":256,"rnn_layers":3}
    for key,value in expected.items():
        if config.get(key)!=value:raise ValueError("Unexpected CRNN config: "+key)
    checkpoint=torch.load(checkpoint_path,map_location="cpu",weights_only=True)
    if not isinstance(checkpoint,dict):raise ValueError("CRNN checkpoint is not a state dictionary")
    state=checkpoint.get("model_state_dict",checkpoint.get("state_dict",checkpoint))
    if not isinstance(state,dict) or "fc.weight" not in state:
        raise ValueError("CRNN checkpoint has no compatible weights")
    num_classes=int(state["fc.weight"].shape[0])
    if num_classes!=config["num_classes"]:raise ValueError("CRNN output vocabulary mismatch")
    if isinstance(checkpoint.get("idx2char"),dict):
        idx2char={int(k):str(v) for k,v in checkpoint["idx2char"].items()}
    else:idx2char=read_symbols(symbols_path)
    idx2char.setdefault(0,"")
    if len([k for k in idx2char if k!=0])!=config["vocabulary_size"]:
        raise ValueError("CRNN symbol count mismatch")
    model=CRNN(num_classes);model.load_state_dict(state,strict=True);model.eval()
    return model,idx2char

def preprocess(image):
    if not isinstance(image,Image.Image):raise TypeError("Expected PIL image")
    gray=image.convert("L")
    if gray.width<1 or gray.height<1:raise ValueError("Empty source image")
    width=max(1,round(TARGET_HEIGHT*gray.width/gray.height))
    if width>MAX_IMAGE_WIDTH:raise ValueError("Source image exceeds width safety limit")
    resized=gray.resize((width,TARGET_HEIGHT),Image.Resampling.LANCZOS)
    array=np.asarray(resized,dtype=np.float32)/255.
    tensor=torch.from_numpy(array).unsqueeze(0).unsqueeze(0)
    return (tensor-.5)/.5

class Recognizer:
    def __init__(self,model,idx2char):self.model=model;self.idx2char=idx2char
    def transcribe(self,image):
        tensor=preprocess(image)
        with torch.inference_mode():
            log_probs=self.model(tensor)
            indices=log_probs.argmax(dim=2).squeeze(1).cpu().tolist()
        return decode_indices(indices,self.idx2char)

def percentile(values,p):
    ordered=sorted(values)
    return ordered[min(len(ordered)-1,max(0,math.ceil(p*len(ordered))-1))]

def evaluate(rows,recognizer,image_getter):
    used=[];predictions=[];latencies=[];errors=missing=0
    for row in rows:
        try:
            image=image_getter(row)
            if image is None:missing+=1;continue
            start=time.perf_counter();prediction=recognizer.transcribe(image)
            latencies.append((time.perf_counter()-start)*1000)
        except Exception:
            errors+=1;prediction=""
        used.append(row);predictions.append(prediction)
    if not used:raise ValueError("No usable source images for CRNN evaluation")
    return dict(metrics=score(used,predictions),samples=len(used),missing_images=missing,
        inference_errors=errors,latency_ms=dict(
            p50=percentile(latencies,.5) if latencies else None,
            p95=percentile(latencies,.95) if latencies else None,
            mean=statistics.mean(latencies) if latencies else None)),used,predictions

def crop_line(image,box):
    import cv2
    points=np.asarray(box,dtype=np.float32)
    if points.shape!=(4,2) or not np.isfinite(points).all():return None
    sums=points.sum(axis=1);diff=np.diff(points,axis=1).reshape(-1)
    rect=np.asarray([points[np.argmin(sums)],points[np.argmin(diff)],
                     points[np.argmax(sums)],points[np.argmax(diff)]],dtype=np.float32)
    width_a=np.linalg.norm(rect[2]-rect[3]);width_b=np.linalg.norm(rect[1]-rect[0])
    height_a=np.linalg.norm(rect[1]-rect[2]);height_b=np.linalg.norm(rect[0]-rect[3])
    width=int(round(max(width_a,width_b)));height=int(round(max(height_a,height_b)))
    if width<8 or height<5 or width>8192 or height>2048:return None
    target=np.asarray([[0,0],[width-1,0],[width-1,height-1],[0,height-1]],dtype=np.float32)
    matrix=cv2.getPerspectiveTransform(rect,target)
    crop=cv2.warpPerspective(image,matrix,(width,height),flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_REPLICATE)
    if height>width*1.25:crop=cv2.rotate(crop,cv2.ROTATE_90_CLOCKWISE)
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    return ImageOps.expand(Image.fromarray(gray),border=(6,4,6,4),fill=255)

def evaluate_hwr200(root,det_model,recognizer,model_dir):
    import cv2
    from rapidocr import RapidOCR
    from run_hwr200_page_benchmark import load_rows,ordered_text,summarize
    det_model=Path(det_model);model_dir=Path(model_dir)
    if not det_model.is_file() or sha256_file(det_model)!=DET_SHA256:
        raise ValueError("PP-OCRv6 detector missing or checksum mismatch")
    rows,conditions=load_rows(root)
    detector=RapidOCR(params={
        "Global.use_det":True,"Global.use_cls":False,"Global.use_rec":False,
        "Det.model_path":str(det_model.resolve()),
        "EngineConfig.onnxruntime.intra_op_num_threads":2,
        "EngineConfig.onnxruntime.inter_op_num_threads":1})
    records=[];page_times=[];line_times=[]
    detector_errors=line_errors=invalid_boxes=detected_lines=pages_without_boxes=truncated_pages=0
    for row in rows:
        started=time.perf_counter()
        try:
            image=cv2.imread(str(row["image"]),cv2.IMREAD_COLOR)
            if image is None or image.ndim!=3 or image.shape[0]*image.shape[1]>80_000_000:
                raise ValueError("Invalid or oversized HWR200 page")
            result=detector(image,use_det=True,use_cls=False,use_rec=False)
            raw_boxes=getattr(result,"boxes",None)
            boxes=list(raw_boxes) if raw_boxes is not None else []
            if len(boxes)>500:
                boxes=sorted(boxes,key=lambda b:(float(np.asarray(b)[:,1].mean()),
                                                  float(np.asarray(b)[:,0].mean())))[:500]
                truncated_pages+=1
            if not boxes:pages_without_boxes+=1
            detected_lines+=len(boxes)
            texts=[];valid_boxes=[]
            for box in boxes:
                crop=crop_line(image,box)
                if crop is None:
                    invalid_boxes+=1
                    continue
                try:
                    line_start=time.perf_counter()
                    text=recognizer.transcribe(crop)
                    line_times.append((time.perf_counter()-line_start)*1000)
                except Exception:
                    line_errors+=1;text=""
                texts.append(text);valid_boxes.append(box)
            prediction=ordered_text(texts,valid_boxes)
        except Exception:
            detector_errors+=1;prediction=""
        page_times.append((time.perf_counter()-started)*1000)
        records.append(dict(reference=row["reference"],prediction=prediction,
                            writer=row["writer"],condition=row["condition"]))
    by_condition={k:summarize([r for r in records if r["condition"]==k])
                  for k in ("scan","dark","light")}
    by_writer=[summarize([r for r in records if r["writer"]==w])
               for w in sorted({r["writer"] for r in records})]
    writer_accuracy=[r["exact_page_accuracy"] for r in by_writer]
    return dict(
        dataset=dict(name="Omar-2002/ru_benchmark_data handwritten subset",
            revision=HWR200_REVISION,pages=len(rows),writers=30,conditions=conditions),
        recognizer=dict(repo=MODEL_REPO,revision=MODEL_REVISION,license=MODEL_LICENSE,
            checkpoint_sha256=MODEL_SHA256,
            checkpoint_bytes=(model_dir/"best_model.pt").stat().st_size,
            architecture="CRNN CNN + 3-layer BiLSTM + CTC"),
        detector=dict(name="RapidOCR PP-OCRv6 Tiny detector",sha256=DET_SHA256,
            runtime="RapidOCR 3.10.0 / ONNX Runtime"),
        result=dict(all=summarize(records),by_condition=by_condition,
            writer_summary=dict(writers=len(by_writer),exact_accuracy_min=min(writer_accuracy),
                exact_accuracy_median=statistics.median(writer_accuracy),
                exact_accuracy_max=max(writer_accuracy)),
            detector_errors=detector_errors,line_inference_errors=line_errors,
            invalid_boxes=invalid_boxes,detected_lines=detected_lines,
            pages_without_detected_lines=pages_without_boxes,truncated_pages=truncated_pages,
            page_latency_ms=dict(p50=percentile(page_times,.5),p95=percentile(page_times,.95),max=max(page_times)),
            line_latency_ms=dict(p50=percentile(line_times,.5),p95=percentile(line_times,.95),
                mean=statistics.mean(line_times)) if line_times else None),
        evaluation=dict(language="Russian",scope="199 full handwritten pages; PP-OCRv6 detector used only for line segmentation; CRNN recognizer on each crop",
            normalization="NFC + casefold + collapsed whitespace; punctuation retained",
            caveat="Model training overlap with HWR200 is unknown; stress test, not independent validation.",
            privacy="Aggregate metrics only; no page text, images, paths or writer IDs are emitted."))

def paired_comparison(rows,baseline,candidate):
    fixed=harmed=base_exact=candidate_exact=0
    for row,base,pred in zip(rows,baseline,candidate,strict=True):
        ref=words(row["text"],row.get("language","ru"))
        base_ok=words(base,row.get("language","ru"))==ref
        pred_ok=words(pred,row.get("language","ru"))==ref
        base_exact+=int(base_ok);candidate_exact+=int(pred_ok)
        fixed+=int(pred_ok and not base_ok);harmed+=int(base_ok and not pred_ok)
    return dict(paired_samples=len(rows),baseline_normalized_exact=base_exact,
        candidate_normalized_exact=candidate_exact,fixed_by_crnn=fixed,
        harmed_by_crnn=harmed,net_change=candidate_exact-base_exact)

def selftest():
    assert decode_indices([0,1,1,0,2,2,3,0,3],{1:"а",2:"б",3:"в"})=="абвв"
    tensor=preprocess(Image.new("RGB",(100,50),"white"))
    assert tuple(tensor.shape)==(1,1,128,256) and torch.isfinite(tensor).all()
    model=CRNN(247).eval()
    with torch.inference_mode():output=model(torch.zeros((1,1,128,256)))
    assert tuple(output.shape)==(32,1,247) and torch.isfinite(output).all()
    assert decode_indices([],{})==""
    print("PASS: CRNN architecture, safe preprocessing, output shape and CTC collapse")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true");p.add_argument("--corpus",type=Path)
    p.add_argument("--source",type=Path);p.add_argument("--model-dir",type=Path)
    p.add_argument("--baseline",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--hwr200-root",type=Path);p.add_argument("--det-model",type=Path)
    p.add_argument("--limit",type=int,default=318);a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.corpus,a.source,a.model_dir,a.output)):p.error("Supply corpus, source, model-dir and output")
    if bool(a.hwr200_root)!=bool(a.det_model):p.error("HWR200 root and detector model must be supplied together")
    if not 1<=a.limit<=318:p.error("--limit must be between 1 and 318")
    torch.set_num_threads(2)
    raw=load(a.corpus);rows,integrity=deduplicate(list(raw.values()));rows=select(rows,a.limit)
    model,idx2char=load_model(a.model_dir);recognizer=Recognizer(model,idx2char)
    original,original_rows,original_predictions=evaluate(rows,recognizer,
        lambda row:source_image(a.source,row))
    rasterized,_,_=evaluate(rows,recognizer,lambda row:raster(row["strokes"]))
    baseline_report=comparison=None
    if a.baseline and a.baseline.is_file():
        records=load(a.baseline)
        base=[records.get(row["id"],{}).get("prediction","") for row in original_rows]
        baseline_report=score(original_rows,base)
        comparison=paired_comparison(original_rows,base,original_predictions)
    report=dict(
        dataset=dict(name="Skvayzer/russian_handwritings_tracked public word traces",
            revision="c6629026b1fdef51fd08e3d2fddffd82f97e60a5",
            samples_after_deduplication=len(rows),
            writers=len({row["writer_id"] for row in rows}),
            distinct_reference_words=len({row["text"].casefold() for row in rows}),
            integrity=integrity),
        model=dict(repo=MODEL_REPO,revision=MODEL_REVISION,license=MODEL_LICENSE,
            architecture="CRNN CNN + 3-layer BiLSTM + CTC",
            checkpoint_sha256=sha256_file(a.model_dir/"best_model.pt"),
            checkpoint_bytes=(a.model_dir/"best_model.pt").stat().st_size,
            safe_torch_load="weights_only=True; no unsafe pickle fallback"),
        evaluation=dict(scope="Exploratory paired word-image and reconstructed digital-ink evaluation; nine word types and 13 writers",
            normalization="NFC and benchmark language-aware word normalization",
            privacy="Aggregate metrics only; no predictions, images, writer IDs or paths are emitted."),
        original_images=original,rasterized_pen_strokes=rasterized,
        mlkit_baseline=baseline_report,paired_vs_mlkit=comparison,
        deployment=dict(promoted=False,reason="Research result only; not an app engine change"))
    if a.hwr200_root:
        report["hwr200_pages"]=evaluate_hwr200(a.hwr200_root,a.det_model,recognizer,a.model_dir)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(dict(samples=len(rows),original_images=original,
        rasterized_pen_strokes=rasterized,paired_vs_mlkit=comparison,
        hwr200_pages=report.get("hwr200_pages"),
        model_sha256=report["model"]["checkpoint_sha256"]),ensure_ascii=False))

if __name__=="__main__":main()
