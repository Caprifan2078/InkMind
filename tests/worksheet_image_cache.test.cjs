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
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const start=html.indexOf('function loadImage(a)'),end=html.indexOf('async function createWorksheet',start);
if(start<0||end<=start)throw Error('Missing image functions');
run(html.slice(start,end)).then(r=>console.log('Image cache regression passed',r)).catch(e=>{console.error(e);process.exitCode=1;});
