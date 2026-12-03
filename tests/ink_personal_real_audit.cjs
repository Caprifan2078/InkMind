/* Independent real-trajectory audit of the actual app's personal matcher.
 * Fixed within-author splits; calibration sees training examples only.
 * Known and unknown vocabulary reported separately; abstention is not success.
 * All output is aggregate. This is a repeated small nine-word pilot.
 */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
function loadCore(source){
 const a=source.indexOf('// BEGIN PERSONAL INK CORE'),b=source.indexOf('// END PERSONAL INK CORE',a);
 if(a<0||b<=a)throw Error('Missing production matcher');
 return Function(source.slice(a,b)+';return InkExemplarCore')();
}
const digest=s=>crypto.createHash('sha256').update(s).digest('hex');
const ordered=(rows,salt)=>rows.slice().sort((a,b)=>digest(salt+':'+a.id).localeCompare(digest(salt+':'+b.id)));
function split(rows,label){
 const groups=new Map();
 for(const r of rows){const key=label(r);if(!key)continue;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(r)}
 const words=[...groups.keys()].sort((a,b)=>digest('personal-unknown-v1:'+a).localeCompare(digest('personal-unknown-v1:'+b)));
 const unseen=new Set(words.slice(0,Math.max(1,Math.floor(words.length/5))));
 const train=[],known=[],unknown=[];
 for(const w of words){
  const rs=ordered(groups.get(w),'personal-repeat-v1');
  if(unseen.has(w)){unknown.push(...rs);continue}
  if(rs.length>=3){known.push(rs[0]);train.push(...rs.slice(1))}
  else train.push(...rs);
 }
 assert.equal(new Set([...train,...known,...unknown].map(r=>r.id)).size,train.length+known.length+unknown.length);
 assert.ok(unknown.every(r=>!train.some(x=>label(x)===label(r))));
 assert.ok(known.every(r=>train.some(x=>label(x)===label(r))));
 return {train,known,unknown};
}
function evaluate(core,rows,predictions){
 const byWriter=new Map();
 for(const r of rows){if(!byWriter.has(r.writer_id))byWriter.set(r.writer_id,[]);byWriter.get(r.writer_id).push(r)}
 const totals={writers:byWriter.size,calibratedWriters:0,training:0,trainingAccepted:0,known:{samples:0,accepted:0,correct:0,wrong:0,baselineCorrect:0,hypotheticalCorrect:0,fixed:0,harmed:0},unknown:{samples:0,accepted:0,correct:0,wrong:0,baselineCorrect:0,hypotheticalCorrect:0,fixed:0,harmed:0}};
 const reports=[];
 for(const [writer,rs] of [...byWriter].sort((a,b)=>a[0].localeCompare(b[0]))){
  const label=r=>core.wordLabel(r.text,'ru');
  const {train,known,unknown}=split(rs,label);
  // Exclude compact-feature duplicates as well as exact trace duplicates already
  // removed globally by the Python integrity pass. No held-out shape is fitted.
  const key=r=>{const f=core.compactFeatures(core.descriptor(r.strokes));return f?JSON.stringify(f):null};
  const held=new Set([...known,...unknown].map(key).filter(Boolean));
  const usable=train.filter(r=>!held.has(key(r)));
  const learned=core.learnPersonal(null,usable,'ru'),profile=learned.profile;
  totals.training+=usable.length;totals.trainingAccepted+=learned.added;totals.calibratedWriters+=Number(learned.calibrated);
  const local={writer,training:usable.length,excludedFeatureDuplicates:train.length-usable.length,acceptedTraining:learned.added,calibrated:learned.calibrated};
  for(const [name,queries] of [['known',known],['unknown',unknown]]){
   const counts={samples:0,accepted:0,correct:0,wrong:0,baselineCorrect:0,hypotheticalCorrect:0,fixed:0,harmed:0};
   for(const r of queries){
    const base=predictions.get(r.id),truth=label(r);
    const before=!!base&&!base.error&&core.wordLabel(base.prediction,'ru')===truth;
    const hint=core.personalHintValidated(profile,r.strokes,'ru');
    const correct=!!hint&&hint.word===truth,after=hint?correct:before;
    counts.samples++;counts.accepted+=Number(!!hint);counts.correct+=Number(correct);counts.wrong+=Number(!!hint&&!correct);
    counts.baselineCorrect+=Number(before);counts.hypotheticalCorrect+=Number(after);counts.fixed+=Number(!before&&after);counts.harmed+=Number(before&&!after);
   }
   for(const k of Object.keys(counts))totals[name][k]+=counts[k];
   local[name]=counts;
  }
  reports.push(local);
 }
 for(const name of ['known','unknown']){
  const g=totals[name];
  g.coverage=g.samples?g.accepted/g.samples:null;
  g.acceptedPrecision=g.accepted?g.correct/g.accepted:null;
  g.baselineAccuracy=g.samples?g.baselineCorrect/g.samples:null;
  g.hypotheticalAccuracy=g.samples?g.hypotheticalCorrect/g.samples:null;
 }
 return {scope:'Exploratory writer-personalized template retrieval, disjoint recorded samples and unseen lexical classes; repeated limited public Russian corpus. Hypothetical replacement only; no automatic use in app.',totals,writers:reports};
}
function selftest(){
 const rows=Array.from({length:30},(_,i)=>({id:String(i),text:'word'+(i%6)}));
 const s=split(rows,r=>r.text);
 assert.equal(s.train.length+s.known.length+s.unknown.length,30);
 assert.equal(s.unknown.length,5);assert.equal(s.known.length,5);
 assert.deepEqual(split(rows.slice().reverse(),r=>r.text).known.map(x=>x.id),s.known.map(x=>x.id));
 assert.equal(split([],r=>r.text).train.length,0);
 console.log('PASS: deterministic within-writer known and unseen word splits');
}
module.exports={loadCore,split,ordered};
if(require.main===module&&process.argv.includes('--selftest'))selftest();
else if(require.main===module){
 const [corpus,predictions,output]=process.argv.slice(2);
 if(!output)throw Error('Usage: node tests/ink_personal_real_audit.cjs corpus predictions output');
 const read=p=>fs.readFileSync(p,'utf8').trim().split(/\r?\n/).filter(Boolean).map(JSON.parse);
 const core=loadCore(fs.readFileSync('app/src/main/assets/index.html','utf8'));
 const rows=read(corpus),preds=new Map(read(predictions).map(r=>[r.id,r]));
 const report=evaluate(core,rows,preds);
 fs.writeFileSync(output,JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}
