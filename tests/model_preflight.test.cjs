const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(source){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const engine={},calls=[],timers=new Map();let seq=0;
 const w={InkNative:{prepareModel:(id,lang)=>calls.push(['prepare',id,lang])}};
 const api=Function('$','window','calls','timers',`let batch=null,requestCounter=0,recognitionTarget=null,recognitionTimer;
 const status=m=>calls.push(['status',m]),reportInkProgress=status,nextRecognition=()=>calls.push(['recognize']),recognitionButtons=b=>calls.push(['busy',b]),showReview=b=>calls.push(['review',b]);
 const setTimeout=(fn,ms)=>{const id=timers.size+1;timers.set(id,{fn,ms});return id},clearTimeout=id=>timers.delete(id);
 `+source+';return {start:b=>{batch=b;prepareRecognitionModel()},cancel:()=>{batch=null;recognitionTarget=null},inspect:()=>batch}')(()=>engine,w,calls,timers);
 const fixture=()=>({lang:'ru',items:[{lines:[{},{}]}]});
 api.start(fixture());check(calls.some(x=>x[0]==='prepare'&&x[1]==='1'&&x[2]==='ru'),'Missing model preflight');check(!calls.some(x=>x[0]==='recognize'),'Premature recognition');
 w.inkModelPrepareResult(true,JSON.stringify({id:'stale'}));check(!calls.some(x=>x[0]==='recognize'),'Stale reply accepted');
 w.inkModelPrepareResult(true,JSON.stringify({id:'1'}));check(calls.filter(x=>x[0]==='recognize').length===1&&!api.inspect().preparing,'No resume');
 api.start(fixture());w.inkModelPrepareResult(false,JSON.stringify({id:'2',error:'offline'}));check(!api.inspect()&&calls.at(-1)[0]==='review'&&calls.at(-1)[1].items[0].lines.every(l=>l.error==='offline'),'Failure hidden');
 api.start(fixture());api.cancel();w.inkModelPrepareResult(true,JSON.stringify({id:'3'}));check(calls.filter(x=>x[0]==='recognize').length===1,'Cancelled request resumed');
 api.start(fixture());const t=[...timers.values()].at(-1);check(t.ms===300000,'Download timeout');t.fn();check(!api.inspect()&&calls.at(-1)[0]==='review','Timeout not surfaced');return {cases:7};
}
console.log('Model preparation regression passed',run(html.slice(html.indexOf('function prepareRecognitionModel()'),html.indexOf('function startRecognition('))));
