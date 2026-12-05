const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const src=html.slice(html.indexOf('function detailViewport('),html.indexOf('let detailCanvas='));
 const api=Function(src+';return {detailViewport,detailIntersects}')();
 let count=0;for(let i=0;i<2000;i++){
 const page={w:400+i%29*100,h:400+i%37*100},scale=.1+(i%100)/10,display={w:page.w*scale,h:page.h*scale},view={x:(i%11-1)*display.w/10,y:(i%13-1)*display.h/12,w:360+i%5*200,h:600+i%4*200};
 const v=api.detailViewport(page,display,view,3);if(!v)continue;
 check(v.px*v.py<=2000000,'Pixel budget exceeded');check(v.x>=0&&v.y>=0&&v.x+v.w<=display.w+1e-8&&v.y+v.h<=display.h+1e-8,'Viewport escaped page');check(v.sx===display.w/page.w&&v.sy===display.h/page.h,'Coordinate mapping');count++;
 }
 const v=api.detailViewport({w:800,h:1000},{w:8000,h:10000},{x:500,y:1000,w:400,h:800},3);
 check(v.px*v.py<=2000000,'Budget at max zoom');
 check(v.x===500&&v.y===1000&&v.sx===10,'Zoom mapping');
 check(!api.detailViewport({w:800,h:1000},{w:80,h:100},{x:100,y:100,w:400,h:800},2),'Off-page allocation');
 const region={x:100,y:100,w:20,h:20};check(api.detailIntersects({x0:90,x1:91,y0:110,y1:111},region),'Stroke padding clipped');check(!api.detailIntersects({x0:0,x1:1,y0:0,y1:1},region),'Distant stroke not culled');
 let extremeCases=0;
 for(const [w,h] of [[1,40000],[40000,1],[360,800],[16000,1],[1,16000],[1000,1000],[1e100,1e100]])for(const dpr of [1,2,3]){
  const extreme=api.detailViewport({w:800,h:1000},{w,h},{x:0,y:0,w,h},dpr);
  check(extreme&&Number.isInteger(extreme.px)&&Number.isInteger(extreme.py)&&extreme.px>=1&&extreme.py>=1&&extreme.px<=8192&&extreme.py<=8192&&extreme.px*extreme.py<=2000000,'Extreme detail canvas allocation');extremeCases++;
 }
 return {cases:count,extremeCases,visiblePixels:v.px*v.py};
}
console.log('Detail viewport regression passed',run(html));
