/* Candidate-constrained personal matching, research only.
 * Train templates on separate recordings of each writer. Tune a fixed rule
 * grid on separate validation writers, then freeze before test evaluation.
 * A suggested word must occur among actual ML Kit candidates; no generation.
 */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {loadCore,split}=require('./ink_personal_real_audit.cjs');
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const RULES=[
 {id:'baseline',max:0,margin:0,support:0},
 {id:'strict',max:.008,margin:.004,support:2},
 {id:'moderate',max:.018,margin:.004,support:2},
 {id:'wide',max:.025,margin:.002,support:2},
 {id:'double-pass',max:.025,margin:.001,support:2,passes:2},
 {id:'single-template',max:.012,margin:.004,support:1}
];
function candidates(record,label){
 const variants=record?.variants||{},sources=[record,variants.denseGeometry,variants.localWritingArea],counts=new Map();
 for(const p of sources){
  if(!p||p.error||typeof p.prediction!=='string')continue;
  const list=[p.prediction,...(Array.isArray(p.candidates)?p.candidates.slice(0,5):[])];
  const seen=new Set(list.map(label).filter(Boolean));
  for(const key of seen)counts.set(key,(counts.get(key)||0)+1);
 }
 return counts;
}
function prepare(core,row,profile,record){
 const label=s=>core.wordLabel(s,'ru'),truth=label(row.text),base=record&&!record.error?label(record.prediction):null;
 const options=candidates(record,label),q=core.compactFeatures(core.descriptor(row.strokes));
 let best=null,margin=-Infinity,support=0;
 if(q&&profile.items.length){
  const ranked=core.rank(q,profile.items);
  if(ranked.length>=2){
   best=ranked[0];
   margin=ranked[1].distance-best.distance;
   support=profile.items.filter(x=>x.word===best.word).length;
  }
 }
 return {truth,base,options,best,margin,support};
}
function propose(q,rule){
 if(rule.id==='baseline'||!q.best||!q.base||q.best.word===q.base||!q.options.has(q.best.word))return q.base;
 if(q.support<rule.support||q.best.distance>rule.max||q.margin<rule.margin||q.options.get(q.best.word)<(rule.passes||1))return q.base;
 return q.best.word;
}
function measure(rows,rule){
 const out={samples:rows.length,correct:0,baselineCorrect:0,changed:0,fixed:0,harmed:0,candidateOracle:0};
 for(const q of rows){const a=q.base===q.truth,b=propose(q,rule)===q.truth;
  out.baselineCorrect+=Number(a);out.correct+=Number(b);out.changed+=Number(propose(q,rule)!==q.base);
  out.fixed+=Number(!a&&b);out.harmed+=Number(a&&!b);out.candidateOracle+=Number(q.options.has(q.truth));
 }
 return {...out,accuracy:rows.length?out.correct/rows.length:null,baselineAccuracy:rows.length?out.baselineCorrect/rows.length:null};
}
function evaluate(core,rows,preds){
 const byWriter=new Map(),label=x=>core.wordLabel(x.text,'ru');
 for(const r of rows){if(!byWriter.has(r.writer_id))byWriter.set(r.writer_id,[]);byWriter.get(r.writer_id).push(r)}
 const writers=[...byWriter.keys()].sort((a,b)=>hash('personal-candidate-v1:'+a).localeCompare(hash('personal-candidate-v1:'+b)));
 if(writers.length<5)throw Error('Insufficient writers');
 const validationWriters=new Set(writers.slice(0,Math.max(1,Math.floor(writers.length/3))));
 const prepared={validation:{known:[],unknown:[]},test:{known:[],unknown:[]}},profiles=[];
 for(const writer of writers){
  const {train,known,unknown}=split(byWriter.get(writer),label);
  const feature=r=>{const f=core.compactFeatures(core.descriptor(r.strokes));return f?JSON.stringify(f):null};
  const held=new Set([...known,...unknown].map(feature).filter(Boolean));
  const usable=train.filter(r=>!held.has(feature(r)));
  const profile=core.learnPersonal(null,usable,'ru').profile;
  const group=validationWriters.has(writer)?'validation':'test';
  profiles.push({writer,group,training:usable.length,templates:profile.items.length,known:known.length,unknown:unknown.length});
  for(const [name,queries] of [['known',known],['unknown',unknown]])for(const row of queries)prepared[group][name].push(prepare(core,row,profile,preds.get(row.id)));
 }
 const val=[...prepared.validation.known,...prepared.validation.unknown];
 const validation=RULES.map(rule=>({rule:rule.id,metrics:measure(val,rule)}));
 const qualified=validation.filter(x=>x.metrics.fixed>=1&&x.metrics.harmed===0).sort((a,b)=>b.metrics.fixed-a.metrics.fixed||a.metrics.changed-b.metrics.changed);
 const rule=RULES.find(r=>r.id===qualified[0]?.rule)||RULES[0];
 return {scope:'Exploratory nine-word corpus, per-writer train-only templates, global rule chosen on disjoint validation writers, candidate-only hypothetical changes; not deployment',
  validationWriters:validationWriters.size,testWriters:writers.length-validationWriters.size,profiles,validation,selectedRule:rule.id,
  testKnown:measure(prepared.test.known,rule),testUnknown:measure(prepared.test.unknown,rule),testTotal:measure([...prepared.test.known,...prepared.test.unknown],rule)};
}
function selftest(){
 const label=x=>typeof x==='string'?x.toLowerCase():null;
 const opts=candidates({prediction:'A',candidates:['A','B','B'],variants:{denseGeometry:{prediction:'B'},localWritingArea:{error:'timeout'}}},label);
 assert.equal(opts.get('a'),1);assert.equal(opts.get('b'),2);
 const q={base:'a',truth:'b',options:opts,best:{word:'b',distance:.006},margin:.005,support:2};
 assert.equal(propose(q,RULES[1]),'b');assert.equal(propose(q,RULES[0]),'a');
 assert.equal(propose({...q,options:new Map()},RULES[1]),'a');
 assert.equal(propose({...q,support:1},RULES[1]),'a');
 assert.equal(propose({...q,base:null},RULES[1]),null);
 assert.equal(propose({...q,margin:0},RULES[1]),'a');
 assert.equal(propose({...q,best:{word:'b',distance:.1}},RULES[1]),'a');
 const m=measure([q,{...q,truth:'a'}],RULES[1]);assert.equal(m.fixed,1);assert.equal(m.harmed,1);assert.equal(m.correct,1);
 console.log('PASS: candidate membership, support, ambiguity, abstention and fix/harm denominators');
}
if(process.argv.includes('--selftest'))selftest();
else{
 const [corpus,predictions,output]=process.argv.slice(2);if(!output)throw Error('Missing input/output');
 const read=p=>fs.readFileSync(p,'utf8').trim().split(/\r?\n/).filter(Boolean).map(JSON.parse);
 const core=loadCore(fs.readFileSync('app/src/main/assets/index.html','utf8'));
 const report=evaluate(core,read(corpus),new Map(read(predictions).map(r=>[r.id,r])));
 fs.writeFileSync(output,JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}
