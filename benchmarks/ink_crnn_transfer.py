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
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from ink_benchmark import load,words
from ink_raster_ocr import raster,score,select
from ink_training_integrity import deduplicate
from ink_trocr_transfer import source_image

MODEL_REPO="achimrabus/crnn-ctc-russian"
MODEL_REVISION="ebb5fc91eb44f40f049bafd74bc95f7c0e2b1ee8"
MODEL_LICENSE="Apache-2.0"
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
    p.add_argument("--limit",type=int,default=318);a=p.parse_args()
    if a.selftest:selftest();return
    if not all((a.corpus,a.source,a.model_dir,a.output)):p.error("Supply corpus, source, model-dir and output")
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
            safe_torch_load="weights_only=True; no unsafe pickle fallback"),
        evaluation=dict(scope="Exploratory paired word-image and reconstructed digital-ink evaluation; nine word types and 13 writers",
            normalization="NFC and benchmark language-aware word normalization",
            privacy="Aggregate metrics only; no predictions, images, writer IDs or paths are emitted."),
        original_images=original,rasterized_pen_strokes=rasterized,
        mlkit_baseline=baseline_report,paired_vs_mlkit=comparison,
        deployment=dict(promoted=False,reason="Research result only; not an app engine change"))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(dict(samples=len(rows),original_images=original,
        rasterized_pen_strokes=rasterized,paired_vs_mlkit=comparison,
        model_sha256=report["model"]["checkpoint_sha256"]),ensure_ascii=False))

if __name__=="__main__":main()
