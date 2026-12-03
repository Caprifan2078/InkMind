/* Actual live-mode planning and scoring, with controlled recognizer outputs. */
const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code');return source.slice(x,y)}
 const quality=range('const QualityCore=(()=>{',"// Evaluate only an actual stored recognizer result");
 const budget=range('// BEGIN RECOGNITION BUDGET','// END RECOGNITION BUDGET');
 const live=range('// BEGIN LIVE MODE COMPARISON','// END LIVE MODE COMPARISON');
 const copy=x=>JSON.parse(JSON.stringify(x)),clock={now:()=>200};
 // Controlled segmentation fixture. Actual recognitionRange and metrics run.
 const segmentInk=(strokes,mode)=>mode==='page'?[{strokes}]:strokes.map(s=>({strokes:[s]}));
 const api=Function('segmentInk','performance',quality+budget+live+';return {liveBenchmarkModes,liveBenchmarkPlan,liveBenchmarkRecord,recognitionRange}')(segmentInk,clock);
 const page={id:'p',text:'private existing transcript',strokes:[{tool:'pen',points:[[10,10,0],[20,20,10]]},{tool:'pen',points:[[10,30,20],[20,40,30]]},{tool:'marker',points:[[0,0,0],[30,30,10]]}]};
 const before=JSON.stringify(page),runs=api.liveBenchmarkPlan(page,'ru','compare',800,copy,api.recognitionRange);
 eq(runs.map(r=>r.mode).join(','),'lines,careful,page');eq(runs.map(r=>r.total).join(','),'2,2,1');
 eq(JSON.stringify(page),before);eq(runs.every(r=>r.lang==='ru'&&r.completed===0),true);
 eq(JSON.stringify(runs).includes('private existing transcript'),false);
 eq(JSON.stringify(runs).includes('marker'),false);eq(JSON.stringify(runs).includes('"reference"'),false);
 eq(runs[0].items[0].pageRef===runs[2].items[0].pageRef,true);
 page.strokes[0].points[0][0]=999;eq(runs[2].items[0].lines[0].strokes[0].points[0][0],10);
 runs[0].items[0].lines[0].candidates=['мама'];runs[0].items[0].lines[1].candidates=[];
 eq(runs[1].items[0].lines[0].candidates,undefined);
 runs[0].started=100;const first=api.liveBenchmarkRecord(runs[0],'мама мыла','cursive','');
 eq(first.status,'partial');eq(first.metrics.WER,.5);eq(first.failedLines,1);eq(first.elapsedMs,100);eq(first.reference,'мама мыла');
 runs[2].started=120;runs[2].items[0].lines[0].candidates=['мама\nмыла'];
 const whole=api.liveBenchmarkRecord(runs[2],'мама мыла','cursive','');
 eq(whole.status,'ok');eq(whole.metrics.WER,0);eq(whole.metrics.CER,0);eq(whole.mode,'page');
 runs[1].started=130;const empty=api.liveBenchmarkRecord(runs[1],'мама мыла','cursive','');
 eq(empty.status,'failed');eq(empty.metrics.WER,1);
 runs[1].items[0].lines[0].candidates=['x'.repeat(4001)];
 const unscored=api.liveBenchmarkRecord(runs[1],'мама мыла','cursive','');
 eq(unscored.status,'unscored');eq(typeof unscored.metricError,'string');eq(unscored.prediction.length,4002);
 eq(api.liveBenchmarkModes('columns').join(','),'columns');
 for(const [p,mode] of [[{id:'empty',strokes:[]},'compare'],[page,'invalid'],[{id:'large',strokes:[{tool:'pen',points:Array(100001).fill([0,0,0])}]},'compare']]){
  let rejected=false;try{api.liveBenchmarkPlan(p,'ru',mode,800,copy,api.recognitionRange)}catch{rejected=true}eq(rejected,true)
 }
 eq(source.includes('run.onCancel=finish;batch=run;recognitionButtons(true);prepareRecognitionModel()'),true);
 eq(source.includes("new Option('Сравнить три режима','compare')"),true);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' live mode comparison checks');
