const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const a=html.indexOf('function omitUnrecognizedLines('),b=html.indexOf('function showReview(',a);
 const fn=a<0?t=>({text:t,removed:0}):Function(html.slice(a,b)+';return omitUnrecognizedLines')();
 const check=(v,m)=>{if(!v)throw Error(m)};
 const cases=[['Начало\n[не распознано]\nЦена 150 ₽','Начало\nЦена 150 ₽',1],['[не распознано]','',1],[' A \n\n [не распознано] \nБ',' A \n\nБ',1],['Слово [не распознано] в середине','Слово [не распознано] в середине',0],['[не распознано]\n[не распознано]','',2],['','',0]];
 for(const [input,text,removed] of cases){const v=fn(input);check(v.text===text&&v.removed===removed,'Unexpected omission '+input)}
 const big=Array.from({length:600},(_,i)=>i%2?'Цена '+i:'[не распознано]').join('\n');const v=fn(big);check(v.removed===300&&v.text.split('\n').length===300&&v.text.endsWith('Цена 599'),'Long batch lost content');
 return {cases:7};
}
console.log('Partial transcript regression passed',run(html));
