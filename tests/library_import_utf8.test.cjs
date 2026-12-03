const fs=require('node:fs');
const path=require('node:path');
async function run(source){
 const encoder=new TextEncoder(), good=encoder.encode('{"text":"Конспект 😀"}'),bad=Uint8Array.from([123,34,120,34,58,34,255,34,125]);
 let zipPayload=good;
 const read=Function('zipLimits','indexZip','zipPart',source+';return readLibraryFile')({library:1024},b=>b,async()=>zipPayload);
 const file=(bytes,name='a.json',size=bytes.length)=>({name,size,arrayBuffer:async()=>bytes.buffer,text:async()=>new TextDecoder().decode(bytes)});
 const check=(v,m)=>{if(!v)throw Error(m)};
 const rejects=async(p,m)=>{let rejected=false;try{await p}catch{rejected=true}check(rejected,m)};
 check((await read(file(good))).text==='Конспект 😀','Valid JSON rejected');
 check((await read(file(good,'a.zip'))).text==='Конспект 😀','Valid ZIP payload rejected');
 await rejects(read(file(bad)),'Invalid UTF-8 JSON accepted');
 zipPayload=bad;await rejects(read(file(good,'a.zip')),'Invalid UTF-8 ZIP accepted');
 await rejects(read(file(good,'a.json',1025)),'Oversized declared file accepted');
 await rejects(read(file(new Uint8Array(1025),'a.json',1)),'Oversized actual file accepted');
 await rejects(read(file(encoder.encode('{"text":'))),'Malformed JSON accepted');
 const bom=new Uint8Array(good.length+3);bom.set([239,187,191]);bom.set(good,3);
 check((await read(file(bom))).text==='Конспект 😀','UTF-8 BOM regression');
 return {cases:8};
}
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const start=html.indexOf('async function readLibraryFile'),end=html.indexOf("\n$('bookTab')",start);
if(start<0||end<=start)throw Error('Missing library reader');
run(html.slice(start,end)).then(r=>console.log('Library UTF-8 regression passed',r)).catch(e=>{console.error(e);process.exitCode=1;});
