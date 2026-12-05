const fs=require('node:fs');
function run(html){
 const get=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i);if(i<0||j<0)throw Error('Missing production code');return html.slice(i,j)};
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify([a,b]));checks++};
 const practice=Function(get('// BEGIN GUIDED INK PRACTICE','// END GUIDED INK PRACTICE')+';return InkPractice')();
 for(const lang of ['ru','en']){
  const sheets=practice.sheets(lang,'words'),counts=new Map();
  eq(sheets.length,6);
  for(const sheet of sheets){eq(sheet.length,6);eq(new Set(sheet).size,6);for(const word of sheet){eq((lang==='ru'?/^[а-яё]+$/u:/^[a-z]+$/u).test(word),true);counts.set(word,(counts.get(word)||0)+1)}}
  eq(counts.size,12);for(const n of counts.values())eq(n,3);
  const phrases=practice.sheets(lang,'phrases').flat();eq(phrases.length,18);eq(new Set(phrases).size,18);eq(phrases.some(t=>t.includes('150')&&t.includes('15')),true);eq(phrases.some(t=>t.includes('≤')),true);
  sheets[0][0]='modified';eq(practice.sheets(lang,'words')[0].includes('modified'),false);
  const corpus=practice.sheets(lang,'corpus'),flat=corpus.flat();
  eq(flat.length,lang==='ru'?131:143);
  eq(new Set(flat).size,flat.length);
  for(const sheet of corpus){eq(sheet.length>0&&sheet.length<=6,true);for(const word of sheet)eq((lang==='ru'?/^[а-яё]+$/u:/^[a-z]+$/u).test(word),true)}
  corpus[0][0]='modified';eq(practice.sheets(lang,'corpus')[0].includes('modified'),false);

 }
 for(const [lang,kind] of [['__proto__','words'],['ru','bad']]){let rejected=false;try{practice.sheets(lang,kind)}catch{rejected=true}eq(rejected,true)}
 const key=Function(get('function inkCandidateKey(','// Only resample')+';return inkCandidateKey')();
 eq(key('a   b'),key('a\tb'));eq(key('a\nb')===key('a b'),false);eq(key('е\u0308'),key('ё'));eq(key('A')===key('a'),false);
 eq(html.includes('id="inkPractice"'),true);eq(html.includes("$('inkPractice').onclick=openInkPractice"),true);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' guided practice checks');
