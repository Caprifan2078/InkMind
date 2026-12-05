"""A repeated nine-word pilot must never qualify as broad vocabulary evaluation."""
import argparse
import collections
import json
from ink_benchmark import load, words, prediction_words
from ink_training_integrity import deduplicate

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

def audit(rows,predictions=None,minimum_words=100000,minimum_types=10000,minimum_writers=50):
    report={}
    for lang in ("ru","en"):
        counts=collections.Counter();correct=collections.Counter();styles=collections.Counter()
        writers=set()
        eligible=[dict(row,id=key) for key,row in rows.items()
                  if row.get("language","ru")==lang and row["kind"]=="human"
                  and row.get("sample_unit")!="isolated_character"]
        clean,integrity=deduplicate(eligible)
        for row in clean:
            key=row["id"]
            ref=words(row["text"],lang);counts.update(ref)
            writers.add(row["writer_id"]);styles[row["style"]]+=len(ref)
            if predictions is not None:
                p=predictions.get(key,{})
                pred=prediction_words(p["prediction"]) if "prediction" in p and "error" not in p else []
                for word,hit in zip(ref,match_flags(ref,pred)):
                    if hit:correct[word]+=1
        total=sum(counts.values())
        r=dict(real_samples=len(clean),duplicate_samples_excluded=integrity['duplicate_copies'],
            ambiguous_samples_excluded=integrity['ambiguous_records'],geometry_integrity=integrity,real_words=total,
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
    changed_time=dict(rows["1"],strokes=[[[100,100,30],[101,102,90]]])
    conflict=dict(rows["3"],text="мир")
    extra=dict(rows,retimed=changed_time,conflict=conflict)
    r=audit(extra)["ru"]
    assert r["real_samples"]==2 and r["real_words"]==2
    assert r["duplicate_samples_excluded"]==1 and r["ambiguous_samples_excluded"]==3
    assert r["geometry_integrity"]["input"]==6
    assert audit(dict(reversed(list(extra.items()))))==audit(extra)
    cross_writer=dict(rows["1"],writer_id="another")
    r=audit({"a":rows["1"],"b":cross_writer})["ru"]
    assert r["writers"]==0 and r["real_samples"]==0 and r["ambiguous_samples_excluded"]==2
    print("PASS: vocabulary diversity and duplicate exclusion (metric fixtures, not handwriting accuracy)")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--corpus");p.add_argument("--predictions");p.add_argument("--selftest",action="store_true")
    args=p.parse_args()
    if args.selftest:selftest()
    else:print(json.dumps(audit(load(args.corpus),load(args.predictions) if args.predictions else None),ensure_ascii=False,indent=2))
