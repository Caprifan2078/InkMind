const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing source');return source.slice(x,y)}
 const api=Function(range('// BEGIN INK WORD REVIEW','// END INK WORD REVIEW')+range('// BEGIN LINE REVIEW EDIT','// END LINE REVIEW EDIT')+';return {inkReviewIssues,replaceReviewedLine}')();
 const lines=[{candidates:['Цена 150\r\nИтог','Цена 15\nИтог','Цена 150\nНе итог'],choice:0}];
 const raw=JSON.stringify(lines);
 const a=api.replaceReviewedLine('Цена 150\nИтог',lines,0,lines[0].candidates[1]);
 eq(a.ok,true);eq(a.text,'Цена 15\nИтог');eq(a.start,0);eq(a.end,a.text.length);
 eq(api.replaceReviewedLine('Моя правка\nИтог',lines,0,'Другой\nтекст').reason,'edited');
 eq(api.replaceReviewedLine('Моя правка\nИтог',lines,0,'Другой\r\nтекст',true).text,'Другой\nтекст');
 eq(api.replaceReviewedLine('Цена 150\nИтог',lines,0,'   ').reason,'invalid');
 const issues=api.inkReviewIssues('Цена 150\nИтог',lines);
 eq(issues.some(x=>x.kinds.includes('numbers')),true);eq(issues.some(x=>x.kinds.includes('negations')),true);
 eq(api.inkReviewIssues('Моя правка\nИтог',lines).length,0);
 eq(JSON.stringify(lines),raw);
 const multi=[{candidates:['first']},{candidates:['last']}];
 eq(api.replaceReviewedLine('first\nlast',multi,0,'one\ntwo').reason,'invalid');
 eq(api.replaceReviewedLine('first\nextra\nlast',multi,0,'one').reason,'structure');
 eq(api.replaceReviewedLine('first\nlast',multi,0,'one').text,'one\nlast');
 eq(api.replaceReviewedLine('[не распознано]',[{}],0,'Recovered\ntext').text,'Recovered\ntext');
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' whole-block review checks');
