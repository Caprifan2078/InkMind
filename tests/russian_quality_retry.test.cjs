const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>{const i=html.indexOf(a);return i<0?'':html.slice(i,html.indexOf(b,i+a.length))};
 const code=slice('function inkBounds(','// An explicit two-column mode')+slice('function deskewInk(','function nextRecognition(');
 const api=Function(code+';return {retry:typeof chooseInkRetry==="function"?chooseInkRetry:()=>null,mode:typeof defaultInkMode==="function"?defaultInkMode:()=>"lines",primary:primaryInkInput,third:shouldThirdInkPass,same:sameInkInput}')();
 const source={strokes:[{tool:'pen',points:[[100,100,1000,.4],[140,120,1020,.6]]}],width:800,height:24};
 const before=JSON.stringify(source),r=api.retry(source,'careful','ru',false,false);
 check(r&&r.dense&&r.input.strokes[0].points.length>2,'Russian retry repeats same geometry');
 check(r.input.strokes[0].points[0][2]===1000&&r.input.strokes[0].points.at(-1)[2]===1020,'Time lost');
 check(JSON.stringify(source)===before,'Source mutated');
 check(!api.retry(source,'careful','en-US',false,false),'Redundant English retry');
 check(api.retry(source,'careful','ru',true,false)?.dense===false,'Context-free pass missing');
 check(api.retry(source,'lines','ru',false,true)?.dense,'Empty fast result recovery missing');
 check(api.third([[],[]],'careful')&&api.third([['one'],[]],'careful'),'Empty results not eligible for final pass');
 check(!api.third([[],[],[]],'careful')&&!api.third([['one'],['one']],'careful'),'Unbounded repeat');
 check(api.mode('ru')==='careful'&&api.mode('ru-RU')==='careful'&&api.mode('en-US')==='lines','Default language policy');
 for(const mode of ['lines','page','columns','careful'])check(api.mode('ru',mode)===mode,'User preference overwritten');
 const dot={strokes:[{points:[[1,2,0]]}],width:800,height:8};check(!api.retry(dot,'careful','ru',false,true),'Identical dot repeated');

 const base={width:100,height:30,strokes:[{points:[[10,10,1000,.2],[20,20,1010,.6]]},{points:[[30,20,1005,.8],[40,20,1020,.9]]}]};
 const variant=(delta,pressure)=>({...base,strokes:base.strokes.map(s=>({points:s.points.map(([x,y,t,p])=>[x,y,t+delta,pressure])}))});
 check(api.same(base,variant(2000,.9)),'Native-identical pressure and epoch differ');
 check(api.same(base,{...base,width:100+1e-8}),'Float-equivalent area differ');
 const rounded=variant(2000,.9);rounded.strokes[0].points[0][0]+=1e-9;check(api.same(base,rounded),'Float-equivalent coordinate differs');
 const clamped=variant(2000,.9);clamped.strokes[1].points[0][2]=3010;check(api.same(base,clamped),'Monotonic clamping differs');
 const timing=variant(2000,.9);timing.strokes[0].points[1][2]+=1;check(!api.same(base,timing),'Distinct timing lost');
 const shifted=variant(2000,.9);shifted.strokes[0].points[1][0]+=1;check(!api.same(base,shifted),'Distinct geometry lost');
 check(!api.same(base,{...base,height:31}),'Distinct writing area lost');
 check(!api.same(base,{...base,strokes:[{points:base.strokes.flatMap(s=>s.points)}]}),'Pen boundaries lost');
 for(let i=0;i<2000;i++){
  const v=variant(i*1000,.1);check(api.same(base,v),'Epoch/pressure false distinction '+i);
  v.strokes[1].points[1][2]+=1;check(!api.same(base,v),'Time distinction lost '+i);
 }
 return {cases:14,bridgeChecks:4008};
}
console.log('Russian quality retry regression passed',run(html));

function callbackRegression(html){
 const a=html.indexOf('window.inkRecognitionV2Result=(ok,msg)=>'),b=html.indexOf("\n$('model').onclick=",a);
 const helpers=html.slice(html.indexOf('function mergeInkCandidates('),html.indexOf('function retryInkWithoutContext('))+html.slice(html.indexOf('// BEGIN ADAPTIVE INK'),html.indexOf('// END ADAPTIVE INK'));
 const make=Function('window',helpers+';let batch,recognitionTarget,recognitionTimer=0,nexts=0,done=null,cleared=0;function clearTimeout(){cleared++}function recognitionButtons(){}function status(){}function showReview(x){done=x}function nextRecognition(){nexts++}function chooseInkRetry(){return null}'+html.slice(a,b)+';return {set(x){batch=x;recognitionTarget="42"},get(){return {batch,nexts,done,cleared}}}');
 let checks=0;const eq=(x,y)=>{if(x!==y)throw Error(JSON.stringify({actual:x,expected:y}));checks++};
 for(let i=0;i<1000;i++){
  const w={},api=make(w),line={candidates:['сохранено'],firstCandidates:['сохранено'],inkPasses:[['сохранено']],retryWithoutContext:true},later={},batch={items:[{lines:[line,later]}],index:0,line:0,completed:0,mode:'careful',lang:'ru'};
  api.set(batch);w.inkRecognitionV2Result(false,'null');w.inkRecognitionV2Result(false,'{}');w.inkRecognitionV2Result(false,'{"id":"41"}');eq(api.get().cleared,0);
  w.inkRecognitionV2Result(false,JSON.stringify({id:'42',error:'Движок занят: предыдущий запрос ещё выполняется.'}));
  const r=api.get();eq(r.batch,null);eq(r.nexts,0);eq(r.done,batch);eq(line.candidates.join(','),'сохранено');eq(line.consensus.emptyPasses,1);eq(later.error.startsWith('Движок занят:'),true);
  w.inkRecognitionV2Result(true,'{"id":"42","candidates":["late"]}');eq(api.get().cleared,1);eq(line.candidates[0],'сохранено');
 }
 return checks;
}
console.log('PASS: '+callbackRegression(html)+' recognition callback checks');
