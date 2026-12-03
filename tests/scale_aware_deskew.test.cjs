const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)+a.length));
 const api=Function(slice('function inkBounds(','// An explicit two-column mode')+slice('function deskewInk(','function localLineInk(')+';return deskewInk')();
 const base=Array.from({length:6},(_,i)=>({tool:'pen',points:[[i*25,i*5,10*i,.4],[i*25+10,i*5+20,10*i+1,.6]]}));
 const scaled=(k)=>base.map(s=>({...s,points:s.points.map(p=>[p[0]*k+25,p[1]*k+40,...p.slice(2)])}));
 check(api({strokes:scaled(.1)})!==null,'Tiny sloping line skipped');
 let count=0;for(let i=0;i<1000;i++){
 const k=.05+i*.02,strokes=scaled(k),before=JSON.stringify(strokes),v=api({strokes});
 check(v&&v.length===strokes.length,'Scaled correction absent '+i);
 check(Math.abs(v[0].points[0][1]-v[5].points[0][1])<1e-7,'Baseline not aligned');
 check(v.every((s,j)=>s.points.every((p,m)=>p[2]===strokes[j].points[m][2]&&p[3]===strokes[j].points[m][3])),'Timing or pressure changed');
 check(JSON.stringify(strokes)===before,'Original altered');count++;
 }
 const flat=base.map(s=>({...s,points:s.points.map(p=>[p[0],p[1]-p[0]*.2,...p.slice(2)])}));
 check(api({strokes:flat})===null,'Flat writing modified');
 check(api({strokes:[base[0]]})===null,'Insufficient evidence accepted');
 return {cases:count};
}
console.log('Scale-aware deskew regression passed',run(html));
