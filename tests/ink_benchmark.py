import argparse
import collections
import json
import math
import re
import unicodedata

def words(s, lang="ru"):
    if lang not in ("ru","en"): raise ValueError("Unsupported benchmark language")
    return prediction_words(s)

def prediction_words(s):
    # Keep Latin and other unexpected tokens: do not silently forgive hallucinated words.
    return re.findall(r"[^\W\d_]+|\d+", unicodedata.normalize("NFC", s).lower())

def align(a,b):
    # Return substitutions, deletions, insertions; deterministic tie-break.
    if a==b: return (0,0,0)
    prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        cur=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            if x==y:
                cur.append(prev[j-1])
            else:
                d,s,k,l=prev[j-1]
                e,t,m,n=prev[j]
                f,u,p,q=cur[-1]
                cur.append(min((d+1,s+1,k,l),(e+1,t,m+1,n),(f+1,u,p,q+1)))
        prev=cur
    return prev[-1][1:]

def load(path):
    rows={}
    with open(path,encoding="utf-8") as f:
        for line in f:
            r=json.loads(line)
            assert isinstance(r["id"],str) and r["id"] and r["id"] not in rows, "Duplicate or invalid ID"
            rows[r["id"]]=r
    return rows

def validate(rows):
    for r in rows.values():
        assert r["kind"] in ("human","augmented","synthetic")
        assert r["style"] in ("neat","ordinary","messy","fast","unknown")
        assert r.get("language","ru") in ("ru","en"), "Unsupported language"
        assert words(r["text"],r.get("language","ru")), "Missing reference"
        assert isinstance(r["writer_id"],str) and r["writer_id"]
        assert isinstance(r["source"],str) and r["source"]
        assert isinstance(r["license"],str) and r["license"]
        assert all(math.isfinite(r[k]) and r[k]>0 for k in ("width","height"))
        assert r["strokes"] and all(r["strokes"])
        last=-1
        for stroke in r["strokes"]:
            for x,y,t in stroke:
                assert all(math.isfinite(v) for v in (x,y,t)) and isinstance(t,int) and t>=last and t>=0
                last=t
    return sum(len(words(r["text"],r.get("language","ru"))) for r in rows.values())

def score(rows, predictions):
    assert not (predictions.keys()-rows.keys()), "Unknown prediction IDs"
    groups=collections.defaultdict(collections.Counter)
    for k,r in rows.items():
        lang=r.get("language","ru")
        ref=words(r["text"],lang)
        p=predictions.get(k)
        chars=" ".join(ref)
        c=collections.Counter(reference_words=len(ref),full_reference_characters=len(chars))
        if p is None or "error" in p:
            c["unprocessed_words"]=len(ref)
            c["unprocessed_characters"]=len(chars)
            c["missing_records" if p is None else "engine_error_records"]=1
        else:
            assert isinstance(p["prediction"],str)
            pred=prediction_words(p["prediction"])
            s,d,i=align(ref,pred)
            c.update(processed_words=len(ref),substitutions=s,deletions=d,insertions=i,correct=len(ref)-s-d)
            c["ms"]=p.get("ms",0)
            cs,cd,ci=align(chars," ".join(pred))
            c["character_errors"]=cs+cd+ci
            c["reference_characters"]=len(chars)
        keys=["all",r["kind"],r["kind"]+"/"+r["style"],"language/"+lang,"language/"+lang+"/"+r["kind"]+"/"+r["style"]]
        if r.get("source_revision") and len(ref)==1:
            keys.extend(["word/"+ref[0],"writer/"+r["writer_id"]])
        for group in keys:
            groups[group].update(c)
    return {k:dict(c,coverage=c["processed_words"]/c["reference_words"],full_corpus_wer=(c["substitutions"]+c["deletions"]+c["insertions"]+c["unprocessed_words"])/c["reference_words"],not_recognized_words=c["substitutions"]+c["deletions"]+c["unprocessed_words"],incorrect_words=c["substitutions"]+c["deletions"],wer=(c["substitutions"]+c["deletions"]+c["insertions"])/c["processed_words"] if c["processed_words"] else None,cer=c["character_errors"]/c["reference_characters"] if c["reference_characters"] else None,full_corpus_cer=(c["character_errors"]+c["unprocessed_characters"])/c["full_reference_characters"] if c["full_reference_characters"] else None) for k,c in groups.items()}

def diagnostics(rows,predictions):
    """Exact sample and oracle candidate coverage, not automatic accuracy.
    Every variant is scored on the same unique source records.
    """
    modes={"baseline"}
    for p in predictions.values():
        modes.update(p.get("variants",{}))
    report={}
    for mode in sorted(modes):
        c=collections.Counter()
        for k,r in rows.items():
            ref=words(r["text"],r.get("language","ru"))
            if not ref: continue
            c["samples"]+=1
            russian=r.get("language","ru")=="ru"
            c["ru_samples"]+=russian
            base=predictions.get(k,{})
            p=base if mode=="baseline" else base.get("variants",{}).get(mode,{})
            if "prediction" not in p or "error" in p:
                c["unprocessed_samples"]+=1
                continue
            c["processed_samples"]+=1
            actual=prediction_words(p["prediction"])
            c["exact_top1"]+=actual==ref
            if russian:
                c["exact_yo_optional"]+=[w.replace("ё","е") for w in actual]==[w.replace("ё","е") for w in ref]
            candidates=p.get("candidates")
            valid_candidates=[x for x in candidates if isinstance(x,str) and x.strip()] if isinstance(candidates,list) else []
            if valid_candidates:
                c["candidate_lists_available"]+=1
            ranked=[actual]
            for x in valid_candidates:
                candidate=prediction_words(x)
                if candidate and candidate not in ranked:
                    ranked.append(candidate)
                if len(ranked)==5: break
            c["exact_top5_oracle"]+=ref in ranked
            c["ms"]+=p.get("ms",0)
        if c["samples"]:
            report[mode]=dict(c,exact_top1_rate=c["exact_top1"]/c["samples"],
              exact_top5_oracle_rate=c["exact_top5_oracle"]/c["samples"],
              candidate_list_coverage=c["candidate_lists_available"]/c["samples"],
              exact_yo_optional_rate=c["exact_yo_optional"]/c["ru_samples"] if c["ru_samples"] else None,
              scope="Top5 includes the primary prediction and up to four additional distinct candidates; missing lists give a lower bound, not automatic accuracy. Ё-optional includes all Russian samples, including failures.")
    return report

def paired_recognition(rows,predictions):
    """Fixed diagnostic only: same human IDs, no label-based candidate selection.
    Separately measure rank fusion and oracle coverage. No automatic deployment.
    """
    modes=("denseGeometry","localWritingArea")
    out={}
    for mode in modes:
        c=collections.Counter()
        for key,row in rows.items():
            if row["kind"]!="human":
                continue
            c["human_samples"]+=1
            base=predictions.get(key,{})
            alt=base.get("variants",{}).get(mode,{})
            if any("error" in p or not isinstance(p.get("prediction"),str) for p in (base,alt)):
                c["missing_pairs"]+=1
                continue
            ref=tuple(words(row["text"],row.get("language","ru")))
            a=tuple(prediction_words(base["prediction"]))
            b=tuple(prediction_words(alt["prediction"]))
            c["paired_samples"]+=1
            c["baseline_correct"]+=a==ref
            c["alternate_correct"]+=b==ref
            c["alternate_fixed"]+=a!=ref and b==ref
            c["alternate_harmed"]+=a==ref and b!=ref
            scores={}
            for p in (base,alt):
                seen=set()
                for text in p.get("candidates",[p["prediction"]])[:5]:
                    candidate=tuple(prediction_words(text))
                    if not candidate or candidate in seen:
                        continue
                    seen.add(candidate)
                    scores[candidate]=scores.get(candidate,0)+1/len(seen)
            # Dict insertion order is deterministic; baseline wins exact ties.
            fusion=max(scores,key=scores.get) if scores else ()
            c["fusion_correct"]+=fusion==ref
            c["fusion_fixed"]+=fusion==ref and a!=ref
            c["fusion_harmed"]+=fusion!=ref and a==ref
            c["candidate_union_oracle"]+=ref in scores
        n=c["paired_samples"]
        if n:
            out[mode]=dict(c,baseline_rate=c["baseline_correct"]/n,
                alternate_rate=c["alternate_correct"]/n,fusion_rate=c["fusion_correct"]/n,
                union_oracle_rate=c["candidate_union_oracle"]/n,
                scope="Exploratory paired human rows, not unseen-writer validation; oracle is NOT automatic accuracy.")
    return out

def selftest():
    assert align(["а","б"],["а","в"])==(1,0,0)
    assert align(["а","б"],["а"])==(0,1,0)
    assert align(["а"],["а","б"])==(0,0,1)
    assert words("Ёж, ТЕСТ!") == ["ёж","тест"]
    rows={str(i):{"text":"мама мыла раму","kind":"human","style":"messy"} for i in range(33333)}
    rows["last"]={"text":"дом","kind":"human","style":"messy"}
    preds={k:{"prediction":r["text"]} for k,r in rows.items()}
    preds["0"]={"prediction":"мама мыла"}
    del preds["1"]
    result=score(rows,preds)["all"]
    assert result["reference_words"]==100000 and result["deletions"]==1 and result["unprocessed_words"]==3 and result["correct"]==99996
    assert result["not_recognized_words"]==4 and result["coverage"]==0.99997
    tiny={"x":{"text":"мама","kind":"human","style":"messy"}}
    extra=score(tiny,{"x":{"prediction":"мама extra 123"}})["all"]
    assert extra["insertions"]==2 and extra["wer"]==2 and extra["character_errors"]==10
    empty=score(tiny,{})["all"]
    assert empty["wer"] is None and empty["coverage"]==0 and empty["full_corpus_wer"]==1
    assert score(tiny,{"x":{"error":"timeout"}})["all"]["engine_error_records"]==1
    assert score(tiny,{"x":{"prediction":""}})["all"]["deletions"]==1
    en={"e":{"text":"Hello world","language":"en","kind":"human","style":"messy"}}
    eng=score(en,{"e":{"prediction":"Hello мир"}})["language/en"]
    assert eng["reference_words"]==2 and eng["substitutions"]==1 and eng["wer"]==0.5
    assert words("English 2026", "en")==["english","2026"]
    d=diagnostics(tiny,{"x":{"prediction":"рама","candidates":["рама","мама"],"variants":{"gap60":{"prediction":"мама","candidates":["мама"]}}}})
    assert d["baseline"]["exact_top1"]==0 and d["baseline"]["exact_top5_oracle"]==1
    assert d["gap60"]["exact_top1"]==1
    assert diagnostics(tiny,{})["baseline"]["unprocessed_samples"]==1
    assert diagnostics(tiny,{"x":{"prediction":"мама"}})["baseline"]["candidate_list_coverage"]==0
    assert d["baseline"]["candidate_list_coverage"]==1
    paired=paired_recognition(tiny,{"x":{"prediction":"рама","candidates":["рама","мама"],"variants":{"denseGeometry":{"prediction":"мама","candidates":["мама","рама"]}}}})["denseGeometry"]
    assert paired["paired_samples"]==1 and paired["alternate_fixed"]==1 and paired["candidate_union_oracle"]==1
    assert paired["fusion_correct"]==0 and paired["baseline_correct"]==0  # ties preserve baseline
    missing={"a":dict(tiny["x"],text="ёж"),"b":dict(tiny["x"],text="ёж"),"c":dict(tiny["x"],text="hello",language="en")}
    predictions={"a":{"prediction":"ёж","candidates":[]},"c":{"prediction":"hello","candidates":["hello"]}}
    complete=score(missing,predictions)["all"]
    assert complete["cer"]==0 and complete["full_corpus_cer"]==2/9
    audit=diagnostics(missing,predictions)["baseline"]
    assert audit["exact_top5_oracle_rate"]==audit["exact_top1_rate"]==2/3
    assert audit["exact_yo_optional_rate"]==.5 and audit["candidate_list_coverage"]==1/3
    assert score(tiny,{})["all"]["full_corpus_cer"]==1
    assert diagnostics(tiny,{"x":{"prediction":"мама","candidates":["рама"]}})["baseline"]["exact_top5_oracle_rate"]==1
    assert diagnostics(tiny,{"x":{"prediction":"рама","candidates":["рама","рама","рама","рама","мама"]}})["baseline"]["exact_top5_oracle_rate"]==1
    assert diagnostics(tiny,{"x":{"prediction":"рама","candidates":["рама",None,123,"мама"]}})["baseline"]["exact_top5_oracle_rate"]==1
    assert diagnostics(tiny,{"x":{"prediction":"рама","candidates":["раз","два","три","четыре","мама"]}})["baseline"]["exact_top5_oracle_rate"]==0
    assert paired_recognition(tiny,{})=={}
    assert paired_recognition({"x":dict(tiny["x"],kind="synthetic")},{"x":{"prediction":"мама","variants":{"denseGeometry":{"prediction":"мама"}}}})=={}
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--corpus")
    p.add_argument("--predictions")
    p.add_argument("--expected",type=int,default=100000)
    a=p.parse_args()
    if a.selftest: selftest()
    else:
        rows=load(a.corpus)
        assert validate(rows)==a.expected, "Wrong corpus word count"
        if a.predictions:
            preds=load(a.predictions)
            result=score(rows,preds)
            result["diagnostics"]=diagnostics(rows,preds)
            result["paired_diagnostics"]=paired_recognition(rows,preds)
            print(json.dumps(result,ensure_ascii=False,indent=2))
        else: print("Corpus validated:",a.expected)
