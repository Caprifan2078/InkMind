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
