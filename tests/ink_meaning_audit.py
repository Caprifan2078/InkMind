"""Critical-token audit, not a measure of semantic understanding.

A transcription can have low WER and still change a number, negation, or
comparison. This conservative audit detects exact token differences without
attempting to invent a corrected meaning.
"""
import argparse
import collections
import json
import re
import unicodedata
from ink_benchmark import load, prediction_words

NEG={"ru":{"не","нет","ни","нельзя","никогда","без","запрещено","отсутствует","кроме"},
     "en":{"no","not","never","none","nothing","neither","nor","without","cannot","except","n't"}}
NUM=re.compile(r"(?<![\w])[-+−]?\d+(?:[.,:/-]\d+)*(?:\s?%)?")
REL=re.compile(r"<=|>=|!=|==|[<>≤≥≠=±]")
WORD=re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?",re.UNICODE)

def normalized(s):
    return unicodedata.normalize("NFC",str(s)).casefold().replace("’","'").replace("−","-")

def critical(text,language):
    s=normalized(text)
    neg=[]
    for w in WORD.findall(s):
        if language=="en" and w.endswith("n't"):neg.append("n't")
        elif w in NEG[language]:neg.append(w)
    return {"numbers":tuple(re.sub(r"\s+","",m.group()) for m in NUM.finditer(s)),
            "relations":tuple(REL.findall(s)),
            "negations":tuple(neg)}

def audit(rows,predictions):
    report={}
    for lang in ("ru","en"):
        c=collections.Counter()
        for key,row in rows.items():
            if row.get("language","ru")!=lang or row["kind"]!="human":continue
            ref=prediction_words(row["text"])
            if len(ref)<2:continue
            c["real_multitoken_samples"]+=1
            base=critical(row["text"],lang)
            for k,v in base.items():
                c[k+"_reference_samples"]+=bool(v)
            p=predictions.get(key,{})
            if "prediction" not in p or "error" in p:
                c["unprocessed_samples"]+=1
                continue
            c["processed_samples"]+=1
            text=p["prediction"]
            c["exact_token_match"]+=ref==prediction_words(text)
            actual=critical(text,lang)
            diff=False
            for k,v in base.items():
                if v!=actual[k]:
                    diff=True;c[k+"_changed_samples"]+=1
            c["any_critical_difference"]+=diff
        report[lang]=dict(c)
        report[lang]["scope"]="Exact comparison of critical tokens only, not meaning comprehension"
    return report

def selftest():
    assert critical("Не увеличивать на 5%.","ru")["negations"]==("не",)
    assert critical("Цена 12,5%, а не 12,6%","ru")["numbers"]==("12,5%","12,6%")
    assert critical("x ≤ 5; y != 7","en")["relations"]==("≤","!=")
    assert critical("Do not change 10 to 100","en")["negations"]==("not",)
    assert critical("Don't change this","en")["negations"]==("n't",)
    assert critical("−5","ru")["numbers"]==("-5",)
    rows={"r":dict(text="Не увеличивать ставку до 10%",kind="human",language="ru"),
          "e":dict(text="Do not spend 200 dollars",kind="human",language="en"),
          "m":dict(text="Ставка равна 20",kind="human",language="ru"),
          "w":dict(text="слово",kind="human",language="ru")}
    r=audit(rows,{"r":{"prediction":"Увеличивать ставку до 10%"},"e":{"prediction":"Do not spend 2000 dollars"}})
    assert r["ru"]["negations_changed_samples"]==1 and r["ru"]["unprocessed_samples"]==1
    assert r["ru"]["real_multitoken_samples"]==2
    assert r["en"]["numbers_changed_samples"]==1
    print("PASS: 9 critical-token checks, text fixtures only; not handwriting accuracy")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--corpus");p.add_argument("--predictions");p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:print(json.dumps(audit(load(a.corpus),load(a.predictions)),ensure_ascii=False,indent=2))
