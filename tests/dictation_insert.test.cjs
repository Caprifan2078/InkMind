const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const a=html.indexOf('function insertDictation('),b=html.indexOf('let voiceTarget=null',a);
 const fn=a<0?((t,v)=>({text:t+' '+v})):Function(html.slice(a,b)+';return insertDictation')();
 const cases=[
 ['Привет мир','новый',{text:'Привет мир',start:7},'Привет новый мир'],
 ['Цена 15 рублей','ровно',{text:'Цена 15 рублей',start:8},'Цена 15 ровно рублей'],
 ['Первая строка\n','вторая',null,'Первая строка\nвторая'],
 ['Привет','!',null,'Привет!'],
 ['Привет, мир','друг',{text:'Привет, мир',start:6},'Привет друг, мир'],
 ['изменено','голос',{text:'старое',start:0},'изменено голос'],
 ['текст','   ',null,'текст'],
 ['','  привет  ',null,'привет']
 ];
 for(const [text,spoken,anchor,expected] of cases)check(fn(text,spoken,anchor).text===expected,'Bad insertion: '+text);
 const long='а'.repeat(200000);check(fn(long,'конец',{text:long,start:100000}).text.length===200007,'Long note');
 return {cases:9};
}
console.log('Dictation insertion regression passed',run(html));
