/* Actual segmentation and text joining, controlled geometry not accuracy. */
const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({check:n+1,actual:a,expected:b}));n++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code');return source.slice(x,y)}
 const api=Function(range('function inkBounds(s)','// Deliberately conservative:')+range('function recognitionContext(','function mergeInkCandidates(')+range('const QualityCore=(()=>{','// Evaluate only an actual stored recognizer result')+range('// BEGIN LIVE MODE COMPARISON','// END LIVE MODE COMPARISON')+';return {splitInkGaps,segmentInk,recognitionContext,QualityCore,liveBenchmarkModes}')();
 const stroke=(x,y,w=10,h=20)=>({tool:'pen',points:[[x,y,0],[x+w,y+h,10]]});
 const a=stroke(0,0),b=stroke(12,0),c=stroke(50,0),d=stroke(62,0),dot=stroke(5,-3,1,1);
 const strokes=[a,c,b,d,dot],line={strokes,height:32,width:800},before=JSON.stringify(line);
 const parts=api.splitInkGaps(line);
 eq(parts.length,2);eq(parts[0].strokes[0],a);eq(parts[0].strokes[1],b);eq(parts[0].strokes[2],dot);eq(parts[1].strokes[0],c);eq(parts[1].strokes[1],d);
 eq(JSON.stringify(line),before);
 eq(api.splitInkGaps({...line,strokes:[a,b]}).length,1);
 eq(api.splitInkGaps({...line,strokes:[a,stroke(50,0,1,1)]}).length,1);
 eq(api.splitInkGaps({...line,strokes:[a,b,c,d,stroke(4,0,60,8)]}).length,1);
 for(const k of [.1,1,10]){
  const scaled=strokes.map(s=>({...s,points:s.points.map(([x,y,t])=>[x*k+10,y*k+20,t])}));
  eq(api.splitInkGaps({...line,strokes:scaled}).length,2)
 }
 const segments=api.segmentInk([a,b,c,d,stroke(0,60),stroke(50,60)],'gaps');
 eq(segments.length,4);eq(segments.map(x=>x.gapLine).join(','),'0,0,1,1');
 eq(new Set(segments.flatMap(x=>x.strokes)).size,6);
 const result=[{gapLine:0,candidates:['one']},{gapLine:0,candidates:['two']},{gapLine:1,candidates:['three']},{gapLine:1,candidates:['four']}];
 eq(api.recognitionContext(result,2),'one two');eq(api.recognitionContext(result,3),'one two\nthree');
 eq(api.recognitionContext([{candidates:['one']},{candidates:['two']},{}],2),'one\ntwo');
 eq(api.QualityCore.predictionText(result),'one two\nthree four');
 result[1].candidates=[];eq(api.QualityCore.predictionText(result),'one \nthree four');eq(api.QualityCore.metrics('one two three four',api.QualityCore.predictionText(result)).WER,.25);
 eq(api.liveBenchmarkModes('compare').join(','),'lines,careful,page');eq(api.liveBenchmarkModes('compareGaps').join(','),'lines,careful,page,gaps');
 const large=Array.from({length:10000},(_,i)=>stroke(i*2,0,1,20));
 eq(api.splitInkGaps({...line,strokes:large}).length,1);
 const separated=Array.from({length:65},(_,i)=>stroke(i*50,0));eq(api.splitInkGaps({...line,strokes:separated}).length,1);

 // A large vertical gap starts an independent context, but horizontal pieces
 // of the same line still receive their own preceding fragment.
 for(const scale of [.1,1,10]){
  const separated=[stroke(0,0),stroke(12,0),stroke(0,30),stroke(12,30),stroke(0,160),stroke(12,160),stroke(50,160),stroke(62,160)].map(s=>({...s,points:s.points.map(([x,y,t])=>[x*scale+10,y*scale+20,t])}));
  const immutable=JSON.stringify(separated);
  for(const mode of ['lines','careful','gaps']){
   const rows=api.segmentInk(separated,mode);eq(rows.length,mode==='gaps'?4:3);eq(!!rows[1].contextBreak,false);eq(!!rows[2].contextBreak,true);
   const recognized=rows.map((r,i)=>({...r,candidates:['row'+i]}));
   eq(api.recognitionContext(recognized,1),'row0');eq(api.recognitionContext(recognized,2),'');
   if(mode==='gaps'){eq(!!rows[3].contextBreak,false);eq(api.recognitionContext(recognized,3),'row2')}
   eq(JSON.stringify(separated),immutable);eq(new Set(rows.flatMap(r=>r.strokes)).size,separated.length);
  }
 }
 for(let i=0;i<1000;i++){
  const rows=[{candidates:['old']},{contextBreak:true,candidates:['new']},{candidates:['next']},{}];
  eq(api.recognitionContext(rows,1),'');eq(api.recognitionContext(rows,3),'new\nnext');
 }
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' conservative gap segmentation and scoring checks');
