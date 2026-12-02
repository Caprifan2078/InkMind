"""A repeated nine-word pilot must never qualify as broad vocabulary evaluation."""
import argparse
import collections
import hashlib
import json
from ink_benchmark import load, words, prediction_words

def match_flags(ref,pred):
    if ref==pred:return [True]*len(ref)
    if not pred:return [False]*len(ref)
    # Minimum edit alignment, deterministic diagonal-first ties.
    n,m=len(ref),len(pred)
    if (n+1)*(m+1)>4000000:raise ValueError("Split exceptionally long reference lines")
    prev=list(range(m+1))
    trace=[bytearray([2])*(m+1)]
    for i,x in enumerate(ref,1):
        curr=[i];row=bytearray([1])
        for j,y in enumerate(pred,1):
            values=(prev[j-1]+(x!=y),prev[j]+1,curr[j-1]+1)
            k=min(range(3),key=values.__getitem__)
            curr.append(values[k]);row.append(k)
        trace.append(row);prev=curr
    flags=[False]*n
    i,j=n,m
    while i or j:
        k=trace[i][j]
        if i and j and k==0:
            flags[i-1]=ref[i-1]==pred[j-1];i-=1;j-=1
        elif i and (not j or k==1):i-=1
        else:j-=1
    return flags

def trace_hash(row):
    # Translation/time origin are not meaningful sample identity; stroke order is.
    strokes=row["strokes"];p=strokes[0][0]
    canonical=[[[round(x-p[0],3),round(y-p[1],3),t-p[2]] for x,y,t in stroke] for stroke in strokes]
    return hashlib.sha256(json.dumps(canonical,separators=(",",":")).encode()).hexdigest()

def audit(rows,predictions=None,minimum_words=100000,minimum_types=10000,minimum_writers=50):
    report={}
    for lang in ("ru","en"):
        counts=collections.Counter();correct=collections.Counter();styles=collections.Counter()
        writers=set();seen=set();duplicates=0;samples=0
        for key,row in rows.items():
            if row.get("language","ru")!=lang or row["kind"]!="human" or row.get("sample_unit")=="isolated_character":continue
            digest=trace_hash(row)
            if digest in seen:duplicates+=1;continue
            seen.add(digest);samples+=1
            ref=words(row["text"],lang);counts.update(ref)
            writers.add(row["writer_id"]);styles[row["style"]]+=len(ref)
            if predictions is not None:
                p=predictions.get(key,{})
                pred=prediction_words(p["prediction"]) if "prediction" in p and "error" not in p else []
                for word,hit in zip(ref,match_flags(ref,pred)):
                    if hit:correct[word]+=1
        total=sum(counts.values())
        r=dict(real_samples=samples,duplicate_samples_excluded=duplicates,real_words=total,
            unique_word_types=len(counts),writers=len(writers),style_words=dict(styles),
            top10_word_share=sum(n for _,n in counts.most_common(10))/max(1,total),
            diversity_target_met=total>=minimum_words and len(counts)>=minimum_types and len(writers)>=minimum_writers)
        if predictions is not None:
            r.update(word_accuracy=sum(correct.values())/total if total else None,
                macro_word_type_accuracy=sum(correct[w]/n for w,n in counts.items())/len(counts) if counts else None,
                word_types_recognized_at_least_once=sum(correct[w]>0 for w in counts),
                word_types_never_recognized=sum(correct[w]==0 for w in counts))
        report[lang]=r
    return report

def selftest():
    assert match_flags(["a","b","a"],["a","a"])==[True,False,True]
    assert match_flags(["а","б"],["а","в","б"])==[True,True]
    assert match_flags(["а","б"],["а","в"])==[True,False]
    assert match_flags(["a"],[])==[False]
    def row(text,x,kind="human"):
        return dict(text=text,language="ru",kind=kind,style="unknown",writer_id="writer",
            strokes=[[[0,0,0],[x,2,10]]])
    rows={"1":row("дом",1),"2":row("дом",2),"3":row("лес",3),
          "copy":row("лес",3),"synthetic":row("мир",4,"synthetic")}
    result=audit(rows,{"1":{"prediction":"дом"},"2":{"prediction":"дом"},"3":{"prediction":"лис"}})["ru"]
    assert result["real_words"]==3 and result["unique_word_types"]==2
    assert result["duplicate_samples_excluded"]==1 and result["word_accuracy"]==2/3
    assert result["macro_word_type_accuracy"]==.5 and result["word_types_never_recognized"]==1
    assert not result["diversity_target_met"]
    print("PASS: vocabulary diversity and duplicate exclusion (metric fixtures, not handwriting accuracy)")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--corpus");p.add_argument("--predictions");p.add_argument("--selftest",action="store_true")
    args=p.parse_args()
    if args.selftest:selftest()
    else:print(json.dumps(audit(load(args.corpus),load(args.predictions) if args.predictions else None),ensure_ascii=False,indent=2))
