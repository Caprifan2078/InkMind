"""Audit whether agreement between independent geometry passes predicts correctness.

Agreement is not a probability. Report empirical risk, coverage, counts and
Wilson intervals on fixed public Russian benchmark rows, including missing
results. No automatic candidate replacement or confidence threshold tuning.
"""
import argparse
import collections
import json
import math
from pathlib import Path
from ink_benchmark import load, prediction_words
from ink_training_integrity import deduplicate

VARIANTS=("denseGeometry","localWritingArea")

def normalized(p):
    if not isinstance(p,dict) or "error" in p or not isinstance(p.get("prediction"),str):return ()
    return tuple(prediction_words(p["prediction"]))

def interval(k,n):
    if not n:return None
    z=1.959963984540054
    p=k/n;den=1+z*z/n
    center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0.,center-half),min(1.,center+half)]

def review_policy(groups, accepted_labels):
    # A hypothetical review queue, not a threshold calibrated for deployment.
    # "Accepted" only means not flagged by this particular policy.
    buckets=[(name,c) for name,c in groups.items() if name!="all" and not name.startswith("writer/")]
    accepted=[c for name,c in buckets if name in accepted_labels]
    total=groups["all"]["samples"]
    errors=total-groups["all"]["correct"]
    accepted_n=sum(c["samples"] for c in accepted)
    missed=sum(c["samples"]-c["correct"] for c in accepted)
    flagged=total-accepted_n
    caught=errors-missed
    def ratio(a,b):return a/b if b else None
    return dict(total=total,flagged=flagged,unflagged=accepted_n,
                total_errors=errors,flagged_errors=caught,unflagged_errors=missed,
                flagged_correct=flagged-caught,
                review_fraction=ratio(flagged,total),
                error_recall=ratio(caught,errors),
                flagged_error_fraction=ratio(caught,flagged),
                unflagged_error_fraction=ratio(missed,accepted_n))


def audit(rows,predictions):
    rows,integrity=deduplicate([r for r in rows.values() if r.get("kind")=="human" and r.get("language","ru")=="ru"])
    groups=collections.defaultdict(collections.Counter)
    for r in rows:
        record=predictions.get(r["id"],{})
        base=normalized(record)
        variants=record.get("variants",{})
        if not isinstance(variants,dict):variants={}
        alternatives=[normalized(variants.get(k)) for k in VARIANTS]
        available=sum(bool(a) for a in alternatives)
        match=sum(a==base for a in alternatives if a)
        if not base:label="missing_baseline"
        elif not available:label="no_alternate"
        elif match==available:label="all_available_agree_"+str(available)
        elif match:label="mixed_agreement"
        else:label="disagreement"
        ref=tuple(prediction_words(r["text"]))
        for key in ("all",label,"writer/"+r["writer_id"]+"/"+label):
            c=groups[key];c["samples"]+=1
            c["correct"]+=bool(base) and base==ref
            c["missing_baseline"]+=not bool(base)
            c["available_alternates"]+=available
    if not rows:raise ValueError("No usable human Russian records")
    result={}
    for key,c in sorted(groups.items()):
        n=c["samples"];k=c["correct"]
        result[key]=dict(c,exact_accuracy=k/n,coverage=n/len(rows),
                         descriptive_wilson_95=interval(k,n))
    return dict(scope="Repeated exploratory Russian word corpus. Normalized exact baseline output; descriptive intervals ignore writer clustering and are not calibrated per-item probabilities. No candidate promotion.",
                samples=len(rows),writers=len({r["writer_id"] for r in rows}),geometry_integrity=integrity,
                groups=result,
                review_policies={
                    "flag_unless_both_alternates_agree":review_policy(groups,{"all_available_agree_2"}),
                    "flag_unless_available_alternates_agree":review_policy(groups,{"all_available_agree_1","all_available_agree_2"})
                })

def selftest():
    rows={str(i):dict(id=str(i),kind="human",writer_id="w"+str(i%3),text="слово",strokes=[[[0,0,0],[i+1,2,1]]]) for i in range(7)}
    pred={
        "0":dict(prediction="слово",variants={"denseGeometry":{"prediction":"слово"},"localWritingArea":{"prediction":"слово"}}),
        "1":dict(prediction="ошибка",variants={"denseGeometry":{"prediction":"ошибка"},"localWritingArea":{"prediction":"ошибка"}}),
        "2":dict(prediction="слово",variants={"denseGeometry":{"prediction":"ошибка"},"localWritingArea":{"prediction":"слово"}}),
        "3":dict(prediction="ошибка",variants={"denseGeometry":{"prediction":"слово"}}),
        "4":dict(prediction="слово",variants={"denseGeometry":{"error":"timeout"}}),
        "5":dict(error="timeout"),
        "6":dict(prediction="слово",variants={"denseGeometry":{"prediction":"слово"}})
    }
    result=audit(rows,pred);g=result["groups"]
    assert g["all"]["samples"]==7 and g["all"]["correct"]==4
    assert g["all_available_agree_2"]["samples"]==2 and g["all_available_agree_2"]["correct"]==1
    assert g["all_available_agree_1"]["samples"]==1
    assert g["mixed_agreement"]["correct"]==1 and g["disagreement"]["correct"]==0
    assert g["missing_baseline"]["samples"]==1 and g["no_alternate"]["samples"]==1
    assert g["all_available_agree_2"]["descriptive_wilson_95"][0]<.5<g["all_available_agree_2"]["descriptive_wilson_95"][1]
    strict=result["review_policies"]["flag_unless_both_alternates_agree"]
    broad=result["review_policies"]["flag_unless_available_alternates_agree"]
    assert strict["flagged"]==5 and strict["flagged_errors"]==2
    assert strict["unflagged_errors"]==1 and strict["flagged_correct"]==3
    assert strict["error_recall"]==2/3 and strict["unflagged_error_fraction"]==1/2
    assert broad["flagged"]==4 and broad["flagged_errors"]==2
    assert broad["unflagged_error_fraction"]==1/3
    empty=review_policy({"all":dict(samples=0,correct=0)},set())
    assert empty["error_recall"] is None and empty["review_fraction"] is None
    for n in range(1,1001):
        for errors in (0,n//2,n):
            groups={"all":dict(samples=2*n,correct=2*n-errors),
                    "all_available_agree_2":dict(samples=n,correct=n-errors),
                    "disagreement":dict(samples=n,correct=n)}
            p=review_policy(groups,{"all_available_agree_2"})
            assert p["flagged"]+p["unflagged"]==2*n
            assert p["flagged_errors"]+p["unflagged_errors"]==errors
            assert p["unflagged_error_fraction"]==errors/n
            assert p["error_recall"]==(0 if errors else None)
    assert interval(0,0) is None
    print("PASS: missing results, wrong consensus, agreement buckets, denominators, descriptive intervals and review-policy tradeoffs")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--corpus");p.add_argument("--predictions");p.add_argument("--output")
    a=p.parse_args()
    if a.selftest:selftest();return
    if not a.corpus or not a.predictions or not a.output:p.error("Corpus, predictions, output required")
    result=audit(load(a.corpus),load(a.predictions))
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=="__main__":main()
