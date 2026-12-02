/* Test personalized retrieval on genuine pen trajectories.
 * Calibrate abstention thresholds on validation records, never on test records.
 * This is a closed collection of verified exemplars, not an unrestricted OCR model.
 */
'use strict';
const {descriptor,rank}=require('./ink_exemplar.cjs');
function hash(s){let h=2166136261;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619)}return h>>>0}
function prepare(rows){
 const seen=new Set(),out=[];
 for(const row of rows){
  if(row.kind!=='human'||row.sample_unit==='isolated_character')continue;
  const word=String(row.text).normalize('NFC').trim().toLowerCase();
  if(!/^[\p{L}\p{M}]+(?:['’-][\p{L}\p{M}]+)*$/u.test(word))continue;
  const features=descriptor(row.strokes);
  if(!features)continue;
  const key=JSON.stringify(features.points.map(p=>p.map(x=>Math.round(x*10000))));
  if(seen.has(key))continue;seen.add(key);
  out.push({id:row.id,word,writer:row.writer_id,features});
 }
 return out;
}
function partition(rows,byWriter=false){
 const ids=[...new Set(rows.map(r=>byWriter?r.writer:r.id))].sort((a,b)=>hash('exemplar-v1:'+a)-hash('exemplar-v1:'+b)||a.localeCompare(b));
 if(ids.length<5)throw Error('Insufficient independent split groups');
 const n=Math.max(1,Math.floor(ids.length*.2));
 const validation=new Set(ids.slice(0,n)),test=new Set(ids.slice(n,n*2));
 const key=r=>byWriter?r.writer:r.id;
 return {train:rows.filter(r=>!validation.has(key(r))&&!test.has(key(r))),
  validation:rows.filter(r=>validation.has(key(r))),test:rows.filter(r=>test.has(key(r)))};
}
function ranked(rows,train){
 const known=new Set(train.map(x=>x.word));
 return rows.map(row=>{
  const items=rank(row.features,train);
  return {known:known.has(row.word),correct:items[0]?.word===row.word,
   distance:items[0]?.distance??Infinity,margin:items.length>=2?items[1].distance-items[0].distance:-Infinity};
 });
}
function evaluate(rows,threshold,margin){
 let accepted=0,correct=0,known=0,knownCorrect=0,unknown=0,unknownAccepted=0;
 for(const row of rows){
  known+=Number(row.known);unknown+=Number(!row.known);
  knownCorrect+=Number(row.known&&row.correct);
  if(row.distance<=threshold&&row.margin>=margin){accepted++;correct+=Number(row.correct);unknownAccepted+=Number(!row.known)}
 }
 return {samples:rows.length,known,unknown,known_top1_correct:knownCorrect,accepted,correct,
  incorrect:accepted-correct,unknown_accepted:unknownAccepted,coverage:accepted/Math.max(1,rows.length),
  precision:accepted?correct/accepted:null,unknown_rejection:unknown?(unknown-unknownAccepted)/unknown:null};
}
function calibrate(rows){
 // Conservative validation-only threshold selection, abstain if not enough evidence.
 let best={threshold:-1,margin:0,validation:evaluate(rows,-1,0)};
 for(const threshold of [.003,.005,.008,.012,.018,.025,.04,.06])for(const margin of [.0005,.001,.002,.004,.008]){
  const m=evaluate(rows,threshold,margin);
  if(m.accepted>=3&&m.precision>=.95&&m.unknown_accepted===0&&m.correct>best.validation.correct)best={threshold,margin,validation:m};
 }
 return best;
}
function benchmark(source,byWriter=false){
 const prepared=prepare(source),parts=partition(prepared,byWriter);
 if(!parts.train.length||!parts.validation.length||!parts.test.length)throw Error('Empty partition');
 const valid=ranked(parts.validation,parts.train),test=ranked(parts.test,parts.train),chosen=calibrate(valid);
 const report={scope:'Experimental exemplar retrieval; known-word only; not ML Kit or neural OCR',
  raw:source.length,usable:prepared.length,unique_words:new Set(prepared.map(r=>r.word)).size,
  writers:new Set(prepared.map(r=>r.writer)).size,split:byWriter?'writer-disjoint':'record-disjoint only',
  training:parts.train.length,training_words:new Set(parts.train.map(r=>r.word)).size,
  calibration:chosen,test:evaluate(test,chosen.threshold,chosen.margin)};
 return report;
}
if(require.main===module){
 const fs=require('node:fs');
 const source=fs.readFileSync(process.argv[2],'utf8').trim().split('\n').map(JSON.parse);
 console.log(JSON.stringify(benchmark(source,process.argv.includes('--writer-disjoint')),null,2));
}
module.exports={prepare,partition,ranked,evaluate,calibrate,benchmark};
