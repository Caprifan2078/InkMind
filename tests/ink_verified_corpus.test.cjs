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
