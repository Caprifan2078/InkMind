const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const a=html.indexOf('function inkBounds('),b=html.indexOf('// Deliberately conservative:',a);
 const segment=Function(html.slice(a,b)+';return segmentInk')();
 const check=(v,m)=>{if(!v)throw Error(m)};
 const pen=(x,y)=>({tool:'pen',points:[[x,y,1,.6],[x+10,y+20,2,.4]]});
 const original=[pen(0,0),pen(25,0),pen(50,0),pen(0,30),pen(25,30),pen(50,30)];
 const scale=(strokes,k,dx,dy)=>strokes.map(s=>({...s,points:s.points.map(p=>[p[0]*k+dx,p[1]*k+dy,...p.slice(2)])}));
 const signature=(strokes,mode)=>segment(strokes,mode,800).map(l=>l.strokes.map(s=>strokes.indexOf(s)).join(',')).join('|');
 check(signature(original,'lines')==='0,1,2|3,4,5','Reference layout');
 check(signature(scale(original,.1,100,100),'lines')==='0,1,2|3,4,5','Tiny handwriting lines merged');
 const broad=[pen(0,0),pen(25,7),pen(50,0),pen(0,30),pen(25,37),pen(50,30)];
 check(signature(scale(broad,20,0,0),'lines')===signature(broad,'lines'),'Large writing line split');
 const dots={tool:'pen',points:[[5,-4,3,.5]]},mixed=[...original,dots];
 check(segment(mixed,'lines',800).flatMap(x=>x.strokes).includes(dots),'Detached dot lost');
 let count=0;for(let i=0;i<1200;i++){
 const k=.05+((i%200)/10),a=scale(original,k,(i%31)*10,(i%17)*10),before=JSON.stringify(a);
 for(const mode of ['lines','careful']){check(signature(a,mode)==='0,1,2|3,4,5','Scale-dependent grouping '+i+' '+mode);count++}
 check(JSON.stringify(a)===before,'Source mutated');
 }
 const allDots=Array.from({length:100},(_,i)=>({tool:'pen',points:[[i*5,10,1]]}));
 check(segment(allDots,'lines',800).flatMap(x=>x.strokes).length===100,'Dot-only ink lost');
 return {scaledLayouts:count};
}
console.log('Scale-aware handwriting regression passed',run(html));
