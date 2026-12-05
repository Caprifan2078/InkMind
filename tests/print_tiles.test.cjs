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

async function renderCases(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const source=html.slice(html.indexOf('async function appendPrintedInk('),html.indexOf('async function prepareBookPrint('));
 const element=()=>({append(){}});
 let cases=0;
 for(const worksheet of [true,false])for(const count of [1,4]){
  const image={id:'worksheet'};let decoded=false,loads=0,renders=0;
  const fn=Function('printTiles','loadImage','attachments','el','printTilePNG',source+';return appendPrintedInk')(
   ()=>Array.from({length:count},()=>({whole:count===1})),
   async a=>{check(a===image,'wrong attachment');loads++;await Promise.resolve();decoded=true;return image},
   n=>n.attachments,element,(p,t,im)=>{renders++;check(worksheet?decoded&&im===image:im===null,'missing explicit image');return 'data:image/png;base64,test'});
  await fn(element(),element(),{title:'lecture',attachments:[image]},worksheet?{worksheet:image.id}:{},0);
  check(loads===Number(worksheet)&&renders===count,'unexpected render count');cases++;
 }
 const renderSource=html.slice(html.indexOf('function printTilePNG('),html.indexOf('async function appendPrintedInk('));
 const image={id:'worksheet'},page={width:800,height:1000,strokes:[]};let passed=[];
 const canvas={getContext:()=>({fillRect(){},setTransform(){},beginPath(){},rect(){},clip(){}}),toDataURL:()=> 'png'};
 const render=Function('pagePNG','el','pageSize','background','objects','drawObject','paintInk',renderSource+';return printTilePNG')(
  (p,im)=>{passed.push(im);return 'whole'},()=>canvas,p=>({w:p.width,h:p.height}),(ctx,p,im)=>passed.push(im),()=>[],()=>{},()=>{});
 check(render(page,{whole:true},image)==='whole','whole page rendering');
 check(render(page,{whole:false,x:0,y:0,w:800,h:1131},image)==='png','tiled rendering');
 check(passed.length===2&&passed.every(v=>v===image),'explicit background lost');
 const exportSource=html.slice(html.indexOf("$('export').onclick"),html.indexOf("$('backup').onclick"));
 check(exportSource.includes("if(ext==='zip'||ext==='docx')await prepareAssets(ns);"),'PDF still pre-renders all worksheets');
 return {cases:cases+3};
}
renderCases(html).then(r=>console.log('Print worksheet regression passed',r)).catch(e=>{console.error(e);process.exitCode=1;});

async function concurrentExportCases(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const source=html.slice(html.indexOf('let exportBusy=false;'),html.indexOf("$('backup').onclick"));
 let cases=0;
 for(const fail of [false,true]){
  let loads=0,downloads=0,closeCount=0,settle=[],buttons=[],cancel;
  const elements={export:{},modal:{close(){closeCount++},addEventListener(type,fn){if(type==='cancel')cancel=fn}},modalOk:{classList:{add(){}}},cancelModal:{}};
  const el=tag=>({value:tag==='select'?'note':'',append(){},setAttribute(){}});
  const deps={$:id=>elements[id],el,Option:function(){},current:()=>({title:'note',folderId:'f'}),fi:'f',state:{folders:[],notes:[]},
    btn:(label,fn)=>{const x={label,fn};buttons.push(x);return x},orderedNotes:x=>x,safe:x=>x,ask(){},
    prepareAssets:()=>{loads++;return new Promise((ok,no)=>settle.push(()=>fail?no(Error('decode failed')):ok()))},
    docx:()=>new Uint8Array([0]),extractMaterials:async()=>new Map(),download:()=>downloads++,status(){},preparedPages:new Map(),Blob:class{}};
  Function(...Object.keys(deps),source)(...Object.values(deps));
  elements.export.onclick();const word=buttons.find(b=>b.label.startsWith('Word'));
  const a=word.fn(),b=word.fn();
  check(loads===1,'parallel export');check(elements.cancelModal.disabled===true,'cancel enabled during export');
  let prevented=false;cancel({preventDefault(){prevented=true}});check(prevented,'escape closes busy modal');
  settle.forEach(fn=>fn());await Promise.all([a,b]);
  check(downloads===Number(!fail)&&closeCount===1,'unexpected output');
  check(elements.cancelModal.disabled===false,'export lock stuck');
  prevented=false;cancel({preventDefault(){prevented=true}});check(!prevented,'escape still blocked');
  const retry=word.fn();check(loads===2,'retry blocked');settle[1]();await retry;cases++;
 }
 return {cases};
}
concurrentExportCases(html).then(r=>console.log('Concurrent export regression passed',r)).catch(e=>{console.error(e);process.exitCode=1;});
