/* Experimental template retrieval, NOT an open-vocabulary recognizer.
 * No fonts, OCR strings, or generated handwriting used as geometry.
 * Descriptors use equidistant arc-length samples, aspect ratio, tangents and
 * stroke boundaries. The training collection is explicit, never automatic.
 */
'use strict';
const POINTS=48,MAX_STROKES=24;
function descriptor(strokes, budget=POINTS){
 if(!Array.isArray(strokes)||!strokes.length||strokes.length>MAX_STROKES)return null;
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity,n=0;
 const curves=[];
 for(const raw of strokes){
  const pts=Array.isArray(raw)?raw:raw.points;
  if(!Array.isArray(pts)||!pts.length)return null;
  let length=0,arc=[0];
  for(let i=0;i<pts.length;i++){
   const p=pts[i];if(++n>100000||!Array.isArray(p)||!Number.isFinite(p[0])||!Number.isFinite(p[1]))return null;
   xmin=Math.min(xmin,p[0]);xmax=Math.max(xmax,p[0]);ymin=Math.min(ymin,p[1]);ymax=Math.max(ymax,p[1]);
   if(i){length+=Math.hypot(p[0]-pts[i-1][0],p[1]-pts[i-1][1]);arc.push(length)}
  }
  curves.push({pts,length,arc});
 }
 const w=xmax-xmin,h=ymax-ymin,scale=Math.max(w,h);
 if(!Number.isFinite(scale)||scale<1)return null;
 const min=curves.map(c=>c.pts.length>1&&c.length>0?2:1),minimum=min.reduce((a,b)=>a+b,0);
 if(minimum>budget)return null;
 const weight=curves.reduce((a,c)=>a+c.length,0);
 if(!weight)return null;
 const ideal=curves.map(c=>(budget-minimum)*c.length/weight),sizes=ideal.map((v,i)=>min[i]+Math.floor(v));
 const left=budget-sizes.reduce((a,b)=>a+b,0);
 for(const i of ideal.map((v,i)=>i).sort((a,b)=>(ideal[b]%1)-(ideal[a]%1)||a-b).slice(0,left))sizes[i]++;
 const out=[];
 for(let i=0;i<curves.length;i++){
  const {pts,arc,length}=curves[i],size=sizes[i];let j=0;
  for(let k=0;k<size;k++){
   const at=k*length/Math.max(1,size-1);
   while(j<pts.length-2&&arc[j+1]<at)j++;
   let a=pts[j],b=pts[Math.min(j+1,pts.length-1)],f=arc[j+1]>arc[j]?(at-arc[j])/(arc[j+1]-arc[j]):0;
   f=Math.max(0,Math.min(1,f));
   const dx=b[0]-a[0],dy=b[1]-a[1],norm=Math.hypot(dx,dy);
   out.push([(a[0]+dx*f-xmin)/scale,(a[1]+dy*f-ymin)/scale,norm?dx/norm:0,norm?dy/norm:0,k===0?1:0]);
  }
 }
 return {points:out,aspect:Math.log((w+1e-6)/(h+1e-6)),strokes:curves.length};
}
function distance(a,b,band=8,limit=Infinity){
 if(!a||!b||a.points.length!==b.points.length)return Infinity;
 const n=a.points.length;
 const penalty=.004*Math.min(6,Math.abs(a.aspect-b.aspect))+.002*Math.abs(a.strokes-b.strokes);
 if(penalty>limit)return Infinity;
 const ceiling=(limit-penalty)*n+1e-12;
 let prev=new Float64Array(n+1),cur=new Float64Array(n+1);prev.fill(Infinity);prev[0]=0;
 for(let i=1;i<=n;i++){
  cur.fill(Infinity);let rowMin=Infinity;
  for(let j=Math.max(1,i-band);j<=Math.min(n,i+band);j++){
   const x=a.points[i-1],y=b.points[j-1];
   const cost=(x[0]-y[0])**2+(x[1]-y[1])**2+.025*((x[2]-y[2])**2+(x[3]-y[3])**2)+.018*Math.abs(x[4]-y[4]);
   cur[j]=cost+Math.min(prev[j-1],prev[j]+.001,cur[j-1]+.001);
   rowMin=Math.min(rowMin,cur[j]);
  }
  if(rowMin>ceiling)return Infinity;
  [prev,cur]=[cur,prev];
 }
 const score=prev[n]/n+penalty;return score<=limit?score:Infinity;
}
function rank(query,templates,limit=Infinity){
 const byWord=new Map();
 for(const t of templates){
  const old=byWord.get(t.word);
  const d=distance(query,t.features,8,Math.min(limit,old?.distance??Infinity));
  if(!old||d<old.distance)byWord.set(t.word,{word:t.word,distance:d});
 }
 return [...byWord.values()].filter(x=>Number.isFinite(x.distance)).sort((a,b)=>a.distance-b.distance||a.word.localeCompare(b.word));
}
function suggest(query,templates,maxDistance,minMargin){
 if(!query||!Number.isFinite(maxDistance)||!Number.isFinite(minMargin)||maxDistance<0||minMargin<0)return null;
 const eligible=templates.filter(t=>t.features?.points?.length===query.points.length&&Number.isFinite(t.features.aspect)&&Number.isFinite(t.features.strokes));
 if(new Set(eligible.map(t=>t.word)).size<2)return null;
 // Distances above this bound cannot affect the acceptance threshold or margin.
 const items=rank(query,eligible,maxDistance+minMargin+1e-12),first=items[0],second=items[1];
 if(!first||first.distance>maxDistance||(second&&second.distance-first.distance<minMargin))return null;
 return first;
}
// Personal learning: user-confirmed word exemplars only, not a general OCR model.
const PERSONAL_LIMIT=96,PERSONAL_VERSION=1;
function wordLabel(text,language){
 if(!['ru','en'].includes(language))return null;
 if(typeof text!=='string')return null;
 const s=text.normalize('NFC').trim().toLowerCase().replace(/[\u2010\u2011]/gu,'-').replace(/\u2019/gu,"'");
 if(s.length<1||s.length>40)return null;
 const re=language==='ru'?/^[а-яё]+(?:[-'][а-яё]+)*$/u:/^[a-z]+(?:[-'][a-z]+)*$/u;
 return re.test(s)?s:null;
}
function compactFeatures(features){
 if(!features||!Array.isArray(features.points)||features.points.length!==POINTS||
    !Number.isFinite(features.aspect)||!Number.isInteger(features.strokes)||features.strokes<1||features.strokes>MAX_STROKES)return null;
 const q=v=>Math.round(v*10000)/10000;
 const points=[];
 for(const p of features.points){
  if(!Array.isArray(p)||p.length!==5||p.some(x=>!Number.isFinite(x))||
     p[0]<0||p[0]>1.00001||p[1]<0||p[1]>1.00001||Math.abs(p[2])>1.00001||Math.abs(p[3])>1.00001||![0,1].includes(p[4]))return null;
  points.push(p.map(q));
 }
 if(points.filter(p=>p[4]===1).length!==features.strokes)return null;
 return {points,aspect:q(Math.max(-16,Math.min(16,features.aspect))),strokes:features.strokes};
}
function featureKey(f){return JSON.stringify(f)}
// Non-cryptographic integrity tag binds calibration to the exact ordered data.
// This detects accidental stale/corrupt calibration, not malicious tampering.
function calibrationTag(items){
 let a=2166136261,b=0x9e3779b9;
 for(const item of items){
  const value=JSON.stringify([item.language,item.word,item.features]);
  for(let i=0;i<value.length;i++){const c=value.charCodeAt(i);a=Math.imul(a^c,16777619);b=Math.imul(b^c,2246822519)}
 }
 return (a>>>0).toString(16).padStart(8,'0')+(b>>>0).toString(16).padStart(8,'0');
}
function cleanPersonal(profile){
 const result={version:PERSONAL_VERSION,items:[],calibration:{ru:null,en:null}};
 if(!profile||profile.version!==PERSONAL_VERSION||!Array.isArray(profile.items))return result;
 const seen=new Set(),counts={ru:0,en:0},labels=new Map(),ambiguous=new Set();
 // Imported profiles may contain a single exact geometry with conflicting
 // labels. Quarantine the shape instead of trusting arbitrary list order.
 for(const item of profile.items.slice(-PERSONAL_LIMIT*2)){
  const word=wordLabel(item?.word,item?.language),features=compactFeatures(item?.features);
  if(!word||!features)continue;
  const key=item.language+':'+featureKey(features),prior=labels.get(key);
  if(prior!==undefined&&prior!==word)ambiguous.add(key);
  else labels.set(key,word);
 }
 for(const item of profile.items.slice(-PERSONAL_LIMIT*2).reverse()){
  const word=wordLabel(item?.word,item?.language),features=compactFeatures(item?.features);
  if(!word||!features||counts[item.language]>=PERSONAL_LIMIT)continue;
  const key=item.language+':'+featureKey(features);if(seen.has(key)||ambiguous.has(key))continue;
  seen.add(key);counts[item.language]++;result.items.push({language:item.language,word,features});
 }
 result.items.reverse();
 for(const lang of ['ru','en']){
  const c=profile.calibration?.[lang],items=result.items.filter(x=>x.language===lang);
  if(!c||c.tag!==calibrationTag(items))continue;
  if(c&&Number.isFinite(c.threshold)&&c.threshold>=0&&c.threshold<=.06&&Number.isFinite(c.margin)&&c.margin>=.0005&&c.margin<=.02&&
     Number.isInteger(c.knownCorrect)&&c.knownCorrect>=8&&Number.isInteger(c.knownAccepted)&&c.knownAccepted>=c.knownCorrect&&
     c.knownCorrect/c.knownAccepted>=.95&&Number.isInteger(c.unknownQueries)&&c.unknownQueries>=8&&c.unknownAccepted===0&&
     c.itemCount===counts[lang]&&counts[lang]>=18&&new Set(result.items.filter(x=>x.language===lang).map(x=>x.word)).size>=5)
    result.calibration[lang]={threshold:c.threshold,margin:c.margin,knownCorrect:c.knownCorrect,knownAccepted:c.knownAccepted,unknownQueries:c.unknownQueries,unknownAccepted:0,itemCount:c.itemCount,tag:c.tag};
 }
 return result;
}
function personalCalibration(items){
 if(items.length<18||new Set(items.map(x=>x.word)).size<5)return null;
 // Leave each exact exemplar out; also remove its entire word class for unknown-word simulation.
 const records=[];
 const indices=Array.from({length:Math.min(36,items.length)},(_,i)=>Math.floor(i*items.length/Math.min(36,items.length)));
 for(const i of indices){
  const q=items[i],others=items.filter((_,j)=>i!==j),ranked=rank(q.features,others);
  const known=others.some(x=>x.word===q.word),unknown=ranked.filter(x=>x.word!==q.word);
  const top=(r,correct)=>({distance:r[0]?.distance??Infinity,margin:r.length>1?r[1].distance-r[0].distance:-Infinity,correct});
  records.push({known:known?top(ranked,ranked[0]?.word===q.word):null,unknown:top(unknown,false)});
 }
 let best=null;
 const accepted=(r,threshold,margin)=>r&&r.distance<=threshold&&r.margin>=margin;
 for(const threshold of [.003,.005,.008,.012,.018,.025,.04,.06])for(const margin of [.0005,.001,.002,.004,.008,.012,.02]){
  let knownAccepted=0,knownCorrect=0,unknownAccepted=0;
  for(const r of records){
   if(accepted(r.known,threshold,margin)){knownAccepted++;knownCorrect+=Number(r.known.correct)}
   if(accepted(r.unknown,threshold,margin))unknownAccepted++;
  }
  if(knownCorrect<8||knownCorrect/knownAccepted<.95||unknownAccepted)continue;
  if(!best||knownCorrect>best.knownCorrect||(knownCorrect===best.knownCorrect&&(knownAccepted<best.knownAccepted||
      (knownAccepted===best.knownAccepted&&(threshold<best.threshold||(threshold===best.threshold&&margin>best.margin)))))){
   best={threshold,margin,knownCorrect,knownAccepted,unknownQueries:records.length,unknownAccepted,itemCount:items.length};
  }
 }
 return best?{...best,tag:calibrationTag(items)}:null;
}
function learnPersonal(profile,rows,language){
 if(!['ru','en'].includes(language))throw Error('Unsupported personal language');
 const next=cleanPersonal(profile),old=next.items.filter(r=>r.language===language),other=next.items.filter(r=>r.language!==language);
 const known=new Map(old.map(r=>[featureKey(r.features),r])),accepted=[];
 let skipped=0,conflicts=0,duplicates=0;
 for(const row of rows.slice(0,100)){
  const word=wordLabel(row.text,language),features=compactFeatures(descriptor(row.strokes));
  if(!word||!features){skipped++;continue}
  const key=featureKey(features),prior=known.get(key);
  if(prior){if(prior.word!==word)conflicts++;else duplicates++;continue}
  const item={language,word,features};known.set(key,item);accepted.push(item);
 }
 const items=[...old,...accepted].slice(-PERSONAL_LIMIT);
 next.items=[...other,...items];
 if(accepted.length)next.calibration[language]=personalCalibration(items);
 return {profile:next,added:accepted.length,skipped,conflicts,duplicates,total:items.length,calibrated:!!next.calibration[language]};
}
function recalibratePersonal(profile,language){
 if(!['ru','en'].includes(language))throw Error('Unsupported language');
 const next=cleanPersonal(profile),items=next.items.filter(x=>x.language===language);
 next.calibration[language]=personalCalibration(items);
 return next;
}
function personalHintValidated(clean,strokes,language){
 const cal=clean.calibration[language];if(!cal)return null;
 const q=compactFeatures(descriptor(strokes));if(!q)return null;
 const result=suggest(q,clean.items.filter(r=>r.language===language),cal.threshold,cal.margin);
 return result?{word:result.word,distance:result.distance}:null;
}
function personalHint(profile,strokes,language){return personalHintValidated(cleanPersonal(profile),strokes,language)}
function selftest(){
 const assert=require('node:assert/strict');
 const a=[[[0,0],[4,0],[8,0],[8,8]],[[3,-3]]];
 const b=a.map(s=>s.map(p=>[p[0]*2+30,p[1]*2-10]));
 const c=[[[0,0],[0,8],[8,8],[8,0]],[[3,-3]]];
 const dense=[[[0,0],[2,0],[4,0],[6,0],[8,0],[8,4],[8,8]],[[3,-3]]];
 const da=descriptor(a),db=descriptor(b),dc=descriptor(c);
 assert.equal(da.points.length,POINTS);
 assert.equal(da.points.filter(p=>p[4]).length,2);
 assert.ok(distance(da,db)<1e-8);
 assert.ok(distance(da,dc)>distance(da,db));
 assert.ok(distance(da,descriptor(dense))<.003);
 assert.equal(descriptor([[[NaN,0]]]),null);
 assert.equal(descriptor([]),null);
 assert.equal(descriptor(Array.from({length:25},()=>[[1,2]])),null);
 assert.equal(descriptor([[[0,0],[0,0]]]),null);
 assert.equal(suggest(da,[{word:'a',features:da}],1,0),null);
 assert.equal(suggest(da,[{word:'a',features:da},{word:'b',features:dc}],.1,.001).word,'a');
 assert.equal(suggest(da,[{word:'a',features:da},{word:'b',features:da}],1,.001),null);
 assert.equal(wordLabel('Ёж','ru'),'ёж');
 assert.equal(wordLabel('English','en'),'english');
 assert.equal(wordLabel('тест test','ru'),null);
 assert.equal(wordLabel('2026','en'),null);
 assert.equal(wordLabel('first-word','en'),'first-word');
 assert.equal(wordLabel('кто\u2011то','ru'),'кто-то');
 assert.equal(wordLabel('по\u2010русски','ru'),'по-русски');
 assert.equal(wordLabel('don\u2019t','en'),"don't");
 assert.equal(wordLabel(['слово'],'ru'),null);
 assert.equal(wordLabel('кто — то','ru'),null);
 assert.equal(compactFeatures({points:[]}),null);
 assert.equal(personalCalibration([]),null);
 const first=learnPersonal(null,[{text:'слово',strokes:a}],'ru');
 assert.equal(first.added,1);
 assert.equal(first.calibrated,false);
 const item=first.profile.items[0];
 const conflict=cleanPersonal({version:1,items:[item,{...item,word:'другое'},{...item,language:'en',word:'word'}]});
 assert.equal(conflict.items.length,1);assert.equal(conflict.items[0].language,'en');
 assert.equal(cleanPersonal({version:1,items:[item,{...item}]}).items.length,1);
 assert.equal(personalHint(first.profile,a,'ru'),null);
 const dupe=learnPersonal(first.profile,[{text:'слово',strokes:b},{text:'другое',strokes:b}],'ru');
 assert.equal(dupe.duplicates,1);assert.equal(dupe.conflicts,1);assert.equal(dupe.added,0);
 assert.equal(learnPersonal(first.profile,[{text:'две строки',strokes:a}],'ru').skipped,1);
 assert.equal(cleanPersonal({version:2,items:first.profile.items}).items.length,0);
 assert.equal(cleanPersonal({version:1,items:[{word:'x',language:'en',features:{points:[]}}]}).items.length,0);
 assert.equal(distance(da,dc,8,0),Infinity);
 assert.equal(distance(da,db,8,.001),distance(da,db));
 assert.equal(suggest(da,[{word:'a',features:da},{word:'b',features:dc}],.001,.0005).word,'a');
 assert.equal(calibrationTag(first.profile.items),calibrationTag(JSON.parse(JSON.stringify(first.profile.items))));
 assert.ok(calibrationTag(first.profile.items)!==calibrationTag([{...first.profile.items[0],word:'другое'}]));
 console.log('PASS: 33 exemplar, local learning, duplicate and corruption checks (shape fixtures, not OCR accuracy)');
}
if(require.main===module)selftest();
module.exports={descriptor,distance,rank,suggest,selftest,wordLabel,compactFeatures,cleanPersonal,personalCalibration,learnPersonal,personalHint,personalHintValidated,calibrationTag,recalibratePersonal,PERSONAL_LIMIT};
