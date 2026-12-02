/* CPU-only research: train a tiny open-vocabulary CTC neural model on real ink.
 * JavaScript implementation makes the learning experiment runnable without Android,
 * network packages or a GPU. It is NOT a replacement for ML Kit.
 * Split entire reference words, not only individual records. Never ship research-only weights.
 */
'use strict';
const {descriptor}=require('./ink_exemplar.cjs');
const ALPHABET='abcdefghijklmnopqrstuvwxyz',C=27,T=80,H=32,D=27,NEG=-1e30;
const SEED=41927;
function hash(s){let h=2166136261;for(let i=0;i<s.length;i++)h=Math.imul(h^s.charCodeAt(i),16777619);return h>>>0}
function rng(seed){let s=seed>>>0;return ()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296}}
function logadd(a,b){if(a<=NEG/2)return b;if(b<=NEG/2)return a;return Math.max(a,b)+Math.log1p(Math.exp(-Math.abs(a-b)))}
function edit(a,b){let p=Array.from({length:b.length+1},(_,i)=>i);for(let i=1;i<=a.length;i++){let q=[i];for(let j=1;j<=b.length;j++)q.push(Math.min(p[j]+1,q[j-1]+1,p[j-1]+(a[i-1]!==b[j-1])));p=q}return p[b.length]}
function features(strokes){
 const d=descriptor(strokes,T);if(!d)return null;
 const x=new Float64Array(T*D);
 const aspect=Math.max(-4,Math.min(4,d.aspect)),heightScale=Math.max(1,Math.exp(aspect));
 for(let t=0;t<T;t++){
  let k=t*D;
  for(const delta of [-5,-2,0,2,5]){
   const p=d.points[Math.max(0,Math.min(T-1,t+delta))];
   x[k++]=p[0];x[k++]=Math.min(1,p[1]*heightScale);
   x[k++]=p[2];x[k++]=p[3];x[k++]=p[4];
  }
  x[k++]=aspect/4;x[k]=t/(T-1);
 }
 return x;
}
function prepare(rows){
 const out=[],seen=new Set();
 for(const r of rows){
  if(r.kind!=='human'||r.language!=='en')continue;
  const word=String(r.text).normalize('NFC').trim().toLowerCase();
  if(!/^[a-z]{1,20}$/.test(word))continue;
  const x=features(r.strokes);if(!x)continue;
  const key=Array.from(x,v=>Math.round(v*10000)).join(',');
  if(seen.has(key))continue;seen.add(key);
  out.push({id:r.id,word,writer:r.writer_id,x,labels:Array.from(word,c=>ALPHABET.indexOf(c)+1)});
 }
 return out;
}
function split(rows){
 const vocab=[...new Set(rows.map(r=>r.word))].sort((a,b)=>hash('tiny-ctc-v1:'+a)-hash('tiny-ctc-v1:'+b)||a.localeCompare(b));
 if(vocab.length<15)throw Error('Insufficient distinct words');
 const n=Math.max(3,Math.floor(vocab.length*.2)),val=new Set(vocab.slice(0,n)),test=new Set(vocab.slice(n,n*2));
 return {train:rows.filter(r=>!val.has(r.word)&&!test.has(r.word)),validation:rows.filter(r=>val.has(r.word)),test:rows.filter(r=>test.has(r.word))};
}
// CTC loss and derivative with respect to logits; supports repeated letters,
// empty targets, and different sequence lengths in the standalone regression test.
function ctc(logp,labels,steps=T,classes=C){
 const states=[0];for(const k of labels){if(!Number.isInteger(k)||k<=0||k>=classes)throw Error('Bad label');states.push(k,0)}
 const S=states.length,alpha=new Float64Array(steps*S),beta=new Float64Array(steps*S);
 alpha.fill(NEG);beta.fill(NEG);alpha[0]=logp[0];if(S>1)alpha[1]=logp[states[1]];
 for(let t=1;t<steps;t++)for(let s=0;s<S;s++){
  const prev=(t-1)*S,k=states[s];let a=alpha[prev+s];
  if(s)a=logadd(a,alpha[prev+s-1]);
  if(s>=2&&k&&k!==states[s-2])a=logadd(a,alpha[prev+s-2]);
  alpha[t*S+s]=a+logp[t*classes+k];
 }
 const last=(steps-1)*S;
 const z=S===1?alpha[last]:logadd(alpha[last+S-1],alpha[last+S-2]);
 if(!Number.isFinite(z)||z<NEG/2)throw Error('Infeasible CTC target');
 beta[last+S-1]=0;if(S>1)beta[last+S-2]=0;
 for(let t=steps-2;t>=0;t--)for(let s=0;s<S;s++){
  const next=(t+1)*S,p=(t+1)*classes;
  let b=beta[next+s]+logp[p+states[s]];
  if(s+1<S)b=logadd(b,beta[next+s+1]+logp[p+states[s+1]]);
  if(s+2<S&&states[s+2]&&states[s+2]!==states[s])b=logadd(b,beta[next+s+2]+logp[p+states[s+2]]);
  beta[t*S+s]=b;
 }
 const grad=Float64Array.from(logp,Math.exp);
 for(let t=0;t<steps;t++)for(let s=0;s<S;s++){
  const posterior=Math.exp(alpha[t*S+s]+beta[t*S+s]-z);
  grad[t*classes+states[s]]-=posterior;
 }
 return {loss:-z,grad};
}
function model(){
 const rand=rng(SEED),w1=Float64Array.from({length:H*D},()=> (rand()-.5)*Math.sqrt(12/D)),b1=new Float64Array(H);
 const w2=Float64Array.from({length:C*H},()=> (rand()-.5)*Math.sqrt(12/H)),b2=new Float64Array(C);
 b2[0]=1.2;
 return [w1,b1,w2,b2];
}
function forward(params,x){
 const [w1,b1,w2,b2]=params,h=new Float64Array(T*H),lp=new Float64Array(T*C);
 for(let t=0;t<T;t++){
  const xo=t*D,ho=t*H,po=t*C;
  for(let k=0;k<H;k++){let z=b1[k],o=k*D;for(let j=0;j<D;j++)z+=w1[o+j]*x[xo+j];h[ho+k]=Math.max(0,z)}
  let max=-Infinity;
  for(let c=0;c<C;c++){let z=b2[c],o=c*H;for(let k=0;k<H;k++)z+=w2[o+k]*h[ho+k];lp[po+c]=z;max=Math.max(max,z)}
  let sum=0;for(let c=0;c<C;c++)sum+=Math.exp(lp[po+c]-max);
  const norm=max+Math.log(sum);for(let c=0;c<C;c++)lp[po+c]-=norm;
 }
 return {h,lp};
}
function backward(params,row,g,warmup=0){
 const f=forward(params,row.x),r=ctc(f.lp,row.labels),[, ,w2]=params,[g1,gb1,g2,gb2]=g;
 const dh=new Float64Array(H),weight=1/Math.max(1,row.labels.length);
 for(let t=0;t<T;t++){
  const ho=t*H,po=t*C,xo=t*D;dh.fill(0);
  for(let c=0;c<C;c++){
   // During warmup, weak proportional character positions prevent an all-blank
   // collapse. They are only a training aid, never used to decode test records.
   const where=(t+.5)*row.labels.length/T,frac=where-Math.floor(where);
   const target=Math.abs(frac-.5)<.30?row.labels[Math.min(row.labels.length-1,Math.floor(where))]:0;
   const auxiliary=Math.exp(f.lp[po+c])-Number(c===target);
   const v=(1-warmup)*r.grad[po+c]*weight+warmup*auxiliary/T*3;gb2[c]+=v;const o=c*H;
   for(let k=0;k<H;k++){g2[o+k]+=v*f.h[ho+k];dh[k]+=v*w2[o+k]}
  }
  for(let k=0;k<H;k++){
   if(f.h[ho+k]<=0)continue;const v=dh[k];gb1[k]+=v;const o=k*D;
   for(let j=0;j<D;j++)g1[o+j]+=v*row.x[xo+j];
  }
 }
 return r.loss*weight;
}
function greedy(lp,blankPenalty=0){
 let out='',previous=-1;
 for(let t=0;t<T;t++){let k=0,best=lp[t*C]-blankPenalty;for(let c=1;c<C;c++)if(lp[t*C+c]>best){best=lp[t*C+c];k=c}if(k&&k!==previous)out+=ALPHABET[k-1];previous=k}
 return out;
}
function beam(lp,blankPenalty=0,steps=T,alphabet=ALPHABET,width=8){
 const classes=alphabet.length+1;
 let beams=new Map([['',[0,NEG]]]);
 for(let t=0;t<steps;t++){
  const frame=Array.from(lp.slice(t*classes,(t+1)*classes));
  const symbols=Array.from({length:classes-1},(_,i)=>i+1).sort((a,b)=>frame[b]-frame[a]||a-b).slice(0,8);
  const next=new Map();
  function add(text,blank,p){if(p<NEG/2)return;const pair=next.get(text)||[NEG,NEG];pair[blank?0:1]=logadd(pair[blank?0:1],p);next.set(text,pair)}
  for(const [text,[pb,pn]] of beams){
   const sum=logadd(pb,pn);add(text,true,sum+frame[0]-blankPenalty);
   for(const k of symbols){const c=alphabet[k-1];if(text.endsWith(c)){add(text,false,pn+frame[k]);add(text+c,false,pb+frame[k])}
    else add(text+c,false,sum+frame[k])}
  }
  beams=new Map([...next].sort((a,b)=>logadd(...b[1])-logadd(...a[1])||a[0].localeCompare(b[0])).slice(0,width));
 }
 return [...beams.keys()][0]||'';
}
function evaluate(params,rows,decoder={mode:'greedy',penalty:0}){
 let exact=0,errors=0,characters=0,empty=0;
 for(const row of rows){const lp=forward(params,row.x).lp,p=decoder.mode==='beam'?beam(lp,decoder.penalty):greedy(lp,decoder.penalty);exact+=Number(p===row.word);errors+=edit(row.word,p);characters+=row.word.length;empty+=Number(!p)}
 return {samples:rows.length,correct:exact,accuracy:exact/rows.length,cer:errors/characters,character_errors:errors,reference_characters:characters,empty};
}
function selectDecoder(params,rows){
 const configs=[{mode:'greedy',penalty:0},{mode:'greedy',penalty:.75},{mode:'greedy',penalty:1.5},{mode:'greedy',penalty:2.25},{mode:'beam',penalty:0},{mode:'beam',penalty:1},{mode:'beam',penalty:2}];
 let chosen=null;
 for(const config of configs){
  const val=evaluate(params,rows,config);
  if(!chosen||val.cer<chosen.val.cer||(val.cer===chosen.val.cer&&val.correct>chosen.val.correct))chosen={config,val};
 }
 return chosen;
}
function train(source,epochs=20){
 const rows=prepare(source),parts=split(rows),random=rng(SEED+1),params=model();
 if(!parts.train.length||!parts.validation.length||!parts.test.length)throw Error('Empty partition');
 const trainWords=new Set(parts.train.map(r=>r.word));
 if(parts.test.some(r=>trainWords.has(r.word))||parts.validation.some(r=>trainWords.has(r.word)))throw Error('Word leakage');
 const first=evaluate(params,parts.test),mom=params.map(p=>new Float64Array(p.length)),vel=params.map(p=>new Float64Array(p.length));
 let step=0,best=params.map(p=>p.slice()),initial=selectDecoder(params,parts.validation),bestScore=initial.val,bestDecoder=initial.config,bestEpoch=0,history=[];
 for(let epoch=1;epoch<=epochs;epoch++){
  const order=parts.train.slice();
  for(let i=order.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
  let loss=0;
  for(let i=0;i<order.length;i+=12){
   const batch=order.slice(i,i+12),g=params.map(p=>new Float64Array(p.length));
   for(const row of batch)loss+=backward(params,row,g,epoch<=8?.85*(1-(epoch-1)/8):0);
   let norm=0;for(const gg of g)for(const v of gg)norm+=(v/batch.length)**2;
   const scale=Math.min(1,5/(Math.sqrt(norm)||1))/batch.length;
   step++;const fix1=1-.9**step,fix2=1-.999**step,lr=.003*(1-.5*(epoch-1)/epochs);
   for(let k=0;k<params.length;k++)for(let j=0;j<params[k].length;j++){
    const v=g[k][j]*scale;mom[k][j]=.9*mom[k][j]+.1*v;vel[k][j]=.999*vel[k][j]+.001*v*v;
    params[k][j]-=lr*(mom[k][j]/fix1)/(Math.sqrt(vel[k][j]/fix2)+1e-8);
   }
  }
  if(!Number.isFinite(loss))throw Error('Nonfinite training loss');
  // Compare blank bias/beam settings only on validation, every fourth epoch.
  if(epoch%4===0||epoch===1||epoch===epochs){const selected=selectDecoder(params,parts.validation),val=selected.val;
   history.push({epoch,loss:loss/order.length,validation_cer:val.cer,validation_correct:val.correct,decoder:selected.config});
   if(val.cer<bestScore.cer||(val.cer===bestScore.cer&&val.correct>bestScore.correct)){best=params.map(p=>p.slice());bestScore=val;bestDecoder=selected.config;bestEpoch=epoch}}

 }
 const trainChars=new Set(parts.train.flatMap(r=>Array.from(r.word)));
 return {scope:'Real English ink, one-writer research; all test words held out; not production ML Kit',
  architecture:'wider temporal MLP + CTC warmup, validation-selected lexicon-free greedy/beam',raw:source.length,usable:rows.length,parameters:params.reduce((s,p)=>s+p.length,0),
  train_samples:parts.train.length,train_words:trainWords.size,validation_samples:parts.validation.length,
  validation_words:new Set(parts.validation.map(r=>r.word)).size,test_samples:parts.test.length,test_words:new Set(parts.test.map(r=>r.word)).size,
  writers:new Set(rows.map(r=>r.writer)).size,unseen_test_letters:[...new Set(parts.test.flatMap(r=>Array.from(r.word)))].filter(c=>!trainChars.has(c)).sort(),
  epochs,best_epoch:bestEpoch,initial_test:first,final_test:evaluate(best,parts.test,bestDecoder),train:evaluate(best,parts.train,bestDecoder),validation:bestScore,decoder:bestDecoder,history};
}
function selftest(){
 const a=require('node:assert/strict');
 // Exhaustive CTC probability: blank/a alphabet, three frames, target "aa".
 const p=Float64Array.from([.2,.8,.7,.3,.1,.9],Math.log);
 const r=ctc(p,[1,1],3,2);
 a.ok(Math.abs(r.loss+Math.log(.8*.7*.9))<1e-10);
 for(let t=0;t<3;t++)a.ok(Math.abs(r.grad[t*2]+r.grad[t*2+1])<1e-10);
 const logits=[.3,-.1,.2,.6,-.2,.4],logsoft=xs=>Float64Array.from(xs,(v,i)=>{let j=i-i%2;return v-Math.log(Math.exp(xs[j])+Math.exp(xs[j+1]))});
 const q=ctc(logsoft(logits),[1],3,2);
 for(let i=0;i<logits.length;i++){const u=logits.slice(),v=logits.slice();u[i]+=1e-5;v[i]-=1e-5;
  const numeric=(ctc(logsoft(u),[1],3,2).loss-ctc(logsoft(v),[1],3,2).loss)/2e-5;
  a.ok(Math.abs(numeric-q.grad[i])<1e-7)}
 a.equal(beam(p,0,3,'a',8),'aa');
 a.equal(beam(Float64Array.from([.9,.05,.05],Math.log),0,1,'ab',8),'');
 a.equal(edit('hello','helo'),1);a.equal(edit('','ink'),3);
 a.equal(model().reduce((s,p)=>s+p.length,0),H*D+H+C*H+C);
 console.log('PASS: 15 CTC probability, finite-difference gradient and metric checks');
}
if(require.main===module){
 if(process.argv.includes('--selftest'))selftest();
 else{const fs=require('node:fs');const rows=fs.readFileSync(process.argv[2],'utf8').trim().split('\n').map(JSON.parse);console.log(JSON.stringify(train(rows,Number(process.argv[3]||20)),null,2))}
}
module.exports={train,selftest,ctc,prepare,split};
