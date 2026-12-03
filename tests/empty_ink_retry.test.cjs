const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)+a.length));
 const bounds=slice('function inkBounds(','// An explicit two-column mode');
 const src=bounds+slice('function deskewInk(','// BEGIN ADAPTIVE INK')+slice('function emptyInkRetry(','function nextRecognition(');
 const api=Function(src+';return {retry:typeof emptyInkRetry==="function"?emptyInkRetry:()=>null}')();
 const line={width:800,height:50,strokes:[{tool:'pen',points:[[100,240,1000,.4],[140,260,1020,.6]]},{tool:'pen',points:[[120,232,1030,.5]]}]};
 const before=JSON.stringify(line);
 for(const mode of ['lines','careful','columns','page']){
  const v=api.retry(mode,line,true,[]);check(v&&v.width===44&&v.height===32,'No recovery for '+mode);
  check(v.strokes[0].points[0][2]===1000&&v.strokes.length===2,'Lost original timing or pen boundaries');
 }
 check(JSON.stringify(line)===before,'Original mutated');
 check(!api.retry('lines',line,false,[]),'Engine error should not retry');
 check(!api.retry('lines',line,true,['привет']),'Nonempty result should not retry');
 check(!api.retry('lines',{...line,emptyRetried:true},true,[]),'Unbounded retry');
 check(!api.retry('lines',{...line,retryWithoutContext:true},true,[]),'Repeated alternate pass');
 check(!api.retry('lines',{strokes:[]},true,[]),'Empty input retried');
 return {cases:14};
}
console.log('Empty recognition retry passed',run(html));
