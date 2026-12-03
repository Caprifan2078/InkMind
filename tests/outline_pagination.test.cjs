const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
const library=Function(html.slice(html.indexOf('const LibraryCore ='),html.indexOf('// Independent bookshelf dialog'))+';return LibraryCore')();
const f=Function('LibraryCore',html.slice(html.indexOf('function outlineRows('),html.indexOf('function showOutline('))+';return {outlineRows,outlineWindow}')(library);
function run(outlineRows,outlineWindow){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const n={pages:Array.from({length:10000},(_,i)=>({id:'p'+i,label:i===9000?'Ｆｏｌｉｏ':'',text:'Экономический\n анализ '+i,bookmark:i%100===0}))};
 const start=Date.now();const all=outlineRows(n,'экономический анализ');check(all.length===10000,'Phrase search across line breaks failed');
 check(outlineRows(n,'ＦＯＬＩＯ')[0].i===9000,'Compatibility normalization failed');
 check(outlineRows(n,'ЭКОНОМИЧЕСКИЙ  АНАЛИЗ',true).length===100,'Bookmark filter failed');
 check(outlineRows(n,'missing').length===0,'Unexpected match');
 check(outlineRows(n,'').length===10000,'Empty query failed');
 const a=outlineWindow(all,0);check(a.rows.length===100&&a.offset===0&&a.end===100&&!a.previous&&a.next,'First page failed');
 const b=outlineWindow(all,9055);check(b.rows[0].i===9000&&b.previous&&b.next,'Current page window failed');
 const c=outlineWindow(all,999999);check(c.rows[99].i===9999&&!c.next&&c.previous,'Last page clamp failed');
 const d=outlineWindow(all.slice(0,101),100);check(d.rows.length===1&&d.total===101&&!d.next,'Partial final window failed');
 check(outlineWindow([],900).rows.length===0,'Empty window failed');check(outlineWindow(all,-100).offset===0,'Negative offset failed');
 return {pages:10000,cases:11,elapsedMs:Date.now()-start};
}
console.log('Outline regression passed',run(f.outlineRows,f.outlineWindow));
