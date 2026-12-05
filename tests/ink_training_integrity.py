"""Training-set integrity: identical recorded geometry must not cross splits.

No target text, timing, style or writer metadata enters the geometry fingerprint.
Duplicate geometry associated with multiple authors or different labels is
quarantined. Repeated copies with the same author/label count only once.
"""
import collections
import hashlib
import json
import unicodedata


def geometry_key(row):
    strokes=row["strokes"]
    origin=strokes[0][0]
    points=[[[round(float(p[0])-origin[0],3) or 0.0,round(float(p[1])-origin[1],3) or 0.0]
             for p in stroke] for stroke in strokes]
    return hashlib.sha256(json.dumps(points,separators=(",",":")).encode()).hexdigest()


def normalized_label(row):
    return " ".join(unicodedata.normalize("NFC",row["text"]).casefold().split())


def deduplicate(rows):
    groups=collections.defaultdict(list)
    for row in rows:
        groups[geometry_key(row)].append(row)
    result=[]
    report=dict(input=len(rows),duplicate_copies=0,ambiguous_records=0,ambiguous_groups=0)
    for group in groups.values():
        identity={(r["writer_id"],normalized_label(r)) for r in group}
        if len(identity)>1:
            report["ambiguous_records"]+=len(group)
            report["ambiguous_groups"]+=1
            continue
        result.append(min(group,key=lambda r:r["id"]))
        report["duplicate_copies"]+=len(group)-1
    result.sort(key=lambda r:r["id"])
    report["retained"]=len(result)
    assert report["input"]==report["retained"]+report["duplicate_copies"]+report["ambiguous_records"]
    return result,report


def selftest():
    def row(id,writer,text,x=0,t=0):
        return dict(id=id,writer_id=writer,text=text,strokes=[[[x,0,t],[x+10,20,t+3]]])
    a=row("a","w1","слово")
    b=row("b","w1","СЛОВО",30,10)
    assert geometry_key(a)==geometry_key(b)
    rows,report=deduplicate([b,a])
    assert [r["id"] for r in rows]==["a"] and report["duplicate_copies"]==1
    rows,report=deduplicate([a,row("c","w2","слово")])
    assert not rows and report["ambiguous_records"]==2
    rows,report=deduplicate([a,row("c","w1","другое")])
    assert not rows and report["ambiguous_groups"]==1
    c=dict(a,id="c",strokes=[[[0,0,0]],[[10,20,3]]])
    assert geometry_key(a)!=geometry_key(c)
    assert deduplicate([a,c])[1]["retained"]==2
    # Negative zero must not create a different hash at the same precision.
    for i in range(1,1001):
        d=i/10000000
        left=dict(a,id="left",strokes=[[[0,0,0],[-d,20,3]]])
        right=dict(a,id="right",strokes=[[[100,100,0],[100+d,120,3]]])
        assert geometry_key(left)==geometry_key(right)
        assert deduplicate([left,right])[1]["duplicate_copies"]==1
        assert deduplicate([left,dict(right,writer_id="w2")])[1]["ambiguous_records"]==2
    print("PASS: training geometry duplicate and conflict isolation")


if __name__=="__main__":
    selftest()
