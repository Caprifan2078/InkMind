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
