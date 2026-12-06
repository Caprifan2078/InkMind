const fs=require('node:fs');
function run(source){
 const a=source.indexOf('// BEGIN INK WORD REVIEW'),b=source.indexOf('// END INK WORD REVIEW',a);
 const api=Function(source.slice(a,b)+';return {inkCriticalSignature,inkReviewIssues}')();
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 const issues=(x,y)=>api.inkReviewIssues(x,[{candidates:[x,y]}]);
 for(const [x,y] of [['x²','x³'],['2×3','2÷3'],['x+2','x-2'],['√9','9'],['5 °C','5 °F'],['100 ₽','100 €'],['a⁻¹','a¹'],['x^2','x2'],['∑ x','∫ x']]){
  eq(issues(x,y).some(z=>z.kinds.includes('math')),true);
 }
 for(const [x,y] of [['x −5','x -5'],['5 ° C','5 °C'],['ordinary word','ordinary word']])eq(issues(x,y).length,0);
 eq(issues('Цена 150 рублей','Цена 15 рублей')[0].kinds.join(','),'numbers');
 eq(issues('Не менять цену на 5%','Менять цену на 5%')[0].kinds.join(','),'word_count,negations');
 eq(issues('x ≤ 5','x ≥ 5')[0].kinds.join(','),'relations');
 for(const [x,y] of [['5 мг','5 г'],['2 kg','2 g'],['7 mW','7 MW'],['25 мл','25 л'],['1 µg','1 mg'],['2 кПа','2 МПа'],['5 cm','5'],['10 mL','10 mg']])eq(issues(x,y).some(z=>z.kinds.includes('units')),true);
 for(const [x,y] of [['5 мг','5 мг'],['1 μg','1 µg'],['5 кг','6 кг'],['5 рублей','6 рублей'],['5 grams','5 grains']])eq(issues(x,y).some(z=>z.kinds.includes('units')),false);
 for(const [x,y] of [['a*b','a/b'],['2 * 3','2 / 3']])eq(issues(x,y).some(z=>z.kinds.includes('math')),true);
 for(let i=1;i<=1000;i++){const n=String(i),x=n+' мг',y=n+' г';eq(issues(x,y).some(z=>z.kinds.includes('units')),true);eq(issues(x,n+' мг').some(z=>z.kinds.includes('units')),false)}
 for(const [x,y] of [['5 мг 10','5 10 мг'],['5 ml 10','5 10 ml'],['3,5 кг 4,5','3,5 4,5 кг']])eq(issues(x,y).some(z=>z.kinds.includes('units')),true);
 for(const [x,y] of [['a * b × c','a × b * c'],['a / b ÷ c','a ÷ b / c']])eq(issues(x,y).some(z=>z.kinds.includes('math')),true);
 for(const [x,y] of [['a * b × c','a*b×c'],['5 мг 10','5 мг 10']])eq(issues(x,y).length,0);
 for(let i=1;i<=1000;i++){const a=i+' мг '+(i+1),b=i+' '+(i+1)+' мг';eq(issues(a,b).some(z=>z.kinds.includes('units')),true);eq(issues(a,a.replace(' мг',' мг')).length,0)}
 for(const [x,y] of [['не платить штраф','платить не штраф'],['not A but B','A but not B'],['первый не второй','не первый второй']])eq(issues(x,y).some(z=>z.kinds.includes('negations')),true);
 for(const [x,y] of [['a > b','b > a'],['x≤y','y≤x'],['5 < 10','10 < 5']])eq(issues(x,y).some(z=>z.kinds.includes('relations')),true);
 for(const [x,y] of [['a = b','b = a'],['x < y','x<y'],['Не платить','не платить'],['не платить штраф','не выплатить штраф']])eq(issues(x,y).length,0);
 for(let i=1;i<=1000;i++){const a='x'+i,b='y'+i;eq(issues(a+' > '+b,b+' > '+a).some(z=>z.kinds.includes('relations')),true);eq(issues('not '+a+' but '+b,a+' but not '+b).some(z=>z.kinds.includes('negations')),true)}
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' mathematical review checks');
