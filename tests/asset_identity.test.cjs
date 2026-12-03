const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const a=html.indexOf('function liveAsset('),b=html.indexOf('function pdfDialog(',a);
 const fn=a<0?((notes,n,a)=>notes.some(x=>x.id===n.id&&x.attachments.some(y=>y.id===a.id))):Function(html.slice(a,b)+';return liveAsset')();
 const check=(v,m)=>{if(!v)throw Error(m)};
 const asset={id:'a',data:'original'},note={id:'n',attachments:[asset]},other={id:'n',attachments:[{id:'a',data:'replacement'}]};
 check(fn([note],note,asset),'Live source rejected');
 check(!fn([other],note,asset),'Replacement library accepted');
 check(!fn([note],note,{...asset}),'Replacement attachment accepted');
 note.attachments=[{...asset}];check(!fn([note],note,asset),'Deleted original accepted');
 check(!fn([],note,asset)&&!fn([note],null,asset)&&!fn([note],note,null),'Missing source accepted');
 const notes=Array.from({length:10000},(_,i)=>({id:String(i),attachments:[{id:'a'}]}));
 check(fn(notes,notes[9999],notes[9999].attachments[0]),'Large library rejected');
 return {cases:6,notes:10000};
}
console.log('Asset identity regression passed',run(html));
