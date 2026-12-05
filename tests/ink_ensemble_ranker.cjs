// Experimental label-free feature extraction and pairwise candidate reranking.
// The reference is used only in training/scoring, never in propose().
const norm=s=>typeof s==='string'?(s.normalize('NFC').toLowerCase().match(/[\p{L}]+|\p{N}+/gu)||[]).join(' '):'';
function edit(a,b){a=Array.from(a);b=Array.from(b);let p=Array.from({length:b.length+1},(_,i)=>i);for(let i=0;i<a.length;i++){const q=[i+1];for(let j=0;j<b.length;j++)q.push(Math.min(p[j+1]+1,q[j]+1,p[j]+Number(a[i]!==b[j])));p=q}return p[b.length]}
function candidates(base,raster){
 const primary=base?.error?'':norm(base?.prediction);
 if(!primary)return [{word:'',x:Array(10).fill(0)}];
 const views=[base,...['denseGeometry','localWritingArea'].map(k=>base?.variants?.[k])].filter(v=>v&&!v.error&&norm(v.prediction));
 const ranked=views.map(v=>[...new Set([norm(v.prediction),...(Array.isArray(v.candidates)?v.candidates.slice(0,5).map(norm):[])].filter(Boolean))].slice(0,5));
 const ras=Object.values(raster).filter(v=>Number.isFinite(v?.confidence)&&v.confidence>=0&&v.confidence<=1&&norm(v.prediction)).map(v=>({word:norm(v.prediction),confidence:v.confidence}));
 const pool=[...new Set([primary,...ranked.flat(),...ras.map(v=>v.word)])];
 return pool.map(word=>{
  const rr=ranked.map(v=>v.includes(word)?1/(v.indexOf(word)+1):0),rv=ras.filter(v=>v.word===word),d=Math.max(1,Array.from(primary).length,Array.from(word).length);
  // All raster views jointly get one normalized family feature, not six votes.
  const x=[Number(word===primary),rr[0],rr.reduce((a,b)=>a+b,0)/ranked.length,Math.max(...rr),views.filter(v=>norm(v.prediction)===word).length/views.length,rv.length/Math.max(1,ras.length),rv.reduce((a,v)=>a+v.confidence,0)/Math.max(1,ras.length),rv.length?Math.max(...rv.map(v=>v.confidence)):0,1-edit(primary,word)/d,1-Math.abs(Array.from(primary).length-Array.from(word).length)/d];
  return {word,x};
 });
}
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
function fit(rows){
 const w=Array(10).fill(0);
 // Give each source row equal weight regardless of its candidate count.
 for(let epoch=0;epoch<100;epoch++){
  const g=w.map(v=>-.06*v);let n=0;
  for(const r of rows){
   const good=r.c.find(v=>v.word===r.truth),bad=r.c.filter(v=>v.word!==r.truth);
   if(!good||!bad.length)continue;n++;
   for(const b of bad){const d=good.x.map((v,i)=>v-b.x[i]),p=1/(1+Math.exp(Math.max(-40,Math.min(40,dot(w,d)))));
    d.forEach((v,i)=>g[i]+=v*p/bad.length);}
  }
  if(!n)break;
  // regularization normalized separately from data gradient
  w.forEach((v,i)=>w[i]=v+.35*(g[i]+.06*v)/n-.35*.06*v);
 }
 return w;
}
function propose(r,w){
 const base=r.c[0],rank=r.c.map(c=>({word:c.word,s:dot(w,c.x)})).sort((a,b)=>b.s-a.s);
 const top=rank[0],margin=top.s-dot(w,base.x);
 return {base:base.word,word:top.word,margin};
}
function result(rows,proposals,threshold){
 let correct=0,fixed=0,harmed=0,changed=0,ce=0,cc=0,we=0,wc=0,covered=0;
 for(let i=0;i<rows.length;i++){
  const r=rows[i],p=proposals[i],b=p.base,t=r.truth;
  const z=b&&p.margin>threshold?p.word:b;
  correct+=Number(z===t);fixed+=Number(b!==t&&z===t);harmed+=Number(b===t&&z!==t);changed+=Number(z!==b);ce+=edit(z,t);cc+=Array.from(t).length;
  // This corpus is single-word only. Reject other units at load time.
  const zw=z?z.split(' '):[];we+=z===t?0:zw.length&&zw.includes(t)?zw.length-1:Math.max(1,zw.length);wc++;
  covered+=Number(r.c.some(c=>c.word===t));
 }
 return {samples:rows.length,correct,accuracy:correct/rows.length,fixed,harmed,changed,cer:ce/cc,wer:we/wc,oracleCandidateCoverage:covered/rows.length};
}
const thresholds=[.05,.15,.3,.5,.75,1,1.5,2,Infinity];
function choose(rows,pred){
 const base=result(rows,pred,Infinity);
 const good=thresholds.map(t=>({t,s:result(rows,pred,t)})).filter(({s})=>s.fixed>=2&&s.harmed*3<=s.fixed&&s.correct>base.correct&&s.cer<=base.cer);
 good.sort((a,b)=>b.s.correct-a.s.correct||a.s.harmed-b.s.harmed||a.s.cer-b.s.cer||b.t-a.t);
 return good[0]?.t??Infinity;
}
const group=(r,field)=>field==='writer'?r.writer:r.truth;
function evaluate(rows,field){
 const groups=[...new Set(rows.map(r=>group(r,field)))].sort(),pred=[],truth=[],folds=[];
 if(groups.length<5)throw Error('Insufficient independent groups');
 for(const g of groups){
  const train=rows.filter(r=>group(r,field)!==g),test=rows.filter(r=>group(r,field)===g),inner=[],ip=[];
  // Nested group-out calibration: no outer group used for learning or thresholds.
  for(const v of groups.filter(v=>v!==g)){
   const a=train.filter(r=>group(r,field)!==v),b=train.filter(r=>group(r,field)===v),w=fit(a);
   inner.push(...b);ip.push(...b.map(r=>propose(r,w)));
  }
  const threshold=choose(inner,ip),w=fit(train),p=test.map(r=>propose(r,w));
  folds.push({group:g,threshold:Number.isFinite(threshold)?threshold:'baseline',baseline:result(test,p,Infinity),reranked:result(test,p,threshold)});
  truth.push(...test);pred.push(...p.map(v=>v.margin>threshold?v:{...v,word:v.base,margin:0}));
 }
 return {field,groups:groups.length,baseline:result(truth,pred,Infinity),reranked:result(truth,pred,0),folds};
}
function selftest(){
 const ok=(x,m)=>{if(!x)throw Error(m)};
 const a={prediction:'рама',candidates:['рама','мама'],variants:{denseGeometry:{prediction:'мама'},localWritingArea:{prediction:'мама'}}},r={one:{prediction:'мама',confidence:.9},two:{prediction:'мама',confidence:.8}};
 const c=candidates(a,r),r2=candidates(a,{...r,three:r.one,four:r.two});
 ok(c[0].word==='рама','baseline preserved');
 ok(c.find(x=>x.word==='мама').x.every((v,i)=>Math.abs(v-r2.find(x=>x.word==='мама').x[i])<1e-9),'raster duplication invariant');
 ok(candidates({error:'timeout',prediction:'мама'},r)[0].word==='','missing baseline');
 ok(candidates(a,{x:{prediction:'фейк',confidence:NaN}}).every(x=>x.word!=='фейк'),'invalid confidence');
 const rows=Array.from({length:10},(_,i)=>({writer:'w'+i%5,truth:'мама',c}));
 const w=fit(rows);ok(propose(rows[0],w).word==='мама','learned ranking');
 ok(w.every(Number.isFinite),'finite weights');
 const p=rows.map(r=>propose(r,w));ok(Number.isFinite(choose(rows,p)),'positive correction selected');
 ok(result(rows,p,0).fixed===10,'corrections');
 ok(result(rows,p,Infinity).correct===0,'baseline');
 ok(choose(rows.map(r=>({...r,truth:'рама'})),p)===Infinity,'harm guard');
 ok(result([{truth:'мама',c}], [{base:'рама',word:'мама',margin:1}],0).cer===0,'CER');
 ok(evaluate(rows,'writer').reranked.correct===10,'nested writer folds');
 ok(edit('ёж','еж')===1,'Unicode edit');
 return 13;
}

if(require.main===module){
 const fs=require('node:fs');
 if(process.argv[2]==='--selftest'){console.log('PASS',selftest());process.exit(0)}
 if(process.argv.length!==6)throw Error('Usage: corpus baseline parseq output');
 const read=p=>fs.readFileSync(p,'utf8').trim().split(/\r?\n/).map(JSON.parse);
 const corpus=read(process.argv[2]),base=new Map();
 for(const r of read(process.argv[3])){if(base.has(r.id))throw Error('Duplicate prediction ID');base.set(r.id,r)}
 const maps=JSON.parse(fs.readFileSync(process.argv[4],'utf8')).predictions;
 if(!maps||Object.keys(maps).length!==6)throw Error('Expected six raster views');
 const ids=new Set(),rows=corpus.map(r=>{
  if(ids.has(r.id)||r.kind!=='human'||(r.language||'ru')!=='ru'||!norm(r.text)||norm(r.text).includes(' ')||!r.writer_id||!base.has(r.id)||Object.values(maps).some(m=>!Object.hasOwn(m,r.id)))throw Error('Invalid or missing paired record '+r.id);
  ids.add(r.id);return {id:r.id,writer:r.writer_id,truth:norm(r.text),c:candidates(base.get(r.id),Object.fromEntries(Object.entries(maps).map(([k,m])=>[k,m[r.id]])))};
 });
 const report={scope:'Exploratory nested cross-validation on previously inspected nine-word corpus; not fresh external validation. Separate writer and word holdouts. No deployment.',writer:evaluate(rows,'writer'),word:evaluate(rows,'word')};
 fs.writeFileSync(process.argv[5],JSON.stringify(report,null,2));console.log(JSON.stringify({scope:report.scope,writer:{baseline:report.writer.baseline,reranked:report.writer.reranked},word:{baseline:report.word.baseline,reranked:report.word.reranked}}));
}
