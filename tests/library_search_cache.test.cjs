const fs=require('node:fs');
function run(source){
 const assert=(condition,label)=>{if(!condition)throw Error(label)};
 const a=source.indexOf('const LibraryCore ='),b=source.indexOf('// Independent bookshelf dialog',a);
 const lib=Function(source.slice(a,b)+';return LibraryCore')();
 let checks=0;const eq=(a,b,label)=>{assert(JSON.stringify(a)===JSON.stringify(b),label);checks++};
 let calls=0;const cached=lib.createSearchNormalizer(s=>{calls++;return lib.norm(s)},40,3,12);
 eq(cached('  ПРИВЕТ '),'привет','Unicode');eq(cached('  ПРИВЕТ '),'привет','Cache hit');eq(calls,1,'Hit avoids normalization');
 cached('one');cached('two');cached('one');cached('three');cached('two');eq(calls,4,'Recent entries preserved');cached('  ПРИВЕТ ');eq(calls,5,'Oldest entry evicted');
 const long='а'.repeat(13);cached(long);cached(long);eq(calls,7,'Oversized item bypasses cache');
 let count=0;const small=lib.createSearchNormalizer(s=>{count++;return s.toLowerCase()},12,50,100);
 small('AAAA');small('BBBB');small('AAAA');eq(count,3,'Character cap evicts old values');
 const uncached=lib.createSearchNormalizer(s=>{count++;return s},0,10,20);uncached('x');uncached('x');eq(count,5,'Zero capacity bypasses cache');
 const data={folders:[{id:'f',name:'Учёба',parent:null}],notes:[{id:'n',folderId:'f',title:'Лекция',favorite:true,updated:'2026',pages:[{id:'p',text:'Экономический\n анализ',label:'',bookmark:true},{id:'q',text:'Hello\tworld',label:'Тема'}]}]};
 eq(lib.search(data,'экономический анализ').total,1,'Original query');eq(lib.search(data,'hello world').total,1,'English and spaces');eq(lib.search(data,'тема').total,1,'Label search');
 data.notes[0].pages[0].text='Новая рукопись';eq(lib.search(data,'экономический анализ').total,0,'Edit invalidates old match');eq(lib.search(data,'новая').total,1,'Edit searchable');
 data.notes[0].pages[1].label='Другая тема';eq(lib.search(data,'другая').total,1,'Label edit');eq(lib.search(data,'новая','bookmarks').total,1,'Bookmark search');
 data.notes[0].pages=[];eq(lib.search(data,'новая').total,0,'Deletion has no stale results');
 let normalizations=0;const fast=lib.createSearchNormalizer(s=>{normalizations++;return lib.norm(s)});
 const pages=Array.from({length:3000},(_,i)=>'Лекция '+i+' '+('Экономический\n анализ предприятия. '.repeat(5)));
 for(const query of ['лекция','экономический анализ','предприятия','нет','лекция 2999']){
   let actual=0,expected=0;
   for(const p of pages){if(fast(p).includes(query))actual++;if(lib.norm(p).includes(query))expected++}
   eq(actual,expected,'Stress query '+query);
 }
 eq(normalizations,3000,'15,000 lookups require only 3,000 normalizations');
 assert(source.includes('LibraryCore.pageMatches(p,q)'),'Sidebar must use the same matcher');checks++;
 return {checks,lookups:15000,normalizations};
}
console.log('PASS: bounded search cache',run(fs.readFileSync('app/src/main/assets/index.html','utf8')));
