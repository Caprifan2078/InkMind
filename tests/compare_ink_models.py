"""Compare both engines only on identical held-out real samples."""
import argparse
import json
from pathlib import Path
from ink_benchmark import load, align

def normalize(s):
    return " ".join(s.lower().split())

def outcome(row, pred):
    ref=normalize(row["text"])
    if not ref:
        raise ValueError("Empty held-out reference")
    available=isinstance(pred.get("prediction"),str) and "error" not in pred
    actual=normalize(pred["prediction"]) if available else ""
    return ref,actual,available

def metric(rows,predictions):
    if not rows:
        raise ValueError("Empty evaluation split")
    c=dict(samples=len(rows),processed_samples=0,exact_correct=0,character_errors=0,reference_characters=0,
           word_errors=0,reference_words=0)
    for k,row in rows.items():
        ref,actual,available=outcome(row,predictions.get(k,{}))
        c["processed_samples"]+=available
        c["exact_correct"]+=available and ref==actual
        c["character_errors"]+=sum(align(ref,actual))
        c["reference_characters"]+=len(ref)
        c["word_errors"]+=sum(align(ref.split(),actual.split()))
        c["reference_words"]+=len(ref.split())
    c["exact_accuracy"]=c["exact_correct"]/c["samples"]
    c["coverage"]=c["processed_samples"]/c["samples"]
    c["cer"]=c["character_errors"]/c["reference_characters"]
    c["wer"]=c["word_errors"]/c["reference_words"]
    return c

def paired_report(rows,baseline,learned):
    before=metric(rows,baseline)
    after=metric(rows,learned)
    groups={}
    transitions=dict(both_correct=0,fixed=0,harmed=0,both_incorrect=0)
    for k,row in rows.items():
        groups.setdefault(row["writer_id"],{})[k]=row
        a,b,ok=outcome(row,baseline.get(k,{}))
        old=ok and a==b
        a,b,ok=outcome(row,learned.get(k,{}))
        new=ok and a==b
        key="both_correct" if old and new else "fixed" if new else "harmed" if old else "both_incorrect"
        transitions[key]+=1
    per_writer={}
    for writer,subset in sorted(groups.items()):
        a,b=metric(subset,baseline),metric(subset,learned)
        per_writer[writer]=dict(mlkit=a,experimental_ctc=b,accuracy_delta_pp=100*(b["exact_accuracy"]-a["exact_accuracy"]))
    macro=lambda engine:sum(v[engine]["exact_accuracy"] for v in per_writer.values())/len(per_writer)
    unique_words=len({w for row in rows.values() for w in normalize(row["text"]).split()})
    blockers=[]
    # Conservative engineering screening minima, not statistical certification.
    if len(rows)<200 or len(groups)<10 or unique_words<100:
        blockers.append("insufficient_independent_test_diversity")
    if min(before["coverage"],after["coverage"])<1:
        blockers.append("incomplete_engine_coverage")
    if after["exact_accuracy"]<before["exact_accuracy"] or after["cer"]>before["cer"] or after["wer"]>before["wer"]:
        blockers.append("aggregate_regression")
    if any(v["accuracy_delta_pp"]<0 for v in per_writer.values()):
        blockers.append("writer_accuracy_regression")
    return dict(mlkit=before,experimental_ctc=after,accuracy_delta_pp=100*(after["exact_accuracy"]-before["exact_accuracy"]),
                paired_transitions=transitions,per_writer=per_writer,macro_writer_accuracy={"mlkit":macro("mlkit"),"experimental_ctc":macro("experimental_ctc")},
                unique_reference_words=unique_words,test_writer_count=len(groups),screening_blockers=blockers,
                screening_passed=not blockers,automatic_deployment=False,
                scope="Identical held-out IDs. Screening only; no automatic deployment.")

def selftest():
    rows={"a":{"text":"кот","writer_id":"w1"},"b":{"text":"дом","writer_id":"w1"},
          "c":{"text":"мир","writer_id":"w2"},"d":{"text":"сад","writer_id":"w2"}}
    base={"a":{"prediction":"кот"},"b":{"prediction":"том"},"c":{"prediction":"мир"},"d":{"prediction":"сад"}}
    new={"a":{"prediction":"кот"},"b":{"prediction":"дом"},"c":{"prediction":"мир","error":"timeout"}}
    r=paired_report(rows,base,new)
    assert r["paired_transitions"]==dict(both_correct=1,fixed=1,harmed=2,both_incorrect=0)
    assert r["experimental_ctc"]["coverage"]==.5 and r["experimental_ctc"]["wer"]==.5
    assert r["experimental_ctc"]["cer"]==.5
    assert r["per_writer"]["w2"]["accuracy_delta_pp"]==-100
    assert not r["screening_passed"] and not r["automatic_deployment"]
    assert set(r["screening_blockers"])=={"insufficient_independent_test_diversity","incomplete_engine_coverage","aggregate_regression","writer_accuracy_regression"}
    for i in range(1,201):
        samples={str(j):{"text":"слово "+str(j),"writer_id":"w"+str(j%10)} for j in range(i)}
        perfect={k:{"prediction":v["text"]} for k,v in samples.items()}
        result=paired_report(samples,perfect,perfect)
        assert result["paired_transitions"]["both_correct"]==i
        assert result["screening_passed"]==(i>=200)
        assert not result["automatic_deployment"]
    print("PASS: paired engine comparison, 200 coverage/diversity scenarios and missing/error handling")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--corpus",required=True)
    p.add_argument("--baseline",required=True)
    p.add_argument("--neural",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    selftest()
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
        if any(r.get("kind")!="human" for r in held.values()):
            raise ValueError("Non-human sample in held-out evaluation")
        report[protocol]=paired_report(held,baseline,learned)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--selftest"]:selftest()
    else:main()
