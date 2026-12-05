const fs=require('node:fs');
const path=require('node:path');
async function run(source){
 const imageCache=new Map(), images=[];let draws=0,notices=0;
 class Image{constructor(){images.push(this)}}
 let asset={id:'a',data:'broken',type:'image/png'},p={worksheet:'a'};
 const api=Function('imageCache','Image','isImage','curPage','findAsset','invalidate','draw','status',source+';return {loadImage,worksheetImage}')(imageCache,Image,a=>a.type==='image/png',()=>p,()=>asset,()=>{},()=>draws++,()=>notices++);
 const check=(v,m)=>{if(!v)throw Error(m)};
 let first=api.loadImage(asset).catch(()=>{});images[0].onerror();await first;
 for(let i=0;i<1000;i++)api.worksheetImage(p);
 check(images.length===1,'Failed image decoded repeatedly: '+images.length);
 asset={...asset,data:'old'};let old=api.loadImage(asset).catch(()=>{});
 asset={...asset,data:'new'};let fresh=api.loadImage(asset);let before=images.length;
 images[1].onerror();await old;
 check(api.loadImage(asset)===fresh,'Old failure evicted replacement');
 check(images.length===before,'Replacement decoded twice');
 images[2].naturalWidth=100;images[2].naturalHeight=100;images[2].onload();await fresh;
 check(api.worksheetImage(p)===images[2]&&draws===1,'Current image not rendered');
 asset={...asset,data:'stale'};let pending=api.loadImage(asset);
 asset={...asset,data:'latest'};let latest=api.loadImage(asset);
 images[3].naturalWidth=100;images[3].naturalHeight=100;images[3].onload();await pending;
 check(draws===1,'Stale image triggered redraw');
 images[4].naturalWidth=100;images[4].naturalHeight=100;images[4].onload();await latest;
 check(draws===2,'Latest image did not redraw');
 for(let i=0;i<1000;i++)check(api.worksheetImage(p)===images[4],'Cached result changed');
 check(images.length===5&&imageCache.size<=3,'Cache bounds');
 asset={...asset,data:'huge'};let huge=api.loadImage(asset).catch(e=>e);
 images[5].naturalWidth=10000;images[5].naturalHeight=10000;images[5].onload();
 check(await huge instanceof Error,'Oversized image accepted');
 check(api.worksheetImage(p)===null&&images.length===6,'Oversized image retried');
 return {failedLookups:1000,successfulLookups:1000,decodes:images.length,draws};
}
async function timeoutRegression(source){
 const check=(v,m)=>{if(!v)throw Error(m)};
 function fixture(){
  const timers=new Map(),images=[],imageCache=new Map();let seq=0,draws=0;
  class Image{constructor(){images.push(this)}}
  const a={id:'a',data:'pending',type:'image/png'},p={worksheet:'a'};
  const api=Function('imageCache','Image','isImage','curPage','findAsset','invalidate','draw','status','setTimeout','clearTimeout',source+';return {loadImage,worksheetImage}')(imageCache,Image,()=>true,()=>p,()=>a,()=>{},()=>draws++,()=>{},(fn,ms)=>{check(ms===15000,'Unexpected timeout');timers.set(++seq,fn);return seq},id=>timers.delete(id));
  return {api,images,timers,a,p,draws:()=>draws,expire(){for(const [id,fn] of [...timers]){timers.delete(id);fn()}}};
 }
 const f=fixture(),first=f.api.loadImage(f.a).catch(e=>e),late=f.images[0].onload;
 f.expire();check(await first instanceof Error,'Stalled decoder did not reject');
 for(let i=0;i<1000;i++)check(f.api.worksheetImage(f.p)===null,'Timed-out image leaked');
 check(f.images.length===1,'Render loop restarted a timed-out decoder');
 const retry=f.api.loadImage(f.a);
 f.images[0].naturalWidth=100;f.images[0].naturalHeight=100;late();
 check(f.draws()===0,'Late completion triggered redraw');
 f.images[1].naturalWidth=100;f.images[1].naturalHeight=100;f.images[1].onload();
 check(await retry===f.images[1]&&f.draws()===1,'Explicit retry failed');
 for(let i=0;i<1000;i++)check(f.api.worksheetImage(f.p)===f.images[1],'Retry image not cached');
 check(f.timers.size===0,'Timer leaked');
 for(let i=0;i<300;i++){
  const t=fixture(),pending=t.api.loadImage(t.a).catch(e=>e);
  if(i%3===0)t.expire();
  else if(i%3===1)t.images[0].onerror();
  else{t.images[0].naturalWidth=100;t.images[0].naturalHeight=100;t.images[0].onload()}
  check(i%3===2?await pending===t.images[0]:await pending instanceof Error,'Unexpected outcome');
  check(t.timers.size===0,'Timer remained after settlement');
 }
 console.log('PASS: 300 decode settlement scenarios, 2000 cached lookups, late completion and explicit retry');
}
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const start=html.indexOf('function loadImage(a)'),end=html.indexOf('async function createWorksheet',start);
if(start<0||end<=start)throw Error('Missing image functions');
run(html.slice(start,end)).then(async r=>{console.log('Image cache regression passed',r);await timeoutRegression(html.slice(start,end))}).catch(e=>{console.error(e);process.exitCode=1;});

async function exportImageIdentity(){
 const start=html.indexOf('async function prepareAssets(notes)'),end=html.indexOf('// Export renders images on demand',start);
 if(start<0||end<=start)throw Error('Missing worksheet export preparation');
 for(let i=0;i<1000;i++){
  const preparedPages=new Map(),assets=[{id:'a'},{id:'b'}],pages=[{worksheet:'a'},{worksheet:'b'}],notes=[{attachments:assets,pages}];
  const decoded=new Map(assets.map(a=>[a.id,{id:a.id,serial:i}]));
  let cache=null;
  const fn=Function('preparedPages','attachments','loadImage','pagePNG',html.slice(start,end)+';return prepareAssets')(preparedPages,n=>n.attachments,async a=>{
   const image=decoded.get(a.id);cache=image;
   if(i%2===0)Promise.resolve().then(()=>{cache={id:'unrelated'}});
   return image;
  },(p,image)=>image??(cache?.id===p.worksheet?cache:null));
  await fn(notes);
  if(!pages.every(p=>preparedPages.get(p)===decoded.get(p.worksheet)))throw Error('Worksheet export lost exact decoded image at scenario '+i);
 }
 console.log('PASS: 1000 worksheet export image identity scenarios');
}

exportImageIdentity().catch(e=>{console.error(e);process.exitCode=1;});
