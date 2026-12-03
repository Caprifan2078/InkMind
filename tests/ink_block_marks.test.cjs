const fs=require('node:fs');
function run(source){
 const a=source.indexOf('// BEGIN INK WORD REVIEW'),b=source.indexOf('// END INK WORD REVIEW',a);
 const marks=Function(source.slice(a,b)+';return inkReviewMarks')();
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 const text='First line\nThe brown fox jumps';
 const lines=[{candidates:['First line\r\nThe brown fox jumps','First line\nThe black fox jumps']}];
 const m=marks(text,lines,[]);
 eq(m.length,1);eq(m[0].word,'brown');eq(m[0].options[0],'black');eq(text.slice(m[0].start,m[0].end),'brown');
 eq(marks('First line\nThe edited fox jumps',lines,[]).length,0);
 eq(marks(text,lines,[['brown','green']])[0].options.join(','),'green,black');
 eq(marks('First line\nThe brown fox jumps',[...lines,{candidates:['other']},{candidates:['last']}],[]).length,0);
 const long='word '.repeat(130)+'brown fox\nlast';eq(marks(long,[{candidates:[long,long.replace('brown','black')]}],[]).length,0);
 const all=marks(long,[{candidates:[long]}],[['word','work']]);eq(all.length,130);eq(all.at(-1).start,645);
 eq(JSON.stringify(lines),JSON.stringify([{candidates:['First line\r\nThe brown fox jumps','First line\nThe black fox jumps']}]));
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' whole-block word review checks');
