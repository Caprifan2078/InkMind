const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 const a=source.indexOf('// BEGIN PERSONAL DISPLAY CASE'),b=source.indexOf('// END PERSONAL DISPLAY CASE',a);
 if(a<0||b<=a)throw Error('Missing production helper');
 const display=Function(source.slice(a,b)+';return personalDisplayWord')();
 const norm=(x,l)=>typeof x==='string'&&/^[\p{L}]+$/u.test(x)?x.toLowerCase():null;
 for(const [label,primary,alternatives,expected] of [
 ['hello','Hello',['hello'],'Hello'],['hello','HELLO',['hello'],'HELLO'],['hello','Hallo',['hello','Hello'],'Hello'],['hello','HALLO',['Hello','HELLO'],'HELLO'],['hello','HALLO',[],'HELLO'],['hello','Hallo',[],'Hello'],['hello','hallo',['Hello'],'Hello'],['hello','',[],'hello'],['ёж','Ёж',['ёж'],'Ёж'],['ёж','Еж',[],'Ёж'],['ёж','ЕЖ',['ёж'],'ЁЖ'],['слово','СлОвО',['слово'],'СлОвО']
 ])eq(display(label,primary,alternatives,'ru',norm),expected);
 eq(source.includes('const word=personalDisplayWord(label,primary,line.candidates,language,InkExemplarCore.wordLabel)'),true);
 eq(source.includes('if(count>=18&&unique>=5)'),true);
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' personal case and calibration UI checks');
