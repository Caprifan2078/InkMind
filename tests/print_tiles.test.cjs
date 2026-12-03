const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const geom=Function('pageSize',html.slice(html.indexOf('function printTiles('),html.indexOf('function printTilePNG('))+';return printTiles')(p=>({w:p.width??800,h:p.height??1000}));
 check(geom({}).length===1&&geom({})[0].whole,'Default sheet changed');
 const a=geom({width:1600,height:2262});check(a.length===4&&a[3].x===800&&a[3].y===1131,'2x2 geometry');
 let cases=0;
 for(let w=400;w<=3200;w+=100)for(let h=400;h<=4000;h+=100){
  if(w*h>8000000)continue;
  const tiles=geom({width:w,height:h}),expected=Math.ceil(w/800)*Math.ceil(h/1131);check(tiles.length===expected,'Wrong count');
  if(tiles.length>1){let covered=0;for(const t of tiles){check(t.w===800&&t.h===1131,'Inconsistent scale');covered+=Math.max(0,Math.min(w-t.x,t.w))*Math.max(0,Math.min(h-t.y,t.h))}check(covered===w*h,'Missing or duplicated area')}
  cases++;
 }
 return {cases,maxTiles:geom({width:3200,height:2500}).length};
}
console.log('Print tiling regression passed',run(html));
