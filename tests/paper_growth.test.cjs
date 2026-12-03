const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const paper=Function(html.slice(html.indexOf('function paperRules('),html.indexOf('function background('))+';return paperRules')();
 const geom=Function(html.slice(html.indexOf('function pageSize('),html.indexOf('function expandPage('))+';return {grownPageSize,validPageSize}')();
 const graph=paper('graph',800,1000);check(new Set(graph.map(x=>x.color)).size===3,'Grid tiers');
 check(paper('blank',800,1000).length===0,'Blank sheet');
 check(paper('practice',800,1000).some(x=>x.x1!==x.x2&&x.y1!==x.y2),'Missing slanted practice guides');
 check(paper('music',800,1000).filter(x=>x.y1<100).length===5,'Music staff');
 for(const k of ['graph','practice','wide','music'])check(paper(k,3200,4000).length<2500,'Unbounded paper paths');
 const p={width:800,height:1000};check(geom.grownPageSize(p,[[400,400]])===null,'Unexpected growth');
 check(geom.grownPageSize(p,[[799,500]]).w===1200,'Right edge');
 check(geom.grownPageSize(p,[[400,999]]).h===1500,'Bottom edge');
 check(geom.grownPageSize({...p,worksheet:'a'},[[799,999]])===null,'Worksheet expanded');
 let count=0;for(let i=0;i<1000;i++){const w=400+(i%29)*100,h=400+(i%37)*100;if(!geom.validPageSize({width:w,height:h}))continue;const n=geom.grownPageSize({width:w,height:h},[[w,h]]);if(n)check(n.w>=w&&n.h>=h&&geom.validPageSize({width:n.w,height:n.h}),'Illegal growth');count++}
 return {paperTypes:4,growthCases:count};
}
console.log('Paper and growth regression passed',run(html));
