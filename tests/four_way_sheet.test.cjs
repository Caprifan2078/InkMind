const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const start=html.indexOf('function pageSize('),end=html.indexOf('function expandPage(',start);
 const f=Function(html.slice(start,end)+';return {plan:typeof planSheetExpansion==="function"?planSheetExpansion:()=>null,validPageSize}')();
 const p={width:800,height:1000,strokes:[{tool:'pen',points:[[12,20,123,.4],[50,60,130,.7]]}],objects:[{id:'a',kind:'arrow',x:10,y:15,w:30,h:40,linePoints:[0,0,1,1]}]};
 const before=JSON.stringify(p);
 for(const side of ['left','right','up','down']){
 const v=f.plan(p,side,400);check(v&&f.validPageSize(v),'Missing expansion '+side);
 check(v.strokes[0].points[0][0]===12+(side==='left'?400:0)&&v.strokes[0].points[0][1]===20+(side==='up'?400:0),'Bad ink translation');
 check(v.strokes[0].points[0][2]===123&&v.strokes[0].points[0][3]===.4,'Lost time or pressure');
 check(v.objects[0].x===10+v.dx&&v.objects[0].y===15+v.dy&&v.objects[0].linePoints===p.objects[0].linePoints,'Bad object translation');
 }
 check(JSON.stringify(p)===before,'Undo snapshot modified');
 check(!f.plan({...p,worksheet:'image'},'left',400)&&!f.plan({...p,worksheet:'image'},'up',400),'Image origin moved');
 check(!f.plan({...p,width:3200,height:2500},'right',400),'Invalid bounds');
 check(!f.plan(p,'left',-1)&&!f.plan(p,'other',400),'Invalid input accepted');
 const large={...p,strokes:Array.from({length:10000},(_,i)=>({tool:'pen',points:Array.from({length:10},(_,j)=>[i%700,j*10,i*10+j,.5])}))};
 const copy=f.plan(large,'left',400);check(copy.strokes.length===10000&&copy.strokes.every((s,i)=>s.points.every((pt,j)=>pt[0]===large.strokes[i].points[j][0]+400&&pt[2]===large.strokes[i].points[j][2])),'Large translation failed');
 return {directions:4,strokes:10000,points:100000};
}
console.log('Four-way expansion regression passed',run(html));
