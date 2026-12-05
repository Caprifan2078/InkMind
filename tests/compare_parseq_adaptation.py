"""Compare real-only and mixed PARSeq adaptation on exactly the same holdouts."""
import json
import sys
from pathlib import Path

def compare(a,b):
    if a["model"]["weights_sha256"]!=b["model"]["weights_sha256"] or a["integrity"]!=b["integrity"]:
        raise ValueError("Checkpoint or corpus differs")
    report={"scope":"Research only. Separate author and vocabulary holdouts; not joint. No production model promotion."}
    for key in ("writer","word"):
        x,y=a[key],b[key]
        if x["test_ids"]!=y["test_ids"] or x["groups"]!=y["groups"]:
            raise ValueError("Incompatible evaluation partitions")
        if x["optimizer_steps"]!=y["optimizer_steps"] or x["real_training_tokens"]!=y["real_training_tokens"]:
            raise ValueError("Training budgets differ")
        if x["synthetic_training_samples"]!=0 or y["synthetic_training_samples"]<=0:
            raise ValueError("Mixed training was not exercised")
        n=len(x["test_ids"])
        if not n or len(set(x["test_ids"]))!=n:raise ValueError("Invalid evaluation sample IDs")
        if x["test_mlkit"]!=y["test_mlkit"] or x["test_pretrained"]!=y["test_pretrained"]:
            raise ValueError("Baseline predictions differ")
        modes={}
        for name,left,right in (("adapted","test_adapted","test_adapted"),("fusion","fusion_test","fusion_test")):
            p,q=x[left],y[right]
            if p["samples"]!=n or q["samples"]!=n:raise ValueError("Sample count mismatch")
            modes[name]={"real_only":p,"mixed":q,
                "exact_delta_pp":100*(q["exact_accuracy"]-p["exact_accuracy"]),
                "cer_delta_pp":100*(q["cer"]-p["cer"])}
        report[key]={"test_samples":n,"synthetic_training_samples":y["synthetic_training_samples"],
                     "synthetic_unique_texts":y["synthetic_unique_texts"],"optimizer_steps":y["optimizer_steps"],"real_training_tokens":y["real_training_tokens"],
                     "mlkit":x["test_mlkit"],"pretrained":x["test_pretrained"],**modes}
    return report

def selftest():
    from copy import deepcopy
    p={"samples":2,"exact_accuracy":.5,"cer":.2}
    q={"samples":2,"exact_accuracy":1.,"cer":.0}
    f={"test_ids":["1","2"],"groups":{"train":["a"],"validation":["b"],"test":["c"]},
       "synthetic_training_samples":0,"synthetic_unique_texts":0,"optimizer_steps":24,"real_training_tokens":256,
       "test_mlkit":p,"test_pretrained":p,"test_adapted":p,"fusion_test":p}
    a={"model":{"weights_sha256":"abc"},"integrity":{"retained":2},"writer":f,"word":f}
    b=deepcopy(a)
    for k in ("writer","word"):
        b[k].update(synthetic_training_samples=64,synthetic_unique_texts=32,test_adapted=q)
    assert compare(a,b)["writer"]["adapted"]["exact_delta_pp"]==50
    for key, value in (("test_ids",["2","1"]),("synthetic_training_samples",0),("groups",{}),("test_mlkit",q),("optimizer_steps",25),("real_training_tokens",257)):
        c=deepcopy(b);c["writer"][key]=value
        try:compare(a,c)
        except ValueError:pass
        else:raise AssertionError(key)
    print("PASS: paired adaptation comparison and incompatible-report rejection")

if __name__=="__main__":
    if sys.argv[1:]==["--selftest"]:selftest()
    else:
        a,b=[json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3]]
        report=compare(a,b)
        Path(sys.argv[3]).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print("PARSEQ_MIXED_COMPARISON",json.dumps(report,ensure_ascii=False))
