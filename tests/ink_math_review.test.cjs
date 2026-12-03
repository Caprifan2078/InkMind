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
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' mathematical review checks');
