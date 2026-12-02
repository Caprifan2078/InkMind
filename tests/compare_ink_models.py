"""Compare both engines only on identical held-out real samples."""
import argparse
import json
from pathlib import Path
from ink_benchmark import load, align

def normalize(s):
    return " ".join(s.lower().split())

def metric(rows,predictions):
    c=dict(samples=len(rows),processed_samples=0,exact_correct=0,character_errors=0,reference_characters=0)
    for k,row in rows.items():
        ref=normalize(row["text"])
        pred=predictions.get(k,{})
        available="prediction" in pred and "error" not in pred
        actual=normalize(pred["prediction"]) if available else ""
        c["processed_samples"]+=available
        c["exact_correct"]+=available and ref==actual
        s,d,i=align(ref,actual)
        c["character_errors"]+=s+d+i
        c["reference_characters"]+=len(ref)
    c["exact_accuracy"]=c["exact_correct"]/max(1,c["samples"])
    c["cer"]=c["character_errors"]/max(1,c["reference_characters"])
    return c

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--corpus",required=True)
    p.add_argument("--baseline",required=True)
    p.add_argument("--neural",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    source=load(a.corpus);baseline=load(a.baseline)
    training=json.loads((a.neural/"report.json").read_text(encoding="utf-8"))
    report={}
    for protocol in ("writer_holdout","writer_and_word_holdout"):
        trained=training[protocol]
        learned=load(a.neural/(protocol+"-predictions.jsonl"))
        # Reconstruct the exact selected records, not all sentences containing an unseen word.
        ids=trained["test_ids"]
        assert len(ids)==len(set(ids)) and set(ids)==set(learned) and set(ids)<=set(source)
        held={k:source[k] for k in ids}
        assert held and all(r["writer_id"] in trained["test_writers"] for r in held.values())
        unseen=set(trained["heldout_words"])
        assert not unseen or all(unseen & set(normalize(r["text"]).split()) for r in held.values())
        assert not set(trained["train_writers"])&set(trained["test_writers"])
        assert not set(trained["validation_writers"])&set(trained["test_writers"])
        before=metric(held,baseline);after=metric(held,learned)
        report[protocol]={"mlkit":before,"experimental_ctc":after,
            "accuracy_delta_pp":100*(after["exact_accuracy"]-before["exact_accuracy"]),
            "scope":"Identical held-out IDs. Experimental only; no automatic deployment."}
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
