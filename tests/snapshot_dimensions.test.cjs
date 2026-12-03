const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const size=Function(html.slice(html.indexOf('function pageSize('),html.indexOf('function validPageSize('))+';return renderSize')();
function run(source,size){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const p={width:1600,height:2000,strokes:[1],objects:[]};let zooms=0,invalidates=0;
 const restore=Function('p','pageSize','updateZoom','invalidate',`let inkSelection={};const refreshSelection=()=>{},curPage=()=>p;`+source+';return restoreSnapshot')(p,p=>({w:p.width??800,h:p.height??1000}),()=>zooms++,()=>invalidates++);
 const a=size(p,2,'economy');const snapshot={width:2400,height:3000,strokes:[2],objects:[3]};const b=size(snapshot,2,'economy');
 check(a.w===b.w&&a.h===b.h,'Fixture must have same bitmap dimensions');
 restore(snapshot);check(zooms===1,'CSS dimensions and labels not refreshed when bitmap size is unchanged');
 check(p.width===2400&&p.height===3000&&p.strokes[0]===2&&p.objects[0]===3,'Snapshot not restored');
 restore({...snapshot,strokes:[4]});check(zooms===1&&invalidates===2,'Unnecessary zoom refresh');
 restore({strokes:[],objects:[],width:undefined,height:undefined});check(zooms===2,'Default size not refreshed');
 return {cases:4,bitmap:a};
}
console.log('Snapshot dimensions regression passed',run(html.slice(html.indexOf('function restoreSnapshot('),html.indexOf('\nlet displayInk')),size));
