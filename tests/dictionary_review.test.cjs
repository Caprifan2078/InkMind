const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const a=html.indexOf('// BEGIN INK WORD REVIEW'),b=html.indexOf('// END INK WORD REVIEW',a);
 const api=Function(html.slice(a,b)+';return {inkReviewMarks,inkReviewIssues}')();
 const check=(v,m)=>{if(!v)throw Error(m)};
 const cases=[['Превет, мир','превет','привет','Привет'],['ЭКАНОМИКА','эканомика','экономика','ЭКОНОМИКА'],['Teh result','teh','the','The'],['TEH','teh','the','THE'],['превет','превет','привет','привет']];
 for(const [text,from,to,want] of cases){
 const v=api.inkReviewMarks(text,[],[[from,to]]);check(v.length===1&&v[0].options[0]===want,'Incorrect case suggestion '+text);
 check(text.slice(v[0].start,v[0].end)===v[0].word,'Invalid selection offset');
 }
 check(api.inkReviewMarks('ПрЕвЕт',[],[['превет','привет']]).length===0,'Mixed case changed');
 check(api.inkReviewMarks('ПРЕВЕТ',[],[['превет','привет'],['Превет','Привит']]).length===0,'Ambiguous rules applied');
 check(api.inkReviewMarks('Превет',[],[['превет','привет'],['Превет','Привит']])[0].options[0]==='Привит','Exact rule lost');
 check(api.inkReviewMarks('Teh',[],[['teh','The']]).length===0,'Case-specific target generalized');
 const main='Цена 150 рублей',alternatives=[main,...Array.from({length:7},(_,i)=>'Цена 150 '+['рублей','руб.','рубля','рубли','р','рубль','руб'][i]),'Цена 15 рублей'];
 check(api.inkReviewIssues(main,[{candidates:alternatives}]).some(x=>x.alternative==='Цена 15 рублей'&&x.kinds.includes('numbers')),'Late numeric discrepancy hidden');
 const line='экономика',words=[line,...Array(6).fill(line),'эканомика'];check(api.inkReviewMarks(line,[{candidates:words}],[]).some(x=>x.options.includes('эканомика')),'Late alternative hidden');
 let count=0;for(let i=0;i<1000;i++){const text='🙂 '+('текст '.repeat(i%30))+'Превет';const v=api.inkReviewMarks(text,[],[['превет','привет']]);check(v.length===1&&text.slice(v[0].start,v[0].end)==='Превет'&&v[0].options[0]==='Привет','Offset regression');count++}
 return {caseFixtures:11,offsetFixtures:count};
}
console.log('Dictionary review regression passed',run(html));
