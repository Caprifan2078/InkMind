// Research-only decision fusion. Labels are used for validation and scoring,
// never for constructing candidates or selecting a result for a test sample.
const norm=s=>typeof s==='string'?(s.normalize('NFC').toLowerCase().match(/[\p{L}]+|\p{N}+/gu)||[]).join(' '):'';
const variants=['denseGeometry','localWritingArea'];
function features(base,raster){
 const primary=norm(base?.prediction);
 const alternatives=variants.map(k=>norm(base?.variants?.[k]?.prediction)).filter(Boolean);
 const ranked=new Set((Array.isArray(base?.candidates)?base.candidates.slice(0,5):[]).map(norm).filter(Boolean));
 const votes=new Map();
 for(const r of Object.values(raster||{})){
  const s=norm(r?.prediction);
  if(!s||!Number.isFinite(r?.confidence)||r.confidence<0||r.confidence>1)continue;
  const prev=votes.get(s)||{n:0,sum:0};prev.n++;prev.sum+=r.confidence;votes.set(s,prev);
 }
 const sorted=[...votes.entries()].sort((a,b)=>b[1].n-a[1].n);
 const top=sorted[0], rasterWord=top&&(!sorted[1]||top[1].n>sorted[1][1].n)?top[0]:'';
 return {primary,alternatives,ranked,rasterWord,rasterVotes:rasterWord?top[1].n:0,rasterConfidence:rasterWord?top[1].sum/top[1].n:0};
}
const policies=[{name:'baseline',pick:f=>f.primary}];
for(const n of [2,3,4,5,6])for(const threshold of [.75,.85,.95])for(const requireRank of [false,true]){
 policies.push({name:'cross-family-'+n+'-'+threshold+'-'+requireRank,pick:f=>{
  if(!f.primary||!f.rasterWord||f.rasterWord===f.primary||f.rasterVotes<n||f.rasterConfidence<threshold)return f.primary;
  // Raster augmentations are correlated: count them only as one family.
  // Require a genuine alternative ML Kit view to agree, not a second raster vote.
  if(!f.alternatives.includes(f.rasterWord)||(requireRank&&!f.ranked.has(f.rasterWord)))return f.primary;
  return f.rasterWord;
 }});
}
policies.push({name:'digital-ink-consensus',pick:f=>f.primary&&f.alternatives.length===2&&f.alternatives[0]===f.alternatives[1]&&f.ranked.has(f.alternatives[0])?f.alternatives[0]:f.primary});
function distance(a,b){let p=Array.from({length:b.length+1},(_,i)=>i);for(let i=0;i<a.length;i++){let q=[i+1];for(let j=0;j<b.length;j++)q.push(Math.min(p[j+1]+1,q[j]+1,p[j]+Number(a[i]!==b[j])));p=q}return p[b.length]}
function score(rows,policy){
 let correct=0,fixed=0,harmed=0,changed=0,ce=0,cc=0,we=0,wc=0,missing=0;
 for(const r of rows){const p=policy.pick(r.f),b=r.f.primary,t=r.truth;
  correct+=Number(p===t);fixed+=Number(b!==t&&p===t);harmed+=Number(b===t&&p!==t);changed+=Number(p!==b);missing+=Number(!b);
  const tc=Array.from(t),pc=Array.from(p),tw=t.split(' '),pw=p?p.split(' '):[];
  ce+=distance(tc,pc);cc+=tc.length;we+=distance(tw,pw);wc+=tw.length;
 }
 return {samples:rows.length,correct,accuracy:correct/rows.length,fixed,harmed,changed,missingBaseline:missing,cer:ce/cc,wer:we/wc};
}
function select(validation){
 const base=score(validation,policies[0]);
 // Prespecified safety guard: minimum two fixes, no more than one harm per three fixes.
 const eligible=policies.slice(1).map(p=>({p,s:score(validation,p)})).filter(({s})=>s.fixed>=2&&3*s.harmed<=s.fixed&&s.correct>base.correct&&s.cer<=base.cer);
 eligible.sort((a,b)=>b.s.correct-a.s.correct||a.s.harmed-b.s.harmed||a.s.cer-b.s.cer||a.s.changed-b.s.changed||a.p.name.localeCompare(b.p.name));
 return eligible[0]?.p||policies[0];
}
function hash(s){let h=2166136261;for(const c of s){h=Math.imul(h^c.codePointAt(0),16777619)}return h>>>0}
function split(rows,field){
 const group=r=>field==='writer'?r.writer:r.truth;
 const groups=[...new Set(rows.map(group))].sort((a,b)=>hash('ensemble-v1:'+field+':'+a)-hash('ensemble-v1:'+field+':'+b)||a.localeCompare(b));
 if(groups.length<5)throw Error('Insufficient independent groups: '+field);
 const held=new Set(groups.slice(0,Math.floor(groups.length/3)));
 return [rows.filter(r=>held.has(group(r))),rows.filter(r=>!held.has(group(r)))];
}
function evaluate(rows,field){
 const [validation,test]=split(rows,field),policy=select(validation);
 const oracle=test.filter(r=>[r.f.primary,...r.f.alternatives,r.f.rasterWord,...r.f.ranked].includes(r.truth)).length;
 return {field,validationGroups:new Set(validation.map(r=>field==='writer'?r.writer:r.truth)).size,testGroups:new Set(test.map(r=>field==='writer'?r.writer:r.truth)).size,selected:policy.name,validation:score(validation,policy),baseline:score(test,policies[0]),ensemble:score(test,policy),oracleCandidateCoverage:oracle/test.length,testIds:test.map(r=>r.id)};
}
function prepare(corpus,baseline,parseq){
 const maps=parseq.predictions;
 if(!maps||Object.keys(maps).length!==6)throw Error('Expected six pinned raster variants');
 const seen=new Set(),rows=[];
 for(const r of corpus){if(r.kind!=='human'||(r.language||'ru')!=='ru')continue;
  if(seen.has(r.id)||!norm(r.text)||!r.writer_id)throw Error('Invalid corpus');seen.add(r.id);
  if(!baseline.has(r.id)||Object.values(maps).some(m=>!Object.hasOwn(m,r.id)))throw Error('Missing paired record '+r.id);
  const raw=baseline.get(r.id),raster=Object.fromEntries(Object.entries(maps).map(([k,m])=>[k,m[r.id]]));
  rows.push({id:r.id,writer:r.writer_id,truth:norm(r.text),f:features(raw?.error?{}:raw,raster)});
 }
 if(!rows.length)throw Error('Empty paired corpus');
 return rows;
}
function selftest(){
 const ok=(x,m)=>{if(!x)throw Error(m)};
 const raster=Object.fromEntries(Array.from({length:6},(_,i)=>['r'+i,{prediction:'мама',confidence:.9}]));
 const f=features({prediction:'рама',candidates:['рама','мама'],variants:{denseGeometry:{prediction:'мама'},localWritingArea:{prediction:'рама'}}},raster);
 const weak=features({prediction:'рама',variants:{denseGeometry:{prediction:'рама'}}},raster);
 const good=features({prediction:'мама'},raster);
 const p=policies.find(x=>x.name==='cross-family-3-0.85-true');
 ok(p.pick(f)==='мама','cross-family correction');
 ok(p.pick(weak)==='рама','raster cannot outvote digital family alone');
 ok(p.pick(good)==='мама','agreement unchanged');
 ok(!features({prediction:'рама'},{a:{prediction:'мама',confidence:.9},b:{prediction:'рама',confidence:.9}}).rasterWord,'tie rejected');
 ok(p.pick({...f,rasterConfidence:.1})==='рама','low confidence');
 ok(p.pick({...f,primary:''})==='','missing baseline preserved');
 const rows=[{truth:'мама',f},{truth:'мама',f},{truth:'рама',f}];
 ok(select(rows).name==='baseline','harm guard');
 ok(select(rows.slice(0,2)).name!=='baseline','two fixes accepted');
 const scores=score(rows,p);
 ok(scores.correct===2&&scores.fixed===2&&scores.harmed===1,'paired counts');
 const groups=Array.from({length:10},(_,i)=>({id:String(i),writer:'w'+i%5,truth:'word'+i%5,f}));
 for(const field of ['writer','word']){
  const [a,b]=split(groups,field),key=r=>field==='writer'?r.writer:r.truth;
  ok(a.length&&b.length&&!a.some(x=>b.some(y=>key(x)===key(y))),'independent partition '+field);
 }
 ok(distance(['а','б'],['а','в'])===1,'edit distance');
 ok(norm('ЁЖ, Test 123')==='ёж test 123','normalization');
 return 13;
}

if(require.main===module){
 const fs=require('node:fs');
 if(process.argv[2]==='--selftest'){console.log('PASS',selftest());process.exit(0)}
 if(process.argv.length!==6)throw Error('Usage: corpus.jsonl baseline.jsonl parseq.json output.json');
 const read=p=>fs.readFileSync(p,'utf8').trim().split(/\r?\n/).map(JSON.parse);
 const corpus=read(process.argv[2]),base=new Map();
 for(const r of read(process.argv[3])){if(base.has(r.id))throw Error('Duplicate prediction ID');base.set(r.id,r)}
 const rows=prepare(corpus,base,JSON.parse(fs.readFileSync(process.argv[4],'utf8')));
 const report={scope:'Research only. Separate author and word holdouts, not joint holdout. Oracle is not achievable automatic accuracy. Pretrained model training overlap unknown.',samples:rows.length,policies:policies.length,writer:evaluate(rows,'writer'),word:evaluate(rows,'word')};
 fs.writeFileSync(process.argv[5],JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}
