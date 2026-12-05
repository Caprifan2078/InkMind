const fs=require('node:fs'),assert=require('node:assert/strict');
const s=fs.readFileSync('app/src/main/assets/index.html','utf8');const a=s.indexOf('function safe(s)'),b=s.indexOf('function download(blob,name)',a);assert.ok(a>=0&&b>a);const {safe,attachmentExportName}=Function(s.slice(a,b)+';return {safe,attachmentExportName}')();
const cases=[["CON","_CON"],["nul.txt","_nul.txt"],["LPT9","_LPT9"],["COM¹.csv","_COM¹.csv"],["COM10","COM10"],["НМЦК: расчёт","НМЦК_ расчёт"],["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa b","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],["...","Без названия"],["name. ","name"],["обычный файл.txt","обычный файл.txt"]];
for(const [x,y] of cases)assert.equal(safe(x),y);
for(let i=0;i<1000;i++){const x='COM'+(i%9+1)+'.'+i;assert.equal(safe(x),'_'+x);assert.ok(safe('a'.repeat(89)+' '+i).length<=90)}
console.log('PASS portable export names: 10 boundary cases and 1000 generated pairs');

assert.equal(attachmentExportName('а'.repeat(95)+'.pdf'),'а'.repeat(86)+'.pdf');
assert.equal(attachmentExportName('CON.pdf'),'_CON.pdf');
assert.equal(safe('a'.repeat(89)+'😀'),'a'.repeat(89)+'😀');
assert.equal(safe('a'.repeat(89)+'😀b'),'a'.repeat(89)+'😀');
const p=s.indexOf('function portableBase(n)'),q=s.indexOf('async function extractMaterials',p);const note={id:'note',title:'Test',folderId:null};const base=Function('state','folderSegments','safe',s.slice(p,q)+';return portableBase')({folders:[],notes:[note]},()=>[],safe);assert.equal(base(note),'InkMind/Test-001-note/');
console.log('PASS attachment extensions, Unicode boundary and root export path');

const ia=s.indexOf('function offlineLibraryIndex(rows)'),ib=s.indexOf('function archiveEntries(notes,folders)',ia);assert.ok(ia>=0&&ib>ia);const index=Function(s.slice(ia,ib)+';return offlineLibraryIndex')();const html=index([{title:'<script>alert(1)</script>',folder:'A & B',pages:2,files:1,base:'InkMind/Лекция #1/'}]);assert.ok(html.includes('&lt;script&gt;'));assert.ok(!html.includes('<script>'));assert.ok(html.includes('A &amp; B'));assert.ok(html.includes('InkMind/'+encodeURIComponent('Лекция #1')+'/lecture.txt'));assert.ok(html.includes('Content-Security-Policy'));assert.ok(index([]).includes('Лекций: 0'));
console.log('PASS offline archive index, escaped titles and relative URLs');

const ca=s.indexOf('function ankiCardExport(notes)'),cb=s.indexOf('function archiveEntries(notes,folders)',ca);assert.ok(ca>=0&&cb>ca);
const cardExport=Function('StudyCore',s.slice(ca,cb)+';return ankiCardExport')({cards:n=>n.cards});
assert.equal(cardExport([{cards:[]}]),'');
assert.equal(cardExport([{cards:[{front:'Вопрос "А"',back:'строка 1\nстрока 2\tпример <текст>'}]}]),'#separator:Tab\n#html:false\n#columns:Front\tBack\n"Вопрос ""А"""\t"строка 1\nстрока 2\tпример <текст>"\n');
assert.equal(cardExport([{cards:[{front:'A',back:'B'}]},{cards:[{front:'C',back:'D'}]}]).split('\n').length,6);
console.log('PASS Anki UTF-8 card export and multiline fields');

const grouped=index([{title:'Первая',folder:'Учёба / Тема',folderKey:'one',pages:1,files:0,cards:2,base:'InkMind/A/'},{title:'Вторая',folder:'Учёба / Тема',folderKey:'one',pages:2,files:0,cards:0,base:'InkMind/B/'},{title:'Третья',folder:'Учёба / Тема',folderKey:'two',pages:1,files:0,cards:0,base:'InkMind/C/'}]);assert.equal((grouped.match(/<details open/g)||[]).length,2);assert.ok(grouped.includes('Папок: 2'));assert.ok(grouped.includes('InkMind/A/study-cards.txt'));assert.ok(!grouped.includes('InkMind/B/study-cards.txt'));assert.ok(grouped.includes('href="study-cards-anki.txt"'));assert.ok(!index([]).includes('study-cards-anki.txt'));console.log('PASS grouped offline index and conditional review links');


function exportFixture(mode='normal',android=true){
 const readers=[],timers=new Map(),messages=[],saved=[],revoked=[];let seq=0;
 class Reader{constructor(){if(mode==='constructor')throw Error('constructor');readers.push(this)}readAsDataURL(){if(mode==='read')throw Error('read')}abort(){this.aborted=true;this.onabort?.()}}
 const start=s.indexOf('function download(blob,name)'),end=s.indexOf('function textOf(',start);
 assert.ok(start>=0&&end>start);
 const window={InkNative:{saveFile(...args){if(mode==='bridge')throw Error('bridge');saved.push(args)}}};
 const api=Function('native','FileReader','window','status','setTimeout','clearTimeout','el','URL',s.slice(start,end)+';return download')(()=>android,Reader,window,m=>messages.push(m),(f,ms)=>{assert.equal(ms,30000);timers.set(++seq,f);return seq},id=>timers.delete(id),()=>({click(){if(mode==='click')throw Error('click')}}),{createObjectURL:()=>'blob:fixture',revokeObjectURL:u=>revoked.push(u)});
 return {api,readers,timers,messages,saved,revoked,expire(){for(const [id,f] of [...timers]){timers.delete(id);f()}}};
}
const exportBlob={type:'text/plain',size:1};
for(let i=0;i<600;i++){
 const mode=['normal','bridge','read','constructor','normal','normal'][i%6],f=exportFixture(mode);
 const accepted=f.api(exportBlob,'x');
 if(i%6===2||i%6===3){assert.equal(accepted,false);assert.equal(f.messages.length,1)}
 else{
  assert.equal(accepted,true);
  const reader=f.readers[0],late=reader.onload;
  assert.equal(f.api(exportBlob,'other'),false);assert.equal(f.readers.length,1);
  if(i%6===4){reader.onerror()}
  else if(i%6===5){f.expire();assert.ok(reader.aborted);reader.result='data:text/plain;base64,QQ==';late();assert.equal(f.saved.length,0)}
  else{reader.result='data:text/plain;base64,QQ==';reader.onload();assert.equal(f.saved.length,mode==='bridge'?0:1)}
 }
 assert.equal(f.api.reading,false);assert.equal(f.timers.size,0);
}
const malformedExport=exportFixture();malformedExport.api(exportBlob,'bad');malformedExport.readers[0].result='invalid';malformedExport.readers[0].onload();
assert.equal(malformedExport.saved.length,0);assert.equal(malformedExport.messages.length,1);assert.equal(malformedExport.api.reading,false);
const abortedExport=exportFixture();abortedExport.api(exportBlob,'abort');abortedExport.readers[0].onabort();assert.equal(abortedExport.saved.length,0);assert.equal(abortedExport.timers.size,0);assert.equal(abortedExport.api.reading,false);
const failedBrowserExport=exportFixture('click',false);assert.equal(failedBrowserExport.api(exportBlob,'x'),false);assert.equal(failedBrowserExport.revoked.length,1);
const browserExport=exportFixture('normal',false);assert.equal(browserExport.api(exportBlob,'x'),true);browserExport.expire();assert.equal(browserExport.revoked.length,1);
console.log('PASS: 600 export preparation scenarios, malformed payload, abort and browser URL cleanup');

const nativeExportSource=fs.readFileSync('app/src/main/java/org/inkmind/app/ExportPayload.java','utf8');
assert.equal(Number(nativeExportSource.match(/MAX_ENCODED\s*=\s*([\d_]+)/)[1].replace(/_/g,'')),140000000);
for(let i=0;i<1000;i++){
 const size=105000000+i-500,f=exportFixture();
 assert.equal(f.api({size,type:'text/plain'},'large'),size<=105000000);
 assert.equal(f.readers.length,size<=105000000?1:0);
}
for(const [size,payload,ok] of [[0,'',true],[1,'QQ==',true],[2,'QUE=',true],[3,'QUFB',true],[4,'QUFBQQ==',true],[1,'QUFB',false],[2,'QQ==',false],[1,'A===',false],[3,'QQ==',false],[4,'QUFB',false],[1,'',false],[0,'QQ==',false],[-1,'',false],[NaN,'',false]]){
 const f=exportFixture(),started=f.api({size,type:'text/plain'},'payload');
 if(started){const reader=f.readers[0];reader.result='data:text/plain;base64,'+payload;reader.onload()}
 assert.equal(f.saved.length,ok?1:0);
}
const largeBrowserExport=exportFixture('normal',false);
assert.equal(largeBrowserExport.api({size:200000000,type:'text/plain'},'large'),true);
largeBrowserExport.expire();
console.log('PASS: 1000 Android export size boundaries, exact payload length and padding, browser export unchanged');
