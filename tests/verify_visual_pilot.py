"""Fail closed when the visual research job has no genuine paired result."""
import json
import math
import sys
from pathlib import Path

def verify(report,engine_name=None):
    if report.get("automatic_deployment") is not False:
        raise ValueError("Research must not promote a model")
    visual_key=engine_name or next((k for k in ("visual_rapidocr","visual_paddle") if k in report),None)
    if visual_key not in ("visual_rapidocr","visual_paddle"):
        raise ValueError("Missing supported visual engine report")
    if visual_key=="visual_rapidocr":
        model=report.get("model",{})
        if (model.get("repo")!="metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx" or
            model.get("revision")!="97605e1c5693397348c36071659e3ff30adb276f" or
            model.get("sha256")!="d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05" or
            model.get("license")!="Apache-2.0"):
            raise ValueError("Unpinned PP-OCRv6 model provenance")
    visual=report[visual_key]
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
    for engine in ("visual_paddle","visual_rapidocr"):
        report=dict(automatic_deployment=False,geometry_integrity={"retained":3},**{engine:{**result,"latency":{"p50_ms":1,"p95_ms":2}}},digital_mlkit=copy.deepcopy(result))
        if engine=="visual_rapidocr":report["model"]={"repo":"metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx","revision":"97605e1c5693397348c36071659e3ff30adb276f","sha256":"d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05","license":"Apache-2.0"}
        assert verify(report)==3
    report=dict(automatic_deployment=False,geometry_integrity={"retained":3},visual_paddle={**result,"latency":{"p50_ms":1,"p95_ms":2}},digital_mlkit=copy.deepcopy(result))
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
    rapid=dict(automatic_deployment=False,geometry_integrity={"retained":3},visual_rapidocr={**result,"latency":{"p50_ms":1,"p95_ms":2}},digital_mlkit=copy.deepcopy(result),model={"repo":"metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx","revision":"97605e1c5693397348c36071659e3ff30adb276f","sha256":"d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05","license":"Apache-2.0"})
    bad=copy.deepcopy(rapid);bad["model"]["sha256"]="0"*64
    try:verify(bad,"visual_rapidocr")
    except ValueError:pass
    else:raise AssertionError("Unpinned model accepted")
    print("PASS: visual inference evidence, paired records, 8 negative cases and model provenance guard")

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",nargs="?")
    p.add_argument("--engine",choices=("visual_paddle","visual_rapidocr"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:
        if not a.report:p.error("Supply a report JSON")
        selftest()
        print("Verified paired visual inference records:",verify(json.loads(Path(a.report).read_text(encoding="utf-8")),a.engine))
