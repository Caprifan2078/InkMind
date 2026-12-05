const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(source){
 const paint=Function(source+';return stroke')(),check=(v,m)=>{if(!v)throw Error(m)};
 const render=(points,tool='pen')=>{let ops=[];const ctx={save(){},restore(){},beginPath(){},arc(...x){ops.push(['arc',...x])},fill(){ops.push(['fill',this.globalAlpha])},moveTo(){},lineTo(){},stroke(){ops.push(['stroke',this.lineWidth,this.globalAlpha])}};let s={tool,color:'#123456',width:4,points};const before=JSON.stringify(s);paint(ctx,s);check(JSON.stringify(s)===before,'Ink samples changed');return ops};
 const tap=[[10,20,1,.8],[10,20,2,0]];
 const a=render(tap);check(a.length===2&&a[0][0]==='arc'&&Math.abs(a[0][3]-2.42)<1e-8,'Tap did not render as pressure-aware dot');
 const b=render(tap,'marker');check(b.length===2&&b[0][0]==='arc'&&b[1][1]===.29,'Marker tap opacity');
 check(render([[10,20,1,.5]]).length===2,'Single sample regression');
 check(render([[10,20,1,.5],[10,20,2,.5],[30,40,3,.5]]).filter(x=>x[0]==='stroke').length===1,'Redundant zero-length stroke');
 check(render([[10,20,1,.5],[30,40,2,.5]],'marker').length===1,'Normal marker path changed');
 check(render([]).length===0,'Empty ink rendered');
 return {cases:6};
}
console.log('Tap regression passed',run(html.slice(html.indexOf('function stroke(c,s)'),html.indexOf('\nlet framePending',html.indexOf('function stroke(c,s)')))));

function artBrushRegression(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const start=html.indexOf('function stroke(c,s)'),end=html.indexOf('\nlet framePending',start);
 const paint=Function(html.slice(start,end)+';return stroke')();
 function render(s){
  const before=JSON.stringify(s),ops=[],c={save(){},restore(){},beginPath(){},arc(...v){ops.push(['arc',...v])},fill(){ops.push(['fill'])},moveTo(...v){ops.push(['move',...v])},quadraticCurveTo(...v){ops.push(['quad',...v])},lineTo(...v){ops.push(['line',...v])},stroke(){ops.push(['stroke',this.lineWidth])}};
  paint(c,s);check(before===JSON.stringify(s),'Raw samples changed');check(ops.every(o=>o.slice(1).every(Number.isFinite)),'Nonfinite paint');check(ops.filter(o=>o[0]==='stroke').every(o=>o[1]>0),'Invalid width');return ops
 }
 for(let i=0;i<2000;i++){
  let points=Array.from({length:1+i%100},(_,j)=>[j%7===0?0:j*2,20+Math.sin(j)*10,j,j%11/10]);
  if(i%10===0)points=points.map(p=>[10,20,p[2],p[3]]);
  const brush=i%2?'smooth':'technical',s={tool:'pen',brush,width:1+i%12,color:'#123456',points},ops=render(s);
  if(points.every(p=>p[0]===points[0][0]&&p[1]===points[0][1])){check(ops[0][0]==='arc'&&ops.length===2,'Lost dot');continue}
  const minX=Math.min(...points.map(p=>p[0])),maxX=Math.max(...points.map(p=>p[0])),minY=Math.min(...points.map(p=>p[1])),maxY=Math.max(...points.map(p=>p[1]));
  for(const op of ops.filter(o=>['move','quad','line'].includes(o[0])))for(let j=1;j<op.length;j+=2)check(op[j]>=minX&&op[j]<=maxX&&op[j+1]>=minY&&op[j+1]<=maxY,'Curve escaped bounds');
  const last=ops.filter(o=>o[0]==='line').at(-1);check(last[1]===points.at(-1)[0]&&last[2]===points.at(-1)[1],'Lost endpoint');
  if(brush==='technical')check(ops.filter(o=>o[0]==='stroke').length===1,'Technical path not batched');
 }
 const points=Array.from({length:10000},(_,i)=>[i*.1,Math.sin(i*.01)*40,i,.5]);
 const s={tool:'pen',color:'#123456',width:4,points};
 const old=render(s),technical=render({...s,brush:'technical'}),smooth=render({...s,brush:'smooth'});
 const calls=ops=>ops.filter(o=>o[0]==='stroke').length;
 check(calls(old)===9999&&calls(technical)===1,'Unexpected draw call budget');
 check(calls(smooth)<=10000,'Unbounded smoothing');
 check(html.includes("if(current()?.kind==='sketch')setArtMode(true);"),'Sketch mode not restored');
 console.log('PASS: 2000 art brush geometry and raw sample preservation checks; 10000-point stress, technical stroke calls 9999 -> 1');
}
artBrushRegression(html);
