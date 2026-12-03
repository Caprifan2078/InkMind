const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const start = html.indexOf('const LibraryCore =');
const end = html.indexOf('// Independent bookshelf dialog',start);
assert.ok(start>=0&&end>start);
const LibraryCore = Function(html.slice(start,end)+';return LibraryCore')();
function run(lib){
  const assertMatch=(condition,msg)=>{if(!condition)throw Error(msg);};
  const page=(id,text,label='',bookmark=false)=>({id,text,label,bookmark});
  const data={folders:[{id:'f',name:'Учёба',parent:null}],notes:[{id:'n',folderId:'f',title:'Лекция',favorite:true,updated:'2026-01-01',pages:[
    page('p','Экономический\n анализ предприятия','',true),
    page('q','A'.repeat(250)+' ﬃ '+'İ'.repeat(200)+' ЦЕЛЕВАЯ ФРАЗА '+ 'б'.repeat(250)),
    page('r','Hello\tworld'),
    page('s','Слово\u00a0слово'),
    page('t','начало '+'😀'.repeat(200)+' конец')
  ]}]};
  for(const [query,id] of [['экономический анализ','p'],['  ЭКОНОМИЧЕСКИЙ  АНАЛИЗ ','p'],['hello world','r'],['слово слово','s'],['целевая фраза','q'],['конец','t']]){
    const result=lib.search(data,query);
    assertMatch(result.total===1&&result.rows[0].pageId===id,'Missing '+query);
    assertMatch(result.rows[0].preview.toLowerCase().includes(lib.norm(query)),'Bad preview: '+query);
    assertMatch(!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/u.test(result.rows[0].preview),'Broken Unicode');
  }
  assertMatch(lib.search(data,'экономический анализ','bookmarks').total===1,'Bookmark regression');
  assertMatch(lib.search(data,'hello world','bookmarks').total===0,'Bookmark filter regression');
  assertMatch(lib.search(data,'hello world','favorites').total===1,'Favorite filter regression');
  assertMatch(lib.search(data,'unmatched').total===0,'False match');
  const big={folders:data.folders,notes:Array.from({length:200},(_,i)=>({id:'n'+i,folderId:'f',title:'Лекция '+i,updated:'2026-01-01',pages:Array.from({length:50},(_,j)=>page('p'+j,'Экономический\nанализ '+i+' '+j))}))};
  const t=Date.now(),result=lib.search(big,'экономический анализ','recent',40);
  assertMatch(result.total===10000&&result.rows.length===40,'Large library pagination');
  return {pages:10000,elapsedMs:Date.now()-t};
}
console.log('Library search regression passed',run(LibraryCore));
