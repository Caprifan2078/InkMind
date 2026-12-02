"""Lexicon-free CTC prefix beam search. No reference words are used."""
import math

NEG=-float("inf")

def logadd(a,b):
    if a==NEG:return b
    if b==NEG:return a
    return max(a,b)+math.log1p(math.exp(-abs(a-b)))

def greedy(log_probs,alphabet):
    previous=-1;result=[]
    for frame in log_probs:
        k=max(range(len(frame)),key=frame.__getitem__)
        if k and k!=previous:result.append(alphabet[k-1])
        previous=k
    return "".join(result)

def prefix_beam(log_probs,alphabet,width=8,symbols=12):
    if not 1<=width<=32:raise ValueError("Invalid beam width")
    # prefix -> (paths ending with blank, paths ending with nonblank)
    beams={(): (0.,NEG)}
    for frame in log_probs:
        if len(frame)!=len(alphabet)+1:raise ValueError("Wrong number of logits")
        choices=sorted(range(1,len(frame)),key=frame.__getitem__,reverse=True)[:symbols]
        next_beams={}
        def add(prefix,blank,score):
            if score==NEG:return
            pb,pn=next_beams.get(prefix,(NEG,NEG))
            next_beams[prefix]=(logadd(pb,score),pn) if blank else (pb,logadd(pn,score))
        for prefix,(pb,pn) in beams.items():
            total=logadd(pb,pn)
            add(prefix,True,total+frame[0])
            for k in choices:
                if prefix and k==prefix[-1]:
                    add(prefix,False,pn+frame[k])
                    add(prefix+(k,),False,pb+frame[k])
                else:add(prefix+(k,),False,total+frame[k])
        beams=dict(sorted(next_beams.items(),key=lambda kv:(-logadd(*kv[1]),kv[0]))[:width])
        if not beams:return ""
    best=min(beams,key=lambda p:(-logadd(*beams[p]),p))
    return "".join(alphabet[k-1] for k in best)

def selftest():
    from itertools import product
    from collections import defaultdict
    alphabet="ab"
    def logs(rows):return [[math.log(p) if p else NEG for p in row] for row in rows]
    def exhaustive(rows):
        totals=defaultdict(float)
        for seq in product(range(len(alphabet)+1),repeat=len(rows)):
            p=1.;out=[];last=-1
            for k,frame in zip(seq,rows):
                p*=frame[k]
                if k and k!=last:out.append(alphabet[k-1])
                last=k
            totals["".join(out)]+=p
        return min(totals,key=lambda k:(-totals[k],tuple(alphabet.index(c)+1 for c in k)))
    cases=[
        [[.01,.98,.01],[.98,.01,.01],[.01,.98,.01]],
        [[.40,.59,.01],[.40,.59,.01],[.40,.01,.59]],
        [[.45,.40,.15],[.4,.4,.2],[.4,.2,.4]],
        [[.9,.05,.05]],
        [[.2,.1,.7],[.3,.6,.1],[.7,.1,.2],[.2,.1,.7]],
    ]
    for rows in cases:assert prefix_beam(logs(rows),alphabet,width=32)==exhaustive(rows)
    assert greedy(logs(cases[0]),alphabet)=="aa"
    assert prefix_beam(logs(cases[0]),alphabet)=="aa"
    assert prefix_beam([],"ab")==""
    print("PASS: 8 CTC decoder assertions, including exhaustive path probability checks")

if __name__=="__main__":selftest()
