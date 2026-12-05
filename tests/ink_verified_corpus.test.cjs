const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code');return source.slice(x,y)}
 const api=Function(range('const QualityCore=(()=>{','// Evaluate only an actual stored recognizer result')+range('const CorpusCore=(()=>{',"$('corpusBenchmark').onclick=")+range('// BEGIN VERIFIED INK EXPORT','// END VERIFIED INK EXPORT')+';return {CorpusCore,verifiedInkSample,QualityCore}')();
 const row=api.verifiedInkSample({strokes:[{tool:'pen',points:[[10,10,0],[20,20,10]]}]},'мама','ru','ordinary','writer_1','a');
 const sample=api.CorpusCore.parse(JSON.stringify(row))[0];eq(sample.reference,'мама');eq(sample.writer,'writer_1');eq(sample.language,'ru');eq(sample.strokes[0].points[0][0],4);
 const old={id:'b',language:'en',reference:'hello',width:20,strokes:[[[0,0,0],[2,2,1]]],writer:'w'};
 eq(api.CorpusCore.parse(JSON.stringify(old))[0].reference,'hello');
 eq(api.CorpusCore.parse([row,old].map(x=>JSON.stringify(x)).join('\n')).length,2);
 for(const bad of [{...row,reference:'другое'},{...row,kind:'synthetic'},{...row,source:'unverified'},{...row,stroke_boundaries:'inferred'},{...row,id:'b',strokes:[[[0,0,0],[1,1,-1]]]}]){
  let rejected=false;try{api.CorpusCore.parse(JSON.stringify(bad))}catch{rejected=true}eq(rejected,true);
 }
 const metrics=api.QualityCore.metrics;
 const rec=[{language:'ru',mode:'lines',status:'ok',metrics:metrics('a','a')},{language:'ru',mode:'lines',status:'failed',metrics:metrics('a b c','')},{language:'ru',mode:'lines',status:'partial'},{language:'ru',mode:'careful',status:'ok',metrics:metrics('one','one')},{language:'en',mode:'lines',status:'failed',metrics:metrics('a','a b c')}];
 const groups=api.CorpusCore.summarize(rec),g=groups[0];eq(groups.length,3);eq(g.samples,3);eq(g.scored,2);eq(g.failed,1);eq(g.partial,1);eq(g.WER,.75);eq(g.words,4);eq(g.wordErrors,3);eq(groups[2].WER,2);eq(api.CorpusCore.summarize([]).length,0);
 eq(source.includes('batch=active;recognitionButtons(true);prepareRecognitionModel()'),true);
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' verified corpus interoperability and aggregate scoring checks');


function historyDialogs(source,history){
 const start=source.indexOf('function inkHistoryLabel('),end=source.indexOf('let batch=null',start);
 const quality=source.indexOf("$('recognitionQuality').onclick"),qualityEnd=source.indexOf('// A real SDK-only benchmark.',quality);
 if(start<0||end<=start||quality<0||qualityEnd<=quality)throw Error('Missing history handlers');
 const nodes={},dialogs=[],page={recognitionHistory:history,id:'page'};
 const el=(tag,t)=>({tag,t,append(){}});
 const $=id=>nodes[id]??(nodes[id]={});
 Function('$','curPage','el','ask','btn','QualityCore','Option',source.slice(start,end)+'\n'+source.slice(quality,qualityEnd))($,()=>page,el,title=>dialogs.push(title),()=>({}),Function(source.slice(source.indexOf('const QualityCore=(()=>{'),source.indexOf('// Evaluate only an actual stored recognizer result'))+';return QualityCore')(),function(){});
 nodes.originalRecognition.onclick();nodes.recognitionQuality.onclick();
 if(dialogs.length!==2)throw Error('History dialog did not open');
 return dialogs[1];
}
const historySource=fs.readFileSync('app/src/main/assets/index.html','utf8');
for(const history of [{},1,true,'bad',null,undefined,[null,{},1,{raw:3}],[]]){
 if(historyDialogs(historySource,history)!=='Проверка точности')throw Error('Malformed history accepted as evidence');
}
if(historyDialogs(historySource,[{raw:'текст',accepted:'текст'}])!=='Проверка точности CER / WER')throw Error('Valid history lost');
for(let i=0;i<1000;i++){
 const h=i%5===0?{raw:'bad'}:i%5===1?String(i):i%5===2?[null,{raw:i}]:i%5===3?[{raw:'слово',accepted:'слово'}]:undefined;
 historyDialogs(historySource,h);
}
console.log('PASS: 1000 recognition history dialog robustness scenarios');

const qualityApi=Function(historySource.slice(historySource.indexOf('const QualityCore=(()=>{'),historySource.indexOf('// Evaluate only an actual stored recognizer result'))+';return QualityCore')();
const invalidLabel=JSON.parse('{"toString":null,"valueOf":null}');
for(const value of [invalidLabel,{},null,false,123,'', 'ru']){
 const h={raw:'мама',at:value,lang:value,alternatives:[]};
 if(historyDialogs(historySource,[h])!=='Проверка точности CER / WER')throw Error('Legacy metadata closed dialog');
}
for(const [alternatives,expected] of [[[], 'мама'],[[null],'мама'],[[['word',2]],'мама'],[[['мама'],[]],'мама\n'],[undefined,'мама'],[[[]],'']]){
 const h={raw:'мама',alternatives};
 if(qualityApi.historyPrediction(h)!==expected)throw Error('Incorrect source prediction');
}
console.log('PASS: malformed labels and raw evidence fallback; legitimate missing lines preserved');

function corpusBudgetRegression(source){
 const range=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code '+a);return source.slice(x,y)};
 const {CorpusCore,segmentInk}=Function('performance',range('function inkBounds(s)','// Deliberately conservative:')+range('const QualityCore=(()=>{','// Evaluate only an actual stored recognizer result')+range('const CorpusCore=(()=>{',"$('corpusBenchmark').onclick=")+';return {CorpusCore,segmentInk}')({now:()=>1});
 let n=0;
 for(let i=0;i<1000;i++){
  const count=[0,1,599,600,601,1000,1200,5][i%8],mode=['page','lines','careful'][i%3];
  const sample={id:'x',language:'ru',reference:'слово',width:50,strokes:Array.from({length:count},(_,j)=>({tool:'pen',points:[[1,j*50,j*2],[4,j*50+10,j*2+1]]}))};
  const expected=count===0?'no_lines':mode!=='page'&&count>600?'line_budget':null;
  const batch=CorpusCore.makeBatch(sample,mode,segmentInk,()=>{},()=>{},600),record=CorpusCore.result(sample,mode,batch);
  if(batch.preflightError!==expected)throw Error('Wrong preflight outcome '+count+' '+mode);
  if(expected&&(batch.total!==0||record.status!=='failed'||record.failureReason!==expected||record.metrics.CER!==1||record.metrics.WER!==1))throw Error('Rejected sample missing from error metrics');
  if(!expected&&batch.total<1)throw Error('Valid sample lost');
  n++;
 }
 // Execute the real button handler with a mocked modal, bridge and scheduler.
 const handler=range("$('corpusBenchmark').onclick=",'// END CORPUS MODULES');
 const nodes={},buttons={},timers=[],downloads=[];
 const el=(tag,t)=>({tag,t,value:'',files:[],append(){},replaceChildren(){}});
 const $=id=>nodes[id]??(nodes[id]={addEventListener(){}});
 let file,log,mode,starts=0;
 const trackedEl=(tag,t)=>{const node=el(tag,t);if(tag==='input')file=node;if(tag==='select')mode=node;if(tag==='p'&&!log)log=node;return node};
 const btn=(name,onclick)=>buttons[name]={onclick,disabled:false};
 const segment=(strokes,m,w)=>segmentInk(strokes,m,w);
 Function('$','native','el','btn','CorpusCore','segmentInk','ask','Option','INK_BATCH_LIMITS','prepareRecognitionModel','recognitionButtons','setTimeout','download','Blob','let batch=null;'+handler)($,()=>true,trackedEl,btn,CorpusCore,segment,()=>{},function(){},{lines:600},()=>{starts++},()=>{},fn=>timers.push(fn),blob=>downloads.push(blob),function(parts){this.parts=parts});
 nodes.corpusBenchmark.onclick();
 const sample={id:'over-budget',language:'ru',reference:'слово',width:50,strokes:Array.from({length:601},(_,j)=>[[1,j*50,j*2],[4,j*50+10,j*2+1]])};
 file.files=[{size:100,text:async()=>JSON.stringify(sample)}];mode.value='lines';
 return file.onchange().then(()=>{buttons['Начать пакетный тест'].onclick();while(timers.length)timers.shift()();buttons['Скачать результаты JSONL'].onclick();if(starts!==0||downloads.length!==1)throw Error('Rejected sample reached SDK or was not exported');const record=JSON.parse(downloads[0].parts[0]);if(record.failureReason!=='line_budget'||record.status!=='failed'||record.metrics.WER!==1)throw Error('Rejected sample accounting failed');console.log('PASS: '+n+' segmentation budget scenarios and mocked SDK bypass');});
}
corpusBudgetRegression(historySource).catch(e=>{console.error(e);process.exitCode=1;});

function visualInkExportRegression(source){
 const a=source.indexOf('// BEGIN VISUAL INK EXPORT'),b=source.indexOf('// END VISUAL INK EXPORT');
 const api=Function('TextEncoder',source.slice(a,b)+';return {visualInkSize,visualInkEntries}')(TextEncoder);
 const png=Uint8Array.from([137,80,78,71,13,10,26,10]);let n=0;
 const check=(v)=>{if(!v)throw Error('Visual ink export invariant');n++};
 for(let i=0;i<2000;i++){
  const row={id:'id'+i,width:8+i*12,height:8+(i%200)*2,text:'Учебная строка '+i,language:'ru',writer_id:'w',style:'ordinary',strokes:[[[4,4,0]]]};
  const before=JSON.stringify(row),s=api.visualInkSize(row),entries=api.visualInkEntries([row],()=>png),m=JSON.parse(entries[1][1]);
  check(s.width<=2048&&s.height<=256&&s.width>0&&s.height>0);check(m.reference===row.text&&m.image===entries[0][0]&&m.kind==='rendered_human_ink');check(JSON.stringify(row)===before);check(JSON.parse(entries[2][1]).id===m.id&&JSON.parse(entries[2][1]).text===m.reference);
 }
 const row={id:'a',width:20,height:30,text:'hello',language:'en',writer_id:'w',style:'fast'};
 for(const rows of [[],[row,row],[{...row,id:'../unsafe'}],[{...row,width:Infinity}],Array(101).fill(row)]){let rejected=false;try{api.visualInkEntries(rows,()=>png)}catch{rejected=true}check(rejected)}
 let rejected=false;try{api.visualInkEntries([row],()=>new Uint8Array(8))}catch{rejected=true}check(rejected);
 console.log('PASS: '+n+' visual export geometry, metadata, input validation and source preservation assertions');
}
visualInkExportRegression(historySource);
