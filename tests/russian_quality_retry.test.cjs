const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>{const i=html.indexOf(a);return i<0?'':html.slice(i,html.indexOf(b,i+a.length))};
 const code=slice('function inkBounds(','// An explicit two-column mode')+slice('function deskewInk(','function nextRecognition(');
 const api=Function(code+';return {retry:typeof chooseInkRetry==="function"?chooseInkRetry:()=>null,mode:typeof defaultInkMode==="function"?defaultInkMode:()=>"lines",primary:primaryInkInput,third:shouldThirdInkPass}')();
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
 return {cases:14};
}
console.log('Russian quality retry regression passed',run(html));
