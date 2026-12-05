"""Fail closed when the visual research job has no genuine paired result."""
import json
import math
import sys
from pathlib import Path

def verify(report):
    if report.get("automatic_deployment") is not False:
        raise ValueError("Research must not promote a model")
    visual=report["visual_paddle"]
    digital=report["digital_mlkit"]
    v,d=visual["records"],digital["records"]
    ids=[x["id"] for x in v]
    if not ids or len(ids)!=len(set(ids)) or ids!=[x["id"] for x in d]:
        raise ValueError("Unpaired or duplicate records")
    if len(ids)!=report["geometry_integrity"]["retained"]:
        raise ValueError("Incomplete deduplicated corpus")
    if any((a["reference"],a["language"],a["writer_id"])!=(b["reference"],b["language"],b["writer_id"]) for a,b in zip(v,d)):
        raise ValueError("Mismatched paired references")
    for result in (visual,digital):
        g=result["groups"]["all"]
        records=result["records"]
        if g["samples"]!=len(ids) or g["processed"]!=sum(x["error"] is None for x in records):
            raise ValueError("Inconsistent coverage")
        if g["processed"]!=len(ids):
            raise ValueError("Inference failure or incomplete coverage")
        if not any(x["prediction"].strip() for x in records):
            raise ValueError("All predictions empty")
        if any(not isinstance(x["prediction"],str) for x in records):
            raise ValueError("Invalid prediction")
        if not math.isclose(g["exact_accuracy"],sum(x["prediction"]==x["reference"] for x in records)/len(ids)):
            raise ValueError("Inconsistent exact accuracy")
    p50,p95=visual["latency"]["p50_ms"],visual["latency"]["p95_ms"]
    if not all(math.isfinite(x) and x>=0 for x in (p50,p95)) or p95<p50:
        raise ValueError("Invalid latency")
    return len(ids)

def selftest():
    import copy
    rows=[dict(id=str(i),reference="да",language="ru",writer_id="w",prediction="да",error=None) for i in range(3)]
    result=dict(records=rows,groups={"all":{"samples":3,"processed":3,"exact_accuracy":1}})
    report=dict(automatic_deployment=False,geometry_integrity={"retained":3},visual_paddle={**result,"latency":{"p50_ms":1,"p95_ms":2}},digital_mlkit=copy.deepcopy(result))
    assert verify(report)==3
    for mutate in (
        lambda r:r.update(automatic_deployment=True),
        lambda r:r["geometry_integrity"].update(retained=4),
        lambda r:r["visual_paddle"]["records"][0].update(id="1"),
        lambda r:r["digital_mlkit"]["records"][0].update(reference="нет"),
        lambda r:r["visual_paddle"]["records"][0].update(error="timeout"),
        lambda r:r["visual_paddle"]["groups"]["all"].update(processed=0),
        lambda r:r["visual_paddle"]["groups"]["all"].update(exact_accuracy=.5),
        lambda r:r["visual_paddle"]["latency"].update(p95_ms=-1),
    ):
        bad=copy.deepcopy(report)
        mutate(bad)
        try:verify(bad)
        except ValueError:pass
        else:raise AssertionError("Invalid evidence accepted")
    print("PASS: visual inference evidence and 8 negative cases")

if __name__=="__main__":
    if sys.argv[1:]==["--selftest"]:selftest()
    else:
        selftest()
        print("Verified paired visual inference records:",verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
