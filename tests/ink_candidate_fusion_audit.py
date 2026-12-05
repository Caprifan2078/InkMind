"""Evaluate fixed candidate selectors on paired real handwriting records.
Oracle coverage is a ceiling for manual choice, not recognition accuracy.
Never promote a selector based on this repeated exploratory corpus.
"""
import argparse
import collections
import json
import re
import unicodedata
from pathlib import Path

def normalize(text):
    return tuple(re.findall(r"[^\W\d_]+|\d+", unicodedata.normalize("NFC", text).lower()))

def ranked(record):
    if not isinstance(record,dict) or record.get("error") or not isinstance(record.get("prediction"),str):
        return []
    values=record.get("candidates",[])
    if not isinstance(values,list):
        values=[]
    return list(dict.fromkeys(k for x in [record["prediction"]]+values if isinstance(x,str) and (k:=normalize(x))))[:5]

def selectors(a,b,c):
    primary=a[0] if a else ()
    if not a or not b or not c:
        return {k:primary for k in ("majority","confirmed_alt","rank_fusion")}
    tops=collections.Counter(x[0] for x in (a,b,c))
    union=set(a+b+c)
    return {
        "majority":next((x for x,n in tops.items() if n>=2),primary),
        "confirmed_alt":b[0] if b[0]==c[0] and b[0] in a and b[0]!=primary else primary,
        "rank_fusion":max(union,key=lambda x:(sum(1/(l.index(x)+1) for l in (a,b,c) if x in l),x==primary,x)),
    }

def audit(rows,predictions):
    groups=collections.defaultdict(collections.Counter)
    ids=set()
    for r in rows:
        key=r["id"]
        if key in ids: raise ValueError("Duplicate reference ID")
        ids.add(key)
        ref=normalize(r["reference"])
        if not ref: raise ValueError("Empty reference")
        p=predictions.get(key,{})
        variants=p.get("variants",{})
        if not isinstance(variants,dict):variants={}
        a,b,c=[ranked(x) for x in (p,variants.get("denseGeometry"),variants.get("localWritingArea"))]
        base=a[0] if a else ()
        choices=selectors(a,b,c)
        for group in ("all","writer/"+r["writer_id"]):
            g=groups[group]
            g["samples"]+=1
            g["complete_pairs"]+=bool(a and b and c)
            g["baseline"]+=base==ref
            g["top5_oracle"]+=ref in a
            g["union_oracle"]+=ref in set(a+b+c)
            for name,v in choices.items():
                g[name]+=v==ref
                g[name+"_fixed"]+=v==ref and base!=ref
                g[name+"_harmed"]+=v!=ref and base==ref
                g[name+"_changes"]+=v!=base
    if not ids:raise ValueError("No reference records")
    return {"scope":"Exploratory normalized word accuracy on deduplicated human records, not independent validation. Oracle is not accuracy.","automatic_deployment":False,"groups":dict(groups)}

def selftest():
    rows=[dict(id=str(i),reference="да",writer_id="w"+str(i%2)) for i in range(5)]
    def record(a,b,c):
        return dict(prediction=a,candidates=[a,"да"],variants={"denseGeometry":{"prediction":b},"localWritingArea":{"prediction":c}})
    p={"0":record("нет","да","да"),"1":record("да","нет","нет"),"2":record("да","да","да"),"3":{"prediction":"да","variants":{}}}
    g=audit(rows,p)["groups"]["all"]
    assert g["samples"]==5 and g["baseline"]==3 and g["majority"]==3
    assert g["majority_fixed"]==g["majority_harmed"]==1 and g["complete_pairs"]==3
    assert g["top5_oracle"]==4 and g["union_oracle"]==4
    assert ranked({"prediction":"да","candidates":[None,"ДА",17,"нет"]})==[("да",),("нет",)]
    assert ranked({"error":"timeout","prediction":"да"})==[]
    try:audit(rows+[rows[0]],p)
    except ValueError:pass
    else:raise AssertionError("Duplicate accepted")
    print("PASS: fixed selectors, harm/fix counts, missing records, duplicate guard and oracle separation")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--visual-report")
    p.add_argument("--predictions")
    p.add_argument("--output")
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        report=json.loads(Path(a.visual_report).read_text(encoding="utf-8"))
        rows=report["digital_mlkit"]["records"]
        predictions={}
        for line in Path(a.predictions).read_text(encoding="utf-8").splitlines():
            r=json.loads(line)
            if r["id"] in predictions:raise ValueError("Duplicate prediction")
            predictions[r["id"]]=r
        if len(rows)!=report["geometry_integrity"]["retained"]:raise ValueError("Incomplete report")
        result=audit(rows,predictions)
        Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(result,ensure_ascii=False))
