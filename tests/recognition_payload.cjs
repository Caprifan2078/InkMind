const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8');
const read=(a,b)=>{let i=h.indexOf(a),j=h.indexOf(b,i);assert(i>=0&&j>i);return h.slice(i,j)};
const ctx=vm.createContext({});
vm.runInContext(read('function normalizeRecognitionLine(','// Conservative vertical whitespace')+read('function recognitionPayload(','function nextRecognition(')+';this.payload=recognitionPayload;this.normalize=normalizeRecognitionLine;',ctx);
let seed=18001;const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
for(let i=0;i<5000;i++){
 const strokes=Array.from({length:1+i%12},(_,j)=>({tool:'pen',color:'#123456',width:3,points:[[rand()*100,rand()*100,j*20,.5],[rand()*100,rand()*100,j*20+10,.8]]}));
 const line={strokes,width:800,height:1000,normalize:i%2===0},before=JSON.stringify(line);
 const expected=line.normalize?ctx.normalize(strokes):line,result=ctx.payload(line);
 assert.equal(JSON.stringify(JSON.parse(result.json).map(s=>s.points)),JSON.stringify(expected.strokes.map(s=>s.points.map(p=>p.slice(0,3)))));
 assert.equal(result.width,expected.width);assert.equal(result.height,expected.height);assert.equal(JSON.stringify(line),before);
}
const points=Array.from({length:100000},(_,i)=>[i%500,Math.floor(i/500),i,.5]);
const line={strokes:[{tool:'pen',color:'#123456',width:3,points}],width:800,height:1000};
const result=ctx.payload(line);
assert.equal(result.count,100000);assert.equal(JSON.parse(result.json)[0].points.length,100000);
assert.throws(()=>ctx.payload({...line,strokes:[{points:[...points,[1,1,1]]}]}),/Слишком много точек/);
const dots=Array.from({length:20000},(_,i)=>({points:[[i%500,Math.floor(i/500),i]]}));
assert.equal(ctx.payload({...line,strokes:dots}).count,20000);
assert.throws(()=>ctx.payload({...line,strokes:[...dots,dots[0]]}),/Слишком много штрихов/);
assert.throws(()=>ctx.payload({...line,width:Infinity}),/Некорректный размер/);
assert.throws(()=>ctx.payload({...line,strokes:[{points:[[1,2,NaN]]}]}),/Некорректные координаты/);
assert.throws(()=>ctx.payload({...line,strokes:[]}),/Нет рукописных точек/);
console.log('PASS 5000 semantic parity fixtures, 100000 points, 20000 strokes, invalid and oversized inputs');
